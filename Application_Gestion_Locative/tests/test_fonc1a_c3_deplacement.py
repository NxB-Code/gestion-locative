"""Documentation retirée de la version publique."""
from tests.test_fonc1a_montant_euros import REG, _ajouter, _semis

ANCIEN_CODE = '''
def _lignes_manuelles_x100(rapprochements):
    from services.rapprochement_engine import _extraire_montant_centimes as montant_du_flux
    from services.rapprochement_propositions import _lire_flux
    signalees = set()
    for r in rapprochements:
        centimes = int(r.get('montant_centimes') or 0)
        if r.get('methode') != 'manuel' or centimes <= 0:
            continue
        flux = _lire_flux(r.get('type_flux'), r.get('id_flux'))
        if flux and montant_du_flux(flux, r.get('type_flux')) == centimes * 100:
            signalees.add(r['id_rapprochement'])
    return signalees
'''

def _semer_les_cas(db):
    """Documentation retirée de la version publique."""
    _semis(db, flux_montants=(('DEP-X100', 15000), ('DEP-OK', 15000), ('DEP-PROCHE', 15001), ('DEP-AUTO', 15000),
                              ('DEP-X100B', 12329)))
    _ajouter(db, 'DEP-X100', 150, 'manuel')
    _ajouter(db, 'DEP-OK', 15000, 'manuel')
    _ajouter(db, 'DEP-PROCHE', 150, 'manuel')
    _ajouter(db, 'DEP-AUTO', 150, 'automatique')
    _ajouter(db, 'DEP-ZERO', 0, 'manuel')
    _ajouter(db, 'DEP-INCONNU', 150, 'manuel')
    _ajouter(db, 'DEP-X100B', 123, 'manuel')

def test_deplacement_meme_resultat_que_l_ancien_code(app_test, db_test):
    _semer_les_cas(db_test)
    from db.rapprochement_regularisation import get_rapprochements_par_regularisation, lignes_manuelles_x100
    lignes = get_rapprochements_par_regularisation(REG)
    assert len(lignes) == 7
    espace = {}
    exec(ANCIEN_CODE, espace)
    ancien = espace['_lignes_manuelles_x100'](lignes)
    nouveau = lignes_manuelles_x100(lignes)
    identifiants = {l['id_flux']: l['id_rapprochement'] for l in lignes}
    assert ancien == {identifiants['DEP-X100']}
    assert nouveau == ancien

def test_deplacement_la_route_n_a_plus_le_reperage_et_la_page_le_montre_toujours(app_test, db_test):
    """Documentation retirée de la version publique."""
    import inspect
    from routes.locatif import regularisations
    from routes.locatif import regularisations_statut
    assert not hasattr(regularisations, '_lignes_manuelles_x100')
    assert 'centimes * 100' not in inspect.getsource(regularisations)
    assert not hasattr(regularisations_statut, '_lignes_manuelles_x100')
    assert 'centimes * 100' not in inspect.getsource(regularisations_statut)
    _semer_les_cas(db_test)
    from bs4 import BeautifulSoup
    page = app_test.get(f'/regularisation/{REG}/rapprochement').get_data(as_text=True)
    soup = BeautifulSoup(page, 'html.parser')
    signalees = {b.find_parent('tr').select_one('td.font-monospace').get_text(strip=True)
                 for b in soup.select('[data-testid="rapprochement-a-verifier"]')}
    assert signalees == {'DEP-X100'}
