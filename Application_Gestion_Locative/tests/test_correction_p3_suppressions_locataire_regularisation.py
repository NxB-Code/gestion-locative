"""Documentation retirée de la version publique."""
import os
import sqlite3
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

def _preparer_base_complete(conn):
    """Documentation retirée de la version publique."""
    conn.execute("PRAGMA foreign_keys = ON")

    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE locataires (
            id_locataire        TEXT PRIMARY KEY,
            identite_complete   TEXT DEFAULT '',
            statut_locataire    TEXT DEFAULT 'Actif',
            id_bien_affecte     TEXT DEFAULT '',
            archive             INTEGER DEFAULT 0,
            date_archive        TEXT DEFAULT '',
            solde_ouverture     INTEGER DEFAULT 0,
            mois_reprise        TEXT DEFAULT NULL   -- CA-1-3c : la colonne du point de reprise (lue par la ventilation)
        );
        CREATE TABLE flux_financiers (
            id_transaction   TEXT PRIMARY KEY,
            id_locataire     TEXT,
            statut_paiement  TEXT DEFAULT 'En attente',
            archive          INTEGER DEFAULT 0,
            mois_facturation TEXT DEFAULT '',
            loyer_hc_appele  INTEGER DEFAULT 0,
            charges_appelees INTEGER DEFAULT 0,
            total_encaisse_reel INTEGER DEFAULT 0,
            date_encaissement TEXT DEFAULT '',
            remise_base INTEGER NOT NULL DEFAULT 0 CHECK (typeof(remise_base) = 'integer' AND remise_base >= 0),
            remise_taxe INTEGER NOT NULL DEFAULT 0 CHECK (typeof(remise_taxe) = 'integer' AND remise_taxe >= 0),
            date_remise TEXT DEFAULT NULL CHECK (date_remise IS NULL OR date(date_remise) IS date_remise),
            -- TVA-LOY L5 : la porte TTC lit les colonnes figées du flux (schéma réel : db/schema.py, migrations de la TVA)
            taux_tva_pdm INTEGER DEFAULT NULL,
            tva_appelee INTEGER NOT NULL DEFAULT 0,
            tva_base_ht INTEGER DEFAULT NULL
        );
        CREATE TABLE restitutions_dg (
            id_restitution   TEXT PRIMARY KEY,
            id_locataire     TEXT,
            statut           TEXT DEFAULT 'En attente'
        );
        CREATE TABLE baux (
            id_bail          INTEGER PRIMARY KEY AUTOINCREMENT,
            id_locataire     TEXT,
            statut           TEXT DEFAULT 'Brouillon'
        );
        -- regularisations_charges : volontairement sans date_archive
        -- pour reproduire le bug ANO-07 tel qu'il est sur certaines bases
        CREATE TABLE regularisations_charges (
            id_reg           TEXT PRIMARY KEY,
            id_locataire     TEXT,
            annee            INTEGER DEFAULT 0,
            statut           TEXT DEFAULT 'A régulariser',
            archive          INTEGER DEFAULT 0
        );
        CREATE TABLE journal_audit (
            id_action       INTEGER PRIMARY KEY AUTOINCREMENT,
            date_action     TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            type_action     TEXT NOT NULL DEFAULT '',
            entite_type     TEXT NOT NULL DEFAULT '',
            entite_id       TEXT DEFAULT '',
            description     TEXT DEFAULT '',
            detail_avant    TEXT DEFAULT '',
            detail_apres    TEXT DEFAULT '',
            ip_source       TEXT DEFAULT ''
        );
        """
    )
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete) "
        "VALUES ('LOC-OK', 'Martin Durand')"
    )
    conn.execute(
        "INSERT INTO regularisations_charges (id_reg, id_locataire, annee, statut) "
        "VALUES ('REG-2024-LOC-OK', 'LOC-OK', 2024, 'Soldé'), "
        "('REG-2025-LOC-OK', 'LOC-OK', 2025, 'A régulariser')"
    )
    conn.commit()

def _initialiser_module_db_en_memoire(conn):
    """Documentation retirée de la version publique."""
    from contextlib import contextmanager

    @contextmanager
    def _ctx(commit=False):
        try:
            yield conn
            if commit:
                conn.commit()
        except Exception:
            if commit:
                conn.rollback()
            raise

    return _ctx

class TestArchiverEntiteDefensif(unittest.TestCase):
    """Documentation retirée de la version publique."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        _preparer_base_complete(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_archiver_entite_table_avec_date_archive(self):
        """Documentation retirée de la version publique."""
        from db import operations

        ctx = _initialiser_module_db_en_memoire(self.conn)
        with mock.patch.object(operations, "get_db_context", ctx):
            operations.archiver_entite("locataires", "id_locataire", "LOC-OK")
        archive = self.conn.execute(
            "SELECT archive, date_archive FROM locataires WHERE id_locataire='LOC-OK'"
        ).fetchone()
        self.assertEqual(archive[0], 1)
        self.assertNotEqual(archive[1], "", "date_archive doit etre renseignee")

    def test_archiver_entite_table_sans_date_archive(self):
        """Documentation retirée de la version publique."""
        from db import operations
        ctx = _initialiser_module_db_en_memoire(self.conn)
        with mock.patch.object(operations, "get_db_context", ctx):
            operations.archiver_entite(
                "regularisations_charges", "id_reg", "REG-2024-LOC-OK"
            )
        ligne = self.conn.execute(
            "SELECT archive FROM regularisations_charges WHERE id_reg='REG-2024-LOC-OK'"
        ).fetchone()
        self.assertEqual(ligne[0], 1)

    def test_archiver_entite_refuse_table_sans_colonne_archive(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("CREATE TABLE table_sans_archive (id TEXT PRIMARY KEY)")
        self.conn.commit()
        from db import operations
        ctx = _initialiser_module_db_en_memoire(self.conn)
        with mock.patch.object(operations, "get_db_context", ctx):
            with self.assertRaises(ValueError):
                operations.archiver_entite("table_sans_archive", "id", "X")

class TestArchiverLocataireTransactionnel(unittest.TestCase):
    """Documentation retirée de la version publique."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        _preparer_base_complete(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_archiver_locataire_sans_dependances_ok(self):
        """Documentation retirée de la version publique."""
        from db import operations
        ctx = _initialiser_module_db_en_memoire(self.conn)
        with mock.patch.object(operations, "get_db_context", ctx):

            self.conn.execute(
                "UPDATE regularisations_charges SET statut='Soldé' "
                "WHERE id_locataire='LOC-OK'"
            )
            succes, msg = operations.archiver_locataire("LOC-OK")
        self.assertTrue(succes, f"Archivage doit reussir : {msg}")
        etat = self.conn.execute(
            "SELECT archive FROM locataires WHERE id_locataire='LOC-OK'"
        ).fetchone()
        self.assertEqual(etat[0], 1)

        nb_audit = self.conn.execute(
            "SELECT COUNT(*) FROM journal_audit "
            "WHERE type_action='ARCHIVER' AND entite_type='locataire'"
        ).fetchone()[0]
        self.assertEqual(nb_audit, 1, "journal_audit doit tracer l'archivage")

    def test_archiver_locataire_bloque_par_flux_impayes(self):
        """Documentation retirée de la version publique."""
        self.conn.execute(
            "INSERT INTO flux_financiers (id_transaction, id_locataire, statut_paiement, mois_facturation, "
            "loyer_hc_appele, charges_appelees, total_encaisse_reel) "
            "VALUES ('FLX-1', 'LOC-OK', 'Impayé', '2026-03', 80000, 0, 0)"
        )

        self.conn.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='LOC-OK'")
        self.conn.commit()
        from db import operations
        ctx = _initialiser_module_db_en_memoire(self.conn)
        with mock.patch.object(operations, "get_db_context", ctx):
            succes, msg = operations.archiver_locataire("LOC-OK")
        self.assertFalse(succes)
        self.assertIn("dépendances actives", msg)
        etat = self.conn.execute(
            "SELECT archive FROM locataires WHERE id_locataire='LOC-OK'"
        ).fetchone()
        self.assertEqual(etat[0], 0, "Locataire ne doit pas avoir ete archive")

    def test_archiver_locataire_forcer_bypasse_dependances(self):
        """Documentation retirée de la version publique."""
        self.conn.execute(
            "INSERT INTO flux_financiers (id_transaction, id_locataire, statut_paiement) "
            "VALUES ('FLX-2', 'LOC-OK', 'Impayé')"
        )
        self.conn.commit()
        from db import operations
        ctx = _initialiser_module_db_en_memoire(self.conn)
        with mock.patch.object(operations, "get_db_context", ctx):
            succes, _ = operations.archiver_locataire("LOC-OK", forcer=True)
        self.assertTrue(succes)

    def test_archiver_locataire_capture_database_is_locked(self):
        """Documentation retirée de la version publique."""
        from db import operations

        from contextlib import contextmanager

        @contextmanager
        def _ctx_locked(commit=False):
            yield _ConnexionQuiLock()

        class _ConnexionQuiLock:
            def execute(self, *args, **kwargs):
                raise sqlite3.OperationalError("database is locked")

        with mock.patch.object(operations, "get_db_context", _ctx_locked):
            succes, msg = operations.archiver_locataire("LOC-OK")
        self.assertFalse(succes)
        self.assertIn("verrouillee", msg.lower())
        self.assertIn("reessayez", msg.lower())

class TestDependancesLocataireConnPartagee(unittest.TestCase):
    """Documentation retirée de la version publique."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        _preparer_base_complete(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_dependances_vides(self):
        from db import operations

        self.conn.execute(
            "UPDATE regularisations_charges SET statut='Soldé' "
            "WHERE id_locataire='LOC-OK'"
        )
        self.conn.commit()
        deps = operations._dependances_locataire_depuis_conn(self.conn, "LOC-OK")
        self.assertEqual(deps, {})

    def test_dependances_regularisation_bloquante(self):
        from db import operations

        deps = operations._dependances_locataire_depuis_conn(self.conn, "LOC-OK")
        self.assertIn("regularisations_en_attente", deps)
        self.assertEqual(deps["regularisations_en_attente"], 1)

    def test_dependances_bail_signe(self):
        self.conn.execute(
            "INSERT INTO baux (id_locataire, statut) VALUES ('LOC-OK', 'Signé')"
        )
        self.conn.commit()
        from db import operations
        self.conn.execute(
            "UPDATE regularisations_charges SET statut='Soldé' "
            "WHERE id_locataire='LOC-OK'"
        )
        deps = operations._dependances_locataire_depuis_conn(self.conn, "LOC-OK")
        self.assertIn("baux_signes", deps)
        self.assertEqual(deps["baux_signes"], 1)

class TestMigrationRegularisationsDateArchive(unittest.TestCase):
    """Documentation retirée de la version publique."""

    def test_migration_ajoute_date_archive(self):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(":memory:")
        conn.executescript(
            """
            CREATE TABLE regularisations_charges (
                id_reg   TEXT PRIMARY KEY,
                archive  INTEGER DEFAULT 0
            );
            """
        )
        conn.commit()
        cols = [r[1] for r in conn.execute(
            "PRAGMA table_info(regularisations_charges)"
        ).fetchall()]
        self.assertNotIn("date_archive", cols, "Etat initial : sans date_archive")

        if "date_archive" not in cols:
            conn.execute(
                "ALTER TABLE regularisations_charges "
                "ADD COLUMN date_archive TEXT DEFAULT ''"
            )
        conn.commit()

        cols_apres = [r[1] for r in conn.execute(
            "PRAGMA table_info(regularisations_charges)"
        ).fetchall()]
        self.assertIn("date_archive", cols_apres)
        conn.close()

if __name__ == "__main__":
    unittest.main()
