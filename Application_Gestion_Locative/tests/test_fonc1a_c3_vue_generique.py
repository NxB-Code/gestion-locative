"""Documentation retirée de la version publique."""
from bs4 import BeautifulSoup

from tests.test_fonc1a_montant_euros import REG, _ajouter, _semis

def test_c3_reperage_x100_sur_la_vue_generique_comme_sur_la_vue_locative(app_test, db_test):
    _semis(db_test, flux_montants=(('DEP-X100', 15000), ('DEP-OK', 15000)))
    _ajouter(db_test, 'DEP-X100', 150, 'manuel')
    _ajouter(db_test, 'DEP-OK', 15000, 'manuel')
    for vue in (f'/regularisation/{REG}/rapprochement', f'/rapprochement/regularisation/{REG}'):
        page = app_test.get(vue)
        assert page.status_code == 200, vue
        soup = BeautifulSoup(page.get_data(as_text=True), 'html.parser')
        lignes = {tr.select_one('td.font-monospace').get_text(strip=True) for tr in soup.select('tbody tr')
                  if tr.select_one('td.font-monospace')}
        assert {'DEP-X100', 'DEP-OK'} <= lignes, (vue, lignes)
        signalees = {b.find_parent('tr').select_one('td.font-monospace').get_text(strip=True)
                     for b in soup.select('[data-testid="rapprochement-a-verifier"]')}
        assert signalees == {'DEP-X100'}, (vue, signalees)
