"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup

from services.cartographie_patrimoine import construire_cartographie_patrimoine
from tests.test_vc02_operations_contextuelles import rendu

def _semer(db, loyer_revise, charges_revisees):
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO societes(id_societe,nom_societe,archive) VALUES ('LOY-S','Société fictive',0)")
        conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,statut_bien,archive,surface_m2) "
                     "VALUES ('LOY-B','LOY-S','Adresse fictive','Loué',0,45)")
        conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,date_entree_bail,"
                     "loyer_hc_bail,charges_bail,depot_garantie,loyer_hc_indexe,charges_actuelles) "
                     "VALUES ('LOY-L','LOY-B','Dossier fictif','Actif','2024-01-01',66000,3600,66000,?,?)",
                     (loyer_revise, charges_revisees))

def _soupe(client, adresse):
    reponse = client.get(adresse, follow_redirects=True)
    assert reponse.status_code == 200, adresse
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _locataire_de_la_carte():
    donnees = construire_cartographie_patrimoine()
    biens = [b for s in donnees['societes'] for b in s['biens'] if b['id_bien'] == 'LOY-B']
    return biens[0]['locataire_actif']

def _total_de_la_liste(client):
    with rendu(client) as captures:
        assert client.get('/locataires').status_code == 200
    contexte = next(c for _, c in captures if 'locataires' in c)
    return next(l['_total_actuel'] for l in contexte['locataires'] if l['id_locataire'] == 'LOY-L')

@pytest.mark.parametrize('loyer_revise, charges_revisees, loyer, charges, total, lu', [
    (69637, 0, 69637, 3600, 73237, '732,37'),
    (69637, 4000, 69637, 4000, 73637, '736,37'),
    (0, 4000, 66000, 4000, 70000, '700,00'),
    (0, 0, 66000, 3600, 69600, '696,00'),
])
def test_la_carte_le_portefeuille_et_l_accueil_montrent_le_loyer_de_la_liste(app_test, db_test, loyer_revise,
                                                                            charges_revisees, loyer, charges, total, lu):
    _semer(db_test, loyer_revise, charges_revisees)
    assert _total_de_la_liste(app_test) == total
    vu = _locataire_de_la_carte()
    assert (vu['loyer_hc_cents'], vu['charges_cents'], vu['loyer_cc_cents']) == (loyer, charges, total)
    assert vu['depot_garantie_cents'] == 66000
    for adresse in ('/', '/portefeuille'):
        mensuels = [' '.join(e.get_text(' ').split()) for e in _soupe(app_test, adresse).select('.pat-money')]
        assert any(m.startswith(lu) and m.endswith('/ mois CC') for m in mensuels), (adresse, mensuels)
