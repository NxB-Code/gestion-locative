"""Documentation retirée de la version publique."""

from __future__ import annotations

import services.taches_a_faire  # noqa: E402,F401

def _panne_service_carte(monkeypatch):
    def _panne(**_kwargs):
        raise RuntimeError("panne simulee du service carte")

    monkeypatch.setattr(
        "services.cartographie_patrimoine.construire_cartographie_patrimoine", _panne
    )

def test_accueil_survit_panne_service_carte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _panne_service_carte(monkeypatch)

    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    assert "Voir toute la file" in resp.get_data(as_text=True)

def test_vue_ensemble_survit_panne_service_carte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _panne_service_carte(monkeypatch)

    resp = app_test.get("/cartographie-patrimoine")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "Une erreur interne est survenue ; le détail est dans le journal. Rechargez la page." in html
    assert "Aucun élément dans ce périmètre." in html
