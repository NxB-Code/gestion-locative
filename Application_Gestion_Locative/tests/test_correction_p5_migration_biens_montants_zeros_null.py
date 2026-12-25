"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SQL_MIGRATION_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "migrations",
    "P5_02_biens_montants_zeros_vers_null.sql",
)

COLONNES = (
    "valeur_achat",
    "taxe_fonciere",
    "assurance_annuelle",
    "interet_emprunt",
    "gli_prime_annuelle",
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
    db_path = str(tmp_path / "test_migration_montants.db")
    conn = sqlite3.connect(db_path)

    conn.execute("""
        CREATE TABLE biens (
            id_bien TEXT PRIMARY KEY,
            valeur_achat INTEGER DEFAULT NULL,
            taxe_fonciere INTEGER DEFAULT NULL,
            assurance_annuelle INTEGER DEFAULT NULL,
            interet_emprunt INTEGER DEFAULT NULL,
            gli_prime_annuelle INTEGER DEFAULT NULL
        )
    """)

    conn.execute("""
        INSERT INTO biens (id_bien, valeur_achat, taxe_fonciere, assurance_annuelle,
                           interet_emprunt, gli_prime_annuelle)
        VALUES ('bien_zeros', 0, 0, 0, 0, 0)
    """)

    conn.execute("""
        INSERT INTO biens (id_bien, valeur_achat, taxe_fonciere, assurance_annuelle,
                           interet_emprunt, gli_prime_annuelle)
        VALUES ('bien_valeurs', 25000000, 120000, 45000, 180000, 36000)
    """)

    conn.execute("""
        INSERT INTO biens (id_bien, valeur_achat, taxe_fonciere, assurance_annuelle,
                           interet_emprunt, gli_prime_annuelle)
        VALUES ('bien_nulls', NULL, NULL, NULL, NULL, NULL)
    """)

    conn.execute("""
        INSERT INTO biens (id_bien, valeur_achat, taxe_fonciere, assurance_annuelle,
                           interet_emprunt, gli_prime_annuelle)
        VALUES ('bien_mix', 15000000, 0, 0, 0, 0)
    """)

    conn.execute("""
        INSERT INTO biens (id_bien, valeur_achat, taxe_fonciere, assurance_annuelle,
                           interet_emprunt, gli_prime_annuelle)
        VALUES ('bien_un_centime', 1, NULL, NULL, NULL, NULL)
    """)

    conn.commit()
    conn.close()
    return db_path

class TestConversionZerosVersNull:
    """Documentation retirée de la version publique."""

    def test_valeur_achat_zero_devient_null(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT valeur_achat FROM biens WHERE id_bien = 'bien_zeros'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur is None, (
            f"valeur_achat devrait être NULL après migration, obtenu : {valeur}"
        )

    def test_taxe_fonciere_zero_devient_null(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT taxe_fonciere FROM biens WHERE id_bien = 'bien_zeros'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur is None, (
            f"taxe_fonciere devrait être NULL après migration, obtenu : {valeur}"
        )

    def test_assurance_annuelle_zero_devient_null(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT assurance_annuelle FROM biens WHERE id_bien = 'bien_zeros'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur is None, (
            f"assurance_annuelle devrait être NULL après migration, obtenu : {valeur}"
        )

    def test_interet_emprunt_zero_devient_null(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT interet_emprunt FROM biens WHERE id_bien = 'bien_zeros'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur is None, (
            f"interet_emprunt devrait être NULL après migration, obtenu : {valeur}"
        )

    def test_gli_prime_annuelle_zero_devient_null(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT gli_prime_annuelle FROM biens WHERE id_bien = 'bien_zeros'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur is None, (
            f"gli_prime_annuelle devrait être NULL après migration, obtenu : {valeur}"
        )

class TestPreservationValeursNonNulles:
    """Documentation retirée de la version publique."""

    def test_valeur_achat_reelle_preservee(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT valeur_achat FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur == 25000000, (
            f"valeur_achat=25000000 devrait être préservée, obtenu : {valeur}"
        )

    def test_taxe_fonciere_reelle_preservee(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT taxe_fonciere FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur == 120000, (
            f"taxe_fonciere=120000 devrait être préservée, obtenu : {valeur}"
        )

    def test_assurance_annuelle_reelle_preservee(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT assurance_annuelle FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur == 45000, (
            f"assurance_annuelle=45000 devrait être préservée, obtenu : {valeur}"
        )

    def test_interet_emprunt_reel_preserve(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT interet_emprunt FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur == 180000, (
            f"interet_emprunt=180000 devrait être préservé, obtenu : {valeur}"
        )

    def test_gli_prime_annuelle_reelle_preservee(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT gli_prime_annuelle FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur == 36000, (
            f"gli_prime_annuelle=36000 devrait être préservée, obtenu : {valeur}"
        )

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
            WHERE valeur_achat = 0
               OR taxe_fonciere = 0
               OR assurance_annuelle = 0
               OR interet_emprunt = 0
               OR gli_prime_annuelle = 0
        """)
        nb_zeros_restants = cur.fetchone()[0]

        cur = conn.execute(
            "SELECT valeur_achat, taxe_fonciere, assurance_annuelle, "
            "interet_emprunt, gli_prime_annuelle "
            "FROM biens WHERE id_bien = 'bien_valeurs'"
        )
        row_valeurs = cur.fetchone()

        conn.close()

        assert nb_zeros_restants == 0, (
            f"Après double application, il reste {nb_zeros_restants} valeur(s) à 0."
        )
        assert row_valeurs[0] == 25000000, "valeur_achat=25000000 perdue après double migration."
        assert row_valeurs[1] == 120000, "taxe_fonciere=120000 perdue après double migration."
        assert row_valeurs[2] == 45000, "assurance_annuelle=45000 perdue après double migration."
        assert row_valeurs[3] == 180000, "interet_emprunt=180000 perdu après double migration."
        assert row_valeurs[4] == 36000, "gli_prime_annuelle=36000 perdue après double migration."

class TestValeurMinimaleNonNulle:
    """Documentation retirée de la version publique."""

    def test_valeur_achat_un_centime_reste_intact(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute(
            "SELECT valeur_achat FROM biens WHERE id_bien = 'bien_un_centime'"
        )
        valeur = cur.fetchone()[0]
        conn.close()

        assert valeur == 1, (
            f"valeur_achat=1 (1 centime) devrait rester intact, obtenu : {valeur}"
        )

class TestNullPreexistants:
    """Documentation retirée de la version publique."""

    def test_nulls_preexistants_non_modifies(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute("""
            SELECT valeur_achat, taxe_fonciere, assurance_annuelle,
                   interet_emprunt, gli_prime_annuelle
            FROM biens WHERE id_bien = 'bien_nulls'
        """)
        row = cur.fetchone()
        conn.close()

        assert row[0] is None, f"valeur_achat devrait rester NULL, obtenu : {row[0]}"
        assert row[1] is None, f"taxe_fonciere devrait rester NULL, obtenu : {row[1]}"
        assert row[2] is None, f"assurance_annuelle devrait rester NULL, obtenu : {row[2]}"
        assert row[3] is None, f"interet_emprunt devrait rester NULL, obtenu : {row[3]}"
        assert row[4] is None, f"gli_prime_annuelle devrait rester NULL, obtenu : {row[4]}"

class TestMix:
    """Documentation retirée de la version publique."""

    def test_mix_valeur_achat_preservee_reste_converti(self, tmp_path):
        """Documentation retirée de la version publique."""
        db_path = _creer_base_test(tmp_path)
        conn = sqlite3.connect(db_path)
        _appliquer_migration(conn)

        cur = conn.execute("""
            SELECT valeur_achat, taxe_fonciere, assurance_annuelle,
                   interet_emprunt, gli_prime_annuelle
            FROM biens WHERE id_bien = 'bien_mix'
        """)
        row = cur.fetchone()
        conn.close()

        assert row[0] == 15000000, (
            f"valeur_achat=15000000 devrait être préservée, obtenu : {row[0]}"
        )
        assert row[1] is None, f"taxe_fonciere=0 devrait devenir NULL, obtenu : {row[1]}"
        assert row[2] is None, f"assurance_annuelle=0 devrait devenir NULL, obtenu : {row[2]}"
        assert row[3] is None, f"interet_emprunt=0 devrait devenir NULL, obtenu : {row[3]}"
        assert row[4] is None, f"gli_prime_annuelle=0 devrait devenir NULL, obtenu : {row[4]}"
