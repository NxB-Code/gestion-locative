"""Documentation retirée de la version publique."""
import io
import itertools
import sqlite3
from contextlib import closing

import pytest
from bs4 import BeautifulSoup

from db.familles_types_documents import FAMILLES_PAR_ORIGINE
from tests.test_mission_p5_a3_3b_import_ia import client_app, db_import  # noqa: F401  (fixtures partagées)

ARTISAN, SYNDIC = 'art_imp', 'syn_imp'
_numero = itertools.count(1)

@pytest.fixture
def imports(client_app, db_import, tmp_path, monkeypatch):  # noqa: F811
    """Documentation retirée de la version publique."""
    monkeypatch.setenv('GESTION_LOCATIVE_HORS_IA', '1')
    for module in ('routes.documents_import', 'routes.documents'):
        monkeypatch.setattr(module + '.UPLOAD_DIR', str(tmp_path / 'pieces'), raising=False)
    client_app.db_path = db_import['db_path']
    ecrire(client_app, "INSERT INTO artisans (id_artisan, nom) VALUES (?, 'Artisan Fictif')", ARTISAN)
    ecrire(client_app, "INSERT INTO syndics (id_syndic, nom) VALUES (?, 'Syndic Fictif')", SYNDIC)
    return client_app

SOURCES = {'locataire': 'loc_imp_X', 'bien': 'bien_imp_A', 'societe': 'soc_imp', 'artisan': ARTISAN,
           'syndic': SYNDIC}

def ecrire(client, requete, *valeurs):
    with closing(sqlite3.connect(client.db_path)) as base:
        base.execute(requete, valeurs)
        base.commit()

def lignes(client, requete, *valeurs):
    with closing(sqlite3.connect(client.db_path)) as base:
        base.row_factory = sqlite3.Row
        return [dict(ligne) for ligne in base.execute(requete, valeurs)]

def analyser(client, **champs):
    """Documentation retirée de la version publique."""
    contenu = f'%PDF-1.4\n%piece fictive {next(_numero)}\n%%EOF\n'.encode()
    reponse = client.post('/documents/importer/analyser', content_type='multipart/form-data',
                          data={'fichier': (io.BytesIO(contenu), 'fictif.pdf'), **champs})
    adresse = reponse.headers.get('Location', '')
    assert reponse.status_code == 302 and '/documents/importer/preview/' in adresse, (reponse.status_code, adresse)
    return adresse

def liste(reponse, nom):
    """Documentation retirée de la version publique."""
    select = BeautifulSoup(reponse.data, 'html.parser').select_one(f'select[name="{nom}"]')
    option = select.select_one('option[selected]') or select.select_one('option')
    return select, option.get('value', ''), option.get_text(strip=True)

def type_montre(client, adresse):
    page = client.get(adresse)
    assert page.status_code == 200
    return liste(page, 'type_document')

def sauvegarder(client, adresse, **champs):
    id_session = adresse.split('?')[0].rsplit('/', 1)[-1]
    return client.post('/documents/importer/sauvegarder', data={'id_session': id_session, **champs})

def dernier_type(client):
    return lignes(client, "SELECT type_document FROM documents ORDER BY rowid DESC LIMIT 1")[0]['type_document']

@pytest.mark.parametrize('origine', sorted(SOURCES))
def test_chaque_type_de_la_premiere_page_est_preselectionne_puis_ecrit(imports, origine):
    ecarts = []
    for type_choisi in FAMILLES_PAR_ORIGINE[origine]:
        adresse = analyser(imports, origine=origine, id_entite_source=SOURCES[origine], bien='bien_imp_A',
                           type_document_selectionne=type_choisi)
        _select, montre, _libelle = type_montre(imports, adresse)
        if montre != type_choisi:
            ecarts.append((type_choisi, montre))
            continue
        assert sauvegarder(imports, adresse, type_document=montre, id_bien='bien_imp_A').status_code == 302
        assert dernier_type(imports) == type_choisi
    assert not ecarts, f'(choisi à la première page, montré à la seconde) : {ecarts}'

def test_la_liste_est_requise_et_commence_par_une_option_vide(imports):
    select, montre, libelle = type_montre(imports, analyser(imports, bien='bien_imp_A'))
    assert select.has_attr('required')
    premiere = select.select_one('option')
    assert (premiere.get('value'), premiere.get_text(strip=True)) == ('', '— Choisir —')
    assert (montre, libelle) == ('Autre', 'Autre')
    from routes.documents import _liste_types_document
    offertes = [o.get('value') for o in select.select('option')][1:]
    assert offertes == [valeur for valeur, _ in _liste_types_document()]

def test_une_cle_technique_de_completude_est_traduite_aux_deux_pages(imports):
    from routes.documents import _type_document_preselection_canonique
    attendu = _type_document_preselection_canonique('diagnostic_dpe')[0]
    assert attendu and attendu != 'diagnostic_dpe'
    page = imports.get('/documents/importer?origine=bien&id_entite=bien_imp_A&type_document=diagnostic_dpe')
    assert page.status_code == 200
    _select, montre, _libelle = liste(page, 'type_document_selectionne')
    assert montre == attendu
    adresse = analyser(imports, origine='bien', id_entite_source='bien_imp_A', bien='bien_imp_A',
                       type_document_prefer='diagnostic_dpe')
    assert type_montre(imports, adresse)[1] == attendu

@pytest.mark.parametrize(('code', 'libelle'), [('facture', 'Facture'), ('bail', 'Bail')])
def test_une_valeur_hors_catalogue_reste_offerte_et_choisie(imports, code, libelle):
    adresse = analyser(imports, bien='bien_imp_A', type_document_prefer=code)
    _select, montre, affiche = type_montre(imports, adresse)
    assert (montre, affiche) == (code, libelle)
    assert sauvegarder(imports, adresse, type_document=montre, id_bien='bien_imp_A').status_code == 302
    assert dernier_type(imports) == code

def test_un_refus_reaffiche_le_type_poste_puis_le_renvoi_l_ecrit(imports):
    adresse = analyser(imports, bien='bien_imp_A')
    refus = sauvegarder(imports, adresse, type_document='Appel de fonds', id_bien='bien_imp_A', annee_document='abc')
    assert refus.status_code == 200
    _select, montre, _libelle = liste(refus, 'type_document')
    assert montre == 'Appel de fonds'
    assert lignes(imports, "SELECT COUNT(*) AS n FROM documents")[0]['n'] == 0
    assert sauvegarder(imports, adresse, type_document=montre, id_bien='bien_imp_A').status_code == 302
    assert dernier_type(imports) == 'Appel de fonds'

def test_lecture_allumee_mais_indisponible_le_type_choisi_reste(imports, monkeypatch):
    from database import set_parametre
    from services import scan_detector
    from services.ia import gemma_import_client
    monkeypatch.delenv('GESTION_LOCATIVE_HORS_IA', raising=False)
    set_parametre('gemma_actif', '1')
    monkeypatch.setattr(scan_detector, 'analyser_extractibilite_pdf', lambda chemin: {'est_scan_degrade': False})
    monkeypatch.setattr(gemma_import_client, '_detecter_ollama', lambda: [])
    adresse = analyser(imports, bien='bien_imp_A', type_document_selectionne='Devis')
    assert type_montre(imports, adresse)[1] == 'Devis'

def test_un_appel_de_fonds_importe_depuis_un_syndic_offre_son_controle(imports):
    adresse = analyser(imports, origine='syndic', id_entite_source=SYNDIC, bien='bien_imp_A',
                       type_document_selectionne='Appel de fonds')
    montre = type_montre(imports, adresse)[1]
    assert sauvegarder(imports, adresse, type_document=montre, id_bien='bien_imp_A').status_code == 302
    id_document = lignes(imports, "SELECT id_document FROM documents")[0]['id_document']
    fiche = imports.get(f'/documents/{id_document}/modifier?vue_fiche=lecture')
    assert fiche.status_code == 200
    bouton = BeautifulSoup(fiche.data, 'html.parser').select_one('[data-testid="document-bouton-controle"]')
    assert bouton is not None and bouton.get_text(strip=True) == 'Contrôler cet appel'
