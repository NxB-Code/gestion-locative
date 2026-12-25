"""Documentation retirée de la version publique."""
import html
import io
import os
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup

from tests.test_chasse_import_type import (  # noqa: F401  (fixtures et gestes partagés)
    ARTISAN, SYNDIC, analyser, client_app, db_import, ecrire, imports, lignes, sauvegarder,
)

SANS_BIEN = [('societe', 'soc_imp', '/societes/soc_imp/modifier'),
             ('artisan', ARTISAN, f'/artisans/{ARTISAN}/modifier'),
             ('syndic', SYNDIC, f'/syndics/{SYNDIC}')]
TOUS = ['bien_autre', 'bien_imp_A', 'bien_imp_B']

@pytest.fixture
def parc(imports):  # noqa: F811
    """Documentation retirée de la version publique."""
    ecrire(imports, "INSERT INTO societes (id_societe, nom_societe) VALUES ('soc_autre', 'SCI Autre Fictive')")
    ecrire(imports, "INSERT INTO societes (id_societe, nom_societe) VALUES ('soc_vide', 'SCI Sans Bien Fictive')")
    ecrire(imports, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2) "
                    "VALUES ('bien_autre', 'soc_autre', '1 rue Fictive', 20)")
    return imports

def formulaire(client, **args):
    page = client.get('/documents/importer', query_string=args)
    assert page.status_code == 200, (page.status_code, page.data[:300])
    return BeautifulSoup(page.data, 'html.parser')

def biens_offerts(soupe, nom='bien'):
    select = soupe.select_one(f'select[name="{nom}"]')
    return sorted(o.get('value') for o in select.select('option') if o.get('value'))

def documents(client):
    return lignes(client, "SELECT * FROM documents")

def liaisons(client):
    return [ligne['id_bien'] for ligne in lignes(client, "SELECT id_bien FROM document_biens")]

@pytest.mark.parametrize(('origine', 'source', 'fiche'), SANS_BIEN + [('societe', 'soc_vide',
                                                                       '/societes/soc_vide/modifier')])
def test_sans_aucun_bien_la_piece_va_sur_la_fiche_d_origine(parc, origine, source, fiche):
    soupe = formulaire(parc, origine=origine, id_entite=source)
    assert not soupe.select_one('select[name="bien"]').has_attr('required')
    adresse = analyser(parc, origine=origine, id_entite_source=source)
    page = BeautifulSoup(parc.get(adresse).data, 'html.parser')
    assert not page.select_one('select[name="id_bien"]').has_attr('required')
    reponse = sauvegarder(parc, adresse, type_document='Autre', id_bien='', annee_document='2031')
    assert reponse.status_code == 302 and urlsplit(reponse.headers['Location']).path == fiche
    [document] = documents(parc)
    assert (document['type_entite'], document['id_entite']) == (origine, source)
    assert liaisons(parc) == []
    assert os.path.isfile(document['chemin_fichier_absolu'])
    assert os.path.basename(os.path.dirname(document['chemin_fichier_absolu'])) == '2031'
    assert lignes(parc, "SELECT COUNT(*) AS n FROM journal_audit WHERE entite_id = ?",
                  document['id_document'])[0]['n'] == 1

def test_depuis_une_societe_avec_son_bien_le_bien_reste_une_liaison(parc):
    adresse = analyser(parc, origine='societe', id_entite_source='soc_imp', bien='bien_imp_A')
    reponse = sauvegarder(parc, adresse, type_document='Autre', id_bien='bien_imp_A')
    assert urlsplit(reponse.headers['Location']).path == '/societes/soc_imp/modifier'
    [document] = documents(parc)
    assert (document['type_entite'], document['id_entite']) == ('societe', 'soc_imp')
    assert liaisons(parc) == ['bien_imp_A']

@pytest.mark.parametrize(('origine', 'source', 'attendus'), [
    ('societe', 'soc_imp', ['bien_imp_A', 'bien_imp_B']), ('societe', 'soc_vide', []),
    ('bien', 'bien_imp_B', ['bien_imp_B']), ('locataire', 'loc_imp_X', ['bien_imp_A']),
    ('artisan', ARTISAN, TOUS), ('syndic', SYNDIC, TOUS), ('', '', TOUS)])
def test_la_liste_des_biens_de_la_premiere_page_suit_la_fiche_d_origine(parc, origine, source, attendus):
    args = {'origine': origine, 'id_entite': source} if origine else {}
    assert biens_offerts(formulaire(parc, **args)) == attendus

@pytest.mark.parametrize(('envoi', 'garde', 'message'), [
    ({'origine': 'societe', 'id_entite_source': 'soc_imp', 'bien': 'bien_autre'},
     {'origine': ['societe'], 'id_entite': ['soc_imp']}, "n'appartient pas à la société source"),
    ({'bien': 'bien_imp_B', 'locataire': 'loc_imp_X'}, {}, 'ne correspond pas au bien')])
def test_une_selection_refusee_revient_au_formulaire_avec_son_message(parc, tmp_path, envoi, garde, message):
    reponse = parc.post('/documents/importer/analyser', content_type='multipart/form-data',
                        data={'fichier': (io.BytesIO(b'%PDF-1.4\n%refus fictif\n%%EOF\n'), 'fictif.pdf'), **envoi})
    assert reponse.status_code == 302
    retour = urlsplit(reponse.headers['Location'])
    assert retour.path == '/documents/importer'
    parametres = parse_qs(retour.query)
    assert 'bien' not in parametres and 'locataire' not in parametres
    assert {cle: parametres[cle] for cle in garde} == garde
    page = parc.get(reponse.headers['Location'])
    assert page.status_code == 200 and message in html.unescape(page.get_data(as_text=True))
    assert documents(parc) == []
    assert not list((tmp_path / 'pieces').rglob('*.pdf'))

def test_une_adresse_fausse_tapee_a_la_main_garde_son_400(parc):
    reponse = parc.get('/documents/importer?origine=societe&id_entite=soc_imp&bien=bien_autre')
    assert reponse.status_code == 400

@pytest.mark.parametrize(('origine', 'source', 'fiche'), [
    ('bien', 'bien_imp_A', '/biens/bien_imp_A/modifier'),
    ('locataire', 'loc_imp_X', '/locataires/loc_imp_X/modifier'),
    ('', '', '/biens/bien_imp_A/modifier')])
def test_depuis_un_bien_un_locataire_ou_sans_origine_le_bien_reste_exige(parc, origine, source, fiche):
    args = {'origine': origine, 'id_entite': source} if origine else {}
    assert formulaire(parc, **args).select_one('select[name="bien"]').has_attr('required')
    champs = {'origine': origine, 'id_entite_source': source} if origine else {}
    adresse = analyser(parc, **champs, bien='bien_imp_A')
    assert sauvegarder(parc, adresse, type_document='Autre', id_bien='').status_code == 200
    assert documents(parc) == []
    reponse = sauvegarder(parc, adresse, type_document='Autre', id_bien='bien_imp_A')
    assert urlsplit(reponse.headers['Location']).path == fiche
    [document] = documents(parc)
    assert (document['type_entite'], document['id_entite']) == ('bien', 'bien_imp_A')

def test_un_bien_archive_depuis_sa_fiche_va_jusqu_a_l_enregistrement(parc):
    ecrire(parc, "UPDATE biens SET archive = 1 WHERE id_bien = 'bien_imp_B'")
    assert biens_offerts(formulaire(parc, origine='bien', id_entite='bien_imp_B')) == ['bien_imp_B']
    adresse = analyser(parc, origine='bien', id_entite_source='bien_imp_B', bien='bien_imp_B')
    page = BeautifulSoup(parc.get(adresse).data, 'html.parser')
    assert page.select_one('select[name="id_bien"] option[selected]')['value'] == 'bien_imp_B'
    refus = sauvegarder(parc, adresse, type_document='Autre', id_bien='bien_imp_B', annee_document='abc')
    page = BeautifulSoup(refus.data, 'html.parser')
    assert page.select_one('select[name="id_bien"] option[selected]')['value'] == 'bien_imp_B'
    reponse = sauvegarder(parc, adresse, type_document='Autre', id_bien='bien_imp_B')
    assert urlsplit(reponse.headers['Location']).path == '/biens/bien_imp_B/modifier'
    [document] = documents(parc)
    assert (document['type_entite'], document['id_entite']) == ('bien', 'bien_imp_B')

def test_un_locataire_sans_son_bien_est_refuse_avec_une_issue(parc):
    adresse = analyser(parc, origine='societe', id_entite_source='soc_imp')
    refus = sauvegarder(parc, adresse, type_document='Autre', id_bien='', id_locataire='loc_imp_X')
    assert refus.status_code == 200
    assert 'Choisissez aussi le bien du locataire' in html.unescape(refus.get_data(as_text=True))
    assert documents(parc) == []
    assert sauvegarder(parc, adresse, type_document='Autre', id_bien='', id_locataire='').status_code == 302
    assert len(documents(parc)) == 1
