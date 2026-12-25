"""Documentation retirée de la version publique."""
import re

from db.fiscal.tva_echeance import TAXE, contexte_tva_du_bien
from db.quittances_periodicite import TRIMESTRIELLE, nom_court

PERIODICITES_AVIS = ('mensuel', 'trimestriel')

TEXTE_AVIS_DU_TRIMESTRE = "Ce locataire reçoit l'avis du trimestre : ouvrez l'avis du {trimestre}."
TEXTE_QUITTANCE_DU_TRIMESTRE = "Ce locataire reçoit l'avis du trimestre : ouvrez la quittance du {trimestre}."
TEXTE_LIEN_AVIS_DU_TRIMESTRE = "Ouvrir l'avis du {trimestre}"
TEXTE_LIEN_QUITTANCE_DU_TRIMESTRE = "Ouvrir la quittance du {trimestre}"

TEXTE_TVA_TRIMESTRE_BAIL_TRIMESTRIEL = "La TVA du trimestre ne tombe pas juste : recalculez la TVA de {mois}."
TEXTE_TVA_TRIMESTRE_BAIL_MENSUEL = ("La TVA de cet avis du trimestre ne tombe pas juste : ce locataire reçoit l'avis de chaque mois. "
                                    "Établissez l'avis de chaque mois, ou réglez son avis d'échéance sur « Chaque trimestre », puis recalculez "
                                    "la TVA de {mois}.")

TEXTE_AVIS_TRIMESTRE_TVA_COMPRISE = ("Avis du trimestre d'un loyer saisi « TVA comprise » : prévu dans une prochaine version. Réglez l'avis "
                                     "d'échéance de ce locataire sur « Chaque mois ».")
TEXTE_LIEN_FICHE_LOCATAIRE = "Ouvrir la fiche du locataire"
ANCRE_REGLAGE_AVIS = '#champ_periodicite_avis'

TEXTE_RYTHME_VERROUILLE = ("Le rythme des avis ne peut plus être changé : des loyers de ce locataire ont déjà été facturés ou leur TVA calculée à ce "
                           "rythme, et la TVA déclarée en dépend. Pour un changement de rythme convenu avec le locataire, notez-le et établissez "
                           "les avis hors du logiciel jusqu'à la prochaine version.")

TEXTE_RESTAURATION_RYTHME = ("Le loyer de {mois} de {nom} ne peut pas être restauré : sa TVA a été calculée au rythme trimestriel, et l'avis de "
                             "ce locataire est maintenant réglé « Chaque mois ». Remettez « Chaque trimestre » dans la fiche du locataire, "
                             "puis restaurez ce loyer. Rien n'a été modifié.")

TEXTE_RESTAURATION_HORS_LOGICIEL = ("Le loyer de {mois} de {nom} ne peut pas être restauré dans le logiciel pour l'instant : sa TVA a été "
                                    "calculée au rythme trimestriel, et l'avis de ce locataire, maintenant réglé « Chaque mois », ne peut "
                                    "plus revenir à « Chaque trimestre » ({raison}). Établissez l'avis de ce mois hors du logiciel. Rien "
                                    "n'a été modifié.")
RAISON_LOCATAIRE_SORTI = "ce locataire est sorti"
RAISON_RYTHME_VERROUILLE = "des loyers de ce locataire ont déjà été facturés ou leur TVA calculée à ce rythme"
RAISON_BIEN_NON_TAXE = "aucun bien soumis à la TVA ne lui est rattaché"

def bail_soumis_tva(conn, id_bien):
    """Documentation retirée de la version publique."""
    return contexte_tva_du_bien(conn, id_bien).statut == TAXE

def periodicite_avis_a_ecrire(conn, id_bien, choisie, actuelle):
    """Documentation retirée de la version publique."""
    if choisie in PERIODICITES_AVIS and bail_soumis_tva(conn, id_bien):
        return choisie
    if actuelle in PERIODICITES_AVIS:
        return actuelle
    return 'mensuel'

def trimestre_du_mois(mois):
    """Documentation retirée de la version publique."""
    lu = re.fullmatch(r'([0-9]{4})-([0-9]{2})', mois) if isinstance(mois, str) else None
    if lu is None or not 1 <= int(lu.group(2)) <= 12:
        return None
    return int(lu.group(1)), (int(lu.group(2)) - 1) // 3 + 1

def libelle_trimestre(mois):
    """Documentation retirée de la version publique."""
    trimestre = trimestre_du_mois(mois)
    return None if trimestre is None else nom_court(trimestre[0], trimestre[1])

def avis_du_trimestre(conn, id_locataire):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT id_bien_affecte, periodicite_avis FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    if ligne is None or ligne[1] != 'trimestriel':
        return False
    return bool(bail_soumis_tva(conn, ligne[0]))

def avis_propose(bail_soumis, periodicite_avis, periodicite_quittance):
    """Documentation retirée de la version publique."""
    if bail_soumis:
        return 'trimestre' if periodicite_avis == 'trimestriel' else 'mois'
    return 'les_deux' if periodicite_quittance == TRIMESTRIELLE else 'mois'

def lien_avis_du_trimestre(id_locataire, mois):
    """Documentation retirée de la version publique."""
    from flask import has_request_context, url_for
    trimestre = trimestre_du_mois(mois)
    if trimestre is None:
        return None, None
    adresse = None
    if has_request_context():
        adresse = url_for('locatif.avis_trimestre_apercu', id_locataire=id_locataire, annee=trimestre[0], trimestre=trimestre[1])
    return adresse, TEXTE_LIEN_AVIS_DU_TRIMESTRE.format(trimestre=libelle_trimestre(mois))

def lien_quittance_du_trimestre(id_locataire, mois):
    """Documentation retirée de la version publique."""
    from flask import has_request_context, url_for
    trimestre = trimestre_du_mois(mois)
    if trimestre is None:
        return None, None
    adresse = None
    if has_request_context():
        adresse = url_for('flux.quittance_trimestrielle', id_locataire=id_locataire, annee=trimestre[0], trimestre=trimestre[1])
    return adresse, TEXTE_LIEN_QUITTANCE_DU_TRIMESTRE.format(trimestre=libelle_trimestre(mois))

def lien_fiche_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    from flask import has_request_context, url_for
    adresse = None
    if has_request_context():
        adresse = url_for('locataires.locataires_modifier', id_locataire=id_locataire) + ANCRE_REGLAGE_AVIS
    return adresse, TEXTE_LIEN_FICHE_LOCATAIRE

def bail_trimestriel(conn, id_locataire):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT periodicite_avis FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    return ligne is not None and ligne[0] == 'trimestriel'
