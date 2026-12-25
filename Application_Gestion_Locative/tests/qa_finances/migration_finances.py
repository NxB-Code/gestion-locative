"""Documentation retirée de la version publique."""
import sys,json,sqlite3,shutil,hashlib,traceback
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import isolation_exploitabilite_finances as isolation
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('--root',type=Path,required=True)
parser.add_argument('--old',type=Path,required=True)
parser.add_argument('--source',type=Path,required=True)
args=parser.parse_args()
root=args.root.resolve();old=args.old.resolve();source=args.source.resolve()
assert old.is_relative_to(isolation.WORKSPACE/'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12')
isolation.prepare(root,source)
target=root/'app/données/gestion.db';target.parent.mkdir(parents=True,exist_ok=True)
assert (old.parent.parent.parent/'source_origin.json').is_file(), 'Fixture origin required'
shutil.copyfile(old,target)
shutil.copyfile(old,root/'pre_migration.db')
(root/'fixture_origin.json').write_text(json.dumps(dict(source=str(old),sha256=isolation.digest(old),backup_sha256=isolation.digest(root/'pre_migration.db')),indent=2))
events=isolation.install_guards(root)
def state():
    with closing(sqlite3.connect(target)) as cx:
        return {t:cx.execute('SELECT * FROM '+t+' ORDER BY rowid').fetchall() for t in ('flux_paiements_details','flux_financiers','locataires','historique_revisions')}
initial=state();saved_hash=isolation.digest(root/'pre_migration.db')
real_connect=sqlite3.connect;fault_hits=[]
def guarded_connect(*args,**kwargs):
    cx=real_connect(*args,**kwargs)
    def authorize(action,a1,a2,dbname,trigger):
        if action==sqlite3.SQLITE_CREATE_TABLE and a1=='soumissions_revision':
            fault_hits.append(a1);return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    cx.set_authorizer(authorize)
    return cx
sqlite3.connect=guarded_connect
error=None
try:
    import app,database as db
    app.init_db()
except Exception:error=traceback.format_exc()
finally:sqlite3.connect=real_connect
after_failure=state()
results=[dict(id='QF-MIGRATION-INTERRUPTION',expected='migration denied, monetary state unchanged',error=error,hits=fault_hits,status='PASS' if fault_hits and error and after_failure==initial else 'FAIL')]
app.init_db();db.set_parametre('backup_destination',str(root/'backups'))
after_retry=state()
with closing(sqlite3.connect(target)) as cx:
    tables=[x[0] for x in cx.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'soumissions_%' ORDER BY name")]
results.append(dict(id='QF-MIGRATION-RETRY',expected='both identity tables; original money unchanged',tables=tables,status='PASS' if tables==['soumissions_paiement','soumissions_revision'] and after_retry==initial else 'FAIL'))
app.init_db();after_second=state()
with closing(sqlite3.connect(target)) as cx:
    migrations=cx.execute("SELECT id,count(*) FROM schema_migrations WHERE id LIKE 'exp20260912_soumissions_%' GROUP BY id").fetchall()
results.append(dict(id='QF-MIGRATION-SECOND',expected='one marker each; money unchanged; backup unchanged',migrations=migrations,status='PASS' if after_second==initial and len(migrations)==2 and all(x[1]==1 for x in migrations) and isolation.digest(root/'pre_migration.db')==saved_hash else 'FAIL'))
isolation.attest(root);(root/'migration_results.json').write_text(json.dumps(results,indent=2),encoding='utf8');(root/'guard_events.json').write_text(json.dumps(events),encoding='utf8')
print(json.dumps(results));sys.exit(0 if all(x['status']=='PASS' for x in results) else 1)
