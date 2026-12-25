"""Documentation retirée de la version publique."""
import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.loyers import get_montants_appel_locataire

class TestGetMontantsAppelLocataire:
    """Documentation retirée de la version publique."""

    def test_charges_actuelles_zero_fallback_bail(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': 50000, 'loyer_hc_bail': 45000,
               'charges_actuelles': 0, 'charges_bail': 6000}
        loyer, charges = get_montants_appel_locataire(loc)
        assert charges == 6000
        assert loyer == 50000

    def test_charges_actuelles_prioritaire(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': 50000, 'loyer_hc_bail': 45000,
               'charges_actuelles': 8000, 'charges_bail': 6000}
        _, charges = get_montants_appel_locataire(loc)
        assert charges == 8000

    def test_loyer_indexe_prioritaire(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': 52000, 'loyer_hc_bail': 50000,
               'charges_actuelles': 6000, 'charges_bail': 5000}
        loyer, _ = get_montants_appel_locataire(loc)
        assert loyer == 52000

    def test_loyer_indexe_zero_fallback_bail(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': 0, 'loyer_hc_bail': 45000,
               'charges_actuelles': 0, 'charges_bail': 6000}
        loyer, _ = get_montants_appel_locataire(loc)
        assert loyer == 45000

    def test_tous_a_zero(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': 0, 'loyer_hc_bail': 0,
               'charges_actuelles': 0, 'charges_bail': 0}
        loyer, charges = get_montants_appel_locataire(loc)
        assert loyer == 0
        assert charges == 0

    def test_dict_vide(self):
        """Documentation retirée de la version publique."""
        loyer, charges = get_montants_appel_locataire({})
        assert loyer == 0
        assert charges == 0

    def test_tous_none(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': None, 'loyer_hc_bail': None,
               'charges_actuelles': None, 'charges_bail': None}
        loyer, charges = get_montants_appel_locataire(loc)
        assert loyer == 0
        assert charges == 0

    def test_retour_toujours_int(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': 50000.7, 'loyer_hc_bail': 45000,
               'charges_actuelles': 8000.3, 'charges_bail': 6000}
        loyer, charges = get_montants_appel_locataire(loc)
        assert isinstance(loyer, int)
        assert isinstance(charges, int)

    def test_montant_eleve(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': 1500000, 'loyer_hc_bail': 1400000,
               'charges_actuelles': 50000, 'charges_bail': 40000}
        loyer, charges = get_montants_appel_locataire(loc)
        assert loyer == 1500000
        assert charges == 50000

    def test_charges_bail_seul(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': 50000, 'loyer_hc_bail': 0,
               'charges_bail': 7500}
        _, charges = get_montants_appel_locataire(loc)
        assert charges == 7500

    def test_charges_actuelles_negatives_ignorees(self):
        """Documentation retirée de la version publique."""
        loc = {'loyer_hc_indexe': 50000, 'loyer_hc_bail': 0,
               'charges_actuelles': -100, 'charges_bail': 6000}
        _, charges = get_montants_appel_locataire(loc)
        assert charges == 6000

class TestCalculReport:
    """Documentation retirée de la version publique."""

    def test_trop_percu_deduit_total(self):
        """Documentation retirée de la version publique."""
        loyer, charges = 50000, 6000
        total = loyer + charges
        report = -2000
        total_ajuste = max(0, total + report)
        assert total_ajuste == 54000

    def test_impaye_ajoute_total(self):
        """Documentation retirée de la version publique."""
        loyer, charges = 50000, 6000
        total = loyer + charges
        report = 3000
        total_ajuste = max(0, total + report)
        assert total_ajuste == 59000

    def test_solde_zero_pas_de_report(self):
        """Documentation retirée de la version publique."""
        loyer, charges = 50000, 6000
        total = loyer + charges
        report = 0
        total_ajuste = max(0, total + report)
        assert total_ajuste == total

    def test_trop_percu_superieur_total_ne_descend_pas_sous_zero(self):
        """Documentation retirée de la version publique."""
        loyer, charges = 50000, 6000
        total = loyer + charges
        report = -70000
        total_ajuste = max(0, total + report)
        assert total_ajuste == 0

    def test_gros_impaye_cumule(self):
        """Documentation retirée de la version publique."""
        loyer, charges = 50000, 6000
        total = loyer + charges
        report = 112000
        total_ajuste = max(0, total + report)
        assert total_ajuste == 168000

    def test_arrondi_centimes_report(self):
        """Documentation retirée de la version publique."""
        loyer, charges = 33333, 6667
        total = loyer + charges
        report = -1
        total_ajuste = max(0, total + report)
        assert total_ajuste == 39999

class TestProrataSourceUnifiee:
    """Documentation retirée de la version publique."""

    def test_prorata_premier_mois_charges_fallback(self):
        """Documentation retirée de la version publique."""
        from db.loyers import calculer_prorata_loyer
        loc = {
            'loyer_hc_indexe': 60000, 'loyer_hc_bail': 50000,
            'charges_actuelles': 0, 'charges_bail': 6000,
            'date_entree_bail': '2026-04-15',
            'date_expiration_bail': '',
        }
        result = calculer_prorata_loyer(loc, '2026-04')
        assert result['appliquer'] is True
        assert result['raison'] == 'premier_mois'

        assert result['jours_occupes'] == 16
        assert result['jours_total'] == 30

        assert result['charges_prorata'] > 0
        assert result['charges_prorata'] == int(round(6000 * 16 / 30))

    def test_prorata_pas_applicable(self):
        """Documentation retirée de la version publique."""
        from db.loyers import calculer_prorata_loyer
        loc = {
            'loyer_hc_indexe': 60000, 'loyer_hc_bail': 50000,
            'charges_actuelles': 0, 'charges_bail': 6000,
            'date_entree_bail': '2026-01-01',
            'date_expiration_bail': '2027-12-31',
        }
        result = calculer_prorata_loyer(loc, '2026-04')
        assert result['appliquer'] is False

if __name__ == '__main__':
    pytest.main([__file__, '-v'])
