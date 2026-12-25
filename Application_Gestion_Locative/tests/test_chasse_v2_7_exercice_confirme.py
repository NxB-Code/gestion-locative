"""Documentation retirée de la version publique."""
from threading import Thread

import pytest
from playwright.sync_api import sync_playwright

from tests.ec1a_outils import exercice, societe, sql

SOC = 'SOC-V2X'
FORM = f'#formExercice-EX-{SOC}-2026-01-01'
FENETRE = '#modalConfirmerExercice'

@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()

@pytest.fixture
def origine(db_test, app_test):
    societe(db_test, SOC, regime='IS', regime_2026='IS')
    exercice(db_test, '2026-01-01', '2026-12-31', statut='ouvert', id_societe=SOC)
    app_test.get('/')
    from werkzeug.serving import make_server
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    t = Thread(target=serveur.serve_forever, daemon=True)
    t.start()
    yield 'http://127.0.0.1:' + str(serveur.server_port)
    serveur.shutdown()
    serveur.server_close()
    t.join(timeout=5)

def _en_base(db):
    return sql(db, "SELECT date_debut, date_fin, statut FROM exercices_comptables WHERE id_societe = ?", (SOC,))

def _confirmer(page):
    page.click(f'{FORM} .btn-modifier-exercice')
    page.wait_for_selector(f'{FENETRE}.show', timeout=10000)
    page.wait_for_timeout(400)
    page.click('#btnConfirmerExercice')
    page.wait_for_selector(FENETRE, state='hidden', timeout=10000)

def test_refus_puis_correction_repasse_par_la_confirmation(browser, origine, db_test):
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    questions, erreurs = [], []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('dialog', lambda d: (questions.append(d.type), d.dismiss()))
    try:
        page.goto(f'{origine}/comptabilite/socle?id_societe={SOC}', wait_until='load')
        page.fill(f'{FORM} .champ-exercice-fin', '2025-01-01')
        _confirmer(page)
        page.wait_for_selector(f'{FORM} [data-nav-message]', timeout=20000)
        assert _en_base(db_test) == [('2026-01-01', '2026-12-31', 'ouvert')]
        assert page.get_attribute(FORM, 'data-confirme') is None
        page.fill(f'{FORM} .champ-exercice-fin', '2026-12-31')
        page.select_option(f'{FORM} .champ-exercice-statut', 'a_verifier')
        page.evaluate("window.__marqueur = 'avant-envoi'")
        _confirmer(page)
        page.wait_for_function('window.__marqueur === undefined', timeout=20000)
        page.wait_for_load_state('load')
        assert 'mis a jour' in page.inner_text('body')
    finally:
        page.close()
    assert not questions and not erreurs, (questions, erreurs)
    assert _en_base(db_test) == [('2026-01-01', '2026-12-31', 'a_verifier')]
