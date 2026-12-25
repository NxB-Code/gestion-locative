"""Documentation retirée de la version publique."""
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest
from flask import url_for
from flask import flash
from navigation import GROUPES, GROUPES_HISTORIQUES, parametres_navigation, portee_navigation
from services.navigation_unifiee import signer_retour, lire_retour, nav_url, reponse_navigation
from tests.test_portefeuille_visuel import portefeuille, page


def test_six_espaces_et_ids_historiques_conserves():
    assert [g[0] for g in GROUPES] == ['patrimoine','gestion_locative','finances','documents','pilotage','reglages']
    anciens={e[0] for _,_,liens in GROUPES_HISTORIQUES for e in liens}
    nouveaux=[e[0] for _,_,liens in GROUPES for e in liens]
    assert len(anciens)==62 and anciens <= set(nouveaux)
    assert len(nouveaux)==len(set(nouveaux))


def test_retour_signe_alias_et_altération(app_test):
    with app_test.application.test_request_context('/flux?locataire=TEST&mois_debut=2026-08&page=2'):
        token=signer_retour('/flux?locataire=TEST&mois_debut=2026-08&page=2')
        assert lire_retour(token)=='/flux?locataire=TEST&mois_debut=2026-08&page=2'
        assert lire_retour(token+'x') is None
        assert nav_url('documents_liste').startswith('/documents?')
        assert nav_url('baux_liste',id_locataire='TEST').startswith('/locataire/TEST/baux?')
        for cible in ['https://example.org/', '//example.org/', 'http://[', '/\\example.org/', '/route-inconnue']:
            assert signer_retour(cible)==''


def test_sorties_fichiers_et_get_a_effet_exclus(app_test):
    with app_test.application.test_request_context('/portefeuille'):
        for endpoint in ['flux.quittance_pdf','documents.documents_telecharger','parametres.backup_telecharger','baux.bail_echeance','baux.acte_reconduction_tacite_apercu']:
            regle=next(r for r in app_test.application.url_map.iter_rules() if r.endpoint==endpoint)
            cible=url_for(endpoint,**{cle:'1' for cle in regle.arguments})
            assert signer_retour(cible)=='', (endpoint,cible)


@pytest.mark.parametrize('etat,code',[('refus',422),('confirmation',200),('succes',200),('a_verifier',500)])
def test_protocole_explicite_correle_et_natif_preserve(app_test,etat,code):
    app=app_test.application
    with app.test_request_context('/societes/ajouter',method='POST'):
        assert reponse_navigation(etat,'/portefeuille') is None
    with app.test_request_context('/societes/ajouter',method='POST',data={'nav_formulaire':'societe-new'},headers={'X-Navigation-Unifiee':'1','X-Nav-Requete':'req-test'}):
        response,status=reponse_navigation(etat,'/portefeuille',['Message réel'],formulaire_html='<form></form>')
        data=response.get_json()
        assert status==code and data['etat']==etat
        assert data['formulaire']=='societe-new' and data['requete']=='req-test'
        assert data['action']=='/societes/ajouter' and data['methode']=='POST'
        assert bool(data['formulaire_html']) == (etat in ('refus','confirmation'))


@pytest.mark.parametrize('message_explicite',[None,'Confirmation métier test'])
def test_succes_post_get_affiche_flashes_categories_une_seule_fois(app_test,monkeypatch,message_explicite):
    from bs4 import BeautifulSoup
    def operation():
        flash('Confirmation métier test','success')
        flash('Avertissement métier test','warning')
        return reponse_navigation('succes',url_for('parametres.espace_navigation',espace='patrimoine'),messages=message_explicite)
    monkeypatch.setitem(app_test.application.view_functions,'societes.societes_ajouter',operation)
    reponse=app_test.post('/societes/ajouter',data={'nav_formulaire':'creation-test'},headers={'X-Navigation-Unifiee':'1','X-Nav-Requete':'flash-test'})
    assert reponse.status_code==200
    donnees=reponse.get_json()
    assert donnees['messages']==['Confirmation métier test','Avertissement métier test']
    destination=app_test.get(donnees['destination'])
    assert destination.status_code==200
    html=BeautifulSoup(destination.data,'html.parser')
    assert sum('Confirmation métier test' in e.get_text() for e in html.select('.alert-success'))==1
    assert sum('Avertissement métier test' in e.get_text() for e in html.select('.alert-warning'))==1
    suivant=app_test.get(donnees['destination']).get_data(as_text=True)
    assert 'Confirmation métier test' not in suivant and 'Avertissement métier test' not in suivant


def test_shell_global_sur_portefeuille_et_modules(app_test):
    for url in ['/portefeuille','/espace/documents','/societes','/documents']:
        response=app_test.get(url)
        assert response.status_code==200, url
        html=response.get_data(as_text=True)
        assert 'data-testid="navigation-unifiee"' in html
        assert '<nav class="sidebar"' not in html
        for titre in ['Patrimoine','Gestion locative','Finances','Documents','Pilotage','Réglages']:
            assert titre in html


def test_hub_transmet_societe_aux_seules_routes_compatibles(portefeuille):
    from urllib.parse import urlsplit, parse_qs
    client, _, _=portefeuille
    accueil=page(client,'/portefeuille?id_societe=PV-H')
    lien=next(a['href'] for a in accueil.select('.un-espaces a') if a.get_text(strip=True)=='Finances')
    assert parse_qs(urlsplit(lien).query)['id_societe']==['PV-H']
    hub=page(client,lien+'&vue=fonctions')
    assert hub.select_one('[data-nav-portee]').get_text(strip=True)=='SCI Horizon'
    depense=hub.select_one('[data-navid="creer_depense"]')['href']
    assert parse_qs(urlsplit(depense).query)['id_societe']==['PV-H']
    titres=[h2.get_text(strip=True) for h2 in hub.select('.un-hub-groupes > .un-hub-groupe > h2')]
    assert 'Banque et dépenses' in titres and 'Comptabilité' in titres and 'Fiscalité' in titres
    reglages=page(client,'/espace/reglages?id_societe=PV-H')
    assert 'Ensemble du logiciel' in reglages.select_one('.eo-kicker').get_text()
    assert client.get('/espace/finances?id_societe=INVALIDE').status_code==404


def test_scopes_transversaux_et_cartes_de_groupes(portefeuille):
    from urllib.parse import urlsplit, parse_qs
    client, _, _=portefeuille
    hub=page(client,'/espace/finances?id_societe=PV-H&vue=fonctions')
    assert len(hub.select('.un-hub-groupes > .un-hub-groupe'))==4
    assert 'Périmètre à choisir' not in hub.get_text()
    for identifiant in ('compta_rappr',):
        lien=hub.select_one('[data-navid="'+identifiant+'"]')['href']
        assert parse_qs(urlsplit(lien).query)['id_societe']==['PV-H']
    compta=hub.select_one('[data-navid="compta_hub"]')['href']
    assert parse_qs(urlsplit(compta).query)['onglet']==['par-entite']
    assert parse_qs(urlsplit(compta).query)['id_societe']==['PV-H']
    for identifiant, libelle in [('rentabilite','Tous les biens'),('tresorerie','Toutes les sociétés'),('fiscal','Toutes les sociétés · choix d’analyse')]:
        lien=hub.select_one('[data-navid="'+identifiant+'"]')
        assert 'id_societe' not in parse_qs(urlsplit(lien['href']).query)
        assert lien.select_one('[data-portee="global"]').get_text()==libelle
    assert client.get(compta).status_code==200
    assert hub.select_one('[data-navid="compta_controle"]') is None
    assert client.get('/comptabilite-controle?id_societe=PV-H').status_code==200


def test_scopes_globaux_choix_et_mixte_sans_faux_filtre():
    for endpoint in ('fiscal.fiscal_preparation','fiscal.fiscal_consolidee','fiscal.fiscal_hub','fiscal.rentabilite_liste','dashboard.tresorerie','comptabilite.categories_comptables_lecture'):
        params=parametres_navigation('',endpoint,'PV-H')
        assert params=={}
        assert portee_navigation(endpoint,'PV-H',params)[0]=='global'
    assert portee_navigation('comptabilite.comptabilite_controle_vue','',{})==('choix','Choisir une société')
    assert parametres_navigation('','fiscal.fiscal_synthese','PV-H')=={'societe':'PV-H'}
    assert portee_navigation('fiscal.fiscal_synthese','PV-H',{'societe':'PV-H'})[0]=='mixte'


def test_vue_ensemble_conserve_regroupements_sans_ancien_arbre(portefeuille):
    client, _, _=portefeuille
    for lecture in ['societe','intermediaire','detenteur']:
        vue=page(client,'/cartographie-patrimoine?lecture='+lecture+'&id_societe=PV-H')
        assert vue.select_one('[data-testid="vue-ensemble-unifiee"]') is not None
        assert vue.select_one('.carto-carte') is None and vue.find('iframe') is None
        assert 'PV-C' not in vue.select_one('.un-vue-ensemble').get_text()


def test_confirmation_multiselect_et_file_vivants():
    script=r'''
const {File}=require('node:buffer');const piece=new File(['qa'],'piece.txt');let eventCount=0,removed=0;
const oldFile={tagName:'INPUT',type:'file',name:'piece',files:[piece]};
const cible={tagName:'SELECT',type:'select-multiple',name:'choix',multiple:true,options:[],replaceChildren(...options){this.options=options;}};
Object.defineProperty(cible,'value',{set(v){this.options.forEach(o=>o.selected=o.value===v);}});
const original={querySelector:()=>null,remove(){removed++;}};
const form={elements:[cible,oldFile],getAttribute:()=>'/action',querySelectorAll:s=>s.includes('confirmation')?[original]:[],dispatchEvent(){eventCount++;},prepend(){}};
const choix={tagName:'SELECT',type:'select-multiple',name:'choix',multiple:true,value:'a',required:true,disabled:false,options:[{value:'a',selected:true},{value:'b',selected:true}]};choix.children=choix.options;
const source={dataset:{navFormulaire:'f'},elements:[choix],getAttribute:()=>'/action',querySelectorAll:s=>s.includes('resynchroniser')?[choix]:[]};
const document={baseURI:'http://local.test/action',importNode:o=>({...o})};
const locale=s=>new URL(s,document.baseURI);
global.DOMParser=class{parseFromString(){return {querySelectorAll:()=>[source]};}};
global.CustomEvent=class{constructor(name){this.type=name;}};
''' + _fonction_js('patchConfirmation') + r'''
patchConfirmation(form,'html','f');console.log(JSON.stringify({selection:cible.options.filter(o=>o.selected).map(o=>o.value),memeInput:form.elements[1]===oldFile,memeFile:oldFile.files[0]===piece,eventCount,removed}));
'''
    result=subprocess.run([shutil.which('node'),'-e',script],capture_output=True,encoding='utf-8',check=True)
    assert json.loads(result.stdout)=={'selection':['a','b'],'memeInput':True,'memeFile':True,'eventCount':1,'removed':1}


def _fonction_js(nom):
    code=(Path(__file__).parents[1]/'static/js/navigation_unifiee.js').read_text(encoding='utf-8')
    match=re.search(r'^  (?:async )?function '+nom+r'\(',code,re.M)
    assert match
    start=match.start(); pos=code.index('{',match.end()); depth=1; end=pos+1
    while depth:
        depth += (code[end]=='{') - (code[end]=='}'); end+=1
    return code[start:end]


@pytest.mark.parametrize('etat,code,edition_tardive,corrélation',[('refus',422,False,True),('confirmation',200,True,True),('succes',200,True,True),('succes',200,'voisin',True),('succes',200,False,True),('a_verifier',500,False,True),('succes',200,False,False)])
def test_transport_file_reponse_tardive_et_succes_explicit(app_test,etat,code,edition_tardive,corrélation):
    config=json.dumps(dict(etat=etat,code=code,tardive=edition_tardive,correlation=corrélation))
    script='const config='+config+';'+r'''
const {File}=require('node:buffer');
const piece=new File(['fixture'],'piece.txt');let revision='avant',revisionVoisin='avant';let sortieConfirmee=false;
const navigations=[],messages=[],textes=[],patches=[];const suivi={pending:false,uncertain:false,done:false};
const document={baseURI:'http://local.test/societes/ajouter',forms:[]};
const location={pathname:'/societes/ajouter',assign:url=>navigations.push(url)};
const form={dataset:{navFormulaire:'test'},method:'post',enctype:'multipart/form-data',getAttribute:n=>n==='action'?'/societes/ajouter':null};
const voisin={isConnected:true},suivis=new Map([[form,suivi],[voisin,{}]]);
const suivre=()=>suivi,signature=f=>f===form?revision:revisionVoisin,fichiers=f=>f===form?[piece]:[],controles=()=>{},modifie=()=>false;
const locale=s=>new URL(s,document.baseURI);
const message=(f,etat,lignes)=>{messages.push(etat);textes.push(...(lignes||[]));},patchConfirmation=()=>patches.push('patch');
global.FormData=class{constructor(){this.items=new Map([['piece',piece]]);}set(k,v){this.items.set(k,v);}get(k){return this.items.get(k);}[Symbol.iterator](){return this.items.entries();}};
let fichierEnvoye;
const fetch=async(url,options)=>{
 fichierEnvoye=options.body.get('piece');if(config.tardive==='voisin')revisionVoisin='apres';else if(config.tardive)revision='apres';
 return {status:config.code,json:async()=>({navigation_unifiee:1,etat:config.etat,formulaire:'test',requete:config.correlation?options.headers['X-Nav-Requete']:'autre',action:'/societes/ajouter',methode:'POST',destination:'/portefeuille',messages:['Confirmation métier test','Avertissement métier test']})};
};
''' + _fonction_js('transmettre') + r'''
(async()=>{await transmettre(form,null);console.log(JSON.stringify({navigations,messages,textes,patches,memeFile:fichierEnvoye===piece,done:suivi.done,uncertain:suivi.uncertain,revision,revisionVoisin}));})();
'''
    result=subprocess.run([shutil.which('node'),'-e',script],capture_output=True,encoding='utf-8',check=True)
    data=json.loads(result.stdout)
    assert data['memeFile'] is True
    assert bool(data['navigations']) == (etat=='succes' and not edition_tardive and corrélation)
    assert data['uncertain'] == (etat=='a_verifier' or not corrélation)
    if edition_tardive:
        assert data['revisionVoisin' if edition_tardive=='voisin' else 'revision']=='apres' and not data['patches']
    if etat=='succes' and edition_tardive:
        assert data['done'] is True
        assert data['textes'].count('Confirmation métier test')==1
        assert data['textes'].count('Avertissement métier test')==1
