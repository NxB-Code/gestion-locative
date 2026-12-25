"""Documentation retirée de la version publique."""
import contextlib
import logging
import types
from pathlib import Path

import pytest

from tests.test_sec_codeql_6a import _appels_str_de_l_exception

APP = Path(__file__).resolve().parent.parent
TEMOIN = "détail interne témoin C:/chemin/fictif"

TEXTE_SMTP = "Erreur SMTP : l'envoi n'est pas confirmé ; consultez le journal avant de renvoyer le courriel."
TEXTE_INATTENDU = "Erreur inattendue : l'envoi n'est pas confirmé ; consultez le journal avant de renvoyer le courriel."
TEXTE_PDFPLUMBER = "[Erreur pdfplumber : le détail est dans le journal.]"
TEXTE_OCR = "[Erreur OCR : le détail est dans le journal.]"
TEXTE_REQUESTS = "requests indisponible ; le detail est dans le journal"
TEXTE_PAGE = "page 1 : echec de l'OCR ; le detail est dans le journal"
TEXTE_CONTROLE = "Contrôle indisponible : relancez la vérification ; le détail est dans le journal."
TEXTE_REGLE = "erreur de la base ; réessayez, le détail est dans le journal"
TEXTE_PULL = "Impossible de lancer « ollama pull » : le détail est dans le journal"
TEXTE_BOOTSTRAP = "Bootstrap IA en erreur interne ; le détail est dans le journal."

def _smtp_qui_leve(erreur):
    """Documentation retirée de la version publique."""
    appels = []

    def _smtp(*args, **kwargs):
        appels.append(args)
        raise erreur
    _smtp.appels = appels
    return _smtp

def _preparer_quittance(monkeypatch):
    import database
    import db.loyers
    import helpers
    monkeypatch.setattr(database, 'get_transaction', lambda _id: {
        'id_transaction': 'TR-FICTIVE', 'id_locataire': 'LOC-FICTIF', 'email_contact': 'locataire@example.org',
        'identite_complete': 'Locataire fictif', 'mois_facturation': '2026-06'})
    monkeypatch.setattr(database, 'get_parametres_smtp', lambda: {
        'smtp_host': 'smtp.example.org', 'smtp_user': 'bailleur@example.org', 'smtp_password': 'fictif'})
    monkeypatch.setattr(db.loyers, 'lignes_compte_document', lambda _document: [])
    monkeypatch.setattr(db.loyers, 'get_document_paiement_flux',
                        lambda _flux: {'doc_tva': None, 'versement_futur': None})
    monkeypatch.setattr(helpers, 'controler_accord_envoi_quittance', lambda *a, **k: {'ok': True})
    monkeypatch.setattr(helpers, 'get_base_url', lambda: 'http://exemple.org')
    return helpers, {'code': 'quittance', 'libelle': 'Quittance', 'appele': 100000, 'avant_reprise': None}

@pytest.mark.parametrize('erreur,attendu', [
    (__import__('smtplib').SMTPException(TEMOIN), TEXTE_SMTP),
    (ValueError(TEMOIN), TEXTE_INATTENDU),
])
def test_envoi_de_quittance_ne_montre_pas_le_texte_de_l_exception(monkeypatch, caplog, erreur, attendu):
    """Documentation retirée de la version publique."""
    import smtplib
    helpers, document = _preparer_quittance(monkeypatch)
    fausse = _smtp_qui_leve(erreur)
    monkeypatch.setattr(smtplib, 'SMTP', fausse)
    caplog.set_level(logging.DEBUG)
    resultat = helpers.envoyer_quittance_email('TR-FICTIVE', force=True, document=document)
    assert resultat == {'ok': False, 'erreur': attendu}
    assert TEMOIN not in resultat['erreur']
    assert len(fausse.appels) == 1
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('erreur,attendu', [
    (__import__('smtplib').SMTPException(TEMOIN), TEXTE_SMTP),
    (ValueError(TEMOIN), TEXTE_INATTENDU),
])
def test_envoi_d_avis_ne_montre_pas_le_texte_de_l_exception(monkeypatch, caplog, erreur, attendu):
    """Documentation retirée de la version publique."""
    import routes.locatif.avis as avis
    import smtplib
    monkeypatch.setattr(avis, 'get_parametres_smtp', lambda: {
        'smtp_host': 'smtp.example.org', 'smtp_user': 'bailleur@example.org', 'smtp_password': 'fictif'})
    monkeypatch.setattr(avis, 'get_locataire_pour_avis', lambda _id: {
        'email_contact': 'locataire@example.org', 'identite_complete': 'Locataire fictif', 'nom_societe': 'Société fictive'})
    monkeypatch.setattr(avis, '_avis_autorise_pour_mode', lambda _loc: True)
    monkeypatch.setattr(avis, '_calculer_montants_avis', lambda _loc, _mois: {
        'loyer': 50000, 'charges': 5000, 'total_brut': 55000, 'total': 55000, 'report_abs': 0, 'encaisse': 0,
        'report_type': None, 'report_libelle': '', 'doc_tva': None, 'confrontation': None, 'refus': None})
    monkeypatch.setattr(avis, '_refus_avis_trimestriel', lambda *_a: None)
    monkeypatch.setattr(avis, '_calculer_date_limite', lambda _mois, jour=None: '01/07/2026')
    monkeypatch.setattr(avis, 'rendre_template_email', lambda *a, **k: None)
    fausse = _smtp_qui_leve(erreur)
    monkeypatch.setattr(smtplib, 'SMTP', fausse)
    caplog.set_level(logging.DEBUG)
    resultat = avis.envoyer_avis_email('LOC-FICTIF', '2026-06', force=True)
    assert resultat == {'ok': False, 'erreur': attendu}
    assert TEMOIN not in resultat['erreur']
    assert len(fausse.appels) == 1
    assert TEMOIN in caplog.text

def test_ocr_pdfplumber_ne_montre_pas_le_texte_de_l_exception(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import ocr_service

    def _ouvrir(_chemin):
        raise ValueError(TEMOIN)
    monkeypatch.setattr(ocr_service, 'pdfplumber', types.SimpleNamespace(open=_ouvrir), raising=False)
    caplog.set_level(logging.DEBUG)
    texte = ocr_service._extraire_texte_pdfplumber('document-fictif.pdf')
    assert texte == TEXTE_PDFPLUMBER
    assert TEMOIN not in texte
    assert TEMOIN in caplog.text

def test_ocr_tesseract_ne_montre_pas_le_texte_de_l_exception(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import ocr_service

    def _ouvrir(_chemin):
        raise ValueError(TEMOIN)
    monkeypatch.setattr(ocr_service, 'Image', types.SimpleNamespace(open=_ouvrir), raising=False)
    monkeypatch.setattr(ocr_service, 'pytesseract',
                        types.SimpleNamespace(TesseractNotFoundError=type('TesseractAbsent', (Exception,), {})),
                        raising=False)
    caplog.set_level(logging.DEBUG)
    texte = ocr_service._extraire_texte_ocr('image-fictive.png')
    assert texte == TEXTE_OCR
    assert TEMOIN not in texte
    assert TEMOIN in caplog.text

def test_cascade_sans_requests_ne_montre_pas_le_texte_de_l_exception(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import builtins
    from services import ocr_cascade
    importer = builtins.__import__

    def _importer(nom, *args, **kwargs):
        if nom == 'requests':
            raise ImportError(TEMOIN)
        return importer(nom, *args, **kwargs)
    monkeypatch.setattr(builtins, '__import__', _importer)
    caplog.set_level(logging.DEBUG)
    with pytest.raises(RuntimeError) as info:
        ocr_cascade._appel_nanonets_ocr_page('http://exemple.org', 'modele-fictif', 'image-fictive', 1.0)
    assert str(info.value) == TEXTE_REQUESTS
    assert TEMOIN in caplog.text

def test_cascade_page_en_echec_ne_montre_pas_le_texte_de_l_exception(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services import ocr_cascade

    def _echec(**kwargs):
        raise ValueError(TEMOIN)
    monkeypatch.setattr(ocr_cascade, '_detecter_ollama', lambda *a, **k: ['modele-fictif'], raising=False)
    monkeypatch.setattr(ocr_cascade, '_rendre_pdf_en_images_b64', lambda *a, **k: ['image-fictive'])
    monkeypatch.setattr(ocr_cascade, '_appel_nanonets_ocr_page', _echec)
    caplog.set_level(logging.DEBUG)
    resultat = ocr_cascade.transcrire_pdf_via_nanonets('document-fictif.pdf', modele='modele-fictif')
    assert resultat['statut'] == 'erreur'
    assert TEMOIN not in resultat['erreur']
    assert TEXTE_PAGE in resultat['erreur']
    assert TEMOIN in caplog.text

def test_controle_de_bascule_ne_montre_pas_le_texte_de_l_exception(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services import checklist_documents

    def _panne(*args, **kwargs):
        raise ValueError(TEMOIN)
    monkeypatch.setattr(checklist_documents, 'diagnostiquer_bien', _panne)
    monkeypatch.setattr(checklist_documents, 'get_db_context', lambda *a, **k: contextlib.nullcontext())
    caplog.set_level(logging.DEBUG)
    resultat = checklist_documents._diagnostic_bien_controle_bascule({'id_bien': 'BIEN-FICTIF'})
    assert resultat['constats'] == [{'severite': 'orange', 'message': TEXTE_CONTROLE}]
    assert TEMOIN not in repr(resultat)
    assert TEMOIN in caplog.text

def test_regle_non_enregistree_ne_montre_pas_le_texte_de_sqlite(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import sqlite3
    from services import regles_pre_comptabilite as regles

    def _panne(*args, **kwargs):
        raise sqlite3.OperationalError(TEMOIN)
    monkeypatch.setattr(regles, '_lire_releve', lambda _id: {
        'id_societe': 'SOC-FICTIVE', 'id_compte': 'CPT-FICTIF', 'id_exercice': 'EX-FICTIF', 'libelle': 'LIBELLE FICTIF'})
    monkeypatch.setattr(regles, '_lire_compte', lambda _id: {'id_societe': 'SOC-FICTIVE', 'archive': 0})
    monkeypatch.setattr(regles, '_sens_bancaire', lambda _releve: 'debit')
    monkeypatch.setattr(regles, 'get_db_context', _panne)
    caplog.set_level(logging.DEBUG)
    resultat = regles.creer_regle_depuis_releve_rattache(
        'SOC-FICTIVE', 'LIG-FICTIVE', 'CPT-FICTIF', mot_cle='LIBELLE FICTIF')
    assert resultat == {'ok': False, 'cree': False, 'regle': None, 'erreurs': [TEXTE_REGLE]}
    assert TEMOIN not in repr(resultat)
    assert TEMOIN in caplog.text

def test_pull_impossible_ne_montre_pas_le_texte_de_l_exception(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama

    def _popen(*args, **kwargs):
        raise OSError(TEMOIN)
    monkeypatch.setattr(bootstrap_ollama.subprocess, 'Popen', _popen)
    caplog.set_level(logging.DEBUG)
    assert bootstrap_ollama._executer_ollama_pull('modele-fictif', 5) == (False, TEXTE_PULL)
    assert TEMOIN in caplog.text

def test_bootstrap_en_erreur_ne_montre_pas_le_texte_de_l_exception(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama

    def _panne(**kwargs):
        raise ValueError(TEMOIN)
    monkeypatch.setattr(bootstrap_ollama, 'bootstrap_modele_actif', _panne)
    caplog.set_level(logging.DEBUG)
    bootstrap_ollama._ETAT_GLOBAL.reset()
    bootstrap_ollama.demarrer_bootstrap_async(timeout_pull_s=1).join(timeout=10)
    etat = bootstrap_ollama._ETAT_GLOBAL.get()
    assert etat['statut'] == 'critique'
    assert etat['message'] == TEXTE_BOOTSTRAP
    assert TEMOIN in caplog.text
    bootstrap_ollama._ETAT_GLOBAL.reset()

@pytest.mark.parametrize('fichier,fonctions', [
    ('helpers.py', {'envoyer_quittance_email'}),
    ('ocr_service.py', {'_extraire_texte_pdfplumber', '_extraire_texte_ocr'}),
    ('services/ocr_cascade.py', {'_appel_nanonets_ocr_page', 'transcrire_pdf_via_nanonets'}),
    ('services/checklist_documents.py', {'_diagnostic_bien_controle_bascule'}),
    ('services/regles_pre_comptabilite.py', {'creer_regle_depuis_releve_rattache'}),
    ('services/bootstrap_ollama.py', {'_executer_ollama_pull', 'demarrer_bootstrap_async', '_cible'}),
])
def test_aucun_texte_d_exception_dans_les_resultats_du_lot(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / fichier, fonctions) == []

def test_aucun_texte_d_exception_dans_l_envoi_d_avis_hors_refus_type():
    """Documentation retirée de la version publique."""
    releves = _appels_str_de_l_exception(APP / 'routes/locatif/avis.py', {'envoyer_avis_email'})
    assert releves == []
