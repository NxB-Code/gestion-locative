"""Documentation retirée de la version publique."""
import pytest

from tests.test_tvaloy_l6a_encaisse_hors_tva import MARS, _flux_s

@pytest.mark.parametrize('date_encaissement, temoin', [(None, 'sans_date'), ('2027-01-10', 'a_confirmer')])
def test_le_temoin_d_un_loyer_mal_date_reste_le_montant_paye(db_test, date_encaissement, temoin):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import repartir_pour_annee
    r = repartir_pour_annee([_flux_s(date_encaissement=date_encaissement)], 2026)
    assert (r['loyers_bruts'], r['provisions']) == (61237, 8000)
    assert (r[temoin]['nb'], r[temoin]['montant'], r[temoin]['mois']) == (1, 75361, [MARS])

def test_deux_paiements_dont_le_total_hors_tva_est_nul():
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import tva_par_annee_du_flux, ventiler_flux, ventiler_flux_par_date
    par_date = {'2026-03-05': 7, '2026-04-07': -6}
    tva = tva_par_annee_du_flux(_flux_s(), par_date)
    assert tva == {2026: 1}
    assert ventiler_flux(_flux_s(), {2026: 1}, tva) == {2026: (0, 0)}
    assert ventiler_flux_par_date(_flux_s(), par_date) == {'2026-03-05': (6, 0), '2026-04-07': (-6, 0)}
