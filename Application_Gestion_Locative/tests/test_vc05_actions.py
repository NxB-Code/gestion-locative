"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup
from tests.test_vc02_operations_contextuelles import operations, form_data

def snapshot(path,tables):
    with sqlite3.connect(path) as db:
        return {t:db.execute('SELECT * FROM '+t+' ORDER BY rowid').fetchall() for t in tables}

@pytest.fixture
def socles(operations):
    from services.comptes_exercices import initialiser_socle_2026_entite
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    with sqlite3.connect(path) as db:
        db.execute("UPDATE societes SET regime_fiscal='IR'")
    ids={}
    for n in (1,2):
        initialiser_socle_2026_entite(f'VC-S{n}')
        with sqlite3.connect(path) as db:
            compte=db.execute('SELECT id_compte FROM comptes_bancaires WHERE id_societe=?',(f'VC-S{n}',)).fetchone()[0]
            exercice=db.execute('SELECT id_exercice FROM exercices_comptables WHERE id_societe=?',(f'VC-S{n}',)).fetchone()[0]
            db.execute("INSERT INTO releve_bancaire(id_ligne,id_societe,date_operation,libelle,montant,statut) VALUES (?,?, '2026-08-20',?,10000,'Non rapproché')",(f'VC05-A{n}',f'VC-S{n}',f'Mouvement fictif {n}'))
        ids[n]=(compte,exercice)
    return client,path,ids

def contrat(response,form,cle='carte_refus'):
    dto=response.json[cle]
    assert dto['formulaire']==form['data-carte-formulaire']
    from urllib.parse import urlsplit
    assert urlsplit(form['action']).path==dto['action']
    return dto

def test_initialisation_confirmation_refus_puis_cible_unique(operations):
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    get=client.get('/comptabilite/socle?carte_interne=1&id_societe=VC-S1')
    soup=BeautifulSoup(get.text,'html.parser')
    form=soup.select_one('form[action*="initialiser-2026"]')
    data=form_data(get.text,'form[action*="initialiser-2026"]')
    data['confirmation_metier']=''
    avant=snapshot(path,('comptes_bancaires','exercices_comptables'))
    response=client.post(form['action'],data=data)
    assert response.status_code==422
    contrat(response,form)
    assert snapshot(path,('comptes_bancaires','exercices_comptables'))==avant
    data['confirmation_metier']='1'
    assert client.post(form['action'],data=data).status_code==302
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT id_societe FROM comptes_bancaires').fetchall()==[('VC-S1',)]
        assert db.execute('SELECT id_societe FROM exercices_comptables').fetchall()==[('VC-S1',)]

def test_exercice_refus_date_puis_correction(socles):
    client,path,ids=socles
    get=client.get('/comptabilite/socle?carte_interne=1&id_societe=VC-S1')
    form=BeautifulSoup(get.text,'html.parser').select_one('form[action*="/exercice/"]')
    data=form_data(get.text,'form[action*="/exercice/"]')
    data.update(date_debut='2026-01-01',date_fin='2025-12-31')
    avant=snapshot(path,('exercices_comptables','comptes_bancaires'))
    response=client.post(form['action'],data=data)
    assert response.status_code==422
    assert 'date_debut' in contrat(response,form)['message']
    assert snapshot(path,('exercices_comptables','comptes_bancaires'))==avant
    data['date_fin']='2026-12-31'; data['statut']='clos'
    assert client.post(form['action'],data=data).status_code==302
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT statut FROM exercices_comptables WHERE id_exercice=?',(ids[1][1],)).fetchone()[0]=='clos'
        assert db.execute('SELECT statut FROM exercices_comptables WHERE id_exercice=?',(ids[2][1],)).fetchone()[0]=='a_verifier'

def test_exercice_clos_refuse_sans_cloture_pour_une_entite_a_registre(socles):
    """Documentation retirée de la version publique."""
    client,path,ids=socles
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO cpt_entites (id_societe,partie_double) VALUES ('VC-S1',1)")
    get=client.get('/comptabilite/socle?carte_interne=1&id_societe=VC-S1')
    form=BeautifulSoup(get.text,'html.parser').select_one('form[action*="/exercice/"]')
    data=form_data(get.text,'form[action*="/exercice/"]')
    data.update(date_debut='2026-01-01',date_fin='2026-12-31',statut='clos')
    avant=snapshot(path,('exercices_comptables','cpt_clotures'))
    response=client.post(form['action'],data=data)
    assert response.status_code==422
    assert 'clôture' in contrat(response,form)['message']
    assert snapshot(path,('exercices_comptables','cpt_clotures'))==avant
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT statut FROM exercices_comptables WHERE id_exercice=?',(ids[1][1],)).fetchone()[0]=='a_verifier'
        db.execute("INSERT INTO cpt_clotures (id_exercice,date_cloture,total_debit,total_credit,nb_ecritures) VALUES (?, '2026-12-31',0,0,0)",(ids[1][1],))
    assert client.post(form['action'],data=data).status_code==302
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT statut FROM exercices_comptables WHERE id_exercice=?',(ids[1][1],)).fetchone()[0]=='clos'

def cockpit_form(socles):
    client,path,ids=socles
    url=f'/comptabilite/cockpit/VC-S1?carte_interne=1&annee=2026&id_exercice={ids[1][1]}'
    get=client.get(url)
    assert get.status_code==200
    selector='form[action*="/releve/VC05-A1/rattacher"]'
    form=BeautifulSoup(get.text,'html.parser').select_one(selector)
    assert form is not None
    data=form_data(get.text,selector)
    data.update(id_compte=ids[1][0],id_exercice_rattachement=ids[1][1])
    return client,path,ids,form,data

def test_rattachement_compte_autre_entite_refuse_puis_succes(socles):
    client,path,ids,form,data=cockpit_form(socles)
    data['id_compte']=ids[2][0]
    avant=snapshot(path,('releve_bancaire','flux_financiers'))
    response=client.post(form['action'],data=data)
    assert response.status_code==422
    contrat(response,form)
    assert snapshot(path,('releve_bancaire','flux_financiers'))==avant
    data['id_compte']=ids[1][0]
    accepted=client.post(form['action'],data=data)
    assert accepted.status_code==302 and 'annee=2026' in accepted.location
    assert ids[1][1] in accepted.location
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT id_compte,id_exercice,montant FROM releve_bancaire WHERE id_ligne='VC05-A1'").fetchone()==(*ids[1],10000)
        assert db.execute("SELECT COALESCE(id_compte,''),COALESCE(id_exercice,'') FROM releve_bancaire WHERE id_ligne='VC05-A2'").fetchone()==('','')

def test_rattachement_ecrit_puis_regle_en_panne_est_incertain(socles,monkeypatch):
    import routes.comptabilite as route
    client,path,ids,form,data=cockpit_form(socles)
    data.update(memoriser_regle='1',mot_cle_regle='Mouvement fictif')
    def panne(*args,**kwargs):
        raise ValueError('Panne fictive après le rattachement commité')
    monkeypatch.setattr(route,'creer_regle_depuis_releve_rattache',panne)
    response=client.post(form['action'],data=data)
    assert response.status_code==500
    dto=contrat(response,form,'carte_verification')
    assert 'id_ligne=VC05-A1' in dto['verification']['url']
    assert client.get(dto['verification']['url']).status_code==200
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT id_compte,id_exercice FROM releve_bancaire WHERE id_ligne='VC05-A1'").fetchone()==ids[1]

def test_fiscal_reintegration_confirmation_montant_puis_correction(socles):
    client,path,ids=socles
    get=client.get('/fiscal/2072/VC-S1?carte_interne=1&annee=2026')
    selector='form[action*="/reintegration"]'
    form=BeautifulSoup(get.text,'html.parser').select_one(selector)
    data=form_data(get.text,selector)
    data.update(annee='2026',montant='123,45',confirmer='')
    response=client.post(form['action'],data=data)
    assert response.status_code==422
    contrat(response,form)
    from db.fiscal import get_reintegration_copro,reintegration_copro_existe
    assert not reintegration_copro_existe('VC-S1',2026)
    data.update(confirmer='1',montant='illisible')
    assert client.post(form['action'],data=data).status_code==422
    assert not reintegration_copro_existe('VC-S1',2026)
    data['montant']='123,45'
    assert client.post(form['action'],data=data).status_code==302
    assert get_reintegration_copro('VC-S1',2026)==12345
    assert not reintegration_copro_existe('VC-S2',2026)

def test_fiscal_reintegration_ecrite_puis_exception_incertaine(socles,monkeypatch):
    import routes.fiscal as route
    from db.fiscal import get_reintegration_copro
    client,path,ids=socles
    get=client.get('/fiscal/2072/VC-S1?carte_interne=1&annee=2026')
    selector='form[action*="/reintegration"]'
    form=BeautifulSoup(get.text,'html.parser').select_one(selector)
    data=form_data(get.text,selector)
    data.update(annee='2026',montant='0',confirmer='1')
    original=route.enregistrer_reintegration_copro
    def panne(*args,**kwargs):
        original(*args,**kwargs)
        raise ValueError('Panne fictive après écriture réintégration')
    monkeypatch.setattr(route,'enregistrer_reintegration_copro',panne)
    response=client.post(form['action'],data=data)
    assert response.status_code==500
    contrat(response,form,'carte_verification')
    assert get_reintegration_copro('VC-S1',2026)==0
