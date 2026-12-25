"""Documentation retirée de la version publique."""
import pytest
from database import determiner_statut_paiement, SEUIL_TOLERANCE_PAIEMENT

def test_aucune_tolerance_implicite():
    assert SEUIL_TOLERANCE_PAIEMENT == 0

class TestStatutSolde:
    """Documentation retirée de la version publique."""

    def test_paiement_exact(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(52520, 52520) == 'Soldé'

    def test_zero_sur_zero(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(0, 0) == 'Soldé'

class TestStatutPartiel:
    """Documentation retirée de la version publique."""

    def test_ecart_trois_centimes(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(52520, 52517) == 'Partiel'

    @pytest.mark.parametrize('ecart', (1, 2))
    def test_ecart_minimal_reste_du(self, ecart):
        assert determiner_statut_paiement(52520, 52520 - ecart) == 'Partiel'

    def test_paiement_partiel_classique(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(52520, 50000) == 'Partiel'

    def test_paiement_un_centime_encaisse(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(52520, 1) == 'Partiel'

class TestStatutImpaye:
    """Documentation retirée de la version publique."""

    def test_aucun_paiement(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(52520, 0) == 'Impayé'

class TestStatutTropPercu:
    """Documentation retirée de la version publique."""

    def test_trop_percu(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(52520, 90000) == 'Trop-perçu'

    def test_trop_percu_trois_centimes(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(52520, 52523) == 'Trop-perçu'

    @pytest.mark.parametrize('surplus', (1, 2))
    def test_trop_percu_minimal(self, surplus):
        assert determiner_statut_paiement(52520, 52520 + surplus) == 'Trop-perçu'
