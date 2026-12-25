"""Documentation retirée de la version publique."""
import logging
import uuid
from datetime import date, datetime, timedelta

from db.core import fetchall, fetchone, execute
from services.refus_metier import RefusMetier

_LOGGER = logging.getLogger(__name__)

MSG_FOURNISSEUR_INTROUVABLE = "Ce fournisseur n'existe plus : rechargez la liste des fournisseurs."

FAMILLES_FOURNISSEUR = ["Assurance", "Énergie", "Eau", "Entretien", "Télécom", "Autre"]

STATUTS_CONTRAT = ["Actif", "Résilié", "Échu"]

_FENETRE_ALERTE_JOURS = 60

def _gen_id_frn() -> str:
    """Documentation retirée de la version publique."""
    return "FRN-" + uuid.uuid4().hex[:8].upper()

def _gen_id_ctr() -> str:
    """Documentation retirée de la version publique."""
    return "CTR-" + uuid.uuid4().hex[:8].upper()

def _now_iso() -> str:
    """Documentation retirée de la version publique."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

def get_fournisseurs(archives: bool = False, famille: str = "", recherche: str = "") -> list:
    """Documentation retirée de la version publique."""
    clauses = []
    params = []

    if not archives:
        clauses.append("COALESCE(archive,0) = 0")

    if famille and famille in FAMILLES_FOURNISSEUR:
        clauses.append("famille = ?")
        params.append(famille)

    if recherche:
        r = "%" + recherche.lower() + "%"
        clauses.append(
            "(LOWER(nom) LIKE ? OR LOWER(contact_principal) LIKE ? "
            "OR LOWER(email) LIKE ? OR LOWER(telephone) LIKE ?)"
        )
        params.extend([r, r, r, r])

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = "SELECT * FROM fournisseurs" + where + " ORDER BY nom COLLATE NOCASE"
    return fetchall(sql, params) if params else fetchall(sql)

def get_fournisseur(id_fournisseur: str) -> dict | None:
    """Documentation retirée de la version publique."""
    return fetchone(
        "SELECT * FROM fournisseurs WHERE id_fournisseur = ?",
        (id_fournisseur,),
    )

def add_fournisseur(donnees: dict) -> str:
    """Documentation retirée de la version publique."""
    nom = (donnees.get("nom") or "").strip()
    if not nom:
        raise RefusMetier("Le nom du fournisseur est obligatoire.")
    famille = (donnees.get("famille") or "Autre").strip()
    if famille not in FAMILLES_FOURNISSEUR:
        raise RefusMetier(f"Famille de fournisseur invalide : « {famille} ».")

    id_frn = _gen_id_frn()
    execute(
        """
        INSERT INTO fournisseurs (
            id_fournisseur, nom, famille, contact_principal, telephone,
            email, portail_url, notes, archive
        ) VALUES (?,?,?,?,?,?,?,?,0)
        """,
        (
            id_frn,
            nom,
            famille,
            (donnees.get("contact_principal") or "").strip(),
            (donnees.get("telephone") or "").strip(),
            (donnees.get("email") or "").strip(),
            (donnees.get("portail_url") or "").strip(),
            (donnees.get("notes") or "").strip(),
        ),
    )
    return id_frn

def update_fournisseur(id_fournisseur: str, donnees: dict) -> bool:
    """Documentation retirée de la version publique."""
    nom = (donnees.get("nom") or "").strip()
    if not nom:
        raise RefusMetier("Le nom du fournisseur est obligatoire.")

    famille = ("Autre" if donnees.get("famille") is None else str(donnees["famille"])).strip()
    actuelle = (get_fournisseur(id_fournisseur) or {}).get("famille")

    if "famille" in donnees and donnees["famille"] is None and actuelle is None:
        famille = None
    elif famille not in FAMILLES_FOURNISSEUR and famille != (actuelle if actuelle is not None else ""):
        raise RefusMetier(f"Famille de fournisseur invalide : « {famille} ».")

    execute(
        """
        UPDATE fournisseurs SET
            nom = ?, famille = ?, contact_principal = ?, telephone = ?,
            email = ?, portail_url = ?, notes = ?
        WHERE id_fournisseur = ?
        """,
        (
            nom,
            famille,
            (donnees.get("contact_principal") or "").strip(),
            (donnees.get("telephone") or "").strip(),
            (donnees.get("email") or "").strip(),
            (donnees.get("portail_url") or "").strip(),
            (donnees.get("notes") or "").strip(),
            id_fournisseur,
        ),
    )
    return get_fournisseur(id_fournisseur) is not None

def archive_fournisseur(id_fournisseur: str) -> bool:
    """Documentation retirée de la version publique."""
    execute(
        "UPDATE fournisseurs SET archive = 1 WHERE id_fournisseur = ?",
        (id_fournisseur,),
    )
    row = fetchone(
        "SELECT archive FROM fournisseurs WHERE id_fournisseur = ?",
        (id_fournisseur,),
    )
    return bool(row and row["archive"])

_SELECT_CONTRAT_JOINTURE = """
    SELECT c.*, f.nom AS fournisseur_nom, f.famille AS fournisseur_famille,
           f.contact_principal AS contact_principal, f.telephone AS telephone,
           f.email AS email, f.portail_url AS portail_url,
           b.adresse_complete AS bien_nom, b.id_societe AS bien_id_societe,
           s.nom_societe AS societe_nom
    FROM contrats_fournisseurs c
    JOIN fournisseurs f ON f.id_fournisseur = c.id_fournisseur
    LEFT JOIN biens b ON b.id_bien = c.id_bien
    LEFT JOIN societes s ON s.id_societe = c.id_societe
"""

def get_contrats(
    id_bien: str | None = None,
    id_societe: str | None = None,
    id_fournisseur: str | None = None,
    famille: str | None = None,
    statut: str | None = None,
    archives: bool = False,
) -> list:
    """Documentation retirée de la version publique."""
    clauses = []
    params = []

    if not archives:
        clauses.append("COALESCE(c.archive,0) = 0")
    if id_bien:
        clauses.append("c.id_bien = ?")
        params.append(id_bien)
    if id_societe:
        clauses.append("(c.id_societe = ? OR b.id_societe = ?)")
        params.extend([id_societe, id_societe])
    if id_fournisseur:
        clauses.append("c.id_fournisseur = ?")
        params.append(id_fournisseur)
    if famille and famille in FAMILLES_FOURNISSEUR:
        clauses.append("f.famille = ?")
        params.append(famille)
    if statut:
        clauses.append("c.statut = ?")
        params.append(statut)

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = _SELECT_CONTRAT_JOINTURE + where + " ORDER BY c.date_echeance ASC, f.nom COLLATE NOCASE"
    return fetchall(sql, params) if params else fetchall(sql)

def get_contrat(id_contrat: str) -> dict | None:
    """Documentation retirée de la version publique."""
    return fetchone(
        _SELECT_CONTRAT_JOINTURE + " WHERE c.id_contrat = ?",
        (id_contrat,),
    )

def get_contrats_actifs_pour_carte() -> list:
    """Documentation retirée de la version publique."""
    return get_contrats(statut="Actif", archives=False)

def add_contrat(donnees: dict) -> str:
    """Documentation retirée de la version publique."""
    id_fournisseur = (donnees.get("id_fournisseur") or "").strip()
    id_bien = (donnees.get("id_bien") or "").strip()
    id_societe = (donnees.get("id_societe") or "").strip()
    objet = (donnees.get("objet") or "").strip()

    if not id_fournisseur:
        raise RefusMetier("Le fournisseur est obligatoire.")
    fournisseur = fetchone(
        "SELECT id_fournisseur FROM fournisseurs WHERE id_fournisseur = ?",
        (id_fournisseur,),
    )
    if not fournisseur:
        raise RefusMetier(MSG_FOURNISSEUR_INTROUVABLE)
    if not id_bien and not id_societe:
        raise RefusMetier(
            "Un contrat doit être rattaché à un bien ou à une société "
            "(au moins l'un des deux)."
        )
    if not objet:
        raise RefusMetier("L'objet du contrat est obligatoire.")
    statut = (donnees.get("statut") or "Actif").strip()
    if statut not in STATUTS_CONTRAT:
        raise RefusMetier(f"Statut de contrat invalide : « {statut} ».")

    id_ctr = _gen_id_ctr()
    execute(
        """
        INSERT INTO contrats_fournisseurs (
            id_contrat, id_fournisseur, id_societe, id_bien, objet, reference,
            date_debut, date_echeance, preavis_jours, reconduction_tacite,
            montant_annuel_cents, statut, notes, archive
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0)
        """,
        (
            id_ctr,
            id_fournisseur,
            id_societe,
            id_bien,
            objet,
            (donnees.get("reference") or "").strip(),
            (donnees.get("date_debut") or "").strip(),
            (donnees.get("date_echeance") or "").strip(),
            int(donnees.get("preavis_jours") or 0),
            1 if str(donnees.get("reconduction_tacite") or "") in ("1", "on", "true", "True") else 0,
            int(donnees.get("montant_annuel_cents") or 0),
            statut,
            (donnees.get("notes") or "").strip(),
        ),
    )
    return id_ctr

def update_contrat(id_contrat: str, donnees: dict) -> bool:
    """Documentation retirée de la version publique."""
    if 'id_fournisseur' in donnees:
        id_fournisseur = (donnees.get('id_fournisseur') or '').strip()
        if not id_fournisseur:
            raise RefusMetier("Le fournisseur est obligatoire.")
        if not get_fournisseur(id_fournisseur):
            raise RefusMetier(MSG_FOURNISSEUR_INTROUVABLE)
    else:

        actuel = get_contrat(id_contrat)
        if not actuel:
            return False
        id_fournisseur = actuel['id_fournisseur']
    id_bien = (donnees.get("id_bien") or "").strip()
    id_societe = (donnees.get("id_societe") or "").strip()
    objet = (donnees.get("objet") or "").strip()

    if not id_bien and not id_societe:
        raise RefusMetier(
            "Un contrat doit être rattaché à un bien ou à une société "
            "(au moins l'un des deux)."
        )
    if not objet:
        raise RefusMetier("L'objet du contrat est obligatoire.")

    statut = ("Actif" if donnees.get("statut") is None else str(donnees["statut"])).strip()
    actuel_contrat = get_contrat(id_contrat) or {}

    if "statut" in donnees and donnees["statut"] is None and actuel_contrat.get("statut") is None:
        statut = None
    elif statut not in STATUTS_CONTRAT and statut != (actuel_contrat.get("statut") if actuel_contrat.get("statut") is not None else ""):
        raise RefusMetier(f"Statut de contrat invalide : « {statut} ».")

    execute(
        """
        UPDATE contrats_fournisseurs SET
            id_fournisseur = ?, id_societe = ?, id_bien = ?, objet = ?, reference = ?,
            date_debut = ?, date_echeance = ?, preavis_jours = ?,
            reconduction_tacite = ?, montant_annuel_cents = ?, statut = ?, notes = ?
        WHERE id_contrat = ?
        """,
        (
            id_fournisseur,
            id_societe,
            id_bien,
            objet,
            (donnees.get("reference") or "").strip(),
            (donnees.get("date_debut") or "").strip(),
            (donnees.get("date_echeance") or "").strip(),

            (None if ("preavis_jours" in donnees and donnees["preavis_jours"] is None)
             else int(donnees.get("preavis_jours") or 0)),
            1 if str(donnees.get("reconduction_tacite") or "") in ("1", "on", "true", "True") else 0,
            (None if ("montant_annuel_cents" in donnees and donnees["montant_annuel_cents"] is None)
             else int(donnees.get("montant_annuel_cents") or 0)),
            statut,
            (donnees.get("notes") or "").strip(),
            id_contrat,
        ),
    )
    return get_contrat(id_contrat) is not None

def archive_contrat(id_contrat: str) -> bool:
    """Documentation retirée de la version publique."""
    execute(
        "UPDATE contrats_fournisseurs SET archive = 1 WHERE id_contrat = ?",
        (id_contrat,),
    )
    row = fetchone(
        "SELECT archive FROM contrats_fournisseurs WHERE id_contrat = ?",
        (id_contrat,),
    )
    return bool(row and row["archive"])

def evaluer_alerte_contrat(date_echeance: str, preavis_jours, aujourdhui: date | None = None) -> dict | None:
    """Documentation retirée de la version publique."""
    if not date_echeance:
        return None
    try:
        d_echeance = date.fromisoformat(str(date_echeance)[:10])
    except (TypeError, ValueError):
        return None

    d_limite = d_echeance - timedelta(days=max(0, int(preavis_jours or 0)))
    auj = aujourdhui or date.today()
    d_ouverture = d_limite - timedelta(days=_FENETRE_ALERTE_JOURS)

    if auj < d_ouverture or auj >= d_echeance:
        return None

    severite = "critique" if auj >= d_limite else "avertissement"
    return {"severite": severite, "date_limite": d_limite.isoformat()}
