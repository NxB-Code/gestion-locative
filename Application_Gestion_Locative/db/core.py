"""Documentation retirée de la version publique."""
import sqlite3
import os
import re
import shutil
import sys
import threading
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime
from dateutil.relativedelta import relativedelta

_SAFE_IDENTIFIER = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')

MODE_SUIVI_DEFAUT = 'suivi_complet'
MODES_SUIVI = (
    MODE_SUIVI_DEFAUT,
    'suivi_locatif_limite',
    'suivi_bancaire',
    'suivi_patrimonial_veille',
)
_MODE_SUIVI_IMPACTS = {
    'suivi_complet': {
        'label': 'Suivi complet bailleur',
        'resume': 'Pilotage complet du cycle locatif, bancaire et patrimonial.',
        'suivi': [
            'Baux, loyers, encaissements, avis, quittances et relances.',
            'Documents, échéances, travaux, fiscalité et contrôles de cohérence.',
        ],
        'allege': [
            'Aucun allégement volontaire : le périmètre historique reste actif.',
        ],
        'locatif': 'Avis, quittances, impayés et échéances locatives restent concernés.',
        'cockpit_bancaire': 'Cockpit bancaire actif avec rapprochements et contrôles complets.',
    },
    'suivi_locatif_limite': {
        'label': 'Suivi locatif allégé',
        'resume': 'Suivi locatif utile, avec moins de pilotage opérationnel.',
        'suivi': [
            'Fiche locative, bail, occupants, documents utiles et échéances principales.',
            'Lecture des loyers et paiements nécessaires au suivi courant.',
        ],
        'allege': [
            'Relances, contrôles profonds et alertes financières sont réduits.',
            'Comptabilité et fiscalité détaillées passent au second plan.',
        ],
        'locatif': 'Avis, quittances, impayés et échéances restent visibles, mais le pilotage est allégé.',
        'cockpit_bancaire': 'Cockpit bancaire encore accessible pour les contrôles utiles, sans priorité maximale.',
    },
    'suivi_bancaire': {
        'label': 'Suivi bancaire',
        'resume': 'Priorité aux encaissements, comptes et rapprochements.',
        'suivi': [
            'Flux financiers, mouvements bancaires et écarts de rapprochement.',
            'Socle bancaire et contrôles de paiement strictement utiles.',
        ],
        'allege': [
            'Baux, quittances, relances et alertes locatives détaillées sont réduits.',
            'Documents patrimoniaux non bancaires restent consultables sans pilotage actif.',
        ],
        'locatif': 'Avis, quittances, impayés et échéances locatives ne sont pas le périmètre prioritaire.',
        'cockpit_bancaire': 'Cockpit bancaire actif et prioritaire.',
    },
    'suivi_patrimonial_veille': {
        'label': 'Suivi patrimonial / veille',
        'resume': 'Référence patrimoniale sans pilotage locatif actif.',
        'suivi': [
            'Fiche bien, documents, diagnostics, travaux et rappels essentiels.',
            'Veille patrimoniale et conformité sans cycle mensuel poussé.',
        ],
        'allege': [
            'Loyers, quittances, relances, impayés et contrôles locatifs sont masqués ou fortement allégés.',
            'Rapprochements bancaires et fiscalité opérationnelle ne sont pas pilotés ici.',
        ],
        'locatif': 'Avis, quittances, impayés et échéances locatives ne sont pas concernés par ce suivi.',
        'cockpit_bancaire': 'Cockpit bancaire non actif pour ce périmètre, hors consultation ponctuelle.',
    },
}
_MODES_SUIVI_SQL = "'suivi_complet','suivi_locatif_limite','suivi_bancaire','suivi_patrimonial_veille'"
_MODES_SUIVI_OVERRIDE_SQL = "'','suivi_complet','suivi_locatif_limite','suivi_bancaire','suivi_patrimonial_veille'"
_MODES_SUIVI_ALIAS = {
    'suivi complet': 'suivi_complet',
    'complet': 'suivi_complet',
    'suivi locatif limite': 'suivi_locatif_limite',
    'locatif limite': 'suivi_locatif_limite',
    'suivi bancaire': 'suivi_bancaire',
    'bancaire': 'suivi_bancaire',
    'suivi patrimonial veille': 'suivi_patrimonial_veille',
    'patrimonial veille': 'suivi_patrimonial_veille',
    'veille': 'suivi_patrimonial_veille',
}

def _validate_identifier(name: str) -> str:
    """Documentation retirée de la version publique."""
    if not _SAFE_IDENTIFIER.match(name):
        raise ValueError(f"Identifiant SQL invalide : {name!r}")
    return name

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DB_PATH     = os.path.join(BASE_DIR, 'données', 'gestion.db')

_PRODUCTION_DB_PATHS = {
    os.path.abspath(os.path.realpath(DB_PATH)),
    os.path.abspath(os.path.realpath(os.path.join(BASE_DIR, 'donnees', 'gestion.db'))),
}

def _normaliser_db_path(path):
    """Documentation retirée de la version publique."""
    try:
        raw_path = os.fspath(path)
    except TypeError:
        return ""
    return os.path.normcase(os.path.abspath(os.path.realpath(raw_path)))

def _pytest_est_actif():
    """Documentation retirée de la version publique."""
    return (
        "pytest" in sys.modules
        or os.environ.get("PYTEST_CURRENT_TEST") is not None
        or os.environ.get("GESTION_LOCATIVE_PYTEST") == "1"
    )

def _db_path_est_prod(path):
    return _normaliser_db_path(path) in {
        _normaliser_db_path(prod_path) for prod_path in _PRODUCTION_DB_PATHS
    }

def _assert_db_path_non_prod_pendant_pytest(operation):
    """Documentation retirée de la version publique."""
    if _pytest_est_actif() and _db_path_est_prod(DB_PATH):
        raise RuntimeError(
            "Acces SQLite bloque pendant pytest: "
            f"{operation} cible la base de production {DB_PATH!r}. "
            "Utiliser db_test/app_test ou un chemin tmp_path."
        )

BACKUP_DIR  = os.path.join(BASE_DIR, 'données', 'backups')

UPLOAD_DIR  = os.path.join(BASE_DIR, 'uploads')

def get_db():
    _assert_db_path_non_prod_pendant_pytest("get_db")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("PRAGMA busy_timeout = 5000")
    return conn

@contextmanager
def get_db_context(commit=False):
    """Documentation retirée de la version publique."""
    conn = get_db()
    try:
        yield conn
        if commit:
            conn.commit()
    except Exception:
        if commit:
            conn.rollback()
        raise
    finally:
        conn.close()

def _jeter_lecture():
    from flask import g

    garde = g.pop('_lecture', None)
    if garde is not None and garde[1] == threading.get_ident():
        garde[2].close()

def fermer_lecture_de_page(exception=None):
    """Documentation retirée de la version publique."""
    from flask import g, has_app_context

    if has_app_context():
        _jeter_lecture()
        g._lecture_finie = True

def _lecture_de_page():
    """Documentation retirée de la version publique."""
    from flask import g, has_request_context, request

    if not has_request_context() or g.get('_lecture_finie'):
        return None
    if request.method not in ('GET', 'HEAD') and not g.get('_lecture_envoi'):
        return None
    _assert_db_path_non_prod_pendant_pytest("lecture de page")
    garde = g.get('_lecture')
    if garde is not None:
        chemin, fil, conn = garde
        if fil != threading.get_ident():
            return None
        if chemin == DB_PATH:
            return conn
        _jeter_lecture()
    chemin = DB_PATH
    conn = get_db()
    g._lecture = (chemin, threading.get_ident(), conn)
    return conn

@contextmanager
def lecture_pendant_un_envoi():
    """Documentation retirée de la version publique."""
    from flask import g

    g._lecture_envoi = True
    try:
        yield
    finally:
        g.pop('_lecture_envoi', None)
        _jeter_lecture()

def _lire(query, params, extraire):
    conn = _lecture_de_page()
    if conn is None:
        with get_db_context() as conn:
            return extraire(conn.execute(query, params))
    try:
        curseur = conn.execute(query, params)
        try:
            resultat = extraire(curseur)
        finally:
            curseur.close()
        if conn.in_transaction:
            conn.rollback()
    except BaseException:
        _jeter_lecture()
        raise
    return resultat

@contextmanager
def connexion_de_lecture():
    """Documentation retirée de la version publique."""
    conn = _lecture_de_page()
    if conn is None:
        with get_db_context() as conn:
            yield conn
        return
    try:
        yield conn
        if conn.in_transaction:
            conn.rollback()
    except BaseException:
        _jeter_lecture()
        raise

def fetchall(query, params=()):
    return [dict(r) for r in _lire(query, params, lambda curseur: curseur.fetchall())]

def fetchone(query, params=()):
    row = _lire(query, params, lambda curseur: curseur.fetchone())
    return dict(row) if row else None

def execute(query, params=()):
    with get_db_context(commit=True) as conn:
        conn.execute(query, params)

def _cle_mode_suivi(value):
    texte = str(value or '').strip().lower()
    texte = ''.join(
        ch for ch in unicodedata.normalize('NFD', texte)
        if unicodedata.category(ch) != 'Mn'
    )
    return re.sub(r'[^a-z0-9]+', ' ', texte).strip()

def normaliser_mode_suivi(value, autoriser_vide=False):
    if value is None or str(value).strip() == '':
        if autoriser_vide:
            return ''
        return MODE_SUIVI_DEFAUT

    texte = str(value).strip()
    if texte in MODES_SUIVI:
        return texte

    mode = _MODES_SUIVI_ALIAS.get(_cle_mode_suivi(texte))
    if mode:
        return mode

    raise ValueError(f"mode_suivi invalide : {value!r}")

def impact_mode_suivi(mode):
    mode_normalise = normaliser_mode_suivi(mode)
    impact = _MODE_SUIVI_IMPACTS.get(mode_normalise, _MODE_SUIVI_IMPACTS[MODE_SUIVI_DEFAUT])
    return {
        'mode': mode_normalise,
        'label': impact['label'],
        'resume': impact['resume'],
        'suivi': list(impact['suivi']),
        'allege': list(impact['allege']),
        'locatif': impact['locatif'],
        'cockpit_bancaire': impact['cockpit_bancaire'],
    }

def impacts_mode_suivi():
    return [impact_mode_suivi(mode) for mode in MODES_SUIVI]

def _row_get(row, key, default=None):
    if not row:
        return default
    if hasattr(row, 'get'):
        return row.get(key, default)
    try:
        return row[key]
    except Exception:
        return default

def mode_suivi_effectif(id_bien=None, bien=None, societe=None):
    if bien is None and id_bien:
        bien = fetchone(
            "SELECT id_bien, id_societe, mode_suivi_override FROM biens WHERE id_bien=?",
            (id_bien,),
        )

    if bien:
        override = _row_get(bien, 'mode_suivi_override')
        if override:
            return normaliser_mode_suivi(override)

        id_societe = _row_get(bien, 'id_societe')
        if societe is None and id_societe:
            societe = fetchone(
                "SELECT id_societe, mode_suivi_defaut FROM societes WHERE id_societe=?",
                (id_societe,),
            )

    if societe:
        return normaliser_mode_suivi(_row_get(societe, 'mode_suivi_defaut'))

    return MODE_SUIVI_DEFAUT

def get_provenance_champs(entite_type, entite_id, nom_champs=None):
    """Documentation retirée de la version publique."""
    if not entite_type or not entite_id:
        return {}
    params = [entite_type, str(entite_id)]
    q = (
        "SELECT nom_champ, source_type, source_reference, source_details, "
        "confiance, date_observation "
        "FROM provenance_champs "
        "WHERE entite_type=? AND entite_id=?"
    )
    if nom_champs:
        q += " AND nom_champ IN ({})".format(",".join("?" for _ in nom_champs))
        params.extend(list(nom_champs))
    rows = fetchall(q, tuple(params))
    return {r["nom_champ"]: r for r in rows}

def upsert_provenance_champ(
    entite_type,
    entite_id,
    nom_champ,
    source_type,
    source_reference="",
    source_details="",
    confiance=None,
):
    """Documentation retirée de la version publique."""
    if not entite_type or not entite_id or not nom_champ or not source_type:
        return
    execute(
        """
        INSERT INTO provenance_champs
            (entite_type, entite_id, nom_champ, source_type,
             source_reference, source_details, confiance, date_observation)
        VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
        ON CONFLICT(entite_type, entite_id, nom_champ)
        DO UPDATE SET
            source_type=excluded.source_type,
            source_reference=excluded.source_reference,
            source_details=excluded.source_details,
            confiance=excluded.confiance,
            date_observation=datetime('now', 'localtime')
        """,
        (
            entite_type,
            str(entite_id),
            nom_champ,
            source_type,
            source_reference or "",
            source_details or "",
            confiance,
        ),
    )

def recherche_globale(query):
    """Documentation retirée de la version publique."""
    q = f'%{query}%'
    locataires = fetchall("""
        SELECT l.id_locataire, l.identite_complete, l.email_contact,
               l.statut_locataire, b.adresse_complete
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        WHERE l.id_locataire LIKE ? OR l.identite_complete LIKE ?
           OR l.email_contact LIKE ? OR l.telephone LIKE ?
        ORDER BY l.identite_complete
        LIMIT 20
    """, (q, q, q, q))
    biens = fetchall("""
        SELECT b.id_bien, b.adresse_complete, b.type_lot,
               b.statut_bien, b.loyer_hc_base, s.nom_societe
        FROM biens b
        LEFT JOIN societes s ON b.id_societe=s.id_societe
        WHERE b.id_bien LIKE ? OR b.adresse_complete LIKE ? OR b.type_lot LIKE ?
        ORDER BY b.adresse_complete
        LIMIT 20
    """, (q, q, q))
    flux = fetchall("""
        SELECT f.id_transaction, f.mois_facturation, f.total_appele,
               f.total_encaisse_reel, f.statut_paiement, l.identite_complete
        FROM flux_financiers f
        LEFT JOIN locataires l ON f.id_locataire=l.id_locataire
        WHERE f.id_transaction LIKE ? OR f.mois_facturation LIKE ?
           OR l.identite_complete LIKE ?
        ORDER BY f.mois_facturation DESC
        LIMIT 20
    """, (q, q, q))
    travaux_res = fetchall("""
        SELECT t.id_travaux, t.description, t.statut, t.montant_ttc,
               b.adresse_complete
        FROM travaux t
        LEFT JOIN biens b ON t.id_bien=b.id_bien
        WHERE t.description LIKE ? OR t.prestataire LIKE ?
           OR b.adresse_complete LIKE ?
        ORDER BY t.date_debut DESC
        LIMIT 20
    """, (q, q, q))
    documents_res = fetchall("""
        SELECT d.*,
               CASE d.type_entite
                 WHEN 'locataire' THEN l.identite_complete
                 WHEN 'bien'      THEN b.adresse_complete
               END AS libelle_entite
        FROM documents d
        LEFT JOIN locataires l ON d.type_entite='locataire' AND d.id_entite=l.id_locataire
        LEFT JOIN biens      b ON d.type_entite='bien'      AND d.id_entite=b.id_bien
        WHERE d.type_document LIKE ? OR d.nom_fichier LIKE ? OR d.notes LIKE ?
        LIMIT 20
    """, (q, q, q))
    return {
        'locataires': locataires,
        'biens':      biens,
        'flux':       flux,
        'travaux':    travaux_res,
        'documents':  documents_res,
    }

_REEXPORTS_BACKUP = (
    'backup_db', 'backup_db_auto', 'reset_backup_auto_garde_fou_pour_tests',
    'cleanup_old_backups', 'list_backups',

    'destination_backup_defaut', 'resoudre_destination_backup',
    'valider_destination_backup', 'definir_destination_backup',
    'PARAM_CLE_DESTINATION_BACKUP',
    'list_backups_consolides', 'supprimer_backup',
    'preparer_restauration', 'annuler_restauration_en_attente',
    'lire_marqueur_restauration', 'lire_marqueur_echec_restauration',
    'effacer_marqueur_echec_restauration',
    'executer_bascule_restauration_si_necessaire',
    'finaliser_journal_restauration',

    'sauvegarder_avant_migration', 'SauvegardeAvantMigrationImpossible',

    'DemarrageRefuse', 'MigrationEchoueeApresSauvegarde',
    'reinitialiser_sauvegardes_forcees_pour_tests',
)
_REEXPORTS_SCHEMA = (
    'SCHEMA', 'init_db', '_migrer_adresses_structurees', '_migrate',
    '_migrer_fts5_documents', '_migrate_to_centimes', '_fix_locataires_centimes',
    '_fix_trigger_chevauchement_null', '_normaliser_formes_juridiques',
    '_seed_parametres_gemma', '_retro_remplir_gemma_corrections_contexte',
    '_seed_documents_obligatoires', '_seed_categories_comptables',
    '_seed_indices', '_fix_rapprochement_montants_x100',
    'verifier_integrite_referentielle',
    'MIGRATIONS_VERSIONNEES', '_appliquer_migrations_versionnees',
    'etat_base_avant_init',
)

def __getattr__(name):
    if name in _REEXPORTS_BACKUP:
        from db import backup as _backup
        return getattr(_backup, name)
    if name in _REEXPORTS_SCHEMA:
        from db import schema as _schema
        return getattr(_schema, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
