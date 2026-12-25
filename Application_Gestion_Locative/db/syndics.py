"""Documentation retirée de la version publique."""
import logging
import uuid
from datetime import date, datetime

from db.core import fetchall, fetchone, execute
from db.gestionnaires import MSG_BIEN_INTROUVABLE
from db.plancher import date_plancher, libelle_plancher
from services.refus_metier import RefusMetier

_LOGGER = logging.getLogger(__name__)

MSG_SYNDIC_INTROUVABLE = "Ce syndic n'existe plus : rechargez la liste des syndics."

def _msg_date_plancher() -> str:
    """Documentation retirée de la version publique."""
    return (
        f"Le logiciel demarre au {libelle_plancher()}. "
        "La date de debut de mandat ne peut pas etre anterieure a cette date."
    )

def _gen_id_syn() -> str:
    """Documentation retirée de la version publique."""
    return "SYN-" + uuid.uuid4().hex[:8].upper()

def _now_iso() -> str:
    """Documentation retirée de la version publique."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

def _today_iso() -> str:
    """Documentation retirée de la version publique."""
    return date.today().isoformat()

def get_syndics(actifs_seulement: bool = False, recherche: str = "") -> list:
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
    sql = "SELECT * FROM syndics" + where + " ORDER BY nom COLLATE NOCASE"
    return fetchall(sql, params) if params else fetchall(sql)

def get_syndic(id_syndic: str) -> dict | None:
    """Documentation retirée de la version publique."""
    return fetchone(
        "SELECT * FROM syndics WHERE id_syndic = ?",
        (id_syndic,),
    )

def insert_syndic(donnees: dict) -> str:
    """Documentation retirée de la version publique."""
    nom = (donnees.get("nom") or "").strip()
    if not nom:
        raise RefusMetier("Le nom du syndic est obligatoire.")

    id_syn = _gen_id_syn()
    execute(
        """
        INSERT INTO syndics (
            id_syndic, nom, forme_juridique, siret,
            numero_carte_pro_g, contact_principal, contact_fonction,
            telephone, email, adresse,
            portail_url, portail_identifiant,
            numero_registre_copros,
            honoraires_syndic_annuel_centimes,
            date_debut_relation, date_fin_relation,
            notes, statut, date_creation
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            id_syn,
            nom,
            (donnees.get("forme_juridique") or "").strip(),
            (donnees.get("siret") or "").strip(),
            (donnees.get("numero_carte_pro_g") or "").strip(),
            (donnees.get("contact_principal") or "").strip(),
            (donnees.get("contact_fonction") or "").strip(),
            (donnees.get("telephone") or "").strip(),
            (donnees.get("email") or "").strip(),
            (donnees.get("adresse") or "").strip(),
            (donnees.get("portail_url") or "").strip(),
            (donnees.get("portail_identifiant") or "").strip(),
            (donnees.get("numero_registre_copros") or "").strip(),
            int(donnees.get("honoraires_syndic_annuel_centimes") or 0),
            (donnees.get("date_debut_relation") or "").strip(),
            (donnees.get("date_fin_relation") or "").strip(),
            (donnees.get("notes") or "").strip(),
            (donnees.get("statut") or "Actif").strip(),
            _now_iso(),
        ),
    )
    return id_syn

def update_syndic(id_syndic: str, donnees: dict) -> bool:
    """Documentation retirée de la version publique."""
    nom = (donnees.get("nom") or "").strip()
    if not nom:
        raise RefusMetier("Le nom du syndic est obligatoire.")

    execute(
        """
        UPDATE syndics SET
            nom = ?, forme_juridique = ?, siret = ?,
            numero_carte_pro_g = ?,
            contact_principal = ?, contact_fonction = ?,
            telephone = ?, email = ?, adresse = ?,
            portail_url = ?, portail_identifiant = ?,
            numero_registre_copros = ?,
            honoraires_syndic_annuel_centimes = ?,
            date_debut_relation = ?, date_fin_relation = ?,
            notes = ?, statut = ?
        WHERE id_syndic = ?
        """,
        (
            nom,

            (None if ("forme_juridique" in donnees and donnees["forme_juridique"] is None)
             else (donnees.get("forme_juridique") or "").strip()),
            (donnees.get("siret") or "").strip(),
            (donnees.get("numero_carte_pro_g") or "").strip(),
            (donnees.get("contact_principal") or "").strip(),
            (donnees.get("contact_fonction") or "").strip(),
            (donnees.get("telephone") or "").strip(),
            (donnees.get("email") or "").strip(),
            (donnees.get("adresse") or "").strip(),
            (donnees.get("portail_url") or "").strip(),
            (donnees.get("portail_identifiant") or "").strip(),
            (donnees.get("numero_registre_copros") or "").strip(),

            (None if ("honoraires_syndic_annuel_centimes" in donnees and donnees["honoraires_syndic_annuel_centimes"] is None)
             else int(donnees.get("honoraires_syndic_annuel_centimes") or 0)),
            (donnees.get("date_debut_relation") or "").strip(),
            (donnees.get("date_fin_relation") or "").strip(),
            (donnees.get("notes") or "").strip(),

            (None if ("statut" in donnees and donnees["statut"] is None)
             else ("Actif" if "statut" not in donnees else (donnees["statut"] or "")).strip()),
            id_syndic,
        ),
    )
    return get_syndic(id_syndic) is not None

def delete_syndic(id_syndic: str) -> tuple[bool, str]:
    """Documentation retirée de la version publique."""

    row = fetchone(
        "SELECT COUNT(*) AS nb FROM quittances_importees WHERE id_emetteur_syndic = ?",
        (id_syndic,),
    )
    if row and row["nb"] > 0:
        return False, (
            f"Impossible de supprimer ce syndic : "
            f"{row['nb']} quittance(s) y sont rattachee(s)."
        )

    row = fetchone(
        "SELECT COUNT(*) AS nb FROM documents "
        "WHERE type_entite = 'syndic' AND id_entite = ?",
        (id_syndic,),
    )
    if row and row["nb"] > 0:
        return False, (
            f"Impossible de supprimer ce syndic : "
            f"{row['nb']} document(s) y sont rattache(s)."
        )

    row = fetchone(
        "SELECT COUNT(*) AS nb FROM bien_syndics WHERE id_syndic = ?",
        (id_syndic,),
    )
    if row and row["nb"] > 0:
        return False, (
            "Ce syndic a déjà eu un mandat : sa fiche ne se supprime plus. "
            "Pour ne plus le proposer, passez son statut à « Inactif » sur sa fiche."
        )

    execute(
        "DELETE FROM syndics WHERE id_syndic = ?",
        (id_syndic,),
    )
    return True, ""

def get_biens_par_syndic(id_syndic: str, actifs_seulement: bool = True) -> list:
    """Documentation retirée de la version publique."""
    base = """
        SELECT b.*, bs.date_debut, bs.date_fin,
               bs.notes AS notes_mandat
        FROM bien_syndics bs
        JOIN biens b ON b.id_bien = bs.id_bien
        WHERE bs.id_syndic = ?
    """
    if actifs_seulement:
        base += " AND bs.date_fin = ''"
    base += " ORDER BY b.adresse_complete"
    return fetchall(base, (id_syndic,))

def get_syndics_par_bien(id_bien: str, actifs_seulement: bool = True) -> list:
    """Documentation retirée de la version publique."""
    base = """
        SELECT sy.*, bs.date_debut, bs.date_fin,
               bs.notes AS notes_mandat
        FROM bien_syndics bs
        JOIN syndics sy ON sy.id_syndic = bs.id_syndic
        WHERE bs.id_bien = ?
    """
    if actifs_seulement:
        base += " AND bs.date_fin = ''"
    base += " ORDER BY bs.date_debut DESC"
    return fetchall(base, (id_bien,))

def get_syndic_actuel_du_bien(id_bien: str) -> dict | None:
    """Documentation retirée de la version publique."""
    return fetchone(
        """
        SELECT sy.*, bs.date_debut, bs.date_fin,
               bs.notes AS notes_mandat
        FROM bien_syndics bs
        JOIN syndics sy ON sy.id_syndic = bs.id_syndic
        WHERE bs.id_bien = ?
          AND bs.date_fin = ''
        ORDER BY bs.date_debut DESC
        LIMIT 1
        """,
        (id_bien,),
    )

def lier_bien_syndic(
    id_bien: str,
    id_syndic: str,
    date_debut: str,
    notes: str = "",
) -> bool:
    """Documentation retirée de la version publique."""
    if not date_debut or date_debut < date_plancher():
        raise RefusMetier(_msg_date_plancher())

    bien = fetchone("SELECT id_bien FROM biens WHERE id_bien = ?", (id_bien,))
    if not bien:
        raise RefusMetier(MSG_BIEN_INTROUVABLE)

    syn = fetchone(
        "SELECT id_syndic FROM syndics WHERE id_syndic = ?",
        (id_syndic,),
    )
    if not syn:
        raise RefusMetier(MSG_SYNDIC_INTROUVABLE)

    mandat_existant = fetchone(
        """
        SELECT 1 FROM bien_syndics
        WHERE id_bien = ? AND id_syndic = ? AND date_debut = ?
        """,
        (id_bien, id_syndic, date_debut),
    )
    if mandat_existant:
        raise RefusMetier(
            "Mandat non créé : un mandat existe déjà pour ce bien, ce syndic "
            "et cette date de début. La ligne existante a été conservée. "
            "S'il s'agit d'un nouveau mandat, indiquez sa vraie nouvelle date "
            "de début. Rien n'a été enregistré."
        )

    execute(
        """
        INSERT INTO bien_syndics
            (id_bien, id_syndic, date_debut, date_fin, notes)
        VALUES (?, ?, ?, '', ?)
        """,
        (id_bien, id_syndic, date_debut, notes or ""),
    )
    return True

def get_locataires_par_syndic(id_syndic: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """
        SELECT l.id_locataire,
               l.identite_complete AS locataire_nom,
               l.statut_locataire,
               l.date_entree_bail  AS date_debut_bail,
               b.id_bien,
               b.adresse_complete  AS bien_libelle
        FROM bien_syndics bs
        JOIN biens b ON b.id_bien = bs.id_bien
        JOIN locataires l ON l.id_bien_affecte = b.id_bien
        WHERE bs.id_syndic = ?
          AND bs.date_fin = ''
          AND (l.archive IS NULL OR l.archive = 0)
        ORDER BY b.adresse_complete, l.identite_complete COLLATE NOCASE
        """,
        (id_syndic,),
    )

def get_regularisations_par_syndic(id_syndic: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """
        SELECT rc.id_reg, rc.annee, rc.statut,
               rc.charges_appelees, rc.charges_reelles, rc.ecart,
               l.id_locataire,
               l.identite_complete AS locataire_nom,
               b.id_bien,
               b.adresse_complete  AS bien_libelle
        FROM bien_syndics bs
        JOIN biens b ON b.id_bien = bs.id_bien
        JOIN locataires l ON l.id_bien_affecte = b.id_bien
        JOIN regularisations_charges rc ON rc.id_locataire = l.id_locataire
        WHERE bs.id_syndic = ?
          AND bs.date_fin = ''
          AND (rc.archive IS NULL OR rc.archive = 0)
        ORDER BY rc.annee DESC, b.adresse_complete
        """,
        (id_syndic,),
    )

def get_versements_gestionnaire_par_syndic(id_syndic: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """
        SELECT v.*, b.adresse_complete
        FROM bien_syndics bs
        JOIN biens b ON b.id_bien = bs.id_bien
        JOIN versements_gestionnaire v ON v.id_bien = b.id_bien
        WHERE bs.id_syndic = ?
          AND bs.date_fin = ''
        ORDER BY v.date_versement DESC
        """,
        (id_syndic,),
    )

def delier_bien_syndic(
    id_bien: str,
    id_syndic: str,
    date_debut: str,
    date_fin: str = "",
) -> bool:
    """Documentation retirée de la version publique."""
    if not date_fin:
        date_fin = _today_iso()

    execute(
        """
        UPDATE bien_syndics
        SET date_fin = ?
        WHERE id_bien = ? AND id_syndic = ? AND date_debut = ?
        """,
        (date_fin, id_bien, id_syndic, date_debut),
    )

    row = fetchone(
        """
        SELECT date_fin FROM bien_syndics
        WHERE id_bien = ? AND id_syndic = ? AND date_debut = ?
        """,
        (id_bien, id_syndic, date_debut),
    )
    return row is not None and row["date_fin"] == date_fin
