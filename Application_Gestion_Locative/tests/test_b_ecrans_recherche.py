"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup

from tests.test_espace_documents import _construire, _par_cle, bibliotheque  # noqa: F401  (fixture importée nommément)

@pytest.fixture
def avec_un_bail(bibliotheque):
    client, db = bibliotheque
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,"
                     "date_entree_bail,archive) VALUES ('DOC-L9','DOC-B1','Camille Dupont','Actif','2026-01-01',0)")
        conn.execute("INSERT INTO documents(id_document,type_entite,id_entite,type_document,nom_fichier,nom_affiche,"
                     "date_emission,statut,archive) VALUES ('D-BAILD','locataire','DOC-L9','Bail','contrat.pdf',"
                     "'contrat.pdf','2026-09-03','Valide',0)")
    return client, db

def _trouves(client, recherche):
    return set(_par_cle(_construire(client, recherche=recherche)))

@pytest.mark.parametrize('recherche', ('bail dupont', 'Dupont BAIL', '  bail    camille  '))
def test_le_type_et_le_nom_trouvent_le_bail_de_ce_locataire(avec_un_bail, recherche):
    client, _ = avec_un_bail
    assert _trouves(client, recherche) == {'D-BAILD'}

@pytest.mark.parametrize('nom, tape', [
    ('Camille BÉRANGER', 'beranger'),
    ('Camille BERANGER', 'béranger'),
    ('Camille Lefèvre', 'lefevre'),
    ('Camille Lefevre', 'LEFÈVRE'),
])
def test_les_accents_ne_comptent_pas_ni_d_un_cote_ni_de_l_autre(avec_un_bail, nom, tape):
    client, db = avec_un_bail
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE locataires SET identite_complete=? WHERE id_locataire='DOC-L9'", (nom,))
    assert _trouves(client, f'{tape} bail') == {'D-BAILD'}

def test_un_mot_seul_cherche_comme_avant(avec_un_bail):
    client, _ = avec_un_bail
    assert _trouves(client, 'bail') == {'D-S2', 'D-BAILD'}

def test_un_mot_absent_partout_ne_trouve_rien(avec_un_bail):
    client, _ = avec_un_bail
    assert _trouves(client, 'bail introuvable') == set()

def test_des_espaces_seuls_ne_font_pas_une_recherche(avec_un_bail):
    client, _ = avec_un_bail
    assert _trouves(client, '   ') == _trouves(client, '')

def test_par_l_ecran_documents(avec_un_bail):
    client, _ = avec_un_bail
    reponse = client.get('/espace/documents?q=bail+dupont')
    assert reponse.status_code == 200
    soupe = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    assert [' '.join(s.get_text(' ').split()) for s in soupe.select('.eo-liste .eo-ligne strong')] == ['contrat.pdf']
