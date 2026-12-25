"""Documentation retirée de la version publique."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter
from copy import deepcopy
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse

from flask import has_request_context, request

from db.alertes import CATEGORIES_ALERTES, get_toutes_alertes
from db.core import fetchall, get_db_context, mode_suivi_effectif
from db.entites import get_biens, get_societes
from db.plancher import annee_plancher
from services.comptabilite_alertes import (
    ecarts_de_montant,
    flux_non_rapproches,
    loyers_non_encaisses,
    paiements_tiers_sans_document,
    regul_sans_justificatif,
)
from services.controle_bascule import action_pertinente_pour_mode_suivi
from services.cockpit_pre_comptabilite import construire_cockpit_entite
from services.saisie_guidee import construire_parcours_saisie

PRIORITE_ORDRE = {"P0": 0, "P1": 1, "P2": 2}
STATUT_ORDRE = {"a_traiter": 0, "a_saisir": 0, "a_verifier": 1, "information": 2}

MODULES_SPECIFIQUES = {
    "bascule": {"label": "Bascule", "icone": "bi-signpost-split"},
    "comptabilite": {"label": "Comptabilite", "icone": "bi-calculator"},
    "gestion_deleguee": {"label": "Gestion deleguee", "icone": "bi-building-check"},
    "pre_comptabilite": {"label": "Pre-comptabilite", "icone": "bi-bank"},
}

MODULES_A_TRAITER = {
    **{cle: {"label": meta["label"], "icone": meta["icone"]} for cle, meta in CATEGORIES_ALERTES.items()},
    **MODULES_SPECIFIQUES,
}

STATUT_LABELS = {
    "a_traiter": "À traiter",
    "a_saisir": "À saisir",
    "a_verifier": "À vérifier",
    "information": "Information",
}

PRIORITE_LABELS = {
    "P0": "P0 - Bloquant",
    "P1": "P1 - Important",
    "P2": "P2 - A suivre",
}

SOURCE_LABELS = {
    "alertes": "Alertes",
    "saisie_guidee": "Saisie guidee",
    "comptabilite": "Controles comptables",
    "pre_comptabilite": "Pre-comptabilite",
}

CONFIANCE_LABELS = {
    "haute": "Confiance haute",
    "moyenne": "Confiance moyenne",
    "faible": "Confiance faible",
    "controle": "Contrôle en lecture seule",
}

CONFIANCE_ORDRE = {"haute": 0, "moyenne": 1, "controle": 2, "faible": 3}

MODE_ACTION_LABELS = {
    "operation": "Action",
    "controle": "Controle",
    "controle_sandbox": "Contrôle en lecture seule",
}

MODES_GESTION_LABELS = {
    "direct": "Direct",
    "delegue": "Delegue",
}

MODES_GESTION_DETAILS = {
    "direct": "Gestion directe : flux locataire, encaissements et impayes.",
    "delegue": "Gestion deleguee : CRG, versement gestionnaire et quittances importees.",
}

PRIORITE_PRESET_P0P1 = "P0P1"
PRESETS_A_TRAITER = (
    {"id": "p0p1", "label": "Urgent / À vérifier bientôt", "filtres": {"priorite": PRIORITE_PRESET_P0P1}},
    {"id": "documents", "label": "Documents", "filtres": {"module": "documents"}},
    {"id": "compta", "label": "Compta", "filtres": {"module": "comptabilite"}},
    {"id": "direct", "label": "Direct", "filtres": {"mode_gestion": "direct"}},
    {"id": "delegue", "label": "Delegue", "filtres": {"mode_gestion": "delegue"}},
)

FAMILLES_PIECES_SANS_ECHEANCE = {
    "doc_manquant": ("document manquant", "documents manquants"),
    "flux_non_rapproche": ("loyer encaissé à rapprocher", "loyers encaissés à rapprocher"),
    "paiement_sans_piece": ("paiement sans pièce", "paiements sans pièce"),
    "depense_a_categoriser": ("dépense à catégoriser", "dépenses à catégoriser"),
    "versement_sans_crg": ("versement sans compte rendu", "versements sans compte rendu"),
}
NB_ELEMENTS_DETAIL = 4
DPE_CLASSES_URGENTES = {"F", "G"}

def _safe_str(value: Any) -> str:
    return str(value or "").strip()

def _cle_metier(value: Any) -> str:
    texte = unicodedata.normalize("NFD", _safe_str(value))
    texte = texte.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", texte).strip()

def _action_id(*parts: Any) -> str:
    raw = "|".join(_safe_str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:14]

def _priorite_depuis_severite(severite: str) -> str:
    if severite == "critique":
        return "P0"
    if severite == "avertissement":
        return "P1"
    return "P2"

def _statut_depuis_priorite(priorite: str) -> str:
    if priorite == "P0":
        return "a_traiter"
    if priorite == "P1":
        return "a_verifier"
    return "information"

def _format_euros(centimes: Any) -> str:
    try:
        valeur = int(centimes or 0) / 100
    except (TypeError, ValueError):
        valeur = 0
    return f"{valeur:,.2f} EUR".replace(",", " ")

def _confiance_depuis_score(score: Any, defaut: str = "moyenne") -> str:
    if score is None or score == "":
        return defaut
    try:
        valeur = float(score)
    except (TypeError, ValueError):
        return defaut
    if valeur <= 1:
        valeur *= 100
    if valeur >= 70:
        return "haute"
    if valeur >= 40:
        return "moyenne"
    return "faible"

def _est_vrai_sql(value: Any) -> bool:
    return _safe_str(value).lower() in {"1", "true", "oui", "yes", "on"}

def _index_entites() -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Documentation retirée de la version publique."""
    societes = {s.get("id_societe"): s for s in (get_societes() or []) if s.get("id_societe")}
    biens_rows = get_biens() or []
    biens = {b.get("id_bien"): b for b in biens_rows if b.get("id_bien")}
    locataires = {}
    try:
        rows = fetchall(
            """
            SELECT l.id_locataire, l.identite_complete, l.id_bien_affecte,
                   b.id_societe, b.adresse_complete, s.nom_societe
            FROM locataires l
            LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
            LEFT JOIN societes s ON s.id_societe = b.id_societe
            WHERE COALESCE(l.archive, 0) = 0
            """
        )
    except Exception:
        rows = []
    for row in rows:
        locataires[row.get("id_locataire")] = row
    return {"societes": societes, "biens": biens, "locataires": locataires}

def _inferer_entites(
    *,
    lien: str = "",
    endpoint: str = "",
    params: Optional[Dict[str, Any]] = None,
    indexes: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None,
    id_societe: str = "",
    id_bien: str = "",
    id_locataire: str = "",
) -> Dict[str, str]:
    """Documentation retirée de la version publique."""
    indexes = indexes or {"societes": {}, "biens": {}, "locataires": {}}
    params = params or {}

    id_societe = _safe_str(id_societe or params.get("id_societe"))
    id_bien = _safe_str(id_bien or params.get("id_bien") or params.get("focus_bien"))
    id_locataire = _safe_str(id_locataire or params.get("id_locataire"))

    query = parse_qs(urlparse(lien or "").query)
    if not id_societe:
        id_societe = _safe_str((query.get("id_societe") or [""])[0])
    if not id_bien:
        id_bien = _safe_str((query.get("id_bien") or query.get("focus_bien") or [""])[0])
    if not id_locataire:
        id_locataire = _safe_str((query.get("id_locataire") or [""])[0])

    if not id_bien:
        match = re.search(r"/biens/([^/?#]+)/", lien or "")
        if match:
            id_bien = match.group(1)
    if not id_locataire:
        match = re.search(r"/locataires/([^/?#]+)/", lien or "")
        if match:
            id_locataire = match.group(1)
    if not id_societe:
        match = re.search(r"/societes/([^/?#]+)/", lien or "")
        if match:
            id_societe = match.group(1)

    if id_locataire:
        loc = indexes["locataires"].get(id_locataire) or {}
        id_bien = id_bien or _safe_str(loc.get("id_bien_affecte"))
        id_societe = id_societe or _safe_str(loc.get("id_societe"))

    if id_bien:
        bien = indexes["biens"].get(id_bien) or {}
        id_societe = id_societe or _safe_str(bien.get("id_societe"))

    bien = indexes["biens"].get(id_bien) or {}
    societe = indexes["societes"].get(id_societe) or {}
    locataire = indexes["locataires"].get(id_locataire) or {}
    mode_gestion = ""
    if id_bien:
        mode_gestion = "delegue" if _est_vrai_sql(bien.get("gestion_deleguee")) else "direct"
    try:
        mode_suivi = mode_suivi_effectif(
            bien=bien if bien else None,
            societe=societe if societe else None,
        )
    except Exception:
        mode_suivi = "suivi_complet"
    return {
        "id_societe": id_societe,
        "nom_societe": _safe_str(societe.get("nom_societe")) or _safe_str(locataire.get("nom_societe")),
        "id_bien": id_bien,
        "bien_label": _safe_str(bien.get("adresse_complete")) or _safe_str(locataire.get("adresse_complete")) or id_bien,
        "id_locataire": id_locataire,
        "locataire_label": _safe_str(locataire.get("identite_complete")) or id_locataire,
        "mode_gestion": mode_gestion,
        "mode_gestion_label": MODES_GESTION_LABELS.get(mode_gestion, ""),
        "mode_gestion_detail": MODES_GESTION_DETAILS.get(mode_gestion, ""),
        "mode_suivi": mode_suivi,
    }

def _est_bien_delegue(indexes: Dict[str, Dict[str, Dict[str, Any]]], id_bien: Any) -> bool:
    bien = indexes.get("biens", {}).get(_safe_str(id_bien)) or {}
    return _est_vrai_sql(bien.get("gestion_deleguee"))

def _module_depuis_alerte(alerte: Dict[str, Any]) -> str:
    module = _safe_str(alerte.get("categorie")) or "alertes"
    texte = _cle_metier(
        " ".join([
            _safe_str(alerte.get("message")),
            _safe_str(alerte.get("entite")),
            _safe_str(alerte.get("lien")),
        ])
    )
    if module == "operations" and any(
        fragment in texte
        for fragment in (
            "gestion deleguee",
            "crg",
            "versement gestionnaire",
            "quittance importee",
            "mandat",
            "commission de gestion",
        )
    ):
        return "gestion_deleguee"
    return module

def _creer_action(
    *,
    source: str,
    module: str,
    priorite: str,
    statut: str,
    titre: str,
    detail: str = "",
    entite_label: str = "",
    lien: str = "",
    endpoint: str = "",
    params: Optional[Dict[str, Any]] = None,
    date_echeance: str = "",
    annee: Optional[int] = None,
    confiance: str = "moyenne",
    confiance_detail: str = "",
    score_confiance: Any = None,
    mode_action: str = "operation",
    dedupe_key: str = "",
    indexes: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None,
    id_societe: str = "",
    id_bien: str = "",
    id_locataire: str = "",
    groupe: str = "",
    groupe_entite: str = "",
    element: str = "",
    element_id: str = "",
) -> Dict[str, Any]:
    params = dict(params or {})
    if priorite not in PRIORITE_ORDRE:
        priorite = "P2"
    if statut not in STATUT_LABELS:
        statut = _statut_depuis_priorite(priorite)
    if confiance not in CONFIANCE_LABELS:
        confiance = "moyenne"
    if mode_action not in MODE_ACTION_LABELS:
        mode_action = "operation"
    ids = _inferer_entites(
        lien=lien,
        endpoint=endpoint,
        params=params,
        indexes=indexes,
        id_societe=id_societe,
        id_bien=id_bien,
        id_locataire=id_locataire,
    )
    module_meta = MODULES_A_TRAITER.get(module, {"label": module, "icone": "bi-tag"})
    entite = entite_label or ids["locataire_label"] or ids["bien_label"] or ids["nom_societe"]
    dedupe = dedupe_key or "|".join(
        [
            _cle_metier(module),
            _cle_metier(titre),
            _safe_str(ids["id_societe"]),
            _safe_str(ids["id_bien"]),
            _safe_str(ids["id_locataire"]),
        ]
    )
    return {
        "id": _action_id(dedupe),
        "dedupe_key": dedupe,
        "source": source,
        "sources": [source],
        "source_label": SOURCE_LABELS.get(source, source),
        "module": module,
        "module_label": module_meta["label"],
        "module_icone": module_meta.get("icone", "bi-tag"),
        "priorite": priorite,
        "priorite_label": PRIORITE_LABELS.get(priorite, priorite),
        "statut": statut,
        "statut_label": STATUT_LABELS.get(statut, statut),
        "titre": titre,
        "detail": detail,
        "entite_label": entite,
        "lien": lien,
        "endpoint": endpoint,
        "params": params,
        "date_echeance": date_echeance,
        "annee": int(annee) if annee else None,
        "confiance": confiance,
        "confiance_label": CONFIANCE_LABELS[confiance],
        "confiance_detail": confiance_detail,
        "score_confiance": score_confiance,
        "mode_action": mode_action,
        "mode_action_label": MODE_ACTION_LABELS[mode_action],

        "groupe": groupe,
        "groupe_entite": groupe_entite,
        "element": element,
        "element_id": element_id,
        "nb_elements": 1,
        **ids,
    }

_RE_DOC_MANQUANT = re.compile(r"^Document (?:soci[ée]t[ée] )?manquant\s*[—-]\s*(.+?)\s*\(.*\)\s*$")
_RE_DPE_CLASSE = re.compile(r"^DPE classe ([A-G])\b")

def _regroupement_alerte(alerte: Dict[str, Any], message: str, type_signal: str):
    """Documentation retirée de la version publique."""
    if type_signal in ("document_bien", "document_locataire", "document_societe") and re.match(
        r"^Document (soci[ée]t[ée] )?manquant", message
    ):
        correspondance = _RE_DOC_MANQUANT.match(message)
        nom_document = correspondance.group(1) if correspondance else message
        if type_signal == "document_locataire" and "assurance" in _cle_metier(nom_document):
            return "", "", "", ""
        if type_signal == "document_bien":
            cle = f"bien:{_safe_str(alerte.get('id_bien'))}"
        elif type_signal == "document_locataire":
            cle = f"locataire:{_safe_str(alerte.get('id_locataire'))}"
        else:
            cle = f"societe:{_safe_str(alerte.get('id_societe'))}"
        return "doc_manquant", cle, nom_document, ""
    if _safe_str(alerte.get("type_action")) == "versement_sans_crg":
        cle = f"bien:{_safe_str(alerte.get('id_bien'))}"
        return "versement_sans_crg", cle, _safe_str(alerte.get("id_versement")), _safe_str(alerte.get("id_versement"))
    return "", "", "", ""

def _alerte_sans_echeance_a_plafonner(message: str, type_signal: str) -> bool:
    """Documentation retirée de la version publique."""
    if type_signal == "dpe":
        correspondance = _RE_DPE_CLASSE.match(message)
        return bool(correspondance) and correspondance.group(1) not in DPE_CLASSES_URGENTES
    return type_signal == "rapprochement_bancaire"

def _actions_depuis_alertes(id_societe: Optional[str], indexes: Dict[str, Dict[str, Dict[str, Any]]]) -> List[Dict[str, Any]]:
    actions = []
    for alerte in get_toutes_alertes(id_societe=id_societe) or []:
        module = _module_depuis_alerte(alerte)
        priorite = _priorite_depuis_severite(_safe_str(alerte.get("severite")))
        date_echeance = _safe_str(alerte.get("date_echeance"))
        annee_action = int(date_echeance[:4]) if date_echeance[:4].isdigit() else None
        mode_action = "controle" if module == "gestion_deleguee" else "operation"
        message_alerte = _safe_str(alerte.get("message"))
        type_signal = _safe_str(alerte.get("type_signal"))
        groupe, groupe_entite, element, element_id = _regroupement_alerte(alerte, message_alerte, type_signal)
        if not groupe and _alerte_sans_echeance_a_plafonner(message_alerte, type_signal):
            priorite = "P2"
        if groupe:
            priorite = "P2"
        confiance_detail = (
            "Signal de gestion deleguee : verifier CRG, versement gestionnaire ou quittance importee, sans impaye locataire."
            if module == "gestion_deleguee"
            else "Alerte calculee depuis les controles applicatifs existants."
        )
        actions.append(
            _creer_action(
                source="alertes",
                module=module,
                priorite=priorite,
                statut=_statut_depuis_priorite(priorite),
                titre=message_alerte or "Alerte a traiter",
                entite_label=_safe_str(alerte.get("entite")),
                lien=_safe_str(alerte.get("lien")),
                date_echeance=date_echeance,
                annee=annee_action,
                confiance="haute",
                confiance_detail=confiance_detail,
                mode_action=mode_action,
                groupe=groupe,
                groupe_entite=groupe_entite,
                element=element,
                element_id=element_id,
                indexes=indexes,

                id_societe=_safe_str(alerte.get("id_societe")) or (id_societe or ""),
                id_bien=_safe_str(alerte.get("id_bien")),
                id_locataire=_safe_str(alerte.get("id_locataire")),
            )
        )
        if type_signal:

            actions[-1]["type_signal_declare"] = type_signal

            actions[-1]["categorie_declaree"] = _safe_str(alerte.get("categorie"))
    return actions

def _lien_saisie_guidee(action: Dict[str, Any], params: Dict[str, Any], annee: int) -> str:
    titre = _cle_metier(action.get("libelle"))
    if "amortissement" in titre:
        return _lien_avec_params(
            "/fiscal",
            {"id_societe": params.get("id_societe") or "", "annee": annee},
        )
    if params.get("id_bien"):
        return _lien_avec_params(f"/biens/{params.get('id_bien')}/modifier", params)
    if params.get("id_societe"):
        return _lien_avec_params(f"/societes/{params.get('id_societe')}/modifier", params)
    if params.get("id_locataire"):
        return _lien_avec_params(f"/locataires/{params.get('id_locataire')}/modifier", params)
    return _lien_avec_params("/parametres/saisie-guidee", params)

def _actions_depuis_saisie_guidee(indexes: Dict[str, Dict[str, Dict[str, Any]]], annee: int) -> List[Dict[str, Any]]:
    actions = []
    try:
        with get_db_context() as conn:
            parcours = construire_parcours_saisie(conn)
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/a_traiter.py:_actions_depuis_saisie_guidee) — dette 12d", exc_info=True)
        return actions

    for action in parcours.get("actions_enrichies", []) or []:
        priorite = _safe_str(action.get("priorite")) or "P2"
        if priorite not in PRIORITE_ORDRE:
            priorite = "P2"
        statut = _safe_str(action.get("statut_saisie")) or _statut_depuis_priorite(priorite)

        priorite = "P2"
        params = dict(action.get("params") or {})
        endpoint = _safe_str(action.get("endpoint"))
        actions.append(
            _creer_action(
                source="saisie_guidee",
                module="bascule",
                priorite=priorite,
                statut=statut if statut in STATUT_LABELS else _statut_depuis_priorite(priorite),
                titre=_safe_str(action.get("libelle")) or "Action de bascule a traiter",
                detail=_safe_str(action.get("memo")),
                entite_label=_safe_str(action.get("contexte")),
                lien="" if endpoint else _lien_saisie_guidee(action, params, annee),
                endpoint=endpoint,
                params=params,
                annee=annee,
                confiance="haute",
                confiance_detail="Action issue du parcours de saisie guidee, derive du controle de bascule.",

                dedupe_key="saisie|{}|{}|{}|{}".format(
                    _cle_metier(action.get("libelle")),
                    _safe_str(params.get("id_societe")),
                    _safe_str(params.get("id_bien") or params.get("focus_bien")),
                    _safe_str(params.get("id_locataire")),
                ),
                indexes=indexes,
            )
        )
    return actions

def _lien_avec_params(base_lien: str, params: Optional[Dict[str, Any]] = None) -> str:
    params = params or {}
    payload = {}
    for cle, valeur in params.items():
        txt = _safe_str(valeur)
        if txt:
            payload[cle] = txt
    if not payload:
        return base_lien
    separateur = "&" if "?" in base_lien else "?"
    return f"{base_lien}{separateur}{urlencode(payload)}"

def _actions_depuis_comptabilite(
    id_societe: Optional[str],
    annee: int,
    indexes: Dict[str, Dict[str, Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    actions = []
    try:
        loyers = loyers_non_encaisses(id_societe=id_societe, annee=annee) or []
        flux = flux_non_rapproches(id_societe=id_societe, annee=annee) or []
        reguls = regul_sans_justificatif(id_societe=id_societe, annee=annee) or []
        tiers = paiements_tiers_sans_document(id_societe=id_societe, annee=annee) or []
        ecarts = ecarts_de_montant(id_societe=id_societe, annee=annee) or []
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/a_traiter.py:_actions_depuis_comptabilite) — dette 12d", exc_info=True)
        return [
            _creer_action(
                source="comptabilite",
                module="comptabilite",
                priorite="P1",
                statut="a_verifier",
                titre="Alertes comptables indisponibles",
                detail="Le calcul des controles comptables doit etre relance depuis l'ecran Comptabilite.",
                lien=_lien_avec_params(
                    "/comptabilite/alertes",
                    {"id_societe": id_societe or "", "annee": annee},
                ),
                annee=annee,
                confiance="moyenne",
                confiance_detail="Controle comptable indisponible : verification manuelle requise.",
                indexes=indexes,
                id_societe=id_societe or "",
            )
        ]

    for item in loyers:
        if _est_bien_delegue(indexes, item.get("id_bien")):
            continue
        retard = int(item.get("jours_retard") or 0)
        priorite = "P0" if retard > 60 else "P1"
        id_locataire = item.get("id_locataire") or ""
        lien_relance = f"/relances/{id_locataire}" if id_locataire else "/relances"
        actions.append(
            _creer_action(
                source="comptabilite",
                module="comptabilite",
                priorite=priorite,
                statut=_statut_depuis_priorite(priorite),
                titre=f"Loyer non encaisse - {item.get('locataire') or 'locataire'}",
                detail=(
                    f"{item.get('mois_facturation') or ''} - ecart "
                    f"{_format_euros(item.get('ecart_centimes'))} - retard {retard}j"
                ),
                lien=lien_relance,
                annee=annee,
                confiance="haute",
                confiance_detail="Ecart calcule depuis les flux financiers attendus et encaisses.",
                dedupe_key=f"compta|loyer|{item.get('id_flux') or id_locataire}|{annee}",
                indexes=indexes,
                id_societe=item.get("id_societe") or "",
                id_bien=item.get("id_bien") or "",
                id_locataire=id_locataire,
            )
        )

    for item in flux:
        if _est_bien_delegue(indexes, item.get("id_bien")):
            continue
        lien_flux = _lien_avec_params(
            f"/rapprochement/flux_loyer_attendu/{item.get('id_flux')}",
            {
                "id_societe": item.get("id_societe") or "",
                "id_bien": item.get("id_bien") or "",
                "id_locataire": item.get("id_locataire") or "",
                "annee": annee,
            },
        )
        actions.append(
            _creer_action(
                source="comptabilite",
                module="comptabilite",

                priorite="P2",
                statut="a_verifier",
                groupe="flux_non_rapproche",
                groupe_entite=f"locataire:{item.get('id_locataire') or item.get('id_flux') or ''}",
                element=_safe_str(item.get("mois_facturation")),
                element_id=_safe_str(item.get("id_flux")),
                titre=f"Flux encaisse non rapproche - {item.get('locataire') or item.get('id_flux') or 'flux'}",
                detail=f"{item.get('mois_facturation') or ''} - {_format_euros(item.get('montant_centimes'))}",
                lien=lien_flux,
                annee=annee,
                confiance="moyenne",
                confiance_detail="Controle de rapprochement en lecture seule, sans correction automatique.",
                dedupe_key=f"compta|flux_non_rapproche|{item.get('id_flux') or ''}|{annee}",
                indexes=indexes,
                id_societe=item.get("id_societe") or "",
                id_bien=item.get("id_bien") or "",
                id_locataire=item.get("id_locataire") or "",
            )
        )

    for item in reguls:
        lien_regularisation = _lien_avec_params(
            "/regularisation",
            {
                "annee": item.get("annee") or annee,
                "q": item.get("id_locataire") or "",
            },
        )
        actions.append(
            _creer_action(
                source="comptabilite",
                module="comptabilite",
                priorite="P1",
                statut="a_verifier",
                titre=f"Regularisation sans decompte - {item.get('locataire') or item.get('id_reg') or 'regularisation'}",
                detail=f"Annee {item.get('annee') or annee} - ecart {_format_euros(item.get('ecart_centimes'))}",
                lien=lien_regularisation,
                annee=int(item.get("annee") or annee),
                confiance="moyenne",
                confiance_detail="Controle documentaire de regularisation, a verifier avant toute action.",
                dedupe_key=f"compta|regul_sans_decompte|{item.get('id_reg') or ''}|{item.get('annee') or annee}",
                indexes=indexes,
                id_societe=item.get("id_societe") or "",
                id_bien=item.get("id_bien") or "",
                id_locataire=item.get("id_locataire") or "",
            )
        )

    for item in tiers:
        type_paiement = _safe_str(item.get("type_paiement"))
        est_versement_gestionnaire = type_paiement == "versement_gestionnaire"
        est_depense_a_categoriser = type_paiement == "depense_a_categoriser"
        lien_documents = _lien_avec_params(
            "/depenses" if est_depense_a_categoriser else "/documents",
            {"societe": item.get("id_societe") or ""} if est_depense_a_categoriser else {"entite": item.get("id_societe") or ""},
        )
        lien_tiers = (
            f"/gestion-deleguee/versement/{item.get('id_paiement')}/modifier"
            if est_versement_gestionnaire and item.get("id_paiement")
            else lien_documents
        )

        priorite_tiers = "P2"
        if est_versement_gestionnaire:
            groupe_tiers = "versement_sans_crg"
            entite_tiers = f"bien:{item.get('id_bien') or ''}"
        elif est_depense_a_categoriser:
            groupe_tiers = "depense_a_categoriser"
            entite_tiers = f"{item.get('id_societe') or ''}:{item.get('tiers') or ''}"
        else:
            groupe_tiers = "paiement_sans_piece"
            entite_tiers = f"{item.get('id_societe') or ''}:{item.get('tiers') or ''}"
        titre_tiers = (
            f"Depense a categoriser - {item.get('tiers') or item.get('libelle_type') or 'depense'}"
            if est_depense_a_categoriser
            else f"Versement gestionnaire sans CRG - {item.get('tiers') or item.get('libelle_type') or 'gestionnaire'}"
            if est_versement_gestionnaire
            else f"Paiement tiers sans document - {item.get('tiers') or item.get('libelle_type') or 'tiers'}"
        )
        actions.append(
            _creer_action(
                source="comptabilite",
                module="gestion_deleguee" if est_versement_gestionnaire else "comptabilite",
                priorite=priorite_tiers,
                statut="a_verifier",
                groupe=groupe_tiers,
                groupe_entite=entite_tiers,

                entite_label=_safe_str(item.get("tiers")).strip("—") if groupe_tiers != "versement_sans_crg" else "",
                element=_safe_str(item.get("date")),
                element_id=_safe_str(item.get("id_paiement") or item.get("id_depense")),
                titre=titre_tiers,
                detail=f"{item.get('date') or ''} - {_format_euros(item.get('montant_centimes'))}",
                lien=lien_tiers,
                annee=annee,
                confiance="moyenne",
                confiance_detail=(
                    "Depense a qualifier separement des paiements tiers documentaires."
                    if est_depense_a_categoriser
                    else "Controle delegue : verifier le CRG ou releve de gestion, sans relance locataire."
                    if est_versement_gestionnaire
                    else "Controle croise paiement tiers / justificatif, sans correction automatique."
                ),
                mode_action="controle" if est_versement_gestionnaire else "operation",
                dedupe_key=f"compta|tiers|{type_paiement}|{item.get('id_paiement') or item.get('id_depense') or ''}|{annee}",
                indexes=indexes,
                id_societe=item.get("id_societe") or "",
                id_bien=item.get("id_bien") or "",
            )
        )

    for item in ecarts:
        if item.get("type_origine") == "flux_loyer_attendu" and _est_bien_delegue(indexes, item.get("id_bien")):
            continue
        if id_societe and not item.get("id_societe") and item.get("type_origine") == "document":
            continue
        lien_rapprochements = _lien_avec_params(
            "/comptabilite/rapprochements",
            {
                "id_societe": item.get("id_societe") or "",
                "annee": annee,
            },
        )
        actions.append(
            _creer_action(
                source="comptabilite",
                module="comptabilite",
                priorite="P1",
                statut="a_verifier",
                titre=f"Ecart de montant a verifier - {item.get('type_origine') or 'rapprochement'}",
                detail=f"Ecart {_format_euros(item.get('ecart_centimes'))}",
                lien=lien_rapprochements,
                annee=annee,
                confiance=_confiance_depuis_score(item.get("score_confiance"), "moyenne"),
                confiance_detail="Ecart issu de rapprochements existants, a verifier manuellement.",
                score_confiance=item.get("score_confiance"),
                dedupe_key=f"compta|ecart|{item.get('type_origine') or ''}|{item.get('id_origine') or item.get('id_rapprochement') or ''}|{annee}",
                indexes=indexes,
                id_societe=item.get("id_societe") or "",
                id_bien=item.get("id_bien") or "",
                id_locataire=item.get("id_locataire") or "",
            )
        )
    return actions

def _actions_depuis_pre_comptabilite(
    id_societe: Optional[str],
    annee: int,
    indexes: Dict[str, Dict[str, Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    actions = []
    societes_cibles = [id_societe] if id_societe else sorted(indexes.get("societes", {}).keys())
    for id_societe_cible in [s for s in societes_cibles if s]:
        lien_cockpit = _lien_avec_params(
            f"/comptabilite/cockpit/{id_societe_cible}",
            {"annee": annee},
        )
        try:
            cockpit = construire_cockpit_entite(id_societe_cible, annee)
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Contrôles avant clôture illisibles (services/a_traiter.py:_actions_depuis_pre_comptabilite)", exc_info=True)

            actions.append(_creer_action(
                source="pre_comptabilite", module="pre_comptabilite", priorite="P1", statut="a_verifier",
                titre="Contrôles avant clôture indisponibles",
                detail="Ces contrôles n'ont pas pu être calculés pour cette société : « À faire » est donc incomplet.",
                lien=lien_cockpit, annee=annee, confiance="controle",
                confiance_detail="Si l'erreur revient, prévenez la personne qui a installé le logiciel.",
                dedupe_key=f"p6|panne|{id_societe_cible}|{annee}", indexes=indexes, id_societe=id_societe_cible,
            ))
            continue
        actions_cockpit = cockpit.get("actions") or []
        for item in actions_cockpit:
            statut_p6 = _safe_str(item.get("statut"))
            titre = _safe_str(item.get("titre"))
            if not titre or statut_p6 == "pret":
                continue
            if titre in {"Flux encaisses non rapproches", "Regularisations a rapprocher"}:
                continue

            a_traiter_p6 = statut_p6 in {"manquant", "a_arbitrer"}
            priorite = "P2"
            actions.append(
                _creer_action(
                    source="pre_comptabilite",
                    module="pre_comptabilite",
                    priorite=priorite,
                    statut="a_verifier" if a_traiter_p6 else "information",
                    titre=titre,
                    detail=(
                        f"{_safe_str(item.get('detail'))} "
                        "Controle P6 lecture seule : aucune execution depuis cette file."
                    ).strip(),
                    lien=lien_cockpit,
                    annee=annee,
                    confiance="controle",
                    confiance_detail="Signal P6 expose pour controle/sandbox uniquement.",
                    mode_action="controle_sandbox",
                    dedupe_key=f"p6|cockpit|{id_societe_cible}|{annee}|{_cle_metier(titre)}",
                    indexes=indexes,
                    id_societe=id_societe_cible,
                )
            )

        docs_sans_mouvement = cockpit.get("documents_sans_mouvement") or []
        if docs_sans_mouvement:
            actions.append(
                _creer_action(
                    source="pre_comptabilite",
                    module="documents" if "documents" in MODULES_A_TRAITER else "pre_comptabilite",
                    priorite="P2",
                    statut="information",
                    titre="Justificatifs avec montant sans mouvement rapproche",
                    detail=(
                        f"{len(docs_sans_mouvement)} document(s) a rapprocher ou confirmer "
                        "dans le cockpit P6 lecture seule."
                    ),
                    lien=lien_cockpit,
                    annee=annee,
                    confiance="controle",
                    confiance_detail="Signal documentaire P6 : controle/sandbox, sans ecriture.",
                    mode_action="controle_sandbox",
                    dedupe_key=f"p6|documents_sans_mouvement|{id_societe_cible}|{annee}",
                    indexes=indexes,
                    id_societe=id_societe_cible,
                )
            )
    return actions

def trier_actions(actions: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    return sorted(
        actions,
        key=lambda a: (
            PRIORITE_ORDRE.get(a.get("priorite"), 9),
            STATUT_ORDRE.get(a.get("statut"), 9),
            a.get("date_echeance") or "9999-12-31",
            a.get("module_label") or "",
            a.get("titre") or "",
        ),
    )

def filtrer_actions(
    actions: Iterable[Dict[str, Any]],
    *,
    id_societe: str = "",
    id_bien: str = "",
    module: str = "",
    priorite: str = "",
    statut: str = "",
    mode_gestion: str = "",
    annee: str = "",
) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    result = []
    annee = _safe_str(annee)
    for action in actions:
        if id_societe and action.get("id_societe") and action.get("id_societe") != id_societe:
            continue
        if id_bien and action.get("id_bien") != id_bien:
            continue
        if module and action.get("module") != module:
            continue
        if priorite == PRIORITE_PRESET_P0P1 and action.get("priorite") not in {"P0", "P1"}:
            continue
        if priorite and priorite != PRIORITE_PRESET_P0P1 and action.get("priorite") != priorite:
            continue
        if statut and action.get("statut") != statut:
            continue
        if mode_gestion and action.get("mode_gestion") != mode_gestion:
            continue
        if annee and action.get("annee") and _safe_str(action.get("annee")) != annee:
            continue
        result.append(action)
    return trier_actions(result)

def _construire_presets_a_traiter(
    *,
    id_societe: str,
    id_bien: str,
    annee: int,
    module: str,
    priorite: str,
    statut: str,
    mode_gestion: str,
) -> List[Dict[str, Any]]:
    base_params = {
        "id_societe": id_societe,
        "id_bien": id_bien,
        "annee": annee,
    }
    return [
        {
            "id": preset["id"],
            "label": preset["label"],
            "params": {
                **base_params,
                "module": preset["filtres"].get("module", ""),
                "priorite": preset["filtres"].get("priorite", ""),
                "statut": "",
                "mode_gestion": preset["filtres"].get("mode_gestion", ""),
            },
            "actif": (
                module == preset["filtres"].get("module", "")
                and priorite == preset["filtres"].get("priorite", "")
                and mode_gestion == preset["filtres"].get("mode_gestion", "")
                and not statut
            ),
        }
        for preset in PRESETS_A_TRAITER
    ]

def _fusionner_action(base: Dict[str, Any], doublon: Dict[str, Any]) -> Dict[str, Any]:
    sources = list(base.get("sources") or [base.get("source")])
    for source in doublon.get("sources") or [doublon.get("source")]:
        if source and source not in sources:
            sources.append(source)
    base["sources"] = sources
    base["source"] = " + ".join(sources)
    base["source_label"] = " + ".join(SOURCE_LABELS.get(s, s) for s in sources)

    if PRIORITE_ORDRE.get(doublon.get("priorite"), 9) < PRIORITE_ORDRE.get(base.get("priorite"), 9):
        base["priorite"] = doublon.get("priorite")
        base["priorite_label"] = PRIORITE_LABELS.get(base["priorite"], base["priorite"])
    if STATUT_ORDRE.get(doublon.get("statut"), 9) < STATUT_ORDRE.get(base.get("statut"), 9):
        base["statut"] = doublon.get("statut")
        base["statut_label"] = STATUT_LABELS.get(base["statut"], base["statut"])
    if CONFIANCE_ORDRE.get(doublon.get("confiance"), 9) < CONFIANCE_ORDRE.get(base.get("confiance"), 9):
        base["confiance"] = doublon.get("confiance")
        base["confiance_label"] = CONFIANCE_LABELS.get(base["confiance"], base["confiance"])
        base["confiance_detail"] = doublon.get("confiance_detail") or base.get("confiance_detail", "")
        base["score_confiance"] = doublon.get("score_confiance", base.get("score_confiance"))

    if not base.get("lien") and doublon.get("lien"):
        base["lien"] = doublon.get("lien")
    if not base.get("endpoint") and doublon.get("endpoint"):
        base["endpoint"] = doublon.get("endpoint")
        base["params"] = doublon.get("params") or {}
    if not base.get("date_echeance") and doublon.get("date_echeance"):
        base["date_echeance"] = doublon.get("date_echeance")
    if not base.get("annee") and doublon.get("annee"):
        base["annee"] = doublon.get("annee")

    details = []
    for detail in (base.get("detail"), doublon.get("detail")):
        detail = _safe_str(detail)
        if detail and detail not in details:
            details.append(detail)
    base["detail"] = " | ".join(details[:2])
    return base

def dedoublonner_actions(actions: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    par_cle: Dict[str, Dict[str, Any]] = {}
    for action in trier_actions(actions):
        key = action.get("dedupe_key") or "|".join(
            [
                _cle_metier(action.get("module")),
                _cle_metier(action.get("titre")),
                _safe_str(action.get("id_societe")),
                _safe_str(action.get("id_bien")),
                _safe_str(action.get("id_locataire")),
            ]
        )
        if key in par_cle:
            par_cle[key] = _fusionner_action(par_cle[key], action)
            continue
        par_cle[key] = dict(action)
    return trier_actions(par_cle.values())

def filtrer_actions_par_mode_suivi(actions: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    result = []
    for action in actions:
        if action_pertinente_pour_mode_suivi(
            action.get("mode_suivi") or "suivi_complet",
            source=_safe_str(action.get("source")),
            module=_safe_str(action.get("module")),
            titre=_safe_str(action.get("titre")),
            detail=_safe_str(action.get("detail")),
            type_signal_declare=_safe_str(action.get("type_signal_declare")),
            categorie_declaree=_safe_str(action.get("categorie_declaree")),
        ):
            result.append(action)
    return result

def regrouper_pieces_sans_echeance(
    actions: Iterable[Dict[str, Any]],
    annee: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    passantes: List[Dict[str, Any]] = []
    groupes: Dict[tuple, List[Dict[str, Any]]] = {}
    for action in actions:
        famille = _safe_str(action.get("groupe"))
        if famille not in FAMILLES_PIECES_SANS_ECHEANCE:
            passantes.append(action)
            continue
        annee_groupe = action.get("annee") or annee or ""
        cle = (famille, _safe_str(action.get("groupe_entite")), _safe_str(annee_groupe))
        groupes.setdefault(cle, []).append(action)

    for (famille, entite_cle, annee_txt), membres in groupes.items():
        membres = trier_actions(membres)
        elements: Dict[str, Dict[str, Any]] = {}
        sans_id = 0
        for membre in membres:
            identifiant = _safe_str(membre.get("element_id"))
            if not identifiant:
                sans_id += 1
                identifiant = f"#{sans_id}"
            elements.setdefault(identifiant, membre)
        nb = len(elements)
        premier = dict(membres[0])
        singulier, pluriel = FAMILLES_PIECES_SANS_ECHEANCE[famille]
        libelles = [_safe_str(m.get("element")) for m in elements.values() if _safe_str(m.get("element"))]
        entite_label = _safe_str(premier.get("entite_label")) or _safe_str(
            premier.get("locataire_label") or premier.get("bien_label") or premier.get("nom_societe")
        )
        titre = f"{nb} {singulier if nb == 1 else pluriel}" + (f" - {entite_label}" if entite_label else "")
        detail = ", ".join(libelles[:NB_ELEMENTS_DETAIL]) + (" ..." if len(libelles) > NB_ELEMENTS_DETAIL else "")
        dedupe = f"groupe|{famille}|{entite_cle}|{annee_txt}"
        sources = list(premier.get("sources") or [premier.get("source")])
        for membre in membres[1:]:
            for source in membre.get("sources") or [membre.get("source")]:
                if source and source not in sources:
                    sources.append(source)
        ids_bien = {_safe_str(m.get("id_bien")) for m in membres}
        premier.update(
            {
                "id": _action_id(dedupe),
                "dedupe_key": dedupe,
                "priorite": "P2",
                "priorite_label": PRIORITE_LABELS["P2"],
                "statut": "information",
                "statut_label": STATUT_LABELS["information"],
                "titre": titre,
                "detail": detail,
                "date_echeance": "",
                "annee": int(annee_txt) if annee_txt.isdigit() else premier.get("annee"),
                "nb_elements": nb,
                "sources": sources,
                "source": " + ".join(sources),
                "source_label": " + ".join(SOURCE_LABELS.get(src, src) for src in sources),
                "id_bien": premier.get("id_bien") if len(ids_bien) == 1 else "",
            }
        )
        passantes.append(premier)
    return passantes

def regrouper_actions(actions: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    actions_liste = list(actions)
    par_priorite = Counter(a.get("priorite") or "P2" for a in actions_liste)
    par_module = Counter(a.get("module") or "autre" for a in actions_liste)
    par_statut = Counter(a.get("statut") or "information" for a in actions_liste)
    return {
        "total": len(actions_liste),
        "par_priorite": dict(par_priorite),
        "par_module": dict(par_module),
        "par_statut": dict(par_statut),

        "nb_elements": sum(int(a.get("nb_elements") or 1) for a in actions_liste),
        "nb_p0": par_priorite.get("P0", 0),
        "nb_p1": par_priorite.get("P1", 0),
        "nb_p2": par_priorite.get("P2", 0),
    }

def grouper_actions_par_noeud(actions: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    par_bien: Dict[str, List[Dict[str, Any]]] = {}
    par_societe: Dict[str, List[Dict[str, Any]]] = {}
    non_localisables: List[Dict[str, Any]] = []
    for action in actions or []:
        id_bien = _safe_str(action.get("id_bien"))
        id_societe = _safe_str(action.get("id_societe"))
        if id_bien:
            par_bien.setdefault(id_bien, []).append(action)
        elif id_societe:
            par_societe.setdefault(id_societe, []).append(action)
        else:
            non_localisables.append(action)
    return {
        "par_bien": par_bien,
        "par_societe": par_societe,
        "non_localisables": non_localisables,
    }

def couleur_pastille(actions: Iterable[Dict[str, Any]]) -> Optional[str]:
    """Documentation retirée de la version publique."""
    actions = list(actions or [])
    if not actions:
        return None
    if any(a.get("priorite") == "P0" for a in actions):
        return "rouge"
    return "orange"

def construire_actions_a_traiter(id_societe: Optional[str] = None, annee: Optional[int] = None) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    annee = max(int(annee or datetime.now().year), annee_plancher())
    if not has_request_context() or request.method != 'GET':
        return _calculer_actions_a_traiter(id_societe, annee)
    calculees = request.environ.setdefault('gestion_locative.actions_a_traiter', {})
    if (id_societe, annee) not in calculees:
        calculees[(id_societe, annee)] = _calculer_actions_a_traiter(id_societe, annee)
    return deepcopy(calculees[(id_societe, annee)])

def _calculer_actions_a_traiter(id_societe: Optional[str], annee: int) -> List[Dict[str, Any]]:
    indexes = _index_entites()
    actions = []
    actions.extend(_actions_depuis_alertes(id_societe, indexes))
    actions.extend(_actions_depuis_saisie_guidee(indexes, annee))
    actions.extend(_actions_depuis_comptabilite(id_societe, annee, indexes))
    actions.extend(_actions_depuis_pre_comptabilite(id_societe, annee, indexes))

    actions = filtrer_actions_par_mode_suivi(actions)
    actions = regrouper_pieces_sans_echeance(actions, annee)
    return dedoublonner_actions(actions)

def construire_vue_a_traiter(
    *,
    id_societe: str = "",
    id_bien: str = "",
    module: str = "",
    priorite: str = "",
    statut: str = "",
    mode_gestion: str = "",
    annee: Optional[int] = None,
) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    id_societe = _safe_str(id_societe)
    id_bien = _safe_str(id_bien)
    module = _safe_str(module)
    priorite = _safe_str(priorite)
    statut = _safe_str(statut)
    mode_gestion = _safe_str(mode_gestion)
    if module and module not in MODULES_A_TRAITER:
        module = ""
    if priorite and priorite not in PRIORITE_ORDRE and priorite != PRIORITE_PRESET_P0P1:
        priorite = ""
    if statut and statut not in STATUT_LABELS:
        statut = ""
    if mode_gestion and mode_gestion not in MODES_GESTION_LABELS:
        mode_gestion = ""

    annee = max(int(annee or datetime.now().year), annee_plancher())
    toutes = construire_actions_a_traiter(id_societe=id_societe or None, annee=annee)
    actions = filtrer_actions(
        toutes,
        id_societe=id_societe,
        id_bien=id_bien,
        module=module,
        priorite=priorite,
        statut=statut,
        mode_gestion=mode_gestion,
        annee=_safe_str(annee),
    )
    modules_presents = sorted(
        {a["module"] for a in toutes if a.get("module")},
        key=lambda cle: MODULES_A_TRAITER.get(cle, {}).get("label", cle),
    )
    return {
        "actions": actions,
        "regroupements": regrouper_actions(actions),
        "regroupements_globaux": regrouper_actions(toutes),
        "filtres": {
            "id_societe": id_societe,
            "id_bien": id_bien,
            "module": module,
            "priorite": priorite,
            "statut": statut,
            "mode_gestion": mode_gestion,
            "annee": annee,
        },
        "societes": get_societes() or [],
        "biens": get_biens(id_societe=id_societe or None) or [],
        "modules": [(cle, MODULES_A_TRAITER[cle]) for cle in modules_presents],
        "priorites": [(cle, PRIORITE_LABELS[cle]) for cle in ("P0", "P1", "P2")],
        "statuts": [(cle, STATUT_LABELS[cle]) for cle in STATUT_LABELS],
        "presets": _construire_presets_a_traiter(
            id_societe=id_societe,
            id_bien=id_bien,
            annee=annee,
            module=module,
            priorite=priorite,
            statut=statut,
            mode_gestion=mode_gestion,
        ),
    }
