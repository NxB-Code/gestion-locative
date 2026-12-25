"""Documentation retirée de la version publique."""
import threading

import pytest

pytest.importorskip('playwright.sync_api')

from db.loyers import generer_flux_mensuels  # noqa: E402
from tests.test_garage_g2_ecrans import base  # noqa: E402,F401
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

@pytest.fixture
def page_fiche(base, app_test, browser):  # noqa: F811
    from werkzeug.serving import make_server
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    page = browser.new_page(viewport={'width': 1280, 'height': 900})
    try:
        page.goto(f'http://127.0.0.1:{serveur.server_port}/locataires/loc_g/modifier', wait_until='load')
        yield page, base
    finally:
        page.close()
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)

def _entrer(page, cible):
    page.focus(cible)
    with page.expect_navigation(wait_until='load'):
        page.keyboard.press('Enter')

def _cocher(page, cible):
    page.focus(cible)
    page.keyboard.press('Space')

def _fiche(conn):
    return conn.execute("SELECT loyer_hc_indexe, charges_actuelles FROM locataires WHERE id_locataire = 'loc_g'"
                        ).fetchone()

def test_de_la_fiche_a_la_lettre_puis_changer_d_indice(page_fiche):
    page, conn = page_fiche
    _entrer(page, '[data-testid="lien-references-garage"]')
    _cocher(page, 'input[name="loue_seul"]')
    _cocher(page, 'input[name="dans_batiment"][value="1"]')
    _cocher(page, 'input[name="indice"][value="ICC"]')
    _cocher(page, 'input[name="trimestre_ecrit"][value="0"]')
    page.select_option('select[name="trimestre"]', 'T2')
    for nom, valeur in (('base_annee', '2024'), ('a_partir_du', '2024-11-01'), ('jour_indexation', '1'),
                        ('mois_indexation', '11'), ('loyer_base', '75,00'), ('forfait_base', '13,50')):
        page.fill(f'input[name="{nom}"]', valeur)
    _cocher(page, 'input[name="forfait_revise"][value="1"]')
    _entrer(page, 'button[value="apercu"]')
    assert '90,71' in page.inner_text('[data-testid="apercu-garage"]')
    _entrer(page, 'button[value="enregistrer"]')

    page.focus('[data-testid="appliquer-garage"]')
    page.keyboard.press('Enter')
    page.wait_for_selector('#confirmation-page-modale.show')

    page.wait_for_function("document.activeElement.hasAttribute('data-confirmation-annuler')")
    _entrer(page, '#confirmation-page-modale [data-confirmation-ok]')
    assert _fiche(conn) == (7687, 1384)

    _entrer(page, '[data-testid="lettre-garage"]')
    assert '90,71' in page.inner_text('body')
    generer_flux_mensuels('2026-12')
    assert conn.execute("SELECT loyer_hc_appele + charges_appelees FROM flux_financiers WHERE id_locataire = 'loc_g'"
                        ).fetchall() == [(9071,)]

    page.goto(page.url.split('/revision/')[0] + '/revision/loc_g/references-garage', wait_until='load')
    _entrer(page, '[data-testid="nouvelles-references"]')
    _cocher(page, 'input[name="loue_seul"]')
    _cocher(page, 'input[name="dans_batiment"][value="1"]')
    _cocher(page, 'input[name="indice"][value="ICC"]')
    _cocher(page, 'input[name="trimestre_ecrit"][value="1"]')
    page.select_option('select[name="trimestre"]', 'T1')
    for nom, valeur in (('base_annee', '2026'), ('base_valeur', '2091'), ('a_partir_du', '2026-11-01'),
                        ('jour_indexation', '1'), ('mois_indexation', '11')):
        page.fill(f'input[name="{nom}"]', valeur)
    _cocher(page, 'input[name="depart"][value="ancien_indice"]')
    _cocher(page, 'input[name="forfait_revise"][value="1"]')
    _entrer(page, 'button[value="apercu"]')
    assert '01/11/2027' in page.inner_text('[data-testid="apercu-garage"]')
    _entrer(page, 'button[value="enregistrer"]')
    assert conn.execute('SELECT COUNT(*) FROM clauses_indexation_garage').fetchone()[0] == 2
    assert _fiche(conn) == (7687, 1384)
