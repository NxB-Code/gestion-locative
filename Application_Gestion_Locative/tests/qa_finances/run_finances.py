"""Documentation retirée de la version publique."""
import sys,json,re,sqlite3,argparse,traceback,io,hashlib,uuid,threading
from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import isolation_exploitabilite_finances as isolation
p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--root',type=Path,required=True);a=p.parse_args()
root=a.root.resolve();isolation.prepare(root,a.source);events=isolation.install_guards(root)
results=[]
def record(key,expected,actual,ok):
    results.append(dict(id=key,expected=expected,actual=actual,status='PASS' if ok else 'FAIL'))
    (root/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
try:
    import app,database as db
    app.init_db();db.set_parametre('backup_destination',str(root/'backups'))
    assert not app.app.testing and app.app.config.get('WTF_CSRF_ENABLED',True)
    assert Path(db.DB_PATH).resolve().is_relative_to(root)
    c=app.app.test_client()
    def rows(sql,args=()):
        with closing(sqlite3.connect(db.DB_PATH)) as cx:
            cx.row_factory=sqlite3.Row
            return [dict(x) for x in cx.execute(sql,args)]
    def csrf(client):
        r=client.get('/societes/ajouter')
        return re.search(r'name="csrf_token"[^>]*value="([^"]+)"',r.get_data(as_text=True))[1]
    def post(url,data):return c.post(url,data={**data,'csrf_token':csrf(c)},follow_redirects=False)
    for name in ('A','B','C','D'):
        post('/societes/ajouter',dict(id_societe='QF'+name,nom_societe='SCI Fictive '+name,forme_juridique='SCI',regime_fiscal='IR',mode_suivi_defaut='suivi_complet',date_cloture_exercice='31/12'))
        post('/biens/ajouter',dict(id_bien='QFB'+name,id_societe='QF'+name,adresse_complete='1 rue Fictive 00000 Ville Test',adresse_numero='1',adresse_voie='rue Fictive',code_postal='00000',ville='Ville Test',regime_location='Vide',dpe_classe='C',type_bien='Appartement',statut_bien='Loue',surface_habitable='50',loyer_hc='800',charges='80'))
        post('/locataires/ajouter',dict(id_locataire='QFL'+name,identite_complete='Locataire Fictif '+name,id_bien_affecte='QFB'+name,date_entree_bail='2026-01-01',date_expiration_bail='2028-12-31',loyer_hc_bail='800',charges_bail='80',nb_mois_dg='1',statut_locataire='Actif',periodicite_paiement='Mensuelle',jour_paiement='5'))
    assert len(rows("SELECT * FROM locataires WHERE id_locataire LIKE 'QFL%'"))==4
    for ident,loc in [('QF-PAY','QFLA'),('QF-CONCURRENT','QFLB')]:
        post('/flux/ajouter',dict(id_transaction=ident,id_locataire=loc,mois_facturation='2026-06',loyer_hc_appele='800',charges_appelees='80',total_encaisse_reel='0'))
    def state(ident):return rows('SELECT total_encaisse_reel,solde_comptable FROM flux_financiers WHERE id_transaction=?',(ident,))

    payment=dict(montant='37.19',date_paiement='2026-06-05',mode_paiement='Virement',reference_paiement='QA INTENTION',soumission_paiement=uuid.uuid4().hex,csrf_token=csrf(c))
    c.post('/flux/QF-PAY/paiement',data=payment).close()
    r=c.post('/flux/QF-PAY/paiement',data=payment)
    record('QF02-LOST-REPLAY','one 3719-cent receipt; balance 84281',dict(http=r.status_code,state=state('QF-PAY')),state('QF-PAY')==[dict(total_encaisse_reel=3719,solde_comptable=84281)])
    r=c.post('/flux/QF-PAY/paiement',data={**payment,'soumission_paiement':uuid.uuid4().hex})
    record('QF02-NEW-INTENT','two receipts 7438; balance 80562',dict(http=r.status_code,state=state('QF-PAY')),state('QF-PAY')==[dict(total_encaisse_reel=7438,solde_comptable=80562)])
    previous=state('QF-PAY')
    r=c.post('/flux/QF-PAY/paiement',data={**payment,'montant':'92.71'})
    record('QF02-ALTERED','same intention cannot overwrite receipt or add different amount',dict(http=r.status_code,state=state('QF-PAY')),state('QF-PAY')==previous)
    (root/'replay.json').write_text(json.dumps(payment),encoding='utf8')
    cookie=c.get_cookie('session');(root/'session.json').write_text(json.dumps(dict(value=cookie.value)),encoding='utf8')
    barrier=threading.Barrier(2);intention=uuid.uuid4().hex
    def worker():
        other=app.app.test_client();token=csrf(other);barrier.wait(timeout=10)
        r=other.post('/flux/QF-CONCURRENT/paiement',data={**payment,'csrf_token':token,'soumission_paiement':intention})
        return r.status_code
    with ThreadPoolExecutor(max_workers=2) as pool: statuses=list(pool.map(lambda _:worker(),range(2)))
    detail_count=rows("SELECT count(*) n,sum(montant_paye) amount FROM flux_paiements_details WHERE id_transaction='QF-CONCURRENT'")
    record('QF02-CONCURRENT','one receipt 3719 after controlled simultaneous requests',dict(http=statuses,state=state('QF-CONCURRENT'),details=detail_count),state('QF-CONCURRENT')==[dict(total_encaisse_reel=3719,solde_comptable=84281)] and detail_count==[dict(n=1,amount=3719)])
    for label,extra in [('NEGATIVE',dict(montant='-1',soumission_paiement=uuid.uuid4().hex)),('NO-INTENT',dict(soumission_paiement=''))]:
        previous=state('QF-PAY');r=c.post('/flux/QF-PAY/paiement',data={**payment,**extra})
        record('QF02-'+label,'no monetary change on invalid request',dict(http=r.status_code,state=state('QF-PAY')),state('QF-PAY')==previous)
    witness=rows("SELECT * FROM locataires WHERE id_locataire='QFLB'")
    for cls,variation,old in [('F','0','80000'),('G','-2','99999')]:
        db.execute('UPDATE biens SET dpe_classe=? WHERE id_bien=?',(cls,'QFBA'))
        r=post('/revision/QFLA/appliquer',dict(nouveau_loyer='81714',ancien_loyer=old,variation_pct=variation,irl_ref='140',irl_nouveau='143',trimestre_ref='2025-T2',trimestre_new='2026-T2',indice='IRL'))
        rent=rows("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='QFLA'");hist=rows("SELECT * FROM historique_revisions WHERE id_locataire='QFLA'")
        record('QF03-DPE-'+cls,'frozen rent 80000 and no history',dict(http=r.status_code,rent=rent,history=hist),rent==[dict(loyer_hc_indexe=80000)] and not hist)
    base=dict(nouveau_loyer='81714',ancien_loyer='80000',variation_pct='2.142857',irl_ref='140',irl_nouveau='143',trimestre_ref='2025-T2',trimestre_new='2026-T2',indice='IRL')
    db.execute("CREATE TRIGGER qf_panne_revision BEFORE UPDATE ON locataires WHEN OLD.id_locataire='QFLC' BEGIN SELECT RAISE(ABORT,'QA_RESERVED_REVISION_FAILURE'); END")
    r=post('/revision/QFLC/appliquer',base)
    rent=rows("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='QFLC'");hist=rows("SELECT * FROM historique_revisions WHERE id_locataire='QFLC'")
    record('QF04-FAULT','rent 80000; no history of unapplied revision',dict(http=r.status_code,rent=rent,history=hist),rent==[dict(loyer_hc_indexe=80000)] and not hist)
    db.execute('DROP TRIGGER qf_panne_revision')
    post('/revision/QFLC/appliquer',base);post('/revision/QFLC/appliquer',base)
    rent=rows("SELECT loyer_hc_indexe,charges_bail FROM locataires WHERE id_locataire='QFLC'");hist=rows("SELECT ancien_loyer,nouveau_loyer FROM historique_revisions WHERE id_locataire='QFLC'")
    record('QF04-RETRY','rent81714 charges8000 one history80000->81714',dict(rent=rent,history=hist),rent==[dict(loyer_hc_indexe=81714,charges_bail=8000)] and hist==[dict(ancien_loyer=80000,nouveau_loyer=81714)])
    from reportlab.pdfgen import canvas
    from werkzeug.datastructures import MultiDict
    payloads=[]
    for label in ['PREMIERE PIECE FICTIVE','DEUXIEME PIECE FICTIVE']:
        buf=io.BytesIO();doc=canvas.Canvas(buf);doc.drawString(70,700,label);doc.save();payloads.append(buf.getvalue())
    form=MultiDict(dict(csrf_token=csrf(c),id_transaction='QF-DOC',id_locataire='QFLD',mois_facturation='2026-05',loyer_hc_appele='800',charges_appelees='80',total_encaisse_reel='0'))
    for blob in payloads:form.add('justificatifs',(io.BytesIO(blob),'qa_homonyme.pdf'))
    r=c.post('/flux/ajouter',data=form,content_type='multipart/form-data')
    expected=sorted(hashlib.sha256(blob).hexdigest() for blob in payloads)
    documents=rows("SELECT * FROM documents_flux WHERE id_transaction='QF-DOC'")
    hashes=[]
    for d in documents:
        response=c.get('/flux/document/'+str(d['id_document']));hashes.append(hashlib.sha256(response.data).hexdigest());response.close()
    record('QF01-HOMONYMES','distinct original SHA retrievable by download',dict(http=r.status_code,expected=expected,actual=hashes,docs=documents),sorted(hashes)==expected and len({x['chemin_fichier'] for x in documents})==2)
    (root/'docs_expected.json').write_text(json.dumps(expected),encoding='utf8')

    import helpers
    from datetime import datetime
    from werkzeug.datastructures import FileStorage
    class FixedClock(datetime):
        @classmethod
        def now(cls,tz=None):return cls(2026,9,12,12,0,0)
    real_clock=helpers.datetime;helpers.datetime=FixedClock
    helper_files=[];helper_originals=payloads+[payloads[0]+b'\n% THIRD BENIGN FICTITIOUS DOCUMENT\n']
    try:
        for blob in helper_originals:
            name,path=helpers.save_uploaded_file(FileStorage(stream=io.BytesIO(blob),filename='same.pdf'),'bien','QFBD')
            helper_files.append(path)
    finally:helpers.datetime=real_clock
    helper_expected=[hashlib.sha256(x).hexdigest() for x in helper_originals]
    helper_actual=[hashlib.sha256((Path(helpers.UPLOAD_DIR)/x).read_bytes()).hexdigest() for x in helper_files]
    record('QF01-HELPER','three benign same-name PDF writes same second retain every original',dict(expected=helper_expected,actual=helper_actual,paths=helper_files),helper_expected==helper_actual and len(set(helper_files))==3)
    record('QF-WITNESS','other tenant unchanged',rows("SELECT * FROM locataires WHERE id_locataire='QFLB'"),witness==rows("SELECT * FROM locataires WHERE id_locataire='QFLB'"))
    isolation.attest(root)
except BaseException:record('HARNESS','complete runnable fixture',traceback.format_exc(),False)
finally:(root/'guard_events.json').write_text(json.dumps(events,indent=2),encoding='utf8')
print(json.dumps(results,ensure_ascii=True,indent=2));sys.exit(0 if results and all(x['status']=='PASS' for x in results) else 1)
