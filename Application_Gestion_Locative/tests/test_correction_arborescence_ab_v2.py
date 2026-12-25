"""Documentation retirée de la version publique."""

import json
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from tests import aides_html
from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_saisie_lot_b import Formulaire, contexte
from tests.test_mode_suivi_ui_surfaces import _seed_modes, MODES

APP_DIR = Path(__file__).resolve().parent.parent

@pytest.mark.parametrize('mode', list(MODES))
@pytest.mark.parametrize('depuis_carte', [False, True])
@pytest.mark.parametrize('operation', ['paiement', 'charges'])
def test_eligibilite_identique_quatre_modes(app_test, db_test, mode, depuis_carte, operation):
    loc = _seed_modes(db_test)[mode]['locataire']
    data = {'id_locataire':loc}
    if depuis_carte:
        data.update(contexte('locataire:' + loc))
    if operation == 'paiement':
        data.update(id_transaction='F-COMPARAISON',mois_facturation='2026-01',loyer_hc_appele='700',charges_appelees='100',total_encaisse_reel='50',date_encaissement='2026-01-05')
        url = '/flux/ajouter'
        requete = "SELECT id_locataire,total_appele,total_encaisse_reel FROM flux_financiers WHERE id_transaction='F-COMPARAISON'"
        attendu = (loc,80000,5000)
    else:
        data.update(annee='2026',charges_appelees='100',charges_reelles='80')
        url = '/regularisation/ajouter'
        requete = 'SELECT id_locataire,charges_appelees,charges_reelles FROM regularisations_charges'
        attendu = (loc,10000,8000)
    response = app_test.post(url, data=data)
    assert response.status_code == 302
    with sqlite3.connect(db_test) as conn:
        assert conn.execute(requete).fetchone() == attendu

def _node(script):
    node = shutil.which('node')
    if not node:
        pytest.skip('Node requis pour exécuter le JavaScript')
    result = subprocess.run([node, '-e', script], capture_output=True, encoding='utf-8', check=True)
    return json.loads(result.stdout)

def test_total_refus_recalcule_par_js_sans_croire_total_poste(app_test, db_test):
    _seed_modes(db_test)
    response = app_test.post('/flux/ajouter', data={**contexte('locataire:ui_loc_complete'), 'id_locataire':'ui_loc_complete','id_transaction':'F-REFUS','mois_facturation':'','loyer_hc_appele':'712.34','charges_appelees':'41.23','total_encaisse_reel':'600.12','total_appele_display':'999999'})
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    form = Formulaire(body)
    champs = {a['id']:{'value':a.get('value','')} for a in form.inputs.values() if a.get('id')}
    script = next(s for _attributs, s in aides_html.scripts(body) if 'function calcTotal()' in s)
    resultat = _node('const champs=' + json.dumps(champs) + "; const attente=[]; const document={readyState:'loading',getElementById:id=>champs[id],addEventListener:(_e,fn)=>attente.push(fn)};\n" + script + "\nattente.forEach(fn=>fn()); champs.mois_facturation.value='2026-01'; console.log(JSON.stringify(champs));")
    assert resultat['total_display']['value'] == '753.57'
    assert resultat['encaisse']['value'] == '600.12'
    assert resultat['loyer']['value'] == '712.34'
    assert resultat['charges']['value'] == '41.23'

def test_total_flux_existant_avec_report_reste_inchange_a_ouverture(app_test, db_test):
    _seed_modes(db_test)
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE flux_financiers SET total_appele=90000,report_mois_precedent=10000 WHERE id_transaction='ui_flux_paid_complete'")
    response=app_test.get('/flux/ui_flux_paid_complete/modifier')
    assert response.status_code==200
    body=response.get_data(as_text=True)
    form=Formulaire(body)
    champs={a['id']:{'value':a.get('value','')} for a in form.inputs.values() if a.get('id')}

    champs['id_locataire']={'value':form.selections['id_locataire']}
    assert form.selections['id_locataire']=='ui_loc_complete'
    script=next(s for _attributs,s in aides_html.scripts(body) if 'function calcTotal()' in s)

    resultat=_node('const champs='+json.dumps(champs)+"; const ecouteurs=[]; for(const c of Object.values(champs)){c.addEventListener=(_e,fn)=>ecouteurs.push(fn);}"
                   " const document={getElementById:id=>champs[id]};\n"+script+"\nconst avant=champs.total_display.value; ecouteurs.forEach(fn=>fn());"
                   " console.log(JSON.stringify({champs,avant,ecouteurs:ecouteurs.length}));")
    assert resultat['avant']=='800.00'
    assert resultat['ecouteurs']==0
    assert resultat['champs']['total_display']['value']=='800.00'

def _etat(vue='societe', alt=3, societe='ui_soc_complete', noeud=None):
    return {'v':1,'vue':vue,'alt':alt,'societe':societe,'noeud':noeud if noeud is not None else ({'type':'bien','id':'ui_bien_complete'} if alt==3 else None)}

def _etat_url(url):
    morceaux = urlsplit(url)
    assert morceaux.path == '/cartographie-patrimoine'
    assert morceaux.fragment.startswith('carte=')
    return json.loads(unquote(morceaux.fragment[6:]))

@pytest.mark.parametrize('vue', ['societe','intermediaire','detenteur'])
@pytest.mark.parametrize('alt', [1,2,3])
def test_annuler_refuser_reussir_preserve_presentation_distincte_du_locataire(app_test, db_test, vue, alt):
    _seed_modes(db_test)
    etat = _etat(vue, alt)
    args = {**contexte('locataire:ui_loc_complete'), 'id_locataire':'ui_loc_complete', 'carte_etat':json.dumps(etat)}
    page = app_test.get('/flux/ajouter', query_string=args)
    assert page.status_code == 200
    form = Formulaire(page.get_data(as_text=True))
    assert form.selections['id_locataire'] == 'ui_loc_complete'
    assert json.loads(form.inputs['carte_etat']['value']) == etat
    retour = next(a['href'] for a in form.liens if a.get('data-testid')=='retour-carte')
    assert _etat_url(retour) == etat
    assert parse_qs(urlsplit(retour).query) == {'id_societe':['ui_soc_complete']}
    data = {**args,'id_transaction':'F-ETAT','mois_facturation':'','loyer_hc_appele':'700','charges_appelees':'100','total_encaisse_reel':'50'}
    refus = app_test.post('/flux/ajouter', data=data)
    assert refus.status_code == 200
    assert json.loads(Formulaire(refus.get_data(as_text=True)).inputs['carte_etat']['value']) == etat
    succes = app_test.post('/flux/ajouter', data={**data,'mois_facturation':'2026-01'})
    assert succes.status_code == 302
    assert _etat_url(succes.location) == etat

@pytest.mark.parametrize('etat', [
    'https://exemple.test/',
    '{invalide',
    pytest.param(json.dumps({**_etat(), 'alt':7}), id='altitude_invalide'),
    pytest.param(json.dumps({**_etat(), 'url':'https://exemple.test'}), id='champ_url_interdit'),
    pytest.param(json.dumps({**_etat(), 'societe':'inconnue'}), id='societe_inconnue'),
    pytest.param(json.dumps({**_etat(), 'noeud':{'type':'bien','id':'archive'}}), id='bien_archive'),
])
def test_etat_invalide_ou_archive_repli_local_explicite(app_test, db_test, etat):
    _seed_modes(db_test)
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2,archive) VALUES ('archive','ui_soc_complete','Archive',40,1)")
    page = app_test.get('/flux/ajouter', query_string={**contexte('locataire:ui_loc_complete'), 'id_locataire':'ui_loc_complete','carte_etat':etat})
    assert page.status_code == 200
    form = Formulaire(page.get_data(as_text=True))
    assert next(a['href'] for a in form.liens if a.get('data-testid')=='retour-carte') == '/cartographie-patrimoine'
    assert 'ancien emplacement' in page.get_data(as_text=True)
    assert not form.inputs.get('carte_etat')

def test_creation_change_cible_et_presel_sans_changer_filtre_formulaire(app_test, db_test):
    _seed_modes(db_test)
    with app_test.session_transaction() as sess:
        sess['id_societe'] = 'ui_soc_complete'
    response = app_test.post('/societes/ajouter', data={**contexte(), 'carte_etat':json.dumps(_etat('detenteur')), 'id_societe':'SOC-NOUVELLE', 'nom_societe':'Nouvelle société', 'regime_fiscal':'IR', 'mode_suivi_defaut':'suivi_complet'})
    assert response.status_code == 302
    etat = _etat_url(response.location)
    assert etat == {'v':1,'vue':'societe','alt':2,'societe':'SOC-NOUVELLE','noeud':{'type':'societe','id':'SOC-NOUVELLE'}}
    with app_test.session_transaction() as sess:
        assert sess['id_societe'] == 'ui_soc_complete'

def _fonctions_js(noms):
    source = (APP_DIR/'static/js/cartographie_patrimoine.js').read_text(encoding='utf-8')
    noms = list(noms)
    fonctions = []
    if {'ecrireHashProgramme', 'nettoyerHash', 'transmettreEtatCarte', 'recevoirNavigationFiche', 'rafraichirCarte', 'surChangementHash'}.intersection(noms):
        fonctions.append('let positionHistorique=0,restaurationHistorique=false,navigationAutorisee=false,navigationHistoriqueFiche=null; const decisionsGesteCarte=new WeakMap();')
        noms.append('ecrireHistorique')
    if 'surChangementHash' in noms:

        for dependance in ('etatSaisieFiche', 'autoriserDepartFiche', 'restaurerHistoriqueFiche'):
            if dependance not in noms:
                noms.append(dependance)
    for nom in noms:
        match = re.search(r'^( +)function '+nom+r'\(', source, re.M)
        debut = match.start()
        fin = re.search(r'^'+match.group(1)+r'}', source[match.end():], re.M)
        fonctions.append(source[debut:match.end()+fin.end()])
    return '\n'.join(fonctions)

def _runtime_carte():

    return r'''
const el=(type='',id='')=>({hidden:false,textContent:'',innerHTML:'',classList:{toggle(){}},getAttribute:k=>({'data-detail-type':type,'data-detail-id':id,'data-detail-url':'/fiche'}[k]||''),querySelector(sel){return this.children.find(e=>sel.includes('"'+e.getAttribute('data-detail-type')+'"')&&sel.includes('"'+e.getAttribute('data-detail-id')+'"'))||null;},children:[]});
const viewSociete=el(),viewIntermediaire=el(),viewDetenteur=el();
viewSociete.children=[el('societe','S'),el('bien','B'),el('locataire','L')];
viewIntermediaire.children=[el('gestionnaire','G'),el('bien','B')];
viewDetenteur.children=[el('detenteur','D'),el('societe','S'),el('bien','B')];
const societeById=new Map([['S',{nom_societe:'S'}]]),bienById=new Map([['B',{id_bien:'B',id_societe:'S',nom_bien:'Bien',nom_societe:'S'}]]),locataireById=new Map([['L',{id_bien:'B'}]]),gestionnaireById=new Map([['G',{}]]),syndicById=new Map(),fournisseurById=new Map(),detenteurById=new Map([['D',{}]]);
const btnSociete=el(),btnIntermediaire=el(),btnDetenteur=el(),altFiche=el(),altPortefeuille=el(),btnAlt1=el(),btnAlt2=el(),btnAlt3=el(),filPortefeuilleBtn=el(),filSocieteEl=el(),filBienEl=el(),ficheTitreEl=el(),ficheCorpsEl=el();
const blocsA2MasquesEnA1=[viewSociete,viewIntermediaire,viewDetenteur];
let vueCourante='societe',altitudeCourante=2,societeDeployeeId='S',bienCourantId=null,selectedEl=null,instantaneBlocsA2=null,etatUrlApplique=null,etatCarteDisponible=true;
let ficheInterne=null,soumissionFicheEnCours=false,requeteFiche=0;
const modeDetail='inline',CSS={escape:x=>x},message=el();
const document={getElementById:()=>message};
const location={origin:'http://local.test',href:'http://local.test/cartographie-patrimoine?id_societe=S',pathname:'/cartographie-patrimoine',search:'?id_societe=S',hash:''};
const remplacements=[];const history={replaceState:(_s,_t,url)=>{remplacements.push(url);location.hash=new URL(url,location.origin).hash;}};
function fermerDetailInline(){selectedEl=null;}
function fermerFicheInterne(){}
function deployerSociete(id){societeDeployeeId=id;}
function ouvrirDetailInline(cible){selectedEl=cible;}
function ficheA3Html(b){return 'Fiche '+b.id_bien;}
function repliSilencieuxUrl(){nettoyerHash();}
''' + _fonctions_js(['normaliserEtatCarte','hashPourEtatCarte','lireEtatUrl','nettoyerHash','activerVue','activerAltitude','ouvrirBienDansCarte','etatNavigationCarte','transmettreEtatCarte','restaurerEtatCarte','appliquerEtatUrl','surChangementHash'])

@pytest.mark.parametrize('vue,noeud', [('societe',{'type':'locataire','id':'L'}),('intermediaire',{'type':'gestionnaire','id':'G'}),('detenteur',{'type':'detenteur','id':'D'})])
def test_js_restaure_lentilles_a2_a3_et_precedent_suivant(vue, noeud):
    """Documentation retirée de la version publique."""
    etat2={'v':1,'vue':vue,'alt':2,'societe':'S','noeud':noeud}
    etat3={'v':1,'vue':vue,'alt':3,'societe':'S','noeud':{'type':'bien','id':'B'}}
    scenario='const a2='+json.dumps(etat2)+';const a3='+json.dumps(etat3)+r''';
const resultats=[];
for(const etat of [a2,a3,a2,a3]){location.hash=hashPourEtatCarte(etat);surChangementHash();resultats.push({etat:etatNavigationCarte(),ficheVisible:!altFiche.hidden});}
const lien={href:'http://local.test/flux/ajouter?origine=carte&id_locataire=L&carte_noeud=locataire:L'};
transmettreEtatCarte({target:{closest:()=>lien}});
console.log(JSON.stringify({resultats,lien:lien.href,remplacements}));'''
    result = _node(_runtime_carte()+scenario)

    etat_bien_inline = {**etat3, 'alt':2}
    assert [r['etat'] for r in result['resultats']] == [etat2,etat_bien_inline,etat2,etat_bien_inline]
    assert [r['ficheVisible'] for r in result['resultats']] == [False,False,False,False]
    param = parse_qs(urlsplit(result['lien']).query)
    assert param['id_locataire'] == ['L']
    assert json.loads(param['carte_etat'][0]) == etat_bien_inline
    assert len(result['remplacements']) == 1
    assert _etat_url(result['remplacements'][0]) == etat_bien_inline

def test_js_anciens_hash_et_etats_inconnus_restent_bornes():
    scenario=r'''
const anciens=[];
for(const hash of ['#societe=S','#noeud=bien:B','#noeud=detenteur:D','#alt=1']){location.hash=hash;anciens.push(lireEtatUrl());}
const mauvais={v:1,vue:'societe',alt:3,societe:'S',noeud:{type:'bien',id:'ARCHIVE'}};
restaurerEtatCarte({...mauvais,noeud:{type:'bien',id:'B'}});
location.hash=hashPourEtatCarte(mauvais);surChangementHash();
console.log(JSON.stringify({anciens,hash:location.hash,message:message.textContent,alt:altitudeCourante,ficheVisible:!altFiche.hidden,invalide:normaliserEtatCarte({...mauvais,vue:'https://externe.test'})}));'''
    result = _node(_runtime_carte()+scenario)
    assert result['anciens'] == [{'societe':'S'},{'noeud':{'type':'bien','id':'B'}},{'noeud':{'type':'detenteur','id':'D'}},{'alt':'1'}]
    assert result['hash'] == ''
    assert 'plus disponible' in result['message']
    assert result['alt'] == 2
    assert not result['ficheVisible']
    assert result['invalide'] is None

def test_js_hash_compose_malforme_et_liens_externes_sans_exception():
    scenario=r'''
const lectures=[];
for(const brut of ['%E0%A4%A','null','[]','{}']){location.hash='#carte='+brut;lectures.push(lireEtatUrl());surChangementHash();}
for(const href of ['https://externe.test/flux/ajouter?origine=carte','http://[']){transmettreEtatCarte({target:{closest:()=>({href})}});}
console.log(JSON.stringify({lectures,message:message.textContent,remplacements}));'''
    result = _node(_runtime_carte()+scenario)
    assert result['lectures'] == [None,None,None,None]
    assert 'invalide' in result['message']
    assert len(result['remplacements']) == 4

@pytest.mark.parametrize('depuis_carte', [False, True])
def test_message_creation_bien_correspond_a_la_destination(app_test, db_test, depuis_carte):
    _seed_modes(db_test)
    data={'id_societe':'ui_soc_complete','id_bien':'B-MESSAGE','adresse_complete':'Rue message','surface_m2':'40','type_lot':'Appartement','regime_location':'Vide','statut_bien':'Vacant'}
    if depuis_carte:
        data.update(contexte())
    response=app_test.post('/biens/ajouter', data=data, follow_redirects=True)
    assert response.status_code==200
    body=response.get_data(as_text=True)
    if depuis_carte:
        assert 'choisissez « Ouvrir la fiche bien »' in body
        assert 'Complétez la fiche ci-dessous' not in body
    else:

        assert 'Vous pouvez compléter ses informations depuis son dossier' in body
        assert 'choisissez « Ouvrir la fiche bien »' not in body
