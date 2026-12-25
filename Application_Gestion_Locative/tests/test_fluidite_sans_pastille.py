"""Documentation retirée de la version publique."""
import re
from pathlib import Path

import pytest

import db.alertes as alertes
import services.taches_a_faire as taf

PAGES_SANS_COMPTE = ['/biens', '/locataires', '/quittances']

@pytest.fixture
def calculs(monkeypatch):
    """Documentation retirée de la version publique."""
    liste = []
    vraie = taf.construire_actions_a_traiter

    def espion(*args, **kwargs):
        liste.append(kwargs.get('id_societe'))
        return vraie(*args, **kwargs)

    monkeypatch.setattr(taf, 'construire_actions_a_traiter', espion)
    return liste

@pytest.fixture
def lectures_alertes(monkeypatch):
    """Documentation retirée de la version publique."""
    liste = []
    vraie = alertes._cache_get

    def espion(cle):
        liste.append(cle[0])
        return vraie(cle)

    monkeypatch.setattr(alertes, '_cache_get', espion)
    return liste

@pytest.mark.parametrize('adresse', PAGES_SANS_COMPTE)
def test_une_page_sans_taches_ne_les_calcule_pas(app_test, db_test, calculs, adresse):
    reponse = app_test.get(adresse)
    assert reponse.status_code == 200
    assert calculs == []

@pytest.mark.parametrize('adresse', PAGES_SANS_COMPTE)
def test_une_page_sans_alertes_ne_les_calcule_pas(app_test, db_test, lectures_alertes, adresse):
    reponse = app_test.get(adresse)
    assert reponse.status_code == 200
    assert lectures_alertes == []

def test_la_page_des_taches_les_calcule_toujours(app_test, db_test, calculs):
    """Documentation retirée de la version publique."""
    assert app_test.get('/a-traiter').status_code == 200
    assert calculs

def test_la_page_des_alertes_les_calcule_toujours(app_test, db_test, lectures_alertes):
    """Documentation retirée de la version publique."""
    assert app_test.get('/alertes', follow_redirects=True).status_code == 200
    assert 'get_toutes_alertes' in lectures_alertes

@pytest.mark.parametrize('nom', ['taches_a_faire_count', 'alertes_count', 'navigation_accueil_historique'])
def test_aucun_gabarit_n_attend_plus_ce_nom(nom):
    """Documentation retirée de la version publique."""
    gabarits = Path(__file__).resolve().parents[1] / 'templates'
    fichiers = list(gabarits.rglob('*.html'))
    assert fichiers
    lecteurs = [f.name for f in fichiers
                if re.search(rf'\b{nom}\b', re.sub(r'\{#.*?#\}', '', f.read_text(encoding='utf-8'), flags=re.S))]
    assert lecteurs == []
