"""Documentation retirée de la version publique."""
import threading

import pytest

pytest.importorskip('playwright.sync_api')

from tests.test_photo_miniatures import _octets, _poser  # noqa: E402
from tests.test_photo_presentation import bien  # noqa: E402,F401
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

def test_la_seconde_ouverture_ne_redemande_pas_les_images(bien, db_test, tmp_path, monkeypatch, browser):  # noqa: F811
    from flask import request
    from werkzeug.serving import make_server
    _poser(db_test, tmp_path, _octets())
    demandes = []

    def noter(reponse):
        if request.path.endswith('/miniature'):
            demandes.append(request.path)
        return reponse
    monkeypatch.setitem(bien.application.after_request_funcs, None,
                        [*bien.application.after_request_funcs.get(None, []), noter])
    serveur = make_server('127.0.0.1', 0, bien.application, threaded=True)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    page = browser.new_page()
    try:
        origine = f'http://127.0.0.1:{serveur.server_port}'
        for url in ('/biens', '/flux', '/biens'):
            page.goto(origine + url, wait_until='networkidle')
        assert len(demandes) == 1
    finally:
        page.close()
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)
