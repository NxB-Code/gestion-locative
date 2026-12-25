"""Documentation retirée de la version publique."""
from bs4 import BeautifulSoup

from tests.ir4_outils import semer_variante
from tests.ir4b_outils import semer_s_ir4b
from tests.test_ir4b_ecran import _alertes, _html, _poster, _soupe, _suivre
from tests.test_ir4b_ecran_vide import _bloc, _geste, _repondre

LIEN = 'fiscal-2072-lien-mise-en-location'

def test_a2_refus_offert_sur_un_logement_avec_reponse_posee_porte_le_lien_vers_la_fiche(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    suite = _suivre(app_test, _repondre(app_test, 'APV', 'non_offert'))
    bloc = _bloc(suite, 'immeuble-reponse', 'APV')
    assert len(bloc) == 1 and bloc[0].select(f'a[data-testid="{LIEN}"]') == []
    reponse = _poster(app_test, _geste(suite, 'APV', ''), offre='offert')
    assert reponse.status_code == 200
    page = _html(reponse)
    assert "Pour un logement, la date se saisit sur la fiche du bien" in ' '.join(_alertes(page))
    liens = _bloc(BeautifulSoup(page, 'html.parser'), 'immeuble-reponse', 'APV')[0].select(f'a[data-testid="{LIEN}"]')
    assert len(liens) == 1 and liens[0]['href'] == '/biens/APV/modifier#mise-en-location'
    fiche = app_test.get(liens[0]['href'].split('#')[0])
    assert fiche.status_code == 200 and 'id="mise-en-location"' in fiche.get_data(as_text=True)
    apres = _bloc(_soupe(app_test), 'immeuble-reponse', 'APV')[0]
    assert apres['data-offre'] == 'non_offert' and apres.select(f'a[data-testid="{LIEN}"]') == []
