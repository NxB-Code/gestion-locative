"""Documentation retirée de la version publique."""
import pytest

from db.loyers import calculer_solde_chaine_independant, get_impayes
from db.operations import get_donnees_rapport_mensuel
from db.ventilation_loyers import ventiler_chaine_locataire
from tests.test_ca1_ventilation_loyers import (M2, M4, _construire, _payer, _sql, _tx)

ATTENDU = 173893

@pytest.fixture
def semis_copies(app_test, db_test):
    _construire(db_test, 'loc_ca1', ouverture=10000)
    _payer('loc_ca1', 3, 20000)
    _sql(db_test, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (_tx('loc_ca1', 2),))

    _sql(db_test, "UPDATE flux_financiers SET statut_paiement = 'Annulé', total_encaisse_reel = 10000 "
                  "WHERE id_transaction = ?", (_tx('loc_ca1', 4),))
    return 'loc_ca1'

def test_semis_de_reference_chiffre_a_la_main(semis_copies):
    """Documentation retirée de la version publique."""
    assert calculer_solde_chaine_independant(semis_copies) == ATTENDU
    assert ventiler_chaine_locataire(semis_copies).solde_net == ATTENDU

def test_get_impayes_montant_du_egal_formule_independante(semis_copies):
    """Documentation retirée de la version publique."""
    lignes = [r for r in get_impayes() if r['id_locataire'] == semis_copies]
    assert len(lignes) == 1
    assert lignes[0]['montant_du'] == ATTENDU == calculer_solde_chaine_independant(semis_copies)

def test_rapport_mensuel_impayes_cumul_egal_formule_independante(semis_copies):
    """Documentation retirée de la version publique."""
    cumul = get_donnees_rapport_mensuel(M4)['impayes_cumul']
    lignes = [r for r in cumul if r['id_locataire'] == semis_copies]
    assert len(lignes) == 1
    assert lignes[0]['montant_du'] == ATTENDU == calculer_solde_chaine_independant(semis_copies)

def test_temoin_le_flux_archive_n_est_pas_dans_les_mois_listes(semis_copies):
    """Documentation retirée de la version publique."""
    ligne = [r for r in get_impayes() if r['id_locataire'] == semis_copies][0]
    assert M2 not in ligne['mois_concernes']
    assert [m.mois for m in ventiler_chaine_locataire(semis_copies).mois] == ['2026-01', '2026-03', '2026-04']
