"""Documentation retirée de la version publique."""
from datetime import date

from flask import flash, redirect, request, url_for
from markupsafe import Markup

from db import regularisation_paiements as paie
from db.core import connexion_de_lecture
from db.depot_garantie import regularisation_arretee
from db.depot_virements import total_vire
from helpers import montant_fr
from services.annees_regularisation import est_parti
from services.navigation_unifiee import rediriger_localement, reponse_navigation
from services.refus_metier import RefusMetier, message_pour_utilisateur

from . import bp
from ._vues_contextuelles import render_operations

def _liste(annee=None):
    return url_for('locatif.regularisation_liste', **({'annee': annee} if annee else {}))

def _page(id_reg, saisie=None, message=None):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        reg, refus = paie.dossier_et_refus(conn, id_reg)
        lu = paie.reste_a_payer(id_reg, conn=conn) if reg else None
    if reg is None:
        flash(refus, 'warning')
        return reponse_navigation('refus') or redirect(_liste())
    reste = lu['reste']
    if not refus and not reste:
        refus = paie.phrase_reste_nul(lu)
    propose, plafond, deja = abs(reste), None, ''
    if not refus:
        try:
            plafond, deja = paie.limite_du_depot(reg['id_locataire'], reg['annee'], reste)
        except RefusMetier as illisible:
            refus = message_pour_utilisateur(illisible)
    if plafond is not None:
        propose = min(propose, plafond)
        if not plafond:
            refus = deja
    valeurs = {'montant': montant_fr(propose).removesuffix('€').strip(),
               'date_paiement': date.today().isoformat(), 'moyen': paie.MOYENS[0], 'notes': ''}
    valeurs.update(saisie or {})
    return render_operations(
        'regularisation_paiement.html', reg=reg, lu=lu, reste=reste, refus=refus, message=message, valeurs=valeurs,
        moyens=paie.MOYENS, titre='Noter le remboursement' if reste < 0 else 'Noter le paiement',
        annee=reg['annee'], carte_etat_saisie='refus' if message else 'propre', lien_depot=plafond is not None,
        deja_retenu=abs(reste) - plafond if plafond and plafond < abs(reste) else 0,
        deja_sur_loyer=0 if refus else paie.versement_deja_sur_un_loyer(reg['id_locataire'], reste),
        a_confirmer=paie.phrase_a_confirmer(reg['id_locataire'], reg['annee'], lu['paiements']))

@bp.app_template_global()
def regul_du_bilan(id_locataire, stc, rest):
    """Documentation retirée de la version publique."""
    regul = (stc or {}).get('regularisation') or {}
    if not regul:
        return {'geste': '', 'id_reg': '', 'anciennes': ''}
    titre = ''
    if regul.get('id_reg') and regularisation_arretee(id_locataire, regul['annee']):
        titre = paie.geste_possible({'statut': 'Régularisé'}, {'reste': regul['montant_regul']})
    if titre and est_parti(id_locataire) and paie.plafond_apres_retenue(
            stc['bilan_flux']['total_du'], regul['montant_regul'], rest, stc['synthese']['question'], vire=total_vire(rest))[0] == 0:
        titre = ''
    return {'geste': titre, 'id_reg': regul.get('id_reg'),
            'anciennes': paie.phrase_des_annees_anciennes(id_locataire, regul['annee'])}

@bp.route('/regularisation/<id_reg>/paiement', methods=['GET', 'POST'])
def regularisation_paiement(id_reg):
    if request.method == 'GET':
        return _page(id_reg)
    saisie = {nom: request.form.get(nom, '') for nom in ('montant', 'date_paiement', 'moyen', 'notes')}
    try:
        paie.noter_paiement(id_reg, saisie['montant'], saisie['date_paiement'], saisie['moyen'], saisie['notes'],
                            request.form.get('reste_affiche', ''), request.remote_addr or '')
    except RefusMetier as refus:
        return _page(id_reg, saisie, message_pour_utilisateur(refus))

    sens = 'Remboursement' if request.form.get('reste_affiche', '').startswith('-') else 'Paiement'
    flash(f"{sens} de la régularisation noté.", 'success')
    with connexion_de_lecture() as conn:
        reg = paie.dossier_et_refus(conn, id_reg)[0]
    retour = request.form.get('retour_liste') or _liste(reg['annee'])
    return reponse_navigation('succes', destination=retour) or rediriger_localement(retour, _liste())

@bp.route('/regularisation/<id_reg>/paiement/<int:id_paiement>/annuler', methods=['POST'])
def regularisation_paiement_annuler(id_reg, id_paiement):
    page = url_for('locatif.regularisation_paiement', id_reg=id_reg)
    try:
        paie.annuler_paiement(id_reg, id_paiement, request.remote_addr or '')
    except paie.VirementPartage as refus:
        flash(Markup('{raison} <a href="{url}" class="alert-link">Ouvrir ce loyer</a>').format(
            raison=message_pour_utilisateur(refus),
            url=url_for('flux.flux_modifier', id_transaction=refus.id_transaction)), 'warning')
        return reponse_navigation('refus') or redirect(page)
    except RefusMetier as refus:
        flash(message_pour_utilisateur(refus), 'warning')
        return reponse_navigation('refus') or redirect(page)
    flash("Paiement retiré.", 'success')
    return reponse_navigation('succes', destination=page) or redirect(page)
