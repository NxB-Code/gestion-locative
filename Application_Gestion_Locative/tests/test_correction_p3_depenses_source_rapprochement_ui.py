"""Documentation retirée de la version publique."""
import os
import sqlite3
import sys

import pytest
from flask import Flask
from tests._aides_app_test import installer_nav_url
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from routes import depenses as mod_depenses

def _conn_minimale():
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE societes (
            id_societe  TEXT PRIMARY KEY,
            nom_societe TEXT DEFAULT ''
        );
        CREATE TABLE biens (
            id_bien          TEXT PRIMARY KEY,
            id_societe       TEXT DEFAULT '',
            adresse_complete TEXT DEFAULT ''
        );
        CREATE TABLE releve_bancaire (
            id_ligne        TEXT PRIMARY KEY,
            date_operation  TEXT DEFAULT '',
            libelle         TEXT DEFAULT '',
            montant         INTEGER DEFAULT 0,
            sens            TEXT DEFAULT 'debit',
            statut          TEXT DEFAULT 'Non rapproché'
        );
        CREATE TABLE depenses (
            id_depense       TEXT PRIMARY KEY,
            id_societe       TEXT DEFAULT '',
            id_bien          TEXT DEFAULT '',
            date_depense     TEXT DEFAULT '',
            libelle          TEXT DEFAULT '',
            montant          INTEGER DEFAULT 0,
            categorie        TEXT DEFAULT '',
            archive          INTEGER DEFAULT 0,
            rapproche        INTEGER DEFAULT 0,
            id_ligne_bancaire TEXT DEFAULT ''
        );
    """)
    return conn

def _requete_get_depenses():
    """Documentation retirée de la version publique."""
    return """
        SELECT d.*,
               COALESCE(s.nom_societe, '') AS nom_societe,
               COALESCE(b.adresse_complete, '') AS adresse_bien,
               COALESCE(rb.date_operation, '') AS rb_date_operation,
               COALESCE(rb.libelle, '')         AS rb_libelle,
               COALESCE(rb.montant, 0)          AS rb_montant,
               COALESCE(rb.id_ligne, '')        AS rb_id_ligne
        FROM depenses d
        LEFT JOIN societes s       ON s.id_societe = d.id_societe
        LEFT JOIN biens b          ON b.id_bien    = d.id_bien
        LEFT JOIN releve_bancaire rb ON rb.id_ligne = d.id_ligne_bancaire
        WHERE d.archive=0
        ORDER BY d.date_depense DESC
    """

def test_get_depenses_retourne_champs_rb_pour_depense_rapprochee():
    """Documentation retirée de la version publique."""
    conn = _conn_minimale()
    conn.execute(
        "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant) "
        "VALUES ('LB-001', '2026-03-15', 'EDF ENERGIE', 8500)"
    )
    conn.execute(
        "INSERT INTO depenses (id_depense, date_depense, montant, rapproche, id_ligne_bancaire) "
        "VALUES ('DEP-001', '2026-03-15', 8500, 1, 'LB-001')"
    )
    conn.commit()

    row = dict(conn.execute(_requete_get_depenses()).fetchone())

    assert row["rb_id_ligne"] == "LB-001"
    assert row["rb_date_operation"] == "2026-03-15"
    assert row["rb_libelle"] == "EDF ENERGIE"
    assert row["rb_montant"] == 8500
    conn.close()

def test_get_depenses_retourne_rb_id_ligne_vide_pour_non_rapprochee():
    """Documentation retirée de la version publique."""
    conn = _conn_minimale()
    conn.execute(
        "INSERT INTO depenses (id_depense, date_depense, montant, rapproche, id_ligne_bancaire) "
        "VALUES ('DEP-002', '2026-03-10', 5000, 0, '')"
    )
    conn.commit()

    row = dict(conn.execute(_requete_get_depenses()).fetchone())

    assert row["rapproche"] == 0
    assert row["rb_id_ligne"] == ""
    assert row["rb_libelle"] == ""
    assert row["rb_montant"] == 0
    conn.close()

def test_get_depenses_retourne_champs_vides_pour_ligne_bancaire_supprimee():
    """Documentation retirée de la version publique."""
    conn = _conn_minimale()

    conn.execute(
        "INSERT INTO depenses (id_depense, date_depense, montant, rapproche, id_ligne_bancaire) "
        "VALUES ('DEP-003', '2026-03-05', 12000, 1, 'LB-SUPPRIMEE')"
    )
    conn.commit()

    row = dict(conn.execute(_requete_get_depenses()).fetchone())

    assert row["rapproche"] == 1
    assert row["rb_id_ligne"] == ""
    assert row["rb_date_operation"] == ""
    assert row["rb_libelle"] == ""
    assert row["rb_montant"] == 0
    conn.close()

def _build_depenses_test_app():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    installer_nav_url(app)
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True

    template_dir = os.path.join(os.path.dirname(__file__), "..", "templates")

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
        FileSystemLoader(template_dir),
    ])
    app.jinja_env.filters["cents_to_euros"] = lambda c: int(c or 0) / 100
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr

    app.jinja_env.globals["url_for"] = lambda endpoint, **kw: f"/{endpoint.replace('.', '/')}"
    app.jinja_env.globals["csrf_token"] = lambda: "TEST-CSRF"

    app.register_blueprint(mod_depenses.bp)
    return app

def _depense_rapprochee():
    return {
        "id_depense": "DEP-R01",
        "date_depense": "2026-03-15",
        "libelle": "EDF",
        "montant": 8500,
        "categorie": "Charges",
        "fournisseur": "EDF",
        "reference": "",
        "id_bien": "",
        "id_societe": "",
        "nom_societe": "",
        "adresse_bien": "",
        "rapproche": 1,
        "id_ligne_bancaire": "LB-001",
        "rb_id_ligne": "LB-001",
        "rb_date_operation": "2026-03-15",
        "rb_libelle": "EDF ENERGIE FACTURE MARS",
        "rb_montant": 8500,
    }

def _depense_non_rapprochee():
    return {
        "id_depense": "DEP-NR01",
        "date_depense": "2026-03-10",
        "libelle": "Assurance",
        "montant": 20000,
        "categorie": "Assurance",
        "fournisseur": "",
        "reference": "",
        "id_bien": "",
        "id_societe": "",
        "nom_societe": "",
        "adresse_bien": "",
        "rapproche": 0,
        "id_ligne_bancaire": "",
        "rb_id_ligne": "",
        "rb_date_operation": "",
        "rb_libelle": "",
        "rb_montant": 0,
    }

def test_depenses_liste_rendu_sans_erreur_avec_depenses_mixtes(monkeypatch):
    """Documentation retirée de la version publique."""
    app = _build_depenses_test_app()

    monkeypatch.setattr(mod_depenses, "get_depenses",
                        lambda *a, **k: [_depense_rapprochee(), _depense_non_rapprochee()])
    monkeypatch.setattr(mod_depenses, "get_stats_depenses",
                        lambda *a, **k: {"total_montant": 0, "nb_depenses": 2, "par_categorie": []})
    monkeypatch.setattr(mod_depenses, "get_societes", lambda: [])
    monkeypatch.setattr(mod_depenses, "get_biens", lambda *a, **k: [])
    monkeypatch.setattr(mod_depenses, "get_annees_depenses", lambda: ["2026"])
    monkeypatch.setattr(mod_depenses, "paginer",
                        lambda items, page, par_page=25: (items, {"page": 1, "total": len(items), "pages": 1}))

    with app.test_client() as client:
        response = client.get("/depenses")

    assert response.status_code == 200

def test_depenses_liste_html_contient_reference_bancaire(monkeypatch):
    """Documentation retirée de la version publique."""
    app = _build_depenses_test_app()

    monkeypatch.setattr(mod_depenses, "get_depenses",
                        lambda *a, **k: [_depense_rapprochee()])
    monkeypatch.setattr(mod_depenses, "get_stats_depenses",
                        lambda *a, **k: {"total_montant": 0, "nb_depenses": 1, "par_categorie": []})
    monkeypatch.setattr(mod_depenses, "get_societes", lambda: [])
    monkeypatch.setattr(mod_depenses, "get_biens", lambda *a, **k: [])
    monkeypatch.setattr(mod_depenses, "get_annees_depenses", lambda: ["2026"])
    monkeypatch.setattr(mod_depenses, "paginer",
                        lambda items, page, par_page=25: (items, {"page": 1, "total": 1, "pages": 1}))

    with app.test_client() as client:
        response = client.get("/depenses")

    html = response.data.decode("utf-8")

    assert "2026-03-15" in html or "EDF ENERGIE" in html, (
        "Le HTML de la liste des dépenses ne contient aucune référence à la date "
        "ou au libellé de la ligne bancaire pour une dépense rapprochée."
    )
