"""Documentation retirée de la version publique."""
from io import BytesIO
from pathlib import Path
import pytest

@pytest.fixture(autouse=True)
def _import_acemoney_allume(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.dashboard.ACEMONEY_OUVERT', True)

HEADERS = {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'transversal-fixture'}

def test_accueil_unique(app_test):
    with app_test.session_transaction() as session:
        session['navigation_classique'] = True
    response = app_test.get('/')
    assert '/portefeuille' in response.location

@pytest.mark.parametrize('url,data', [
    ('/comptabilite/socle/inconnue/initialiser-2026', {}),
    ('/fiscal/2072/inconnue/reintegration', {'annee': '2026'}),
    ('/import', {'excel_action': 'confirm', 'excel_preview_token': 'faux'}),
    ('/import/qif', {'qif_action': 'confirm', 'qif_preview_token': 'faux'}),
    ('/import/acemoney', {'acemoney_action': 'confirm', 'acemoney_preview_token': 'faux'}),
    ('/textes_juridiques/ajouter', {'id_texte': '!!!'}),
    ('/textes_juridiques/initialiser-articles', {}),
])
def test_refus_avant_effet(app_test, url, data):
    response = app_test.post(url, data={**data, 'nav_formulaire': 'fixture'}, headers=HEADERS)
    assert response.status_code == 422
    assert response.json['etat'] == 'refus'
    assert response.json['formulaire'] == 'fixture'
    assert response.json['requete'] == 'transversal-fixture'

def test_texte_succes_retour_signe(app_test):
    from services.navigation_unifiee import signer_retour
    with app_test.application.test_request_context('/'):
        token = signer_retour('/textes_juridiques?q=preuve&page=2')
    response = app_test.post('/textes_juridiques/ajouter', headers=HEADERS, data={
        'id_texte': 'QA-NAV-TEXTE', 'titre': 'Texte fictif', 'reference': 'Référence QA',
        'nav_retour': token,
    })
    assert response.status_code == 200
    assert response.json['etat'] == 'succes'
    assert response.json['destination'] == '/textes_juridiques?q=preuve&page=2'

def test_texte_effet_possible(app_test, monkeypatch):
    import routes.juridique as route
    def erreur(*args, **kwargs):
        raise RuntimeError('Effet simulé, résultat inconnu')
    monkeypatch.setattr(route, 'upsert_texte_juridique', erreur)
    response = app_test.post('/textes_juridiques/ajouter', headers=HEADERS, data={'id_texte': 'QA-INCERTAIN'})
    assert response.status_code == 500
    assert response.json['etat'] == 'a_verifier'

def test_import_excel_apercu_confirmation_unique(app_test, monkeypatch):
    import importer
    import routes.dashboard as route
    calls = []
    def importer_fixture(path, mode, dry_run):
        assert Path(path).read_bytes() == b'fixture XLSX'
        calls.append(dry_run)
        return {'stats': {}, 'erreurs': {}}
    monkeypatch.setattr(importer, 'importer_excel', importer_fixture)
    monkeypatch.setattr(route, 'enregistrer_rapport_import_generique', lambda *a, **k: 'QA-RAPPORT')
    response = app_test.post('/import', headers=HEADERS, data={'fichier': (BytesIO(b'fixture XLSX'), 'fixture.xlsx')})
    assert response.status_code == 200 and response.json['etat'] == 'succes'
    assert calls == [True]
    assert 'tab=excel' in response.json['destination']
    with app_test.session_transaction() as session:
        preview = dict(session[route.EXCEL_PREVIEW_SESSION_KEY])
    assert Path(preview['tmp_path'] + '.preview.json').is_file()
    page = app_test.get(response.json['destination'])
    assert page.status_code == 200
    assert preview['token'].encode() in page.data
    data = {'excel_action': 'confirm', 'excel_preview_token': preview['token']}
    confirmed = app_test.post('/import', headers=HEADERS, data=data)
    assert confirmed.status_code == 200 and confirmed.json['etat'] == 'succes'
    assert 'QA-RAPPORT' in confirmed.json['destination']
    assert calls == [True, False]
    assert not Path(preview['tmp_path']).exists()
    assert not Path(preview['tmp_path'] + '.preview.json').exists()
    duplicate = app_test.post('/import', headers=HEADERS, data=data)
    assert duplicate.status_code == 422
    assert calls == [True, False]

@pytest.mark.parametrize('url', ['/import', '/indices-irl', '/textes_juridiques', '/comptabilite/socle', '/fiscal', '/tresorerie', '/aujourdhui', '/a-traiter'])
def test_pages_dans_socle_a(app_test, url):
    response = app_test.get(url, follow_redirects=True)
    assert response.status_code == 200
    assert b'layout-unifiee' in response.data
    assert b'<iframe' not in response.data

def test_indices_irl_apercu_selection_et_refus(app_test):
    from bs4 import BeautifulSoup
    missing = app_test.post('/indices-irl/import', headers=HEADERS)
    assert missing.status_code == 422 and missing.json['etat'] == 'refus'
    response = app_test.post('/indices-irl/import', headers=HEADERS, data={
        'fichier_indices': (BytesIO(b'T1-2025;145.00\nT2-2025;146.00'), 'irl.csv')})
    assert response.status_code == 200 and response.json['etat'] == 'succes'
    page = app_test.get(response.json['destination'])
    assert page.status_code == 200
    form = BeautifulSoup(page.data, 'html.parser').select_one('form[data-nav-formulaire="indices-irl-confirmer"]')
    assert form is not None
    data = {item['name']: item.get('value', '') for item in form.select('input[type="hidden"][name]')}
    empty = app_test.post('/indices-irl/import/confirmer', headers=HEADERS, data=data)
    assert empty.status_code == 422
    data['importer'] = 'IRL-T1-2025'
    confirmed = app_test.post('/indices-irl/import/confirmer', headers=HEADERS, data=data)
    assert confirmed.status_code == 200 and confirmed.json['etat'] == 'succes'
    with app_test.session_transaction() as session:
        assert 'nav_irl_apercu' not in session

def test_indices_irl_incertain_ne_suggere_pas_repetition(app_test, monkeypatch):
    import routes.juridique as route
    def erreur(*a, **k):
        raise RuntimeError('Simulation résultat inconnu')
    monkeypatch.setattr(route, 'save_indice_irl', erreur)
    response = app_test.post('/indices-irl', headers=HEADERS, data={
        'trimestre': 'T1', 'annee': '2098', 'valeur': '145', 'variation': '0'})
    assert response.status_code == 500 and response.json['etat'] == 'a_verifier'
