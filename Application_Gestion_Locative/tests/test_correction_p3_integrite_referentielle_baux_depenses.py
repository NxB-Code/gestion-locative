"""Documentation retirée de la version publique."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

def _initialiser_schema(conn):
    """Documentation retirée de la version publique."""
    conn.execute("PRAGMA foreign_keys = ON")

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS societes (
            id_societe  TEXT PRIMARY KEY,
            nom_societe TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS locataires (
            id_locataire      TEXT PRIMARY KEY,
            identite_complete TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS baux (
            id_bail         INTEGER PRIMARY KEY AUTOINCREMENT,
            id_locataire    TEXT NOT NULL REFERENCES locataires(id_locataire),
            version         INTEGER NOT NULL DEFAULT 1,
            type_bail       TEXT DEFAULT 'Nouveau',
            statut          TEXT DEFAULT 'Brouillon',
            date_generation TEXT DEFAULT '',
            date_signature  TEXT DEFAULT '',
            date_debut      TEXT DEFAULT '',
            date_fin        TEXT DEFAULT '',
            notes           TEXT DEFAULT '',
            chemin_fichier  TEXT DEFAULT '',
            genere_app      INTEGER DEFAULT 1,
            CHECK(date_fin = '' OR date_debut = '' OR date_fin > date_debut)
        );
        CREATE TABLE IF NOT EXISTS depenses (
            id_depense         TEXT PRIMARY KEY,
            date_depense       TEXT DEFAULT '',
            categorie          TEXT DEFAULT '',
            sous_categorie     TEXT DEFAULT '',
            libelle            TEXT DEFAULT '',
            montant            INTEGER DEFAULT 0,
            id_societe         TEXT DEFAULT '',
            id_bien            TEXT DEFAULT '',
            fournisseur        TEXT DEFAULT '',
            reference          TEXT DEFAULT '',
            notes              TEXT DEFAULT '',
            rapproche          INTEGER DEFAULT 0,
            id_ligne_bancaire  TEXT DEFAULT ''
        );

        CREATE TRIGGER IF NOT EXISTS trg_depenses_societe_fk_insert
        BEFORE INSERT ON depenses
        FOR EACH ROW
        WHEN NEW.id_societe IS NOT NULL
          AND NEW.id_societe != ''
          AND NOT EXISTS (SELECT 1 FROM societes WHERE id_societe = NEW.id_societe)
        BEGIN
            SELECT RAISE(ABORT, 'Integrite referentielle : depenses.id_societe pointe vers une societe inexistante');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_depenses_societe_fk_update
        BEFORE UPDATE OF id_societe ON depenses
        FOR EACH ROW
        WHEN NEW.id_societe IS NOT NULL
          AND NEW.id_societe != ''
          AND NOT EXISTS (SELECT 1 FROM societes WHERE id_societe = NEW.id_societe)
        BEGIN
            SELECT RAISE(ABORT, 'Integrite referentielle : depenses.id_societe pointe vers une societe inexistante');
        END;
        """
    )

    conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-OK', 'SCI Exemple')")
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete) "
        "VALUES ('LOC-OK', 'Martin Durand')"
    )
    conn.commit()

class TestFkBauxIdLocataire(unittest.TestCase):
    """Documentation retirée de la version publique."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        _initialiser_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_insert_bail_avec_locataire_existant_ok(self):
        """Documentation retirée de la version publique."""
        self.conn.execute(
            "INSERT INTO baux (id_locataire, date_debut, date_fin) "
            "VALUES ('LOC-OK', '2026-01-01', '2029-01-01')"
        )
        self.conn.commit()
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0],
            1,
        )

    def test_insert_bail_avec_locataire_inexistant_refuse(self):
        """Documentation retirée de la version publique."""
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO baux (id_locataire, date_debut, date_fin) "
                "VALUES ('LOC-GHOST', '2026-01-01', '2029-01-01')"
            )
            self.conn.commit()

    def test_schema_baux_contient_fk_id_locataire(self):
        """Documentation retirée de la version publique."""
        fk = self.conn.execute("PRAGMA foreign_key_list(baux)").fetchall()
        ref_id_locataire = [row for row in fk if row[3] == "id_locataire"]
        self.assertEqual(
            len(ref_id_locataire),
            1,
            "La FK baux.id_locataire -> locataires doit etre declaree dans le schema",
        )
        self.assertEqual(
            ref_id_locataire[0][2],
            "locataires",
            "La FK baux.id_locataire doit pointer vers la table locataires",
        )

class TestTriggersDepensesIdSociete(unittest.TestCase):
    """Documentation retirée de la version publique."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        _initialiser_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_insert_depense_avec_societe_existante_ok(self):
        """Documentation retirée de la version publique."""
        self.conn.execute(
            "INSERT INTO depenses (id_depense, libelle, montant, id_societe) "
            "VALUES ('DEP-1', 'Assurance', 12000, 'SOC-OK')"
        )
        self.conn.commit()
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM depenses").fetchone()[0],
            1,
        )

    def test_insert_depense_avec_id_societe_vide_ok(self):
        """Documentation retirée de la version publique."""
        self.conn.execute(
            "INSERT INTO depenses (id_depense, libelle, montant, id_societe) "
            "VALUES ('DEP-2', 'Divers', 5000, '')"
        )
        self.conn.commit()
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM depenses").fetchone()[0],
            1,
        )

    def test_insert_depense_avec_societe_inexistante_refuse(self):
        """Documentation retirée de la version publique."""
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO depenses (id_depense, libelle, montant, id_societe) "
                "VALUES ('DEP-3', 'Ghost', 10000, 'SOC-GHOST')"
            )
            self.conn.commit()

    def test_update_depense_vers_societe_inexistante_refuse(self):
        """Documentation retirée de la version publique."""
        self.conn.execute(
            "INSERT INTO depenses (id_depense, libelle, montant, id_societe) "
            "VALUES ('DEP-4', 'Depart', 1000, 'SOC-OK')"
        )
        self.conn.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "UPDATE depenses SET id_societe = 'SOC-GHOST' WHERE id_depense = 'DEP-4'"
            )
            self.conn.commit()

    def test_update_depense_vers_autre_societe_valide_ok(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO societes VALUES ('SOC-OK-2', 'SCI Seconde')")
        self.conn.execute(
            "INSERT INTO depenses (id_depense, libelle, montant, id_societe) "
            "VALUES ('DEP-5', 'Depart', 1000, 'SOC-OK')"
        )
        self.conn.commit()
        self.conn.execute(
            "UPDATE depenses SET id_societe = 'SOC-OK-2' WHERE id_depense = 'DEP-5'"
        )
        self.conn.commit()
        ligne = self.conn.execute(
            "SELECT id_societe FROM depenses WHERE id_depense = 'DEP-5'"
        ).fetchone()
        self.assertEqual(ligne[0], "SOC-OK-2")

    def test_triggers_installes_dans_sqlite_master(self):
        """Documentation retirée de la version publique."""
        triggers = [
            r[0] for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'trigger' "
                "AND name LIKE 'trg_depenses_societe_fk_%'"
            ).fetchall()
        ]
        self.assertIn("trg_depenses_societe_fk_insert", triggers)
        self.assertIn("trg_depenses_societe_fk_update", triggers)

class TestMigrationFkP3Idempotence(unittest.TestCase):
    """Documentation retirée de la version publique."""

    def _appliquer_migration(self, conn):
        """Documentation retirée de la version publique."""

        fk_list = conn.execute("PRAGMA foreign_key_list(baux)").fetchall()
        has_fk = any(
            (row[3] == "id_locataire" and row[2] == "locataires") for row in fk_list
        )
        if has_fk:
            return "deja_migree"
        orphelins = conn.execute(
            "SELECT id_bail FROM baux "
            "WHERE id_locataire NOT IN (SELECT id_locataire FROM locataires)"
        ).fetchall()
        if orphelins:
            return "differee"
        conn.execute("""
            CREATE TABLE IF NOT EXISTS baux_fk_p3_new (
                id_bail         INTEGER PRIMARY KEY AUTOINCREMENT,
                id_locataire    TEXT NOT NULL REFERENCES locataires(id_locataire),
                version         INTEGER NOT NULL DEFAULT 1,
                type_bail       TEXT DEFAULT 'Nouveau',
                statut          TEXT DEFAULT 'Brouillon',
                date_generation TEXT DEFAULT '',
                date_signature  TEXT DEFAULT '',
                date_debut      TEXT DEFAULT '',
                date_fin        TEXT DEFAULT '',
                notes           TEXT DEFAULT '',
                chemin_fichier  TEXT DEFAULT '',
                genere_app      INTEGER DEFAULT 1,
                CHECK(date_fin = '' OR date_debut = '' OR date_fin > date_debut)
            )
        """)
        conn.execute("""
            INSERT OR IGNORE INTO baux_fk_p3_new
            (id_bail, id_locataire, version, type_bail, statut,
             date_generation, date_signature, date_debut, date_fin,
             notes, chemin_fichier, genere_app)
            SELECT id_bail, id_locataire, version, type_bail, statut,
                   date_generation, date_signature, date_debut, date_fin,
                   notes, chemin_fichier, genere_app FROM baux
        """)
        conn.execute("DROP TABLE baux")
        conn.execute("ALTER TABLE baux_fk_p3_new RENAME TO baux")
        conn.commit()
        return "appliquee"

    def test_migration_appliquee_puis_idempotente(self):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(":memory:")
        conn.execute("PRAGMA foreign_keys = ON")

        conn.executescript(
            """
            CREATE TABLE locataires (
                id_locataire TEXT PRIMARY KEY,
                identite_complete TEXT DEFAULT ''
            );
            CREATE TABLE baux (
                id_bail         INTEGER PRIMARY KEY AUTOINCREMENT,
                id_locataire    TEXT NOT NULL,
                version         INTEGER NOT NULL DEFAULT 1,
                type_bail       TEXT DEFAULT 'Nouveau',
                statut          TEXT DEFAULT 'Brouillon',
                date_generation TEXT DEFAULT '',
                date_signature  TEXT DEFAULT '',
                date_debut      TEXT DEFAULT '',
                date_fin        TEXT DEFAULT '',
                notes           TEXT DEFAULT '',
                chemin_fichier  TEXT DEFAULT '',
                genere_app      INTEGER DEFAULT 1,
                CHECK(date_fin = '' OR date_debut = '' OR date_fin > date_debut)
            );
            """
        )
        conn.execute(
            "INSERT INTO locataires (id_locataire) VALUES ('LOC-1'), ('LOC-2')"
        )
        conn.execute(
            "INSERT INTO baux (id_locataire, date_debut, date_fin) "
            "VALUES ('LOC-1', '2025-01-01', '2028-01-01'), "
            "('LOC-2', '2025-06-01', '2028-06-01')"
        )
        conn.commit()

        resultat_1 = self._appliquer_migration(conn)
        self.assertEqual(resultat_1, "appliquee")

        nb_baux = conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0]
        self.assertEqual(nb_baux, 2, "Les baux existants doivent etre preserves")

        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO baux (id_locataire, date_debut, date_fin) "
                "VALUES ('LOC-GHOST', '2026-01-01', '2029-01-01')"
            )
            conn.commit()

        resultat_2 = self._appliquer_migration(conn)
        self.assertEqual(resultat_2, "deja_migree")

        conn.close()

    def test_migration_differee_si_orphelins_baux(self):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(":memory:")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(
            """
            CREATE TABLE locataires (
                id_locataire TEXT PRIMARY KEY,
                identite_complete TEXT DEFAULT ''
            );
            CREATE TABLE baux (
                id_bail         INTEGER PRIMARY KEY AUTOINCREMENT,
                id_locataire    TEXT NOT NULL,
                version         INTEGER NOT NULL DEFAULT 1,
                type_bail       TEXT DEFAULT 'Nouveau',
                statut          TEXT DEFAULT 'Brouillon',
                date_generation TEXT DEFAULT '',
                date_signature  TEXT DEFAULT '',
                date_debut      TEXT DEFAULT '',
                date_fin        TEXT DEFAULT '',
                notes           TEXT DEFAULT '',
                chemin_fichier  TEXT DEFAULT '',
                genere_app      INTEGER DEFAULT 1,
                CHECK(date_fin = '' OR date_debut = '' OR date_fin > date_debut)
            );
            """
        )
        conn.execute("INSERT INTO locataires (id_locataire) VALUES ('LOC-1')")
        conn.execute(
            "INSERT INTO baux (id_locataire, date_debut, date_fin) "
            "VALUES ('LOC-1', '2025-01-01', '2028-01-01'), "
            "('LOC-ORPHELIN', '2025-06-01', '2028-06-01')"
        )
        conn.commit()

        resultat = self._appliquer_migration(conn)
        self.assertEqual(resultat, "differee")

        nb_baux = conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0]
        self.assertEqual(nb_baux, 2, "L'orphelin ne doit pas etre supprime silencieusement")

        fk_list = conn.execute("PRAGMA foreign_key_list(baux)").fetchall()
        self.assertEqual(
            len(fk_list), 0,
            "La migration FK doit etre differee tant que les orphelins existent",
        )

        conn.close()

if __name__ == "__main__":
    unittest.main()
