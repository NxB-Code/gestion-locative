"""Documentation retirée de la version publique."""
import os

from flask import Flask
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

from routes import biens, dashboard

def _build_dashboard_test_app():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    app.secret_key = "cle-secrete-test"
    template_dir = os.path.join(os.path.dirname(__file__), "..", "templates")
    app.jinja_loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% block content %}{% endblock %}"
            )
        }),
        FileSystemLoader(template_dir),
    ])
    app.jinja_env.filters["cents_to_euros"] = lambda cents: (int(cents or 0) / 100)
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr
    app.jinja_env.globals["url_for"] = lambda endpoint, **values: f"/{endpoint}"
    app.register_blueprint(dashboard.bp)
    return app

def _fake_contexte_mode_suivi(id_societe=None, id_bien=None):
    return {
        "mode_suivi_ui": "suivi_complet",
        "mode_suivi_ui_label": "Suivi complet bailleur",
        "mode_suivi_ui_resume": "Contexte de test sans lecture base reelle.",
        "mode_suivi_badge": {
            "mode": "suivi_complet",
            "label": "Suivi complet bailleur",
            "source": "Test",
            "title": "Contexte de test sans lecture base reelle.",
        },
        "mode_suivi_ui_locatif": True,
        "mode_suivi_ui_bancaire": False,
        "mode_suivi_ui_patrimonial": False,
        "mode_suivi_ui_filtre_entite": bool(id_societe or id_bien),
        "couverture_navigation": {},
        "couverture_locatif_active": True,
        "couverture_bancaire_active": True,
        "couverture_patrimonial_active": True,
        "couverture_locatif_statut": "couvert",
        "couverture_bancaire_statut": "couvert",
        "couverture_patrimonial_statut": "couvert",
        "couverture_locatif_message": "Perimetre de test couvert.",
        "couverture_bancaire_message": "Perimetre de test couvert.",
        "couverture_patrimonial_message": "Perimetre de test couvert.",
        "couverture_locatif_ids_biens_couverts": [],
    }

def test_biens_liste_accepte_id_societe(monkeypatch):
    """Documentation retirée de la version publique."""
    appels = {}

    def fake_get_biens(id_societe=None):
        appels["id_societe"] = id_societe
        return [{
            "id_bien": "BIEN-IR-1",
            "adresse_complete": "1 rue Test",
            "type_lot": "Appartement",
            "statut_bien": "Loue",
            "loyer_hc_base": 85000,
        }]

    monkeypatch.setattr(biens, "get_biens", fake_get_biens)
    monkeypatch.setattr(biens, "get_societes", lambda: [])
    monkeypatch.setattr(biens, "paginer", lambda items, page, par_page=25: (items, {"page": page, "total": len(items)}))
    monkeypatch.setattr(biens, "render_template", lambda template, **context: context)

    monkeypatch.setattr("services.portefeuille_visuel.photos_de_presentation", lambda ids=None: {})

    app = Flask(__name__)
    app.secret_key = "cle-secrete-test"
    app.register_blueprint(biens.bp)

    with app.test_request_context("/biens?id_societe=QA-SOC-IR"):
        context = biens.biens_liste()

    assert appels["id_societe"] == "QA-SOC-IR"
    assert context["filtre_societe"] == "QA-SOC-IR"
    assert context["biens"][0]["id_bien"] == "BIEN-IR-1"

def test_echeances_id_societe_redirige_avec_le_filtre_preserve(monkeypatch):
    """Documentation retirée de la version publique."""
    app = _build_dashboard_test_app()

    response = app.test_client().get("/echeances?id_societe=QA-SOC-IR")

    assert response.status_code == 302
    assert "/a-traiter" in response.headers["Location"]
    assert "id_societe=QA-SOC-IR" in response.headers["Location"]

def test_echeances_societe_historique_redirige_avec_le_filtre_preserve(monkeypatch):
    """Documentation retirée de la version publique."""
    app = _build_dashboard_test_app()

    response = app.test_client().get("/echeances?societe=QA-SOC-IS")

    assert response.status_code == 302
    assert "id_societe=QA-SOC-IS" in response.headers["Location"]

def test_echeances_sans_filtre_redirige_sans_parametre_societe(monkeypatch):
    """Documentation retirée de la version publique."""
    app = _build_dashboard_test_app()

    response = app.test_client().get("/echeances")

    assert response.status_code == 302
    assert "id_societe=" not in response.headers["Location"]
