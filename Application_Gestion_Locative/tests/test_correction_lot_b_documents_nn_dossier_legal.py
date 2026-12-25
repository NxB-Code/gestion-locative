"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3

import pytest

def _seed_lot_b(conn: sqlite3.Connection) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-A', 'SCI A', 0)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-B', 'SCI B', 0)"
    )
    conn.execute(
        """INSERT OR REPLACE INTO biens
           (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, archive)
           VALUES ('BIEN-A', 'SOC-A', '1 rue A', 40.0, 70000, 0)"""
    )
    conn.execute(
        """INSERT OR REPLACE INTO biens
           (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, archive)
           VALUES ('BIEN-B', 'SOC-B', '2 rue B', 50.0, 80000, 0)"""
    )
    conn.execute(
        """INSERT OR REPLACE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive)
           VALUES ('LOC-A', 'BIEN-A', 'Locataire A', 'Actif', 0)"""
    )
    conn.execute(
        """INSERT OR REPLACE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive)
           VALUES ('LOC-B', 'BIEN-B', 'Locataire B', 'Actif', 0)"""
    )

def _insert_doc(conn: sqlite3.Connection, id_doc: str, *, type_entite="", id_entite="",
                type_document="bail", nom="document.pdf") -> None:
    conn.execute(
        """INSERT OR REPLACE INTO documents
           (id_document, type_entite, id_entite, type_document, nom_fichier,
            nom_affiche, date_emission, statut, archive)
           VALUES (?, ?, ?, ?, ?, ?, '2026-01-01', 'Valide', 0)""",
        (id_doc, type_entite, id_entite, type_document, nom, nom),
    )

def test_filtre_societe_retrouve_document_lie_via_document_locataires(db_test):
    from db.documents import count_documents, get_documents

    conn = sqlite3.connect(db_test)
    _seed_lot_b(conn)
    _insert_doc(conn, "DOC-NN-LOC", type_document="bail")
    conn.execute(
        "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-NN-LOC', 'LOC-A')"
    )
    conn.commit()
    conn.close()

    ids = {d["id_document"] for d in get_documents(id_societe="SOC-A")}
    assert "DOC-NN-LOC" in ids
    assert count_documents(id_societe="SOC-A") >= 1

def test_filtre_locataire_retrouve_document_lie_via_document_locataires(db_test):
    from db.documents import count_documents, get_documents

    conn = sqlite3.connect(db_test)
    _seed_lot_b(conn)
    _insert_doc(conn, "DOC-NN-LOC-FILTRE", type_document="attestation_assurance_locataire")
    conn.execute(
        "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-NN-LOC-FILTRE', 'LOC-A')"
    )
    conn.commit()
    conn.close()

    ids = {d["id_document"] for d in get_documents("locataire", "LOC-A")}
    assert "DOC-NN-LOC-FILTRE" in ids
    assert count_documents("locataire", "LOC-A") >= 1

def test_post_modifier_refuse_couple_bien_locataire_incoherent(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _seed_lot_b(conn)
    _insert_doc(conn, "DOC-POST", type_entite="bien", id_entite="BIEN-A", type_document="DPE")
    conn.execute(
        "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES ('DOC-POST', 'BIEN-A', 'direct')"
    )
    conn.commit()
    conn.close()

    response = app_test.post(
        "/documents/DOC-POST/modifier",
        data={
            "type_document": "DPE",
            "date_emission": "2026-01-01",
            "date_expiration": "2026-12-31",
            "statut": "Valide",
            "biens_lies": "BIEN-A",
            "locataires_lies": "LOC-B",
        },
    )

    assert response.status_code == 400
    html = response.get_data(as_text=True)
    assert "Rattachement refuse" in html
    conn = sqlite3.connect(db_test)
    try:
        nb = conn.execute(
            "SELECT COUNT(*) FROM document_locataires WHERE id_document='DOC-POST' AND id_locataire='LOC-B'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert nb == 0

def test_ajouter_document_enrichi_refuse_couple_import_ia_incoherent(db_test):
    from db.documents import ajouter_document_enrichi

    conn = sqlite3.connect(db_test)
    _seed_lot_b(conn)
    conn.commit()
    conn.close()

    with pytest.raises(ValueError, match="Rattachement refuse"):
        ajouter_document_enrichi(
            id_document="DOC-IMPORT-KO",
            type_entite="bien",
            id_entite="BIEN-A",
            type_document="facture",
            nom_fichier="facture.pdf",
            biens_lies=[("BIEN-A", "direct")],
            locataires_lies=["LOC-B"],
        )

    conn = sqlite3.connect(db_test)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM documents WHERE id_document='DOC-IMPORT-KO'"
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM document_locataires WHERE id_document='DOC-IMPORT-KO'"
        ).fetchone()[0] == 0
    finally:
        conn.close()

def test_dossier_legal_n_expose_pas_sources_techniques_ni_chemins(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _seed_lot_b(conn)
    conn.execute(
        """INSERT INTO baux
           (id_locataire, version, statut, date_signature, date_debut, chemin_fichier)
           VALUES ('LOC-A', 1, 'Signe', '2025-01-01', '2025-01-01',
                   'C:\\Profils\\exemple\\Secret\\bail-loc-a.pdf')"""
    )
    _insert_doc(
        conn,
        "DOC-LEG-LOC",
        type_entite="locataire",
        id_entite="LOC-A",
        type_document="Etat des lieux entree",
        nom="C:\\Profils\\exemple\\Secret\\edl-loc-a.pdf",
    )
    _insert_doc(
        conn,
        "DOC-LEG-BIEN",
        type_entite="bien",
        id_entite="BIEN-A",
        type_document="diagnostic_dpe",
        nom="C:\\Profils\\exemple\\Secret\\dpe-bien-a.pdf",
    )
    conn.commit()
    conn.close()

    response = app_test.get("/locataires/LOC-A/dossier-legal")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "baux.chemin_fichier" not in html
    assert "locataire_legacy" not in html
    assert "bien_legacy" not in html
    assert "C:\\Profils\\exemple\\Secret" not in html
    assert "Bail enregistre" in html
    assert "Dossier locataire historique" in html
    assert "Dossier bien historique" in html
