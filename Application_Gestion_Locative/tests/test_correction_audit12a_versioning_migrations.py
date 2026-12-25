# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3

import database
from db import schema as db_schema

def test_init_db_trace_les_migrations_versionnees(db_test):
    rows = database.fetchall("SELECT id, applique_le FROM schema_migrations")
    ids = {r['id'] for r in rows}
    attendus = {m[0] for m in db_schema.MIGRATIONS_VERSIONNEES}
    assert attendus <= ids, f"manquantes : {attendus - ids}"
    assert all(r['applique_le'] for r in rows)

def test_runner_applique_une_seule_fois(tmp_path, monkeypatch):
    conn = sqlite3.connect(str(tmp_path / "registre.db"))
    compteur = {'n': 0}

    def fausse_migration(c):
        compteur['n'] += 1

    monkeypatch.setattr(db_schema, 'MIGRATIONS_VERSIONNEES',
                        [('test_mig_unique', fausse_migration, False)])
    db_schema._appliquer_migrations_versionnees(conn)
    db_schema._appliquer_migrations_versionnees(conn)
    assert compteur['n'] == 1
    row = conn.execute(
        "SELECT applique_le FROM schema_migrations WHERE id='test_mig_unique'"
    ).fetchone()
    assert row and row[0]
    conn.close()

def test_runner_echec_tolere_reessaye_et_strict_propage(tmp_path, monkeypatch):
    conn = sqlite3.connect(str(tmp_path / "echecs.db"))

    def migration_cassee(c):
        raise RuntimeError("boum")

    monkeypatch.setattr(db_schema, 'MIGRATIONS_VERSIONNEES',
                        [('test_mig_tolerante', migration_cassee, True)])
    db_schema._appliquer_migrations_versionnees(conn)
    assert conn.execute(
        "SELECT COUNT(*) FROM schema_migrations WHERE id='test_mig_tolerante'"
    ).fetchone()[0] == 0

    monkeypatch.setattr(db_schema, 'MIGRATIONS_VERSIONNEES',
                        [('test_mig_stricte', migration_cassee, False)])
    try:
        db_schema._appliquer_migrations_versionnees(conn)
        assert False, "l'échec strict aurait dû propager"
    except RuntimeError:
        pass
    conn.close()

def test_init_db_reexecutable_sans_doublon(db_test):
    avant = sorted(r['id'] for r in database.fetchall("SELECT id FROM schema_migrations"))
    database.init_db()
    apres = sorted(r['id'] for r in database.fetchall("SELECT id FROM schema_migrations"))
    assert avant == apres
