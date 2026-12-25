"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

from bs4 import BeautifulSoup
from dateutil.relativedelta import relativedelta

from tests.test_tvaloy_l4b_saisie import _formulaire, _semer

MOIS = date.today().strftime('%Y-%m')
AVANT = (date.today().replace(day=1) - relativedelta(months=1)).strftime('%Y-%m')
NAV = {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'r-v2', 'X-Nav-Formulaire': 'f-v2'}

def _loyer_annule(app, db):
    loc = _semer(db)
    assert app.post('/flux/ajouter', data=_formulaire('CHV2-ANNULE', loc, '1000.00', '80.00', mois=MOIS)).status_code in (200, 302)
    c = sqlite3.connect(db)
    c.execute("UPDATE flux_financiers SET archive = 1 WHERE id_transaction = 'CHV2-ANNULE'")
    c.commit()
    c.close()
    return loc

def _verifier(reponse, url):
    assert reponse.status_code == 422
    corps = reponse.get_json()
    assert corps['etat'] == 'refus' and corps['action'] == url
    assert corps['messages'] and not [m for m in corps['messages'] if '<' in m], corps['messages']
    assert any('annulé(s)' in m and 'Archives' in m for m in corps['messages'])
    bloc = BeautifulSoup(corps['formulaire_html'], 'html.parser')
    assert bloc.select_one('form')['data-nav-formulaire'] == 'f-v2'
    lien = bloc.select_one('[data-carte-confirmation] a')
    assert lien['href'].endswith('#tab-loyers') and lien.get_text(strip=True) == 'Archives'

def test_ajout_d_un_mois_annule(db_test, app_test):
    loc = _loyer_annule(app_test, db_test)
    donnees = _formulaire('CHV2-NEUF', loc, '1000.00', '80.00', mois=MOIS)
    _verifier(app_test.post('/flux/ajouter', data=donnees, headers=NAV), '/flux/ajouter')
    page = BeautifulSoup(app_test.post('/flux/ajouter', data=donnees).get_data(as_text=True), 'html.parser')
    assert [a for a in page.select('a.alert-link') if a['href'].endswith('#tab-loyers')]

def test_modification_vers_un_mois_annule(db_test, app_test):
    loc = _loyer_annule(app_test, db_test)
    assert app_test.post('/flux/ajouter',
                         data=_formulaire('CHV2-VIF', loc, '1000.00', '80.00', mois=AVANT)).status_code in (200, 302)
    donnees = _formulaire('CHV2-VIF', loc, '1000.00', '80.00', mois=MOIS)
    _verifier(app_test.post('/flux/CHV2-VIF/modifier', data=donnees, headers=NAV), '/flux/CHV2-VIF/modifier')
