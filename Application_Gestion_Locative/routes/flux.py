"""Documentation retirée de la version publique."""
from flask import g, render_template, Blueprint, request, redirect, url_for, flash, abort, send_file, send_from_directory, session
from markupsafe import Markup
from routes.locatif._vues_contextuelles import render_operations as _render_operations, flash_resultat_a_verifier, MESSAGE_RESULTAT_A_VERIFIER, flash_refus_document, _refuser_document_taux_tva_invalide
from db.point_de_reprise import (refus_document, refus_depuis_document, refus_paiement_mois, refus_paiement_flux,
                                 reprise_du_locataire, mois_avant_reprise, message_modification_avant_reprise,
                                 message_paiement)
from services.carte_interne import est_carte_interne, refus_carte_interne, verification_carte_interne

from database import (
    get_flux, get_flux_synthese, get_transaction, get_stats, get_societes, get_biens, get_locataires,
    get_locataire, get_parametre, set_parametre, get_parametres_smtp,
    get_locataire_pour_avis, mode_suivi_locatif_operationnel, refus_quittance_a_la_demande,
    impact_mode_suivi,
    get_quittance_trimestrielle, execute, fetchall, fetchone,
    enregistrer_action, generer_flux_mensuels, preview_flux_mensuels,
    calculer_prorata_loyer, get_modeles_email, get_modele_email,
    rendre_template_email, get_bail_actif,
    get_solde_locataire, get_annees_flux,

    calculer_solde_comptable, determiner_statut_paiement,

    base_solde_non_ecretee,

    get_quittances_liste, get_quittances_unifiees, get_quittances_envoi_mois,

    ajouter_document_flux, get_documents_flux,
    supprimer_document_flux as db_supprimer_document_flux,
    get_db, get_db_context,

    insert_versement_gestionnaire, update_versement_gestionnaire,
    delete_versement_gestionnaire, get_versement_by_id, get_versements_gestionnaire,
    insert_quittance_importee, delete_quittance_importee,
    get_quittance_importee_by_id, get_quittances_importees,
    get_lignes_releve_par_flux,
)
from db.gestionnaires import get_gestionnaires, get_gestionnaire
from db.gestion import repere_remise, remise_vaut_pour
from db.gestion_deleguee import verifier_date_versement
from db.syndics import get_syndics, get_syndic
from db.quittances_periodicite import hors_trimestriels, contexte_quittances

from db.loyers import (
    get_quittance_annuelle, RefusSoumissionPaiement, statut_affiche_flux,
    abandonner_reste_flux, annuler_remise_flux, evaluer_abandon_reste_flux, RefusAbandonCreance, chaine_flux_locataire,
    SEUIL_ABANDON_CREANCE_CENTIMES, recaler_report_flux, RefusRecalageReport,

    recaler_chaine_locataire, flux_a_recaler, rapport_chaine, base_fraiche_flux, report_frais_flux, ChaineDejaAJour,
    ecrire_detail_encaissement_saisi, _date_fr, _notes_apres_report, _flux_est_annule, _detail_marquer_paye_seul,

    get_document_paiement_flux, get_flux_document_du_mois, lignes_compte_document, message_loyer_existant, motif_sans_document,

    RefusGestePaiement, supprimer_paiement_detail,
    dater_ecart_flux, recaler_encaisse_sur_paiements, tracer_encaisse_modifie_sans_date,
    ids_details_de_banque, refus_recalage_encaisse,
    get_paiements_detail as get_paiements_detail_flux,

    LIBELLE_MARQUER_PAYE,
)
from db.fiscal.encaissements import date_iso_canonique
from db.tva_saisie import RefusTvaCharges, champ_appele, ecrire_tva_figee, triplet_modifie, triplet_saisi
from db.quittances_tva import refus_document_periode
from db.garde_exercice_clos import annees_exercices_clos_touchees
from db.fiscal.tva_echeance import avec_tva_en_sus, tva_en_sus_stricte
from db.ventilation_loyers import (appel_propre_flux, remise_flux, sql_flux_du_compte, sql_tva_figee, ventiler_chaine_locataire,
                                   statut_du_flux, reste_du_a_ce_jour, STATUTS_FILTRE_FLUX,
                                   STATUT_ANNULE, STATUT_A_RATTACHER, STATUT_AVANT_REPRISE)
from db.entites import (get_flux_derives, filtrer_flux_par_statut, synthese_flux_derives, sans_avant_reprise,
                        totaux_page_flux, reste_ouverture_du_perimetre, enrichir_lignes_flux)

from services.gestion_deleguee_synthese import calculer_ecart_versement

from services.cloture_mensuelle_directe import mois_suivant
from validators import ValidationError, valider_flux, identifiant_valide, MSG_REFERENCE_LOYER_INVALIDE
from db.plancher import annee_plancher, date_plancher, mois_plancher
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from helpers import paginer, paginer_info, safe_int, safe_float, euros_to_cents, save_uploaded_file, allowed_file, get_base_url, envoyer_quittance_email, log_action
from services.frais_au_paiement import annoncer_la_depense, corriger_paiement, refus_des_frais
from services.refus_metier import RefusMetier, message_pour_utilisateur

MESSAGE_PDF_ECHEC = "Erreur lors de la génération du PDF : réessayez ; le détail est dans le journal."
from helpers import chemin_fichier_servable, adresse_des_documents, ranger_document_remis
from werkzeug.utils import secure_filename
import os, re, logging, time, sqlite3
from datetime import date, datetime, timedelta
import io
import uuid
from helpers_flash import flash_db_error

from services.navigation_unifiee import destination_navigation, est_navigation_unifiee, reponse_navigation, rediriger_localement, signer_retour

def _appel_propre_du_formulaire(transaction):
    """Documentation retirée de la version publique."""
    if not transaction:
        return None
    loyer, charges = transaction.get('loyer_hc_appele'), transaction.get('charges_appelees')
    if any(valeur is not None and not isinstance(valeur, int) for valeur in (loyer, charges)):
        return None

    try:
        tva = tva_en_sus_stricte({**transaction, 'loyer_hc_appele': loyer})
    except KeyError:
        return None
    return appel_propre_flux(avec_tva_en_sus({'loyer_hc_appele': loyer, 'charges_appelees': charges, 'remise_base': transaction.get('remise_base'), 'remise_taxe': transaction.get('remise_taxe')}, tva))

def render_operations(template, **contexte):
    """Documentation retirée de la version publique."""
    if template == 'flux_form.html':

        contexte.setdefault('appel_propre', _appel_propre_du_formulaire(contexte.get('transaction')))
        contexte.update(champ_appele(contexte, request.form if request.method == 'POST' else request.args, getattr(g, 'retour_carte', None)))
    if request.method == 'GET':
        contexte.setdefault('operations_retour_token', signer_retour(request.full_path))
    etat = contexte.get('carte_etat_saisie')
    if etat in ('refus', 'a_verifier') and not g.get('frais_a_confirmer'):
        reponse = reponse_navigation(etat, destination=contexte.get('carte_verification_url'))
        if reponse is not None:
            return reponse
    return _render_operations(template, **contexte)

def _retour_navigation(defaut):
    destination = destination_navigation(defaut)
    return reponse_navigation('succes', destination=destination) or redirect(destination)

bp = Blueprint('flux', __name__)

def _lien_archives_loyers():
    """Documentation retirée de la version publique."""
    return Markup('<a href="{url}" class="alert-link">Archives</a>').format(
        url=url_for('parametres.archives_liste') + '#tab-loyers')

def _message_loyers_annules(mois, noms):
    """Documentation retirée de la version publique."""
    return Markup("{n} loyer(s) annulé(s) pour {mois} : {noms}. Pour le reprendre, restaurez-le depuis {lien}.").format(
        n=len(noms), mois=mois, noms=', '.join(noms), lien=_lien_archives_loyers())

def _annoncer_bail_du_mois(bilan):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    changes = [f"{r['identite_complete']}, {montant_fr(r['nouveau_loyer'])} au lieu de {montant_fr(r['ancien_loyer'])} au "
               f"{date.fromisoformat(r['date_effet']).strftime('%d/%m/%Y')}" for r in bilan.get('renouvellements') or []]
    if changes:
        flash(f"Nouveau loyer du bail renouvelé écrit sur la fiche : {' ; '.join(changes)}.", 'info')
    for phrase in bilan.get('fiches_refusees') or []:
        flash(phrase, 'warning')
    refus = bilan.get('refus_bail') or []
    if refus:
        flash(f"{len(refus)} locataire(s) sans loyer créé. {' '.join(r['raison'] for r in refus)}", 'warning')

    sans_tva = bilan.get('tva_non_calculee') or []
    if sans_tva:
        noms = Markup(', ').join(
            Markup('<a href="{url}">{nom}</a> ({raison})').format(
                url=(url_for('biens.biens_modifier', id_bien=s['raison_bien']) if s['raison_bien']
                     else url_for('locataires.locataires_modifier', id_locataire=s['id_locataire'])), nom=s['identite_complete'],
                raison=s['raison'].replace(' (', ', ').replace(')', '')) for s in sans_tva)
        flash(Markup("{n} loyer(s) créé(s) SANS la TVA : {noms}. Complétez la fiche, puis utilisez « Calculer la TVA de cette "
                     "échéance », sur l'avis du mois.").format(n=len(sans_tva), noms=noms), 'warning')

def _locataire_suivi_locatif(id_locataire):
    loc = get_locataire_pour_avis(id_locataire) if id_locataire else None
    return loc if mode_suivi_locatif_operationnel((loc or {}).get('mode_suivi')) else None

def _transaction_suivi_locatif(t):
    if not t:
        return False
    if t.get('mode_suivi'):
        return mode_suivi_locatif_operationnel(t.get('mode_suivi'))
    return bool(_locataire_suivi_locatif(t.get('id_locataire')))

def _locataires_suivi_locatif_actifs():
    locataires = []
    for loc in get_locataires('Actif'):
        loc_detail = get_locataire_pour_avis(loc.get('id_locataire')) or loc
        if not mode_suivi_locatif_operationnel((loc_detail or {}).get('mode_suivi')):
            continue
        locataires.append({**loc, **loc_detail})
    return locataires

def _labels_modes_locatifs():
    return [
        impact_mode_suivi('suivi_complet')['label'],
        impact_mode_suivi('suivi_locatif_limite')['label'],
    ]

UPLOAD_DIR_FLUX = os.path.realpath(os.path.join(os.path.dirname(__file__), '..', 'uploads', 'flux'))

def _enrichir_document_paiement_transaction(transaction):
    """Documentation retirée de la version publique."""
    if transaction:
        transaction['document_paiement'] = get_document_paiement_flux(transaction)
        transaction['statut_affiche'] = transaction['document_paiement']['statut']
    return transaction

def _reste_abandonnable(flux, rapport=None, conn=None):
    """Documentation retirée de la version publique."""
    frais = (rapport or {}).get(flux.get('id_transaction'))
    base = (appel_propre_flux(flux) + frais['report']) if frais else base_solde_non_ecretee(flux)
    if calculer_solde_comptable(base, flux.get('total_encaisse_reel')) <= 0:
        return None
    precedents, suivants, attendu = chaine_flux_locataire(conn, flux)

    reprise = reprise_du_locataire(flux.get('id_locataire'), conn)
    avant_reprise = reprise if mois_avant_reprise(flux.get('mois_facturation'), reprise) else None
    reste, refus = evaluer_abandon_reste_flux(flux, precedents, suivants, attendu, avant_reprise)
    return None if refus else reste

def _chaines_perimees(flux_liste):
    """Documentation retirée de la version publique."""
    perimees, rapports = {}, {}
    with get_db_context() as conn:
        for id_locataire in {f.get('id_locataire') for f in flux_liste if f.get('id_locataire')}:
            rapport = rapport_chaine(conn, id_locataire)
            rapports[id_locataire] = rapport
            nb = sum(1 for r in rapport.values() if r['change'])
            if nb:
                perimees[id_locataire] = nb
    return perimees, rapports

def _cause_refus_confinement(identifiant):
    """Documentation retirée de la version publique."""
    if identifiant.endswith((' ', '.')):
        return "se termine par un point ou une espace"
    if any(c in '<>"|?*' for c in identifiant):
        return 'contient l\'un des caractères < > " | ? *'
    from helpers import est_nom_reserve_windows
    if est_nom_reserve_windows(identifiant):
        return "est un nom réservé par Windows"
    return "mène hors du dossier des justificatifs"

def _sauvegarder_justificatifs_flux(id_transaction, request_files):
    """Documentation retirée de la version publique."""
    fichiers = request_files.getlist('justificatifs')
    if not fichiers or not any(f.filename for f in fichiers):
        return

    dossier = None
    format_valide = (isinstance(id_transaction, str) and bool(id_transaction) and '..' not in id_transaction
                     and not re.search(r'[/\\:\x00-\x1f]', id_transaction))
    if format_valide:
        from helpers import chemin_document_confine
        try:
            dossier = chemin_document_confine(id_transaction, racine=UPLOAD_DIR_FLUX)
        except ValueError:
            dossier = None
    if dossier is None:
        if format_valide:

            flash("Les justificatifs n'ont pas été enregistrés : l'identifiant de ce flux "
                  + _cause_refus_confinement(id_transaction) + ".", 'warning')
        else:
            flash("Les justificatifs n'ont pas été enregistrés : l'identifiant de ce flux contient des caractères "
                  "non autorisés dans un nom de dossier (séparateur, « .. », « : » ou caractère de contrôle).",
                  'warning')
        return

    racine_flux = os.path.realpath(UPLOAD_DIR_FLUX)
    if not dossier.startswith(racine_flux + os.sep):
        flash("Les justificatifs n'ont pas été enregistrés : l'identifiant de ce flux "
              + _cause_refus_confinement(id_transaction) + ".", 'warning')
        return
    os.makedirs(dossier, exist_ok=True)
    for f in fichiers:
        if f and f.filename:
            nom_securise = secure_filename(f.filename)
            nom_final = f"{uuid.uuid4().hex}_{nom_securise}"
            chemin = os.path.join(dossier, nom_final)

            with open(chemin, 'xb') as destination:
                f.save(destination)
            ajouter_document_flux(
                id_transaction=id_transaction,
                nom_fichier=nom_securise,
                chemin_fichier=chemin,
            )

def _avertissement_date_loin_du_loyer(date_encaissement, mois):
    """Documentation retirée de la version publique."""
    saisie, premier = date_iso_canonique(date_encaissement), date_iso_canonique(f'{mois}-01')
    if not saisie or not premier or (date.fromisoformat(premier) - date.fromisoformat(saisie)).days <= 90:
        return None
    from db.quittances_presentation import liaison_premier_mois, mois_en_lettres
    lettres = mois_en_lettres(mois)
    return (f"Attention : ce paiement est daté du {_date_fr(saisie)}, plus de trois mois avant le loyer "
            f"{liaison_premier_mois(lettres)}{lettres}. Il a bien été enregistré : si l'année est fausse, corrigez-la "
            "dans « Détail paiements ».")

def _avertissements_saisie_encaissement(date_encaissement, loc, mois=None):
    """Documentation retirée de la version publique."""
    avertissements = []
    today_iso = date.today().isoformat()
    if date_encaissement and date_encaissement > today_iso:
        avertissements.append(
            f"Attention : la date d'encaissement ({date_encaissement}) est "
            f"postérieure à aujourd'hui. La saisie a bien été enregistrée ; "
            f"vérifiez qu'il ne s'agit pas d'une erreur."
        )
    lointaine = _avertissement_date_loin_du_loyer(date_encaissement, mois)
    if lointaine:
        avertissements.append(lointaine)
    if loc and (loc.get('statut_locataire') or '') == 'Sorti':
        avertissements.append(
            "Attention : ce locataire est marqué « Sorti ». "
            "L'encaissement a bien été enregistré."
        )
    return avertissements

def _perimetre_flux_interne(id_societe, id_bien, id_loc):
    """Documentation retirée de la version publique."""
    loc = get_locataire(id_loc) if id_loc else None
    if id_loc and not loc:
        abort(404)
    bien_demande = id_bien
    if id_loc:
        id_bien = loc.get('id_bien_affecte') or ''
    bien = fetchone("""SELECT b.*, s.nom_societe, s.id_societe AS societe_connue
                       FROM biens b LEFT JOIN societes s ON s.id_societe=b.id_societe
                       WHERE b.id_bien=?""", (id_bien,)) if id_bien else None
    if id_bien and not bien:
        abort(404)
    ancetres = {'societe': bool(id_loc or id_bien), 'bien': bool(id_loc)}
    messages = []
    if bien_demande and bien_demande != id_bien:
        messages.append("Le bien du filtre a été remplacé par celui du dossier demandé."
                        if id_bien else "Ce dossier n'a pas de bien affecté ; le filtre de bien a été retiré.")
    if ancetres['societe']:
        societe_cible = (bien.get('societe_connue') or '') if bien else ''

        societes_demandees = [request.args.get(k) for k in ('societe', 'id_societe')]
        if any(valeur and valeur != societe_cible for valeur in societes_demandees):
            messages.append("La société du filtre a été corrigée selon le bien ou le dossier demandé."
                            if societe_cible else "Ce dossier n'est rattaché à aucune société ; le filtre de société a été retiré.")
        if session.get('id_societe') and session['id_societe'] != societe_cible:
            messages.append("Les flux suivent le bien ou le dossier affiché ; le filtre de société de la session reste inchangé.")
        id_societe = societe_cible
    societe = fetchone("SELECT * FROM societes WHERE id_societe=?", (id_societe,)) if id_societe else None
    if id_societe and not societe:
        abort(404)
    return id_societe, id_bien, loc, bien, societe, ancetres, ' '.join(messages)

COLS_TRI_FLUX = {'mois_facturation', 'appele', 'encaisse', 'reste', 'statut_paiement', 'id_locataire', 'date_encaissement'}
ANCIENNES_CLES_TRI_FLUX = {'total_appele': 'appele', 'total_encaisse_reel': 'encaisse', 'solde_comptable': 'reste'}

def traduire_tri_flux(tri):
    """Documentation retirée de la version publique."""
    tri = ANCIENNES_CLES_TRI_FLUX.get(tri, tri)
    return tri if tri in COLS_TRI_FLUX else 'mois_facturation'

@bp.route('/flux')
def flux_liste():
    from services.retour_carte import preparer_retour_carte
    preparer_retour_carte()

    id_societe  = request.args.get('id_societe') or request.args.get('societe', '')
    id_bien     = request.args.get('bien', '')
    id_loc      = request.args.get('locataire', '')
    loc_contexte = bien_contexte = societe_contexte = None
    ancetres_flux = {}
    message_contexte_flux = ''
    if est_carte_interne():
        (id_societe, id_bien, loc_contexte, bien_contexte, societe_contexte,
         ancetres_flux, message_contexte_flux) = _perimetre_flux_interne(id_societe, id_bien, id_loc)
    statut      = request.args.get('statut', '')
    mois_debut  = request.args.get('mois_debut', '')
    mois_fin    = request.args.get('mois_fin', '')
    tri         = traduire_tri_flux(request.args.get('tri', 'mois_facturation'))
    ordre       = request.args.get('ordre', 'DESC')

    avant_reprise = 'masquer' if request.args.get('avant_reprise', '') == 'masquer' else ''
    if ordre.upper() not in ('ASC', 'DESC'):
        ordre = 'DESC'
    page        = safe_int(request.args.get('page'), 1)

    filtres = dict(
        id_locataire = id_loc      or None,
        id_bien      = id_bien     or None,
        id_societe   = id_societe  or None,
        mois_debut   = mois_debut  or None,
        mois_fin     = mois_fin    or None,
    )

    lignes_derivees = get_flux_derives(tri=tri, ordre=ordre, **filtres)
    if avant_reprise:
        lignes_derivees = sans_avant_reprise(lignes_derivees)
    lignes_derivees = filtrer_flux_par_statut(lignes_derivees, statut)

    seulement      = 'lignes' if statut else ('mois' if (mois_debut or mois_fin) else '')
    ouverture      = None if seulement else reste_ouverture_du_perimetre(id_locataire=filtres['id_locataire'], id_bien=filtres['id_bien'],
                                                                         id_societe=filtres['id_societe'])
    synthese       = synthese_flux_derives(lignes_derivees, reste_ouverture=ouverture, seulement=seulement)
    nb_impayes     = synthese['nb_impayes']
    nb_lignes      = len(lignes_derivees)

    pg = paginer_info(nb_lignes, page, par_page=50)
    debut_page = (pg['page'] - 1) * pg['par_page']
    flux = lignes_derivees[debut_page:debut_page + pg['par_page']]
    totaux_page = totaux_page_flux(flux)
    traces_du_jour = _traces_marquage_du_jour()

    societes   = get_societes()
    biens      = get_biens(id_societe if id_societe else None)
    locataires = get_locataires(id_societe=id_societe or None) if est_carte_interne() else get_locataires()
    if est_carte_interne():
        if id_bien:
            locataires = [loc for loc in locataires if loc.get('id_bien_affecte') == id_bien]

        for lignes, cible, cle in ((societes, societe_contexte, 'id_societe'),
                                   (biens, bien_contexte, 'id_bien'),
                                   (locataires, loc_contexte, 'id_locataire')):
            if cible and not any(ligne[cle] == cible[cle] for ligne in lignes):
                lignes.append(cible)

    solde_report_loc = None
    if id_loc:
        loc = get_locataire(id_loc)
        if loc:
            solde_report_loc = {'id': id_loc, 'nom': loc['identite_complete'],
                                'montant': loc['solde_report'] or 0}

    nb_filtres_actifs = sum(bool(v) for v in (id_societe, id_loc, statut, mois_debut, mois_fin, id_bien, avant_reprise))

    carte = getattr(g, 'retour_carte', None) or {}
    params_retour = dict(societe=id_societe, bien=id_bien, locataire=id_loc, statut=statut,
                         mois_debut=mois_debut, mois_fin=mois_fin, tri=tri, ordre=ordre, page=pg['page'],
                         avant_reprise=avant_reprise)
    params_retour.update(carte.get('params', {}))
    if est_carte_interne():
        params_retour['carte_interne'] = '1'
    url_liste_flux = url_for('flux.flux_liste', **{k:v for k,v in params_retour.items() if v != ''})

    from db.loyers import get_impayes
    impayes_relance = get_impayes()
    mois_relancables = {i['id_locataire']: set(i['mois_liste']) | set(i['mois_restitution']) for i in impayes_relance}

    mois_impayes = {i['id_locataire']: set(i['mois_liste']) for i in impayes_relance}

    chaines_perimees, rapports_chaines = _chaines_perimees(flux)
    with get_db_context() as conn:
        restes_abandonnables = [_reste_abandonnable(f, rapports_chaines.get(f.get('id_locataire')), conn) for f in flux]
    for f, reste_abandonnable in zip(flux, restes_abandonnables):
        f['relancable'] = bool(
            (f.get('mois_facturation') or '') in mois_relancables.get(f.get('id_locataire'), ()))

        f['marquage_du_jour'] = bool(
            f['id_transaction'] in traces_du_jour and marquage_du_jour(f, traces=traces_du_jour))
        f['abandon_reste'] = reste_abandonnable

        f['remise_accordee'] = remise_flux(f) if not int(f.get('archive') or 0) else 0
        f['recalage_report'] = (
            {'nb': chaines_perimees[f['id_locataire']]}
            if not int(f.get('archive') or 0) and chaines_perimees.get(f.get('id_locataire')) else None)
        if f.get('mois_facturation') and f['mois_facturation'] in mois_impayes.get(f.get('id_locataire'), ()):
            try:
                mois_parts = f['mois_facturation'].split('-')
                mois_date = date(int(mois_parts[0]), int(mois_parts[1]), 1)
                f['jours_impaye'] = (date.today() - mois_date).days
            except Exception:
                f['jours_impaye'] = 0
        else:
            f['jours_impaye'] = None
        from db.gestion import compter_relances
        rel = compter_relances(f.get('id_locataire', ''))
        f['nb_relances'] = rel['nb']
        d_rel = rel['derniere_date']
        f['derniere_relance'] = f"{d_rel[8:10]}/{d_rel[5:7]}/{d_rel[:4]}" if d_rel and len(d_rel) >= 10 else ''

    lignes_du_releve = get_lignes_releve_par_flux(
        [f['id_transaction'] for f in flux if f.get('rapproche') == 1])
    for f in flux:
        lignes_f = lignes_du_releve.get(f['id_transaction'])
        f['rapproche_avec'] = (dict(lignes_f[0], nb_autres=len(lignes_f) - 1)
                               if f.get('rapproche') == 1 and lignes_f else None)

    return render_operations('flux_liste.html',
                           ancetres_flux=ancetres_flux, message_contexte_flux=message_contexte_flux,
                           url_liste_flux=url_liste_flux, flux=flux, pg=pg,
                           societes=societes, biens=biens, locataires=locataires,
                           filtre_societe=id_societe, filtre_bien=id_bien,
                           filtre_loc=id_loc, filtre_statut=statut, statuts_filtre=STATUTS_FILTRE_FLUX,
                           filtre_mois_debut=mois_debut, filtre_mois_fin=mois_fin,
                           tri=tri, ordre=ordre, filtre_avant_reprise=avant_reprise,
                           synthese=synthese, totaux_page=totaux_page,
                           nb_impayes=nb_impayes, nb_total=nb_lignes,
                           solde_report_loc=solde_report_loc,
                           nb_filtres_actifs=nb_filtres_actifs)

@bp.route('/flux/sortie/<id_locataire>/loyer', methods=['POST'])
def flux_loyer_de_sortie(id_locataire):
    """Documentation retirée de la version publique."""
    from db.loyers import mois_sans_loyer_avant_sortie
    mois, date_sortie = request.form.get('mois', ''), request.form.get('date_sortie', '')
    motif, date_fin = request.form.get('motif_fin'), request.form.get('date_fin')
    etat = mois_sans_loyer_avant_sortie(id_locataire, date_sortie, motif=motif, date_fin=date_fin)
    ligne = next((m for m in etat['manquants'] if m['mois'] == mois), None)
    if ligne is None:
        flash(etat['refus'] or "Ce loyer n'est pas à créer : il existe déjà, ou le mois est hors de la période.", 'warning')
    else:
        demande = {'id_locataire': id_locataire, 'date_sortie': date_sortie, 'motif': motif, 'date_fin': date_fin,
                   'aucun_loyer': request.form.get('choix') == 'aucun'}
        bilan = {}
        nb_crees = generer_flux_mensuels(mois, bilan=bilan, sortie=demande)[0]
        _annoncer_bail_du_mois(bilan)
        fait = 'Aucun loyer dû, noté à 0,00 €' if demande['aucun_loyer'] else 'Loyer créé'
        flash(f"{fait} : {ligne['libelle']}." if nb_crees else f"Loyer non créé : {ligne['libelle']}.",
              'success' if nb_crees else 'warning')
    if request.form.get('retour') == 'bilan':
        return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire))
    return redirect(url_for('locataires.locataire_sortie', id_locataire=id_locataire, date_sortie=date_sortie,
                            motif_fin=motif, date_fin=date_fin))

@bp.route('/flux/ajouter', methods=['GET','POST'])
def flux_ajouter():
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    carte = preparer_retour_carte('locataire', 'id_locataire')
    locataires = get_locataires('Actif')
    verification_url = None
    etat_saisie = 'propre'
    if request.method == 'POST':
        etat_saisie = 'refus'
        f = request.form
        if carte and not carte['valide']:
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=None, locataires=locataires,
                                   action='Ajouter', mois_defaut='')

        try:
            _res_flux_aj = valider_flux(f)
            for _avert in _res_flux_aj.get('avertissements', []):
                flash(_avert, 'warning')
        except ValidationError as ve:
            for err in ve.erreurs:
                flash(err, 'danger')
            mois_defaut = date.today().strftime("%Y-%m")
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=None,
                                   locataires=locataires, action='Ajouter',
                                   mois_defaut=mois_defaut)

        if not identifiant_valide((f.get('id_transaction') or '').strip()):
            flash(MSG_REFERENCE_LOYER_INVALIDE, 'danger')
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                     carte_verification_url=verification_url, transaction=None,
                                     locataires=locataires, action='Ajouter', mois_defaut=f.get('mois_facturation', ''))

        _reference = (f.get('id_transaction') or '').strip()
        if fetchone("SELECT 1 AS n FROM flux_financiers WHERE id_transaction = ?", (_reference,)):
            flash(f"La référence « {_reference} » est déjà utilisée. Choisissez-en une autre. Rien n'a été enregistré.", 'danger')
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                     carte_verification_url=verification_url, transaction=None,
                                     locataires=locataires, action='Ajouter', mois_defaut=f.get('mois_facturation', ''))

        _id_loc_flux = f.get('id_locataire', '')
        if _id_loc_flux:
            _loc_flux = get_locataire(_id_loc_flux)
            if _loc_flux and _loc_flux.get('archive'):
                flash("Ce locataire est archivé. Impossible de créer un flux.", 'danger')
                mois_defaut = date.today().strftime("%Y-%m")
                return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=None,
                                       locataires=locataires, action='Ajouter',
                                       mois_defaut=mois_defaut)

        _mois_saisi = f.get('mois_facturation', '')
        if _id_loc_flux and _mois_saisi:
            _loyer_annule = fetchone(
                "SELECT id_transaction, archive FROM flux_financiers WHERE id_locataire = ? AND mois_facturation = ?",
                (_id_loc_flux, _mois_saisi))
            if _loyer_annule and _flux_est_annule(_loyer_annule):
                _nom_annule = (_loc_flux or {}).get('identite_complete') or _id_loc_flux
                reponse = _refus_mois_annule(_mois_saisi, [_nom_annule])
                if reponse is not None:
                    return reponse
                return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                         carte_verification_url=verification_url, transaction=dict(request.form),
                                         locataires=locataires, action='Ajouter', mois_defaut=_mois_saisi)
        try:
            loyer    = euros_to_cents(f.get('loyer_hc_appele'))
            charges  = euros_to_cents(f.get('charges_appelees'))
            total    = loyer + charges
            encaisse = euros_to_cents(f.get('total_encaisse_reel'))
            if loyer < 0 or charges < 0 or encaisse < 0:
                flash("Les montants ne peuvent pas etre negatifs.", "danger")
                mois_defaut = date.today().strftime("%Y-%m")
                return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=dict(request.form),
                                       locataires=locataires, action='Ajouter',
                                       mois_defaut=mois_defaut)

            if encaisse != 0 and _id_loc_flux:
                refus_reprise = refus_paiement_mois(_id_loc_flux, f.get('mois_facturation', ''))
                if refus_reprise:
                    flash(refus_reprise, 'danger')
                    return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                       carte_verification_url=verification_url, transaction=dict(request.form),
                                           locataires=locataires, action='Ajouter',
                                           mois_defaut=f.get('mois_facturation', ''))

            report_chaine = 0
            report_ouverture = 0
            origine_report = "solde d'ouverture"
            if _id_loc_flux and _loc_flux:
                report_chaine = report_frais_flux(
                    {'id_locataire': _id_loc_flux, 'mois_facturation': f.get('mois_facturation', ''),
                     'report_mois_precedent': 0})

                _anterieur = fetchone(
                    "SELECT f.mois_facturation FROM flux_financiers f JOIN locataires l ON l.id_locataire = f.id_locataire "
                    "WHERE f.id_locataire = ? AND " + sql_flux_du_compte('f', 'l') + " "
                    "AND f.mois_facturation < ? ORDER BY f.mois_facturation DESC LIMIT 1",
                    (_id_loc_flux, f.get('mois_facturation', '')))
                if _anterieur:
                    origine_report = _anterieur['mois_facturation']
                _ouverture = _loc_flux.get('solde_ouverture') or 0
                if not _anterieur and _ouverture:
                    report_ouverture = _ouverture
                    flash(f"Report d'ouverture de {report_ouverture/100:+.2f} € appliqué "
                          f"au premier flux de ce locataire (total appelé ajusté).", 'info')

            base_non_ecretee = total + report_chaine
            total = max(0, base_non_ecretee)
            solde = calculer_solde_comptable(base_non_ecretee, encaisse)

            if encaisse > total and total > 0:
                flash(f"Attention : le montant encaissé ({encaisse/100:.2f} €) dépasse le montant appelé "
                      f"({total/100:.2f} €). Trop-perçu de {(encaisse - total)/100:.2f} €. "
                      f"Vérifiez la saisie ou pensez à régulariser.", 'warning')
            statut  = determiner_statut_paiement(base_non_ecretee, encaisse)

            mois = f.get('mois_facturation','')

            if mois and not re.match(r'^\d{4}-\d{2}$', mois):
                flash(f"Format de mois invalide : « {mois} ». Attendu YYYY-MM (ex : 2025-01).", 'danger')
                return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=None,
                                       locataires=locataires, action='Ajouter',
                                       mois_defaut=date.today().strftime("%Y-%m"))

            if mois:
                mois_courant = date.today().strftime("%Y-%m")
                if mois > mois_courant:
                    flash(f"Impossible de créer une quittance pour le mois {mois} (mois futur). "
                          f"Le dernier mois autorisé est {mois_courant}.", 'danger')
                    return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=None,
                                           locataires=locataires, action='Ajouter',
                                           mois_defaut=mois_courant)

            num_q = f"Q-{mois}-{f.get('id_locataire','')}" if mois else ''

            if mois and f.get('id_locataire'):
                existant = fetchone(
                    "SELECT id_transaction FROM flux_financiers WHERE id_locataire = ? AND mois_facturation = ? AND archive=0",
                    (f['id_locataire'], mois)
                )
                if existant:
                    flash(message_loyer_existant(mois), 'warning')
                    return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=None,
                                           locataires=locataires, action='Ajouter',
                                           mois_defaut=mois)

            notes_flux = f.get('notes_paiement', '')

            notes_flux = _notes_apres_report(notes_flux, report_chaine, origine_report)

            verification_url = url_for('flux.flux_enregistrer_paiement',
                id_transaction=f['id_transaction'].strip(), _anchor='historique-paiements')
            etat_saisie = 'a_verifier'

            with get_db_context(commit=True) as conn_ajout:
                conn_ajout.execute("""INSERT INTO flux_financiers (
                        id_transaction, mois_facturation, id_locataire,
                        loyer_hc_appele, charges_appelees, total_appele,
                        total_encaisse_reel, date_encaissement, solde_comptable,
                        statut_paiement, type_document, numero_quittance, notes_paiement,
                        report_mois_precedent
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (f['id_transaction'].strip(), mois,
                     f['id_locataire'], loyer, charges, total,
                     encaisse, f.get('date_encaissement',''),
                     solde, statut, f.get('type_document','Quittance'),
                     num_q, notes_flux, report_chaine))
                ecrire_tva_figee(conn_ajout, f['id_transaction'].strip(), triplet_saisi(conn_ajout, f['id_locataire'], loyer, charges))
                recaler_chaine_locataire(f['id_locataire'], conn_ajout, cause="saisie manuelle d'un flux")

            ecrire_detail_encaissement_saisi(
                f['id_transaction'].strip(), f.get('date_encaissement', ''), encaisse)
            flash(f"Paiement « {f['id_transaction']} » enregistré.", 'success')

            for _avert_saisie in _avertissements_saisie_encaissement(
                    f.get('date_encaissement', ''),
                    _loc_flux if (_id_loc_flux and _loc_flux) else None, mois):
                flash(_avert_saisie, 'warning')
            enregistrer_action('creation', 'flux', f.get('id_transaction',''),
                               f"Flux créé pour {f.get('mois_facturation','')}",
                               ip_source=request.remote_addr)

            _sauvegarder_justificatifs_flux(f['id_transaction'].strip(), request.files)
            return _retour_navigation(url_retour_carte() or url_for('flux.flux_liste'))
        except sqlite3.IntegrityError as e:
            flash_resultat_a_verifier()
            mois_defaut = date.today().strftime("%Y-%m")
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=dict(request.form),
                                   locataires=locataires, action='Ajouter',
                                   mois_defaut=mois_defaut)
        except sqlite3.OperationalError as e:
            flash_resultat_a_verifier()
            mois_defaut = date.today().strftime("%Y-%m")
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=dict(request.form),
                                   locataires=locataires, action='Ajouter',
                                   mois_defaut=mois_defaut)
        except Exception as e:
            logging.critical(f"Erreur inattendue ajout flux : {e}", exc_info=True)
            flash_resultat_a_verifier()

    mois_defaut = '' if carte else date.today().strftime("%Y-%m")
    return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=None,
                           locataires=locataires, action='Ajouter',
                           mois_defaut=mois_defaut)

def _refus_mois_annule(mois, noms):
    """Documentation retirée de la version publique."""
    message = _message_loyers_annules(mois, noms)
    if not est_navigation_unifiee():
        flash(message, 'warning')
        return None
    flash(message.striptags(), 'warning')
    bloc = render_template('_navigation_refus_lien.html', action=request.path,
                           url=url_for('parametres.archives_liste') + '#tab-loyers', libelle='Archives',
                           nav_formulaire=request.form.get('nav_formulaire') or request.headers.get('X-Nav-Formulaire', ''))
    return reponse_navigation('refus', formulaire_html=bloc)

MSG_MODIFIER_LOYER_A_DETAILS = (
    "Ce loyer a des paiements détaillés : corrigez ou supprimez la ligne dans « Détail paiements » "
    "(bouton de la ligne du loyer) au lieu de modifier l'encaissé ou la date ici.")

def _modifier_change_encaisse_ou_date(transaction, form):
    """Documentation retirée de la version publique."""
    encaisse_poste = euros_to_cents(form.get('total_encaisse_reel'))
    encaisse_stocke = int(transaction.get('total_encaisse_reel') or 0)
    date_postee = date_iso_canonique(form.get('date_encaissement')) or ''
    date_stockee = date_iso_canonique(transaction.get('date_encaissement')) or ''
    return encaisse_poste != encaisse_stocke or date_postee != date_stockee

@bp.route('/flux/<id_transaction>/modifier', methods=['GET','POST'])
def flux_modifier(id_transaction):
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    carte = preparer_retour_carte()
    transaction = get_transaction(id_transaction)
    locataires  = get_locataires()
    if not transaction: abort(404)

    transaction = dict(transaction)
    transaction['nb_details'] = len(get_paiements_detail_flux(id_transaction))
    if request.method == 'GET':

        _reprise_get = reprise_du_locataire(transaction.get('id_locataire'))
        if mois_avant_reprise(transaction.get('mois_facturation'), _reprise_get):
            flash(message_modification_avant_reprise(_reprise_get), 'info')
    def _refus_carte(**contexte):
        return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=transaction, locataires=locataires,
                               action='Modifier', mois_defaut=transaction['mois_facturation'],
                               docs_flux=get_documents_flux(id_transaction), **contexte)
    verification_url = None
    etat_saisie = 'propre'
    if request.method == 'POST':
        etat_saisie = 'refus'

        if (transaction['nb_details'] and transaction.get('rapproche') != 1
                and _modifier_change_encaisse_ou_date(transaction, request.form)):
            flash(MSG_MODIFIER_LOYER_A_DETAILS, 'danger')
            return _refus_carte()

        if statut_du_flux(transaction) == 'Soldé':
            flash(
                "Attention : ce flux était soldé. Les montants ont été mis à jour.",
                'warning'
            )

        if transaction.get('rapproche') == 1:
            flash("Impossible de modifier un flux déjà rapproché bancairement.", 'danger')
            return _refus_carte()
        f = request.form

        try:
            _res_flux_mod = valider_flux(f, mois_enregistre=transaction['mois_facturation'])
            for _avert in _res_flux_mod.get('avertissements', []):
                flash(_avert, 'warning')
        except ValidationError as ve:
            for err in ve.erreurs:
                flash(err, 'danger')
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=transaction,
                                   locataires=locataires, action='Modifier',
                                   mois_defaut=transaction['mois_facturation'])

        mois_modif = f.get('mois_facturation', '')
        if mois_modif and not re.match(r'^\d{4}-\d{2}$', mois_modif):
            flash(f"Format de mois invalide : « {mois_modif} ». Attendu YYYY-MM (ex : 2025-01).", 'danger')
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=transaction,
                                   locataires=locataires, action='Modifier',
                                   mois_defaut=transaction['mois_facturation'])

        if mois_modif:
            mois_courant = date.today().strftime("%Y-%m")
            if mois_modif > mois_courant and mois_modif != transaction['mois_facturation']:
                flash(f"Impossible de modifier vers un mois futur ({mois_modif}).", 'danger')
                return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=transaction,
                                       locataires=locataires, action='Modifier',
                                       mois_defaut=mois_courant)
        try:
            loyer    = euros_to_cents(f.get('loyer_hc_appele'))
            charges  = euros_to_cents(f.get('charges_appelees'))
            total    = loyer + charges
            encaisse = euros_to_cents(f.get('total_encaisse_reel'))
            if loyer < 0 or charges < 0 or encaisse < 0:
                flash("Les montants ne peuvent pas etre negatifs.", "danger")
                return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=transaction,
                                       locataires=locataires, action='Modifier',
                                       mois_defaut=transaction['mois_facturation'],
                                       docs_flux=get_documents_flux(id_transaction))

            _enc_stocke_reprise = int(transaction.get('total_encaisse_reel') or 0)
            _position_reprise = ((f.get('id_locataire') or '') != (transaction.get('id_locataire') or '')
                                 or (f.get('mois_facturation') or '') != (transaction.get('mois_facturation') or ''))
            if encaisse != _enc_stocke_reprise or (encaisse != 0 and _position_reprise):
                refus_reprise = refus_paiement_mois(f.get('id_locataire'), f.get('mois_facturation', ''))
                if refus_reprise:
                    flash(refus_reprise, 'danger')
                    return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                       carte_verification_url=verification_url, transaction=transaction,
                                       locataires=locataires, action='Modifier',
                                       mois_defaut=transaction['mois_facturation'],
                                       docs_flux=get_documents_flux(id_transaction))

            change_position = (
                (f.get('id_locataire') or '') != (transaction.get('id_locataire') or '')
                or (f.get('mois_facturation') or '') != (transaction.get('mois_facturation') or '')
            )

            if change_position and f.get('id_locataire') and f.get('mois_facturation'):
                doublon_cible = fetchone(
                    "SELECT id_transaction FROM flux_financiers "
                    "WHERE id_locataire = ? AND mois_facturation = ? "
                    "AND archive = 0 AND id_transaction != ?",
                    (f['id_locataire'], f['mois_facturation'], id_transaction))
                if doublon_cible:
                    flash(message_loyer_existant(f['mois_facturation'], "Choisissez un autre mois."), 'danger')
                    return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=transaction,
                                           locataires=locataires, action='Modifier',
                                           mois_defaut=transaction['mois_facturation'],
                                           docs_flux=get_documents_flux(id_transaction))

            if change_position and f.get('id_locataire') and f.get('mois_facturation'):
                annule_cible = fetchone(
                    "SELECT id_transaction, archive FROM flux_financiers "
                    "WHERE id_locataire = ? AND mois_facturation = ? AND id_transaction != ?",
                    (f['id_locataire'], f['mois_facturation'], id_transaction))
                if annule_cible and _flux_est_annule(annule_cible):
                    loc_cible = get_locataire(f['id_locataire']) or {}
                    reponse = _refus_mois_annule(f['mois_facturation'],
                                                 [loc_cible.get('identite_complete') or f['id_locataire']])
                    if reponse is not None:
                        return reponse
                    saisie = dict(transaction, mois_facturation=f['mois_facturation'], id_locataire=f['id_locataire'],
                                  loyer_hc_appele=loyer, charges_appelees=charges,
                                  total_encaisse_reel=encaisse, date_encaissement=f.get('date_encaissement', ''),
                                  type_document=f.get('type_document', 'Quittance'),
                                  notes_paiement=f.get('notes_paiement', ''))
                    return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                             carte_verification_url=verification_url, transaction=saisie,
                                             locataires=locataires, action='Modifier',
                                             mois_defaut=f['mois_facturation'],
                                             docs_flux=get_documents_flux(id_transaction))

            verification_url = url_for('flux.flux_enregistrer_paiement',
                id_transaction=id_transaction, _anchor='historique-paiements')
            etat_saisie = 'a_verifier'

            with get_db_context(commit=True) as conn_modif:
                try:
                    triplet_tva = triplet_modifie(conn_modif, id_transaction, f['id_locataire'], loyer, charges)
                except RefusTvaCharges as refus:
                    flash(message_pour_utilisateur(refus), 'danger')
                    transaction.update(loyer_hc_appele=loyer, charges_appelees=charges)
                    return _refus_carte(appel_propre=None)
                conn_modif.execute("""UPDATE flux_financiers SET
                    mois_facturation=?, id_locataire=?, loyer_hc_appele=?,
                    charges_appelees=?, total_encaisse_reel=?,
                    date_encaissement=?, type_document=?, notes_paiement=?,
                    statut_paiement=CASE WHEN statut_paiement='En attente' THEN 'Impayé' ELSE statut_paiement END
                    WHERE id_transaction=?""",
                    (f.get('mois_facturation',''), f['id_locataire'],
                     loyer, charges, encaisse,
                     f.get('date_encaissement',''),
                     f.get('type_document','Quittance'),
                     f.get('notes_paiement',''), id_transaction))
                ecrire_tva_figee(conn_modif, id_transaction, triplet_tva)
                for _id_loc_maj in {f.get('id_locataire'), transaction.get('id_locataire')}:
                    if _id_loc_maj:
                        recaler_chaine_locataire(_id_loc_maj, conn_modif, cause=f"modification du flux {id_transaction}")

            appel_apres = appel_propre_flux(fetchone(
                f"SELECT loyer_hc_appele, charges_appelees, remise_base, remise_taxe, {sql_tva_figee(None)} "
                "FROM flux_financiers WHERE id_transaction=?", (id_transaction,)))
            phrase_credit = _phrase_compte_crediteur(id_transaction)
            if encaisse > appel_apres > 0 and phrase_credit:
                flash(f"Attention : le montant encaissé ({encaisse/100:.2f} €) dépasse le montant appelé de ce loyer "
                      f"({appel_apres/100:.2f} €). {phrase_credit}. Vérifiez la saisie ou pensez à régulariser.", 'warning')

            if (int(transaction.get('total_encaisse_reel') or 0) == 0 and encaisse > 0):
                ecrire_detail_encaissement_saisi(
                    id_transaction, f.get('date_encaissement', ''), encaisse)

            _enc_avant = int(transaction.get('total_encaisse_reel') or 0)
            if (not transaction['nb_details'] and _enc_avant > 0 and encaisse > 0
                    and encaisse != _enc_avant):
                tracer_encaisse_modifie_sans_date(id_transaction, _enc_avant, encaisse)
            flash('Paiement mis à jour.', 'success')
            _reprise_mod = reprise_du_locataire(f.get('id_locataire'))
            if mois_avant_reprise(f.get('mois_facturation', ''), _reprise_mod):
                flash(message_modification_avant_reprise(_reprise_mod), 'info')

            _loc_flux_mod = get_locataire(f['id_locataire']) if f.get('id_locataire') else None
            for _avert_saisie in _avertissements_saisie_encaissement(
                    f.get('date_encaissement', ''), _loc_flux_mod, f.get('mois_facturation', '')):
                flash(_avert_saisie, 'warning')
            enregistrer_action('modification', 'flux', id_transaction,
                               "Flux modifié", ip_source=request.remote_addr)

            _sauvegarder_justificatifs_flux(id_transaction, request.files)
            return _retour_navigation(url_retour_carte() or url_for('flux.flux_liste'))
        except sqlite3.IntegrityError as e:
            flash_resultat_a_verifier()
            if carte:
                return _refus_carte()
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=dict(request.form),
                                   locataires=locataires, action='Modifier',
                                   mois_defaut=transaction['mois_facturation'],
                                   docs_flux=get_documents_flux(id_transaction))
        except sqlite3.OperationalError as e:
            flash_resultat_a_verifier()
            if carte:
                return _refus_carte()
            return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=dict(request.form),
                                   locataires=locataires, action='Modifier',
                                   mois_defaut=transaction['mois_facturation'],
                                   docs_flux=get_documents_flux(id_transaction))
        except Exception as e:
            logging.critical(f"Erreur inattendue modification flux {id_transaction} : {e}", exc_info=True)
            flash_resultat_a_verifier()
    docs_flux = get_documents_flux(id_transaction)
    return render_operations('flux_form.html', carte_etat_saisie=etat_saisie,
                                   carte_verification_url=verification_url, transaction=transaction,
                           locataires=locataires, action='Modifier',
                           mois_defaut=transaction['mois_facturation'],
                           docs_flux=docs_flux)

@bp.route('/flux/document/<int:id_document>')
def telecharger_document_flux(id_document):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine, reponse_piece_jointe
    from database import get_db_context

    with get_db_context() as conn:
        doc = conn.execute("SELECT * FROM documents_flux WHERE id_document = ?", (id_document,)).fetchone()
    if not doc:
        flash("Document introuvable.", "danger")
        return redirect(destination_navigation(url_for('flux.flux_liste')))
    try:
        chemin = chemin_document_confine(doc['chemin_fichier'], racine=UPLOAD_DIR_FLUX, autoriser_absolu=True)
    except ValueError:
        abort(403, description='Chemin du justificatif non autorisé.')
    if not os.path.exists(chemin):
        flash("Le fichier de ce justificatif est introuvable sur le disque : "
              "il devra être restauré ou re-téléversé.", "danger")
        return redirect(destination_navigation(url_for('flux.flux_liste')))
    return reponse_piece_jointe(chemin, doc['nom_fichier'])

@bp.route('/flux/document/<int:id_document>/supprimer', methods=['POST'])
def supprimer_document_flux(id_document):
    """Documentation retirée de la version publique."""
    from database import get_db_context
    from services.retour_carte import preparer_retour_carte
    carte = preparer_retour_carte()

    with get_db_context() as conn:
        doc = conn.execute(
            "SELECT id_transaction FROM documents_flux WHERE id_document = ?", (id_document,)
        ).fetchone()
    db_supprimer_document_flux(id_document)
    flash("Justificatif supprimé.", "success")
    if doc:
        return redirect(url_for('flux.flux_modifier', id_transaction=doc['id_transaction'],
                                **(carte['params'] if carte else {})))
    return redirect(destination_navigation(url_for('flux.flux_liste')))

ARCHIVAGE_REFUSE_RAPPROCHE = 'rapproche'

def _archiver_flux(conn, id_transaction, id_locataire, annees_closes=(), ip_source=None):
    """Documentation retirée de la version publique."""
    conn.execute("BEGIN IMMEDIATE")
    actuel = conn.execute("SELECT archive, rapproche FROM flux_financiers WHERE id_transaction=?", (id_transaction,)).fetchone()
    if actuel is None:
        return None
    if _flux_est_annule(actuel):
        return False
    if actuel['rapproche'] == 1:
        return ARCHIVAGE_REFUSE_RAPPROCHE
    conn.execute("UPDATE flux_financiers SET archive=1 WHERE id_transaction=?", (id_transaction,))

    conn.execute(
        "UPDATE flux_financiers "
        "SET numero_quittance = 'ANN-' || numero_quittance "
        "WHERE id_transaction=? "
        "AND numero_quittance IS NOT NULL AND numero_quittance != '' "
        "AND numero_quittance NOT LIKE 'ANN-%'",
        (id_transaction,)
    )

    conn.execute(
        "UPDATE releve_bancaire SET statut='Rapproché (flux archivé)' "
        "WHERE id_transaction_matched=? AND statut LIKE 'Rapproché%'",
        (id_transaction,)
    )
    if id_locataire:
        recaler_chaine_locataire(id_locataire, conn, cause=f"archivage du flux {id_transaction}")
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, ip_source) VALUES (?, ?, ?, ?, ?)",
        ('ARCHIVER', 'flux', str(id_transaction),
         "Flux archivé. Dé-rapprochement automatique ligne bancaire liée."
         + (" " + _note_exercice_clos(annees_closes) if annees_closes else ""), ip_source))
    return True

@bp.route('/flux/<id_transaction>/supprimer', methods=['POST'])
def flux_supprimer(id_transaction):

    tx = get_transaction(id_transaction)
    if tx and tx.get('rapproche') == 1:
        flash("Impossible d'archiver un flux déjà rapproché bancairement. "
              "Annulez d'abord le rapprochement.", 'danger')
        return redirect(destination_navigation(url_for('flux.flux_liste')))

    annees_closes = []
    if tx and tx.get('id_locataire') and not _flux_est_annule(tx):
        with get_db_context() as conn_exercices:
            annees_closes, nom_societe = annees_exercices_clos_touchees(conn_exercices, id_transaction)
        if annees_closes and request.form.get('geste') != 'confirmer':
            return _page_exercice_clos(url_for('flux.flux_supprimer', id_transaction=id_transaction), 'archiver',
                                       annees_closes, nom_societe, tx.get('mois_facturation'),
                                       tx.get('identite_complete') or tx.get('id_locataire'))

    try:
        with get_db_context(commit=True) as conn_archivage:
            archive_ecrit = _archiver_flux(conn_archivage, id_transaction, (tx or {}).get('id_locataire'),
                                           annees_closes, request.remote_addr)
    except Exception:
        logging.error("Archivage du loyer %s impossible", id_transaction, exc_info=True)
        flash("Archivage impossible : rien n'a été modifié. Réessayez dans quelques secondes ; "
              "si le message revient, le loyer reste dans la liste.", 'danger')
        return redirect(destination_navigation(url_for('flux.flux_liste')))
    if archive_ecrit == ARCHIVAGE_REFUSE_RAPPROCHE:
        flash("Impossible d'archiver un flux déjà rapproché bancairement. "
              "Annulez d'abord le rapprochement.", 'danger')
        return redirect(destination_navigation(url_for('flux.flux_liste')))
    if archive_ecrit is None:
        flash("Ce loyer n'existe plus : rien n'a été modifié.", 'danger')
        return redirect(destination_navigation(url_for('flux.flux_liste')))
    if archive_ecrit is False:
        flash("Ce loyer est déjà annulé : rien n'a été modifié.", 'warning')
        return redirect(destination_navigation(url_for('flux.flux_liste')))
    flash("Flux archivé avec succès.", 'success')
    return redirect(destination_navigation(url_for('flux.flux_liste')))

PREFIXE_ANNULATION = 'ANN-'
STATUT_BANCAIRE_ARCHIVE = 'Rapproché (flux archivé)'

def _statut_bancaire_d_origine(score_confiance):
    """Documentation retirée de la version publique."""
    try:
        score = int(score_confiance)
    except (TypeError, ValueError):
        score = None
    if score == 70:
        return 'Rapproché (approx)', "d'après le score 70 de la ligne (passe « montant approché »)"
    if score in (95, 80):
        return 'Rapproché (nom)', f"d'après le score {score} de la ligne (passe par le nom du locataire)"
    if score in (100, 85):
        return 'Rapproché', f"d'après le score {score} de la ligne (passe sur le montant exact)"
    return 'Rapproché', "statut d'origine non retrouvable (aucun score exploitable) : lecture prudente"

def _page_exercice_clos(action_url, geste, annees, nom_societe, mois, nom):
    """Documentation retirée de la version publique."""
    return render_operations('flux_exercice_clos_confirmer.html', action_url=action_url, geste=geste,
                             annees=annees, nom_societe=nom_societe, mois=mois, nom=nom,
                             nav_retour=request.form.get('nav_retour', ''),
                             retour_url=destination_navigation(url_for('parametres.archives_liste')
                                                               if geste == 'restaurer' else url_for('flux.flux_liste')))

def _note_exercice_clos(annees):
    """Documentation retirée de la version publique."""
    return ("Confirmé malgré l'exercice clos de " + ", ".join(annees) + " : la déclaration déjà déposée devra être rectifiée.")

def _restaurer_flux_annule(conn, id_transaction, ip_source=None, confirme=False):
    """Documentation retirée de la version publique."""
    conn.execute("BEGIN IMMEDIATE")
    flux = conn.execute(
        "SELECT f.*, l.identite_complete AS nom_locataire, l.archive AS locataire_archive, "
        "l.statut_locataire AS statut_locataire, l.id_locataire AS locataire_connu FROM flux_financiers f "
        "LEFT JOIN locataires l ON l.id_locataire = f.id_locataire WHERE f.id_transaction = ?",
        (id_transaction,)).fetchone()
    if flux is None:
        return {'ok': False, 'refus': 'introuvable'}
    if not _flux_est_annule(flux):
        return {'ok': False, 'refus': 'pas_annule', 'mois': flux['mois_facturation']}
    nom = flux['nom_locataire'] or flux['id_locataire'] or '—'
    if flux['locataire_connu'] and int(flux['locataire_archive'] or 0) == 1:
        return {'ok': False, 'refus': 'locataire_archive', 'mois': flux['mois_facturation'], 'nom': nom}
    from db.tva_saisie import refus_restauration_par_le_rythme
    texte_rythme = refus_restauration_par_le_rythme(conn, id_transaction, flux['mois_facturation'], nom)
    if texte_rythme is not None:
        return {'ok': False, 'refus': 'rythme_change', 'mois': flux['mois_facturation'], 'nom': nom, 'texte': texte_rythme}
    annees_closes, nom_societe = annees_exercices_clos_touchees(conn, id_transaction)
    if annees_closes and not confirme:
        return {'ok': False, 'refus': 'exercice_clos', 'mois': flux['mois_facturation'], 'nom': nom,
                'annees': annees_closes, 'nom_societe': nom_societe}

    numero_avant = flux['numero_quittance']
    numero_apres = numero_avant[len(PREFIXE_ANNULATION):] if (numero_avant or '').startswith(PREFIXE_ANNULATION) \
        else numero_avant
    conn.execute("UPDATE flux_financiers SET archive = 0, numero_quittance = ? WHERE id_transaction = ?",
                 (numero_apres, id_transaction))

    lignes_bancaires = []
    for ligne in conn.execute(
            "SELECT id_ligne, score_confiance FROM releve_bancaire "
            "WHERE id_transaction_matched = ? AND statut = ?", (id_transaction, STATUT_BANCAIRE_ARCHIVE)).fetchall():
        statut, source = _statut_bancaire_d_origine(ligne['score_confiance'])
        conn.execute("UPDATE releve_bancaire SET statut = ? WHERE id_ligne = ?", (statut, ligne['id_ligne']))
        lignes_bancaires.append((ligne['id_ligne'], statut, source))

    nb_recales = 0
    if flux['id_locataire']:
        nb_recales = recaler_chaine_locataire(flux['id_locataire'], conn,
                                              cause=f"restauration du flux {id_transaction}")
    banque_avant = "".join(f", ligne bancaire {i}: {STATUT_BANCAIRE_ARCHIVE}" for i, _s, _o in lignes_bancaires)
    banque_apres = "".join(f", ligne bancaire {i}: {s} ({o})" for i, s, o in lignes_bancaires)
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
        "ip_source) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ('RESTAURER', 'flux', str(id_transaction),
         f"Loyer annulé restauré depuis Archives ({flux['mois_facturation']}, {nom}) ; chaîne du locataire "
         f"recalée : {nb_recales} mois réécrit(s)."
         + (" " + _note_exercice_clos(annees_closes) if annees_closes else ""),
         f"archive=1, numero_quittance={numero_avant or ''}{banque_avant}",
         f"archive=0, numero_quittance={numero_apres or ''}{banque_apres}", ip_source))
    return {'ok': True, 'mois': flux['mois_facturation'], 'nom': nom, 'nb_recales': nb_recales,
            'lignes_bancaires': lignes_bancaires, 'statut_locataire': flux['statut_locataire'],
            'annees_confirmees': annees_closes}

@bp.route('/flux/<id_transaction>/restaurer', methods=['POST'])
def flux_restaurer(id_transaction):
    """Documentation retirée de la version publique."""
    url_archives = url_for('parametres.archives_liste')
    confirme = request.form.get('geste') == 'confirmer'
    try:
        with get_db_context(commit=True) as conn_restauration:
            resultat = _restaurer_flux_annule(conn_restauration, id_transaction, request.remote_addr, confirme=confirme)
            plancher = mois_plancher(conn_restauration)
    except Exception:
        logging.error("Restauration du loyer %s impossible", id_transaction, exc_info=True)
        flash("Restauration impossible : rien n'a été modifié. Réessayez dans quelques secondes ; "
              "si le message revient, le loyer reste dans Archives.", 'danger')
        return redirect(url_archives)
    if not resultat['ok']:
        refus = resultat['refus']
        if refus == 'introuvable':
            flash("Ce loyer n'existe plus : rien n'a été modifié.", 'danger')
        elif refus == 'pas_annule':
            flash("Ce loyer n'est plus annulé (il a peut-être déjà été restauré) : rien n'a été modifié.", 'warning')
        elif refus == 'exercice_clos':

            return _page_exercice_clos(url_for('flux.flux_restaurer', id_transaction=id_transaction), 'restaurer',
                                       resultat['annees'], resultat['nom_societe'], resultat['mois'], resultat['nom'])
        elif refus == 'rythme_change':
            flash(resultat['texte'], 'danger')
        else:
            lien = Markup('<a href="{url}" class="alert-link">Archives › Locataires</a>').format(
                url=url_archives + '#tab-locataires')
            flash(Markup("Le locataire {nom} est archivé : restaurez-le d'abord ({lien}), puis restaurez le loyer "
                         "de {mois}. Rien n'a été modifié.").format(
                nom=resultat['nom'], lien=lien, mois=resultat['mois']), 'danger')
        return redirect(url_archives)
    lien_liste = Markup('<a href="{url}" class="alert-link">Voir dans la liste des flux</a>').format(
        url=url_for('flux.flux_liste', mois_debut=resultat['mois'], mois_fin=resultat['mois']))
    flash(Markup("Loyer de {mois} de {nom} restauré : il compte de nouveau dans la chaîne du locataire "
                 "({n} mois recalculé(s)). {lien}.").format(
        mois=resultat['mois'], nom=resultat['nom'], n=resultat['nb_recales'], lien=lien_liste), 'success')

    if (resultat['statut_locataire'] or '') == 'Sorti':
        flash(f"Attention : {resultat['nom']} est sorti(e). Si un solde de tout compte a déjà été remis, ce loyer restauré "
              f"change son solde : vérifiez-le avant tout nouvel envoi.", 'warning')
    if resultat['mois'] and resultat['mois'] < plancher:
        flash(f"Attention : {resultat['mois']} est antérieur à {plancher} (début du suivi dans le logiciel). Le solde "
              f"d'ouverture résume déjà ce passé : vérifiez que ce loyer n'est pas compté deux fois.", 'warning')
    return redirect(url_archives)

MESSAGE_ANNULATION_ECHEC_CERTAIN = ("Le rapprochement n'a pas été annulé : l'enregistrement a échoué et rien n'a été modifié. "
                                    "Vous pouvez réessayer.")

class _RetraitRefuse(Exception):
    """Documentation retirée de la version publique."""

@bp.route('/flux/<id_transaction>/derapprocher', methods=['POST'])
def flux_derapprocher(id_transaction):
    """Documentation retirée de la version publique."""
    from services.retour_carte import preparer_retour_carte
    carte = preparer_retour_carte()
    retour = (url_for('flux.flux_modifier', id_transaction=id_transaction, **carte['params'])
              if carte else url_for('flux.flux_liste'))
    tx = get_transaction(id_transaction)
    if not tx:
        abort(404)
    if tx.get('rapproche') != 1:
        flash("Ce flux n'est pas rapproché bancairement.", 'warning')
        return redirect(destination_navigation(retour))

    try:

        from db.rapprochement_loyers import liberer_les_lignes, lignes_a_liberer
        from db.garde_gestes import QuestionExerciceDeclare, garde_du_loyer
        from services.question_exercice_declare import rendre_question_exercice_declare, textes_apres_geste
        annule = False
        try:
            with get_db_context(commit=True) as conn_derapprochement:
                try:
                    conn_derapprochement.execute('BEGIN IMMEDIATE')

                    lignes = lignes_a_liberer(conn_derapprochement, id_transaction)
                    paiements_a_retirer = [ligne['a_retirer'] for ligne in lignes if ligne['a_retirer']]
                    paiements_gardes = [ligne['garde'] for ligne in lignes if ligne['garde']]

                    if paiements_a_retirer:
                        refus_reprise = refus_paiement_flux(id_transaction, conn_derapprochement)
                        if refus_reprise:
                            raise _RetraitRefuse(RefusGestePaiement(refus_reprise))
                    with garde_du_loyer(conn_derapprochement, id_transaction, request.form) as garde:
                        conn_derapprochement.execute(
                            "UPDATE flux_financiers SET rapproche=0 WHERE id_transaction=?", (id_transaction,))
                        regul_retirees = liberer_les_lignes(conn_derapprochement, lignes, request.remote_addr or '')
                        recaler_chaine_locataire(tx.get('id_locataire'), conn_derapprochement,
                                                 cause=f"rapprochement annulé sur le flux {id_transaction}")
                        for paiement in paiements_a_retirer:
                            try:
                                supprimer_paiement_detail(id_transaction, paiement['id'], _connexion=conn_derapprochement)
                            except Exception as refus:
                                raise _RetraitRefuse(refus) from refus

                        nouveau_statut = statut_du_flux(id_transaction, conn=conn_derapprochement)
                        conn_derapprochement.execute(
                            "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, "
                            "detail_apres, ip_source, est_automatique, id_societe) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
                            ('derapprochement', 'flux', str(id_transaction),
                             f"Rapprochement annulé — statut recalculé : {nouveau_statut}"
                             + (" ; paiement du rapprochement retiré" if paiements_a_retirer else ""),
                             f"rapproche=1, ligne_bancaire={', '.join(str(x['id_ligne']) for x in lignes) or 'aucune'}",
                             f"rapproche=0, statut={nouveau_statut}", '', None))
                except Exception:

                    conn_derapprochement.rollback()
                    annule = True
                    raise
        except _RetraitRefuse as retrait:
            refus = retrait.args[0]
            if not isinstance(refus, RefusGestePaiement):
                logging.error(f"Retrait du paiement du rapprochement du flux {id_transaction} : {refus}", exc_info=refus)
            raison = (str(refus) if isinstance(refus, RefusGestePaiement)
                      else "Le paiement n'a pas pu être retiré (erreur technique).")
            lien = Markup('<a href="{url}" class="alert-link">Voir les paiements de ce loyer</a>').format(
                url=url_for('flux.flux_enregistrer_paiement', id_transaction=id_transaction))
            flash(Markup("Le rapprochement n'est pas annulé : le paiement enregistré par ce rapprochement ne peut pas "
                         "être retiré. {raison} Rien n'a été modifié. {lien}.").format(
                raison=raison, lien=lien), 'danger')
            return redirect(destination_navigation(retour))
        gardee = (int(paiements_gardes[0]['montant_paye']) if paiements_gardes else 0)
        flash("Rapprochement annulé. Le flux est à nouveau modifiable."
              + (" Le paiement enregistré par ce rapprochement a été retiré." if paiements_a_retirer else "")
              + (" La régularisation notée par ce virement est retirée aussi." if regul_retirees else "")
              + (f" Le paiement de {gardee // 100},{gardee % 100:02d} € a été gardé (il remplace votre « Marquer payé »)."
                 if paiements_gardes else "")
              + (f" Les {len(lignes)} lignes de banque de ce loyer sont de nouveau à rapprocher." if len(lignes) > 1 else ""),
              'success')
        textes_apres_geste(garde.textes)

    except QuestionExerciceDeclare as question:
        with get_db_context() as conn:
            return rendre_question_exercice_declare(conn, question.decision, retour, 'annuler ce rapprochement')
    except sqlite3.OperationalError as e:
        logging.error(f"Erreur BD dé-rapprochement flux {id_transaction}: {e}")

        flash(MESSAGE_ANNULATION_ECHEC_CERTAIN if annule else "Erreur base de données lors de l'annulation du rapprochement.",
              'danger')
    except Exception as e:
        logging.critical(f"Erreur inattendue dé-rapprochement flux {id_transaction}: {e}", exc_info=True)
        flash(MESSAGE_ANNULATION_ECHEC_CERTAIN if annule else "Erreur inattendue. Veuillez réessayer.", 'danger')

    return redirect(destination_navigation(retour))

MESSAGE_DATE_MARQUER_PAYE = "Indiquez la date à laquelle le loyer a été payé."
MESSAGE_DATE_FUTURE_MARQUER_PAYE = "La date du paiement ne peut pas être dans le futur."
MESSAGE_DATE_ANCIENNE_MARQUER_PAYE = "La date du paiement ne peut pas remonter à plus de 10 ans."
_ANCIENNETE_MAX_DATE_PAIEMENT = timedelta(days=3653)

def _controle_date_paiement_postee(brut):
    """Documentation retirée de la version publique."""
    date_iso = date_iso_canonique(brut)
    if date_iso is None:
        return None, MESSAGE_DATE_MARQUER_PAYE
    aujourdhui = date.today()
    jour = date.fromisoformat(date_iso)
    if jour > aujourdhui:
        return None, MESSAGE_DATE_FUTURE_MARQUER_PAYE
    if jour < aujourdhui - _ANCIENNETE_MAX_DATE_PAIEMENT:
        return None, MESSAGE_DATE_ANCIENNE_MARQUER_PAYE
    return date_iso, None

def _date_paiement_postee(brut):
    """Documentation retirée de la version publique."""
    return _controle_date_paiement_postee(brut)[0]

_MOTIF_TRACE_MARQUAGE = re.compile(r"\[marquer_paye_auto\] montant=(\d+)\b")

def _traces_marquage_du_jour(id_transaction=None):
    """Documentation retirée de la version publique."""
    filtre, params = ("AND j.entite_id = ? ", (id_transaction,)) if id_transaction else ("", ())
    lignes = fetchall(
        "SELECT j.entite_id, j.description FROM journal_audit j WHERE j.entite_type='flux' " + filtre +
        "AND j.date_action >= date('now', 'localtime') AND j.description LIKE '%[marquer_paye_auto] montant=%' "
        "AND j.id_action = (SELECT MAX(k.id_action) FROM journal_audit k WHERE k.entite_id = j.entite_id)", params)
    traces = {}
    for ligne in lignes:
        trouve = _MOTIF_TRACE_MARQUAGE.search(ligne['description'] or '')
        if trouve:
            traces[ligne['entite_id']] = int(trouve.group(1))
    return traces

def marquage_du_jour(flux, *, traces=None):
    """Documentation retirée de la version publique."""
    if int(flux.get('archive') or 0) or int(flux.get('rapproche') or 0):
        return None
    encaisse = int(flux.get('total_encaisse_reel') or 0)
    if encaisse <= 0:
        return None
    if traces is None:
        traces = _traces_marquage_du_jour(flux.get('id_transaction'))
    montant = traces.get(flux.get('id_transaction'))
    if montant is None or montant != encaisse:
        return None
    with get_db_context() as conn:
        details, detail = _detail_marquer_paye_seul(conn, flux['id_transaction'], flux)
    if details:

        return {'detail': detail, 'montant': montant} if detail is not None else None
    if flux.get('date_encaissement') == date.today().isoformat():
        return {'detail': None, 'montant': montant}
    return None

def _annuler_marquage_du_jour(tx, marquage, reponses=None):
    """Documentation retirée de la version publique."""
    from db.garde_gestes import CleDeReponseEnDouble, QuestionExerciceDeclare, garde_du_loyer
    id_transaction, montant = tx['id_transaction'], marquage['montant']
    detail = marquage['detail']
    textes = []
    try:
        if detail is not None:

            resultat = supprimer_paiement_detail(id_transaction, detail['id'], reponses=reponses)
            textes = resultat.textes_declarations
            statut = statut_du_flux(id_transaction)
            log_action('MODIFIER', 'flux', id_transaction,
                       f"Marquage payé ANNULÉ via action rapide : paiement « Marquer payé » de "
                       f"{montant/100:.2f} € du {detail.get('date_paiement')} supprimé, encaissé réel remis à 0,00 €, "
                       f"statut : {statut}")
            flash("Marquage payé annulé : le paiement enregistré par « Marquer payé » est supprimé, "
                  f"encaissé réel remis à 0,00 € (statut : {statut}).", 'success')
        else:

            with get_db_context(commit=True) as conn_annulation:
                conn_annulation.execute('BEGIN IMMEDIATE')
                with garde_du_loyer(conn_annulation, id_transaction, reponses) as garde:
                    conn_annulation.execute(
                        "UPDATE flux_financiers SET total_encaisse_reel=0, date_encaissement=NULL "
                        "WHERE id_transaction=?", (id_transaction,))
                    recaler_chaine_locataire(tx.get('id_locataire'), conn_annulation,
                                             cause=f"annulation de « Marquer payé » du flux {id_transaction}")
            textes = garde.textes
            statut = statut_du_flux(id_transaction)
            log_action('MODIFIER', 'flux', id_transaction,
                       f"Marquage payé ANNULÉ via action rapide : encaissé réel remis à 0,00 € (était "
                       f"{montant/100:.2f} €, rempli automatiquement le jour même), statut : {statut}")
            flash(f"Marquage payé annulé : encaissé réel remis à 0,00 € (statut : {statut}).", 'success')
    except (QuestionExerciceDeclare, CleDeReponseEnDouble):
        raise
    except RefusGestePaiement as refus:
        flash(str(refus), 'danger')
    except Exception as e:
        logging.error(f"Erreur annulation marquage flux {id_transaction}: {e}", exc_info=True)
        flash("Erreur lors de l'annulation du marquage.", 'danger')
    return textes

@bp.route('/flux/<id_transaction>/marquer_paye', methods=['POST'])
def flux_marquer_paye(id_transaction):
    """Documentation retirée de la version publique."""
    tx = get_transaction(id_transaction)
    if not tx:
        abort(404)
    retour = lambda: redirect(destination_navigation(url_for('flux.flux_liste')))

    refus_reprise = refus_paiement_flux(id_transaction)
    if refus_reprise:
        flash(refus_reprise, 'danger')
        return retour()
    if tx.get('rapproche') == 1:
        flash("Impossible de modifier un flux déjà rapproché bancairement.", 'danger')
        return retour()
    if tx.get('archive'):

        flash("Ce loyer est archivé : aucun paiement ne peut y être marqué.", 'danger')
        return retour()
    marquage = marquage_du_jour(tx)
    if request.form.get('geste') == 'annuler':

        if marquage is None:
            flash("Ce loyer n'a pas de marquage « payé » du jour : rien à annuler. Pour retirer un paiement, ouvrez "
                  "« Détail paiements » du loyer et corrigez ou supprimez la ligne du paiement.", 'warning')
            return retour()
        from db.garde_gestes import QuestionExerciceDeclare
        from services.question_exercice_declare import rendre_question_exercice_declare, textes_apres_geste
        try:
            textes = _annuler_marquage_du_jour(tx, marquage, request.form)
        except QuestionExerciceDeclare as question:
            with get_db_context() as conn:
                return rendre_question_exercice_declare(
                    conn, question.decision, url_for('flux.flux_liste'), 'annuler le marquage du jour')
        textes_apres_geste(textes)
        return retour()
    if 'date_encaissement' in request.form and marquage is not None:
        flash("Ce loyer est déjà soldé. Il vient d'être marqué payé : pour défaire ce marquage, utilisez « Annuler le "
              "marquage du jour » ; pour un autre paiement, « Détail paiements ».", 'warning')
        return retour()

    ventilation = ventiler_chaine_locataire(tx.get('id_locataire'))
    if ventilation is None:

        flash(MSG_RATTACHER_LOCATAIRE, 'danger')
        return retour()
    reste = reste_du_a_ce_jour(ventilation, id_transaction)
    if not reste or reste <= 0:
        flash("Ce loyer est déjà couvert par les paiements imputés : voir le détail des paiements (bouton « Détail "
              "paiements » de la ligne).", 'warning')
        return retour()
    attendu = (request.form.get('montant_attendu') or '').strip()
    if attendu:
        try:
            montant_page = int(attendu)
        except ValueError:
            montant_page = None
        if montant_page != reste:
            flash(f"Le reste dû a changé depuis l'affichage de la page (maintenant {reste/100:.2f} €) : rien n'a été "
                  "enregistré. Vérifiez la ligne, puis recommencez.", 'warning')
            return retour()

    date_postee = None
    if 'date_encaissement' in request.form:
        date_postee, message_date = _controle_date_paiement_postee(request.form.get('date_encaissement'))
        if date_postee is None:
            flash(message_date, 'danger')
            return retour()
    from db.garde_gestes import CleDeReponseEnDouble, QuestionExerciceDeclare, garde_du_loyer
    from services.question_exercice_declare import rendre_question_exercice_declare, textes_apres_geste
    try:
        if date_postee is not None:

            from database import ajouter_paiement_detail
            resultat = ajouter_paiement_detail(
                id_transaction, date_postee, reste, mode='',
                reference=LIBELLE_MARQUER_PAYE, notes='', reponses=request.form)
            _textes_declarations(resultat)
            statut = statut_du_flux(id_transaction)
            log_action('MODIFIER', 'flux', id_transaction,
                       f"[marquer_paye_auto] montant={reste} Marqué payé via action rapide ; paiement de {reste/100:.2f} € (reste dû "
                       f"à ce jour) daté du {date_postee} par le bailleur (détail « Marquer payé »), statut : {statut}")
            flash(f"Flux marqué comme soldé. Paiement de {reste/100:.2f} € enregistré au {_date_fr(date_postee)} "
                  f"(statut : {statut}). Un nouveau clic sur « Annuler le marquage du jour » défait ce marquage le "
                  "jour même.", 'success')
            lointaine = _avertissement_date_loin_du_loyer(date_postee, tx.get('mois_facturation'))
            if lointaine:
                flash(lointaine, 'warning')
        elif int(tx.get('total_encaisse_reel') or 0) != 0 or get_paiements_detail_flux(id_transaction):

            flash(f"Ce loyer a déjà un encaissement enregistré ({int(tx.get('total_encaisse_reel') or 0)/100:.2f} €) : "
                  f"indiquez la date à laquelle le reste dû à ce jour ({reste/100:.2f} €) a été payé "
                  "(champ date de la ligne, ou « Détail paiements »).", 'warning')
        else:

            date_enc = date.today().isoformat()
            with get_db_context(commit=True) as conn_sans_date:
                conn_sans_date.execute('BEGIN IMMEDIATE')
                with garde_du_loyer(conn_sans_date, id_transaction, request.form) as garde:
                    conn_sans_date.execute(
                        "UPDATE flux_financiers SET date_encaissement=?, total_encaisse_reel=? "
                        "WHERE id_transaction=?", (date_enc, reste, id_transaction))
                    recaler_chaine_locataire(tx.get('id_locataire'), conn_sans_date,
                                             cause=f"« Marquer payé » sans date du flux {id_transaction}")
            textes_apres_geste(garde.textes)
            statut = statut_du_flux(id_transaction)

            log_action('MODIFIER', 'flux', id_transaction,
                       f"[marquer_paye_auto] montant={reste} Marqué payé via action rapide ; encaissé réel porté à {reste/100:.2f} € "
                       f"(reste dû à ce jour, aucun encaissement n'était enregistré auparavant) ; date non confirmée : "
                       f"date du jour, non donnée par le bailleur ; statut : {statut}")
            flash(f"Flux marqué comme soldé. Encaissé réel porté à {reste/100:.2f} € (reste dû à ce jour — aucun "
                  f"encaissement n'était enregistré ; statut : {statut}). Un nouveau clic sur « Annuler le marquage du "
                  "jour » défait ce marquage le jour même.", 'success')
    except QuestionExerciceDeclare as question:
        with get_db_context() as conn:
            return rendre_question_exercice_declare(
                conn, question.decision, url_for('flux.flux_liste'), 'payer le reste dû à ce jour, mois antérieurs compris')
    except sqlite3.OperationalError as e:
        logging.error(f"Erreur BD marquer_paye flux {id_transaction}: {e}")
        flash("Erreur base de données. Veuillez réessayer.", 'danger')
    except ValueError as refus:

        flash(message_pour_utilisateur(refus), 'danger')
    except CleDeReponseEnDouble:
        raise
    except Exception as e:
        logging.critical(f"Erreur inattendue marquer_paye flux {id_transaction}: {e}", exc_info=True)
        flash("Erreur technique — vos données n'ont pas été modifiées. Réessayez, ou consultez le "
              "journal (Paramètres > Traçabilité) pour plus de détail.", 'danger')
    return retour()

@bp.route('/flux/<id_transaction>/abandonner_reste', methods=['POST'])
def flux_abandonner_reste(id_transaction):
    """Documentation retirée de la version publique."""
    if not get_transaction(id_transaction):
        abort(404)
    try:
        resultat = abandonner_reste_flux(id_transaction)
    except RefusAbandonCreance as refus:
        flash(str(refus), 'danger')
    except sqlite3.OperationalError as e:
        logging.error(f"Erreur BD remise flux {id_transaction}: {e}")
        flash("Erreur base de données : aucune remise enregistrée. Réessayez.", 'danger')
    else:
        compte = (f"compte {resultat.compte}" if resultat.compte
                  else "sans compte : pas de comptabilité en partie double")
        message = (f"Reste de {resultat.montant / 100:.2f} € soldé par une remise accordée le "
                   f"{_date_fr(resultat.date_remise)} ({compte}) : le loyer appelé est inchangé, "
                   "aucun encaissement enregistré.")
        if resultat.mois_modifies:
            message += (" Le report des mois suivants a été corrigé en même temps : "
                        + ", ".join(resultat.mois_modifies) + ".")
        if resultat.reste_apres > 0:

            if resultat.origine_reste:
                message += (f" Il reste {resultat.reste_apres / 100:.2f} € reporté d'un mois "
                            f"antérieur : accordez la remise sur le mois d'origine "
                            f"({resultat.origine_reste}).")
            else:
                message += (f" Il reste {resultat.reste_apres / 100:.2f} € reporté d'un mois "
                            "antérieur : si ce report est périmé, utilisez « Recaler la chaîne » "
                            "sur cette ligne.")
        flash(message, 'success')
    return redirect(destination_navigation(url_for('flux.flux_liste')))

@bp.route('/flux/<id_transaction>/annuler_remise', methods=['POST'])
def flux_annuler_remise(id_transaction):
    """Documentation retirée de la version publique."""
    if not get_transaction(id_transaction):
        abort(404)
    try:
        montant = annuler_remise_flux(id_transaction, safe_int(request.form.get('montant_attendu'), 0),
                                      (request.form.get('date_attendue') or '').strip())
    except RefusAbandonCreance as refus:
        flash(str(refus), 'danger')
    except sqlite3.OperationalError as e:
        logging.error(f"Erreur BD annulation de remise flux {id_transaction}: {e}")
        flash("Erreur base de données : aucune annulation enregistrée. Réessayez.", 'danger')
    else:
        flash(f"Remise de {montant / 100:.2f} € annulée : le reste est de nouveau dû, aucun encaissement "
              "enregistré, opération journalisée.", 'success')
    return redirect(destination_navigation(url_for('flux.flux_liste')))

@bp.route('/flux/<id_transaction>/recaler_report', methods=['POST'])
def flux_recaler_report(id_transaction):
    """Documentation retirée de la version publique."""
    if not get_transaction(id_transaction):
        abort(404)
    try:
        resultat = recaler_report_flux(id_transaction)
    except ChaineDejaAJour as info:
        flash(str(info), 'info')
    except RefusRecalageReport as refus:
        flash(str(refus), 'danger')
    except sqlite3.OperationalError as e:
        logging.error(f"Erreur BD recalage chaîne flux {id_transaction}: {e}")
        flash("Erreur base de données : aucun recalage enregistré. Réessayez.", 'danger')
    else:
        message = (f"Chaîne recalée : {len(resultat.mois_modifies)} mois corrigé(s) "
                   f"({', '.join(resultat.mois_modifies)}). Aucun loyer réduit, aucun paiement modifié, "
                   "aucune créance abandonnée, opération journalisée.")
        flash(message, 'success')
    return redirect(destination_navigation(url_for('flux.flux_liste')))

MSG_PAIEMENT_RAPPROCHE = ("Ce loyer est rapproché d'une ligne bancaire. Pour enregistrer un autre paiement, annulez "
                          "d'abord le rapprochement.")
MSG_PAIEMENT_ANNULE = "Ce loyer est annulé : aucun paiement ne peut y être enregistré."
MSG_RATTACHER_LOCATAIRE = "Rattachez d'abord ce loyer à un locataire (Modifier)."
MSG_RIEN_DU_A_CE_JOUR = "Rien n'est dû à ce jour : ce versement sera imputé sur les mois suivants."

def refus_ecran_paiement(flux, statut):
    """Documentation retirée de la version publique."""
    if statut == STATUT_ANNULE:
        return {'cas': 'annule', 'message': MSG_PAIEMENT_ANNULE}
    if statut == STATUT_A_RATTACHER:
        return {'cas': 'sans_locataire', 'message': MSG_RATTACHER_LOCATAIRE}
    if statut == STATUT_AVANT_REPRISE:
        message = refus_paiement_flux(flux.get('id_transaction'))
        return {'cas': 'avant_reprise',
                'message': message or message_paiement(reprise_du_locataire(flux.get('id_locataire')))}
    if int(flux.get('rapproche') or 0) == 1:
        return {'cas': 'rapproche', 'message': MSG_PAIEMENT_RAPPROCHE}
    return None

def _phrase_compte_crediteur(id_transaction):
    """Documentation retirée de la version publique."""
    flux = fetchone("SELECT id_locataire, mois_facturation FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))
    ventilation = ventiler_chaine_locataire(flux['id_locataire']) if flux and flux['id_locataire'] else None
    credit = ventilation.credit if ventilation is not None else 0
    if credit <= 0:
        return None
    suivant_existe = fetchone(
        "SELECT 1 FROM flux_financiers WHERE id_locataire = ? AND archive = 0 AND mois_facturation > ? LIMIT 1",
        (flux['id_locataire'], flux['mois_facturation'] or ''))
    suite = "imputé sur les mois suivants" if suivant_existe else "imputé sur le prochain mois généré"
    return f"Le compte est créditeur de {credit / 100:.2f} € ({suite})"

@bp.route('/flux/<id_transaction>/paiement', methods=['GET', 'POST'])
def flux_enregistrer_paiement(id_transaction):
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    carte = preparer_retour_carte()
    from database import (
        ajouter_paiement_detail,
        calculer_total_encaisse_effectif_flux,
        get_paiements_detail,
    )
    from db.garde_gestes import CleDeReponseEnDouble, QuestionExerciceDeclare
    from services.question_exercice_declare import rendre_question_exercice_declare
    flux_row = fetchone("SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))
    if not flux_row:
        flash("Flux introuvable.", 'danger')
        return rediriger_localement(url_retour_carte() or url_for('flux.flux_liste'), url_for('flux.flux_liste'))
    def _rendu_paiement(etat='propre'):
        locataire_paiement = get_locataire(flux_row.get('id_locataire')) if flux_row.get('id_locataire') else None
        dossier_paiement_disponible = bool(locataire_paiement and not locataire_paiement.get('archive') and fetchone(
            """SELECT 1 FROM biens b JOIN societes s ON s.id_societe=b.id_societe
               WHERE b.id_bien=? AND COALESCE(b.archive,0)=0 AND COALESCE(s.archive,0)=0""",
            (locataire_paiement.get('id_bien_affecte'),)))
        paiements     = get_paiements_detail(id_transaction)
        total_details = sum(p['montant_paye'] for p in paiements)

        ligne         = enrichir_lignes_flux([dict(flux_row)])[0]
        total_paye    = ligne['encaisse_rattache']
        ecart         = total_paye - total_details
        gestes        = (int(flux_row.get('rapproche') or 0) != 1
                         and int(flux_row.get('archive') or 0) != 1)
        refus_ecran   = refus_ecran_paiement(flux_row, ligne['statut_affiche'])
        reste_ce_jour = ligne['reste_a_ce_jour']

        preremplir    = reste_ce_jour if (reste_ce_jour and reste_ce_jour > 0 and ecart >= 0) else None

        recalage_offert = gestes and refus_recalage_encaisse(total_paye, total_details) is None

        return render_operations('flux_paiement.html', carte_etat_saisie=etat,
                               carte_verification_url=url_for('flux.flux_enregistrer_paiement',
                                   id_transaction=id_transaction, _anchor='historique-paiements'),
                               flux=flux_row, paiements=paiements,
                               locataire_paiement=locataire_paiement, dossier_paiement_disponible=dossier_paiement_disponible,
                               ligne=ligne, total_paye=total_paye, refus_ecran=refus_ecran, reste_ce_jour=reste_ce_jour,
                               preremplir=preremplir, recalage_offert=recalage_offert, msg_rien_du=MSG_RIEN_DU_A_CE_JOUR,
                               total_details=total_details, ecart=ecart, gestes=gestes,
                               ids_banque=ids_details_de_banque(id_transaction),
                               soumission_paiement=request.form.get('soumission_paiement') or uuid.uuid4().hex)

    def _refus_paiement(message, categorie='warning'):
        if est_carte_interne():
            return refus_carte_interne('flux_paiement-' + url_for(
                'flux.flux_enregistrer_paiement', id_transaction=id_transaction),
                url_for('flux.flux_enregistrer_paiement', id_transaction=id_transaction), message)
        flash(message, categorie)
        return _rendu_paiement('refus')

    if request.method == 'POST':

        refus_ecran = refus_ecran_paiement(flux_row, statut_du_flux(flux_row))
        if refus_ecran:
            return _refus_paiement(refus_ecran['message'], 'danger')

    if request.method == 'POST':
        effet_possible = False
        try:
            montant = euros_to_cents(request.form.get('montant'))
            date_p  = request.form.get('date_paiement', '').strip()
            mode    = request.form.get('mode_paiement', '')
            ref     = request.form.get('reference_paiement', '')
            notes_p = request.form.get('notes', '')
            soumission = request.form.get('soumission_paiement', '')

            if not re.fullmatch(r'[0-9a-f]{32}', soumission):
                return _refus_paiement("Le formulaire de paiement a expiré. Rechargez-le avant de confirmer le paiement.")
            if montant <= 0:
                return _refus_paiement("Le montant doit être positif.")
            elif not date_p:
                return _refus_paiement("La date de paiement est obligatoire.")
            else:
                if (refus := refus_des_frais(flux_row, montant, mode, notes_p, soumission)): return _refus_paiement(refus)

                effet_possible = True
                resultat = ajouter_paiement_detail(
                    id_transaction, date_p, montant, mode, ref, notes_p,
                    autoriser_trop_percu=True, autoriser_date_future=True,
                    soumission=soumission, reponses=request.form)

                statut = statut_du_flux(id_transaction)
                log_action('MODIFIER', 'flux', id_transaction,
                           f"Paiement détaillé {montant/100:.2f} € — statut : {statut}")

                _loc_paiement = (get_locataire(flux_row['id_locataire'])
                                 if flux_row.get('id_locataire') else None)
                for _avert_saisie in _avertissements_saisie_encaissement(date_p, _loc_paiement, flux_row.get('mois_facturation')):
                    flash(_avert_saisie, 'warning')

                if resultat.ecart_repris:
                    _m_repris, _d_repris = resultat.ecart_repris
                    flash(f"Un paiement de {_m_repris/100:.2f} € déjà enregistré sur ce loyer a été "
                          f"repris à sa date ({_date_fr(_d_repris)}) ; le nouveau paiement garde la sienne "
                          f"({_date_fr(date_p)}).", 'info')
                if resultat.doublon_possible:
                    flash(f"Attention : un paiement de {montant/100:.2f} € daté du {_date_fr(date_p)} "
                          f"existe déjà sur ce loyer (même montant et même date). Vérifiez qu'il ne "
                          f"s'agit pas d'un doublon.", 'warning')

                _remise_du_mois = remise_flux(flux_row)
                if _remise_du_mois > 0:
                    flash(f"Attention : une remise de {f'{_remise_du_mois / 100:.2f}'.replace('.', ',')} € a été accordée sur ce mois : si le "
                          "locataire a payé le reste, annulez la remise (« Annuler la remise » dans le menu de la ligne).",
                          'warning')

                phrase_credit = _phrase_compte_crediteur(id_transaction)
                if phrase_credit:
                    flash(f"Paiement de {montant/100:.2f} € enregistré. {phrase_credit} — statut : {statut}.", 'warning')
                else:
                    flash(f"Paiement de {montant/100:.2f} € enregistré. Statut : {statut}.", 'success')
                _textes_declarations(resultat)
                annoncer_la_depense(flux_row, montant, mode, notes_p, date_p)
                return _retour_navigation(url_retour_carte() or url_for('flux.flux_enregistrer_paiement',
                                                            id_transaction=id_transaction))
        except QuestionExerciceDeclare as question:
            with get_db_context() as conn:
                return rendre_question_exercice_declare(
                    conn, question.decision, _page_detail_paiements(id_transaction), 'enregistrer ce paiement')
        except RefusSoumissionPaiement as e:
            return _refus_paiement(message_pour_utilisateur(e), 'danger')
        except CleDeReponseEnDouble:
            raise
        except Exception as e:
            logging.error("Erreur paiement %s : %s", id_transaction, e, exc_info=True)
            if not effet_possible:
                return _refus_paiement("Le paiement n'a pas été enregistré. Vérifiez le montant et la date.")
            if est_carte_interne():
                action_url = url_for('flux.flux_enregistrer_paiement', id_transaction=id_transaction)
                return verification_carte_interne('flux_paiement-' + action_url,
                    action_url, MESSAGE_RESULTAT_A_VERIFIER, action_url + '#historique-paiements')
            flash_resultat_a_verifier()

            flux_row = fetchone("SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))
            return _rendu_paiement('a_verifier')

    return _rendu_paiement()

def _page_detail_paiements(id_transaction):
    return url_for('flux.flux_enregistrer_paiement', id_transaction=id_transaction,
                   _anchor='historique-paiements')

def _lancer_geste_paiement(id_transaction, geste, titre_geste):
    """Documentation retirée de la version publique."""
    from db.garde_gestes import QuestionExerciceDeclare
    from services.question_exercice_declare import rendre_question_exercice_declare
    if not get_transaction(id_transaction):
        abort(404)
    try:
        return geste(request.form), None
    except RefusGestePaiement as refus:
        flash(str(refus), 'danger')
    except QuestionExerciceDeclare as question:
        with get_db_context() as conn:
            return None, rendre_question_exercice_declare(
                conn, question.decision, _page_detail_paiements(id_transaction), titre_geste)
    except sqlite3.OperationalError as e:
        logging.error("Erreur BD geste paiement flux %s : %s", id_transaction, e)
        flash("Erreur base de données : aucun changement enregistré. Réessayez.", 'danger')
    return None, None

def _textes_declarations(resultat):
    """Documentation retirée de la version publique."""
    from services.question_exercice_declare import textes_apres_geste
    textes_apres_geste(resultat.textes_declarations)

def _reponse_geste_paiement(id_transaction, resultat):
    page = _page_detail_paiements(id_transaction)
    if resultat is None:
        return redirect(destination_navigation(page))
    return _retour_navigation(page)

def _avertir_credit_du_compte(id_transaction):
    """Documentation retirée de la version publique."""
    phrase = _phrase_compte_crediteur(id_transaction)
    if phrase:
        flash(f"{phrase}.", 'warning')

@bp.route('/flux/<id_transaction>/paiement/<int:id_detail>/corriger', methods=['POST'])
def flux_paiement_corriger(id_transaction, id_detail):
    """Documentation retirée de la version publique."""
    date_p = request.form.get('date_paiement', '').strip()
    resultat, question = _lancer_geste_paiement(id_transaction, lambda reponses: corriger_paiement(
        id_transaction, id_detail, euros_to_cents(request.form.get('montant')), date_p, reponses=reponses),
        'corriger ce paiement')
    if question is not None:
        return question
    if resultat is not None:
        montant = euros_to_cents(request.form.get('montant'))
        flash(f"Paiement corrigé : {montant / 100:.2f} € au {_date_fr(date_p)}. Encaissé du loyer : "
              f"{resultat.encaisse_apres / 100:.2f} € — statut : {statut_du_flux(id_transaction)}.", 'success')
        for avert in _avertissements_saisie_encaissement(date_p, None, get_transaction(id_transaction).get('mois_facturation')):
            flash(avert, 'warning')
        _avertir_credit_du_compte(id_transaction)
        _textes_declarations(resultat)
    return _reponse_geste_paiement(id_transaction, resultat)

@bp.route('/flux/<id_transaction>/paiement/<int:id_detail>/supprimer', methods=['POST'])
def flux_paiement_supprimer(id_transaction, id_detail):
    """Documentation retirée de la version publique."""
    resultat, question = _lancer_geste_paiement(
        id_transaction, lambda reponses: supprimer_paiement_detail(id_transaction, id_detail, reponses=reponses),
        'supprimer ce paiement')
    if question is not None:
        return question
    if resultat is not None:
        flash(f"Paiement supprimé. Encaissé du loyer : {resultat.encaisse_apres / 100:.2f} € — "
              f"statut : {statut_du_flux(id_transaction)}.", 'success')
        _avertir_credit_du_compte(id_transaction)
        _textes_declarations(resultat)
    return _reponse_geste_paiement(id_transaction, resultat)

@bp.route('/flux/<id_transaction>/paiement/dater', methods=['POST'])
def flux_paiement_dater(id_transaction):
    """Documentation retirée de la version publique."""
    date_p = request.form.get('date_paiement', '').strip()
    resultat, question = _lancer_geste_paiement(id_transaction, lambda reponses: dater_ecart_flux(
        id_transaction, euros_to_cents(request.form.get('montant')), date_p, reponses=reponses),
        'dater ce paiement')
    if question is not None:
        return question
    if resultat is not None:
        flash(f"Paiement de {euros_to_cents(request.form.get('montant')) / 100:.2f} € daté du "
              f"{_date_fr(date_p)}. L'encaissé du loyer ne change pas ({resultat.encaisse_apres / 100:.2f} €).",
              'success')
        for avert in _avertissements_saisie_encaissement(date_p, None, get_transaction(id_transaction).get('mois_facturation')):
            flash(avert, 'warning')
        if resultat.doublon_possible:
            flash(f"Attention : un paiement de {euros_to_cents(request.form.get('montant')) / 100:.2f} € daté du "
                  f"{_date_fr(date_p)} existait déjà sur ce loyer (même montant et même date). Si c'est un "
                  "doublon, supprimez la ligne en trop avec « Supprimer » : l'encaissé sera recalculé.",
                  'warning')
        _textes_declarations(resultat)
    return _reponse_geste_paiement(id_transaction, resultat)

@bp.route('/flux/<id_transaction>/paiement/recaler', methods=['POST'])
def flux_paiement_recaler(id_transaction):
    """Documentation retirée de la version publique."""
    resultat, question = _lancer_geste_paiement(
        id_transaction, lambda reponses: recaler_encaisse_sur_paiements(id_transaction, reponses=reponses),
        "recaler l'encaissé sur les paiements")
    if question is not None:
        return question
    if resultat is not None:
        flash(f"Encaissé recalé sur les paiements : {resultat.encaisse_avant / 100:.2f} € → "
              f"{resultat.encaisse_apres / 100:.2f} € — statut : {statut_du_flux(id_transaction)}.", 'success')
        _textes_declarations(resultat)
    return _reponse_geste_paiement(id_transaction, resultat)

def _refuser_document_avant_reprise(id_locataire, document, retour, trimestre=None):
    """Documentation retirée de la version publique."""
    refus = refus_depuis_document(id_locataire, document)
    if refus is None:
        return None
    flash_refus_document(refus, id_locataire, trimestre)
    return redirect(retour)

def _mois_precedent(mois):
    """Documentation retirée de la version publique."""
    y, m = (int(p) for p in mois.split('-')[:2])
    if m == 1:
        return f"{y - 1:04d}-12"
    return f"{y:04d}-{m - 1:02d}"

def _quittances_du_mois(ids_transactions=None, ventilations=None):
    """Documentation retirée de la version publique."""
    mois_courant = date.today().strftime('%Y-%m')
    def candidats_dossier(mois):
        lignes = hors_trimestriels(get_quittances_envoi_mois(mois, ventilations=ventilations))
        return [c for c in lignes if c['id_transaction'] in ids_transactions] if ids_transactions is not None else lignes

    candidats = candidats_dossier(mois_courant)
    mois_retenu = mois_courant
    if not candidats:
        mois_prec = _mois_precedent(mois_courant)
        candidats_prec = candidats_dossier(mois_prec)
        if candidats_prec:
            mois_retenu = mois_prec
            candidats = candidats_prec

    return mois_retenu, [dict(c) for c in candidats]

@bp.route('/quittances')
def quittances_liste():

    ventilations = {}
    quittances = get_quittances_unifiees(ventilations=ventilations)
    locataires = _locataires_suivi_locatif_actifs()
    id_locataire_selectionne = (request.args.get('id_locataire') or '').strip()
    vue_dossier = (est_carte_interne() and 'id_locataire' in request.args) or request.args.get('vue_dossier') == '1'
    if vue_dossier and not id_locataire_selectionne:
        abort(404)

    dossier_quittances = None
    if vue_dossier and id_locataire_selectionne:
        dossier_quittances = get_locataire(id_locataire_selectionne)
        if not dossier_quittances:
            abort(404)
    elif id_locataire_selectionne and not any(
        loc.get('id_locataire') == id_locataire_selectionne for loc in locataires
    ):
        flash("Locataire indisponible pour cette sélection de quittance.", "warning")
        id_locataire_selectionne = ''
    ids_generes = None

    if dossier_quittances:
        imports_dossier = {r['id_quittance_importee'] for r in fetchall(
            "SELECT id_quittance_importee FROM quittances_importees WHERE id_locataire=?",
            (id_locataire_selectionne,))}
        quittances = [q for q in quittances
                      if (q['source'] == 'generee' and q.get('id_locataire') == id_locataire_selectionne)
                      or (q['source'] == 'importee' and q['id_ref'] in imports_dossier)]
        ids_generes = {q['id_ref'] for q in quittances if q['source'] == 'generee'}
    mois_du_mois, quittances_du_mois = _quittances_du_mois(ids_generes, ventilations)
    return render_operations(
        'quittances_liste.html',
        quittances=quittances,
        dossier_quittances=dossier_quittances,
        locataires=locataires,
        id_locataire_selectionne=id_locataire_selectionne,
        modes_suivi_locatifs_labels=_labels_modes_locatifs(),
        mois_du_mois=mois_du_mois,
        quittances_du_mois=quittances_du_mois,
        **contexte_quittances(date.today(), id_locataire_selectionne if dossier_quittances else None),
    )

@bp.route('/quittances/a-la-demande')
def quittance_a_la_demande():
    id_locataire = (request.args.get('id_locataire') or '').strip()
    type_periode = (request.args.get('type_periode') or 'mensuelle').strip()
    format_doc = (request.args.get('format_doc') or 'apercu').strip()
    if not id_locataire:
        flash("Selectionnez un locataire.", "warning")
        return redirect(url_for('flux.quittances_liste'))
    if (refus := refus_quittance_a_la_demande(id_locataire)):
        flash(refus, "warning")
        return redirect(url_for('flux.quittances_liste'))
    from db.quittances_periodicite import refus_periode_mensuelle
    refus_periode = refus_periode_mensuelle(id_locataire, type_periode)
    if refus_periode:
        flash(refus_periode, "warning")
        return redirect(url_for('flux.quittances_liste', id_locataire=id_locataire, _anchor='quittance-a-la-demande'))
    if type_periode == 'trimestrielle':
        annee = (request.args.get('annee') or str(date.today().year)).strip()
        trimestre = (request.args.get('trimestre') or '1').strip()
        endpoint = 'flux.quittance_trimestrielle_pdf' if format_doc == 'pdf' else 'flux.quittance_trimestrielle'
        return redirect(url_for(endpoint, id_locataire=id_locataire, annee=annee, trimestre=trimestre))
    mois = (request.args.get('mois') or '').strip()
    if not mois:
        flash("Selectionnez un mois.", "warning")
        return redirect(url_for('flux.quittances_liste', id_locataire=id_locataire, _anchor='quittance-a-la-demande'))

    refus = refus_document(id_locataire, [mois])
    if refus:
        flash_refus_document(refus, id_locataire)
        return redirect(url_for('flux.quittances_liste', id_locataire=id_locataire, _anchor='quittance-a-la-demande'))

    id_transaction = get_flux_document_du_mois(id_locataire, mois)
    if not id_transaction:
        flash(motif_sans_document(id_locataire, mois), "warning")
        return redirect(url_for('flux.quittances_liste', id_locataire=id_locataire, _anchor='quittance-a-la-demande'))
    endpoint = 'flux.quittance_pdf' if format_doc == 'pdf' else 'flux.quittance_apercu'
    return redirect(url_for(endpoint, id_transaction=id_transaction))

@bp.route('/quittances/trimestrielle/<id_locataire>')
def quittance_trimestrielle(id_locataire):
    from flask import current_app
    from db.quittances_presentation import qr_et_code_quittance
    annee     = safe_int(request.args.get('annee', str(date.today().year)), 0)
    trimestre = safe_int(request.args.get('trimestre', '1'), 0)

    if not (1900 <= annee <= 2200):
        abort(404)
    loc, data = get_quittance_trimestrielle(id_locataire, annee, trimestre)
    if not loc: abort(404)
    if (refus_tva := refus_document_periode(data, 200)): return refus_tva
    refus_reprise = _refuser_document_avant_reprise(
        id_locataire, data['total'].get('document_paiement'), url_for('flux.quittances_liste', id_locataire=id_locataire), (annee, trimestre))
    if refus_reprise:
        return refus_reprise
    from db.quittances_periodicite import refus_trimestre_incomplet
    if (refus_incomplet := refus_trimestre_incomplet(id_locataire, data)): return refus_incomplet
    loc = dict(loc)
    today = date.today().strftime('%d/%m/%Y')
    try:
        donnees_qr = {
            'type': data['total'].get('document_paiement', {}).get('code', 'quittance_trimestrielle'),
            'id': f"QTrim-{id_locataire}-{annee}-T{trimestre}",
            'trimestre': f"T{trimestre} {annee}",
            'locataire': loc['identite_complete'],
            'montant_appele': (data['total']['appele'] or 0) / 100,
            'montant_encaisse': (data['total']['recu'] or 0) / 100,
            'date_generation': today,
        }
        base_url = request.url_root.rstrip('/')
        qr_base64, code_verification = qr_et_code_quittance(loc.get('id_societe'), donnees_qr, current_app.secret_key, base_url)
    except Exception:
        qr_base64 = None
        code_verification = ''
    return render_template('quittance_trimestrielle.html',
                           loc=loc, data=data, today=today,
                           qr_base64=qr_base64,
                           code_verification=code_verification)

@bp.route('/quittances/annuelle/<id_locataire>')
def quittance_annuelle(id_locataire):
    """Documentation retirée de la version publique."""
    from flask import current_app
    from pdf_service import calculer_code_verification, generer_qr_authenticite
    annee = request.args.get('annee', str(date.today().year))
    loc, data = get_quittance_annuelle(id_locataire, annee)
    if not loc: abort(404)
    if data is None:
        flash(f"Aucun paiement enregistré pour l'année {annee}.", "warning")
        return redirect(url_for('flux.quittances_liste'))
    if (refus_tva := refus_document_periode(data, 200)): return refus_tva
    refus_reprise = _refuser_document_avant_reprise(
        id_locataire, data['total'].get('document_paiement'), url_for('flux.quittances_liste', id_locataire=id_locataire))
    if refus_reprise:
        return refus_reprise
    loc = dict(loc)
    today = date.today().strftime('%d/%m/%Y')
    try:
        donnees_qr = {
            'type': data['total'].get('document_paiement', {}).get('code', 'quittance_annuelle'),
            'id': f"QAnn-{id_locataire}-{annee}",
            'periode': f"Année {annee}",
            'locataire': loc['identite_complete'],
            'montant_appele': (data['total']['appele'] or 0) / 100,
            'montant_encaisse': (data['total']['recu'] or 0) / 100,
            'date_generation': today,
        }
        base_url = request.url_root.rstrip('/')
        qr_base64 = generer_qr_authenticite(donnees_qr, current_app.secret_key, base_url)
        code_verification = calculer_code_verification(donnees_qr, current_app.secret_key)
    except Exception:
        qr_base64 = None
        code_verification = ''
    return render_template('quittance_annuelle.html',
                           loc=loc, data=data, today=today,
                           qr_base64=qr_base64,
                           code_verification=code_verification)

@bp.route('/quittances/<id_transaction>')
def quittance_apercu(id_transaction):
    from flask import current_app
    from db.quittances_presentation import qr_et_code_quittance
    t = _enrichir_document_paiement_transaction(get_transaction(id_transaction))
    if not t: abort(404)
    if t.get('archive'): abort(404)
    if not _transaction_suivi_locatif(t): abort(404)
    refus_reprise = _refuser_document_avant_reprise(
        t.get('id_locataire'), t['document_paiement'], url_for('flux.quittances_liste', id_locataire=t.get('id_locataire'))) or _refuser_document_taux_tva_invalide(t)
    if refus_reprise:
        return refus_reprise
    if (refus_tva := refus_document_periode(t['document_paiement'], 200)): return refus_tva
    today = date.today().strftime('%d/%m/%Y')
    try:
        donnees_qr = {
            'type': t['document_paiement']['code'],
            'id': t['id_transaction'],
            'mois': t['mois_facturation'],
            'locataire': t['identite_complete'],
            'montant_appele': (t['document_paiement']['appele'] or 0) / 100,
            'montant_encaisse': (t['document_paiement']['recu'] or 0) / 100,
            'date_generation': today,
        }
        base_url = request.url_root.rstrip('/')
        qr_base64, code_verification = qr_et_code_quittance(t.get('id_societe'), donnees_qr, current_app.secret_key, base_url)
    except Exception:
        qr_base64 = None
        code_verification = ''
    return render_template('quittance_apercu.html', t=t, today=today,
                           qr_base64=qr_base64,
                           code_verification=code_verification)

@bp.route('/quittances/<id_transaction>/pdf')
def quittance_pdf(id_transaction):
    """Documentation retirée de la version publique."""
    from flask import current_app
    from pdf_service import html_vers_pdf, get_pdf_engine
    from db.quittances_presentation import qr_et_code_quittance

    t = _enrichir_document_paiement_transaction(get_transaction(id_transaction))
    if t and t.get('archive'): abort(404)

    if t:
        refus_reprise = _refuser_document_avant_reprise(
            t.get('id_locataire'), t['document_paiement'], url_for('flux.quittances_liste', id_locataire=t.get('id_locataire')))
        if refus_reprise:
            return refus_reprise

    if t and t['document_paiement']['code'] == 'aucun': abort(404)
    if t and (refus_tva := _refuser_document_taux_tva_invalide(t)): return refus_tva
    if t and (refus_tva := refus_document_periode(t['document_paiement'], 409)): return refus_tva

    if not get_pdf_engine():
        flash("Aucun moteur PDF installé. Exécutez : pip install weasyprint  ou  pip install xhtml2pdf", 'danger')
        return redirect(url_for('flux.quittance_apercu', id_transaction=id_transaction))

    if not t: abort(404)
    if not _transaction_suivi_locatif(t): abort(404)
    today = date.today().strftime('%d/%m/%Y')

    try:
        donnees_qr = {
            'type': t['document_paiement']['code'],
            'id': t['id_transaction'],
            'mois': t['mois_facturation'],
            'locataire': t['identite_complete'],
            'montant_appele': (t['document_paiement']['appele'] or 0) / 100,
            'montant_encaisse': (t['document_paiement']['recu'] or 0) / 100,
            'date_generation': today,
        }
        base_url = adresse_des_documents()
        qr_base64, code_verification = qr_et_code_quittance(t.get('id_societe'), donnees_qr, current_app.secret_key, base_url)
    except Exception:
        qr_base64 = None
        code_verification = ''

    try:
        html = render_template('quittance_pdf.html', t=t, today=today,
                               qr_base64=qr_base64,
                               code_verification=code_verification)
        pdf_bytes = html_vers_pdf(html)

        prefixe = "Quittance" if t['document_paiement']['code'] == 'quittance' else "Recu"
        nom = f"{prefixe}_{t.get('id_societe', '')}_{t.get('id_locataire', '')}_{t['mois_facturation']}.pdf"
        nom = nom.replace(' ', '_')
        enregistrer_action(
            'generation_pdf',
            'flux',
            id_transaction,
            f"PDF {t['document_paiement']['libelle']} genere; source=flux; id_transaction={id_transaction}; periode={t.get('mois_facturation', '')}; type_document={t['document_paiement']['code']}",
        )

        return send_file(io.BytesIO(ranger_document_remis(pdf_bytes, 'quittance' if t['document_paiement']['code'] == 'quittance' else 'recu', t.get('id_locataire'), t['mois_facturation'], nom)),
                         mimetype='application/pdf', as_attachment=request.args.get('affichage') != '1', download_name=nom)
    except Exception:
        logging.exception("Erreur de génération du PDF de la quittance %s", id_transaction)
        flash(MESSAGE_PDF_ECHEC, 'danger')
        return redirect(url_for('flux.quittance_apercu', id_transaction=id_transaction))

@bp.route('/quittances/trimestrielle/<id_locataire>/pdf')
def quittance_trimestrielle_pdf(id_locataire):
    """Documentation retirée de la version publique."""
    from flask import current_app
    from pdf_service import html_vers_pdf, get_pdf_engine
    from db.quittances_presentation import qr_et_code_quittance

    annee     = safe_int(request.args.get('annee', str(date.today().year)), 0)
    trimestre = safe_int(request.args.get('trimestre', '1'), 0)

    if not (1900 <= annee <= 2200):
        abort(404)
    loc, data = get_quittance_trimestrielle(id_locataire, annee, trimestre)
    if not loc: abort(404)
    if (refus_tva := refus_document_periode(data, 409)): return refus_tva
    if not get_pdf_engine():
        flash("Aucun moteur PDF installé. Exécutez : pip install weasyprint  ou  pip install xhtml2pdf", 'danger')
        return redirect(url_for('flux.quittance_trimestrielle', id_locataire=id_locataire))
    refus_reprise = _refuser_document_avant_reprise(
        id_locataire, (data or {}).get('total', {}).get('document_paiement'),
        url_for('flux.quittances_liste', id_locataire=id_locataire), (annee, trimestre))
    if refus_reprise:
        return refus_reprise
    from db.quittances_periodicite import refus_trimestre_incomplet
    if (refus_incomplet := refus_trimestre_incomplet(id_locataire, data)): return refus_incomplet
    if data is None or data['total'].get('document_paiement', {}).get('code', 'aucun') == 'aucun':

        flash(f"Aucun paiement enregistré pour le {trimestre}e trimestre {annee} : aucun document à émettre.",
              "warning")
        return redirect(url_for('flux.quittance_trimestrielle', id_locataire=id_locataire,
                                annee=annee, trimestre=trimestre))
    loc = dict(loc)
    today = date.today().strftime('%d/%m/%Y')

    try:
        donnees_qr = {
            'type': data['total'].get('document_paiement', {}).get('code', 'quittance_trimestrielle'),
            'id_locataire': id_locataire,
            'locataire': loc['identite_complete'],
            'annee': annee,
            'trimestre': trimestre,
            'date_generation': today,
        }
        base_url = adresse_des_documents()
        qr_base64, code_verification = qr_et_code_quittance(loc.get('id_societe'), donnees_qr, current_app.secret_key, base_url)
    except Exception:
        qr_base64 = None
        code_verification = ''

    try:
        html = render_template('quittance_trimestrielle.html', loc=loc, data=data,
                               today=today, qr_base64=qr_base64,
                               code_verification=code_verification,
                               mode_pdf=True)
        pdf_bytes = html_vers_pdf(html)

        document = data['total'].get('document_paiement', {})
        from db.loyers import nom_trimestre_court
        prefixe = "Quittance" if document.get('code') == 'quittance' else "Recu"
        nom =f"{prefixe}_{nom_trimestre_court(annee, trimestre)}_{id_locataire}.pdf"
        enregistrer_action(
            'generation_pdf',
            'locataire',
            id_locataire,
            f"PDF {document.get('libelle', 'Document trimestriel')} genere; source=quittance_trimestrielle; id_locataire={id_locataire}; periode={annee}-T{trimestre}; type_document={document.get('code', '')}",
        )
        return send_file(io.BytesIO(ranger_document_remis(pdf_bytes, 'quittance' if document.get('code') == 'quittance' else 'recu', id_locataire, f'{annee}-T{trimestre}', nom)),
                         mimetype='application/pdf', as_attachment=request.args.get('affichage') != '1', download_name=nom)
    except Exception:
        logging.exception("Erreur de génération du PDF de la quittance trimestrielle du locataire %s", id_locataire)
        flash(MESSAGE_PDF_ECHEC, 'danger')
        return redirect(url_for('flux.quittance_trimestrielle',
                                id_locataire=id_locataire,
                                annee=annee, trimestre=trimestre))

@bp.route('/quittances/annuelle/<id_locataire>/pdf')
def quittance_annuelle_pdf(id_locataire):
    """Documentation retirée de la version publique."""
    from flask import current_app
    from pdf_service import calculer_code_verification, generer_qr_authenticite, html_vers_pdf, get_pdf_engine

    annee = request.args.get('annee', str(date.today().year))
    loc, data = get_quittance_annuelle(id_locataire, annee)
    if not loc: abort(404)
    if (refus_tva := refus_document_periode(data, 409)): return refus_tva
    if not get_pdf_engine():
        flash("Aucun moteur PDF installé. Exécutez : pip install weasyprint  ou  pip install xhtml2pdf", 'danger')
        return redirect(url_for('flux.quittance_annuelle', id_locataire=id_locataire))
    refus_reprise = _refuser_document_avant_reprise(
        id_locataire, (data or {}).get('total', {}).get('document_paiement'),
        url_for('flux.quittances_liste', id_locataire=id_locataire))
    if refus_reprise:
        return refus_reprise

    if data is None or data['total'].get('document_paiement', {}).get('code', 'aucun') == 'aucun':
        flash(f"Aucun paiement enregistré pour l'année {annee}.", "warning")
        return redirect(url_for('flux.quittances_liste'))
    loc = dict(loc)
    today = date.today().strftime('%d/%m/%Y')

    try:
        donnees_qr = {
            'type': data['total'].get('document_paiement', {}).get('code', 'quittance_annuelle'),
            'id': f"QAnn-{id_locataire}-{annee}",
            'periode': f"Année {annee}",
            'locataire': loc['identite_complete'],
            'montant_appele': (data['total']['appele'] or 0) / 100,
            'montant_encaisse': (data['total']['recu'] or 0) / 100,
            'date_generation': today,
        }
        base_url = adresse_des_documents()
        qr_base64 = generer_qr_authenticite(donnees_qr, current_app.secret_key, base_url)
        code_verification = calculer_code_verification(donnees_qr, current_app.secret_key)
    except Exception:
        qr_base64 = None
        code_verification = ''

    try:
        html = render_template('quittance_annuelle.html', loc=loc, data=data,
                               today=today, qr_base64=qr_base64,
                               code_verification=code_verification,
                               mode_pdf=True)
        pdf_bytes = html_vers_pdf(html)

        document = data['total'].get('document_paiement', {})
        prefixe = "Quittance_Annuelle" if document.get('code') == 'quittance' else "Recu_Annuel"
        nom = f"{prefixe}_{id_locataire}_{annee}.pdf"
        enregistrer_action(
            'generation_pdf',
            'locataire',
            id_locataire,
            f"PDF {document.get('libelle', 'Document annuel')} genere; source=quittance_annuelle; id_locataire={id_locataire}; periode={annee}; type_document={document.get('code', '')}",
        )
        return send_file(io.BytesIO(ranger_document_remis(pdf_bytes, 'quittance' if document.get('code') == 'quittance' else 'recu', id_locataire, str(annee), nom)),
                         mimetype='application/pdf', as_attachment=request.args.get('affichage') != '1', download_name=nom)
    except Exception:
        logging.exception("Erreur de génération du PDF de la quittance annuelle du locataire %s", id_locataire)
        flash(MESSAGE_PDF_ECHEC, 'danger')
        return redirect(url_for('flux.quittance_annuelle',
                                id_locataire=id_locataire,
                                annee=annee))

GESTE_MARQUER_ENVOYEE = 'marquer_envoyee'
GESTE_ANNULER_MARQUAGE = 'annuler_marquage'
TYPE_COMMUNICATION_MARQUAGE = 'Quittance'
ENVOYE_PAR_MARQUAGE = "Le bailleur lui-même"
MODES_MARQUAGE = {'courriel': 'par courriel', 'courrier': 'par courrier ou en main propre'}

MSG_MARQUAGE_FUTUR = "Rien n'a été enregistré : la date d'envoi ne peut pas être dans le futur. Choisissez aujourd'hui ou une date passée."
MSG_MARQUAGE_AVANT_PAIEMENT = ("Rien n'a été enregistré : la date d'envoi est antérieure au dernier paiement de ce loyer (le {date}). "
                               "Choisissez cette date ou une date plus récente.")
MSG_MARQUAGE_DATE_ILLISIBLE = "Rien n'a été enregistré : la date d'envoi n'est pas valide. Choisissez-la dans le calendrier."
MSG_MARQUAGE_MODE_MANQUANT = "Rien n'a été enregistré : indiquez comment vous avez remis la quittance."
MSG_MARQUAGE_DEJA = "Rien n'a été enregistré : cette quittance est déjà marquée comme envoyée."
MSG_MARQUAGE_PERIME = "Rien n'a été modifié : cette quittance a changé depuis l'ouverture de la page. Rechargez la page, puis recommencez."
MSG_MARQUAGE_FAIT = "Quittance marquée comme envoyée le {date}."
MSG_MARQUAGE_ANNULE = "Le marquage de cette quittance a été annulé."
MSG_MARQUAGE_SANS_ACCORD = ("Rien n'a été enregistré : l'accord de ce locataire pour recevoir ses quittances par courriel "
                            "n'est pas enregistré. Cochez « Consentement email » sur sa fiche, ou choisissez « par "
                            "courrier ou en main propre ».")
MSG_REMISE_ANTERIEURE = "{libelle} remis le {date}."

_DATE_STRICTE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_SEPARATEUR_OBJET_MARQUAGE = ' — '

def _date_fr(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"

def _objet_marquage(t):
    """Documentation retirée de la version publique."""
    return f"{t['document_paiement']['libelle']}{_SEPARATEUR_OBJET_MARQUAGE}{t.get('mois_facturation', '')}"

def _marquages_envoi_lus(id_transaction, t):
    """Documentation retirée de la version publique."""
    objet_courant = _objet_marquage(t)
    lignes = fetchall("SELECT * FROM communications WHERE id_flux = ? AND type_communication = ? AND envoye_par = ? "
                      "ORDER BY id_communication DESC",
                      (id_transaction, TYPE_COMMUNICATION_MARQUAGE, ENVOYE_PAR_MARQUAGE))
    courant, anterieures = None, []
    for ligne in map(dict, lignes):
        date_lue = ligne['date_communication'] or ''
        lu = {
            'id_communication': ligne['id_communication'],
            'date': date_lue,
            'date_fr': _date_fr(date_lue) if _DATE_STRICTE.fullmatch(date_lue) else date_lue,
            'mode': ligne['contenu'],
            'empreinte': f"{date_lue}|{ligne['contenu']}",
        }
        if remise_vaut_pour(ligne, t, objet_courant):
            courant = courant or lu
        else:
            libelle = (ligne['objet'] or '').rsplit(_SEPARATEUR_OBJET_MARQUAGE, 1)[0]
            anterieures.append(MSG_REMISE_ANTERIEURE.format(libelle=libelle, date=lu['date_fr']))
    return courant, anterieures

def _marquage_envoi_lu(id_transaction, t):
    """Documentation retirée de la version publique."""
    return _marquages_envoi_lus(id_transaction, t)[0]

def _dernier_paiement_du_loyer(t):
    """Documentation retirée de la version publique."""
    ligne = fetchone("SELECT MAX(date_paiement) AS dernier FROM flux_paiements_details WHERE id_transaction = ?",
                     (t['id_transaction'],))
    if ligne and ligne['dernier']:
        return ligne['dernier']
    return date_iso_canonique(t.get('date_encaissement')) or ''

def _geste_marquage(id_transaction, t, geste):
    """Documentation retirée de la version publique."""
    from helpers import controler_accord_envoi_quittance
    from database import ajouter_communication, supprimer_communication
    form = request.form
    marquage = _marquage_envoi_lu(id_transaction, t)

    if geste == GESTE_ANNULER_MARQUAGE:

        vu = (form.get('id_communication') or '', form.get('empreinte_marquage') or '')
        if marquage is None or vu != (str(marquage['id_communication']), marquage['empreinte']):
            flash(MSG_MARQUAGE_PERIME, 'danger')
            return False
        supprimer_communication(marquage['id_communication'])
        enregistrer_action('annulation_marquage_envoi', 'flux', id_transaction,
                           f"Marquage « envoyée » annulé ({t['document_paiement']['libelle']}, mois {t.get('mois_facturation', '')})",
                           detail_avant=f"{marquage['date']} | {marquage['mode']}", detail_apres='aucun marquage')
        flash(MSG_MARQUAGE_ANNULE, 'success')
        return True

    dernier_paiement = _dernier_paiement_du_loyer(t)
    if form.get('paiement_vu') is None or form.get('paiement_vu') != dernier_paiement:
        flash(MSG_MARQUAGE_PERIME, 'danger')
        return False
    if marquage is not None:
        flash(MSG_MARQUAGE_DEJA, 'danger')
        return False
    mode = MODES_MARQUAGE.get(form.get('mode_envoi') or '')
    if mode is None:
        flash(MSG_MARQUAGE_MODE_MANQUANT, 'danger')
        return False
    if form.get('mode_envoi') == 'courriel':

        accord = controler_accord_envoi_quittance(t)
        if not accord['ok']:
            flash(MSG_MARQUAGE_SANS_ACCORD if accord['code'] == 'accord_absent' else accord['raison'], 'danger')
            return False
    date_postee = form.get('date_envoi') or ''

    date_envoi = date_iso_canonique(date_postee) if _DATE_STRICTE.fullmatch(date_postee) else None
    if date_envoi is None:
        flash(MSG_MARQUAGE_DATE_ILLISIBLE, 'danger')
        return False
    if date_envoi > date.today().isoformat():
        flash(MSG_MARQUAGE_FUTUR, 'danger')
        return False
    if dernier_paiement and date_envoi < dernier_paiement:
        flash(MSG_MARQUAGE_AVANT_PAIEMENT.format(date=_date_fr(dernier_paiement)), 'danger')
        return False
    ajouter_communication(
        id_locataire=t.get('id_locataire', ''), type_communication=TYPE_COMMUNICATION_MARQUAGE,
        objet=_objet_marquage(t), contenu=mode,
        destinataire='', envoye_par=ENVOYE_PAR_MARQUAGE, date_communication=date_envoi,
        id_flux=id_transaction, statut='Envoyé',
        code_document=repere_remise(t)[0], periode=repere_remise(t)[1])
    enregistrer_action('marquage_envoi', 'flux', id_transaction,
                       f"{t['document_paiement']['libelle']} marquée comme envoyée par le bailleur, {mode}, le {date_envoi} "
                       f"(mois {t.get('mois_facturation', '')})",
                       detail_avant='aucun marquage', detail_apres=f"{date_envoi} | {mode}")
    flash(MSG_MARQUAGE_FAIT.format(date=_date_fr(date_envoi)), 'success')
    return True

@bp.route('/quittances/<id_transaction>/envoyer', methods=['GET', 'POST'])
def quittance_envoyer(id_transaction):
    """Documentation retirée de la version publique."""
    t = _enrichir_document_paiement_transaction(get_transaction(id_transaction))
    if not t:
        abort(404)
    if t.get('archive'):

        flash("Ce loyer est annulé : aucune quittance ne peut être émise.", 'warning')
        return redirect(url_for('flux.flux_liste'))
    refus_reprise = _refuser_document_avant_reprise(
        t.get('id_locataire'), t['document_paiement'], url_for('flux.quittances_liste', id_locataire=t.get('id_locataire')))
    if refus_reprise:
        return refus_reprise
    if t['document_paiement']['code'] == 'aucun':

        flash("Aucun paiement enregistré : aucun document à émettre.", 'warning')
        return redirect(url_for('flux.flux_liste'))
    if not _transaction_suivi_locatif(t):
        abort(404)
    smtp = get_parametres_smtp()
    smtp_ok = bool(smtp.get('smtp_host') and smtp.get('smtp_user'))

    from helpers import controler_accord_envoi_quittance
    accord = controler_accord_envoi_quittance(t)
    refus_accord = None if accord['ok'] else accord

    geste = (request.form.get('geste') or '') if request.method == 'POST' else ''
    if geste in (GESTE_MARQUER_ENVOYEE, GESTE_ANNULER_MARQUAGE):
        if _geste_marquage(id_transaction, t, geste):
            return redirect(url_for('flux.quittance_envoyer', id_transaction=id_transaction))

    elif geste not in ('', 'envoyer'):
        flash(MSG_MARQUAGE_PERIME, 'danger')
    elif request.method == 'POST' and refus_accord is None:

        resultat = envoyer_quittance_email(id_transaction, force=True, document=t['document_paiement'])
        if resultat['ok']:
            flash(f"{t['document_paiement']['libelle']} envoye a {resultat['dest']}", 'success')
        else:
            logging.warning(f"Échec envoi email quittance {id_transaction} : {resultat['erreur']}")

            flash(smtp.get('envoi_desactive_motif') or resultat['erreur'], 'danger')
        return redirect(destination_navigation(url_for('flux.quittances_liste')))

    refus_tva = refus_document_periode(t['document_paiement'], 200)
    if refus_tva:
        return refus_tva
    url_quittance = f"{get_base_url()}/quittances/{id_transaction}"
    document = t['document_paiement']
    from helpers import montant_fr
    lignes_compte = "\n".join(lignes_compte_document(document))
    corps_preview = f"""Madame, Monsieur {t.get('identite_complete', '')},

Veuillez trouver ci-dessous votre {document['libelle'].lower()} pour la periode {t.get('mois_facturation', '')}.

Bien : {t.get('adresse_complete', '')}
Loyer HC : {montant_fr(t.get('loyer_hc_appele'))}
Charges  : {montant_fr(t.get('charges_appelees'))}
Total    : {montant_fr(document['appele'])}
{lignes_compte}

Vous pouvez consulter et imprimer ce document via le lien suivant :
{url_quittance}

Cordialement,
{t.get('representant_legal') or t.get('nom_societe', '')}"""
    if document.get('doc_tva'):
        from db.quittances_tva import TEXTE_COURRIEL_TVA_A_VENIR
        corps_preview = TEXTE_COURRIEL_TVA_A_VENIR

    marquage, remises_anterieures = _marquages_envoi_lus(id_transaction, t)
    return render_operations('quittance_envoyer.html',
                           t=t, corps_preview=corps_preview,
                           smtp_ok=smtp_ok, refus_accord=refus_accord,
                           marquage=marquage, remises_anterieures=remises_anterieures,
                           paiement_vu=_dernier_paiement_du_loyer(t),
                           aujourdhui=date.today().isoformat(), modes_marquage=MODES_MARQUAGE)

@bp.route('/quittances/envoyer-mois', methods=['GET', 'POST'])
def quittances_envoyer_mois():
    """Documentation retirée de la version publique."""
    mois = request.args.get('mois') or request.form.get('mois') or date.today().strftime('%Y-%m')
    smtp = get_parametres_smtp()
    smtp_ok = bool(smtp.get('smtp_host') and smtp.get('smtp_user'))

    candidates = get_quittances_envoi_mois(mois)

    resultats = []
    if request.method == 'POST':
        ids_selectionnes = request.form.getlist('ids')
        from helpers import controler_accord_envoi_quittance, CONTEXTE_ENVOI_GROUPE
        for id_t in ids_selectionnes:
            t_selectionne = get_transaction(id_t)
            if not _transaction_suivi_locatif(t_selectionne):
                resultats.append({
                    'id': id_t,
                    'locataire': id_t,
                    'email': '',
                    'ok': False,
                    'erreur': 'Mode de suivi non eligible',
                })
                continue
            loc = next((c for c in candidates if c['id_transaction'] == id_t), {})

            candidat = bool(loc.get('document_paiement'))
            accord = (controler_accord_envoi_quittance(t_selectionne, contexte=CONTEXTE_ENVOI_GROUPE,
                                                       document=loc['document_paiement'])
                      if candidat else {'ok': True})
            if not accord['ok']:
                resultats.append({
                    'id': id_t,
                    'locataire': loc.get('identite_complete', id_t),
                    'email': loc.get('email_contact', ''),
                    'ok': False,
                    'erreur': accord['raison'],
                })
                continue
            res = envoyer_quittance_email(id_t, force=True, document=loc.get('document_paiement'),
                                          contexte=CONTEXTE_ENVOI_GROUPE)
            resultats.append({
                'id': id_t,
                'locataire': loc.get('identite_complete', id_t),
                'email': loc.get('email_contact', ''),
                **res
            })
        nb_ok  = sum(1 for r in resultats if r['ok'])
        nb_err = len(resultats) - nb_ok
        flash(f'{nb_ok} email(s) envoyé(s) avec succès. {nb_err} erreur(s).', 'success' if not nb_err else 'warning')

    return render_operations('quittances_envoyer_mois.html',
                           mois=mois, candidates=candidates,
                           smtp_ok=smtp_ok, resultats=resultats,
                           marquages={c['id_transaction']: m for c in candidates
                                      if (m := _marquage_envoi_lu(c['id_transaction'], c))},
                           today_mois=date.today().strftime('%Y-%m'))

def _biens_deleguees():
    """Documentation retirée de la version publique."""
    id_societe = session.get('id_societe')
    biens = [b for b in get_biens() if b.get('gestion_deleguee') == 1]
    if id_societe:
        biens = [b for b in biens if b.get('id_societe') == id_societe]
    return biens

def _id_biens_deleguees_scope() -> set[str]:
    """Documentation retirée de la version publique."""
    return {
        b.get('id_bien')
        for b in _biens_deleguees()
        if b.get('id_bien')
    }

def _gestionnaire_actif_rattache_au_bien(id_gestionnaire: str, id_bien: str,
                                         a_la_date: str | None = None,
                                         pas_termine_au: str | None = None) -> bool:
    """Documentation retirée de la version publique."""
    if not id_gestionnaire or not id_bien:
        return False
    if a_la_date:

        row = fetchone(
            """
            SELECT 1
            FROM bien_gestionnaires bg
            WHERE bg.id_bien = ?
              AND bg.id_gestionnaire = ?
              AND COALESCE(bg.date_debut_mandat, '') <= ?
              AND (COALESCE(bg.date_fin_mandat, '') = ''
                   OR bg.date_fin_mandat >= ?)
              AND (? = '' OR COALESCE(bg.date_fin_mandat, '') = ''
                   OR bg.date_fin_mandat >= ?)
            LIMIT 1
            """,
            (id_bien, id_gestionnaire, a_la_date, a_la_date,
             pas_termine_au or '', pas_termine_au or ''),
        )
        return bool(row)
    row = fetchone(
        """
        SELECT 1
        FROM bien_gestionnaires bg
        JOIN gestionnaires g ON g.id_gestionnaire = bg.id_gestionnaire
        WHERE bg.id_bien = ?
          AND bg.id_gestionnaire = ?
          AND COALESCE(bg.date_fin_mandat, '') = ''
          AND COALESCE(g.statut, 'Actif') = 'Actif'
        LIMIT 1
        """,
        (id_bien, id_gestionnaire),
    )
    return bool(row)

def _syndic_actif_rattache_au_bien(id_syndic: str, id_bien: str) -> bool:
    """Documentation retirée de la version publique."""
    if not id_syndic or not id_bien:
        return False
    row = fetchone(
        """
        SELECT 1
        FROM bien_syndics bs
        JOIN syndics s ON s.id_syndic = bs.id_syndic
        WHERE bs.id_bien = ?
          AND bs.id_syndic = ?
          AND COALESCE(bs.date_fin, '') = ''
          AND COALESCE(s.statut, 'Actif') = 'Actif'
        LIMIT 1
        """,
        (id_bien, id_syndic),
    )
    return bool(row)

@bp.route('/gestion-deleguee/versement/nouveau', methods=['GET', 'POST'])
def versement_gestionnaire_nouveau():
    """Documentation retirée de la version publique."""
    biens_del = _biens_deleguees()
    locataires = get_locataires()

    gestionnaires_actifs = get_gestionnaires(actifs_seulement=True)

    if request.method == 'POST':
        id_bien = request.form.get('id_bien', '').strip()

        id_gestionnaire = request.form.get('id_gestionnaire', '').strip() or None
        ids_biens_autorises = _id_biens_deleguees_scope()
        if not id_bien or id_bien not in ids_biens_autorises:
            flash("Versement refusé : le bien doit être en gestion déléguée et dans votre scope actif.", 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='creation', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   gestionnaires=gestionnaires_actifs)
        if not id_gestionnaire:
            flash("Versement refusé : le gestionnaire est obligatoire.", 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='creation', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   gestionnaires=gestionnaires_actifs)
        gest_row = get_gestionnaire(id_gestionnaire)
        if not gest_row:
            flash("Versement refusé : gestionnaire introuvable.", 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='creation', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   gestionnaires=gestionnaires_actifs)

        try:
            verifier_date_versement(request.form.get('date_versement', '').strip())
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='creation', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   gestionnaires=gestionnaires_actifs)

        if not _gestionnaire_actif_rattache_au_bien(
                id_gestionnaire, id_bien,
                a_la_date=request.form.get('date_versement', '').strip(),
                pas_termine_au=date.today().isoformat()):
            flash("Versement refusé : ce gestionnaire actif n'est pas rattaché au bien sélectionné.", 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='creation', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   gestionnaires=gestionnaires_actifs)
        gestionnaire_nom_auto = gest_row['nom']

        data = {
            'id_bien':                  id_bien,
            'id_locataire':             request.form.get('id_locataire', '').strip() or None,
            'date_versement':           request.form.get('date_versement', '').strip(),
            'periode_debut':            request.form.get('periode_debut', '').strip(),
            'periode_fin':              request.form.get('periode_fin', '').strip(),
            'loyer_brut_encaisse':      euros_to_cents(request.form.get('loyer_brut_encaisse', 0)),
            'honoraires_gestionnaire':  euros_to_cents(request.form.get('honoraires_gestionnaire', 0)),
            'autres_retenues':          euros_to_cents(request.form.get('autres_retenues', 0)),
            'montant_net_recu':         euros_to_cents(request.form.get('montant_net_recu', 0)),
            'gestionnaire_nom':         gestionnaire_nom_auto,
            'id_gestionnaire':          id_gestionnaire,
            'notes':                    request.form.get('notes', '').strip(),
            'motif_ecart':              request.form.get('motif_ecart', '').strip(),
        }

        ecart_info = calculer_ecart_versement(data)
        if ecart_info['motif_requis']:
            ecart_euros = abs(ecart_info['ecart']) / 100
            flash(
                f"L'écart de {ecart_euros:.2f} € (brut − honoraires − retenues = "
                f"{ecart_info['attendu'] / 100:.2f} €, net reçu = "
                f"{ecart_info['net'] / 100:.2f} €) doit être expliqué ou corrigé "
                f"avant enregistrement. Renseignez le motif de l'écart ou corrigez "
                f"les montants.",
                'danger',
            )
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='creation', biens=biens_del,
                                   locataires=locataires, form=data,
                                   gestionnaires=gestionnaires_actifs)

        try:
            try:
                id_versement = insert_versement_gestionnaire(data)
            except ValueError as exc:
                flash(message_pour_utilisateur(exc), 'danger')
                return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                       mode='creation', biens=biens_del,
                                       locataires=locataires, form=request.form,
                                       gestionnaires=gestionnaires_actifs)

            if ecart_info['en_ecart']:
                flash(
                    "Attention : loyer brut − honoraires − retenues ≠ montant net reçu.",
                    'warning',
                )

            fichier = request.files.get('pdf_cr')
            if fichier and fichier.filename:
                try:
                    nom_affiche, chemin = save_uploaded_file(
                        fichier, 'versements_gestionnaire', id_versement
                    )
                except RefusMetier as refus_fichier:

                    delete_versement_gestionnaire(id_versement)
                    flash(message_pour_utilisateur(refus_fichier), 'danger')
                    return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                           mode='creation', biens=biens_del,
                                           locataires=locataires, form=request.form,
                                           gestionnaires=gestionnaires_actifs)
                if not chemin:
                    raise RuntimeError('Pièce non enregistrée pour le versement')
                if chemin:
                    update_versement_gestionnaire(id_versement, {
                        **data,
                        'pdf_cr_chemin':       chemin,
                        'pdf_cr_nom_affiche':  nom_affiche or fichier.filename,
                    })

            flash("Versement gestionnaire enregistré.", 'success')
            return _retour_navigation(url_for('flux.quittances_liste'))
        except Exception as exc:
            logging.error('Résultat opération documentaire à vérifier : %s', exc, exc_info=True)
            flash_resultat_a_verifier()
            return render_operations('versement_gestionnaire_form.html', mode='creation', biens=biens_del, locataires=locataires, form=request.form, gestionnaires=gestionnaires_actifs,
                carte_etat_saisie='a_verifier', carte_verification_url=url_for('flux.quittances_liste'))

    return render_operations('versement_gestionnaire_form.html',
                           mode='creation', biens=biens_del,
                           locataires=locataires, form={},
                           gestionnaires=gestionnaires_actifs)

@bp.route('/gestion-deleguee/versement/<id_versement>/modifier', methods=['GET', 'POST'])
def versement_gestionnaire_modifier(id_versement):
    """Documentation retirée de la version publique."""
    versement = get_versement_by_id(id_versement)
    if not versement:
        abort(404)
    biens_del  = _biens_deleguees()
    locataires = get_locataires()

    gestionnaires_actifs = get_gestionnaires(actifs_seulement=True)

    if request.method == 'POST':
        id_bien = request.form.get('id_bien', '').strip()

        id_gestionnaire = request.form.get('id_gestionnaire', '').strip() or None
        ids_biens_autorises = _id_biens_deleguees_scope()
        if not id_bien or id_bien not in ids_biens_autorises:
            flash("Versement refusé : le bien doit être en gestion déléguée et dans votre scope actif.", 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='modification', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   id_versement=id_versement,
                                   gestionnaires=gestionnaires_actifs)
        if not id_gestionnaire:
            flash("Versement refusé : le gestionnaire est obligatoire.", 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='modification', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   id_versement=id_versement,
                                   gestionnaires=gestionnaires_actifs)
        gest_row = get_gestionnaire(id_gestionnaire)
        if not gest_row:
            flash("Versement refusé : gestionnaire introuvable.", 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='modification', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   id_versement=id_versement,
                                   gestionnaires=gestionnaires_actifs)

        try:
            verifier_date_versement(request.form.get('date_versement', '').strip())
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='modification', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   id_versement=id_versement,
                                   gestionnaires=gestionnaires_actifs)

        if not _gestionnaire_actif_rattache_au_bien(
                id_gestionnaire, id_bien,
                a_la_date=request.form.get('date_versement', '').strip()):
            flash("Versement refusé : ce gestionnaire n'était pas rattaché au bien à la date du versement.", 'danger')
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='modification', biens=biens_del,
                                   locataires=locataires, form=request.form,
                                   id_versement=id_versement,
                                   gestionnaires=gestionnaires_actifs)
        gestionnaire_nom_auto = gest_row['nom']
        data = {
            'id_bien':                  id_bien,
            'id_locataire':             request.form.get('id_locataire', '').strip() or None,
            'date_versement':           request.form.get('date_versement', '').strip(),
            'periode_debut':            request.form.get('periode_debut', '').strip(),
            'periode_fin':              request.form.get('periode_fin', '').strip(),
            'loyer_brut_encaisse':      euros_to_cents(request.form.get('loyer_brut_encaisse', 0)),
            'honoraires_gestionnaire':  euros_to_cents(request.form.get('honoraires_gestionnaire', 0)),
            'autres_retenues':          euros_to_cents(request.form.get('autres_retenues', 0)),
            'montant_net_recu':         euros_to_cents(request.form.get('montant_net_recu', 0)),
            'gestionnaire_nom':         gestionnaire_nom_auto,
            'id_gestionnaire':          id_gestionnaire,
            'notes':                    request.form.get('notes', '').strip(),
            'motif_ecart':              request.form.get('motif_ecart', '').strip(),

            'pdf_cr_chemin':            versement.get('pdf_cr_chemin', ''),
            'pdf_cr_nom_affiche':       versement.get('pdf_cr_nom_affiche', ''),
        }

        ecart_info = calculer_ecart_versement(data)
        if ecart_info['motif_requis']:
            ecart_euros = abs(ecart_info['ecart']) / 100
            flash(
                f"L'écart de {ecart_euros:.2f} € (brut − honoraires − retenues = "
                f"{ecart_info['attendu'] / 100:.2f} €, net reçu = "
                f"{ecart_info['net'] / 100:.2f} €) doit être expliqué ou corrigé "
                f"avant enregistrement. Renseignez le motif de l'écart ou corrigez "
                f"les montants.",
                'danger',
            )
            return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                   mode='modification', biens=biens_del,
                                   locataires=locataires, form=data,
                                   id_versement=id_versement,
                                   gestionnaires=gestionnaires_actifs)

        try:

            fichier = request.files.get('pdf_cr')
            if fichier and fichier.filename:
                try:
                    nom_affiche, chemin = save_uploaded_file(
                        fichier, 'versements_gestionnaire', id_versement
                    )
                except RefusMetier as refus_fichier:

                    flash(message_pour_utilisateur(refus_fichier), 'danger')
                    return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                           mode='modification', biens=biens_del,
                                           locataires=locataires, form=request.form,
                                           id_versement=id_versement,
                                           gestionnaires=gestionnaires_actifs)
                if not chemin:
                    raise RuntimeError('Pièce non enregistrée pour le versement')
                if chemin:
                    data['pdf_cr_chemin']      = chemin
                    data['pdf_cr_nom_affiche'] = nom_affiche or fichier.filename

            try:
                update_versement_gestionnaire(id_versement, data)
            except ValueError as exc:
                if fichier and fichier.filename:
                    raise
                flash(message_pour_utilisateur(exc), 'danger')
                return render_operations('versement_gestionnaire_form.html', carte_etat_saisie='refus',
                                       mode='modification', biens=biens_del,
                                       locataires=locataires, form=data,
                                       id_versement=id_versement,
                                       gestionnaires=gestionnaires_actifs)

            if ecart_info['en_ecart']:
                flash(
                    "Attention : loyer brut − honoraires − retenues ≠ montant net reçu.",
                    'warning',
                )

            flash("Versement mis à jour.", 'success')
            return _retour_navigation(url_for('flux.quittances_liste'))
        except Exception as exc:
            logging.error('Résultat opération documentaire à vérifier : %s', exc, exc_info=True)
            flash_resultat_a_verifier()
            return render_operations('versement_gestionnaire_form.html', mode='modification', biens=biens_del, locataires=locataires, form=request.form, id_versement=id_versement, gestionnaires=gestionnaires_actifs,
                carte_etat_saisie='a_verifier', carte_verification_url=url_for('flux.quittances_liste'))

    return render_operations('versement_gestionnaire_form.html',
                           mode='modification', biens=biens_del,
                           locataires=locataires, form=versement,
                           id_versement=id_versement,
                           gestionnaires=gestionnaires_actifs)

@bp.route('/gestion-deleguee/versement/<id_versement>/supprimer', methods=['POST'])
def versement_gestionnaire_supprimer(id_versement):
    """Documentation retirée de la version publique."""
    versement = get_versement_by_id(id_versement)
    if not versement:
        abort(404)
    delete_versement_gestionnaire(id_versement)
    flash("Versement supprimé.", 'success')
    return redirect(url_for('flux.quittances_liste'))

@bp.route('/quittances/importer', methods=['GET', 'POST'])
def quittance_importee_form():
    """Documentation retirée de la version publique."""
    biens_del  = _biens_deleguees()
    locataires = get_locataires()
    gestionnaires_actifs = get_gestionnaires(actifs_seulement=True)
    syndics_actifs = get_syndics(actifs_seulement=True)

    if request.method == 'POST':
        id_bien = request.form.get('id_bien', '').strip()
        ids_biens_autorises = _id_biens_deleguees_scope()
        if not id_bien:
            flash("Le bien est obligatoire.", 'danger')
            return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                   biens=biens_del, locataires=locataires,
                                   gestionnaires_actifs=gestionnaires_actifs,
                                   syndics_actifs=syndics_actifs,
                                   form=request.form)
        if id_bien not in ids_biens_autorises:
            flash("Quittance refusée : le bien doit être en gestion déléguée et dans votre scope actif.", 'danger')
            return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                   biens=biens_del, locataires=locataires,
                                   gestionnaires_actifs=gestionnaires_actifs,
                                   syndics_actifs=syndics_actifs,
                                   form=request.form)

        fichier = request.files.get('fichier_pdf')
        if not fichier or not fichier.filename:
            flash("Le fichier PDF est obligatoire.", 'danger')
            return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                   biens=biens_del, locataires=locataires,
                                   gestionnaires_actifs=gestionnaires_actifs,
                                   syndics_actifs=syndics_actifs,
                                   form=request.form)

        type_emetteur = request.form.get('type_emetteur', 'autre').strip()
        id_emetteur_gestionnaire = None
        id_emetteur_syndic = None
        emetteur = request.form.get('emetteur', '').strip()

        if type_emetteur == 'gestionnaire':
            id_emetteur_gestionnaire = request.form.get('id_emetteur_gestionnaire', '').strip() or None
            if not id_emetteur_gestionnaire:
                flash("Quittance refusée : sélectionnez un gestionnaire émetteur.", 'danger')
                return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                       biens=biens_del, locataires=locataires,
                                       gestionnaires_actifs=gestionnaires_actifs,
                                       syndics_actifs=syndics_actifs,
                                       form=request.form)
            gest = get_gestionnaire(id_emetteur_gestionnaire)
            if not gest:
                flash("Quittance refusée : gestionnaire émetteur introuvable.", 'danger')
                return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                       biens=biens_del, locataires=locataires,
                                       gestionnaires_actifs=gestionnaires_actifs,
                                       syndics_actifs=syndics_actifs,
                                       form=request.form)
            if not _gestionnaire_actif_rattache_au_bien(id_emetteur_gestionnaire, id_bien):
                flash("Quittance refusée : le gestionnaire émetteur n'est pas rattaché au bien.", 'danger')
                return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                       biens=biens_del, locataires=locataires,
                                       gestionnaires_actifs=gestionnaires_actifs,
                                       syndics_actifs=syndics_actifs,
                                       form=request.form)
            emetteur = gest['nom']
        elif type_emetteur == 'syndic':
            id_emetteur_syndic = request.form.get('id_emetteur_syndic', '').strip() or None
            if not id_emetteur_syndic:
                flash("Quittance refusée : sélectionnez un syndic émetteur.", 'danger')
                return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                       biens=biens_del, locataires=locataires,
                                       gestionnaires_actifs=gestionnaires_actifs,
                                       syndics_actifs=syndics_actifs,
                                       form=request.form)
            syn = get_syndic(id_emetteur_syndic)
            if not syn:
                flash("Quittance refusée : syndic émetteur introuvable.", 'danger')
                return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                       biens=biens_del, locataires=locataires,
                                       gestionnaires_actifs=gestionnaires_actifs,
                                       syndics_actifs=syndics_actifs,
                                       form=request.form)
            if not _syndic_actif_rattache_au_bien(id_emetteur_syndic, id_bien):
                flash("Quittance refusée : le syndic émetteur n'est pas rattaché au bien.", 'danger')
                return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                       biens=biens_del, locataires=locataires,
                                       gestionnaires_actifs=gestionnaires_actifs,
                                       syndics_actifs=syndics_actifs,
                                       form=request.form)
            emetteur = syn['nom']

        data = {
            'id_bien':                    id_bien,
            'id_locataire':               request.form.get('id_locataire', '').strip() or None,
            'mois_couvert':               request.form.get('mois_couvert', '').strip(),
            'emetteur':                   emetteur,
            'numero_externe':             request.form.get('numero_externe', '').strip(),
            'montant_total':              euros_to_cents(request.form.get('montant_total', 0)),
            'notes':                      request.form.get('notes', '').strip(),
            'id_emetteur_gestionnaire':   id_emetteur_gestionnaire,
            'id_emetteur_syndic':         id_emetteur_syndic,
        }

        if not data['montant_total']:
            flash(
                "Le montant n'a pas été renseigné — la quittance sera comptée sans "
                "valeur dans la synthèse annuelle.",
                'warning',
            )

        try:
            try:
                id_quittance = insert_quittance_importee(data)
            except ValueError as exc:
                flash(message_pour_utilisateur(exc), 'danger')
                return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                       biens=biens_del, locataires=locataires,
                                       gestionnaires_actifs=gestionnaires_actifs,
                                       syndics_actifs=syndics_actifs,
                                       form=request.form)

            try:
                nom_affiche, chemin = save_uploaded_file(
                    fichier, 'quittances_importees', id_quittance
                )
            except RefusMetier as refus_fichier:

                delete_quittance_importee(id_quittance)
                flash(message_pour_utilisateur(refus_fichier), 'danger')
                return render_operations('quittance_importee_form.html', carte_etat_saisie='refus',
                                       biens=biens_del, locataires=locataires,
                                       gestionnaires_actifs=gestionnaires_actifs,
                                       syndics_actifs=syndics_actifs,
                                       form=request.form)
            if not chemin:
                raise RuntimeError('Pièce non enregistrée après création de la quittance')
            if chemin:
                from db.gestion_deleguee import update_quittance_importee
                update_quittance_importee(id_quittance, {
                    **data,
                    'fichier_pdf_chemin':      chemin,
                    'fichier_pdf_nom_affiche': nom_affiche or fichier.filename,
                })

            flash("Quittance importee avec succes.", 'success')
            return _retour_navigation(url_for('flux.quittances_liste'))
        except Exception as exc:
            logging.error('Résultat opération documentaire à vérifier : %s', exc, exc_info=True)
            flash_resultat_a_verifier()
            return render_operations('quittance_importee_form.html', biens=biens_del, locataires=locataires, form=request.form, gestionnaires_actifs=gestionnaires_actifs, syndics_actifs=syndics_actifs,
                carte_etat_saisie='a_verifier', carte_verification_url=url_for('flux.quittances_liste'))

    return render_operations('quittance_importee_form.html',
                           biens=biens_del, locataires=locataires,
                           gestionnaires_actifs=gestionnaires_actifs,
                           syndics_actifs=syndics_actifs,
                           form={})

@bp.route('/quittances-importees/<id_quittance>/supprimer', methods=['POST'])
def quittance_importee_supprimer(id_quittance):
    """Documentation retirée de la version publique."""
    qi = get_quittance_importee_by_id(id_quittance)
    if not qi:
        abort(404)
    delete_quittance_importee(id_quittance)
    flash("Quittance importée supprimée.", 'success')
    return redirect(url_for('flux.quittances_liste'))

@bp.route('/quittances-importees/<id_quittance>/fichier')
def quittance_importee_fichier(id_quittance):
    """Documentation retirée de la version publique."""
    from db.core import UPLOAD_DIR
    qi = get_quittance_importee_by_id(id_quittance)
    if not qi or not qi.get('fichier_pdf_chemin'):
        abort(404)

    chemin_abs = chemin_fichier_servable(qi['fichier_pdf_chemin'], UPLOAD_DIR)
    if not chemin_abs:
        abort(404)
    return send_file(
        chemin_abs,
        mimetype='application/pdf',
        as_attachment=False,
        download_name=qi.get('fichier_pdf_nom_affiche') or 'quittance.pdf',
    )

@bp.route('/gestion-deleguee')
def gestion_deleguee_synthese():
    """Documentation retirée de la version publique."""
    from services.gestion_deleguee_synthese import (
        construire_synthese_annuelle,
        calculer_alertes_gestion_deleguee,
    )

    annee_str = request.args.get('annee')
    annee = date.today().year
    if annee_str is not None:
        try:
            annee_saisie = int(annee_str)
        except ValueError:
            annee_saisie = None
        if annee_saisie is not None and 1990 <= annee_saisie <= 2099:
            annee = annee_saisie
        else:
            flash("Année invalide. Saisissez une valeur entre 1990 et 2099.", 'warning')

    id_societe = session.get('id_societe') or None

    synthese = construire_synthese_annuelle(annee, id_societe=id_societe)
    alertes = calculer_alertes_gestion_deleguee(id_societe=id_societe)

    annees_versements = fetchall(
        "SELECT DISTINCT substr(date_versement, 1, 4) AS a "
        "FROM versements_gestionnaire WHERE date_versement >= ? "
        "ORDER BY a DESC",
        (date_plancher(),),
    )

    annees_set = {int(r['a']) for r in annees_versements
                  if re.fullmatch(r'[0-9]{4}', r.get('a') or '')}
    annees_set.update({date.today().year - 1, date.today().year, date.today().year + 1})
    annees_disponibles = sorted(annees_set, reverse=True)

    return render_operations(
        'gestion_deleguee_synthese.html',
        annee=annee,
        annees_disponibles=annees_disponibles,
        synthese=synthese,
        alertes=alertes,
    )

@bp.route('/flux/generer', methods=['GET', 'POST'])
def flux_generer():
    mois = request.args.get('mois') or request.form.get('mois') or date.today().strftime('%Y-%m')
    today_mois = date.today().strftime('%Y-%m')
    if not re.match(r'^\d{4}-\d{2}$', mois):
        flash(f"Format de mois invalide : {mois}.", 'danger')
        mois = today_mois
    if mois < mois_plancher():
        flash(f"La génération mensuelle n'est pas disponible avant janvier {annee_plancher()}.", 'danger')
        if request.method == 'POST':
            return redirect(destination_navigation(url_for('flux.flux_liste', mois_debut=mois, mois_fin=mois)))
        return render_operations('flux_generer.html', mois=mois, preview=[],
                               today_mois=today_mois)
    preview, nb_bail_expire_preview = preview_flux_mensuels(mois)
    if request.method == 'POST':

        bilan = {}
        nb_crees, nb_existants, nb_bail_expire, ignores, annules, avant_reprise = generer_flux_mensuels(
            mois, avec_detail=True, avec_annules=True, avec_avant_reprise=True, bilan=bilan)
        flash(f'{nb_crees} flux créé(s) pour {mois}. {nb_existants} déjà existant(s) ignoré(s).', 'success')
        _annoncer_bail_du_mois(bilan)

        if avant_reprise:
            noms_reprise = ', '.join(r['identite_complete'] for r in avant_reprise)
            flash(f"{len(avant_reprise)} locataire(s) : mois antérieur à leur point de reprise ({noms_reprise}). "
                  "Rien n'est créé : le passé de ces locataires est figé par les documents de la direction. "
                  "Pour saisir ce mois quand même, utilisez la saisie manuelle d'un loyer ; pour que le logiciel "
                  "le calcule, reculez le point de reprise dans la fiche du locataire.", 'warning')

        if annules:
            flash(_message_loyers_annules(mois, [a['identite_complete'] for a in annules]), 'warning')

        if nb_bail_expire:
            flash(f'{nb_bail_expire} locataire(s) exclu(s) — bail expiré.', 'warning')

        from db.loyers import preavis_non_appeles
        preavis = preavis_non_appeles(mois)
        if preavis:
            flash(preavis['phrase'], 'warning')
        if ignores:
            noms = ', '.join(i.get('identite_complete') or i['id_locataire'] for i in ignores)
            identifiants = ', '.join(i['id_transaction'] for i in ignores if i.get('id_transaction'))

            flash(Markup("{n} locataire(s) ignoré(s) ({noms}) : l'identifiant {ids} est déjà pris par un autre loyer. "
                         "Ouvrez ce loyer dans la liste des flux et corrigez son locataire ou son mois avec "
                         "« Modifier » (s'il est annulé, restaurez-le d'abord depuis {lien}), "
                         "puis relancez la génération.").format(
                n=len(ignores), noms=noms, ids=identifiants or '—', lien=_lien_archives_loyers()),
                  'warning')
        return redirect(destination_navigation(url_for('flux.flux_liste', mois_debut=mois, mois_fin=mois)))

    if nb_bail_expire_preview:
        flash(f'{nb_bail_expire_preview} locataire(s) exclu(s) de l\'aperçu — bail expiré.', 'warning')
    from db.loyers import preavis_non_appeles, preview_flux_exclus
    return render_operations('flux_generer.html', mois=mois, preview=preview, exclus=preview_flux_exclus(mois),
                           preavis=preavis_non_appeles(mois), today_mois=today_mois)

