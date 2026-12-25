"""Documentation retirée de la version publique."""
import pytest
from database import calculer_prorata_temporis, calculer_prorata_loyer

class TestProrataTemporis:
    """Documentation retirée de la version publique."""

    def test_locataire_present_toute_annee(self, db_avec_locataire):
        """Documentation retirée de la version publique."""
        prorata = calculer_prorata_temporis('loc_test_plein', 2025)
        assert prorata == 1.0

    def test_locataire_entre_juillet_annee_standard(self, db_avec_locataire):
        """Documentation retirée de la version publique."""
        prorata = calculer_prorata_temporis('loc_test_juillet', 2025)
        expected = round(184 / 365, 4)
        assert prorata == expected

    def test_locataire_sorti_mars(self, db_avec_locataire):
        """Documentation retirée de la version publique."""
        prorata = calculer_prorata_temporis('loc_test_mars', 2025)
        expected = round(90 / 365, 4)
        assert prorata == expected

    def test_locataire_absent_de_annee(self, db_avec_locataire):
        """Documentation retirée de la version publique."""
        prorata = calculer_prorata_temporis('loc_test_absent', 2025)
        assert prorata == 0.0

    def test_annee_bissextile(self, db_avec_locataire):
        """Documentation retirée de la version publique."""
        prorata = calculer_prorata_temporis('loc_test_bissextile', 2028)
        expected = round(184 / 366, 4)
        assert prorata == expected

    def test_locataire_inexistant(self, db_avec_locataire):
        """Documentation retirée de la version publique."""
        prorata = calculer_prorata_temporis('locataire_qui_nexiste_pas', 2025)
        assert prorata == 1.0

    def test_borne_min_max(self, db_avec_locataire):
        """Documentation retirée de la version publique."""
        prorata = calculer_prorata_temporis('loc_test_plein', 2025)
        assert 0.0 <= prorata <= 1.0

class TestProrataLoyer:
    """Documentation retirée de la version publique."""

    def _make_locataire(self, date_entree=None, date_expiration=None,
                        statut='Actif', loyer=70000, charges=6000):
        """Documentation retirée de la version publique."""
        return {
            'date_entree_bail': date_entree,
            'date_expiration_bail': date_expiration,
            'statut_locataire': statut,
            'loyer_hc_bail': loyer,
            'loyer_hc_indexe': loyer,
            'charges_bail': charges,
            'charges_actuelles': charges,
        }

    def test_entree_milieu_mois(self):
        """Documentation retirée de la version publique."""
        loc = self._make_locataire(date_entree='2026-01-15')
        result = calculer_prorata_loyer(loc, '2026-01')
        assert result['appliquer'] is True
        assert result['raison'] == 'premier_mois'
        assert result['jours_occupes'] == 17
        assert result['jours_total'] == 31

    def test_entree_premier_du_mois(self):
        """Documentation retirée de la version publique."""
        loc = self._make_locataire(date_entree='2026-01-01')
        result = calculer_prorata_loyer(loc, '2026-01')
        assert result['appliquer'] is False

    def test_sortie_milieu_mois(self):
        """Documentation retirée de la version publique."""
        loc = self._make_locataire(
            date_entree='2025-01-01',
            date_expiration='2026-01-15',
            statut='Sorti'
        )
        result = calculer_prorata_loyer(loc, '2026-01')
        assert result['appliquer'] is True
        assert result['raison'] == 'dernier_mois'
        assert result['jours_occupes'] == 15

    def test_montants_en_centimes(self):
        """Documentation retirée de la version publique."""
        loc = self._make_locataire(date_entree='2026-01-15', loyer=70000, charges=6000)
        result = calculer_prorata_loyer(loc, '2026-01')
        assert result['appliquer'] is True

        assert isinstance(result['loyer_prorata'], int)
        assert isinstance(result['charges_prorata'], int)
        assert isinstance(result['total_prorata'], int)

    def test_mois_invalide(self):
        """Documentation retirée de la version publique."""
        loc = self._make_locataire(date_entree='2026-01-15')
        result = calculer_prorata_loyer(loc, 'invalide')
        assert result['appliquer'] is False
