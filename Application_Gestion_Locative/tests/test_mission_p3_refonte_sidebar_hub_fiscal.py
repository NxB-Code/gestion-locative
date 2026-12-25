"""Documentation retirée de la version publique."""
import os
import pytest
from flask import Flask, url_for

from routes import fiscal as mod_fiscal
from routes import juridique as mod_juridique

LIBELLES_FISCAL_HUB = [
    "Synthèse 2044",
    "Déclaration 2072",
    "Synthèse patrimoniale",
]

ENDPOINTS_FISCAL_HUB = [
    "fiscal.fiscal_synthese",
    "fiscal.fiscal_2072_choix",
    "fiscal.fiscal_consolidee",
]

LIBELLES_INDICES_HUB = [
    "Indices IRL",
    "Indices des loyers commerciaux",
]

ENDPOINTS_INDICES_HUB = [
    "indices_irl",
    "locatif.indices_commerciaux_liste",
]

NAVIDS_ATTENDUS = [
    "societes", "biens", "locataires", "documents", "communications",
    "flux", "quittances", "revision", "indices", "avis", "relances",
    "rapprochement", "depenses",
    "regularisation", "dg", "conges", "contentieux",
    "tresorerie", "rentabilite", "fiscal", "rapports",
    "parametres",
]

NAVIDS_RETIRES = [
    "baux",
    "travaux",
    "sinistres",
    "echeances",
]

URLS_RETIREES_SIDEBAR = [
    "url_for('indices_irl')",
    "url_for('fiscal.fiscal_synthese')",
    "url_for('fiscal.fiscal_2072_choix')",
    "url_for('fiscal.fiscal_consolidee')",
]

def _build_app_fiscal():
    """Documentation retirée de la version publique."""
    app = Flask(
        __name__,
        template_folder=os.path.join(os.path.dirname(__file__), "..", "templates"),
    )
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True
    app.register_blueprint(mod_fiscal.bp)
    return app

def _build_app_juridique():
    """Documentation retirée de la version publique."""
    app = Flask(
        __name__,
        template_folder=os.path.join(os.path.dirname(__file__), "..", "templates"),
    )
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True
    app.register_blueprint(mod_juridique.bp)
    return app

def _lire_template(nom):
    chemin = os.path.join(os.path.dirname(__file__), "..", "templates", nom)
    with open(chemin, encoding="utf-8") as f:
        return f.read()

def _lire_base():
    return _lire_template("base.html")

def test_route_fiscal_hub_existe():
    """Documentation retirée de la version publique."""
    app = _build_app_fiscal()
    with app.test_request_context("/"):
        lien = url_for("fiscal.fiscal_hub")
    assert "hub" in lien, f"L'URL générée ne contient pas 'hub' : {lien}"

def test_template_fiscal_hub_existe():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "templates", "fiscal_hub.html"
    )
    assert os.path.isfile(chemin), "templates/fiscal_hub.html est introuvable"

def test_template_fiscal_hub_contient_trois_libelles():
    """Documentation retirée de la version publique."""
    source = _lire_template("fiscal_hub.html")
    for libelle in LIBELLES_FISCAL_HUB:
        assert libelle in source, (
            f"Libellé manquant dans fiscal_hub.html : '{libelle}'"
        )

def test_template_fiscal_hub_pointe_vers_trois_endpoints():
    """Documentation retirée de la version publique."""
    source = _lire_template("fiscal_hub.html")
    for endpoint in ENDPOINTS_FISCAL_HUB:
        assert endpoint in source, (
            f"Endpoint manquant dans fiscal_hub.html : '{endpoint}'"
        )

def test_route_indices_hub_existe():
    """Documentation retirée de la version publique."""
    app = _build_app_juridique()
    with app.test_request_context("/"):
        lien = url_for("juridique.indices_hub")
    assert "hub" in lien, f"L'URL générée ne contient pas 'hub' : {lien}"

def test_template_indices_hub_existe():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "templates", "indices_hub.html"
    )
    assert os.path.isfile(chemin), "templates/indices_hub.html est introuvable"

def test_template_indices_hub_contient_deux_libelles():
    """Documentation retirée de la version publique."""
    source = _lire_template("indices_hub.html")
    for libelle in LIBELLES_INDICES_HUB:
        assert libelle in source, (
            f"Libellé manquant dans indices_hub.html : '{libelle}'"
        )

def test_template_indices_hub_pointe_vers_deux_endpoints():
    """Documentation retirée de la version publique."""
    source = _lire_template("indices_hub.html")
    for endpoint in ENDPOINTS_INDICES_HUB:
        assert endpoint in source, (
            f"Endpoint manquant dans indices_hub.html : '{endpoint}'"
        )

def test_sidebar_contient_entrees_cibles(app_test):
    """Documentation retirée de la version publique."""
    catalogue = _catalogue(app_test)
    for navid in NAVIDS_ATTENDUS:
        assert navid in catalogue, (
            f"Entrée manquante dans le catalogue de navigation : {navid}"
        )

def test_sidebar_ne_contient_plus_entrees_retirees():
    """Documentation retirée de la version publique."""
    source = _lire_base()
    for navid in NAVIDS_RETIRES:
        assert f'data-navid="{navid}"' not in source, (
            f"Entrée encore présente dans la sidebar de base.html : data-navid=\"{navid}\""
        )

def test_sidebar_indices_pointe_vers_hub(app_test):
    """Documentation retirée de la version publique."""
    chemin = _catalogue(app_test)["indices"]["href"].split("?")[0]
    with app_test.application.test_request_context("/"):
        assert chemin == url_for("juridique.indices_hub")

def test_sidebar_fiscal_pointe_vers_hub(app_test):
    """Documentation retirée de la version publique."""
    chemin = _catalogue(app_test)["fiscal"]["href"].split("?")[0]
    with app_test.application.test_request_context("/"):
        assert chemin == url_for("fiscal.fiscal_hub")

def test_sidebar_ne_reference_plus_pages_fiscales_directes():
    """Documentation retirée de la version publique."""
    source = _lire_base()
    for url_ref in URLS_RETIREES_SIDEBAR:
        assert url_ref not in source, (
            f"Lien direct encore présent dans la sidebar de base.html : {url_ref}"
        )

def _catalogue(app_test):
    """Documentation retirée de la version publique."""
    from tests.test_arborescence_navigation_e4 import NavigationHTML

    resp = app_test.get("/portefeuille")
    assert resp.status_code == 200
    return NavigationHTML(resp.get_data(as_text=True)).ids["arborescence"]
