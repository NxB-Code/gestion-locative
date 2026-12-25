"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

from helpers import montant_fr
from tests.test_chasse2_sortie import LOC as PARTI, _executer
from tests.test_v11_regul_payee import (
    REG_2025, SOC_PARTI, _constater, _dossier_regul, _ligne_225, _lisse, _noter_en_base, _partir_c2, _texte)

CARTE = f'/fiscal/2072/{SOC_PARTI}?annee=2026'

def _declaration():
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044
    synthese = get_synthese_2044(SOC_PARTI, 2026)
    return synthese['lignes'].get('225', {}).get('montant', 0), synthese['revenu_net']

@pytest.mark.parametrize('charges_2025, sens, montant, avant', [
    (25000, 'recu', 15000, 53745),
    (6500, 'rendu', 3500, 35245),
], ids=['complement_paye', 'trop_percu_rendu'])
def test_la_regularisation_d_avant_reglee_pendant_le_bail_laisse_celle_du_depart(app_test, db_test, charges_2025, sens,
                                                                                  montant, avant):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test)
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                       "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, date_encaissement) "
                       "VALUES ('FLX-2025', '2025-12', ?, 0, 10000, 10000, 10000, 'Soldé', '2025-12-05')", (PARTI,))
    _dossier_regul(db_test, 2025, 10000, charges_2025)
    assert _ligne_225() == avant

    _noter_en_base(db_test, montant, '2026-04-14', sens=sens, id_reg=REG_2025)

    assert _ligne_225() == 38745
    _constater(_ligne_225())
    assert _declaration()[0] == 38745

@pytest.mark.parametrize('jour, attendu', [('2026-12-28', 0), ('2027-01-20', 38745)], ids=['paye_en_2026', 'paye_en_2027'])
def test_bien_en_nom_propre_le_complement_paye_dans_l_annee_n_est_pas_deduit(app_test, db_test, jour, attendu):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test)
    _executer(db_test, "UPDATE societes SET forme_juridique = 'Nom propre'")
    revenu = _declaration()[1]
    _noter_en_base(db_test, 38745, jour)

    page = app_test.get(CARTE)

    assert page.status_code == 200 and 'Compléments de la 2044' in _texte(page)
    assert _lisse(f'Proposé : {montant_fr(attendu)} =') in _texte(page)
    formulaire = next(f for f in BeautifulSoup(page.get_data(as_text=True), 'html.parser').find_all('form')
                      if f.find('input', attrs={'name': 'motif', 'value': 'depart'}) and f.find('input', attrs={'name': 'montant'}))
    champs = {c['name']: c.get('value', '') for c in formulaire.find_all('input') if c.get('name')}
    assert champs['montant'] == f'{attendu / 100:.2f}'

    assert app_test.post(formulaire['action'], data=champs, follow_redirects=True).status_code == 200

    assert _declaration() == (attendu, revenu - attendu)
