"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup

PHRASE_LOGEMENT = ("Trimestre de l'indice de la dernière révision ; si le loyer n'a jamais été révisé, celui du bail")
PHRASE_COMMERCIALE = 'Indice de référence à la signature du bail'

URLS = ['/locataires/ajouter?id_bien=BIEN-T7', '/locataires/LOC-T7/modifier']

def _semer(db, regime):
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO societes(id_societe,nom_societe,archive) VALUES ('SOC-T7','Société fictive',0)")
        conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,regime_location,surface_m2,archive) "
                     "VALUES ('BIEN-T7','SOC-T7','1 rue Fictive',?,40,0)", (regime,))
        conn.execute("INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire) "
                     "VALUES ('LOC-T7','Preneur fictif','BIEN-T7','Actif')")

def _aide(client, url):
    reponse = client.get(url)
    assert reponse.status_code == 200
    bloc = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').find(id='bloc_trimestre_irl_ref')
    return ' '.join(bloc.find(class_='form-text').get_text(' ').split())

@pytest.mark.parametrize('url', ['/locataires/ajouter'] + URLS, ids=['ajout_sans_bien', 'ajout', 'modification'])
def test_l_aide_d_un_logement_parle_de_la_derniere_revision(db_test, app_test, url):
    _semer(db_test, 'Vide')
    assert _aide(app_test, url) == PHRASE_LOGEMENT

@pytest.mark.parametrize('regime', ['Commercial 3-6-9', 'Précaire'], ids=['commercial_369', 'precaire'])
@pytest.mark.parametrize('url', URLS, ids=['ajout', 'modification'])
def test_l_aide_d_un_bail_commercial_reste_la_sienne(db_test, app_test, url, regime):
    _semer(db_test, regime)
    aide = _aide(app_test, url)
    assert aide.startswith(PHRASE_COMMERCIALE)
    assert 'dernière révision' not in aide
