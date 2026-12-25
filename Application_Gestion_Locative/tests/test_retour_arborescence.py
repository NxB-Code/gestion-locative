"""Documentation retirée de la version publique."""
import json
from pathlib import Path

import pytest

from tests.test_correction_arborescence_ab_v2 import _fonctions_js, _node

APP_DIR = Path(__file__).resolve().parent.parent

def test_ecriture_noeud_ajoute_un_cran_et_efface_etat_fiche():
    script = """
let etatCarteDisponible=false, etatUrlApplique=null;
const location={hash:'#ancien',pathname:'/cartographie-patrimoine',search:'?id_societe=S'};
const appels=[];
const history={pushState:(etat,titre,url)=>{appels.push({etat,url});location.hash=new URL(url,'http://local.test').hash;}};
""" + _fonctions_js(['ecrireHashProgramme']) + """
ecrireHashProgramme('#noeud=bien:B');
ecrireHashProgramme('#noeud=bien:B');
ecrireHashProgramme('#societe=S');
console.log(JSON.stringify({appels,etatUrlApplique}));
"""
    resultat = _node(script)
    assert resultat == {'appels': [
        {'etat': {'cartePosition': 1}, 'url': '/cartographie-patrimoine?id_societe=S#noeud=bien:B'},
        {'etat': {'cartePosition': 2}, 'url': '/cartographie-patrimoine?id_societe=S#societe=S'},
    ], 'etatUrlApplique': '#societe=S'}

@pytest.mark.parametrize('url,interne', [
    ('/biens/B/modifier', True),
    ('http://local.test/locataires/L/modifier?onglet=bail', True),
    ('https://externe.test/biens/B/modifier', False),
    ('javascript:alert(1)', False),
    ('//externe.test/fiche', False),
    ('/cartographie-patrimoine#noeud=bien:B', False),
])
def test_fiche_limitee_meme_origine_et_contexte_conserve(url, interne):
    script = """
const location={origin:'http://local.test',href:'http://local.test/cartographie-patrimoine'};
function etatNavigationCarte(){return {v:1,vue:'detenteur',alt:2,societe:'S',noeud:{type:'bien',id:'B'}};}
""" + _fonctions_js(['urlFicheDansCarte']) + "\nconsole.log(JSON.stringify(urlFicheDansCarte(" + json.dumps(url) + ")));"
    resultat = _node(script)
    if not interne:
        assert resultat is None
    else:
        from urllib.parse import parse_qs, urlsplit
        params = parse_qs(urlsplit(resultat).query)
        assert params['carte_interne'] == ['1']
        assert params['origine'] == ['carte']
        assert json.loads(params['carte_etat'][0])['noeud'] == {'type': 'bien', 'id': 'B'}
        assert json.loads(params['carte_etat'][0])['vue'] == 'detenteur'

@pytest.mark.parametrize('chemin,attendu', [
    ('/biens/B/modifier', True),
    ('/locataires/L/baux', True),
    ('/flux/export-csv', False),
    ('/documents/D/telecharger', False),
    ('/quittances/L/pdf', False),
    ('/document.pdf', False),
])
def test_liens_formulaires_internes_mais_exports_normaux(chemin, attendu):
    script = """
const location={origin:'http://local.test',href:'http://local.test/cartographie-patrimoine'};
function etatNavigationCarte(){return {v:1,vue:'societe',alt:2,societe:'S',noeud:{type:'bien',id:'B'}};}
const ouvertures=[];let empeche=false;
function ouvrirFicheInterne(url,historique){ouvertures.push({url,historique});}
const lien={href:CHEMIN,target:'',hasAttribute:()=>false,closest:()=>true};
""" .replace('CHEMIN', json.dumps(chemin)) + _fonctions_js(['urlFicheDansCarte', 'ouvrirLienDansCarte']) + """
ouvrirLienDansCarte({button:0,target:{closest:()=>lien},preventDefault(){empeche=true;}});
console.log(JSON.stringify({empeche,ouvertures}));
"""
    resultat = _node(script)
    assert resultat['empeche'] is attendu
    assert len(resultat['ouvertures']) == int(attendu)
    if attendu:
        assert resultat['ouvertures'][0]['historique'] is True

def test_destinations_locataire_a3_preservees_sans_modifier_payload():
    bien = {'destinations': [{'libelle': 'Flux', 'url': '/flux'}],
            'locataire_actif': {'destinations': [
                {'libelle': titre, 'url': '/' + str(i)}
                for i, titre in enumerate(['Bail', 'Baux', 'Quittances', 'Saisir un paiement',
                                           'Régulariser les charges', 'Régularisations (tous dossiers)',
                                           'Ouvrir la fiche locataire', 'Flux'])
            ]}}
    resultat = _node('const bien=' + json.dumps(bien) + ';' +
                     _fonctions_js(['destinationsBienAvecLocataire']) +
                     "console.log(JSON.stringify({destinations:destinationsBienAvecLocataire(bien),bien}));")
    assert resultat['bien'] == bien
    assert len(resultat['destinations']) == 8
    assert [d['libelle'] for d in resultat['destinations']].count('Flux') == 1

def test_messages_cadre_verifient_origine_et_source_avant_navigation():
    script = """
const location={origin:'http://local.test',href:'http://local.test/cartographie-patrimoine',reload(){appels.push('reload');}};
const appels=[], source={};
const ficheInterne={contentWindow:source}, champRecherche={value:'Recherche conservée'};
let ficheInterneUrl=null,carteDoitActualiser=true;
const window={scrollY:345};
const history={replaceState:(etat,titre,url)=>appels.push({etat,url}),pushState:(etat,titre,url)=>appels.push({etat,url})};
function urlFicheDansCarte(url){return url;}
""" + _fonctions_js(['recevoirNavigationFiche', 'rafraichirCarte', 'restaurerFragmentTransporte']) + """
const data={type:'carte-interne-retour',url:'http://local.test/cartographie-patrimoine#noeud=bien:B'};
recevoirNavigationFiche({origin:'https://externe.test',source,data});
recevoirNavigationFiche({origin:location.origin,source:{},data});
recevoirNavigationFiche({origin:location.origin,source,data:{...data,url:'https://externe.test/'}});
const avant=appels.length;
recevoirNavigationFiche({origin:location.origin,source,data});
console.log(JSON.stringify({avant,appels}));
"""
    resultat = _node(script)
    assert resultat['avant'] == 0
    assert resultat['appels'] == [
        {'etat': {'rechercheCarte': 'Recherche conservée', 'positionCarte': 345, 'cartePosition': 1},
         'url': 'http://local.test/cartographie-patrimoine#noeud=bien:B'},
        'reload',
    ]

def test_retour_visible_et_formulaires_dans_panneau_historique():
    js = (APP_DIR / 'static/js/cartographie_patrimoine.js').read_text(encoding='utf-8')
    assert 'Retour à l’arborescence' in js
    assert 'Retour à la synthèse' in js
    assert 'detailContainerInline.appendChild(ficheInterne)' in js
    assert 'ficheInterne.title = "Fiche complète — consultation et modification"' in js
    assert 'activerAltitude(3)' not in js

def test_recherche_restauree_ne_change_pas_lentille_ni_noeud():
    script = """
const champRecherche={value:'bien'},filtreRechercheActif='tous',messageRecherche={};
const viewSociete={querySelectorAll:()=>[]},viewIntermediaire={hidden:false},viewDetenteur={hidden:true};
const indexRechercheCarte=[{type:'bien',id:'B',idSociete:'AUTRE',texte:'bien',statut:'occupe'}];
const bienById=new Map(),societeDeployeeId='SOURCE',modeDetail='inline';
const appels=[];
function normaliserTexte(v){return v;}
function noeudPasseLeFiltre(){return true;}
function elementIndexRecherche(){return null;}
function activerVue(v){appels.push(['vue',v]);}
function deployerSociete(v){appels.push(['societe',v]);}
function ecrireHashApresFermeture(){appels.push(['hash']);}
""" + _fonctions_js(['appliquerRechercheEtFiltreCarte']) + """
appliquerRechercheEtFiltreCarte(true);
const restauration=appels.slice();
appliquerRechercheEtFiltreCarte();
console.log(JSON.stringify({restauration,appels}));
"""
    resultat = _node(script)
    assert resultat['restauration'] == []
    assert resultat['appels'] == [['vue','societe'],['societe','AUTRE'],['hash']]
