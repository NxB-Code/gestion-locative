"""Documentation retirée de la version publique."""
import sys,json,re,sqlite3
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import isolation_exploitabilite_finances as isolation
root=Path(sys.argv[1]).resolve()
assert root.is_relative_to(isolation.WORKSPACE/'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/qa_finances')
events=isolation.install_guards(root)
import app,database as db
assert Path(db.DB_PATH).resolve().is_relative_to(root)
c=app.app.test_client()
token=re.search(r'name="csrf_token"[^>]*value="([^"]+)"',c.get('/societes/ajouter').get_data(as_text=True))[1]
data=dict(csrf_token=token,soumission_revision='c'*32,id_locataire='QFLD',nouveau_loyer='809.37',date_revision='2026-08-01')
def state():
    with closing(sqlite3.connect(db.DB_PATH)) as cx:
        return dict(rent=cx.execute("SELECT loyer_hc_indexe,charges_bail FROM locataires WHERE id_locataire='QFLD'").fetchall(),history=cx.execute("SELECT ancien_loyer,nouveau_loyer,indice FROM historique_revisions WHERE id_locataire='QFLD'").fetchall())
initial=state()
db.execute("CREATE TRIGGER qf_manual_fault BEFORE UPDATE ON locataires WHEN OLD.id_locataire='QFLD' BEGIN SELECT RAISE(ABORT,'QA_MANUAL_FAILURE'); END")
r=c.post('/revision/manuelle',data=data);after=state()
results=[dict(id='QF04-MANUAL-FAULT',expected=initial,actual=after,status='PASS' if after==initial else 'FAIL',http=r.status_code)]
db.execute('DROP TRIGGER qf_manual_fault')
r=c.post('/revision/manuelle',data=data);after=state()
results.append(dict(id='QF04-MANUAL-RETRY',expected=dict(rent=[(80937,8000)],history=[(80000,80937,'MANUEL')]),actual=after,status='PASS' if after['rent']==[(80937,8000)] and len(after['history'])==1 and after['history'][0][:2]==(80000,80937) else 'FAIL',http=r.status_code))
before_replay=state();r=c.post('/revision/manuelle',data=data);after=state()
results.append(dict(id='QF04-MANUAL-REPLAY',expected=before_replay,actual=after,status='PASS' if after==before_replay else 'FAIL',http=r.status_code))
r=c.post('/revision/manuelle',data={**data,'soumission_revision':'d'*32,'nouveau_loyer':'807.19'});after=state()
results.append(dict(id='QF04-MANUAL-CORRECTION',expected='new intent correction 80719 with 2 history rows',actual=after,status='PASS' if after['rent']==[(80719,8000)] and len(after['history'])==2 else 'FAIL',http=r.status_code))
isolation.attest(root)
(root/'manual_revision.json').write_text(json.dumps(results,indent=2),encoding='utf8');print(json.dumps(results));sys.exit(0 if all(x['status']=='PASS' for x in results) else 1)
