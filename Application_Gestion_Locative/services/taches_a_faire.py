"""Documentation retirée de la version publique."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from db.alertes import _label_humain_type_niveau3, get_baux_expirants, get_echeancier_documentaire
from db.core import mode_suivi_effectif
from db.entites import get_biens, get_societes
from db.loyers import get_echeances
from services.a_traiter import (
    MODULES_A_TRAITER,
    PRIORITE_LABELS,
    PRIORITE_ORDRE,
    STATUT_LABELS,
    _index_entites,
    construire_actions_a_traiter,
)
from services.controle_bascule import alerte_pertinente_pour_mode_suivi

SEUIL_CETTE_SEMAINE_JOURS = 7

SEUIL_PLUS_TARD_JOURS = 365

URGENCE_AUJOURDHUI = "aujourdhui"
URGENCE_SEMAINE = "semaine"
URGENCE_PLUS_TARD = "plus_tard"

URGENCE_LABELS = {
    URGENCE_AUJOURDHUI: "Aujourd'hui / en retard",
    URGENCE_SEMAINE: "Cette semaine",
    URGENCE_PLUS_TARD: "Plus tard",
}
URGENCE_ORDRE = {URGENCE_AUJOURDHUI: 0, URGENCE_SEMAINE: 1, URGENCE_PLUS_TARD: 2}

TYPE_LABELS = {
    "action_a_traiter": "Action a traiter",
    "bail_expirant": "Bail qui expire",
    "echeance_flux": "Loyer en attente",
    "echeance_document": "Document a renouveler",
    "echeance_travaux": "Travaux planifies",
    "document_echeancier": "Document a perimer",
}

def _safe_str(value: Any) -> str:
    return str(value or "").strip()

def _cle_metier(value: Any) -> str:
    texte = unicodedata.normalize("NFD", _safe_str(value))
    texte = texte.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", texte).strip()

def _tache_id(*parts: Any) -> str:
    raw = "|".join(_safe_str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:14]

def _jours_restants(date_echeance: str, aujourdhui: date) -> Optional[int]:
    """Documentation retirée de la version publique."""
    iso = _safe_str(date_echeance)[:10]
    if re.fullmatch(r"\d{4}-\d{2}", iso):
        iso += "-01"
    if not iso:
        return None
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return None
    return (d - aujourdhui).days

def _urgence_depuis_jours(jours: Optional[int], deja_urgent: bool = False) -> str:
    """Documentation retirée de la version publique."""
    if deja_urgent:
        return URGENCE_AUJOURDHUI
    if jours is None:
        return URGENCE_AUJOURDHUI
    if jours <= 0:
        return URGENCE_AUJOURDHUI
    if jours <= SEUIL_CETTE_SEMAINE_JOURS:
        return URGENCE_SEMAINE
    return URGENCE_PLUS_TARD

def _urgence_depuis_priorite(priorite: str, date_echeance: str, aujourdhui: date) -> str:
    """Documentation retirée de la version publique."""
    jours = _jours_restants(date_echeance, aujourdhui)
    if priorite == "P0":
        return URGENCE_AUJOURDHUI
    if jours is not None:
        return _urgence_depuis_jours(jours)
    if priorite == "P1":
        return URGENCE_SEMAINE
    return URGENCE_PLUS_TARD

def _cle_dedup_action(action: Dict[str, Any], date_echeance: str) -> str:
    """Documentation retirée de la version publique."""
    source = _safe_str(action.get("source"))
    module = _safe_str(action.get("module"))
    id_locataire = _safe_str(action.get("id_locataire"))
    if source == "alertes" and module == "baux" and id_locataire and date_echeance:

        return "|".join(["bail", id_locataire, date_echeance])
    if source == "alertes" and module == "loyers" and id_locataire and date_echeance:

        return "|".join(["echeance", "flux", id_locataire, date_echeance])
    return "|".join(
        [
            "action",
            _cle_metier(module),
            _cle_metier(action.get("titre")),
            _safe_str(action.get("id_societe")),
            _safe_str(action.get("id_bien")),
            id_locataire,
        ]
    )

def _tache_depuis_action(action: Dict[str, Any], aujourdhui: date) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    date_echeance = _safe_str(action.get("date_echeance"))
    urgence = _urgence_depuis_priorite(_safe_str(action.get("priorite")), date_echeance, aujourdhui)
    dedupe = _cle_dedup_action(action, date_echeance)
    return {
        "id": _tache_id(dedupe),
        "dedupe_key": dedupe,
        "type_evenement": "action_a_traiter",
        "type_label": TYPE_LABELS["action_a_traiter"],
        "urgence": urgence,
        "urgence_label": URGENCE_LABELS[urgence],
        "categorie": _safe_str(action.get("module")) or "autre",
        "categorie_label": action.get("module_label") or action.get("module") or "Autre",
        "categorie_icone": action.get("module_icone") or "bi-tag",
        "message": action.get("titre") or "Action a traiter",
        "detail": action.get("detail") or "",
        "entite": action.get("entite_label") or "",
        "id_societe": action.get("id_societe") or "",
        "id_bien": action.get("id_bien") or "",
        "id_locataire": action.get("id_locataire") or "",
        "lien_action": action.get("lien") or "",
        "endpoint": action.get("endpoint") or "",
        "params": action.get("params") or {},
        "date_echeance": date_echeance,
        "annee": action.get("annee"),
        "priorite": action.get("priorite") or "P2",
        "priorite_label": action.get("priorite_label") or action.get("priorite") or "",
        "statut": action.get("statut") or "information",
        "statut_label": action.get("statut_label") or "",
        "confiance": action.get("confiance") or "moyenne",
        "confiance_label": action.get("confiance_label") or "",
        "confiance_detail": action.get("confiance_detail") or "",
        "mode_gestion": action.get("mode_gestion") or "",
        "mode_gestion_label": action.get("mode_gestion_label") or "",
        "mode_gestion_detail": action.get("mode_gestion_detail") or "",
        "mode_action": action.get("mode_action") or "operation",
        "mode_action_label": action.get("mode_action_label") or "",
        "source_origine": action.get("source_label") or action.get("source") or "a_traiter",
    }

def _tache_bail_expirant(bail: Dict[str, Any], aujourdhui: date, indexes: Dict[str, Any]) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    id_locataire = _safe_str(bail.get("id_locataire"))
    date_echeance = _safe_str(bail.get("date_expiration_bail"))
    jours = bail.get("jours_restants")
    if jours is None:
        jours = _jours_restants(date_echeance, aujourdhui)
    urgence = _urgence_depuis_jours(jours)
    loc = indexes.get("locataires", {}).get(id_locataire) or {}
    id_bien = _safe_str(loc.get("id_bien_affecte"))
    id_societe = _safe_str(loc.get("id_societe"))
    dedupe = "|".join(["bail", id_locataire, date_echeance])
    return {
        "id": _tache_id(dedupe),
        "dedupe_key": dedupe,
        "type_evenement": "bail_expirant",
        "type_label": TYPE_LABELS["bail_expirant"],
        "urgence": urgence,
        "urgence_label": URGENCE_LABELS[urgence],
        "categorie": "baux",
        "categorie_label": MODULES_A_TRAITER.get("baux", {}).get("label", "Baux"),
        "categorie_icone": MODULES_A_TRAITER.get("baux", {}).get("icone", "bi-file-earmark-text"),
        "message": f"Bail expire le {date_echeance[:10] or '?'} — {bail.get('identite_complete', '?')}",
        "detail": bail.get("adresse_complete") or "",
        "entite": bail.get("identite_complete") or "",
        "id_societe": id_societe,
        "id_bien": id_bien,
        "id_locataire": id_locataire,
        "lien_action": f"/locataires/{id_locataire}/modifier" if id_locataire else "/locataires",
        "endpoint": "",
        "params": {},
        "date_echeance": date_echeance,
        "annee": int(date_echeance[:4]) if date_echeance[:4].isdigit() else None,
        "priorite": "P0" if urgence == URGENCE_AUJOURDHUI else ("P1" if urgence == URGENCE_SEMAINE else "P2"),
        "priorite_label": "",
        "statut": "a_verifier",
        "statut_label": STATUT_LABELS.get("a_verifier", "A verifier"),
        "confiance": "haute",
        "confiance_label": "Confiance haute",
        "confiance_detail": "Echeance calculee directement depuis la date de fin de bail du locataire actif.",
        "mode_gestion": "",
        "mode_gestion_label": "",
        "mode_gestion_detail": "",
        "mode_action": "operation",
        "mode_action_label": "Action",
        "source_origine": "get_baux_expirants",

        "action_desactiver_url": (
            f"/alertes/bail/{id_locataire}/desactiver" if id_locataire else ""
        ),
    }

_ROUTE_LIEN_ECHEANCE = {
    "flux": lambda item: f"/relances/{item.get('id_ref')}" if item.get("id_ref") else "/relances",
    "bail": lambda item: f"/locataires/{item.get('id_ref')}/modifier" if item.get("id_ref") else "/alertes/bail",
    "document": lambda item: "/documents",
    "travaux": lambda item: "/travaux",
}
_TYPE_EVENEMENT_ECHEANCE = {
    "flux": "echeance_flux",
    "bail": "bail_expirant",
    "document": "echeance_document",
    "travaux": "echeance_travaux",
}
_CATEGORIE_ECHEANCE = {
    "flux": "loyers",
    "bail": "baux",
    "document": "documents",
    "travaux": "travaux",
}

def _tache_depuis_echeance(item: Dict[str, Any], aujourdhui: date) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    type_ech = _safe_str(item.get("type_echeance"))
    date_echeance = _safe_str(item.get("date_echeance"))
    jours = _jours_restants(date_echeance, aujourdhui)
    urgence = _urgence_depuis_jours(jours)
    categorie = _CATEGORIE_ECHEANCE.get(type_ech, "operations")
    lien_fn = _ROUTE_LIEN_ECHEANCE.get(type_ech)
    lien = lien_fn(item) if lien_fn else "/echeances"

    if type_ech == "bail":
        dedupe = "|".join(["bail", _safe_str(item.get("id_ref")), date_echeance])
    else:
        dedupe = "|".join(["echeance", type_ech, _safe_str(item.get("id_ref")), date_echeance])
    module_meta = MODULES_A_TRAITER.get(categorie, {"label": categorie, "icone": "bi-tag"})
    return {
        "id": _tache_id(dedupe),
        "dedupe_key": dedupe,
        "type_evenement": _TYPE_EVENEMENT_ECHEANCE.get(type_ech, "echeance_" + (type_ech or "autre")),
        "type_label": TYPE_LABELS.get("echeance_" + type_ech, item.get("libelle") or type_ech),
        "urgence": urgence,
        "urgence_label": URGENCE_LABELS[urgence],
        "categorie": categorie,
        "categorie_label": module_meta.get("label", categorie),
        "categorie_icone": module_meta.get("icone", "bi-tag"),
        "message": item.get("libelle") or TYPE_LABELS.get("echeance_" + type_ech, "Echeance"),
        "detail": item.get("sous_libelle") or "",
        "entite": item.get("sous_libelle") or "",
        "id_societe": _safe_str(item.get("id_societe")),
        "id_bien": _safe_str(item.get("id_bien")),
        "id_locataire": _safe_str(item.get("id_ref")) if type_ech in ("flux", "bail") else "",
        "lien_action": lien,
        "endpoint": "",
        "params": {},
        "date_echeance": date_echeance,
        "annee": int(date_echeance[:4]) if date_echeance[:4].isdigit() else None,
        "priorite": "P0" if urgence == URGENCE_AUJOURDHUI else ("P1" if urgence == URGENCE_SEMAINE else "P2"),
        "priorite_label": "",
        "statut": "a_verifier",
        "statut_label": STATUT_LABELS.get("a_verifier", "A verifier"),
        "confiance": "moyenne",
        "confiance_label": "Confiance moyenne",
        "confiance_detail": "Echeance issue de la timeline chronologique existante (flux/bail/document/travaux).",
        "mode_gestion": "",
        "mode_gestion_label": "",
        "mode_gestion_detail": "",
        "mode_action": "operation",
        "mode_action_label": "Action",
        "source_origine": "get_echeances",
        "montant_centimes": item.get("montant"),
    }

def _tache_depuis_document_echeancier(doc: Dict[str, Any], aujourdhui: date) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    date_echeance = _safe_str(doc.get("date_expiration"))
    jours = doc.get("jours_restants")
    if jours is None:
        jours = _jours_restants(date_echeance, aujourdhui)
    urgence = _urgence_depuis_jours(jours)
    id_document = _safe_str(doc.get("id_document"))
    id_entite = _safe_str(doc.get("id_entite"))
    type_entite = _safe_str(doc.get("type_entite"))
    dedupe = "|".join(
        [
            "document",
            _cle_metier(doc.get("type_document")),
            type_entite,
            id_entite or id_document,
            date_echeance,
        ]
    )

    type_document = doc.get("type_document")
    libelle_type = _label_humain_type_niveau3(type_document) if type_document else "Document"
    entite_label = doc.get("adresse_bien") or doc.get("nom_entite") or ""
    return {
        "id": _tache_id(dedupe),
        "dedupe_key": dedupe,
        "type_evenement": "document_echeancier",
        "type_label": TYPE_LABELS["document_echeancier"],
        "urgence": urgence,
        "urgence_label": URGENCE_LABELS[urgence],
        "categorie": "documents",
        "categorie_label": MODULES_A_TRAITER.get("documents", {}).get("label", "Documents"),
        "categorie_icone": MODULES_A_TRAITER.get("documents", {}).get("icone", "bi-folder-check"),
        "message": f"{libelle_type} — echeance {date_echeance[:10] or '?'}",
        "detail": entite_label,
        "entite": entite_label,
        "id_societe": _safe_str(doc.get("id_societe")),
        "id_bien": _safe_str(doc.get("id_bien_resolu")),
        "id_locataire": id_entite if type_entite == "locataire" else "",
        "lien_action": (
            f"/biens/{doc.get('id_bien_resolu')}/modifier" if doc.get("id_bien_resolu") else "/documents"
        ),
        "endpoint": "",
        "params": {},
        "date_echeance": date_echeance,
        "annee": int(date_echeance[:4]) if date_echeance[:4].isdigit() else None,
        "priorite": "P0" if urgence == URGENCE_AUJOURDHUI else ("P1" if urgence == URGENCE_SEMAINE else "P2"),
        "priorite_label": "",
        "statut": "a_verifier",
        "statut_label": STATUT_LABELS.get("a_verifier", "A verifier"),
        "confiance": "haute",
        "confiance_label": "Confiance haute",
        "confiance_detail": "Echeance documentaire calculee depuis la date d'expiration ou d'emission connue.",
        "mode_gestion": "",
        "mode_gestion_label": "",
        "mode_gestion_detail": "",
        "mode_action": "operation",
        "mode_action_label": "Action",
        "source_origine": "get_echeancier_documentaire",
    }

def _fusionner_tache(base: Dict[str, Any], doublon: Dict[str, Any]) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    if URGENCE_ORDRE.get(doublon.get("urgence"), 9) < URGENCE_ORDRE.get(base.get("urgence"), 9):
        base["urgence"] = doublon.get("urgence")
        base["urgence_label"] = URGENCE_LABELS.get(base["urgence"], base["urgence"])
    if PRIORITE_ORDRE.get(doublon.get("priorite"), 9) < PRIORITE_ORDRE.get(base.get("priorite"), 9):
        base["priorite"] = doublon.get("priorite")

    if not base.get("lien_action") and doublon.get("lien_action"):
        base["lien_action"] = doublon.get("lien_action")
    if not base.get("detail") and doublon.get("detail"):
        base["detail"] = doublon.get("detail")
    if not base.get("id_bien") and doublon.get("id_bien"):
        base["id_bien"] = doublon.get("id_bien")
    if not base.get("id_societe") and doublon.get("id_societe"):
        base["id_societe"] = doublon.get("id_societe")
    if not base.get("date_echeance") and doublon.get("date_echeance"):
        base["date_echeance"] = doublon.get("date_echeance")

    if not base.get("action_desactiver_url") and doublon.get("action_desactiver_url"):
        base["action_desactiver_url"] = doublon.get("action_desactiver_url")

    sources = [s.strip() for s in _safe_str(base.get("source_origine")).split(" + ") if s.strip()]
    for source in _safe_str(doublon.get("source_origine")).split(" + "):
        source = source.strip()
        if source and source not in sources:
            sources.append(source)
    base["source_origine"] = " + ".join(sources)

    if doublon.get("entite") and doublon.get("entite") not in (base.get("entite") or ""):
        if base.get("entite") and doublon["entite"] not in base["entite"]:
            pass
        elif not base.get("entite"):
            base["entite"] = doublon.get("entite")
    return base

def trier_taches(taches: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    return sorted(
        taches,
        key=lambda t: (
            URGENCE_ORDRE.get(t.get("urgence"), 9),
            PRIORITE_ORDRE.get(t.get("priorite"), 9),
            t.get("date_echeance") or "9999-12-31",
            t.get("message") or "",
        ),
    )

def dedoublonner_taches(taches: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    par_cle: Dict[str, Dict[str, Any]] = {}
    ordre: List[str] = []
    for tache in taches:
        cle = tache.get("dedupe_key") or tache.get("id")
        if cle in par_cle:
            par_cle[cle] = _fusionner_tache(par_cle[cle], tache)
        else:
            par_cle[cle] = dict(tache)
            ordre.append(cle)
    return [par_cle[cle] for cle in ordre]

def filtrer_taches(
    taches: List[Dict[str, Any]],
    *,
    id_societe: str = "",
    id_bien: str = "",
    categorie: str = "",
    urgence: str = "",
) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    result = []
    for tache in taches:
        if id_societe and tache.get("id_societe") and tache.get("id_societe") != id_societe:
            continue
        if id_bien and tache.get("id_bien") != id_bien:
            continue
        if categorie and tache.get("categorie") != categorie:
            continue
        if urgence and tache.get("urgence") != urgence:
            continue
        result.append(tache)
    return result

def _tache_pertinente_mode_suivi(
    tache: Dict[str, Any],
    indexes: Dict[str, Any],
    *,
    categorie: str,
    type_signal: str,
) -> bool:
    """Documentation retirée de la version publique."""
    id_bien = _safe_str(tache.get("id_bien"))
    id_societe = _safe_str(tache.get("id_societe"))
    bien = indexes.get("biens", {}).get(id_bien) or {}
    societe = indexes.get("societes", {}).get(
        id_societe or _safe_str(bien.get("id_societe"))
    ) or {}
    if not bien and not societe:
        return True
    try:
        mode = mode_suivi_effectif(
            bien=bien if bien else None,
            societe=societe if societe else None,
        )
    except Exception:
        return True
    try:
        return alerte_pertinente_pour_mode_suivi(mode, categorie, type_signal)
    except Exception:
        return True

def _memo_requete_taches():
    """Documentation retirée de la version publique."""
    try:
        from flask import g, has_request_context
        if not has_request_context():
            return None
        memo = getattr(g, "_qaf5_memo_taches_a_faire", None)
        if memo is None:
            memo = {}
            g._qaf5_memo_taches_a_faire = memo
        return memo
    except Exception:
        return None

def get_taches_a_faire(
    id_societe: Optional[str] = None,
    categorie: Optional[str] = None,
    urgence: Optional[str] = None,
    id_bien: Optional[str] = None,
    annee: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Documentation retirée de la version publique."""
    aujourdhui = date.today()
    annee_ref = int(annee or datetime.now().year)
    id_societe = _safe_str(id_societe) or None
    id_bien_filtre = _safe_str(id_bien) or None
    categorie_filtre = _safe_str(categorie) or None
    urgence_filtre = _safe_str(urgence) or None

    cle_memo = (
        id_societe or "", categorie_filtre or "", urgence_filtre or "",
        id_bien_filtre or "", annee_ref,
    )
    memo = _memo_requete_taches()
    if memo is not None and cle_memo in memo:

        return [dict(t) for t in memo[cle_memo]]

    taches: List[Dict[str, Any]] = []

    for action in construire_actions_a_traiter(id_societe=id_societe, annee=annee_ref):
        taches.append(_tache_depuis_action(action, aujourdhui))

    indexes = _index_entites()
    for bail in get_baux_expirants(jours=90, id_societe=id_societe) or []:
        tache = _tache_bail_expirant(bail, aujourdhui, indexes)
        if not _tache_pertinente_mode_suivi(tache, indexes, categorie="baux", type_signal="bail"):
            continue
        taches.append(tache)

    for item in get_echeances(mois=None, id_societe=id_societe) or []:
        taches.append(_tache_depuis_echeance(item, aujourdhui))

    echeancier = get_echeancier_documentaire(horizon_jours=SEUIL_PLUS_TARD_JOURS, id_societe=id_societe) or {}
    for groupe in echeancier.get("groupes", []) or []:
        for doc in groupe.get("documents", []) or []:
            tache = _tache_depuis_document_echeancier(doc, aujourdhui)
            type_entite = _safe_str(doc.get("type_entite"))
            type_signal = (
                "document_locataire" if type_entite == "locataire"
                else "document_societe" if type_entite == "societe"
                else "document_bien"
            )
            if not _tache_pertinente_mode_suivi(tache, indexes, categorie="documents", type_signal=type_signal):
                continue
            taches.append(tache)

    taches = dedoublonner_taches(taches)
    taches = filtrer_taches(
        taches,
        id_societe=id_societe or "",
        id_bien=id_bien_filtre or "",
        categorie=categorie_filtre or "",
        urgence=urgence_filtre or "",
    )
    resultat = trier_taches(taches)
    if memo is not None:
        memo[cle_memo] = resultat
        return list(resultat)
    return resultat

def regrouper_taches(taches: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    par_urgence: Dict[str, int] = {}
    par_categorie: Dict[str, int] = {}
    for tache in taches:
        u = tache.get("urgence") or URGENCE_PLUS_TARD
        par_urgence[u] = par_urgence.get(u, 0) + 1
        c = tache.get("categorie") or "autre"
        par_categorie[c] = par_categorie.get(c, 0) + 1
    return {
        "total": len(taches),
        "par_urgence": par_urgence,
        "par_categorie": par_categorie,
        "nb_aujourdhui": par_urgence.get(URGENCE_AUJOURDHUI, 0),
        "nb_semaine": par_urgence.get(URGENCE_SEMAINE, 0),
        "nb_plus_tard": par_urgence.get(URGENCE_PLUS_TARD, 0),
    }

def compter_taches_a_faire(id_societe: Optional[str] = None) -> int:
    """Documentation retirée de la version publique."""
    return len(get_taches_a_faire(id_societe=id_societe))

PRESETS_A_FAIRE = (
    {"id": "aujourdhui", "label": "Aujourd'hui / en retard", "filtres": {"urgence": URGENCE_AUJOURDHUI}},
    {"id": "semaine", "label": "Cette semaine", "filtres": {"urgence": URGENCE_SEMAINE}},
    {"id": "documents", "label": "Documents", "filtres": {"categorie": "documents"}},
    {"id": "baux", "label": "Baux", "filtres": {"categorie": "baux"}},
    {"id": "loyers", "label": "Loyers", "filtres": {"categorie": "loyers"}},
)

def _construire_presets(*, id_societe: str, id_bien: str, categorie: str, urgence: str) -> List[Dict[str, Any]]:
    base_params = {"id_societe": id_societe, "id_bien": id_bien}
    return [
        {
            "id": preset["id"],
            "label": preset["label"],
            "params": {
                **base_params,
                "categorie": preset["filtres"].get("categorie", ""),
                "urgence": preset["filtres"].get("urgence", ""),
            },
            "actif": (
                categorie == preset["filtres"].get("categorie", "")
                and urgence == preset["filtres"].get("urgence", "")
            ),
        }
        for preset in PRESETS_A_FAIRE
    ]

def construire_vue_a_faire(
    *,
    id_societe: str = "",
    id_bien: str = "",
    categorie: str = "",
    urgence: str = "",
    annee: Optional[int] = None,
) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    id_societe = _safe_str(id_societe)
    id_bien = _safe_str(id_bien)
    categorie = _safe_str(categorie)
    urgence = _safe_str(urgence)
    if categorie and categorie not in MODULES_A_TRAITER:
        categorie = ""
    if urgence and urgence not in URGENCE_LABELS:
        urgence = ""

    annee_ref = int(annee or datetime.now().year)
    toutes = get_taches_a_faire(id_societe=id_societe or None, annee=annee_ref)
    taches = filtrer_taches(
        toutes,
        id_societe=id_societe,
        id_bien=id_bien,
        categorie=categorie,
        urgence=urgence,
    )

    blocs = {u: [] for u in (URGENCE_AUJOURDHUI, URGENCE_SEMAINE, URGENCE_PLUS_TARD)}
    for tache in taches:
        blocs.setdefault(tache.get("urgence") or URGENCE_PLUS_TARD, []).append(tache)

    categories_presentes = sorted(
        {t["categorie"] for t in toutes if t.get("categorie")},
        key=lambda cle: MODULES_A_TRAITER.get(cle, {}).get("label", cle),
    )

    return {
        "taches": taches,
        "blocs": {
            URGENCE_AUJOURDHUI: blocs[URGENCE_AUJOURDHUI],
            URGENCE_SEMAINE: blocs[URGENCE_SEMAINE],
            URGENCE_PLUS_TARD: blocs[URGENCE_PLUS_TARD],
        },
        "urgence_labels": URGENCE_LABELS,
        "regroupements": regrouper_taches(taches),
        "regroupements_globaux": regrouper_taches(toutes),
        "filtres": {
            "id_societe": id_societe,
            "id_bien": id_bien,
            "categorie": categorie,
            "urgence": urgence,
            "annee": annee_ref,
        },
        "societes": get_societes() or [],
        "biens": get_biens(id_societe=id_societe or None) or [],
        "categories": [(cle, MODULES_A_TRAITER[cle]) for cle in categories_presentes],
        "urgences": [(cle, URGENCE_LABELS[cle]) for cle in (URGENCE_AUJOURDHUI, URGENCE_SEMAINE, URGENCE_PLUS_TARD)],
        "presets": _construire_presets(
            id_societe=id_societe,
            id_bien=id_bien,
            categorie=categorie,
            urgence=urgence,
        ),
    }
