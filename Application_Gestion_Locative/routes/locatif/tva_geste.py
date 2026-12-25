# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from flask import abort, redirect, render_template, request, url_for

from database import get_locataire_pour_avis
from db import tva_geste as geste
from db.avis_periodicite import avis_du_trimestre, lien_avis_du_trimestre
from db.core import get_db_context
from db.fiscal.tva_echeance import libelle_mois_tva
from db.point_de_reprise import refus_document
from db.quittances_tva import page_document_bloque
from db.ventilation_loyers import sql_flux_vivant
from routes.locatif.avis import _avis_autorise_pour_mode
from services.refus_metier import message_pour_utilisateur

from . import bp

@bp.route('/avis/echeance/<id_transaction>/tva', methods=['GET', 'POST'])
def tva_echeance_geste(id_transaction):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        flux = conn.execute("SELECT f.id_locataire AS id_locataire, f.mois_facturation AS mois_facturation FROM flux_financiers f "
                            f"WHERE f.id_transaction = ? AND {sql_flux_vivant('f')}", (id_transaction,)).fetchone()
    if flux is None:
        abort(404)
    id_locataire, mois = flux['id_locataire'], flux['mois_facturation']
    loc = get_locataire_pour_avis(id_locataire)
    if not loc or not _avis_autorise_pour_mode(loc):
        abort(404)
    with get_db_context() as conn:
        du_trimestre = avis_du_trimestre(conn, id_locataire)
    retour = (lien_avis_du_trimestre(id_locataire, mois) if du_trimestre
              else (url_for('locatif.avis_apercu', id_locataire=id_locataire, mois=mois), geste.TEXTE_OUVRIR_AVIS_DU_MOIS))
    if refus_document(id_locataire, [mois]):
        return redirect(retour[0], code=303)
    message, statut = None, 200
    if request.method == 'POST':
        try:
            ecrite = geste.appliquer(id_transaction, request.form.get('jeton') or '')
        except geste.RefusGesteTva as refus:
            return page_document_bloque(message_pour_utilisateur(refus), retour), 409
        except geste.ApercuPerime:
            message, statut = geste.TEXTE_APERCU_PERIME, 409
        else:
            if ecrite is None:
                return redirect(retour[0], code=303)
            return page_document_bloque(geste.texte_fait(ecrite), retour, titre=geste.TITRE_FAIT)
    try:
        with get_db_context() as conn:
            proposition = geste.preparer(conn, id_transaction)
    except geste.RefusGesteTva as refus:
        return page_document_bloque(message_pour_utilisateur(refus), retour), statut
    if proposition is None:
        return redirect(retour[0], code=303)
    return render_template('tva_echeance_geste.html', libelle=proposition.libelle, nom=loc.get('identite_complete') or id_locataire,
                           mois=libelle_mois_tva(proposition.mois), lignes=geste.lignes_de_l_apercu(proposition), message=message,
                           documents_remis=geste.TEXTE_DOCUMENTS_REMIS, jeton=proposition.jeton,
                           action_url=url_for('locatif.tva_echeance_geste', id_transaction=id_transaction),
                           retour_url=retour[0]), statut
