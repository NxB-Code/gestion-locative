"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup

import db.revision_irl as revision_irl
from db.alertes import get_toutes_alertes
from services.taches_a_faire import get_taches_a_faire

JOUR = date(2027, 1, 15)
MESSAGE = 'Vous pouvez réviser le loyer de '

@pytest.fixture
def deux_baux(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(revision_irl, 'aujourdhui', lambda: JOUR)
    with sqlite3.connect(db_test) as c:
        c.execute("INSERT INTO societes(id_societe,nom_societe) VALUES ('A','Fictive A')")
        for loc, nom, bien in (('LA', 'Fictif Alpha', 'BA'), ('LB', 'Fictif Beta', 'BB')):
            c.execute("INSERT INTO biens(id_bien,id_societe,dpe_classe,surface_m2,regime_location,indice_revision) "
                      "VALUES (?,'A','D',50,'vide','IRL')", (bien,))
            c.execute("INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,date_entree_bail,"
                      "loyer_hc_bail,loyer_hc_indexe,trimestre_irl_ref,periodicite_revision) "
                      "VALUES (?,?,?,'Actif','2022-09-01',100000,100000,'T2-2022','Annuelle')", (loc, nom, bien))
            c.execute("INSERT INTO contrats_revision_irl VALUES (?,1,'continental','T2','2023-09-01',2023,'2022-09-01','2027-01-15',"
                      "'Bail fictif, clause 5','Notification fictive, lettre et preuve d’envoi')", (loc,))
    return db_test

def _plat(texte):
    return ' '.join(texte.split())

def test_l_alerte_mene_a_revision_de_loyer_jamais_a_la_saisie_manuelle(deux_baux, app_test):
    alertes = [a for a in get_toutes_alertes(categorie='loyers') if a['message'].startswith(MESSAGE)]
    assert {a['id_locataire']: a['lien'] for a in alertes} == {'LA': '/revision', 'LB': '/revision'}
    assert not [a for a in get_toutes_alertes() if '/revision/manuelle' in (a.get('lien') or '')]

def test_la_page_ouverte_montre_le_bon_loyer_et_le_bouton_appliquer(deux_baux, app_test):
    (lien,) = {a['lien'] for a in get_toutes_alertes(categorie='loyers') if a['message'].startswith(MESSAGE)}
    reponse = app_test.get(lien)
    assert reponse.status_code == 200
    page = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    for loc in ('LA', 'LB'):
        formulaire = page.select_one(f'form[action$="/revision/{loc}/appliquer"]')
        assert formulaire is not None, loc
        assert formulaire.select_one('input[name="nouveau_loyer"]')['value'] == '101152'
        assert _plat(formulaire.select_one('button').get_text()) == 'Appliquer'
        assert '1 011,52 €' in _plat(formulaire.find_parent('tr').get_text())
    assert '1 092,24' not in _plat(page.get_text())

def test_a_faire_garde_une_tache_par_locataire_avec_le_bon_lien(deux_baux, app_test):
    taches = [t for t in get_taches_a_faire() if MESSAGE in str(t)]
    assert sorted(t['lien_action'] for t in taches) == ['/revision', '/revision']
    page = BeautifulSoup(app_test.get('/a-traiter').get_data(as_text=True), 'html.parser')
    assert page.select('a[href="/revision"]') and not page.select('a[href*="/revision/manuelle"]')
    texte = _plat(page.get_text())
    assert MESSAGE + 'Fictif Alpha' in texte and MESSAGE + 'Fictif Beta' in texte
