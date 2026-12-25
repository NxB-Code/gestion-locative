"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging
import re
import sqlite3
import unicodedata
import uuid
from datetime import datetime

from db.core import fetchall, fetchone, get_db_context
from services.alimentation_pre_comptabilite import rattacher_releve_bancaire_controle

MIN_MOT_CLE_NORMALISE = 4

def _safe_int(value) -> int:
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0

def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def normaliser_mot_cle(value: str | None) -> str:
    """Documentation retirée de la version publique."""
    texte = unicodedata.normalize("NFD", value or "")
    texte = "".join(ch for ch in texte if unicodedata.category(ch) != "Mn")
    texte = texte.lower()
    texte = re.sub(r"[^a-z0-9]+", " ", texte)
    return re.sub(r"\s+", " ", texte).strip()

def _mot_cle_valide(mot_cle_normalise: str) -> bool:
    return len(mot_cle_normalise) >= MIN_MOT_CLE_NORMALISE and any(
        ch.isalnum() for ch in mot_cle_normalise
    )

def _sens_bancaire(row: dict | None) -> str:
    row = row or {}
    montant = _safe_int(row.get("montant_centimes", row.get("montant")))
    if montant < 0:
        return "debit"
    if montant > 0:
        return "credit"
    sens = str(row.get("sens") or "").strip().lower()
    if sens in {"debit", "d"}:
        return "debit"
    return "credit"

def _lire_releve(id_ligne: str) -> dict | None:
    if not id_ligne:
        return None
    return fetchone(
        """
        SELECT id_ligne, id_societe, date_operation, libelle, montant, sens,
               COALESCE(id_compte, '') AS id_compte,
               COALESCE(id_exercice, '') AS id_exercice
        FROM releve_bancaire
        WHERE id_ligne = ?
        """,
        (id_ligne,),
    )

def _lire_compte(id_compte: str) -> dict | None:
    if not id_compte:
        return None
    return fetchone(
        """
        SELECT id_compte, id_societe, libelle, actif, archive
        FROM comptes_bancaires
        WHERE id_compte = ?
        """,
        (id_compte,),
    )

def _exercices_compatibles(id_societe: str, date_operation: str) -> list[dict]:
    if not id_societe or not date_operation:
        return []
    return fetchall(
        """
        SELECT id_exercice, id_societe, date_debut, date_fin, libelle, statut, archive
        FROM exercices_comptables
        WHERE id_societe = ?
          AND COALESCE(archive, 0) = 0
          AND date_debut <= ?
          AND date_fin >= ?
        ORDER BY
          CASE statut WHEN 'ouvert' THEN 0 WHEN 'clos' THEN 1 ELSE 2 END,
          date_debut,
          id_exercice
        """,
        (id_societe, date_operation, date_operation),
    ) or []

def _format_regle(row: dict) -> dict:
    return {
        "id_regle": row.get("id_regle") or "",
        "id_societe": row.get("id_societe") or "",
        "mot_cle": row.get("mot_cle") or row.get("mot_cle_normalise") or "",
        "mot_cle_normalise": row.get("mot_cle_normalise") or "",
        "sens": row.get("sens") or "",
        "id_compte": row.get("id_compte") or "",
        "compte_libelle": row.get("compte_libelle") or row.get("id_compte") or "",
        "actif": _safe_int(row.get("actif")),
    }

def creer_regle_depuis_releve_rattache(
    id_societe: str,
    id_ligne: str,
    id_compte: str,
    mot_cle: str | None = None,
    cree_par: str = "utilisateur",
) -> dict:
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or "").strip()
    id_ligne = (id_ligne or "").strip()
    id_compte = (id_compte or "").strip()
    releve = _lire_releve(id_ligne)
    compte = _lire_compte(id_compte)
    erreurs: list[str] = []

    if not id_societe:
        erreurs.append("société non précisée")
    if not releve:
        erreurs.append("ligne de relevé introuvable")
    elif releve.get("id_societe") != id_societe:
        erreurs.append("ligne de relevé d'une autre société")
    elif (releve.get("id_compte") or "") != id_compte:
        erreurs.append("releve non rattache au compte cible")
    elif not (releve.get("id_exercice") or ""):
        erreurs.append("releve non rattache a un exercice")

    if not compte:
        erreurs.append("compte bancaire introuvable")
    elif compte.get("id_societe") != id_societe:
        erreurs.append("compte bancaire d'une autre société")
    elif _safe_int(compte.get("archive")) == 1:
        erreurs.append("compte bancaire archivé")

    mot_cle_source = (mot_cle or (releve or {}).get("libelle") or "").strip()
    mot_cle_normalise = normaliser_mot_cle(mot_cle_source)
    if not _mot_cle_valide(mot_cle_normalise):
        erreurs.append("mot-cle trop court")

    if erreurs:
        return {"ok": False, "cree": False, "regle": None, "erreurs": erreurs}

    sens = _sens_bancaire(releve)
    maintenant = _now_iso()
    id_regle = "RPC-" + uuid.uuid4().hex[:10].upper()
    try:
        with get_db_context(commit=True) as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO regles_pre_comptabilite
                    (id_regle, id_societe, mot_cle, mot_cle_normalise, sens,
                     id_compte, actif, cree_par, source_id_ligne, date_creation)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (
                    id_regle,
                    id_societe,
                    mot_cle_source[:255],
                    mot_cle_normalise,
                    sens,
                    id_compte,
                    (cree_par or "utilisateur")[:80],
                    id_ligne,
                    maintenant,
                ),
            )
            row = conn.execute(
                """
                SELECT r.*, cb.libelle AS compte_libelle
                FROM regles_pre_comptabilite r
                LEFT JOIN comptes_bancaires cb ON cb.id_compte = r.id_compte
                WHERE r.id_societe = ?
                  AND r.mot_cle_normalise = ?
                  AND r.sens = ?
                  AND r.id_compte = ?
                  AND r.actif = 1
                """,
                (id_societe, mot_cle_normalise, sens, id_compte),
            ).fetchone()
            regle = _format_regle(dict(row)) if row else None
            return {
                "ok": True,
                "cree": cur.rowcount == 1,
                "regle": regle,
                "erreurs": [],
            }
    except sqlite3.Error:

        logging.exception("Règle de pré-comptabilité non enregistrée (société %s, ligne %s)", id_societe, id_ligne)
        return {
            "ok": False,
            "cree": False,
            "regle": None,
            "erreurs": ["erreur de la base ; réessayez, le détail est dans le journal"],
        }

def _regles_candidates(id_societe: str, sens: str) -> list[dict]:
    return fetchall(
        """
        SELECT r.*, cb.libelle AS compte_libelle
        FROM regles_pre_comptabilite r
        LEFT JOIN comptes_bancaires cb ON cb.id_compte = r.id_compte
        WHERE r.id_societe = ?
          AND r.sens = ?
          AND r.actif = 1
        ORDER BY length(r.mot_cle_normalise) DESC, r.date_creation, r.id_regle
        """,
        (id_societe, sens),
    ) or []

def _base_suggestion(statut: str, erreurs: list[str] | None = None) -> dict:
    return {
        "statut": statut,
        "applicable": False,
        "erreurs": erreurs or [],
        "regle": None,
        "conflits": [],
    }

def trouver_suggestion_pour_ligne(id_societe: str, ligne: dict) -> dict:
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or "").strip()
    ligne = ligne or {}
    libelle_normalise = normaliser_mot_cle(ligne.get("libelle") or "")
    if not id_societe or not libelle_normalise:
        return _base_suggestion("aucune")

    sens = _sens_bancaire(ligne)
    cible = f" {libelle_normalise} "
    regles = [
        r for r in _regles_candidates(id_societe, sens)
        if f" {r.get('mot_cle_normalise') or ''} " in cible
    ]
    if not regles:
        return _base_suggestion("aucune")
    if len(regles) > 1:
        return {
            "statut": "a_arbitrer",
            "applicable": False,
            "erreurs": ["plusieurs regles correspondent"],
            "regle": None,
            "conflits": [_format_regle(r) for r in regles],
        }

    regle = regles[0]
    compte = _lire_compte(regle.get("id_compte") or "")
    erreurs: list[str] = []
    if not compte:
        erreurs.append("compte bancaire introuvable")
    elif compte.get("id_societe") != id_societe:
        erreurs.append("compte bancaire d'une autre société")
    elif _safe_int(compte.get("archive")) == 1:
        erreurs.append("compte bancaire archivé")
    elif _safe_int(compte.get("actif")) != 1:
        erreurs.append("compte bancaire inactif")

    date_operation = ligne.get("date_operation") or ""
    exercices = _exercices_compatibles(id_societe, date_operation)
    if not exercices:
        erreurs.append("aucun exercice compatible")
    elif len(exercices) > 1:
        erreurs.append("plusieurs exercices compatibles")

    regle_formattee = _format_regle(regle)
    if erreurs:
        return {
            "statut": "a_verifier",
            "applicable": False,
            "erreurs": erreurs,
            "regle": regle_formattee,
            "conflits": [],
        }

    exercice = exercices[0]
    regle_formattee["compte_libelle"] = compte.get("libelle") or regle_formattee["id_compte"]
    return {
        "statut": "proposee",
        "applicable": True,
        "erreurs": [],
        "regle": regle_formattee,
        "conflits": [],
        "id_regle": regle_formattee["id_regle"],
        "id_compte": regle_formattee["id_compte"],
        "compte_libelle": regle_formattee["compte_libelle"],
        "id_exercice": exercice.get("id_exercice") or "",
        "exercice_libelle": exercice.get("libelle") or exercice.get("id_exercice") or "",
    }

def annoter_mouvements_avec_suggestions(id_societe: str, mouvements: list[dict]) -> tuple[list[dict], dict]:
    """Documentation retirée de la version publique."""
    resultats: list[dict] = []
    compteurs = {"proposees": 0, "a_arbitrer": 0, "non_applicables": 0}
    for mouvement in mouvements or []:
        item = dict(mouvement)
        suggestion = trouver_suggestion_pour_ligne(id_societe, item)
        item["suggestion_regle"] = suggestion
        if suggestion.get("applicable"):
            compteurs["proposees"] += 1
        elif suggestion.get("statut") == "a_arbitrer":
            compteurs["a_arbitrer"] += 1
        elif suggestion.get("statut") == "a_verifier":
            compteurs["non_applicables"] += 1
        resultats.append(item)
    return resultats, compteurs

def appliquer_suggestion_releve(
    id_societe: str,
    id_ligne: str,
    id_regle_attendue: str | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or "").strip()
    id_ligne = (id_ligne or "").strip()
    releve = _lire_releve(id_ligne)
    if not releve:
        return {"ok": False, "modifie": False, "erreurs": ["ligne de relevé introuvable"]}
    if releve.get("id_societe") != id_societe:
        return {"ok": False, "modifie": False, "erreurs": ["ligne de relevé d'une autre société"]}
    if (releve.get("id_compte") or "") or (releve.get("id_exercice") or ""):
        return {
            "ok": False,
            "modifie": False,
            "erreurs": ["releve bancaire deja rattache"],
        }

    suggestion = trouver_suggestion_pour_ligne(id_societe, releve)
    if not suggestion.get("applicable"):
        erreurs = suggestion.get("erreurs") or ["suggestion non applicable"]
        return {"ok": False, "modifie": False, "erreurs": erreurs, "suggestion": suggestion}

    id_regle = (id_regle_attendue or "").strip()
    if id_regle and id_regle != suggestion.get("id_regle"):
        return {
            "ok": False,
            "modifie": False,
            "erreurs": ["suggestion obsolete"],
            "suggestion": suggestion,
        }

    resultat = rattacher_releve_bancaire_controle(
        id_societe,
        id_ligne,
        suggestion["id_compte"],
        suggestion["id_exercice"],
    )
    resultat["suggestion"] = suggestion
    if resultat.get("ok") and resultat.get("modifie"):
        with get_db_context(commit=True) as conn:
            conn.execute(
                """
                UPDATE regles_pre_comptabilite
                SET dernier_usage_le = ?, nb_usages = COALESCE(nb_usages, 0) + 1
                WHERE id_regle = ?
                """,
                (_now_iso(), suggestion["id_regle"]),
            )
    return resultat
