"""Documentation retirée de la version publique."""
from __future__ import annotations

import dataclasses
import os
import sqlite3
import stat
from pathlib import Path

from db import backup
from db import core
from db.backup import DemarrageRefuse

REF_MASTER = 'ref: refs/heads/master'
OPERATIONS_EN_COURS = ('MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'rebase-merge', 'rebase-apply')
_NOM_APPLICATION = 'Application_Gestion_Locative'
_NOMS_DONNEES = ('données', 'donnees')
_TAILLE_LECTURE = 4096



TEXTE_CODE_NON_VALIDE = (
    "Le logiciel ne démarre pas, pour protéger vos données.\n"
    "{raison}\n"
    "{restauration}\n"
    "Ce qu'il faut faire : ne relancez pas le logiciel. Prévenez la personne qui a installé le logiciel, "
    "en lui montrant ce message.\n"
    "Repère : {repere}"
)

RAISONS_CODE = {
    'branche': "Le dossier du logiciel contient une version en cours de travail, pas la version validée.",
    'operation': "Une mise à jour du logiciel est en cours dans son dossier et n'est pas terminée.",
    'autre_dossier': "Un logiciel lancé depuis un autre dossier a voulu ouvrir vos données.",
    'illisible': "Le logiciel n'a pas pu vérifier quelle version se trouve dans son dossier.",
}

TEXTE_BASE_PLUS_RECENTE = (
    "Le logiciel ne démarre pas, pour protéger vos données.\n"
    "Vos données ont été mises à jour par une version plus récente du logiciel. "
    "Cette version-ci ne sait pas les utiliser sans risque.\n"
    "{restauration}\n"
    "Ce qu'il faut faire : ne relancez pas le logiciel et ne restaurez aucune sauvegarde vous-même. "
    "Prévenez la personne qui a installé le logiciel, en lui montrant ce message : elle remettra la bonne "
    "version du logiciel ou la bonne sauvegarde.\n"
    "Repère : mises à jour de structure inconnues de ce code : {ids} (base : {chemin})."
)

PHRASE_APPLIQUEE = ("Une restauration que vous aviez demandée a déjà remplacé vos données ; vos données d'avant sont "
                    "gardées dans « {copie} ». Rien d'autre n'a été modifié.")
PHRASE_APPLIQUEE_SANS_COPIE = ("Une restauration que vous aviez demandée a déjà remplacé vos données. "
                               "Rien d'autre n'a été modifié.")
PHRASE_EN_ATTENTE = ("Rien n'a été modifié : ni vos données, ni vos sauvegardes. La restauration que vous aviez "
                     "demandée n'a pas été faite : elle attend toujours.")
PHRASE_RIEN = "Rien n'a été modifié : ni vos données, ni vos sauvegardes."




class CodeNonValide(DemarrageRefuse):
    """Documentation retirée de la version publique."""

    def __init__(self, raison, repere, restauration=PHRASE_RIEN):
        self.raison = raison
        self.repere = repere
        super().__init__(TEXTE_CODE_NON_VALIDE.format(
            raison=RAISONS_CODE[raison], restauration=restauration, repere=repere))


class BasePlusRecenteQueLeCode(DemarrageRefuse):
    """Documentation retirée de la version publique."""

    def __init__(self, ids, chemin, restauration=PHRASE_RIEN):
        self.ids = tuple(ids)
        self.chemin = chemin
        super().__init__(TEXTE_BASE_PLUS_RECENTE.format(
            restauration=restauration, ids=', '.join(self.ids), chemin=chemin))


class ControleALaForcee:
    """Documentation retirée de la version publique."""

    def __init__(self, cause):
        self.cause = cause




def _racine_du_code():
    return os.path.dirname(core.BASE_DIR)


def _chemin_est_vraie_base(chemin):
    return core._db_path_est_prod(chemin)


def _meme_fichier(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def _racine_de_la_base(chemin):
    """Documentation retirée de la version publique."""
    try:
        p = os.path.realpath(chemin)
        if os.path.normcase(os.path.basename(p)) != 'gestion.db':
            return None
        dossier = os.path.dirname(p)
        if os.path.normcase(os.path.basename(dossier)) not in [os.path.normcase(n) for n in _NOMS_DONNEES]:
            return None
        application = os.path.dirname(dossier)
        if os.path.normcase(os.path.basename(application)) != os.path.normcase(_NOM_APPLICATION):
            return None
        return os.path.dirname(application)
    except Exception:  # noqa: BLE001 — jamais d'exception (comme core._normaliser_db_path)
        return None


def _ouvrir_en_lecture_seule(chemin):
    return sqlite3.connect(Path(chemin).resolve().as_uri() + '?mode=ro', uri=True)


def _ouvrir_comme_la_forcee(chemin):
    conn = sqlite3.connect(chemin)
    conn.execute("PRAGMA query_only = ON")
    return conn




def _lire_texte_court(chemin):
    """Documentation retirée de la version publique."""
    with open(chemin, 'rb') as f:
        brut = f.read(_TAILLE_LECTURE)
    texte = brut.decode('utf-8')
    if texte.endswith('\r\n'):
        return texte[:-2]
    if texte.endswith('\n'):
        return texte[:-1]
    return texte


def lire_etat_depot(racine):
    """Documentation retirée de la version publique."""
    git = os.path.join(racine, '.git')
    try:
        if os.path.isdir(git):
            return ('principal', _lire_texte_court(os.path.join(git, 'HEAD')))
        if os.path.isfile(git):
            return ('worktree', '')
        if not os.path.lexists(git):
            return ('hors_depot', '')
        return ('illisible', f"{git} n'est ni un dossier ni un fichier")
    except Exception as exc:  # noqa: BLE001
        backup.journaliser_panne(exc)
        return ('illisible', "lecture impossible ; le détail est dans le journal")


def operation_en_cours(racine):
    """Documentation retirée de la version publique."""
    for nom in OPERATIONS_EN_COURS:
        if os.path.lexists(os.path.join(racine, '.git', nom)):
            return nom
    return None


def _racine_du_principal_depuis_pointeur(racine_code):
    """Documentation retirée de la version publique."""
    try:
        git = os.path.join(racine_code, '.git')
        if not os.path.isfile(git):
            return None
        texte = _lire_texte_court(git)
        if not texte.startswith('gitdir: '):
            return None
        g = texte[len('gitdir: '):]
        if not os.path.isabs(g):
            g = os.path.join(racine_code, g)
        g = os.path.normpath(g)
        if os.path.normcase(os.path.basename(os.path.dirname(g))) != 'worktrees':
            return None
        if os.path.normcase(os.path.basename(os.path.dirname(os.path.dirname(g)))) != '.git':
            return None
        return os.path.dirname(os.path.dirname(os.path.dirname(g)))
    except Exception:  # noqa: BLE001
        return None


def racine_du_principal(racine_code, racine_base, chemin_base):
    """Documentation retirée de la version publique."""
    try:
        if racine_base is not None and lire_etat_depot(racine_base)[0] in ('principal', 'illisible'):
            return racine_base
        x = _racine_du_principal_depuis_pointeur(racine_code)
        if x is not None:
            for nom in _NOMS_DONNEES:
                candidat = os.path.join(x, _NOM_APPLICATION, nom, 'gestion.db')
                if _meme_fichier(chemin_base, candidat):
                    return x
    except Exception:  # noqa: BLE001
        return None
    return None


def garde_active(racine_principal, base_reelle, mode_preuve):
    return racine_principal is not None or (bool(base_reelle) and not mode_preuve)




ETAT_ABSENTE, ETAT_VIDE, ETAT_PAS_UNE_BASE = 'absente', 'vide', 'pas_une_base'
ETAT_ILLISIBLE, ETAT_SANS_TABLE, ETAT_LUE = 'illisible', 'sans_table_de_migrations', 'lue'


@dataclasses.dataclass(frozen=True)
class LectureIds:
    etat: str
    presents: frozenset | None = None
    absents_du_registre: tuple | None = None
    cause: str = ''


def ids_du_registre():
    from db import schema
    return frozenset(mig_id for mig_id, _fn, _tol in schema.MIGRATIONS_VERSIONNEES)


def ids_inconnus(ids_base, ids_registre):
    if ids_base is None:
        return []
    return sorted(set(ids_base) - set(ids_registre))


def _ids_de_la_connexion(conn):
    """Documentation retirée de la version publique."""
    present = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'").fetchone()
    if present is None:
        return None
    return {ligne[0] for ligne in conn.execute("SELECT id FROM schema_migrations")}


def _cause(exc):
    try:
        return f"{type(exc).__name__}: {exc}"
    except Exception:  # noqa: BLE001 — un `__str__` qui lève ne doit pas faire sortir l'exception d'une garde
        return type(exc).__name__


def lire_ids_d_une_base(chemin, ids_registre=None):
    """Documentation retirée de la version publique."""
    try:
        brut = os.fspath(chemin)
        try:
            etat_fichier = os.stat(brut)
        except FileNotFoundError:
            return LectureIds(ETAT_ABSENTE)

        if not stat.S_ISREG(etat_fichier.st_mode):
            return LectureIds(ETAT_ILLISIBLE, cause=f"{brut} n'est pas un fichier")
        if etat_fichier.st_size == 0:
            return LectureIds(ETAT_VIDE)
        conn = _ouvrir_en_lecture_seule(brut)
        try:
            ids = _ids_de_la_connexion(conn)
        finally:
            conn.close()
        if ids is None:
            return LectureIds(ETAT_SANS_TABLE)
        registre = ids_du_registre() if ids_registre is None else ids_registre
        return LectureIds(ETAT_LUE, frozenset(ids), tuple(ids_inconnus(ids, registre)))
    except sqlite3.DatabaseError as exc:
        if 'is not a database' in _cause(exc).lower():
            return LectureIds(ETAT_PAS_UNE_BASE, cause=_cause(exc))
        return LectureIds(ETAT_ILLISIBLE, cause=_cause(exc))
    except Exception as exc:  # noqa: BLE001
        return LectureIds(ETAT_ILLISIBLE, cause=_cause(exc))


def _lire_ids_comme_la_forcee(chemin_base):
    """Documentation retirée de la version publique."""
    if not os.path.exists(chemin_base) or os.path.getsize(chemin_base) == 0:
        return None
    conn = _ouvrir_comme_la_forcee(chemin_base)
    try:
        ids = _ids_de_la_connexion(conn)
    finally:
        conn.close()
    return set() if ids is None else ids




def phrase_restauration():
    """Documentation retirée de la version publique."""
    present = False
    try:
        present = backup.marqueur_reprise_present()
        if present:
            marqueur = backup.lire_marqueur_reprise()
            copie = marqueur.get('copie_securite_chemin') if isinstance(marqueur, dict) else None
            if copie:
                return PHRASE_APPLIQUEE.format(copie=copie)
            return PHRASE_APPLIQUEE_SANS_COPIE
        if os.path.exists(backup._chemin_marqueur_en_attente()):
            return PHRASE_EN_ATTENTE
    except Exception:  # noqa: BLE001
        if present:
            return PHRASE_APPLIQUEE_SANS_COPIE
    return PHRASE_RIEN




def _repere_branche(head):
    if head.startswith('ref:'):
        return head[:80]
    if head == '':
        return 'HEAD vide'
    if len(head) >= 40 and all(c in '0123456789abcdefABCDEF' for c in head[:40]):
        return head[:8] + '… (détachée)'
    return head[:80]


def _chemin_reel(chemin):
    try:
        return os.path.realpath(chemin)
    except Exception:  # noqa: BLE001
        return str(chemin)


def juger_demarrage(racine_code, racine_base, chemin_base, ids_base, ids_registre,
                    mode_preuve, base_reelle, restauration=PHRASE_RIEN):
    """Documentation retirée de la version publique."""
    racine_principal = racine_du_principal(racine_code, racine_base, chemin_base)
    if not garde_active(racine_principal, base_reelle, mode_preuve):
        return None
    if racine_principal is not None:
        if not _meme_fichier(racine_code, racine_principal):
            return CodeNonValide(
                'autre_dossier',
                f"code : {racine_code} ; base : {_chemin_reel(chemin_base)}", restauration)
        racine_jugee = racine_principal
    else:
        racine_jugee = racine_code
    etat, detail = lire_etat_depot(racine_jugee)
    if etat == 'illisible':
        return CodeNonValide('illisible', f"dossier .git illisible : {detail}", restauration)
    if etat == 'principal':
        operation = operation_en_cours(racine_jugee)
        if operation is not None:
            return CodeNonValide('operation', f"opération git en cours : {operation}", restauration)
        if detail != REF_MASTER:
            return CodeNonValide('branche', _repere_branche(detail), restauration)
    inconnus = ids_inconnus(ids_base, ids_registre)
    if inconnus:
        return BasePlusRecenteQueLeCode(inconnus, chemin_base, restauration)
    return None


def _contexte():
    """Documentation retirée de la version publique."""
    chemin = core.DB_PATH
    return (chemin, _racine_du_code(), _racine_de_la_base(chemin),
            _chemin_est_vraie_base(chemin), backup.variable_preuve_posee())


def _refus_imprevu(exc):
    backup.journaliser_panne(exc)

    return CodeNonValide('illisible', f"erreur imprévue de la garde : {type(exc).__name__} ; le détail est dans le journal",
                         phrase_restauration())


def refus_au_demarrage(avec_base=True):
    """Documentation retirée de la version publique."""
    try:
        chemin, racine_code, racine_base, base_reelle, mode_preuve = _contexte()
        restauration = phrase_restauration()
        verdict = juger_demarrage(racine_code, racine_base, chemin, None, frozenset(),
                                  mode_preuve, base_reelle, restauration)
        if verdict is not None or not avec_base:
            return verdict
        if not garde_active(racine_du_principal(racine_code, racine_base, chemin), base_reelle, mode_preuve):
            return None
        lecture = lire_ids_d_une_base(chemin)
        if lecture.etat == ETAT_LUE:
            ids_base = lecture.presents
        elif lecture.etat == ETAT_SANS_TABLE:
            ids_base = frozenset()
        elif lecture.etat in (ETAT_ABSENTE, ETAT_VIDE):
            ids_base = None
        else:
            return ControleALaForcee(lecture.cause or f"état de lecture non prévu : {lecture.etat}")
        return juger_demarrage(racine_code, racine_base, chemin, ids_base, ids_du_registre(),
                               mode_preuve, base_reelle, restauration)
    except Exception as exc:  # noqa: BLE001
        return _refus_imprevu(exc)


def exiger_demarrage_autorise(avec_base=True):
    """Documentation retirée de la version publique."""
    verdict = refus_au_demarrage(avec_base)
    if isinstance(verdict, DemarrageRefuse):
        raise verdict


def exiger_base_connue():
    """Documentation retirée de la version publique."""
    try:
        chemin, racine_code, racine_base, base_reelle, mode_preuve = _contexte()
        if not garde_active(racine_du_principal(racine_code, racine_base, chemin), base_reelle, mode_preuve):
            return
        registre = ids_du_registre()
        restauration = phrase_restauration()
    except Exception as exc:  # noqa: BLE001
        raise _refus_imprevu(exc) from exc
    try:
        ids = _lire_ids_comme_la_forcee(chemin)
    except Exception as exc:  # noqa: BLE001
        try:
            backup.journaliser_panne(exc)
            refus = backup.SauvegardeAvantMigrationImpossible(
                "état de la base illisible ; le détail est dans le journal", os.path.dirname(core.DB_PATH),
                verrou=backup.est_erreur_de_verrou(exc))
        except Exception as exc2:  # noqa: BLE001
            raise _refus_imprevu(exc2) from exc2
        raise refus from exc

    try:
        if ids is None:
            return
        inconnus = ids_inconnus(ids, registre)
        refus = BasePlusRecenteQueLeCode(inconnus, chemin, restauration) if inconnus else None
    except Exception as exc:  # noqa: BLE001
        raise _refus_imprevu(exc) from exc
    if refus is not None:
        raise refus
