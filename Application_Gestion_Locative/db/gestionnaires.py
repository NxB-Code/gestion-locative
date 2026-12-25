"""Documentation retirée de la version publique."""
import logging
import uuid
from datetime import date, datetime

from db.core import fetchall, fetchone, execute
from db.plancher import date_plancher, libelle_plancher
from services.refus_metier import RefusMetier

_LOGGER = logging.getLogger(__name__)

MSG_BIEN_INTROUVABLE = "Ce bien n'existe plus : rechargez la liste des biens."
MSG_GESTIONNAIRE_INTROUVABLE = "Ce gestionnaire n'existe plus : rechargez la liste des gestionnaires."

def _msg_date_plancher() -> str:
    """Documentation retirée de la version publique."""
    return (
        f"Le logiciel démarre au {libelle_plancher()}. "
        "La date de début de mandat ne peut pas être antérieure à cette date."
    )

def _gen_id_ges() -> str:
    """Documentation retirée de la version publique."""
    return "GES-" + uuid.uuid4().hex[:8].upper()

def _now_iso() -> str:
    """Documentation retirée de la version publique."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

def _today_iso() -> str:
    """Documentation retirée de la version publique."""
    return date.today().isoformat()

def get_gestionnaires(actifs_seulement: bool = False, recherche: str = "") -> list:
    """Documentation retirée de la version publique."""
    clauses = []
    params = []

    if actifs_seulement:
        clauses.append("statut = 'Actif'")

    if recherche:
        r = "%" + recherche.lower() + "%"
        clauses.append(
            "(LOWER(nom) LIKE ? OR LOWER(contact_principal) LIKE ? "
            "OR LOWER(email) LIKE ? OR LOWER(telephone) LIKE ?)"
        )
        params.extend([r, r, r, r])

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = "SELECT * FROM gestionnaires" + where + " ORDER BY nom COLLATE NOCASE"
    return fetchall(sql, params) if params else fetchall(sql)

def get_gestionnaire(id_gestionnaire: str) -> dict | None:
    """Documentation retirée de la version publique."""
    return fetchone(
        "SELECT * FROM gestionnaires WHERE id_gestionnaire = ?",
        (id_gestionnaire,),
    )

def insert_gestionnaire(donnees: dict) -> str:
    """Documentation retirée de la version publique."""
    nom = (donnees.get("nom") or "").strip()
    if not nom:
        raise RefusMetier("Le nom du gestionnaire est obligatoire.")

    id_gest = _gen_id_ges()
    execute(
        """
        INSERT INTO gestionnaires (
            id_gestionnaire, nom, forme_juridique, siret,
            contact_principal, contact_fonction, telephone, email, adresse,
            portail_url, portail_identifiant, iban, bic,
            taux_honoraires_pct, forfait_honoraires_centimes,
            date_debut_relation, date_fin_relation,
            notes, statut, date_creation
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            id_gest,
            nom,
            (donnees.get("forme_juridique") or "").strip(),
            (donnees.get("siret") or "").strip(),
            (donnees.get("contact_principal") or "").strip(),
            (donnees.get("contact_fonction") or "").strip(),
            (donnees.get("telephone") or "").strip(),
            (donnees.get("email") or "").strip(),
            (donnees.get("adresse") or "").strip(),
            (donnees.get("portail_url") or "").strip(),
            (donnees.get("portail_identifiant") or "").strip(),
            (donnees.get("iban") or "").strip(),
            (donnees.get("bic") or "").strip(),
            float(donnees.get("taux_honoraires_pct") or 0),
            int(donnees.get("forfait_honoraires_centimes") or 0),
            (donnees.get("date_debut_relation") or "").strip(),
            (donnees.get("date_fin_relation") or "").strip(),
            (donnees.get("notes") or "").strip(),
            (donnees.get("statut") or "Actif").strip(),
            _now_iso(),
        ),
    )
    return id_gest

def update_gestionnaire(id_gestionnaire: str, donnees: dict) -> bool:
    """Documentation retirée de la version publique."""
    nom = (donnees.get("nom") or "").strip()
    if not nom:
        raise RefusMetier("Le nom du gestionnaire est obligatoire.")

    execute(
        """
        UPDATE gestionnaires SET
            nom = ?, forme_juridique = ?, siret = ?,
            contact_principal = ?, contact_fonction = ?, telephone = ?,
            email = ?, adresse = ?, portail_url = ?, portail_identifiant = ?,
            iban = ?, bic = ?, taux_honoraires_pct = ?,
            forfait_honoraires_centimes = ?,
            date_debut_relation = ?, date_fin_relation = ?,
            notes = ?, statut = ?
        WHERE id_gestionnaire = ?
        """,
        (
            nom,

            (None if ("forme_juridique" in donnees and donnees["forme_juridique"] is None)
             else (donnees.get("forme_juridique") or "").strip()),
            (donnees.get("siret") or "").strip(),
            (donnees.get("contact_principal") or "").strip(),
            (donnees.get("contact_fonction") or "").strip(),
            (donnees.get("telephone") or "").strip(),
            (donnees.get("email") or "").strip(),
            (donnees.get("adresse") or "").strip(),
            (donnees.get("portail_url") or "").strip(),
            (donnees.get("portail_identifiant") or "").strip(),
            (donnees.get("iban") or "").strip(),
            (donnees.get("bic") or "").strip(),

            (None if ("taux_honoraires_pct" in donnees and donnees["taux_honoraires_pct"] is None)
             else float(donnees.get("taux_honoraires_pct") or 0)),
            (None if ("forfait_honoraires_centimes" in donnees and donnees["forfait_honoraires_centimes"] is None)
             else int(donnees.get("forfait_honoraires_centimes") or 0)),
            (donnees.get("date_debut_relation") or "").strip(),
            (donnees.get("date_fin_relation") or "").strip(),
            (donnees.get("notes") or "").strip(),

            (None if ("statut" in donnees and donnees["statut"] is None)
             else ("Actif" if "statut" not in donnees else (donnees["statut"] or "")).strip()),
            id_gestionnaire,
        ),
    )
    return get_gestionnaire(id_gestionnaire) is not None

def delete_gestionnaire(id_gestionnaire: str) -> tuple[bool, str]:
    """Documentation retirée de la version publique."""

    row = fetchone(
        "SELECT COUNT(*) AS nb FROM versements_gestionnaire WHERE id_gestionnaire = ?",
        (id_gestionnaire,),
    )
    if row and row["nb"] > 0:
        return False, (
            f"Impossible de supprimer ce gestionnaire : "
            f"{row['nb']} versement(s) y sont rattaché(s)."
        )

    row = fetchone(
        "SELECT COUNT(*) AS nb FROM documents "
        "WHERE type_entite = 'gestionnaire' AND id_entite = ?",
        (id_gestionnaire,),
    )
    if row and row["nb"] > 0:
        return False, (
            f"Impossible de supprimer ce gestionnaire : "
            f"{row['nb']} document(s) y sont rattaché(s)."
        )

    row = fetchone(
        "SELECT COUNT(*) AS nb FROM bien_gestionnaires WHERE id_gestionnaire = ?",
        (id_gestionnaire,),
    )
    if row and row["nb"] > 0:
        return False, (
            "Ce gestionnaire a déjà eu un mandat : sa fiche ne se supprime plus. "
            "Pour ne plus le proposer, passez son statut à « Inactif » sur sa fiche."
        )

    execute(
        "DELETE FROM gestionnaires WHERE id_gestionnaire = ?",
        (id_gestionnaire,),
    )
    return True, ""

def get_biens_par_gestionnaire(
    id_gestionnaire: str, actifs_seulement: bool = True
) -> list:
    """Documentation retirée de la version publique."""
    base = """
        SELECT b.*, bg.date_debut_mandat, bg.date_fin_mandat,
               bg.type_mandat, bg.notes AS notes_mandat
        FROM bien_gestionnaires bg
        JOIN biens b ON b.id_bien = bg.id_bien
        WHERE bg.id_gestionnaire = ?
    """
    if actifs_seulement:
        base += " AND bg.date_fin_mandat = ''"
    base += " ORDER BY b.adresse_complete"
    return fetchall(base, (id_gestionnaire,))

def get_gestionnaires_par_bien(id_bien: str, actifs_seulement: bool = True) -> list:
    """Documentation retirée de la version publique."""
    base = """
        SELECT g.*, bg.date_debut_mandat, bg.date_fin_mandat,
               bg.type_mandat, bg.notes AS notes_mandat
        FROM bien_gestionnaires bg
        JOIN gestionnaires g ON g.id_gestionnaire = bg.id_gestionnaire
        WHERE bg.id_bien = ?
    """
    if actifs_seulement:
        base += " AND bg.date_fin_mandat = ''"
    base += " ORDER BY bg.date_debut_mandat DESC"
    return fetchall(base, (id_bien,))

def get_gestionnaire_actuel_du_bien(id_bien: str) -> dict | None:
    """Documentation retirée de la version publique."""
    return fetchone(
        """
        SELECT g.*, bg.date_debut_mandat, bg.date_fin_mandat,
               bg.type_mandat, bg.notes AS notes_mandat
        FROM bien_gestionnaires bg
        JOIN gestionnaires g ON g.id_gestionnaire = bg.id_gestionnaire
        WHERE bg.id_bien = ?
          AND bg.date_fin_mandat = ''
        ORDER BY bg.date_debut_mandat DESC
        LIMIT 1
        """,
        (id_bien,),
    )

def lier_bien_gestionnaire(
    id_bien: str,
    id_gestionnaire: str,
    date_debut: str,
    type_mandat: str = "gestion_locative",
    notes: str = "",
) -> bool:
    """Documentation retirée de la version publique."""
    if not date_debut or date_debut < date_plancher():
        raise RefusMetier(_msg_date_plancher())

    bien = fetchone("SELECT id_bien FROM biens WHERE id_bien = ?", (id_bien,))
    if not bien:
        raise RefusMetier(MSG_BIEN_INTROUVABLE)

    gest = fetchone(
        "SELECT id_gestionnaire FROM gestionnaires WHERE id_gestionnaire = ?",
        (id_gestionnaire,),
    )
    if not gest:
        raise RefusMetier(MSG_GESTIONNAIRE_INTROUVABLE)

    mandat_existant = fetchone(
        """
        SELECT 1 FROM bien_gestionnaires
        WHERE id_bien = ? AND id_gestionnaire = ? AND date_debut_mandat = ?
        """,
        (id_bien, id_gestionnaire, date_debut),
    )
    if mandat_existant:
        raise RefusMetier(
            "Mandat non créé : un mandat existe déjà pour ce bien, ce "
            "gestionnaire et cette date de début. La ligne existante a été "
            "conservée. S'il s'agit d'un nouveau mandat, indiquez sa vraie "
            "nouvelle date de début. Rien n'a été enregistré."
        )

    execute(
        """
        INSERT INTO bien_gestionnaires
            (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat,
             type_mandat, notes)
        VALUES (?, ?, ?, '', ?, ?)
        """,
        (id_bien, id_gestionnaire, date_debut, type_mandat or "gestion_locative", notes or ""),
    )
    return True

def get_regularisations_par_bien(id_bien: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """
        SELECT rc.id_reg, rc.annee, rc.statut,
               rc.charges_appelees, rc.charges_reelles, rc.ecart,
               l.id_locataire,
               l.identite_complete AS locataire_nom
        FROM locataires l
        JOIN regularisations_charges rc ON rc.id_locataire = l.id_locataire
        WHERE l.id_bien_affecte = ?
          AND (rc.archive IS NULL OR rc.archive = 0)
        ORDER BY rc.annee DESC, l.identite_complete COLLATE NOCASE
        """,
        (id_bien,),
    )

def get_locataires_par_gestionnaire(id_gestionnaire: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """
        SELECT l.id_locataire,
               l.identite_complete AS locataire_nom,
               l.statut_locataire,
               l.date_entree_bail  AS date_debut_bail,
               b.id_bien,
               b.adresse_complete  AS bien_libelle
        FROM bien_gestionnaires bg
        JOIN biens b ON b.id_bien = bg.id_bien
        JOIN locataires l ON l.id_bien_affecte = b.id_bien
        WHERE bg.id_gestionnaire = ?
          AND bg.date_fin_mandat = ''
          AND (l.archive IS NULL OR l.archive = 0)
        ORDER BY b.adresse_complete, l.identite_complete COLLATE NOCASE
        """,
        (id_gestionnaire,),
    )

def get_baux_actifs_par_gestionnaire(id_gestionnaire: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """
        SELECT ba.id_bail, ba.statut, ba.date_debut, ba.date_fin,
               l.id_locataire,
               l.identite_complete AS locataire_nom,
               b.id_bien,
               b.adresse_complete  AS bien_libelle
        FROM bien_gestionnaires bg
        JOIN biens b ON b.id_bien = bg.id_bien
        JOIN locataires l ON l.id_bien_affecte = b.id_bien
        JOIN baux ba ON ba.id_locataire = l.id_locataire
        WHERE bg.id_gestionnaire = ?
          AND bg.date_fin_mandat = ''
          AND ba.statut = 'Actif'
          AND (l.archive IS NULL OR l.archive = 0)
        ORDER BY b.adresse_complete, ba.date_debut DESC
        """,
        (id_gestionnaire,),
    )

def get_regularisations_par_gestionnaire(id_gestionnaire: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """
        SELECT rc.id_reg, rc.annee, rc.statut,
               rc.charges_appelees, rc.charges_reelles, rc.ecart,
               l.id_locataire,
               l.identite_complete AS locataire_nom,
               b.id_bien,
               b.adresse_complete  AS bien_libelle
        FROM bien_gestionnaires bg
        JOIN biens b ON b.id_bien = bg.id_bien
        JOIN locataires l ON l.id_bien_affecte = b.id_bien
        JOIN regularisations_charges rc ON rc.id_locataire = l.id_locataire
        WHERE bg.id_gestionnaire = ?
          AND bg.date_fin_mandat = ''
          AND (rc.archive IS NULL OR rc.archive = 0)
        ORDER BY rc.annee DESC, b.adresse_complete
        """,
        (id_gestionnaire,),
    )

def delier_bien_gestionnaire(
    id_bien: str,
    id_gestionnaire: str,
    date_debut_mandat: str,
    date_fin: str = "",
) -> bool:
    """Documentation retirée de la version publique."""
    if not date_fin:
        date_fin = _today_iso()

    execute(
        """
        UPDATE bien_gestionnaires
        SET date_fin_mandat = ?
        WHERE id_bien = ? AND id_gestionnaire = ? AND date_debut_mandat = ?
        """,
        (date_fin, id_bien, id_gestionnaire, date_debut_mandat),
    )

    row = fetchone(
        """
        SELECT date_fin_mandat FROM bien_gestionnaires
        WHERE id_bien = ? AND id_gestionnaire = ? AND date_debut_mandat = ?
        """,
        (id_bien, id_gestionnaire, date_debut_mandat),
    )
    return row is not None and row["date_fin_mandat"] == date_fin
