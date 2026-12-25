"""Documentation retirée de la version publique."""
import json
import sqlite3
from urllib.parse import parse_qs, unquote, urlsplit, urlunsplit

import pytest

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_saisie_lot_b import CAS_POST, Formulaire, refs
from tests.test_transport_carte_interne import _fonctions_parent, _node

def _retour_apres_fetch(location, endpoint='/biens/ajouter'):
    morceaux = urlsplit(location)
    sans_fragment = urlunsplit(('', '', morceaux.path, morceaux.query, ''))
    script = r'''
const origine='http://localhost',location={origin:origine,href:origine+'/cartographie-patrimoine',reload(){recharges++;}};
const window={scrollY:123},champRecherche={value:'Recherche source'};
const selectedEl={},detailContainerInline={querySelector:()=>null},ficheInterne={contentWindow:{}};
let requeteFiche=0,soumissionFicheEnCours=false,carteDoitActualiser=false,navigationFicheApresPost=null;
const ficheInterneUrl=origine+ENDPOINT;
let recharges=0,affichage=null;const navigations=[];
const history={pushState:(etat,titre,url)=>navigations.push({etat,url}),replaceState:(etat,titre,url)=>navigations.push({etat,url})};
function afficherDocumentFiche(html,url){affichage=url;}
async function fetch(){return {ok:true,status:200,redirected:true,url:origine+FINALE,
 headers:{get:()=> 'text/html'},text:async()=>'<p>Fiche</p>'};}
'''.replace('ENDPOINT', json.dumps(endpoint)).replace('FINALE', json.dumps(sans_fragment))
    script += _fonctions_parent(['chargerFicheInterne', 'rafraichirCarte', 'urlEcranFiche'])
    script += r'''
(async()=>{
 await chargerFicheInterne(ficheInterneUrl,{method:'POST'},false);
 console.log(JSON.stringify({recharges,affichage,navigations}));
})();
'''
    return _node(script)

@pytest.mark.parametrize('cas', CAS_POST[1:3], ids=['bien-nouveau', 'locataire-nouveau'])
@pytest.mark.parametrize('mode', ['compose', 'ancien', 'classique'])
def test_creation_retourne_cible_creee_distincte_source_meme_apres_fetch(app_test, db_test, refs, monkeypatch, cas, mode):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    url, params, valeurs, table, cible = cas
    source = {'type': 'societe', 'id': 'ui_soc_complete'} if table == 'biens' else {'type': 'bien', 'id': 'B-VACANT'}
    contexte = {}
    if mode != 'classique':
        contexte = {'origine': 'carte', 'carte_interne': '1',
                    'carte_noeud': source['type'] + ':' + source['id']}
        if mode == 'compose':
            contexte['carte_etat'] = json.dumps({'v': 1, 'vue': 'societe', 'alt': 2,
                                               'societe': 'ui_soc_complete', 'noeud': source})
    page = app_test.get(url, query_string={**params, **contexte})
    assert page.status_code == 200
    formulaire = Formulaire(page.get_data(as_text=True))
    donnees = {cle: attr.get('value', '') for cle, attr in formulaire.inputs.items() if attr.get('type') == 'hidden'}
    assert donnees['csrf_token']
    reponse = app_test.post(url, data={**donnees, **valeurs})
    assert reponse.status_code == 302
    cle = 'id_bien' if table == 'biens' else 'id_locataire'
    with sqlite3.connect(db_test) as conn:
        assert conn.execute(f'SELECT {cle} FROM {table} WHERE {cle}=?', (valeurs[cle],)).fetchone() == (valeurs[cle],)
    retour = urlsplit(reponse.location)
    query = parse_qs(retour.query)
    if mode == 'classique':
        assert 'carte_retour_fragment' not in query and 'carte_interne' not in query
        return
    assert query['carte_retour_fragment'] == [retour.fragment]
    assert source['type'] + ':' + source['id'] != cible
    if mode == 'compose':
        destination = json.loads(unquote(retour.fragment.removeprefix('carte=')))
        assert destination['noeud'] == {'type': cible.split(':')[0], 'id': cible.split(':')[1]}
        assert json.loads(query['carte_etat'][0])['noeud'] == source
    else:
        assert unquote(retour.fragment) == 'noeud=' + cible
    resultat = _retour_apres_fetch(reponse.location, url)
    assert resultat['recharges'] == 1
    url_finale = urlsplit(resultat['navigations'][0]['url'])
    assert url_finale.fragment == retour.fragment
    assert 'carte_retour_fragment' not in parse_qs(url_finale.query)
    assert 'carte_interne' not in parse_qs(url_finale.query)
    assert 'carte_actualiser' not in parse_qs(url_finale.query)

@pytest.mark.parametrize('fragment', ['noeud=bien:B', 'societe:S', 'carte=%7B%22v%22%3A1%7D', 'alt=1'])
def test_fragment_exact_transport_borne_ancien_parametre_ecrase(fragment):
    from services.carte_interne import transporter_fragment_retour
    attendu = fragment.replace('societe:', 'societe=')
    url = transporter_fragment_retour('/cartographie-patrimoine?carte_retour_fragment=ancien#' + attendu)
    assert parse_qs(urlsplit(url).query)['carte_retour_fragment'] == [attendu]
    assert urlsplit(url).fragment == attendu

@pytest.mark.parametrize('fragment', ['', 'inconnu=1', 'noeud=' + 'A' * 9000])
def test_fragment_invalide_ou_trop_long_pas_transporte(fragment):
    from services.carte_interne import transporter_fragment_retour
    url = transporter_fragment_retour('/cartographie-patrimoine?carte_retour_fragment=ancien#' + fragment)
    assert 'carte_retour_fragment' not in parse_qs(urlsplit(url).query)

def test_redirect_mandat_conserve_section_dans_url_reelle_du_document():
    from services.carte_interne import transporter_fragment_retour
    url = transporter_fragment_retour('/biens/B/modifier?carte_interne=1#accordion-gestionnaire')
    assert parse_qs(urlsplit(url).query)['carte_retour_fragment'] == ['accordion-gestionnaire']
    resultat = _retour_apres_fetch(url, '/biens/B/gestionnaires/lier')
    assert resultat['recharges'] == 0
    affichee = urlsplit(resultat['affichage'])
    assert affichee.path == '/biens/B/modifier'
    assert affichee.fragment == 'accordion-gestionnaire'
    assert 'carte_retour_fragment' not in parse_qs(affichee.query)
    assert all('carte_retour_fragment' not in str(etat) for etat in resultat['navigations'])

def test_fragment_present_prioritaire_et_transport_nettoye_meme_invalide():
    script = _fonctions_parent(['restaurerFragmentTransporte']) + """
const urls=[
 new URL('http://local.test/cartographie-patrimoine?carte_retour_fragment=noeud%3Dbien%3BB#noeud=bien:A'),
 new URL('http://local.test/cartographie-patrimoine?carte_retour_fragment=https%3A%2F%2Fexterne.test'),
 new URL('http://local.test/biens/B/modifier?carte_retour_fragment=%00invalide')
];
urls.forEach(restaurerFragmentTransporte);
console.log(JSON.stringify(urls.map(url=>url.href)));
"""
    urls = _node(script)
    assert urlsplit(urls[0]).fragment == 'noeud=bien:A'
    assert not urlsplit(urls[1]).fragment and not urlsplit(urls[2]).fragment
    assert all('carte_retour_fragment' not in url for url in urls)

def test_lien_direct_et_redirect_externe_restent_sans_transport(app_test, refs):
    from services.carte_interne import _NavigationHTML, transporter_fragment_retour
    with app_test.application.test_request_context('/biens/B/modifier?carte_interne=1'):
        html = _NavigationHTML('<a href="/cartographie-patrimoine#noeud=bien:B">Annuler</a>', {'carte_interne': '1'}).resultat()
    assert '#noeud=bien:B' in html and 'carte_retour_fragment' not in html
    externe = 'https://externe.test/cartographie-patrimoine#noeud=bien:B'
    assert transporter_fragment_retour(externe) == externe
