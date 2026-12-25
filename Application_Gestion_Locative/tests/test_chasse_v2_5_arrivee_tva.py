"""Documentation retirée de la version publique."""
from bs4 import BeautifulSoup

PHRASE = 'Complétez maintenant les réglages de TVA de cette société.'
NAV = {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'r-v2', 'X-Nav-Formulaire': 'f-v2'}

def _donnees(ident, **champs):
    return dict({'id_societe': ident, 'nom_societe': 'SCI Fictive ' + ident, 'forme_juridique': 'SCI', 'regime_fiscal': 'IR',
                 'mode_suivi_defaut': 'suivi_complet'}, **champs)

def test_societe_assujettie_arrivee_sur_sa_fiche(db_test, app_test):
    reponse = app_test.post('/societes/ajouter', data=_donnees('SOC-V2TVA', assujetti_tva='1'))
    assert reponse.status_code == 302 and reponse.headers['Location'] == '/societes/SOC-V2TVA/modifier'
    page = BeautifulSoup(app_test.get(reponse.headers['Location']).get_data(as_text=True), 'html.parser')
    assert page.select_one('fieldset#avis_facture') and PHRASE in page.get_text()

def test_page_de_retour_de_navigation_ne_prend_pas_le_dessus(db_test, app_test):
    with app_test.application.test_request_context():
        from services.navigation_unifiee import signer_retour
        jeton = signer_retour('/biens')
    donnees = _donnees('SOC-V2NAV', assujetti_tva='1', nav_retour=jeton)
    reponse = app_test.post('/societes/ajouter', data=donnees, headers=NAV)
    corps = reponse.get_json()
    assert corps['etat'] == 'succes' and corps['destination'] == '/societes/SOC-V2NAV/modifier' and PHRASE in corps['messages']

def test_societe_sans_tva_inchangee(db_test, app_test):
    reponse = app_test.post('/societes/ajouter', data=_donnees('SOC-V2SANS'))
    assert reponse.status_code == 302 and reponse.headers['Location'] == '/societes'
    assert PHRASE not in app_test.get('/societes').get_data(as_text=True)

def test_creation_depuis_la_carte_inchangee(db_test, app_test):
    donnees = _donnees('SOC-V2CARTE', assujetti_tva='1', origine='carte')
    reponse = app_test.post('/societes/ajouter', data=donnees)
    assert reponse.status_code == 302 and '#noeud=societe:SOC-V2CARTE' in reponse.headers['Location']
