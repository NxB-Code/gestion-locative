"""Documentation retirée de la version publique."""
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.test_arborescence_modifications_g import form, contexte
from tests.test_mode_suivi_ui_surfaces import _seed_modes

APP_DIR = Path(__file__).resolve().parent.parent

_DOM_ENFANT = r'''
const {File} = require('node:buffer');
const requetes=[], promesses=[], messages=[], alertes=[], natives=[];
const base='http://local.test/flux/generer?mois=2026-08&carte_interne=1&origine=carte&carte_noeud=bien%3AB';
const ecouteur=()=>({listeners:{},addEventListener(type,fn,options){
  (this.listeners[type]??=[]).push({fn,capture:options===true||!!options?.capture});
}});
function element(tag, attrs={}) {
  const el=Object.assign(ecouteur(), {tagName:tag.toUpperCase(),dataset:{},children:[],
    disabled:false,value:'',name:'',type:tag==='button'?'submit':'text',target:'',
    classList:{add(){},remove(){},contains(){return false;}},
    setAttribute(k,v){this.attrs[k]=String(v);this[k]=String(v);},
    getAttribute(k){return this.attrs[k]??null;},
    hasAttribute(k){return Object.hasOwn(this.attrs,k);},
    removeAttribute(k){delete this.attrs[k];},
    matches(selector){const m=/^(\w+)\[([\w-]+)\]$/.exec(selector);
      return !!m&&this.tagName===m[1].toUpperCase()&&this.hasAttribute(m[2]);},
    appendChild(child){this.children.push(child);child.parentNode=this;return child;},
    prepend(child){this.children.unshift(child);child.parentNode=this;},
    remove(){this.removed=true;},focus(){},scrollIntoView(){},
    closest(selector){
      if(selector.startsWith('a')&&this.tagName==='A') return this;
      if(selector.startsWith('form')&&this.tagName==='FORM') return this;
      return null;
    },querySelector(){return null;},querySelectorAll(){return [];},
  }, attrs);
  el.attrs={...attrs};
  if(tag==='a') Object.defineProperty(el,'href',{
    get(){return new URL(this.attrs.href,base).href;},set(v){this.attrs.href=v;}
  });
  return el;
}
class HTMLFormElement {
  constructor(attrs={}, fields=[]) {
    Object.assign(this,element('form',attrs));
    this.method=attrs.method||'get';this.enctype=attrs.enctype||'application/x-www-form-urlencoded';
    this.action=attrs.action||base;this.elements=fields;
    this.elements.namedItem=name=>this.elements.find(el=>el.name===name)||null;
    for(const el of fields) el.form=this;
    this.appendChild=el=>{this.elements.push(el);el.form=this;return el;};
    this.querySelectorAll=()=>this.elements.filter(el=>el.type==='submit');
    this.checkValidity=()=>{natives.push('validation');return false;};
    this.reportValidity=this.checkValidity;
  }
  submit(){natives.push(this.action);}
}
const FormDataNative=globalThis.FormData;
class FormData extends FormDataNative {
  constructor(form,submitter) {
    super();
    if(form) for(const field of form.elements) {
      if(!field.name||field.disabled||['submit','button','reset'].includes(field.type)) continue;
      if(['checkbox','radio'].includes(field.type)&&!field.checked) continue;
      if(field.type==='file') for(const file of field.files||[]) this.append(field.name,file);
      else this.append(field.name,field.value);
    }
    if(submitter?.name&&!submitter.disabled) this.append(submitter.name,submitter.value);
  }
}
const document=Object.assign(ecouteur(), {
  baseURI:base,title:'Fiche de transport',readyState:'complete',body:element('body'),
  getElementById(id){return this.body.children.find(el=>el.id===id)||null;},
  querySelector(){return null;},querySelectorAll(){return [];},
  createElement(tag){return tag==='form'?new HTMLFormElement():element(tag);},
});
const window=Object.assign(ecouteur(), {
  document,location:{href:'about:blank',origin:'null'},HTMLFormElement,
  alert:message=>alertes.push(message),
  parent:{postMessage:(data,origin)=>messages.push({data,origin}),
    transporterFicheCarte(source,url,options,historique){
      requetes.push({source:source===window,url,options,historique});
      return new Promise((resolve,reject)=>promesses.push({resolve,reject}));
    }},
});
function dispatch(target,type,extra={}) {
  const event={type,target,button:0,defaultPrevented:false,...extra,
    preventDefault(){this.defaultPrevented=true;},
    stopPropagation(){this.arrete=true;},stopImmediatePropagation(){this.arrete=true;}};
  const chemin=[target,document,window];
  for(const capture of [true,false]) {
    for(const courant of capture?chemin.slice().reverse():chemin) {
      for(const entry of courant.listeners[type]||[]) if(entry.capture===capture) entry.fn(event);
      if(event.arrete) break;
    }
    if(event.arrete) break;
  }
  return event;
}
const pause=async()=>{for(let i=0;i<6;i++) await Promise.resolve();};
function resume() {
  return requetes.map(({source,url,options,historique})=>({source,url,historique,
    method:options.method||'GET',actualiser:options.actualiser||false,
    headers:options.headers||{},
    bodyType:options.body?.constructor.name||null,
    body:typeof options.body==='string'?options.body:options.body?[...options.body.entries()].map(
      ([k,v])=>[k,v instanceof File?{name:v.name,size:v.size,type:v.type}:v]):null,
  }));
}
'''

def _enfant(actions):
    source = (APP_DIR / 'static/js/carte_interne.js').read_text(encoding='utf-8')
    return _node(_DOM_ENFANT + '\n' + source + '\n(async()=>{\n' + actions
                 + '\n})().catch(error=>{console.error(error);process.exitCode=1;});')

def _node(script):
    node = shutil.which('node')
    if not node:
        pytest.skip('Node requis pour exécuter le transport JavaScript')
    result = subprocess.run(
        [node, '-e', script], capture_output=True, encoding='utf-8', check=False,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)

def test_submit_capture_champs_apres_handlers_metier_et_bouton():
    resultat = _enfant(r'''
const montant=element('input',{name:'montant',value:'10'});
const bouton=element('button',{name:'operation',value:'enregistrer'});
const form=new HTMLFormElement({method:'post',action:'/flux/ajouter'},[montant,bouton]);
form.addEventListener('submit',()=>{montant.value='42.50';});
const event=dispatch(form,'submit',{submitter:bouton});
await pause();
console.log(JSON.stringify({prevented:event.defaultPrevented,requetes:resume(),natives}));
''')
    assert resultat['prevented'] is True
    assert resultat['natives'] == []
    requete, = resultat['requetes']
    assert requete['source'] is True and requete['method'] == 'POST'
    assert requete['historique'] is False
    assert requete['bodyType'] == 'URLSearchParams'
    assert ['montant', '42.50'] in requete['body']
    assert requete['body'].count(['operation', 'enregistrer']) == 1
    assert ['carte_interne', '1'] in requete['body']

@pytest.mark.parametrize('type_evenement', ['submit', 'click'])
def test_annulation_metier_ne_declenche_aucun_transport(type_evenement):
    resultat = _enfant('const type=' + json.dumps(type_evenement) + r''';
const cible=type==='submit'?new HTMLFormElement({method:'post',action:'/flux/ajouter'}):element('a',{href:'/flux'});
cible.addEventListener(type,event=>event.preventDefault());
dispatch(cible,type);
await pause();
console.log(JSON.stringify({requetes:resume(),natives}));
''')
    assert resultat == {'requetes': [], 'natives': []}

def test_submitter_change_action_methode_et_multipart_conserve_fichier():
    resultat = _enfant(r'''
const fichier=new File(['piece fictive'],'facture.pdf',{type:'application/pdf'});
const bouton=element('button',{name:'operation',value:'importer',formaction:'/documents/ajouter',
  formmethod:'post',formenctype:'multipart/form-data'});
const form=new HTMLFormElement({method:'get',action:'/flux'},[
  element('input',{name:'piece',type:'file',files:[fichier]}),bouton]);
dispatch(form,'submit',{submitter:bouton});
await pause();
console.log(JSON.stringify(resume()));
''')
    requete, = resultat
    assert urlsplit(requete['url']).path == '/documents/ajouter'
    assert requete['method'] == 'POST' and requete['bodyType'] == 'FormData'
    assert requete['historique'] is False
    assert ['piece', {'name': 'facture.pdf', 'size': 13, 'type': 'application/pdf'}] in requete['body']
    assert requete['body'].count(['operation', 'importer']) == 1
    assert not any(nom.lower() == 'content-type' for nom in requete['headers'])

def test_submit_dynamique_preserve_confirmation_sans_revalider_ni_evenement():
    resultat = _enfant(r'''
const form=document.createElement('form');form.method='post';form.action='/rapprochement/ligne/matcher';
form.appendChild(element('input',{name:'confirmer',value:'1'}));
form.addEventListener('submit',()=>natives.push('nouvel-evenement-submit'));
document.body.appendChild(form);
form.submit();form.submit();
await pause();
console.log(JSON.stringify({requetes:resume(),natives}));
''')
    assert resultat['natives'] == []
    requete, = resultat['requetes']
    assert requete['method'] == 'POST'
    assert ['confirmer', '1'] in requete['body']

def test_double_post_bloque_jusqua_resolution_et_redevient_possible():
    resultat = _enfant(r'''
const form=new HTMLFormElement({method:'post',action:'/flux/ajouter'},[element('input',{name:'valeur',value:'1'})]);
const premier=dispatch(form,'submit'),second=dispatch(form,'submit');
await pause();const pendant=requetes.length;
promesses[0].resolve(true);await pause();
dispatch(form,'submit');await pause();
console.log(JSON.stringify({pendant,apres:requetes.length,prevented:[premier.defaultPrevented,second.defaultPrevented]}));
''')
    assert resultat == {'pendant': 1, 'apres': 2, 'prevented': [True, True]}

def test_erreur_reseau_retablit_boutons_et_permet_nouvel_envoi():
    resultat = _enfant(r'''
const actif=element('button',{name:'action',value:'enregistrer'});
const dejaInactif=element('button',{disabled:true});
const form=new HTMLFormElement({method:'post',action:'/flux/ajouter'},[actif,dejaInactif]);
dispatch(form,'submit',{submitter:actif});await pause();
const pendant=[actif.disabled,dejaInactif.disabled];
promesses[0].reject(new Error('Réseau indisponible'));await pause();
const apres=[actif.disabled,dejaInactif.disabled];
dispatch(form,'submit',{submitter:actif});await pause();
console.log(JSON.stringify({pendant,apres,envois:requetes.length}));
''')
    assert resultat == {'pendant': [True, True], 'apres': [False, True], 'envois': 2}

def test_submit_text_plain_preserve_encodage_et_submitter():
    resultat = _enfant(r'''
const bouton=element('button',{name:'action',value:'envoyer',formenctype:'text/plain'});
const form=new HTMLFormElement({method:'post',action:'/communication'},[
  element('input',{name:'note',value:'Bonjour été'}),bouton]);
dispatch(form,'submit',{submitter:bouton});await pause();
console.log(JSON.stringify(resume()));
''')
    requete, = resultat
    assert requete['headers'] == {'Content-Type': 'text/plain'}
    assert 'note=Bonjour été\r\n' in requete['body']
    assert requete['body'].count('action=envoyer\r\n') == 1

@pytest.mark.parametrize('attributs,bouton', [
    ({'method': 'post', 'action': 'https://externe.test/formulaire'}, {}),
    ({'method': 'post', 'action': '/export-csv'}, {}),
    ({'method': 'post', 'action': '/flux', 'target': '_blank'}, {}),
    ({'method': 'post', 'action': '/flux'}, {'formtarget': '_blank'}),
    ({'method': 'dialog', 'action': '/flux'}, {}),
])
def test_formulaires_hors_cadre_restent_natifs(attributs, bouton):
    resultat = _enfant('const attributs=' + json.dumps(attributs)
                       + ';const attrsBouton=' + json.dumps(bouton) + r''';
const bouton=element('button',attrsBouton);
const form=new HTMLFormElement(attributs,[bouton]);
const event=dispatch(form,'submit',{submitter:bouton});await pause();
console.log(JSON.stringify({prevented:event.defaultPrevented,requetes:resume()}));
''')
    assert resultat == {'prevented': False, 'requetes': []}

def test_lien_query_only_utilise_url_document_et_contexte_dans_about_blank():
    resultat = _enfant(r'''
const event=dispatch(element('a',{href:'?mois=2026-09'}),'click');
await pause();
console.log(JSON.stringify({prevented:event.defaultPrevented,requetes:resume(),messages}));
''')
    assert resultat['prevented'] is True
    requete, = resultat['requetes']
    url = urlsplit(requete['url'])
    assert url.netloc == 'local.test' and url.path == '/flux/generer'
    assert parse_qs(url.query) == {
        'mois': ['2026-09'], 'carte_interne': ['1'],
        'origine': ['carte'], 'carte_noeud': ['bien:B'],
    }
    assert requete['historique'] is True and requete['method'] == 'GET'
    assert all(message['origin'] == 'http://local.test' for message in resultat['messages'])

def test_formulaire_get_remplace_query_et_garde_valeurs_multiples():
    resultat = _enfant(r'''
const bouton=element('button',{name:'chercher',value:'oui'});
const form=new HTMLFormElement({method:'get',action:'?ancien=obsolete'},[
  element('input',{name:'filtre',value:'A'}),element('input',{name:'filtre',value:'B'}),bouton]);
dispatch(form,'submit',{submitter:bouton});await pause();
console.log(JSON.stringify(resume()));
''')
    requete, = resultat
    query = parse_qs(urlsplit(requete['url']).query)
    assert urlsplit(requete['url']).path == '/flux/generer'
    assert 'ancien' not in query
    assert query['filtre'] == ['A', 'B'] and query['chercher'] == ['oui']
    assert query['carte_interne'] == ['1']
    assert requete['body'] is None and requete['historique'] is True

@pytest.mark.parametrize('attributs', [
    {'href': 'https://externe.test/fiche'},
    {'href': '/documents/D/telecharger'},
    {'href': '/fichier.pdf'},
    {'href': '/flux', 'target': '_blank'},
    {'href': '/flux', 'download': ''},
])
def test_liens_hors_transport_gardent_geste_natif(attributs):
    resultat = _enfant('const lien=element("a",' + json.dumps(attributs) + r''');
const event=dispatch(lien,'click');await pause();
console.log(JSON.stringify({prevented:event.defaultPrevented,requetes:resume()}));
''')
    assert resultat == {'prevented': False, 'requetes': []}

def test_ancre_locale_execute_handler_puis_defile_sans_navigation_ni_perte_saisie():
    resultat = _enfant(r'''
let appels=0,defile=0;
const section=element('section',{id:'section-proposer-auto'});
section.scrollIntoView=()=>{defile++;};
document.body.appendChild(section);
const champ=element('input',{value:'Saisie en cours'});
const lien=element('a',{href:'#section-proposer-auto'});
lien.addEventListener('click',()=>{appels++;});
const event=dispatch(lien,'click');await pause();
console.log(JSON.stringify({prevented:event.defaultPrevented,appels,defile,valeur:champ.value,requetes:resume()}));
''')
    assert resultat == {'prevented': True, 'appels': 1, 'defile': 1,
                        'valeur': 'Saisie en cours', 'requetes': []}

@pytest.mark.parametrize('type_event,options', [('click', {'ctrlKey': True}), ('auxclick', {'button': 1})])
def test_nouvel_onglet_redevient_page_ordinaire(type_event, options):
    resultat = _enfant('const options=' + json.dumps(options) + ';const type=' + json.dumps(type_event) + r''';
const lien=element('a',{href:'/biens/B/modifier?carte_interne=1&carte_actualiser=1&onglet=baux'});
const event=dispatch(lien,type,options);await pause();
console.log(JSON.stringify({prevented:event.defaultPrevented,url:lien.href,requetes:resume()}));
''')
    assert not resultat['prevented'] and not resultat['requetes']
    assert parse_qs(urlsplit(resultat['url']).query) == {'onglet': ['baux']}

def test_recharger_fiche_demande_actualisation_au_parent():
    resultat = _enfant(r'''
window.carteInterneRecharger();await pause();
console.log(JSON.stringify(resume()));
''')
    requete, = resultat
    assert urlsplit(requete['url']).path == '/flux/generer'
    assert requete['actualiser'] is True and requete['method'] == 'GET'
    assert requete['historique'] is False

def _fonctions_parent(noms):
    noms = list(noms)
    if {'chargerFicheInterne', 'rafraichirCarte'}.intersection(noms) and 'restaurerFragmentTransporte' not in noms:
        noms.append('restaurerFragmentTransporte')
    source = (APP_DIR / 'static/js/cartographie_patrimoine.js').read_text(encoding='utf-8')

    fonctions = ["let positionHistorique=0,navigationAutorisee=false,restaurationHistorique=false,navigationHistoriqueFiche=null,tailleFicheObserver=null; const decisionsGesteCarte=new WeakMap(); const navigationExplorateur=null;"]
    for dependance in ('etatSaisieFiche', 'autoriserDepartFiche', 'restaurerHistoriqueFiche', 'ecrireHistorique', 'actualiserRubrique'):
        if dependance not in noms:
            noms.append(dependance)
    for nom in noms:
        match = re.search(r'^( +)(?:async )?function ' + nom + r'\(', source, re.M)
        assert match, nom
        fin = re.search(r'^' + match.group(1) + r'}', source[match.end():], re.M)
        fonctions.append(source[match.start():match.end() + fin.end()])
    return '\n'.join(fonctions)

@pytest.mark.parametrize('modifiee,en_cours,accord,attendu', [
    (False, False, False, True), (True, False, False, False),
    (True, False, True, True), (False, True, True, False),
])
def test_garde_parent_extraite_respecte_etat_enfant(modifiee, en_cours, accord, attendu):
    config = json.dumps({'modifiee': modifiee, 'enCours': en_cours, 'revision': 'revision-fictive', 'accord': accord})
    resultat = _node('const config=' + config + r''';
const ignore={name:'formulaire sauvegardé'},appels=[],alertes=[];
let confirmations=0,soumissionFicheEnCours=false;
const ficheInterne={contentWindow:{carteInterneEtatSaisie(formulaire){
 appels.push(formulaire===ignore);return {modifiee:config.modifiee,enCours:config.enCours,revision:config.revision};
}}};
const window={confirm(){confirmations++;return config.accord;}};
function afficherErreurFiche(erreur){alertes.push(erreur.messageSaisie);}
''' + _fonctions_parent([]) + r'''
const etat=etatSaisieFiche(ignore),autorise=autoriserDepartFiche(null,ignore);
console.log(JSON.stringify({etat,autorise,appels,confirmations,alertes}));
''')
    assert resultat['etat'] == {'modifiee': modifiee, 'enCours': en_cours, 'revision': 'revision-fictive'}
    assert resultat['autorise'] is attendu
    assert resultat['appels'] == [True, True]
    assert resultat['confirmations'] == (1 if modifiee and not en_cours else 0)
    assert len(resultat['alertes']) == (1 if en_cours else 0)

def test_garde_parent_extraite_reconsulte_apres_revision_du_meme_geste():
    resultat = _node(r'''
let revision='avant',confirmations=0,soumissionFicheEnCours=false;
const ficheInterne={contentWindow:{carteInterneEtatSaisie(){return {modifiee:true,enCours:false,revision};}}};
const window={confirm(){confirmations++;return true;}};
function afficherErreurFiche(){throw new Error('Aucune erreur attendue');}
''' + _fonctions_parent([]) + r'''
const geste={isTrusted:true,eventPhase:2};
const accords=[autoriserDepartFiche(geste),autoriserDepartFiche(geste)];
revision='apres';accords.push(autoriserDepartFiche(geste));
console.log(JSON.stringify({accords,confirmations}));
''')
    assert resultat == {'accords': [True, True, True], 'confirmations': 2}

@pytest.mark.parametrize('succes,depuis_detail', [(False, False), (True, False), (True, True)],
                         ids=['refus-meme-formulaire', 'succes-retour-detail', 'mandat-depuis-detail'])
def test_historique_parent_tiers_conserve_modifier_avant_resultat(succes, depuis_detail):
    script = r'''
const origine='http://local.test', source={};
const location={origin:origine,href:origine+'/cartographie-patrimoine#carte=source'};
const selectedEl={},detailContainerInline={querySelector:()=>null};
let requeteFiche=0,soumissionFicheEnCours=false,carteDoitActualiser=false,ficheInterneUrl=null,navigationFicheApresPost=null;
const ficheInterne={contentWindow:source};
const pile=[];let indice=-1,affichage='';
const history={
 pushState(etat){pile.splice(++indice);pile.push(etat);},
 replaceState(etat){pile[indice]=etat;},
 back(){indice--;return pile[indice];}
};
const urlFicheDansCarte=url=>url;
function afficherDocumentFiche(html,url){affichage=url;ficheInterneUrl=url;}
function rafraichirCarte(){throw new Error('Pas de retour carte pour ce tiers');}
const reponses=[];
async function fetch(url,options){
 const reponse=reponses.shift()||{url};
 return {ok:true,status:200,url:reponse.url||url,redirected:!!reponse.redirected,
  headers:{get:nom=>nom==='Content-Type'?'text/html':''},
  async text(){return '<form>Valeurs conservées</form>';}};
}
''' + _fonctions_parent(['chargerFicheInterne', 'recevoirNavigationFiche', 'urlEcranFiche']) + r'''
(async()=>{
 async function navigation(url,options={},ajouter=true){
  await chargerFicheInterne(url,options,ajouter);
  recevoirNavigationFiche({origin:origine,source,data:{type:'carte-interne-navigation',url:affichage}});
 }
 await navigation(origine+'/gestionnaires/G');
 if(!DEPUIS_DETAIL) await navigation(origine+'/gestionnaires/G/modifier');
 reponses.push(SUCCES ? {url:origine+'/gestionnaires/G?carte_actualiser=1',redirected:true}
                      : {url:origine+'/gestionnaires/G/modifier'});
 await navigation(origine+(DEPUIS_DETAIL?'/biens/B/gestionnaires/lier':'/gestionnaires/G/modifier'),{method:'POST'},false);
 const avant=JSON.parse(JSON.stringify(pile));
 const precedent=indice>0?history.back():null;
 if(precedent) await navigation(precedent.carteFiche,{},false);
 else affichage=null;
 console.log(JSON.stringify({avant,precedent:affichage,taille:pile.length,dirty:carteDoitActualiser}));
})();
'''.replace('SUCCES', 'true' if succes else 'false').replace('DEPUIS_DETAIL', 'true' if depuis_detail else 'false')
    resultat = _node(script)
    chemins = [urlsplit(etat['carteFiche']).path for etat in resultat['avant']]
    attendu = ['/gestionnaires/G'] if depuis_detail else ['/gestionnaires/G', '/gestionnaires/G/modifier']
    if succes and not depuis_detail:
        attendu.append('/gestionnaires/G')
    assert chemins == attendu
    if depuis_detail:
        assert resultat['precedent'] is None
    else:
        assert urlsplit(resultat['precedent']).path == ('/gestionnaires/G/modifier' if succes else '/gestionnaires/G')
    assert resultat['taille'] == len(attendu)
    assert resultat['dirty'] is True

def test_retour_rapide_vers_fiche_visible_invalide_get_precedent_tardif():
    script = r'''
const location={origin:'http://local.test',href:'http://local.test/cartographie-patrimoine'};
let ficheInterneUrl='http://local.test/B',requeteFiche=0,soumissionFicheEnCours=false,carteDoitActualiser=false,navigationFicheApresPost=null;
const selectedEl={},ficheInterne={},detailContainerInline={querySelector:()=>null};
const urlFicheDansCarte=url=>url;
let finir,affichage='B';
function afficherErreurFiche(){throw new Error('Erreur inattendue');}
function afficherDocumentFiche(html,url){affichage=url;}
function rafraichirCarte(){throw new Error('Pas de modification');}
const history={pushState(){throw new Error('La restauration ne crée pas de cran');}};
function fetch(){return new Promise(resolve=>{finir=resolve;});}
''' + _fonctions_parent(['ouvrirFicheInterne', 'chargerFicheInterne', 'urlEcranFiche']) + r'''
(async()=>{
 ouvrirFicheInterne('http://local.test/A',false);
 ouvrirFicheInterne('http://local.test/B',false);
 finir({ok:true,status:200,url:'http://local.test/A',headers:{get:()=> 'text/html'},text:async()=>'<p>A</p>'});
 await new Promise(setImmediate);
 console.log(JSON.stringify({affichage,requeteFiche}));
})();
'''
    assert _node(script) == {'affichage': 'B', 'requeteFiche': 2}

@pytest.mark.parametrize('geste', ['precedent', 'precedent-suivant', 'deux-precedents', 'fermeture'])
def test_post_en_vol_respecte_derniere_navigation_sans_double_envoi(geste):
    script = r'''
const origine='http://local.test';
const location={origin:origine,href:origine+'/cartographie-patrimoine#source'};
const pile=['/gestionnaires/H','/gestionnaires/G','/gestionnaires/G/modifier'];
let indice=2;
const history={
 pushState(etat){pile.splice(++indice);pile.push(new URL(etat.carteFiche).pathname);},
 replaceState(etat){pile[indice]=new URL(etat.carteFiche).pathname;}
};
let selectedEl={},requeteFiche=0,soumissionFicheEnCours=false,carteDoitActualiser=false,navigationFicheApresPost=null;
let ficheInterneUrl=origine+'/gestionnaires/G/modifier';
let ficheInterne={contentWindow:{note:'Saisie initiale'},remove(){}};
const fenetreInitiale=ficheInterne.contentWindow;
const detailContainerInline={parentNode:{},classList:{remove(){}},querySelector:s=>s==='.carto-fiche-erreur'?null:{}};
const detailGrid={},detailDestinations={},positionnerDetailInline=()=>{};
const urlFicheDansCarte=url=>url;
let finirPost,postTermine=false,postEnvoyes=0,rafraichissements=0;
const gets=[],affichages=[];
function afficherErreurFiche(erreur){if(!erreur.messageSaisie) throw erreur;}
function rafraichirCarte(){rafraichissements++;}
function afficherDocumentFiche(html,url){
 affichages.push({html,url});
 ficheInterneUrl=url;
 ficheInterne={contentWindow:{note:html},remove(){}};
 queueMicrotask(()=>recevoirNavigationFiche({origin:origine,source:ficheInterne.contentWindow,data:{type:'carte-interne-navigation',url}}));
}
async function fetch(url,options){
 if(options.method==='POST'){
  postEnvoyes++;
  return new Promise(resolve=>{finirPost=()=>{
   postTermine=true;
   resolve({ok:true,status:200,url:origine+'/gestionnaires/G?carte_actualiser=1',redirected:true,
    headers:{get:()=> 'text/html'},text:async()=>'<p>Réponse POST tardive interdite</p>'});
  };});
 }
 if(!postTermine) throw new Error('La lecture doit attendre la fin réelle du POST');
 gets.push(new URL(url).pathname);
 return {ok:true,status:200,url,headers:{get:()=> 'text/html'},text:async()=>'<p>Données relues après écriture</p>'};
}
''' + _fonctions_parent(['ouvrirFicheInterne', 'chargerFicheInterne', 'fermerFicheInterne',
                        'recevoirNavigationFiche', 'urlEcranFiche']) + r'''
(async()=>{
 const post=chargerFicheInterne(ficheInterneUrl,{method:'POST'},false);
 ouvrirFicheInterne(origine+pile[indice-1],false);
 if(GESTE==='precedent-suivant'){
  ouvrirFicheInterne(origine+pile[indice],false);
 } else if(GESTE==='deux-precedents'){
  ouvrirFicheInterne(origine+pile[indice-1],false);
 } else if(GESTE==='fermeture'){
  fermerFicheInterne();
 }
 await chargerFicheInterne(origine+'/gestionnaires/G/modifier',{method:'POST'},false);
 const avantFin={postEnvoyes,gets:gets.slice()};
 finirPost();await post;await new Promise(setImmediate);
 console.log(JSON.stringify({avantFin,postEnvoyes,gets,affichages,pile,indice,rafraichissements,
  verrou:soumissionFicheEnCours,attente:navigationFicheApresPost,dirty:carteDoitActualiser,
  memeFenetre:!!ficheInterne&&ficheInterne.contentWindow===fenetreInitiale,note:ficheInterne?.contentWindow.note||null}));
})();
'''.replace('GESTE', json.dumps(geste))
    resultat = _node(script)
    assert resultat['avantFin'] == {'postEnvoyes': 1, 'gets': []}
    assert resultat['postEnvoyes'] == 1

    assert resultat['pile'] == ['/gestionnaires/H', '/gestionnaires/G', '/gestionnaires/G/modifier', '/gestionnaires/G']
    assert resultat['verrou'] is False and resultat['attente'] is None
    assert resultat['dirty'] is True
    assert resultat['gets'] == [] and len(resultat['affichages']) == 1
    assert resultat['note'] == '<p>Réponse POST tardive interdite</p>'
    assert resultat['rafraichissements'] == 0

def test_comparaison_ecran_ignore_contexte_mais_garde_filtres_et_section():
    script = "const location={href:'http://local.test/carte'};" + _fonctions_parent(['urlEcranFiche']) + """
console.log(JSON.stringify([
 urlEcranFiche('/gestionnaires/G?carte_actualiser=1&carte_interne=1&origine=carte'),
 urlEcranFiche('/gestionnaires/G'),
 urlEcranFiche('/gestionnaires/G?statut=actif#mandats')
]));
"""
    resultat = _node(script)
    assert resultat[0] == resultat[1] == 'http://local.test/gestionnaires/G'
    assert resultat[2] == 'http://local.test/gestionnaires/G?statut=actif#mandats'

@pytest.mark.parametrize('statut', [400, 500])
def test_refus_http_garde_document_saisi_et_libere_soumission(statut):
    script = r'''
const location={origin:'http://local.test',href:'http://local.test/cartographie-patrimoine'};
const brouillon={notes:'Valeurs non enregistrées'},ficheInterne={contentWindow:{brouillon}};
const memeFenetre=ficheInterne.contentWindow,selectedEl={},detailContainerInline={querySelector:()=>null};
let ficheInterneUrl='http://local.test/biens/B/modifier',requeteFiche=0,soumissionFicheEnCours=false,carteDoitActualiser=false,navigationFicheApresPost=null;
let appels=0;
async function fetch(){appels++;return {ok:false,status:STATUT,url:ficheInterneUrl,headers:{get:()=> 'text/html'}};}
function afficherDocumentFiche(){throw new Error('Le refus ne doit pas remplacer le brouillon');}
'''.replace('STATUT', str(statut)) + _fonctions_parent(['chargerFicheInterne']) + r'''
(async()=>{
 const refus=[];
 for(let i=0;i<2;i++){
  try{await chargerFicheInterne(ficheInterneUrl,{method:'POST'},false);}
  catch(erreur){refus.push(erreur.statut);}
 }
 console.log(JSON.stringify({refus,appels,soumissionFicheEnCours,memeFenetre:ficheInterne.contentWindow===memeFenetre,brouillon}));
})();
'''
    resultat = _node(script)
    assert resultat == {'refus': [statut, statut], 'appels': 2, 'soumissionFicheEnCours': False,
                        'memeFenetre': True, 'brouillon': {'notes': 'Valeurs non enregistrées'}}

def test_redimensionnement_conserve_instance_cadre_saisie_et_historique():
    source = (APP_DIR / 'static/js/cartographie_patrimoine.js').read_text(encoding='utf-8')
    resize = re.search(r'window.addEventListener\("resize", function \(\) \{.*?\n    \}\);', source, re.S).group()
    script = r'''
let listener,positions=0,fermetures=0,historiques=0;
const window={addEventListener:(type,fn)=>{listener=fn;}};
const ficheInterne={contentWindow:{note:'Saisie conservée'}},avant=ficheInterne.contentWindow,selectedEl={};
const positionnerDetailInline=()=>{positions++;};
const fermerDetailInline=()=>{fermetures++;};
const ecrireHashApresFermeture=()=>{historiques++;};
''' + resize + r'''
listener();
console.log(JSON.stringify({positions,fermetures,historiques,meme:ficheInterne.contentWindow===avant,note:ficheInterne.contentWindow.note}));
'''
    assert _node(script) == {'positions': 1, 'fermetures': 0, 'historiques': 0,
                             'meme': True, 'note': 'Saisie conservée'}

def test_fragment_url_finale_defile_apres_chargement_sans_navigation():
    source = (APP_DIR / 'static/js/carte_interne.js').read_text(encoding='utf-8')
    dom = _DOM_ENFANT.replace("carte_noeud=bien%3AB';", "carte_noeud=bien%3AB#accordion-gestionnaire';")
    avant = """
let defile=0;
const section=element('section',{id:'accordion-gestionnaire'});
section.scrollIntoView=()=>{defile++;};
document.body.appendChild(section);
"""
    resultat = _node(dom + avant + source + "\nconsole.log(JSON.stringify({defile,requetes:resume()}));")
    assert resultat == {'defile': 1, 'requetes': []}

@pytest.mark.parametrize('nouvelle_fiche', [False, True])
def test_fermeture_actualise_apres_destination_finale_sauf_nouvelle_fiche(nouvelle_fiche):
    script = r'''
const appels=[], microtaches=[];
const queueMicrotask=fn=>microtaches.push(fn);
const location={href:'http://local.test/cartographie-patrimoine#noeud=bien:B',reload(){appels.push('reload');}};
const history={replaceState:(etat,titre,url)=>appels.push({etat,url})};
const window={scrollY:345},champRecherche={value:'Recherche conservée'};
const detailContainerInline={parentNode:{},classList:{remove(){}},querySelector(){return {};}};
const detailGrid={},detailDestinations={},selectedEl={};
const positionnerDetailInline=()=>{};
let soumissionFicheEnCours=false,requeteFiche=0,carteDoitActualiser=true,ficheInterneUrl='/ancienne',navigationFicheApresPost=null;
let ficheInterne={remove(){}},selection='B';
const etatNavigationCarte=()=>({noeud:selection});
const hashPourEtatCarte=etat=>'#noeud=bien:'+etat.noeud;
''' + _fonctions_parent(['fermerFicheInterne', 'rafraichirCarte']) + r'''
fermerFicheInterne();
const immediat=appels.slice();
selection='C';
if (NOUVELLE_FICHE) ficheInterne={remove(){}};
microtaches.forEach(fn=>fn());
console.log(JSON.stringify({immediat,appels,carteDoitActualiser}));
'''.replace('NOUVELLE_FICHE', json.dumps(nouvelle_fiche))
    resultat = _node(script)
    assert resultat['immediat'] == []
    if nouvelle_fiche:
        assert resultat['appels'] == [] and resultat['carteDoitActualiser'] is True
    else:
        assert resultat['appels'] == [
            {'etat': {'rechercheCarte': 'Recherche conservée', 'positionCarte': 345, 'cartePosition': 0},
             'url': 'http://local.test/cartographie-patrimoine#noeud=bien:C'},
            'reload',
        ]
        assert resultat['carteDoitActualiser'] is False

def test_html_suivant_utilise_fenetre_neuve_et_url_base_sans_navigation_enfant():
    script = r'''
const frames=[],retour={};
const document={createElement(tag){
  if(tag!=='iframe') throw new Error('Seul un nouveau cadre est attendu');
  const ecritures=[];
  const frame={addEventListener(){},remove(){this.removed=true;},contentWindow:{document:{
    open(){ecritures.push('open');},write(html){ecritures.push(html);},close(){ecritures.push('close');}
  }},ecritures};
  Object.defineProperty(frame,'src',{set(){throw new Error('Navigation native enfant interdite');}});
  Object.defineProperty(frame,'srcdoc',{set(){throw new Error('Navigation srcdoc interdite');}});
  frames.push(frame);return frame;
}};
const detailContainerInline={classList:{add(){}},querySelector(){return retour;},appendChild(){}};
const detailGrid={},detailDestinations={},selectedEl={};
const positionnerDetailInline=()=>{};
const escapeHtml=s=>s.replaceAll('&','&amp;').replaceAll('"','&quot;');
let ficheInterne=null,ficheInterneUrl=null;
''' + _fonctions_parent(['afficherDocumentFiche']) + r'''
afficherDocumentFiche('<html><head><title>A</title></head><body>A</body></html>','http://local.test/A?x=1&y=2');
const premiereFenetre=ficheInterne.contentWindow;
afficherDocumentFiche('<html><head><title>B</title></head><body>B</body></html>','http://local.test/B');
console.log(JSON.stringify({neuve:ficheInterne.contentWindow!==premiereFenetre,
  premiereRetiree:frames[0].removed,derniereUrl:ficheInterneUrl,ecritures:frames.map(f=>f.ecritures)}));
'''
    resultat = _node(script)
    assert resultat['neuve'] is True and resultat['premiereRetiree'] is True
    assert resultat['derniereUrl'] == 'http://local.test/B'
    for ecriture in resultat['ecritures']:
        assert ecriture[0] == 'open' and ecriture[2] == 'close'
    assert '<head><base href="http://local.test/A?x=1&amp;y=2">' in resultat['ecritures'][0][1]
    assert '<head><base href="http://local.test/B">' in resultat['ecritures'][1][1]

def test_post_tiers_renomme_sans_quitter_fiche_et_propage_actualisation(
        app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed_modes(db_test)
    with sqlite3.connect(db_test) as conn:
        conn.execute(
            "INSERT INTO gestionnaires(id_gestionnaire,nom,statut) VALUES (?,?,?)",
            ('TRANSPORT-G', 'Gestionnaire avant transport', 'Actif'),
        )
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    url = '/gestionnaires/TRANSPORT-G/modifier'
    page = app_test.get(url, query_string={**contexte(), 'carte_interne': '1'})
    assert page.status_code == 200
    data = form(page.get_data(as_text=True), 'nom')['data']
    assert data['csrf_token']
    data['nom'] = 'Gestionnaire après transport'
    response = app_test.post(url, data=data)
    assert response.status_code == 302
    assert urlsplit(response.location).path == '/gestionnaires/TRANSPORT-G'
    params = parse_qs(urlsplit(response.location).query)
    assert params['carte_interne'] == ['1']
    assert params['carte_actualiser'] == ['1']
    assert json.loads(params['carte_etat'][0]) == json.loads(data['carte_etat'])
    fiche = app_test.get(response.location)
    assert fiche.status_code == 200
    html = fiche.get_data(as_text=True)
    assert 'Gestionnaire après transport' in html
    assert 'layout-carte-interne' in html
    with sqlite3.connect(db_test) as conn:
        assert conn.execute(
            "SELECT nom FROM gestionnaires WHERE id_gestionnaire=?", ('TRANSPORT-G',)
        ).fetchone() == ('Gestionnaire après transport',)
