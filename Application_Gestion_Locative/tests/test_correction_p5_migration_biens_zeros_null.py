"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SQL_MIGRATION_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "migrations",
    "P5_01_biens_zeros_vers_null.sql",
)

def _lire_sql_migration() -> str:
    """Documentation retirée de la version publique."""
    with open(SQL_MIGRATION_PATH, "r", encoding="utf-8") as f:
        return f.read()

def _appliquer_migration(conn: sqlite3.Connection) -> None:
    """Documentation retirée de la version publique."""
    sql_brut = _lire_sql_migration()

    lignes_sql = [
        ligne for ligne in sql_brut.splitlines()
        if not ligne.strip().startswith("--")
    ]
    sql_nettoye = "\n".join(lignes_sql)

    for stmt in sql_nettoye.split(";"):
        stmt = stmt.strip()
        if stmt:
            conn.execute(stmt)
    conn.commit()

def _creer_base_test(tmp_path) -> str:
    """Documentation retirée de la version publique."""
    db_path = str(tmp_path / "test_migration.db")
    conn = sqlite3.connect(db_path)

    conn.execute("""
        CREATE TABLE biens (
            id_bien TEXT PRIMARY KEY,
            annee_construction INTEGER DEFAULT 0,
            nb_pieces INTEGER DEFAULT 0,
            nb_pieces_principales INTEGER DEFAULT 0
        )
    """)

    conn.execute("""
        INSERT INTO biens (id_bien, annee_construction, nb_pieces, nb_pieces_principales)
        VALUES ('bien_zeros', 0, 0, 0)
    """)

    conn.execute("""
        INSERT INTO biens (id_bien, annee_construction, nb_pieces, nb_pieces_principales)
        VALUES ('bien_valeurs', 1980, 4, 3)
    """)

    conn.execute("""
        INSERT INTO biens (id_bien, annee_construction, nb_pieces, nb_pieces_principales)
        VALUES ('bien_nulls', NULL, NULL, NULL)
    """)

    conn.execute("""
        INSERT INTO biens (id_bien, annee_construction, nb_pieces, nb_pieces_principales)
        VALUES ('bien_mix', 2015, 0, 0)
    """)

    conn.commit()
    conn.close()
    return db_path

class TestConversionZerosVersNull:
    """Documentation retirée de la version publique."""

    def test_annee_construction_zero_devient_null(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT annee_construction FROM biens WHERE id_bien = 'bien_zeros'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur is None, (
            f"annee_construction devrait être NULL après migration, obtenu : {valeur}"
        )

    def test_nb_pieces_zero_devient_null(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT nb_pieces FROM biens WHERE id_bien = 'bien_zeros'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur is None, (
            f"nb_pieces devrait être NULL après migration, obtenu : {valeur}"
        )

    def test_nb_pieces_principales_zero_devient_null(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT nb_pieces_principales FROM biens WHERE id_bien = 'bien_zeros'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur is None, (
            f"nb_pieces_principales devrait être NULL après migration, obtenu : {valeur}"
        )

class TestPreservationValeursNonNulles:
    """Documentation retirée de la version publique."""

    def test_annee_construction_reelle_preservee(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT annee_construction FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur == 1980, (
            f"annee_construction=1980 devrait être préservée, obtenu : {valeur}"
        )

    def test_nb_pieces_reel_preserve(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT nb_pieces FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur == 4, (
            f"nb_pieces=4 devrait être préservé, obtenu : {valeur}"
        )

    def test_nb_pieces_principales_reel_preserve(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT nb_pieces_principales FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur == 3, (
            f"nb_pieces_principales=3 devrait être préservé, obtenu : {valeur}"
        )

class TestNullPreexistants:
    """Documentation retirée de la version publique."""

    def test_nulls_preexistants_non_modifies(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute("""
            SELECT annee_construction, nb_pieces, nb_pieces_principales
            FROM biens WHERE id_bien = 'bien_nulls'
        """)
        row = cur.fetchone()
        conn.close()

        assert row[0] is None, f"annee_construction devrait rester NULL, obtenu : {row[0]}"
        assert row[1] is None, f"nb_pieces devrait rester NULL, obtenu : {row[1]}"
        assert row[2] is None, f"nb_pieces_principales devrait rester NULL, obtenu : {row[2]}"

class TestMix:
    """Documentation retirée de la version publique."""

    def test_mix_annee_preservee_pieces_converties(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute("""
            SELECT annee_construction, nb_pieces, nb_pieces_principales
            FROM biens WHERE id_bien = 'bien_mix'
        """)
        row = cur.fetchone()
        conn.close()

        assert row[0] == 2015, f"annee_construction=2015 devrait être préservée, obtenu : {row[0]}"
        assert row[1] is None, f"nb_pieces=0 devrait devenir NULL, obtenu : {row[1]}"
        assert row[2] is None, f"nb_pieces_principales=0 devrait devenir NULL, obtenu : {row[2]}"

class TestIdempotence:
    """Documentation retirée de la version publique."""

    def test_idempotence_double_application(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)

        _appliquer_migration(conn)

        _appliquer_migration(conn)

        cur = conn.execute("""
            SELECT COUNT(*) FROM biens
            WHERE annee_construction = 0
               OR nb_pieces = 0
               OR nb_pieces_principales = 0
        """)
        nb_zeros_restants = cur.fetchone()[0]

        cur = conn.execute(
            "SELECT annee_construction, nb_pieces, nb_pieces_principales "
            "FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        row_valeurs = cur.fetchone()

        conn.close()

        assert nb_zeros_restants == 0, (
            f"Après double application, il reste {nb_zeros_restants} valeur(s) à 0."
        )
        assert row_valeurs[0] == 1980, "annee_construction=1980 perdue après double migration."
        assert row_valeurs[1] == 4, "nb_pieces=4 perdu après double migration."
        assert row_valeurs[2] == 3, "nb_pieces_principales=3 perdu après double migration."

class TestAucunZeroRestant:
    """Documentation retirée de la version publique."""

    def test_aucun_zero_apres_migration(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        for col in ("annee_construction", "nb_pieces", "nb_pieces_principales"):
            cur = conn.execute(
                f"SELECT COUNT(*) FROM biens WHERE {col} = 0"
            )
            nb = cur.fetchone()[0]
            assert nb == 0, (
                f"Il reste {nb} biens avec {col} = 0 après migration."
            )

        conn.close()
