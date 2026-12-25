"""Documentation retirée de la version publique."""
import pytest

def test_index_erreur_actions_aujourdhui_bandeau_visible(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    def _casse(*_args, **_kwargs):
        raise ValueError("simulation test")

    monkeypatch.setattr("services.a_traiter.construire_vue_a_traiter", _casse)
    resp = app_test.get('/aujourdhui')
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "Impossible de calculer vos actions du jour (erreur technique)" in html
    assert "alert-danger" in html

def test_index_erreur_couverture_reelle_bandeau_visible(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    def _casse(*_args, **_kwargs):
        raise ValueError("simulation test")

    monkeypatch.setattr(
        "services.couverture_reelle.construire_cockpit_couverture_reelle", _casse
    )
    resp = app_test.get('/aujourdhui')
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "Résumé indisponible (erreur technique)" in html

def test_index_cas_normal_pas_de_bandeau_erreur(app_test, db_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/aujourdhui')
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "Impossible de calculer vos actions du jour" not in html
    assert "Résumé indisponible (erreur technique)" not in html
