"""Documentation retirée de la version publique."""
import os
import pytest
from flask import Flask, url_for

from routes import parametres as mod_parametres

GROUPES_ATTENDUS = [
    "Email &amp; notifications",
    "Intégrations externes",
    "Données &amp; maintenance",
    "Traçabilité",
    "Référentiels juridiques",
]

ENDPOINTS_HUB = [
    "parametres_smtp",
    "modeles_email_liste",
    "parametres_api_legifrance",
    "ocr_analyser",
    "import_excel",
    "export_page",
    "backup",
    "archives_liste",
    "journal_audit_page",
    "textes_juridiques_liste",
]

def _build_app():
    """Documentation retirée de la version publique."""
    app = Flask(
        __name__,
        template_folder=os.path.join(os.path.dirname(__file__), "..", "templates"),
    )
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True
    app.register_blueprint(mod_parametres.bp)
    return app

def test_route_parametres_hub_existe():
    """Documentation retirée de la version publique."""
    app = _build_app()
    with app.test_request_context("/"):
        lien = url_for("parametres.parametres_hub")
    assert "hub" in lien, f"L'URL générée ne contient pas 'hub' : {lien}"

def test_template_parametres_hub_existe():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "templates", "parametres_hub.html"
    )
    assert os.path.isfile(chemin), "templates/parametres_hub.html est introuvable"

def test_template_contient_cinq_groupes():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "templates", "parametres_hub.html"
    )
    with open(chemin, encoding="utf-8") as f:
        source = f.read()
    for groupe in GROUPES_ATTENDUS:
        assert groupe in source, (
            f"Groupe manquant dans parametres_hub.html : '{groupe}'"
        )

def test_template_contient_liens_vers_sous_pages():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "templates", "parametres_hub.html"
    )
    with open(chemin, encoding="utf-8") as f:
        source = f.read()
    for endpoint in ENDPOINTS_HUB:
        assert endpoint in source, (
            f"Endpoint manquant dans parametres_hub.html : '{endpoint}'"
        )

def test_template_met_en_avant_le_registre_local_et_la_legacy_piste():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "templates", "parametres_hub.html"
    )
    with open(chemin, encoding="utf-8") as f:
        source = f.read()

    assert "Parcours principal pour les textes juridiques locaux" in source
    assert "API PISTE (legacy)" in source
    assert "Connexion à l'API Légifrance" not in source
    assert "Clés API PISTE pour l'accès aux données juridiques" not in source

def test_sidebar_ne_contient_plus_entree_api_legifrance():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "templates", "base.html"
    )
    with open(chemin, encoding="utf-8") as f:
        source = f.read()
    assert 'data-navid="api_legifrance"' not in source, (
        "L'entrée API Légifrance est encore présente dans la sidebar de base.html"
    )

def test_sidebar_parametres_pointe_vers_hub(app_test):
    """Documentation retirée de la version publique."""
    import json
    import re
    from urllib.parse import urlsplit

    html = app_test.get("/cartographie-patrimoine").get_data(as_text=True)
    brut = re.search(
        r'<script id="navigation-unifiee-data" type="application/json">(.*?)</script>',
        html, re.S)
    assert brut, "JSON de navigation absent de la page rendue"
    groupes = {g["id"]: g for g in json.loads(brut.group(1))}
    assert "reglages" in groupes, "groupe Réglages absent de la navigation rendue"
    liens = {lien["id"]: lien for lien in groupes["reglages"]["liens"]}
    assert "parametres" in liens, "lien `parametres` absent du groupe Réglages"
    assert urlsplit(liens["parametres"]["url"]).path == "/parametres/hub", (
        "L'entrée Paramètres de Réglages ne pointe pas vers parametres_hub"
    )

def test_sidebar_ne_contient_plus_entrees_admin_dispersees():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "templates", "base.html"
    )
    with open(chemin, encoding="utf-8") as f:
        source = f.read()

    entrees_retirees = [
        'data-navid="import"',
        'data-navid="export"',
        'data-navid="textes_juridiques"',
        'data-navid="modeles_email"',
        'data-navid="backup"',
        'data-navid="journal_audit"',
        'data-navid="archives"',
    ]
    for entree in entrees_retirees:
        assert entree not in source, (
            f"L'entrée '{entree}' est encore présente dans la sidebar de base.html"
        )
