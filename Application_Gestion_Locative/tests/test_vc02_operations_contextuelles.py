"""Documentation retirée de la version publique."""
import sqlite3
from contextlib import contextmanager
from urllib.parse import urlencode

import pytest
from bs4 import BeautifulSoup
from flask import template_rendered

@pytest.fixture
def operations(app_test, db_test):
    with sqlite3.connect(db_test) as db:
        for n in (1, 2):
            db.execute("INSERT INTO societes(id_societe,nom_societe,archive) VALUES (?,?,0)", (f"VC-S{n}", f"Société fictive {n}"))
            db.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,archive,surface_m2) VALUES (?,?,?,0,45)", (f"VC-B{n}",f"VC-S{n}",f"Adresse fictive {n}"))
            db.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,date_entree_bail,loyer_hc_bail,charges_bail) VALUES (?,?,?,'Actif','2026-01-01',50000,5000)", (f"VC-L{n}",f"VC-B{n}",f"Dossier fictif {n}"))
            db.execute("INSERT INTO flux_financiers(id_transaction,id_locataire,mois_facturation,loyer_hc_appele,charges_appelees,total_appele,total_encaisse_reel,statut_paiement,solde_comptable) VALUES (?,?, '2026-08',50000,5000,55000,10000,'Partiel',45000)", (f"VC-F{n}",f"VC-L{n}"))
            db.execute("INSERT INTO depenses(id_depense,id_societe,id_bien,date_depense,categorie,libelle,montant) VALUES (?,?,?,'2026-08-05','Travaux',?,?)",(f"VC-D{n}",f"VC-S{n}",f"VC-B{n}",f"Dépense fictive {n}",n*12345))
        db.execute("INSERT INTO depenses(id_depense,id_societe,date_depense,categorie,libelle,montant) VALUES ('VC-DS','VC-S1','2026-08-05','Honoraires','Société sans bien',7000)")
    return app_test, db_test

@contextmanager
def rendu(client):
    captures=[]
    def capture(sender, template, context, **extra):
        captures.append((template.name,context))
    template_rendered.connect(capture,client.application)
    try:
        yield captures
    finally:
        template_rendered.disconnect(capture,client.application)

def form_data(html, selector='form[data-carte-formulaire]'):
    soup=BeautifulSoup(html,'html.parser')
    form=soup.select_one(selector)
    assert form is not None
    data={}
    for el in form.select('input[name],select[name],textarea[name]'):
        if el.has_attr('disabled') or el.get('type') in ('file','submit','button'):continue
        if el.get('type') in ('checkbox','radio') and not el.has_attr('checked'):continue
        if el.name=='select':
            opt=el.select_one('option[selected]') or el.select_one('option')
            data[el['name']]=opt.get('value',opt.text) if opt else ''
        elif el.name=='textarea':data[el['name']]=el.text
        else:data[el['name']]=el.get('value','')
    return data

def test_flux_meme_perimetre_et_filtre_periode(operations):
    client,_=operations
    with rendu(client) as captures:
        response=client.get('/flux?carte_interne=1&locataire=VC-L1&mois_debut=2026-08')
    assert response.status_code==200
    ctx=captures[-1][1]
    assert [f['id_transaction'] for f in ctx['flux']]==['VC-F1']
    assert ctx['synthese']['appele']==55000 and ctx['synthese']['encaisse']==10000
    form=form_data(response.text,'form[method=get]')
    assert form['locataire']=='VC-L1'
    form['mois_debut']='2026-09'
    with rendu(client) as captures: response=client.get('/flux?'+urlencode(form))
    assert response.status_code==200
    assert captures[-1][1]['flux']==[] and captures[-1][1]['synthese']['appele']==0

def test_depenses_total_filtre_et_recherche_vide(operations):
    client,_=operations
    with rendu(client) as captures:response=client.get('/depenses?carte_interne=1&id_societe=VC-S1&id_bien=VC-B1')
    assert response.status_code==200
    ctx=captures[-1][1]
    assert ctx['total_filtre']==12345 and ctx['stats']['total_montant']==19345
    assert [d['id_depense'] for d in ctx['depenses']]==['VC-D1']
    response=client.get('/depenses?carte_interne=1&id_societe=VC-S1&id_bien=VC-B1&q=introuvable')
    soup=BeautifulSoup(response.text,'html.parser')
    search=soup.select_one('input[name=q]').find_parent('form')
    assert search.select_one('[name=id_bien]')['value']=='VC-B1'
    assert search.select_one('[name=id_societe]')['value']=='VC-S1'

def test_quittances_dossier_et_classique_global(operations):
    client,_=operations
    for internal,expected in [(True,['VC-F1']),(False,['VC-F1','VC-F2'])]:
        with rendu(client) as captures:
            response=client.get('/quittances?id_locataire=VC-L1'+('&carte_interne=1' if internal else ''))
        assert response.status_code==200
        assert sorted(q['id_ref'] for q in captures[-1][1]['quittances'])==expected

@pytest.mark.parametrize('url,key',[('/avis','locataires'),('/relances','impayes'),('/regularisation','regs')])
def test_listes_dossier(operations,url,key):
    client,_=operations
    with rendu(client) as captures:response=client.get(url+'?carte_interne=1&locataire=VC-L1')
    assert response.status_code==200
    ctx=captures[-1][1]
    assert all(l['id_locataire']=='VC-L1' for l in ctx[key])
    assert ctx['filtres_dossiers']=={'locataire':'VC-L1'}

def test_paiement_csrf_refus_puis_trop_percu_date_future(operations):
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    url='/flux/VC-F1/paiement?carte_interne=1&origine=carte'
    response=client.get(url)
    assert response.status_code==200
    data=form_data(response.text)
    assert data['csrf_token']
    data.update(montant='-1',date_paiement='2027-01-01',mode_paiement='Virement',reference_paiement='VC-REF')
    refused=client.post(url,data=data)
    assert refused.status_code==422
    assert refused.json['carte_refus'] == {
        'version': 1, 'formulaire': 'flux_paiement-/flux/VC-F1/paiement',
        'action': '/flux/VC-F1/paiement', 'message': 'Le montant doit être positif.'}
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction='VC-F1'").fetchone()[0]==10000
    data['montant']='600.00'
    accepted=client.post(url,data=data)
    assert accepted.status_code==302
    with sqlite3.connect(path) as db:
        rows=dict(db.execute("SELECT id_transaction,total_encaisse_reel FROM flux_financiers WHERE id_transaction LIKE 'VC-%'"))
    assert rows=={'VC-F1':70000,'VC-F2':10000}

@pytest.mark.parametrize('url',['/flux','/depenses','/quittances','/regularisation','/avis','/relances','/revision','/dg','/conges','/contentieux','/rapports','/indices-commerciaux','/indices-irl'])
def test_rendu_familles_vides(app_test,url):
    response=app_test.get(url+'?carte_interne=1')
    assert response.status_code in (200,302)

def test_depense_societe_sans_bien_refus_et_creation(operations):
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    url='/depenses/ajouter?carte_interne=1&origine=carte&id_societe=VC-S1'
    response=client.get(url)
    assert response.status_code==200
    data=form_data(response.text)
    data.update(id_societe='VC-S1',id_bien='',montant='-12.34',date_depense='2026-08-20',categorie='Honoraires (comptable / avocat)',libelle='VC création',recuperable='0',sans_numero='1')
    refused=client.post(url,data=data)
    assert refused.status_code==200 and 'data-carte-etat-saisie="refus"' in refused.text
    data['montant']='12.34'
    accepted=client.post(url,data=data)
    assert accepted.status_code==302
    with sqlite3.connect(path) as db:
        rows=db.execute("SELECT id_societe,id_bien,montant FROM depenses WHERE libelle='VC création'").fetchall()
        assert rows==[('VC-S1','',1234)]
        assert db.execute("SELECT montant FROM depenses WHERE id_depense='VC-D2'").fetchone()[0]==24690

def test_regularisation_formulaire_rendu_confirmation_et_sorti(operations):
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    url='/regularisation/ajouter?carte_interne=1&origine=carte&locataire=VC-L1&annee=2026'
    response=client.get(url)
    assert response.status_code==200
    data=form_data(response.text)
    assert data['id_locataire']=='VC-L1' and data['annee']=='2026'
    assert data['ventilation_geree']=='1'
    data.update(charges_appelees='100.00',charges_reelles='150.00',statut='A régulariser')
    accepted=client.post(url,data=data)
    assert accepted.status_code==302

    with sqlite3.connect(path) as db:
        db.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='VC-L1'")
    reopened=client.get(url)
    assert reopened.status_code==200
    data=form_data(reopened.text)
    assert data['id_locataire']=='VC-L1'
    data['charges_reelles']='175.00'
    confirmation=client.post(url,data=data)
    assert confirmation.status_code==200
    soup=BeautifulSoup(confirmation.text,'html.parser')
    assert soup.select_one('form[data-carte-etat-saisie=confirmation]')
    control=soup.select_one('[name=confirmer_ecrasement]')
    assert control is not None and control.find_parent(attrs={'data-carte-confirmation':True})
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT charges_reelles FROM regularisations_charges WHERE id_reg='REG-2026-VC-L1'").fetchone()[0]==15000
    data['confirmer_ecrasement']='1'
    accepted=client.post(url,data=data)
    assert accepted.status_code==302
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT charges_reelles FROM regularisations_charges WHERE id_reg='REG-2026-VC-L1'").fetchone()[0]==17500
        assert db.execute("SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire='VC-L2'").fetchone()[0]==0

    data['annee']='2027'
    refused=client.post(url,data=data)
    assert refused.status_code==200 and 'data-carte-etat-saisie="refus"' in refused.text
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM regularisations_charges WHERE id_reg='REG-2027-VC-L1'").fetchone()[0]==0

@pytest.mark.parametrize('url',['/flux/VC-F1/modifier','/depenses/VC-D1/modifier','/regularisation/ajouter?locataire=VC-L1&annee=2026','/dg/VC-L1','/revision/manuelle?locataire=VC-L1'])
def test_champs_metier_conserves_classique_interne(operations,url):
    client,_=operations
    normal=client.get(url)
    internal=client.get(url+('&' if '?' in url else '?')+'carte_interne=1')
    assert normal.status_code==internal.status_code==200
    def names(response):
        return {el['name'] for form in BeautifulSoup(response.text,'html.parser').select('form[data-carte-formulaire]') if form.get('method','').lower()=='post' for el in form.select('input[name],select[name],textarea[name]')}
    assert names(normal) <= names(internal)

def test_flux_rapproche_garde_et_actions_compactes(operations):
    client,path=operations
    with sqlite3.connect(path) as db: db.execute("UPDATE flux_financiers SET rapproche=1 WHERE id_transaction='VC-F1'")
    response=client.get('/flux?carte_interne=1&locataire=VC-L1')
    compact=BeautifulSoup(response.text,'html.parser').select_one('[data-testid=flux-table-contextuelle]')
    assert compact and 'Actions bancaires' in compact.text
    assert not compact.select('a[href*="/paiement"]')
    url='/flux/VC-F1/paiement?carte_interne=1&origine=carte'

    page_paiement=BeautifulSoup(client.get(url).text,'html.parser')
    assert page_paiement.select_one('form[data-carte-formulaire="flux_paiement-/flux/VC-F1/paiement"]') is None
    assert 'annulez d' in page_paiement.get_text() and 'rapprochement' in page_paiement.get_text()
    data=dict(montant='12.34',date_paiement='2026-08-20',soumission_paiement='0'*32)
    response=client.post(url,data=data)
    assert response.status_code==422
    assert response.json['carte_refus']['formulaire']=='flux_paiement-/flux/VC-F1/paiement'
    assert response.json['carte_refus']['action']=='/flux/VC-F1/paiement'
    assert 'rapproché' in response.json['carte_refus']['message']
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction='VC-F1'").fetchone()[0]==10000

def test_indices_refus_et_fichier_rejete(operations):
    from io import BytesIO
    client,path=operations
    client.application.config['WTF_CSRF_ENABLED']=True
    url='/indices-irl?carte_interne=1'
    data=form_data(client.get(url).text,'form[data-carte-formulaire="indices_irl-1"]')
    data.update(trimestre='T1',annee='2026',valeur='-1')
    response=client.post(url,data=data)
    assert response.status_code==200 and 'data-carte-etat-saisie="refus"' in response.text
    data=form_data(client.get(url).text,'form[data-carte-formulaire="indices_irl-2"]')
    data['fichier_indices']=(BytesIO(b'aucune valeur indice'),'erreur.csv')
    response=client.post('/indices-irl/import?carte_interne=1',data=data)
    assert response.status_code==200 and 'data-carte-etat-saisie="refus"' in response.text
