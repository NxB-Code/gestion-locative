"""Documentation retirée de la version publique."""
import html as html_lib
import sqlite3

import pytest
from bs4 import BeautifulSoup

from tests.test_mode_suivi_ui_surfaces import _seed_modes

SOCIETE = 'ui_soc_complete'

@pytest.fixture
def donnees(db_test):
    _seed_modes(db_test)
    return db_test

def _sql(db, requete, params=()):
    with sqlite3.connect(db) as conn:
        return conn.execute(requete, params).fetchall()

def _societe_active(client, id_societe):
    with client.session_transaction() as session:
        session['id_societe'] = id_societe

def _soupe_parametres(client):
    reponse = client.get('/parametres')
    assert reponse.status_code == 200
    return BeautifulSoup(html_lib.unescape(reponse.get_data(as_text=True)), 'html.parser')

def test_l_ecran_n_a_aucun_choix_de_disposition(app_test, donnees):
    _societe_active(app_test, SOCIETE)
    soupe = _soupe_parametres(app_test)
    assert soupe.find(attrs={'name': 'quittance_disposition'}) is None
    assert soupe.find('select', attrs={'name': 'quittance_disposition'}) is None
    texte = soupe.get_text(' ', strip=True)
    for interdit in ('Disposition', 'Lettre à fenêtre', 'Côte à côte'):
        assert interdit not in texte, interdit

def test_l_ecran_garde_la_case_qr_temoin(app_test, donnees):
    _societe_active(app_test, SOCIETE)
    soupe = _soupe_parametres(app_test)
    case = soupe.find('input', attrs={'name': 'quittance_qr'})
    assert case is not None and case.get('type') == 'checkbox'
    assert soupe.find('input', attrs={'name': 'section_quittances'}) is not None

@pytest.mark.parametrize('valeur', ['fenetre', 'cote_a_cote'])
def test_un_envoi_forge_n_ecrit_aucune_ligne_de_disposition(app_test, donnees, valeur):
    """Documentation retirée de la version publique."""
    _societe_active(app_test, SOCIETE)
    reponse = app_test.post('/parametres', data={'section_quittances': '1', 'quittance_qr': '1', 'quittance_disposition': valeur})
    assert reponse.status_code == 302
    assert _sql(donnees, "SELECT COUNT(*) FROM parametres WHERE cle='quittance_disposition'") == [(0,)]
    assert _sql(donnees, "SELECT valeur FROM parametres WHERE cle='quittance_qr' AND id_societe=?", (SOCIETE,)) == [('1',)]
