"""Documentation retirée de la version publique."""
from threading import Thread

import pytest

pytest.importorskip('playwright.sync_api')

from bs4 import BeautifulSoup  # noqa: E402

from tests.ir4_outils import N, SOC, semer_variante, sql  # noqa: E402
from tests.ir4b_outils import semer_s_ir4b  # noqa: E402
from tests.test_ir4b_ecran import ROUTES, _creer, _suivre  # noqa: E402
from tests.test_vc01_concurrence import browser  # noqa: E402,F401  (fixture du module, importée comme le fait VC05)

@pytest.fixture
def page_2072(app_test, browser):
    from werkzeug.serving import make_server
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    origine = f'http://127.0.0.1:{serveur.server_port}'
    thread = Thread(target=serveur.serve_forever, daemon=True)
    thread.start()
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    erreurs, externes = [], []
    page.on('pageerror', lambda erreur: erreurs.append(str(erreur)))
    page.on('dialog', lambda dialogue: dialogue.accept())

    def servir(route):
        if not route.request.url.startswith(origine + '/'):
            externes.append(route.request.url)
            route.abort()
        else:
            route.continue_()
    page.context.route('**/*', servir)
    try:
        yield page, origine
    finally:
        page.close()
        serveur.shutdown()
        serveur.server_close()
        thread.join(timeout=5)
    assert not erreurs, erreurs
    assert not externes, externes

def test_2d8_navigateur_dupliquer_puis_enregistrer(app_test, db_test, page_2072):
    page, origine = page_2072
    semer_s_ir4b(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', 'Une note', B2='27,43', LOG='72,57'))
    page.goto(f'{origine}{ROUTES}?annee={N}', wait_until='networkidle')
    page.click('a[data-testid="fiscal-2072-cle-dupliquer"]')
    page.wait_for_url('**dupliquer=**', timeout=60000)
    assert page.input_value('form[data-testid="fiscal-2072-cle-creation"] input[name="nom"]') == 'Surfaces (copie)'
    assert page.input_value('form[data-testid="fiscal-2072-cle-creation"] input[name="part_B2"]') == '27,43'
    assert sql(db_test, "SELECT COUNT(*) FROM cles_repartition")[0][0] == 1
    page.fill('form[data-testid="fiscal-2072-cle-creation"] input[name="nom"]', 'Surfaces bis')
    page.click('form[data-testid="fiscal-2072-cle-creation"] button[type="submit"]')
    page.wait_for_url(lambda adresse: 'dupliquer=' not in adresse, wait_until='load', timeout=60000)
    page.wait_for_function("() => document.querySelectorAll('tr[data-testid=\"fiscal-2072-cle\"]').length === 2", timeout=15000)
    texte = page.inner_text('body')
    assert 'Une modification a pu être enregistrée' not in texte and 'Résultat à vérifier' not in texte
    assert sql(db_test, "SELECT COUNT(*) FROM cles_repartition")[0][0] == 2

def test_2d8_navigateur_un_refus_porte_le_lien_vers_la_fiche(app_test, db_test, page_2072):
    page, origine = page_2072
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    page.goto(f'{origine}{ROUTES}?annee={N}', wait_until='networkidle')
    formulaire = 'form[data-testid="fiscal-2072-immeuble-geste"][data-offre="non_offert"]'
    page.evaluate("""(sel) => { const f = Array.from(document.querySelectorAll(sel))
        .find(x => x.querySelector('input[name="id_bien"]').value === 'APV');
        f.querySelector('input[name="offre"]').value = 'offert'; f.setAttribute('data-test-cible', '1'); }""", formulaire)
    with page.expect_response(lambda r: r.request.method == 'POST' and r.url.split('?')[0].endswith('/immeuble-offre'), timeout=60000):
        page.click('form[data-test-cible="1"] button[type="submit"]')
    page.wait_for_selector('form[data-test-cible="1"] .un-form-message', timeout=15000)
    cadre = BeautifulSoup(page.inner_html('form[data-test-cible="1"]'), 'html.parser')
    assert 'Enregistrement refusé' in cadre.get_text()
    assert 'Une modification a pu être enregistrée' not in cadre.get_text()
    liens = cadre.select('a.alert-link')
    assert len(liens) == 1 and liens[0].get_text(strip=True) == 'Indiquer la date de mise en location'
    assert liens[0]['href'] == '/biens/APV/modifier#mise-en-location'
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles")[0][0] == 0
