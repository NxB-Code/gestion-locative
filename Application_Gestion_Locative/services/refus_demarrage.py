# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html
import logging
import os
import sqlite3
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from db import core

_EN_TETE_SQLITE = b'SQLite format 3\x00'
_MARQUES_FICHIER_ABIME = ('file is not a database', 'malformed', 'not a database')

@dataclass
class Refus:
    """Documentation retirée de la version publique."""
    code: str
    paragraphes: list = field(default_factory=list)

def _paragraphes_donnees_illisibles(chemin):
    return [
        f"Le logiciel n'arrive pas à lire le fichier de vos données (« {chemin} ») : ce fichier est abîmé. "
        "Il n'a rien modifié.",
        "Ne supprimez rien, ni ce fichier ni vos sauvegardes, et demandez de l'aide en montrant ce message.",
    ]

_SUITE_DONNEES_ABSENTES = (
    "Ne supprimez rien, ni le carnet de sécurité ni vos sauvegardes, et demandez de l'aide en montrant ce message."
)

def _paragraphes_donnees_absentes(chemin, carnet):
    """Documentation retirée de la version publique."""
    alteration = carnet.get('alteration') or {}
    if alteration.get('genre') == 'illisible':
        premier = (f"Le fichier de vos données (« {chemin} ») est vide ou a disparu, alors qu'un carnet de sécurité "
                   "existe et que le logiciel n'arrive pas à l'ouvrir. Le logiciel n'a pas recréé de données vides à la place.")
        return [premier, _SUITE_DONNEES_ABSENTES]
    faits = carnet['faits']
    exercices = sum(1 for valeur in faits['exercices'].values() if valeur.get('rang') in (1, 2))
    depots = sum(len(valeur) for valeur in faits['depots'].values())
    ecritures = len(faits['ecritures'])
    if exercices == 0 and depots == 0 and ecritures == 0:
        premier = (f"Le fichier de vos données (« {chemin} ») est vide ou a disparu, alors que le carnet de sécurité "
                   "connaît déjà vos sociétés et vos exercices. Le logiciel n'a pas recréé de données vides à la place.")
    else:
        premier = (f"Le fichier de vos données (« {chemin} ») est vide ou a disparu, alors que le carnet de sécurité "
                   f"connaît {exercices} exercice(s) clos, {depots} déclaration(s) déposée(s) et {ecritures} "
                   "écriture(s) validée(s). Le logiciel n'a pas recréé de données vides à la place.")
    return [premier, _SUITE_DONNEES_ABSENTES]

def _carnet_a_des_faits(carnet):
    """Documentation retirée de la version publique."""
    if (carnet.get('alteration') or {}).get('genre') == 'illisible':
        return True
    faits = carnet['faits']
    return any(faits[genre] for genre in ('societes', 'exercices', 'depots', 'ecritures', 'etat'))

def _vide_ou_absent(chemin):
    """Documentation retirée de la version publique."""
    from db import journal_externe
    carnet = journal_externe.lire()
    if _carnet_a_des_faits(carnet):
        return Refus('donnees_absentes', _paragraphes_donnees_absentes(chemin, carnet))
    return None

def _controler(chemin):

    try:
        taille = os.path.getsize(chemin)
    except FileNotFoundError:
        return _vide_ou_absent(chemin)
    except OSError:
        return None
    if not os.path.isfile(chemin):
        return None
    if taille == 0:
        return _vide_ou_absent(chemin)

    try:
        with open(chemin, 'rb') as fichier:
            en_tete = fichier.read(16)
    except OSError:
        return None
    if en_tete != _EN_TETE_SQLITE:
        return Refus('donnees_illisibles', _paragraphes_donnees_illisibles(chemin))

    from db import backup
    try:
        conn = sqlite3.connect(chemin, timeout=1.0)
        try:
            conn.execute("PRAGMA query_only = ON")
            nombre_de_tables = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchone()[0]
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 — chaque cas est classé ci-dessous
        if backup.est_erreur_de_verrou(exc):
            return None
        if isinstance(exc, sqlite3.DatabaseError) and any(
                marque in str(exc).lower() for marque in _MARQUES_FICHIER_ABIME):
            return Refus('donnees_illisibles', _paragraphes_donnees_illisibles(chemin))
        return None

    if nombre_de_tables == 0:
        return _vide_ou_absent(chemin)
    return None

def _cause(exc):
    """Documentation retirée de la version publique."""
    return f"{type(exc).__name__}: {' '.join(str(exc).split())}"

def controler_donnees_avant_init():
    """Documentation retirée de la version publique."""
    core._assert_db_path_non_prod_pendant_pytest('controle des donnees avant init_db')
    try:
        return _controler(core.DB_PATH)
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).error("Le contrôle des données avant le démarrage n'a pas pu se faire ; le démarrage continue (cause technique : %s).", _cause(exc))
        return None

def depuis_exception(exc):
    """Documentation retirée de la version publique."""
    return Refus(type(exc).__name__, str(exc).splitlines())

def depuis_message(code, message):
    """Documentation retirée de la version publique."""
    return Refus(code, str(message).splitlines())

DOSSIER_PAGE = None
NOM_PAGE = 'gestion_locative_demarrage_refuse.html'

TITRE_ONGLET = "Le logiciel n'a pas démarré"
TITRE_PAGE = "Le logiciel n'a pas démarré."
PIED_ONGLET_INACCESSIBLE = ("Si un autre onglet affiche « site inaccessible », c'est normal : "
                            "le logiciel ne s'est pas lancé.")
PIED_DATE = "Message écrit le {date} à {heure}. Le même message se trouve dans la fenêtre noire du logiciel."

def _page_html(refus, maintenant):
    """Documentation retirée de la version publique."""
    pied = PIED_DATE.format(date=maintenant.strftime('%d/%m/%Y'), heure=maintenant.strftime('%H:%M'))
    corps = [f"<h1>{html.escape(TITRE_PAGE)}</h1>"]
    corps += [f"<p>{html.escape(paragraphe)}</p>" for paragraphe in refus.paragraphes]
    corps += [f'<p class="pied">{html.escape(PIED_ONGLET_INACCESSIBLE)}</p>', f'<p class="pied">{html.escape(pied)}</p>']
    style = ("body{font-family:Segoe UI,Arial,sans-serif;max-width:46rem;margin:2.5rem auto;padding:0 1rem;"
             "color:#1f2933;line-height:1.5}h1{font-size:1.6rem}p{margin:.9rem 0}.pied{color:#52606d}")
    return ('<!DOCTYPE html>\n<html lang="fr">\n<head>\n<meta charset="utf-8">\n'
            f'<title>{html.escape(TITRE_ONGLET)}</title>\n<style>{style}</style>\n</head>\n<body>\n'
            + "\n".join(corps) + '\n</body>\n</html>\n')

def _est_sous(chemin, racine):
    """Documentation retirée de la version publique."""
    try:
        a = os.path.normcase(os.path.realpath(chemin))
        b = os.path.normcase(os.path.realpath(racine))
        return os.path.commonpath([a, b]) == b
    except ValueError:
        return False

def _dossier_interdit(dossier):
    """Documentation retirée de la version publique."""
    donnees = os.path.dirname(core.DB_PATH)
    egal_aux_donnees = os.path.normcase(os.path.realpath(dossier)) == os.path.normcase(os.path.realpath(donnees))
    return egal_aux_donnees or _est_sous(dossier, core.BASE_DIR)

def _ouvrir_page(chemin):
    """Documentation retirée de la version publique."""
    import webbrowser
    webbrowser.open(Path(chemin).as_uri())

def montrer(refus):
    """Documentation retirée de la version publique."""
    try:
        dossier = DOSSIER_PAGE
        if dossier is None:
            if core._pytest_est_actif():
                return None
            dossier = tempfile.gettempdir()
        if _dossier_interdit(dossier):
            return None
        chemin = os.path.join(dossier, NOM_PAGE)
        page = _page_html(refus, datetime.now())
        with open(chemin, 'w', encoding='utf-8') as fichier:
            fichier.write(page)
    except Exception as exc:  # noqa: BLE001 — la page ne change ni le message du refus ni le code de sortie
        logging.error("La page qui explique le refus de démarrage n'a pas pu être écrite (cause technique : %s).", _cause(exc))
        return None
    if not core._pytest_est_actif():
        try:
            _ouvrir_page(chemin)
        except Exception as exc:  # noqa: BLE001
            logging.error("La page qui explique le refus de démarrage est écrite mais n'a pas pu être ouverte (cause technique : %s).", _cause(exc))
    return chemin

def refuser(refus):
    """Documentation retirée de la version publique."""
    texte = "\n".join(refus.paragraphes)
    logging.critical("Demarrage refuse : %s", texte)
    print("\nDEMARRAGE REFUSE - " + texte + "\n", file=sys.stderr)
    montrer(refus)
    raise SystemExit(1)
