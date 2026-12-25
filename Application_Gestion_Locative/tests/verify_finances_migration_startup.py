"""Documentation retirée de la version publique."""
import json
import sqlite3
import sys
from pathlib import Path

def main():
    import isolation_exploitabilite_finances as isolation
    root=Path(sys.argv[1]).resolve()
    assert root.is_relative_to(isolation.WORKSPACE/'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/finances')
    assert (root/'restart_expected.json').is_file()
    events=isolation.install_guards(root)
    import app,database
    from db import core
    source=Path(core.DB_PATH)
    results=[]
    for kind in ('paiement','revision'):
        target=root/f'startup-migration-{kind}.db'
        assert not target.exists()
        with sqlite3.connect(source) as origin,sqlite3.connect(target) as dest:
            origin.backup(dest)
        migration='exp20260912_soumissions_'+kind
        table='soumissions_'+kind
        with sqlite3.connect(target) as conn:
            conn.execute('DROP TABLE '+table)
            conn.execute('DELETE FROM schema_migrations WHERE id=?',(migration,))
            payments_before=conn.execute('SELECT * FROM flux_paiements_details').fetchall()
            conn.execute("CREATE TRIGGER startup_fault BEFORE INSERT ON schema_migrations WHEN NEW.id='"+migration+"' BEGIN SELECT RAISE(ABORT,'FICTITIOUS init interruption'); END")
        backup=root/f'startup-before-{kind}.db'
        with sqlite3.connect(target) as origin,sqlite3.connect(backup) as dest:
            origin.backup(dest)
        before_hash=isolation.digest(backup)
        core.DB_PATH=str(target);database.DB_PATH=str(target)
        interrupted=False
        try:
            app.init_db()
        except sqlite3.IntegrityError:
            interrupted=True
        with sqlite3.connect(target) as conn:
            absent=not conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchall()
            payments_after=conn.execute('SELECT * FROM flux_paiements_details').fetchall()
            conn.execute('DROP TRIGGER startup_fault')
        app.init_db();app.init_db()
        with sqlite3.connect(target) as conn:
            one=conn.execute('SELECT COUNT(*) FROM schema_migrations WHERE id=?',(migration,)).fetchone()[0]==1
            preserved=conn.execute('SELECT * FROM flux_paiements_details').fetchall()==payments_before
        results.append(dict(kind=kind,interrupted=interrupted,rollback=absent and payments_after==payments_before,
                            retry_once=one,old_payments_preserved=preserved,backup_unchanged=isolation.digest(backup)==before_hash))
    isolation.attest(root)
    (root/'migration_startup_results.json').write_text(json.dumps(dict(results=results,guard_events=events),indent=2),encoding='utf8')
    print(json.dumps(results,indent=2))
    return int(any(not all(v for k,v in r.items() if k!='kind') for r in results))

if __name__=='__main__':
    sys.exit(main())
