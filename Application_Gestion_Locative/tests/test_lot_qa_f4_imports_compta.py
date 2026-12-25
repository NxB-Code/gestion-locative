"""Documentation retirée de la version publique."""
import io
import sqlite3

import pytest

def _insert_societe(conn, id_societe="SOC_F4"):
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
        VALUES (?, 'Societe QA-F4', 'SCI', 'IR', 0)
        """,
        (id_societe,),
    )

def test_upload_binaire_renomme_csv_flash_propre_zero_ligne(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_F4")
        conn.commit()
    finally:
        conn.close()

    contenu_binaire = bytes(range(0, 256)) * 4

    response = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_F4",
            "fichier": (io.BytesIO(contenu_binaire), "releve.csv"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    assert "/rapprochement" in response.headers["Location"]

    assert "/rapprochement/import/" not in response.headers["Location"]

    conn = sqlite3.connect(db_test)
    try:
        nb = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE id_societe='SOC_F4'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert nb == 0

def test_upload_binaire_renomme_csv_message_flash(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_F4")
        conn.commit()
    finally:
        conn.close()

    contenu_binaire = bytes(range(0, 256)) * 4
    response = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_F4",
            "fichier": (io.BytesIO(contenu_binaire), "releve.csv"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    html = response.data.decode("utf-8")
    assert "fichier illisible" in html.lower()
    assert "_csv.error" not in html.lower()

def test_busy_timeout_pose_sur_connexion_prod(db_test):
    """Documentation retirée de la version publique."""
    from db.core import get_db

    conn = get_db()
    try:
        valeur = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        assert valeur == 5000
    finally:
        conn.close()

def test_echec_rapprochement_auto_est_compte_pas_silencieux(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.rapprochement as rapprochement_module

    def _rapprochement_auto_qui_echoue(conn, id_societe=None):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(
        rapprochement_module, "tenter_rapprochement_auto", _rapprochement_auto_qui_echoue
    )

    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_F4")
        conn.commit()
    finally:
        conn.close()

    csv_body = "Date;Libelle;Montant\n01/03/2026;Virement test;12,34\n"
    response = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_F4",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve.csv"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert response.status_code == 200
    html = response.data.decode("utf-8")

    conn = sqlite3.connect(db_test)
    try:
        nb = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE id_societe='SOC_F4'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert nb == 1

    assert "non tenté" in html.lower() or "non tente" in html.lower()
