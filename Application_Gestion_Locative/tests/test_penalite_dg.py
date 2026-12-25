"""Documentation retirée de la version publique."""
import pytest
from datetime import date
from database import calculer_penalite_dg

class TestPenaliteDGSansRetard:
    """Documentation retirée de la version publique."""

    def test_restitution_avant_delai(self):
        """Documentation retirée de la version publique."""

        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 2, 10), 70000, edl_conforme=True
        ) == 0

    def test_restitution_le_jour_limite(self):
        """Documentation retirée de la version publique."""

        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 2, 15), 70000, edl_conforme=True
        ) == 0

    def test_restitution_avant_delai_edl_non_conforme(self):
        """Documentation retirée de la version publique."""

        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 3, 10), 70000, edl_conforme=False
        ) == 0

class TestPenaliteDGAvecRetard:
    """Documentation retirée de la version publique."""

    def test_un_mois_retard_edl_conforme(self):
        """Documentation retirée de la version publique."""
        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 3, 1), 70000, edl_conforme=True
        ) == 7000

    def test_deux_mois_retard_edl_conforme(self):
        """Documentation retirée de la version publique."""
        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 3, 20), 70000, edl_conforme=True
        ) == 14000

    def test_un_mois_retard_edl_non_conforme(self):
        """Documentation retirée de la version publique."""
        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 4, 1), 70000, edl_conforme=False
        ) == 7000

    def test_mois_entame_compte(self):
        """Documentation retirée de la version publique."""

        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 2, 16), 70000, edl_conforme=True
        ) == 7000

class TestPenaliteDGCasLimites:
    """Documentation retirée de la version publique."""

    def test_loyer_nul(self):
        """Documentation retirée de la version publique."""
        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 6, 15), 0, edl_conforme=True
        ) == 0

    def test_loyer_nul_edl_non_conforme(self):
        """Documentation retirée de la version publique."""
        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 9, 15), 0, edl_conforme=False
        ) == 0

    def test_cinq_mois_retard(self):
        """Documentation retirée de la version publique."""
        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 7, 1), 70000, edl_conforme=True
        ) == 35000

    def test_loyer_non_arrondi(self):
        """Documentation retirée de la version publique."""
        expected = int(round(52520 * 0.10 * 2))
        assert calculer_penalite_dg(
            date(2026, 1, 15), date(2026, 3, 20), 52520, edl_conforme=True
        ) == expected
