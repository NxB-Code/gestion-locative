import io
import hashlib
import sqlite3

from db.operations import tenter_rapprochement_auto
from services.qif_import import import_qif_file

import pytest

@pytest.fixture(autouse=True)
def _import_acemoney_allume(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.dashboard.ACEMONEY_OUVERT', True)

def _insert_societe(conn, id_societe="SOC_A"):
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
        VALUES (?, 'Societe A', 'SCI', 'IR', 0)
        """,
        (id_societe,),
    )

def _insert_socle_comptable(conn, id_societe="SOC_A"):
    conn.execute(
        """
        INSERT INTO comptes_bancaires
            (id_compte, id_societe, libelle, banque, compte_comptable, journal, actif, archive)
        VALUES (?, ?, 'Compte courant', 'Banque Test', '512100', 'BQ', 1, 0)
        """,
        (f"BANK_{id_societe}", id_societe),
    )
    conn.execute(
        """
        INSERT INTO exercices_comptables
            (id_exercice, id_societe, date_debut, date_fin, libelle, statut, archive)
        VALUES (?, ?, '2026-01-01', '2026-12-31', 'Exercice 2026', 'ouvert', 0)
        """,
        (f"EX_{id_societe}_2026", id_societe),
    )

def _insert_bien_locataire_flux(conn):
    _insert_societe(conn, "SOC_A")
    conn.execute(
        """
        INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
        VALUES ('BIEN_A', 'SOC_A', '1 rue Test', 40, 0)
        """
    )
    conn.execute(
        """
        INSERT INTO locataires
            (id_locataire, identite_complete, id_bien_affecte, statut_locataire, archive)
        VALUES ('LOC_A', 'Alice Test', 'BIEN_A', 'Actif', 0)
        """
    )
    conn.execute(
        """
        INSERT INTO flux_financiers
            (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, total_appele,
             total_encaisse_reel, statut_paiement, rapproche)
        VALUES ('FLUX_A', '2026-03', 'LOC_A', 1234, 1234, 1234, 'En attente', 0)
        """
    )

def test_import_releve_csv_convertit_euros_en_centimes_et_rapproche(db_test, app_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_bien_locataire_flux(conn)
        conn.commit()
    finally:
        conn.close()

    csv_body = "Date;Libelle;Montant\n01/03/2026;Virement Alice Test;12,34\n"
    response = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_A",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve.csv"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT montant, statut, id_transaction FROM releve_bancaire"
        ).fetchone()
        flux = conn.execute(
            "SELECT rapproche FROM flux_financiers WHERE id_transaction = 'FLUX_A'"
        ).fetchone()
    finally:
        conn.close()

    assert row["montant"] == 1234
    assert row["statut"].startswith("Rapproch")
    assert row["id_transaction"] == "FLUX_A"
    assert flux["rapproche"] == 1

def test_import_acemoney_convertit_releve_et_depense_en_centimes(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n"
        "02/03/2026,Travaux,Artisan Test,Facture toiture,45.67,,1000.00\n"
        "03/03/2026,Loyer,Locataire Test,Loyer mars,,1234.56,2234.56\n"
    )

    preview = app_test.post(
        "/import/acemoney",
        data={
            "id_societe": "SOC_A",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "acemoney.csv"),
        },
        content_type="multipart/form-data",
    )

    assert preview.status_code == 200
    body = preview.get_data(as_text=True)
    assert "Aperçu avant écriture" in body

    conn = sqlite3.connect(db_test)
    try:
        avant = conn.execute("SELECT COUNT(*) FROM releve_bancaire").fetchone()[0]
    finally:
        conn.close()
    assert avant == 0

    with app_test.session_transaction() as sess:
        token = sess["acemoney_import_preview"]["token"]

    response = app_test.post(
        "/import/acemoney",
        data={"acemoney_action": "confirm", "acemoney_preview_token": token},
    )

    assert response.status_code == 302
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        releves = conn.execute(
            "SELECT montant FROM releve_bancaire ORDER BY date_operation"
        ).fetchall()
        depense = conn.execute(
            "SELECT montant, id_ligne_bancaire FROM depenses WHERE id_societe = 'SOC_A'"
        ).fetchone()
    finally:
        conn.close()

    assert [r["montant"] for r in releves] == [-4567, 123456]
    assert depense["montant"] == 4567
    assert depense["id_ligne_bancaire"]

def test_import_releve_csv_rattache_socle_unique(db_test, app_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        _insert_socle_comptable(conn, "SOC_A")
        conn.commit()
    finally:
        conn.close()

    csv_body = "Date;Libelle;Montant\n04/03/2026;Virement test;10,00\n"
    response = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_A",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve.csv"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT id_compte, id_exercice FROM releve_bancaire WHERE id_societe='SOC_A'"
        ).fetchone()
    finally:
        conn.close()

    assert row["id_compte"] == "BANK_SOC_A"
    assert row["id_exercice"] == "EX_SOC_A_2026"

def test_import_releve_csv_doublon_hash_reste_scope_societe(db_test, app_test):
    legacy_hash = hashlib.md5(
        "2026-03-04|Operation identique|1000|C".encode("utf-8")
    ).hexdigest()
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        _insert_societe(conn, "SOC_B")
        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens,
                 statut, hash_ligne)
            VALUES ('RB_SOC_A', 'SOC_A', '2026-03-04', 'Operation identique', 1000,
                    'credit', ?, ?)
            """,
            ("Non rapproch\u00e9", legacy_hash),
        )
        conn.commit()
    finally:
        conn.close()

    csv_body = "Date;Libelle;Montant\n04/03/2026;Operation identique;10,00\n"
    response = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_B",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve.csv"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    conn = sqlite3.connect(db_test)
    try:
        count_soc_b = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE id_societe='SOC_B'"
        ).fetchone()[0]
    finally:
        conn.close()

    assert count_soc_b == 1

def test_import_releve_csv_reference_distingue_operations_identiques(db_test, app_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date;Libelle;Montant;Reference\n"
        "04/03/2026;Operation identique;10,00;REF-1\n"
        "04/03/2026;Operation identique;10,00;REF-2\n"
    )
    response = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_A",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve.csv"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    conn = sqlite3.connect(db_test)
    try:
        count_rows = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE id_societe='SOC_A'"
        ).fetchone()[0]
    finally:
        conn.close()

    assert count_rows == 2

def test_rapprochement_auto_depense_respecte_societe_et_renseigne_transaction(db_test):
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn, "SOC_A")
        _insert_societe(conn, "SOC_B")
        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
            VALUES ('RB_DEP_A', 'SOC_A', '2026-03-08', 'Facture travaux',
                    -10000, 'debit', ?)
            """,
            ("Non rapproch\u00e9",),
        )
        conn.execute(
            """
            INSERT INTO depenses
                (id_depense, id_societe, date_depense, libelle, montant, rapproche, archive)
            VALUES ('DEP-B', 'SOC_B', '2026-03-05', 'Mauvaise societe', 10000, 0, 0)
            """
        )
        result = tenter_rapprochement_auto(conn, id_societe="SOC_A")
        assert result["depenses"] == 0
        row = conn.execute(
            "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne='RB_DEP_A'"
        ).fetchone()
        assert row["statut"] == "Non rapproch\u00e9"
        assert not row["id_transaction"]

        conn.execute(
            """
            INSERT INTO depenses
                (id_depense, id_societe, date_depense, libelle, montant, rapproche, archive)
            VALUES ('DEP-A', 'SOC_A', '2026-03-06', 'Bonne societe', 10000, 0, 0)
            """
        )
        result = tenter_rapprochement_auto(conn, id_societe="SOC_A")
        assert result["depenses"] == 1
        row = conn.execute(
            "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne='RB_DEP_A'"
        ).fetchone()
        dep_b = conn.execute("SELECT rapproche FROM depenses WHERE id_depense='DEP-B'").fetchone()
        dep_a = conn.execute("SELECT rapproche FROM depenses WHERE id_depense='DEP-A'").fetchone()
    finally:
        conn.close()

    assert row["statut"].startswith("Rapproch")
    assert row["id_transaction"] == "DEP-A"
    assert row["id_transaction_matched"] == "DEP-A"
    assert dep_b["rapproche"] == 0
    assert dep_a["rapproche"] == 1

def test_import_qif_generique_importe_uniquement_les_lignes_nouvelles(db_test, tmp_path):
    qif_path = tmp_path / "releve.qif"
    qif_path.write_text(
        "\n".join(
            [
                "!Account",
                "N1. BIC",
                "^",
                "!Type:Bank",
                "D02/01/2026",
                "T10.00",
                "MOperation deja en base",
                "^",
                "D03/01/2026",
                "T20.00",
                "MOperation nouvelle",
                "^",
                "!Account",
                "N99. Compte externe",
                "^",
                "!Type:Bank",
                "D04/01/2026",
                "T30.00",
                "MHors logiciel",
                "^",
            ]
        ),
        encoding="utf-8",
    )
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "BIC")
        _insert_socle_comptable(conn, "BIC")

        conn.execute(
            "INSERT INTO qif_mapping_comptes (compte_qif, id_societe) VALUES (?, ?)",
            ("1. BIC", "BIC"),
        )
        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
            VALUES ('RB_EXISTING', 'BIC', '2026-01-02', 'Operation deja en base',
                    1000, 'credit', ?)
            """,
            ("Non rapproch\u00e9",),
        )
        conn.commit()
    finally:
        conn.close()

    result = import_qif_file(
        qif_path,
        db_path=db_test,
        create_backup=False,
        backup_dir=tmp_path,
    )
    second = import_qif_file(
        qif_path,
        db_path=db_test,
        create_backup=False,
        backup_dir=tmp_path,
    )

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        imported = conn.execute(
            """
            SELECT id_compte, id_exercice, montant
            FROM releve_bancaire
            WHERE id_societe='BIC' AND date_operation='2026-01-03'
            """
        ).fetchone()
        total_bic = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE id_societe='BIC'"
        ).fetchone()[0]
    finally:
        conn.close()

    assert result["inserted_count"] == 1
    assert result["plan"]["total_duplicates"] == 1
    assert result["unmapped_or_before_active_date"] == 1
    assert second["inserted_count"] == 0
    assert second["plan"]["total_duplicates"] == 2
    assert imported["id_compte"] == "BANK_BIC"
    assert imported["id_exercice"] == "EX_BIC_2026"
    assert imported["montant"] == 2000
    assert total_bic == 2

def test_route_import_qif_accepte_fichier_depuis_centre_import(db_test, app_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "BIC")
        _insert_socle_comptable(conn, "BIC")

        conn.execute(
            "INSERT INTO qif_mapping_comptes (compte_qif, id_societe) VALUES (?, ?)",
            ("1. BIC", "BIC"),
        )
        conn.commit()
    finally:
        conn.close()

    qif_body = "\n".join(
        [
            "!Account",
            "N1. BIC",
            "^",
            "!Type:Bank",
            "D05/01/2026",
            "T42.50",
            "MImport depuis interface",
            "^",
        ]
    )
    preview = app_test.post(
        "/import/qif",
        data={
            "fichier": (io.BytesIO(qif_body.encode("utf-8")), "releve.qif"),
        },
        content_type="multipart/form-data",
    )

    assert preview.status_code == 200
    assert b"Preview avant ecriture" in preview.data
    assert b"Valider l'import QIF" in preview.data

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        row_avant = conn.execute(
            """
            SELECT montant, id_compte, id_exercice
            FROM releve_bancaire
            WHERE id_societe='BIC' AND date_operation='2026-01-05'
            """
        ).fetchone()
    finally:
        conn.close()
    assert row_avant is None

    with app_test.session_transaction() as sess:
        token = sess["qif_import_preview"]["token"]

    confirmation = app_test.post(
        "/import/qif",
        data={"qif_action": "confirm", "qif_preview_token": token},
    )
    assert confirmation.status_code == 302

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            """
            SELECT montant, id_compte, id_exercice
            FROM releve_bancaire
            WHERE id_societe='BIC' AND date_operation='2026-01-05'
            """
        ).fetchone()
    finally:
        conn.close()

    assert row["montant"] == 4250
    assert row["id_compte"] == "BANK_BIC"
    assert row["id_exercice"] == "EX_BIC_2026"

def test_page_import_affiche_onglet_qif(app_test):
    response = app_test.get("/import?tab=qif")

    assert response.status_code == 200
    assert b"Import QIF" in response.data
