"""Documentation retirée de la version publique."""
import re

import pytest
from docx import Document

from services.generation_bail import generer_docx_bail
from tests.test_correction_audit6_service_generation_bail import _loc_minimal

POINT = re.compile(r"\d\.\d+\s?(?:€|%|m²|mois)")

def _bail(bien=None, **fiche):
    fichier, _nom = generer_docx_bail(_loc_minimal(**fiche), bien or {}, "A-TEST")
    document = Document(fichier)
    cellules = [c.text for t in document.tables for ligne in t.rows for c in ligne.cells]
    return " | ".join([p.text for p in document.paragraphs] + cellules).replace("\xa0", " ")

def test_montants_surface_et_mois_du_bail():
    texte = _bail(loyer_hc_bail=123456, charges_bail=5050, depot_garantie=123456, surface_m2=40.25, nb_mois_dg=1.5)
    assert not POINT.search(texte), POINT.search(texte)
    for attendu in ("1 234,56 €", "50,50 €", "1 285,06 €", "40,25 m²", "1,5 mois de loyer HC"):
        assert attendu in texte, attendu

@pytest.mark.parametrize("regime", ("Vide", "Meublé"))
def test_conge_signifie_par_un_commissaire_de_justice(regime):
    """Documentation retirée de la version publique."""
    texte = _bail(regime_location=regime)
    assert "acte d'un commissaire de justice ou remise en main propre" in texte
    assert "huissier" not in texte.lower()

def test_encadrement_des_loyers_du_bail():
    texte = _bail(bien={"zone_tendue": 1, "loyer_reference": 87515, "loyer_reference_majore": 0, "complement_loyer": 5000},
                  zone_tendue=1)
    assert not POINT.search(texte), POINT.search(texte)
    assert "est de 875,15 € par mois et le loyer de référence majoré est de 1 050,18 € par mois." in texte
    assert "Un complément de loyer de 50,00 € est appliqué" in texte

def test_montant_absent_ou_decimal_en_base():
    texte = _bail(loyer_hc_bail=70000.0, charges_bail=None, depot_garantie="70000.0", nb_mois_dg=None)
    assert "Total mensuel (loyer + charges) | 700,00 €" in texte and "| 0,00 €" in texte
    assert "1 mois de loyer HC" in texte and texte.count("700,00 €") == 3
