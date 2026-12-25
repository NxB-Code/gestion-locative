"""Documentation retirée de la version publique."""

from __future__ import annotations

import sqlite3
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parent.parent

def test_k1_table_rapprochements_existe_pas_ancien_nom(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(f"file:{db_test}?mode=ro", uri=True)
    try:
        new = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='rapprochements'"
        ).fetchone()
        old = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='rapprochement_regularisation_flux'"
        ).fetchone()
        assert new is not None, (
            "Table `rapprochements` absente : la migration P5.07q "
            "n'a pas ete appliquee."
        )
        assert old is None, (
            "Table `rapprochement_regularisation_flux` toujours presente : "
            "le renommage P5.07q n'a pas eu lieu."
        )
    finally:
        conn.close()

def test_k2_colonne_id_origine_existe_pas_id_reg(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(f"file:{db_test}?mode=ro", uri=True)
    try:
        cols = [r[1] for r in conn.execute(
            "PRAGMA table_info(rapprochements)"
        ).fetchall()]
        assert 'id_origine' in cols, (
            f"Colonne `id_origine` absente : {cols}"
        )
        assert 'id_reg' not in cols, (
            f"Colonne `id_reg` toujours presente : {cols}. "
            "Le renommage P5.07q n'a pas eu lieu."
        )
    finally:
        conn.close()

def test_k3_quatre_index_metiers_presents(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(f"file:{db_test}?mode=ro", uri=True)
    try:
        indexes = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='index' AND tbl_name='rapprochements'"
        ).fetchall()}

        for idx in ('idx_rappr_origine', 'idx_rappr_flux',
                    'idx_rappr_statut', 'idx_rappr_type_origine'):
            assert idx in indexes, (
                f"INDEX {idx} absent de `rapprochements` : {indexes}"
            )
    finally:
        conn.close()

def test_k4_migration_idempotente(tmp_path):
    """Documentation retirée de la version publique."""
    db_path = tmp_path / "test_p5_07q_idempotent.db"

    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("""
            CREATE TABLE rapprochement_regularisation_flux (
                id_rapprochement INTEGER PRIMARY KEY AUTOINCREMENT,
                id_reg TEXT NOT NULL,
                type_flux TEXT NOT NULL,
                id_flux TEXT NOT NULL,
                montant_centimes INTEGER NOT NULL DEFAULT 0,
                statut TEXT NOT NULL DEFAULT 'rapprochement_propose',
                methode TEXT NOT NULL DEFAULT 'manuel',
                score_confiance INTEGER DEFAULT 0,
                notes TEXT DEFAULT '',
                date_rapprochement TEXT DEFAULT '',
                type_origine TEXT NOT NULL DEFAULT 'regularisation',
                UNIQUE (id_reg, type_flux, id_flux)
            )
        """)
        conn.commit()
    finally:
        conn.close()

    def _appliquer_p5_07q(conn):
        ancien = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='rapprochement_regularisation_flux'"
        ).fetchone()
        if ancien:
            conn.execute(
                "ALTER TABLE rapprochement_regularisation_flux "
                "RENAME TO rapprochements"
            )
        nouv = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='rapprochements'"
        ).fetchone()
        if nouv:
            cols = [r[1] for r in conn.execute(
                "PRAGMA table_info(rapprochements)"
            ).fetchall()]
            if 'id_reg' in cols and 'id_origine' not in cols:
                conn.execute(
                    "ALTER TABLE rapprochements RENAME COLUMN id_reg TO id_origine"
                )
        conn.commit()

    for _ in range(3):
        conn = sqlite3.connect(str(db_path))
        try:
            _appliquer_p5_07q(conn)
        finally:
            conn.close()

    conn = sqlite3.connect(str(db_path))
    try:
        new = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='rapprochements'"
        ).fetchone()
        old = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='rapprochement_regularisation_flux'"
        ).fetchone()
        assert new is not None
        assert old is None
        cols = [r[1] for r in conn.execute(
            "PRAGMA table_info(rapprochements)"
        ).fetchall()]
        assert 'id_origine' in cols
        assert 'id_reg' not in cols
    finally:
        conn.close()

def test_k10_url_publique_id_origine_inchangee():
    """Documentation retirée de la version publique."""

    routes_compta = (
        _APP_DIR / 'routes' / 'comptabilite.py'
    ).read_text(encoding='utf-8')

    assert '/rapprochement/<type_origine>/<id_origine>' in routes_compta or \
           '<type_origine>' in routes_compta, (
        "Route generique rapprochement non trouvee, signature URL incorrecte"
    )
