"""Documentation retirée de la version publique."""
from flask import flash, g, request

from db.frais_avances import avertissement_du_paiement
from db.loyers import RefusGestePaiement, corriger_paiement_detail
from db.paye_par_locataire import MODE, message_apres_paiement, refus_a_la_correction, refus_a_la_saisie
from services.carte_interne import est_carte_interne

def refus_des_frais(flux, montant, mode, notes, jeton):
    """Documentation retirée de la version publique."""
    refus = refus_a_la_saisie(flux, montant, mode, notes, jeton)
    if refus or request.form.get('frais_confirme'):
        return refus
    g.frais_a_confirmer = avertissement_du_paiement(flux, montant, mode, jeton, est_carte_interne())
    return g.frais_a_confirmer

def annoncer_la_depense(flux, montant, mode, notes, date_paiement):
    """Documentation retirée de la version publique."""
    if mode == MODE:
        flash(message_apres_paiement(flux.get('id_locataire'), montant, notes, date_paiement), 'info')

def corriger_paiement(id_transaction, id_detail, montant, date_paiement, reponses=None):
    """Documentation retirée de la version publique."""
    refus = refus_a_la_correction(id_transaction, id_detail, montant)
    if refus:
        raise RefusGestePaiement(refus)
    return corriger_paiement_detail(id_transaction, id_detail, montant, date_paiement, reponses=reponses)
