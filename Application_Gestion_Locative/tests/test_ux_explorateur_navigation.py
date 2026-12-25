"""Documentation retirée de la version publique."""
import json
from pathlib import Path
import shutil
import subprocess

SOURCE = Path(__file__).resolve().parents[1] / 'static/js/cartographie_patrimoine.js'

def fonction(nom):
    source = SOURCE.read_text(encoding='utf-8')
    debut = source.index(f'  function {nom}(')
    ouverture = source.index('{', debut)
    profondeur = 1
    fin = ouverture + 1
    while profondeur:
        profondeur += (source[fin] == '{') - (source[fin] == '}')
        fin += 1
    return source[debut:fin]

def node(script):
    resultat = subprocess.run([shutil.which('node'), '-e', script], capture_output=True, text=True, check=True)
    return json.loads(resultat.stdout)

def test_rubrique_suit_route_reelle_document_flux_et_locataire():
    script = "const location={href:'http://local.test/cartographie-patrimoine'};" + fonction('rubriqueDestination')
    script += "console.log(JSON.stringify(['/flux/F/modifier','/biens/B/checklist-documents','/documents/ajouter','/locataires/L/modifier','/depenses'].map(u=>rubriqueDestination(u))));"
    assert node(script) == ['loyers', 'documents', 'documents', 'bail', 'autres']

def test_repositionnement_lateral_ne_deplace_pas_instance_ni_mesure_graphe():
    script = """
const racineCarte={style:{minHeight:'900px'},classList:{contains:()=>true},appendChild:()=>{throw Error('iframe déplacée');}};
const detailContainerInline={parentNode:racineCarte,style:{top:'20px',left:'10px'}};
const videExplorateur={hidden:false};
""" + fonction('positionnerDetailInline')
    script += "positionnerDetailInline({}); console.log(JSON.stringify({style:detailContainerInline.style,vide:videExplorateur.hidden}));"
    assert node(script) == {'style': {'top': '', 'left': ''}, 'vide': True}

def test_theme_parent_applique_au_document_vivant_sans_rechargement():
    script = """
const valeurs={};
const document={documentElement:{getAttribute:()=> 'dark'}};
const docVivant={documentElement:{setAttribute:(nom,valeur)=>valeurs[nom]=valeur}};
const ficheInterne={contentDocument:docVivant};
""" + fonction('synchroniserThemeFiche')
    script += "synchroniserThemeFiche(); console.log(JSON.stringify({valeurs,memeDocument:ficheInterne.contentDocument===docVivant}));"
    assert node(script) == {'valeurs': {'data-theme': 'dark', 'data-bs-theme': 'dark'}, 'memeDocument': True}

def test_explorateur_montre_toutes_societes_et_graphe_garde_son_deploiement():
    script = """
let lateral=true,societeDeployeeId=null;
const racineCarte={classList:{contains:()=>lateral}};
const societes=['A','B'].map(id=>({hidden:true,getAttribute:()=>id}));
const orgsWrap={querySelectorAll:()=>societes},pillsWrap={querySelectorAll:()=>[]};
const filSocieteEl=null,modeDetail='panel';
""" + fonction('deployerSociete')
    script += "deployerSociete('B');const explorer=societes.map(s=>s.hidden);lateral=false;deployerSociete('B');console.log(JSON.stringify({explorer,graphe:societes.map(s=>s.hidden),selection:societeDeployeeId}));"
    assert node(script) == {'explorer': [False, False], 'graphe': [True, False], 'selection': 'B'}

def test_arrivee_recale_le_debut_sans_modifier_document_ou_saisie():
    script = """
const defilements=[];
const window={innerHeight:700,scrollY:300,scrollTo:options=>defilements.push(options)};
let haut=-100,modifiee=false,enCours=false;
const etatSaisieFiche=()=>({modifiee,enCours});
const racineCarte={classList:{contains:()=>true}};
const detailContainerInline={getBoundingClientRect:()=>({top:haut})};
const selectedEl={};
const documentVivant={activeElement:null};
const ficheInterne={isConnected:true,contentDocument:documentVivant,getBoundingClientRect:()=>({top:haut+120})};
""" + fonction('mettreDebutFicheEnVue')
    script += """
mettreDebutFicheEnVue(ficheInterne,selectedEl);
modifiee=true;mettreDebutFicheEnVue(ficheInterne,selectedEl);
modifiee=false;enCours=true;mettreDebutFicheEnVue(ficheInterne,selectedEl);
enCours=false;mettreDebutFicheEnVue({},selectedEl);
mettreDebutFicheEnVue(ficheInterne,{});
documentVivant.activeElement={matches:()=>true};mettreDebutFicheEnVue(ficheInterne,selectedEl);
documentVivant.activeElement=null;haut=30;mettreDebutFicheEnVue(ficheInterne,selectedEl);
console.log(JSON.stringify({defilements,memeDocument:ficheInterne.contentDocument===documentVivant}));
"""
    assert node(script) == {'defilements': [{'top': 176, 'behavior': 'instant'}], 'memeDocument': True}
