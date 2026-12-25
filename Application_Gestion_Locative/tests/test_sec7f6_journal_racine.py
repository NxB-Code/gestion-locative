"""Documentation retirée de la version publique."""
from __future__ import annotations

import importlib
import io
import logging
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1]
VARIABLE_JOURNAL = 'GESTION_LOCATIVE_JOURNAL_ERREURS'

def _marques(marque):
    return [h for h in logging.getLogger().handlers if getattr(h, marque, False)]

@pytest.fixture
def journal():
    """Documentation retirée de la version publique."""
    import app  # noqa: F401  (l'import pose les gestionnaires)
    gestionnaires = _marques('_journal_app_errors')
    assert len(gestionnaires) == 1, f"un seul gestionnaire app_errors.log sur la racine, recu : {gestionnaires}"
    gestionnaire = gestionnaires[0]
    tampon = io.StringIO()
    ancien = gestionnaire.setStream(tampon)
    try:
        yield tampon
    finally:
        gestionnaire.setStream(ancien)

class _Console:
    """Documentation retirée de la version publique."""

    def __init__(self, capsys):
        self._capsys = capsys
        self._texte = ''

    def getvalue(self):
        self._texte += self._capsys.readouterr().err
        return self._texte

@pytest.fixture
def console(journal, capsys):
    """Documentation retirée de la version publique."""
    return _Console(capsys)

def test_logger_de_module_en_warning_arrive_dans_le_journal(journal):
    logging.getLogger('db.sec7f6_temoin').warning("Panne de module SEC7F6-MODULE")
    assert "Panne de module SEC7F6-MODULE" in journal.getvalue()

def test_logger_de_module_garde_sa_pile_dans_le_journal(journal):
    try:
        raise ValueError("cause technique SEC7F6-PILE")
    except ValueError:
        logging.getLogger('routes.sec7f6_temoin').exception("Panne avec pile SEC7F6-EXC")
    texte = journal.getvalue()
    assert "Panne avec pile SEC7F6-EXC" in texte
    assert "Traceback" in texte and "cause technique SEC7F6-PILE" in texte

def test_logging_log_racine_arrive_dans_le_journal(journal):
    logging.log(logging.ERROR, "Panne racine SEC7F6-RACINE")
    assert "Panne racine SEC7F6-RACINE" in journal.getvalue()

def test_la_racine_reste_en_warning_info_de_module_non_ecrit(journal):
    assert logging.getLogger().level == logging.WARNING
    logging.getLogger('db.sec7f6_temoin').info("Simple information SEC7F6-INFO")
    assert "SEC7F6-INFO" not in journal.getvalue()

def test_les_lignes_de_l_application_passent_et_portent_le_nom_du_logger(journal):
    """Documentation retirée de la version publique."""
    for nom in ('db.sec7f6_temoin', 'services.sec7f6_temoin', 'helpers_flash'):
        logging.getLogger(nom).warning("Avertissement SEC7F6-APPLI de %s", nom)
    logging.log(logging.WARNING, "Avertissement SEC7F6-RACINE-WARN")
    texte = journal.getvalue()
    for nom in ('db.sec7f6_temoin', 'services.sec7f6_temoin', 'helpers_flash'):
        assert f"WARNING {nom} Avertissement SEC7F6-APPLI de {nom}" in texte
    assert "WARNING root Avertissement SEC7F6-RACINE-WARN" in texte

def test_les_autres_bibliotheques_ne_sont_ecrites_qu_en_erreur(journal):
    """Documentation retirée de la version publique."""
    for nom in ('weasyprint', 'fontTools.subset'):
        logging.getLogger(nom).warning("SEC7F6-BIBLIO-WARNING de %s", nom)
        logging.getLogger(nom).error("SEC7F6-BIBLIO-ERREUR de %s", nom)
    texte = journal.getvalue()
    assert "SEC7F6-BIBLIO-WARNING" not in texte
    assert "SEC7F6-BIBLIO-ERREUR de weasyprint" in texte
    assert "SEC7F6-BIBLIO-ERREUR de fontTools.subset" in texte

def test_un_paquet_installe_dans_site_packages_n_est_pas_de_l_application(journal, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    from services import journal_logiciel
    appli = tmp_path / 'appli_fictive'
    paquets = appli / '.venv' / 'Lib' / 'site-packages'
    (paquets / 'biblio_fictive_sec7f6').mkdir(parents=True)
    (paquets / 'biblio_fictive_sec7f6' / '__init__.py').write_text('', encoding='utf-8')
    (appli / 'module_fictif_sec7f6.py').write_text('', encoding='utf-8')
    monkeypatch.setattr(journal_logiciel, '_DOSSIER_APPLICATION', str(appli))
    monkeypatch.setattr(journal_logiciel, '_APPARTENANCE', {})
    monkeypatch.syspath_prepend(str(appli))
    monkeypatch.syspath_prepend(str(paquets))
    logging.getLogger('biblio_fictive_sec7f6.sous_module').warning("SEC7F6-PAQUET-INSTALLE")
    logging.getLogger('module_fictif_sec7f6').warning("SEC7F6-MODULE-DU-DOSSIER")
    texte = journal.getvalue()
    assert "SEC7F6-MODULE-DU-DOSSIER" in texte
    assert "SEC7F6-PAQUET-INSTALLE" not in texte

def test_les_lignes_de_werkzeug_vont_a_la_console_et_au_fichier_seulement_en_erreur(journal, console):
    """Documentation retirée de la version publique."""
    werkzeug = logging.getLogger('werkzeug')
    ancien = werkzeug.level
    werkzeug.setLevel(logging.INFO)
    try:
        werkzeug.info(" * Running on http://127.0.0.1:5000 SEC7F6-DEMARRAGE")
        werkzeug.info('127.0.0.1 - - "GET /SEC7F6-REQUETE HTTP/1.1" 200 -')
        werkzeug.warning("Avertissement serveur SEC7F6-WZ-AVERTI")
        werkzeug.error("Erreur serveur SEC7F6-WZ-ERREUR")
    finally:
        werkzeug.setLevel(ancien)
    vu = console.getvalue()
    for attendu in ("SEC7F6-DEMARRAGE", "SEC7F6-REQUETE", "SEC7F6-WZ-AVERTI", "SEC7F6-WZ-ERREUR"):
        assert attendu in vu, attendu
    ecrit = journal.getvalue()
    assert "SEC7F6-WZ-ERREUR" in ecrit
    for absent in ("SEC7F6-DEMARRAGE", "SEC7F6-REQUETE", "SEC7F6-WZ-AVERTI"):
        assert absent not in ecrit, absent

def test_la_console_est_lue_a_chaque_ligne_et_jamais_retenue(journal, console):
    """Documentation retirée de la version publique."""
    logging.getLogger('db.sec7f6_temoin').warning("SEC7F6-FLUX-DU-MOMENT")
    assert "SEC7F6-FLUX-DU-MOMENT" in console.getvalue()

def test_la_console_n_ecrit_aucun_code_de_couleur_et_garde_le_texte(journal, console):
    """Documentation retirée de la version publique."""
    werkzeug = logging.getLogger('werkzeug')
    werkzeug.warning('"%s" %s -', '\x1b[31m\x1b[1mGET /SEC7F6-[0m]-COULEUR HTTP/1.1\x1b[0m', 404)
    try:
        raise ValueError("\x1b[1;35mcause SEC7F6-TRACE\x1b[0m fin")
    except ValueError:
        werkzeug.exception("Panne \x1b[32mSEC7F6-VERT\x1b[0m du serveur")
    vu = console.getvalue()
    assert '\x1b' not in vu
    assert 'WARNING werkzeug "GET /SEC7F6-[0m]-COULEUR HTTP/1.1" 404 -\n' in vu
    assert "ERROR werkzeug Panne SEC7F6-VERT du serveur\n" in vu
    assert "Traceback" in vu and "ValueError: cause SEC7F6-TRACE fin\n" in vu

_LANCEMENT_SANS_PYTEST = '''
import os
import sys
application, dossier = sys.argv[1:3]
sys.path.insert(0, application)
from db import core
core.DB_PATH = os.path.join(dossier, 'gestion.db')
core.BACKUP_DIR = os.path.join(dossier, 'sauvegardes')
core.UPLOAD_DIR = os.path.join(dossier, 'uploads')
import app
print('pytest charge :', 'pytest' in sys.modules)
print('gestionnaires de app.logger :', app.app.logger.handlers)
app.app.logger.warning('SEC7F6-HORS-PYTEST')
'''

def test_hors_de_pytest_flask_n_ajoute_pas_sa_console(tmp_path):
    """Documentation retirée de la version publique."""
    script = tmp_path / 'lancement.py'
    script.write_text(_LANCEMENT_SANS_PYTEST, encoding='utf-8')
    fichier = tmp_path / 'journal.log'
    env = {**os.environ, VARIABLE_JOURNAL: str(fichier), 'GESTION_LOCATIVE_PYTEST': '1', 'PYTHONIOENCODING': 'utf-8',
           'FLASK_SECRET_KEY': 'cle-fictive-sec7f6'}
    lancement = subprocess.run([sys.executable, str(script), str(APP_DIR), str(tmp_path)], capture_output=True, text=True,
                               encoding='utf-8', env=env, cwd=str(tmp_path), timeout=180, stdin=subprocess.DEVNULL)
    assert lancement.returncode == 0, lancement.stderr
    assert 'pytest charge : False' in lancement.stdout
    assert 'gestionnaires de app.logger : []' in lancement.stdout
    assert lancement.stderr.count('SEC7F6-HORS-PYTEST') == 1, lancement.stderr
    assert fichier.read_text(encoding='utf-8').count('SEC7F6-HORS-PYTEST') == 1

def test_un_avertissement_de_module_sort_une_fois_a_la_console_et_au_fichier(journal, console):
    logging.getLogger('db.sec7f6_temoin').warning("SEC7F6-MODULE-UNE-FOIS")
    assert console.getvalue().count("SEC7F6-MODULE-UNE-FOIS") == 1
    assert journal.getvalue().count("SEC7F6-MODULE-UNE-FOIS") == 1

def test_une_ligne_d_app_logger_sort_une_fois_a_la_console_et_au_fichier(journal, console):
    import app as module_app
    module_app.app.logger.info("Ligne d'app SEC7F6-UNE-FOIS")
    assert console.getvalue().count("Ligne d'app SEC7F6-UNE-FOIS") == 1
    assert journal.getvalue().count("Ligne d'app SEC7F6-UNE-FOIS") == 1

def test_une_exception_non_prevue_d_une_requete_laisse_sa_pile_dans_le_journal(app_test, journal, monkeypatch):
    """Documentation retirée de la version publique."""
    application = app_test.application
    monkeypatch.setitem(application.config, 'PROPAGATE_EXCEPTIONS', False)

    def en_panne(*_args, **_kwargs):
        raise RuntimeError("SEC7F6-PANNE-DE-REQUETE")

    monkeypatch.setitem(application.view_functions, 'static', en_panne)
    reponse = app_test.get('/static/sec7f6_temoin.css')
    assert reponse.status_code == 500
    ecrit = journal.getvalue()
    assert "Traceback" in ecrit and "SEC7F6-PANNE-DE-REQUETE" in ecrit

def test_restauration_d_archive_refusee_le_detail_annonce_est_dans_le_fichier(app_test, journal, monkeypatch):
    """Documentation retirée de la version publique."""
    from helpers_flash import TEXTE_DETAIL_DANS_LE_FICHIER

    def refus(*_args, **_kwargs):
        raise sqlite3.IntegrityError("texte fictif SEC7F6-ARCHIVE")

    monkeypatch.setattr('routes.parametres.restaurer_entite', refus)
    app_test.post('/archives/biens/BIEN-SEC7F6/restaurer')
    with app_test.session_transaction() as session:
        montre = ' '.join(texte for _, texte in session.get('_flashes', []))
    assert TEXTE_DETAIL_DANS_LE_FICHIER in montre and "SEC7F6-ARCHIVE" not in montre
    ecrit = journal.getvalue()
    assert "WARNING root Restauration refusée par la base : texte fictif SEC7F6-ARCHIVE" in ecrit
    assert "Traceback" in ecrit

@pytest.mark.parametrize('classe, niveau', [(sqlite3.IntegrityError, 'WARNING'), (sqlite3.OperationalError, 'ERROR')])
def test_erreur_de_base_traduite_le_detail_annonce_est_dans_le_fichier(app_test, journal, classe, niveau):
    """Documentation retirée de la version publique."""
    from flask import get_flashed_messages
    from helpers_flash import TEXTE_DETAIL_DANS_LE_FICHIER, flash_db_error
    with app_test.application.test_request_context('/'):
        flash_db_error(classe("texte fictif SEC7F6-BASE"), 'ce bien')
        montre = ' '.join(get_flashed_messages())
    assert TEXTE_DETAIL_DANS_LE_FICHIER in montre and "SEC7F6-BASE" not in montre
    assert f"{niveau} root [DB ERROR] {classe.__name__} sur ce bien : texte fictif SEC7F6-BASE" in journal.getvalue()

def test_traduire_erreur_db_n_est_appelee_que_par_flash_db_error():
    """Documentation retirée de la version publique."""
    from tests.test_verrou_un_seul_calcul_ir import DEF, _references
    assert _references(['traduire_erreur_db'])['traduire_erreur_db'] == {
        ('helpers_flash.py', DEF), ('helpers_flash.py', 'flash_db_error')}

def _signature(chemin):
    try:
        etat = os.stat(chemin)
    except OSError:
        return None
    return (etat.st_size, etat.st_mtime_ns)

def test_un_avertissement_de_test_va_au_fichier_temporaire_et_pas_au_journal_de_l_application():
    """Documentation retirée de la version publique."""
    import app  # noqa: F401
    du_dossier = APP_DIR / 'app_errors.log'
    avant = _signature(du_dossier)
    temporaire = Path(os.environ[VARIABLE_JOURNAL])
    gestionnaires = _marques('_journal_app_errors')
    assert len(gestionnaires) == 1
    assert os.path.realpath(gestionnaires[0].baseFilename) == os.path.realpath(temporaire)
    logging.getLogger('db.sec7f6_temoin').warning("Ligne SEC7F6-TEMPORAIRE")
    gestionnaires[0].flush()
    assert _signature(du_dossier) == avant
    assert "SEC7F6-TEMPORAIRE" in temporaire.read_text(encoding='utf-8')

def test_deux_imports_d_app_ne_laissent_qu_un_gestionnaire_de_chaque_sorte():
    """Documentation retirée de la version publique."""
    from services import journal_logiciel
    module_d_avant = sys.modules.get('app')
    with journal_logiciel.racine_preservee():
        try:
            sys.modules.pop('app', None)
            ancien = importlib.import_module('app')._file_handler
            sys.modules.pop('app', None)
            second = importlib.import_module('app')
            assert _marques('_journal_app_errors') == [second._file_handler]
            assert len(_marques('_journal_console')) == 1
            assert ancien is not second._file_handler
            assert ancien not in logging.getLogger().handlers
            assert ancien.stream is None
        finally:
            if module_d_avant is None:
                sys.modules.pop('app', None)
            else:
                sys.modules['app'] = module_d_avant

def test_l_aide_remet_les_gestionnaires_retires_a_leur_place():
    """Documentation retirée de la version publique."""
    from services import journal_logiciel
    racine = logging.getLogger()
    au_depart = list(racine.handlers)
    ancien, ajoute = logging.NullHandler(), logging.NullHandler()
    attendus = [ancien, *au_depart]
    try:
        racine.handlers[:] = attendus
        with journal_logiciel.racine_preservee():
            racine.removeHandler(ancien)
            racine.addHandler(ajoute)
        assert racine.handlers == attendus
    finally:
        racine.handlers[:] = au_depart
