"""Documentation retirée de la version publique."""
import os
import sys
import math

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import euros_to_cents, cents_to_euros
from validators import valider_depot_garantie

class TestEurosToCentsConversion:
    """Documentation retirée de la version publique."""

    def test_versement_850_euros_vaut_85000_centimes(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(850) == 85000

    def test_versement_850_string_vaut_85000_centimes(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('850') == 85000

    def test_versement_float_850_50_vaut_85050_centimes(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('850.50') == 85050

    def test_versement_vide_vaut_zero(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('') == 0
        assert euros_to_cents(None) == 0
        assert euros_to_cents(0) == 0

    def test_honoraires_150_euros_vaut_15000_centimes(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(150) == 15000

    def test_montant_total_quittance_importee(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('900') == 90000

    def test_double_conversion_incoherente_sans_js(self):
        """Documentation retirée de la version publique."""

        assert euros_to_cents('850.00') == 85000

class TestValiderDepotGarantie:
    """Documentation retirée de la version publique."""

    def test_loyer_100_euros_depot_conforme_vide(self):
        """Documentation retirée de la version publique."""
        depot   = euros_to_cents(100)
        loyer   = euros_to_cents(100)
        assert depot == 10000
        assert loyer == 10000
        resultat = valider_depot_garantie(depot, loyer, 'vide')
        assert resultat is None, f"Devrait être None (conforme), obtenu : {resultat}"

    def test_loyer_100_euros_depot_depasse_vide(self):
        """Documentation retirée de la version publique."""
        depot = euros_to_cents(200)
        loyer = euros_to_cents(100)
        resultat = valider_depot_garantie(depot, loyer, 'vide')
        assert resultat is not None
        assert 'plafond' in resultat.lower()

    def test_loyer_850_euros_depot_conforme_meuble(self):
        """Documentation retirée de la version publique."""
        depot = euros_to_cents(1700)
        loyer = euros_to_cents(850)
        resultat = valider_depot_garantie(depot, loyer, 'meublé')
        assert resultat is None

    def test_loyer_850_euros_depot_depasse_meuble(self):
        """Documentation retirée de la version publique."""
        depot = euros_to_cents(2550)
        loyer = euros_to_cents(850)
        resultat = valider_depot_garantie(depot, loyer, 'meublé')
        assert resultat is not None
        assert 'plafond' in resultat.lower()

    def test_parking_sans_plafond(self):
        """Documentation retirée de la version publique."""
        depot = euros_to_cents(5000)
        loyer = euros_to_cents(50)
        resultat = valider_depot_garantie(depot, loyer, 'commercial')
        assert resultat is None

    def test_valeurs_nulles_ou_zero(self):
        """Documentation retirée de la version publique."""
        assert valider_depot_garantie(0, 85000, 'vide') is None
        assert valider_depot_garantie(85000, 0, 'vide') is None
        assert valider_depot_garantie(None, 85000, 'vide') is None

class TestRestitutionDGConversion:
    """Documentation retirée de la version publique."""

    def test_restitution_850_euros_sans_retenue(self):
        """Documentation retirée de la version publique."""
        dg_montant      = euros_to_cents('850')
        dg_loyers       = euros_to_cents('0')
        dg_degradations = euros_to_cents('0')
        dg_nettoyage    = euros_to_cents('0')
        dg_autres       = euros_to_cents('0')
        dg_deductions   = dg_loyers + dg_degradations + dg_nettoyage + dg_autres
        dg_restitue     = max(0, dg_montant - dg_deductions)

        assert dg_montant  == 85000
        assert dg_restitue == 85000

    def test_restitution_avec_retenues_partielles(self):
        """Documentation retirée de la version publique."""
        dg_montant      = euros_to_cents('850')
        dg_loyers       = euros_to_cents('100')
        dg_degradations = euros_to_cents('50')
        dg_nettoyage    = euros_to_cents('0')
        dg_autres       = euros_to_cents('0')
        dg_deductions   = dg_loyers + dg_degradations + dg_nettoyage + dg_autres
        dg_restitue     = max(0, dg_montant - dg_deductions)

        assert dg_deductions == 15000
        assert dg_restitue   == 70000

    def test_restitution_ne_peut_etre_negative(self):
        """Documentation retirée de la version publique."""
        dg_montant  = euros_to_cents('500')
        dg_loyers   = euros_to_cents('600')
        dg_restitue = max(0, dg_montant - dg_loyers)
        assert dg_restitue == 0

    def test_dg_route_dg_py_logique(self):
        """Documentation retirée de la version publique."""
        montant_dg       = euros_to_cents('1200')
        deductions       = euros_to_cents('300')
        montant_restitue = max(0, montant_dg - deductions)
        assert montant_restitue == 90000

        assert cents_to_euros(montant_restitue) == pytest.approx(900.0)

class TestEntretienBienCoutEstime:
    """Documentation retirée de la version publique."""

    def test_cout_estime_150_50_vaut_15050_centimes(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('150.50') == 15050

    def test_cout_estime_zero(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(0)    == 0
        assert euros_to_cents('')   == 0
        assert euros_to_cents(None) == 0

    def test_cout_estime_1500_euros(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(1500) == 150000

    def test_cout_estime_affichage_cents_to_euros(self):
        """Documentation retirée de la version publique."""
        assert cents_to_euros(15050) == pytest.approx(150.50)
