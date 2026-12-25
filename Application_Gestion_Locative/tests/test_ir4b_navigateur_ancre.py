"""Documentation retirée de la version publique."""
import re
from threading import Thread

import pytest

pytest.importorskip('playwright.sync_api')

from bs4 import BeautifulSoup  # noqa: E402

from tests.ir4_outils import N, semer_variante, sql  # noqa: E402
from tests.ir4b_outils import semer_s_ir4b  # noqa: E402
from tests.test_ir4b_ecran import ROUTES, _alertes, _creer, _formulaire_creation, _geste, _suivre  # noqa: E402
from tests.test_ir4b_navigation_unifiee import _empreinte, _nav, _page, _semer_complet, _succes  # noqa: E402
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

DEPARTS = ['', '#autre-ancre', '#fiscal-2072-cles']
CREATION = 'form[data-testid="fiscal-2072-cle-creation"]'
LIGNE = 'tr[data-testid="fiscal-2072-cle"]'
MESSAGES_JS = "() => Array.from(document.querySelectorAll('.alert.alert-dismissible')).map(a => a.innerText.trim())"

@pytest.fixture
def page_2072(app_test, browser):
    from werkzeug.serving import make_server
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    origine = f'http://127.0.0.1:{serveur.server_port}'
    thread = Thread(target=serveur.serve_forever, daemon=True)
    thread.start()
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    erreurs, externes = [], []
    page.on('pageerror', lambda erreur: erreurs.append(str(erreur)))
    page.on('dialog', lambda dialogue: dialogue.accept())

    def servir(route):
        if not route.request.url.startswith(origine + '/'):
            externes.append(route.request.url)
            route.abort()
        else:
            route.continue_()
    page.context.route('**/*', servir)
    try:
        yield page, origine
    finally:
        page.close()
        serveur.shutdown()
        serveur.server_close()
        thread.join(timeout=5)
    assert not erreurs, erreurs
    assert not externes, externes

def _semer(app_test, db_test, archivee=False):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    _suivre(app_test, _creer(app_test, 'Moitié', 'Une note', B2='50', LOG='50'))
    if archivee:
        assert _geste(app_test, _page(app_test), 'Moitié', 'archiver').status_code == 302

def _aller(page, origine, ancre):
    """Documentation retirée de la version publique."""
    page.goto(f'{origine}{ROUTES}?annee={N}{ancre}', wait_until='networkidle')
    page.evaluate("() => { window.__avant_geste = 1; }")

def _verifier_recharge(page, message):
    """Documentation retirée de la version publique."""
    page.wait_for_url(lambda adresse: '&maj=' in adresse, wait_until='load', timeout=60000)
    page.wait_for_function("(m) => Array.from(document.querySelectorAll('.alert.alert-dismissible')).some(a => a.innerText.includes(m))",
                           arg=message, timeout=15000)
    page.wait_for_load_state('networkidle')
    assert page.evaluate("() => window.__avant_geste === undefined"), "la page n'a pas été rechargée"
    assert len([m for m in page.evaluate(MESSAGES_JS) if message in m]) == 1
    assert '&maj=' in page.url and '#' in page.url

@pytest.mark.parametrize('ancre', DEPARTS)
def test_2d12_creer_une_cle_recharge_la_page(app_test, db_test, page_2072, ancre):
    page, origine = page_2072
    _semer(app_test, db_test)
    _aller(page, origine, ancre)
    page.fill(f'{CREATION} input[name="nom"]', 'Tiers')
    page.fill(f'{CREATION} input[name="part_B2"]', '40')
    page.fill(f'{CREATION} input[name="part_LOG"]', '60')
    page.click(f'{CREATION} button[type="submit"]')
    _verifier_recharge(page, 'Clé enregistrée.')
    assert page.locator(LIGNE).count() == 2
    assert sql(db_test, "SELECT COUNT(*) FROM cles_repartition")[0][0] == 2

@pytest.mark.parametrize('ancre', DEPARTS)
def test_2d12_renommer_une_cle_recharge_la_page(app_test, db_test, page_2072, ancre):
    page, origine = page_2072
    _semer(app_test, db_test)
    _aller(page, origine, ancre)
    page.fill(f'{LIGNE} form[data-testid="fiscal-2072-cle-renommer"] input[name="nom"]', 'Moitié 2')
    page.click(f'{LIGNE} form[data-testid="fiscal-2072-cle-renommer"] button[type="submit"]')
    _verifier_recharge(page, 'Clé modifiée.')
    assert sql(db_test, "SELECT nom FROM cles_repartition") == [('Moitié 2',)]

@pytest.mark.parametrize('ancre', DEPARTS)
def test_2d12_archiver_une_cle_recharge_la_page(app_test, db_test, page_2072, ancre):
    page, origine = page_2072
    _semer(app_test, db_test)
    _aller(page, origine, ancre)
    page.click(f'{LIGNE} form[data-testid="fiscal-2072-cle-archiver"] button[type="submit"]')
    _verifier_recharge(page, 'Clé archivée.')
    assert page.locator(f'{LIGNE}[data-archive="1"]').count() == 1

@pytest.mark.parametrize('ancre', DEPARTS)
def test_2d12_reactiver_une_cle_recharge_la_page(app_test, db_test, page_2072, ancre):
    page, origine = page_2072
    _semer(app_test, db_test, archivee=True)
    _aller(page, origine, ancre)
    assert page.locator(f'{LIGNE}[data-archive="1"]').count() == 1
    page.click(f'{LIGNE} form[data-testid="fiscal-2072-cle-reactiver"] button[type="submit"]')
    _verifier_recharge(page, 'Clé réactivée.')
    assert page.locator(f'{LIGNE}[data-archive="0"]').count() == 1

@pytest.mark.parametrize('ancre', DEPARTS)
def test_2d12_choisir_la_cle_d_une_charge_recharge_la_page(app_test, db_test, page_2072, ancre):
    page, origine = page_2072
    _semer(app_test, db_test)
    _aller(page, origine, ancre)
    formulaire = 'tr[data-testid="fiscal-2072-charge"][data-id="D-TF-COM"] form[data-testid="fiscal-2072-charge-menu"]'
    page.select_option(f'{formulaire} select[name="id_cle"]', label='Moitié')
    page.click(f'{formulaire} button[type="submit"]')
    _verifier_recharge(page, 'Répartition de la charge mise à jour.')
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles")[0][0] == 1
    assert page.locator(f'{formulaire} select[name="id_cle"] option[selected]').inner_text().startswith('Moitié')

@pytest.mark.parametrize('ancre', DEPARTS)
def test_2d12_repondre_sur_un_immeuble_vide_recharge_la_page(app_test, db_test, page_2072, ancre):
    page, origine = page_2072
    _semer(app_test, db_test)
    _aller(page, origine, ancre)
    formulaire = 'form[data-testid="fiscal-2072-immeuble-geste"][data-offre="non_offert"]:has(input[name="id_bien"][value="APV"])'
    page.click(f'{formulaire} button[type="submit"]')
    _verifier_recharge(page, 'Réponse enregistrée.')

def test_2d12_dupliquer_n_est_pas_touche(app_test, db_test, page_2072):
    """Documentation retirée de la version publique."""
    page, origine = page_2072
    _semer(app_test, db_test)
    _aller(page, origine, '')
    assert 'maj=' not in page.get_attribute('a[data-testid="fiscal-2072-cle-dupliquer"]', 'href')
    page.click('a[data-testid="fiscal-2072-cle-dupliquer"]')
    page.wait_for_url('**dupliquer=**', timeout=60000)
    page.fill(f'{CREATION} input[name="nom"]', 'Moitié bis')
    page.click(f'{CREATION} button[type="submit"]')
    page.wait_for_url(lambda adresse: 'dupliquer=' not in adresse, wait_until='load', timeout=60000)
    page.wait_for_function("() => document.querySelectorAll('tr[data-testid=\"fiscal-2072-cle\"]').length === 2", timeout=15000)
    assert 'dupliquer=' not in page.url and '&maj=' in page.url
    assert len([m for m in page.evaluate(MESSAGES_JS) if 'Clé enregistrée.' in m]) == 1

def test_2d12_le_get_du_jeton_n_ecrit_rien_et_le_message_n_est_affiche_qu_une_fois(app_test, db_test):
    """Documentation retirée de la version publique."""
    soupe = _semer_complet(db_test, app_test)
    creation = _formulaire_creation(soupe)
    corps = _succes(_nav(app_test, creation, nom='Tiers', part_B2='40', part_LOG='60'), creation, f'{ROUTES}?annee={N}#fiscal-2072-cles')
    destination = corps['destination']
    assert re.search(r'\?annee=%s&maj=[0-9a-f]{8}#fiscal-2072-cles$' % N, destination), destination
    avant = _empreinte(db_test)
    premier = app_test.get(destination)
    assert 'Clé enregistrée.' in _alertes(premier.get_data(as_text=True))
    assert _empreinte(db_test) == avant
    sans_jeton = app_test.get(f'{ROUTES}?annee={N}')
    assert _alertes(sans_jeton.get_data(as_text=True)) == []
    deuxieme = app_test.get(destination)
    assert _alertes(deuxieme.get_data(as_text=True)) == [] and _empreinte(db_test) == avant
    jeton_csrf = re.compile(r'(<input\b[^>]*\bname="csrf_token"[^>]*\bvalue=")[^"]*(")')
    lignes = lambda r: [jeton_csrf.sub(r'\1CSRF\2', str(t)) for t in BeautifulSoup(r.get_data(as_text=True), 'html.parser').select(LIGNE)]
    assert lignes(sans_jeton) and lignes(sans_jeton) == lignes(deuxieme)
    autre = _nav(app_test, creation, nom='Tiers 2', part_B2='10', part_LOG='90').get_json()['destination']
    assert autre != destination
