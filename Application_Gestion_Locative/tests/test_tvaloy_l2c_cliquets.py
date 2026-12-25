# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pathlib
import re

RACINE = pathlib.Path(__file__).resolve().parent.parent
FICHIERS = [
    "routes/locatif/relances.py", "templates/relance_apercu.html", "templates/relance_pdf.html", "templates/relances_liste.html",
    "routes/locataires.py", "templates/locataire_sortie.html", "templates/locataire_sortie_bilan.html",
    "templates/locataire_sortie_bilan_pdf.html", "routes/rapprochement.py", "routes/locatif/contentieux.py", "db/relances_tva.py",
]
GABARITS = [f for f in FICHIERS if f.startswith("templates/")]

def _texte(f):
    return (RACINE / f).read_text(encoding="utf-8")

def test_aucune_lecture_de_activite_lmnp_ni_de_tva_loyer_imprimee():
    for f in FICHIERS:
        t = _texte(f)
        assert "type_activite_lmnp" not in t.replace("db/relances_tva.py", "") or f == "routes/locataires.py", f
        assert "tva_loyer_imprimee" not in t, f

def test_relances_tva_ne_lit_pas_l_activite_lmnp_ni_tva_loyers():
    t = _texte("db/relances_tva.py")
    assert "type_activite_lmnp" not in t
    assert not re.search(r"^\s*(from|import)\s+db\.tva_loyers\b", t, re.M)

def test_aucune_phrase_ne_vaut_pas_facture_en_dur_dans_les_gabarits():
    for f in GABARITS:
        assert not re.search(r"ne\s+vaut\s+pas\s+facture", _texte(f), re.I), f

def test_aucune_font_size_neuve_dans_les_gabarits_de_garde():

    for f in GABARITS:
        for ligne in _texte(f).splitlines():
            if 'data-testid="phrase-tva"' in ligne or 'tva-bandeau' in ligne:
                assert "font-size" not in ligne, (f, ligne)
