"""Documentation retirée de la version publique."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Iterable, Optional

_PREFIXES_EXCLUS = (
    "sqlite_",
)
_SUFFIXES_FTS_AUX = (
    "_fts_data",
    "_fts_idx",
    "_fts_docsize",
    "_fts_config",
    "_fts_content",
)

def _est_table_exclue(nom_table: str) -> bool:
    """Documentation retirée de la version publique."""
    if nom_table.startswith(_PREFIXES_EXCLUS):
        return True
    for suf in _SUFFIXES_FTS_AUX:
        if nom_table.endswith(suf):
            return True
    return False

def _lister_tables(conn: sqlite3.Connection) -> list[str]:
    """Documentation retirée de la version publique."""
    rows = conn.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type='table' AND name NOT LIKE 'sqlite_%' "
        "ORDER BY name"
    ).fetchall()
    return [r[0] for r in rows if not _est_table_exclue(r[0])]

def _lister_pk(conn: sqlite3.Connection, table: str) -> list[str]:
    """Documentation retirée de la version publique."""
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    # PRAGMA table_info renvoie (cid, name, type, notnull, dflt, pk)

    pks = [(r[5], r[1]) for r in rows if r[5] > 0]
    pks.sort()
    return [name for _, name in pks]

def checksum_logique(
    db_path: str | Path,
    *,
    tables_exclues_supplementaires: Optional[Iterable[str]] = None,
) -> str:
    """Documentation retirée de la version publique."""
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"Base introuvable : {db_path}")

    exclues_extra = set(tables_exclues_supplementaires or ())

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        h = hashlib.sha256()

        # PRAGMA optimize sans mutation de donnees logiques (cf. docstring).
        user_version = conn.execute("PRAGMA user_version").fetchone()[0]
        application_id = conn.execute("PRAGMA application_id").fetchone()[0]
        h.update(f"SCHEMA|{user_version}|{application_id}\n".encode("utf-8"))

        tables = _lister_tables(conn)
        tables = [t for t in tables if t not in exclues_extra]
        for t in tables:
            count = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            h.update(f"TABLE|{t}|count={count}\n".encode("utf-8"))

            pks = _lister_pk(conn, t)
            if not pks:

                continue

            cols_sql = ", ".join(pks)
            order_sql = ", ".join(pks)
            rows = conn.execute(
                f"SELECT {cols_sql} FROM {t} ORDER BY {order_sql}"
            ).fetchall()
            for row in rows:
                cle = "|".join("" if v is None else str(v) for v in row)
                h.update(f"PK|{t}|{cle}\n".encode("utf-8"))

        return h.hexdigest()
    finally:
        conn.close()
