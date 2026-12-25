"""Documentation retirée de la version publique."""
from datetime import date

import pytest
from bs4 import BeautifulSoup

from tests.test_tvaloy_l4b_saisie import _formulaire, _semer, _sql

MOIS = date.today().strftime('%Y-%m')
REF = 'CHV2-REF'
NAV = {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'r-v2', 'X-Nav-Formulaire': 'f-v2'}

def _message(reference):
    return f"La référence « {reference} » est déjà utilisée. Choisissez-en une autre. Rien n'a été enregistré."

def _deux_locataires(app, db, archivee=False):
    a, b = _semer(db), _semer(db, '2')
    assert app.post('/flux/ajouter', data=_formulaire(REF, a, '1000.00', '80.00', mois=MOIS)).status_code in (200, 302)
    if archivee:
        import sqlite3
        c = sqlite3.connect(db)
        c.execute("UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (REF,))
        c.commit()
        c.close()
    return a, b

def _lignes(db):
    return _sql(db, "SELECT * FROM flux_financiers ORDER BY id_transaction")

@pytest.mark.parametrize('saisie, archivee', [(REF, False), (REF, True), (f'  {REF}  ', False)],
                         ids=['deux_locataires', 'loyer_archive', 'entouree_d_espaces'])
def test_reference_prise_refusee_saisie_gardee_formulaire_reutilisable(db_test, app_test, saisie, archivee):
    a, b = _deux_locataires(app_test, db_test, archivee)
    avant = _lignes(db_test)
    reponse = app_test.post('/flux/ajouter', data=_formulaire(saisie, b, '900.00', '80.00', mois=MOIS, notes='Gardée'))
    page = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    assert _message(REF) in page.get_text()
    assert page.select_one('#id_transaction')['value'] == saisie and page.select_one('#loyer')['value'] == '900.00'
    assert page.select_one('#notes_paiement').get_text() == 'Gardée'
    assert not [x for x in page.select('a[href]') if f'/flux/{REF}/' in x['href']]
    assert _lignes(db_test) == avant
    donnees = _formulaire(saisie, b, '900.00', '80.00', mois=MOIS)
    sans_recharger = app_test.post('/flux/ajouter', data=donnees, headers=NAV)
    assert sans_recharger.status_code == 422 and sans_recharger.get_json()['etat'] == 'refus'
    assert _message(REF) in sans_recharger.get_json()['messages']
