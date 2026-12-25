"""Documentation retirée de la version publique."""
from __future__ import annotations

from db.fiscal_preparation import (
    MENTION_PREPARATION,
    construire_export_csv,
    get_preparation_fiscale,
    get_preparation_toutes_societes,
)
from db.core import fetchall, mode_suivi_effectif, normaliser_mode_suivi
from db.fiscal._commun import _fr, euros_fr
from services.comptes_exercices import libelle_bouton_creer_exercice
from services.checklist_documents import construire_checklist_bien
from services.cockpit_pre_comptabilite import construire_cockpit_entite
from services.rapprochement_propositions import proposer_rattachement_bien_depense
from services.controle_bascule import alerte_pertinente_pour_mode_suivi
from services.preparation_fiscale_gestes import (
    geste_donnee_base,
    geste_point,
    phrase_donnee_base,
    phrase_point,
    pluriel,
    situation_exercice_manquant,
    slug_ancre,
)

LIBELLES_READINESS = {
    "pret": {"label": "pret", "couleur": "success", "ordre": 0},
    "a_verifier": {"label": "a_verifier", "couleur": "warning", "ordre": 1},
    "a_arbitrer": {"label": "a_arbitrer", "couleur": "danger", "ordre": 2},
    "manquant": {"label": "manquant", "couleur": "secondary", "ordre": 3},
}

MENTION_PREUVES = (
    "Preparation assistee par preuves P6 : controles a verifier humainement, "
    "sans declaration automatique."
)

LIBELLES_QUALITE_FISCALE = {
    "pret": {"label": "prêt", "couleur": "success", "ordre": 0},
    "a_verifier": {"label": "à vérifier", "couleur": "warning", "ordre": 1},
    "bloquant": {"label": "bloquant", "couleur": "danger", "ordre": 2},
}

MENTION_QUALITE_FISCALE = (
    "Controle qualite avant fiscalite : lecture seule, signaux de donnees "
    "a confirmer humainement, sans avis fiscal."
)

ORDRE_QUALITE_PREUVE = {
    "faible": 0,
    "moyenne": 1,
    "forte": 2,
}

def _row_to_dict(row):
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    try:
        return dict(row)
    except Exception:
        return row

def _safe_int(value) -> int:
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0

def _mode_suivi_dossier(dossier_p5: dict) -> str:
    societe = (dossier_p5 or {}).get("societe") or {}
    try:
        return normaliser_mode_suivi(societe.get("mode_suivi_defaut"))
    except ValueError:
        return "suivi_complet"

def _mode_suivi_bien(dossier_p5: dict, bien: dict | None) -> str:
    societe = (dossier_p5 or {}).get("societe") or {}
    bien_local = dict(bien or {})
    if not bien_local.get("id_societe"):
        bien_local["id_societe"] = societe.get("id_societe")
    try:
        if "mode_suivi_override" not in bien_local and bien_local.get("id_bien"):
            return mode_suivi_effectif(id_bien=bien_local.get("id_bien"), societe=societe)
        return mode_suivi_effectif(bien=bien_local, societe=societe)
    except ValueError:
        return _mode_suivi_dossier(dossier_p5)

_CLE_CACHE_MODES_SUIVI = "_qaf5_cache_modes_suivi_biens"
_CLE_CACHE_INDEX_MODES = "_qaf5_cache_index_modes_suivi"

def _biens_enrichis_overrides(dossier_p5: dict) -> list[dict]:
    """Documentation retirée de la version publique."""
    biens = [
        bien for bien in (dossier_p5 or {}).get("biens") or []
        if (bien.get("id_bien") or "").strip()
    ]
    ids_a_completer = [
        (bien.get("id_bien") or "").strip()
        for bien in biens
        if "mode_suivi_override" not in bien
    ]
    infos = {}
    if ids_a_completer:
        try:
            placeholders = ",".join("?" for _ in ids_a_completer)
            rows = fetchall(
                "SELECT id_bien, id_societe, mode_suivi_override FROM biens "
                f"WHERE id_bien IN ({placeholders})",
                tuple(ids_a_completer),
            ) or []
            infos = {
                (r.get("id_bien") or "").strip(): r
                for r in (_row_to_dict(row) or {} for row in rows)
            }
        except Exception:
            infos = {}

    enrichis = []
    for bien in biens:
        info = infos.get((bien.get("id_bien") or "").strip())
        if info is not None and "mode_suivi_override" not in bien:
            bien = dict(bien)
            bien["mode_suivi_override"] = info.get("mode_suivi_override")
            if not bien.get("id_societe"):
                bien["id_societe"] = info.get("id_societe")
        enrichis.append(bien)
    return enrichis

def _modes_suivi_biens(dossier_p5: dict) -> list[dict]:
    dossier = dossier_p5 if isinstance(dossier_p5, dict) else {}
    cache = dossier.get(_CLE_CACHE_MODES_SUIVI)
    if cache is not None:
        return cache
    modes = []
    for bien in _biens_enrichis_overrides(dossier):
        id_bien = (bien.get("id_bien") or "").strip()
        modes.append({
            "id_bien": id_bien,
            "bien": bien.get("adresse_complete") or id_bien,
            "mode_suivi": _mode_suivi_bien(dossier, bien),
        })
    if dossier is dossier_p5:
        dossier[_CLE_CACHE_MODES_SUIVI] = modes
    return modes

def _index_modes_suivi_biens(dossier_p5: dict) -> dict[str, str]:
    dossier = dossier_p5 if isinstance(dossier_p5, dict) else {}
    cache = dossier.get(_CLE_CACHE_INDEX_MODES)
    if cache is not None:
        return cache
    index = {item["id_bien"]: item["mode_suivi"] for item in _modes_suivi_biens(dossier_p5)}
    if dossier is dossier_p5:
        dossier[_CLE_CACHE_INDEX_MODES] = index
    return index

def _purger_cache_modes_suivi(dossier_p5: dict) -> None:
    """Documentation retirée de la version publique."""
    if isinstance(dossier_p5, dict):
        dossier_p5.pop(_CLE_CACHE_MODES_SUIVI, None)
        dossier_p5.pop(_CLE_CACHE_INDEX_MODES, None)

def _controle_visible(mode_suivi: str, categorie: str, type_signal: str) -> bool:
    return alerte_pertinente_pour_mode_suivi(mode_suivi, categorie, type_signal)

def _controle_visible_pour_bien(
    dossier_p5: dict,
    id_bien: str,
    categorie: str,
    type_signal: str,
) -> bool:
    mode_suivi = _index_modes_suivi_biens(dossier_p5).get(id_bien)
    if not mode_suivi:
        mode_suivi = _mode_suivi_dossier(dossier_p5)
    return _controle_visible(mode_suivi, categorie, type_signal)

def _controle_visible_pour_un_bien(
    dossier_p5: dict,
    categorie: str,
    type_signal: str,
) -> bool:

    for item in _modes_suivi_biens(dossier_p5):
        if _controle_visible(item["mode_suivi"], categorie, type_signal):
            return True
    return False

def _controle_visible_pour_dossier_ou_bien(
    dossier_p5: dict,
    categorie: str,
    type_signal: str,
) -> bool:
    if _controle_visible(_mode_suivi_dossier(dossier_p5), categorie, type_signal):
        return True
    return _controle_visible_pour_un_bien(dossier_p5, categorie, type_signal)

def _surcharge_bien_ouvre_controle(
    dossier_p5: dict,
    categorie: str,
    type_signal: str,
) -> bool:
    mode_global = _mode_suivi_dossier(dossier_p5)
    if _controle_visible(mode_global, categorie, type_signal):
        return False

    for item in _modes_suivi_biens(dossier_p5):
        mode_bien = item["mode_suivi"]
        if mode_bien != mode_global and _controle_visible(mode_bien, categorie, type_signal):
            return True
    return False

def _ids_biens_document(id_document: str) -> set[str]:
    id_document = (id_document or "").strip()
    if not id_document:
        return set()
    ids = set()
    requetes = [
        (
            """
            SELECT b.id_bien AS id_bien
            FROM documents d
            JOIN biens b ON d.type_entite = 'bien' AND d.id_entite = b.id_bien
            WHERE d.id_document = ?
            """,
            (id_document,),
        ),
        (
            """
            SELECT bloc.id_bien AS id_bien
            FROM documents d
            JOIN locataires loc ON d.type_entite = 'locataire' AND d.id_entite = loc.id_locataire
            JOIN biens bloc ON loc.id_bien_affecte = bloc.id_bien
            WHERE d.id_document = ?
            """,
            (id_document,),
        ),
        (
            """
            SELECT db.id_bien AS id_bien
            FROM document_biens db
            WHERE db.id_document = ?
            """,
            (id_document,),
        ),
    ]
    for sql, params in requetes:
        try:
            rows = fetchall(sql, params) or []
        except Exception:
            rows = []
        for row in rows:
            r = _row_to_dict(row) or {}
            id_bien = (r.get("id_bien") or "").strip()
            if id_bien:
                ids.add(id_bien)
    return ids

def _document_visible_pour_mode(
    dossier_p5: dict,
    id_document: str,
    categorie: str,
    type_signal: str,
) -> bool:
    ids_biens = _ids_biens_document(id_document)
    if not ids_biens:
        return _controle_visible(_mode_suivi_dossier(dossier_p5), categorie, type_signal)
    modes = _index_modes_suivi_biens(dossier_p5)
    for id_bien in ids_biens:
        mode_suivi = modes.get(id_bien) or _mode_suivi_dossier(dossier_p5)
        if _controle_visible(mode_suivi, categorie, type_signal):
            return True
    return False

def _compteurs_flux_visibles(dossier_p5: dict, annee: int) -> dict | None:
    id_societe = ((dossier_p5 or {}).get("societe") or {}).get("id_societe") or ""
    if not id_societe:
        return None
    try:
        rows = fetchall(
            """
            SELECT f.id_transaction, b.id_bien,
                   COALESCE(f.total_encaisse_reel, 0) AS total_encaisse_reel,
                   CASE WHEN COALESCE(f.rapproche, 0) = 0 AND NOT EXISTS (
                        SELECT 1
                        FROM rapprochements r
                        WHERE (r.type_flux IN ('flux_financier', 'flux_loyer') AND r.id_flux = f.id_transaction)
                           OR (r.type_origine = 'flux_loyer_attendu' AND r.id_origine = f.id_transaction)
                   ) THEN 1 ELSE 0 END AS non_rapproche
            FROM flux_financiers f
            LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire
            LEFT JOIN biens b ON loc.id_bien_affecte = b.id_bien
            WHERE b.id_societe = ?
              AND substr(f.mois_facturation, 1, 4) = ?
              AND (f.archive = 0 OR f.archive IS NULL)
            """,
            (id_societe, f"{int(annee):04d}"),
        ) or []
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/preparation_fiscale_assistee.py:_compteurs_flux_visibles) — dette 12d", exc_info=True)
        return None

    total = 0
    encaisses = 0
    non_rapproches = 0
    montant_encaisse = 0
    rows = [_row_to_dict(r) or {} for r in rows]
    from db.rapprochement_loyers import loyers_confirmes_par_un_virement
    confirmes = loyers_confirmes_par_un_virement(r.get("id_transaction") for r in rows if _safe_int(r.get("non_rapproche")))
    for row in rows:
        id_bien = (row.get("id_bien") or "").strip()
        if not _controle_visible_pour_bien(dossier_p5, id_bien, "operations", "rapprochement_bancaire"):
            continue
        montant = _safe_int(row.get("total_encaisse_reel"))
        total += 1
        montant_encaisse += montant
        if montant > 0:
            encaisses += 1
            if _safe_int(row.get("non_rapproche")) and row.get("id_transaction") not in confirmes:
                non_rapproches += 1
    return {
        "total": total,
        "encaisses": encaisses,
        "rapproches": max(0, encaisses - non_rapproches),
        "non_rapproches": non_rapproches,
        "montant_encaisse_centimes": montant_encaisse,
    }

def _compteurs_regularisations_visibles(dossier_p5: dict, annee: int) -> dict | None:
    id_societe = ((dossier_p5 or {}).get("societe") or {}).get("id_societe") or ""
    if not id_societe:
        return None
    try:
        rows = fetchall(
            """
            SELECT b.id_bien, r.id_reg,
                   COALESCE(r.statut_rapprochement, 'non_rapproche') AS statut_rapprochement
            FROM regularisations_charges r
            LEFT JOIN locataires loc ON r.id_locataire = loc.id_locataire
            LEFT JOIN biens b ON loc.id_bien_affecte = b.id_bien
            WHERE b.id_societe = ?
              AND r.annee = ?
              AND (r.archive = 0 OR r.archive IS NULL)
            """,
            (id_societe, int(annee)),
        ) or []
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/preparation_fiscale_assistee.py:_compteurs_regularisations_visibles) — dette 12d", exc_info=True)
        return None

    total = 0
    a_rapprocher = 0
    premiere = ""
    for row in (_row_to_dict(r) or {} for r in rows):
        id_bien = (row.get("id_bien") or "").strip()
        if not _controle_visible_pour_bien(dossier_p5, id_bien, "loyers", "regularisation_charges"):
            continue
        total += 1
        if (row.get("statut_rapprochement") or "non_rapproche") not in {"rapproche_total", "ignore"}:
            a_rapprocher += 1
            if not premiere:
                premiere = row.get("id_reg") or ""
    return {"total": total, "a_rapprocher": a_rapprocher, "premiere": premiere}

def _compteurs_documents_visibles(dossier_p5: dict, annee: int) -> dict | None:
    id_societe = ((dossier_p5 or {}).get("societe") or {}).get("id_societe") or ""
    if not id_societe:
        return None
    try:
        rows = fetchall(
            """
            SELECT DISTINCT id_document, montant_centimes
            FROM (
                SELECT d.id_document, COALESCE(d.montant_cents, 0) AS montant_centimes
                FROM documents d
                LEFT JOIN biens b ON d.type_entite = 'bien' AND d.id_entite = b.id_bien
                LEFT JOIN locataires loc ON d.type_entite = 'locataire' AND d.id_entite = loc.id_locataire
                LEFT JOIN biens bloc ON loc.id_bien_affecte = bloc.id_bien
                WHERE COALESCE(d.archive, 0) = 0
                  AND (b.id_societe = ? OR bloc.id_societe = ? OR (d.type_entite = 'societe' AND d.id_entite = ?))
                  AND (
                        d.annee_document = ?
                     OR (COALESCE(d.annee_document, 0) = 0 AND substr(COALESCE(d.date_emission, ''), 1, 4) = ?)
                  )
                UNION
                SELECT d.id_document, COALESCE(d.montant_cents, 0) AS montant_centimes
                FROM documents d
                JOIN document_biens db ON db.id_document = d.id_document
                JOIN biens b ON b.id_bien = db.id_bien
                WHERE COALESCE(d.archive, 0) = 0
                  AND b.id_societe = ?
                  AND (
                        d.annee_document = ?
                     OR (COALESCE(d.annee_document, 0) = 0 AND substr(COALESCE(d.date_emission, ''), 1, 4) = ?)
                  )
            ) x
            """,
            (
                id_societe,
                id_societe,
                id_societe,
                int(annee),
                f"{int(annee):04d}",
                id_societe,
                int(annee),
                f"{int(annee):04d}",
            ),
        ) or []
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/preparation_fiscale_assistee.py:_compteurs_documents_visibles) — dette 12d", exc_info=True)
        return None

    total = 0
    avec_montant = 0
    for row in (_row_to_dict(r) or {} for r in rows):
        if not _document_visible_pour_mode(dossier_p5, row.get("id_document") or "", "documents", "document"):
            continue
        total += 1
        if _safe_int(row.get("montant_centimes")) > 0:
            avec_montant += 1
    return {"total": total, "avec_montant": avec_montant}

def _filtrer_documents_sans_mouvement(dossier_p5: dict, documents: list[dict] | None) -> list[dict]:
    visibles = []
    for document in documents or []:
        id_bien = (document.get("id_bien") or "").strip()
        if id_bien:
            if _controle_visible_pour_bien(dossier_p5, id_bien, "operations", "rapprochement_bancaire"):
                visibles.append(document)
            continue
        if _document_visible_pour_mode(
            dossier_p5,
            document.get("id_document") or "",
            "operations",
            "rapprochement_bancaire",
        ):
            visibles.append(document)
    return visibles

def _filtrer_lignes_bien_par_mode(
    dossier_p5: dict,
    lignes: list[dict] | None,
    categorie: str,
    type_signal: str,
) -> list[dict]:
    visibles = []
    for ligne in lignes or []:
        id_bien = (ligne.get("id_bien") or "").strip()
        if id_bien and not _controle_visible_pour_bien(dossier_p5, id_bien, categorie, type_signal):
            continue
        visibles.append(ligne)
    return visibles

_QUALITE_SIGNAUX_PAR_CODE = {
    "socle_fiscal_p5": ("fiscal", "fiscalite_profonde"),
    "cockpit_indisponible": ("comptabilite", "pre_comptabilite"),
    "exercice_manquant": ("banque", "socle_bancaire"),
    "exercice_a_arbitrer": ("banque", "socle_bancaire"),
    "compte_bancaire_manquant": ("banque", "socle_bancaire"),
    "mouvements_bancaires_a_rattacher": ("operations", "rapprochement_bancaire"),
    "releve_bancaire_non_rapproche": ("operations", "rapprochement_bancaire"),
    "flux_non_rapproches": ("operations", "rapprochement_bancaire"),
    "justificatifs_sans_mouvement": ("operations", "rapprochement_bancaire"),
    "regularisations_a_rapprocher": ("loyers", "regularisation_charges"),
    "depenses_sans_bien_indisponible": ("comptabilite", "paiement_tiers"),
    "depenses_sans_bien": ("comptabilite", "paiement_tiers"),
    "documents_obligatoires_indisponibles": ("documents", "document"),
    "documents_manquants": ("documents", "document"),
    "documents_a_verifier": ("documents", "document"),
}

def _csv_cell(value) -> str:
    return str(value if value is not None else "").replace(";", ",").replace("\r", " ").replace("\n", " ")

def _safe_url(url: str = "") -> str:
    texte = (url or "").strip()
    if not texte.startswith("/"):
        return ""
    return texte

def _action_point_qualite(code: str, id_societe: str, annee: int, contexte: dict | None = None) -> dict:
    """Documentation retirée de la version publique."""
    geste = geste_point(code, id_societe, annee, contexte)
    return {
        "action_label": geste["bouton"],
        "action_url": _safe_url(geste["url"]),
        "a_faire": geste["a_faire"],
    }

def _qualite_preuve_depense(suggestion: dict | None) -> dict:
    suggestion = suggestion or {}
    statut = suggestion.get("statut") or "a_verifier"
    score = _safe_int(suggestion.get("score"))
    if statut == "pret" and score >= 80:
        return {"code": "forte", "label": "un bien est proposé, presque sûr", "ordre": ORDRE_QUALITE_PREUVE["forte"]}
    if statut == "pret" or score >= 70:
        return {"code": "moyenne", "label": "un bien est proposé, à confirmer", "ordre": ORDRE_QUALITE_PREUVE["moyenne"]}
    return {"code": "faible", "label": "aucun bien sûr à proposer", "ordre": ORDRE_QUALITE_PREUVE["faible"]}

def _priorite_depense_sans_bien(ligne: dict) -> tuple:
    montant_abs = abs(_safe_int(ligne.get("montant_centimes")))
    qualite = ((ligne.get("qualite_preuve") or {}).get("ordre"))
    qualite = qualite if qualite is not None else ORDRE_QUALITE_PREUVE["faible"]
    return (-montant_abs, qualite, (ligne.get("id_depense") or ""))

def _exercice_resume(exercice: dict | None) -> dict:
    e = _row_to_dict(exercice) or {}
    return {
        "id_exercice": e.get("id_exercice") or "",
        "libelle": e.get("libelle") or e.get("id_exercice") or "",
        "date_debut": e.get("date_debut") or "",
        "date_fin": e.get("date_fin") or "",
        "statut": e.get("statut") or "",
    }

def _escalader(statut_courant: str, nouveau: str) -> str:
    if nouveau not in LIBELLES_READINESS:
        nouveau = "a_verifier"
    if LIBELLES_READINESS[nouveau]["ordre"] > LIBELLES_READINESS[statut_courant]["ordre"]:
        return nouveau
    return statut_courant

def _escalader_qualite(statut_courant: str, nouveau: str) -> str:
    if nouveau not in LIBELLES_QUALITE_FISCALE:
        nouveau = "a_verifier"
    if LIBELLES_QUALITE_FISCALE[nouveau]["ordre"] > LIBELLES_QUALITE_FISCALE[statut_courant]["ordre"]:
        return nouveau
    return statut_courant

def _point_qualite(
    statut: str,
    code: str,
    titre: str,
    detail: str,
    compteur: int = 0,
    action_label: str = "",
    action_url: str = "",
    provenance: list[str] | None = None,
    impact_centimes: int = 0,
    phrase: str = "",
    a_faire: str = "",
) -> dict:
    statut = statut if statut in LIBELLES_QUALITE_FISCALE else "a_verifier"
    provenance = provenance or []
    return {
        "statut": statut,
        "statut_libelle": LIBELLES_QUALITE_FISCALE[statut],
        "code": code,
        "titre": titre,
        "detail": detail,

        "phrase": phrase or titre,
        "a_faire": a_faire,
        "compteur": _safe_int(compteur),
        "impact_centimes": _safe_int(impact_centimes),
        "action_label": action_label,
        "action_url": _safe_url(action_url),
        "provenance": [str(item).strip() for item in provenance if str(item).strip()],
    }

def _synthese_statuts_qualite(statut: str, points: list[dict]) -> dict:
    statut = statut if statut in LIBELLES_QUALITE_FISCALE else "a_verifier"
    synthese = {
        code: {
            "statut": code,
            "label": libelle["label"],
            "couleur": libelle["couleur"],
            "total": 0,
            "titres": [],
        }
        for code, libelle in LIBELLES_QUALITE_FISCALE.items()
    }

    for point in points or []:
        code = point.get("statut") if isinstance(point, dict) else ""
        code = code if code in synthese else "a_verifier"
        if code == "pret":
            continue
        synthese[code]["total"] += 1
        titre = (point.get("titre") or "").strip() if isinstance(point, dict) else ""
        if titre:
            synthese[code]["titres"].append(titre)

    if statut == "pret":
        synthese["pret"]["total"] = 1
        synthese["pret"]["titres"].append("Aucune reserve prioritaire detectee")

    synthese["ordre"] = [
        synthese["pret"],
        synthese["a_verifier"],
        synthese["bloquant"],
    ]
    return synthese

def _score_priorite_point(point: dict) -> tuple:
    ordre = {"pret": 0, "a_verifier": 1, "bloquant": 2}
    statut = point.get("statut") or "a_verifier"
    score_statut = ordre.get(statut, 1)
    impact = abs(_safe_int(point.get("impact_centimes")))
    compteur = _safe_int(point.get("compteur"))
    return (score_statut, impact, compteur)

def _depenses_sans_bien(id_societe: str, annee: int, limite: int = 10) -> dict:
    resultat = {
        "total": 0,
        "lignes": [],
        "top_prioritaires": [],
        "impact_total_centimes": 0,
        "liste_partielle": False,
        "erreur": "",
    }
    if not id_societe:
        return resultat

    annee_str = f"{int(annee):04d}"
    filtre = """
        FROM depenses d
        LEFT JOIN biens b ON b.id_bien = d.id_bien
        WHERE d.id_societe = ?
          AND substr(COALESCE(d.date_depense, ''), 1, 4) = ?
          AND (d.archive = 0 OR d.archive IS NULL)
          AND (
                TRIM(COALESCE(d.id_bien, '')) = ''
             OR b.id_bien IS NULL
             OR COALESCE(b.id_societe, '') != ?
          )
          AND NOT (COALESCE(d.montant, 0) = 0 AND d.id_facture_repartie IS NOT NULL)
    """
    try:
        total_row = fetchall("SELECT COUNT(*) AS total " + filtre, (id_societe, annee_str, id_societe)) or []
        if total_row:
            resultat["total"] = _safe_int(_row_to_dict(total_row[0]).get("total"))
        impact_row = fetchall(
            "SELECT COALESCE(SUM(ABS(COALESCE(d.montant, 0))), 0) AS total_impact " + filtre,
            (id_societe, annee_str, id_societe),
        ) or []
        if impact_row:
            resultat["impact_total_centimes"] = _safe_int(_row_to_dict(impact_row[0]).get("total_impact"))
        rows = fetchall(
            """
            SELECT d.id_depense, d.date_depense, d.categorie, d.libelle,
                   d.montant, COALESCE(d.id_bien, '') AS id_bien,
                   COALESCE(d.fournisseur, '') AS fournisseur,
                   COALESCE(d.reference, '') AS reference,
                   COALESCE(d.notes, '') AS notes,
                   COALESCE(d.rapproche, 0) AS rapproche,
                   COALESCE(d.id_ligne_bancaire, '') AS id_ligne_bancaire
            """
            + filtre
            + """
            ORDER BY ABS(COALESCE(d.montant, 0)) DESC, COALESCE(d.date_depense, ''), d.id_depense
            LIMIT ?
            """,
            (id_societe, annee_str, id_societe, int(limite)),
        ) or []
        lignes = []
        for d in (_row_to_dict(r) or {} for r in rows):
            id_depense = d.get("id_depense") or ""
            suggestion = proposer_rattachement_bien_depense(id_depense) if id_depense else {}
            qualite = _qualite_preuve_depense(suggestion)
            candidat = suggestion.get("meilleur_candidat") or {}
            montant_centimes = _safe_int(d.get("montant"))
            provenance = []
            if (d.get("fournisseur") or "").strip():
                provenance.append(f"Fournisseur: {(d.get('fournisseur') or '').strip()}")
            if (d.get("reference") or "").strip():
                provenance.append(f"Reference: {(d.get('reference') or '').strip()}")
            if (d.get("id_ligne_bancaire") or "").strip():
                provenance.append(f"Ligne bancaire: {(d.get('id_ligne_bancaire') or '').strip()}")
            if candidat:
                adresse = (candidat.get("adresse_complete") or candidat.get("id_bien") or "").strip()
                score_txt = _safe_int(candidat.get("score"))
                if adresse:
                    provenance.append(f"Candidat SP08: {adresse} (score {score_txt}/100)")
            lignes.append(
                {
                    "id_depense": id_depense,
                    "date_depense": d.get("date_depense") or "",
                    "categorie": d.get("categorie") or "",
                    "libelle": d.get("libelle") or "",
                    "montant_centimes": montant_centimes,
                    "id_bien": d.get("id_bien") or "",
                    "fournisseur": d.get("fournisseur") or "",
                    "reference": d.get("reference") or "",
                    "notes": d.get("notes") or "",
                    "rapproche": _safe_int(d.get("rapproche")),
                    "id_ligne_bancaire": d.get("id_ligne_bancaire") or "",
                    "impact_euros": abs(montant_centimes) / 100,
                    "qualite_preuve": qualite,
                    "rattachement": {
                        "statut": suggestion.get("statut") or "a_verifier",
                        "score": suggestion.get("score"),
                        "raison": suggestion.get("raison") or "",
                        "ambiguite": suggestion.get("ambiguite") or "",
                        "action_humaine": suggestion.get("action_humaine") or "",
                        "preuves": suggestion.get("preuves") or [],
                        "candidat": candidat,
                    },
                    "provenance": provenance,
                }
            )
        lignes.sort(key=_priorite_depense_sans_bien)
        for idx, ligne in enumerate(lignes, start=1):
            ligne["priorite_rang"] = idx
            ligne["priorite"] = f"P{idx}"
        resultat["lignes"] = lignes
        resultat["top_prioritaires"] = lignes[:3]
        resultat["liste_partielle"] = resultat["total"] > len(lignes)
    except Exception:
        resultat["erreur"] = "Contrôle des dépenses sans bien indisponible."
    return resultat

def _documents_obligatoires_manquants(dossier_p5: dict, limite: int = 10) -> dict:
    resultat = {
        "manquants": 0,
        "incertains": 0,
        "evaluables": 0,
        "biens_controles": 0,
        "biens_ignores_mode_suivi": 0,
        "lignes": [],
        "premier_bien_incertain": "",
        "liste_partielle": False,
        "erreur": "",
    }
    try:

        index_modes = _index_modes_suivi_biens(dossier_p5)
        for bien in dossier_p5.get("biens") or []:
            id_bien = (bien.get("id_bien") or "").strip()
            if not id_bien:
                continue
            mode_bien = index_modes.get(id_bien) or _mode_suivi_dossier(dossier_p5)
            if not _controle_visible(mode_bien, "documents", "document"):
                resultat["biens_ignores_mode_suivi"] += 1
                continue
            checklist = construire_checklist_bien(id_bien)
            score = checklist.get("score_preuve") or {}
            resultat["biens_controles"] += 1
            resultat["manquants"] += _safe_int(score.get("manquant"))
            resultat["incertains"] += _safe_int(score.get("incertain"))
            resultat["evaluables"] += _safe_int(score.get("evaluables"))
            if _safe_int(score.get("incertain")) > 0 and not resultat["premier_bien_incertain"]:
                resultat["premier_bien_incertain"] = id_bien
            for obligation in checklist.get("obligations_actives") or []:
                if obligation.get("statut_preuve") != "manquant":
                    continue
                if len(resultat["lignes"]) >= int(limite):
                    break
                resultat["lignes"].append({
                    "id_bien": id_bien,
                    "bien": bien.get("adresse_complete") or id_bien,
                    "mode_suivi": mode_bien,
                    "type_document": obligation.get("label") or obligation.get("type_technique") or "",
                    "raison": obligation.get("raison_preuve") or obligation.get("raison_statut") or "",
                })
            if resultat["manquants"] > len(resultat["lignes"]):
                resultat["liste_partielle"] = True
    except Exception:
        resultat["erreur"] = "Contrôle des documents obligatoires indisponible."
    return resultat

def chemin_comptes_exercices() -> str:
    """Documentation retirée de la version publique."""
    import modules
    import navigation
    finances = next(titre for cle, titre, _ in navigation._REPARTITION if cle == "finances")
    rubrique = next(titre for titre, cles in navigation.SOUS_GROUPES["finances"]
                    if "compta_cloture" in cles and "compta_hub" in cles)
    page = "compta_cloture" if modules.module_actif("compta_ailleurs") else "compta_hub"
    libelle_page = navigation._ENTREES[page][1]
    libelle_cible = navigation._ENTREES["compta_socle"][1]
    return f"{finances} › {rubrique} › {libelle_page}, lien « {libelle_cible} »"

def _construire_controle_qualite_fiscale(
    dossier_p5: dict,
    cockpit: dict | None,
    preuves: dict,
    erreur: str = "",
) -> dict:
    statut = "pret"
    points: list[dict] = []
    id_societe = (dossier_p5.get("societe") or {}).get("id_societe") or ""
    annee = int(dossier_p5.get("annee") or 0)
    mode_suivi = _mode_suivi_dossier(dossier_p5)

    contexte_gestes: dict = {
        "exercice": preuves.get("exercice") or {},
        "mouvements": preuves.get("mouvements_bancaires") or {},
        "premier_justificatif": next(
            (d.get("id_document") for d in (preuves.get("documents_sans_mouvement") or [])
             if d.get("id_document")),
            "",
        ),
        "premiere_regularisation": (preuves.get("regularisations") or {}).get("premiere") or "",
    }

    def ajouter_point(
        statut_point: str,
        code: str,
        titre: str,
        detail: str,
        compteur: int = 0,
        impact_centimes: int = 0,
        provenance: list[str] | None = None,
        autoriser_controle_bien: bool = False,
    ) -> None:
        nonlocal statut
        categorie, type_signal = _QUALITE_SIGNAUX_PAR_CODE.get(
            code,
            ("fiscal", "fiscalite_profonde"),
        )
        visible = _controle_visible(mode_suivi, categorie, type_signal)
        if not visible and autoriser_controle_bien:
            visible = _controle_visible_pour_un_bien(dossier_p5, categorie, type_signal)
        if not visible:
            return
        ctx_point = dict(contexte_gestes)
        ctx_point["impact_centimes"] = impact_centimes
        action = _action_point_qualite(code, id_societe, annee, ctx_point)
        point = _point_qualite(
            statut_point,
            code,
            titre,
            detail,
            compteur=compteur,
            action_label=action["action_label"],
            action_url=action["action_url"],
            provenance=provenance,
            impact_centimes=impact_centimes,
            phrase=phrase_point(code, compteur, ctx_point, annee),
            a_faire=action["a_faire"],
        )
        points.append(point)
        statut = _escalader_qualite(statut, point["statut"])

    statut_p5 = dossier_p5.get("statut") or ""
    if statut_p5 == "non_prete":
        ajouter_point(
            "bloquant",
            "socle_fiscal_p5",
            "Données de la société incomplètes",
            "Des données indispensables de la société manquent : la consultation reste possible, sans avis automatique.",
            compteur=len(dossier_p5.get("manques") or []),
        )
    elif statut_p5 in {"a_completer", "a_verifier"}:
        ajouter_point(
            "a_verifier",
            "socle_fiscal_p5",
            "Données de la société à vérifier",
            "Des manques ou des alertes restent à voir avant toute déclaration.",
            compteur=len(dossier_p5.get("manques") or []) + len(dossier_p5.get("alertes") or []),
        )

    if erreur:
        ajouter_point(
            "a_verifier",
            "cockpit_indisponible",
            "Contrôle des pièces indisponible",
            "Les contrôles de pièces n'ont pas pu être chargés : rechargez la page ; si le message revient, vérifiez à la main avant de déclarer.",
            compteur=1,
        )

    exercice = preuves.get("exercice") or {}
    if not exercice.get("id_exercice"):

        situation = situation_exercice_manquant(id_societe, annee)
        if situation["cas"] == "creer":
            detail_exercice = (
                f"Aucun exercice comptable ne couvre {annee} : créez-le depuis "
                f"{chemin_comptes_exercices()} (bouton « {libelle_bouton_creer_exercice(annee)} »), "
                "puis passez-le à « ouvert » avec « Mettre à jour »."
            )
        elif situation["cas"] == "creer_avant":
            detail_exercice = (
                f"Aucun exercice comptable ne couvre {annee} : créez d'abord l'exercice "
                f"{situation['annee_bouton']} depuis {chemin_comptes_exercices()}, puis les suivants."
            )
        else:
            detail_exercice = situation["message"]
        ajouter_point(
            "bloquant",
            "exercice_manquant",
            "Exercice comptable manquant",
            detail_exercice,
            compteur=1,
        )
    elif exercice.get("statut") == "a_verifier":
        ajouter_point(
            "bloquant",
            "exercice_a_arbitrer",
            "Exercice à vérifier",
            f"L'exercice est encore « à vérifier » : passez-le à « ouvert » avec « Mettre à jour » depuis {chemin_comptes_exercices()}.",
            compteur=1,
        )

    if _safe_int(preuves.get("comptes_total")) == 0:
        ajouter_point(
            "bloquant",
            "compte_bancaire_manquant",
            "Compte bancaire manquant",
            "Aucun compte bancaire actif n'est rattaché à la société.",
            compteur=1,
        )

    mouvements = preuves.get("mouvements_bancaires") or {}
    if _safe_int(mouvements.get("a_verifier")) > 0:
        ajouter_point(
            "a_verifier",
            "mouvements_bancaires_a_rattacher",
            "Mouvements bancaires à rattacher",
            (
                f"{_safe_int(mouvements.get('sans_compte'))} sans compte, "
                f"{_safe_int(mouvements.get('sans_exercice'))} sans exercice, "
                f"{pluriel(mouvements.get('incoherences'), 'incohérence', 'incohérences')}."
            ),
            compteur=_safe_int(mouvements.get("a_verifier")),
        )

    releve = preuves.get("releve_bancaire") or {}
    if _safe_int(releve.get("non_rapproches")) > 0:
        ajouter_point(
            "a_verifier",
            "releve_bancaire_non_rapproche",
            "Relevé bancaire non rapproché",
            (
                f"{_safe_int(releve.get('non_rapproches'))} ligne bancaire reste non rapprochée."
                if _safe_int(releve.get("non_rapproches")) == 1
                else f"{_safe_int(releve.get('non_rapproches'))} lignes bancaires restent non rapprochées."
            ),
            compteur=_safe_int(releve.get("non_rapproches")),
        )

    flux = preuves.get("flux_locatifs") or {}
    if _safe_int(flux.get("non_rapproches")) > 0:
        ajouter_point(
            "a_verifier",
            "flux_non_rapproches",
            "Loyers encaissés non rapprochés",
            (
                f"{_safe_int(flux.get('non_rapproches'))} loyer encaissé à rapprocher de la banque."
                if _safe_int(flux.get("non_rapproches")) == 1
                else f"{_safe_int(flux.get('non_rapproches'))} loyers encaissés à rapprocher de la banque."
            ),
            compteur=_safe_int(flux.get("non_rapproches")),
            autoriser_controle_bien=True,
        )

    justifs = preuves.get("justificatifs") or {}
    if _safe_int(justifs.get("sans_mouvement")) > 0:
        ajouter_point(
            "a_verifier",
            "justificatifs_sans_mouvement",
            "Justificatifs sans mouvement",
            (
                f"{_safe_int(justifs.get('sans_mouvement'))} justificatif avec montant n'est rapproché d'aucun mouvement bancaire."
                if _safe_int(justifs.get("sans_mouvement")) == 1
                else f"{_safe_int(justifs.get('sans_mouvement'))} justificatifs avec montant ne sont rapprochés d'aucun mouvement bancaire."
            ),
            compteur=_safe_int(justifs.get("sans_mouvement")),
            autoriser_controle_bien=True,
        )

    regularisations = preuves.get("regularisations") or {}
    if _safe_int(regularisations.get("a_rapprocher")) > 0:
        ajouter_point(
            "a_verifier",
            "regularisations_a_rapprocher",
            "Régularisations à rapprocher",
            (
                f"{_safe_int(regularisations.get('a_rapprocher'))} régularisation reste à contrôler."
                if _safe_int(regularisations.get("a_rapprocher")) == 1
                else f"{_safe_int(regularisations.get('a_rapprocher'))} régularisations restent à contrôler."
            ),
            compteur=_safe_int(regularisations.get("a_rapprocher")),
            autoriser_controle_bien=True,
        )

    if _controle_visible(mode_suivi, "comptabilite", "paiement_tiers"):
        depenses_sans_bien = _depenses_sans_bien(id_societe, annee)
    else:
        depenses_sans_bien = {
            "total": 0,
            "erreur": "",
            "top_prioritaires": [],
            "impact_total_centimes": 0,
            "liste_partielle": False,
        }
    if depenses_sans_bien["erreur"]:
        ajouter_point(
            "a_verifier",
            "depenses_sans_bien_indisponible",
            "Dépenses sans bien non contrôlées",
            depenses_sans_bien["erreur"],
            compteur=1,
        )
    elif depenses_sans_bien["total"] > 0:
        top_prioritaires = depenses_sans_bien.get("top_prioritaires") or []
        impact_total = _safe_int(depenses_sans_bien.get("impact_total_centimes"))
        detail_prioritaire = ""
        provenance = []
        if top_prioritaires:
            top = top_prioritaires[0]
            qualite = ((top.get("qualite_preuve") or {}).get("label") or "aucun bien sûr à proposer")
            nom_depense = (top.get("libelle") or "").strip() or (top.get("fournisseur") or "").strip() or "dépense"
            date_depense = _fr(top.get("date_depense")) if top.get("date_depense") else ""
            detail_prioritaire = (
                f" À traiter d'abord : {date_depense + ' ' if date_depense else ''}{nom_depense} "
                f"({euros_fr(abs(_safe_int(top.get('montant_centimes'))))}) : {qualite}."
            )
            provenance = list(top.get("provenance") or [])
        ajouter_point(
            "a_verifier",
            "depenses_sans_bien",
            "Dépenses sans bien",
            (
                "Ces dépenses ne sont affectées à aucun bien."
                f"{detail_prioritaire}"
            ),
            compteur=depenses_sans_bien["total"],
            impact_centimes=impact_total,
            provenance=provenance,
        )

    if _controle_visible_pour_dossier_ou_bien(dossier_p5, "documents", "document"):
        documents_obligatoires = _documents_obligatoires_manquants(dossier_p5)
    else:
        documents_obligatoires = {
            "manquants": 0,
            "incertains": 0,
            "evaluables": 0,
            "biens_controles": 0,
            "biens_ignores_mode_suivi": 0,
            "erreur": "",
            "lignes": [],
            "liste_partielle": False,
        }
    contexte_gestes["bien_documents_manquants"] = next(
        (ligne.get("id_bien") for ligne in (documents_obligatoires.get("lignes") or [])
         if ligne.get("id_bien")),
        "",
    )
    contexte_gestes["bien_documents_incertains"] = documents_obligatoires.get("premier_bien_incertain") or ""
    if documents_obligatoires["erreur"]:
        ajouter_point(
            "a_verifier",
            "documents_obligatoires_indisponibles",
            "Documents manquants non contrôlés",
            documents_obligatoires["erreur"],
            compteur=1,
            autoriser_controle_bien=True,
        )
    elif documents_obligatoires["manquants"] > 0:
        provenance = []
        if documents_obligatoires.get("lignes"):
            premier = documents_obligatoires["lignes"][0]
            provenance.append(
                f"Premier manque: {premier.get('id_bien') or ''} / {premier.get('type_document') or ''}".strip(" /")
            )
        ajouter_point(
            "a_verifier",
            "documents_manquants",
            "Documents manquants",
            (
                "1 pièce obligatoire n'est pas prouvée par les documents rattachés."
                if documents_obligatoires["manquants"] == 1
                else f"{documents_obligatoires['manquants']} pièces obligatoires ne sont pas prouvées par les documents rattachés."
            ),
            compteur=documents_obligatoires["manquants"],
            provenance=provenance,
            autoriser_controle_bien=True,
        )
    elif documents_obligatoires["incertains"] > 0:
        ajouter_point(
            "a_verifier",
            "documents_a_verifier",
            "Documents à vérifier",
            (
                "1 pièce existe mais reste incertaine."
                if documents_obligatoires["incertains"] == 1
                else f"{documents_obligatoires['incertains']} pièces existent mais restent incertaines."
            ),
            compteur=documents_obligatoires["incertains"],
            autoriser_controle_bien=True,
        )

    if not points:
        if mode_suivi != "suivi_complet":
            statut = "a_verifier"
            action_reduit = _action_point_qualite("mode_suivi_reduit", id_societe, annee)
            points.append(_point_qualite(
                "a_verifier",
                "mode_suivi_reduit",
                "Contrôle limité par le mode de suivi",
                "Avec ce mode de suivi, les contrôles détaillés ne sont pas faits : aucune conclusion fiscale automatique.",
                0,
                action_label=action_reduit["action_label"],
                action_url=action_reduit["action_url"],
                phrase=phrase_point("mode_suivi_reduit", 0, None, annee),
                a_faire=action_reduit["a_faire"],
            ))
        else:
            points.append(_point_qualite(
                "pret",
                "reserve_prioritaire_absente",
                "Aucune réserve prioritaire",
                "Ces contrôles ne remplacent pas votre vérification avant déclaration.",
                0,
                action_label="Voir la préparation fiscale",
                action_url=f"/fiscal/preparation?annee={annee}",
            ))

    points_non_prets = [p for p in points if p.get("statut") != "pret"]
    points_non_prets_tries = sorted(points_non_prets, key=_score_priorite_point, reverse=True)
    causes_principales = points_non_prets_tries[:3]

    preuves_manquantes = []
    for doc in (documents_obligatoires.get("lignes") or [])[:5]:
        preuves_manquantes.append(
            {
                "type": "document",
                "label": doc.get("type_document") or "Document obligatoire",
                "detail": f"{doc.get('id_bien') or ''} - {doc.get('raison') or ''}".strip(" -"),
                "action_label": "Completer les documents",
                "action_url": "/documents",
            }
        )
    if _safe_int(justifs.get("sans_mouvement")) > 0:
        preuves_manquantes.append(
            {
                "type": "justificatif",
                "label": "Justificatifs a rapprocher",
                "detail": f"{_safe_int(justifs.get('sans_mouvement'))} justificatif(s) sans mouvement rapproche",
                "action_label": "Traiter les rapprochements",
                "action_url": _safe_url(_action_point_qualite("justificatifs_sans_mouvement", id_societe, annee, contexte_gestes)["action_url"]),
            }
        )

    reserves_export = []
    if statut != "pret":
        reserves_export.append(
            f"Reserve qualite fiscale ({statut}) : usage fiscal soumis a verification humaine."
        )
        for cause in causes_principales:
            action = cause.get("action_label") or "Verifier"
            url = cause.get("action_url") or ""
            bloc = f"{cause.get('statut')} - {cause.get('titre')} - {cause.get('detail')}"
            if url:
                bloc = f"{bloc} | Action: {action} ({url})"
            reserves_export.append(bloc)
        for dep in (depenses_sans_bien.get("top_prioritaires") or [])[:3]:
            qualite = ((dep.get("qualite_preuve") or {}).get("label") or "aucun bien sûr à proposer")
            montant = abs(_safe_int(dep.get("montant_centimes"))) / 100
            reserves_export.append(
                f"Depense sans bien prioritaire {dep.get('priorite')}: {dep.get('id_depense')} - "
                f"{montant:.2f} EUR - {qualite}"
            )
        if depenses_sans_bien.get("liste_partielle"):
            reserves_export.append(
                "Liste depenses sans bien partielle dans cet export : ouvrir la file de rattachement pour le detail complet."
            )
        if documents_obligatoires.get("liste_partielle"):
            reserves_export.append(
                "Liste documents manquants partielle dans cet export : ouvrir les documents pour le detail complet."
            )

    return {
        "statut": statut,
        "statut_libelle": LIBELLES_QUALITE_FISCALE[statut],
        "mention": MENTION_QUALITE_FISCALE,
        "mode_suivi": mode_suivi,
        "points": points,
        "causes_principales": causes_principales,
        "preuves_manquantes": preuves_manquantes,
        "synthese_statuts": _synthese_statuts_qualite(statut, points),
        "depenses_sans_bien": depenses_sans_bien,
        "documents_obligatoires": documents_obligatoires,
        "reserves_export": reserves_export,
    }

def _statut_depuis_p5(dossier_p5: dict) -> str:
    statut_p5 = dossier_p5.get("statut") or ""
    if statut_p5 == "non_prete":
        return "manquant"
    if statut_p5 == "a_completer":
        return "manquant"
    if statut_p5 == "a_verifier":
        return "a_verifier"
    return "pret"

def _construire_controles(
    dossier_p5: dict,
    cockpit: dict | None,
    erreur: str = "",
    compteurs_visibles: dict | None = None,
    documents_sans_mouvement_visibles: list[dict] | None = None,
) -> tuple[str, list[str]]:
    mode_suivi = _mode_suivi_dossier(dossier_p5)
    fiscal_visible = _controle_visible(mode_suivi, "fiscal", "fiscalite_profonde")
    statut = _statut_depuis_p5(dossier_p5) if fiscal_visible else "pret"
    controles: list[str] = []

    if fiscal_visible:
        for manque in dossier_p5.get("manques") or []:
            controles.append(f"P5.04 - {manque}")
        for alerte in dossier_p5.get("alertes") or []:
            controles.append(f"P5.04 - {alerte}")

    surcharge_bien_p6 = any(
        _surcharge_bien_ouvre_controle(dossier_p5, categorie, type_signal)
        for categorie, type_signal in (
            ("documents", "document"),
            ("operations", "rapprochement_bancaire"),
            ("loyers", "regularisation_charges"),
        )
    )
    if mode_suivi in {"suivi_locatif_limite", "suivi_patrimonial_veille"} and not surcharge_bien_p6:
        controles.append(
            "Preparation fiscale assistee limitee par le mode de suivi : controles P6 profonds masques, verification humaine requise."
        )
        return _escalader(statut, "a_verifier"), controles

    if erreur:
        controles.append(erreur)
        statut = _escalader(statut, "a_verifier")
        return statut, controles

    if not cockpit:
        controles.append("Cockpit P6 indisponible : preparation a verifier.")
        statut = _escalader(statut, "a_verifier")
        return statut, controles

    exercice = _exercice_resume(cockpit.get("exercice"))
    if not exercice["id_exercice"]:
        controles.append("Exercice comptable P6 manquant ou hors periode.")
        statut = _escalader(statut, "manquant")
    elif exercice["statut"] == "a_verifier":
        controles.append("Exercice comptable P6 a arbitrer avant usage fiscal.")
        statut = _escalader(statut, "a_arbitrer")

    statut_cockpit = cockpit.get("statut_global") or ""
    if statut_cockpit in LIBELLES_READINESS:
        statut = _escalader(statut, statut_cockpit)

    compteurs = compteurs_visibles if compteurs_visibles is not None else (cockpit.get("compteurs") or {})
    alimentation = compteurs.get("alimentation_bancaire") or {}
    flux = compteurs.get("flux") or {}
    regularisations = compteurs.get("regularisations") or {}
    releve = compteurs.get("releve_bancaire") or {}

    if _safe_int(alimentation.get("a_verifier")) > 0:
        controles.append(
            "Mouvements bancaires a rattacher : "
            f"{_safe_int(alimentation.get('sans_compte'))} sans compte, "
            f"{_safe_int(alimentation.get('sans_exercice'))} sans exercice, "
            f"{_safe_int(alimentation.get('incoherences'))} incoherence(s)."
        )
        statut = _escalader(statut, "a_verifier")

    if _safe_int(flux.get("non_rapproches")) > 0:
        controles.append(
            f"Flux encaisses non rapproches : {_safe_int(flux.get('non_rapproches'))}."
        )
        statut = _escalader(statut, "a_verifier")

    if _safe_int(releve.get("non_rapproches")) > 0:
        controles.append(
            f"Releves bancaires non rapproches : {_safe_int(releve.get('non_rapproches'))}."
        )
        statut = _escalader(statut, "a_verifier")

    documents_sans_mouvement = (
        documents_sans_mouvement_visibles
        if documents_sans_mouvement_visibles is not None
        else (cockpit.get("documents_sans_mouvement") or [])
    )
    if documents_sans_mouvement:
        controles.append(
            f"Justificatifs sans mouvement rapproche : {len(documents_sans_mouvement)}."
        )
        statut = _escalader(statut, "a_verifier")

    if _safe_int(regularisations.get("a_rapprocher")) > 0 and _controle_visible_pour_dossier_ou_bien(
        dossier_p5,
        "loyers",
        "regularisation_charges",
    ):
        controles.append(
            f"Regularisations a rapprocher : {_safe_int(regularisations.get('a_rapprocher'))}."
        )
        statut = _escalader(statut, "a_verifier")

    if mode_suivi == "suivi_complet":
        for action in cockpit.get("actions") or []:
            titre = (action.get("titre") or "").strip()
            detail = (action.get("detail") or "").strip()
            statut_action = action.get("statut") or "a_verifier"
            if statut_action != "pret" and titre:
                controles.append(f"{titre} - {detail}")

    if not controles:
        controles.append("Controles P6 disponibles : preparation a verifier humainement.")

    return statut, controles

def _resumer_preuves(dossier_p5: dict, cockpit: dict | None, erreur: str = "") -> dict:
    mode_suivi = _mode_suivi_dossier(dossier_p5)
    annee = int((dossier_p5 or {}).get("annee") or 0)
    compteurs = dict((cockpit or {}).get("compteurs") or {})
    flux_visibles = _compteurs_flux_visibles(dossier_p5, annee)
    regularisations_visibles = _compteurs_regularisations_visibles(dossier_p5, annee)
    documents_visibles = _compteurs_documents_visibles(dossier_p5, annee)
    if flux_visibles is not None:
        compteurs["flux"] = flux_visibles
    if regularisations_visibles is not None:
        compteurs["regularisations"] = regularisations_visibles
    if documents_visibles is not None:
        compteurs["documents"] = documents_visibles
    documents_sans_mouvement = _filtrer_documents_sans_mouvement(
        dossier_p5,
        (cockpit or {}).get("documents_sans_mouvement") or [],
    )
    mouvements_prioritaires = _filtrer_lignes_bien_par_mode(
        dossier_p5,
        (cockpit or {}).get("mouvements_prioritaires") or [],
        "operations",
        "rapprochement_bancaire",
    )
    statut, controles = _construire_controles(
        dossier_p5,
        cockpit,
        erreur,
        compteurs_visibles=compteurs,
        documents_sans_mouvement_visibles=documents_sans_mouvement,
    )
    alimentation = compteurs.get("alimentation_bancaire") or {}
    flux = compteurs.get("flux") or {}
    documents = compteurs.get("documents") or {}
    regularisations = compteurs.get("regularisations") or {}
    releve = compteurs.get("releve_bancaire") or {}

    preuves = {
        "statut": statut,
        "statut_libelle": LIBELLES_READINESS[statut],
        "mention": MENTION_PREUVES,
        "mode_suivi": mode_suivi,
        "modes_suivi_biens": _modes_suivi_biens(dossier_p5),
        "exercice": _exercice_resume((cockpit or {}).get("exercice")),
        "comptes_total": len(((cockpit or {}).get("socle") or {}).get("comptes") or []),
        "mouvements_bancaires": {
            "total": _safe_int(alimentation.get("total_mouvements")),
            "rattaches_compte_exercice": _safe_int(alimentation.get("rattaches_compte_exercice")),
            "a_verifier": _safe_int(alimentation.get("a_verifier")),
            "sans_compte": _safe_int(alimentation.get("sans_compte")),
            "sans_exercice": _safe_int(alimentation.get("sans_exercice")),
            "incoherences": _safe_int(alimentation.get("incoherences")),
        },
        "flux_locatifs": {
            "encaisses": _safe_int(flux.get("encaisses")),
            "rapproches": _safe_int(flux.get("rapproches")),
            "non_rapproches": _safe_int(flux.get("non_rapproches")),
            "montant_encaisse_centimes": _safe_int(flux.get("montant_encaisse_centimes")),
        },
        "justificatifs": {
            "total": _safe_int(documents.get("total")),
            "avec_montant": _safe_int(documents.get("avec_montant")),
            "sans_mouvement": len(documents_sans_mouvement),
        },
        "regularisations": {
            "total": _safe_int(regularisations.get("total")),
            "a_rapprocher": _safe_int(regularisations.get("a_rapprocher")),
            "premiere": regularisations.get("premiere") or "",
        },
        "releve_bancaire": {
            "total": _safe_int(releve.get("total")),
            "rapproches": _safe_int(releve.get("rapproches")),
            "non_rapproches": _safe_int(releve.get("non_rapproches")),
        },
        "controles": controles,
        "mouvements_a_verifier": (cockpit or {}).get("mouvements_alimentation_a_verifier") or [],
        "mouvements_prioritaires": mouvements_prioritaires,
        "documents_sans_mouvement": documents_sans_mouvement,
    }

    if not _controle_visible(mode_suivi, "banque", "socle_bancaire"):
        preuves["exercice"] = _exercice_resume(None)
        preuves["comptes_total"] = 0

    if not _controle_visible_pour_dossier_ou_bien(dossier_p5, "operations", "rapprochement_bancaire"):
        preuves["mouvements_bancaires"] = {
            "total": 0,
            "rattaches_compte_exercice": 0,
            "a_verifier": 0,
            "sans_compte": 0,
            "sans_exercice": 0,
            "incoherences": 0,
        }
        preuves["flux_locatifs"] = {
            "encaisses": 0,
            "rapproches": 0,
            "non_rapproches": 0,
            "montant_encaisse_centimes": 0,
        }
        preuves["releve_bancaire"] = {"total": 0, "rapproches": 0, "non_rapproches": 0}
        preuves["justificatifs"]["sans_mouvement"] = 0
        preuves["mouvements_a_verifier"] = []
        preuves["mouvements_prioritaires"] = []
        preuves["documents_sans_mouvement"] = []

    if not _controle_visible_pour_dossier_ou_bien(dossier_p5, "loyers", "regularisation_charges"):
        preuves["regularisations"] = {"total": 0, "a_rapprocher": 0}

    preuves["controle_qualite_fiscale"] = _construire_controle_qualite_fiscale(
        dossier_p5,
        cockpit,
        preuves,
        erreur,
    )
    return preuves

_ETATS_FICHE = {
    "pret": {"label": "Prêt", "couleur": "success"},
    "a_verifier": {"label": "À vérifier", "couleur": "warning"},
    "bloquant": {"label": "Bloquant", "couleur": "danger"},
}

_STATUT_EXERCICE_LISIBLE = {
    "a_verifier": "à valider",
    "ouvert": "ouvert",
    "clos": "clos",
}

def _libelle_mode_suivi(mode) -> str:
    """Documentation retirée de la version publique."""
    try:
        from db.core import impact_mode_suivi  # noqa: PLC0415
        return impact_mode_suivi(mode)["label"]
    except Exception:
        return str(mode or "")

def _phrases_pieces_et_rapprochements(preuves: dict) -> list[str]:
    """Documentation retirée de la version publique."""
    phrases: list[str] = []
    exercice = preuves.get("exercice") or {}
    if exercice.get("id_exercice"):
        statut = _STATUT_EXERCICE_LISIBLE.get(exercice.get("statut") or "", exercice.get("statut") or "")
        nom = exercice.get("libelle") or exercice.get("id_exercice")
        phrases.append(f"Exercice « {nom} » : {statut}" if statut else f"Exercice « {nom} »")
    flux = preuves.get("flux_locatifs") or {}
    if _safe_int(flux.get("encaisses")) > 0:
        phrases.append(
            f"{pluriel(flux.get('rapproches'), 'loyer rapproché', 'loyers rapprochés')} "
            f"sur {pluriel(flux.get('encaisses'), 'encaissé', 'encaissés')}"
        )
    releve = preuves.get("releve_bancaire") or {}
    if _safe_int(releve.get("total")) > 0:
        phrases.append(
            f"{pluriel(releve.get('rapproches'), 'relevé rapproché', 'relevés rapprochés')} "
            f"sur {_safe_int(releve.get('total'))}"
        )
    mouvements = preuves.get("mouvements_bancaires") or {}
    if _safe_int(mouvements.get("total")) > 0:
        phrases.append(
            f"{pluriel(mouvements.get('rattaches_compte_exercice'), 'mouvement bancaire rattaché', 'mouvements bancaires rattachés')} "
            f"sur {_safe_int(mouvements.get('total'))}"
        )
    justifs = preuves.get("justificatifs") or {}
    if _safe_int(justifs.get("total")) > 0:
        phrases.append(
            f"{pluriel(justifs.get('total'), 'justificatif', 'justificatifs')}, "
            f"dont {_safe_int(justifs.get('sans_mouvement'))} sans paiement associé"
        )
    regul = preuves.get("regularisations") or {}
    if _safe_int(regul.get("total")) > 0:
        rapprochees = max(0, _safe_int(regul.get("total")) - _safe_int(regul.get("a_rapprocher")))
        phrases.append(
            f"{pluriel(rapprochees, 'régularisation rapprochée', 'régularisations rapprochées')} "
            f"sur {_safe_int(regul.get('total'))}"
        )
    return phrases

def construire_fiche_preparation(dossier: dict) -> dict:
    """Documentation retirée de la version publique."""
    societe = dossier.get("societe") or {}
    id_societe = societe.get("id_societe") or ""
    annee = _safe_int(dossier.get("annee"))
    preuves = dossier.get("preuves_p6") or {}
    cq = preuves.get("controle_qualite_fiscale") or {}
    mode_suivi = _mode_suivi_dossier(dossier)

    points: list[dict] = []

    details = [d for d in dossier.get("details_manques") or [] if d.get("gravite") != "information"]
    if details and _controle_visible(mode_suivi, "fiscal", "fiscalite_profonde"):
        for detail in details:
            geste = geste_donnee_base(detail, id_societe, annee)
            points.append({
                "famille": "donnees_de_base",
                "code": detail.get("code") or "",
                "statut": "bloquant" if detail.get("gravite") == "bloquant" else "a_verifier",
                "phrase": phrase_donnee_base(detail, annee),
                "bouton": geste["bouton"],
                "url": _safe_url(geste["url"]),
                "a_faire": geste["a_faire"],
            })
    for point in cq.get("points") or []:
        code = point.get("code") or ""
        if point.get("statut") == "pret" or code == "reserve_prioritaire_absente":
            continue
        if code == "socle_fiscal_p5" and details:
            continue
        points.append({
            "famille": "donnees_de_base" if code in ("socle_fiscal_p5", "mode_suivi_reduit") else "pieces",
            "code": code,
            "statut": point.get("statut") if point.get("statut") in ("bloquant", "a_verifier") else "a_verifier",
            "phrase": point.get("phrase") or point.get("titre") or "",
            "bouton": point.get("action_label") or "",
            "url": _safe_url(point.get("action_url") or ""),
            "a_faire": point.get("a_faire") or "",
        })

    for point in points:
        if not point["url"] and not point["a_faire"]:
            point["a_faire"] = "ouvrir la page concernée et vérifier ce point à la main."
        if point["url"]:
            point["a_faire"] = ""
    ordre = {"bloquant": 0, "a_verifier": 1}
    points.sort(key=lambda p: ordre.get(p["statut"], 1))

    nb_bloquants = sum(1 for p in points if p["statut"] == "bloquant")
    nb_a_verifier = sum(1 for p in points if p["statut"] == "a_verifier")
    etat = "bloquant" if nb_bloquants else ("a_verifier" if nb_a_verifier else "pret")
    slug = slug_ancre(id_societe)
    mode_societe = preuves.get("mode_suivi") or mode_suivi
    suivi_biens = [
        {"bien": item.get("bien") or item.get("id_bien") or "",
         "libelle": _libelle_mode_suivi(item.get("mode_suivi"))}
        for item in (preuves.get("modes_suivi_biens") or [])
        if item.get("mode_suivi") and item.get("mode_suivi") != mode_societe
    ]
    return {
        "ancre": f"fiche-{slug}",
        "suivi_societe": _libelle_mode_suivi(mode_societe),
        "suivi_biens": suivi_biens,
        "ancre_points": f"points-{slug}",
        "etat": etat,
        "etat_libelle": _ETATS_FICHE[etat],
        "nb_bloquants": nb_bloquants,
        "nb_a_verifier": nb_a_verifier,
        "points": points,
        "pieces": _phrases_pieces_et_rapprochements(preuves),
    }

def enrichir_dossier_preparation(dossier_p5: dict) -> dict:
    """Documentation retirée de la version publique."""
    dossier = dict(dossier_p5)
    id_societe = (dossier.get("societe") or {}).get("id_societe") or ""
    annee = int(dossier.get("annee") or 0)
    cockpit = None
    erreur = ""
    try:
        cockpit = construire_cockpit_entite(id_societe, annee)
    except Exception:
        erreur = "Cockpit P6 indisponible : preparation a verifier."

    dossier["preuves_p6"] = _resumer_preuves(dossier, cockpit, erreur)

    dossier["fiche"] = construire_fiche_preparation(dossier)

    _purger_cache_modes_suivi(dossier)
    return dossier

def get_preparation_fiscale_assistee(id_societe, annee=None, resultat=None):
    """Documentation retirée de la version publique."""
    dossier = get_preparation_fiscale(id_societe, annee, resultat=resultat)
    if dossier is None:
        return None
    return enrichir_dossier_preparation(dossier)

def get_preparation_toutes_societes_assistee(annee=None, calculs_ir=None):
    """Documentation retirée de la version publique."""
    return [enrichir_dossier_preparation(d) for d in get_preparation_toutes_societes(annee, calculs_ir)]

def resumer_statuts_toutes_societes(annee=None, calculs_ir=None) -> dict:
    """Documentation retirée de la version publique."""
    dossiers = get_preparation_toutes_societes_assistee(annee, calculs_ir)
    compteurs = {"pret": 0, "a_verifier": 0, "bloquant": 0}
    societes_non_pretes = []
    statut_pire = None

    for dossier in dossiers:
        cq = ((dossier.get("preuves_p6") or {}).get("controle_qualite_fiscale") or {})
        statut = cq.get("statut") if cq.get("statut") in LIBELLES_QUALITE_FISCALE else "a_verifier"
        compteurs[statut] += 1
        statut_pire = _escalader_qualite(statut_pire or "pret", statut)
        if statut != "pret":
            societe = dossier.get("societe") or {}
            societes_non_pretes.append({
                "id_societe": societe.get("id_societe") or "",
                "nom_societe": societe.get("nom_societe") or societe.get("id_societe") or "",
                "statut": statut,
                "statut_libelle": LIBELLES_QUALITE_FISCALE[statut],
            })

    return {
        "statut_pire": statut_pire,
        "statut_pire_libelle": LIBELLES_QUALITE_FISCALE.get(statut_pire) if statut_pire else None,
        "nb_total": len(dossiers),
        "compteurs": compteurs,
        "societes_non_pretes": societes_non_pretes,
    }

def construire_export_csv_assistee(id_societe, annee=None):
    """Documentation retirée de la version publique."""
    export_p5 = construire_export_csv(id_societe, annee)
    if export_p5 is None:
        return None

    dossier = get_preparation_fiscale_assistee(id_societe, annee)
    if dossier is None:
        return None
    preuves = dossier["preuves_p6"]
    exercice = preuves["exercice"]
    mouvements = preuves["mouvements_bancaires"]
    flux = preuves["flux_locatifs"]
    justifs = preuves["justificatifs"]
    regularisations = preuves["regularisations"]
    releve = preuves["releve_bancaire"]
    controle_qualite = preuves.get("controle_qualite_fiscale") or {}
    depenses_sans_bien = controle_qualite.get("depenses_sans_bien") or {}
    documents_obligatoires = controle_qualite.get("documents_obligatoires") or {}
    causes_principales = controle_qualite.get("causes_principales") or []
    preuves_manquantes = controle_qualite.get("preuves_manquantes") or []
    mode_suivi = preuves.get("mode_suivi") or "suivi_complet"
    socle_bancaire_visible = _controle_visible(mode_suivi, "banque", "socle_bancaire")
    rapprochements_visibles = _controle_visible_pour_dossier_ou_bien(
        dossier,
        "operations",
        "rapprochement_bancaire",
    )
    documents_visibles = _controle_visible_pour_dossier_ou_bien(dossier, "documents", "document")
    regularisations_visibles = _controle_visible_pour_dossier_ou_bien(
        dossier,
        "loyers",
        "regularisation_charges",
    )

    lignes = []
    lignes.append("")
    lignes.append("Preuves P6;Cle;Valeur")
    lignes.append(f"Preuves P6;Mention;{_csv_cell(MENTION_PREUVES)}")
    lignes.append(f"Preuves P6;Mention preparation;{_csv_cell(MENTION_PREPARATION)}")
    lignes.append(f"Preuves P6;Statut readiness;{_csv_cell(preuves['statut'])}")
    lignes.append(f"Preuves P6;Mode de suivi;{_csv_cell(mode_suivi)}")
    if socle_bancaire_visible:
        lignes.append(f"Preuves P6;Exercice;{_csv_cell(exercice.get('libelle') or exercice.get('id_exercice') or 'manquant')}")
        lignes.append(f"Preuves P6;Periode exercice;{_csv_cell(exercice.get('date_debut'))} - {_csv_cell(exercice.get('date_fin'))}")
        lignes.append(f"Preuves P6;Statut exercice;{_csv_cell(exercice.get('statut') or 'manquant')}")
        lignes.append(f"Preuves P6;Comptes P6;{preuves['comptes_total']}")
    if rapprochements_visibles:
        lignes.append(f"Preuves P6;Mouvements bancaires total;{mouvements['total']}")
        lignes.append(f"Preuves P6;Mouvements rattaches compte exercice;{mouvements['rattaches_compte_exercice']}")
        lignes.append(f"Preuves P6;Mouvements a verifier;{mouvements['a_verifier']}")
        lignes.append(f"Preuves P6;Mouvements sans compte;{mouvements['sans_compte']}")
        lignes.append(f"Preuves P6;Mouvements sans exercice;{mouvements['sans_exercice']}")
        lignes.append(f"Preuves P6;Flux encaisses rapproches;{flux['rapproches']}")
        lignes.append(f"Preuves P6;Flux encaisses non rapproches;{flux['non_rapproches']}")
        lignes.append(f"Preuves P6;Releves bancaires non rapproches;{releve['non_rapproches']}")
        lignes.append(f"Preuves P6;Justificatifs sans mouvement;{justifs['sans_mouvement']}")
    if documents_visibles:
        lignes.append(f"Preuves P6;Justificatifs total;{justifs['total']}")
        lignes.append(f"Preuves P6;Justificatifs avec montant;{justifs['avec_montant']}")
    if regularisations_visibles:
        lignes.append(f"Preuves P6;Regularisations a rapprocher;{regularisations['a_rapprocher']}")
    for controle in preuves["controles"]:
        lignes.append(f"Preuves P6;Controle;{_csv_cell(controle)}")
    lignes.append("Preuves P6;Controle;Preparation a verifier humainement, ne remplace pas la declaration.")

    lignes.append("")
    lignes.append("Controle qualite fiscal;Cle;Valeur")
    lignes.append(f"Controle qualite fiscal;Mention;{_csv_cell(MENTION_QUALITE_FISCALE)}")
    lignes.append(f"Controle qualite fiscal;Statut;{_csv_cell(controle_qualite.get('statut') or 'a_verifier')}")
    lignes.append(f"Controle qualite fiscal;Depenses sans bien;{_safe_int(depenses_sans_bien.get('total'))}")
    lignes.append(f"Controle qualite fiscal;Documents manquants;{_safe_int(documents_obligatoires.get('manquants'))}")
    lignes.append(f"Controle qualite fiscal;Documents a verifier;{_safe_int(documents_obligatoires.get('incertains'))}")
    for cause in causes_principales:
        lignes.append(
            "Controle qualite fiscal;Cause principale;"
            f"{_csv_cell(cause.get('statut'))} - "
            f"{_csv_cell(cause.get('titre'))} - "
            f"{_csv_cell(cause.get('detail'))} - "
            f"{_csv_cell(cause.get('action_label'))} - "
            f"{_csv_cell(cause.get('action_url'))}"
        )
    for point in controle_qualite.get("points") or []:
        lignes.append(
            "Controle qualite fiscal;Point;"
            f"{_csv_cell(point.get('statut'))} - "
            f"{_csv_cell(point.get('titre'))} - "
            f"{_csv_cell(point.get('detail'))}"
        )
        if point.get("provenance"):
            for provenance in point.get("provenance")[:3]:
                lignes.append(f"Controle qualite fiscal;Provenance point;{_csv_cell(point.get('code'))} - {_csv_cell(provenance)}")
    for preuve in preuves_manquantes:
        lignes.append(
            "Controle qualite fiscal;Preuve manquante;"
            f"{_csv_cell(preuve.get('type'))} - "
            f"{_csv_cell(preuve.get('label'))} - "
            f"{_csv_cell(preuve.get('detail'))} - "
            f"{_csv_cell(preuve.get('action_url'))}"
        )
    for dep in depenses_sans_bien.get("top_prioritaires") or []:
        lignes.append(
            "Controle qualite fiscal;Depense sans bien prioritaire;"
            f"{_csv_cell(dep.get('priorite'))} - "
            f"{_csv_cell(dep.get('id_depense'))} - "
            f"{_csv_cell(dep.get('date_depense'))} - "
            f"{abs(_safe_int(dep.get('montant_centimes'))) / 100:.2f} EUR - "
            f"{_csv_cell((dep.get('qualite_preuve') or {}).get('label'))}"
        )
        rattachement = dep.get("rattachement") or {}
        candidat = rattachement.get("candidat") or {}
        if candidat:
            lignes.append(
                "Controle qualite fiscal;Depense sans bien candidat;"
                f"{_csv_cell(dep.get('id_depense'))} - "
                f"{_csv_cell(candidat.get('id_bien'))} - "
                f"{_csv_cell(candidat.get('adresse_complete'))} - "
                f"score {_safe_int(candidat.get('score'))}/100"
            )
        for provenance in dep.get("provenance") or []:
            lignes.append(
                "Controle qualite fiscal;Depense sans bien provenance;"
                f"{_csv_cell(dep.get('id_depense'))} - {_csv_cell(provenance)}"
            )
    for reserve in controle_qualite.get("reserves_export") or []:
        lignes.append(f"Controle qualite fiscal;Reserve export;{_csv_cell(reserve)}")
    lignes.append("Controle qualite fiscal;Limite;Consultation possible, usage fiscal a verifier manuellement.")

    return export_p5.rstrip("\r\n") + "\r\n" + "\r\n".join(lignes) + "\r\n"
