"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3
from typing import Any, Dict, List, Optional

from services.controle_bascule import (
    SEVERITE_ROUGE,
    SEVERITE_ORANGE,
    SEVERITE_VERT,
    construire_diagnostic_bascule,
)

PRIORITE_P0 = "P0"
PRIORITE_P1 = "P1"
PRIORITE_P2 = "P2"

STATUT_A_SAISIR = "a_saisir"
STATUT_A_VERIFIER = "a_verifier"
STATUT_COMPLET = "complet"
STATUT_NON_APPLICABLE = "non_applicable"

_MEMOS = {

    "regime_fiscal":    "Le régime fiscal conditionne toutes vos déclarations (2072, 2065, 2044). Sans cette information le logiciel ne peut pas calculer vos revenus imposables.",
    "associes":         "La liste des associes est obligatoire pour remplir la declaration 2072 (SCI IR) ou 2065 (SCI IS) et calculer la quote-part de chaque gerant.",
    "siren":            "Le numero SIREN identifie votre societe aupres du RCS et de l'administration fiscale. Il figure sur toutes les declarations.",
    "tva":              "Le numero de TVA intracommunautaire est requis sur les factures si votre societe est assujettie (baux commerciaux, option TVA).",
    "amortissement":    "En regime LMNP / LMP (BIC reel), les amortissements reduisent le benefice imposable. Sans eux vous payez trop d'impots.",

    "rattacher":        "Un bien sans societe proprietaire ne peut pas etre rattache aux declarations fiscales ni aux comptes.",
    "adresse":          "L'adresse complete apparait sur les quittances, baux et declarations. Elle est obligatoire pour la generation des documents.",
    "usage":            "L'usage (habitation, commercial, parking...) determine les obligations legales : DPE, diagnostics, indices de revision, TVA.",
    "surface":          "La surface habitable est requise pour calculer le loyer de reference en zone tendue et pour la validite du bail (loi Alur).",
    "loyer_base":       "Le loyer de base est la reference pour les appels de loyer, la revision IRL et le calcul des quittances.",
    "dpe":              "Le DPE est obligatoire pour louer un logement. Classé G : ni nouveau bail, ni renouvellement, ni reconduction depuis le 01/01/2025. Classé F : à partir du 01/01/2028.",

    "locataire_actif":  "Un bien loue sans locataire actif dans le logiciel ne peut pas generer de quittances ni de flux financiers.",
    "date_entree":      "La date d'entree est necessaire pour calculer les proratas, les delais de preavis et la date d'expiration.",
    "bail":             "Le bail doit être enregistré dans le logiciel au statut En cours pour le locataire actif. Déposer seulement le PDF du bail ne crée pas ce bail métier et ne suffit pas pour suivre les échéances et générer les loyers.",

    "flux_2026":        "Aucun loyer n'est encore créé pour ce locataire : le logiciel ne peut faire ni avis, ni quittance, ni déclaration. Commencez par le premier mois suivi dans cette base.",
    "versement":        "En gestion deleguee, le versement du gestionnaire remplace les flux directs. Il est obligatoire pour la reconciliation comptable.",
    "quittance":        "La quittance est le justificatif de paiement du loyer. Elle est obligatoire sur demande du locataire (loi).",
}

def _trouver_memo(libelle: str) -> str:
    """Documentation retirée de la version publique."""
    libelle_lower = libelle.lower()

    priorites = [
        ("amortissement", "amortissement"),
        ("regime fiscal", "regime_fiscal"),
        ("regime_fiscal", "regime_fiscal"),
        ("associe", "associes"),
        ("siren", "siren"),
        ("tva", "tva"),

        ("dpe", "dpe"),
        ("adresse", "adresse"),
        ("surface", "surface"),

        ("créer les loyers", "flux_2026"),
        ("loyer", "loyer_base"),

        ("bail", "bail"),
        ("locataire actif", "locataire_actif"),
        ("locataire", "locataire_actif"),
        ("date", "date_entree"),
        ("flux", "flux_2026"),
        ("versement", "versement"),
        ("quittance", "quittance"),
        ("usage", "usage"),
        ("rattacher", "rattacher"),
    ]
    for mot_cle, cle_memo in priorites:
        if mot_cle in libelle_lower:
            return _MEMOS.get(cle_memo, "")
    return ""

def _priorite_depuis_severite(severite: str) -> str:
    """Documentation retirée de la version publique."""
    if severite == SEVERITE_ROUGE:
        return PRIORITE_P0
    if severite == SEVERITE_ORANGE:
        return PRIORITE_P1
    return PRIORITE_P2

def _statut_depuis_severite(severite: str) -> str:
    """Documentation retirée de la version publique."""
    if severite == SEVERITE_ROUGE:
        return STATUT_A_SAISIR
    if severite == SEVERITE_ORANGE:
        return STATUT_A_VERIFIER
    return STATUT_COMPLET

def enrichir_action(action: Dict[str, Any]) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    enrichie = {**action}
    severite = action.get("severite", SEVERITE_VERT)
    enrichie["priorite"] = _priorite_depuis_severite(severite)
    enrichie["statut_saisie"] = _statut_depuis_severite(severite)
    enrichie["memo"] = _trouver_memo(action.get("libelle", ""))
    return enrichie

def construire_parcours_saisie(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""

    diag = construire_diagnostic_bascule(conn)

    actions_enrichies: List[Dict[str, Any]] = []
    for action in diag.get("actions_prioritaires", []):
        actions_enrichies.append(enrichir_action(action))

    actions_p0 = [a for a in actions_enrichies if a["priorite"] == PRIORITE_P0]
    actions_p1 = [a for a in actions_enrichies if a["priorite"] == PRIORITE_P1]

    societes = [
        {
            "id_societe": s.get("id_societe"),
            "nom_societe": s.get("nom_societe"),
        }
        for s in diag.get("societes", [])
    ]
    biens = [
        {
            "id_bien": b.get("id_bien"),
            "adresse": b.get("adresse_complete") or b.get("id_bien"),
            "id_societe": b.get("id_societe"),
            "usage_bien": b.get("usage_bien"),
            "gestion_deleguee": b.get("gestion_deleguee", False),
            "dispense_locataire_actif": b.get("dispense_locataire_actif", False),
            "occupe": b.get("occupe", False),
        }
        for b in diag.get("biens", [])
    ]

    return {
        "diag": diag,
        "depart": diag.get("depart"),
        "actions_enrichies": actions_enrichies,
        "actions_p0": actions_p0,
        "actions_p1": actions_p1,
        "societes": societes,
        "biens": biens,
        "nb_p0": len(actions_p0),
        "nb_p1": len(actions_p1),
        "nb_total": len(actions_enrichies),
    }
