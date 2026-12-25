"""Documentation retirée de la version publique."""
from flask import Flask, render_template

def _build_test_app():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    app.secret_key = "cle-secrete-test"
    return app
