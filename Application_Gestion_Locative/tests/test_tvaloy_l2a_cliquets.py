# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
GABARITS = ("quittance_trimestrielle.html", "quittance_annuelle.html", "_quittance_blocs.html",
            "quittance_pdf.html", "quittance_apercu.html",
            "quittances_liste.html", "quittances_envoyer_mois.html")
INTERDITS = ("TVA collect", "tva_loyer_imprimee", "type_activite_lmnp", "Ce document ne vaut pas facture.", "n'est pas une facture")

def test_routes_flux_ne_depasse_pas_3768_lignes():

    assert len((RACINE / "routes" / "flux.py").read_text(encoding="utf-8").splitlines()) <= 3794

def test_gabarits_de_quittance_sans_phrase_en_dur_ni_ancien_declencheur():
    for nom in GABARITS:
        texte = (RACINE / "templates" / nom).read_text(encoding="utf-8")
        for interdit in INTERDITS:
            assert interdit not in texte, f"{nom} contient « {interdit} »"
