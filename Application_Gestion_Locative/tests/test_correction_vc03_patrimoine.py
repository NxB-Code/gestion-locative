"""Documentation retirée de la version publique."""
import io
import sqlite3
from contextlib import contextmanager
from urllib.parse import urlsplit, parse_qs

import pytest
from bs4 import BeautifulSoup

from tests._aides_app_test import semer_dpe_valide
from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import refs, form, contexte

@pytest.fixture(autouse=True)
def csrf_reel(app_test, monkeypatch):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)

def page(client, url, interne=True):
    parsed = urlsplit(url)
    query = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
    response = client.get(parsed.path, query_string={**query, **contexte(), 'carte_interne': '1'} if interne else query)
    assert response.status_code == 200
    return BeautifulSoup(response.get_data(as_text=True), 'html.parser')

def action_metier(url):
    parsed = urlsplit(url)
    presentation = {'carte_interne', 'carte_actualiser', 'carte_refus', 'origine', 'carte_etat', 'carte_noeud'}
    return parsed.path, {k: v for k, v in parse_qs(parsed.query).items() if k not in presentation}

def dump(path):
    with sqlite3.connect(path) as db:
        return '\n'.join(db.iterdump())

def comparer_sans_effet(path, avant, tmp_path):
    apres = dump(path)
    (tmp_path / 'avant.sql').write_text(avant, encoding='utf-8')
    (tmp_path / 'apres.sql').write_text(apres, encoding='utf-8')
    assert apres == avant

@pytest.mark.parametrize('interne', [True, False])
@pytest.mark.parametrize('creation', [True, False])
@pytest.mark.parametrize('saisie', ['700.50', '0', '', 'invalide'])
def test_refus_locataire_garde_euros_bruts_et_resume_persistant(app_test, db_test, refs, tmp_path, interne, creation, saisie):
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE locataires SET loyer_hc_bail=70050,loyer_hc_indexe=71025,charges_bail=8025,charges_actuelles=9075 WHERE id_locataire='ui_loc_complete'")
    url = '/locataires/ajouter' if creation else '/locataires/ui_loc_complete/modifier'
    doc = page(app_test, url, interne)
    data = form(str(doc), 'identite_complete')['data']
    data.update(id_locataire='VC03-NOUVEAU' if creation else 'ui_loc_complete',
                identite_complete='SAISIE NON ENREGISTREE', id_bien_affecte='ui_bien_complete',
                email_contact='invalide', loyer_hc_bail=saisie, charges_bail='80.25',
                charges_actuelles='90.75', loyer_hc_actuel=saisie, depot_garantie=saisie,
                solde_ouverture=saisie)
    avant = dump(db_test)
    response = app_test.post(url, data=data)
    assert response.status_code == 200
    body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    assert body.select_one('#formLocataireEdit')['data-carte-etat-saisie'] == 'refus'
    for champ in ('loyer_hc_bail', 'loyer_hc_actuel', 'depot_garantie', 'solde_ouverture', 'charges_bail', 'charges_actuelles'):
        assert body.select_one(f'[name="{champ}"]')['value'] == data[champ]
    if creation:
        assert not body.select('.fiche-resume')
    elif interne:
        resume = body.select_one('.fiche-resume').get_text(' ', strip=True)
        assert '710,25' in resume and '90,75' in resume
        assert 'SAISIE NON ENREGISTREE' not in resume
        assert '0,90' not in resume
    comparer_sans_effet(db_test, avant, tmp_path)

@pytest.mark.parametrize('indexe,actuelles,attendu', [(None, None, ('700,50', '80,25')), (0, 0, ('700,50', '80,25')), (71025, 9075, ('710,25', '90,75'))])
def test_consultation_locataire_reutilise_regles_montants_persistes(app_test, db_test, refs, indexe, actuelles, attendu):
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE locataires SET loyer_hc_bail=70050,loyer_hc_indexe=?,charges_bail=8025,charges_actuelles=? WHERE id_locataire='ui_loc_complete'", (indexe, actuelles))
    doc = page(app_test, '/locataires/ui_loc_complete/modifier?vue_fiche=lecture')
    assert all(v in doc.select_one('.fiche-resume').get_text() for v in attendu)
    for champ in ('loyer_hc_actuel', 'charges_actuelles'):
        assert doc.select_one(f'[name="{champ}"]')['value'] == ('' if indexe is None else ('0.00' if indexe == 0 else ('710.25' if champ == 'loyer_hc_actuel' else '90.75')))

@pytest.mark.parametrize('module,champ,valeur', [('societes', 'date_cloture_exercice', 'invalide'), ('biens', 'surface_m2', '-1')])
def test_resume_societe_bien_ignore_saisie_refusee_et_auxiliaires_propres(app_test, db_test, refs, tmp_path, module, champ, valeur):
    ident = 'ui_soc_complete' if module == 'societes' else 'ui_bien_complete'
    url = f'/{module}/{ident}/modifier'
    doc = page(app_test, url)
    resume = doc.select_one('.fiche-resume').get_text(' ', strip=True)
    data = form(str(doc), champ)['data']
    data.update({champ: valeur, 'nom_societe': 'SAISIE REFUSEE', 'adresse_complete': 'SAISIE REFUSEE'})
    avant = dump(db_test)
    response = app_test.post(url, data=data)
    body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    assert response.status_code == 200
    assert body.select_one('.fiche-resume').get_text(' ', strip=True) == resume
    assert len(body.select('form[data-carte-etat-saisie="refus"]')) == 1
    comparer_sans_effet(db_test, avant, tmp_path)

@pytest.mark.parametrize('source', ['/baux', '/locataire/ui_loc_complete/baux'])
def test_signature_identite_refus_fichier_puis_correction_ciblee(app_test, db_test, refs, tmp_path, source):
    with sqlite3.connect(db_test) as db:
        ids = [db.execute("INSERT INTO baux(id_locataire,version,statut,date_debut,date_fin) VALUES (?,1,'Brouillon','2025-01-01','2028-01-01')", (loc,)).lastrowid for loc in ('ui_loc_complete', 'ui_loc_bank')]
        officiel = db.execute("INSERT INTO baux(id_locataire,version,statut,date_debut,date_fin) VALUES ('ui_loc_complete',2,'Signé','2025-01-01','2028-01-01')").lastrowid
    semer_dpe_valide(db_test, 'ui_bien_complete')
    global_doc = page(app_test, '/baux')
    signatures = global_doc.select('form[action*="/signer"]')
    assert len({f['data-carte-formulaire'] for f in signatures}) == len(signatures) == 2
    doc = page(app_test, source)
    cible = next(f for f in doc.select('form[action]') if urlsplit(f['action']).path == f'/bail/{ids[0]}/signer')
    key = cible['data-carte-formulaire']
    autre_source = page(app_test, '/baux' if source != '/baux' else '/locataire/ui_loc_complete/baux')
    assert autre_source.select_one(f'[data-carte-formulaire="{key}"]')['action'] == cible['action']
    donnees = {'csrf_token': cible.select_one('[name="csrf_token"]')['value'], 'carte_interne': '1', 'date_signature': '2026-09-06', **contexte()}
    temoin = tmp_path / 'signature-temoin.pdf'
    temoin.write_bytes(b'%PDF-1.4 VC03 fichier fictif conserve')
    avant = dump(db_test)
    response = app_test.post(cible['action'], data={**donnees, 'fichier_bail': (io.BytesIO(temoin.read_bytes()), 'signature.pdf')})
    assert response.status_code == 302
    final = page(app_test, response.location)
    assert final.select_one(f'[data-carte-formulaire="{key}"]')['data-carte-etat-saisie'] == 'refus'
    assert action_metier(final.select_one(f'[data-carte-formulaire="{key}"]')['action']) == action_metier(cible['action'])
    assert temoin.read_bytes() == b'%PDF-1.4 VC03 fichier fictif conserve'
    comparer_sans_effet(db_test, avant, tmp_path)

    edit = page(app_test, f'/bail/{ids[0]}/modifier')
    correction = form(str(edit), 'date_debut')['data']
    correction.update(date_debut='2029-01-01', date_fin='2032-01-01')
    assert app_test.post(f'/bail/{ids[0]}/modifier', data=correction).status_code == 302
    with sqlite3.connect(db_test) as db:
        temoins = db.execute('SELECT * FROM baux WHERE id_bail != ?', (ids[0],)).fetchall()
    assert app_test.post(cible['action'], data=donnees).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute('SELECT statut,date_signature FROM baux WHERE id_bail=?', (ids[0],)).fetchone() == ('Signé', '2026-09-06')
        assert db.execute('SELECT * FROM baux WHERE id_bail != ?', (ids[0],)).fetchall() == temoins

@pytest.mark.parametrize('modifier', [False, True])
def test_associe_panne_apres_sql_rollback_complet_puis_succes(app_test, db_test, refs, monkeypatch, tmp_path, modifier):
    import db.fiscal.associes as associes
    existant = associes.upsert_associe(None, 'ui_soc_complete', 'VC03 Existant', 'Associe', 6)
    temoin = associes.upsert_associe(None, 'ui_soc_bank', 'VC03 Temoin', 'Associe', 9)
    doc = page(app_test, '/societes/ui_soc_complete/modifier')
    data = form(str(doc), 'nom_complet')['data']
    data.update(nom_complet='VC03 Apres panne', nb_parts='2')
    if modifier:
        data['id_associe'] = existant
    else:
        data.pop('id_associe', None)
    avant = dump(db_test)
    recalcul = associes.recalculer_pourcentages
    def panne(id_societe, conn):

        assert conn.execute('SELECT COUNT(*) FROM associes WHERE nom_complet=?', (data['nom_complet'],)).fetchone()[0] == 1
        conn.execute('UPDATE associes SET pourcentage=123.456 WHERE id_societe=?', (id_societe,))
        raise sqlite3.OperationalError('Panne fictive durant recalcul après SQL')
    monkeypatch.setattr(associes, 'recalculer_pourcentages', panne)
    for _ in range(2):
        response = app_test.post('/societes/ui_soc_complete/associes/enregistrer', data=data)
        assert response.status_code == 302
        body = page(app_test, response.location)
        key = f'societes_form:2:ui_soc_complete:{existant}' if modifier else 'societes_form:4:ui_soc_complete:nouveau'
        assert body.select_one(f'[data-carte-formulaire="{key}"]')['data-carte-etat-saisie'] == 'refus'
        comparer_sans_effet(db_test, avant, tmp_path)
    monkeypatch.setattr(associes, 'recalculer_pourcentages', recalcul)
    assert app_test.post('/societes/ui_soc_complete/associes/enregistrer', data=data).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute('SELECT COUNT(*) FROM associes WHERE nom_complet=?', (data['nom_complet'],)).fetchone()[0] == 1
        assert db.execute('SELECT nb_parts,pourcentage FROM associes WHERE id_associe=?', (temoin,)).fetchone() == (9, 100.0)
        parts = db.execute("SELECT nb_parts,pourcentage FROM associes WHERE id_societe='ui_soc_complete' ORDER BY nb_parts").fetchall()
        assert parts == ([(2, 100.0)] if modifier else [(2, 25.0), (6, 75.0)])

def test_associe_recalcul_direct_garde_formule_et_zero(app_test, db_test, refs):
    import db.fiscal.associes as associes
    ids = [associes.upsert_associe(None, 'ui_soc_complete', 'VC03 ' + str(n), 'Associe', n) for n in (0, 1, 2)]
    associes.recalculer_pourcentages('ui_soc_complete')
    assert [associes.get_associe(i)['pourcentage'] for i in ids] == [0.0, 33.3333, 66.6667]

def test_associe_exception_apres_commit_ne_peut_etre_un_refus(app_test, db_test, refs, monkeypatch):
    import db.fiscal.associes as associes
    contexte_connexion = associes.get_db_context
    @contextmanager
    def connexion_commit_incertain(*args, **kwargs):
        with contexte_connexion(*args, **kwargs) as connexion:
            class Connexion:
                def __getattr__(self, name):
                    return getattr(connexion, name)
                def commit(self):
                    connexion.commit()
                    raise sqlite3.OperationalError('Erreur fictive après commit réel')
            yield Connexion()
    monkeypatch.setattr(associes, 'get_db_context', connexion_commit_incertain)
    doc = page(app_test, '/societes/ui_soc_complete/modifier')
    data = form(str(doc), 'nom_complet')['data']
    data.update(nom_complet='VC03 Commit reel', nb_parts='2')
    response = app_test.post('/societes/ui_soc_complete/associes/enregistrer', data=data)
    assert response.status_code == 500, [a.get_text() for a in BeautifulSoup(response.get_data(as_text=True), 'html.parser').select('.alert')]
    assert not response.headers.get('Location')
    contrat = response.get_json()['carte_verification']
    assert contrat['etat'] == 'a_verifier'
    assert contrat['formulaire'] == 'societes_form:4:ui_soc_complete:nouveau'
    assert contrat['action'] == '/societes/ui_soc_complete/associes/enregistrer'
    assert urlsplit(contrat['verification']['url']).path == '/societes/ui_soc_complete/modifier'
    assert not BeautifulSoup(response.get_data(as_text=True), 'html.parser').select('[data-carte-etat-saisie="refus"]')
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT COUNT(*) FROM associes WHERE nom_complet='VC03 Commit reel'").fetchone()[0] == 1

@pytest.mark.parametrize('erreur', [sqlite3.OperationalError, sqlite3.IntegrityError])
@pytest.mark.parametrize('module,champ', [('societes', 'nom_societe'), ('biens', 'surface_m2'), ('locataires', 'email_contact')])
def test_erreur_audit_apres_update_ne_presente_pas_refus(app_test, db_test, refs, monkeypatch, module, champ, erreur):
    import importlib
    route = importlib.import_module('routes.' + module)
    ident = {'societes': 'ui_soc_complete', 'biens': 'ui_bien_complete', 'locataires': 'ui_loc_complete'}[module]
    url = f'/{module}/{ident}/modifier'
    doc = page(app_test, url)
    data = form(str(doc), champ)['data']
    valeur = {'nom_societe': 'VC03 SOC MODIFIEE', 'surface_m2': '44.25', 'email_contact': 'apres@example.invalid'}[champ]
    data[champ] = valeur
    if module == 'biens':
        data.update(adresse_complete='12 rue Fictive', adresse_voie='12 rue Fictive', adresse_cp='99100', adresse_ville='Villefictive')
    def panne(*args, **kwargs):
        raise erreur('Audit indisponible après UPDATE')
    monkeypatch.setattr(route, 'enregistrer_action', panne)
    response = app_test.post(url, data=data)
    assert response.status_code == 500, [a.get_text() for a in BeautifulSoup(response.get_data(as_text=True), 'html.parser').select('.alert')]
    contrat = response.get_json()['carte_verification']
    assert contrat['etat'] == 'a_verifier'
    assert contrat['action'] == url
    assert contrat['formulaire'] == doc.select_one('form[data-carte-formulaire]')['data-carte-formulaire']
    assert urlsplit(contrat['verification']['url']).path == url
    assert not BeautifulSoup(response.get_data(as_text=True), 'html.parser').select('[data-carte-etat-saisie="refus"]')
    with sqlite3.connect(db_test) as db:

        result = db.execute(f'SELECT {champ} FROM {module} WHERE id_{module[:-1]}=?', (ident,)).fetchone()[0]
        assert str(result) == valeur

def test_reprise_directe_titres_et_actions_identiques(app_test, refs):
    url = '/biens/ui_bien_complete/reprise-direct'
    interne, classique = page(app_test, url), page(app_test, url, False)
    def titres(doc):
        return [h.get_text(' ', strip=True) for h in doc.select('.sp12-section h2')]
    assert titres(interne) == titres(classique)
    assert titres(interne)
    assert [action_metier(a['href']) for a in interne.select('.sp12-section a')] == [action_metier(a['href']) for a in classique.select('.sp12-section a')]

def test_associe_refus_sql_avant_insert_sans_effet(app_test, db_test, refs, tmp_path):
    with sqlite3.connect(db_test) as db:
        db.execute("CREATE TRIGGER vc03_refus BEFORE INSERT ON associes WHEN NEW.nom_complet='VC03 Refuse' BEGIN SELECT RAISE(ABORT, 'Refus fixture avant insertion'); END")
    doc = page(app_test, '/societes/ui_soc_complete/modifier')
    data = form(str(doc), 'nom_complet')['data']
    data.update(nom_complet='VC03 Refuse', nb_parts='2')
    avant = dump(db_test)
    response = app_test.post('/societes/ui_soc_complete/associes/enregistrer', data=data)
    assert response.status_code == 302
    assert parse_qs(urlsplit(response.location).query)['carte_refus'] == ['societes_form:4:ui_soc_complete:nouveau']
    comparer_sans_effet(db_test, avant, tmp_path)

@pytest.mark.parametrize('module,entity,ident,champ', [
    ('societes', 'societe', 'ui_soc_complete', 'nom_societe'),
    ('biens', 'bien', 'ui_bien_complete', 'surface_m2'),
    ('locataires', 'locataire', 'ui_loc_complete', 'email_contact'),
])
def test_refus_integrite_premiere_ecriture_conserve_saisie_et_motif(app_test, db_test, refs, tmp_path, module, entity, ident, champ):
    doc = page(app_test, f'/{module}/{ident}/modifier')
    data = form(str(doc), champ)['data']
    data['id_' + entity] = ident
    if module == 'biens':
        data.update(adresse_complete='12 rue Fictive', adresse_voie='12 rue Fictive', adresse_cp='99100', adresse_ville='Villefictive')
    avant = dump(db_test)
    response = app_test.post(f'/{module}/ajouter', data=data)
    assert response.status_code == 200
    body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    assert body.select_one('form[data-carte-etat-saisie="refus"]')
    assert body.select_one('.alert-danger')
    comparer_sans_effet(db_test, avant, tmp_path)

@pytest.mark.parametrize('avec_fichier', [False, True])
def test_import_refuse_distingue_fichier_deja_sauvegarde(app_test, db_test, refs, tmp_path, monkeypatch, avec_fichier):
    import helpers
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    with sqlite3.connect(db_test) as db:
        db.execute("INSERT INTO baux(id_locataire,version,statut,date_debut,date_fin,genere_app) VALUES ('ui_loc_complete',1,'Signé','2025-01-01','2028-01-01',0)")
    url = '/locataire/ui_loc_complete/baux/importer'
    doc = page(app_test, url)
    data = form(str(doc), 'date_debut')['data']
    data.update(date_debut='2025-01-01', date_fin='2028-01-01', date_signature='2025-01-01')
    if avec_fichier:
        data['fichier_bail'] = (io.BytesIO(b'%PDF-1.4 VC03 import fictif'), 'bail.pdf')

        monkeypatch.setattr('routes.baux.verifier_periode_libre_pour_import', lambda *_a, **_k: None)
    avant = dump(db_test)
    response = app_test.post(url, data=data)
    if avec_fichier:
        assert response.status_code == 500
        contrat = response.get_json()['carte_verification']
        assert contrat['etat'] == 'a_verifier'
        assert contrat['formulaire'] == 'bail_import_form:1:ui_loc_complete'
        assert contrat['action'] == url
        assert list((tmp_path / 'uploads').rglob('*.pdf'))
    else:
        assert response.status_code == 200
        assert BeautifulSoup(response.get_data(as_text=True), 'html.parser').select_one('[data-carte-etat-saisie="refus"]')
        assert not list((tmp_path / 'uploads').rglob('*.*'))
    comparer_sans_effet(db_test, avant, tmp_path)

def test_erreur_classique_apres_commit_donne_acces_aux_donnees(app_test, db_test, refs, monkeypatch):
    import routes.societes as route
    url = '/societes/ui_soc_complete/modifier'
    doc = page(app_test, url, False)
    data = form(str(doc), 'nom_societe')['data']
    data['nom_societe'] = 'VC03 CLASSIQUE COMMIT'
    def panne(*args, **kwargs):
        raise sqlite3.OperationalError('Erreur après UPDATE fictif')
    monkeypatch.setattr(route, 'enregistrer_action', panne)
    response = app_test.post(url, data=data)
    assert response.status_code == 500
    body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    assert 'Résultat à vérifier' in body.get_text()
    assert body.select_one(f'a[href="{url}"]')
    assert not body.select('form[data-carte-etat-saisie="refus"]')
    assert 'réessayer' not in body.get_text()
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT nom_societe FROM societes WHERE id_societe='ui_soc_complete'").fetchone()[0] == 'VC03 CLASSIQUE COMMIT'
