"""Documentation retirée de la version publique."""
import smtplib
import logging
import sqlite3
from datetime import date, datetime

from flask import request, redirect, url_for, flash, abort
from routes.locatif._vues_contextuelles import render_operations, perimetre_dossiers
from db.documents import phrase_refus_envoi_modele

from database import (
    get_locataire, get_locataire_pour_avis,
    get_baux_expirants, get_parametres_smtp,
    get_parametre, rendre_template_email, execute, fetchone,
    get_conges_en_cours,
    initialiser_checklist_conge, get_checklist_conge, toggle_etape_conge,
    get_timeline_sortie, sortie_enregistree,
    ouvrir_contentieux, get_contentieux_locataire, get_tous_contentieux,
    escalader_contentieux, clore_contentieux,
    ajouter_action_contentieux, get_actions_contentieux,
    get_score_risque_locataire,
    NIVEAUX_CONTENTIEUX, TYPES_ACTION_CONTENTIEUX,
    get_flux_impayes_locataire,
    get_palier_impaye, PALIERS_IMPAYES,
    get_montant_du_et_detail,
)
from helpers import safe_int, montant_fr, euros_to_cents
from . import bp
from db.fin_loyer import fin_du_preavis
from .relances import gardes_tva_relances

@bp.route('/alertes/bail')
def alertes_bail():
    """Documentation retirée de la version publique."""
    return redirect(url_for('dashboard.a_traiter', categorie='baux'), code=302)

@bp.route('/alertes/bail/<id_locataire>/email', methods=['POST'])
def alertes_bail_email(id_locataire):
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    smtp = get_parametres_smtp()
    if not smtp['smtp_host'] or not smtp['smtp_user']:
        flash(smtp.get('envoi_desactive_motif') or 'Configurez d\'abord les paramètres SMTP.', 'warning')
        return redirect(url_for('locatif.alertes_bail'))

    dest_type = request.form.get('dest', 'gestionnaire')
    loc = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)

    contexte_bail = {
        'identite_complete':   loc['identite_complete'],
        'adresse_complete':    loc['adresse_complete'],
        'date_expiration_bail': loc.get('date_expiration_bail', ''),
        'representant_legal':  loc.get('representant_legal') or loc.get('nom_societe', ''),
        'nom_societe':         loc.get('nom_societe', ''),

        'message_renouvellement': '',
    }
    if dest_type == 'locataire':
        if not loc['email_contact']:
            flash('Ce locataire n\'a pas d\'email renseigné.', 'warning')
            return redirect(url_for('locatif.alertes_bail'))
        destinataire = loc['email_contact']
        rendu_bail = rendre_template_email('alerte_bail', contexte_bail)
        if rendu_bail and rendu_bail.get('erreur'):

            flash(phrase_refus_envoi_modele(rendu_bail, avec_lien=True), 'danger')
            return redirect(url_for('locatif.alertes_bail'))
        if rendu_bail:
            sujet = rendu_bail['sujet']
            corps  = rendu_bail['corps']
        else:
            sujet = f"Votre bail arrive à échéance — {loc['adresse_complete']}"
            corps = (f"Madame, Monsieur {loc['identite_complete']},\n\n"
                     f"Votre bail pour le logement au {loc['adresse_complete']} "
                     f"arrive à échéance le {loc.get('date_expiration_bail', '')}.\n\n"
                     f"Cordialement,\n{contexte_bail['representant_legal']}\n{loc.get('nom_societe', '')}")
    else:

        dest_gestionnaire = get_parametre('alertes_bail_dest', smtp['smtp_from'] or smtp['smtp_user'])
        if not dest_gestionnaire:
            flash('Aucune adresse gestionnaire configurée dans les paramètres.', 'warning')
            return redirect(url_for('locatif.alertes_bail'))
        destinataire = dest_gestionnaire
        sujet = f"Alerte bail expirant — {loc['identite_complete']} ({loc['adresse_complete']})"
        corps = (f"Alerte automatique — bail expirant\n\n"
                 f"Locataire  : {loc['identite_complete']}\n"
                 f"Bien       : {loc['adresse_complete']}\n"
                 f"Expiration : {loc.get('date_expiration_bail', '')}\n\n"
                 f"Pensez à contacter le locataire ou à déclencher une procédure de renouvellement.")
    try:
        msg = MIMEMultipart()
        msg['From']    = smtp['smtp_from'] or smtp['smtp_user']
        msg['To']      = destinataire
        msg['Subject'] = sujet
        msg.attach(MIMEText(corps, 'plain', 'utf-8'))
        with smtplib.SMTP(smtp['smtp_host'], int(smtp['smtp_port'] or 587)) as srv:
            srv.ehlo(); srv.starttls()
            srv.login(smtp['smtp_user'], smtp['smtp_mdp'])
            srv.sendmail(msg['From'], msg['To'], msg.as_string())
        flash(f'Email envoyé à {destinataire}.', 'success')
    except smtplib.SMTPAuthenticationError:
        flash("Échec authentification email. Vérifiez les paramètres SMTP.", 'danger')
    except smtplib.SMTPRecipientsRefused:
        flash("Adresse email du destinataire refusée.", 'danger')
    except smtplib.SMTPException as e:
        logging.warning(f"Erreur SMTP temporaire alerte bail : {type(e).__name__}")
        flash("Erreur temporaire d'envoi. Réessayez dans quelques instants.", 'warning')
    except Exception as e:
        logging.critical(f"Erreur inattendue envoi alerte bail : {e}", exc_info=True)
        flash("Erreur système lors de l'envoi.", 'danger')
    return redirect(url_for('locatif.alertes_bail'))

@bp.route('/alertes/bail/<id_locataire>/desactiver', methods=['POST'])
def alertes_bail_desactiver(id_locataire):
    """Documentation retirée de la version publique."""
    try:
        execute("UPDATE locataires SET desactiver_alerte_email=1 WHERE id_locataire=?",
                (id_locataire,))
        flash('Alertes email désactivées pour ce locataire.', 'success')
    except sqlite3.OperationalError as e:
        logging.error(f"Erreur base de données désactivation alerte {id_locataire} : {e}")
        flash("Erreur technique. Veuillez réessayer.", 'danger')
    except Exception as e:
        logging.critical(f"Erreur inattendue désactivation alerte {id_locataire} : {e}", exc_info=True)
        flash("Une erreur inattendue s'est produite. Contactez l'administrateur.", 'danger')
    return redirect(url_for('locatif.alertes_bail'))

@bp.route('/conges')
def conges_liste():
    """Documentation retirée de la version publique."""
    conges = get_conges_en_cours()
    ids_dossiers, chemin_dossiers, filtres_dossiers = perimetre_dossiers()
    if ids_dossiers is not None:
        conges = [l for l in conges if l['id_locataire'] in ids_dossiers]
    today  = date.today().isoformat()

    enrichis = []
    for c in conges:
        date_fin = fin_du_preavis(
            c, c['date_conge'], c['origine_conge'],
            c['type_lot'], c['zone_tendue'], c.get('regime_location') or ''
        )
        if date_fin:
            jours = (date.fromisoformat(date_fin) - date.today()).days
        else:
            jours = None
        initialiser_checklist_conge(c['id_locataire'])
        checklist = get_checklist_conge(c['id_locataire'])
        nb_faites = sum(1 for e in checklist if e['fait'])
        enrichis.append({
            **dict(c),
            'date_fin_preavis': date_fin,
            'jours_restants': jours,
            'nb_etapes': len(checklist),
            'nb_faites': nb_faites,
        })
    return render_operations('conges_liste.html', chemin_dossiers=chemin_dossiers, filtres_dossiers=filtres_dossiers, conges=enrichis, today=today)

@bp.route('/conges/<id_locataire>')
def conge_detail(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire(id_locataire)
    if not loc:
        abort(404)
    initialiser_checklist_conge(id_locataire)
    checklist  = get_checklist_conge(id_locataire)
    nb_fait    = sum(1 for e in checklist if e['fait'])
    origine    = 'Locataire' if loc['date_conge_locataire'] else 'Bailleur'
    date_conge = loc['date_conge_locataire'] or loc['date_conge_bailleur'] or ''

    bien = fetchone(
        "SELECT type_lot, zone_tendue, regime_location FROM biens WHERE id_bien = ?",
        (loc['id_bien_affecte'],)
    ) if loc['id_bien_affecte'] else None
    type_lot    = (bien['type_lot']    if bien else '') or ''
    zone_tendue = (bien['zone_tendue'] if bien else 0)  or 0
    regime      = (bien['regime_location'] if bien else '') or ''
    date_fin    = fin_du_preavis(loc, date_conge, origine, type_lot, zone_tendue, regime) if date_conge else None
    jours       = (date.fromisoformat(date_fin) - date.today()).days if date_fin else None

    timeline = get_timeline_sortie(id_locataire, loc)
    return render_operations('conge_detail.html',
                           loc=loc, checklist=checklist,
                           nb_fait=nb_fait, nb_total=len(checklist),
                           origine=origine, date_conge=date_conge,
                           date_fin_preavis=date_fin, jours_restants=jours,
                           timeline=timeline, sortie_enregistree=sortie_enregistree(id_locataire, loc))

@bp.route('/conges/<id_locataire>/checklist', methods=['POST'])
def conge_toggle_checklist(id_locataire):
    """Documentation retirée de la version publique."""
    id_etape = safe_int(request.form.get('id_etape'))
    fait     = 1 if request.form.get('fait') == '1' else 0
    toggle_etape_conge(id_etape, fait)
    return redirect(url_for('locatif.conge_detail', id_locataire=id_locataire))

@bp.route('/contentieux')
def contentieux_liste():
    contentieux = get_tous_contentieux()
    ids_dossiers, chemin_dossiers, filtres_dossiers = perimetre_dossiers()
    if ids_dossiers is not None:
        contentieux = [l for l in contentieux if l['id_locataire'] in ids_dossiers]

    for c in contentieux:
        c['score_risque'] = get_score_risque_locataire(c['id_locataire'])

        c['palier'] = get_palier_impaye(c['id_locataire'])
    return render_operations('contentieux_liste.html', chemin_dossiers=chemin_dossiers, filtres_dossiers=filtres_dossiers,
                           contentieux=contentieux,
                           niveaux=NIVEAUX_CONTENTIEUX,
                           paliers_impayes=PALIERS_IMPAYES)

@bp.route('/contentieux/<id_locataire>')
def contentieux_detail(id_locataire, carte_etat_saisie='propre'):
    from database import get_locataire
    loc = get_locataire(id_locataire)
    if not loc:
        abort(404)
    contentieux = get_contentieux_locataire(id_locataire)
    if not contentieux:
        flash('Aucun dossier contentieux ouvert pour ce locataire.', 'warning')
        return redirect(url_for('locatif.contentieux_liste'))
    actions = get_actions_contentieux(contentieux['id_contentieux'])
    score = get_score_risque_locataire(id_locataire)
    niveau_info = NIVEAUX_CONTENTIEUX.get(contentieux['niveau_escalade'], NIVEAUX_CONTENTIEUX[1])
    niveau_suivant = NIVEAUX_CONTENTIEUX.get(contentieux['niveau_escalade'] + 1)

    palier = get_palier_impaye(id_locataire)
    return render_operations('contentieux_detail.html', carte_etat_saisie=carte_etat_saisie,
                           loc=loc,
                           contentieux=contentieux,
                           actions=actions,
                           score=score,
                           niveau_info=niveau_info,
                           niveau_suivant=niveau_suivant,
                           types_action=TYPES_ACTION_CONTENTIEUX,
                           niveaux=NIVEAUX_CONTENTIEUX,
                           palier=palier,
                           paliers_impayes=PALIERS_IMPAYES)

@bp.route('/contentieux/<id_locataire>/action', methods=['POST'])
def contentieux_ajouter_action(id_locataire):
    contentieux = get_contentieux_locataire(id_locataire)
    if not contentieux:
        abort(404)
    f = request.form
    type_action = f.get('type_action', '').strip()
    description = f.get('description', '').strip()

    montant_recouvre = euros_to_cents(f.get('montant_recouvre', '0') or 0)
    if not type_action:
        flash('Le type d\'action est requis.', 'danger')
        if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1':
            return contentieux_detail(id_locataire, 'refus')
    else:
        ajouter_action_contentieux(
            contentieux['id_contentieux'],
            type_action, description,
            montant_recouvre
        )
        flash('Action enregistrée.', 'success')
    return redirect(url_for('locatif.contentieux_detail', id_locataire=id_locataire))

@bp.route('/contentieux/<id_locataire>/escalader', methods=['POST'])
def contentieux_escalader(id_locataire):
    contentieux = get_contentieux_locataire(id_locataire)
    if not contentieux:
        abort(404)
    escalader_contentieux(contentieux['id_contentieux'])
    nouveau_niveau = min(contentieux['niveau_escalade'] + 1, 4)
    ajouter_action_contentieux(
        contentieux['id_contentieux'],
        NIVEAUX_CONTENTIEUX[nouveau_niveau]['label'],
        f'Escalade vers niveau {nouveau_niveau} : {NIVEAUX_CONTENTIEUX[nouveau_niveau]["label"]}'
    )
    flash(f'Dossier escaladé : {NIVEAUX_CONTENTIEUX[nouveau_niveau]["label"]}.', 'warning')
    return redirect(url_for('locatif.contentieux_detail', id_locataire=id_locataire))

MOTIFS_CLOTURE_CONTENTIEUX = {
    'Soldé':                    "Le dossier est soldé, aucun montant restant dû.",
    'Abandon de créance':       "Le bailleur renonce explicitement à recouvrer le solde restant dû.",
    'Relogement du locataire':  "Le locataire a été relogé, dossier clos sans recouvrement complet.",
    'Erreur de saisie':         "Le dossier a été ouvert par erreur (montant ou locataire incorrect).",
    'Autre':                    "Motif libre, précisé dans le champ complémentaire.",
}

_MOTIFS_CLOTURE_AVEC_SOLDE_DU = {'Abandon de créance', 'Erreur de saisie'}

@bp.route('/contentieux/<id_locataire>/clore', methods=['POST'])
def contentieux_clore(id_locataire):
    """Documentation retirée de la version publique."""
    contentieux = get_contentieux_locataire(id_locataire)
    if not contentieux:
        abort(404)
    notes = request.form.get('notes_cloture', '').strip()
    motif = request.form.get('motif_cloture', '').strip()
    motif_autre = request.form.get('motif_cloture_autre', '').strip()

    if not motif or motif not in MOTIFS_CLOTURE_CONTENTIEUX:
        flash('Le motif de clôture est obligatoire. Sélectionnez un motif dans la liste.', 'danger')
        return (contentieux_detail(id_locataire, 'refus')
                if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1'
                else redirect(url_for('locatif.contentieux_detail', id_locataire=id_locataire)))

    if motif == 'Autre' and not motif_autre:
        flash('Précisez le motif de clôture dans le champ complémentaire.', 'danger')
        return (contentieux_detail(id_locataire, 'refus')
                if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1'
                else redirect(url_for('locatif.contentieux_detail', id_locataire=id_locataire)))

    solde_du = contentieux.get('montant_actuel', 0) or 0
    if solde_du > 0:
        if motif not in _MOTIFS_CLOTURE_AVEC_SOLDE_DU:
            from helpers import montant_fr
            flash(
                f"Solde restant dû : {montant_fr(solde_du)}. Sélectionnez un motif de clôture "
                f"cohérent (abandon de créance ou erreur de saisie) ou soldez le dossier avant "
                f"de le clôturer.",
                'danger'
            )
            return (contentieux_detail(id_locataire, 'refus')
                if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1'
                else redirect(url_for('locatif.contentieux_detail', id_locataire=id_locataire)))
        if motif == 'Abandon de créance' and request.form.get('confirmation_abandon_creance') != '1':
            flash(
                "Confirmation manquante : cochez la case de confirmation pour abandonner la "
                "créance restante avant de clôturer ce dossier.",
                'danger'
            )
            return (contentieux_detail(id_locataire, 'refus')
                if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1'
                else redirect(url_for('locatif.contentieux_detail', id_locataire=id_locataire)))

    motif_stocke = f"{motif} — {motif_autre}" if motif == 'Autre' else motif
    clore_contentieux(contentieux['id_contentieux'], notes, motif_stocke)
    flash('Dossier contentieux clôturé.', 'success')
    return redirect(url_for('locatif.contentieux_liste'))

@bp.route('/contentieux/<id_locataire>/ouvrir', methods=['POST'])
def ouvrir_contentieux_route(id_locataire):
    loc = get_locataire(id_locataire)
    if not loc:
        flash('Locataire introuvable : ouverture du contentieux impossible.', 'danger')
        return redirect(url_for('locatif.contentieux_liste'))

    detail = get_montant_du_et_detail(id_locataire) or {}

    garde_tva = gardes_tva_relances({id_locataire: detail}).get(id_locataire) if detail else None
    if garde_tva and garde_tva['bloquant']:
        flash(garde_tva['message'], 'danger')
        return redirect(url_for('locatif.contentieux_liste'))
    montant = int(detail.get('montant_total_centimes') or 0)
    id_c = ouvrir_contentieux(id_locataire, montant)

    sommes = detail.get('sommes') or {}
    composition = ''
    if sommes:
        parts = [('loyers et charges échus', sommes.get('loyers_charges', 0) - sommes.get('arriere_ouverture', 0)),
                 ('arriéré antérieur', sommes.get('arriere_ouverture', 0)),
                 ('à restituer', sommes.get('total_restitution', 0))]
        if sommes.get('parti'):
            parts += [(libelle, valeur) for libelle, valeur in (
                ('régularisation des charges', (sommes.get('regularisation') or {}).get('montant', 0)),
                ('versé en trop', -sommes.get('credit', 0)),
                ('dépôt de garantie déduit', -sommes.get('depot_deduit', 0))) if valeur]
        composition = f" ({', '.join(f'{libelle} : {montant_fr(valeur)}' for libelle, valeur in parts)})"

    ajouter_action_contentieux(id_c, 'Ouverture du dossier',
                               f'Dossier ouvert — montant dû : {montant_fr(montant)}{composition}')
    flash(f'Dossier contentieux ouvert ({montant_fr(montant)} dû).', 'info')
    if garde_tva and garde_tva['signal']:
        flash(garde_tva['signal'], 'info')
    return redirect(url_for('locatif.contentieux_detail', id_locataire=id_locataire))
