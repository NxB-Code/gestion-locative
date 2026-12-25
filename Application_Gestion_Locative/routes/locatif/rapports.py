"""Documentation retirée de la version publique."""
from datetime import date, datetime
import re

from flask import render_template, request, redirect, url_for, flash, current_app
from routes.locatif._vues_contextuelles import render_operations

from database import get_societes, get_donnees_rapport_mensuel
from helpers import generer_pdf_depuis_template
from services.refus_metier import message_pour_utilisateur
from . import bp

@bp.route('/rapports')
def rapports_liste():
    societes = get_societes()
    mois_defaut = date.today().strftime('%Y-%m')
    return render_operations('rapports.html', societes=societes, mois_defaut=mois_defaut)

@bp.route('/rapports/cloture-mensuelle')
def rapport_cloture_mensuelle_directe():
    """Documentation retirée de la version publique."""
    from services.cloture_mensuelle_directe import construire_cloture_mensuelle_locatif_direct

    mois = request.args.get('mois') or date.today().strftime('%Y-%m')
    id_societe = request.args.get('societe') or request.args.get('id_societe') or ''
    id_bien = request.args.get('bien') or request.args.get('id_bien') or ''

    try:
        vue = construire_cloture_mensuelle_locatif_direct(
            mois,
            id_societe=id_societe,
            id_bien=id_bien,
        )
    except ValueError as exc:
        flash(message_pour_utilisateur(exc), 'danger')
        return redirect(url_for('locatif.rapports_liste'))

    return render_template(
        'cloture_mensuelle_directe.html',
        **vue,
        societes=get_societes(),
    )

@bp.route('/rapports/mensuel')
def rapport_mensuel_pdf():
    """Documentation retirée de la version publique."""
    mois = request.args.get('mois', date.today().strftime('%Y-%m'))
    try:
        if not re.fullmatch(r'[0-9]{4}-[0-9]{2}', mois):
            raise ValueError
        dt = datetime.strptime(mois, '%Y-%m')
    except ValueError:
        flash("Période invalide : choisissez un mois au format AAAA-MM (01 à 12).", 'danger')
        return redirect(url_for('locatif.rapports_liste'))

    from pdf_service import calculer_code_verification, generer_qr_authenticite, get_pdf_engine
    if not get_pdf_engine():
        flash("Aucun moteur PDF installé. Exécutez : pip install weasyprint  ou  pip install xhtml2pdf", 'danger')
        return redirect(url_for('locatif.rapports_liste'))
    id_societe = request.args.get('societe', '') or None

    data = get_donnees_rapport_mensuel(mois, id_societe)

    _mois_fr = {
        1: 'Janvier', 2: 'Février', 3: 'Mars', 4: 'Avril',
        5: 'Mai', 6: 'Juin', 7: 'Juillet', 8: 'Août',
        9: 'Septembre', 10: 'Octobre', 11: 'Novembre', 12: 'Décembre',
    }
    mois_formate = f"{_mois_fr[dt.month]} {dt.year}"

    qr_payload = {
        'type': 'rapport_mensuel',
        'mois': mois,
        'societe': id_societe or 'toutes',
        'total_appele': data['total_appele'],
        'total_encaisse': data['total_encaisse'],
    }
    base_url = request.url_root.rstrip('/')
    qr_data_uri = generer_qr_authenticite(
        qr_payload,
        current_app.secret_key,
        base_url,
    )
    code_verification = calculer_code_verification(qr_payload, current_app.secret_key)

    nom_societe = data['societe']['nom_societe'] if data['societe'] else 'Toutes'
    nom_fichier = f"Rapport_{nom_societe}_{mois}.pdf"
    return generer_pdf_depuis_template('rapport_mensuel_pdf.html', {
        'data': data,
        'mois_formate': mois_formate,
        'date_generation': date.today().strftime('%d/%m/%Y'),
        'qr_data_uri': qr_data_uri,
        'code_verification': code_verification,
    }, nom_fichier, as_attachment=False)
