"""Documentation retirée de la version publique."""

import json
import re
import sqlite3
from pathlib import Path

import pytest

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_saisie_lot_b import Formulaire
from tests.test_correction_arborescence_ab_v2 import _node, _runtime_carte
from tests.test_mission_cartographie_patrimoine_metier import _seed_patrimoine

APP_DIR = Path(__file__).resolve().parent.parent

def _seed_dossiers(db_path, nombre):
    _seed_patrimoine(db_path)
    ids = ['loc_carto'] if nombre else []
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE locataires SET co_titulaire_nom='Cotitulaire du dossier', identite_complete='Camille Dupont' WHERE id_locataire='loc_carto'")
        if not nombre:
            conn.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='loc_carto'")
        for indice in range(1,nombre):
            id_loc = f'LOC-MULTI-{indice}'
            annee = 2029 + indice
            conn.execute("""INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,archive,
                date_entree_bail,date_expiration_bail,loyer_hc_bail,charges_bail,depot_garantie)
                VALUES (?,'bien_carto','Camille Dupont','Actif',0,?,?,71000,2000,71000)""", (id_loc,f'{annee}-01-01',f'{annee}-12-31'))
            conn.execute("INSERT INTO baux(id_locataire,version,type_bail,statut,date_debut,date_fin) VALUES (?,1,'Nouveau','Actif',?,?)", (id_loc,f'{annee}-01-01',f'{annee}-12-31'))
            ids.append(id_loc)
        for identifiant, statut, archive, annee in [('LOC-SORTI','Sorti',0,2040),('LOC-ARCHIVE','Actif',1,2041)]:
            conn.execute("""INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,archive,date_entree_bail,date_expiration_bail)
                VALUES (?,'bien_carto',?,?,?,?,?)""", (identifiant,identifiant,statut,archive,f'{annee}-01-01',f'{annee}-12-31'))
    return ids

def _soc_bien(graph):
    societe=next(s for s in graph['societes'] if s['id_societe']=='soc_carto')
    return societe, next(b for b in societe['biens'] if b['id_bien']=='bien_carto')

@pytest.mark.parametrize('nombre', [0,1,2,3])
def test_collection_complete_sans_principal_ni_perte_agregats(db_test,nombre):
    ids=_seed_dossiers(db_test,nombre)
    from services.cartographie_patrimoine import construire_cartographie_patrimoine
    actions=[{'id':'a1','id_bien':'bien_carto','id_societe':'soc_carto','priorite':'P1','titre':'Contrôle existant'},
             {'id':'a2','id_societe':'soc_carto','priorite':'P2','titre':'Contrôle société'}]
    graph=construire_cartographie_patrimoine(actions=actions)
    societe,bien=_soc_bien(graph)
    assert {l['id_locataire'] for l in bien['locataires_actifs']}==set(ids)
    assert len(bien['locataires_actifs'])==nombre
    assert bien['statut_occupation']==('occupe' if nombre else 'anomalie')
    assert bien['locataire_actif']==(bien['locataires_actifs'][0] if nombre==1 else None)
    assert societe['loyers_directs_encaisses_cents']==85000
    assert societe['nb_impayes_annee']==0
    assert bien['nb_actions']==1 and societe['nb_actions']==2
    assert graph['hors_perimetre']['nb_actions']==0
    assert [a['id'] for a in bien['actions']]==['a1']
    assert societe['prochaine_echeance_bail']==('2029-12-31' if nombre else '')
    assert not any('seul le plus recent' in w for w in graph['warnings'])

def test_dates_egales_projection_garde_chaque_identifiant(db_test,monkeypatch):
    ids=_seed_dossiers(db_test,3)
    import services.cartographie_patrimoine as service
    lecture=service.fetchall
    def lignes_aux_dates_egales(sql,*args):
        rows=lecture(sql,*args)
        if "statut_locataire = 'Actif'" in sql:
            return [{**r,'date_entree_bail':'2030-01-01','date_expiration_bail':'2030-12-31'} for r in rows]
        return rows

    monkeypatch.setattr(service,'fetchall',lignes_aux_dates_egales)
    _,bien=_soc_bien(service.construire_cartographie_patrimoine(actions=[]))
    assert {l['id_locataire'] for l in bien['locataires_actifs']}==set(ids)

@pytest.mark.parametrize('niveau',['essentiel','complet'])
def test_noeuds_homonymes_et_destinations_de_chaque_dossier(app_test,db_test,niveau):
    """Documentation retirée de la version publique."""
    ids=_seed_dossiers(db_test,3)
    from database import set_parametre
    set_parametre('niveau_affichage',niveau)
    response=app_test.get('/espace/gestion_locative?id_societe=soc_carto')
    assert response.status_code==200
    body=response.get_data(as_text=True)
    entrees=re.findall(r'<a class="eo-ligne eo-dossier" href="[^"]*id_locataire=([^"&#]+)',body)
    assert set(entrees)==set(ids) and len(entrees)==len(ids)
    for identifiant in ids:
        page=app_test.get('/espace/gestion_locative',query_string={'id_societe':'soc_carto','id_bien':'bien_carto','id_locataire':identifiant})
        assert page.status_code==200
        html=page.get_data(as_text=True).replace('&amp;','&')
        destinations={}
        for libelle in ('Dossier du locataire et bail','Pièces du locataire','Quittances du locataire','Baux et événements du bail','Compte et suivi'):
            lien=re.search(r'<a href="([^"]*)">'+libelle+'</a>',html)
            assert lien,libelle
            destinations[libelle]=lien.group(1)
            assert identifiant in destinations[libelle]
            reponse=app_test.get(destinations[libelle],follow_redirects=True)
            assert reponse.status_code==200
        quittances=app_test.get(destinations['Quittances du locataire'],follow_redirects=True)
        assert Formulaire(quittances.get_data(as_text=True)).selections.get('id_locataire')==identifiant

@pytest.mark.parametrize('mode',['suivi_complet','suivi_locatif_limite','suivi_bancaire','suivi_patrimonial_veille'])
def test_ancien_accueil_masque_toute_collection_hors_perimetre(app_test,db_test,mode):
    """Documentation retirée de la version publique."""
    ids=_seed_dossiers(db_test,3)
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE societes SET mode_suivi_defaut=? WHERE id_societe='soc_carto'",(mode,))
        conn.execute("UPDATE locataires SET identite_complete='Titulaire du flux bancaire historique' WHERE id_locataire='loc_carto'")
    page=app_test.get('/aujourdhui')
    assert page.status_code==200
    body=page.get_data(as_text=True)
    assert 'Camille Dupont' not in body
    assert not [i for i in ids if i in body]
    assert 'cartographiePatrimoineData' not in body

def test_js_retour_v2_accepte_chacun_des_dossiers_conserves(db_test):
    ids=_seed_dossiers(db_test,3)
    script=_runtime_carte()+'\nconst ids='+json.dumps(ids)+r''';
const sorties=[];
for(const id of ids){locataireById.set(id,{id_bien:'B'});viewSociete.children.push(el('locataire',id));}
for(const id of ids){const etat={v:1,vue:'societe',alt:2,societe:'S',noeud:{type:'locataire',id}};location.hash=hashPourEtatCarte(etat);surChangementHash();sorties.push(etatNavigationCarte().noeud.id);}
console.log(JSON.stringify(sorties));'''
    assert _node(script)==ids

@pytest.mark.parametrize('forme,attendue',[('Nom propre','nom_propre'),('  NOM   PROPRE  ','nom_propre'),('SCI','a_renseigner'),('SCI familiale','a_renseigner'),('Indivision','a_renseigner'),('','a_renseigner'),('Ancienne forme libre','a_renseigner')],
                         ids=['nom_propre','nom_propre_espaces','sci','sci_familiale','indivision','vide','forme_libre'])
def test_detention_sans_associe_respecte_forme_declaree(app_test,db_test,forme,attendue):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO societes(id_societe,nom_societe,forme_juridique,regime_fiscal,archive) VALUES ('S-DET','Entité test',?,'LMNP',0)",(forme,))
    body=_vue_detenteur(app_test)
    groupe=_groupe_vue(body,'Entité test')
    assert '<p class="text-muted">%s</p>'%('Détention en nom propre' if attendue=='nom_propre' else 'Détention à renseigner') in groupe
    assert 'href="/portefeuille?id_societe=S-DET&amp;' in groupe
    autre='Détention à renseigner' if attendue=='nom_propre' else 'Détention en nom propre'
    assert autre not in groupe

@pytest.mark.parametrize('nom,statut',[('Ancien associé','Sorti'),('','Actif')],ids=['sorti','sans_nom'])
def test_associe_sorti_ou_sans_nom_ne_cree_pas_detention_nom_propre(app_test,db_test,nom,statut):
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO societes(id_societe,nom_societe,forme_juridique) VALUES ('S-DET','SCI Test','SCI')")
        conn.execute("INSERT INTO associes(id_associe,id_societe,nom_complet,statut,pourcentage) VALUES ('A-DET','S-DET',?,?,100)",(nom,statut))
    body=_vue_detenteur(app_test)

    assert 'Détenteur · parts enregistrées' not in body
    assert 'Ancien associé' not in body
    assert '<p class="text-muted">Détention à renseigner</p>' in _groupe_vue(body,'SCI Test')

def test_panne_associes_ne_devient_pas_absence_et_ne_perd_aucune_entite(app_test,db_test,monkeypatch):
    _seed_patrimoine(db_test)
    import db.fiscal as fiscal
    def panne(*args,**kwargs):
        raise RuntimeError('panne simulée')
    monkeypatch.setattr(fiscal,'get_associes',panne)
    body=_vue_detenteur(app_test)

    groupe=_groupe_vue(body,'SCI Cartographie')
    assert '<p class="text-muted">Détention à consulter</p>' in groupe
    assert 'Détention en nom propre' not in body
    assert 'Détention à renseigner' not in body
    assert groupe.count('<article class="un-destination un-vue-bien">')==1

def test_nom_propre_avec_associes_conserve_parts_et_signale_contradiction(app_test,db_test):
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO societes(id_societe,nom_societe,forme_juridique) VALUES ('S-DET','Dossier Contradictoire','Nom propre')")
        conn.execute("INSERT INTO associes(id_associe,id_societe,nom_complet,statut,pourcentage,nb_parts) VALUES ('A-DET','S-DET','Personne réelle du dossier','Actif',60,60)")
    body=_vue_detenteur(app_test)

    groupe=_groupe_vue(body,'Personne réelle du dossier')
    assert '60.0 % · Associé' in groupe
    assert '<h2>Dossier Contradictoire</h2>' not in body.replace(groupe,'')
    assert 'forme déclarée Nom propre et associés renseignés' in body

def _vue_detenteur(app_test):
    """Documentation retirée de la version publique."""
    page = app_test.get('/cartographie-patrimoine?lecture=detenteur')
    assert page.status_code == 200
    return page.get_data(as_text=True)

def _groupe_vue(body, titre):
    """Documentation retirée de la version publique."""
    debut = body.index('<h2>%s</h2>' % titre)
    debut = body.rindex('<section class="un-vue-groupe"', 0, debut)
    return body[debut:body.index('</section>', debut)]
