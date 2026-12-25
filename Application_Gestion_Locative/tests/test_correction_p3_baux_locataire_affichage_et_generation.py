"""Documentation retirée de la version publique."""
import io
import sqlite3
from html import escape
from pathlib import Path

from flask import Flask

from routes import baux, locataires

TEMPLATES_DIR = str(Path(__file__).resolve().parent.parent / "templates")

def _build_app():
    """Documentation retirée de la version publique."""
    app = Flask(__name__, template_folder=TEMPLATES_DIR)
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False

    @app.route("/locataires", endpoint="locataires_liste")
    def locataires_liste_stub():
        return ""

    @app.route("/dashboard", endpoint="dashboard.index")
    def dashboard_index_stub():
        return ""

    @app.route("/", endpoint="index")
    def index_stub():
        return ""

    simple_endpoints = [
        "avis_liste",
        "biens_liste",
        "cartographie_patrimoine",
        "depenses_liste",
        "dg_liste",
        "documents_liste",
        "flux_generer",
        "flux_liste",
        "parametres_hub",
        "quittances_liste",
        "rapprochement",
        "recherche",
        "regularisation_liste",
        "relances_liste",
        "rentabilite_liste",
        "revision_liste",
        "saisie_guidee",
        "societes_liste",
        "tresorerie",
    ]
    for endpoint in simple_endpoints:
        app.add_url_rule(f"/{endpoint}", endpoint=endpoint, view_func=lambda endpoint=endpoint: escape(endpoint))

    for bp_name, endpoint_name in [
        ("fiscal", "fiscal_hub"),
        ("juridique", "indices_hub"),
        ("locatif", "conges_liste"),
        ("locatif", "contentieux_liste"),
        ("locatif", "rapports_liste"),

        ("gestionnaires", "gestionnaires_liste"),

        ("syndics", "syndics_liste"),

        ("comptabilite", "dashboard"),
        ("comptabilite", "cockpit_pre_comptabilite_hub"),
        ("comptabilite", "vue_entite_hub"),
        ("comptabilite", "alertes"),
        ("comptabilite", "rapprochements_liste"),
        ("comptabilite", "categories_comptables_lecture"),

        ("comptabilite", "vue_bien_hub"),
    ]:
        blueprint = next((bp for bp in app.blueprints.values() if bp.name == bp_name), None)
        if blueprint is None:
            from flask import Blueprint

            blueprint = Blueprint(bp_name, __name__)
            app.register_blueprint(blueprint)
        app.add_url_rule(
            f"/{bp_name}/{endpoint_name}",
            endpoint=f"{bp_name}.{endpoint_name}",
            view_func=lambda bp_name=bp_name, endpoint_name=endpoint_name: escape(f"{bp_name}.{endpoint_name}"),
        )

    app.jinja_env.globals["csrf_token"] = lambda: ""
    app.jinja_env.filters["slug"] = lambda value: str(value or "").replace(" ", "-")
    app.jinja_env.filters["cents_to_euros"] = lambda value: (value or 0) / 100
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr

    app.register_blueprint(locataires.bp)
    app.register_blueprint(baux.bp)
    return app

def _seed_dpe_valide(conn):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier,"
        " date_emission, statut) VALUES ('DPE-P3', 'bien', 'BIEN-TEST', 'diagnostic_dpe',"
        " 'dpe-p3.pdf', '2024-01-01', 'Valide')"
    )

def _seed_societe_bien_locataire(conn, id_locataire="LOC-P3"):
    """Documentation retirée de la version publique."""
    conn.execute(
        """
        INSERT INTO societes (
            id_societe, nom_societe, regime_fiscal, forme_juridique,
            adresse_siege, representant_legal, siret
        ) VALUES (
            'SCI-TEST', 'SCI Test', 'IR', 'SCI',
            '1 rue des Tests', 'Mme Test', '12345678901234'
        )
        """
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, statut_bien, archive, zone_tendue
        ) VALUES (
            'BIEN-TEST', 'SCI-TEST', '1 rue des Tests', 'Appartement', 'Vide',
            42, 80000, 5000, 'Occupé', 0, 0
        )
        """
    )
    conn.execute(
        """
        INSERT INTO locataires (
            id_locataire, id_bien_affecte, identite_complete,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail,
            depot_garantie, nb_mois_dg, loyer_hc_indexe, type_charges, statut_locataire
        ) VALUES (?, 'BIEN-TEST', 'Alice Martin',
                  '2026-01-01', '2027-01-01', 80000, 5000,
                  80000, 1, 80000, 'Provision', 'Actif')
        """,
        (id_locataire,),
    )
    conn.commit()

def _add_document(conn, id_locataire, categorie="bail", nom_fichier="bail.pdf"):
    """Documentation retirée de la version publique."""
    conn.execute(
        """
        INSERT INTO documents_locataire (
            id_locataire, categorie, nom_fichier, chemin_fichier, date_ajout
        ) VALUES (?, ?, ?, ?, '2026-04-12')
        """,
        (id_locataire, categorie, nom_fichier, f"docs_locataire/{id_locataire}/{nom_fichier}"),
    )
    conn.commit()

def _count_baux(db_path, id_locataire):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM baux WHERE id_locataire = ?",
            (id_locataire,),
        ).fetchone()
        return row[0]
    finally:
        conn.close()

def _latest_bail(db_path, id_locataire):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(
            "SELECT * FROM baux WHERE id_locataire = ? ORDER BY id_bail DESC LIMIT 1",
            (id_locataire,),
        ).fetchone()
    finally:
        conn.close()

def test_affichage_docs_bail(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-DOCS")
        _add_document(conn, "LOC-DOCS")
    finally:
        conn.close()

    app = app_test.application
    client = app.test_client()

    response = client.get("/locataire/LOC-DOCS/baux")

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Documents de bail rattaches" in html
    assert "bail.pdf" in html

def test_affichage_docs_bail_absent(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-SANS-DOC")
    finally:
        conn.close()

    app = app_test.application
    client = app.test_client()

    response = client.get("/locataire/LOC-SANS-DOC/baux")

    assert response.status_code == 200
    assert "Documents de bail rattaches" not in response.get_data(as_text=True)

def test_apercu_ephemere_sans_persistance(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-EPHEMERE")
    finally:
        conn.close()

    monkeypatch.setattr(
        baux,
        "render_template",
        lambda template, **ctx: f"{template}|{ctx['bail']['statut']}",
    )
    app = _build_app()
    client = app.test_client()

    before = _count_baux(db_test, "LOC-EPHEMERE")
    response = client.post(
        "/locataire/LOC-EPHEMERE/baux/apercu-ephemere",
        data={"date_debut": "2026-01-01", "date_fin": "2027-01-01"},
    )
    after = _count_baux(db_test, "LOC-EPHEMERE")

    assert response.status_code == 200
    assert "Ephemere" in response.get_data(as_text=True)
    assert before == after == 0

def test_telechargement_ephemere_sans_persistance(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-DOCX")
        _seed_dpe_valide(conn)
        conn.commit()
    finally:
        conn.close()

    app = _build_app()
    client = app.test_client()

    before = _count_baux(db_test, "LOC-DOCX")
    response = client.post(
        "/locataire/LOC-DOCX/baux/telecharger-ephemere",

        data={"date_debut": "2026-01-01", "date_fin": "2027-01-01",
              "date_conclusion": "2025-12-15"},
    )
    after = _count_baux(db_test, "LOC-DOCX")

    assert response.status_code == 200
    assert response.mimetype == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert after == before == 0

def test_enregistrement_brouillon(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-BROUILLON")
        _seed_dpe_valide(conn)
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setattr(baux, "enregistrer_action", lambda *args, **kwargs: None)
    app = _build_app()
    client = app.test_client()

    response = client.post(
        "/locataire/LOC-BROUILLON/baux/enregistrer-brouillon",
        data={"date_debut": "2026-01-01", "date_fin": "2027-01-01",
              "date_conclusion": "2025-12-15"},
        follow_redirects=False,
    )
    row = _latest_bail(db_test, "LOC-BROUILLON")

    assert response.status_code == 302
    assert row["statut"] == "Brouillon"
    assert row["genere_app"] == 1

def test_modification_brouillon(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-MODIF")
        conn.execute(
            """
            INSERT INTO baux (
                id_locataire, version, type_bail, statut, date_generation,
                date_debut, date_fin, genere_app, notes
            ) VALUES (
                'LOC-MODIF', 1, 'Nouveau', 'Brouillon', '2026-04-12',
                '2026-01-01', '2027-01-01', 1, 'Avant'
            )
            """
        )
        conn.commit()
    finally:
        conn.close()

    app = app_test.application
    client = app.test_client()

    get_response = client.get("/bail/1/modifier")
    before = _count_baux(db_test, "LOC-MODIF")
    post_response = client.post(
        "/bail/1/modifier",
        data={"date_debut": "2026-02-01", "date_fin": "2027-02-01", "notes": "Après"},
        follow_redirects=False,
    )
    after = _count_baux(db_test, "LOC-MODIF")
    row = _latest_bail(db_test, "LOC-MODIF")

    assert get_response.status_code == 200
    assert "Modifier le brouillon" in get_response.get_data(as_text=True)
    assert post_response.status_code == 302
    assert before == after == 1
    assert row["date_debut"] == "2026-02-01"
    assert row["date_fin"] == "2027-02-01"
    assert row["notes"] == "Après"

def test_blocage_modification_bail_non_brouillon(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-IMPORTE")
        conn.execute(
            """
            INSERT INTO baux (
                id_locataire, version, type_bail, statut, date_generation,
                date_debut, date_fin, date_signature, genere_app
            ) VALUES (
                'LOC-IMPORTE', 1, 'Importé', 'Importé', '2026-04-12',
                '2026-01-01', '2027-01-01', '2025-12-15', 0
            )
            """
        )
        conn.commit()
    finally:
        conn.close()

    app = app_test.application
    client = app.test_client()

    response = client.post(
        "/bail/1/modifier",
        data={"date_debut": "2026-02-01", "date_fin": "2027-02-01"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "Seuls les brouillons peuvent etre modifies" in response.get_data(as_text=True)

def test_compatibilite_docs_bail_nom_affiche_ou_nom_fichier(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-NOMS")
    finally:
        conn.close()

    monkeypatch_docs = [
        {
            "id_document": 1,
            "categorie": "bail",
            "nom_fichier": "bail-a.pdf",
            "nom_affiche": "Bail A",
            "chemin_fichier": "docs_locataire/LOC-NOMS/bail-a.pdf",
            "date_ajout": "2026-04-12",
        },
        {
            "id_document": 2,
            "categorie": "bail",
            "nom_fichier": "bail-b.pdf",
            "chemin_fichier": "docs_locataire/LOC-NOMS/bail-b.pdf",
            "date_ajout": "2026-04-12",
        },
    ]

    original_get_documents = baux.get_documents_locataire
    baux.get_documents_locataire = lambda _id: monkeypatch_docs
    app = app_test.application
    client = app.test_client()

    try:
        response = client.get("/locataire/LOC-NOMS/baux")
        html = response.get_data(as_text=True)
    finally:
        baux.get_documents_locataire = original_get_documents

    assert response.status_code == 200
    assert "Bail A" in html
    assert "bail-b.pdf" in html

def test_validation_dates_routes_ephemeres_et_brouillon(db_test, monkeypatch, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-VALIDATION")
    finally:
        conn.close()

    monkeypatch.setattr(baux, "enregistrer_action", lambda *args, **kwargs: None)
    app = app_test.application
    client = app.test_client()

    for route in (
        "/locataire/LOC-VALIDATION/baux/apercu-ephemere",
        "/locataire/LOC-VALIDATION/baux/telecharger-ephemere",
        "/locataire/LOC-VALIDATION/baux/enregistrer-brouillon",
    ):
        response = client.post(route, data={"date_debut": "", "date_fin": "2027-01-01"}, follow_redirects=True)
        assert response.status_code == 200
        assert "date de debut est obligatoire" in response.get_data(as_text=True)

def test_non_regression_baux_importer(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, "LOC-IMPORT-ROUTE")
    finally:
        conn.close()

    monkeypatch.setattr(
        baux,
        "save_uploaded_file",
        lambda *args, **kwargs: ("bail-signe.pdf", "docs_locataire/LOC-IMPORT-ROUTE/bail/bail-signe.pdf"),
    )
    app = _build_app()
    client = app.test_client()

    response = client.post(
        "/locataire/LOC-IMPORT-ROUTE/baux/importer",
        data={
            "date_debut": "2026-01-01",
            "date_fin": "2027-01-01",
            "date_signature": "2025-12-15",
            "notes": "Import test",
            "fichier_bail": (io.BytesIO(b"%PDF-test"), "bail-signe.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    row = _latest_bail(db_test, "LOC-IMPORT-ROUTE")

    assert response.status_code == 302
    assert row["statut"] == "Importé"
    assert row["chemin_fichier"] == "docs_locataire/LOC-IMPORT-ROUTE/bail/bail-signe.pdf"
