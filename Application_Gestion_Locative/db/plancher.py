"""Documentation retirée de la version publique."""
import re
import sqlite3

from db import core as _core
from db.core import get_db_context

CLE_PARAMETRE = 'annee_plancher_saisie'
ANNEE_PLANCHER_DEFAUT = 2026
ANNEE_PLANCHER_MIN = 2015
ANNEE_PLANCHER_MAX = 2026

_RE_ANNEE = re.compile(r'[0-9]{4}')
_REQUETE = (
    "SELECT valeur FROM parametres "
    "WHERE cle = ? AND (id_societe IS NULL OR id_societe = '')"
)

def _lire_valeur_brute(conn):
    """Documentation retirée de la version publique."""
    try:
        ligne = conn.execute(_REQUETE, (CLE_PARAMETRE,)).fetchone()
    except sqlite3.OperationalError as exc:
        if 'no such table' in str(exc) or 'no such column' in str(exc):
            return None
        raise
    return None if ligne is None else ligne[0]

def _interpreter(valeur):
    """Documentation retirée de la version publique."""
    texte = '' if valeur is None else str(valeur).strip()
    if not _RE_ANNEE.fullmatch(texte):
        return ANNEE_PLANCHER_DEFAUT
    annee = int(texte)
    if annee < ANNEE_PLANCHER_MIN or annee > ANNEE_PLANCHER_MAX:
        return ANNEE_PLANCHER_DEFAUT
    return annee

def _cache_de_la_requete():
    """Documentation retirée de la version publique."""
    from flask import g, has_request_context
    if not has_request_context():
        return None
    if not hasattr(g, '_plancher_par_base'):
        g._plancher_par_base = {}
    return g._plancher_par_base

def annee_plancher(conn=None):
    """Documentation retirée de la version publique."""
    if conn is not None:
        return _interpreter(_lire_valeur_brute(conn))
    cache = _cache_de_la_requete()
    cle = _core.DB_PATH
    if cache is not None and cle in cache:
        return cache[cle]
    with get_db_context() as connexion:
        annee = _interpreter(_lire_valeur_brute(connexion))
    if cache is not None:
        cache[cle] = annee
    return annee

def date_plancher(conn=None):
    """Documentation retirée de la version publique."""
    return f"{annee_plancher(conn):04d}-01-01"

def mois_plancher(conn=None):
    """Documentation retirée de la version publique."""
    return f"{annee_plancher(conn):04d}-01"

def libelle_plancher(conn=None):
    """Documentation retirée de la version publique."""
    return f"01/01/{annee_plancher(conn):04d}"
