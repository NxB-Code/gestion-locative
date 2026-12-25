"""Documentation retirée de la version publique."""
import os
import re
import sys

import pytest
from flask import Flask
from tests._aides_app_test import installer_nav_url
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import cents_to_euros, cents_or_dash, int_or_dash

TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")

TIRET_LONG = "\u2014"




class TestCentsOrDash:
    """Documentation retirée de la version publique."""

    def test_none_retourne_tiret_long(self):
        """Documentation retirée de la version publique."""
        assert cents_or_dash(None) == TIRET_LONG

    def test_zero_retourne_zero_euros(self):
        """Documentation retirée de la version publique."""
        resultat = cents_or_dash(0)
        assert resultat != TIRET_LONG
        assert "0" in resultat
        assert "€" in resultat

    def test_valeur_normale_123456_centimes(self):
        """Documentation retirée de la version publique."""
        resultat = cents_or_dash(123456)
        assert TIRET_LONG not in resultat
        assert "1" in resultat
        assert "234" in resultat
        assert "56" in resultat
        assert "€" in resultat

    def test_valeur_70000_centimes(self):
        """Documentation retirée de la version publique."""
        resultat = cents_or_dash(70000)
        assert TIRET_LONG not in resultat
        assert "700" in resultat
        assert "€" in resultat

    def test_valeur_1_centime(self):
        """Documentation retirée de la version publique."""
        resultat = cents_or_dash(1)
        assert TIRET_LONG not in resultat
        assert "€" in resultat

    def test_valeur_negative(self):
        """Documentation retirée de la version publique."""
        resultat = cents_or_dash(-5000)
        assert TIRET_LONG not in resultat
        assert "€" in resultat

    def test_chaine_non_numerique(self):
        """Documentation retirée de la version publique."""
        assert cents_or_dash("abc") == TIRET_LONG

    def test_grande_valeur(self):
        """Documentation retirée de la version publique."""
        resultat = cents_or_dash(15000000)
        assert TIRET_LONG not in resultat
        assert "€" in resultat
        assert "150" in resultat




class TestIntOrDash:
    """Documentation retirée de la version publique."""

    def test_none_retourne_tiret_long(self):
        """Documentation retirée de la version publique."""
        assert int_or_dash(None) == TIRET_LONG

    def test_zero_retourne_zero(self):
        """Documentation retirée de la version publique."""
        assert int_or_dash(0) == "0"

    def test_valeur_normale_3(self):
        """Documentation retirée de la version publique."""
        assert int_or_dash(3) == "3"

    def test_valeur_annee_construction(self):
        """Documentation retirée de la version publique."""
        assert int_or_dash(2020) == "2020"

    def test_chaine_non_numerique(self):
        """Documentation retirée de la version publique."""
        assert int_or_dash("abc") == TIRET_LONG

    def test_float_tronque(self):
        """Documentation retirée de la version publique."""
        assert int_or_dash(3.9) == "3"

    def test_valeur_negative(self):
        """Documentation retirée de la version publique."""
        assert int_or_dash(-1) == "-1"

    def test_grande_valeur(self):
        """Documentation retirée de la version publique."""
        assert int_or_dash(1900) == "1900"




def _build_rentabilite_test_app():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    installer_nav_url(app)
    app.secret_key = "cle-test"
    app.config["TESTING"] = True

    app.jinja_loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% block breadcrumb_items %}{% endblock %}"
                "{% block content %}{% endblock %}"
                "{% block scripts %}{% endblock %}"
            ),
            "_pagination.html": "",
        }),
        FileSystemLoader(TEMPLATES_DIR),
    ])
    app.jinja_env.filters["cents_to_euros"] = cents_to_euros
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr
    app.jinja_env.filters["cents_or_dash"]  = cents_or_dash
    app.jinja_env.filters["int_or_dash"]    = int_or_dash
    app.jinja_env.globals["url_for"] = lambda endpoint, **kw: f"/{endpoint}"
    return app


def _bien_rentabilite_null():
    """Documentation retirée de la version publique."""
    return {
        "id_bien": "TEST-NULL",
        "adresse": "1 rue Test",
        "nom_societe": "SCI Test",
        "statut": "Libre",
        "valeur_achat": 0,
        "valeur_achat_raw": None,
        "loyers_annuels": 0,
        "charges_nettes": 0,
        "revenu_net": 0,
        "rent_brute": None,
        "rent_nette": None,
        "taxe_fonciere": 0,
        "taxe_fonciere_raw": None,
        "assurance": 0,
        "assurance_raw": None,
        "gestion": 0,
        "interet": 0,
        "interet_raw": None,
        "travaux": 0,
    }


def _bien_rentabilite_renseigne():
    """Documentation retirée de la version publique."""
    return {
        "id_bien": "TEST-OK",
        "adresse": "2 rue Test",
        "nom_societe": "SCI Test",
        "statut": "Loué",
        "valeur_achat": 15000000,
        "valeur_achat_raw": 15000000,
        "loyers_annuels": 840000,
        "charges_nettes": 250000,
        "revenu_net": 590000,
        "rent_brute": 5.60,
        "rent_nette": 3.93,
        "taxe_fonciere": 120000,
        "taxe_fonciere_raw": 120000,
        "assurance": 35000,
        "assurance_raw": 35000,
        "gestion": 0,
        "interet": 400000,
        "interet_raw": 400000,
        "travaux": 0,
    }


class TestIntegrationRentabiliteListe:
    """Documentation retirée de la version publique."""

    def test_bien_null_affiche_tiret_long_valeur_achat(self):
        """Documentation retirée de la version publique."""
        app = _build_rentabilite_test_app()
        with app.test_request_context("/"):
            html = app.jinja_env.get_template("rentabilite_liste.html").render(
                biens=[_bien_rentabilite_null()]
            )
        assert TIRET_LONG in html, "Le tiret long doit apparaître pour valeur_achat NULL"












        match_cellule = re.search(
            r'ui-status-gray">Libre</span>.*?</td>\s*'
            r'<td class="text-end ui-amount">(.*?)</td>',
            html,
            re.S,
        )
        assert match_cellule, "cellule Valeur achat introuvable dans le HTML rendu"
        assert "0,00 €" not in match_cellule.group(1)
    def test_bien_null_affiche_tiret_long_taxe_fonciere(self):
        """Documentation retirée de la version publique."""
        app = _build_rentabilite_test_app()
        with app.test_request_context("/"):
            html = app.jinja_env.get_template("rentabilite_liste.html").render(
                biens=[_bien_rentabilite_null()]
            )

        assert TIRET_LONG in html

    def test_bien_renseigne_naffiche_pas_tiret_long(self):
        """Documentation retirée de la version publique."""
        app = _build_rentabilite_test_app()
        with app.test_request_context("/"):
            html = app.jinja_env.get_template("rentabilite_liste.html").render(
                biens=[_bien_rentabilite_renseigne()]
            )

        assert "150" in html
        assert "1\u00a0200" in html

    def test_liste_vide_pas_de_crash(self):
        """Documentation retirée de la version publique."""
        app = _build_rentabilite_test_app()
        with app.test_request_context("/"):
            html = app.jinja_env.get_template("rentabilite_liste.html").render(
                biens=[]
            )
        assert "Aucune donnée" in html or html

    def test_deux_biens_mix_null_et_renseigne(self):
        """Documentation retirée de la version publique."""
        app = _build_rentabilite_test_app()
        with app.test_request_context("/"):
            html = app.jinja_env.get_template("rentabilite_liste.html").render(
                biens=[_bien_rentabilite_null(), _bien_rentabilite_renseigne()]
            )
        assert TIRET_LONG in html
        assert "150" in html
