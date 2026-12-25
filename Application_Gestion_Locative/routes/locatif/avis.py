"""Documentation retirée de la version publique."""
import io
import re
import smtplib
import logging
from contextlib import nullcontext
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import date

from flask import render_template, request, redirect, url_for, flash, abort, send_file
from routes.locatif._vues_contextuelles import render_operations, perimetre_dossiers
from db.documents import enregistrer_document_genere, lire_copie_facture, phrase_refus_envoi_modele

from database import (
    get_locataires, get_locataire_pour_avis,
    get_parametres_smtp, get_modeles_email, rendre_template_email,
    enregistrer_action,
    ajouter_communication, get_avis_envoi_mois,
    get_montants_appel_locataire,
    get_flux_locataire_mois,
    calculer_solde_chaine_independant,
    mode_suivi_locatif_operationnel,
    impact_mode_suivi,
)
from helpers import generer_pdf_depuis_template, cents_to_euros, safe_int, adresse_des_documents
from db.point_de_reprise import reprise_bloquante, message_document, refus_document
from db.ventilation_loyers import remise_flux
from db.core import get_db_context
from db.avis_tva import refus_avis_sans_flux, signal_du_trimestre, tva_avis
from db.quittances_tva import TEXTE_COURRIEL_TVA_A_VENIR, document_porte_une_tva, refus_envoi_document
from db.quittances_tva import page_document_bloque
from db.avis_facture import avis_tient_lieu_de_facture
from db.avis_mentions import marque_non_facture, mentions_facture, mois_partiel, refus_mentions
from db.loyers import date_saisie_affichee, montants_appel_du_mois, phrase_jours_du_mois
from db.factures_loyer import (RAISON_LOYER_NON_GENERE, RAISON_MOIS_PARTIEL, RAISON_PAS_LOCAL_COMMERCIAL, RAISON_REGLAGE_NON,
                               RAISON_REMBOURSEMENT_CHARGES, RAISON_SANS_TVA, RAISON_TVA_DIFFERENTE, TEXTE_DATE_REMISE_MANQUANTE,
                               TEXTE_REFUS_EMISSION, TEXTE_REIMPRESSION, RefusFacture,
                               emettre_facture, facture_de_la_periode, numero_affiche_facture, numero_suivant,
                               premiere_facture_du_locataire, refus_deja_facture, refus_reedition)
from db.factures_reprise import (ETAT_OUI, attente_de_la_societe, confirmer_factures_remises, lever_attente,
                                question_attente, texte_attente)
from db.avis_periodicite import (TEXTE_AVIS_DU_TRIMESTRE, avis_du_trimestre, avis_propose, bail_soumis_tva, libelle_trimestre,
                                 lien_avis_du_trimestre, trimestre_du_mois)
from markupsafe import escape
from routes.locatif._vues_contextuelles import flash_refus_document
from services.refus_metier import RefusMetier, message_pour_utilisateur
from . import bp

@bp.app_template_global()
def bloc_paye_par_le_locataire(id_locataire, mois=None, annee=None, trimestre=None):
    """Documentation retirée de la version publique."""
    from db.paye_par_locataire import bloc_du_document
    return bloc_du_document(id_locataire, mois, annee, trimestre)

class AvisAvantReprise(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, mois_reprise):
        super().__init__(message_document(mois_reprise))
        self.mois_reprise = mois_reprise

def _centimes(value):
    """Documentation retirée de la version publique."""
    try:
        return int(round(float(value or 0)))
    except (TypeError, ValueError):
        return 0

def _mois_canonique(mois):
    """Documentation retirée de la version publique."""
    m = re.match(r'^(\d{4})-(\d{1,2})$', str(mois or '').strip())
    if not m:
        return None
    return f"{m.group(1)}-{int(m.group(2)):02d}"

def _refus_avis_trimestriel(loc, id_locataire, mois):
    """Documentation retirée de la version publique."""
    periode = _mois_canonique(mois)
    if periode is None or trimestre_du_mois(periode) is None:
        return None
    with get_db_context() as conn:
        if not avis_du_trimestre(conn, id_locataire):
            return None
        if facture_de_la_periode(conn, loc.get('id_societe'), id_locataire, periode) is not None:
            return None
    return TEXTE_AVIS_DU_TRIMESTRE.format(trimestre=libelle_trimestre(periode)), lien_avis_du_trimestre(id_locataire, periode)

from db.quittances_presentation import MESSAGE_DOCUMENT_TAUX_INVALIDE, taux_tva_bien_valide  # noqa: E402

class AvisTauxTvaInvalide(AvisAvantReprise):
    """Documentation retirée de la version publique."""
    def __init__(self):
        super(AvisAvantReprise, self).__init__(MESSAGE_DOCUMENT_TAUX_INVALIDE)
        self.mois_reprise = 'taux_tva_invalide'

def _refus_mois_non_appele(loc, mois, appel):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import mois_en_lettres
    debut = f"Pas d'avis pour {mois_en_lettres(mois)} :"
    if loc.get('archive'):
        return f"{debut} le dossier de ce locataire est archivé. Restaurez-le depuis les Archives s'il doit encore un loyer."
    if appel['raison'] is None:
        return None
    jour = date_saisie_affichee(appel['date'])
    if appel['raison'] == 'avant_entree':
        return f"{debut} le bail commence le {jour}."
    cause = {'sortie': 'le locataire est sorti le', 'conge_locataire': "le préavis s'est terminé le"}.get(
        appel['cause'], 'le bail a pris fin le')
    return f"{debut} {cause} {jour}."

def _lecture(conn):
    """Documentation retirée de la version publique."""
    return get_db_context() if conn is None else nullcontext(conn)

def _calculer_montants_avis(loc, mois=None, conn=None):
    """Documentation retirée de la version publique."""
    mois = _mois_canonique(mois)
    flux_mois = get_flux_locataire_mois(loc.get('id_locataire'), mois) if mois else None
    arriere = calculer_solde_chaine_independant(
        loc.get('id_locataire'), avant_mois=mois) if mois else None
    if arriere is None and mois and loc.get('id_locataire'):
        reprise = reprise_bloquante(loc['id_locataire'], mois)
        if reprise:
            raise AvisAvantReprise(reprise)
    refus_appel = None
    if flux_mois:
        loyer = _centimes(flux_mois.get('loyer_hc_appele'))
        charges = _centimes(flux_mois.get('charges_appelees'))
        report = arriere if arriere is not None else _centimes(
            flux_mois.get('report_mois_precedent'))
        encaisse = _centimes(flux_mois.get('total_encaisse_reel'))
    else:
        fiche, refus_bail = loc, None
        if mois and loc.get('id_locataire'):
            from db.loyer_du_bail import fiche_pour_mois
            try:
                with _lecture(conn) as lecture:
                    fiche = fiche_pour_mois(lecture, loc, mois)
            except RefusMetier as refus:
                refus_bail = message_pour_utilisateur(refus)
        if refus_bail:

            refus_appel = _refus_mois_non_appele(loc, mois, None) if loc.get('archive') else refus_bail
            loyer, charges = 0, 0
        else:
            appel = montants_appel_du_mois(fiche, mois) if mois else None

            refus_appel = _refus_mois_non_appele(loc, mois, appel) if mois else None
            if appel and appel['raison'] is None:
                loyer, charges = appel['loyer'], appel['charges']
            else:
                loyer, charges = get_montants_appel_locataire(fiche)
        loyer = _centimes(loyer)
        charges = _centimes(charges)
        report = arriere if arriere is not None else _centimes(
            loc.get('solde_report') or 0)
        encaisse = 0

    tva = {}
    refus_sans_flux = None
    if loc.get('id_locataire'):
        with _lecture(conn) as lecture:
            tva = tva_avis(lecture, loc['id_locataire'], (flux_mois or {}).get('id_transaction'))
            if mois and not flux_mois:
                refus_sans_flux = refus_avis_sans_flux(lecture, loc['id_locataire'], mois)
    if tva.get('taux_invalide'):
        raise AvisTauxTvaInvalide()
    doc_tva = tva.get('doc_tva')
    if doc_tva and doc_tva['affichee']:
        echeance = tva['echeance']
        loyer_ht, tva_centimes, loyer_ttc = echeance.base_ht, echeance.tva, echeance.loyer_ttc
        taux_pdm, nature_tva = echeance.taux_pdm, echeance.nature
    else:
        loyer_ht, tva_centimes, loyer_ttc = None, None, loyer
        taux_pdm, nature_tva = None, None

    remise = remise_flux(flux_mois) if flux_mois else 0
    if doc_tva and doc_tva['affichee']:

        total_brut = echeance.total
        charges_hors_base, charges_dans_base = echeance.charges_hors_base, echeance.charges_dans_base
    else:
        total_brut = loyer_ttc + charges - remise
        charges_hors_base, charges_dans_base = charges, 0
    from db.frais_avances import frais_du_document
    frais = frais_du_document(loc.get('id_locataire'), mois)
    total = max(0, total_brut + report - encaisse + (frais['restant'] if frais else 0))

    if report < 0:
        report_type = 'credit'
        report_libelle = 'Trop-perçu déduit'
    elif report > 0:
        report_type = 'arriere'
        report_libelle = 'Arriéré ajouté'
    else:
        report_type = 'none'
        report_libelle = 'Aucun report'

    return {
        'loyer': loyer,
        'charges': charges,
        'charges_hors_base': charges_hors_base,
        'charges_dans_base': charges_dans_base,
        'tva_centimes': tva_centimes,
        'loyer_ttc': loyer_ttc,
        'remise': remise,
        'total_brut': total_brut,
        'report': report,
        'report_abs': abs(report),
        'report_type': report_type,
        'report_libelle': report_libelle,
        'encaisse': encaisse,
        'total': total,
        **({'frais': frais} if frais else {}),
        'loyer_ht': loyer_ht,
        'taux_pdm': taux_pdm,
        'nature_tva': nature_tva,
        'doc_tva': doc_tva,
        'refus': (refus_sans_flux if refus_sans_flux is not None else tva.get('refus')) or refus_appel,
        'confrontation': tva.get('confrontation'),
        'ids_flux': [flux_mois['id_transaction']] if flux_mois and flux_mois.get('id_transaction') else [],
    }

TEXTE_AVIS_SANS_JOUR_LIMITE = "Le bail ne porte pas de jour limite de paiement : renseignez-le dans la fiche du bail."

def _calculer_date_limite(mois, *, jour):
    """Documentation retirée de la version publique."""
    if isinstance(jour, bool) or not isinstance(jour, int) or not 1 <= jour <= 28:
        return None
    try:
        from datetime import date as _date
        y_int, m_int = (int(p) for p in mois.split('-')[:2])
        return _date(y_int, m_int, jour).strftime('%d/%m/%Y')
    except (ValueError, IndexError, AttributeError):
        return None

def _avis_autorise_pour_mode(loc):
    return mode_suivi_locatif_operationnel((loc or {}).get('mode_suivi'))

def _labels_modes_locatifs():
    return [
        impact_mode_suivi('suivi_complet')['label'],
        impact_mode_suivi('suivi_locatif_limite')['label'],
    ]

def envoyer_avis_email(id_locataire, mois, force=False):
    """Documentation retirée de la version publique."""
    smtp = get_parametres_smtp()
    if not smtp.get('smtp_host') or not smtp.get('smtp_user'):
        return {'ok': False, 'erreur': smtp.get('envoi_desactive_motif') or 'Configuration SMTP manquante (voir Paramètres)'}

    loc = get_locataire_pour_avis(id_locataire)
    if not loc:
        return {'ok': False, 'erreur': 'Locataire introuvable'}
    if not _avis_autorise_pour_mode(loc):
        return {'ok': False, 'erreur': "Avis d'échéance non disponible pour ce mode de suivi"}

    dest = (loc.get('email_contact') or '').strip()
    if not dest:
        return {'ok': False, 'erreur': "Pas d'adresse email pour ce locataire"}
    refus_t1 = _refus_avis_trimestriel(loc, id_locataire, mois)
    if refus_t1 is not None:
        return {'ok': False, 'erreur': refus_t1[0], 'ligne_retiree': refus_t1[0]}

    mois_noms = ['', 'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
                 'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre']
    try:
        y, m = mois.split('-')
        mois_label = f"{mois_noms[int(m)]} {y}"
    except (ValueError, IndexError):
        mois_label = mois

    try:
        montants = _calculer_montants_avis(loc, mois)
    except AvisAvantReprise as refus:
        return {'ok': False, 'erreur': message_pour_utilisateur(refus)}

    refus_tva = refus_envoi_document({'doc_tva': montants['doc_tva'], 'confrontation_tva': montants['confrontation']},
                                     loc.get('identite_complete', ''))
    if refus_tva is not None:
        return {'ok': False, 'erreur': refus_tva['message'], 'ligne_retiree': refus_tva['ligne_retiree']}
    if montants['refus'] and refus_tva is None:
        return {'ok': False, 'erreur': montants['refus'], 'ligne_retiree': montants['refus']}

    if document_porte_une_tva({'doc_tva': montants['doc_tva']}):
        return {'ok': False, 'erreur': TEXTE_COURRIEL_TVA_A_VENIR}
    loyer_hc = cents_to_euros(montants['loyer'])
    charges = cents_to_euros(montants['charges'])
    total_brut = cents_to_euros(montants['total_brut'])
    total = cents_to_euros(montants['total'])
    report = cents_to_euros(montants['report_abs'])
    deja_regle = cents_to_euros(montants['encaisse'])

    date_limite = _calculer_date_limite(mois, jour=loc.get('jour_limite_paiement'))
    if date_limite is None:
        return {'ok': False, 'erreur': TEXTE_AVIS_SANS_JOUR_LIMITE}

    contexte = {
        'civilite':    loc.get('civilite') or 'Madame, Monsieur',
        'nom':         loc.get('identite_complete', ''),
        'mois_label':  mois_label,
        'adresse':     loc.get('adresse_complete', ''),
        'loyer_hc':    f"{loyer_hc:.2f}",
        'charges':     f"{charges:.2f}",
        'total_brut':  f"{total_brut:.2f}",
        'report':      f"{report:.2f}",
        'report_type': montants['report_type'],
        'report_libelle': montants['report_libelle'],
        'deja_regle':  f"{deja_regle:.2f}",
        'total':       f"{total:.2f}",
        'date_limite': date_limite,
        'nom_societe': loc.get('nom_societe', ''),
    }
    rendu = rendre_template_email('avis_echeance', contexte)
    if rendu and rendu.get('erreur'):

        return {'ok': False, 'erreur': phrase_refus_envoi_modele(rendu), 'modele_refuse': rendu}
    if rendu:
        sujet = rendu['sujet']
        corps = rendu['corps']
    else:

        sujet = f"Avis d'échéance {mois_label} — {loc.get('adresse_complete', '')}"
        report_ligne = ''
        if montants['report_type'] == 'credit':
            report_ligne = f"  Trop-perçu déduit : -{report:.2f} €\n"
        elif montants['report_type'] == 'arriere':
            report_ligne = f"  Arriéré ajouté    : +{report:.2f} €\n"
        if montants['encaisse'] > 0:
            report_ligne += f"  Déjà réglé        : -{deja_regle:.2f} €\n"
        if montants.get('frais') and montants['frais']['restant']:
            report_ligne += f"  {montants['frais']['titre']} : +{cents_to_euros(montants['frais']['restant']):.2f} €\n"
        corps = (
            f"Bonjour {loc.get('identite_complete', '')},\n\n"
            f"Voici votre avis d'échéance pour {mois_label} :\n\n"
            f"  Loyer HC    : {loyer_hc:.2f} €\n"
            f"  Charges     : {charges:.2f} €\n"
            f"  Sous-total  : {total_brut:.2f} €\n"
            f"{report_ligne}"
            f"  Total à régler : {total:.2f} €\n\n"
            + (f"Date limite de paiement : {date_limite}\n\n" if date_limite else "")
            + f"Cordialement,\n{loc.get('nom_societe', '')}"
        )

    try:
        msg = MIMEMultipart()
        msg['From']    = smtp.get('smtp_from') or smtp['smtp_user']
        msg['To']      = dest
        msg['Subject'] = sujet
        msg.attach(MIMEText(corps, 'plain', 'utf-8'))

        with smtplib.SMTP(smtp['smtp_host'], int(smtp.get('smtp_port') or 587), timeout=15) as server:
            server.ehlo()
            if smtp.get('smtp_tls', '1') != '0':
                server.starttls()
            server.login(smtp['smtp_user'], smtp.get('smtp_password') or smtp.get('smtp_mdp', ''))
            server.sendmail(msg['From'], dest, msg.as_string())

        ajouter_communication(
            id_locataire=id_locataire,
            type_communication='Avis échéance email',
            objet=sujet,
            contenu=corps,
            destinataire=dest,
            envoye_par=msg['From'],
            date_communication=date.today().isoformat(),
            statut='Envoyé',
        )
        enregistrer_action('avis_email', 'locataire', id_locataire,
                           f"Avis d'échéance {mois_label} envoyé à {dest}")
        return {'ok': True, 'dest': dest}

    except smtplib.SMTPAuthenticationError:
        return {'ok': False, 'erreur': "Échec d'authentification SMTP — vérifiez les identifiants"}
    except smtplib.SMTPRecipientsRefused:
        return {'ok': False, 'erreur': f'Adresse refusée par le serveur : {dest}'}
    except smtplib.SMTPException:

        logging.exception("Envoi de l'avis d'échéance par courriel : erreur SMTP (locataire %s, mois %s)", id_locataire, mois)
        return {'ok': False, 'erreur': "Erreur SMTP : l'envoi n'est pas confirmé ; consultez le journal avant de renvoyer le courriel."}
    except Exception:
        logging.exception("Envoi de l'avis d'échéance par courriel : erreur inattendue (locataire %s, mois %s)", id_locataire, mois)
        return {'ok': False, 'erreur': "Erreur inattendue : l'envoi n'est pas confirmé ; consultez le journal avant de renvoyer le courriel."}

def _refuser_avis(id_locataire, refus, mois):
    """Documentation retirée de la version publique."""
    if isinstance(refus, AvisTauxTvaInvalide):
        flash(message_pour_utilisateur(refus), 'danger')
        return redirect(url_for('locatif.avis_liste', mois=mois))
    flash_refus_document(refus_document(id_locataire, [mois]), id_locataire)
    return redirect(url_for('locatif.avis_liste', mois=mois))

@bp.route('/avis/envoyer-mois', methods=['GET', 'POST'])
def avis_envoyer_mois():
    """Documentation retirée de la version publique."""
    mois = request.args.get('mois') or request.form.get('mois') or date.today().strftime('%Y-%m')
    smtp = get_parametres_smtp()
    smtp_ok = bool(smtp.get('smtp_host') and smtp.get('smtp_user'))

    candidates = []
    for row in get_avis_envoi_mois(mois):
        candidat = dict(row)
        refus_t1 = _refus_avis_trimestriel(get_locataire_pour_avis(candidat['id_locataire']) or {}, candidat['id_locataire'], mois)
        if refus_t1 is not None:

            candidat['refus_tva'] = refus_t1[0]
            candidat['refus_lien'] = refus_t1[1]
            candidates.append(candidat)
            continue
        try:
            montants = _calculer_montants_avis(candidat, mois)
        except AvisAvantReprise as refus:
            candidat['avant_reprise'] = refus.mois_reprise
            candidat['message_reprise'] = message_pour_utilisateur(refus)
            candidates.append(candidat)
            continue
        refus_tva = refus_envoi_document({'doc_tva': montants['doc_tva'], 'confrontation_tva': montants['confrontation']},
                                         candidat.get('identite_complete', ''))
        if refus_tva is not None:

            candidat['refus_tva'] = refus_tva['ligne_retiree']
            candidat['refus_lien'] = getattr(montants['refus'], 'lien', None)
            candidates.append(candidat)
            continue
        if montants['refus']:
            candidat['refus_tva'] = montants['refus']
            candidates.append(candidat)
            continue
        candidat['loyer_hc'] = montants['loyer']
        candidat['charges'] = montants['charges']
        candidat['total'] = montants['total']
        candidat['frais'] = montants.get('frais')
        candidates.append(candidat)

    resultats = []
    if request.method == 'POST':
        ids_selectionnes = request.form.getlist('ids')
        for id_loc in ids_selectionnes:
            res = envoyer_avis_email(id_loc, mois, force=True)
            loc = next((c for c in candidates if c['id_locataire'] == id_loc), {})
            resultats.append({
                'id': id_loc,
                'locataire': loc.get('identite_complete', id_loc),
                'email': loc.get('email_contact', ''),
                **res,
            })
        nb_ok  = sum(1 for r in resultats if r.get('ok'))
        nb_err = len(resultats) - nb_ok
        flash(f'{nb_ok} avis envoyé(s) avec succès. {nb_err} erreur(s).',
              'success' if not nb_err else 'warning')

    return render_operations('avis_envoyer_mois.html',
                           mois=mois, candidates=candidates,
                           smtp_ok=smtp_ok, resultats=resultats,
                           today_mois=date.today().strftime('%Y-%m'))

TEXTE_LISTE_AVIS_EMIS = "Avis du {trimestre} déjà émis, avec d'autres montants que ceux du jour : ouvrez-le."

def _montants_liste_trimestre(loc, mois, conn=None):
    """Documentation retirée de la version publique."""
    from db.quittances_tva import RefusAvecLien
    annee, trimestre = trimestre_du_mois(mois)
    suite = () if conn is None else (conn,)
    genre, valeur = _calculer_avis_trimestre(loc, annee, trimestre, *suite)
    facture, copie = _facture_et_copie(loc.get('id_societe'), loc['id_locataire'], f'{annee}-T{trimestre}', *suite)
    if facture is not None and (copie is not None if genre != 'ok'
                                else refus_reedition(facture, *_quatre_montants_trimestre(valeur)) is not None):
        return {'refus': TEXTE_LISTE_AVIS_EMIS.format(trimestre=libelle_trimestre(mois))}
    if genre == 'reprise':
        return {'avant_reprise': valeur['mois_reprise'], 'message': valeur['message']}
    if genre == 'avis':
        return {'avant_reprise': valeur[0].mois_reprise, 'message': message_pour_utilisateur(valeur[0])}
    if genre != 'ok':
        texte, lien = valeur[:2] if isinstance(valeur, tuple) else (valeur, None)
        return {'refus': RefusAvecLien(texte, lien) if lien else texte}
    premier, cases = valeur['premier'], valeur['cases']
    return {'loyer': sum(ligne['montant'] for ligne in valeur['lignes']), 'charges': valeur['charges'],
            'tva_centimes': valeur['tva'], 'remise': valeur['remise'], 'total_brut': cases['periode'],
            'report': premier['report'], 'report_abs': premier['report_abs'], 'report_type': premier['report_type'],
            'total': max(0, cases['net'])}

def _montants_liste_mois(loc, mois, conn=None):
    """Documentation retirée de la version publique."""
    montants = _calculer_montants_avis(loc, mois, *(() if conn is None else (conn,)))
    if montants['tva_centimes'] is None:
        return montants
    return {**montants, 'loyer': montants['loyer_ht'], 'charges': montants['charges_hors_base']}

@bp.route('/avis')
def avis_liste():
    mois = _mois_canonique(request.args.get('mois'))
    if mois is None or not '01' <= mois[5:] <= '12':
        mois = date.today().strftime('%Y-%m')
    locataires = []
    with get_db_context() as conn:
        for loc in get_locataires('Actif'):
            loc_detail = get_locataire_pour_avis(loc['id_locataire']) or loc
            if not _avis_autorise_pour_mode(loc_detail):
                continue
            loc_affiche = {**loc, **loc_detail}
            loc_affiche['avis_propose'] = avis_propose(bail_soumis_tva(conn, loc_affiche.get('id_bien_affecte')),
                                                       loc_affiche.get('periodicite_avis'), loc_affiche.get('periodicite_quittance'))
            try:
                montants_de = _montants_liste_trimestre if loc_affiche['avis_propose'] == 'trimestre' else _montants_liste_mois
                loc_affiche['avis_montants'] = montants_de(loc_affiche, mois, conn)
            except AvisAvantReprise as refus:
                loc_affiche['avis_montants'] = {'avant_reprise': refus.mois_reprise, 'message': message_pour_utilisateur(refus)}
            locataires.append(loc_affiche)
    ids_dossiers, chemin_dossiers, filtres_dossiers = perimetre_dossiers()
    if ids_dossiers is not None:
        locataires = [l for l in locataires if l['id_locataire'] in ids_dossiers]
    return render_operations('avis_liste.html', locataires=locataires,
                           chemin_dossiers=chemin_dossiers, filtres_dossiers=filtres_dossiers,
                           mois=mois, today_mois=date.today().strftime('%Y-%m'),
                           modes_suivi_locatifs_labels=_labels_modes_locatifs())

def _fin_bail_du_mois(loc, mois):
    """Documentation retirée de la version publique."""
    from db.loyer_du_bail import fiche_pour_mois
    try:
        with get_db_context() as conn:
            return fiche_pour_mois(conn, loc, mois).get('date_expiration_bail')
    except RefusMetier:
        return None

def _charges_taxees(mois_list, montants):
    """Documentation retirée de la version publique."""
    parts = [m['charges_dans_base'] for m in montants]
    if not any(parts):
        return None
    from db.quittances_presentation import libelles_charges_taxees, nom_du_mois
    libelles = libelles_charges_taxees(montants[0]['ids_flux'][0], mois_list)
    loyers = [m['loyer_ht'] - part for m, part in zip(montants, parts)]
    egales = len(set(parts)) == 1
    return {'libelle': libelles[any(m['charges_hors_base'] for m in montants)], 'total': sum(parts),
            'loyers': loyers, 'loyer_unitaire': loyers[0] if len(set(loyers)) == 1 else None,
            'unitaire': parts[0] if egales else None,
            'detail': [] if egales else [(nom_du_mois(mois), part) for mois, part in zip(mois_list, parts)]}

def _contexte_avis_commun(loc, id_locataire, mois, montants):
    """Documentation retirée de la version publique."""
    from db.champs_quittance import lire_champs_fiches_quittance
    from db.quittances_presentation import numero_affiche
    mois_c = _mois_canonique(mois) or mois
    brut, report, encaisse = montants['total_brut'], montants['report'], montants['encaisse']
    depot = None
    montant_depot = loc.get('depot_garantie')
    if montant_depot and montant_depot > 0:
        nb_mois = loc.get('nb_mois_dg')
        depot = {'montant': montant_depot, 'mois': nb_mois if nb_mois and nb_mois > 0 else None}
    from db.frais_avances import cases_avec_frais
    frais = montants.get('frais')
    return {
        'numero': numero_affiche(None, id_locataire, mois=mois_c, prefixe='A'),
        'cases': cases_avec_frais({'solde_anterieur': report, 'periode': brut, 'total': brut + report,
                                   'regle': encaisse, 'net': brut + report - encaisse}, frais),
        **({'frais': frais} if frais else {}),
        'remise': montants['remise'],
        'depot': depot,
        'fin_bail': _fin_bail_du_mois(loc, mois_c),
        'jours_periode': phrase_jours_du_mois(loc, mois_c, montants['loyer'], montants['charges']),
        'charges_taxees': _charges_taxees([mois_c], [montants]),
        'libelle_provisions': lire_champs_fiches_quittance(id_locataire)['libelle_provisions'],
    }

ETAT_EMIS, ETAT_COUVERT, ETAT_EMISSIBLE, ETAT_AUTRE = 'emis', 'couvert', 'emissible', 'autre'
TEXTE_LIEN_AVIS_EMIS = "Ouvrir l'avis émis"

def _quatre_montants_mois(montants):
    """Documentation retirée de la version publique."""
    return montants['loyer_ht'], montants['tva_centimes'], montants['loyer_ttc'], montants['charges_hors_base']

def _quatre_montants_trimestre(donnees):
    """Documentation retirée de la version publique."""
    return donnees['loyer_ht'], donnees['tva'], donnees['loyer_ttc'], donnees['charges']

def _texte_refus_emission(conn, id_societe, ids_flux, quatre, doc_tva, *, mensuel, loc, periode):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import mois_en_lettres
    from db.quittances_tva import RefusAvecLien
    raison = None
    if not avis_tient_lieu_de_facture(id_societe, conn):
        raison = RAISON_REGLAGE_NON
    elif mensuel and not ids_flux:
        raison = RAISON_LOYER_NON_GENERE
    elif not (doc_tva and doc_tva.get('affichee')):
        raison = RAISON_SANS_TVA
    elif not doc_tva.get('local_commercial'):
        raison = RAISON_PAS_LOCAL_COMMERCIAL
    elif any(m < 0 for m in quatre):
        raison = RAISON_REMBOURSEMENT_CHARGES
    else:
        premier_partiel = mois_partiel(loc, periode)
        if premier_partiel is not None:
            raison = RAISON_MOIS_PARTIEL.format(mois=mois_en_lettres(premier_partiel))
        elif doc_tva.get('mois_differents'):
            texte = TEXTE_REFUS_EMISSION.format(raison=RAISON_TVA_DIFFERENTE.format(
                mois=', '.join(mois_en_lettres(m) for m in doc_tva['mois_differents'])))
            return RefusAvecLien(texte, doc_tva.get('lien_geste'))

    return None if raison is None else TEXTE_REFUS_EMISSION.format(raison=raison)

def _etat_avis(loc, periode, ids_flux, quatre, doc_tva, *, mensuel):
    """Documentation retirée de la version publique."""
    id_societe, id_locataire = loc.get('id_societe'), loc.get('id_locataire')
    etat = {'etat': ETAT_AUTRE, 'facture': None, 'refus_montants': None, 'refus_emission': None}
    if not periode or not id_societe or not id_locataire:
        return etat
    with get_db_context() as conn:
        facture = facture_de_la_periode(conn, id_societe, id_locataire, periode)
        if facture is not None:
            return {'etat': ETAT_EMIS, 'facture': facture, 'refus_montants': refus_reedition(facture, *quatre), 'refus_emission': None}
        couvert = refus_deja_facture(conn, periode, ids_flux)
        if couvert is not None:
            etat.update(etat=ETAT_COUVERT, refus_emission=couvert[0],
                        lien_avis_emis=(_lien_avis_emis(id_locataire, couvert[1]['periode']), TEXTE_LIEN_AVIS_EMIS))
        else:
            refus = _texte_refus_emission(conn, id_societe, ids_flux, quatre, doc_tva, mensuel=mensuel, loc=loc, periode=periode)
            if refus is None:
                etat['etat'] = ETAT_EMISSIBLE
                attente = attente_de_la_societe(conn, id_societe)
                if attente is not None and attente['etat'] == ETAT_OUI:
                    etat['avis_remis'] = _avis_remis(numero_suivant(conn, id_societe), quatre)
                elif attente is not None:
                    etat['attente'] = (texte_attente(attente), question_attente(attente))
            else:
                etat['refus_emission'] = refus
    return etat

def _avis_remis(numero, quatre):
    """Documentation retirée de la version publique."""
    ht, tva, ttc, hors_base = quatre
    return {'numero': numero, 'numero_affiche': numero_affiche_facture(numero), 'ht': ht, 'tva': tva, 'ttc': ttc,
            'hors_base': hors_base, 'total': ttc + hors_base}

def _a_ranger(etat, id_locataire, periode):
    """Documentation retirée de la version publique."""
    return ('avis', id_locataire, periode) if etat['etat'] in (ETAT_AUTRE, ETAT_COUVERT) else None

def _etat_avis_trimestre(loc, annee, trimestre, donnees):
    return _etat_avis(loc, f'{annee}-T{trimestre}', donnees['ids_flux'], _quatre_montants_trimestre(donnees), donnees['doc_tva'],
                      mensuel=False)

def _appliquer_etat(contexte, etat):
    """Documentation retirée de la version publique."""
    contexte['etat_emission'] = etat['etat']
    contexte['facture_emise'] = etat['facture']
    contexte['refus_emission'] = etat.get('refus_emission')
    contexte['lien_avis_emis'] = etat.get('lien_avis_emis')
    contexte['attente_emission'] = etat.get('attente')
    contexte['avis_remis'] = etat.get('avis_remis')
    loc, doc_tva = contexte.get('loc') or {}, contexte.get('doc_tva')
    contexte['mentions_facture'] = mentions_facture(loc, doc_tva, etat['etat'], mois=contexte.get('mois'),
                                                    trimestre=contexte.get('trimestre'), loyer_ht=contexte.get('loyer_ht'))
    contexte['marque_non_facture'] = marque_non_facture(loc, doc_tva, etat['etat'])
    contexte['texte_reimpression'] = TEXTE_REIMPRESSION if etat['etat'] == ETAT_EMIS else ''
    contexte['copie_a_ranger'] = ''
    if etat['etat'] == ETAT_EMIS:
        contexte['numero'] = etat['facture']['numero_affiche']
        contexte['today'] = etat['facture']['date_affichee']

        contexte['copie_a_ranger'] = TEXTE_COPIE_A_RANGER.format(numero=etat['facture']['numero_affiche'],
                                                                 date=etat['facture']['date_affichee'])
        if doc_tva:
            contexte['doc_tva'] = {**doc_tva, 'pied': []}
    return contexte

TEXTE_COPIE_A_RANGER = ("La facture {numero} du {date} est émise, mais sa copie n'est pas rangée. Vérifiez l'adresse, les mentions, "
                        "le solde antérieur et le réglé ci-dessous : ce sont ceux d'aujourd'hui. Puis cliquez sur « Ranger la copie ».")
TEXTE_COPIE_RANGEE_PLUS_TARD = "Copie rangée le {date} : le solde antérieur et le réglé sont ceux de ce jour-là."
TEXTE_COPIE_MONTANTS_CHANGES = ("Les montants de l'échéance ont changé depuis l'émission. Voici la copie rangée de la facture ; "
                                "la correction par avoir viendra dans une prochaine version.")

TEXTE_MOTEUR_ABSENT = ("{geste} : le moteur qui fabrique les PDF ne répond pas. Relancez « 1 - Installer », puis recommencez.")
GESTE_EMETTRE_REFUSE = "Cet avis ne peut pas être émis"
GESTE_RANGER_REFUSE = "La copie ne peut pas être rangée"

def _facture_et_copie(id_societe, id_locataire, periode, conn=None):
    """Documentation retirée de la version publique."""
    if not periode:
        return None, None
    with _lecture(conn) as lecture:
        facture = facture_de_la_periode(lecture, id_societe, id_locataire, periode) if id_societe else None
        ailleurs = premiere_facture_du_locataire(lecture, id_locataire, periode) if facture is None else None
    if facture is None and ailleurs is None:
        return None, None
    copie = lire_copie_facture(id_locataire, periode)
    if facture is None and copie is None:
        return None, None
    return facture or ailleurs, copie

def _octets_de_la_facture(id_locataire, periode):
    """Documentation retirée de la version publique."""
    import pdf_service
    loc = get_locataire_pour_avis(id_locataire)
    if 'T' in periode:
        annee, trimestre = (int(morceau) for morceau in periode.split('-T'))
        genre, valeur = _calculer_avis_trimestre(loc, annee, trimestre)
        if genre != 'ok':
            raise RuntimeError(f"avis du trimestre {periode} refusé ({genre})")
        etat = _etat_avis_trimestre(loc, annee, trimestre, valeur)
        contexte = _contexte_avis_trimestre(loc, id_locataire, annee, trimestre, valeur)
    else:
        montants = _calculer_montants_avis(loc, periode)
        if montants['refus']:
            raise RuntimeError(f"avis du mois {periode} refusé")
        etat = _etat_avis(loc, periode, montants['ids_flux'], _quatre_montants_mois(montants), montants['doc_tva'], mensuel=True)
        contexte = _contexte_pdf_mois(loc, id_locataire, periode, montants)
    if etat['etat'] != ETAT_EMIS or etat['refus_montants']:
        raise RuntimeError(f"l'avis de la période {periode} n'est plus celui de la facture")
    contexte['mode_pdf'] = True
    return pdf_service.html_vers_pdf(render_template('avis_apercu.html', **_appliquer_etat(contexte, etat)))

def _ranger_la_copie(id_locataire, facture):
    """Documentation retirée de la version publique."""
    manque = 'copie non rangée'
    try:
        nom = f"Facture_{facture['numero_affiche']}_{facture['periode']}.pdf"
        rangement = (_octets_de_la_facture(id_locataire, facture['periode']), 'facture', id_locataire, facture['periode'], nom)
        resultat = enregistrer_document_genere(*rangement)
        if resultat['id_document'] is not None and resultat['erreur']:
            manque = 'copie rangée, mais absente de la fiche du bien'
            resultat = enregistrer_document_genere(*rangement)
        if resultat['id_document'] is not None and not resultat['erreur']:
            return
        logging.error("Facture %s : %s (%s)", facture['numero_affiche'], manque, resultat['erreur'])
    except Exception as exc:
        logging.error("Facture %s : copie non produite", facture['numero_affiche'], exc_info=exc)
    enregistrer_action('document_non_range', 'facture', facture['numero_affiche'],
                       f"Facture {facture['numero_affiche']} du {facture['date_affichee']} : {manque}",
                       id_societe=facture['id_societe'])

def _montants_changes_du_mois(loc, facture, mois):
    """Documentation retirée de la version publique."""
    if facture['id_societe'] != loc.get('id_societe'):
        return False
    try:
        montants = _calculer_montants_avis(loc, mois)
    except AvisAvantReprise:
        return False
    return not montants['refus'] and refus_reedition(facture, *_quatre_montants_mois(montants)) is not None

def _page_de_la_copie(facture, copie, adresse_pdf, montants_changes):
    """Documentation retirée de la version publique."""
    texte_rangee = ''
    if copie['date'] and copie['date'][:10] != facture['date_emission']:
        texte_rangee = TEXTE_COPIE_RANGEE_PLUS_TARD.format(
            date=f"{copie['date'][8:10]}/{copie['date'][5:7]}/{copie['date'][0:4]}")
    return render_template('avis_emis_copie.html', facture=facture, texte_rangee=texte_rangee,
                           texte_montants=TEXTE_COPIE_MONTANTS_CHANGES if montants_changes else '',
                           lien_telecharger=adresse_pdf(), lien_afficher=adresse_pdf(affichage=1))

def _servir_la_copie(copie, nom_fichier):
    """Documentation retirée de la version publique."""
    return send_file(io.BytesIO(copie['octets']), mimetype='application/pdf',
                     as_attachment=request.args.get('affichage') != '1', download_name=nom_fichier)

def _page_refus_emission(message, lien=None):
    """Documentation retirée de la version publique."""
    corps = f"<p>{escape(message)}</p>"
    if lien:
        corps += f'<p><a href="{escape(lien)}">{escape(TEXTE_LIEN_AVIS_EMIS)}</a></p>'
    return ("<!DOCTYPE html><html lang=\"fr\"><meta charset=\"utf-8\"><title>Document bloqué</title>"
            f"<body>{corps}</body></html>"), 409

def _lien_avis_emis(id_locataire, periode):
    """Documentation retirée de la version publique."""
    if re.fullmatch(r'\d{4}-\d{2}', periode):
        return url_for('locatif.avis_apercu', id_locataire=id_locataire, mois=periode)
    annee, rang = periode.split('-T')
    return url_for('locatif.avis_trimestre_apercu', id_locataire=id_locataire, annee=annee, trimestre=rang)

def _repondre_emission(loc, id_locataire, periode, ids_flux, quatre, doc_tva, vers, *, mensuel):
    """Documentation retirée de la version publique."""
    id_societe = loc.get('id_societe')
    with get_db_context() as conn:
        refus = _texte_refus_emission(conn, id_societe, ids_flux, quatre, doc_tva, mensuel=mensuel, loc=loc, periode=periode)
        deja = facture_de_la_periode(conn, id_societe, id_locataire, periode)
        couvert = refus_deja_facture(conn, periode, ids_flux) if deja is None else None
    if couvert is not None:
        return _page_refus_emission(couvert[0], _lien_avis_emis(id_locataire, couvert[1]['periode']))
    if refus and deja is not None:
        refus = refus_reedition(deja, *quatre)
    if refus and getattr(refus, 'lien', None):
        return page_document_bloque(refus), 409
    if refus:
        return _page_refus_emission(refus)
    manque = refus_mentions(loc)
    if manque:
        return page_document_bloque(manque[0], manque[1]), 409
    import pdf_service
    if not pdf_service.get_pdf_engine():
        return page_document_bloque(TEXTE_MOTEUR_ABSENT.format(geste=GESTE_EMETTRE_REFUSE if deja is None else GESTE_RANGER_REFUSE)), 409
    saisie = request.form.get('date_avis_remis', '').strip()
    montre = request.form.get('numero_montre', '').strip()
    try:
        date_avis_remis = date.fromisoformat(saisie) if saisie else None
    except ValueError:
        return _page_refus_emission(TEXTE_DATE_REMISE_MANQUANTE)
    try:
        facture, cree = emettre_facture(id_societe, id_locataire, periode, ids_flux, *quatre, date_avis_remis=date_avis_remis,
                                        numero_montre=safe_int(montre, None))
    except RefusFacture as refus_facture:
        citee = refus_facture.facture
        lien = _lien_avis_emis(id_locataire, citee['periode']) if citee is not None and citee['periode'] != periode else None
        return _page_refus_emission(message_pour_utilisateur(refus_facture), lien)
    if cree:
        enregistrer_action('emission_facture', 'facture', facture['numero_affiche'],
                           f"Avis émis : facture {facture['numero_affiche']} du {facture['date_affichee']}", id_societe=id_societe)
    _ranger_la_copie(id_locataire, facture)
    return redirect(vers, code=303)

@bp.route('/avis/<id_locataire>/factures-verifiees', methods=['POST'])
def avis_factures_verifiees(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire_pour_avis(id_locataire)
    if not loc or not loc.get('id_societe') or not _avis_autorise_pour_mode(loc): abort(404)
    journal = {'oui': "Après une restauration : des factures ont été remises, elles sont émises de nouveau.",
               'non': "Après une restauration : aucune facture remise, la numérotation continue.",
               'termine': "Factures remises émises de nouveau : la numérotation continue."}.get(request.form.get('reponse'))
    if journal is None:
        abort(400)
    if (confirmer_factures_remises if request.form['reponse'] == 'oui' else lever_attente)(loc['id_societe']):
        enregistrer_action('factures_verifiees', 'societe', loc['id_societe'], journal, id_societe=loc['id_societe'])
    annee, rang = request.form.get('annee', ''), request.form.get('trimestre', '')
    if re.fullmatch(r'\d{4}', annee) and re.fullmatch(r'[1-4]', rang):
        return redirect(url_for('locatif.avis_trimestre_apercu', id_locataire=id_locataire, annee=annee, trimestre=rang), code=303)
    return redirect(url_for('locatif.avis_apercu', id_locataire=id_locataire,
                            mois=_mois_canonique(request.form.get('mois'))), code=303)

@bp.route('/avis/<id_locataire>/emettre', methods=['POST'])
def avis_emettre(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)
    mois = _mois_canonique(request.form.get('mois'))
    if mois is None or not '01' <= mois[5:7] <= '12': abort(404)
    vers = url_for('locatif.avis_apercu', id_locataire=id_locataire, mois=mois)
    if _facture_et_copie(loc.get('id_societe'), id_locataire, mois)[1] is not None:
        return redirect(vers, code=303)
    if not _avis_autorise_pour_mode(loc): abort(404)
    refus_t1 = _refus_avis_trimestriel(loc, id_locataire, mois)
    if refus_t1 is not None:
        return page_document_bloque(refus_t1[0], refus_t1[1]), 409
    try:
        montants = _calculer_montants_avis(loc, mois)
    except AvisAvantReprise as refus:
        return _refuser_avis(id_locataire, refus, mois)
    if montants['refus']:
        return page_document_bloque(montants['refus']), 409
    return _repondre_emission(loc, id_locataire, mois, montants['ids_flux'], _quatre_montants_mois(montants), montants['doc_tva'],
                              vers, mensuel=True)

@bp.route('/avis/<id_locataire>')
def avis_apercu(id_locataire):
    from datetime import date
    mois = request.args.get('mois', date.today().strftime('%Y-%m'))
    loc  = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)
    facture, copie = _facture_et_copie(loc.get('id_societe'), id_locataire, _mois_canonique(mois))
    if copie is not None:
        return _page_de_la_copie(facture, copie,
                                 lambda **args: url_for('locatif.avis_pdf', id_locataire=id_locataire, mois=facture['periode'], **args),
                                 _montants_changes_du_mois(loc, facture, facture['periode']))
    if not _avis_autorise_pour_mode(loc): abort(404)
    refus_t1 = _refus_avis_trimestriel(loc, id_locataire, mois)
    if refus_t1 is not None:
        return page_document_bloque(refus_t1[0], refus_t1[1])
    try:
        montants = _calculer_montants_avis(loc, mois)
    except AvisAvantReprise as refus:
        return _refuser_avis(id_locataire, refus, mois)
    if montants['refus']:
        return page_document_bloque(montants['refus'])
    etat = _etat_avis(loc, _mois_canonique(mois), montants['ids_flux'], _quatre_montants_mois(montants), montants['doc_tva'], mensuel=True)
    if etat['refus_montants']:
        return page_document_bloque(etat['refus_montants'])
    today   = date.today().strftime('%d/%m/%Y')

    mois_noms = ['','Janvier','Février','Mars','Avril','Mai','Juin',
                 'Juillet','Août','Septembre','Octobre','Novembre','Décembre']
    try:
        y, m = mois.split('-')
        mois_label = f"{mois_noms[int(m)]} {y}"
    except (ValueError, IndexError, KeyError) as e:
        mois_label = mois
        logging.debug(f"Formatage mois ignoré : {e}")
    contexte = dict(loc=loc,
                    mois=mois, mois_label=mois_label,
                    date_limite=_calculer_date_limite(mois, jour=loc.get('jour_limite_paiement')),
                    loyer=montants['loyer'], charges=montants['charges_hors_base'],
                    total_brut=montants['total_brut'], report=montants['report'],
                    encaisse=montants['encaisse'],
                    total=montants['total'], today=today,
                    tva_centimes=montants['tva_centimes'],
                    loyer_ttc=montants['loyer_ttc'],
                    loyer_ht=montants['loyer_ht'], doc_tva=montants['doc_tva'],
                    report_type=montants['report_type'],
                    report_libelle=montants['report_libelle'],
                    **_contexte_avis_commun(loc, id_locataire, mois, montants))
    return render_template('avis_apercu.html', **_appliquer_etat(contexte, etat))

@bp.route('/avis/<id_locataire>/pdf')
def avis_pdf(id_locataire):
    """Documentation retirée de la version publique."""
    from flask import current_app
    from pdf_service import html_vers_pdf, get_pdf_engine
    from db.quittances_presentation import qr_et_code_quittance

    mois = request.args.get('mois', date.today().strftime('%Y-%m'))
    loc  = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)
    facture, copie = _facture_et_copie(loc.get('id_societe'), id_locataire, _mois_canonique(mois))
    if copie is not None:
        return _servir_la_copie(copie, f"Avis_{loc['identite_complete']}_{mois}.pdf".replace(' ', '_'))
    if not _avis_autorise_pour_mode(loc): abort(404)
    if facture is not None:
        return redirect(url_for('locatif.avis_apercu', id_locataire=id_locataire, mois=facture['periode']), code=303)
    refus_t1 = _refus_avis_trimestriel(loc, id_locataire, mois)
    if refus_t1 is not None:
        return page_document_bloque(refus_t1[0], refus_t1[1]), 409
    try:
        montants = _calculer_montants_avis(loc, mois)
    except AvisAvantReprise as refus:
        return _refuser_avis(id_locataire, refus, mois)
    if montants['refus']:
        return page_document_bloque(montants['refus']), 409
    etat = _etat_avis(loc, _mois_canonique(mois), montants['ids_flux'], _quatre_montants_mois(montants), montants['doc_tva'], mensuel=True)
    if etat['refus_montants']:
        return page_document_bloque(etat['refus_montants']), 409
    if not get_pdf_engine():
        flash("Aucun moteur PDF installé. Exécutez : pip install weasyprint  ou  pip install xhtml2pdf", 'danger')
        return redirect(url_for('locatif.avis_apercu', id_locataire=id_locataire))
    contexte = _contexte_pdf_mois(loc, id_locataire, mois, montants)
    donnees_qr = {
        'type': 'avis_echeance',
        'id_locataire': id_locataire,
        'mois': mois,
        'locataire': loc['identite_complete'],
        'montant_total': float(montants['total']),
        'date_generation': contexte['today'],
    }

    qr_base64, code_verification = qr_et_code_quittance(loc.get('id_societe'), donnees_qr, current_app.secret_key,
                                                        adresse_des_documents())

    nom = f"Avis_{loc['identite_complete']}_{mois}.pdf".replace(' ', '_')
    contexte.update({'qr_base64': qr_base64, 'code_verification': code_verification, 'mode_pdf': True})
    return generer_pdf_depuis_template('avis_apercu.html', _appliquer_etat(contexte, etat), nom,
                                       as_attachment=request.args.get('affichage') != '1',
                                       a_ranger=_a_ranger(etat, id_locataire, _mois_canonique(mois)))

def _contexte_pdf_mois(loc, id_locataire, mois, montants):
    """Documentation retirée de la version publique."""
    mois_noms = ['','Janvier','Février','Mars','Avril','Mai','Juin',
                 'Juillet','Août','Septembre','Octobre','Novembre','Décembre']
    try:
        y, m = mois.split('-')
        mois_label = f"{mois_noms[int(m)]} {y}"
    except (ValueError, IndexError, KeyError) as e:
        mois_label = mois
        logging.debug(f"Formatage mois ignoré : {e}")
    return {
        'loc': loc, 'mois': mois, 'mois_label': mois_label,
        'date_limite': _calculer_date_limite(mois, jour=loc.get('jour_limite_paiement')),
        'loyer': montants['loyer'], 'charges': montants['charges_hors_base'],
        'total_brut': montants['total_brut'], 'report': montants['report'],
        'encaisse': montants['encaisse'],
        'total': montants['total'],
        'today': date.today().strftime('%d/%m/%Y'),
        'tva_centimes': montants['tva_centimes'],
        'loyer_ttc': montants['loyer_ttc'],
        'loyer_ht': montants['loyer_ht'], 'doc_tva': montants['doc_tva'],
        'report_type': montants['report_type'],
        'report_libelle': montants['report_libelle'],
        **_contexte_avis_commun(loc, id_locataire, mois, montants),
    }

def _trimestre_demande():
    """Documentation retirée de la version publique."""
    annee = safe_int(request.args.get('annee'), None)
    trimestre = safe_int(request.args.get('trimestre'), None)
    if not isinstance(annee, int) or not 1900 <= annee <= 2200:
        abort(404)
    if not isinstance(trimestre, int) or not 1 <= trimestre <= 4:
        abort(404)
    return annee, trimestre

TEXTE_AVIS_TRIMESTRE_TVA_MELEES = "Les trois mois du trimestre n'ont pas la même TVA : établissez l'avis de chaque mois."

def _refus_tva_du_trimestre(loc, id_locataire, annee, trimestre, montants3, mois_en_toutes_lettres, conn=None):
    """Documentation retirée de la version publique."""
    from db.avis_periodicite import (TEXTE_AVIS_TRIMESTRE_TVA_COMPRISE, TEXTE_TVA_TRIMESTRE_BAIL_MENSUEL,
                                     TEXTE_TVA_TRIMESTRE_BAIL_TRIMESTRIEL, lien_fiche_locataire)
    from db.fiscal.tva_echeance import tva_du_trimestre_juste
    from db.tva_nature_loyer import NATURE_TTC
    from db.tva_recalcul import TEXTE_BAIL_MENSUEL_SANS_REGLAGE, TEXTE_BOUTON, reglage_trimestriel_possible
    trimestriel = loc.get('periodicite_avis') == 'trimestriel'
    natures = [m['nature_tva'] for m in montants3]
    tva_comprise = NATURE_TTC in natures
    if tva_comprise and trimestriel:
        refus = (TEXTE_AVIS_TRIMESTRE_TVA_COMPRISE, lien_fiche_locataire(id_locataire))
    else:
        bases = sum(m['loyer_ttc' if tva_comprise else 'loyer_ht'] for m in montants3)
        if tva_du_trimestre_juste(bases, sum(m['tva_centimes'] for m in montants3), montants3[0]['taux_pdm'], natures):
            return None
        if trimestriel:
            geste = (url_for('locatif.avis_trimestre_recalculer_tva', id_locataire=id_locataire),
                     TEXTE_BOUTON.format(mois=mois_en_toutes_lettres), {'annee': annee, 'trimestre': trimestre})
            refus = (TEXTE_TVA_TRIMESTRE_BAIL_TRIMESTRIEL.format(mois=mois_en_toutes_lettres), None, geste)
        else:
            with _lecture(conn) as lecture:
                possible = not tva_comprise and reglage_trimestriel_possible(
                    lecture, id_locataire, loc.get('id_societe'), annee, trimestre)
            refus = ((TEXTE_TVA_TRIMESTRE_BAIL_MENSUEL.format(mois=mois_en_toutes_lettres), lien_fiche_locataire(id_locataire))
                     if possible else TEXTE_BAIL_MENSUEL_SANS_REGLAGE)
    if loc.get('id_societe'):
        with _lecture(conn) as lecture:
            if facture_de_la_periode(lecture, loc['id_societe'], id_locataire, f'{annee}-T{trimestre}') is not None:
                return None
    return refus

def _calculer_avis_trimestre(loc, annee, trimestre, conn=None):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import (MOIS_AVEC_ELISION, libelle_mois_detail, mois_du_trimestre, mois_en_lettres,
                                            nom_du_mois)
    from db.quittances_tva import RefusAvecLien, factures_du_document, texte_facture
    id_locataire = loc['id_locataire']
    mois3 = list(mois_du_trimestre(annee, trimestre))
    refus = refus_document(id_locataire, mois3)
    if refus:
        return 'reprise', refus
    flux3 = []
    for mois in mois3:
        flux = get_flux_locataire_mois(id_locataire, mois)
        if not flux:
            liaison = "d'" if nom_du_mois(mois) in MOIS_AVEC_ELISION else 'de '
            return 'bloque', (f'Loyer {liaison}{mois_en_lettres(mois)} non généré : générez les loyers des trois mois avant '
                              "l'avis du trimestre.")
        flux3.append(flux)
    montants3 = []
    for mois in mois3:
        try:
            montants3.append(_calculer_montants_avis(loc, mois, *(() if conn is None else (conn,))))
        except (AvisTauxTvaInvalide, AvisAvantReprise) as exc:
            return 'avis', (exc, mois)
    for montants in montants3:
        if montants['refus']:
            return 'bloque', montants['refus']

    presentations = set()
    for montants in montants3:
        montree = bool(montants['doc_tva'] and montants['doc_tva']['affichee'])
        presentations.add((montree, montants['doc_tva']['taux_libelle'] if montree else None))
    if len(presentations) > 1:

        lien = next((m['doc_tva']['lien_geste'] for m in montants3 if m['doc_tva'] and m['doc_tva'].get('lien_geste')), None)
        return 'bloque', RefusAvecLien(TEXTE_AVIS_TRIMESTRE_TVA_MELEES, lien) if lien else TEXTE_AVIS_TRIMESTRE_TVA_MELEES

    premier = montants3[0]
    doc_tva = premier['doc_tva']
    if doc_tva:
        doc_tva = {**doc_tva, **signal_du_trimestre(mois3, [m['doc_tva'] for m in montants3])}
    tva_montree = bool(doc_tva and doc_tva['affichee'])
    if tva_montree:
        refus_tva = _refus_tva_du_trimestre(loc, id_locataire, annee, trimestre, montants3, mois_en_lettres(mois3[2]), conn)
        if refus_tva is not None:
            return 'bloque', refus_tva
    lignes = [{'libelle': libelle_mois_detail(mois),
               'montant': m['loyer_ht'] if (m['doc_tva'] and m['doc_tva']['affichee']) else m['loyer']}
              for mois, m in zip(mois3, montants3)]
    provisions = {m['charges_hors_base'] for m in montants3}
    report = premier['report']
    brut = sum(m['total_brut'] for m in montants3)
    regle = sum(m['encaisse'] for m in montants3)
    if tva_montree and (loc.get('type_lot') or '') == 'Local commercial':
        with _lecture(conn) as lecture:
            facture = texte_facture(factures_du_document(lecture, [f['id_transaction'] for f in flux3]),
                                    loc.get('nom_societe') or '')
        doc_tva = {**doc_tva, 'texte_facture': facture}
    return 'ok', {
        'mois3': mois3, 'premier': premier, 'doc_tva': doc_tva, 'lignes': lignes,
        'loyer_ht': sum(m['loyer_ht'] for m in montants3) if tva_montree else None,
        'tva': sum(m['tva_centimes'] for m in montants3) if tva_montree else None,
        'charges': sum(m['charges_hors_base'] for m in montants3), 'charges_taxees': _charges_taxees(mois3, montants3),
        'loyer_ttc': sum(m['loyer_ttc'] for m in montants3),
        'ids_flux': [f['id_transaction'] for f in flux3],
        'provision_mois': next(iter(provisions)) if len(provisions) == 1 else None,
        'remise': sum(m['remise'] for m in montants3),
        'cases': {'solde_anterieur': report, 'periode': brut, 'total': brut + report,
                  'regle': regle, 'net': brut + report - regle},
    }

def _refuser_avis_trimestre(id_locataire, genre, valeur, premier_mois, pdf):
    """Documentation retirée de la version publique."""
    if genre == 'reprise':
        flash_refus_document(valeur, id_locataire)
        return redirect(url_for('locatif.avis_liste', mois=premier_mois))
    if genre == 'avis':
        exc, mois = valeur
        if isinstance(exc, AvisTauxTvaInvalide):
            flash(message_pour_utilisateur(exc), 'danger')
        else:
            flash_refus_document(refus_document(id_locataire, [mois]), id_locataire)
        return redirect(url_for('locatif.avis_liste', mois=premier_mois))

    texte, lien, geste = (*valeur, None)[:3] if isinstance(valeur, tuple) else (valeur, None, None)
    if pdf:
        return page_document_bloque(texte, lien, geste), 409
    return page_document_bloque(texte, lien, geste)

def _contexte_avis_trimestre(loc, id_locataire, annee, trimestre, donnees):
    """Documentation retirée de la version publique."""
    from db.loyers import nom_trimestre_court
    from db.quittances_presentation import numero_affiche, periode_trimestre_texte, titre_document_trimestriel
    premier_mois = donnees['mois3'][0]
    contexte = _contexte_avis_commun(loc, id_locataire, premier_mois, donnees['premier'])
    contexte.pop('frais', None)
    contexte.update({
        'loc': loc, 'mois': premier_mois, 'mois_label': nom_trimestre_court(annee, trimestre),
        'date_limite': _calculer_date_limite(premier_mois, jour=loc.get('jour_limite_paiement')),
        'today': date.today().strftime('%d/%m/%Y'),
        'numero': numero_affiche(None, id_locataire, annee=annee, trimestre=trimestre, prefixe='A'),
        'cases': donnees['cases'], 'remise': donnees['remise'], 'charges': donnees['charges'],
        'charges_taxees': donnees['charges_taxees'],
        'doc_tva': donnees['doc_tva'],
        'fin_bail': _fin_bail_du_mois(loc, donnees['mois3'][-1]),
        'trimestre': {
            'annee': annee, 'rang': trimestre,
            'titre': titre_document_trimestriel('avis', annee, trimestre),
            'periode': periode_trimestre_texte(annee, trimestre),
            'lignes': donnees['lignes'], 'loyer_ht': donnees['loyer_ht'], 'tva': donnees['tva'],
            'loyer_ttc': donnees['loyer_ttc'], 'provision_mois': donnees['provision_mois'],
        },
    })
    return contexte

@bp.route('/avis/<id_locataire>/trimestre')
def avis_trimestre_apercu(id_locataire):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import mois_du_trimestre
    annee, trimestre = _trimestre_demande()
    loc = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)
    facture, copie = _facture_et_copie(loc.get('id_societe'), id_locataire, f'{annee}-T{trimestre}')
    if copie is not None:
        genre, valeur = _calculer_avis_trimestre(loc, annee, trimestre)
        changes = (genre == 'ok' and facture['id_societe'] == loc.get('id_societe')
                   and refus_reedition(facture, *_quatre_montants_trimestre(valeur)) is not None)
        return _page_de_la_copie(facture, copie,
                                 lambda **args: url_for('locatif.avis_trimestre_pdf', id_locataire=id_locataire, annee=annee,
                                                        trimestre=trimestre, **args), changes)
    if not _avis_autorise_pour_mode(loc): abort(404)
    genre, valeur = _calculer_avis_trimestre(loc, annee, trimestre)
    if genre != 'ok':
        return _refuser_avis_trimestre(id_locataire, genre, valeur, mois_du_trimestre(annee, trimestre)[0], pdf=False)
    etat = _etat_avis_trimestre(loc, annee, trimestre, valeur)
    if etat['refus_montants']:
        return page_document_bloque(etat['refus_montants'])
    return render_template('avis_apercu.html', **_appliquer_etat(
        _contexte_avis_trimestre(loc, id_locataire, annee, trimestre, valeur), etat))

@bp.route('/avis/<id_locataire>/trimestre/pdf')
def avis_trimestre_pdf(id_locataire):
    """Documentation retirée de la version publique."""
    from flask import current_app
    from pdf_service import get_pdf_engine
    from db.quittances_presentation import mois_du_trimestre, qr_et_code_quittance
    annee, trimestre = _trimestre_demande()
    loc = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)
    facture, copie = _facture_et_copie(loc.get('id_societe'), id_locataire, f'{annee}-T{trimestre}')
    if copie is not None:
        from db.loyers import nom_trimestre_court
        nom = f"Avis_{loc['identite_complete']}_{nom_trimestre_court(annee, trimestre)}.pdf".replace(' ', '_')
        return _servir_la_copie(copie, nom)
    if not _avis_autorise_pour_mode(loc): abort(404)
    if facture is not None:
        return redirect(url_for('locatif.avis_trimestre_apercu', id_locataire=id_locataire, annee=annee, trimestre=trimestre), code=303)
    genre, valeur = _calculer_avis_trimestre(loc, annee, trimestre)
    if genre != 'ok':
        return _refuser_avis_trimestre(id_locataire, genre, valeur, mois_du_trimestre(annee, trimestre)[0], pdf=True)
    etat = _etat_avis_trimestre(loc, annee, trimestre, valeur)
    if etat['refus_montants']:
        return page_document_bloque(etat['refus_montants']), 409
    if not get_pdf_engine():
        flash("Aucun moteur PDF installé. Exécutez : pip install weasyprint  ou  pip install xhtml2pdf", 'danger')
        return redirect(url_for('locatif.avis_trimestre_apercu', id_locataire=id_locataire, annee=annee, trimestre=trimestre))
    contexte = _appliquer_etat(_contexte_avis_trimestre(loc, id_locataire, annee, trimestre, valeur), etat)
    donnees_qr = {
        'type': 'avis_echeance_trimestriel',
        'id_locataire': id_locataire,
        'annee': annee,
        'trimestre': trimestre,
        'locataire': loc['identite_complete'],
        'montant_total': float(max(0, valeur['cases']['net'])),
        'date_generation': contexte['today'],
    }
    qr_base64, code_verification = qr_et_code_quittance(loc.get('id_societe'), donnees_qr, current_app.secret_key,
                                                        adresse_des_documents())
    contexte.update({'qr_base64': qr_base64, 'code_verification': code_verification, 'mode_pdf': True})
    nom = f"Avis_{loc['identite_complete']}_{contexte['mois_label']}.pdf".replace(' ', '_')
    return generer_pdf_depuis_template('avis_apercu.html', contexte, nom,
                                       as_attachment=request.args.get('affichage') != '1',
                                       a_ranger=_a_ranger(etat, id_locataire, f'{annee}-T{trimestre}'))

def _trimestre_du_formulaire():
    """Documentation retirée de la version publique."""
    annee = safe_int(request.form.get('annee'), None)
    trimestre = safe_int(request.form.get('trimestre'), None)
    if not isinstance(annee, int) or not 1900 <= annee <= 2200:
        abort(404)
    if not isinstance(trimestre, int) or not 1 <= trimestre <= 4:
        abort(404)
    return annee, trimestre

@bp.route('/avis/<id_locataire>/trimestre/emettre', methods=['POST'])
def avis_trimestre_emettre(id_locataire):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import mois_du_trimestre
    annee, trimestre = _trimestre_du_formulaire()
    loc = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)
    vers = url_for('locatif.avis_trimestre_apercu', id_locataire=id_locataire, annee=annee, trimestre=trimestre)
    if _facture_et_copie(loc.get('id_societe'), id_locataire, f'{annee}-T{trimestre}')[1] is not None:
        return redirect(vers, code=303)
    if not _avis_autorise_pour_mode(loc): abort(404)
    genre, valeur = _calculer_avis_trimestre(loc, annee, trimestre)
    if genre != 'ok':
        return _refuser_avis_trimestre(id_locataire, genre, valeur, mois_du_trimestre(annee, trimestre)[0], pdf=True)
    return _repondre_emission(loc, id_locataire, f'{annee}-T{trimestre}', valeur['ids_flux'], _quatre_montants_trimestre(valeur),
                              valeur['doc_tva'], vers, mensuel=False)

@bp.route('/avis/<id_locataire>/trimestre/recalculer-tva', methods=['POST'])
def avis_trimestre_recalculer_tva(id_locataire):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import euros_fr
    from db.quittances_presentation import mois_du_trimestre, mois_en_lettres
    from db.tva_recalcul import TEXTE_FAIT, TITRE_FAIT, RefusRecalculTva, recalculer_tva_du_dernier_mois
    annee, trimestre = _trimestre_du_formulaire()
    loc = get_locataire_pour_avis(id_locataire)
    if not loc: abort(404)
    if not _avis_autorise_pour_mode(loc): abort(404)
    apercu = url_for('locatif.avis_trimestre_apercu', id_locataire=id_locataire, annee=annee, trimestre=trimestre)
    genre, valeur = _calculer_avis_trimestre(loc, annee, trimestre)
    if genre == 'ok':
        return redirect(apercu, code=303)
    mois3 = list(mois_du_trimestre(annee, trimestre))
    if not (genre == 'bloque' and isinstance(valeur, tuple) and len(valeur) == 3):
        return _refuser_avis_trimestre(id_locataire, genre, valeur, mois3[0], pdf=True)
    try:
        resultat = recalculer_tva_du_dernier_mois(id_locataire, annee, trimestre)
    except RefusRecalculTva as refus:
        return page_document_bloque(message_pour_utilisateur(refus)), 409
    if resultat is None:
        return redirect(apercu, code=303)
    avant, apres = resultat
    message = TEXTE_FAIT.format(mois=mois_en_lettres(mois3[2]), avant=euros_fr(avant), apres=euros_fr(apres))
    return page_document_bloque(message, lien_avis_du_trimestre(id_locataire, mois3[2]), titre=TITRE_FAIT)

@bp.route('/avis/<id_locataire>/email', methods=['POST'])
def avis_envoyer_email(id_locataire):
    """Documentation retirée de la version publique."""
    mois = request.form.get('mois') or date.today().strftime('%Y-%m')
    refus = refus_document(id_locataire, [mois])
    if refus:
        flash_refus_document(refus, id_locataire)
        return redirect(url_for('locatif.avis_liste', mois=mois))
    res  = envoyer_avis_email(id_locataire, mois, force=True)
    if res.get('ok'):
        flash(f"Avis d'échéance envoyé à {res['dest']}.", 'success')
    else:
        if res.get('modele_refuse'):
            flash(phrase_refus_envoi_modele(res['modele_refuse'], avec_lien=True), 'danger')
        else:
            flash(f"Erreur d'envoi : {res.get('erreur', 'Erreur inconnue')}", 'danger')
    return redirect(url_for('locatif.avis_apercu', id_locataire=id_locataire, mois=mois))
