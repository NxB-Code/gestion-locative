"""Documentation retirée de la version publique."""
from threading import Thread

import pytest
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from tests.test_v11_reste_depot import BILAN, _partir

REVENUE = 30_000

@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True)
        yield navigateur
        navigateur.close()

@pytest.fixture
def page(app_test, db_test, browser):
    _partir(app_test, db_test, regul=7699)
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    origine = f'http://127.0.0.1:{serveur.server_port}'
    fil = Thread(target=serveur.serve_forever, daemon=True)
    fil.start()

    onglet = browser.new_page(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
    externes, erreurs = [], []

    def servir(route):
        if route.request.url.startswith(origine + '/'):
            route.continue_()
        else:
            externes.append(route.request.url)
            route.abort()
    onglet.context.route('**/*', servir)
    onglet.on('pageerror', lambda e: erreurs.append(str(e)))
    try:
        onglet.goto(origine + BILAN)
        yield onglet
    finally:
        onglet.close()
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)
    assert not externes and not erreurs, (externes, erreurs)

def test_noter_puis_retirer_au_clavier_puis_a_la_souris(page):
    synthese = page.get_by_test_id('solde-synthese')
    noter = page.get_by_role('button', name='Noter le virement du reste')
    retirer = page.get_by_role('button', name='Retirer')
    expect(synthese).to_contain_text('83,01')

    somme = page.locator('#montant_virement_reste')
    somme.focus()
    page.keyboard.press('Control+A')
    page.keyboard.type('83,01')
    page.keyboard.press('Enter')
    expect(synthese).to_contain_text('Compte soldé', timeout=REVENUE)
    page.wait_for_load_state()
    confirmer = page.locator('#confirmation-page-modale [data-confirmation-ok]')
    retirer.focus()
    page.keyboard.press('Enter')

    page.wait_for_function("document.activeElement && document.activeElement.hasAttribute('data-confirmation-annuler')")
    confirmer.focus()
    page.keyboard.press('Enter')
    expect(synthese).to_contain_text('83,01', timeout=REVENUE)

    expect(somme).to_have_value('83,01')
    noter.click()
    expect(synthese).to_contain_text('Compte soldé', timeout=REVENUE)
    page.wait_for_load_state()
    retirer.click()
    confirmer.click()
    expect(synthese).to_contain_text('83,01', timeout=REVENUE)
