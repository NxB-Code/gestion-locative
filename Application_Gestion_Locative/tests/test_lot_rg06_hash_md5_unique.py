"""Documentation retirée de la version publique."""
import logging
import sqlite3

import pytest

def _index_documents(db_path):
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='index' "
        "AND tbl_name='documents'"
    ).fetchall()
    conn.close()
    return {name: sql for name, sql in rows}

def _inserer_document(conn, id_document, hash_md5):
    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, "
        "type_document, nom_fichier, hash_md5) "
        "VALUES (?, 'locataire', 'LOC-RG06', 'Quittances de loyer', ?, ?)",
        (id_document, f"{id_document}.pdf", hash_md5),
    )

def test_rg06_init_db_cree_index_unique_et_conserve_le_simple(db_test):
    """Documentation retirée de la version publique."""
    idx = _index_documents(db_test)

    assert "idx_docs_md5_unique" in idx
    assert "UNIQUE" in idx["idx_docs_md5_unique"].upper()
    assert "WHERE" in idx["idx_docs_md5_unique"].upper()

    assert "archive" in idx["idx_docs_md5_unique"]
    assert "idx_docs_md5" in idx

def test_rg06_doublon_hash_refuse_par_la_base(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_document(conn, "DOC-RG06-A", "a" * 32)
    conn.commit()

    with pytest.raises(sqlite3.IntegrityError):
        _inserer_document(conn, "DOC-RG06-B", "a" * 32)
    conn.rollback()

    _inserer_document(conn, "DOC-RG06-C", "c" * 32)
    conn.commit()
    conn.close()

def test_rg06_hash_vides_multiples_acceptes(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_document(conn, "DOC-RG06-V1", "")
    _inserer_document(conn, "DOC-RG06-V2", "")
    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, "
        "type_document, nom_fichier, hash_md5) "
        "VALUES ('DOC-RG06-N1', 'locataire', 'LOC-RG06', "
        "'Quittances de loyer', 'n1.pdf', NULL)"
    )
    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, "
        "type_document, nom_fichier, hash_md5) "
        "VALUES ('DOC-RG06-N2', 'locataire', 'LOC-RG06', "
        "'Quittances de loyer', 'n2.pdf', NULL)"
    )
    conn.commit()
    nb = conn.execute(
        "SELECT COUNT(*) FROM documents WHERE id_document LIKE 'DOC-RG06-%'"
    ).fetchone()[0]
    conn.close()
    assert nb == 4

def test_rg06_migration_defensive_sur_base_avec_doublons(db_test, caplog):
    """Documentation retirée de la version publique."""
    import database

    conn = sqlite3.connect(db_test)
    conn.execute("DROP INDEX IF EXISTS idx_docs_md5_unique")
    _inserer_document(conn, "DOC-RG06-D1", "qadouble" + "0" * 24)
    _inserer_document(conn, "DOC-RG06-D2", "qadouble" + "0" * 24)
    conn.commit()
    conn.close()

    with caplog.at_level(logging.WARNING):
        database.init_db()

    idx = _index_documents(db_test)
    assert "idx_docs_md5_unique" not in idx
    assert "idx_docs_md5" in idx

    conn = sqlite3.connect(db_test)
    nb = conn.execute(
        "SELECT COUNT(*) FROM documents WHERE hash_md5 = ?",
        ("qadouble" + "0" * 24,),
    ).fetchone()[0]
    conn.close()
    assert nb == 2

    assert any("RG-06" in rec.message and "doublon" in rec.message
               for rec in caplog.records)

def test_rg06_migration_idempotente(db_test):
    """Documentation retirée de la version publique."""
    import database

    database.init_db()
    database.init_db()

    idx = _index_documents(db_test)
    assert "idx_docs_md5_unique" in idx
    assert "idx_docs_md5" in idx

def test_rg06_reimport_apres_suppression_reste_possible(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_document(conn, "DOC-RG06-SUPP", "e" * 32)
    conn.commit()

    conn.execute(
        "UPDATE documents SET archive=1 WHERE id_document='DOC-RG06-SUPP'"
    )
    conn.commit()

    _inserer_document(conn, "DOC-RG06-REIMP", "e" * 32)
    conn.commit()

    nb = conn.execute(
        "SELECT COUNT(*) FROM documents WHERE hash_md5 = ?", ("e" * 32,)
    ).fetchone()[0]
    conn.close()
    assert nb == 2

def test_rg06_doublons_archives_multiples_acceptes(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    for i in (1, 2):
        _inserer_document(conn, f"DOC-RG06-ARCH{i}", "f" * 32)
        conn.execute(
            "UPDATE documents SET archive=1 WHERE id_document=?",
            (f"DOC-RG06-ARCH{i}",),
        )
        conn.commit()
    nb = conn.execute(
        "SELECT COUNT(*) FROM documents WHERE hash_md5 = ?", ("f" * 32,)
    ).fetchone()[0]
    conn.close()
    assert nb == 2

def test_rg06_message_collision_hash_dedie():
    """Documentation retirée de la version publique."""
    from helpers_flash import traduire_erreur_db

    msg = traduire_erreur_db(
        sqlite3.IntegrityError("UNIQUE constraint failed: documents.hash_md5"),
        "ce document",
    )
    assert "empreinte" in msg
    assert "Archives" in msg
    assert "hash_md5" not in msg
    assert "choisir un autre" not in msg
