"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup

from db.alertes import get_toutes_alertes
from services.taches_a_faire import get_taches_a_faire

MESSAGE = 'Loyer au-dessus du plafond'
CAS = [
    pytest.param(85000, 72000, '130,00 €', id='pilote'),
    pytest.param(72040, 72000, '0,40 €', id='moins_d_un_euro'),
    pytest.param(210055, 80000, '1 300,55 €', id='milliers_et_centimes'),
]

def _bien(db, loyer, majore):
    with sqlite3.connect(db) as c:
        c.execute("INSERT INTO societes(id_societe,nom_societe) VALUES ('A','Fictive A')")
        c.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2,regime_location,zone_tendue,loyer_hc_base,"
                  "loyer_reference,loyer_reference_majore,complement_loyer) VALUES ('BZ','A','9 rue Fictive',50,'vide',1,?,60000,?,0)",
                  (loyer, majore))

def _plat(texte):
    return ' '.join(texte.split())

@pytest.mark.parametrize('loyer, majore, attendu', CAS)
def test_a_faire_dit_le_depassement_en_euros(db_test, app_test, loyer, majore, attendu):
    _bien(db_test, loyer, majore)
    phrase = f'{MESSAGE} — 9 rue Fictive (dépassement {attendu})'
    assert [_plat(a['message']) for a in get_toutes_alertes() if a['message'].startswith(MESSAGE)] == [phrase]
    assert len([t for t in get_taches_a_faire() if MESSAGE in str(t)]) == 1
    page = BeautifulSoup(app_test.get('/a-traiter').get_data(as_text=True), 'html.parser')
    assert phrase in _plat(page.get_text())

def test_un_loyer_egal_au_plafond_ne_leve_rien(db_test, app_test):
    _bien(db_test, 72000, 72000)
    assert not [a for a in get_toutes_alertes() if a['message'].startswith(MESSAGE)]
    assert MESSAGE not in app_test.get('/a-traiter').get_data(as_text=True)
