"""Documentation retirée de la version publique."""
import sqlite3
from io import BytesIO

import pytest
from bs4 import BeautifulSoup
from tests.test_vc02_operations_contextuelles import operations,form_data
from tests.test_vc05_actions import contrat

@pytest.fixture
def generique(operations):
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    with sqlite3.connect(path) as db:

        db.execute('''CREATE TABLE IF NOT EXISTS rapprochements (
            id_rapprochement INTEGER PRIMARY KEY AUTOINCREMENT,
            id_origine TEXT NOT NULL,type_flux TEXT NOT NULL,id_flux TEXT NOT NULL,
            montant_centimes INTEGER NOT NULL DEFAULT 0,
            statut TEXT NOT NULL DEFAULT 'rapprochement_propose',methode TEXT NOT NULL DEFAULT 'manuel',
            score_confiance INTEGER DEFAULT 0,notes TEXT DEFAULT '',date_rapprochement TEXT DEFAULT '',
            type_origine TEXT NOT NULL DEFAULT 'regularisation',UNIQUE(id_origine,type_flux,id_flux))''')
        for n in (1,2):
            db.execute("INSERT INTO releve_bancaire(id_ligne,id_societe,date_operation,libelle,montant) VALUES (?,?, '2026-08-20','Fictif générique',10000)",(f'VC05-G{n}',f'VC-S{n}'))
    url='/rapprochement/flux_loyer_attendu/VC-F1?carte_interne=1&retour_liste=%2Fcomptabilite%2Frapprochements%3Fid_societe%3DVC-S1%26annee%3D2026%26page%3D1'
    get=client.get(url)
    assert get.status_code==200
    form=BeautifulSoup(get.text,'html.parser').select_one('#formRapprochementManuel')
    data=form_data(get.text,'#formRapprochementManuel')
    data.update(type_flux='releve_bancaire',id_flux='VC05-G1',montant_centimes='10000')
    return client,path,url,form,data

def test_generique_refus_cible_succes_doublon_et_suppression(generique):
    client,path,url,form,data=generique
    data['id_flux']='VC05-G2'
    refused=client.post(form['action'],data=data)
    assert refused.status_code==422
    contrat(refused,form)
    with sqlite3.connect(path) as db:assert db.execute('SELECT COUNT(*) FROM rapprochements').fetchone()[0]==0
    data['id_flux']='VC05-G1'
    accepted=client.post(form['action'],data=data)
    assert accepted.status_code==302 and 'retour_liste=' in accepted.location
    repeated=client.post(form['action'],data=data)
    assert repeated.status_code==422
    contrat(repeated,form)
    get=client.get(accepted.location)
    selector='form[action*="/supprimer"]'
    remove=BeautifulSoup(get.text,'html.parser').select_one(selector)
    assert remove['data-carte-formulaire'].endswith('-releve_bancaire-VC05-G1')
    removed=client.post(remove['action'],data=form_data(get.text,selector))
    assert removed.status_code==302
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM rapprochements').fetchone()[0]==0
        assert db.execute("SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction='VC-F1'").fetchone()[0]==10000

def test_generique_exception_apres_creation_ne_devient_pas_refus(generique,monkeypatch):
    import db.rapprochement_regularisation as db
    client,path,url,form,data=generique
    original=db.creer_rapprochement_generique
    def panne(*args,**kwargs):
        original(*args,**kwargs)
        raise ValueError('Panne fictive après création de la paire')
    monkeypatch.setattr(db,'creer_rapprochement_generique',panne)
    response=client.post(form['action'],data=data)
    assert response.status_code==500
    dto=contrat(response,form,'carte_verification')
    assert client.get(dto['verification']['url']).status_code==200
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT id_origine,id_flux,montant_centimes FROM rapprochements').fetchall()==[('VC-F1','VC05-G1',10000)]

def test_csv_refus_sans_fichier_puis_import_limite_a_societe(operations):
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    get=client.get('/rapprochement?carte_interne=1&id_societe=VC-S1')
    selector='form[action*="/upload"]'
    form=BeautifulSoup(get.text,'html.parser').select_one(selector)
    data=form_data(get.text,selector)
    refused=client.post(form['action'],data=data)
    assert refused.status_code==422
    contrat(refused,form)
    data['fichier']=(BytesIO('Date;Libellé;Montant\n2026-08-20;Opération indépendante VC05;120,00\n'.encode()),'fixture.csv')
    response=client.post(form['action'],data=data)
    assert response.status_code==302 and '/rapprochement/import/' in response.location
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT id_societe,montant FROM releve_bancaire').fetchall()==[('VC-S1',12000)]
        assert db.execute('SELECT COUNT(*) FROM flux_paiements_details').fetchone()[0]==0

def test_csv_panne_rapport_apres_commit_expose_verification(operations,monkeypatch):
    import routes.rapprochement as route
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    get=client.get('/rapprochement?carte_interne=1&id_societe=VC-S1&q=masque')
    selector='form[action*="/upload"]'
    form=BeautifulSoup(get.text,'html.parser').select_one(selector)
    data=form_data(get.text,selector)
    data['fichier']=(BytesIO('Date;Libellé;Montant\n2026-08-20;Opération indépendante VC05;120,00\n'.encode()),'fixture.csv')
    def panne(*args,**kwargs):raise sqlite3.OperationalError('Panne fictive du rapport après import')
    monkeypatch.setattr(route,'enregistrer_rapport_import',panne)
    response=client.post(form['action'],data=data)
    assert response.status_code==500
    dto=contrat(response,form,'carte_verification')
    assert 'q=' not in dto['verification']['url']
    assert 'Opération indépendante VC05' in client.get(dto['verification']['url']).text
    with sqlite3.connect(path) as db:assert db.execute('SELECT COUNT(*) FROM releve_bancaire').fetchone()[0]==1

def test_acquittements_cles_distinctes_refus_empreinte_puis_correction(app_test,db_test):
    from tests.test_2072_d9_acquittement import _semis_d9,ANNEE_DECLARATION,_acquittement_en_base
    app_test.application.config['WTF_CSRF_ENABLED']=True
    id1=_semis_d9(db_test,'VC05-QP',suffixe='VC05A',nom='Fictif Alpha')
    id2=_semis_d9(db_test,'VC05-QP',suffixe='VC05B',nom='Fictif Beta',quotes=(70000,0,0))
    url=f'/fiscal/2072/VC05-QP?carte_interne=1&annee={ANNEE_DECLARATION}'
    get=app_test.get(url)
    forms=BeautifulSoup(get.text,'html.parser').select('form[action*="/qp-nr-acquittement"]')
    assert len(forms)==2
    assert len({f['data-carte-formulaire'] for f in forms})==2
    form=next(f for f in forms if f.select_one('[name=id_reg]')['value']==id1)
    data=form_data(str(form),'form')
    original=data['empreinte_vue'];data['empreinte_vue']='empreinte perimee'
    refused=app_test.post(form['action'],data=data)
    assert refused.status_code==422
    contrat(refused,form)
    assert _acquittement_en_base(db_test,id1)==('', '') and _acquittement_en_base(db_test,id2)==('', '')
    data['empreinte_vue']=original
    assert app_test.post(form['action'],data=data).status_code==302
    assert _acquittement_en_base(db_test,id1)[0] and not _acquittement_en_base(db_test,id2)[0]
    get=app_test.get(url)
    forms=BeautifulSoup(get.text,'html.parser').select('form[action*="/qp-nr-acquittement"]')
    form=next(f for f in forms if f.select_one('[name=action]')['value']=='revenir')
    assert form['data-carte-formulaire'].endswith('-'+id1+'-revenir')
    assert app_test.post(form['action'],data=form_data(str(form),'form')).status_code==302
    assert _acquittement_en_base(db_test,id1)==('', '')
