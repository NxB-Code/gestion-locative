"""Documentation retirée de la version publique."""
from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlencode

from db.core import fetchall
from services.refus_metier import RefusMetier
from db.ventilation_loyers import (
    appel_affiche_flux, document_vide, reste_du_a_ce_jour, statut_du_flux, ventiler_chaine_locataire,
)
from db.point_de_reprise import reprise_bloquante, MSG_SOLDE_NON_CALCULABLE, date_reprise_fr
from db.loyers import (
    calculer_solde_chaine_independant,
    get_document_paiement_flux,
)

MOIS_RE = re.compile(r"^\d{4}-\d{2}$")

STATUT_META = {
    "pret": {
        "label": "Prêt à clôturer",
        "badge": "ui-status-green",
        "ordre": 0,
    },
    "a_verifier": {
        "label": "À vérifier",
        "badge": "ui-status-yellow",
        "ordre": 1,
    },
    "a_traiter": {
        "label": "À traiter",
        "badge": "ui-status-red",
        "ordre": 2,
    },
    "a_preparer": {
        "label": "À préparer",
        "badge": "ui-status-gray",
        "ordre": 3,
    },
}

def normaliser_mois(value: Optional[str], *, fallback: Optional[str] = None) -> str:
    """Documentation retirée de la version publique."""
    mois = (value or fallback or date.today().strftime("%Y-%m")).strip()
    if not MOIS_RE.match(mois):
        raise RefusMetier("Format de mois invalide. Attendu YYYY-MM.")
    annee, mois_num = mois.split("-")
    if not 1 <= int(mois_num) <= 12:
        raise RefusMetier("Mois invalide.")
    return f"{int(annee):04d}-{int(mois_num):02d}"

def mois_precedent(mois: str) -> str:
    annee, mois_num = [int(part) for part in normaliser_mois(mois).split("-")]
    if mois_num == 1:
        return f"{annee - 1:04d}-12"
    return f"{annee:04d}-{mois_num - 1:02d}"

def mois_suivant(mois: str) -> str:
    annee, mois_num = [int(part) for part in normaliser_mois(mois).split("-")]
    if mois_num == 12:
        return f"{annee + 1:04d}-01"
    return f"{annee:04d}-{mois_num + 1:02d}"

def _bornes_mois(mois: str) -> Tuple[str, str]:
    annee, mois_num = [int(part) for part in normaliser_mois(mois).split("-")]
    dernier_jour = calendar.monthrange(annee, mois_num)[1]
    return f"{annee:04d}-{mois_num:02d}-01", f"{annee:04d}-{mois_num:02d}-{dernier_jour:02d}"

def _safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0

def _ids_placeholders(values: Iterable[str]) -> str:
    values = list(values)
    return ",".join("?" for _ in values)

def _fetch_locataires_directs(
    mois: str,
    *,
    id_societe: str = "",
    id_bien: str = "",
) -> List[Dict[str, Any]]:
    debut, fin = _bornes_mois(mois)

    conditions = [
        "COALESCE(b.archive, 0) = 0",
        "COALESCE(b.gestion_deleguee, 0) = 0",
        "COALESCE(NULLIF(b.mode_suivi_override, ''), s.mode_suivi_defaut, 'suivi_complet') IN ('suivi_complet', 'suivi_locatif_limite')",
        """(
            (COALESCE(l.archive, 0) = 0
             AND l.statut_locataire = 'Actif'
             AND (NULLIF(TRIM(COALESCE(l.date_entree_bail, '')), '') IS NULL OR substr(l.date_entree_bail, 1, 10) <= ?)
             AND (NULLIF(TRIM(COALESCE(l.date_expiration_bail, '')), '') IS NULL OR substr(l.date_expiration_bail, 1, 10) >= ?))
            OR EXISTS (
                SELECT 1 FROM flux_financiers fx
                WHERE fx.id_locataire = l.id_locataire
                  AND fx.mois_facturation = ?
                  AND COALESCE(fx.archive, 0) = 0)
        )""",
    ]
    params: List[Any] = [fin, debut, mois]
    if id_societe:
        conditions.append("b.id_societe = ?")
        params.append(id_societe)
    if id_bien:
        conditions.append("b.id_bien = ?")
        params.append(id_bien)

    return fetchall(
        f"""
        SELECT l.id_locataire, l.identite_complete, l.email_contact,
               l.date_entree_bail, l.date_expiration_bail,
               l.periodicite_quittance, l.solde_report,
               b.id_bien, b.adresse_complete, b.id_societe,
               s.nom_societe,
               COALESCE(NULLIF(b.mode_suivi_override, ''), s.mode_suivi_defaut, 'suivi_complet') AS mode_suivi
        FROM locataires l
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        LEFT JOIN societes s ON s.id_societe = b.id_societe
        WHERE {" AND ".join(conditions)}
        ORDER BY s.nom_societe, b.adresse_complete, l.identite_complete
        """,
        tuple(params),
    )

def _fetch_flux_mois(mois: str, ids_locataires: List[str]) -> List[Dict[str, Any]]:
    if not ids_locataires:
        return []
    placeholders = _ids_placeholders(ids_locataires)
    return fetchall(
        f"""
        SELECT f.*,
               (SELECT COUNT(*)
                  FROM documents_flux df
                 WHERE df.id_transaction = f.id_transaction
                   AND COALESCE(df.archive, 0) = 0) AS nb_documents,
               (SELECT COUNT(*)
                  FROM flux_paiements_details pd
                 WHERE pd.id_transaction = f.id_transaction) AS nb_paiements,
               (SELECT COUNT(*)
                  FROM communications c
                 WHERE c.id_locataire = f.id_locataire
                   AND c.type_communication = 'Relance'
                   AND (c.id_flux = f.id_transaction OR COALESCE(c.id_flux, '') = '')) AS nb_relances,
               (SELECT MAX(substr(c.date_communication, 1, 10))
                  FROM communications c
                 WHERE c.id_locataire = f.id_locataire
                   AND c.type_communication = 'Relance'
                   AND (c.id_flux = f.id_transaction OR COALESCE(c.id_flux, '') = '')) AS derniere_relance
        FROM flux_financiers f
        WHERE f.mois_facturation = ?
          AND COALESCE(f.archive, 0) = 0
          AND f.id_locataire IN ({placeholders})
        ORDER BY f.id_locataire, f.id_transaction
        """,
        tuple([mois, *ids_locataires]),
    )

def _url(base: str, params: Dict[str, Any]) -> str:
    propres = {k: str(v) for k, v in params.items() if v not in (None, "")}
    return f"{base}?{urlencode(propres)}" if propres else base

def _statut_preuve_paiement(total_encaisse: int, flux_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    if total_encaisse <= 0:
        return {"code": "sans_encaissement", "label": "Aucun encaissement", "ok": False}
    if any(_safe_int(f.get("rapproche")) == 1 for f in flux_rows):
        return {"code": "rapproche", "label": "Rapproche bancairement", "ok": True}
    if sum(_safe_int(f.get("nb_paiements")) for f in flux_rows) > 0:
        return {"code": "paiement_detaille", "label": "Paiement detaille", "ok": True}
    if any((f.get("date_encaissement") or "").strip() for f in flux_rows):
        return {"code": "date_encaissement", "label": "Date d'encaissement", "ok": True}
    if sum(_safe_int(f.get("nb_documents")) for f in flux_rows) > 0:
        return {"code": "justificatif_joint", "label": "Justificatif joint", "ok": True}
    return {"code": "a_justifier", "label": "Preuve a verifier", "ok": False}

def _mois_suivant(mois: str) -> str:
    """Documentation retirée de la version publique."""
    annee, m = int(mois[:4]), int(mois[5:7])
    if m == 12:
        return f"{annee + 1:04d}-01"
    return f"{annee:04d}-{m + 1:02d}"

def _construire_ligne(
    locataire: Dict[str, Any],
    flux_rows: List[Dict[str, Any]],
    mois: str,
) -> Dict[str, Any]:
    """Construit la ligne de clôture d'un locataire pour ``mois``.

    Le montant d'un mois est son appel PROPRE ; ce qui est payé se lit sur la
    ventilation commune des paiements du locataire, jamais sur ``total_appele``
    (qui porte l'arriéré des mois précédents) :
    - colonnes « Appelée »/« Encaissée » : appel du mois et encaissé des flux du mois ;
    - ``solde`` : solde NET du locataire à fin de mois s'il est nul ou créditeur ;
      sinon ce qui reste dû jusqu'à ce mois, paiements postérieurs compris ;
    - ``document_paiement`` et le statut du flux : ceux de l'écran des quittances,
      lus sur la ventilation — les deux écrans ne peuvent pas différer.
    """
    id_locataire = locataire.get("id_locataire") or ""
    id_bien = locataire.get("id_bien") or ""
    ventilation = ventiler_chaine_locataire(id_locataire)
    total_appele = sum(appel_affiche_flux(f) for f in flux_rows)
    total_encaisse = sum(_safe_int(f.get("total_encaisse_reel")) for f in flux_rows)
    solde_net = calculer_solde_chaine_independant(
        id_locataire, avant_mois=_mois_suivant(mois))

    avant_reprise = None
    if solde_net is None:
        avant_reprise = reprise_bloquante(id_locataire, _mois_suivant(mois))
        if avant_reprise is None:
            solde_net = total_appele - total_encaisse
    solde = int(solde_net) if solde_net is not None else 0
    ids_du_mois = {f.get("id_transaction") for f in flux_rows}
    lignes_du_mois = [m for m in (ventilation.mois if ventilation else ()) if m.id_transaction in ids_du_mois]
    if solde > 0 and ventilation:
        jusqu_ici = [m for m in ventilation.mois if (m.mois or "") <= mois]
        solde = reste_du_a_ce_jour(ventilation, jusqu_ici[-1].id_transaction) if jusqu_ici else ventilation.reste_ouverture
    nb_documents = sum(_safe_int(f.get("nb_documents")) for f in flux_rows)
    nb_paiements = sum(_safe_int(f.get("nb_paiements")) for f in flux_rows)
    nb_relances = sum(_safe_int(f.get("nb_relances")) for f in flux_rows)

    arriere_anterieur = bool(lignes_du_mois) and solde > 0 and all(m.reste == 0 for m in lignes_du_mois)
    preuve = _statut_preuve_paiement(total_encaisse, flux_rows)
    flux_principal = flux_rows[0] if flux_rows else {}
    if flux_rows:
        document_paiement = get_document_paiement_flux(flux_principal, ventilation=ventilation)
        statut_paiement = statut_du_flux(flux_principal, ventilation=ventilation) or "A verifier"
    else:
        document_paiement, statut_paiement = document_vide(), "Flux absent"
    statut = "pret"
    alertes: List[str] = []

    if not flux_rows:
        statut = "a_preparer"
        alertes.append("Flux du mois absent")
    elif len(flux_rows) > 1:
        statut = "a_verifier"
        alertes.append("Plusieurs flux pour le meme locataire et le meme mois")
    elif (sum(m.impute for m in lignes_du_mois) <= 0 and total_appele > 0
            and solde > 0):
        statut = "a_traiter"
        alertes.append("Loyer non encaisse")
    elif solde > 0:
        statut = "a_verifier"
        alertes.append("Reste du (mois courant ou arriere)")
    elif not preuve["ok"] and total_encaisse > 0:
        statut = "a_verifier"
        alertes.append("Preuve d'encaissement a verifier")
    if solde < 0:
        alertes.append("Trop-percu : credit en report sur les mois suivants")
    if avant_reprise:
        alertes.append(f"Mois anterieur au point de reprise ({date_reprise_fr(avant_reprise)}) : {MSG_SOLDE_NON_CALCULABLE}")

    if flux_rows and nb_documents == 0 and total_encaisse > 0 and not preuve["ok"]:
        alertes.append("Aucun justificatif rattache au flux")

    lien_flux = _url("/flux", {"locataire": id_locataire, "mois_debut": mois, "mois_fin": mois})

    from db.quittances_periodicite import periode_lien_cloture, INFOBULLE_DOCUMENT
    periode = periode_lien_cloture(mois, locataire.get("periodicite_quittance"))
    infobulle_quittance = periode.pop("infobulle") if periode else INFOBULLE_DOCUMENT
    lien_quittance = _url("/quittances/a-la-demande", {"id_locataire": id_locataire, **(periode or {"mois": mois})})
    lien_relance = f"/relances/{id_locataire}" if id_locataire else "/relances"
    lien_generer = _url("/flux/generer", {"mois": mois})

    meta = STATUT_META[statut]
    return {
        "id_locataire": id_locataire,
        "locataire": locataire.get("identite_complete") or id_locataire,
        "id_bien": id_bien,
        "adresse": locataire.get("adresse_complete") or id_bien,
        "id_societe": locataire.get("id_societe") or "",
        "societe": locataire.get("nom_societe") or locataire.get("id_societe") or "",
        "mois": mois,
        "nb_flux": len(flux_rows),
        "id_transaction": flux_principal.get("id_transaction") or "",
        "total_appele": total_appele,
        "total_encaisse": total_encaisse,
        "solde": None if avant_reprise else solde,
        "avant_reprise": avant_reprise,
        "arriere_anterieur": arriere_anterieur,
        "statut_paiement": statut_paiement,
        "statut_cloture": statut,
        "statut_cloture_label": meta["label"],
        "statut_cloture_badge": meta["badge"],
        "document_paiement": document_paiement,
        "preuve_paiement": preuve,
        "nb_documents": nb_documents,
        "nb_paiements": nb_paiements,
        "nb_relances": nb_relances,
        "derniere_relance": max([f.get("derniere_relance") or "" for f in flux_rows] or [""]),
        "alertes": alertes,
        "lien_flux": lien_flux,
        "lien_quittance": lien_quittance,
        "infobulle_quittance": infobulle_quittance,
        "lien_relance": lien_relance,
        "lien_generer": lien_generer,
        "lien_paiement": f"/flux/{flux_principal.get('id_transaction')}/paiement" if flux_principal.get("id_transaction") else "",
    }

def _resume(lignes: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_appele = sum(_safe_int(l.get("total_appele")) for l in lignes)
    total_encaisse = sum(_safe_int(l.get("total_encaisse")) for l in lignes)
    par_statut = {cle: 0 for cle in STATUT_META}
    for ligne in lignes:
        par_statut[ligne["statut_cloture"]] = par_statut.get(ligne["statut_cloture"], 0) + 1
    return {
        "total_locataires": len(lignes),
        "total_appele": total_appele,
        "total_encaisse": total_encaisse,

        "solde": sum(_safe_int(l.get("solde")) for l in lignes),

        "nb_solde_non_calculable": sum(1 for l in lignes if l.get("avant_reprise")),
        "par_statut": par_statut,
        "nb_prets": par_statut.get("pret", 0),
        "nb_a_verifier": par_statut.get("a_verifier", 0),
        "nb_a_traiter": par_statut.get("a_traiter", 0),
        "nb_a_preparer": par_statut.get("a_preparer", 0),
        "cloturable": len(lignes) > 0 and par_statut.get("pret", 0) == len(lignes),
    }

def construire_cloture_mensuelle_locatif_direct(
    mois: Optional[str] = None,
    *,
    id_societe: str = "",
    id_bien: str = "",
) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    mois_norm = normaliser_mois(mois)
    locataires = _fetch_locataires_directs(
        mois_norm,
        id_societe=(id_societe or "").strip(),
        id_bien=(id_bien or "").strip(),
    )
    ids = [l["id_locataire"] for l in locataires if l.get("id_locataire")]
    flux = _fetch_flux_mois(mois_norm, ids)
    flux_par_locataire: Dict[str, List[Dict[str, Any]]] = {}
    for row in flux:
        flux_par_locataire.setdefault(row.get("id_locataire") or "", []).append(row)

    lignes = [
        _construire_ligne(loc, flux_par_locataire.get(loc.get("id_locataire") or "", []), mois_norm)
        for loc in locataires
    ]
    lignes.sort(
        key=lambda l: (
            STATUT_META[l["statut_cloture"]]["ordre"],
            l.get("societe") or "",
            l.get("adresse") or "",
            l.get("locataire") or "",
        )
    )

    return {
        "mois": mois_norm,
        "mois_precedent": mois_precedent(mois_norm),
        "mois_suivant": mois_suivant(mois_norm),
        "id_societe": (id_societe or "").strip(),
        "id_bien": (id_bien or "").strip(),
        "lignes": lignes,
        "resume": _resume(lignes),
        "statuts": STATUT_META,
        "lecture_seule": True,
    }
