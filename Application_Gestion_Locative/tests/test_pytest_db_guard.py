import os
import sqlite3
from pathlib import Path

import pytest

from db import core as db_core

APP_DIR = Path(__file__).resolve().parent.parent
PROD_DB = APP_DIR / "données" / "gestion.db"

def _is_under(child: Path, parent: Path) -> bool:
    return os.path.commonpath([str(child), str(parent)]) == str(parent)

def test_init_db_refuse_prod_path_sous_pytest(monkeypatch):
    before_exists = PROD_DB.exists()
    monkeypatch.setattr(db_core, "DB_PATH", str(PROD_DB))

    with pytest.raises(RuntimeError, match="base de production"):
        db_core.init_db()

    assert PROD_DB.exists() == before_exists

def test_get_db_refuse_prod_path_sous_pytest(monkeypatch):
    before_exists = PROD_DB.exists()
    monkeypatch.setattr(db_core, "DB_PATH", str(PROD_DB))

    with pytest.raises(RuntimeError, match="base de production"):
        db_core.get_db()

    assert PROD_DB.exists() == before_exists

def test_sqlite_connect_direct_refuse_prod_write_capable():
    before_exists = PROD_DB.exists()

    with pytest.raises(RuntimeError, match="chemin de production"):
        sqlite3.connect(str(PROD_DB))

    assert PROD_DB.exists() == before_exists

def test_sqlite_connect_direct_accepte_tmp_path(tmp_path):
    db_path = tmp_path / "donnees" / "gestion.db"
    db_path.parent.mkdir()

    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("CREATE TABLE garde_fou_test (id INTEGER PRIMARY KEY)")
        conn.commit()
    finally:
        conn.close()

    assert db_path.exists()

def test_db_test_fixture_cree_base_dans_tmp_path(db_test, tmp_path):
    db_path = Path(db_test).resolve()
    tmp_root = tmp_path.resolve()

    assert _is_under(db_path, tmp_root)
    assert db_path.name == "gestion.db"

    conn = sqlite3.connect(db_test)
    try:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'societes'"
        ).fetchone()
    finally:
        conn.close()

    assert row is not None

@pytest.mark.parametrize('suffixe', ['?mode=ro', '?immutable=1', '?mode=ro&immutable=1'], ids=['ro', 'immutable', 'ro_immutable'])
def test_sqlite_connect_refuse_prod_meme_en_lecture_seule(suffixe):
    """Documentation retirée de la version publique."""
    uri = PROD_DB.resolve().as_uri() + suffixe
    with pytest.raises(RuntimeError, match="chemin de production"):
        sqlite3.connect(uri, uri=True)
