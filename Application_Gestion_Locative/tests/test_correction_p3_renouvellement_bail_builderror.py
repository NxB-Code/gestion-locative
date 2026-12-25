"""Documentation retirée de la version publique."""
import os

from flask import Blueprint, Flask, url_for

from routes import baux

TEMPLATE_PATH = os.path.join(
    os.path.dirname(__file__), "..", "templates", "bail_renouveler.html"
)

def test_bail_renouveler_template_ne_contient_pas_ancien_endpoint():
    """Documentation retirée de la version publique."""
    with open(TEMPLATE_PATH, encoding="utf-8") as f:
        source = f.read()

    assert "'locataires.locataire_modifier'" not in source, (
        "L'ancien endpoint 'locataire_modifier' (sans 's') est encore present dans le template — "
        "BuildError ANO-03 non resolu."
    )
    assert "'locataires.locataires_modifier'" in source, (
        "L'endpoint correct 'locataires_modifier' (avec 's') est absent du template."
    )

def test_bail_renouveler_url_for_resout_sans_builderror():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    app.secret_key = "cle-secrete-test"
    app.register_blueprint(baux.bp)

    loc_bp = Blueprint("locataires", __name__)

    @loc_bp.route("/locataires/<id_locataire>/modifier")
    def locataires_modifier(id_locataire):  # noqa: F811
        return ""

    app.register_blueprint(loc_bp)

    with app.test_request_context("/"):
        result = url_for("locataires.locataires_modifier", id_locataire="QA-LOC-ACTIF")

    assert "QA-LOC-ACTIF" in result
    assert "modifier" in result
