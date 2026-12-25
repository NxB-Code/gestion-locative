"""Documentation retirée de la version publique."""
import argparse, json, re, sys
from pathlib import Path
import exp_sortie_isolation as isolation

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    args=parser.parse_args(); root=args.root.resolve()
    isolation.prepare(root,args.source); events=isolation.install_guards(root)
    import app, database as db
    app.init_db(); db.set_parametre('backup_destination',str(root/'backups'))
    client=app.app.test_client(); results=[]
    def check(name,expected,actual):
        results.append(dict(name=name,expected=expected,actual=actual,status='PASS' if expected==actual else 'FAIL'))
    def form(url):
        html=client.get(url).get_data(as_text=True)
        return dict(re.findall(r'name="(csrf_token|jeton_restitution)"[^>]*value="([^"]+)"',html))
    for suffix in ['X','Y','Z','W']:
        db.execute('INSERT INTO societes(id_societe,nom_societe,forme_juridique,regime_fiscal) VALUES(?,?,?,?)',('S'+suffix,'SCI Fictive '+suffix,'SCI','IR'))
        db.execute('INSERT INTO biens(id_bien,id_societe,adresse_complete,regime_location,statut_bien,surface_m2) VALUES(?,?,?,?,?,?)',('B'+suffix,'S'+suffix,'1 rue Fictive','Vide','Loue',50))
        db.execute('INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,date_entree_bail,date_expiration_bail,loyer_hc_bail,loyer_hc_indexe,charges_bail,depot_garantie,type_charges) VALUES(?,?,?,?,?,?,?,?,?,?,?)',('L'+suffix,'Locataire Fictif '+suffix,'B'+suffix,'Actif','2026-01-01','2028-12-31',80000,80000,10000,80000,'Provision'))
    witness=db.fetchone("SELECT * FROM locataires WHERE id_locataire='LZ'")
    for ident,loc,month,paid in [('FX','LX','2026-08','600'),('FY1','LY','2026-07','0'),('FY2','LY','2026-08','0')]:
        response=client.post('/flux/ajouter',data={**form('/flux/ajouter'),'id_transaction':ident,'id_locataire':loc,'mois_facturation':month,'loyer_hc_appele':'800','charges_appelees':'100','total_encaisse_reel':paid,'date_encaissement':'2026-08-05'})
        check('fixture_'+ident,302,response.status_code)
    flux_before=db.fetchall('SELECT * FROM flux_financiers ORDER BY id_transaction')
    for loc,retained,damage,expected in [('LX','200','75',42500),('LY','800','0',-100000)]:
        url='/locataires/'+loc+'/sortie'
        data={**form(url),'date_sortie':'2026-08-31','remise_cles':'2026-08-31','dg_montant':'800','dg_loyers':retained,'dg_degradations':damage,'dg_nettoyage':'0','dg_autres':'0','statut_dg':'En cours','exception_edl_sortie':'1','exception_edl_note':'Exception fictive motivée','liberer_bien':'1'}
        response=client.post(url,data=data); check('post_'+loc,302,response.status_code)
        stc=db.calculer_solde_tout_compte(loc,'2026-08-31')
        check('net_'+loc,expected,stc['synthese']['solde_final'])
        check('sens_'+loc,'bailleur_doit' if expected>0 else 'locataire_doit',stc['synthese']['sens'])
        page=client.get(url+'/bilan').get_data(as_text=True)
        check('date_html_'+loc,True,'2026-08-31' in page and '2028-12-31' not in page)
        import io
        from pypdf import PdfReader
        pdf=client.get(url+'/bilan/pdf')
        check('pdf_http_'+loc,200,pdf.status_code)
        (root/(loc+'.pdf')).write_bytes(pdf.data)
        text='\n'.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(pdf.data)).pages)
        (root/(loc+'.txt')).write_text(text,encoding='utf8')
        check('pdf_date_'+loc,True,'2026-08-31' in text and '2028-12-31' not in text)
        check('pdf_net_'+loc,True,('425,00' if expected>0 else '1 000,00') in text)
        check('contract_preserved_'+loc,'2028-12-31',db.fetchone('SELECT date_expiration_bail FROM locataires WHERE id_locataire=?',(loc,))['date_expiration_bail'])
        count=lambda:len(db.fetchall('SELECT * FROM restitutions_dg WHERE id_locataire=?',(loc,)))
        client.post(url,data=data); check('replay_'+loc,1,count())

        client=app.app.test_client()
        data.update(form('/societes/ajouter'))
        client.post(url,data=data); check('replay_new_client_'+loc,1,count())
        altered={**data,'motif_sortie':'Motif changé','liberer_bien':'0'}
        client.post(url,data=altered); check('exit_changed_context_refused_'+loc,1,count())
        check('history_'+loc,1,len(db.fetchall('SELECT * FROM historique_occupation WHERE id_locataire=?',(loc,))))
        rejected=client.post(url,data={**data,'dg_degradations':'99'}).get_data(as_text=True)
        field=re.search(r'name="dg_degradations"[^>]*value="([^"]*)"',rejected)
        check('refusal_preserves_money_'+loc,'99',field.group(1) if field else None)
        reopened=client.get(url).get_data(as_text=True)
        check('form_effective_date_'+loc,'2026-08-31',re.search(r'name="date_sortie"[^>]*value="([^"]*)"',reopened).group(1))

    check('flows_conserved',flux_before,db.fetchall('SELECT * FROM flux_financiers ORDER BY id_transaction'))
    check('witness',witness,db.fetchone("SELECT * FROM locataires WHERE id_locataire='LZ'"))
    dgurl='/dg/LZ'; dg={**form(dgurl),'montant_dg':'800','deductions':'0','statut':'En cours','date_remise_cles':'2026-08-31','date_restitution':'2026-09-01'}
    check('dg_post',302,client.post(dgurl,data=dg).status_code)
    client.post(dgurl,data=dg)
    check('dg_replay',1,len(db.fetchall("SELECT * FROM restitutions_dg WHERE id_locataire='LZ'")))
    altered={**dg,'notes':'Contenu altéré avec le même jeton'}
    client.post(dgurl,data=altered)
    check('dg_changed_token_refused',1,len(db.fetchall("SELECT * FROM restitutions_dg WHERE id_locataire='LZ'")))
    dg.update(form(dgurl)); dg['notes']='Correction intentionnelle fictive'; dg['date_restitution']='2026-08-30'
    client.post(dgurl,data=dg)
    check('dg_distinct_revision',2,len(db.fetchall("SELECT * FROM restitutions_dg WHERE id_locataire='LZ'")))
    check('dg_latest_backdated',True,'2026-08-30' in client.get(dgurl+'/apercu').get_data(as_text=True))

    dg.update(form(dgurl)); dg.update(deductions='75',notes='Retenue historique non ventilée')
    client.post(dgurl,data=dg)
    ambiguous=db.calculer_solde_tout_compte('LZ','2026-08-31')
    check('unallocated_diagnostic','a_verifier',ambiguous['synthese']['sens'])
    check('unallocated_no_invented_amount',None,ambiguous['synthese']['solde_final'])
    check('unallocated_persisted_refund',72500,ambiguous['retenues_dg']['montant_restitue'])
    dg.update(form(dgurl)); dg.update(statut='Restitué',date_remise_cles='2020-01-01')
    client.post(dgurl,data=dg)
    check('settled_latest_no_penalty',0,db.calculer_solde_tout_compte('LZ','2026-08-31')['synthese']['penalite_retard_dg'])

    url='/locataires/LW/sortie'
    data={**form(url),'date_sortie':'2026-08-31','remise_cles':'2026-08-31','dg_montant':'800','dg_loyers':'0','dg_degradations':'0','dg_nettoyage':'0','dg_autres':'0','statut_dg':'En cours','exception_edl_sortie':'1','exception_edl_note':'Exception fictive motivée','liberer_bien':'1'}
    db.execute("CREATE TRIGGER panne_sortie BEFORE INSERT ON historique_occupation WHEN NEW.id_locataire='LW' BEGIN SELECT RAISE(ABORT,'panne fictive sortie'); END")
    client.post(url,data=data)
    check('failure_no_refund',0,len(db.fetchall("SELECT * FROM restitutions_dg WHERE id_locataire='LW'")))
    check('failure_tenant_active','Actif',db.fetchone("SELECT statut_locataire FROM locataires WHERE id_locataire='LW'")['statut_locataire'])
    check('failure_property_occupied','Loue',db.fetchone("SELECT statut_bien FROM biens WHERE id_bien='BW'")['statut_bien'])
    db.execute('DROP TRIGGER panne_sortie')
    client.post(url,data=data)
    check('recovery_one_refund',1,len(db.fetchall("SELECT * FROM restitutions_dg WHERE id_locataire='LW'")))
    check('recovery_history',1,len(db.fetchall("SELECT * FROM historique_occupation WHERE id_locataire='LW'")))

    for suffix,dg_cents,debt,expected in [('ZERO',0,0,0),('CENT',1,2,-1),('BIG',800000000,1800000000,-1000000000)]:
        db.execute('INSERT INTO locataires(id_locataire,depot_garantie,solde_ouverture) VALUES(?,?,?)',(suffix,dg_cents,debt))
        result=db.calculer_solde_tout_compte(suffix,'2026-08-31')
        check('arithmetic_'+suffix,expected,result['synthese']['solde_final'])
    imports=isolation.attest(root)
    (root/'results.json').write_text(json.dumps(dict(results=results,testing=app.app.testing,csrf=app.app.config.get('WTF_CSRF_ENABLED',True),guard_events=events,imports=len(imports)),ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps([dict(name=r['name'],status=r['status']) for r in results]))
    return int(any(r['status']=='FAIL' for r in results))
if __name__=='__main__': sys.exit(main())
