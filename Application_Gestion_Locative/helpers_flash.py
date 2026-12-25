"""
helpers_flash.py — Helpers de flash-messages pour erreurs base de données.

Centralise la traduction des exceptions SQLite en messages utilisateur
explicites, avec préservation du contexte de saisie.

Usage dans une route :
    from helpers_flash import flash_db_error

    except sqlite3.IntegrityError as e:
        flash_db_error(e, "ce bien")
        # CA-3a : le gabarit relit lui-même request.form après un POST (saisie brute,
        # en euros) ; ne lui passer que l'objet de la base (ou None), jamais une saisie
        # en euros qu'il lirait comme des centimes.
        return render_template('biens_form.html',
                               bien=bien_ou_none, ...)
"""
import re
import logging
import sqlite3
from flask import flash

_PATTERNS_UNIQUE = re.compile(
    r"UNIQUE constraint failed:\s*(?P<table>\w+)\.(?P<col>\w+)"
)
_PATTERNS_FK = re.compile(
    r"FOREIGN KEY constraint failed"
)
_PATTERNS_NOT_NULL = re.compile(
    r"NOT NULL constraint failed:\s*(?P<table>\w+)\.(?P<col>\w+)"
)
_PATTERNS_CHECK = re.compile(
    r"CHECK constraint failed:\s*(?P<name>\S+)"
)

TEXTE_DETAIL_DANS_LE_FICHIER = "Le détail technique est inscrit dans le fichier app_errors.log du dossier du logiciel."

_LIBELLES_CHAMPS = {
    'id_bien':        "l'identifiant du bien",
    'id_societe':     "l'identifiant de la société",
    'id_locataire':   "l'identifiant du locataire",
    'id_bail':        "l'identifiant du bail",
    'id_flux':        "l'identifiant du mouvement",
    'id_reg':         "l'identifiant de la régularisation",
    'id_depense':     "l'identifiant de la dépense",
    'id_travail':     "l'identifiant du chantier",
    'id_sinistre':    "l'identifiant du sinistre",
    'id_document':    "l'identifiant du document",
    'id_artisan':     "l'identifiant de l'artisan",
    'siren':          "le SIREN",
    'siret':          "le SIRET",
    'num_tva':        "le numéro de TVA",
    'email_gestion':  "l'email de gestion",
    'hash_ligne':     "la ligne importée",
}

def _libelle(col: str) -> str:
    """Documentation retirée de la version publique."""
    return _LIBELLES_CHAMPS.get(col, f"le champ « {col} »")

def traduire_erreur_db(exc, entite_libelle: str = "l'enregistrement", declencheur=None) -> str:
    """Documentation retirée de la version publique."""
    msg_tech = str(exc)

    m = _PATTERNS_UNIQUE.search(msg_tech)
    if m:

        if m.group('col') == 'hash_md5':
            return (
                f"Impossible d'enregistrer {entite_libelle} : un document au "
                "contenu STRICTEMENT identique (même empreinte de fichier) "
                "existe déjà en base. Recherchez-le dans les documents ; "
                "s'il n'apparaît pas, pensez à la vue Archives."
            )
        return (
            f"Impossible d'enregistrer {entite_libelle} : "
            f"{_libelle(m.group('col'))} est déjà utilisé. "
            f"Veuillez en choisir un autre."
        )

    if _PATTERNS_FK.search(msg_tech):
        return (
            f"Impossible d'enregistrer {entite_libelle} : une référence vers "
            f"une autre entité est invalide (société, locataire ou bien "
            f"parent inexistant). Vérifiez le champ de sélection."
        )

    m = _PATTERNS_NOT_NULL.search(msg_tech)
    if m:
        return (
            f"Impossible d'enregistrer {entite_libelle} : "
            f"{_libelle(m.group('col'))} est obligatoire et n'a pas été renseigné."
        )

    m = _PATTERNS_CHECK.search(msg_tech)
    if m:
        return (
            f"Impossible d'enregistrer {entite_libelle} : "
            f"une règle de validation n'est pas respectée ({m.group('name')})."
        )

    if declencheur is not None:
        return f"Impossible d'enregistrer {entite_libelle} : {declencheur}."

    return (
        f"Erreur base de données lors de l'enregistrement de {entite_libelle}. "
        f"Réessayez l'enregistrement ; si l'erreur revient, notez l'heure de l'erreur. "
        f"{TEXTE_DETAIL_DANS_LE_FICHIER}"
    )

def _declencheur_connu(exc):
    """Documentation retirée de la version publique."""
    if not isinstance(exc, sqlite3.IntegrityError):
        return None
    try:
        from db.core import get_db_context
        from db.declencheurs_connus import message_declencheur
        with get_db_context() as conn:
            return message_declencheur(conn, exc)
    except Exception:  # noqa: BLE001
        logging.warning("Lecture des déclencheurs de la base impossible", exc_info=True)
        return None

def flash_db_error(
    exc,
    entite_libelle: str = "l'enregistrement",
    niveau: str = 'danger',
) -> None:
    """Documentation retirée de la version publique."""
    msg = traduire_erreur_db(exc, entite_libelle, _declencheur_connu(exc))
    flash(msg, niveau)
    log_level = logging.WARNING if isinstance(exc, sqlite3.IntegrityError) else logging.ERROR
    logging.log(log_level, f"[DB ERROR] {type(exc).__name__} sur {entite_libelle} : {exc}")
