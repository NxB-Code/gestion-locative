"""Documentation retirée de la version publique."""
from __future__ import annotations

from typing import Any, Iterable

from db.core import get_db_context, mode_suivi_effectif, normaliser_mode_suivi

STATUT_COUVERT = "couvert"
STATUT_PARTIEL = "partiel"
STATUT_HORS_PERIMETRE = "hors_perimetre"

DOMAINE_LOCATIF = "locatif"
DOMAINE_BANCAIRE = "bancaire"
DOMAINE_PATRIMONIAL = "patrimonial_veille"
DOMAINE_ADMIN_REFERENCE = "admin_reference"

DOMAINES_NAVIGATION = (
    DOMAINE_LOCATIF,
    DOMAINE_BANCAIRE,
    DOMAINE_PATRIMONIAL,
    DOMAINE_ADMIN_REFERENCE,
)

_MODES_COUVERTS_PAR_DOMAINE = {
    DOMAINE_LOCATIF: {"suivi_complet", "suivi_locatif_limite"},
    DOMAINE_BANCAIRE: {"suivi_complet", "suivi_bancaire"},
    DOMAINE_PATRIMONIAL: {"suivi_complet", "suivi_patrimonial_veille"},
}

_LIBELLES_DOMAINES = {
    DOMAINE_LOCATIF: "locatif",
    DOMAINE_BANCAIRE: "bancaire",
    DOMAINE_PATRIMONIAL: "patrimonial / veille",
    DOMAINE_ADMIN_REFERENCE: "administration et referentiels",
}

def _valeurs_selection(valeurs: Any) -> list[str]:
    if valeurs is None:
        return []
    if isinstance(valeurs, str):
        candidats = valeurs.replace(";", ",").split(",")
    else:
        try:
            candidats = list(valeurs)
        except TypeError:
            candidats = [valeurs]

    resultat = []
    deja_vus = set()
    for valeur in candidats:
        texte = str(valeur or "").strip()
        if texte and texte not in deja_vus:
            resultat.append(texte)
            deja_vus.add(texte)
    return resultat

def _row_get(row: Any, key: str, default: Any = "") -> Any:
    if not row:
        return default
    if hasattr(row, "get"):
        return row.get(key, default)
    try:
        return row[key]
    except Exception:
        return default

def _adresse_bien(row: Any) -> str:
    return (
        _row_get(row, "adresse_complete")
        or _row_get(row, "adresse_numero_rue")
        or _row_get(row, "id_bien")
        or "Bien sans adresse"
    )

def _bien_couverture(row: Any) -> dict[str, Any]:
    try:
        mode = mode_suivi_effectif(bien=row, societe=row)
    except Exception:
        mode = normaliser_mode_suivi(None)

    return {
        "id_bien": _row_get(row, "id_bien", ""),
        "adresse": _adresse_bien(row),
        "id_societe": _row_get(row, "id_societe", ""),
        "nom_societe": (
            _row_get(row, "nom_societe")
            or _row_get(row, "id_societe")
            or "Societe non renseignee"
        ),
        "mode_effectif": mode,
    }

def _message_domaine(
    domaine: str,
    statut: str,
    nb_couverts: int,
    nb_total: int,
) -> str:
    libelle = _LIBELLES_DOMAINES.get(domaine, domaine)
    if domaine == DOMAINE_ADMIN_REFERENCE:
        return (
            "Les parametres, documents, biens, societes, recherche et diagnostics "
            "restent visibles pour comprendre ou corriger le perimetre."
        )
    if statut == STATUT_COUVERT:
        return f"Tous les biens de la selection sont couverts pour le domaine {libelle}."
    if statut == STATUT_PARTIEL:
        precision = (
            "Seul ce bien porte ce suivi."
            if nb_couverts == 1
            else "Seuls ces biens portent ce suivi."
        )
        return (
            f"Selection partielle : {nb_couverts} bien(s) sur {nb_total} sont "
            f"couverts pour le domaine {libelle}. {precision}"
        )
    return (
        f"Aucun bien de la selection n'est couvert pour le domaine {libelle}. "
        "Les donnees administratives restent visibles pour comprendre ou corriger "
        "le perimetre."
    )

def _ids_biens(biens: list[dict[str, Any]]) -> list[str]:
    return [str(b.get("id_bien") or "") for b in biens if b.get("id_bien")]

def _resume_domaine(domaine: str, biens: list[dict[str, Any]]) -> dict[str, Any]:
    if domaine == DOMAINE_ADMIN_REFERENCE:
        return {
            "domaine": domaine,
            "libelle": _LIBELLES_DOMAINES[domaine],
            "statut": STATUT_COUVERT,
            "biens_couverts": list(biens),
            "ids_biens_couverts": _ids_biens(biens),
            "biens_non_couverts": [],
            "ids_biens_non_couverts": [],
            "message": _message_domaine(domaine, STATUT_COUVERT, len(biens), len(biens)),
        }

    modes_couverts = _MODES_COUVERTS_PAR_DOMAINE[domaine]
    biens_couverts = [b for b in biens if b["mode_effectif"] in modes_couverts]
    biens_non_couverts = [b for b in biens if b["mode_effectif"] not in modes_couverts]

    if biens_couverts and biens_non_couverts:
        statut = STATUT_PARTIEL
    elif biens_couverts:
        statut = STATUT_COUVERT
    else:
        statut = STATUT_HORS_PERIMETRE

    return {
        "domaine": domaine,
        "libelle": _LIBELLES_DOMAINES[domaine],
        "statut": statut,
        "biens_couverts": biens_couverts,
        "ids_biens_couverts": _ids_biens(biens_couverts),
        "biens_non_couverts": biens_non_couverts,
        "ids_biens_non_couverts": _ids_biens(biens_non_couverts),
        "message": _message_domaine(domaine, statut, len(biens_couverts), len(biens)),
    }

def _selection_biens(conn: Any, ids_societes: list[str], ids_biens: list[str]) -> list[dict[str, Any]]:
    where = ["COALESCE(b.archive, 0) = 0"]
    params: list[Any] = []
    clauses_selection = []

    if ids_societes:
        clauses_selection.append(
            "b.id_societe IN ({})".format(",".join("?" for _ in ids_societes))
        )
        params.extend(ids_societes)
    if ids_biens:
        clauses_selection.append(
            "b.id_bien IN ({})".format(",".join("?" for _ in ids_biens))
        )
        params.extend(ids_biens)
    if clauses_selection:
        where.append("(" + " OR ".join(clauses_selection) + ")")

    rows = conn.execute(
        f"""
        SELECT b.id_bien, b.adresse_complete, b.id_societe,
               b.mode_suivi_override, s.nom_societe, s.mode_suivi_defaut
        FROM biens b
        LEFT JOIN societes s ON s.id_societe = b.id_societe
        WHERE {' AND '.join(where)}
        ORDER BY s.nom_societe, b.adresse_complete, b.id_bien
        """,
        tuple(params),
    ).fetchall()
    return [_bien_couverture(row) for row in rows]

def construire_couverture_navigation(
    conn: Any | None = None,
    *,
    ids_societes: Iterable[str] | str | None = None,
    ids_biens: Iterable[str] | str | None = None,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    societes_selection = _valeurs_selection(ids_societes)
    biens_selection = _valeurs_selection(ids_biens)

    if conn is None:
        with get_db_context() as db_conn:
            return construire_couverture_navigation(
                db_conn,
                ids_societes=societes_selection,
                ids_biens=biens_selection,
            )

    biens = _selection_biens(conn, societes_selection, biens_selection)
    domaines = {
        domaine: _resume_domaine(domaine, biens)
        for domaine in DOMAINES_NAVIGATION
    }

    return {
        "selection": {
            "ids_societes": societes_selection,
            "ids_biens": biens_selection,
            "selection_active": bool(societes_selection or biens_selection),
        },
        "biens": biens,
        "domaines": domaines,
    }

def domaine_actif(couverture: dict[str, Any], domaine: str) -> bool:
    statut = (
        (couverture or {})
        .get("domaines", {})
        .get(domaine, {})
        .get("statut")
    )
    return statut in {STATUT_COUVERT, STATUT_PARTIEL}

def statut_domaine(couverture: dict[str, Any], domaine: str) -> str:
    return (
        (couverture or {})
        .get("domaines", {})
        .get(domaine, {})
        .get("statut")
        or STATUT_HORS_PERIMETRE
    )

def message_domaine(couverture: dict[str, Any], domaine: str) -> str:
    return (
        (couverture or {})
        .get("domaines", {})
        .get(domaine, {})
        .get("message")
        or _message_domaine(domaine, STATUT_HORS_PERIMETRE, 0, 0)
    )

def ids_biens_couverts_domaine(couverture: dict[str, Any], domaine: str) -> list[str]:
    domaine_data = (couverture or {}).get("domaines", {}).get(domaine, {})
    ids = domaine_data.get("ids_biens_couverts")
    if ids is not None:
        return _valeurs_selection(ids)
    return _ids_biens(list(domaine_data.get("biens_couverts") or []))
