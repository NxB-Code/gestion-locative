"""Documentation retirée de la version publique."""
import pytest
from helpers import euros_to_cents, cents_to_euros

class TestEurosToCents:
    """Documentation retirée de la version publique."""

    def test_entier_positif(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(700.00) == 70000

    def test_chaine_decimale(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('12.50') == 1250

    def test_zero(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(0) == 0

    def test_none(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(None) == 0

    def test_chaine_vide(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('') == 0

    def test_un_centime(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(0.01) == 1

    def test_grand_montant(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(999999.99) == 99999999

    def test_montant_negatif(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(-150.00) == -15000

    def test_ieee754_precision(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(0.1 + 0.2) == 30

    def test_chaine_entiere(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('500') == 50000

    def test_float_arrondi_superieur(self):
        """Documentation retirée de la version publique."""

        result = euros_to_cents(1.005)
        assert result in (100, 101)

class TestCentsToEuros:
    """Documentation retirée de la version publique."""

    def test_montant_standard(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(70000) == 700.00

    def test_zero(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(0) == 0.00

    def test_none(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(None) == 0.00

    def test_un_centime(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(1) == 0.01

    def test_montant_negatif(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(-15000) == -150.00

    def test_arrondi_deux_decimales(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(1) == 0.01
        assert cents_to_euros(10) == 0.10
        assert cents_to_euros(100) == 1.00

class TestRoundTrip:
    """Documentation retirée de la version publique."""

    def test_round_trip_euros_vers_centimes(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(euros_to_cents(525.20)) == 525.20

    def test_round_trip_centimes_vers_euros(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(cents_to_euros(52520)) == 52520

    def test_round_trip_loyer_typique(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(euros_to_cents(700.00)) == 700.00

    def test_round_trip_petit_montant(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(euros_to_cents(0.01)) == 0.01

    def test_round_trip_charges(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(euros_to_cents(123.45)) == 123.45
