"""Documentation retirée de la version publique."""
import sqlite3
from threading import Thread

import pytest
from playwright.sync_api import sync_playwright

TYPES = ('Appartement', 'Local commercial', 'Maison', 'Parking')
RELEVE = """() => { const cadre = document.querySelector('.ui-table-scroll');
 const vues = [...document.querySelectorAll('.biens-vignette')].filter(i => i.getBoundingClientRect().width > 0).map(i => {
   const image = i.getBoundingClientRect(), texte = document.createRange(); texte.selectNode(i.nextSibling);
   return texte.getBoundingClientRect().left >= image.right; });
 return {colonne: document.querySelector('th[data-col="3"]').getBoundingClientRect().width, tableau: cadre.scrollWidth, a_cote: vues}; }"""

@pytest.fixture
def liste(app_test, db_test):
    from werkzeug.serving import make_server
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO societes(id_societe,nom_societe,archive) VALUES('S-LARG','SCI FICTIVE EXEMPLE',0)")
        for i, type_lot in enumerate(TYPES):
            conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,type_lot,regime_location,surface_m2,loyer_hc_base,"
                         "charges_base,statut_bien,archive) VALUES(?,'S-LARG',?,?,'Commercial',40,12345678,1234567,'Loué',0)",
                         (f'BIEN-FICTIF-LARGEUR-{i}', f'{i + 1} rue des Exemples Fictifs, 69000 Ville-Exemple', type_lot))
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    fil = Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    try:
        with sync_playwright() as p:
            navigateur = p.chromium.launch(headless=True)
            page = navigateur.new_page(viewport={'width': 1280, 'height': 600})
            page.goto(f'http://127.0.0.1:{serveur.server_port}/biens', wait_until='load')
            yield page
            navigateur.close()
    finally:
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)

@pytest.mark.parametrize('largeur, support', [(1264, 'screen'), (1280, 'screen'), (1366, 'screen'), (1439, 'screen'), (794, 'print')])
def test_la_vignette_se_place_au_dessus_du_type_et_ne_prend_aucune_largeur(liste, largeur, support):
    liste.set_viewport_size({'width': largeur, 'height': 600})
    liste.emulate_media(media=support)
    avec = liste.evaluate(RELEVE)
    assert avec['a_cote'] == [False] * len(TYPES)
    liste.evaluate("() => document.querySelectorAll('.biens-vignette').forEach(i => i.remove())")
    sans = liste.evaluate(RELEVE)
    assert (avec['colonne'], avec['tableau']) == (pytest.approx(sans['colonne'], abs=1), sans['tableau'])

def test_sur_un_ecran_large_la_vignette_reste_a_cote_du_type(liste):
    liste.set_viewport_size({'width': 1440, 'height': 900})
    assert liste.evaluate(RELEVE)['a_cote'] == [True] * len(TYPES)
