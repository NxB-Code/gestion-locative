"""Documentation retirée de la version publique."""

import re
import sqlite3
from html.parser import HTMLParser

import pytest

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_mode_suivi_ui_surfaces import _seed_modes

class Formulaire(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.inputs, self.selections, self.options, self.liens = {}, {}, {}, []
        self.select = None
        self.feed(body)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'select':
            self.select = attrs.get('name')
        elif tag == 'option' and self.select:
            self.options.setdefault(self.select, []).append(attrs.get('value', ''))
            if 'selected' in attrs:
                self.selections[self.select] = attrs.get('value', '')
        elif tag == 'input' and attrs.get('name'):
            self.inputs[attrs['name']] = attrs
        elif tag == 'a':
            self.liens.append(attrs)

    def handle_endtag(self, tag):
        if tag == 'select':
            self.select = None

@pytest.fixture
def refs(db_test):
    refs = _seed_modes(db_test)
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO biens (id_bien,id_societe,adresse_complete,statut_bien,surface_m2,archive) VALUES ('B-VACANT',?,'Rue de la saisie','Vacant',40,0)", (refs['complete']['societe'],))
        conn.execute("INSERT INTO biens (id_bien,id_societe,adresse_complete,surface_m2,archive) VALUES ('B-ARCHIVE',?,'Archive',40,1)", (refs['complete']['societe'],))
        conn.execute("INSERT INTO societes (id_societe,nom_societe,archive) VALUES ('S-ARCHIVE','Archive',1)")
    return refs

def contexte(noeud='societe:ui_soc_complete'):
    return {'origine': 'carte', 'carte_noeud': noeud}

def _compter(db_path, table):
    with sqlite3.connect(db_path) as conn:
        return conn.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0]

CAS_GET = [
    ('/biens/ajouter', {'id_societe': 'ui_soc_complete'}, 'id_societe', 'ui_soc_complete'),
    ('/locataires/ajouter', {'id_bien_affecte': 'B-VACANT'}, 'id_bien_affecte', 'B-VACANT'),
    ('/flux/ajouter', {'id_locataire': 'ui_loc_complete'}, 'id_locataire', 'ui_loc_complete'),
    ('/regularisation/ajouter', {'locataire': 'ui_loc_complete'}, 'id_locataire', 'ui_loc_complete'),
    ('/depenses/ajouter', {'id_societe': 'ui_soc_complete', 'id_bien': 'B-VACANT'}, 'id_bien', 'B-VACANT'),
]

@pytest.mark.parametrize('url,params,champ,valeur', CAS_GET)
def test_get_prefill_valide_annulation_sans_ecriture(app_test, db_test, refs, url, params, champ, valeur):
    tables = ('societes', 'biens', 'locataires', 'flux_financiers', 'depenses', 'regularisations_charges')
    avant = [_compter(db_test, t) for t in tables]
    response = app_test.get(url, query_string={**contexte(), **params})
    assert response.status_code == 200
    form = Formulaire(response.get_data(as_text=True))
    assert form.selections[champ] == valeur
    assert form.inputs['origine']['value'] == 'carte'
    assert 'csrf_token' in form.inputs
    retour = next(a['href'] for a in form.liens if a.get('data-testid') == 'retour-carte')
    assert retour == '/cartographie-patrimoine#noeud=societe:ui_soc_complete'
    assert app_test.get(retour).status_code == 200
    assert avant == [_compter(db_test, t) for t in tables]
    if url == '/flux/ajouter':
        assert form.inputs['mois_facturation'].get('value') == ''
    if url == '/regularisation/ajouter':
        assert not form.selections.get('annee')

@pytest.mark.parametrize('url,params,champ,valeur', CAS_GET)
def test_parent_autre_societe_non_preselectionne(app_test, refs, url, params, champ, valeur):
    with app_test.session_transaction() as sess:
        sess['id_societe'] = refs['limite']['societe']
    response = app_test.get(url, query_string={**contexte(), **params})
    assert response.status_code == 200
    form = Formulaire(response.get_data(as_text=True))
    assert form.selections.get(champ) != valeur
    assert 'société active' in response.get_data(as_text=True)

@pytest.mark.parametrize('url,params,champ', [
    ('/biens/ajouter', {'id_societe':'inconnu'}, 'id_societe'),
    ('/biens/ajouter', {'id_societe':'S-ARCHIVE'}, 'id_societe'),
    ('/locataires/ajouter', {'id_bien_affecte':'B-ARCHIVE'}, 'id_bien_affecte'),
    ('/flux/ajouter', {'id_locataire':'inconnu'}, 'id_locataire'),
    ('/regularisation/ajouter', {'locataire':'inconnu'}, 'id_locataire'),
    ('/depenses/ajouter', {'id_societe':'ui_soc_complete', 'id_bien':'B-ARCHIVE'}, 'id_bien'),
])
def test_parent_invalide_archive_explique_sans_selection(app_test, refs, url, params, champ):
    response = app_test.get(url, query_string={**contexte(), **params})
    assert response.status_code == 200
    assert not Formulaire(response.get_data(as_text=True)).selections.get(champ)
    assert 'disponible' in response.get_data(as_text=True)

def test_retour_hostile_ignored_et_pas_de_fuite_session(app_test, refs):
    response = app_test.get('/biens/ajouter', query_string={**contexte('https://exemple.test/evil'), 'id_societe':'ui_soc_complete', 'retour':'//exemple.test/evil'})
    form = Formulaire(response.get_data(as_text=True))
    assert next(a['href'] for a in form.liens if a.get('data-testid') == 'retour-carte') == '/cartographie-patrimoine'
    historique = Formulaire(app_test.get('/biens/ajouter').get_data(as_text=True))
    assert 'origine' not in historique.inputs
    assert not historique.selections.get('id_societe')

def test_flux_refus_conserve_montants_en_euros_et_contexte(app_test, refs):
    response = app_test.post('/flux/ajouter', data={**contexte('locataire:ui_loc_complete'), 'id_locataire':'ui_loc_complete', 'id_transaction':'F-ERREUR', 'mois_facturation':'', 'loyer_hc_appele':'712.34', 'charges_appelees':'41.23', 'total_encaisse_reel':'600.12'})
    assert response.status_code == 200
    form = Formulaire(response.get_data(as_text=True))
    assert form.inputs['loyer_hc_appele']['value'] == '712.34'
    assert form.inputs['charges_appelees']['value'] == '41.23'
    assert form.inputs['total_encaisse_reel']['value'] == '600.12'
    assert form.selections['id_locataire'] == 'ui_loc_complete'
    assert form.inputs['carte_noeud']['value'] == 'locataire:ui_loc_complete'

CAS_POST = [
    ('/societes/ajouter', {}, {'id_societe':'S-CREE','nom_societe':'Société créée','regime_fiscal':'IR','mode_suivi_defaut':'suivi_complet'}, 'societes', 'societe:S-CREE'),
    ('/biens/ajouter', {'id_societe':'ui_soc_complete'}, {'id_societe':'ui_soc_complete','id_bien':'B-CREE','adresse_complete':'20 rue du Test','type_lot':'Appartement','regime_location':'Vide','statut_bien':'Vacant','surface_m2':'40'}, 'biens', 'bien:B-CREE'),
    ('/locataires/ajouter', {'id_bien_affecte':'B-VACANT'}, {'id_locataire':'L-CREE','identite_complete':'Personne créée','id_bien_affecte':'B-VACANT','date_entree_bail':'2026-01-01','date_expiration_bail':'2029-01-01','loyer_hc_bail':'700','charges_bail':'50','nb_mois_dg':'1','statut_locataire':'Actif','type_charges':'Provision'}, 'locataires', 'locataire:L-CREE'),
    ('/flux/ajouter', {'id_locataire':'ui_loc_complete'}, {'id_locataire':'ui_loc_complete','id_transaction':'F-CREE','mois_facturation':'2026-01','loyer_hc_appele':'700','charges_appelees':'100','total_encaisse_reel':'50','date_encaissement':'2026-01-05'}, 'flux_financiers', 'societe:ui_soc_complete'),
    ('/depenses/ajouter', {'id_societe':'ui_soc_complete','id_bien':'B-VACANT'}, {'id_societe':'ui_soc_complete','id_bien':'B-VACANT','montant':'123.45','date_depense':'2026-05-01','libelle':'Facture réelle test','categorie':'Travaux / Entretien','sans_numero':'1'}, 'depenses', 'societe:ui_soc_complete'),
    ('/regularisation/ajouter', {'locataire':'ui_loc_complete'}, {'id_locataire':'ui_loc_complete','annee':'2026','charges_appelees':'100','charges_reelles':'80','notes':'Régularisation test'}, 'regularisations_charges', 'societe:ui_soc_complete'),
]

@pytest.mark.parametrize('url,params,data,table,noeud', CAS_POST)
def test_post_reel_unique_retour_au_bon_noeud(app_test, db_test, refs, url, params, data, table, noeud):
    page = app_test.get(url, query_string={**contexte(), **params})
    assert page.status_code == 200
    form = Formulaire(page.get_data(as_text=True))
    hidden = {k:v.get('value','') for k,v in form.inputs.items() if v.get('type') == 'hidden'}
    avant = _compter(db_test, table)
    response = app_test.post(url, data={**hidden, **data})
    assert response.status_code == 302, response.get_data(as_text=True)[-2500:]
    assert response.location == '/cartographie-patrimoine#noeud=' + noeud
    assert _compter(db_test, table) == avant + 1
    controles = {
        'societes': ("SELECT nom_societe FROM societes WHERE id_societe='S-CREE'", ('Société créée',)),
        'biens': ("SELECT id_societe FROM biens WHERE id_bien='B-CREE'", ('ui_soc_complete',)),
        'locataires': ("SELECT id_bien_affecte,loyer_hc_bail,charges_bail FROM locataires WHERE id_locataire='L-CREE'", ('B-VACANT',70000,5000)),
        'flux_financiers': ("SELECT id_locataire,total_appele,total_encaisse_reel FROM flux_financiers WHERE id_transaction='F-CREE'", ('ui_loc_complete',80000,5000)),
        'depenses': ("SELECT id_societe,id_bien,montant FROM depenses", ('ui_soc_complete','B-VACANT',12345)),
        'regularisations_charges': ("SELECT id_locataire,charges_appelees,charges_reelles FROM regularisations_charges", ('ui_loc_complete',10000,8000)),
    }
    requete, attendu = controles[table]
    with sqlite3.connect(db_test) as conn:
        assert conn.execute(requete).fetchone() == attendu
    assert app_test.get(response.location).status_code == 200

    app_test.post(url, data={**hidden, **data})
    assert _compter(db_test, table) == avant + 1

def test_creation_locataire_sans_nombre_de_mois_depot_refusee_sans_ecriture(app_test, db_test, refs):
    """Documentation retirée de la version publique."""
    url, params, data, table, _noeud = CAS_POST[2]
    page = app_test.get(url, query_string={**contexte(), **params})
    form = Formulaire(page.get_data(as_text=True))
    hidden = {k: v.get('value', '') for k, v in form.inputs.items() if v.get('type') == 'hidden'}
    sans_mois = {k: v for k, v in data.items() if k != 'nb_mois_dg'}
    avant = _compter(db_test, table)
    response = app_test.post(url, data={**hidden, **sans_mois})
    assert response.status_code == 200
    assert 'Renseignez le nombre de mois de dépôt' in response.get_data(as_text=True)
    assert _compter(db_test, table) == avant

def test_post_parent_autre_societe_refuse_sans_ecriture(app_test, db_test, refs):
    with app_test.session_transaction() as sess:
        sess['id_societe'] = refs['limite']['societe']
    avant = _compter(db_test, 'biens')
    response = app_test.post('/biens/ajouter', data={**contexte(), 'id_bien':'B-REFUSE','id_societe':'ui_soc_complete','adresse_numero_rue':'Adresse conservée'})
    assert response.status_code == 200
    assert _compter(db_test, 'biens') == avant
    assert 'Adresse conservée' in response.get_data(as_text=True)
    assert 'origine' in Formulaire(response.get_data(as_text=True)).inputs

def test_destinations_creation_et_operations_construisent_tous_les_liens(app_test, refs):
    """Documentation retirée de la version publique."""
    from tests.test_arborescence_navigation_e4 import NavigationHTML
    html = app_test.get('/espace/patrimoine?id_societe=' + refs['complete']['societe']).get_data(as_text=True)
    nav = NavigationHTML(html)
    for identifiant in ('creer_bien', 'creer_locataire', 'creer_depense', 'creer_flux'):
        lien = nav.ids['arborescence'][identifiant]['url']
        assert app_test.get(lien).status_code == 200, identifiant
    dossier = app_test.get('/espace/gestion_locative', query_string={
        'id_societe': refs['complete']['societe'], 'id_bien': refs['complete']['bien'],
        'id_locataire': refs['complete']['locataire']}).get_data(as_text=True)
    entree = re.search(r'<a href="(/locataires/ajouter\?id_bien=[^"]*)">Préparer une entrée</a>', dossier)
    assert entree
    assert app_test.get(entree.group(1).replace('&amp;', '&')).status_code == 200

def _form_depense(client):
    response = client.get('/depenses/ajouter', query_string={**contexte(), 'id_societe':'ui_soc_complete'})
    form = Formulaire(response.get_data(as_text=True))
    return {k:v.get('value','') for k,v in form.inputs.items() if v.get('type')=='hidden'}

def test_depense_jeton_altere_refus_conserve_saisie(app_test, db_test, refs):
    hidden = _form_depense(app_test)
    data = {**hidden, 'carte_creation':hidden['carte_creation']+'corrompu', 'id_societe':'ui_soc_complete','montant':'123.45','date_depense':'2026-05-01','libelle':'À conserver'}
    avant = _compter(db_test, 'depenses')
    response = app_test.post('/depenses/ajouter', data=data)
    assert response.status_code == 200
    form = Formulaire(response.get_data(as_text=True))
    assert form.inputs['montant']['value'] == '123.45'
    assert form.inputs['libelle']['value'] == 'À conserver'
    assert form.inputs['carte_creation']['value'] != data['carte_creation']
    assert _compter(db_test, 'depenses') == avant

def test_depense_rejeu_autre_societe_ne_modifie_pas_et_nouveau_formulaire_permis(app_test, db_test, refs):
    hidden = _form_depense(app_test)
    data = {**hidden,'id_societe':'ui_soc_complete','montant':'123.45','date_depense':'2026-05-01','libelle':'Deux dépenses volontaires'}
    assert app_test.post('/depenses/ajouter', data=data).status_code == 302
    refus = app_test.post('/depenses/ajouter', data={**data,'id_societe':'ui_soc_limite'})
    assert refus.status_code == 200
    assert Formulaire(refus.get_data(as_text=True)).inputs['carte_creation']['value'] == hidden['carte_creation']
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT id_societe,montant FROM depenses').fetchall() == [('ui_soc_complete',12345)]
    nouveau = _form_depense(app_test)
    assert nouveau['carte_creation'] != hidden['carte_creation']

    alerte = app_test.post('/depenses/ajouter', data={**data,**nouveau})
    assert alerte.status_code == 200 and 'autre_facture_ok' in Formulaire(alerte.get_data(as_text=True)).inputs
    assert _compter(db_test, 'depenses') == 1
    assert app_test.post('/depenses/ajouter', data={**data,**nouveau,'autre_facture_ok':'1'}).status_code == 302
    assert _compter(db_test, 'depenses') == 2

@pytest.mark.parametrize('url,data,table', [
    ('/locataires/ajouter', {'id_bien_affecte':'B-ARCHIVE','id_locataire':'L-REFUSE','identite_complete':'Identité conservée'}, 'locataires'),
    ('/flux/ajouter', {'id_locataire':'inconnu','id_transaction':'F-REFUSE','mois_facturation':'2026-01','total_encaisse_reel':'12.34'}, 'flux_financiers'),
    ('/regularisation/ajouter', {'id_locataire':'inconnu','annee':'2026','charges_appelees':'12.34','charges_reelles':'10'}, 'regularisations_charges'),
    ('/depenses/ajouter', {'id_societe':'ui_soc_complete','id_bien':'B-ARCHIVE','montant':'12.34','date_depense':'2026-05-01'}, 'depenses'),
])
def test_post_parent_invalide_refuse_sans_effet(app_test, db_test, refs, url, data, table):
    hidden = _form_depense(app_test) if url == '/depenses/ajouter' else contexte()
    avant = _compter(db_test, table)
    response = app_test.post(url, data={**hidden,**data})
    assert response.status_code == 200
    assert _compter(db_test, table) == avant
    assert 'origine' in Formulaire(response.get_data(as_text=True)).inputs

def test_csrf_conserve_sur_formulaire_carte(app_test, db_test, refs, monkeypatch):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    avant = _compter(db_test, 'depenses')
    response = app_test.post('/depenses/ajouter', data={**contexte(),'id_societe':'ui_soc_complete','montant':'12.34'})
    assert response.status_code == 400
    assert _compter(db_test, 'depenses') == avant

def test_chemin_classique_depense_inchange_sans_jeton(app_test, db_test, refs):
    data = {'id_societe':'ui_soc_complete','montant':'12.34','date_depense':'2026-05-01','libelle':'Classique'}
    response = app_test.post('/depenses/ajouter', data=data)
    assert response.status_code == 302
    assert response.location == '/depenses'
    assert _compter(db_test, 'depenses') == 1

def test_nouvelle_societe_accessible_sous_filtre_actif_sans_le_changer(app_test, db_test, refs):
    with app_test.session_transaction() as sess:
        sess['id_societe'] = 'ui_soc_complete'
    response = app_test.post('/societes/ajouter', data={**contexte(''), 'id_societe':'S-NOUVELLE','nom_societe':'Nouvelle entité','regime_fiscal':'IR','mode_suivi_defaut':'suivi_complet'})
    assert response.status_code == 302
    assert response.location == '/cartographie-patrimoine#noeud=societe:S-NOUVELLE'
    page = app_test.get(response.location)
    assert page.status_code == 200

    corps = page.get_data(as_text=True)
    assert '<h2>Nouvelle entité</h2>' in corps and '"societe:S-NOUVELLE"' in corps
    with app_test.session_transaction() as sess:
        assert sess['id_societe'] == 'ui_soc_complete'

def test_reg_collision_ne_suit_pas_referer_externe_depuis_carte(app_test, db_test, refs):
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO regularisations_charges (id_reg,id_locataire,annee,charges_appelees,charges_reelles) VALUES ('REG-2026-ui_loc_complete','ui_loc_limite',2026,10000,8000)")
    response = app_test.post('/regularisation/ajouter', data={**contexte('locataire:ui_loc_complete'), 'id_locataire':'ui_loc_complete','annee':'2026','charges_appelees':'100','charges_reelles':'80'}, headers={'Referer':'https://exemple.test/evil'})
    assert response.status_code == 302
    assert response.location == '/cartographie-patrimoine#noeud=locataire:ui_loc_complete'
