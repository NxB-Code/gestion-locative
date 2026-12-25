"""Documentation retirée de la version publique."""
import hashlib
import json
import logging
import os
import re
import secrets
import sqlite3
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from db import core
from services.refus_metier import MessageUtilisateur, message_pour_utilisateur

TEXTE_PANNE_SAUVEGARDE = ("vérifiez l'espace libre et les droits du dossier de sauvegarde ; "
                          "le détail est dans le journal")
CAUSE_PANNE_COPIE = "panne technique pendant la copie ou sa vérification ; le détail est dans le journal"
CAUSE_PANNE_INIT = "panne technique pendant la mise à jour ; le détail est dans le journal"

def journaliser_panne(exc):
    """Documentation retirée de la version publique."""
    logging.getLogger(__name__).error("Panne technique non montrée au bailleur", exc_info=exc)

def cause_pour_bailleur(exc, texte_fixe):
    """Documentation retirée de la version publique."""
    if isinstance(exc, MessageUtilisateur):
        return message_pour_utilisateur(exc)
    journaliser_panne(exc)
    return texte_fixe

_BACKUP_AUTO_LOCK = threading.Lock()
_DERNIERE_DATE_BACKUP_AUTO_CACHE = None

def heure_sauvegarde():
    """Documentation retirée de la version publique."""
    return datetime.now()

PARAM_CLE_DESTINATION_BACKUP = 'backup_destination'

def destination_backup_defaut():
    """Documentation retirée de la version publique."""
    parent_projet = os.path.dirname(os.path.dirname(core.BASE_DIR))
    return os.path.join(parent_projet, 'Sauvegardes gestion locative')

def resoudre_destination_backup():
    """Documentation retirée de la version publique."""
    from db.operations import get_parametre
    valeur = (get_parametre(PARAM_CLE_DESTINATION_BACKUP, '') or '').strip()
    if valeur:
        return valeur
    if core._pytest_est_actif() or mode_preuve_actif():

        return core.BACKUP_DIR
    return destination_backup_defaut()

def _chemin_dans_dossier_app(chemin_abs: Path) -> bool:
    """Documentation retirée de la version publique."""
    try:
        base = Path(core.BASE_DIR).resolve(strict=False)
        chemin_abs.relative_to(base)
        return True
    except ValueError:
        return False

def _tester_ecriture_dossier(dossier: str) -> bool:
    """Documentation retirée de la version publique."""
    try:
        fd, chemin_tmp = tempfile.mkstemp(prefix='.test_ecriture_', dir=dossier)
        os.close(fd)
        os.remove(chemin_tmp)
        return True
    except OSError:
        return False

def valider_destination_backup(chemin):
    """Documentation retirée de la version publique."""
    brut = (chemin or '').strip()
    if not brut:
        return {'ok': False, 'erreur': "Veuillez indiquer un chemin de dossier."}
    try:
        p_abs = Path(brut).expanduser().resolve(strict=False)
    except (OSError, ValueError) as exc:
        journaliser_panne(exc)
        return {'ok': False,
                'erreur': "Chemin invalide : vérifiez les caractères du chemin saisi ; le détail est dans le journal."}

    avertissement_dans_app = _chemin_dans_dossier_app(p_abs)

    if p_abs.exists():
        if not p_abs.is_dir():
            return {'ok': False, 'erreur': "Ce chemin existe déjà mais n'est pas un dossier."}
        if not _tester_ecriture_dossier(str(p_abs)):
            return {'ok': False, 'erreur': "Ce dossier existe mais n'est pas inscriptible (vérifiez les droits d'accès)."}
        return {'ok': True, 'chemin': str(p_abs), 'avertissement_dans_app': avertissement_dans_app, 'existe_deja': True}

    parent = p_abs.parent
    if not parent.exists() or not parent.is_dir():
        return {'ok': False, 'erreur': "Le dossier parent n'existe pas : ce chemin ne peut pas être créé."}
    if not _tester_ecriture_dossier(str(parent)):
        return {'ok': False, 'erreur': "Le dossier parent n'est pas inscriptible : ce chemin ne peut pas être créé."}
    return {'ok': True, 'chemin': str(p_abs), 'avertissement_dans_app': avertissement_dans_app, 'existe_deja': False}

def definir_destination_backup(chemin):
    """Documentation retirée de la version publique."""
    resultat = valider_destination_backup(chemin)
    if resultat['ok']:
        from db.operations import set_parametre
        set_parametre(PARAM_CLE_DESTINATION_BACKUP, resultat['chemin'])
    return resultat

def backup_db(destination=None):
    """Documentation retirée de la version publique."""
    core._assert_db_path_non_prod_pendant_pytest("backup_db")
    if not os.path.exists(core.DB_PATH):
        return None
    if destination is None:
        destination = resoudre_destination_backup()
    os.makedirs(destination, exist_ok=True)
    ts   = heure_sauvegarde().strftime('%Y%m%d_%H%M%S')

    fd, dest = tempfile.mkstemp(prefix=f'gestion_backup_{ts}_', suffix='.db', dir=destination)
    os.close(fd)
    src_conn = dest_conn = None
    try:
        src_conn = sqlite3.connect(core.DB_PATH)
        dest_conn = sqlite3.connect(dest)
        src_conn.backup(dest_conn)
    except Exception:
        if dest_conn is not None:
            dest_conn.close()
            dest_conn = None
        os.remove(dest)
        raise
    finally:
        if dest_conn is not None:
            dest_conn.close()
        if src_conn is not None:
            src_conn.close()

    try:
        conn = core.get_db()
        conn.execute("INSERT OR REPLACE INTO parametres(cle, valeur) VALUES (?,?)",
                     ('derniere_sauvegarde_auto', heure_sauvegarde().isoformat()))
        conn.commit()
        conn.close()
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (db/backup.py:backup_db) — dette 12d", exc_info=True)
        pass
    return dest

def backup_db_auto(intervalle_secondes: int = 86400, force: bool = False):
    """Documentation retirée de la version publique."""
    global _DERNIERE_DATE_BACKUP_AUTO_CACHE

    if not os.path.exists(core.DB_PATH) or os.path.getsize(core.DB_PATH) == 0:
        return None

    with _BACKUP_AUTO_LOCK:
        aujourdhui = heure_sauvegarde().date()

        if (not force and _DERNIERE_DATE_BACKUP_AUTO_CACHE is not None
                and _DERNIERE_DATE_BACKUP_AUTO_CACHE.date() == aujourdhui):
            return None

        if not force:
            try:
                conn = core.get_db()
                row = conn.execute(
                    "SELECT valeur FROM parametres WHERE cle = ?",
                    ('derniere_sauvegarde_auto',),
                ).fetchone()
                conn.close()
                if row and row[0]:
                    try:
                        derniere_dt = datetime.fromisoformat(row[0])
                        if derniere_dt.date() == aujourdhui:

                            _DERNIERE_DATE_BACKUP_AUTO_CACHE = derniere_dt
                            return None
                    except (ValueError, TypeError):
                        pass
            except Exception:
                import logging as _log_12d  # noqa: PLC0415
                _log_12d.error("Exception avalee silencieusement (db/backup.py:backup_db_auto) — dette 12d", exc_info=True)
                pass

        chemin = backup_db()
        if chemin is not None:
            _DERNIERE_DATE_BACKUP_AUTO_CACHE = heure_sauvegarde()
        return chemin

def reset_backup_auto_garde_fou_pour_tests():
    """Documentation retirée de la version publique."""
    global _DERNIERE_DATE_BACKUP_AUTO_CACHE
    with _BACKUP_AUTO_LOCK:
        _DERNIERE_DATE_BACKUP_AUTO_CACHE = None

ENV_DESTINATION_SAUVEGARDE = 'GESTION_LOCATIVE_BACKUP_DIR'

_GESTE_BASE_VERROUILLEE = (
    "la base est ouverte par un autre programme (autre fenêtre du logiciel, "
    "éditeur SQLite) : fermez-le puis relancez."
)

def est_erreur_de_verrou(exc):
    """Documentation retirée de la version publique."""
    vus = set()
    while exc is not None and id(exc) not in vus:
        vus.add(id(exc))
        if isinstance(exc, sqlite3.OperationalError):
            texte = str(exc).lower()
            if 'locked' in texte or 'busy' in texte:
                return True
        exc = exc.__cause__ or exc.__context__
    return False

class DemarrageRefuse(MessageUtilisateur, RuntimeError):
    """Documentation retirée de la version publique."""

class SauvegardeAvantMigrationImpossible(DemarrageRefuse):
    """Documentation retirée de la version publique."""

    def __init__(self, cause, dossier, verrou=False, geste=None):
        self.cause = cause
        self.dossier = dossier
        self.verrou = bool(verrou)
        if geste is None:
            geste = (_GESTE_BASE_VERROUILLEE if self.verrou
                     else f"libérez de l'espace / vérifiez le dossier {dossier}, puis relancez.")
        super().__init__(f"Sauvegarde impossible avant mise à jour de la base : {cause} ; {geste}")

class RefusSauvegarde(MessageUtilisateur, RuntimeError):
    """Documentation retirée de la version publique."""

class MigrationEchoueeApresSauvegarde(DemarrageRefuse):
    """Documentation retirée de la version publique."""

    def __init__(self, cause, chemin_sauvegarde, verrou=False):
        self.cause = cause
        self.chemin_sauvegarde = chemin_sauvegarde
        self.verrou = bool(verrou)
        geste = (
            "La base est ouverte par un autre programme (autre fenêtre du logiciel, "
            "éditeur SQLite) : fermez-le puis relancez le logiciel."
            if self.verrou else
            "Corrigez la cause indiquée puis relancez le logiciel."
        )
        super().__init__(
            f"La mise à jour de la base a échoué : {cause}. "
            f"La sauvegarde faite juste avant, intacte, est : {chemin_sauvegarde}. "
            f"La base a pu être modifiée en partie : ne supprimez pas cette sauvegarde. "
            f"{geste} Si le logiciel ne redémarre toujours pas, restaurez cette "
            f"sauvegarde (Paramètres > Sauvegardes)."
        )

_FORCEES_VERROU = threading.RLock()
_FORCEES_PRISES = {}
_REFUS_APRES_FORCEE = {}

def _cle_base():
    return core._normaliser_db_path(core.DB_PATH)

def sauvegarde_forcee_deja_prise(signature):
    """Documentation retirée de la version publique."""
    with _FORCEES_VERROU:
        resultat = _FORCEES_PRISES.get((_cle_base(), signature))
    if resultat is not None and os.path.exists(resultat['chemin']):
        return resultat
    return None

def memoriser_sauvegarde_forcee(signature, resultat):
    with _FORCEES_VERROU:
        _FORCEES_PRISES[(_cle_base(), signature)] = resultat

def lever_refus_si_init_deja_echoue():
    """Documentation retirée de la version publique."""
    with _FORCEES_VERROU:
        refus = _REFUS_APRES_FORCEE.get(_cle_base())
    if refus is not None:
        raise MigrationEchoueeApresSauvegarde(refus.cause, refus.chemin_sauvegarde, refus.verrou)

def refuser_apres_echec_init(exc, sauvegarde):
    """Documentation retirée de la version publique."""
    refus = MigrationEchoueeApresSauvegarde(
        cause_pour_bailleur(exc, CAUSE_PANNE_INIT), sauvegarde['chemin'], est_erreur_de_verrou(exc)
    )
    with _FORCEES_VERROU:
        _REFUS_APRES_FORCEE[_cle_base()] = refus
    logging.getLogger(__name__).critical("Démarrage refusé : %s", refus)
    return refus

def reinitialiser_sauvegardes_forcees_pour_tests():
    """Documentation retirée de la version publique."""
    with _FORCEES_VERROU:
        _FORCEES_PRISES.clear()
        _REFUS_APRES_FORCEE.clear()

def _ids_courts_pour_nom(ids, schema_a_modifier=False, donnees_a_modifier=False):
    """Documentation retirée de la version publique."""
    if not ids:
        if schema_a_modifier:
            return 'schema'
        return 'donnees' if donnees_a_modifier else 'inconnue'
    morceaux = [re.sub(r'[^a-z0-9]+', '_', i.lower()).strip('_')[:14] for i in ids[:3]]
    fragment = '-'.join(morceaux)
    if len(ids) > 3:
        fragment += f'-et{len(ids) - 3}'
    return fragment

def _suffixe_unique():
    """Documentation retirée de la version publique."""
    return secrets.token_hex(3)

def _reserver_fichier_avant_migration(dossier, ids, schema_a_modifier, donnees_a_modifier=False):
    """Documentation retirée de la version publique."""
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    base = (f'gestion_backup_{ts}_avant_migration_'
            f'{_ids_courts_pour_nom(ids, schema_a_modifier, donnees_a_modifier)}')
    for _ in range(100):
        chemin = os.path.join(dossier, f'{base}_{_suffixe_unique()}.db')
        try:
            fd = os.open(chemin, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue
        os.close(fd)
        return chemin
    raise OSError(f"impossible de réserver un nom de fichier dans {dossier}")

def _copier_base_sqlite(source, destination):
    """Documentation retirée de la version publique."""
    src_conn = sqlite3.connect(source)
    dest_conn = sqlite3.connect(destination)
    try:
        src_conn.backup(dest_conn)
    finally:
        dest_conn.close()
        src_conn.close()

def _contenu_base(conn):
    """Documentation retirée de la version publique."""
    structure = conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall()
    tables = [n for t, n, _s in structure if t == 'table' and not n.startswith('sqlite_')]
    comptes = {}
    for table in tables:
        try:
            comptes[table] = conn.execute(
                'SELECT COUNT(*) FROM "' + table.replace('"', '""') + '"').fetchone()[0]
        except sqlite3.OperationalError as exc:
            if 'no such module' not in str(exc):
                raise
            comptes[table] = None
    if 'schema_migrations' in tables:
        migrations = frozenset(r[0] for r in conn.execute("SELECT id FROM schema_migrations").fetchall())
    else:
        migrations = frozenset()
    return {'tables': frozenset(tables), 'migrations': migrations,
            'structure': structure, 'comptes': comptes}

def _ouvrir_lecture_seule(chemin):
    uri = "file:" + quote(Path(chemin).resolve().as_posix(), safe="/:") + "?mode=ro"
    return sqlite3.connect(uri, uri=True)

def _verifier_sauvegarde_avant_migration(chemin_sauvegarde, chemin_source):
    """Documentation retirée de la version publique."""
    ok, motif = _verifier_integrite_sqlite(Path(chemin_sauvegarde))
    if not ok:
        return False, motif
    try:
        conn_copie = _ouvrir_lecture_seule(chemin_sauvegarde)
        try:
            copie = _contenu_base(conn_copie)
        finally:
            conn_copie.close()
        conn_source = _ouvrir_lecture_seule(chemin_source)
        try:
            source = _contenu_base(conn_source)
        finally:
            conn_source.close()
    except Exception as exc:  # noqa: BLE001 — toute lecture impossible = refus
        journaliser_panne(exc)
        return False, "relecture de la sauvegarde impossible ; le détail est dans le journal"
    if copie['tables'] != source['tables']:
        return False, "la sauvegarde ne contient pas les mêmes tables que la base"
    if copie['migrations'] != source['migrations']:
        return False, "la sauvegarde n'a pas la même liste de migrations tracées que la base"
    if copie['structure'] != source['structure']:
        differents = sorted({ligne[1] for ligne in set(copie['structure']) ^ set(source['structure'])})
        return False, ("la sauvegarde n'a pas la même structure que la base (index, triggers, vues "
                       "ou texte SQL) : " + ', '.join(differents[:5]) + (' …' if len(differents) > 5 else ''))
    ecarts = [t for t in sorted(source['comptes']) if copie['comptes'].get(t) != source['comptes'][t]]
    if ecarts:
        t = ecarts[0]
        return False, (f"la table {t} compte {copie['comptes'].get(t)} ligne(s) dans la sauvegarde "
                       f"contre {source['comptes'][t]} dans la base"
                       + (f" ({len(ecarts)} tables concernées)" if len(ecarts) > 1 else ''))
    return True, None

ENV_MODE_PREUVE = 'GESTION_LOCATIVE_PREUVE'
NATURE_BASE_PREUVE = 'preuve_2025'

def mode_preuve_actif():
    """Documentation retirée de la version publique."""
    if variable_preuve_posee():
        return True
    try:
        from db.operations import get_parametre
        return (get_parametre('nature_base', '') or '').strip() == NATURE_BASE_PREUVE
    except Exception:  # noqa: BLE001 — base ancienne ou illisible : pas de signal de preuve
        return False

def variable_preuve_posee():
    """Documentation retirée de la version publique."""
    return (os.environ.get(ENV_MODE_PREUVE) or '').strip() == '1'

def _repli_defaut_autorise():
    """Documentation retirée de la version publique."""
    return not core._pytest_est_actif() and not mode_preuve_actif()

def _dossier_utilisable(dossier):
    """Documentation retirée de la version publique."""
    try:
        os.makedirs(dossier, exist_ok=True)
    except (OSError, ValueError) as exc:
        journaliser_panne(exc)
        return False, "dossier inutilisable ; le détail est dans le journal"
    if not _tester_ecriture_dossier(dossier):
        return False, "dossier non inscriptible"
    return True, None

def _candidats_destination_forcee():
    """Documentation retirée de la version publique."""
    candidats = []
    env = (os.environ.get(ENV_DESTINATION_SAUVEGARDE) or '').strip()
    if env:
        candidats.append((f"variable d'environnement {ENV_DESTINATION_SAUVEGARDE}", env))
    try:
        from db.operations import get_parametre
        configuree = (get_parametre(PARAM_CLE_DESTINATION_BACKUP, '') or '').strip()
    except Exception:  # noqa: BLE001 — base ancienne sans table `parametres` : on retombe sur les défauts
        configuree = ''
    if configuree:
        candidats.append((f"paramètre « {PARAM_CLE_DESTINATION_BACKUP} »", configuree))
    if _repli_defaut_autorise():
        candidats.append(("destination par défaut", destination_backup_defaut()))
    if not mode_preuve_actif():

        candidats.append(("dossier « données/backups » de l'application", core.BACKUP_DIR))
    vus, uniques = set(), []
    for libelle, chemin in candidats:
        cle = core._normaliser_db_path(chemin)
        if cle not in vus:
            vus.add(cle)
            uniques.append((libelle, chemin))
    return uniques

def _choisir_destination_forcee():
    """Documentation retirée de la version publique."""
    echecs = []
    candidats = _candidats_destination_forcee()
    if not candidats:
        if variable_preuve_posee():
            raise SauvegardeAvantMigrationImpossible(
                "application de preuve : aucun dossier de sauvegardes de la preuve n'est défini", '',
                geste="relancez Preuve\\Lancer_Preuve_2025.bat, qui le définit à chaque lancement.")
        raise SauvegardeAvantMigrationImpossible(
            "cette base porte la marque « base de preuve » et aucun dossier de sauvegarde n'est défini pour elle "
            "(le logiciel réel ne sauvegarde pas une base de preuve dans le dossier par défaut)", '',
            geste=(f"restaurez votre vraie base (Paramètres > Sauvegardes) ou indiquez un dossier de sauvegarde "
                   f"(paramètre « {PARAM_CLE_DESTINATION_BACKUP} » dans Paramètres > Sauvegardes, ou variable "
                   f"d'environnement {ENV_DESTINATION_SAUVEGARDE}), puis relancez."))
    for libelle, chemin in candidats:
        ok, cause = _dossier_utilisable(chemin)
        if ok:
            if not echecs:
                return chemin, None
            precedent = echecs[0]
            avertissement = (
                f"La destination de sauvegarde ({precedent[0]} = « {precedent[1]} ») est inaccessible "
                f"({precedent[2]}) : sauvegarde faite à la place dans « {chemin} » ({libelle}). "
                f"Corrigez-la dans Paramètres > Sauvegardes (paramètre « {PARAM_CLE_DESTINATION_BACKUP} »)."
            )
            return chemin, avertissement
        echecs.append((libelle, chemin, cause))
    detail = ' ; '.join(f"{lib} = « {chem} » : {cause}" for lib, chem, cause in echecs)
    if variable_preuve_posee():

        dossier_preuve, cause = echecs[0][1], echecs[0][2]
        raise SauvegardeAvantMigrationImpossible(
            f"le dossier de sauvegardes de la preuve « {dossier_preuve} » est inutilisable ({cause})", dossier_preuve,
            geste=(f"libérez de l'espace ou réparez le dossier « {dossier_preuve} » (la preuve ne sauvegarde "
                   "jamais ailleurs), puis relancez Preuve\\Lancer_Preuve_2025.bat."))
    raise SauvegardeAvantMigrationImpossible(
        f"aucun dossier de sauvegarde accessible ({detail})", echecs[0][1],
        geste=(f"indiquez un dossier accessible dans le paramètre « {PARAM_CLE_DESTINATION_BACKUP} » "
               f"(Paramètres > Sauvegardes) ou, si cet écran est inaccessible, définissez la variable "
               f"d'environnement {ENV_DESTINATION_SAUVEGARDE} avec un dossier existant, puis relancez."),
    )

def sauvegarder_avant_migration(ids_en_attente, schema_a_modifier=False, destination=None,
                                donnees_a_modifier=False):
    """Documentation retirée de la version publique."""
    core._assert_db_path_non_prod_pendant_pytest("sauvegarder_avant_migration")
    ids = list(ids_en_attente or [])
    dossier = destination
    avertissement = None
    dest = None
    try:
        if dossier is None:
            dossier, avertissement = _choisir_destination_forcee()
        else:
            os.makedirs(dossier, exist_ok=True)
        dest = _reserver_fichier_avant_migration(dossier, ids, schema_a_modifier, donnees_a_modifier)
        _copier_base_sqlite(core.DB_PATH, dest)
        ok, motif = _verifier_sauvegarde_avant_migration(dest, core.DB_PATH)
        if not ok:
            raise RefusSauvegarde(motif)
    except SauvegardeAvantMigrationImpossible:
        raise
    except Exception as exc:  # noqa: BLE001 — tout échec = refus de migrer
        if dest is not None:
            try:
                os.remove(dest)
            except OSError:
                pass
        raise SauvegardeAvantMigrationImpossible(
            cause_pour_bailleur(exc, CAUSE_PANNE_COPIE), dossier, verrou=est_erreur_de_verrou(exc)
        ) from exc
    resultat = {
        'chemin': dest,
        'ids': ids,
        'schema_a_modifier': bool(schema_a_modifier),
        'donnees_a_modifier': bool(donnees_a_modifier),
        'horodatage': datetime.now().isoformat(),
        'avertissement': avertissement,
    }
    journal = logging.getLogger(__name__)
    journal.warning(
        "Sauvegarde vérifiée AVANT migration : %s (migrations en attente : %s%s%s)",
        dest, ', '.join(ids) or '-',
        ' ; schéma à modifier' if schema_a_modifier else '',
        ' ; données à modifier' if donnees_a_modifier else '',
    )
    if avertissement:
        journal.warning("%s", avertissement)
    return resultat

def cleanup_old_backups(nb_jours=30, minimum=3):
    """Documentation retirée de la version publique."""
    if not os.path.exists(core.BACKUP_DIR):
        return 0
    fichiers = sorted(
        [f for f in os.listdir(core.BACKUP_DIR) if f.startswith('gestion_backup_') and f.endswith('.db')],
        reverse=True
    )
    if len(fichiers) <= minimum:
        return 0
    seuil = (datetime.now().timestamp() - nb_jours * 86400)
    supprimes = 0
    for f in fichiers[minimum:]:
        chemin = os.path.join(core.BACKUP_DIR, f)
        if os.path.getmtime(chemin) < seuil:
            os.remove(chemin)
            supprimes += 1
    return supprimes

def list_backups():
    """Documentation retirée de la version publique."""
    if not os.path.exists(core.BACKUP_DIR):
        return []
    result = []
    for f in sorted(os.listdir(core.BACKUP_DIR), reverse=True):
        if f.startswith('gestion_backup_') and f.endswith('.db'):
            chemin = os.path.join(core.BACKUP_DIR, f)
            stat   = os.stat(chemin)
            result.append({
                'nom':       f,
                'chemin':    chemin,
                'taille_ko': round(stat.st_size / 1024, 1),
                'date_str':  datetime.fromtimestamp(stat.st_mtime).strftime('%d/%m/%Y %H:%M'),
                'timestamp': stat.st_mtime,
            })
    return result

_PREFIXES_FICHIERS_SAUVEGARDE = ('gestion_backup_', 'gestion_pre_restauration_')

def _est_fichier_sauvegarde(nom):
    return nom.endswith('.db') and nom.startswith(_PREFIXES_FICHIERS_SAUVEGARDE)

_RE_HORODATAGE_SAUVEGARDE = re.compile(r'gestion_(?:backup|backup_cloture|pre_restauration)_(\d{8}_\d{6})(?!\d)')

def saisie_depuis(nom, date_str=None):
    """Documentation retirée de la version publique."""
    trouve = _RE_HORODATAGE_SAUVEGARDE.match(str(nom or ''))
    for valeur, forme in ((trouve.group(1) if trouve else None, '%Y%m%d_%H%M%S'), (date_str, '%d/%m/%Y %H:%M')):
        try:
            instant = datetime.strptime(valeur, forme)
        except (TypeError, ValueError):
            continue
        return _instant_en_clair(instant)
    return None

def date_de_sauvegarde(nom):
    """Documentation retirée de la version publique."""
    trouve = _RE_HORODATAGE_SAUVEGARDE.match(str(nom or ''))
    try:
        return datetime.strptime(trouve.group(1), '%Y%m%d_%H%M%S').date().isoformat() if trouve else ''
    except ValueError:
        return ''

def _instant_en_clair(instant):
    return f'{instant:%d/%m/%Y} à {instant:%H} h {instant:%M}'

def instant_en_clair(horodatage_iso):
    """Documentation retirée de la version publique."""
    try:
        return _instant_en_clair(datetime.fromisoformat(horodatage_iso))
    except (TypeError, ValueError):
        return 'date inconnue'

def _lister_dossier_sauvegardes(dossier, emplacement, emplacement_label):
    if not dossier or not os.path.isdir(dossier):
        return []
    result = []
    for f in os.listdir(dossier):
        if not _est_fichier_sauvegarde(f):
            continue
        chemin = os.path.join(dossier, f)
        try:
            stat = os.stat(chemin)
        except OSError:
            continue
        date_str = datetime.fromtimestamp(stat.st_mtime).strftime('%d/%m/%Y %H:%M')
        result.append({
            'nom':               f,
            'chemin':            chemin,
            'taille_ko':         round(stat.st_size / 1024, 1),
            'date_str':          date_str,
            'date_saisie':       saisie_depuis(f, date_str),
            'timestamp':         stat.st_mtime,
            'emplacement':       emplacement,
            'emplacement_label': emplacement_label,
            'type':              'copie_securite' if f.startswith('gestion_pre_restauration_') else 'sauvegarde',
        })
    return result

def list_backups_consolides():
    """Documentation retirée de la version publique."""
    destination = resoudre_destination_backup()
    legacy = core.BACKUP_DIR
    dest_norm   = os.path.normcase(os.path.abspath(destination)) if destination else None
    legacy_norm = os.path.normcase(os.path.abspath(legacy)) if legacy else None

    if dest_norm == legacy_norm:
        resultat = _lister_dossier_sauvegardes(
            legacy, 'legacy', "Emplacement historique (dossier applicatif)"
        )
    else:
        resultat  = _lister_dossier_sauvegardes(destination, 'configure', destination)
        resultat += _lister_dossier_sauvegardes(
            legacy, 'legacy', "Emplacement historique (dossier applicatif)"
        )
    resultat.sort(key=lambda e: e['timestamp'], reverse=True)
    return resultat

def supprimer_backup(nom_fichier, emplacement=None):
    """Documentation retirée de la version publique."""
    for entree in list_backups_consolides():
        if entree['nom'] == nom_fichier and (
            emplacement is None or entree['emplacement'] == emplacement
        ):
            os.remove(entree['chemin'])
            return True
    return False

_NOM_MARQUEUR_EN_ATTENTE = 'restauration_en_attente.json'
_NOM_MARQUEUR_ECHEC      = 'restauration_en_attente.echec.json'

def _dossier_donnees():
    return os.path.dirname(core.DB_PATH)

def _chemin_marqueur_en_attente():
    return os.path.join(_dossier_donnees(), _NOM_MARQUEUR_EN_ATTENTE)

def _chemin_marqueur_echec():
    return os.path.join(_dossier_donnees(), _NOM_MARQUEUR_ECHEC)

_NOM_MARQUEUR_REPRISE = 'restauration_a_finaliser.json'
_CLES_INTERNES_REPRISE = ('copie_securite_chemin', 'horodatage_reprise')

TEXTE_T10 = ("La restauration depuis « {fichier} » est faite, mais le logiciel n'a pas pu en écrire la trace ({raison}). "
             "Il ne démarre pas, pour ne rien laisser sans trace. Relancez-le : il essaiera de nouveau.\n"
             "Si ce message revient : vos données d'avant la restauration sont dans « {copie} ». Ne supprimez ni ce "
             "fichier ni le dossier des données, et demandez de l'aide en montrant ce message.")

TEXTE_T11 = ("La reprise d'une restauration interrompue a été refusée ({motif}). Le logiciel ne sait pas si vos données "
             "avaient déjà été remplacées : lisez « Restauration interrompue » ci-dessous.")

TEXTE_T12 = ("Une restauration précédente n'était pas terminée : la nouvelle restauration a été annulée, vos données "
             "n'ont pas été modifiées. Préparez-la de nouveau depuis la page Sauvegardes.")

class RestaurationNonTracee(DemarrageRefuse):
    """Documentation retirée de la version publique."""

def _chemin_marqueur_reprise():
    return os.path.join(_dossier_donnees(), _NOM_MARQUEUR_REPRISE)

def marqueur_reprise_present():
    """Documentation retirée de la version publique."""
    return os.path.exists(_chemin_marqueur_reprise())

def lire_marqueur_reprise():
    """Documentation retirée de la version publique."""
    return _lire_json_marqueur(_chemin_marqueur_reprise())

def _supprimer_marqueur_reprise():
    """Documentation retirée de la version publique."""
    chemin = _chemin_marqueur_reprise()
    if os.path.exists(chemin):
        os.remove(chemin)

def _sha256_fichier(chemin, taille_bloc=1024 * 1024):
    h = hashlib.sha256()
    with open(chemin, 'rb') as f:
        for bloc in iter(lambda: f.read(taille_bloc), b''):
            h.update(bloc)
    return h.hexdigest()

def _verifier_integrite_sqlite(chemin: Path):
    """Documentation retirée de la version publique."""
    try:
        uri = "file:" + quote(chemin.resolve().as_posix(), safe="/:") + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
    except Exception as exc:  # noqa: BLE001
        journaliser_panne(exc)
        return False, "Impossible d'ouvrir le fichier candidat ; le détail est dans le journal."
    try:
        integ = conn.execute("PRAGMA integrity_check").fetchall()
        if not (len(integ) == 1 and integ[0][0] == 'ok'):
            return False, "Le fichier candidat est corrompu (échec de integrity_check)."
        quick = conn.execute("PRAGMA quick_check").fetchall()
        if not (len(quick) == 1 and quick[0][0] == 'ok'):
            return False, "Le fichier candidat est corrompu (échec de quick_check)."
    except sqlite3.DatabaseError as exc:
        journaliser_panne(exc)
        return False, "Le fichier candidat n'est pas une base de données valide ; le détail est dans le journal."
    finally:
        conn.close()
    return True, None

def _fichier_est_une_base_de_preuve(chemin):
    """Documentation retirée de la version publique."""
    try:
        conn = sqlite3.connect(Path(chemin).resolve().as_uri() + '?mode=ro', uri=True)
        try:
            ligne = conn.execute(
                "SELECT valeur FROM parametres WHERE cle = 'nature_base' AND (id_societe IS NULL OR id_societe = '')"
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return False
    return ligne is not None and (ligne[0] or '').strip() == NATURE_BASE_PREUVE

TEXTE_L6 = ("Cette sauvegarde a été faite par une version plus récente du logiciel. Cette version-ci ne sait pas "
            "l'utiliser sans risque : elle n'est pas restaurée. Rien n'est modifié.")

TEXTE_L6_BIS = ("Le logiciel n'a pas pu vérifier par quelle version cette sauvegarde a été faite : elle n'est pas "
                "restaurée. Rien n'est modifié.")

def refus_version_du_candidat(chemin):
    """Documentation retirée de la version publique."""
    from db import garde_version
    lecture = garde_version.lire_ids_d_une_base(chemin)
    if lecture.etat == garde_version.ETAT_LUE and lecture.absents_du_registre:
        return TEXTE_L6
    if lecture.etat == garde_version.ETAT_ILLISIBLE and _table_des_migrations_presente(chemin):
        return TEXTE_L6_BIS
    return None

def _table_des_migrations_presente(chemin):
    """Documentation retirée de la version publique."""
    try:
        conn = sqlite3.connect(Path(chemin).resolve().as_uri() + '?mode=ro', uri=True)
        try:
            return conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'").fetchone() is not None
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return False

def preparer_restauration(chemin_candidat, complement=None):
    """Documentation retirée de la version publique."""
    chemin = Path(chemin_candidat)
    if not chemin.is_file():
        return {'ok': False, 'motif': "Le fichier candidat est introuvable.", 'marqueur': None}

    ok, motif = _verifier_integrite_sqlite(chemin)
    if not ok:
        return {'ok': False, 'motif': motif, 'marqueur': None}

    if chemin.stat().st_size == 0:
        return {'ok': False, 'marqueur': None,
                'motif': "Le fichier choisi est vide : ce n'est pas une sauvegarde du logiciel."}
    try:
        conn_ro = sqlite3.connect(chemin.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            presentes = {r[0] for r in conn_ro.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        finally:
            conn_ro.close()
    except sqlite3.Error as exc:
        journaliser_panne(exc)
        return {'ok': False, 'marqueur': None,
                'motif': "Le fichier candidat n'est pas une base de données valide ; le détail est dans le journal."}
    manquantes = [t for t in ('locataires', 'biens', 'societes', 'schema_migrations') if t not in presentes]
    if manquantes:
        return {'ok': False, 'marqueur': None, 'motif': (
            "Ce fichier n'est pas une sauvegarde du logiciel (tables manquantes : "
            + ', '.join(manquantes) + ").")}

    refus_version = refus_version_du_candidat(chemin)
    if refus_version is not None:
        return {'ok': False, 'marqueur': None, 'motif': refus_version}

    if variable_preuve_posee() and not _fichier_est_une_base_de_preuve(chemin):

        return {'ok': False, 'marqueur': None, 'motif': (
            "Restauration refusée en mode preuve : ce fichier n'est pas une base de preuve "
            f"(« nature_base » absent ou différent de « {NATURE_BASE_PREUVE} »). "
            "Choisissez une sauvegarde faite par l'application de preuve (dossier Sauvegardes_preuve).")}

    marqueur = {
        'chemin_candidat': str(chemin.resolve()),
        'nom_origine':     chemin.name,
        'sha256':          _sha256_fichier(chemin),
        'taille_octets':   chemin.stat().st_size,
        'horodatage':      datetime.now().isoformat(),
    }

    for cle, valeur in (complement or {}).items():
        if cle in marqueur or not valeur:
            continue
        if cle == 'comparaison' and valeur == 'complete' and not (complement or {}).get('retours'):
            continue
        marqueur[cle] = valeur
    os.makedirs(_dossier_donnees(), exist_ok=True)
    _ecrire_json_atomique(_chemin_marqueur_en_attente(), marqueur)
    effacer_marqueur_echec_restauration()
    return {'ok': True, 'motif': None, 'marqueur': marqueur}

def annuler_restauration_en_attente():
    """Documentation retirée de la version publique."""
    chemin = _chemin_marqueur_en_attente()
    if os.path.exists(chemin):
        os.remove(chemin)
        return True
    return False

def effacer_marqueur_echec_restauration():
    """Documentation retirée de la version publique."""
    chemin = _chemin_marqueur_echec()
    if os.path.exists(chemin):
        os.remove(chemin)
        return True
    return False

def _ecrire_json_atomique(chemin, contenu):
    """Documentation retirée de la version publique."""
    tmp = str(chemin) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(contenu, f, ensure_ascii=False, indent=2)
    os.replace(tmp, chemin)

def _lire_json_marqueur(chemin):
    if not os.path.exists(chemin):
        return None
    try:
        with open(chemin, 'r', encoding='utf-8') as f:
            contenu = json.load(f)
    except (OSError, ValueError):
        return None

    return contenu if isinstance(contenu, dict) else None

def lire_marqueur_restauration():
    """Documentation retirée de la version publique."""
    return _lire_json_marqueur(_chemin_marqueur_en_attente())

def lire_marqueur_echec_restauration():
    """Documentation retirée de la version publique."""
    return _lire_json_marqueur(_chemin_marqueur_echec())

def _ecrire_marqueur_echec(marqueur, motif):
    contenu = dict(marqueur or {})
    contenu['motif'] = motif
    contenu['horodatage_echec'] = datetime.now().isoformat()
    os.makedirs(_dossier_donnees(), exist_ok=True)
    _ecrire_json_atomique(_chemin_marqueur_echec(), contenu)

def _copie_securite_base_courante():
    """Documentation retirée de la version publique."""
    if not os.path.exists(core.DB_PATH):
        return None
    ts  = datetime.now().strftime('%Y%m%d_%H%M%S')
    nom = f'gestion_pre_restauration_{ts}.db'
    dossiers_tentes = []
    for dossier in (resoudre_destination_backup(), core.BACKUP_DIR):
        if dossier in dossiers_tentes:
            continue
        dossiers_tentes.append(dossier)
        dest = os.path.join(dossier, nom)

        base_nom, extension = os.path.splitext(nom)
        n = 1
        while os.path.exists(dest):
            n += 1
            dest = os.path.join(dossier, f'{base_nom}_{n}{extension}')
        try:
            os.makedirs(dossier, exist_ok=True)
            src_conn  = sqlite3.connect(core.DB_PATH)
            dest_conn = sqlite3.connect(dest)
            try:
                src_conn.backup(dest_conn)
            finally:
                dest_conn.close()
                src_conn.close()
            return dest
        except Exception:  # noqa: BLE001 — on tente le repli avant d'abandonner

            try:
                if os.path.exists(dest):
                    os.remove(dest)
            except OSError:
                pass
            continue
    raise RefusSauvegarde(
        "Impossible de créer une copie de sécurité de la base actuelle "
        f"(emplacements tentés : {dossiers_tentes}). Restauration annulée, "
        "la base actuelle n'a pas été modifiée."
    )

def _bascule_atomique(chemin_candidat: Path):
    """Documentation retirée de la version publique."""
    dossier = _dossier_donnees()
    os.makedirs(dossier, exist_ok=True)
    tmp = os.path.join(dossier, '.gestion_restauration_tmp.db')
    if os.path.exists(tmp):
        os.remove(tmp)
    try:
        src_uri = "file:" + quote(chemin_candidat.resolve().as_posix(), safe="/:") + "?mode=ro"
        src_conn  = sqlite3.connect(src_uri, uri=True)
        dest_conn = sqlite3.connect(tmp)
        try:
            src_conn.backup(dest_conn)
        finally:
            dest_conn.close()
            src_conn.close()

        fd = os.open(tmp, os.O_RDWR)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, core.DB_PATH)
    except Exception:

        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        raise

def _resultat_de_reprise(reprise):
    """Documentation retirée de la version publique."""
    return {'effectuee': True, 'ok': True, 'reprise': True,
            'marqueur': {k: v for k, v in reprise.items() if k not in _CLES_INTERNES_REPRISE},
            'copie_securite': reprise.get('copie_securite_chemin') or None}

def executer_bascule_restauration_si_necessaire():
    """Documentation retirée de la version publique."""
    marqueur = lire_marqueur_restauration()
    reprise = lire_marqueur_reprise()
    if marqueur is None:

        chemin_attente = _chemin_marqueur_en_attente()
        if os.path.exists(chemin_attente):
            motif = (
                "Le fichier de restauration en attente était illisible "
                "(corrompu) : restauration annulée par sécurité, la base "
                "actuelle n'a pas été modifiée. Préparez à nouveau la "
                "restauration depuis la page Sauvegardes."
            )
            _ecrire_marqueur_echec({}, motif)
            try:
                os.remove(chemin_attente)
            except OSError:
                pass
            return {'effectuee': True, 'ok': False, 'motif': motif, 'marqueur': None}
        if reprise is not None:
            return _resultat_de_reprise(reprise)
        return {'effectuee': False}

    rejeu = reprise is not None and reprise.get('sha256') == marqueur.get('sha256')

    def _echec(motif, supprimer_reprise=False):
        signal = {}
        if supprimer_reprise:

            try:
                _supprimer_marqueur_reprise()
            except OSError:
                signal['reprise_non_supprimee'] = True
        if rejeu:
            motif = TEXTE_T11.format(motif=str(motif).rstrip(' .'))
            signal['rejeu_refuse'] = True
        _ecrire_marqueur_echec(marqueur, motif)
        annuler_restauration_en_attente()
        return {'effectuee': True, 'ok': False, 'motif': motif, 'marqueur': marqueur, **signal}

    if reprise is not None and not rejeu:

        return _echec(TEXTE_T12)

    chemin = Path(marqueur.get('chemin_candidat', ''))
    if not chemin.is_file():
        return _echec("Le fichier candidat a disparu depuis la préparation.")

    ok, motif = _verifier_integrite_sqlite(chemin)
    if not ok:
        return _echec(motif)

    try:
        empreinte = _sha256_fichier(chemin)
    except OSError as exc:
        journaliser_panne(exc)
        return _echec(
            "Le fichier candidat n'a pas pu être lu ; le détail est dans le journal : restauration "
            "annulée, la base actuelle n'a pas été modifiée."
        )
    if empreinte != marqueur.get('sha256'):
        return _echec(
            "L'empreinte (SHA-256) du fichier candidat a changé depuis la "
            "préparation (fichier modifié ou remplacé) : restauration "
            "annulée par sécurité."
        )

    try:
        copie_securite = _copie_securite_base_courante()
    except RuntimeError as exc:
        return _echec(message_pour_utilisateur(exc))
    except Exception as exc:  # noqa: BLE001 — R-MA-02 : jamais d'exception

        journaliser_panne(exc)
        return _echec(f"Échec technique avant la bascule : {TEXTE_PANNE_SAUVEGARDE}.")

    if not rejeu:

        contenu = dict(marqueur)
        contenu['copie_securite_chemin'] = copie_securite or ''
        contenu['horodatage_reprise'] = datetime.now().isoformat()
        try:
            _ecrire_json_atomique(_chemin_marqueur_reprise(), contenu)
        except OSError as exc:
            journaliser_panne(exc)
            return _echec("Échec technique avant la bascule ; le détail est dans le journal.")

    try:
        _bascule_atomique(chemin)
    except Exception as exc:  # noqa: BLE001
        journaliser_panne(exc)
        return _echec("Échec technique de la bascule ; le détail est dans le journal.", supprimer_reprise=not rejeu)

    annuler_restauration_en_attente()
    resultat = {'effectuee': True, 'ok': True, 'marqueur': marqueur, 'copie_securite': copie_securite}
    if rejeu:

        resultat['copie_securite'] = reprise.get('copie_securite_chemin') or None
        resultat['copie_protection_rejeu'] = copie_securite
        resultat['reprise'] = True
    return resultat

def _bascule_incertaine(reprise):
    """Documentation retirée de la version publique."""
    if reprise is None:
        return False
    attente = lire_marqueur_restauration()
    if attente and attente.get('sha256') and attente.get('sha256') == reprise.get('sha256'):
        return True
    echec = lire_marqueur_echec_restauration()
    if not echec:
        return False
    if echec.get('sha256'):
        return echec.get('sha256') == reprise.get('sha256')
    return str(echec.get('horodatage_echec', '')) > str(reprise.get('horodatage_reprise', ''))

def _trace_deja_ecrite(marqueur, copie):
    """Documentation retirée de la version publique."""
    if not marqueur.get('sha256'):
        return False
    conn = core.get_db()
    try:
        ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = 'derniere_restauration' AND id_societe = ''").fetchone()
    finally:
        conn.close()
    if not ligne or not ligne[0]:
        return False
    try:
        deja = json.loads(ligne[0])
    except ValueError:
        return False
    return (isinstance(deja, dict) and deja.get('sha256') == marqueur.get('sha256')
            and deja.get('copie_securite') == os.path.basename(copie or ''))

def _supprimer_reprise_apres_commit():
    """Documentation retirée de la version publique."""
    for _tentative in range(2):
        try:
            _supprimer_marqueur_reprise()
            return True
        except OSError:
            continue
    logging.getLogger(__name__).error("Marqueur de reprise de la restauration non supprimé : %s", _chemin_marqueur_reprise())
    return False

def finaliser_journal_restauration(resultat):
    """Documentation retirée de la version publique."""
    from db import retours_restauration as rr
    from db import journal_externe
    existe = marqueur_reprise_present()
    reprise = lire_marqueur_reprise() if existe else None
    if resultat and resultat.get('effectuee') and resultat.get('ok'):
        marqueur = dict(resultat.get('marqueur') or {})
        copie = resultat.get('copie_securite') or ''
        protection = resultat.get('copie_protection_rejeu') or ''
    elif existe:
        marqueur = {k: v for k, v in (reprise or {}).items() if k not in _CLES_INTERNES_REPRISE}
        copie = (reprise or {}).get('copie_securite_chemin') or ''
        protection = ''
    else:
        return
    illisible = existe and reprise is None

    conn = None
    nom_origine = marqueur.get('nom_origine', '')
    try:
        if _trace_deja_ecrite(marqueur, copie):
            journal_externe.consigner_restauration()
            _supprimer_reprise_apres_commit()
            return

        date_restauration = datetime.now().isoformat()
        nom_copie = os.path.basename(copie)
        comparaison_marqueur = marqueur.get('comparaison') or 'complete'
        retours, etat_avant = {}, list(marqueur.get('etat_avant') or [])
        comparaison, copie_illisible, sans_comparaison = comparaison_marqueur, False, False
        if illisible:
            comparaison, copie_illisible = 'impossible', True
        elif copie:
            trouve = rr.comparer(copie, core.DB_PATH)
            if trouve['comparaison'] == 'complete':
                comparaison, retours, etat_avant = 'complete', rr.retours_de(trouve), trouve['etat_reference']
                sans_comparaison = comparaison_marqueur == 'impossible'
            elif trouve['cote'] == 'reference':
                copie_illisible = True
                if comparaison_marqueur == 'impossible':
                    comparaison = 'impossible'
                else:
                    comparaison, retours = 'avant_restauration', dict(marqueur.get('retours') or {})
            else:
                comparaison, etat_avant = 'impossible', trouve['etat_reference']
        else:
            retours = dict(marqueur.get('retours') or {})

        info = {
            'nom_origine':    nom_origine,
            'sha256':         marqueur.get('sha256', ''),
            'horodatage':     date_restauration,
            'copie_securite': nom_copie,
        }
        for cle in ('motif', 'initiales'):
            if marqueur.get(cle):
                info[cle] = marqueur[cle]
        if retours:
            info['retours'] = retours
        if retours or comparaison != 'complete':
            info['comparaison'] = comparaison

        incertaine = illisible or _bascule_incertaine(reprise)
        if incertaine and reprise and reprise.get('horodatage_reprise'):
            info['horodatage_debut'] = reprise['horodatage_reprise']
        for cle, valeur in (('preparation_sans_comparaison', sans_comparaison), ('copie_illisible', copie_illisible),
                            ('bascule', 'incertaine' if incertaine else ''),
                            ('copie_protection_rejeu', os.path.basename(protection))):
            if valeur:
                info[cle] = valeur
        try:
            repere = journal_externe.valeur_repere_de_la_fin()
        except Exception:  # noqa: BLE001
            repere = None

        try:
            from db import factures_reprise
            factures_lues = factures_reprise.lire_copie(copie, illisible=illisible)
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).error("Factures de la copie non lues", exc_info=True)
            factures_reprise, factures_lues = None, None
        conn = core.get_db()
        conn.execute("BEGIN IMMEDIATE")
        if factures_reprise is not None:
            bilan = factures_reprise.reprendre_sans_bloquer(conn, factures_lues, date_de_sauvegarde(nom_origine))
            if bilan:
                info['factures'] = bilan
        nouvelles = rr.entrees_de_la_comparaison(retours, date_restauration, nom_copie)
        etat = rr.fusionner_etat(conn, nouvelles, etat_avant, date_restauration, nom_copie)
        conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('derniere_restauration', ?, '')",
                     (json.dumps(info, ensure_ascii=False),))
        if etat or conn.execute("SELECT 1 FROM parametres WHERE cle = ? AND id_societe = ''", (rr.CLE_ETAT,)).fetchone():
            rr.ecrire_etat(conn, etat)
        conn.execute(
            "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_apres, est_automatique, "
            "id_societe) VALUES ('restauration', 'systeme', '', ?, ?, 0, NULL)",
            (f"Restauration appliquée depuis « {info['nom_origine']} » "
             f"(copie de sécurité de l'ancienne base : {info['copie_securite']}).",
             rr._tronquer(json.dumps(retours, ensure_ascii=False)) if retours else ''))
        identites = {rr._identite(e) for e in nouvelles}
        for entree in etat:
            if rr._identite(entree) in identites:
                rr._inserer_audit(conn, rr.TYPE_AUDIT_RETOUR, entree.get('id_exercice'),
                                  f"Exercice du {entree['date_debut']} au {entree['date_fin']} : à vérifier — restauration.",
                                  json.dumps(entree, ensure_ascii=False), entree.get('id_societe'), False)
        if repere:
            conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, '')",
                         (journal_externe.CLE_REPERE, repere))
        conn.commit()
    except Exception as exc:  # noqa: BLE001 — P-8 : jamais une restauration sans trace, le démarrage est refusé
        if conn is not None:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
        logging.getLogger(__name__).error("Finalisation de la restauration : trace non écrite (%s)", exc, exc_info=True)
        raise RestaurationNonTracee(TEXTE_T10.format(
            fichier=nom_origine, raison="incident technique, le détail est dans le journal",
            copie=copie or "aucune : il n'y avait pas de données avant la restauration")) from exc
    finally:
        if conn is not None:
            conn.close()
    journal_externe.consigner_restauration()
    _supprimer_reprise_apres_commit()
