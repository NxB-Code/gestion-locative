"""Documentation retirée de la version publique."""
import json
import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.test_vc02_operations_contextuelles import operations, form_data
from tests.test_vc02_correction_operations import trace_sql

def test_rapprochement_credit_cree_paiement_et_liens_une_fois(operations, trace_sql):
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    with sqlite3.connect(path) as db:
        for n in (1,2):
            db.execute("INSERT INTO releve_bancaire(id_ligne,id_societe,date_operation,libelle,montant,statut) VALUES (?,?, '2026-08-20',?,10000,'Non rapproché')",(f'VC05-R{n}',f'VC-S{n}',f'Crédit fictif VC05 {n}'))
    page=client.get('/rapprochement?carte_interne=1&id_societe=VC-S1')
    assert page.status_code==200
    data=form_data(page.text,'#formMatcher')
    data.update(id_transaction='VC-F1',carte_interne='1')
    assert data['csrf_token']
    response=client.post('/rapprochement/VC05-R1/matcher?carte_interne=1',data=data)
    with sqlite3.connect(path) as db:
        etat={'flux':db.execute('SELECT id_transaction,total_encaisse_reel,rapproche FROM flux_financiers ORDER BY id_transaction').fetchall(),
              'lignes':db.execute('SELECT id_ligne,id_transaction,id_transaction_matched,statut FROM releve_bancaire ORDER BY id_ligne').fetchall(),
              'paiements':db.execute('SELECT id_transaction,montant_paye,reference_paiement FROM flux_paiements_details').fetchall()}
    dossier=os.environ.get('VC05_PREUVES')
    if dossier:
        p=Path(dossier);p.mkdir(parents=True,exist_ok=True)
        (p/'rapprochement_credit.json').write_text(json.dumps({'status':response.status_code,'location':response.location,'etat':etat,'sql':trace_sql},ensure_ascii=False,indent=2),encoding='utf-8')
    assert etat['lignes'][0][1:]==('VC-F1','VC-F1','Rapproché')
    assert etat['flux']==[('VC-F1',20000,1),('VC-F2',10000,0)]
    assert etat['paiements']==[('VC-F1',10000,'Rapprochement manuel #VC05-R1')]
    repeated=client.post('/rapprochement/VC05-R1/matcher?carte_interne=1',data=data)
    assert repeated.status_code==422
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM flux_paiements_details').fetchone()[0]==1

def semis(operations,montant=10000,date_operation='2026-08-20'):
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO releve_bancaire(id_ligne,id_societe,date_operation,libelle,montant,statut) VALUES ('VC05-R1','VC-S1',?,'Dossier fictif 1',?,'Non rapproché')",(date_operation,montant))
    data=form_data(client.get('/rapprochement?carte_interne=1&id_societe=VC-S1').text,'#formMatcher')
    data.update(id_transaction='VC-F1',carte_interne='1')
    return client,path,data

def photo(path):
    with sqlite3.connect(path) as db:
        return {table:db.execute('SELECT * FROM '+table+' ORDER BY rowid').fetchall()
                for table in ('flux_financiers','flux_paiements_details','releve_bancaire','locataires')}

def test_rollback_paiement_avant_liens_sans_delta(operations,monkeypatch,trace_sql):
    import db.loyers as loyers
    client,path,data=semis(operations)
    avant=photo(path)
    original=loyers.ajouter_paiement_detail
    def panne(*args,**kwargs):
        original(*args,**kwargs)
        raise sqlite3.OperationalError('Panne fictive après détail et total, avant liens')
    monkeypatch.setattr(loyers,'ajouter_paiement_detail',panne)
    response=client.post('/rapprochement/VC05-R1/matcher?carte_interne=1',data=data)
    assert response.status_code==422 and 'abandonnée' in response.json['carte_refus']['message']
    assert photo(path)==avant
    assert 'BEGIN IMMEDIATE' in trace_sql and 'ROLLBACK' in trace_sql

@pytest.mark.parametrize('erreur',[sqlite3.OperationalError,ValueError])
def test_panne_du_recalage_dans_la_transaction_n_ecrit_rien_et_la_repetition_aboutit(operations,monkeypatch,erreur):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    client,path,data=semis(operations)
    avant=photo(path)
    original=loyers.recaler_chaine_locataire
    def panne(*args,**kwargs):
        raise erreur('Panne fictive du recalage de la chaîne dans la transaction')
    monkeypatch.setattr(loyers,'recaler_chaine_locataire',panne)
    response=client.post('/rapprochement/VC05-R1/matcher?carte_interne=1',data=data)
    assert response.status_code==422 and 'carte_refus' in response.json
    assert photo(path)==avant
    monkeypatch.setattr(loyers,'recaler_chaine_locataire',original)
    repetition=client.post('/rapprochement/VC05-R1/matcher?carte_interne=1',data=data)
    assert repetition.status_code!=422
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT total_encaisse_reel,rapproche FROM flux_financiers WHERE id_transaction='VC-F1'").fetchone()==(20000,1)
        assert db.execute('SELECT COUNT(*) FROM flux_paiements_details').fetchone()[0]==1
    assert client.post('/rapprochement/VC05-R1/matcher?carte_interne=1',data=data).status_code==422

def test_erreur_fermeture_apres_commit_reste_incertaine(operations,monkeypatch):
    import db.loyers as loyers
    from contextlib import contextmanager
    client,path,data=semis(operations)
    original=loyers.get_db_context
    @contextmanager
    def contexte(*args,**kwargs):
        with original(*args,**kwargs) as conn:
            yield conn
        raise sqlite3.OperationalError('Retour de fermeture fictif perdu après commit')
    monkeypatch.setattr(loyers,'get_db_context',contexte)
    response=client.post('/rapprochement/VC05-R1/matcher?carte_interne=1',data=data)
    assert response.status_code==500 and 'carte_verification' in response.json
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM flux_paiements_details').fetchone()[0]==1

@pytest.mark.parametrize('cas',['societe','mois','trop_percu','date_future'])
def test_gardes_historiques_avant_effet(operations,cas):
    montant=50000 if cas=='trop_percu' else 10000

    futur=date.today()+timedelta(days=45)
    date_operation=futur.isoformat() if cas=='date_future' else '2026-08-20'
    client,path,data=semis(operations,montant,date_operation)
    if cas=='societe':data['id_transaction']='VC-F2'
    with sqlite3.connect(path) as db:
        if cas=='mois':db.execute("UPDATE flux_financiers SET mois_facturation='2026-07' WHERE id_transaction='VC-F1'")
        if cas=='date_future':db.execute("UPDATE flux_financiers SET mois_facturation=? WHERE id_transaction='VC-F1'",(futur.strftime('%Y-%m'),))
    avant=photo(path)
    response=client.post('/rapprochement/VC05-R1/matcher?carte_interne=1',data=data)
    if cas=='mois':

        assert response.status_code==302
        with sqlite3.connect(path) as db:
            assert db.execute('SELECT date_paiement,montant_paye FROM flux_paiements_details').fetchall()==[('2026-08-20',10000)]
        return
    assert response.status_code==422 and 'carte_refus' in response.json
    assert photo(path)==avant

@pytest.mark.parametrize('montant',[0,-10000])
def test_montant_nonpositif_conserve_absence_de_paiement(operations,montant):
    client,path,data=semis(operations,montant)
    assert client.post('/rapprochement/VC05-R1/matcher?carte_interne=1',data=data).status_code==302
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM flux_paiements_details').fetchone()[0]==0
        assert db.execute("SELECT total_encaisse_reel,rapproche FROM flux_financiers WHERE id_transaction='VC-F1'").fetchone()==(10000,1)

def test_deux_tentatives_concurrentes_creent_un_seul_paiement(operations):
    from db.loyers import rapprocher_ligne_bancaire_manuellement,RefusRapprochementManuel
    client,path,data=semis(operations)
    def tentative():
        try:
            rapprocher_ligne_bancaire_manuellement('VC05-R1','VC-F1')
            return 'ok'
        except RefusRapprochementManuel:
            return 'refus'
    with ThreadPoolExecutor(max_workers=2) as pool:
        resultats=list(pool.map(lambda _:tentative(),range(2)))
    assert sorted(resultats)==['ok','refus']
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM flux_paiements_details').fetchone()[0]==1
        assert db.execute("SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction='VC-F1'").fetchone()[0]==20000

def test_paiement_habituel_sans_connexion_reste_identique(operations):
    from db.loyers import ajouter_paiement_detail
    client,path=operations
    resultat=ajouter_paiement_detail('VC-F1','2026-08-20',1234,reference='VC05-HABITUEL')
    assert str(resultat)=='Partiel'
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT total_encaisse_reel,rapproche FROM flux_financiers WHERE id_transaction='VC-F1'").fetchone()==(11234,0)
        assert db.execute("SELECT total_encaisse_reel,rapproche FROM flux_financiers WHERE id_transaction='VC-F2'").fetchone()==(10000,0)
