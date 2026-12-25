"""Documentation retirée de la version publique."""
import os

from flask import Blueprint, Flask
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

from routes import fiscal
from tests._aides_app_test import installer_nav_url

def _build_fiscal_test_app():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    installer_nav_url(app)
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

    societes_bp = Blueprint("societes", __name__)

    @societes_bp.route("/societes", endpoint="societes_liste")
    def societes_liste_stub():
        """Documentation retirée de la version publique."""
        return ""

    app.register_blueprint(societes_bp)

    comptabilite_bp = Blueprint("comptabilite", __name__)

    @comptabilite_bp.route("/comptabilite/hub", endpoint="hub_comptabilite")
    def hub_comptabilite_stub():
        return ""

    app.register_blueprint(comptabilite_bp)
    app.register_blueprint(fiscal.bp)
    return app

def test_fiscal_2072_choix_aucune_sci_ir_affiche_page_info(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(fiscal, "get_societes", lambda: [
        {"id_societe": "SCI-IS", "nom_societe": "SCI IS", "regime_fiscal": "IS"},
    ])
    monkeypatch.setattr(fiscal, "get_biens", lambda: [])

    app = _build_fiscal_test_app()
    response = app.test_client().get("/fiscal/2072")

    assert response.status_code == 200
    assert b"Aucune SCI a l'IR enregistree" in response.data
    assert b"Ouvrir la liste des societes" in response.data

def test_fiscal_2072_choix_une_sci_ir_redirige_avec_annee(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(fiscal, "get_societes", lambda: [
        {"id_societe": "SCI-IR-001", "nom_societe": "SCI Alpha", "regime_fiscal": "IR"},
    ])
    monkeypatch.setattr(fiscal, "get_biens", lambda: [])

    app = _build_fiscal_test_app()
    response = app.test_client().get("/fiscal/2072?annee=2025", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/fiscal/2072/SCI-IR-001?annee=2025")

def test_fiscal_2072_choix_plusieurs_sci_ir_affiche_liens(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(fiscal, "get_societes", lambda: [
        {"id_societe": "SCI-IR-001", "nom_societe": "SCI Alpha", "regime_fiscal": "IR"},
        {"id_societe": "SCI-IR-002", "nom_societe": "SCI Beta", "regime_fiscal": "IR"},
        {"id_societe": "SCI-IS-003", "nom_societe": "SCI Gamma", "regime_fiscal": "IS"},
    ])
    monkeypatch.setattr(fiscal, "get_biens", lambda: [
        {"id_bien": "B1", "id_societe": "SCI-IR-001"},
        {"id_bien": "B2", "id_societe": "SCI-IR-001"},
        {"id_bien": "B3", "id_societe": "SCI-IR-002"},
    ])

    app = _build_fiscal_test_app()
    response = app.test_client().get("/fiscal/2072?annee=2024")

    assert response.status_code == 200
    assert b"SCI Alpha" in response.data
    assert b"SCI Beta" in response.data
    assert b"SCI Gamma" not in response.data
    assert b"/fiscal/2072/SCI-IR-001?annee=2024" in response.data
    assert b"/fiscal/2072/SCI-IR-002?annee=2024" in response.data
    assert b">2<" in response.data
    assert b">1<" in response.data

def test_menu_fiscal_pointe_vers_hub_unifie(app_test):
    """Documentation retirée de la version publique."""
    from tests.test_arborescence_navigation_e4 import NavigationHTML

    nav = NavigationHTML(app_test.get("/portefeuille").get_data(as_text=True))
    chemins = [lien.split("?")[0] for lien in nav.links["arborescence"]]

    assert nav.ids["arborescence"]["fiscal"]["href"].split("?")[0] == "/fiscal/hub", (
        "L'entrée 'fiscal' doit pointer vers fiscal.fiscal_hub (hub unifié)"
    )

    assert not [c for c in chemins if c.startswith("/fiscal/2072")], (
        "fiscal_2072_choix ne doit plus être exposé directement dans le menu"
    )
