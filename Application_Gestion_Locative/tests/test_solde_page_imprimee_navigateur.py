"""Documentation retirée de la version publique."""
import threading

import pytest

pytest.importorskip('playwright.sync_api')

from tests.test_lettre_depot_loyers import BILAN, _parti  # noqa: E402
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

BLOCS = ('solde-loyer-manquant', 'solde-bailleur', 'solde-synthese', 'solde-signatures')

def test_ce_qui_s_imprime_quand_un_loyer_manque(app_test, db_test, browser):  # noqa: F811
    from werkzeug.serving import make_server
    _parti(app_test, db_test)
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    page = browser.new_page(viewport={'width': 1280, 'height': 900})

    def visibles():
        return tuple(page.locator(f'[data-testid="{nom}"]').is_visible() for nom in BLOCS)
    try:
        page.goto(f'http://127.0.0.1:{serveur.server_port}{BILAN}', wait_until='load')
        assert visibles() == (False, True, True, True)
        page.emulate_media(media='print')
        assert visibles() == (True, True, False, False)
    finally:
        page.close()
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)
