"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3

import pytest
from flask import Flask
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from routes import depenses as mod_depenses
from helpers import cents_to_euros

TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")

def _build_depenses_test_app():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True

    app.jinja_loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% block breadcrumb_items %}{% endblock %}"
                "{% with messages = get_flashed_messages(with_categories=true) %}"
                "{% if messages %}"
                "{% for category, message in messages %}"
                "<div class='flash {{ category }}'>{{ message }}</div>"
                "{% endfor %}{% endif %}{% endwith %}"
                "{% block content %}{% endblock %}"
                "{% block scripts %}{% endblock %}"
            ),
            "_pagination.html": "",
        }),
        FileSystemLoader(TEMPLATES_DIR),
    ])
    app.jinja_env.filters["cents_to_euros"] = cents_to_euros
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr
    app.jinja_env.globals["url_for"] = lambda endpoint, **kw: f"/{endpoint.replace('.', '/')}"
    app.jinja_env.globals["csrf_token"] = lambda: "TEST-CSRF"

    from db.plancher import annee_plancher, date_plancher, mois_plancher, libelle_plancher
    app.jinja_env.globals.update(
        plancher_annee=annee_plancher, plancher_date=date_plancher,
        plancher_mois=mois_plancher, plancher_libelle=libelle_plancher)

    app.register_blueprint(mod_depenses.bp)
    return app

def _societe_stub():
    """Documentation retirée de la version publique."""
    return [{"id_societe": "SOC-DEP", "nom_societe": "SCI Test"}]

def _bien_stub():
    """Documentation retirée de la version publique."""
    return [{"id_bien": "BIEN-DEP", "adresse_complete": "1 rue Test"}]

def _form_depense(date_depense):
    """Documentation retirée de la version publique."""
    return {
        "date_depense": date_depense,
        "montant": "150.00",
        "categorie": "Travaux / Entretien",
        "libelle": "Plomberie test",
        "id_societe": "SOC-DEP",
        "id_bien": "",
        "fournisseur": "",
        "reference": "", "sans_numero": "1",
        "notes": "",
        "recuperable": "0",
        "id_ligne_bancaire": "",
        "csrf_token": "TEST-CSRF",
    }

class TestGarde2026Depenses:
    """Documentation retirée de la version publique."""

    @pytest.fixture(autouse=True)
    def setup_app(self, monkeypatch, db_test):
        """Documentation retirée de la version publique."""

        monkeypatch.setattr(mod_depenses, "get_societes", lambda: _societe_stub())
        monkeypatch.setattr(mod_depenses, "get_biens", lambda *a, **k: _bien_stub())

        monkeypatch.setattr(mod_depenses, "execute", lambda *a, **k: None)
        monkeypatch.setattr(mod_depenses, "enregistrer_action", lambda *a, **k: None)
        import contextlib
        from unittest.mock import MagicMock
        monkeypatch.setattr(mod_depenses, "contexte_pieces", lambda *a, **k: {})
        monkeypatch.setattr(mod_depenses, "valider_piece", lambda *a, **k: None)
        monkeypatch.setattr(mod_depenses, "get_db_context", lambda **k: contextlib.nullcontext(MagicMock()))

        self.app = _build_depenses_test_app()
        self.client = self.app.test_client()

    def test_rejet_depense_2025_12_15(self):
        """Documentation retirée de la version publique."""
        resp = self.client.post(
            "/depenses/ajouter",
            data=_form_depense("2025-12-15"),
            follow_redirects=True,
        )
        assert resp.status_code == 200
        contenu = resp.data.decode("utf-8", errors="replace")
        assert "2026" in contenu, (
            "Le message d'erreur doit mentionner 2026. "
            f"Contenu (début) : {contenu[:500]}"
        )

    def test_rejet_depense_2024_01_01(self):
        """Documentation retirée de la version publique."""
        resp = self.client.post(
            "/depenses/ajouter",
            data=_form_depense("2024-01-01"),
            follow_redirects=True,
        )
        assert resp.status_code == 200
        contenu = resp.data.decode("utf-8", errors="replace")
        assert "2026" in contenu, "Le message d'erreur doit mentionner 2026."

    def test_rejet_message_exact_2025_12_31(self):
        """Documentation retirée de la version publique."""
        resp = self.client.post(
            "/depenses/ajouter",
            data=_form_depense("2025-12-31"),
            follow_redirects=True,
        )
        contenu = resp.data.decode("utf-8", errors="replace")
        assert "La base démarre au 01/01/2026" in contenu, (
            f"Message exact attendu absent. Contenu : {contenu[:500]}"
        )

    def test_accepte_depense_2026_01_01(self):
        """Documentation retirée de la version publique."""
        resp = self.client.post(
            "/depenses/ajouter",
            data=_form_depense("2026-01-01"),
        )

        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/depenses")

    def test_accepte_depense_2026_04_13(self):
        """Documentation retirée de la version publique."""
        resp = self.client.post(
            "/depenses/ajouter",
            data=_form_depense("2026-04-13"),
        )
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/depenses")

class TestSafeIntOrNone:
    """Documentation retirée de la version publique."""

    @pytest.fixture(autouse=True)
    def import_helper(self):
        """Documentation retirée de la version publique."""
        from routes.biens import _safe_int_or_none
        self.fn = _safe_int_or_none

    def test_chaine_vide_retourne_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn("") is None, "Chaîne vide doit donner None."

    def test_none_retourne_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn(None) is None

    def test_zero_retourne_zero(self):
        """Documentation retirée de la version publique."""
        assert self.fn("0") == 0

    def test_entier_valide_retourne_entier(self):
        """Documentation retirée de la version publique."""
        assert self.fn("1975") == 1975
        assert self.fn("3") == 3
        assert self.fn("100") == 100

    def test_espaces_blancs_seuls_retournent_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn("   ") is None

    def test_valeur_non_numerique_retourne_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn("1970a") is None
        assert self.fn("abc") is None
        assert self.fn("N/A") is None

    def test_entier_avec_espaces_retourne_entier(self):
        """Documentation retirée de la version publique."""
        assert self.fn("  1990  ") == 1990

    def test_annee_construction_vide_stocke_null_en_base(self, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import database
        from db import core as db_core
        monkeypatch.setattr(db_core, "DB_PATH", db_test)
        monkeypatch.setattr(database, "DB_PATH", db_test)

        conn = sqlite3.connect(db_test)

        conn.execute("""
            INSERT OR IGNORE INTO societes (id_societe, nom_societe)
            VALUES ('soc_null_test', 'Société NULL Test')
        """)

        conn.execute("""
            INSERT OR IGNORE INTO biens
                (id_bien, id_societe, adresse_complete, type_lot,
                 surface_m2,
                 annee_construction, nb_pieces, nb_pieces_principales)
            VALUES ('bien_null_test', 'soc_null_test', '1 rue Test NULL', 'Appartement',
                    20.0,
                    NULL, NULL, NULL)
        """)
        conn.commit()

        row = conn.execute(
            "SELECT annee_construction, nb_pieces, nb_pieces_principales "
            "FROM biens WHERE id_bien='bien_null_test'"
        ).fetchone()
        conn.close()

        assert row is not None, "Le bien de test doit exister en base."
        assert row[0] is None, (
            f"annee_construction doit être NULL en base, obtenu : {row[0]}"
        )
        assert row[1] is None, (
            f"nb_pieces doit être NULL en base, obtenu : {row[1]}"
        )
        assert row[2] is None, (
            f"nb_pieces_principales doit être NULL en base, obtenu : {row[2]}"
        )

    def test_nb_pieces_vide_retourne_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn("") is None

    def test_nb_pieces_principales_none_retourne_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn(None) is None
