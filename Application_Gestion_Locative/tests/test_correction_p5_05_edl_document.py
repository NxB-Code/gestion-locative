"""Documentation retirée de la version publique."""
import io
import os
import sqlite3
from datetime import datetime

import pytest
from flask import Flask
from tests._aides_app_test import installer_nav_url
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

TEMPLATES_DIR = os.path.join(
    os.path.dirname(__file__), "..", "templates"
)

def _build_edl_test_app():
    """Documentation retirée de la version publique."""
    from routes import edl as mod_edl

    app = Flask(__name__, template_folder=TEMPLATES_DIR)
    installer_nav_url(app)
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False

    loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% with messages = get_flashed_messages(with_categories=true) %}"
                "{% if messages %}"
                "{% for category, message in messages %}"
                "<div class='flash {{ category }}'>{{ message }}</div>"
                "{% endfor %}{% endif %}{% endwith %}"
                "{% block content %}{% endblock %}"
                "{% block scripts %}{% endblock %}"
            )
        }),
        FileSystemLoader(TEMPLATES_DIR),
    ])
    app.jinja_loader = loader
    app.jinja_env.globals["csrf_token"] = lambda: "TEST-CSRF"

    app.jinja_env.globals["now"] = datetime.now()

    @app.route("/biens", endpoint="biens_liste")
    def biens_liste_stub():
        return ""

    app.register_blueprint(mod_edl.bp)
    return app

def _seed_base_edl(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ("soc_edl_test", "SCI EDL Test"),
    )
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, adresse_complete, id_societe, loyer_hc_base, charges_base, surface_m2, archive)
        VALUES ('BIEN-EDL', '1 rue EDL Test', 'soc_edl_test', 70000, 6000, 50.0, 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete,
             id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('LOC-EDL', 'Jean Dupont',
                'BIEN-EDL',
                '2026-01-01', '2027-01-01', 'Actif',
                70000, 6000, 70000, 70000, 0, 6000)
    """)
    conn.commit()
    conn.close()

def test_post_edl_sans_fichier_refuse(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core
    import routes.edl as mod_edl

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_base_edl(db_test)

    monkeypatch.setattr(
        mod_edl,
        "get_bien",
        lambda id_bien: {"id_bien": id_bien, "adresse_complete": "1 rue EDL Test"},
    )

    monkeypatch.setattr(
        mod_edl,
        "fetchall",
        lambda q, p=(): [{"id_locataire": "LOC-EDL", "identite_complete": "Jean Dupont"}],
    )

    app = _build_edl_test_app()
    with app.test_client() as client:
        resp = client.post(
            "/bien/BIEN-EDL/edl/nouveau",
            data={
                "id_locataire": "LOC-EDL",
                "date_edl": "2026-04-12",
                "type_edl": "Entree",
                "realise_par": "",

            },
            content_type="multipart/form-data",
            follow_redirects=False,
        )
    html = resp.data.decode("utf-8")

    assert resp.status_code == 200, f"Attendu 200, obtenu {resp.status_code}"

    assert (
        "Le document de l'état des lieux est obligatoire" in html
        or "Le document de l&#39;" in html
        or "document" in html.lower() and "obligatoire" in html
    ), "Message flash danger attendu mais absent du HTML"

    conn = sqlite3.connect(db_test)
    count = conn.execute(
        "SELECT COUNT(*) FROM etats_lieux WHERE id_bien='BIEN-EDL'"
    ).fetchone()[0]
    conn.close()
    assert count == 0, f"Aucun EDL ne doit être inséré, trouvé {count}"

def test_post_edl_avec_fichier_reussit(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core
    import routes.edl as mod_edl

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_base_edl(db_test)

    conn = sqlite3.connect(db_test)
    conn.execute(
        "PRAGMA foreign_keys = OFF"
    )
    conn.execute("""
        INSERT INTO etats_lieux
            (id_edl, id_locataire, id_bien, type_edl, date_edl, realise_par,
             date_creation, statut,
             document_chemin, document_nom_affiche)
        VALUES (999, 'LOC-EDL', 'BIEN-EDL', 'Entree', '2026-04-12', '',
                '2026-04-12', 'Brouillon', '', '')
    """)
    conn.commit()
    conn.close()

    monkeypatch.setattr(mod_edl, "creer_etat_lieux", lambda *args, **kwargs: 999)

    monkeypatch.setattr(
        mod_edl,
        "get_bien",
        lambda id_bien: {"id_bien": id_bien, "adresse_complete": "1 rue EDL Test"},
    )

    monkeypatch.setattr(
        mod_edl,
        "fetchall",
        lambda q, p=(): [{"id_locataire": "LOC-EDL", "identite_complete": "Jean Dupont"}],
    )

    monkeypatch.setattr(
        mod_edl,
        "save_uploaded_file",
        lambda fichier, type_entite, id_entite: (
            "pv_edl_entree.pdf",
            f"edl/{id_entite}/pv_edl_entree.pdf",
        ),
    )

    app = _build_edl_test_app()
    with app.test_client() as client:
        resp = client.post(
            "/bien/BIEN-EDL/edl/nouveau",
            data={
                "id_locataire": "LOC-EDL",
                "date_edl": "2026-04-12",
                "type_edl": "Entree",
                "realise_par": "Huissier Test",
                "document_edl": (io.BytesIO(b"%PDF-1.4\n%%EOF\n"), "pv_edl_entree.pdf"),
            },
            content_type="multipart/form-data",
            follow_redirects=False,
        )

    assert resp.status_code == 302, f"Attendu 302, obtenu {resp.status_code}"

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT document_chemin, document_nom_affiche FROM etats_lieux WHERE id_edl=999"
    ).fetchone()
    conn.close()
    assert row is not None, "L'EDL id=999 n'est pas trouvé en base"
    doc_chemin, doc_nom = row
    assert doc_chemin and doc_chemin != "", \
        f"document_chemin doit être renseigné, obtenu : {doc_chemin!r}"
    assert doc_nom and doc_nom != "", \
        f"document_nom_affiche doit être renseigné, obtenu : {doc_nom!r}"
    assert "pv_edl_entree.pdf" in doc_nom, \
        f"Le nom du fichier doit contenir 'pv_edl_entree.pdf', obtenu : {doc_nom!r}"
    assert "edl" in doc_chemin.replace("\\", "/").lower(), \
        f"Le chemin doit inclure 'edl', obtenu : {doc_chemin!r}"

def test_migration_colonnes_document_presentes(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    colonnes = [row[1] for row in conn.execute("PRAGMA table_info(etats_lieux)").fetchall()]
    conn.close()
    assert "document_chemin" in colonnes, \
        f"Colonne document_chemin absente de etats_lieux. Colonnes présentes : {colonnes}"
    assert "document_nom_affiche" in colonnes, \
        f"Colonne document_nom_affiche absente de etats_lieux. Colonnes présentes : {colonnes}"
