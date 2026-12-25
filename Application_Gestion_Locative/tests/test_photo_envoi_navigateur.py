"""Documentation retirée de la version publique."""
import threading

import pytest

pytest.importorskip('playwright.sync_api')

from playwright.sync_api import expect  # noqa: E402

from tests.test_photo_miniatures import _octets  # noqa: E402
from tests.test_photo_presentation import BIEN, bien  # noqa: E402,F401
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

@pytest.mark.parametrize('cas', ['refus', 'panne'])
def test_le_bouton_dit_que_ca_travaille_puis_reprend_son_nom(bien, monkeypatch, browser, cas):  # noqa: F811
    from flask import request
    from werkzeug.serving import make_server
    application = bien.application
    demandes, repondre = [], threading.Event()

    def retenir():
        if request.method == 'POST' and request.endpoint == 'biens.bien_photos_upload':
            demandes.append(cas)
            repondre.wait(30)
            if cas == 'panne':
                return 'panne', 500
    monkeypatch.setitem(application.before_request_funcs, None,
                        [retenir, *application.before_request_funcs[None]])
    monkeypatch.setitem(application.config, 'MAX_ENVOI_PHOTOS', 100)
    serveur = make_server('127.0.0.1', 0, application, threaded=True)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    page = browser.new_page()
    try:
        page.goto(f'http://127.0.0.1:{serveur.server_port}/biens/{BIEN}/photos', wait_until='networkidle')
        page.set_input_files('#ajout-photos input[type="file"]',
                             files=[{'name': 'p.jpg', 'mimeType': 'image/jpeg', 'buffer': _octets()}])
        bouton = page.locator('#ajout-photos button[type="submit"]')
        expect(bouton).to_have_text('Ajouter')
        bouton.dblclick()
        expect(bouton).to_have_text('Ajout en cours…')
        expect(bouton).to_be_disabled()
        repondre.set()
        expect(bouton).to_have_text('Ajouter')
        if cas == 'refus':
            expect(bouton).to_be_enabled()
            expect(page.locator('#ajout-photos [data-nav-message]')).to_contain_text('Vos photos dépassent')
        else:
            expect(bouton).to_be_disabled()
            expect(page.locator('#ajout-photos [data-nav-message]')).to_contain_text('à vérifier')
        assert len(demandes) == 1
    finally:
        repondre.set()
        page.close()
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)
