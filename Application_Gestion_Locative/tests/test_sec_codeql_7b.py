"""Documentation retirée de la version publique."""
import ast
import builtins
import io
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
DOSSIER_APP = os.path.dirname(DOSSIER_TESTS)

class _Arret(Exception):
    """Documentation retirée de la version publique."""

def _lire(chemin_relatif):
    with open(os.path.join(DOSSIER_APP, *chemin_relatif.split('/')), encoding='utf-8') as f:
        return f.read()

def _fonction(chemin_relatif, nom):
    arbre = ast.parse(_lire(chemin_relatif))
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.FunctionDef) and noeud.name == nom:
            return noeud
    raise AssertionError(f"fonction {nom} introuvable dans {chemin_relatif}")

def _url(endpoint, **valeurs):
    import app as flask_app_module
    from flask import url_for
    with flask_app_module.app.test_request_context():
        return url_for(endpoint, **valeurs)

_EXTENSIONS_ATTENDUES = {'.pdf', '.jpg', '.jpeg', '.png', '.webp'}

def test_e2_table_des_extensions_est_celle_des_signatures():
    """Documentation retirée de la version publique."""
    import routes.documents_import as docimp
    assert set(docimp._EXTENSIONS_IMPORT) == set(docimp._MAGIC_BYTES_PAR_EXT)
    assert set(docimp._EXTENSIONS_IMPORT) == _EXTENSIONS_ATTENDUES
    assert all(cle == valeur for cle, valeur in docimp._EXTENSIONS_IMPORT.items())
    assert '.exe' not in docimp._EXTENSIONS_IMPORT

@pytest.mark.parametrize('nom, attendu', [
    ('piece.PDF', '.pdf'),
    ('scan.jpeg', '.jpeg'),
    ('x.webp', '.webp'),
    ('a.b.png', '.png'),
    ('sans_point', ''),
    ('piece.pdf/../../autre', ''),
    ('piece.exe', ''),
    ('piece.', ''),
    ('', ''),
])
def test_e1_extension_normalisee_rend_une_valeur_de_la_table_ou_vide(nom, attendu):
    """Documentation retirée de la version publique."""
    import routes.documents_import as docimp
    resultat = docimp._extension_normalisee(nom)
    assert resultat == attendu
    assert resultat == '' or resultat in set(docimp._EXTENSIONS_IMPORT.values())

@pytest.mark.parametrize('nom, contenu, message', [
    ('piece.exe', b'contenu fictif',
     "Extension non autorisee : .exe. Attendu : PDF, JPG, JPEG, PNG, WEBP."),
    ('piece.EXE', b'contenu fictif',
     "Extension non autorisee : .exe. Attendu : PDF, JPG, JPEG, PNG, WEBP."),
    ('sans_point', b'contenu fictif',
     "Extension non autorisee : (aucune). Attendu : PDF, JPG, JPEG, PNG, WEBP."),
    ('piece.', b'contenu fictif',
     "Extension non autorisee : .. Attendu : PDF, JPG, JPEG, PNG, WEBP."),
    ('piece.pdf', b'contenu fictif',
     "Signature du fichier incompatible avec son extension (.pdf). Fichier potentiellement corrompu ou usurpe."),
])
def test_e3_messages_de_refus_gardent_leur_texte(nom, contenu, message):
    """Documentation retirée de la version publique."""
    import routes.documents_import as docimp
    assert docimp._verifier_fichier_importable(contenu, nom) == (False, message)

def test_e3_fichiers_admis_restent_admis():
    """Documentation retirée de la version publique."""
    import routes.documents_import as docimp
    assert docimp._verifier_fichier_importable(b'%PDF-1.4 fictif', 'Piece.PDF') == (True, '')
    assert docimp._verifier_fichier_importable(b'\xff\xd8\xff\xe0 fictif', 'photo.JPG') == (True, '')
    assert docimp._verifier_fichier_importable(b'\x89PNG\r\n\x1a\n fictif', 'a.b.png') == (True, '')

@pytest.fixture
def import_stockage(tmp_path, monkeypatch, app_test):
    """Documentation retirée de la version publique."""
    import routes.documents_import as docimp
    racine = tmp_path / 'import'
    racine.mkdir()
    monkeypatch.setattr(docimp, 'UPLOAD_DIR', str(racine))
    monkeypatch.setattr(docimp, 'get_document_par_hash_md5', lambda empreinte: None)
    monkeypatch.setattr(docimp, '_contexte_import', lambda *args, **kwargs: None)
    ecritures = []
    open_d_origine = builtins.open

    def _open_espionne(chemin, mode='r', *args, **kwargs):
        if 'w' in mode:
            ecritures.append(os.path.realpath(chemin))
            raise _Arret()
        return open_d_origine(chemin, mode, *args, **kwargs)

    monkeypatch.setattr(docimp, 'open', _open_espionne, raising=False)
    return racine, ecritures, app_test

@pytest.mark.parametrize('nom, contenu, extension', [
    ('piece.PDF', b'%PDF-1.4 fictif', '.pdf'),
    ('photo.JPG', b'\xff\xd8\xff\xe0 fictif', '.jpg'),
])
def test_s1_import_ecrit_sous_upload_dir_annee_id_extension(import_stockage, nom, contenu, extension):
    """Documentation retirée de la version publique."""
    racine, ecritures, client = import_stockage
    try:
        client.post(_url('documents.documents_importer_analyser'), data={
            'fichier': (io.BytesIO(contenu), nom)}, content_type='multipart/form-data')
    except _Arret:
        pass
    assert len(ecritures) == 1
    ecrit = Path(ecritures[0])
    assert ecrit.parent == Path(os.path.realpath(str(racine))) / str(datetime.now().year)
    assert re.fullmatch(r'DOC-[0-9A-F]{10}' + re.escape(extension), ecrit.name)

_SUFFIXES_OCR_ATTENDUS = {
    'pdf': '.pdf', 'png': '.png', 'jpg': '.jpg', 'jpeg': '.jpeg',
    'tiff': '.tiff', 'tif': '.tif', 'bmp': '.bmp', 'webp': '.webp',
}

def test_o1_table_des_suffixes_ocr_est_celle_des_extensions():
    """Documentation retirée de la version publique."""
    import routes.parametres as par
    from helpers import EXTENSIONS_OCR
    assert set(par._SUFFIXES_OCR) == set(EXTENSIONS_OCR)
    assert par._SUFFIXES_OCR == _SUFFIXES_OCR_ATTENDUS

def test_o1_le_suffixe_est_lu_dans_la_table_pas_construit():
    """Documentation retirée de la version publique."""
    fonction = _fonction('routes/parametres.py', 'ocr_analyser')
    affectations = [n for n in ast.walk(fonction) if isinstance(n, ast.Assign)
                    and any(isinstance(c, ast.Name) and c.id == 'suffixe' for c in n.targets)]
    assert len(affectations) == 1
    valeur = affectations[0].value
    assert not isinstance(valeur, ast.JoinedStr)
    noms = {n.id for n in ast.walk(valeur) if isinstance(n, ast.Name)}
    assert '_SUFFIXES_OCR' in noms

@pytest.fixture
def ocr_espion(monkeypatch, app_test):
    from services import lecture_ia
    monkeypatch.setattr(lecture_ia, 'lecture_ia_active', lambda: True)
    appels = []

    def _faux_fichier_temporaire(*args, **kwargs):
        appels.append(kwargs)
        raise _Arret()

    monkeypatch.setattr(tempfile, 'NamedTemporaryFile', _faux_fichier_temporaire)
    return appels, app_test

def _envoyer_ocr(client, nom):
    try:
        return client.post(_url('parametres.ocr_analyser'), data={
            'type_document': 'autre', 'document': (io.BytesIO(b'contenu fictif'), nom)},
            content_type='multipart/form-data')
    except _Arret:
        return None

def test_o1_fichier_temporaire_ocr_garde_son_suffixe(ocr_espion):
    """Documentation retirée de la version publique."""
    appels, client = ocr_espion
    _envoyer_ocr(client, 'scan.PNG')
    assert len(appels) == 1
    assert appels[0]['suffix'] == '.png'

def test_o1_extension_refusee_garde_son_message(ocr_espion):
    """Documentation retirée de la version publique."""
    appels, client = ocr_espion
    reponse = _envoyer_ocr(client, 'x.exe')
    assert appels == []
    assert "Format non supporté (exe). Utilisez PDF, PNG, JPG, TIFF." in reponse.get_data(as_text=True)

_COLONNES_TRI = {
    'mois_facturation', 'identite_complete', 'adresse_complete', 'id_societe', 'total_appele',
    'total_encaisse_reel', 'solde_comptable', 'statut_paiement', 'id_locataire', 'date_encaissement',
}

_FLUX_ATTENDUS = {
    'mois_facturation':    ['FLX-7B-1', 'FLX-7B-2', 'FLX-7B-3'],
    'identite_complete':   ['FLX-7B-2', 'FLX-7B-3', 'FLX-7B-1'],
    'adresse_complete':    ['FLX-7B-3', 'FLX-7B-1', 'FLX-7B-2'],
    'id_societe':          ['FLX-7B-2', 'FLX-7B-3', 'FLX-7B-1'],
    'total_appele':        ['FLX-7B-1', 'FLX-7B-3', 'FLX-7B-2'],
    'total_encaisse_reel': ['FLX-7B-3', 'FLX-7B-1', 'FLX-7B-2'],
    'solde_comptable':     ['FLX-7B-3', 'FLX-7B-2', 'FLX-7B-1'],
    'statut_paiement':     ['FLX-7B-3', 'FLX-7B-1', 'FLX-7B-2'],
    'id_locataire':        ['FLX-7B-3', 'FLX-7B-1', 'FLX-7B-2'],
    'date_encaissement':   ['FLX-7B-2', 'FLX-7B-3', 'FLX-7B-1'],
}

@pytest.fixture
def trois_flux(db_test):
    from db import core as db_core
    societes = {1: 'SOC-7B-3', 2: 'SOC-7B-1', 3: 'SOC-7B-2'}
    adresses = {1: 'Adresse fictive 2', 2: 'Adresse fictive 3', 3: 'Adresse fictive 1'}
    noms = {1: 'Locataire fictif C', 2: 'Locataire fictif A', 3: 'Locataire fictif B'}
    locataires = {1: 'LOC-7B-2', 2: 'LOC-7B-3', 3: 'LOC-7B-1'}
    flux = {
        1: ('2026-01', 100, 20, 30, 'Partiel', '2026-03-05'),
        2: ('2026-02', 300, 50, 20, 'Soldé', '2026-01-05'),
        3: ('2026-03', 200, 10, 10, 'Impayé', '2026-02-05'),
    }
    for i in (1, 2, 3):
        db_core.execute("INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                        (societes[i], f"Societe fictive {i}"))
        db_core.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base) "
            "VALUES (?, ?, ?, 50, 60000)", (f"BIEN-7B-{i}", societes[i], adresses[i]))
        db_core.execute(
            "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire) "
            "VALUES (?, ?, ?, 'Actif')", (locataires[i], noms[i], f"BIEN-7B-{i}"))
        mois, appele, encaisse, solde, statut, date_enc = flux[i]
        db_core.execute(
            "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
            "total_appele, total_encaisse_reel, solde_comptable, statut_paiement, date_encaissement, archive, rapproche) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0)",
            (f"FLX-7B-{i}", mois, locataires[i], appele, appele, encaisse, solde, statut, date_enc))
    return db_core

def _ids(lignes):
    return [ligne['id_transaction'] for ligne in lignes]

def test_q_table_des_tris_est_celle_de_la_liste_blanche():
    """Documentation retirée de la version publique."""
    from db import entites
    attendu = {cle: cle for cle in _COLONNES_TRI}
    attendu['id_societe'] = 'b.id_societe'
    assert entites._TRIS_SQL_FLUX == attendu

@pytest.mark.parametrize('cle', sorted(_COLONNES_TRI))
def test_q_chaque_cle_admise_trie_comme_aujourd_hui(trois_flux, cle):
    """Documentation retirée de la version publique."""
    import database
    attendu = _FLUX_ATTENDUS[cle]
    assert _ids(database.get_flux(tri=cle, ordre='ASC')) == attendu
    assert _ids(database.get_flux(tri=cle, ordre='DESC')) == list(reversed(attendu))

@pytest.mark.parametrize('cle', ["mois_facturation; DROP TABLE flux_financiers", "1", "", "id_transaction",
                                 "f.total_appele", None])
def test_q_cle_inconnue_trie_par_defaut_sans_erreur(trois_flux, cle):
    """Documentation retirée de la version publique."""
    import database
    assert _ids(database.get_flux(tri=cle, ordre='ASC')) == _FLUX_ATTENDUS['mois_facturation']
    assert _ids(database.get_flux(tri=cle)) == list(reversed(_FLUX_ATTENDUS['mois_facturation']))
    assert len(trois_flux.fetchall("SELECT id_transaction FROM flux_financiers")) == 3

def test_q1_la_requete_de_get_flux_n_interpole_aucun_parametre():
    """Documentation retirée de la version publique."""
    fonction = _fonction('db/entites.py', 'get_flux')
    admis = {'colonne', 'ordre', 'where', 'limite_sql'}
    interpoles = set()
    for noeud in ast.walk(fonction):
        if isinstance(noeud, ast.JoinedStr):
            for partie in noeud.values:
                if isinstance(partie, ast.FormattedValue):
                    interpoles |= {n.id for n in ast.walk(partie.value) if isinstance(n, ast.Name)}
    assert interpoles, "la requête de get_flux n'interpole plus rien : test à revoir"
    assert interpoles <= admis
    affectations = [n for n in ast.walk(fonction) if isinstance(n, ast.Assign)
                    and any(isinstance(c, ast.Name) and c.id == 'colonne' for c in n.targets)]
    assert len(affectations) == 1
    noms = {n.id for n in ast.walk(affectations[0].value) if isinstance(n, ast.Name)}
    assert '_TRIS_SQL_FLUX' in noms

ANALYSES_DU_FICHIER_IMPORTE = {'analyser_extractibilite_pdf', 'transcrire_pdf_via_nanonets',
                               'analyser_document_extraction_pure', 'analyser_document'}

def test_r2_chaque_analyse_lit_le_chemin_garde():
    """Documentation retirée de la version publique."""
    fonction = _fonction('routes/documents_import.py', 'documents_importer_analyser')
    appels = [n for n in ast.walk(fonction) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
              and n.func.id in ANALYSES_DU_FICHIER_IMPORTE]
    assert len(appels) == 8, [a.func.id for a in appels]
    for appel in appels:
        premier = appel.args[0] if appel.args else None
        assert isinstance(premier, ast.Name) and premier.id == 'cible_stockage', (appel.func.id, appel.lineno)
