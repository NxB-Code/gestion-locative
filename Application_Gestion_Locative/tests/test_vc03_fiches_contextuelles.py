"""Documentation retirée de la version publique."""
import sqlite3
from collections import Counter
from urllib.parse import urlsplit, parse_qs

import pytest
from bs4 import BeautifulSoup

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import refs, form, contexte

def page(client, url, **params):
    parsed = urlsplit(url)
    previous = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
    response = client.get(parsed.path, query_string={**previous, **contexte(), 'carte_interne': '1', **params})
    assert response.status_code == 200
    return BeautifulSoup(response.get_data(as_text=True), 'html.parser')

FICHES = [
    ('/societes/ui_soc_complete/modifier', 'nom_societe'),
    ('/biens/ui_bien_complete/modifier', 'surface_m2'),
    ('/locataires/ui_loc_complete/modifier', 'quote_part_charges'),
]

@pytest.mark.parametrize('url,champ', FICHES)
def test_consultation_courte_et_parite_integrale_formulaires(app_test, refs, url, champ):
    edition = page(app_test, url)
    lecture = page(app_test, url, vue_fiche='lecture')
    assert not edition.select('[data-fiche-edition]')
    detail = lecture.select_one('details[data-fiche-edition]')
    assert detail is not None and not detail.has_attr('open')
    assert lecture.select_one('section.fiche-resume')
    assert detail.select_one('[name="' + champ + '"]')

    def controles(doc):
        return Counter((tag.name, tag.get('name'), tag.get('type'), tag.get('form'),
                        tag.has_attr('disabled'), tag.has_attr('readonly'))
                       for tag in doc.select('input[name], select[name], textarea[name], button[name]'))
    assert controles(edition) == controles(lecture)
    def actions(doc):
        return Counter((urlsplit(f.get('action') or '').path,
                        tuple(sorted((k, tuple(v)) for k, v in parse_qs(urlsplit(f.get('action') or '').query).items() if k != 'vue_fiche')),
                        f.get('method'), f.get('enctype'), f.get('id'))
                       for f in doc.select('form'))
    assert actions(edition) == actions(lecture)
    keys = [f['data-carte-formulaire'] for f in lecture.select('form[data-carte-formulaire]')]
    assert len(keys) == len(set(keys))
    classic = app_test.get(url).get_data(as_text=True)
    assert 'data-fiche-edition' not in classic

@pytest.mark.parametrize('url,champ', FICHES)
def test_refus_reste_en_edition_et_aucune_ecriture(app_test, db_test, refs, monkeypatch, url, champ):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    html = str(page(app_test, url, vue_fiche='lecture'))
    data = form(html, champ)['data']
    if 'locataires' in url:
        data['email_contact'] = 'invalide'
    elif 'biens' in url:
        data['surface_m2'] = '-3'
    else:
        data['date_cloture_exercice'] = 'invalide'
    with sqlite3.connect(db_test) as db:
        avant = '\n'.join(db.iterdump())
    response = app_test.post(url + '?vue_fiche=lecture', data=data)
    assert response.status_code == 200
    body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    assert body.select('[data-carte-etat-saisie="refus"]')
    assert not body.select('[data-fiche-edition]')
    assert body.select('.alert-danger')
    with sqlite3.connect(db_test) as db:
        assert '\n'.join(db.iterdump()) == avant

def test_historique_filtre_bien_avant_kpi_et_preserve_navigation(app_test, db_test, refs):
    with sqlite3.connect(db_test) as db:
        db.execute("INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,date_entree_bail,date_expiration_bail) VALUES ('VC03-ANCIEN','Homonyme VC03','ui_bien_complete','Sorti','2018-01-01','2019-01-01')")
        db.execute("UPDATE locataires SET identite_complete='Homonyme VC03' WHERE id_locataire IN ('ui_loc_complete','ui_loc_bank')")
    body = page(app_test, '/locataires', id_bien='ui_bien_complete')
    table = body.select_one('.ui-table-card')
    assert 'VC03-ANCIEN' in str(table) and 'ui_loc_complete' in str(table)
    assert 'ui_loc_bank' not in str(table)
    assert '2 dossier(s)' in body.get_text()
    assert body.select_one('input[name="id_bien"]')['value'] == 'ui_bien_complete'
    links = [a['href'] for a in table.select('a[href]') if 'vue_fiche=lecture' in a['href']]
    assert any('VC03-ANCIEN' in url for url in links)
    assert any('ui_loc_complete' in url for url in links)
    filtre = page(app_test, '/locataires', id_bien='ui_bien_complete', q='Homonyme', statut='Sorti')
    assert 'ui_loc_complete/modifier' not in str(filtre.select_one('.ui-table-card'))
    assert app_test.get('/locataires?id_bien=BIEN-ABSENT').status_code == 404

@pytest.mark.parametrize('url', [
    '/societes', '/biens', '/locataires', '/baux',
    '/locataire/ui_loc_complete/baux',
    '/biens/ui_bien_complete/timeline',
    '/biens/ui_bien_complete/checklist-documents',
    '/biens/ui_bien_complete/reprise-direct',
    '/biens/ui_bien_complete/photos',
    '/biens/ui_bien_complete/entretien',
    '/locataires/ui_loc_complete/dossier-legal',
    '/locataire/ui_loc_complete/bail/assistant',
    '/locataire/ui_loc_complete/baux/importer',
])
def test_relais_rendus_et_formulaires_suivis(app_test, refs, url):
    body = page(app_test, url)
    for f in body.select('form[method="post"]'):
        assert f.has_attr('data-carte-formulaire')
    keys = [f['data-carte-formulaire'] for f in body.select('form[data-carte-formulaire]')]
    assert len(keys) == len(set(keys))

def test_contacts_sorti_post_csrf_ne_reecrit_aucun_montant(app_test, db_test, refs, monkeypatch):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='ui_loc_complete'")
        before = db.execute("SELECT * FROM locataires WHERE id_locataire != 'ui_loc_complete'").fetchall()
        finances = db.execute("SELECT loyer_hc_bail,quote_part_charges,depot_garantie FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone()
    body = page(app_test, '/locataires/ui_loc_complete/modifier', vue_fiche='lecture')
    assert 'Ancien dossier sorti' in body.get_text()
    data = form(str(body), 'email_contact')['data']
    for control in body.select('#formLocataireEdit [name][disabled]'):
        data.pop(control['name'], None)
    data['email_contact'] = 'nouveau@example.invalid'
    response = app_test.post('/locataires/ui_loc_complete/modifier', data=data)
    assert response.status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT email_contact FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone()[0] == 'nouveau@example.invalid'
        assert db.execute("SELECT loyer_hc_bail,quote_part_charges,depot_garantie FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone() == finances
        assert db.execute("SELECT * FROM locataires WHERE id_locataire != 'ui_loc_complete'").fetchall() == before

def test_refus_associe_identifie_formulaire_et_garde_temoins(app_test, db_test, refs, monkeypatch):
    import db.fiscal.associes as associes
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    html = page(app_test, '/societes/ui_soc_complete/modifier')
    data = form(str(html), 'nom_complet')['data']
    data['nom_complet'] = 'Conserver saisie'
    def refuse(*args, **kwargs):
        raise ValueError('Refus fixture avant commit, rollback attendu')
    monkeypatch.setattr(associes, 'recalculer_pourcentages', refuse)
    response = app_test.post('/societes/ui_soc_complete/associes/enregistrer', data=data)
    assert response.status_code == 302
    cle = parse_qs(urlsplit(response.location).query)['carte_refus'][0]
    body = page(app_test, response.location)
    refuse = body.select_one('[data-carte-etat-saisie="refus"]')
    assert refuse['data-carte-formulaire'] == cle

@pytest.mark.parametrize('url,champ', [
    ('/societes/ajouter','id_societe'),
    ('/biens/ajouter?id_societe=ui_soc_complete','id_bien'),
    ('/locataires/ajouter?id_bien_affecte=ui_bien_complete','identite_complete'),
])
def test_creation_reste_saisie_directe(app_test, refs, url, champ):
    body = page(app_test, url, vue_fiche='lecture')
    assert not body.select('[data-fiche-edition]')
    assert body.select_one('[name="' + champ + '"]')

def test_versions_bail_cible_explicitement_modifiee_et_temoins_conserves(app_test, db_test, refs, monkeypatch):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    with sqlite3.connect(db_test) as db:
        ids = []
        for version, statut in [(1,'Remplacé'),(2,'Brouillon')]:
            ids.append(db.execute("INSERT INTO baux(id_locataire,version,statut,date_debut,date_fin) VALUES ('ui_loc_complete',?,?,'2025-01-01','2028-01-01')", (version,statut)).lastrowid)
        before = db.execute('SELECT * FROM baux WHERE id_bail=?',(ids[0],)).fetchone()
    body = page(app_test, '/locataire/ui_loc_complete/baux')
    assert body.select_one('a[href*="/bail/' + str(ids[1]) + '/modifier"]')
    keys = [f['data-carte-formulaire'] for f in body.select('form[data-carte-formulaire]')]
    assert len(keys) == len(set(keys))
    url = '/bail/' + str(ids[1]) + '/modifier'
    edit = page(app_test, url)
    data = form(str(edit), 'date_debut')['data']
    data.update(date_fin='2024-01-01', notes='Brouillon choisi')
    response = app_test.post(url, data=data)
    assert response.status_code == 200
    assert 'data-carte-etat-saisie="refus"' in response.get_data(as_text=True)
    data['date_fin'] = '2029-01-01'
    assert app_test.post(url, data=data).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute('SELECT * FROM baux WHERE id_bail=?',(ids[0],)).fetchone() == before
        assert db.execute('SELECT notes FROM baux WHERE id_bail=?',(ids[1],)).fetchone()[0] == 'Brouillon choisi'

def test_upload_bail_refuse_cible_un_formulaire_sans_ecrire(app_test, db_test, refs, monkeypatch):
    from io import BytesIO
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    with sqlite3.connect(db_test) as db:
        bail = db.execute("INSERT INTO baux(id_locataire,version,statut) VALUES ('ui_loc_complete',7,'Brouillon')").lastrowid
        before = db.execute('SELECT * FROM baux').fetchall()
    body = page(app_test, '/locataire/ui_loc_complete/baux')
    upload = body.select_one('form[action*="/bail/' + str(bail) + '/upload-fichier"]')
    response = app_test.post('/bail/' + str(bail) + '/upload-fichier', data={
        'csrf_token': upload.select_one('[name="csrf_token"]')['value'],
        'fichier_bail': (BytesIO(b'fixture'), 'refuse.exe'),
    })
    assert response.status_code == 302
    refused = page(app_test, response.location).select_one('[data-carte-etat-saisie="refus"]')
    assert refused['data-carte-formulaire'] == upload['data-carte-formulaire']
    with sqlite3.connect(db_test) as db:
        assert db.execute('SELECT * FROM baux').fetchall() == before

@pytest.mark.parametrize('url,module,fonction', [
    ('/societes/ui_soc_complete/supprimer','societes','archiver_societe'),
    ('/locataires/ui_loc_complete/supprimer','locataires','archiver_locataire'),
    ('/biens/ui_bien_complete/supprimer','biens',None),
    ('/biens/ui_bien_complete/supprimer','biens','archiver_bien'),
])
def test_archivage_refuse_http422_interne_sans_fausse_reussite(app_test, db_test, refs, monkeypatch, url, module, fonction):
    import importlib
    if fonction == 'archiver_bien':
        monkeypatch.setattr(importlib.import_module('routes.biens'), 'compter_locataires_actifs_bien', lambda *args: 0)
    if fonction:
        monkeypatch.setattr(importlib.import_module('routes.' + module), fonction,
                            lambda *args: (False, 'Archivage refusé pour la fixture'))
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    token = page(app_test, '/societes/ui_soc_complete/modifier').select_one('[name="csrf_token"]')['value']
    with sqlite3.connect(db_test) as db:
        before = '\n'.join(db.iterdump())
    response = app_test.post(url, data={
        'csrf_token': token, 'carte_interne': '1', **contexte(),
        'carte_refus': 'cle-inventee', 'formulaire': 'autre-formulaire',
        'action': '/autre-cible',
    })
    assert response.status_code == 422
    assert response.mimetype == 'application/json'
    identifiant = url.split('/')[2]
    assert response.get_json() == {'carte_refus': {
        'version': 1, 'formulaire': f'{module}_liste:1::{identifiant}',
        'action': url,
        'message': ('Archivage refusé pour la fixture' if fonction else
                    'Archivage refusé : ce bien possède encore des locataires actifs.'),
    }}
    assert app_test.post(url, data={'csrf_token':token}).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert '\n'.join(db.iterdump()) == before

@pytest.mark.parametrize('override,attendu', [(None,'Hérité'),('suivi_bancaire','Surcharge')])
def test_resume_mode_suivi_heritage_et_surcharge_sans_changer_parent(app_test, db_test, refs, override, attendu):
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE biens SET mode_suivi_override=? WHERE id_bien='ui_bien_complete'", (override,))
        before = db.execute("SELECT mode_suivi_defaut FROM societes WHERE id_societe='ui_soc_complete'").fetchone()
    body = page(app_test, '/biens/ui_bien_complete/modifier', vue_fiche='lecture')
    assert attendu in body.select_one('.fiche-resume').get_text()
    if override:
        assert 'bancaire' in body.select_one('.fiche-resume').get_text().lower()
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT mode_suivi_defaut FROM societes WHERE id_societe='ui_soc_complete'").fetchone() == before

@pytest.mark.parametrize('module,identifiant,sorti,message', [
    ('societes', 'ui_soc_complete', False, "dépendances actives"),
    ('locataires', 'ui_loc_complete', False, "Ce locataire est encore « Actif » : enregistrez d'abord sa sortie, puis archivez-le."),
    ('locataires', 'ui_loc_complete', True, "dépendances actives"),
], ids=['societe', 'locataire_actif', 'locataire_sorti'])
def test_archivage_dependances_reelles_refus_json_sans_ecriture(app_test, db_test, refs, monkeypatch, module, identifiant, sorti, message):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    token = page(app_test, '/societes/ui_soc_complete/modifier').select_one('[name="csrf_token"]')['value']
    with sqlite3.connect(db_test) as db:
        if sorti:
            db.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire=?", (identifiant,))
            db.commit()
        before = '\n'.join(db.iterdump())
    action = f'/{module}/{identifiant}/supprimer'
    response = app_test.post(action, data={'csrf_token': token, 'carte_interne': '1'})
    assert response.status_code == 422
    refus = response.get_json()['carte_refus']
    assert refus['formulaire'] == f'{module}_liste:1::{identifiant}'
    assert refus['action'] == action
    assert message in refus['message']
    with sqlite3.connect(db_test) as db:
        assert '\n'.join(db.iterdump()) == before
