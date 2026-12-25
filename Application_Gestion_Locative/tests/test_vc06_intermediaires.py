"""Documentation retirée de la version publique."""
from collections import Counter
import json
import sqlite3
import subprocess
from urllib.parse import urlsplit, parse_qs

import pytest
from bs4 import BeautifulSoup

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import refs, form

@pytest.fixture(autouse=True)
def csrf_et_smtp(app_test, monkeypatch):
    import smtplib
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    def interdit(*args, **kwargs):
        raise AssertionError('SMTP interdit dans les tests VC06')
    monkeypatch.setattr(smtplib, 'SMTP', interdit)
    monkeypatch.setattr(smtplib, 'SMTP_SSL', interdit)

@pytest.fixture
def tiers(db_test, refs):
    from db.gestionnaires import insert_gestionnaire, lier_bien_gestionnaire
    from db.syndics import insert_syndic, lier_bien_syndic
    from db.fournisseurs import add_fournisseur, add_contrat
    g = insert_gestionnaire({'nom': 'VC06 Gestionnaire', 'forfait_honoraires_centimes': 1234})
    s = insert_syndic({'nom': 'VC06 Syndic'})
    f = add_fournisseur({'nom': 'VC06 Fournisseur', 'famille': 'Autre'})
    autre = add_fournisseur({'nom': 'VC06 Témoin global', 'famille': 'Autre'})
    contrat = add_contrat({'id_fournisseur': f, 'id_bien': 'ui_bien_complete', 'objet': 'Contrat cible', 'montant_annuel_cents': 10025})
    add_contrat({'id_fournisseur': autre, 'id_bien': 'ui_bien_bank', 'objet': 'Contrat témoin', 'montant_annuel_cents': 56789})
    lier_bien_gestionnaire('ui_bien_complete', g, '2026-01-01')
    lier_bien_gestionnaire('ui_bien_complete', g, '2026-02-01')
    lier_bien_syndic('ui_bien_complete', s, '2026-01-01')
    lier_bien_syndic('ui_bien_complete', s, '2026-02-01')
    return {'gestionnaire': g, 'syndic': s, 'fournisseur': f, 'autre': autre, 'contrat': contrat}

def page(client, url, interne=True):
    p = urlsplit(url)
    query = {k: v[-1] for k, v in parse_qs(p.query).items()}
    if interne:
        query['carte_interne'] = '1'
    response = client.get(p.path, query_string=query)
    assert response.status_code == 200, response.get_data(as_text=True)[:1500]
    return BeautifulSoup(response.get_data(as_text=True), 'html.parser')

def dump(path):
    with sqlite3.connect(path) as db:
        return '\n'.join(db.iterdump())

@pytest.mark.parametrize('entite,module', [('gestionnaire', 'gestionnaires'), ('syndic', 'syndics'), ('fournisseur', 'fournisseurs'), ('contrat', 'fournisseurs/contrats')])
def test_fiche_parite_champs_actions_et_refus_euros(app_test, db_test, tiers, entite, module):
    url = f'/{module}/{tiers[entite]}/modifier'
    edition = page(app_test, url)
    lecture = page(app_test, url + '?vue_fiche=lecture')
    assert lecture.select_one('[data-fiche-contexte]')
    assert lecture.select_one('details[data-fiche-edition]')
    assert not edition.select_one('details[data-fiche-edition]')
    def controles(doc):
        cible = doc.select_one(f'form[data-carte-formulaire="{entite}:enregistrer:{tiers[entite]}"]')
        assert cible and urlsplit(cible['action']).path == url
        assert cible.select_one('[name=csrf_token]')
        return Counter((c.name, c.get('name'), c.get('type'), c.get('form'), c.has_attr('required'), c.has_attr('disabled')) for c in cible.select('input[name],select[name],textarea[name],button[name]') if c.get('name') not in {'carte_interne', 'carte_actualiser', 'carte_etat', 'carte_noeud', 'origine'})
    assert controles(lecture) == controles(edition)
    assert controles(page(app_test, url, False)) == controles(edition)
    champ = 'objet' if entite == 'contrat' else 'nom'
    data = form(str(edition), champ)['data']
    data[champ] = ''
    montant = {'contrat': 'montant_annuel_cents', 'syndic': 'honoraires_syndic_annuel_centimes'}.get(entite, 'forfait_honoraires_centimes')
    if entite in ('contrat', 'gestionnaire', 'syndic'):
        data[montant] = '90.75'
    avant = dump(db_test)
    response = app_test.post(url + '?vue_fiche=lecture', data=data)
    assert response.status_code == 200
    body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    refused = body.select_one('[data-carte-etat-saisie="refus"]')
    assert refused['data-carte-formulaire'] == f'{entite}:enregistrer:{tiers[entite]}'
    assert urlsplit(refused['action']).path == url
    assert not body.select_one('details[data-fiche-edition]')
    if body.select_one(f'[name="{montant}"]'):
        assert body.select_one(f'[name="{montant}"]')['value'] == '90.75'
    assert dump(db_test) == avant
    data[champ] = 'VC06 Correction validée'
    assert app_test.post(url, data=data).status_code == 302
    with sqlite3.connect(db_test) as db:
        table = 'contrats_fournisseurs' if entite == 'contrat' else module
        assert db.execute(f'SELECT {champ} FROM {table} WHERE id_{entite}=?', (tiers[entite],)).fetchone()[0] == data[champ]
        if entite != 'fournisseur':
            assert db.execute(f'SELECT {montant} FROM {table} WHERE id_{entite}=?', (tiers[entite],)).fetchone()[0] == 9075

def test_contrats_scope_fournisseur_et_repertoire_global_volontaire(app_test, db_test, tiers):
    doc = page(app_test, '/fournisseurs?id_fournisseur=' + tiers['fournisseur'])
    tables = doc.select('table')
    assert 'Contrat cible' in tables[0].get_text()
    assert 'Contrat témoin' not in tables[0].get_text()
    global_section = next(d for d in doc.select('details') if 'Répertoire global' in d.select_one('summary').get_text())
    assert not global_section.has_attr('open')
    assert 'VC06 Témoin global' in global_section.get_text()
    assert doc.select_one('[name="id_fournisseur"]')['value'] == tiers['fournisseur']
    link = next(a['href'] for a in doc.select('a[href]') if '/fournisseurs/contrats/ajouter' in a['href'])
    creation = page(app_test, link)
    assert creation.select_one('[name="id_fournisseur"] option[selected]')['value'] == tiers['fournisseur']
    assert app_test.get('/fournisseurs?id_fournisseur=ABSENT&carte_interne=1').status_code == 404
    with sqlite3.connect(db_test) as db:
        db.execute('UPDATE fournisseurs SET archive=1 WHERE id_fournisseur=?', (tiers['fournisseur'],))
    assert 'Contrats de VC06 Fournisseur' in page(app_test, '/fournisseurs?id_fournisseur=' + tiers['fournisseur']).get_text()
    historique = page(app_test, '/fournisseurs/contrats/' + tiers['contrat'] + '/modifier')
    option = historique.select_one('[name=id_fournisseur] option[selected]')
    assert option['value'] == tiers['fournisseur'] and 'archivé' in option.get_text()

@pytest.mark.parametrize('module,entite,debut', [('gestionnaires', 'gestionnaire', 'date_debut_mandat'), ('syndics', 'syndic', 'date_debut')])
def test_mandats_deux_periodes_cles_reelles_et_refus_sans_effet(app_test, db_test, tiers, tmp_path, module, entite, debut):
    ident = tiers[entite]
    doc = page(app_test, f'/{module}/{ident}')
    selection = doc.select_one('select[name="id_bien_select"]')
    formulaire = selection.find_parent('form')
    action_script = selection['onchange']
    programme = """const cfg=JSON.parse(process.argv[1]);
const f={dataset:{urlTemplate:cfg.template},action:'#',querySelector:()=>({value:cfg.tier})};
global.document={getElementById:()=>f}; const changer=new Function(cfg.code);
changer.call({value:'ui_bien_bank'}); const rempli={action:f.action,cle:f.dataset.carteFormulaire};
changer.call({value:''}); console.log(JSON.stringify({rempli,vide:f.dataset.carteFormulaire}));""".replace('\n+', '\n')
    resultat_js = subprocess.run(['node', '-e', programme, json.dumps({'template': formulaire['data-url-template'], 'tier': ident, 'code': action_script})], check=True, capture_output=True, text=True)
    resultat = json.loads(resultat_js.stdout)
    assert urlsplit(resultat['rempli']['action']).path == f'/biens/ui_bien_bank/{module}/lier'
    assert resultat['rempli']['cle'] == f'mandat:{entite}:lier:ui_bien_bank'
    assert resultat['vide'] == f'mandat:{entite}:lier:choisir-bien:{ident}'
    mandats = doc.select('form[action*="/delier"]')
    keys = [f['data-carte-formulaire'] for f in mandats]
    assert len(keys) == len(set(keys)) == 2
    assert any(k.endswith(':2026-01-01') for k in keys)
    assert any(k.endswith(':2026-02-01') for k in keys)
    bien = page(app_test, '/biens/ui_bien_complete/modifier')
    selected = bien.select_one(f'form[action*="/{module}/"][action*="/delier"]')
    assert selected['data-carte-formulaire'] in keys
    source = page(app_test, '/biens/ui_bien_bank/modifier')
    ajouter = source.select_one(f'form[action*="/{module}/lier"]')
    cle = ajouter['data-carte-formulaire']
    token = source.select_one('[name="csrf_token"]')['value']
    data = {'csrf_token': token, 'carte_interne': '1', 'id_' + entite: ident, debut: ''}
    avant = dump(db_test)
    response = app_test.post(f'/biens/ui_bien_bank/{module}/lier', data=data)
    assert response.status_code == 422
    assert response.get_json()['carte_refus']['formulaire'] == cle
    assert response.get_json()['carte_refus']['action'] == f'/biens/ui_bien_bank/{module}/lier'
    assert dump(db_test) == avant
    (tmp_path / 'avant_refus.sql').write_text(avant, encoding='utf-8')
    (tmp_path / 'apres_refus.sql').write_text(dump(db_test), encoding='utf-8')

    data.update(retour=entite + '_detail', **{debut: '2025-01-01'})
    response = app_test.post(f'/biens/ui_bien_bank/{module}/lier', data=data)
    assert response.status_code == 422 and response.get_json()['carte_refus']['formulaire'] == cle
    assert dump(db_test) == avant
    data[debut] = '2026-03-01'
    assert app_test.post(f'/biens/ui_bien_bank/{module}/lier', data=data).status_code == 302
    table = 'bien_' + module
    with sqlite3.connect(db_test) as db:
        assert db.execute(f'SELECT COUNT(*) FROM {table} WHERE id_bien=? AND id_{entite}=?', ('ui_bien_bank', ident)).fetchone()[0] == 1
        assert db.execute(f'SELECT COUNT(*) FROM {table} WHERE id_bien=? AND id_{entite}=?', ('ui_bien_complete', ident)).fetchone()[0] == 2

@pytest.mark.parametrize('module,entite', [('gestionnaires', 'gestionnaire'), ('syndics', 'syndic')])
def test_suppression_refusee_meme_identite_liste_detail(app_test, db_test, tiers, module, entite):
    ident = tiers[entite]
    doc = page(app_test, f'/{module}/{ident}')
    liste = page(app_test, '/' + module)
    key = f'{entite}:supprimer:{ident}'
    assert doc.select_one(f'[data-carte-formulaire="{key}"]')
    assert liste.select_one(f'[data-carte-formulaire="{key}"]')
    avant = dump(db_test)
    response = app_test.post(f'/{module}/{ident}/supprimer', data={'csrf_token': doc.select_one('[name="csrf_token"]')['value'], 'carte_interne': '1'})
    assert response.status_code == 422
    assert response.get_json()['carte_refus']['formulaire'] == key
    assert dump(db_test) == avant

def test_erreur_apres_effet_ne_redevient_pas_refus(app_test, db_test, tiers, monkeypatch):
    import routes.gestionnaires as route
    operation = route.update_gestionnaire
    def erreur_apres(*args, **kwargs):
        operation(*args, **kwargs)
        raise sqlite3.OperationalError('Panne fictive après UPDATE')
    monkeypatch.setattr(route, 'update_gestionnaire', erreur_apres)
    url = '/gestionnaires/' + tiers['gestionnaire'] + '/modifier'
    doc = page(app_test, url)
    data = form(str(doc), 'nom')['data']
    data['nom'] = 'VC06 réellement enregistré'
    response = app_test.post(url, data=data)
    assert response.status_code == 500
    contrat = response.get_json()['carte_verification']
    assert contrat['etat'] == 'a_verifier'
    assert contrat['formulaire'] == 'gestionnaire:enregistrer:' + tiers['gestionnaire']
    assert contrat['action'] == url and urlsplit(contrat['verification']['url']).path == url
    with sqlite3.connect(db_test) as db:
        assert db.execute('SELECT nom FROM gestionnaires WHERE id_gestionnaire=?', (tiers['gestionnaire'],)).fetchone()[0] == data['nom']

@pytest.mark.parametrize('module,entite,debut', [('gestionnaires', 'gestionnaire', 'date_debut_mandat'), ('syndics', 'syndic', 'date_debut')])
def test_mandat_null_explicite_sans_periode_arbitraire(app_test, db_test, tiers, module, entite, debut):
    with sqlite3.connect(db_test) as db:
        for _ in range(2):
            db.execute(f'INSERT INTO bien_{module}(id_bien,id_{entite},{debut}) VALUES (?,?,NULL)', ('ui_bien_bank', tiers[entite]))
    doc = page(app_test, f'/{module}/{tiers[entite]}')
    assert len(doc.select('[data-mandat-incomplet]')) == 2
    assert 'ui_bien_bank' in str(doc)
    assert not doc.select(f'form[action*="/biens/ui_bien_bank/{module}/"][action*="/delier"]')
    avant = dump(db_test)
    response = app_test.post(f'/biens/ui_bien_bank/{module}/{tiers[entite]}/delier', data={
        'csrf_token': doc.select_one('[name=csrf_token]')['value'], 'carte_interne': '1', debut: 'None'})
    assert response.status_code == 422
    assert response.get_json()['carte_refus']['formulaire'] == f"mandat:{entite}:delier:ui_bien_bank:{tiers[entite]}:"
    assert dump(db_test) == avant

@pytest.mark.parametrize('module,entite,debut', [('gestionnaires', 'gestionnaire', 'date_debut_mandat'), ('syndics', 'syndic', 'date_debut')])
def test_date_egale_ne_remplace_pas_mandat(app_test, db_test, tiers, module, entite, debut):
    doc = page(app_test, f'/{module}/{tiers[entite]}')
    avant = dump(db_test)
    response = app_test.post(f'/biens/ui_bien_complete/{module}/lier', data={
        'csrf_token': doc.select_one('[name=csrf_token]')['value'], 'carte_interne': '1',
        'id_' + entite: tiers[entite], debut: '2026-01-01', 'retour': entite + '_detail'})
    assert response.status_code == 422
    assert dump(db_test) == avant

def test_changement_fournisseur_contrat_reel_et_gardes(app_test, db_test, tiers):
    url = '/fournisseurs/contrats/' + tiers['contrat'] + '/modifier'
    doc = page(app_test, url)
    data = form(str(doc), 'objet')['data']
    with sqlite3.connect(db_test) as db:
        temoins = db.execute('SELECT * FROM contrats_fournisseurs WHERE id_contrat != ?', (tiers['contrat'],)).fetchall()
    data['id_fournisseur'] = tiers['autre']
    assert app_test.post(url, data=data).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute('SELECT id_fournisseur FROM contrats_fournisseurs WHERE id_contrat=?', (tiers['contrat'],)).fetchone()[0] == tiers['autre']
        assert db.execute('SELECT * FROM contrats_fournisseurs WHERE id_contrat != ?', (tiers['contrat'],)).fetchall() == temoins
    for valeur in ('ABSENT', ''):
        data['id_fournisseur'] = valeur
        avant = dump(db_test)
        response = app_test.post(url, data=data)
        assert response.status_code == 200
        assert BeautifulSoup(response.get_data(as_text=True), 'html.parser').select_one('[data-carte-etat-saisie="refus"]')
        assert dump(db_test) == avant
    data.pop('id_fournisseur')
    assert app_test.post(url, data=data).status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute('SELECT id_fournisseur FROM contrats_fournisseurs WHERE id_contrat=?', (tiers['contrat'],)).fetchone()[0] == tiers['autre']
        assert db.execute('SELECT * FROM contrats_fournisseurs WHERE id_contrat != ?', (tiers['contrat'],)).fetchall() == temoins

def test_meme_date_deux_gestionnaires_sans_choix_nouveau(app_test, db_test, tiers):
    from db.gestionnaires import insert_gestionnaire, lier_bien_gestionnaire
    autre = insert_gestionnaire({'nom': 'VC06 Autre gestionnaire même date'})
    lier_bien_gestionnaire('ui_bien_complete', autre, '2026-02-01')
    avant = dump(db_test)
    cles = set()
    for ident in (tiers['gestionnaire'], autre):
        doc = page(app_test, '/gestionnaires/' + ident)
        cles.update(f['data-carte-formulaire'] for f in doc.select('form[action*="/delier"]'))
    bien = page(app_test, '/biens/ui_bien_complete/modifier')
    cle_actuelle = bien.select_one('form[action*="/gestionnaires/"][action*="/delier"]')['data-carte-formulaire']
    assert cle_actuelle in cles
    assert len(cles) == 3
    assert dump(db_test) == avant

@pytest.mark.parametrize('module,entite,debut,fin', [('gestionnaires', 'gestionnaire', 'date_debut_mandat', 'date_fin_mandat'), ('syndics', 'syndic', 'date_debut', 'date_fin')])
def test_resiliation_cible_seule_periode_et_garde_historique(app_test, db_test, tiers, module, entite, debut, fin):
    ident = tiers[entite]
    doc = page(app_test, f'/{module}/{ident}')
    cle = f'mandat:{entite}:delier:ui_bien_complete:{ident}:2026-01-01'
    formulaire = doc.select_one(f'[data-carte-formulaire="{cle}"]')
    with sqlite3.connect(db_test) as db:
        temoin = db.execute(f'SELECT * FROM bien_{module} WHERE id_bien=? AND id_{entite}=? AND {debut}=?', ('ui_bien_complete', ident, '2026-02-01')).fetchone()
    response = app_test.post(formulaire['action'], data={
        'csrf_token': formulaire.select_one('[name=csrf_token]')['value'], 'carte_interne': '1', debut: '2026-01-01'})
    assert response.status_code == 302
    assert urlsplit(response.location).path == '/biens/ui_bien_complete/modifier'
    with sqlite3.connect(db_test) as db:
        assert db.execute(f'SELECT {fin} FROM bien_{module} WHERE id_bien=? AND id_{entite}=? AND {debut}=?', ('ui_bien_complete', ident, '2026-01-01')).fetchone()[0]
        assert db.execute(f'SELECT * FROM bien_{module} WHERE id_bien=? AND id_{entite}=? AND {debut}=?', ('ui_bien_complete', ident, '2026-02-01')).fetchone() == temoin
        assert db.execute(f'SELECT COUNT(*) FROM bien_{module} WHERE id_bien=? AND id_{entite}=?', ('ui_bien_complete', ident)).fetchone()[0] == 2
