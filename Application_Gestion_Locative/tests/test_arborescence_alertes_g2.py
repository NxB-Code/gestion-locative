"""Documentation retirée de la version publique."""
import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import Formulaires, etat, etat_url, form, refs
from tests.test_correction_arborescence_ab_v2 import APP_DIR, _node, _fonctions_js, _runtime_carte

def _rendu_action(action):
    source=(APP_DIR/'static/js/cartographie_patrimoine.js').read_text(encoding='utf-8')
    badge=re.search(r'^  const BADGE_PRIORITE_CLASS = .*?;$',source,re.M).group()
    script=badge+'\n'+_fonctions_js(['escapeHtml','actionItemHtml'])
    resultat=_node(script+'\nconst action=Object.freeze('+json.dumps(action)+');'
                   +'console.log(JSON.stringify({html:actionItemHtml(action),action}));')
    assert resultat['action']==action
    lien=Formulaires(resultat['html']).liens[0]['href']
    return resultat['html'],lien

def _clic_action(lien, source=None, page='/cartographie-patrimoine', dans_alerte=True, mode='inline'):
    runtime=_runtime_carte().replace("const modeDetail='inline'", "const modeDetail="+json.dumps(mode))
    config={'lien':lien,'source':source or etat(), 'page':page,'dans_alerte':dans_alerte}
    return _node(runtime+'\nconst config='+json.dumps(config)+r''';
const source=config.source;
vueCourante=source.vue;altitudeCourante=source.alt;societeDeployeeId=source.societe;
bienCourantId=source.alt===3?source.noeud.id:null;
selectedEl=source.noeud?el(source.noeud.type,source.noeud.id):null;
location.pathname=config.page;location.href=location.origin+config.page+location.search;
const lien={href:config.lien,closest:sel=>sel==='.carto-detail-action-item'&&config.dans_alerte?{}:null};
transmettreEtatCarte({target:{closest:sel=>sel==='a[href]'?lien:null}});
console.log(JSON.stringify({lien:lien.href,historique:remplacements}));
''')

@pytest.mark.parametrize('lien,champ,erreur,champ_saisi,saisi',[
    ('/biens/ui_bien_complete/modifier','mode_suivi_override','inconnu','adresse_numero_rue','40 rue G2'),
    ('/locataires/ui_loc_complete/modifier','email_contact','email-invalide','notes','Note G2'),
],ids=['alerte_bien','alerte_locataire_source_bien_a3'])
def test_alerte_fiche_refus_garde_saisie_et_source_distincte(app_test,refs,lien,champ,erreur,champ_saisi,saisi):
    source=etat('detenteur')
    action={'priorite':'P1','titre':'Renseigner <champ>','detail':'Détail "à conserver"','lien':lien}
    rendu,lien_brut=_rendu_action(action)
    assert '&lt;champ&gt;' in rendu and '<champ>' not in rendu
    assert 'bg-warning text-dark' in rendu
    destination=_clic_action(lien_brut,source)['lien']
    page=app_test.get(destination)
    data=form(page.get_data(as_text=True),champ_saisi)['data']
    assert json.loads(data['carte_etat'])==source
    refus=app_test.post(destination,data={**data,champ:erreur,champ_saisi:saisi})
    assert refus.status_code==200
    html=refus.get_data(as_text=True)
    assert form(html,champ_saisi)['data'][champ_saisi]==saisi
    retour=next(a['href'] for a in Formulaires(html).liens if a.get('data-testid')=='retour-carte')
    assert etat_url(retour)==source

@pytest.mark.parametrize('lien',[
    '/flux?locataire=ui_loc_complete&mois_debut=2026-07#table-flux',
    '/flux/G-CUMUL/modifier', '/flux/G-ADDITION/paiement',
    '/depenses?id_societe=ui_soc_complete&id_bien=ui_bien_complete', '/depenses/G-DEP/modifier',
    '/regularisation?annee=2026', '/regularisation/ajouter?locataire=ui_loc_complete&annee=2026',
],ids=['liste_flux_filtree','modifier_flux','paiement','liste_depenses_filtree','modifier_depense','liste_regularisations','reouvrir_regularisation'])
def test_relais_supporte_preserve_parametres_et_formulaire_reel(app_test,refs,lien):
    avant=urlsplit(lien)
    resultat=_clic_action(lien)
    apres=urlsplit(resultat['lien'])
    assert apres.path==avant.path and apres.fragment==avant.fragment
    params=parse_qs(apres.query)
    assert {k:v for k,v in params.items() if k not in ('origine','carte_etat')}==parse_qs(avant.query)
    assert params['origine']==['carte'] and json.loads(params['carte_etat'][0])==etat()
    assert len(resultat['historique'])==1
    page=app_test.get(resultat['lien'])
    assert page.status_code==200
    retour=next(a['href'] for a in Formulaires(page.get_data(as_text=True)).liens if a.get('data-testid')=='retour-carte')
    assert etat_url(retour)==etat()

@pytest.mark.parametrize('lien',[
    'https://externe.test/societes/S/modifier', '//externe.test/flux',
    'javascript:alert(1)', 'mailto:exemple@example.test', 'data:text/plain,bonjour',
    '/flux/G-CUMUL/supprimer', '/flux/G-CUMUL/derapprocher', '/flux/G-CUMUL/marquer_paye',
    '/flux/generer', '/quittances/G-CUMUL', '/flux/document/1', '/societes',
    '/regularisation/guide', '/depenses/importer', '/flux/ajouter', '/flux?origine=classique',
],ids=['externe','protocole_relatif_externe','javascript','courriel','data','archiver','derapprocher','marquer_paye','generer','quittance','telecharger','liste_non_supportee','assistant','importer','creation_non_supportee','origine_classique'])
def test_liens_hors_perimetre_non_decores_sans_historique(lien):
    resultat=_clic_action(lien)
    assert resultat=={'lien':lien,'historique':[]}

@pytest.mark.parametrize('page,dans_alerte,mode',[
    ('/aujourdhui',True,'inline'),('/societes',True,'inline'),
    ('/cartographie-patrimoine',False,'inline'),('/cartographie-patrimoine',True,'panel'),
],ids=['ancien_aujourdhui','hors_carte','lien_hors_alerte','mode_panel'])
def test_classique_et_liens_hors_alertes_restent_intacts(page,dans_alerte,mode):
    lien='/societes/QA-G-FINAL-SOC/modifier'
    assert _clic_action(lien,page=page,dans_alerte=dans_alerte,mode=mode)=={'lien':lien,'historique':[]}
