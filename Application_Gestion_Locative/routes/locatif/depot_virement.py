"""Documentation retirée de la version publique."""
from flask import flash, redirect, request, url_for

from db import depot_virements as virements
from services.navigation_unifiee import rediriger_localement, reponse_navigation
from services.refus_metier import RefusMetier, message_pour_utilisateur

from . import bp

bp.add_app_template_global(virements.ecran_du_depot, 'depot_ecran')
bp.add_app_template_global(virements.virements_des_documents, 'depot_virements_documents')
bp.add_app_template_global(virements.virements_de_la_liste, 'depot_virements_liste')

def _repondre(id_locataire, action, succes):
    """Documentation retirée de la version publique."""
    bilan = url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire)
    retour = request.form.get('retour') or bilan
    try:
        action()
    except RefusMetier as refus:
        flash(message_pour_utilisateur(refus), 'warning')
        return reponse_navigation('refus') or rediriger_localement(retour, bilan)
    flash(succes, 'success')
    return reponse_navigation('succes', destination=retour) or rediriger_localement(retour, bilan)

@bp.route('/dg/<id_locataire>/virement-du-reste', methods=['POST'])
def depot_virement_du_reste(id_locataire):
    f = request.form
    return _repondre(id_locataire, lambda: virements.noter_virement(
        id_locataire, f.get('montant', ''), f.get('date_virement', ''), f.get('date_approbation', ''),
        f.get('reste_affiche', ''), request.remote_addr or ''), "Virement du reste noté.")

@bp.route('/dg/<id_locataire>/virement-du-reste/<int:id_virement>/retirer', methods=['POST'])
def depot_virement_retirer(id_locataire, id_virement):
    return _repondre(id_locataire,
                     lambda: virements.annuler_virement(id_locataire, id_virement, request.remote_addr or ''),
                     "Virement retiré.")
