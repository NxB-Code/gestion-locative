"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory

from database import (
    get_communications, get_communication, ajouter_communication,
    supprimer_communication, get_stats_communications,
    get_locataires, get_locataire, get_bien, get_societes, get_societe, fetchall,
    TYPES_COMMUNICATION, STATUTS_COMMUNICATION,
)
from routes._patrimoine_contextuel import resultat_a_verifier
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file
import os, re, logging
from datetime import date, datetime, timedelta
from services.navigation_unifiee import (
    destination_navigation, nav_url, reponse_navigation,
)

bp = Blueprint('communications', __name__)

def _parametres_journal():
    """Documentation retirée de la version publique."""
    params = {k: request.args[k] for k in ('locataire', 'societe', 'q', 'page')
              if request.args.get(k)}
    locataire = get_locataire(params['locataire']) if params.get('locataire') else None
    if params.get('locataire') and not locataire:
        abort(404)
    if params.get('societe'):
        if not get_societe(params['societe']):
            abort(404)
        if locataire:
            bien = get_bien(locataire.get('id_bien_affecte'))
            if not bien or bien.get('id_societe') != params['societe']:
                abort(404)
    return params

def _rendre_communication(template, *, fiche_etat_saisie=None, **contexte):
    if fiche_etat_saisie is None:
        if request.method != 'GET':
            raise ValueError('Le résultat du POST doit être explicite.')
        fiche_etat_saisie = 'propre'
    identifiant = contexte.get('pre_loc') or contexte.get('filtre_locataire') or ''
    locataire = get_locataire(identifiant) if identifiant else None
    titre = 'Historique des communications' if template == 'communications_liste.html' else 'Journaliser un échange'
    if locataire:
        titre += ' — ' + (locataire.get('identite_complete') or '') + ' · ' + locataire['id_locataire']
    contexte['cible_communication'] = locataire
    societe = get_societe(contexte.get('filtre_societe')) if contexte.get('filtre_societe') else None
    if societe:
        titre += ' — ' + (societe.get('nom_societe') or '') + ' · ' + societe['id_societe']
    if not locataire and not societe:
        titre += ' — journal global'
    if locataire:
        contexte['nav_scope'] = {
            'niveau': 'locataire',
            'libelle': locataire.get('identite_complete') or locataire['id_locataire'],
        }
    elif societe:
        contexte['nav_scope'] = {
            'niveau': 'societe',
            'libelle': societe.get('nom_societe') or societe['id_societe'],
        }
    params = contexte['journal_params']
    retour_url = url_for('communications.communications_liste', **params)
    contexte['communication_action'] = nav_url(
        'communications.communication_ajouter', **params)
    contexte['communication_cle'] = 'communication:ajouter:' + params.get('locataire', 'global')
    contexte.update(fiche_mode='lecture' if template == 'communications_liste.html' else 'edition',
                    fiche_etat_saisie=fiche_etat_saisie,
                    fiche_contexte={'chemin': ['Dossiers locataires', 'Communications'], 'titre': titre,
                                     'retour_url': retour_url,
                                     'retour_libelle': 'Journal des communications'})
    if fiche_etat_saisie == 'refus':
        reponse = reponse_navigation('refus')
        if reponse is not None:
            return reponse
    return render_template(template, **contexte)

def _retour_navigation(defaut):
    destination = destination_navigation(defaut)
    return reponse_navigation('succes', destination=destination) or redirect(destination)

def _resultat_a_verifier_navigation(cle, action, verification):
    reponse = reponse_navigation('a_verifier', destination=verification)
    return reponse or resultat_a_verifier(cle, action, verification)

def _avec_locataire_courant(locataires, identifiant):
    courant = get_locataire(identifiant) if identifiant else None
    if courant and not any(l['id_locataire'] == identifiant for l in locataires):
        return [courant, *locataires]
    return locataires

@bp.route('/communications')
def communications_liste():
    params = _parametres_journal()
    id_locataire = request.args.get('locataire', '')
    id_societe   = request.args.get('societe', '')
    if id_locataire and not get_locataire(id_locataire):
        abort(404)
    if id_societe and not get_societe(id_societe):
        abort(404)
    recherche    = request.args.get('q', '').strip()
    page         = safe_int(request.args.get('page'), 1)
    comms_all    = get_communications(id_locataire if id_locataire else None, limit=-1)
    if id_societe:
        locs_soc = {l['id_locataire'] for l in fetchall(
            'SELECT l.id_locataire FROM locataires l JOIN biens b ON b.id_bien=l.id_bien_affecte WHERE b.id_societe=?',
            (id_societe,))}
        comms_all = [c for c in comms_all if c['id_locataire'] in locs_soc]
    if recherche:
        r = recherche.lower()
        comms_all = [c for c in comms_all
                     if r in (c.get('identite_complete') or '').lower()
                     or r in (c.get('objet') or '').lower()
                     or r in (c.get('contenu') or '').lower()
                     or r in (c.get('destinataire') or '').lower()
                     or r in (c.get('type_communication') or '').lower()]
    communications, pg = paginer(comms_all, page, par_page=30)
    locataires   = get_locataires('Actif', id_societe=id_societe) if id_societe else get_locataires('Actif')
    locataires = _avec_locataire_courant(locataires, id_locataire)
    societes     = get_societes()
    if id_societe and not any(s['id_societe'] == id_societe for s in societes):
        societes.append(get_societe(id_societe))
    stats        = get_stats_communications()
    return _rendre_communication('communications_liste.html',
                           communications=communications, pg=pg,
                           locataires=locataires,
                           filtre_locataire=id_locataire,
                           filtre_societe=id_societe,
                           societes=societes,
                           stats=stats,
                           journal_params=params,
                           recherche=recherche,
                           placeholder="Rechercher une communication...")

@bp.route('/communications/ajouter', methods=['GET', 'POST'])
def communication_ajouter():
    params = _parametres_journal()
    if request.method == 'POST':
        f = request.form
        id_loc = f.get('id_locataire', '').strip()
        if not id_loc or not get_locataire(id_loc):
            flash("Le locataire selectionne est introuvable.", 'danger')
            locataires = get_locataires('Actif')
            return _rendre_communication('communication_form.html', fiche_etat_saisie='refus',
                                   locataires=locataires,
                                   pre_loc=id_loc, pre_flux=f.get('id_flux', ''),
                                   pre_type=f.get('type_communication', 'Note'),
                                   journal_params=params,
                                   types=TYPES_COMMUNICATION,
                                   statuts=STATUTS_COMMUNICATION,
                                   today_date=f.get('date_communication', date.today().isoformat()))
        try:
            ajouter_communication(
                id_locataire       = id_loc,
                type_communication = f.get('type_communication', 'Note'),
                objet              = f.get('objet', ''),
                contenu            = f.get('contenu', ''),
                date_communication = f.get('date_communication', date.today().isoformat()),
                destinataire       = f.get('destinataire', ''),
                envoye_par         = f.get('envoye_par', ''),
                id_flux            = f.get('id_flux', ''),
                statut             = f.get('statut', 'Envoyé'),
            )
        except Exception:
            logging.error('Communication : résultat à vérifier', exc_info=True)
            return _resultat_a_verifier_navigation('communication:ajouter:' + params.get('locataire', 'global'),
                                        url_for('communications.communication_ajouter', **params),
                                        url_for('communications.communications_liste', locataire=id_loc))
        flash('Communication enregistrée.', 'success')
        return _retour_navigation(
            url_for('.communications_liste', **(params or {'locataire': id_loc})))

    pre_loc  = request.args.get('locataire', '')
    pre_flux = request.args.get('flux', '')
    pre_type = request.args.get('type', 'Note')

    if pre_loc and not get_locataire(pre_loc):
        abort(404)
    locataires = _avec_locataire_courant(get_locataires('Actif'), pre_loc)
    return _rendre_communication('communication_form.html',
                           locataires=locataires,
                           pre_loc=pre_loc, pre_flux=pre_flux, pre_type=pre_type,
                           types=TYPES_COMMUNICATION,
                           statuts=STATUTS_COMMUNICATION,
                           journal_params=params,
                           today_date=date.today().isoformat())

@bp.route('/communications/<int:id_communication>/supprimer', methods=['POST'])
def communication_supprimer(id_communication):
    params = _parametres_journal()
    communication = get_communication(id_communication)
    if not communication:
        abort(404)
    retour = url_for('communications.communications_liste', **params)
    try:
        supprimer_communication(id_communication)
    except Exception:
        logging.error('Suppression communication : résultat à vérifier', exc_info=True)
        return _resultat_a_verifier_navigation(f'communication:supprimer:{id_communication}',
                                    url_for('communications.communication_supprimer', id_communication=id_communication, **params), retour)
    flash('Communication supprimée.', 'success')
    return _retour_navigation(retour)

