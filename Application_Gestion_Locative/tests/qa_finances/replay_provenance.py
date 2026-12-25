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
c=app.app.test_client();token=re.search(r'name="csrf_token"[^>]*value="([^"]+)"',c.get('/societes/ajouter').get_data(as_text=True))[1]
def state():
    with closing(sqlite3.connect(db.DB_PATH)) as cx:
        cx.row_factory=sqlite3.Row
        return dict(provenance=[dict(x) for x in cx.execute("SELECT * FROM provenance_champs WHERE entite_id='QFLD' ORDER BY id_provenance")],rent=[dict(x) for x in cx.execute("SELECT loyer_hc_indexe,variation_pct FROM locataires WHERE id_locataire='QFLD'")],history=[dict(x) for x in cx.execute("SELECT * FROM historique_revisions WHERE id_locataire='QFLD'")])
before=state();r=c.post('/revision/manuelle',data=dict(csrf_token=token,soumission_revision='c'*32,id_locataire='QFLD',nouveau_loyer='809.37',date_revision='2026-08-01'));after=state()
result=dict(id='QF04-PROVENANCE-REPLAY',expected=before,actual=after,http=r.status_code,status='PASS' if before==after else 'FAIL')
isolation.attest(root);(root/'replay_provenance.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result));sys.exit(0 if before==after else 1)
