# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from db.core import get_db_context
from db.fiscal.tva_echeance import PIED_TVA_PAS_FACTURE
from services.refus_metier import RefusMetier

_CLE_PARAMETRE = 'avis_tient_lieu_de_facture'
CHAMP_AVIS_FACTURE = 'avis_facture'
OPTIONS_AVIS_FACTURE = (('non', 'Non'), ('oui', 'Oui'))
LEGENDE_AVIS_FACTURE = "L'avis d'échéance tient lieu de facture"
AIDE_AVIS_FACTURE = ("Oui : sur l'avis d'un bail soumis à la TVA, la phrase « " + PIED_TVA_PAS_FACTURE + " » disparaît dès que "
                     "cet avis peut être émis comme facture. Les quittances ne changent pas.")
MSG_REFUS_AVIS_FACTURE = ("Choix non reconnu pour « L'avis d'échéance tient lieu de facture » : choisissez « Oui » ou « Non ». "
                          "Rien n'a été enregistré.")
JOURNAL_AVIS_FACTURE = "Avis tenant lieu de facture modifié"

def avis_tient_lieu_de_facture(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    if not id_societe:
        return False
    sql = "SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?"
    params = (_CLE_PARAMETRE, str(id_societe))
    if conn is not None:
        ligne = conn.execute(sql, params).fetchone()
    else:
        with get_db_context() as ouverte:
            ligne = ouverte.execute(sql, params).fetchone()
    return bool(ligne) and ligne[0] == 'oui'

def valider_avis_facture(valeur):
    """Documentation retirée de la version publique."""
    if valeur not in ('oui', 'non'):
        raise RefusMetier(MSG_REFUS_AVIS_FACTURE)
    return valeur

def ecrire_avis_facture(id_societe, valeur, conn=None):
    """Documentation retirée de la version publique."""
    if not id_societe or not str(id_societe).strip():
        raise ValueError("Société à indiquer pour enregistrer « L'avis d'échéance tient lieu de facture ».")
    valide = valider_avis_facture(valeur)
    sql = "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)"
    params = (_CLE_PARAMETRE, valide, str(id_societe))
    if conn is not None:
        conn.execute(sql, params)
    else:
        with get_db_context(commit=True) as ouverte:
            ouverte.execute(sql, params)
    return valide
