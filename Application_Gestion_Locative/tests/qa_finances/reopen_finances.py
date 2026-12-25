"""Documentation retirée de la version publique."""
import sys,json,sqlite3,hashlib,re
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import isolation_exploitabilite_finances as isolation
root=Path(sys.argv[1]).resolve()
assert root.is_relative_to(isolation.WORKSPACE/'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/qa_finances')
events=isolation.install_guards(root)
import app,database as db
assert Path(db.DB_PATH).resolve().is_relative_to(root)
client=app.app.test_client();client.set_cookie('session',json.loads((root/'session.json').read_text())['value'])
data=json.loads((root/'replay.json').read_text())
r=client.post('/flux/QF-PAY/paiement',data=data)
with closing(sqlite3.connect(db.DB_PATH)) as cx:
    paid=cx.execute("SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction='QF-PAY'").fetchone()[0]
    docs=cx.execute("SELECT id_document FROM documents_flux WHERE id_transaction='QF-DOC'").fetchall()
actual=[]
for d in docs:
    rdoc=client.get('/flux/document/'+str(d[0]));actual.append(hashlib.sha256(rdoc.data).hexdigest());rdoc.close()
expected=json.loads((root/'docs_expected.json').read_text())
result=dict(restart_replay=dict(http=r.status_code,expected=7438,actual=paid,status='PASS' if paid==7438 else 'FAIL'),documents=dict(expected=expected,actual=sorted(actual),status='PASS' if sorted(actual)==expected else 'FAIL'))
isolation.attest(root)
(root/'reopen.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(json.dumps(result));sys.exit(0 if paid==7438 and sorted(actual)==expected else 1)
