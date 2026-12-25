import io
import os
import sqlite3
from datetime import datetime

from flask import Flask
from tests._aides_app_test import installer_nav_url
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader


TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")


def _build_edl_app():
    from routes import edl as mod_edl

    app = Flask(__name__, template_folder=TEMPLATES_DIR)
    installer_nav_url(app)
    app.secret_key = "test-edl-atomique"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    app.jinja_loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% with messages = get_flashed_messages(with_categories=true) %}"
                "{% for category, message in messages %}"
                "<div class='flash {{ category }}'>{{ message }}</div>"
                "{% endfor %}{% endwith %}"
                "{% block content %}{% endblock %}"
                "{% block scripts %}{% endblock %}"
            )
        }),
        FileSystemLoader(TEMPLATES_DIR),
    ])
    app.jinja_env.globals["csrf_token"] = lambda: "TEST-CSRF"
    app.jinja_env.globals["now"] = datetime.now()
    app.register_blueprint(mod_edl.bp)
    return app


def _seed_edl(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        ("SOC-EDL-H", "SCI EDL H"),
    )
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, adresse_complete, id_societe, loyer_hc_base, charges_base, surface_m2, archive)
        VALUES ('BIEN-EDL-H', '1 rue EDL H', 'SOC-EDL-H', 70000, 6000, 50.0, 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, adresse_complete, id_societe, loyer_hc_base, charges_base, surface_m2, archive)
        VALUES ('BIEN-AUTRE-H', '2 rue EDL H', 'SOC-EDL-H', 80000, 7000, 60.0, 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('LOC-EDL-H', 'Locataire EDL H', 'BIEN-EDL-H',
                '2026-01-01', '2027-01-01', 'Actif',
                70000, 6000, 70000, 70000, 0, 6000)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('LOC-AUTRE-H', 'Locataire Autre H', 'BIEN-AUTRE-H',
                '2026-01-01', '2027-01-01', 'Actif',
                80000, 7000, 80000, 80000, 0, 7000)
    """)
    conn.commit()
    conn.close()


def _count(db_path, table, where="1=1"):
    conn = sqlite3.connect(db_path)
    count = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}").fetchone()[0]
    conn.close()
    return count


def _upload_files(upload_dir):
    fichiers = []
    if os.path.isdir(upload_dir):
        for root, _, names in os.walk(upload_dir):
            fichiers.extend(os.path.join(root, name) for name in names)
    return fichiers


def _patch_upload_dir(monkeypatch, upload_dir):
    import helpers
    from routes import edl as mod_edl

    monkeypatch.setattr(helpers, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(mod_edl, "UPLOAD_DIR", str(upload_dir))


def test_get_nouveau_edl_repond_200(db_test, monkeypatch, tmp_path):
    _seed_edl(db_test)
    _patch_upload_dir(monkeypatch, tmp_path / "uploads")

    app = _build_edl_app()
    with app.test_client() as client:
        resp = client.get("/bien/BIEN-EDL-H/edl/nouveau")

    assert resp.status_code == 200


def test_post_edl_valide_cree_edl_pieces_elements_et_document(db_test, monkeypatch, tmp_path):
    _seed_edl(db_test)
    upload_dir = tmp_path / "uploads"
    _patch_upload_dir(monkeypatch, upload_dir)

    avant = _count(db_test, "etats_lieux", "id_bien='BIEN-EDL-H'")
    app = _build_edl_app()
    with app.test_client() as client:
        resp = client.post(
            "/bien/BIEN-EDL-H/edl/nouveau",
            data={
                "id_locataire": "LOC-EDL-H",
                "date_edl": "2026-05-02",
                "type_edl": "Entree",
                "realise_par": "Gestionnaire test",
                "document_edl": (io.BytesIO(b"%PDF-1.4\n%%EOF\n"), "edl.pdf"),
            },
            content_type="multipart/form-data",
            follow_redirects=False,
        )

    assert resp.status_code == 302
    assert "/edl/" in resp.headers["Location"]
    assert _count(db_test, "etats_lieux", "id_bien='BIEN-EDL-H'") == avant + 1

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    edl = conn.execute(
        "SELECT * FROM etats_lieux WHERE id_bien='BIEN-EDL-H' ORDER BY id_edl DESC LIMIT 1"
    ).fetchone()
    pieces = conn.execute("SELECT COUNT(*) FROM edl_pieces WHERE id_edl=?", (edl["id_edl"],)).fetchone()[0]
    elements = conn.execute("""
        SELECT COUNT(*)
        FROM edl_elements e
        JOIN edl_pieces p ON p.id_piece=e.id_piece
        WHERE p.id_edl=?
    """, (edl["id_edl"],)).fetchone()[0]
    conn.close()

    assert pieces > 0
    assert elements > 0
    assert edl["document_chemin"]
    assert edl["document_nom_affiche"] == "edl.pdf"
    assert os.path.exists(upload_dir / edl["document_chemin"])


def test_post_edl_locataire_invalide_refuse_sans_insertion_ni_fichier(db_test, monkeypatch, tmp_path):
    _seed_edl(db_test)
    upload_dir = tmp_path / "uploads"
    _patch_upload_dir(monkeypatch, upload_dir)
    app = _build_edl_app()

    for id_locataire in ("LOC-INEXISTANT-H", "LOC-AUTRE-H"):
        avant = _count(db_test, "etats_lieux", "id_bien='BIEN-EDL-H'")
        with app.test_client() as client:
            resp = client.post(
                "/bien/BIEN-EDL-H/edl/nouveau",
                data={
                    "id_locataire": id_locataire,
                    "date_edl": "2026-05-02",
                    "type_edl": "Entree",
                    "realise_par": "Gestionnaire test",
                    "document_edl": (io.BytesIO(b"%PDF-1.4\n%%EOF\n"), f"{id_locataire}.pdf"),
                },
                content_type="multipart/form-data",
                follow_redirects=False,
            )

        assert resp.status_code == 200
        assert _count(db_test, "etats_lieux", "id_bien='BIEN-EDL-H'") == avant
        assert _upload_files(upload_dir) == []


def test_creer_etat_lieux_rollback_si_piece_ou_element_echoue(db_test, monkeypatch):
    import database
    import db.gestion as gestion

    _seed_edl(db_test)
    monkeypatch.setattr(gestion, "PIECES_TYPE_EDL", {"Piece test": [None]})

    try:
        database.creer_etat_lieux("LOC-EDL-H", "BIEN-EDL-H", "Entree", "2026-05-02", "")
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("La creation EDL devait echouer sur un element invalide.")

    assert _count(db_test, "etats_lieux", "id_bien='BIEN-EDL-H'") == 0


def test_post_edl_echec_rattachement_document_nettoie_edl_et_fichier(db_test, monkeypatch, tmp_path):
    _seed_edl(db_test)
    upload_dir = tmp_path / "uploads"
    _patch_upload_dir(monkeypatch, upload_dir)

    from routes import edl as mod_edl

    execute_original = mod_edl.execute

    def execute_avec_echec_update(query, params=()):
        if query.strip().upper().startswith("UPDATE ETATS_LIEUX SET DOCUMENT_CHEMIN"):
            raise sqlite3.OperationalError("echec rattachement document")
        return execute_original(query, params)

    monkeypatch.setattr(mod_edl, "execute", execute_avec_echec_update)

    app = _build_edl_app()
    with app.test_client() as client:
        resp = client.post(
            "/bien/BIEN-EDL-H/edl/nouveau",
            data={
                "id_locataire": "LOC-EDL-H",
                "date_edl": "2026-05-02",
                "type_edl": "Entree",
                "realise_par": "Gestionnaire test",
                "document_edl": (io.BytesIO(b"%PDF-1.4\n%%EOF\n"), "edl_fail.pdf"),
            },
            content_type="multipart/form-data",
            follow_redirects=False,
        )

    assert resp.status_code == 200
    assert _count(db_test, "etats_lieux", "id_bien='BIEN-EDL-H'") == 0
    assert _upload_files(upload_dir) == []
