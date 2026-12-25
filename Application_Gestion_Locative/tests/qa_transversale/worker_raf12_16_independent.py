"""Documentation retirée de la version publique."""
import os,sys,json,re,hashlib,sqlite3,traceback
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,os.environ['QA_HARNESS'])
import isolation_transverse as isolation
root=Path(os.environ['QA_RUN']);source=Path(os.environ['QA_SOURCE'])
phase=os.environ.get('QA_PHASE','initial')
contract=json.loads(Path(os.environ['QA_FREEZE']).read_text(encoding='utf-8-sig'))
assert contract['status']=='FINAL_FROZEN' and contract['owner']=='/root'
if phase=='initial': isolation.prepare(root,source)
manifest=json.loads((root/'source_manifest.json').read_text())
authority={Path(x['path']).as_posix():x['sha256'] for x in contract['files']}
for x in manifest:
    assert authority[Path(x['path']).as_posix()]==x['source_sha256']==isolation.digest(root/'app'/x['path'])
events=isolation.install_guards(root)
os.environ['GESTION_LOCATIVE_HORS_IA']='1'
import app,database as db
app.init_db();db.set_parametre('backup_destination',str(root/'backups'))
client=app.app.test_client();results=[]
def rows(sql,args=()):
    with sqlite3.connect(db.DB_PATH) as c:
        c.row_factory=sqlite3.Row
        return [dict(x) for x in c.execute(sql,args)]
def check(name,ok,actual=None):
    results.append(dict(id=name,status='PASS' if ok else 'FAIL',actual=actual))
    (root/(phase+'_results.json')).write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    if not ok: raise AssertionError(name)
def post(url,data):
    page=client.get('/societes/ajouter').get_data(as_text=True)
    token=re.search(r'name="csrf_token"[^>]*value="([^"]+)"',page).group(1)
    response=client.post(url,data={**data,'csrf_token':token})
    (root/('response_'+str(len(results))+'.html')).write_bytes(response.data)
    return response
def expense(): return rows("SELECT * FROM depenses WHERE reference='QA-INDEPENDANT-D1'")[0]
def invariant(d): return {k:d[k] for k in ('montant','date_depense','categorie','rapproche','id_ligne_bancaire','reference')}
def snapshot():
    return {t:rows('SELECT * FROM '+t+' ORDER BY 1') for t in ('depenses','documents','document_biens','amortissements','journal_audit')}
try:
    check('CONFIG-CSRF',not app.app.testing and app.app.config.get('WTF_CSRF_ENABLED',True))
    if phase=='reopen':
        state=json.loads((root/'independent_state.json').read_text())
        d=expense();r=client.get('/depenses/'+d['id_depense']+'/piece')
        check('RAF16-NEW-PROCESS-SHA',r.status_code==200 and hashlib.sha256(r.data).hexdigest()==state['sha'])
        check('RAF16-NEW-PROCESS-BUSINESS',invariant(d)==state['business'])
        before=snapshot();client.get('/biens/QAB/amortissement');client.get('/biens/QAB/amortissement')
        check('RAF12-NEW-PROCESS-GET-NEUTRAL',snapshot()==before)
    else:
        for society in ('QAS','QAT'):
            db.execute('INSERT INTO societes(id_societe,nom_societe,regime_fiscal) VALUES(?,?,?)',(society,'FICTIF '+society,'LMNP'))
        for b,s in (('QAB','QAS'),('QAC','QAS'),('QAX','QAT'),('QANO','QAS')):
            db.execute('INSERT INTO biens(id_bien,id_societe,adresse_complete,regime_location,valeur_achat,valeur_bati,date_acquisition,surface_m2) VALUES(?,?,?,?,?,?,?,?)',(b,s,'1 rue FICTIVE','Meublé',10000000 if b!='QANO' else 0,8000000 if b!='QANO' else 0,'2026-01-01',50))
        before=snapshot()
        for _ in range(3):check('RAF12-GET-HTTP',client.get('/biens/QAB/amortissement').status_code==200)
        check('RAF12-GET-NO-MUTATION',snapshot()==before)
        post('/biens/QANO/amortissement/init',{})
        check('RAF12-PREREQUIS-REFUS',not rows("SELECT * FROM amortissements WHERE id_bien='QANO'"))
        post('/biens/QAB/amortissement/init',{})
        plans=rows("SELECT * FROM amortissements WHERE id_bien='QAB'")
        check('RAF12-EXPLICIT-CREATED',bool(plans),plans)
        journal=rows("SELECT * FROM journal_audit WHERE entite_id='QAB'")
        check('RAF12-EXPLICIT-TRACE',bool(journal),journal)
        post('/biens/QAB/amortissement/init',{})
        check('RAF12-REPLAY-PRESERVES-PLANS',rows("SELECT * FROM amortissements WHERE id_bien='QAB'")==plans)
        check('RAF12-WITNESS',not rows("SELECT * FROM amortissements WHERE id_bien IN ('QAX','QAC')"))
        before=snapshot()
        db.execute("CREATE TRIGGER qa_fail_amort_trace BEFORE INSERT ON journal_audit WHEN NEW.type_action='initialisation_amortissements' BEGIN SELECT RAISE(ABORT,'QA FICTIVE panne trace'); END")
        post('/biens/QAC/amortissement/init',{})
        check('RAF12-FAILURE-ATOMIC',snapshot()==before)
        db.execute('DROP TRIGGER qa_fail_amort_trace')
        post('/biens/QAC/amortissement/init',{})
        check('RAF12-FAILURE-RETRY',bool(rows("SELECT * FROM amortissements WHERE id_bien='QAC'")))
        db.execute("UPDATE amortissements SET libelle='PERSONNALISE FICTIF',valeur_origine=123456 WHERE id_amort=?",(plans[0]['id_amort'],))
        existing=rows("SELECT * FROM amortissements WHERE id_bien='QAB'")
        page=client.get('/biens/QAB/amortissement').get_data(as_text=True)
        check('RAF12-PERSONAL-GET-PRESERVED',rows("SELECT * FROM amortissements WHERE id_bien='QAB'")==existing)
        check('RAF12-COMPLEMENT-ANNOUNCED','Initialiser ou compléter le plan' in page and 'à créer' in page)
        post('/biens/QAB/amortissement/init',{})
        after=rows("SELECT * FROM amortissements WHERE id_bien='QAB'")
        check('RAF12-PERSONAL-ROW-PRESERVED',all(x in after for x in existing) and len(after)==len(existing)+1)
        post('/biens/QAB/amortissement/init',{})
        check('RAF12-COMPLEMENT-REPLAY',rows("SELECT * FROM amortissements WHERE id_bien='QAB'")==after)
        from helpers import UPLOAD_DIR
        for doc,entity,blob in (('QAP1','QAB',b'%PDF-QA-ORIGINAL-A'),('QAP2','QAB',b'%PDF-QA-ORIGINAL-B'),('QAPX','QAX',b'%PDF-QA-OTHER')):
            path=Path(UPLOAD_DIR)/(doc+'.pdf');path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(blob)
            db.execute('INSERT INTO documents(id_document,type_entite,id_entite,nom_fichier,nom_affiche,chemin_fichier) VALUES(?,?,?,?,?,?)',(doc,'bien',entity,'homonyme.pdf','homonyme.pdf',path.name))
            db.execute('INSERT INTO document_biens(id_document,id_bien) VALUES(?,?)',(doc,entity))
        post('/depenses/ajouter',dict(id_societe='QAS',id_bien='QAB',montant='63.27',date_depense='2026-09-01',categorie='Entretien',libelle='FICTIF',reference='QA-INDEPENDANT-D1',notes='NOTE MANUELLE'))
        d=expense();url='/depenses/'+d['id_depense']+'/modifier';business=invariant(d)
        check('RAF16-CREATE-WITHOUT',not d.get('id_document_principal') and d['montant']==6327)
        post(url,dict(id_document_principal='QAP1'))
        check('RAF16-ADD',expense()['id_document_principal']=='QAP1' and invariant(expense())==business)
        post('/depenses/ajouter',dict(id_societe='QAS',id_bien='QAB',montant='91.23',date_depense='2026-09-02',categorie='Entretien',libelle='PARTAGE FICTIF',reference='QA-INDEPENDANT-D2',id_document_principal='QAP1'))
        shared=rows("SELECT * FROM depenses WHERE reference='QA-INDEPENDANT-D2'")
        check('RAF16-SHARED-CREATE',len(shared)==1 and shared[0]['id_document_principal']=='QAP1')
        post(url,dict(notes='NOTE MODIFIEE'))
        check('RAF16-OMISSION-PRESERVED',expense()['id_document_principal']=='QAP1' and expense()['notes']=='NOTE MODIFIEE')
        for bad in ('QAPX','INEXISTANT'):
            before=snapshot();r=post(url,dict(id_document_principal=bad,notes='SAISIE-CONSERVEE'))
            check('RAF16-INVALID-'+bad,snapshot()==before and 'SAISIE-CONSERVEE' in r.get_data(as_text=True))
        before=snapshot();post(url,dict(id_bien='QAC'))
        check('RAF16-CONTEXT-INCOMPATIBLE-ATOMIC',snapshot()==before)
        db.execute("INSERT INTO document_biens(id_document,id_bien) VALUES('QAP1','QAC')")
        post(url,dict(id_bien='QAC'))
        check('RAF16-CONTEXT-COMPATIBLE',expense()['id_bien']=='QAC' and expense()['id_document_principal']=='QAP1')
        post(url,dict(id_bien='QAB',id_document_principal='QAP2'))
        r=client.get('/depenses/'+d['id_depense']+'/piece')
        check('RAF16-CHANGE-EXACT',r.status_code==200 and r.data==b'%PDF-QA-ORIGINAL-B')
        post(url,dict(id_document_principal=''))
        check('RAF16-EXPLICIT-REMOVE',not expense()['id_document_principal'] and (Path(UPLOAD_DIR)/'QAP2.pdf').read_bytes()==b'%PDF-QA-ORIGINAL-B')
        post(url,dict(id_document_principal='QAP1'))
        db.execute("UPDATE documents SET archive=1 WHERE id_document='QAP1'")
        r=client.get('/depenses/'+d['id_depense']+'/piece')
        check('RAF16-ARCHIVE-NO-FALLBACK',r.status_code!=200 and r.data!=b'%PDF-QA-ORIGINAL-B' and expense()['id_document_principal']=='QAP1')
        db.execute("UPDATE documents SET archive=0 WHERE id_document='QAP1'")
        p1=Path(UPLOAD_DIR)/'QAP1.pdf';p1.rename(p1.with_suffix('.missing'))
        r=client.get('/depenses/'+d['id_depense']+'/piece')
        check('RAF16-MISSING-NO-FALLBACK',r.status_code!=200 and expense()['id_document_principal']=='QAP1')
        p1.with_suffix('.missing').rename(p1)
        check('RAF16-BUSINESS-UNCHANGED',invariant(expense())==business)
        check('RAF16-SHARED-OTHER-UNCHANGED',rows("SELECT * FROM depenses WHERE reference='QA-INDEPENDANT-D2'")==shared)
        (root/'independent_state.json').write_text(json.dumps({'sha':hashlib.sha256(p1.read_bytes()).hexdigest(),'business':business}))
    isolation.attest(root)
except Exception:
    results.append(dict(id='WORKER-INTERRUPTED',status='FAIL',error=traceback.format_exc()))
finally:
    (root/(phase+'_results.json')).write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    (root/(phase+'_guard_events.json')).write_text(json.dumps(events,indent=2))
print(json.dumps(results,ensure_ascii=True))
sys.exit(1 if any(x['status']=='FAIL' for x in results) else 0)
