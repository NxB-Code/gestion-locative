"""Documentation retirée de la version publique."""
import logging
import os
import re
import uuid
from datetime import date, datetime

from db.core import fetchall, fetchone, execute, UPLOAD_DIR
from db.plancher import date_plancher, libelle_plancher, mois_plancher
from services.refus_metier import RefusMetier

_LOGGER = logging.getLogger(__name__)

def _msg_date_plancher() -> str:
    """Documentation retirée de la version publique."""
    return (
        f"Le logiciel démarre au {libelle_plancher()}. "
        "Les données antérieures sont gérées hors logiciel."
    )

def verifier_date_versement(saisie) -> None:
    """Documentation retirée de la version publique."""
    saisie = "" if saisie is None else str(saisie)
    if saisie == "":
        raise RefusMetier(
            "La date du versement est obligatoire (jour, mois et année valides). "
            "Rien n'a été enregistré."
        )
    lisible = False
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', saisie):
        try:
            date.fromisoformat(saisie)
            lisible = True
        except ValueError:
            lisible = False
    if not lisible:
        raise RefusMetier(
            f"La date du versement n'a pas pu être lue : « {saisie} ». "
            "Rien n'a été enregistré. Choisissez une date au format JJ/MM/AAAA."
        )
    if saisie < date_plancher():
        raise RefusMetier(_msg_date_plancher())

def _gen_id(prefix: str) -> str:
    """Documentation retirée de la version publique."""
    return prefix + uuid.uuid4().hex[:8].upper()

def _now_iso() -> str:
    """Documentation retirée de la version publique."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

def _supprimer_pdf_disque(chemin: str) -> None:
    """Documentation retirée de la version publique."""
    if not chemin:
        return

    chemin_abs = os.path.join(UPLOAD_DIR, chemin) if not os.path.isabs(chemin) else chemin
    if not os.path.exists(chemin_abs):
        return
    try:
        os.remove(chemin_abs)
    except OSError as exc:
        _LOGGER.warning(
            "Echec suppression PDF sur disque (chemin=%s) : %s. "
            "La ligne base a ete ou sera supprimee, mais le fichier reste orphelin.",
            chemin_abs,
            exc,
        )

def insert_versement_gestionnaire(data: dict) -> str:
    """Documentation retirée de la version publique."""
    date_versement = data.get("date_versement", "")
    verifier_date_versement(date_versement)

    id_versement = _gen_id("VERS-")
    execute(
        """
        INSERT INTO versements_gestionnaire (
            id_versement, id_bien, id_locataire, date_versement,
            periode_debut, periode_fin,
            loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues,
            montant_net_recu, gestionnaire_nom, id_gestionnaire,
            pdf_cr_chemin, pdf_cr_nom_affiche, notes, date_import, motif_ecart
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            id_versement,
            data.get("id_bien", ""),
            data.get("id_locataire") or None,
            date_versement,
            data.get("periode_debut", ""),
            data.get("periode_fin", ""),
            int(data.get("loyer_brut_encaisse", 0)),
            int(data.get("honoraires_gestionnaire", 0)),
            int(data.get("autres_retenues", 0)),
            int(data.get("montant_net_recu", 0)),
            data.get("gestionnaire_nom", ""),
            data.get("id_gestionnaire") or None,
            data.get("pdf_cr_chemin", ""),
            data.get("pdf_cr_nom_affiche", ""),
            data.get("notes", ""),
            _now_iso(),
            (data.get("motif_ecart") or "").strip(),
        ),
    )
    return id_versement

def update_versement_gestionnaire(id_versement: str, data: dict) -> None:
    """Documentation retirée de la version publique."""
    date_versement = data.get("date_versement", "")
    verifier_date_versement(date_versement)

    execute(
        """
        UPDATE versements_gestionnaire SET
            id_bien                 = ?,
            id_locataire            = ?,
            date_versement          = ?,
            periode_debut           = ?,
            periode_fin             = ?,
            loyer_brut_encaisse     = ?,
            honoraires_gestionnaire = ?,
            autres_retenues         = ?,
            montant_net_recu        = ?,
            gestionnaire_nom        = ?,
            id_gestionnaire         = ?,
            pdf_cr_chemin           = ?,
            pdf_cr_nom_affiche      = ?,
            notes                   = ?,
            motif_ecart             = ?
        WHERE id_versement = ?
        """,
        (
            data.get("id_bien", ""),
            data.get("id_locataire") or None,
            data.get("date_versement", ""),
            data.get("periode_debut", ""),
            data.get("periode_fin", ""),
            int(data.get("loyer_brut_encaisse", 0)),
            int(data.get("honoraires_gestionnaire", 0)),
            int(data.get("autres_retenues", 0)),
            int(data.get("montant_net_recu", 0)),
            data.get("gestionnaire_nom", ""),
            data.get("id_gestionnaire") or None,
            data.get("pdf_cr_chemin", ""),
            data.get("pdf_cr_nom_affiche", ""),
            data.get("notes", ""),
            (data.get("motif_ecart") or "").strip(),
            id_versement,
        ),
    )

def delete_versement_gestionnaire(id_versement: str) -> None:
    """Documentation retirée de la version publique."""
    row = get_versement_by_id(id_versement)
    if row and row.get("pdf_cr_chemin"):
        _supprimer_pdf_disque(row["pdf_cr_chemin"])
    execute("DELETE FROM versements_gestionnaire WHERE id_versement = ?", (id_versement,))

def get_versement_by_id(id_versement: str) -> dict | None:
    """Documentation retirée de la version publique."""
    return fetchone(
        "SELECT * FROM versements_gestionnaire WHERE id_versement = ?",
        (id_versement,),
    )

def get_versements_gestionnaire(
    id_bien: str | None = None,
    id_societe: str | None = None,
) -> list:
    """Documentation retirée de la version publique."""
    if id_bien:
        return fetchall(
            """
            SELECT v.*, b.adresse_complete, b.id_societe,
                   l.identite_complete
            FROM versements_gestionnaire v
            JOIN biens b ON v.id_bien = b.id_bien
            LEFT JOIN locataires l ON v.id_locataire = l.id_locataire
            WHERE v.id_bien = ?
            ORDER BY v.date_versement DESC
            """,
            (id_bien,),
        )
    if id_societe:
        return fetchall(
            """
            SELECT v.*, b.adresse_complete, b.id_societe,
                   l.identite_complete
            FROM versements_gestionnaire v
            JOIN biens b ON v.id_bien = b.id_bien
            LEFT JOIN locataires l ON v.id_locataire = l.id_locataire
            WHERE b.id_societe = ?
            ORDER BY v.date_versement DESC
            """,
            (id_societe,),
        )
    return fetchall(
        """
        SELECT v.*, b.adresse_complete, b.id_societe,
               l.identite_complete
        FROM versements_gestionnaire v
        JOIN biens b ON v.id_bien = b.id_bien
        LEFT JOIN locataires l ON v.id_locataire = l.id_locataire
        ORDER BY v.date_versement DESC
        """
    )

BASE_ANNEE_PERIODE_FIN = 'periode_fin'
BASE_ANNEE_PERIODE_DEBUT = 'periode_debut'
BASE_ANNEE_DATE_VERSEMENT = 'date_versement'

def _date_iso_ou_none(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur or '').strip()
    if len(texte) != 10:
        return None
    try:
        datetime.strptime(texte, '%Y-%m-%d')
    except ValueError:
        return None
    return texte

def annee_du_versement(versement: dict) -> dict:
    """Documentation retirée de la version publique."""
    fin = _date_iso_ou_none(versement.get('periode_fin'))
    debut = _date_iso_ou_none(versement.get('periode_debut'))
    if fin:
        annee, base = int(fin[:4]), BASE_ANNEE_PERIODE_FIN
    elif debut:
        annee, base = int(debut[:4]), BASE_ANNEE_PERIODE_DEBUT
    else:
        jour = _date_iso_ou_none(versement.get('date_versement'))
        annee = int(jour[:4]) if jour else None
        base = BASE_ANNEE_DATE_VERSEMENT if jour else None
    periode_ok = bool(fin and debut and debut <= fin)
    return {
        'annee': annee,
        'base': base,
        'a_cheval': bool(fin and debut and fin[:4] != debut[:4]),
        'mois_debut': debut[:7] if periode_ok else None,
        'mois_fin': fin[:7] if periode_ok else None,
    }

def get_versements_deleguee_societe(id_societe: str) -> list:
    """Documentation retirée de la version publique."""
    lignes = fetchall(
        """
        SELECT v.*, b.adresse_complete
        FROM versements_gestionnaire v
        JOIN biens b ON v.id_bien = b.id_bien
        WHERE b.id_societe = ?
        ORDER BY v.date_versement, v.id_versement
        """,
        (id_societe,),
    )
    resultat = []
    for ligne in lignes:
        v = dict(ligne)
        v['fiscal'] = annee_du_versement(v)
        resultat.append(v)
    return resultat

def get_totaux_versements_gestionnaire_annee(id_societe: str, annee) -> dict:
    """Documentation retirée de la version publique."""
    annee = int(annee)
    comptes = [v for v in get_versements_deleguee_societe(id_societe)
               if v['fiscal']['annee'] == annee]

    def _somme(colonne):
        return sum(int(round(float(v.get(colonne) or 0))) for v in comptes)

    return {
        "nb_versements": len(comptes),
        "total_loyer_brut": _somme('loyer_brut_encaisse'),
        "total_honoraires": _somme('honoraires_gestionnaire'),
        "total_autres_retenues": _somme('autres_retenues'),
        "total_net_recu": _somme('montant_net_recu'),
    }

def insert_quittance_importee(data: dict) -> str:
    """Documentation retirée de la version publique."""
    mois_couvert = data.get("mois_couvert", "")
    if mois_couvert and mois_couvert < mois_plancher():
        raise RefusMetier(_msg_date_plancher())

    id_quittance = _gen_id("QIMP-")
    execute(
        """
        INSERT INTO quittances_importees (
            id_quittance_importee, id_bien, id_locataire,
            mois_couvert, emetteur, numero_externe, montant_total,
            fichier_pdf_chemin, fichier_pdf_nom_affiche, notes, date_import,
            id_emetteur_gestionnaire, id_emetteur_syndic
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            id_quittance,
            data.get("id_bien", ""),
            data.get("id_locataire") or None,
            mois_couvert,
            data.get("emetteur", ""),
            data.get("numero_externe", ""),
            int(data.get("montant_total", 0)),
            data.get("fichier_pdf_chemin", ""),
            data.get("fichier_pdf_nom_affiche", ""),
            data.get("notes", ""),
            _now_iso(),
            data.get("id_emetteur_gestionnaire") or None,
            data.get("id_emetteur_syndic") or None,
        ),
    )
    return id_quittance

def update_quittance_importee(id_quittance: str, data: dict) -> None:
    """Documentation retirée de la version publique."""
    mois_couvert = data.get("mois_couvert", "")
    if mois_couvert and mois_couvert < mois_plancher():
        raise RefusMetier(_msg_date_plancher())

    execute(
        """
        UPDATE quittances_importees SET
            id_bien                     = ?,
            id_locataire                = ?,
            mois_couvert                = ?,
            emetteur                    = ?,
            numero_externe              = ?,
            montant_total               = ?,
            fichier_pdf_chemin          = ?,
            fichier_pdf_nom_affiche     = ?,
            notes                       = ?,
            id_emetteur_gestionnaire    = ?,
            id_emetteur_syndic          = ?
        WHERE id_quittance_importee = ?
        """,
        (
            data.get("id_bien", ""),
            data.get("id_locataire") or None,
            data.get("mois_couvert", ""),
            data.get("emetteur", ""),
            data.get("numero_externe", ""),
            int(data.get("montant_total", 0)),
            data.get("fichier_pdf_chemin", ""),
            data.get("fichier_pdf_nom_affiche", ""),
            data.get("notes", ""),
            data.get("id_emetteur_gestionnaire") or None,
            data.get("id_emetteur_syndic") or None,
            id_quittance,
        ),
    )

def delete_quittance_importee(id_quittance: str) -> None:
    """Documentation retirée de la version publique."""
    row = get_quittance_importee_by_id(id_quittance)
    if row and row.get("fichier_pdf_chemin"):
        _supprimer_pdf_disque(row["fichier_pdf_chemin"])
    execute(
        "DELETE FROM quittances_importees WHERE id_quittance_importee = ?",
        (id_quittance,),
    )

def get_quittance_importee_by_id(id_quittance: str) -> dict | None:
    """Documentation retirée de la version publique."""
    return fetchone(
        "SELECT * FROM quittances_importees WHERE id_quittance_importee = ?",
        (id_quittance,),
    )

def get_quittances_importees(
    id_bien: str | None = None,
    id_societe: str | None = None,
) -> list:
    """Documentation retirée de la version publique."""
    if id_bien:
        return fetchall(
            """
            SELECT qi.*, b.adresse_complete, b.id_societe,
                   l.identite_complete
            FROM quittances_importees qi
            JOIN biens b ON qi.id_bien = b.id_bien
            LEFT JOIN locataires l ON qi.id_locataire = l.id_locataire
            WHERE qi.id_bien = ?
            ORDER BY qi.mois_couvert DESC, qi.date_import DESC
            """,
            (id_bien,),
        )
    if id_societe:
        return fetchall(
            """
            SELECT qi.*, b.adresse_complete, b.id_societe,
                   l.identite_complete
            FROM quittances_importees qi
            JOIN biens b ON qi.id_bien = b.id_bien
            LEFT JOIN locataires l ON qi.id_locataire = l.id_locataire
            WHERE b.id_societe = ?
            ORDER BY qi.mois_couvert DESC, qi.date_import DESC
            """,
            (id_societe,),
        )
    return fetchall(
        """
        SELECT qi.*, b.adresse_complete, b.id_societe,
               l.identite_complete
        FROM quittances_importees qi
        JOIN biens b ON qi.id_bien = b.id_bien
        LEFT JOIN locataires l ON qi.id_locataire = l.id_locataire
        ORDER BY qi.mois_couvert DESC, qi.date_import DESC
        """
    )
