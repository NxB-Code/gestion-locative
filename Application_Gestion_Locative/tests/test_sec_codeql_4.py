"""Documentation retirée de la version publique."""
import ast
import builtins
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
DOSSIER_APP = os.path.dirname(DOSSIER_TESTS)
HARNAIS_JS = os.path.join(DOSSIER_TESTS, 'sec_codeql_4_js_harness.js')
NODE = shutil.which('node')
sans_node = pytest.mark.skipif(NODE is None, reason="node absent : les tests JS exécutés sont ignorés")
seulement_windows = pytest.mark.skipif(
    sys.platform != 'win32', reason="la casse des chemins n'est modifiable qu'avec le système de fichiers de Windows")

TYPE_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

class _Arret(Exception):
    """Documentation retirée de la version publique."""

def _lire(chemin_relatif):
    with open(os.path.join(DOSSIER_APP, *chemin_relatif.split('/')), encoding='utf-8') as f:
        return f.read()

def _url(endpoint, **valeurs):
    import app as flask_app_module
    from flask import url_for
    with flask_app_module.app.test_request_context():
        return url_for(endpoint, **valeurs)

class _DossierTrompeur:
    """Documentation retirée de la version publique."""

    def __init__(self, racine, cible):
        self._racine = racine
        self._cible = cible

    def __fspath__(self):
        return str(self._racine)

    def __truediv__(self, nom):
        return self._cible

@pytest.fixture
def balance_isolee(tmp_path, monkeypatch, app_test):
    import routes.comptabilite_import as cimp
    racine = tmp_path / 'attente'
    racine.mkdir()
    voisin = tmp_path / 'attente_autre'
    voisin.mkdir()
    contenu = b'contenu fictif de balance'
    jeton = hashlib.sha256(contenu).hexdigest()
    importations = []
    monkeypatch.setattr(cimp, '_purger', lambda dossier: None)
    monkeypatch.setattr(cimp, '_oublier', lambda dossier, octets: None)
    monkeypatch.setattr(cimp.bi, 'importer_fichier',
                        lambda *args, **kwargs: importations.append(args) or 'BAL-FICTIVE')
    lectures = []
    lecture_d_origine = Path.read_bytes

    def _lecture_espionnee(self):
        lectures.append(str(self))
        return lecture_d_origine(self)

    monkeypatch.setattr(Path, 'read_bytes', _lecture_espionnee)
    return cimp, racine, voisin, contenu, jeton, importations, lectures, app_test

def _enregistrer(client, jeton):
    return client.post(_url('comptabilite_import.import_balance'), data={
        'etape': 'enregistrer', 'jeton': jeton, 'id_societe': 'SOC-T', 'id_exercice': 'EX-T', 'nature': 'cloture'})

def test_p1_import_balance_refuse_un_chemin_voisin_de_la_racine(balance_isolee, monkeypatch):
    """Documentation retirée de la version publique."""
    cimp, racine, voisin, contenu, jeton, importations, lectures, client = balance_isolee
    etranger = voisin / (jeton + '.bin')
    etranger.write_bytes(contenu)
    monkeypatch.setattr(cimp, '_dossier_attente', lambda creer=False: _DossierTrompeur(racine, etranger))
    reponse = _enregistrer(client, jeton)
    assert reponse.status_code == 422
    assert importations == []
    assert str(etranger) not in lectures

def test_p1_import_balance_accepte_un_fichier_sous_la_racine(balance_isolee, monkeypatch):
    """Documentation retirée de la version publique."""
    cimp, racine, voisin, contenu, jeton, importations, lectures, client = balance_isolee
    (racine / (jeton + '.bin')).write_bytes(contenu)
    monkeypatch.setattr(cimp, '_dossier_attente', lambda creer=False: racine)
    reponse = _enregistrer(client, jeton)
    assert reponse.status_code == 302
    assert len(importations) == 1

@pytest.fixture
def import_isole(tmp_path, monkeypatch, app_test):
    import routes.documents_import as docimp
    racine = tmp_path / 'import'
    racine.mkdir()
    voisin = tmp_path / 'import_autre'
    voisin.mkdir()
    monkeypatch.setattr(docimp, 'UPLOAD_DIR', str(racine))
    monkeypatch.setattr(docimp, '_verifier_fichier_importable', lambda contenu, nom: (True, ''))
    monkeypatch.setattr(docimp, 'get_document_par_hash_md5', lambda empreinte: None)
    monkeypatch.setattr(docimp, '_contexte_import', lambda *args, **kwargs: None)
    ecritures = []
    open_d_origine = builtins.open

    def _open_espionne(chemin, mode='r', *args, **kwargs):
        if 'w' in mode:
            ecritures.append(os.path.realpath(chemin))
            if os.path.realpath(chemin).startswith(os.path.realpath(str(racine)) + os.sep):
                raise _Arret()
        return open_d_origine(chemin, mode, *args, **kwargs)

    monkeypatch.setattr(docimp, 'open', _open_espionne, raising=False)
    return docimp, racine, voisin, ecritures, app_test

def _envoyer_piece(client):
    try:
        return client.post(_url('documents.documents_importer_analyser'), data={
            'fichier': (io.BytesIO(b'%PDF-1.4 fictif'), 'piece.pdf')}, content_type='multipart/form-data')
    except _Arret:
        return None

def test_p2_analyser_n_ecrit_rien_hors_de_la_racine(import_isole, monkeypatch):
    """Documentation retirée de la version publique."""
    docimp, racine, voisin, ecritures, client = import_isole
    hors_racine = voisin / 'DOC-FICTIF.pdf'
    monkeypatch.setattr(docimp, '_chemin_stockage_import', lambda annee, id_document, extension: str(hors_racine))
    _envoyer_piece(client)
    assert ecritures == []
    assert not hors_racine.exists()

def test_p2_analyser_ecrit_sous_la_racine(import_isole):
    """Documentation retirée de la version publique."""
    docimp, racine, voisin, ecritures, client = import_isole
    _envoyer_piece(client)
    assert len(ecritures) == 1
    assert ecritures[0].startswith(os.path.realpath(str(racine)) + os.sep)

@pytest.fixture
def deplacement_isole(tmp_path, monkeypatch):
    import routes.documents_import as docimp
    racine = tmp_path / 'import'
    (racine / '2026').mkdir(parents=True)
    voisin = tmp_path / 'import_autre'
    (voisin / '2026').mkdir(parents=True)
    (voisin / '2020').mkdir(parents=True)
    monkeypatch.setattr(docimp, 'UPLOAD_DIR', str(racine))
    deplacements = []
    monkeypatch.setattr(os, 'replace', lambda source, destination: deplacements.append((str(source), str(destination))))

    def _arreter(payload, id_bien):
        raise _Arret()

    monkeypatch.setattr(docimp, '_cible_document_import_ia', _arreter)
    return docimp, racine, voisin, deplacements

def _executer(docimp, chemin_absolu):
    payload = {'chemin_absolu': str(chemin_absolu), 'id_document': 'DOC-FICTIF', 'extension': '.pdf'}
    with pytest.raises(_Arret):
        docimp._executer_ecriture_document_import(payload, 'BIEN-T', '', 'autre', '', '2020-01-01', 2020, 0, 'N1')

def test_p3b_ecriture_ne_deplace_pas_une_source_hors_racine(deplacement_isole):
    """Documentation retirée de la version publique."""
    docimp, racine, voisin, deplacements = deplacement_isole
    source = voisin / '2026' / 'DOC-FICTIF.pdf'
    source.write_bytes(b'x')
    _executer(docimp, source)
    assert deplacements == []

def test_p3a_ecriture_ne_deplace_pas_vers_une_destination_hors_racine(deplacement_isole, monkeypatch):
    """Documentation retirée de la version publique."""
    docimp, racine, voisin, deplacements = deplacement_isole
    source = racine / '2026' / 'DOC-FICTIF.pdf'
    source.write_bytes(b'x')
    hors_racine = voisin / '2020' / 'DOC-FICTIF.pdf'
    monkeypatch.setattr(docimp, '_chemin_stockage_import', lambda annee, id_document, extension: str(hors_racine))
    _executer(docimp, source)
    assert deplacements == []

def test_p3_ecriture_deplace_sous_la_racine(deplacement_isole):
    """Documentation retirée de la version publique."""
    docimp, racine, voisin, deplacements = deplacement_isole
    source = racine / '2026' / 'DOC-FICTIF.pdf'
    source.write_bytes(b'x')
    _executer(docimp, source)
    assert len(deplacements) == 1
    assert deplacements[0][0] == str(source)
    assert deplacements[0][1] == os.path.join(str(racine), '2020', 'DOC-FICTIF.pdf')

@pytest.fixture
def pieces_locataire(tmp_path, monkeypatch, app_test):
    import routes.locataires as loc
    racine = tmp_path / 'uploads'
    racine.mkdir()
    monkeypatch.setattr(loc, 'UPLOAD_DIR', str(racine))
    monkeypatch.setattr(loc, 'get_locataire', lambda id_locataire: {'id_bien_affecte': 'BIEN-T'})
    monkeypatch.setattr(loc, 'valider_document_bail_unique_locataire', lambda *args, **kwargs: None)
    enregistrements = []
    monkeypatch.setattr(loc, 'ajouter_document_enrichi', lambda **kwargs: enregistrements.append(kwargs))
    return loc, racine, enregistrements

def _sauvegarder(loc, id_locataire):
    import app as flask_app_module
    donnees = {'doc_identification': (io.BytesIO(b'contenu fictif'), 'piece.pdf')}
    with flask_app_module.app.test_request_context(method='POST', data=donnees, content_type='multipart/form-data'):
        return loc._sauvegarder_documents_locataire(id_locataire)

def test_p4_pieces_locataire_refuse_un_identifiant_qui_sort_de_la_racine(pieces_locataire, tmp_path):
    """Documentation retirée de la version publique."""
    loc, racine, enregistrements = pieces_locataire
    bilan = _sauvegarder(loc, '../../evil')
    assert bilan['enregistres'] == []
    assert [r['motif'] for r in bilan['refuses']] == ['Dossier documentaire non autorisé.']
    assert enregistrements == []
    assert not (tmp_path / 'evil').exists()

def test_p4_pieces_locataire_ecrit_sous_la_racine(pieces_locataire):
    """Documentation retirée de la version publique."""
    loc, racine, enregistrements = pieces_locataire
    bilan = _sauvegarder(loc, 'LOC-T1')
    assert bilan['enregistres'] == ['piece.pdf']
    assert (racine / 'docs_locataire' / 'LOC-T1' / 'identification' / 'piece.pdf').is_file()
    assert len(enregistrements) == 1

@pytest.fixture
def repertoire_correspondances(tmp_path):
    racine = tmp_path / 'correspondances'
    racine.mkdir()
    voisin = tmp_path / 'correspondances_autre'
    voisin.mkdir()
    return racine, voisin

def test_p5_presentations_refuse_un_nom_qui_sort_du_repertoire(repertoire_correspondances, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal.liasse.correspondance as corr
    racine, voisin = repertoire_correspondances
    (voisin / 'x.csv').write_text('fictif', encoding='utf-8')
    monkeypatch.setattr(corr, 'nom_du_fichier',
                        lambda nature, presentation, millesime: '..' + os.sep + 'correspondances_autre' + os.sep + 'x.csv')
    assert corr.presentations_disponibles('fictive', 2026, repertoire=racine) == ('cerfa',)

class _ChainePiegee(str):
    """Documentation retirée de la version publique."""
    def __format__(self, spec):
        return '..' + os.sep + 'correspondances_autre' + os.sep + 'x'

    def __str__(self):
        return self.__format__('')

class _EntierPiege(int):
    def __format__(self, spec):
        return '..' + os.sep + 'x'

    def __str__(self):
        return self.__format__('')

    __repr__ = __str__

@pytest.mark.parametrize('nature, presentation, millesime', [
    (_ChainePiegee('fictive-A1'), 'cabinet', 2026),
    ('fictive-A1', _ChainePiegee('cabinet'), 2026),
    ('fictive-A1', 'cabinet', _EntierPiege(2026)),
])
def test_r6_le_nom_du_fichier_n_est_fait_que_de_valeurs_du_code(nature, presentation, millesime):
    """Documentation retirée de la version publique."""
    import db.fiscal.liasse.correspondance as corr
    nom = corr.nom_du_fichier(nature, presentation, millesime)
    assert nom == 'fictive-A1_cabinet_2026.csv'
    assert type(nom) is str

def test_r6_la_nature_garde_tous_les_caracteres_admis():
    """Documentation retirée de la version publique."""
    import db.fiscal.liasse.correspondance as corr
    nature = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-'
    assert corr.nom_du_fichier(nature, 'edi', 1000) == f'{nature}_edi_1000.csv'

def test_r6_une_nature_refusee_reste_une_erreur_de_correspondance():
    """Documentation retirée de la version publique."""
    import db.fiscal.liasse.correspondance as corr
    for nature in ('..', 'a/b', 'a\\b', 'é', ''):
        with pytest.raises(corr.ErreurCorrespondance):
            corr.nom_du_fichier(nature, 'cabinet', 2026)

def test_p5_presentations_voit_un_fichier_sous_le_repertoire(repertoire_correspondances):
    """Documentation retirée de la version publique."""
    import db.fiscal.liasse.correspondance as corr
    racine, voisin = repertoire_correspondances
    (racine / 'fictive_cabinet_2026.csv').write_text('fictif', encoding='utf-8')
    assert corr.presentations_disponibles('fictive', 2026, repertoire=racine) == ('cerfa', 'cabinet')

def test_p6_charger_refuse_un_nom_qui_sort_du_repertoire(repertoire_correspondances, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal.liasse.correspondance as corr
    racine, voisin = repertoire_correspondances
    etranger = voisin / 'x.csv'
    etranger.write_text('fictif', encoding='utf-8')
    lectures = []
    lecture_d_origine = Path.read_text

    def _lecture_espionnee(self, *args, **kwargs):
        lectures.append(str(self))
        return lecture_d_origine(self, *args, **kwargs)

    monkeypatch.setattr(Path, 'read_text', _lecture_espionnee)
    monkeypatch.setattr(corr, 'nom_du_fichier',
                        lambda nature, presentation, millesime: '..' + os.sep + 'correspondances_autre' + os.sep + 'x.csv')
    with pytest.raises(corr.ErreurCorrespondance, match='hors du dossier'):
        corr.charger_correspondance('fictive', 'cabinet', 2026, {}, repertoire=racine)
    assert lectures == []

def test_p7_charger_refuse_le_dossier_voisin_au_prefixe_partage(repertoire_correspondances, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal.liasse.correspondance as corr
    racine, voisin = repertoire_correspondances
    (voisin / 'y.csv').write_text('formulaire;code_recu\n', encoding='utf-8')
    monkeypatch.setattr(corr, 'nom_du_fichier',
                        lambda nature, presentation, millesime: '..' + os.sep + 'correspondances_autre' + os.sep + 'y.csv')
    with pytest.raises(ValueError, match='hors du dossier'):
        corr.charger_correspondance('fictive', 'cabinet', 2026, {}, repertoire=racine)

def test_p6_charger_accepte_un_nom_sous_le_repertoire(repertoire_correspondances):
    """Documentation retirée de la version publique."""
    import db.fiscal.liasse.correspondance as corr
    racine, voisin = repertoire_correspondances
    with pytest.raises(ValueError, match='absent'):
        corr.charger_correspondance('fictive', 'cabinet', 2026, {}, repertoire=racine)

@seulement_windows
def test_casse_windows_repertoire_en_minuscules_accepte_un_sous_chemin(repertoire_correspondances):
    """Documentation retirée de la version publique."""
    import db.fiscal.liasse.correspondance as corr
    racine, voisin = repertoire_correspondances
    (racine / 'fictive_cabinet_2026.csv').write_text('fictif', encoding='utf-8')
    en_minuscules = str(racine).lower()
    assert corr.presentations_disponibles('fictive', 2026, repertoire=en_minuscules) == ('cerfa', 'cabinet')
    with pytest.raises(ValueError, match='absent'):
        corr.charger_correspondance('fictive', 'edi', 2026, {}, repertoire=en_minuscules)

@pytest.fixture
def restauration_isolee(tmp_path, monkeypatch, app_test):
    import db.recovery_bundle as bundle
    recus = []

    def _restaurer(chemin, destination):
        recus.append({'chemin': chemin, 'destination': destination, 'existe': os.path.isfile(chemin)})
        return 'NOUVEAU-FICTIF'

    monkeypatch.setattr(bundle, 'restaurer_ensemble', _restaurer)
    return app_test, recus

def test_p8_envoi_et_chemin_local_ensemble_sont_refuses(restauration_isolee, tmp_path):
    """Documentation retirée de la version publique."""
    client, recus = restauration_isolee
    reponse = client.post(_url('parametres.backup_complet_restaurer'), data={
        'ensemble': (io.BytesIO(b'PK fictif'), 'ensemble.zip'),
        'chemin_ensemble': str(tmp_path / 'local.zip'),
        'nouveau_dossier': str(tmp_path / 'nouveau')}, content_type='multipart/form-data')
    assert reponse.status_code == 302
    assert recus == []

def test_p8_envoi_seul_s_enregistre_dans_le_dossier_temporaire(restauration_isolee, tmp_path):
    """Documentation retirée de la version publique."""
    client, recus = restauration_isolee
    client.post(_url('parametres.backup_complet_restaurer'), data={
        'ensemble': (io.BytesIO(b'PK fictif'), 'ensemble.zip'),
        'nouveau_dossier': str(tmp_path / 'nouveau')}, content_type='multipart/form-data')
    assert len(recus) == 1
    chemin = recus[0]['chemin']
    assert os.path.basename(chemin) == 'ensemble.zip'
    assert 'reception_ensemble_' in os.path.basename(os.path.dirname(chemin))
    assert os.path.realpath(chemin).startswith(os.path.realpath(tempfile.gettempdir()) + os.sep)
    assert recus[0]['existe'] is True

def test_p8_chemin_local_seul_reste_tel_quel(restauration_isolee, tmp_path):
    """Documentation retirée de la version publique."""
    client, recus = restauration_isolee
    local = str(tmp_path / 'local.zip')
    client.post(_url('parametres.backup_complet_restaurer'), data={
        'chemin_ensemble': local, 'nouveau_dossier': str(tmp_path / 'nouveau')})
    assert [r['chemin'] for r in recus] == [local]

def test_p8_texte_l_argument_de_save_vient_de_os_path_join_temp():
    """Documentation retirée de la version publique."""
    arbre = ast.parse(_lire('routes/parametres.py'))
    fonction = next(n for n in ast.walk(arbre)
                    if isinstance(n, ast.FunctionDef) and n.name == 'backup_complet_restaurer')
    trouve = False
    for noeud in ast.walk(fonction):
        for champ in ('body', 'orelse', 'finalbody'):
            suite = getattr(noeud, champ, None)
            if not isinstance(suite, list):
                continue
            for rang, instruction in enumerate(suite):
                appel = instruction.value if isinstance(instruction, ast.Expr) else None
                if not (isinstance(appel, ast.Call) and isinstance(appel.func, ast.Attribute)
                        and appel.func.attr == 'save'):
                    continue
                trouve = True
                argument = appel.args[0]
                assert isinstance(argument, ast.Name)
                affectations = [s.value for s in suite[:rang]
                                if isinstance(s, ast.Assign) and any(
                                    isinstance(c, ast.Name) and c.id == argument.id for c in s.targets)]
                assert affectations, "aucune affectation de l'argument dans la même suite que .save("
                valeur = affectations[-1]
                assert isinstance(valeur, ast.Call)
                assert ast.unparse(valeur.func) == 'os.path.join'
                assert isinstance(valeur.args[0], ast.Name) and valeur.args[0].id == 'temp'
    assert trouve, "aucun appel .save( dans backup_complet_restaurer"

def test_p9_ocr_le_nom_envoye_n_entre_pas_dans_le_fichier_temporaire(tmp_path, monkeypatch, app_test):
    """Documentation retirée de la version publique."""
    import ocr_service
    import routes.parametres as param
    dossier = tmp_path / 'ocr_temp'
    dossier.mkdir()
    monkeypatch.setattr(param, 'OCR_UPLOAD_DIR', str(dossier))
    from services import lecture_ia
    monkeypatch.setattr(lecture_ia, 'lecture_ia_active', lambda: True)
    recus = []

    def _analyser(chemin):
        recus.append(chemin)
        return None

    monkeypatch.setattr(ocr_service, 'analyser_document', _analyser)
    try:
        url = _url('ocr_analyser')
    except Exception:
        url = _url('parametres.ocr_analyser')
    app_test.post(url, data={'document': (io.BytesIO(b'%PDF-1.4 fictif'), '../../x.pdf')},
                  content_type='multipart/form-data')
    assert len(recus) == 1
    assert os.path.realpath(os.path.dirname(recus[0])) == os.path.realpath(str(dossier))
    assert re.fullmatch(r'ocr_[A-Za-z0-9_]{8}\.pdf', os.path.basename(recus[0]))

def test_p9_texte_le_suffixe_ne_reprend_pas_le_nom_envoye():
    """Documentation retirée de la version publique."""
    source = _lire('routes/parametres.py')
    arbre = ast.parse(source)
    fonction = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == 'ocr_analyser')
    texte = ast.get_source_segment(source, fonction)
    assert 'suffixe = _SUFFIXES_OCR.get(ext)' in texte
    assert '_{safe_name}' not in texte

@pytest.fixture
def export_isole(monkeypatch, app_test):
    import routes.fiscal as fisc
    import services.preparation_fiscale_assistee as pfa
    monkeypatch.setattr(fisc, '_vc05_cibles', lambda *args, **kwargs: None)
    monkeypatch.setattr(fisc, '_message_avant_demarrage', lambda annee: None)
    monkeypatch.setattr(fisc, 'generer_export_fiscal', lambda annee, id_societe: {
        'societe': 'Societe Fictive', 'regime': 'IR', 'formulaire': '2072',
        'cases': {'AA': {'label': 'Case fictive', 'commentaire': 'Commentaire fictif'}}, 'alertes': []})
    monkeypatch.setattr(fisc, 'valeur_case_fiscale_en_euros', lambda info: 12.5)
    monkeypatch.setattr(pfa, 'get_preparation_fiscale_assistee', lambda *args, **kwargs: None)
    monkeypatch.setattr(pfa, 'construire_export_csv_assistee', lambda id_societe, annee: 'a;b\n1;2\n')
    return fisc, app_test

def test_x1_export_xlsx_est_une_response_avec_mimetype_explicite(export_isole):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    from flask import Response
    fisc, client = export_isole
    with flask_app_module.app.test_request_context('/fiscal/export/SOC-T?annee=2026'):
        rendu = fisc.fiscal_export('SOC-T')
    assert isinstance(rendu, Response)
    assert not isinstance(rendu, tuple)
    assert rendu.mimetype == TYPE_XLSX
    assert rendu.status_code == 200

def test_x1_export_xlsx_garde_ses_en_tetes(export_isole):
    """Documentation retirée de la version publique."""
    fisc, client = export_isole
    reponse = client.get(_url('fiscal.fiscal_export', id_societe='SOC-T') + '?annee=2026')
    assert reponse.status_code == 200
    assert reponse.headers['Content-Type'] == TYPE_XLSX
    assert reponse.headers['Content-Disposition'] == 'attachment; filename=fiscal_2026_SOC-T.xlsx'
    assert reponse.get_data()[:2] == b'PK'

def test_x1_export_xlsx_garde_son_contenu(export_isole):
    """Documentation retirée de la version publique."""
    import openpyxl
    fisc, client = export_isole
    reponse = client.get(_url('fiscal.fiscal_export', id_societe='SOC-T') + '?annee=2026')
    classeur = openpyxl.load_workbook(io.BytesIO(reponse.get_data()))
    assert classeur.sheetnames == ['Fiscal 2026']

    lignes = [tuple(c.value for c in ligne) for ligne in classeur.active.iter_rows(min_row=3, max_row=3)]
    assert lignes == [('AA', 'Case fictive', 12.5, 'Commentaire fictif')]
    assert classeur.active.max_row == 3

def test_x2_export_csv_est_une_response_avec_mimetype_explicite(export_isole):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    from flask import Response
    fisc, client = export_isole
    with flask_app_module.app.test_request_context('/fiscal/preparation/export/SOC-T?annee=2026'):
        rendu = fisc.fiscal_preparation_export('SOC-T')
    assert isinstance(rendu, Response)
    assert not isinstance(rendu, tuple)
    assert rendu.mimetype == 'text/csv'
    assert rendu.status_code == 200

def test_x2_export_csv_garde_corps_et_en_tetes_a_l_octet_pres(export_isole):
    """Documentation retirée de la version publique."""
    fisc, client = export_isole
    reponse = client.get(_url('fiscal.fiscal_preparation_export', id_societe='SOC-T') + '?annee=2026')
    attendu = b'\xef\xbb\xbf' + 'a;b\n1;2\n'.encode('utf-8')
    assert reponse.status_code == 200
    assert hashlib.sha256(reponse.get_data()).hexdigest() == hashlib.sha256(attendu).hexdigest()
    assert reponse.headers['Content-Type'] == 'text/csv; charset=utf-8'
    assert reponse.headers['Content-Disposition'] == 'attachment; filename=preparation_fiscale_2026_SOC-T.csv'

def _tete_base():
    """Documentation retirée de la version publique."""
    correspondance = re.search(r'<script>\n(.*?)</script>', _lire('templates/base.html'), re.S)
    assert correspondance, "script d'en-tête introuvable dans base.html"
    return correspondance.group(1)

def _node(cas, tmp_path):
    fichier = tmp_path / 'cas.json'
    fichier.write_text(json.dumps(cas), encoding='utf-8')
    sortie = subprocess.run([NODE, HARNAIS_JS, str(fichier)], capture_output=True, encoding='utf-8', timeout=60)
    assert sortie.returncode == 0, sortie.stdout + sortie.stderr
    return json.loads(sortie.stdout)

ADRESSES_SURES = ['/biens', '/biens?x=1#y']
ADRESSES_REFUSEES = ['//exemple.org/x', '/\\exemple.org/x', 'javascript:alert(1)', 'https://exemple.org/', ' /x',
                     '/\t/exemple.org', '', None]

@sans_node
def test_j1_table_de_adresse_locale_sure(tmp_path):
    """Documentation retirée de la version publique."""
    cas = {'scenario': 'adresse', 'tete': _tete_base(), 'entrees': ADRESSES_SURES + ADRESSES_REFUSEES}
    sorties = _node(cas, tmp_path)['sorties']
    assert sorties == [True] * len(ADRESSES_SURES) + [False] * len(ADRESSES_REFUSEES)

@sans_node
def test_j6_naviguer_depuis_fiche_refuse_une_adresse_non_locale(tmp_path):
    """Documentation retirée de la version publique."""
    cas = {'scenario': 'fiche', 'tete': _tete_base(), 'entrees': ['javascript:alert(1)', '//exemple.org/x', '/biens']}
    assert _node(cas, tmp_path)['assignations'] == ['/biens']

@sans_node
def test_j2_menus_espaces_ne_pose_pas_href_non_local(tmp_path):
    """Documentation retirée de la version publique."""
    groupes = [{'id': 'g1', 'titre': 'Biens', 'liens': [
        {'id': 'l1', 'url': 'javascript:alert(1)', 'libelle': 'Lien piege'},
        {'id': 'l2', 'url': 'javascript:alert(3)', 'libelle': 'Lien local'}]}]
    menus = {'rubriques': {'g1': [['Rubrique', ['l1', 'l2']]]}, 'fonctions': {'g1': 'javascript:alert(2)'}}
    modeles = [{'groupe': 'g1', 'lien': 'l2', 'libelle': 'Lien local', 'href': '/biens'}]
    cas = {'scenario': 'menus', 'tete': _tete_base(), 'script': _lire('static/js/menus_espaces.js'), 'barre': True,
           'titre_onglet': 'Biens', 'modeles': modeles,
           'elements': {'navigation-unifiee-data': json.dumps(groupes), 'navigation-menus-data': json.dumps(menus)}}
    liens = _node(cas, tmp_path)['liens']
    assert liens['Lien local'] == '/biens'
    assert 'Lien piege' not in liens
    assert 'Toutes les fonctions de Biens' not in liens

@sans_node
def test_j3_vue_ensemble_ne_remplace_pas_vers_un_noeud_non_local(tmp_path):
    """Documentation retirée de la version publique."""
    base = {'scenario': 'vue', 'tete': _tete_base(), 'script': _lire('static/js/vue_ensemble_unifiee.js'),
            'hash': '#noeud=n1'}
    pieges = dict(base, elements={'vue-ensemble-liens': json.dumps({'n1': 'javascript:alert(1)'})})
    sains = dict(base, elements={'vue-ensemble-liens': json.dumps({'n1': '/biens/n1'})})
    assert _node(pieges, tmp_path)['remplacements'] == ['/cartographie-patrimoine/ancien-repere?cle=n1']
    assert _node(sains, tmp_path)['remplacements'] == ['/cartographie-patrimoine/ancien-repere?cle=n1']

@sans_node
def test_j4_vue_ensemble_ne_remplace_pas_vers_une_societe_non_locale(tmp_path):
    """Documentation retirée de la version publique."""
    base = {'scenario': 'vue', 'tete': _tete_base(), 'script': _lire('static/js/vue_ensemble_unifiee.js'),
            'hash': '#societe=s1'}
    pieges = dict(base, elements={'vue-ensemble-liens': json.dumps({'societe:s1': 'javascript:alert(1)'})})
    sains = dict(base, elements={'vue-ensemble-liens': json.dumps({'societe:s1': '/societes/s1'})})
    attendu = ['/cartographie-patrimoine/ancien-repere?cle=societe%3As1']
    assert _node(pieges, tmp_path)['remplacements'] == attendu
    assert _node(sains, tmp_path)['remplacements'] == attendu

def test_j5_navigation_unifiee_garde_dans_la_fonction_du_puits():
    """Documentation retirée de la version publique."""
    source = _lire('static/js/navigation_unifiee.js')
    debut = source.index('function afficherFavoris()')
    fonction = source[debut:source.index('window.navToggleFav', debut)]
    assert 'cloneNode(true)' in fonction
    assert 'a.href' not in fonction
    assert '.url' not in fonction
    assert re.search(r"setAttribute\(\s*['\"]href['\"]", fonction) is None

def test_ordre_de_chargement_script_de_tete_avant_les_trois_scripts():
    """Documentation retirée de la version publique."""
    base = _lire('templates/base.html')
    definition = base.index('function adresseLocaleSure(')
    assert definition < base.index('js/navigation_unifiee.js')
    assert definition < base.index('js/menus_espaces.js')
    assert base.index('<script>') < definition < base.index('</script>')
    assert "{% extends 'base.html' %}" in _lire('templates/cartographie_patrimoine.html')

def _attribut(gabarit, motif):
    """Documentation retirée de la version publique."""
    correspondance = re.search(motif, _lire('templates/' + gabarit))
    assert correspondance, "attribut introuvable dans " + gabarit
    return correspondance.group(1)

def _attribut_baux():
    return _attribut('baux_global.html', r'onclick="(var v=document\.getElementById\(\'selectLocataireBail\'\)[^"]*)"')

def _attribut_guide():
    return _attribut('regularisation_guide.html', r'onchange="(naviguerDepuisFiche\([^"]*)"')

def _naviguer(tmp_path, code, valeur, pathname='/regularisation/guide'):
    cas = {'scenario': 'attribut', 'tete': _tete_base(), 'code': code, 'valeur': valeur, 'pathname': pathname}
    return _node(cas, tmp_path)['assignations']

@sans_node
def test_j7_baux_global_encode_la_valeur_du_selecteur(tmp_path):
    """Documentation retirée de la version publique."""
    code = _attribut_baux()
    assert _naviguer(tmp_path, code, '../../x?y=1') == ['/locataire/..%2F..%2Fx%3Fy%3D1/baux']
    assert _naviguer(tmp_path, code, 'LOC-T1') == ['/locataire/LOC-T1/baux']

@sans_node
def test_j8_guide_encode_l_annee_et_navigue_vers_la_meme_page(tmp_path):
    """Documentation retirée de la version publique."""
    code = _attribut_guide()
    assert _naviguer(tmp_path, code, '2025') == ['/regularisation/guide?annee=2025']
    assert _naviguer(tmp_path, code, '2025&x=/../y') == ['/regularisation/guide?annee=2025%26x%3D%2F..%2Fy']

@sans_node
def test_j8_temoin_avant_l_ancienne_forme_ne_navigue_plus_sous_la_garde(tmp_path):
    """Documentation retirée de la version publique."""
    assert _naviguer(tmp_path, "naviguerDepuisFiche('?annee='+this.value)", '2025') == []
