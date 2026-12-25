"""Documentation retirée de la version publique."""
from urllib.parse import urlsplit

import pytest

pytest.importorskip('playwright.sync_api')

from db.loyers import generer_flux_mensuels  # noqa: E402
from tests.test_ca1_1_quittances_ventilation import LOC, _seed  # noqa: E402
from tests.test_chasse_d1_ajout_rattachements import _sql  # noqa: E402
from tests.test_document_case_navigateur import FORME, _envoyer, _ouvrir  # noqa: E402
from tests.test_ir4b_navigateur import page_2072  # noqa: E402,F401  (serveur local et page)
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

ID = f'Q-2026-12-{LOC}'
FILTRE = 'societe=soc_ca11'

DATE_LOINTAINE = '2026-01-10'
AVERTISSEMENT = 'Attention : ce paiement est daté du 10/01/2026, plus de trois mois avant le loyer de décembre 2026'

@pytest.fixture
def loyer(db_test, monkeypatch):
    _seed(db_test)
    generer_flux_mensuels('2026-12')

    monkeypatch.setattr('db.journal_clotures.aujourdhui_defaut', lambda: '2026-12-31')

def _aller(page, url):
    page.goto(url, wait_until='networkidle')

def _attendre_le_filtre(page):
    page.wait_for_url(lambda adresse: FILTRE in adresse, timeout=15000)
    page.wait_for_load_state('networkidle')

def _message(page, texte):
    """Documentation retirée de la version publique."""
    page.wait_for_load_state('networkidle')
    page.locator('.alert-dismissible', has_text=texte).first.wait_for(state='visible', timeout=3000)

def _memoire(page):
    return page.evaluate("() => JSON.parse(localStorage.getItem('filtres_/flux') || 'null')")

def _rester(page, adresse):
    """Documentation retirée de la version publique."""
    _aller(page, adresse)
    page.wait_for_timeout(500)
    page.wait_for_load_state('networkidle')
    assert page.url == adresse

def _ouvrir_la_liste(page, origine, arrivee):
    """Documentation retirée de la version publique."""
    _rester(page, origine + ('/flux?nav_retour=menu' if arrivee == 'menu' else '/flux'))
    page.evaluate("() => localStorage.setItem('filtres_/flux', JSON.stringify({societe: 'soc_ca11'}))")
    assert _memoire(page) == {'societe': 'soc_ca11'}

def _payer_par_detail_paiements(page):
    page.locator('a[aria-label="Détail paiements"]:visible').first.click()
    page.wait_for_url(lambda adresse: urlsplit(adresse).path == f'/flux/{ID}/paiement', timeout=15000)
    page.wait_for_load_state('networkidle')
    page.fill('#montant', '646.31')
    page.fill('#date_paiement', DATE_LOINTAINE)
    page.click('form[data-nav-formulaire^="flux_paiement-"] button[type=submit]')
    page.wait_for_url(lambda adresse: urlsplit(adresse).path == '/flux', timeout=60000)

def _payer_par_marquer_paye(page):
    forme = page.locator('form[action*="/marquer_paye"]:visible').first
    forme.locator('input[name=date_encaissement]').fill(DATE_LOINTAINE)
    forme.locator('button').click()
    page.wait_for_selector('#confirmation-page-modale.show', state='visible')
    page.wait_for_function("document.activeElement && document.activeElement.hasAttribute('data-confirmation-annuler')")
    with page.expect_navigation(wait_until='networkidle', timeout=60000):
        page.click('[data-confirmation-ok]')

@pytest.mark.parametrize('arrivee', ['menu', 'nue'])
@pytest.mark.parametrize('payer', [_payer_par_detail_paiements, _payer_par_marquer_paye],
                         ids=['detail_paiements', 'marquer_paye'])
def test_l_avertissement_de_date_se_lit_apres_la_redirection(loyer, db_test, page_2072, payer, arrivee):  # noqa: F811
    page, origine = page_2072
    _ouvrir_la_liste(page, origine, arrivee)
    payer(page)
    page.wait_for_load_state('networkidle')
    page.wait_for_timeout(1000)
    page.wait_for_load_state('networkidle')
    _message(page, AVERTISSEMENT)
    assert urlsplit(page.url).path == '/flux' and FILTRE not in page.url
    assert _sql(db_test, "SELECT date_encaissement FROM flux_financiers WHERE id_transaction=?", (ID,)) == [(DATE_LOINTAINE,)]
    _aller(page, origine + '/flux')
    _attendre_le_filtre(page)

def test_une_page_qui_porte_un_message_ne_se_recharge_pas(loyer, page_2072):  # noqa: F811
    page, origine = page_2072
    _aller(page, origine + '/flux?' + FILTRE)
    _aller(page, origine + f'/flux/{ID}/modifier')
    page.click('form[data-nav-formulaire^="flux_form-"] button.btn-primary[type=submit]')
    page.wait_for_url(lambda adresse: urlsplit(adresse).path == '/flux', timeout=60000)
    _message(page, 'Paiement mis à jour.')
    assert urlsplit(page.url).query == ''
    _aller(page, origine + '/flux')
    _attendre_le_filtre(page)

def test_apres_un_document_ajoute_le_message_se_lit(db_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _aller(page, origine + '/documents?mode=tous')
    _ouvrir(page, origine + '/documents/ajouter')
    page.select_option(f'{FORME} [name=type_document]', 'Autre')
    assert _envoyer(page) == 200
    page.wait_for_url(lambda adresse: urlsplit(adresse).path != '/documents/ajouter', timeout=60000)
    _message(page, 'Document enregistré.')

def test_page_seule_ne_efface_pas_et_reinitialiser_efface(loyer, page_2072):  # noqa: F811
    page, origine = page_2072
    _aller(page, origine + '/flux?' + FILTRE)
    _rester(page, origine + '/flux?page=1')
    assert _memoire(page) == {'societe': 'soc_ca11'}
    _aller(page, origine + '/flux')
    _attendre_le_filtre(page)
    page.click('details.gl-filtres > summary')
    page.locator('a[data-reset-filters]:visible').first.click()
    page.wait_for_url(lambda adresse: FILTRE not in adresse, timeout=15000)
    page.wait_for_load_state('networkidle')
    _aller(page, origine + '/flux')
    assert FILTRE not in page.url

def test_ouverte_par_le_menu_la_liste_est_entiere_et_le_reste_apres_un_message(loyer, page_2072):  # noqa: F811
    """Documentation retirée de la version publique."""
    page, origine = page_2072
    _aller(page, origine + '/flux?' + FILTRE)
    assert _memoire(page) == {'societe': 'soc_ca11'}
    _rester(page, origine + '/flux?nav_retour=menu')
    assert _memoire(page) is None
    _rester(page, origine + '/flux')
    page.evaluate("() => localStorage.setItem('filtres_/flux', JSON.stringify({societe: 'soc_ca11'}))")
    page.route('**/flux?nav_retour=message', lambda route: route.fulfill(
        response=(reponse := route.fetch()), body=reponse.text().replace('</head>', '</head><div id="messages-flash"></div>', 1)))
    _rester(page, origine + '/flux?nav_retour=message')
    assert _memoire(page) == {'societe': 'soc_ca11'}

def test_un_ancien_filtre_avec_nav_retour_n_est_plus_remis(loyer, page_2072):  # noqa: F811
    page, origine = page_2072
    _aller(page, origine + '/flux')
    page.evaluate("() => localStorage.setItem('filtres_/flux', JSON.stringify({nav_retour: 'ancien'}))")
    _aller(page, origine + '/flux')
    page.wait_for_timeout(500)
    assert page.url == origine + '/flux'
