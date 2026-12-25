"""Documentation retirée de la version publique."""
import threading

import pytest

pytest.importorskip('playwright.sync_api')

from tests.test_11p1_revision_refaite import LOC, _historique, _semer, _sql  # noqa: E402
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

DURAND, MARTIN = LOC, 'loc_11p1_martin'
REF, NOUV = 'IRL-T2-2025', 'IRL-T2-2026'

@pytest.fixture
def page_manuelle(db_test, app_test, browser):  # noqa: F811
    """Documentation retirée de la version publique."""
    from werkzeug.serving import make_server
    _semer(db_test)
    _sql(db_test, "UPDATE locataires SET trimestre_irl_ref='T2-2025' WHERE id_locataire=?", (DURAND,))
    _sql(db_test, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                  "statut_locataire, loyer_hc_bail, loyer_hc_indexe, trimestre_irl_ref) VALUES (?, 'Martin fictif', "
                  "'bien_11p1', '2024-02-01', 'Actif', 55000, 55000, 'T2-2025')", (MARTIN,))
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    page = browser.new_page(viewport={'width': 1280, 'height': 900})
    try:
        page.goto(f'http://127.0.0.1:{serveur.server_port}/revision/manuelle', wait_until='load')
        yield page
    finally:
        page.close()
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)

def _loyer(page):
    return page.input_value('#inputLoyer')

def _calcul_de_martin(page):
    """Documentation retirée de la version publique."""
    ref, nouv = (float(page.get_attribute(f'{selecteur} option[value="{cle}"]', 'data-valeur'))
                 for selecteur, cle in (('#selIrlRef', REF), ('#selIrlNouv', NOUV)))
    return 550 * nouv / ref

def test_le_loyer_tape_pour_un_locataire_ne_passe_jamais_a_un_autre(page_manuelle):
    page = page_manuelle
    page.select_option('#selLoc', DURAND)
    page.fill('#inputLoyer', '760.00')
    page.select_option('#selLoc', MARTIN)
    assert _loyer(page) == ''
    page.select_option('#selIrlNouv', NOUV)
    assert page.input_value('#selIrlRef') == REF
    assert abs(float(_loyer(page)) - _calcul_de_martin(page)) < 0.006

def test_une_erreur_d_envoi_garde_le_loyer_tape_pour_ce_locataire_seulement(page_manuelle, db_test):
    page = page_manuelle
    page.select_option('#selLoc', DURAND)
    page.select_option('#selIrlNouv', NOUV)
    page.fill('#inputLoyer', '760.00')

    with page.expect_navigation(wait_until='load'):
        page.evaluate("""() => { const d = document.querySelector('input[name="date_revision"]');
                                 d.type = 'text'; d.value = '2026-13-45'; d.form.submit(); }""")
    assert 'saisissez une date valide' in page.inner_text('body') and _historique(db_test) == []
    assert page.input_value('#selLoc') == DURAND and page.input_value('#selIrlNouv') == NOUV
    assert _loyer(page) == '760.00'
    page.select_option('#selLoc', MARTIN)
    assert abs(float(_loyer(page)) - _calcul_de_martin(page)) < 0.006

def test_corriger_une_revision_propose_le_calcul_sur_le_loyer_d_avant(page_manuelle, app_test, db_test):
    """Documentation retirée de la version publique."""
    app_test.post('/revision/manuelle', data={
        'id_locataire': DURAND, 'nouveau_loyer': '7500.00', 'date_revision': '2026-06-11', 'irl_ref_cle': REF,
        'irl_nouveau_cle': NOUV, 'soumission_revision': 'a' * 32})
    assert _historique(db_test) == [('2026-06-11', 70000, 750000)]
    page = page_manuelle
    page.reload(wait_until='load')
    page.select_option('#selLoc', DURAND)
    page.fill('input[name="date_revision"]', '2026-06-11')
    page.select_option('#selIrlNouv', NOUV)
    assert page.input_value('#selIrlRef') == REF
    attendu = _calcul_de_martin(page) * 700 / 550
    assert abs(float(_loyer(page)) - attendu) < 0.006
