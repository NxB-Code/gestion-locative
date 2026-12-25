"""Documentation retirée de la version publique."""
import threading

import pytest

pytest.importorskip('playwright.sync_api')

from tests.test_photo_miniatures import BIEN, _octets, _poser  # noqa: E402
from tests.test_photo_presentation import _sql, bien  # noqa: E402,F401
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

COMPTER = """window.erreurs = []; document.addEventListener('error', e => {
  if (e.target.tagName !== 'IMG' || e.target.suivie) return;
  const releve = {image: e.target.alt, nombre: 0}; e.target.suivie = true; window.erreurs.push(releve);
  e.target.addEventListener('error', () => { releve.nombre += 1; }); }, true);"""

def test_une_photo_en_defaut_devient_grise_une_fois_et_se_retire(bien, db_test, tmp_path, browser):  # noqa: F811
    from werkzeug.serving import make_server
    bonne, _ = _poser(db_test, tmp_path, _octets(), 'bonne.jpg')
    illisible, _ = _poser(db_test, tmp_path, b'\x00\x00\x00\x18ftypheic' + b'\x00' * 200, 'telephone.jpg')
    absente, chemin = _poser(db_test, tmp_path, _octets(), 'absente.jpg')
    chemin.unlink()
    serveur = make_server('127.0.0.1', 0, bien.application, threaded=True)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    page = browser.new_page(viewport={'width': 1280, 'height': 900})
    try:
        page.add_init_script(COMPTER)
        page.goto(f'http://127.0.0.1:{serveur.server_port}/biens/{BIEN}/photos', wait_until='load')
        page.wait_for_timeout(1000)
        assert sorted((e['image'], e['nombre']) for e in page.evaluate('window.erreurs')) == [('absente.jpg', 1), ('telephone.jpg', 1)]

        def carte(ident):
            return page.locator('.card', has=page.locator(f'form[action$="/biens/photo/{ident}/supprimer"]'))
        for ident in (illisible, absente):
            assert carte(ident).locator('a .bi-image').is_visible() and carte(ident).locator('img').count() == 0
        assert carte(bonne).locator('img').evaluate('i => i.complete && i.naturalWidth') == 960
        for ident in (illisible, absente):
            carte(ident).locator('button[title="Archiver"]').click()
            page.wait_for_selector('#confirmation-page-modale.show', state='visible')
            page.wait_for_function("document.activeElement && document.activeElement.hasAttribute('data-confirmation-annuler')")
            with page.expect_navigation(wait_until='load'):
                page.click('[data-confirmation-ok]')
            assert carte(ident).count() == 0
        assert carte(bonne).locator('img').is_visible()
        assert _sql(db_test, 'SELECT id_photo FROM photos_bien WHERE COALESCE(archive,0)=0') == [(bonne,)]
    finally:
        page.close()
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)
