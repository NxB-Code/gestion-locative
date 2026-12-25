"""Documentation retirée de la version publique."""
from flask import Flask, render_template, request, redirect, url_for as _flask_url_for
from flask import abort, Response
from werkzeug.routing import BuildError
from db.backup import DemarrageRefuse, marqueur_reprise_present
from db.core import fermer_lecture_de_page
from db import journal_externe
from services import refus_demarrage
import ouvrir_navigateur
from database import (
    init_db, get_db, get_parametre,
    backup_db, backup_db_auto, cleanup_old_backups,
    get_documents, enregistrer_action,

    executer_bascule_restauration_si_necessaire, finaliser_journal_restauration,
)
import os, re, secrets, logging, unicodedata
from pathlib import Path
from datetime import datetime, date

app = Flask(__name__)

app.teardown_appcontext(fermer_lecture_de_page)

def _load_or_generate_secret_key() -> str:
    """Documentation retirée de la version publique."""
    key = os.environ.get('FLASK_SECRET_KEY')
    if key:
        return key
    key_file = Path(__file__).parent / '.secret_key'
    if key_file.exists():
        return key_file.read_text().strip()
    key = secrets.token_hex(32)
    key_file.write_text(key)
    return key

app.secret_key = _load_or_generate_secret_key()
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
app.config['MAX_ENVOI_PHOTOS'] = 64 * 1024 * 1024

app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

app.config['SESSION_COOKIE_SECURE'] = os.environ.get('FLASK_ENV') == 'production'
app.config['PERMANENT_SESSION_LIFETIME'] = 3600 * 8

_HOTES_LOCAUX = frozenset({'127.0.0.1', 'localhost', '[::1]'})

def _hote_est_local(hote):
    """Documentation retirée de la version publique."""
    hote = (hote or '').strip().lower()
    if hote.startswith('['):
        fin = hote.find(']')
        if fin < 0:
            return False
        nom, reste = hote[:fin + 1], hote[fin + 1:]
    else:
        nom, separateur, port = hote.partition(':')
        reste = separateur + port
    if reste and not (reste.startswith(':') and reste[1:].isdigit()):
        return False
    return nom in _HOTES_LOCAUX

@app.before_request
def _refuser_hote_non_local():
    try:
        hote = request.host
    except Exception:
        hote = ''
    if not _hote_est_local(hote):
        return Response("Adresse refusée : cette application ne répond qu'en local (127.0.0.1 ou localhost).",
                        status=400, mimetype='text/plain')

@app.before_request
def _borne_d_envoi_des_photos():
    """Documentation retirée de la version publique."""
    if request.method != 'POST' or request.endpoint != 'biens.bien_photos_upload':
        return
    request.max_content_length = app.config['MAX_ENVOI_PHOTOS']

try:
    from flask_wtf.csrf import CSRFProtect, CSRFError
    csrf = CSRFProtect(app)

    app.config['WTF_CSRF_TIME_LIMIT'] = app.config['PERMANENT_SESSION_LIFETIME']

    @app.after_request
    def _resigner_la_session_d_une_page_a_jeton(reponse):
        from flask import g, session
        if app.config['WTF_CSRF_FIELD_NAME'] in g:
            session.modified = True
        return reponse
except ImportError:
    import sys
    logging.critical(
        "ERREUR CRITIQUE : Flask-WTF n'est pas installé — "
        "la protection CSRF est DÉSACTIVÉE. "
        "L'application refuse de démarrer sans cette protection. "
        "Exécutez : pip install flask-wtf"
    )
    print(
        "\n╔══════════════════════════════════════════════════════════════╗\n"
        "║  ERREUR : Flask-WTF requis pour la protection CSRF.        ║\n"
        "║  Exécutez : pip install flask-wtf                          ║\n"
        "╚══════════════════════════════════════════════════════════════╝\n",
        file=sys.stderr
    )
    sys.exit(1)

from services.carte_interne import installer_carte_interne
installer_carte_interne(app)
from services.navigation_unifiee import installer_pile_retour; installer_pile_retour(app)

from services.journal_logiciel import installer_journal
_file_handler = installer_journal(
    app, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app_errors.log'))

from database import UPLOAD_DIR
os.makedirs(UPLOAD_DIR, exist_ok=True)

app.jinja_env.globals['get_documents'] = get_documents
from services.depense_document import bouton_depense_document
app.jinja_env.globals['bouton_depense_document'] = bouton_depense_document
from database import get_historique_revisions
app.jinja_env.globals['get_historique_revisions'] = get_historique_revisions
from database import get_historique_baux
app.jinja_env.globals['get_historique_baux'] = get_historique_baux
from database import get_solde_locataire
app.jinja_env.globals['get_solde_locataire'] = get_solde_locataire

from db.plancher import annee_plancher, date_plancher, mois_plancher, libelle_plancher
app.jinja_env.globals['plancher_annee'] = annee_plancher
app.jinja_env.globals['plancher_date'] = date_plancher
app.jinja_env.globals['plancher_mois'] = mois_plancher
app.jinja_env.globals['plancher_libelle'] = libelle_plancher

from services.comptes_exercices import libelle_bouton_creer_exercice, LIBELLE_BOUTON_COMPTE_PROVISOIRE
app.jinja_env.globals['libelle_bouton_creer_exercice'] = libelle_bouton_creer_exercice
app.jinja_env.globals['libelle_bouton_compte_provisoire'] = LIBELLE_BOUTON_COMPTE_PROVISOIRE

from helpers import cents_to_euros, cents_or_dash, int_or_dash, montant_fr
app.jinja_env.filters['cents_to_euros'] = cents_to_euros
app.jinja_env.filters['cents_or_dash']  = cents_or_dash
app.jinja_env.filters['int_or_dash']    = int_or_dash
app.jinja_env.filters['montant_fr']     = montant_fr

from db.fiscal.liasse import case_fr
app.jinja_env.filters['case_fr']        = case_fr

from db.fiscal.liasse.controle_releve import libelle_etat
app.jinja_env.filters['etat_controle_fr'] = libelle_etat

from db.ventilation_loyers import statut_du_flux
app.jinja_env.filters['statut_affiche_flux'] = statut_du_flux

from helpers import (
    libelle_statut_rapprochement, libelle_type_origine_rapprochement, libelle_type_document,
)
app.jinja_env.filters['libelle_statut_rapprochement']      = libelle_statut_rapprochement
app.jinja_env.filters['libelle_type_origine_rapprochement'] = libelle_type_origine_rapprochement
app.jinja_env.filters['libelle_type_document']              = libelle_type_document

from helpers import libelle_source_retenue
app.jinja_env.filters['libelle_source_retenue'] = libelle_source_retenue

from helpers import explication_methode_rapprochement
app.jinja_env.filters['explication_methode_rapprochement'] = explication_methode_rapprochement

from helpers import libelle_passe_rapprochement
app.jinja_env.filters['libelle_passe_rapprochement'] = libelle_passe_rapprochement

from helpers import (
    libelle_type_flux_regularisation, libelle_methode_rapprochement_regularisation,
)
app.jinja_env.filters['libelle_type_flux_regularisation'] = libelle_type_flux_regularisation
app.jinja_env.filters['libelle_methode_rapprochement_regularisation'] = libelle_methode_rapprochement_regularisation

from db.quittances_presentation import numero_affiche_flux, numero_affiche_trimestre
app.jinja_env.filters['numero_affiche_flux'] = numero_affiche_flux
from db import quittances_presentation as _presentation_quittance
app.jinja_env.filters['date_quittance'] = _presentation_quittance.date_jj_mm_aaaa
app.jinja_env.filters['montant_signe_fr'] = _presentation_quittance.montant_signe_fr
app.jinja_env.filters['forme_est_nom_propre'] = _presentation_quittance.forme_est_nom_propre
app.jinja_env.filters['forme_en_toutes_lettres'] = _presentation_quittance.forme_en_toutes_lettres
app.jinja_env.filters['lot_hors_loi_1989'] = _presentation_quittance.lot_hors_loi_1989
app.jinja_env.globals['intervalle_mois_texte'] = _presentation_quittance.intervalle_mois_texte
app.jinja_env.globals['liaison_premier_mois'] = _presentation_quittance.liaison_premier_mois
app.jinja_env.globals['titre_document_mensuel'] = _presentation_quittance.titre_document_mensuel
app.jinja_env.globals['periode_mois_texte'] = _presentation_quittance.periode_mois_texte
app.jinja_env.globals['nom_du_mois'] = _presentation_quittance.nom_du_mois
app.jinja_env.globals['libelle_mois_detail'] = _presentation_quittance.libelle_mois_detail
app.jinja_env.globals['mois_en_lettres'] = _presentation_quittance.mois_en_lettres
app.jinja_env.globals['numero_affiche_trimestre'] = numero_affiche_trimestre

@app.context_processor
def inject_navigation_arborescence():
    from navigation import construire_navigation, sous_groupes_actifs
    from services.navigation_unifiee import contexte_navigation
    return {'navigation_groupes': construire_navigation(contexte_societe='' if request.endpoint == 'parametres.espace_navigation' and (request.view_args or {}).get('espace') == 'reglages' else None),

            'navigation_sous_groupes': sous_groupes_actifs(),
            **contexte_navigation()}

@app.context_processor
def inject_now():
    return {'now': datetime.now()}

@app.context_processor
def inject_mode_demo():
    """Documentation retirée de la version publique."""
    return {'mode_demo': os.environ.get('GESTION_LOCATIVE_DEMO', '').strip() == '1'}

ENV_MODE_PREUVE = 'GESTION_LOCATIVE_PREUVE'
from db.operations import (  # noqa: E402 — definis avec le point unique des reglages d'envoi
    PARAM_NATURE_BASE, NATURE_BASE_PREUVE_2025, MOTIF_ENVOI_DESACTIVE_PREUVE, base_de_preuve_courante,
    MOTIF_ENVOI_DESACTIVE, envoi_courriels_actif,
)

def _motif_envoi_desactive():
    """Documentation retirée de la version publique."""
    if base_de_preuve_courante():
        return MOTIF_ENVOI_DESACTIVE_PREUVE
    return '' if envoi_courriels_actif() else MOTIF_ENVOI_DESACTIVE
TEXTE_BANDEAU_PREUVE = 'BASE DE PREUVE 2025 — copie, pas vos données réelles'
TEXTE_BANDEAU_BASE_DE_PREUVE_REELLE = 'Cette base est une base de preuve, pas votre base réelle'
_bases_de_preuve_journalisees = set()

def _mode_preuve_actif():
    return os.environ.get(ENV_MODE_PREUVE, '').strip() == '1'

def _journaliser_base_de_preuve_vue_par_le_logiciel_reel(nature, annee_plancher_lue):
    """Documentation retirée de la version publique."""
    from db import core as _core  # noqa: PLC0415
    cle = _core._normaliser_db_path(_core.DB_PATH)
    if cle in _bases_de_preuve_journalisees:
        return
    from database import enregistrer_action as _enregistrer  # noqa: PLC0415
    ecrit = _enregistrer(
        'alerte_base_preuve', 'systeme', entite_id='base',
        description=("L'application réelle (sans mode preuve) est ouverte sur une base de preuve "
                     f"ou à plancher de saisie anormal : nature_base = « {nature or 'absente'} », "
                     f"plancher de saisie = {annee_plancher_lue}."),
        est_automatique=1)
    if ecrit is not None:
        _bases_de_preuve_journalisees.add(cle)

def _etat_nature_base():
    """Documentation retirée de la version publique."""
    from db import core as _core  # noqa: PLC0415
    from db.plancher import annee_plancher, ANNEE_PLANCHER_DEFAUT  # noqa: PLC0415
    nature = (get_parametre(PARAM_NATURE_BASE, '') or '').strip()
    est_preuve = nature == NATURE_BASE_PREUVE_2025
    if _mode_preuve_actif():
        return {'genre': 'preuve', 'texte': TEXTE_BANDEAU_PREUVE} if est_preuve else None
    annee = annee_plancher()
    if est_preuve or annee != ANNEE_PLANCHER_DEFAUT:
        _journaliser_base_de_preuve_vue_par_le_logiciel_reel(nature, annee)
        return {'genre': 'alerte', 'texte': TEXTE_BANDEAU_BASE_DE_PREUVE_REELLE}
    return None

def _garde_mode_preuve_au_demarrage(apres_restauration=False):
    """Documentation retirée de la version publique."""
    if not _mode_preuve_actif():
        return
    from db import core as _core_preuve  # noqa: PLC0415
    refus = verifier_base_pour_mode_preuve(_core_preuve.DB_PATH)
    if refus:
        import sys as _sys_preuve  # noqa: PLC0415
        if apres_restauration:
            import os as _os_preuve  # noqa: PLC0415
            base = _os_preuve.path.realpath(_core_preuve.DB_PATH)
            dossier_base = _os_preuve.path.dirname(base)
            sauvegardes = (_os_preuve.environ.get('GESTION_LOCATIVE_BACKUP_DIR')
                           or _os_preuve.path.join(_os_preuve.path.dirname(dossier_base), 'Sauvegardes_preuve'))
            refus += (" Une restauration vient d'être appliquée et a remplacé la base de preuve. Pour la retrouver : "
                      f"fermez ce programme, recopiez le fichier gestion_pre_restauration_*.db le plus récent "
                      f"(dossier « {sauvegardes} », à défaut « {_os_preuve.path.join(dossier_base, 'backups')} ») "
                      f"sur « {base} », puis relancez Preuve\\Lancer_Preuve_2025.bat.")
        print("\n" + refus + "\n", file=_sys_preuve.stderr)
        raise SystemExit(1)

@app.context_processor
def inject_bandeau_nature_base():
    """Documentation retirée de la version publique."""
    try:
        from flask import g, has_request_context  # noqa: PLC0415
        from db import core as _core  # noqa: PLC0415
        if not has_request_context():
            return {'bandeau_base': _etat_nature_base(),
                    'envoi_desactive_motif': _motif_envoi_desactive()}

        if getattr(g, '_etat_nature_base', (None, None, None))[0] != _core.DB_PATH:
            g._etat_nature_base = (_core.DB_PATH, _etat_nature_base(),
                                   _motif_envoi_desactive())
        return {'bandeau_base': g._etat_nature_base[1], 'envoi_desactive_motif': g._etat_nature_base[2]}
    except Exception:  # noqa: BLE001 — un bandeau ne doit jamais casser une page
        logging.error("Bandeau de nature de la base indisponible", exc_info=True)
        return {'bandeau_base': None, 'envoi_desactive_motif': ''}

@app.context_processor
def inject_restauration_en_attente():
    """Documentation retirée de la version publique."""
    try:
        from flask import g, has_request_context  # noqa: PLC0415
        from db import backup as _backup, core as _core  # noqa: PLC0415
        if not has_request_context():
            return {'restauration_attendue': None}
        if getattr(g, '_restauration_attendue', (None, None))[0] != _core.DB_PATH:
            marqueur = _backup.lire_marqueur_restauration()
            attendue = None if marqueur is None else {'depuis': _backup.saisie_depuis(marqueur.get('nom_origine'))}
            g._restauration_attendue = (_core.DB_PATH, attendue)
        return {'restauration_attendue': g._restauration_attendue[1]}
    except Exception:  # noqa: BLE001 — un bandeau ne doit jamais casser une page
        logging.error("Bandeau de restauration en attente indisponible", exc_info=True)
        return {'restauration_attendue': None}

def verifier_base_pour_mode_preuve(chemin_base):
    """Documentation retirée de la version publique."""
    import sqlite3 as _sqlite3  # noqa: PLC0415
    geste = ("Geste : lancez Preuve\\Lancer_Preuve_2025.bat (il crée la base de preuve si elle n'existe pas ; "
             "avec --recreer, l'ancienne base est d'abord sauvegardée).")
    try:
        conn = _sqlite3.connect(Path(chemin_base).resolve().as_uri() + '?mode=ro', uri=True)
        try:
            ligne = conn.execute(
                "SELECT valeur FROM parametres WHERE cle = ? AND (id_societe IS NULL OR id_societe = '')",
                (PARAM_NATURE_BASE,)).fetchone()
        finally:
            conn.close()
    except _sqlite3.Error as exc:
        logging.error("Mode preuve : base illisible, détail non montré", exc_info=exc)
        return (f"Mode preuve refusé : la base {chemin_base} est illisible (le détail est dans le journal). "
                "Rien n'a été écrit. " + geste)
    if ligne is None or (ligne[0] or '').strip() != NATURE_BASE_PREUVE_2025:
        return (f"Mode preuve refusé : la base {chemin_base} n'est pas une base de preuve "
                f"(« {PARAM_NATURE_BASE} » absent ou différent de « {NATURE_BASE_PREUVE_2025} »). "
                "Rien n'a été écrit. " + geste)
    return None

def _charger_cp_zone_tendue():
    """Documentation retirée de la version publique."""
    import json
    chemin = os.path.join(os.path.dirname(__file__), 'data', 'zones_tendues.json')
    try:
        with open(chemin, encoding='utf-8') as f:
            data = json.load(f)
        return list(data.get('codes_postaux', {}).keys())
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (app.py:_charger_cp_zone_tendue) — dette 12d", exc_info=True)
        return []

def _charger_cp_zone_tendue_partiels():
    """Documentation retirée de la version publique."""
    import json
    chemin = os.path.join(os.path.dirname(__file__), 'data', 'zones_tendues.json')
    try:
        with open(chemin, encoding='utf-8') as f:
            data = json.load(f)
        return list(data.get('codes_postaux_partiels', {}).keys())
    except Exception:
        import logging as _log_zt  # noqa: PLC0415
        _log_zt.error("Lecture des codes postaux partagés de la zone tendue impossible (app.py)", exc_info=True)
        return []

_CP_ZONE_TENDUE_LIST = _charger_cp_zone_tendue()
_CP_ZONE_TENDUE_PARTIELS_LIST = _charger_cp_zone_tendue_partiels()

@app.context_processor
def inject_zones_tendues():
    """Documentation retirée de la version publique."""
    return {'zones_tendues_cp_list': _CP_ZONE_TENDUE_LIST,
            'zones_tendues_cp_partiels': _CP_ZONE_TENDUE_PARTIELS_LIST}

@app.context_processor
def inject_reglages_affichage():
    """Documentation retirée de la version publique."""
    try:
        from routes.parametres import niveau_affichage_effectif, densite_carte_effective
        niveau_affichage = niveau_affichage_effectif()
        densite_carte = densite_carte_effective()
    except Exception:
        import logging as _log_12d2  # noqa: PLC0415
        _log_12d2.error("Exception avalee silencieusement (app.py:inject_reglages_affichage) — dette 12d", exc_info=True)
        niveau_affichage, densite_carte = 'complet', 'confort'

    return {
        'niveau_affichage': niveau_affichage,
        'densite_carte': densite_carte,
    }

@app.template_filter('surligner_snippet')
def surligner_snippet_filter(texte):
    """Documentation retirée de la version publique."""
    from markupsafe import Markup, escape
    echappe = str(escape(texte or ''))
    return Markup(echappe.replace('[[MARK]]', '<mark>')
                         .replace('[[/MARK]]', '</mark>'))
@app.context_processor
def inject_couverture_navigation():
    """Documentation retirée de la version publique."""
    try:
        from services.couverture_navigation import construire_couverture_navigation

        ids_societes = [
            request.args.get(cle)
            for cle in ("id_societe", "societe")
            if request.args.get(cle)
        ]
        ids_biens = [
            request.args.get(cle)
            for cle in ("id_bien", "bien")
            if request.args.get(cle)
        ]
        return {
            "couverture_navigation": construire_couverture_navigation(
                ids_societes=ids_societes,
                ids_biens=ids_biens,
            )
        }
    except Exception:
        return {"couverture_navigation": {"domaines": {}, "biens": []}}

@app.template_filter('slug')
def slug_filter(s):
    """Documentation retirée de la version publique."""
    if not s:
        return ''

    s = unicodedata.normalize('NFD', str(s))
    s = s.encode('ascii', 'ignore').decode('ascii')

    s = re.sub(r"[^a-zA-Z0-9]+", '-', s)

    s = re.sub(r'-{2,}', '-', s).strip('-')
    return s

from flask.sessions import SecureCookieSessionInterface  # noqa: E402

def _smart_url_for(endpoint, **values):
    """Documentation retirée de la version publique."""
    try:
        return _flask_url_for(endpoint, **values)
    except BuildError:
        from flask import current_app
        for bp_name in current_app.blueprints:
            try:
                return _flask_url_for(f'{bp_name}.{endpoint}', **values)
            except BuildError:
                continue
        raise

app.jinja_env.globals['url_for'] = _smart_url_for
from services.navigation_unifiee import nav_url as _nav_url_unifiee
app.jinja_env.globals['nav_url'] = _nav_url_unifiee

class _SessionSaufPetitesCopies(SecureCookieSessionInterface):
    """Documentation retirée de la version publique."""
    def save_session(self, app, session, response):
        if request.endpoint != 'biens.bien_photo_miniature':
            super().save_session(app, session, response)

app.session_interface = _SessionSaufPetitesCopies()

_db_initialized = False
_db_init_lock = __import__('threading').Lock()

def _sauvegarde_quotidienne_avant_init():
    """Documentation retirée de la version publique."""
    if app.config.get('TESTING') or app.config.get('DISABLE_AUTO_BACKUP'):
        return
    from db import garde_version  # noqa: PLC0415

    if garde_version.refus_au_demarrage() is not None:
        return
    try:
        backup_db_auto(intervalle_secondes=86400)
    except Exception:
        import logging as _log_b6  # noqa: PLC0415
        _log_b6.error("Sauvegarde quotidienne avant init_db en echec (non bloquant)", exc_info=True)

def _garde_version_au_demarrage():
    """Documentation retirée de la version publique."""
    from db import garde_version  # noqa: PLC0415
    refus = garde_version.refus_au_demarrage(avec_base=False)
    if refus is not None:
        import sys as _sys  # noqa: PLC0415
        logging.critical("Demarrage refuse : %s", refus)
        print("\nDEMARRAGE REFUSE - " + str(refus) + "\n", file=_sys.stderr)
        refus_demarrage.montrer(refus_demarrage.depuis_message('code_non_valide', str(refus)))
        raise SystemExit(1)

def _initialiser_base_au_demarrage():
    """Documentation retirée de la version publique."""
    global _db_initialized
    _sauvegarde_quotidienne_avant_init()
    try:
        init_db()
        _db_initialized = True
    except DemarrageRefuse as _exc:
        import sys as _sys  # noqa: PLC0415
        logging.critical("Demarrage refuse : %s", _exc)
        print("\nDEMARRAGE REFUSE - " + str(_exc) + "\n", file=_sys.stderr)
        raise SystemExit(1)
    except Exception as _exc:
        logging.warning("init_db avant demarrage Gemma : %s", _exc)

CACHE_IA_RETENTION_JOURS = 90
_cache_ia_purge_fait = False

@app.before_request
def setup():
    """Documentation retirée de la version publique."""
    global _db_initialized

    if not _db_initialized:
        with _db_init_lock:
            if not _db_initialized:

                _sauvegarde_quotidienne_avant_init()
                try:
                    init_db()
                except DemarrageRefuse as _exc_b6:

                    logging.critical("Demarrage refuse : %s", _exc_b6)
                    return Response(
                        "Demarrage refuse - " + _exc_b6.message_utilisateur,
                        status=503, mimetype='text/plain',
                    )
                _db_initialized = True

    if app.config.get('TESTING') or app.config.get('DISABLE_AUTO_BACKUP'):
        return

    try:
        backup_db_auto(intervalle_secondes=86400)
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (app.py:setup) — dette 12d", exc_info=True)
        pass

    global _cache_ia_purge_fait
    if not _cache_ia_purge_fait:
        _cache_ia_purge_fait = True
        try:
            from services.cache_ia import purger_cache_ancien  # noqa: PLC0415
            nb_supprimees = purger_cache_ancien(CACHE_IA_RETENTION_JOURS)
            if nb_supprimees:
                app.logger.info(
                    "Cache IA : purge demarrage, %d entree(s) de plus de "
                    "%d jours supprimee(s).",
                    nb_supprimees, CACHE_IA_RETENTION_JOURS,
                )
        except Exception:
            app.logger.warning(
                "Cache IA : purge demarrage ignoree", exc_info=True,
            )

from modules import installer_garde as _installer_garde_modules  # noqa: E402
_installer_garde_modules(app)

from helpers import compacter_flashes  # noqa: E402

@app.after_request
def _compacter_flashes_session(response):
    from flask import session as flask_session
    flashes = flask_session.get('_flashes')
    compacte = compacter_flashes(flashes)
    if compacte is not flashes:
        flask_session['_flashes'] = compacte
    return response

@app.errorhandler(404)
def page_non_trouvee(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def erreur_serveur(e):
    app.logger.error("Erreur 500 — %s %s", request.method, request.url, exc_info=True)
    return render_template('500.html'), 500

from db.fiscal.tva_echeance import TvaIllisible

@app.errorhandler(TvaIllisible)
def tva_illisible(e):
    """Documentation retirée de la version publique."""
    from flask import url_for
    from db.core import get_db_context
    from db.fiscal.tva_echeance import _identite_du_locataire
    from db.quittances_presentation import mois_en_lettres
    from db.quittances_tva import page_document_bloque
    app.logger.error("TVA illisible — %s %s", request.method, request.url, exc_info=True)
    id_transaction = getattr(e, 'id_transaction', None)
    flux = identite = None
    if id_transaction:
        with get_db_context() as conn:
            flux = conn.execute("SELECT mois_facturation, id_locataire FROM flux_financiers WHERE id_transaction = ?",
                                (id_transaction,)).fetchone()
            if flux:
                identite = _identite_du_locataire(conn, flux[1])
    if flux:
        texte = (f"TVA illisible sur l'échéance de {mois_en_lettres(flux[0])} de {identite} : les montants de TVA "
                 "enregistrés sont incohérents. Aucun chiffre n'est affiché. Ouvrez ce loyer, vérifiez le loyer et les "
                 "charges, puis enregistrez-le.")
        lien = (url_for('flux.flux_modifier', id_transaction=id_transaction), 'Ouvrir ce loyer')
    else:
        texte = ("TVA illisible sur une échéance : les montants de TVA enregistrés sont incohérents. Aucun chiffre "
                 "n'est affiché.")
        lien = (url_for('flux.flux_liste'), 'Ouvrir la liste des loyers')
    return page_document_bloque(texte, lien), 409

@app.route('/verifier/<token>')
def verifier_document(token):
    """Documentation retirée de la version publique."""
    from pdf_service import verifier_authenticite
    resultat = verifier_authenticite(token, app.secret_key)
    return render_template('verifier_document.html', resultat=resultat)

from routes.dashboard      import bp as dashboard_bp
from routes.societes       import bp as societes_bp
from routes.biens          import bp as biens_bp
from routes.locataires     import bp as locataires_bp
from routes.flux           import bp as flux_bp
from routes.fiscal         import bp as fiscal_bp
from routes.rapprochement  import bp as rapprochement_bp
from routes.depenses       import bp as depenses_bp
from routes.travaux        import bp as travaux_bp
from routes.sinistres      import bp as sinistres_bp
from routes.artisans       import bp as artisans_bp
from routes.gestionnaires  import bp as gestionnaires_bp
from routes.syndics        import bp as syndics_bp
from routes.fournisseurs   import bp as fournisseurs_bp
from routes.documents      import bp as documents_bp
from routes.communications import bp as communications_bp
from routes.baux           import bp as baux_bp
from routes.locatif        import bp as locatif_bp
from routes.parametres     import bp as parametres_bp
from routes.juridique      import bp as juridique_bp
from routes.edl            import bp as edl_bp
from routes.recherche      import bp as recherche_documents_bp

from routes.api_ia          import bp as api_ia_bp

from routes.comptabilite    import bp as comptabilite_bp
from routes.emprunts        import bp as emprunts_bp
from routes.factures_reparties import bp as factures_reparties_bp
from routes.frais_avances import bp as frais_avances_bp
from routes.copro           import bp as copro_bp
from routes.copro           import bouton_controle_syndic
app.jinja_env.globals['bouton_controle_syndic'] = bouton_controle_syndic
from routes.comptabilite_import import bp as comptabilite_import_bp
from routes.tva_controle import bp as tva_controle_bp
from routes.comptes_miroir import bp as comptes_miroir_bp
from routes.controle_liasse import bp as controle_liasse_bp, bloc_du_registre
app.jinja_env.globals['controle_registre'] = bloc_du_registre

for _bp in [dashboard_bp, societes_bp, biens_bp, locataires_bp, flux_bp,
            fiscal_bp, rapprochement_bp, depenses_bp, travaux_bp,
            sinistres_bp, artisans_bp, gestionnaires_bp, syndics_bp,
            fournisseurs_bp,
            documents_bp, communications_bp, baux_bp, locatif_bp,
            parametres_bp, juridique_bp, edl_bp, recherche_documents_bp,
            api_ia_bp, comptabilite_bp, emprunts_bp, factures_reparties_bp, copro_bp,
            comptabilite_import_bp, tva_controle_bp, comptes_miroir_bp, controle_liasse_bp, frais_avances_bp]:
    app.register_blueprint(_bp)

def _demarrage_ia_autorise() -> bool:
    """Documentation retirée de la version publique."""
    from services import lecture_ia
    return lecture_ia.lecture_ia_active()

@app.errorhandler(413)
def envoi_trop_lourd(e):
    """Documentation retirée de la version publique."""
    from routes.documents_import import taille_max_fichier_mo
    geste = ('collez plutôt son chemin dans le champ prévu' if request.path.endswith('/backup/complet/restaurer')
             else 'choisissez un fichier plus léger')
    message = (f"Ce fichier est trop lourd : {taille_max_fichier_mo()} Mo au plus par envoi. Rien n'a été enregistré. "
               f"Revenez en arrière, puis {geste}.")
    if request.endpoint == 'biens.bien_photos_upload':
        message = (f"Vos photos dépassent {app.config['MAX_ENVOI_PHOTOS'] // (1024 * 1024)} Mo en tout. "
                   "Rien n'a été enregistré. Envoyez-les en plusieurs fois.")
    if request.headers.get('X-Navigation-Unifiee') == '1':

        from flask import jsonify
        return jsonify(navigation_unifiee=1, etat='refus', formulaire=request.headers.get('X-Nav-Formulaire', ''),
                       requete=request.headers.get('X-Nav-Requete', ''), action=request.path, methode=request.method,
                       destination=None, messages=[message], formulaire_html=None), 422
    return app.jinja_env.get_template('413.html').render(message=message), 413

MESSAGE_PAGE_PERIMEE = ("Cette page n'est plus valable : elle est restée ouverte trop longtemps. Rien n'a été enregistré. "
                        "Ouvrez-la dans un nouvel onglet, puis recopiez votre saisie.")

@app.errorhandler(CSRFError)
def page_perimee(e):
    """Documentation retirée de la version publique."""
    app.logger.warning('Formulaire refusé, jeton non valable : %s %s (%s)', request.method, request.endpoint, e.description)
    if request.headers.get('X-Navigation-Unifiee') == '1':

        from flask import jsonify
        return jsonify(navigation_unifiee=1, etat='refus', formulaire=request.headers.get('X-Nav-Formulaire', ''),
                       requete=request.headers.get('X-Nav-Requete', ''), action=request.path, methode=request.method,
                       destination=None, messages=[MESSAGE_PAGE_PERIMEE], formulaire_html=None), 422
    return app.jinja_env.get_template('page_perimee.html').render(message=MESSAGE_PAGE_PERIMEE), 400

@app.context_processor
def inject_lecture_ia():
    """Documentation retirée de la version publique."""
    from services import lecture_ia
    return {'lecture_ia': lecture_ia.lecture_ia_active()}

def _demarrage_gemma_non_bloquant() -> None:
    """Documentation retirée de la version publique."""
    if not _demarrage_ia_autorise():
        app.logger.info("Demarrage hors IA : aucun moteur lance.")
        return
    try:

        from services.gemma_client import (  # noqa: PLC0415
            demarrer_llama_server,
            _detecter_ollama,
            _selectionner_modele_ollama,
        )
        runtime_pref = (
            get_parametre('gemma_runtime', 'auto') or 'auto'
        ).strip().lower()

        if runtime_pref == 'ollama':
            modeles = _detecter_ollama()
            modele_ollama = _selectionner_modele_ollama(modeles)
            if modele_ollama:
                app.logger.info(
                    "Gemma : runtime=ollama, modele=%s — llama-server non lance.",
                    modele_ollama,
                )
            else:
                app.logger.warning(
                    "Gemma : runtime=ollama force mais aucun modele utilisable "
                    "detecte sur 127.0.0.1:11434."
                )
            return

        if runtime_pref == 'auto':
            modeles = _detecter_ollama()
            modele_ollama = _selectionner_modele_ollama(modeles)
            if modele_ollama:
                app.logger.info(
                    "Gemma : auto-detection Ollama ok (modele=%s) — "
                    "llama-server non lance.",
                    modele_ollama,
                )
                return

        modele = get_parametre('gemma_modele_actif', 'e2b') or 'e2b'
        port_str = get_parametre('gemma_port', '8081') or '8081'
        try:
            port_val = int(port_str)
        except ValueError:
            port_val = 8081
        resultat = demarrer_llama_server(code_modele=modele, port=port_val)
        app.logger.info("Gemma startup llama.cpp : %s", resultat)
    except Exception as exc:  # noqa: BLE001

        app.logger.warning("Gemma : demarrage ignore (%s)", exc)

def _demarrage_bootstrap_ollama_non_bloquant() -> None:
    """Documentation retirée de la version publique."""
    if not _demarrage_ia_autorise():
        app.logger.info("Demarrage hors IA : aucun bootstrap ni telechargement.")
        return
    try:
        from services.bootstrap_ollama import demarrer_bootstrap_async  # noqa: PLC0415
        demarrer_bootstrap_async()
        app.logger.info("Bootstrap Ollama : thread demon lance (non-bloquant).")
    except Exception as exc:  # noqa: BLE001
        app.logger.warning(
            "Bootstrap Ollama : demarrage asynchrone ignore (%s)", exc,
        )

def _get_flask_run_host() -> str:
    host = (os.getenv('FLASK_RUN_HOST') or '127.0.0.1').strip() or '127.0.0.1'
    if host not in {'127.0.0.1', 'localhost', '::1'}:
        raise RuntimeError(
            "FLASK_RUN_HOST doit rester local: valeurs autorisees "
            "127.0.0.1, localhost ou ::1."
        )
    return host

def _get_flask_run_port() -> int:
    """Documentation retirée de la version publique."""
    brut = (os.getenv('GESTION_LOCATIVE_PORT') or '').strip()
    if not brut:
        return 5000
    try:
        port = int(brut)
    except ValueError:
        raise RuntimeError(f"GESTION_LOCATIVE_PORT invalide : {brut!r} (entier attendu).")
    if not 1024 <= port <= 65535:
        raise RuntimeError("GESTION_LOCATIVE_PORT doit être compris entre 1024 et 65535.")
    return port

if __name__ == '__main__':

    _garde_mode_preuve_au_demarrage()

    _garde_version_au_demarrage()

    try:
        _resultat_restauration = executer_bascule_restauration_si_necessaire()
        if _resultat_restauration.get('effectuee'):
            if _resultat_restauration.get('ok') and _resultat_restauration.get('reprise') and not _resultat_restauration.get('copie_protection_rejeu'):
                print("Restauration : reprise de la finalisation d'une restauration interrompue (trace a ecrire).")
            elif _resultat_restauration.get('ok'):
                print(
                    "Restauration : bascule effectuee avec succes depuis "
                    f"« {_resultat_restauration['marqueur'].get('nom_origine', '?')} ». "
                    "La base precedente a ete sauvegardee avant remplacement."
                )
            else:
                print(
                    "Restauration : ECHEC — la base actuelle n'a PAS ete "
                    f"modifiee. Motif : {_resultat_restauration.get('motif')}"
                )
    except Exception as _exc:
        _resultat_restauration = {'effectuee': False}
        logging.warning("Bascule de restauration au demarrage : %s", _exc)

    _garde_mode_preuve_au_demarrage(apres_restauration=bool(_resultat_restauration.get('effectuee')))

    _refus_donnees = refus_demarrage.controler_donnees_avant_init()
    if _refus_donnees is not None:
        refus_demarrage.refuser(_refus_donnees)

    try:
        _initialiser_base_au_demarrage()
    except SystemExit as _sortie:
        if isinstance(_sortie.__context__, DemarrageRefuse):
            refus_demarrage.montrer(refus_demarrage.depuis_exception(_sortie.__context__))
        raise

    if ((_resultat_restauration.get('effectuee') and _resultat_restauration.get('ok'))
            or marqueur_reprise_present()):
        try:
            finaliser_journal_restauration(_resultat_restauration)
        except DemarrageRefuse as _exc:
            import sys as _sys  # noqa: PLC0415
            logging.critical("Demarrage refuse : %s", _exc)
            print("\nDEMARRAGE REFUSE - " + str(_exc) + "\n", file=_sys.stderr)
            refus_demarrage.montrer(refus_demarrage.depuis_exception(_exc))
            raise SystemExit(1)
        except Exception as _exc:
            logging.warning("Finalisation journal restauration : %s", _exc)
    journal_externe.controler_au_demarrage()
    _demarrage_gemma_non_bloquant()

    _demarrage_bootstrap_ollama_non_bloquant()
    if os.environ.get('GESTION_LOCATIVE_OUVRIR_NAVIGATEUR') == '1':
        ouvrir_navigateur.ouvrir_quand_pret(_get_flask_run_port())
    app.run(debug=False, host=_get_flask_run_host(), port=_get_flask_run_port())
