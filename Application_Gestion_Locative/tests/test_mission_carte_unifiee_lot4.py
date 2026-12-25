"""Documentation retirée de la version publique."""

from __future__ import annotations

import os

import services.taches_a_faire  # noqa: E402,F401

CHEMIN_JS = os.path.join(os.path.dirname(__file__), "..", "static", "js", "cartographie_patrimoine.js")

def _code_js() -> str:
    with open(CHEMIN_JS, encoding="utf-8") as f:
        return f.read()

def test_t4_seuil_dix_present_dans_js_statique(app_test):
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    assert "SEUIL_ACTIONS_DEUX_COLONNES = 10" in code_js
    assert "carto-detail-actions--multi" in code_js
    assert "total > SEUIL_ACTIONS_DEUX_COLONNES" in code_js
