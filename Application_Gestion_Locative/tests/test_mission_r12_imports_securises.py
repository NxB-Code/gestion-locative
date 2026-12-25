"""Documentation retirée de la version publique."""
import io
import sqlite3
import tempfile

import pytest

@pytest.fixture(autouse=True)
def _import_acemoney_allume(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.dashboard.ACEMONEY_OUVERT', True)

@pytest.fixture(autouse=True)
def _temp_isole(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    dossier = tmp_path / 'temp_prod'
    dossier.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(dossier))

def _insert_societe(conn, id_societe="SOC_R12"):
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
        VALUES (?, 'Societe R12', 'SCI', 'IR', 0)
        """,
        (id_societe,),
    )

def test_import_excel_apercu_ne_declenche_aucune_ecriture(app_test, db_test, monkeypatch):
    import importer
    from routes import dashboard

    def fake_importer_excel(chemin, mode="insert", dry_run=False):
        assert dry_run is True
        return {
            "stats": {"societes": 1, "societes_a_creer": 1, "societes_a_modifier": 0},
            "erreurs": {},
            "dry_run": True,
        }

    monkeypatch.setattr(importer, "importer_excel", fake_importer_excel)

    conn = sqlite3.connect(db_test)
    try:
        avant = conn.execute("SELECT COUNT(*) FROM societes").fetchone()[0]
    finally:
        conn.close()
    assert avant == 0

    response = app_test.post(
        "/import",
        data={"mode": "insert", "fichier": (io.BytesIO(b"excel"), "donnees.xlsx")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Aperçu avant écriture" in body

    conn = sqlite3.connect(db_test)
    try:
        apres = conn.execute("SELECT COUNT(*) FROM societes").fetchone()[0]
    finally:
        conn.close()
    assert apres == 0, "L'aperçu Excel ne doit déclencher aucune écriture en base"

def test_import_excel_confirmation_avec_jeton_valide_declenche_ecriture(app_test, monkeypatch):
    import importer
    from routes import dashboard

    appels = []

    def fake_importer_excel(chemin, mode="insert", dry_run=False):
        appels.append(dry_run)
        if dry_run:
            return {"stats": {"societes": 1}, "erreurs": {}, "dry_run": True}
        return {"stats": {"societes": 1}, "erreurs": {}, "resume": "1 société importée"}

    monkeypatch.setattr(importer, "importer_excel", fake_importer_excel)

    preview = app_test.post(
        "/import",
        data={"mode": "insert", "fichier": (io.BytesIO(b"excel"), "donnees.xlsx")},
        content_type="multipart/form-data",
    )
    assert preview.status_code == 200
    assert appels == [True]

    with app_test.session_transaction() as sess:
        token = sess["excel_import_preview"]["token"]

    confirmation = app_test.post(
        "/import",
        data={"excel_action": "confirm", "excel_preview_token": token},
    )

    assert confirmation.status_code == 302
    assert appels == [True, False]

    assert "/import/rapport/" in confirmation.headers.get("Location", "")

def test_import_excel_confirmation_sans_jeton_est_refusee(app_test):
    response = app_test.post("/import", data={"excel_action": "confirm"})
    assert response.status_code == 302
    with app_test.session_transaction() as sess:
        flashes = sess.get("_flashes", [])
    assert any("invalide" in msg.lower() or "expir" in msg.lower() for _, msg in flashes)

def test_import_excel_rechargement_apercu_sans_revalider_ne_reecrit_rien(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import importer

    def fake_importer_excel(chemin, mode="insert", dry_run=False):
        return {"stats": {"societes": 1}, "erreurs": {}, "dry_run": dry_run}

    monkeypatch.setattr(importer, "importer_excel", fake_importer_excel)

    app_test.post(
        "/import",
        data={"mode": "insert", "fichier": (io.BytesIO(b"excel"), "donnees.xlsx")},
        content_type="multipart/form-data",
    )

    reload_response = app_test.get("/import")
    assert reload_response.status_code == 200

    conn = sqlite3.connect(db_test)
    try:
        apres = conn.execute("SELECT COUNT(*) FROM societes").fetchone()[0]
    finally:
        conn.close()
    assert apres == 0

def test_import_acemoney_apercu_liste_categories_non_reconnues(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn)
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n"
        "01/04/2026,Frais divers,Fournisseur X,Achat materiel,50.00,,1000.00\n"
        "02/04/2026,Abonnement,Fournisseur Y,Abonnement logiciel,20.00,,980.00\n"
        "03/04/2026,Cadeaux clients,Fournisseur Z,Cadeau,30.00,,950.00\n"
        "04/04/2026,Travaux,Artisan Test,Reparation,45.00,,905.00\n"
    )

    response = app_test.post(
        "/import/acemoney",
        data={
            "id_societe": "SOC_R12",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "acemoney.csv"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Catégories non reconnues" in body or "categories non reconnues" in body.lower()

    assert "Frais divers" in body
    assert "Abonnement" in body
    assert "Cadeaux clients" in body
    assert "SOC_R12" in body

    with app_test.session_transaction() as sess:
        preview_payload = sess["acemoney_import_preview"]
    assert preview_payload["id_societe"] == "SOC_R12"

    conn = sqlite3.connect(db_test)
    try:
        avant = conn.execute("SELECT COUNT(*) FROM releve_bancaire").fetchone()[0]
        avant_dep = conn.execute("SELECT COUNT(*) FROM depenses").fetchone()[0]
    finally:
        conn.close()
    assert avant == 0
    assert avant_dep == 0

def test_import_acemoney_categorie_reconnue_absente_de_la_liste_non_reconnues(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn)
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n"
        "01/04/2026,Assurance,Assureur Test,Prime annuelle,120.00,,880.00\n"
    )

    response = app_test.post(
        "/import/acemoney",
        data={
            "id_societe": "SOC_R12",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "acemoney.csv"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "0</div>" in body
    assert "import-acemoney-categories-non-reconnues" not in body

def test_import_acemoney_confirmation_avec_reclassement_manuel_applique_categorie_choisie(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn)
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n"
        "01/04/2026,Frais divers,Fournisseur X,Achat materiel,50.00,,1000.00\n"
    )

    preview = app_test.post(
        "/import/acemoney",
        data={
            "id_societe": "SOC_R12",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "acemoney.csv"),
        },
        content_type="multipart/form-data",
    )
    assert preview.status_code == 200

    with app_test.session_transaction() as sess:
        token = sess["acemoney_import_preview"]["token"]

    confirmation = app_test.post(
        "/import/acemoney",
        data={
            "acemoney_action": "confirm",
            "acemoney_preview_token": token,
            "reclassement__frais divers": "Frais de gestion",
        },
    )
    assert confirmation.status_code == 302

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        depense = conn.execute(
            "SELECT categorie FROM depenses WHERE id_societe = 'SOC_R12'"
        ).fetchone()
    finally:
        conn.close()
    assert depense["categorie"] == "Frais de gestion"

def test_import_acemoney_sans_reclassement_bascule_sur_autre_par_defaut(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn)
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n"
        "01/04/2026,Frais divers,Fournisseur X,Achat materiel,50.00,,1000.00\n"
    )

    preview = app_test.post(
        "/import/acemoney",
        data={
            "id_societe": "SOC_R12",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "acemoney.csv"),
        },
        content_type="multipart/form-data",
    )
    assert preview.status_code == 200

    with app_test.session_transaction() as sess:
        token = sess["acemoney_import_preview"]["token"]

    confirmation = app_test.post(
        "/import/acemoney",
        data={"acemoney_action": "confirm", "acemoney_preview_token": token},
    )
    assert confirmation.status_code == 302

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        depense = conn.execute(
            "SELECT categorie FROM depenses WHERE id_societe = 'SOC_R12'"
        ).fetchone()
    finally:
        conn.close()
    assert depense["categorie"] == "Autre"

def test_import_acemoney_confirmation_sans_jeton_est_refusee(app_test):
    response = app_test.post(
        "/import/acemoney",
        data={"acemoney_action": "confirm"},
    )
    assert response.status_code == 302
    with app_test.session_transaction() as sess:
        flashes = sess.get("_flashes", [])
    assert any("invalide" in msg.lower() or "expir" in msg.lower() for _, msg in flashes)

def test_import_acemoney_reimport_meme_fichier_ne_cree_pas_de_doublon(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn)
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n"
        "01/04/2026,Travaux,Artisan Test,Reparation,45.00,,905.00\n"
    )

    def _importer_et_confirmer():
        preview = app_test.post(
            "/import/acemoney",
            data={
                "id_societe": "SOC_R12",
                "fichier": (io.BytesIO(csv_body.encode("utf-8")), "acemoney.csv"),
            },
            content_type="multipart/form-data",
        )
        assert preview.status_code == 200
        with app_test.session_transaction() as sess:
            token = sess["acemoney_import_preview"]["token"]
        return app_test.post(
            "/import/acemoney",
            data={"acemoney_action": "confirm", "acemoney_preview_token": token},
        )

    first = _importer_et_confirmer()
    assert first.status_code == 302
    second = _importer_et_confirmer()
    assert second.status_code == 302

    conn = sqlite3.connect(db_test)
    try:
        nb_releve = conn.execute("SELECT COUNT(*) FROM releve_bancaire").fetchone()[0]
        nb_depenses = conn.execute("SELECT COUNT(*) FROM depenses").fetchone()[0]
    finally:
        conn.close()
    assert nb_releve == 1, "Le réimport du même fichier ne doit pas créer de doublon"
    assert nb_depenses == 1

def test_gabarit_csv_bancaire_telechargeable_avec_colonnes_attendues(app_test):
    response = app_test.get("/import/template-csv-bancaire")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    contenu = response.get_data(as_text=True)
    for colonne in ("Date", "Catégorie", "Tiers", "Commentaire", "Retrait", "Dépôt", "Total"):
        assert colonne in contenu

    lignes = [l for l in contenu.strip().splitlines() if l.strip()]
    assert len(lignes) >= 2

def test_compte_rendu_import_reste_accessible_apres_rechargement(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn)
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n"
        "01/04/2026,Travaux,Artisan Test,Reparation,45.00,,905.00\n"
    )

    preview = app_test.post(
        "/import/acemoney",
        data={
            "id_societe": "SOC_R12",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "acemoney.csv"),
        },
        content_type="multipart/form-data",
    )
    with app_test.session_transaction() as sess:
        token = sess["acemoney_import_preview"]["token"]

    confirmation = app_test.post(
        "/import/acemoney",
        data={"acemoney_action": "confirm", "acemoney_preview_token": token},
    )
    assert confirmation.status_code == 302
    location = confirmation.headers["Location"]

    first_view = app_test.get(location)
    assert first_view.status_code == 200
    assert "Import AceMoney" in first_view.get_data(as_text=True)
    assert "Lignes de relevé bancaire créées" in first_view.get_data(as_text=True)

    second_view = app_test.get(location)
    assert second_view.status_code == 200
    second_body = second_view.get_data(as_text=True)
    assert "Import AceMoney" in second_body
    assert "Lignes de relevé bancaire créées" in second_body

    import re as _re
    def _sans_csrf(html):
        html = _re.sub(r'<meta name="csrf-token"[^>]*>', '', html)
        html = _re.sub(r'<input[^>]*name="csrf_token"[^>]*>', '', html)

        return _re.sub(r'nav_retour=[A-Za-z0-9_.\-]+', 'nav_retour=JETON', html)

    third_view = app_test.get(location)
    assert _sans_csrf(third_view.get_data(as_text=True)) == _sans_csrf(second_body), (
        "Le compte-rendu doit être stable entre deux rechargements consécutifs "
        "une fois le flash initial consommé (persistance en base, pas en session)."
    )

def test_compte_rendu_import_erreurs_completes_sans_troncature(app_test, db_test):
    from db.operations import enregistrer_rapport_import

    erreurs_nombreuses = [f"Ligne {i} : erreur de test" for i in range(1, 8)]
    id_import = enregistrer_rapport_import(
        "SOC_R12", 0, 0,
        [{"type_import": "excel", "stats": {}}],
        erreurs_nombreuses,
        None,
    )

    response = app_test.get(f"/import/rapport/{id_import}")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    for erreur in erreurs_nombreuses:
        assert erreur in body, f"Erreur tronquée manquante dans le compte-rendu : {erreur}"

def test_compte_rendu_import_introuvable_redirige_avec_message(app_test):
    response = app_test.get("/import/rapport/INEXISTANT")
    assert response.status_code == 302

def test_lot_suites_s2_les_apercus_excel_et_acemoney_restent_dans_le_dossier_temporaire_du_test(app_test, db_test, monkeypatch,
                                                                                               tmp_path):
    """Documentation retirée de la version publique."""
    from pathlib import Path
    import importer
    monkeypatch.setattr(importer, "importer_excel", lambda chemin, mode="insert", dry_run=False: {
        "stats": {"societes": 1}, "erreurs": {}, "dry_run": True})
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn)
        conn.commit()
    finally:
        conn.close()
    app_test.post("/import", data={"mode": "insert", "fichier": (io.BytesIO(b"excel"), "donnees.xlsx")},
                  content_type="multipart/form-data")
    csv_body = "Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n01/04/2026,Travaux,Artisan,Reparation,45.00,,905.00\n"
    app_test.post("/import/acemoney", data={"id_societe": "SOC_R12", "fichier": (io.BytesIO(csv_body.encode("utf-8")),
                                                                                "acemoney.csv")},
                  content_type="multipart/form-data")
    with app_test.session_transaction() as sess:
        chemins = [Path(sess["excel_import_preview"]["tmp_path"]), Path(sess["acemoney_import_preview"]["tmp_path"])]
    assert [c.suffix for c in chemins] == [".xlsx", ".csv"]
    for chemin in chemins:
        assert chemin.exists() and chemin.parent == tmp_path / "temp_prod", chemin
