"""Documentation retirée de la version publique."""
from datetime import date
from threading import Thread

import pytest
from playwright.sync_api import sync_playwright

from tests.ec1a_outils import sql

BIEN = 'BIEN-V2'
URL = f'/biens/{BIEN}/modifier'
NOTE = 'Lots fictifs 3 et 4'
ANCIEN, NOUVEAU = 'Syndic Fictif Ancien', 'Syndic Fictif Nouveau'

def _semer(db):
    sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal) VALUES ('SOC-V2', 'SCI Fictive V2', 'IR')")
    sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, statut_bien, surface_m2) "
            "VALUES (?, 'SOC-V2', '1 rue Fictive', 'Vacant', 50)", (BIEN,))
    for ident, nom in (('SYN-V2A', ANCIEN), ('SYN-V2N', NOUVEAU)):
        sql(db, "INSERT INTO syndics (id_syndic, nom, statut, date_creation) VALUES (?, ?, 'Actif', ?)",
            (ident, nom, date.today().isoformat()))

def _mandats(db):
    return sql(db, "SELECT id_syndic, date_fin, notes FROM bien_syndics WHERE id_bien = ? ORDER BY id_syndic", (BIEN,))

def test_la_note_saisie_est_en_base_et_sur_la_fiche_du_syndic(db_test, app_test):
    _semer(db_test)
    reponse = app_test.post(f'/biens/{BIEN}/syndics/lier', data={
        'id_syndic': 'SYN-V2N', 'date_debut': date.today().isoformat(), 'notes_mandat': f'  {NOTE}  '})
    assert reponse.status_code == 302
    assert _mandats(db_test) == [('SYN-V2N', '', NOTE)]
    assert NOTE in app_test.get('/syndics/SYN-V2N').get_data(as_text=True)

@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()

@pytest.fixture
def origine(db_test, app_test):
    _semer(db_test)
    sql(db_test, "INSERT INTO bien_syndics (id_bien, id_syndic, date_debut, date_fin, notes) VALUES (?, 'SYN-V2A', ?, '', '')",
        (BIEN, date.today().replace(day=1).isoformat()))
    app_test.get('/')
    from werkzeug.serving import make_server
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    t = Thread(target=serveur.serve_forever, daemon=True)
    t.start()
    yield 'http://127.0.0.1:' + str(serveur.server_port)
    serveur.shutdown()
    serveur.server_close()
    t.join(timeout=5)

def _envoyer_et_attendre_la_page_neuve(page, bouton, confirmation=None):
    page.evaluate("window.__marqueur = 'avant-envoi'")
    page.evaluate("document.getElementById('collapse-syndic').classList.add('show')")
    page.click(bouton)
    if confirmation:
        page.wait_for_selector('#confirmation-page-modale.show')
        assert confirmation in page.inner_text('[data-confirmation-message]')
        page.click('[data-confirmation-ok]')
    page.wait_for_function('window.__marqueur === undefined', timeout=20000)
    page.wait_for_load_state('load')

def test_resilier_puis_mandater_a_la_suite(browser, origine, db_test):
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('dialog', lambda d: d.accept())
    try:
        page.goto(origine + URL, wait_until='load')
        _envoyer_et_attendre_la_page_neuve(page, 'button[form="formBienSyndicDelier"]',
                                           confirmation='Resilier le mandat avec ce syndic ?')
        assert 'Mandat résilié.' in page.inner_text('body')
        page.evaluate("document.getElementById('collapse-syndic').classList.add('show')")
        page.select_option('#id_syndic', 'SYN-V2N')
        page.fill('input[name="date_debut"][form="formBienSyndicLier"]', date.today().isoformat())
        page.fill('#notes_mandat', NOTE)
        _envoyer_et_attendre_la_page_neuve(page, 'button[form="formBienSyndicLier"]')
        assert 'Syndic rattaché à ce bien.' in page.inner_text('body')
        assert NOUVEAU in page.text_content('#collapse-syndic strong')
    finally:
        page.close()
    assert not erreurs, erreurs
    assert [(s, n) for s, fin, n in _mandats(db_test) if not fin] == [('SYN-V2N', NOTE)]
