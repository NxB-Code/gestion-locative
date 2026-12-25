"""Documentation retirée de la version publique."""

from __future__ import annotations

import os

import services.taches_a_faire  # noqa: E402,F401

CHEMIN_JS = os.path.join(os.path.dirname(__file__), "..", "static", "js", "cartographie_patrimoine.js")
CHEMIN_COMPOSANT = os.path.join(os.path.dirname(__file__), "..", "templates", "_carte_patrimoine.html")

def _code_js() -> str:
    with open(CHEMIN_JS, encoding="utf-8") as f:
        return f.read()

def _code_composant() -> str:
    with open(CHEMIN_COMPOSANT, encoding="utf-8") as f:
        return f.read()

def _extrait_fonction(code: str, nom_fonction: str) -> str:
    """Documentation retirée de la version publique."""
    debut = code.index("function " + nom_fonction + "(")
    fin = code.index("function ", debut + 1)
    return code[debut:fin]

def test_verrous_statiques_conteneur_unique_et_replis():
    """Documentation retirée de la version publique."""
    code_js = _code_js()

    assert code_js.count('id="carto-detail-destinations"') == 1, (
        "le conteneur des destinations doit être créé UNE SEULE fois (élément permanent)"
    )
    assert "detailDestinations = detailContainerInline.querySelector" in code_js

    corps_hp = _extrait_fonction(code_js, "renderHorsPerimetre")
    assert "ecrireDestinations" not in corps_hp
    assert "destinationsRowHtml" not in corps_hp

    corps_mnr = _extrait_fonction(code_js, "renderMandatNonReference")
    assert "ecrireDestinations" not in corps_mnr
    assert "destinationsRowHtml" not in corps_mnr

    assert "function ficheLink(" in code_js, "le repli ficheLink doit rester défini"
    corps_destinations_row = _extrait_fonction(code_js, "destinationsRowHtml")
    assert "return ficheLink(" in corps_destinations_row, (
        "destinationsRowHtml doit replier EXACTEMENT sur ficheLink quand le noeud "
        "n'a aucune destination"
    )

    code_composant = _code_composant()
    assert ".carto-destination-lien" in code_composant
    assert ".carto-detail-destinations" in code_composant

    import re
    assert len(re.findall(r'<script\b[^>]*\bsrc="[^"]*cartographie_patrimoine\.js', code_composant)) == 1
    assert re.sub(r'\{#.*?#\}', '', code_composant, flags=re.S).count("cartographie_patrimoine.js") == 1
    assert code_js.count("cartographie_patrimoine.js") == 0
