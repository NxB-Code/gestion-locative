import io
import os
import sqlite3

import pytest

@pytest.fixture
def lecture_allumee(monkeypatch):
    """Documentation retirée de la version publique."""
    from services import lecture_ia
    monkeypatch.setattr(lecture_ia, 'lecture_ia_active', lambda: True)

def _count_journal(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0]
    finally:
        conn.close()

def test_ocr_affiche_prudence_avant_upload(app_test, lecture_allumee):
    response = app_test.get("/ocr")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Controle manuel obligatoire" in body
    assert body.index("Controle manuel obligatoire") < body.index('name="document"')

def test_ocr_temporaire_unique_et_nettoye(app_test, lecture_allumee, monkeypatch, tmp_path):
    from routes import parametres
    import ocr_service

    chemins = []

    def fake_analyser_document(chemin):
        chemins.append(chemin)
        assert os.path.exists(chemin)
        assert os.path.basename(chemin) != "scan_bail.pdf"
        assert os.path.basename(chemin).startswith("ocr_")
        return {"texte": "loyer 100 euros", "classification": {}, "champs": {}, "suggestions": {}}

    monkeypatch.setattr(parametres, "OCR_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(ocr_service, "analyser_document", fake_analyser_document)
    monkeypatch.setattr(ocr_service, "extraire_donnees_structurees", lambda texte, type_document: {})

    response = app_test.post(
        "/ocr",
        data={
            "type_document": "autre",
            "document": (io.BytesIO(b"%PDF-1.4 test"), "scan_bail.pdf"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert len(chemins) == 1
    assert not os.path.exists(chemins[0])

def test_post_journal_purger_invalide_ne_purge_pas(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            """
            INSERT INTO journal_audit
                (date_action, type_action, entite_type, entite_id, description, ip_source)
            VALUES ('2000-01-01 00:00:00', 'test', 'systeme', 'LOT-G', 'ancienne entree', '127.0.0.1')
            """
        )
        conn.commit()
    finally:
        conn.close()

    avant = _count_journal(db_test)
    response = app_test.post("/journal/purger", data={"nb_jours": "abc"})

    assert response.status_code == 302
    assert _count_journal(db_test) == avant

def test_app_test_ne_declenche_pas_backup_auto_reel(app_test, monkeypatch, tmp_path):
    import app as flask_app_module
    import db.core as core

    backups_dir = str(tmp_path / "backups")
    os.makedirs(backups_dir)
    monkeypatch.setattr(core, "BACKUP_DIR", backups_dir)
    avant = set(os.listdir(backups_dir))

    def fail_backup_auto(*args, **kwargs):
        raise AssertionError("backup_db_auto ne doit pas etre appele en TESTING")

    monkeypatch.setattr(flask_app_module, "backup_db_auto", fail_backup_auto)
    monkeypatch.setattr(flask_app_module, "_db_initialized", False)

    response = app_test.get("/ocr")

    apres = set(os.listdir(backups_dir)) if os.path.isdir(backups_dir) else set()
    assert response.status_code == 200
    assert flask_app_module._db_initialized is True
    assert apres == avant

def test_import_excel_apercu_utilise_temporaire_sur_et_le_conserve(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import importer
    from routes import dashboard

    chemins = []

    def fail_mktemp(*args, **kwargs):
        raise AssertionError("tempfile.mktemp ne doit pas etre utilise")

    def fake_importer_excel(chemin, mode="insert", dry_run=False):
        chemins.append(chemin)
        assert os.path.exists(chemin)
        assert mode == "insert"
        assert dry_run is True
        return {"resume": "ok", "stats": {}, "erreurs": {}, "dry_run": True}

    monkeypatch.setattr(dashboard.tempfile, "mktemp", fail_mktemp)
    monkeypatch.setattr(importer, "importer_excel", fake_importer_excel)

    response = app_test.post(
        "/import",
        data={"mode": "insert", "fichier": (io.BytesIO(b"excel"), "donnees.xlsx")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert len(chemins) == 1
    assert chemins[0].endswith(".xlsx")

    assert os.path.exists(chemins[0])
    os.unlink(chemins[0])

def test_import_qif_preview_puis_confirmation_avec_nettoyage_temp(app_test, monkeypatch):
    from routes import dashboard
    from services import qif_import

    chemins = []
    appels_execute = []

    def fail_mktemp(*args, **kwargs):
        raise AssertionError("tempfile.mktemp ne doit pas etre utilise")

    def fake_import_qif_file(chemin, execute=True, create_backup=True, nom_compte_defaut=None):
        chemins.append(chemin)
        appels_execute.append(execute)
        assert chemin.endswith(".qif")
        if execute is False:
            assert os.path.exists(chemin)
            assert create_backup is False
        else:
            assert create_backup is False
        return {
            "affected_societes": [],
            "inserted_count": 1 if execute else 0,
            "plan": {
                "total_to_import": 1,
                "total_duplicates": 2,
                "total_to_verify": 3,
                "per_societe": {"BIC": 1},
                "duplicates_per_societe": {"BIC": 2},
                "to_verify_per_societe": {"BIC": 3},
            },
            "accounts": ["1. BIC"],
            "total_transactions": 6,
            "doublons_exacts": 1,
            "unmapped_or_before_active_date": 4,
        }

    monkeypatch.setattr(dashboard.tempfile, "mktemp", fail_mktemp)
    monkeypatch.setattr(qif_import, "import_qif_file", fake_import_qif_file)

    preview = app_test.post(
        "/import/qif",
        data={"fichier": (io.BytesIO(b"!Type:Bank\n^\n"), "banque.qif")},
        content_type="multipart/form-data",
    )

    assert preview.status_code == 200
    body = preview.get_data(as_text=True)
    assert "Preview avant ecriture" in body
    assert "Comptes detectes" in body
    assert "Valider l'import QIF" in body
    assert len(chemins) == 1
    assert appels_execute == [False]
    assert os.path.exists(chemins[0])

    with app_test.session_transaction() as sess:
        token = sess["qif_import_preview"]["token"]

    confirmation = app_test.post(
        "/import/qif",
        data={"qif_action": "confirm", "qif_preview_token": token},
    )

    assert confirmation.status_code == 302
    assert appels_execute == [False, True]
    assert len(chemins) == 2
    assert chemins[1] == chemins[0]
    assert not os.path.exists(chemins[0])

def test_import_qif_confirmation_invalide_ne_declenche_pas_import(app_test, monkeypatch):
    from routes import dashboard
    from services import qif_import

    appels = []

    def fake_import_qif_file(chemin, execute=True, create_backup=True, nom_compte_defaut=None):
        appels.append(execute)
        return {
            "affected_societes": [],
            "inserted_count": 0,
            "plan": {"total_to_import": 0, "total_duplicates": 0, "total_to_verify": 0},
            "accounts": [],
            "total_transactions": 0,
            "doublons_exacts": 0,
            "unmapped_or_before_active_date": 0,
        }

    monkeypatch.setattr(qif_import, "import_qif_file", fake_import_qif_file)

    preview = app_test.post(
        "/import/qif",
        data={"fichier": (io.BytesIO(b"!Type:Bank\n^\n"), "banque.qif")},
        content_type="multipart/form-data",
    )
    assert preview.status_code == 200
    assert appels == [False]

    with app_test.session_transaction() as sess:
        tmp_path = sess["qif_import_preview"]["tmp_path"]
    assert os.path.exists(tmp_path)

    confirm = app_test.post(
        "/import/qif",
        data={"qif_action": "confirm", "qif_preview_token": "token-invalide"},
        follow_redirects=True,
    )
    assert confirm.status_code == 200
    assert appels == [False]
    assert not os.path.exists(tmp_path)

def test_code_actif_imports_ne_contient_plus_mktemp():
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for relatif in ("routes/dashboard.py",):
        with open(os.path.join(racine, relatif), encoding="utf-8") as f:
            assert "mktemp(" not in f.read()
