"""Documentation retirée de la version publique."""

import sqlite3
import unittest

from db.schema import _seed_indices

INSEE_IRL = {
    (2022, "T1"): (133.93, 2.48),
    (2022, "T2"): (135.84, 3.60),
    (2022, "T3"): (136.27, 3.49),
    (2022, "T4"): (137.26, 3.50),
    (2023, "T1"): (138.61, 3.49),
    (2023, "T2"): (140.59, 3.50),
    (2023, "T3"): (141.03, 3.49),
    (2023, "T4"): (142.06, 3.50),
    (2024, "T1"): (143.46, 3.50),
    (2024, "T2"): (145.17, 3.26),
    (2024, "T3"): (144.51, 2.47),
    (2024, "T4"): (144.64, 1.82),
    (2025, "T1"): (145.47, 1.40),
    (2025, "T2"): (146.68, 1.04),
}

class TestIndicesOfficielsSeed(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.executescript("""
            CREATE TABLE indices_irl (
                cle TEXT PRIMARY KEY, type_indice TEXT, trimestre TEXT,
                annee INTEGER, valeur REAL, variation REAL
            );
            CREATE TABLE historique_revisions (
                id_revision INTEGER PRIMARY KEY, ancien_loyer INTEGER,
                nouveau_loyer INTEGER, irl_ref TEXT, irl_nouveau TEXT
            );
        """)

    def tearDown(self):
        self.conn.close()

    def test_base_neuve_recoit_exactement_la_serie_insee(self):
        _seed_indices(self.conn)
        rows = self.conn.execute(
            "SELECT type_indice, annee, trimestre, valeur, variation FROM indices_irl"
        ).fetchall()
        self.assertEqual(len(rows), len(INSEE_IRL))
        self.assertTrue(all(typ == "IRL" for typ, *_ in rows))
        self.assertEqual(
            {(annee, trimestre): (valeur, variation)
             for _, annee, trimestre, valeur, variation in rows},
            INSEE_IRL,
        )

    def test_rejeu_preserve_indices_existants_et_loyer_historique(self):
        self.conn.execute(
            "INSERT INTO indices_irl VALUES (?,?,?,?,?,?)",
            ("IRL-T2-2024", "IRL", "T2", 2024, 144.41, 1.96),
        )
        self.conn.execute(
            "INSERT INTO indices_irl VALUES (?,?,?,?,?,?)",
            ("IRL-T3-2025", "IRL", "T3", 2025, 999.99, 0.01),
        )
        self.conn.execute(
            "INSERT INTO historique_revisions VALUES (1, 120000, 123456, '140.59', '143.46')"
        )
        avant = {
            table: self.conn.execute(f"SELECT * FROM {table}").fetchall()
            for table in ("indices_irl", "historique_revisions")
        }

        _seed_indices(self.conn)
        _seed_indices(self.conn)

        apres = {
            table: self.conn.execute(f"SELECT * FROM {table}").fetchall()
            for table in avant
        }
        self.assertEqual(apres, avant)

if __name__ == "__main__":
    unittest.main()
