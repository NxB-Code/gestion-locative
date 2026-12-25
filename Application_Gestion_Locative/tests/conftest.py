"""Documentation retirée de la version publique."""
import os
import shutil
import sys
import tempfile
import pytest
import sqlite3
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("GESTION_LOCATIVE_PYTEST", "1")

_DOSSIER_JOURNAL_TESTS = tempfile.mkdtemp(prefix="gl_journal_tests_")
os.environ["GESTION_LOCATIVE_JOURNAL_ERREURS"] = os.path.join(_DOSSIER_JOURNAL_TESTS, "app_errors.log")

_APP_DIR = Path(__file__).resolve().parent.parent

def _canon_path(path):
    return os.path.normcase(os.path.abspath(os.path.realpath(os.fspath(path))))

_PROD_DB_PATHS = {
    _canon_path(_APP_DIR / "données" / "gestion.db"),
    _canon_path(_APP_DIR / "donnees" / "gestion.db"),
}
_SQLITE_CONNECT_ORIGINAL = sqlite3.connect
_SQLITE_CONNECT_PATCHED = False

_APPELS_INIT_DB = [0]

APPELS_INIT_DB_DANS_DB_TEST = None

def _compter_init_db():
    """Documentation retirée de la version publique."""
    import database
    import db.schema as schema
    if getattr(schema.init_db, '_compte_deja', False):
        return
    original = schema.init_db

    def _enveloppe(*args, **kwargs):
        _APPELS_INIT_DB[0] += 1
        return original(*args, **kwargs)

    _enveloppe._compte_deja = True
    _enveloppe._original = original
    schema.init_db = _enveloppe
    database.init_db = _enveloppe

def _sqlite_arg_to_path(database):
    try:
        raw = os.fspath(database)
    except TypeError:
        return None
    if isinstance(raw, bytes):
        raw = os.fsdecode(raw)
    if raw in ("", ":memory:"):
        return None
    if raw.startswith("file:"):
        raw = unquote(raw[5:].split("?", 1)[0])
        if raw == ":memory:":
            return None

        if len(raw) >= 5 and raw.startswith("///") and raw[3].isalpha() and raw[4] == ":":
            raw = raw[3:]
        elif len(raw) >= 3 and raw.startswith("/") and raw[2] == ":":
            raw = raw[1:]
    return raw

def _sqlite_connect_guard(database, *args, **kwargs):
    db_path = _sqlite_arg_to_path(database)
    est_prod = db_path is not None and _canon_path(db_path) in _PROD_DB_PATHS
    if est_prod:

        raise RuntimeError(
            "sqlite3.connect bloque pendant pytest: chemin de production "
            f"detecte ({database!r}). Utiliser tmp_path/db_test ; un audit des "
            "donnees reelles se fait sur une copie (Verifications/audit_base_reelle)."
        )
    conn = _SQLITE_CONNECT_ORIGINAL(database, *args, **kwargs)

    if not est_prod:
        try:
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute("PRAGMA journal_mode=MEMORY")
        except sqlite3.Error:
            pass
    return conn

def pytest_configure(config):
    """Documentation retirée de la version publique."""
    global _SQLITE_CONNECT_PATCHED
    if not _SQLITE_CONNECT_PATCHED:
        sqlite3.connect = _sqlite_connect_guard
        _SQLITE_CONNECT_PATCHED = True

    _compter_init_db()

    config.addinivalue_line(
        "markers",
        "prod_guard: marque un test comme garde-fou d'isolation prod",
    )

    import services.taches_a_faire  # noqa: F401

def pytest_unconfigure(config):
    """Documentation retirée de la version publique."""
    global _SQLITE_CONNECT_PATCHED
    if _SQLITE_CONNECT_PATCHED:
        sqlite3.connect = _SQLITE_CONNECT_ORIGINAL
        _SQLITE_CONNECT_PATCHED = False
    from services import journal_logiciel
    journal_logiciel.retirer_gestionnaires()
    shutil.rmtree(_DOSSIER_JOURNAL_TESTS, ignore_errors=True)

@pytest.fixture(scope='session')
def _gabarit_db(tmp_path_factory):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    dossier = tmp_path_factory.mktemp('gabarit_schema') / 'données'
    dossier.mkdir()
    chemin = str(dossier / 'gestion.db')

    ancien_core, ancien_facade = db_core.DB_PATH, database.DB_PATH
    db_core.DB_PATH = chemin
    database.DB_PATH = chemin
    try:
        database.init_db()
    finally:
        db_core.DB_PATH = ancien_core
        database.DB_PATH = ancien_facade
    return chemin

@pytest.fixture(scope='session', autouse=True)
def _gabarit_construit_avant_tout_test(_gabarit_db):
    """Documentation retirée de la version publique."""
    return _gabarit_db

@pytest.fixture
def db_test(tmp_path, monkeypatch, _gabarit_db):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    donnees_dir = tmp_path / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")

    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)

    global APPELS_INIT_DB_DANS_DB_TEST
    _avant = _APPELS_INIT_DB[0]
    shutil.copyfile(_gabarit_db, db_path)
    APPELS_INIT_DB_DANS_DB_TEST = _APPELS_INIT_DB[0] - _avant

    monkeypatch.setattr('db.documents.UPLOAD_DIR', str(tmp_path / 'pieces_test'))

    return db_path

@pytest.fixture
def app_test(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core
    import app as flask_app_module

    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(database, 'DB_PATH', db_test)

    monkeypatch.setattr(flask_app_module, '_db_initialized', True)

    flask_app_module.app.config['TESTING'] = True
    flask_app_module.app.config['WTF_CSRF_ENABLED'] = False

    monkeypatch.setitem(flask_app_module.app.config, 'PROPAGATE_EXCEPTIONS', None)

    with flask_app_module.app.test_client() as client:
        yield client

@pytest.fixture
def db_avec_locataire(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row

    conn.execute("""
        INSERT OR IGNORE INTO societes
            (id_societe, nom_societe, archive)
        VALUES ('soc_test', 'SCI Test', 0)
    """)

    biens_data = [
        ('bien_plein',      'soc_test', '1 rue Test - Plein'),
        ('bien_juillet',    'soc_test', '2 rue Test - Juillet'),
        ('bien_mars',       'soc_test', '3 rue Test - Mars'),
        ('bien_absent',     'soc_test', '4 rue Test - Absent'),
        ('bien_bissextile', 'soc_test', '5 rue Test - Bissextile'),
    ]
    for id_bien, id_soc, adresse in biens_data:
        conn.execute("""
            INSERT OR IGNORE INTO biens
                (id_bien, id_societe, adresse_complete,
                 loyer_hc_base, charges_base, surface_m2, archive)
            VALUES (?, ?, ?, 70000, 6000, 50.0, 0)
        """, (id_bien, id_soc, adresse))

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete,
             id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('loc_test_plein', 'Dupont Jean',
                'bien_plein',
                '2024-01-01', '2026-12-31', 'Actif',
                70000, 6000, 70000,
                70000, 0, 6000)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete,
             id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('loc_test_juillet', 'Martin Pierre',
                'bien_juillet',
                '2025-07-01', '2026-12-31', 'Actif',
                70000, 6000, 70000,
                70000, 0, 6000)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete,
             id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('loc_test_mars', 'Durand Marie',
                'bien_mars',
                '2024-01-01', '2025-03-31', 'Sorti',
                70000, 6000, 70000,
                70000, 0, 6000)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete,
             id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('loc_test_absent', 'Leroy Paul',
                'bien_absent',
                '2023-01-01', '2024-12-31', 'Sorti',
                70000, 6000, 70000,
                70000, 0, 6000)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete,
             id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('loc_test_bissextile', 'Simon Luc',
                'bien_bissextile',
                '2028-07-01', '2029-12-31', 'Actif',
                70000, 6000, 70000,
                70000, 0, 6000)
    """)

    conn.commit()
    conn.close()

    return {
        'db_path': db_test,
        'id_societe': 'soc_test',
        'id_bien': 'bien_plein',
        'loyer_hc_bail': 70000,
        'charges_bail': 6000,
    }

@pytest.fixture
def horloge_dpe(monkeypatch):
    """Documentation retirée de la version publique."""
    from datetime import date
    import services.validite_dpe as validite_dpe
    monkeypatch.setattr(validite_dpe, 'aujourd_hui', lambda: date(2026, 9, 27))
    return date(2026, 9, 27)

@pytest.fixture(autouse=True)
def _carnet_securite_remis_a_zero():
    """Documentation retirée de la version publique."""
    yield
    from db import journal_externe
    journal_externe.remettre_a_zero()

@pytest.fixture(autouse=True)
def _page_de_refus_hors_du_vrai_dossier_temporaire(tmp_path_factory, monkeypatch):
    """Documentation retirée de la version publique."""
    import uuid
    from services import refus_demarrage
    monkeypatch.setattr(refus_demarrage, 'DOSSIER_PAGE',
                        str(tmp_path_factory.getbasetemp() / ('page_refus_' + uuid.uuid4().hex)))

    def _ouverture_interdite(chemin):
        pytest.fail("Test : la page de refus de démarrage ne doit jamais être ouverte réellement (espion exigé) : " + str(chemin))
    monkeypatch.setattr(refus_demarrage, '_ouvrir_page', _ouverture_interdite)
    yield

@pytest.fixture(scope='session', autouse=True)
def _aucun_carnet_de_securite_sous_base_dir():
    """Documentation retirée de la version publique."""
    from db import core

    def _releve():
        vus = {}
        for dossier, sous_dossiers, fichiers in os.walk(core.BASE_DIR):
            sous_dossiers[:] = [d for d in sous_dossiers if d not in ('données', 'donnees', '.git', '__pycache__')]
            candidats = [os.path.join(dossier, f) for f in fichiers if f.startswith('carnet_securite')]
            for nom in ('données', 'donnees'):
                if dossier == core.BASE_DIR:
                    candidats.append(os.path.join(core.BASE_DIR, nom, 'carnet_securite.jsonl'))
            for chemin in candidats:
                try:
                    st = os.stat(chemin)
                except OSError:
                    continue
                vus[chemin] = (st.st_size, st.st_mtime_ns)
        return vus

    avant = _releve()
    yield
    apres = _releve()
    neufs_ou_modifies = [c for c, signature in apres.items() if avant.get(c) != signature]
    assert not neufs_ou_modifies, (
        "Carnet de sécurité neuf ou modifié sous BASE_DIR pendant la session : " + ', '.join(sorted(neufs_ou_modifies))
        + ". Ne supprimez rien, prévenez le pilote.")

@pytest.fixture(scope='session', autouse=True)
def _aucun_journal_du_logiciel_ecrit():
    """Documentation retirée de la version publique."""
    chemins = [str(_APP_DIR / 'app_errors.log')] + [str(_APP_DIR / f'app_errors.log.{n}') for n in range(1, 6)]

    def _releve():
        vus = {}
        for chemin in chemins:
            try:
                st = os.stat(chemin)
            except OSError:
                continue
            vus[chemin] = (st.st_size, st.st_mtime_ns)
        return vus

    avant = _releve()
    yield
    neufs_ou_modifies = [c for c, signature in _releve().items() if avant.get(c) != signature]
    assert not neufs_ou_modifies, (
        "Journal du logiciel écrit pendant les tests : " + ', '.join(sorted(neufs_ou_modifies)))

_FICHIERS_LECTURE_IA_ALLUMEE = frozenset({
    'test_arborescence_navigation_e4.py',
    'test_arborescence_recherche_e.py',
    'test_correction_p5_bootstrap_ia_portable.py',
    'test_correction_p5_cache_ia.py',
    'test_correction_p5_detection_ecarts.py',
    'test_correction_p5_fallback_ocr_cascade.py',
    'test_correction_p5_gardes_fous_hallucination.py',
    'test_correction_p5_ocr_cascade_tuning.py',
    'test_ec1c_socle.py',
    'test_lot_f1_cablage_validations_route.py',
    'test_lot_f1_fail_closed_et_journal.py',
    'test_lot_f2a_majeurs_auto.py',
    'test_lot_f4_cloture.py',
    'test_lot_fixes_d3_revue.py',
    'test_lot_p2_3_validations_metier.py',
    'test_lot_p3_1a_import_auto.py',
    'test_lot_p3_1b_ui_import_auto.py',
    'test_lot_s1_score_confiance.py',
    'test_mission_p5_a3_3b_import_ia.py',
    'test_mission_p5_extraction_pure.py',
    'test_mission_p5_form_doc_palier2_js_template.py',
    'test_mission_p5_form_doc_palier4.py',
    'test_parametres_hub.py',
    'test_sec_codeql_6a.py',
    'test_soc1_modules.py',
    'test_vc04_global_contextuel.py',
})

@pytest.fixture(autouse=True)
def _lecture_ia_allumee_pour_ces_fichiers(request, monkeypatch):
    if request.path.name in _FICHIERS_LECTURE_IA_ALLUMEE:
        from services import lecture_ia
        monkeypatch.setattr(lecture_ia, 'lecture_ia_active', lambda: True)
