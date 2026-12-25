"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory, current_app, session
from markupsafe import Markup, escape
from routes._patrimoine_contextuel import resultat_a_verifier as _resultat_a_verifier_carte
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation, nav_url
from services.refus_metier import message_pour_utilisateur

from database import (
    get_baux_locataire, get_bail, get_bail_actif, get_dernier_bail_conclu, get_prochaine_version,
    creer_bail_record, archiver_bail, attacher_fichier_bail, marquer_bail_signe,
    importer_bail_ancien, supprimer_bail,
    get_baux_tous, get_stats_baux,
    get_locataires, get_locataire, get_biens, get_societes,
    get_locataire_pour_avis, execute, fetchall, fetchone, enregistrer_action,
    get_modeles_email, get_parametre, get_parametres_smtp,
    rendre_template_email,

    renouveler_bail, get_historique_baux, get_bail_en_cours,

    ajouter_document_locataire, get_documents_locataire,
    UPLOAD_DIR,

    get_bien, verifier_encadrement_loyer,

    ajouter_document_enrichi,
)

from db.loyers import deduire_trimestre_irl, get_montants_appel_locataire, revision_bloquee_dpe, DPE_GEL_TEXTE
from database import get_db_context
from db.loyer_du_bail import fiche_pour_mois, _mois_d_effet
from db.quittances_presentation import mois_en_lettres
from db.revision_irl import rappel_flux_deja_appeles
from services.refus_metier import RefusMetier
from helpers import euros_to_cents_ou_none, montant_fr, nombre_fr
from routes.documents import _chemin_est_autorise, _reloger_chemin_piece  # noqa: F401  (réexposés ; la garde stricte vit dans helpers)

from db.gestion import materialiser_bail_legacy, BailLegacyRefuse, verifier_periode_libre_pour_import

from services.generation_bail import (
    CONSIGNE_IMPORT,
    DATE_LOI_2023_668,
    ajouter_trace_authenticite_docx,
    construire_contexte_bail,
    generer_docx_bail,
    sans_modele,
    valider_reglementaire_bail,
)
from services.checklist_documents import (
    _documents_lies_au_bien, _documents_par_type,
    _matcher_documents_pour_obligation,
)
from services.validite_dpe import choisir_dpe, est_dpe_individuel, evaluer_validite_dpe, nom_evoque_collectif
from services import validite_dpe as _validite
from db.revision_irl import territoire_contrat_irl, est_regime_commercial
from db.indexation_commerciale import MESSAGE_BAIL_COMMERCIAL
import io, os, uuid, re, logging, sqlite3, hashlib
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file, log_action, euros_to_cents
from helpers import chemin_fichier_servable, chemin_document_confine
from werkzeug.utils import secure_filename
from datetime import date, datetime, timedelta

bp = Blueprint('baux', __name__)
bp.add_app_template_filter(nombre_fr, 'nombre_fr')

_PROVENANCE_BADGES = {
    'manuel_ui':           {'libelle': 'Saisie manuelle',      'classe': 'bg-secondary'},
    'document_juridique':  {'libelle': 'Doc. juridique',       'classe': 'bg-info text-dark'},
    'calcul_indexation':   {'libelle': 'Calcul / indexation',  'classe': 'bg-primary'},
    'reprise_non_prouvee': {'libelle': 'Reprise non prouvée',  'classe': 'bg-light text-dark border'},
}

def resultat_a_verifier(cle, action, consultation):
    if est_navigation_unifiee():
        return reponse_navigation('a_verifier', consultation, messages=[
            "Le résultat doit être vérifié avant toute nouvelle opération."])
    return _resultat_a_verifier_carte(cle, action, consultation)

def _rendre_fiche(template, *, fiche_etat_saisie=None, **contexte):
    """Documentation retirée de la version publique."""
    objet = contexte.get('loc') or contexte.get('locataire') or {}
    identifiant = (request.view_args or {}).get('id_locataire') or objet.get('id_locataire')
    segments = [s['libelle'] for s in (contexte.get('vous_etes_ici') or {}).get('segments', [])]
    titre = objet.get('identite_complete') or identifiant or 'Baux'
    if not segments:
        segments = ['Baux']
        if identifiant:
            segments.append(str(identifiant))
    if objet.get('id_bien_affecte') and not contexte.get('vous_etes_ici'):
        bien_contexte = get_bien(objet['id_bien_affecte'])
        if bien_contexte:
            segments = [bien_contexte.get('id_societe') or 'Société non renseignée',
                        bien_contexte['id_bien'], str(identifiant)]
    contexte['fiche_mode'] = ('lecture' if request.method == 'GET'
                             and request.args.get('vue_fiche') == 'lecture'
                             and identifiant and contexte.get('action') != 'Ajouter' else 'edition')
    contexte['fiche_contexte'] = {
        'chemin': segments, 'titre': titre,
        'retour_url': url_for('baux.baux_global'), 'retour_libelle': 'Baux',
    }
    bail = contexte.get('bail') or {}
    if bail.get('id_bail'):
        contexte['fiche_contexte']['titre'] = f"{titre} — bail n°{bail['id_bail']}, version {bail.get('version', '—')}"
    if identifiant:
        contexte['fiche_contexte'].update(
            retour_url=url_for('baux.baux_liste', id_locataire=identifiant), retour_libelle='Versions du bail')
        if template == 'baux_liste.html':
            contexte['fiche_contexte'].update(
                retour_url=url_for('locataires.locataires_modifier', id_locataire=identifiant, vue_fiche='lecture'),
                retour_libelle='Fiche du dossier')
    operation = {'baux_liste.html': 'Baux et versions',
     'bail_assistant.html': 'Créer un bail',
     'bail_echeance.html': 'Échéance du bail',
     'bail_import_form.html': 'Importer un bail',
     'bail_modifier_brouillon.html': 'Modifier le brouillon',
     'bail_renouveler.html': 'Renouveler le bail'}.get(template)
    if operation:
        contexte['fiche_contexte']['titre'] = operation + ' — ' + str(contexte['fiche_contexte']['titre'])
    if fiche_etat_saisie is None:
        if request.method != 'GET':
            raise ValueError('Le résultat du POST doit être explicite avant rendu.')
        fiche_etat_saisie = 'propre'
    if fiche_etat_saisie in ('refus', 'a_verifier') and est_navigation_unifiee():
        return reponse_navigation(fiche_etat_saisie, contexte['fiche_contexte']['retour_url'])
    contexte['fiche_etat_saisie'] = fiche_etat_saisie
    return render_template(template, **contexte)

def _badge_provenance_bail(source_type):
    """Documentation retirée de la version publique."""
    return _PROVENANCE_BADGES.get(
        source_type or 'reprise_non_prouvee',
        _PROVENANCE_BADGES['reprise_non_prouvee'],
    )

_BAIL_COMMERCIAL = 'Commercial 3-6-9'
_BAIL_NU = 'Vide'
_BAIL_MEUBLE = 'Meublé'

_FAMILLE_SOCIETE_MEUBLE_BIC = {'LMNP-BIC', 'LMNP', 'LMP'}
_FAMILLE_SOCIETE_NU_IR = {'2072-IR', 'IR', 'Micro-foncier'}

def _incoherence_regime_bail(id_bien, regime_bail=None, regime_bail_existant=None):
    """Documentation retirée de la version publique."""
    if not id_bien:
        return None
    row = fetchone(
        """SELECT b.regime_location AS regime_bail_bien, b.id_societe,
                  s.regime_fiscal, s.regime_fiscal_2026, s.nom_societe
           FROM biens b LEFT JOIN societes s ON b.id_societe = s.id_societe
           WHERE b.id_bien = ?""",
        (id_bien,),
    )
    if not row or not row['id_societe']:
        return None

    regime_bail_effectif = (regime_bail or '').strip()
    if not regime_bail_effectif:
        regime_bail_effectif = (regime_bail_existant or '').strip()
    if not regime_bail_effectif:
        regime_bail_effectif = (row['regime_bail_bien'] or '').strip()
    if not regime_bail_effectif:
        return None

    from db.fiscal_preparation import regime_effectif
    regime_soc = regime_effectif(row)
    if not regime_soc:
        return None

    nom_soc = row['nom_societe'] or row['id_societe']
    if regime_bail_effectif == _BAIL_COMMERCIAL and regime_soc in _FAMILLE_SOCIETE_MEUBLE_BIC:
        return (
            f"Incohérence possible : bail commercial sur un bien de la "
            f"société « {nom_soc} », dont le régime fiscal ({regime_soc}) "
            f"est un régime meublé (LMNP/LMP). Vérifiez ce choix."
        )
    if regime_bail_effectif == _BAIL_NU and regime_soc in _FAMILLE_SOCIETE_MEUBLE_BIC:
        return (
            f"Incohérence possible : bail d'habitation nue sur un bien de "
            f"la société « {nom_soc} », dont le régime fiscal ({regime_soc}) "
            f"est un régime meublé (LMNP/LMP). Vérifiez ce choix."
        )
    if regime_bail_effectif == _BAIL_MEUBLE and regime_soc in _FAMILLE_SOCIETE_NU_IR:
        return (
            f"Incohérence possible : bail meublé sur un bien de la société "
            f"« {nom_soc} », dont le régime fiscal ({regime_soc}) est un "
            f"régime foncier nu (2044/micro-foncier). Vérifiez ce choix."
        )
    return None

def _ajouter_trace_authenticite_docx(doc, donnees_document):
    """Documentation retirée de la version publique."""
    try:
        base_url = request.url_root.rstrip('/')
        secret = current_app.secret_key
    except Exception as exc:  # noqa: BLE001 — hors contexte requête/application
        logging.warning("trace authenticite DOCX indisponible: %s", exc)
        return ''
    return ajouter_trace_authenticite_docx(doc, donnees_document,
                                           base_url=base_url, secret_key=secret)

def _fusionner_locataire_et_bail(loc, bail):
    """Documentation retirée de la version publique."""
    loc_data = dict(loc or {})
    bail_data = dict(bail or {})
    if not bail_data:
        return loc_data

    loc_data['date_entree_bail'] = bail_data.get('date_debut') or loc_data.get('date_entree_bail') or ''

    fin_fiche = '' if bail_data.get('statut') == 'Ephemere' else loc_data.get('date_expiration_bail')
    loc_data['date_expiration_bail'] = bail_data.get('date_fin') or fin_fiche or ''

    loc_data['date_signature'] = (
        bail_data.get('date_signature')
        or loc_data.get('date_signature')
        or ''
    )
    loc_data['loyer_hc_bail'] = bail_data.get('loyer_hc_bail') or loc_data.get('loyer_hc_bail') or 0
    if bail_data.get('type_bail') == 'Renouvellement' and bail_data.get('date_generation'):
        loc_data['charges_bail'] = bail_data.get('charges_bail') or 0
    else:
        loc_data['charges_bail'] = bail_data.get('charges_bail') or loc_data.get('charges_bail') or 0
    loc_data['depot_garantie'] = (
        bail_data.get('depot_garantie')
        or bail_data.get('depot_garantie_bail')
        or loc_data.get('depot_garantie')
        or 0
    )
    if bail_data.get('notes'):
        loc_data['notes'] = bail_data.get('notes')
    return loc_data

def _construire_bail_ephemere(loc, date_debut, date_fin):
    """Documentation retirée de la version publique."""
    return {
        'id_bail': None,
        'id_locataire': loc['id_locataire'],
        'version': '-',
        'type_bail': 'Nouveau',
        'statut': 'Ephemere',
        'date_generation': date.today().isoformat(),
        'date_signature': '',
        'date_debut': date_debut,
        'date_fin': date_fin,
        'notes': '',
        'chemin_fichier': '',
        'genere_app': 1,
        'loyer_hc_bail': loc.get('loyer_hc_bail') or 0,
        'charges_bail': loc.get('charges_bail') or 0,
        'depot_garantie': loc.get('depot_garantie') or 0,
    }

def _refus_dates_bail(date_debut, date_fin):
    """Documentation retirée de la version publique."""
    lues = []
    for texte in ((date_debut or '').strip(), (date_fin or '').strip()):
        try:
            lues.append(date.fromisoformat(texte) if texte else None)
        except ValueError:
            return f"La date « {texte} » est illisible. Rien n'a été enregistré : corrigez la date."
    debut, fin = lues
    if debut and fin and fin <= debut:
        return (f"La fin du bail ({fin.strftime('%d/%m/%Y')}) doit être après son début "
                f"({debut.strftime('%d/%m/%Y')}). Rien n'a été enregistré : corrigez la date.")
    return None

def _lire_dates_bail_formulaire(id_locataire, message_action):
    """Documentation retirée de la version publique."""
    date_debut = request.form.get('date_debut', '').strip()
    date_fin = request.form.get('date_fin', '').strip()
    retour_erreur = url_for('baux.baux_liste', id_locataire=id_locataire)
    if request.values.get('carte_interne') == '1':
        retour_erreur = url_for('baux.bail_assistant', id_locataire=id_locataire,
                               etape='sortie', carte_refus=f'bail_assistant:1:{id_locataire}')
    if date_fin and date_debut and date_fin <= date_debut:
        flash("La date de fin du bail doit etre posterieure a la date de debut.", 'danger')
        return None, None, redirect(retour_erreur)
    if not date_debut:
        flash(message_action, 'danger')
        return None, None, redirect(retour_erreur)
    return date_debut, date_fin, None

def _dpe_du_bien(id_bien, date_acte):
    """Documentation retirée de la version publique."""
    if not id_bien:
        return None
    docs = _documents_par_type(_documents_lies_au_bien(str(id_bien)))
    candidats = _matcher_documents_pour_obligation(
        'diagnostic_dpe', 'DPE (Diagnostic de Performance Énergétique)', docs)
    individuels = [d for d in candidats if est_dpe_individuel(d)]
    if individuels:
        document, _ = choisir_dpe(individuels, date_acte)
        return document
    return candidats[0] if candidats else None

def _blocage_reglementaire(id_locataire, id_bien, bien, dpe, erreur, date_acte, champ_date=None):
    """Documentation retirée de la version publique."""
    id_doc = (dpe or {}).get('id_document')
    validite = evaluer_validite_dpe(dpe, date_acte) if dpe else None
    if CONSIGNE_IMPORT in (erreur or ''):
        url = url_for('baux.baux_importer', id_locataire=id_locataire)
        libelle = "Importer un bail signé"
    elif validite and validite['cause'] == 'acte':
        if champ_date:
            erreur = (f"Date de l'acte absente : renseignez le champ « {champ_date} » "
                      "du formulaire de signature.")
            url = url_for('baux.baux_liste', id_locataire=id_locataire)
            libelle = "Revenir au formulaire de signature"
        else:
            url = url_for('baux.bail_assistant', id_locataire=id_locataire, etape='dates')
            libelle = "Renseigner la date de conclusion"
    elif id_doc and not ('Interdiction de location' in (erreur or '')) and (
            not est_dpe_individuel(dpe) or validite['statut'] != 'valide'):
        url = url_for('documents.documents_modifier', id_document=id_doc)
        libelle = "Corriger la fiche du document DPE"
    else:
        url = url_for('biens.biens_modifier', id_bien=id_bien)
        libelle = "Mettre à jour le DPE du bien"
    return {'message': erreur, 'url': url, 'lien_libelle': libelle}

def _refus_dpe(id_locataire, id_bien, bien, dpe, erreur, date_acte, destination, champ_date=None):
    """Documentation retirée de la version publique."""
    return _refus_avec_lien(_blocage_reglementaire(
        id_locataire, id_bien, bien, dpe, erreur, date_acte, champ_date), destination)

def _avertissements_dpe_bail(loc, date_acte):
    """Documentation retirée de la version publique."""
    id_bien = (loc or {}).get('id_bien_affecte') or (loc or {}).get('id_bien')
    dpe = _dpe_du_bien(id_bien, date_acte) if id_bien else None
    if dpe and nom_evoque_collectif(dpe):
        piece = dpe.get('nom_affiche') or dpe.get('nom_fichier') or dpe.get('id_document')
        return [f"Le nom de la pièce DPE retenue ({piece}) évoque un DPE collectif. Le type du document "
                "fait foi et le contrôle passe : vérifiez que c'est bien le DPE du logement."]
    return []

def _valider_dpe_bail(id_locataire, id_bien, bien, dpe, loc):
    """Documentation retirée de la version publique."""
    classe = ((bien or {}).get('dpe_classe') or '').strip().upper()
    if classe in ('E', 'F', 'G') and loc is not None and 'territoire_irl' not in loc:
        loc = {**loc, 'territoire_irl': territoire_contrat_irl(id_locataire)}
    return valider_reglementaire_bail(id_bien, bien, dpe, loc)

def _blocage_dpe_import(id_locataire, loc, date_signature):
    """Documentation retirée de la version publique."""
    acte = _validite._date_iso((date_signature or '').strip())
    if acte is None:
        return {'message': "Date de signature requise : renseignez le champ « Date de signature » "
                           "du formulaire d'import (date réelle de signature du bail).",
                'url': url_for('baux.baux_importer', id_locataire=id_locataire),
                'lien_libelle': "Revenir au formulaire d'import"}
    if acte < _validite.aujourd_hui():
        return None
    id_bien = (loc or {}).get('id_bien_affecte') or (loc or {}).get('id_bien')
    bien = dict(fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien,)) or {}) if id_bien else {}
    contexte = {**(loc or {}), 'date_signature': acte.isoformat(),
                'type_lot': bien.get('type_lot') or (loc or {}).get('type_lot'),
                'regime_location': bien.get('regime_location') or (loc or {}).get('regime_location')}
    dpe = _dpe_du_bien(id_bien, acte.isoformat())
    erreur = _valider_dpe_bail(id_locataire, id_bien, bien, dpe, contexte)
    if not erreur:
        return None
    return _blocage_reglementaire(id_locataire, id_bien, bien, dpe, erreur, acte.isoformat())

def _bail_pour_controle(id_locataire, id_bail, bail):
    """Documentation retirée de la version publique."""
    if bail or id_bail:
        return bail
    return get_dernier_bail_conclu(id_locataire)

def _acte_neuf(bail):
    """Documentation retirée de la version publique."""
    return not bail or (dict(bail).get('statut') or '') == 'Brouillon'

def _diagnostic_generation_bail(id_locataire, loc=None, date_acte=None):
    """Documentation retirée de la version publique."""
    if loc is None:
        loc = get_locataire_pour_avis(id_locataire)
    blocages = []
    if not loc:
        return blocages

    id_bien = loc.get('id_bien_affecte') or loc.get('id_bien')
    if not id_bien:
        blocages.append({
            'message': "Ce locataire n'a pas de bien affecté. Un bail ne peut "
                       "être généré sans logement associé.",
            'url': url_for('locataires.locataires_modifier',
                           id_locataire=id_locataire),
            'lien_libelle': "Associer un bien",
        })
        return blocages

    bien = dict(fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien,)) or {})
    if not bien:
        blocages.append({
            'message': "Le bien affecté à ce locataire est introuvable en base.",
            'url': url_for('locataires.locataires_modifier',
                           id_locataire=id_locataire),
            'lien_libelle': "Vérifier le bien affecté",
        })
        return blocages

    if (bien.get('type_lot') or '').lower() in ('parking', 'garage', 'box'):
        return [{'message': 'Le contexte du stationnement doit être qualifié avant génération.',
                 'url': url_for('baux.bail_telecharger', id_locataire=id_locataire),
                 'lien_libelle': 'Préciser le contexte et vérifier le contrat'}]

    refus = sans_modele({**loc, 'type_lot': bien.get('type_lot'), 'regime_location': bien.get('regime_location'),
                         'contexte_stationnement': 'autonome'})
    if refus:
        return [{'message': refus, 'url': url_for('biens.biens_modifier', id_bien=id_bien),
                 'lien_libelle': 'Vérifier le régime du bien'}]

    date_acte = date_acte if date_acte is not None else loc.get('date_signature')
    try:
        date.fromisoformat(date_acte or '')
    except (TypeError, ValueError):
        return [{
            'message': "Renseignez une date prévue de conclusion valide pour vérifier le DPE à cette date.",
            'url': url_for('baux.bail_assistant', id_locataire=id_locataire, etape='dates'),
            'lien_libelle': "Renseigner la date de conclusion",
        }]
    dpe = _dpe_du_bien(id_bien, date_acte)
    erreur = _valider_dpe_bail(id_locataire, id_bien, bien, dpe,
                               {**loc, 'date_signature': date_acte})
    if erreur:
        blocages.append(_blocage_reglementaire(id_locataire, id_bien, bien, dpe, erreur, date_acte))
    return blocages

def _flash_blocage(blocage):
    """Documentation retirée de la version publique."""
    message = escape(blocage['message'])
    lien = Markup(
        '<a href="{url}" class="alert-link">{libelle}</a>'
    ).format(url=blocage['url'], libelle=blocage['lien_libelle'])
    flash(Markup('%s &rarr; %s') % (message, lien), 'danger')

def _refus_avec_lien(blocage, destination):
    """Documentation retirée de la version publique."""
    if est_navigation_unifiee():
        bloc = render_template(
            '_navigation_refus_lien.html', action=request.path, url=blocage['url'], libelle=blocage['lien_libelle'],
            nav_formulaire=request.form.get('nav_formulaire') or request.headers.get('X-Nav-Formulaire', ''))
        return reponse_navigation('refus', destination, messages=[blocage['message']], formulaire_html=bloc)
    _flash_blocage(blocage)
    return redirect(destination)

_RETOURS_BAIL_RECONSTITUE = {
    'echeance': 'baux.bail_echeance',
    'reconduction': 'baux.acte_reconduction_tacite_apercu',
    'renouveler': 'baux.bail_renouveler',
}

def _destination_bail_reconstitue(id_locataire, retour):
    """Documentation retirée de la version publique."""
    return url_for(_RETOURS_BAIL_RECONSTITUE.get(retour or '', 'baux.bail_echeance'), id_locataire=id_locataire)

def _lien_regime_bien_a_renseigner(id_locataire, id_bien):
    """Documentation retirée de la version publique."""
    if id_bien:
        return url_for('biens.biens_modifier', id_bien=id_bien), "Renseigner le régime du bien"
    return url_for('locataires.locataires_modifier', id_locataire=id_locataire), "Affecter un bien au locataire"

def _refus_bail_a_creer(id_locataire, bail_actuel, retour):
    """Documentation retirée de la version publique."""
    destination = _destination_bail_reconstitue(id_locataire, retour)
    if bail_actuel.get('regime_a_renseigner'):
        url, libelle = _lien_regime_bien_a_renseigner(id_locataire, bail_actuel.get('id_bien'))
        message = ("Le bail de ce locataire n'est pas enregistré et le régime du bien (location vide, meublée, "
                   "commerciale…) n'est pas renseigné : rien n'a été écrit.")
    else:
        url, libelle = destination, "Créer le bail depuis la fiche"
        message = ("Le bail de ce locataire n'est pas enregistré (il est seulement reconstitué à partir de sa fiche) : "
                   "rien n'a été écrit. Créez-le d'abord avec le bouton « Créer le bail depuis la fiche ».")
    return _refus_avec_lien({'message': message, 'url': url, 'lien_libelle': libelle}, destination)

@bp.route('/locataire/<id_locataire>/bail/creer-depuis-fiche', methods=['POST'])
def bail_creer_depuis_fiche(id_locataire):
    """Documentation retirée de la version publique."""
    if not get_locataire(id_locataire):
        abort(404)
    retour = request.form.get('retour', '')
    destination = _destination_bail_reconstitue(id_locataire, retour)
    try:
        id_bail = materialiser_bail_legacy(id_locataire, ip_source=request.remote_addr or '')
    except BailLegacyRefuse as refus:
        url, libelle = _lien_regime_bien_a_renseigner(id_locataire, refus.id_bien)
        return _refus_avec_lien({'message': refus.message, 'url': url, 'lien_libelle': libelle}, destination)
    if id_bail:
        flash(f"Bail créé à partir de la fiche du locataire (n°{id_bail}, version 1). Vérifiez-le dans la liste des baux.",
              'success')
        if est_navigation_unifiee():

            return reponse_navigation('succes', nav_url('baux.baux_liste', id_locataire=id_locataire, nav_conserver_retour=True))
    else:
        flash("Rien à créer : un bail est déjà enregistré pour ce locataire, ou les dates d'entrée et d'expiration de sa "
              "fiche ne sont pas toutes deux renseignées.", 'info')
        if est_navigation_unifiee():
            return reponse_navigation('refus', destination)
    return redirect(destination)

def _donnees_du_contrat(id_locataire, loc):
    """Documentation retirée de la version publique."""
    from db.indexation_commerciale import lire_references
    from db.indexation_garage import clause_du_contrat, lire_clauses
    from services.generation_bail import construire_contexte_bail, indice_du_contrat, clause_revision
    with get_db_context() as conn:
        references = lire_references(conn, id_locataire)
        clauses_garage = lire_clauses(conn, id_locataire)
    id_bien = loc.get('id_bien_affecte') or loc.get('id_bien')
    bien = dict(fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien,)) or {})
    for champ in ('indice_revision', 'type_lot', 'regime_location'):
        loc[champ] = loc.get(champ) or bien.get(champ)
    saisi = request.values.get('contexte_stationnement', '')
    qualifie = {**loc, 'contexte_stationnement': saisi or 'autonome'}
    ctx = construire_contexte_bail(qualifie)
    if ctx['is_parking']:
        jour = loc.get('date_signature') or loc.get('date_debut') or loc.get('date_entree_bail') or ''
        references = clause_du_contrat(clauses_garage, str(jour)[:10])
    loc['references_indexation'] = references
    clause = None
    if ctx['is_parking'] or ctx['is_commercial']:
        clause = clause_revision(indice_du_contrat(loc, references, ctx['is_parking']), ctx['is_parking'],
                                 loc.get('periodicite_revision') or 'Annuelle',
                                 bool((references or {}).get('forfait_revise')), loc.get('regime_location'))
    return {'parking_seul': ctx['is_parking'], 'clause_revision': clause, 'commercial': ctx['is_commercial'],
            'sans_modele': sans_modele(qualifie)}

def _rendre_apercu(loc, donnees, **contexte):
    """Documentation retirée de la version publique."""
    sans_apercu = donnees['sans_modele'] or donnees['commercial']
    return _rendre_fiche('bail_sans_apercu.html' if sans_apercu else 'bail_apercu.html', loc=loc, **contexte, **donnees)

@bp.route('/bail/<id_locataire>')
def bail_apercu(id_locataire):
    loc = get_locataire_pour_avis(id_locataire)
    if not loc:
        abort(404)
    today   = date.today().strftime('%d/%m/%Y')
    id_bail = request.args.get('id_bail', type=int)
    bail    = get_bail(id_bail) if id_bail else get_bail_actif(id_locataire)
    loc_context = _fusionner_locataire_et_bail(loc, bail)
    acte_neuf = _acte_neuf(_bail_pour_controle(id_locataire, id_bail, bail))

    blocages = _diagnostic_generation_bail(
        id_locataire, loc=loc_context,
        date_acte=None if acte_neuf else _validite.aujourd_hui().isoformat())
    impression_bloquee = acte_neuf and bool(blocages)
    return _rendre_apercu(loc_context, _donnees_du_contrat(id_locataire, loc_context), today=today, bail=bail,
                          avertissement_dpe=bool(blocages) and not acte_neuf,
                          blocages_dpe=blocages, impression_bloquee=impression_bloquee)

@bp.route('/bail/<id_locataire>/telecharger')
def bail_telecharger(id_locataire):
    """Documentation retirée de la version publique."""

    if not get_locataire_pour_avis(id_locataire):
        abort(404, description="Ce locataire ou ce bail n'existe pas ou a été supprimé.")
    try:
        return _bail_telecharger_inner(id_locataire)
    except sqlite3.OperationalError as e:
        logging.error(f"Erreur base de données génération bail {id_locataire} : {e}")
        flash(
            "Erreur technique de base de données pendant la génération du bail. "
            "Réessayez ; si le problème persiste, consultez le journal technique "
            "(Paramètres > Traçabilité).",
            'danger',
        )
        return redirect(url_for('dashboard.index'))
    except Exception as e:

        logging.critical(f"Erreur inattendue génération bail {id_locataire} : {e}", exc_info=True)
        loc = get_locataire_pour_avis(id_locataire)
        identite = (loc or {}).get('identite_complete') or id_locataire
        flash(
            f"Erreur technique inattendue pendant la génération du bail de "
            f"{identite}. Réessayez ; si le problème persiste, consultez le "
            f"journal technique (Paramètres > Traçabilité).",
            'danger',
        )
        return redirect(url_for('dashboard.index'))

def _bail_telecharger_inner(id_locataire, bail_data=None, filename_suffix=''):
    """Documentation retirée de la version publique."""
    loc_source = get_locataire_pour_avis(id_locataire)
    if not loc_source:
        abort(404)
    fallback_url = url_for('baux.baux_liste', id_locataire=id_locataire,
                           id_bail=request.args.get('id_bail', type=int))
    id_bail = request.args.get('id_bail', type=int)
    bail = bail_data or (get_bail(id_bail) if id_bail else get_bail_actif(id_locataire))
    loc = _fusionner_locataire_et_bail(loc_source, bail)

    id_bien = loc.get('id_bien_affecte') or loc.get('id_bien')

    bien = dict(fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien,)) or {}) if id_bien else {}

    from services.generation_bail import construire_contexte_bail, date_conclusion_bail
    loc['type_lot'] = bien.get('type_lot') or loc.get('type_lot')
    loc['regime_location'] = bien.get('regime_location') or loc.get('regime_location')
    stationnement = (loc.get('type_lot') or '').lower() in ('parking', 'garage', 'box', 'cave', 'cellier')

    saisie_qualif = request.form if request.method == 'POST' else request.args
    contexte_saisi = request.values.get('contexte_stationnement', '')
    if stationnement and contexte_saisi in ('autonome', 'annexe_habitation'):
        loc['contexte_stationnement'] = contexte_saisi
        loc['parking_sans_chauffage_refroidissement'] = request.values.get('sans_chauffage_refroidissement') == 'oui'
    try:
        date_conclusion_bail(loc)
        date_conclusion_requise = False
    except ValueError:
        date_conclusion_requise = True
    if request.values.get('date_conclusion') and date_conclusion_requise:
        loc['date_signature'] = request.values['date_conclusion']
    ctx = construire_contexte_bail(loc)
    _donnees_du_contrat(id_locataire, loc)
    erreur_qualification = ''
    refus_modele = '' if stationnement and not contexte_saisi else sans_modele(loc)
    if refus_modele:
        return _rendre_fiche('bail_sans_apercu.html', fiche_etat_saisie='propre', loc=loc, sans_modele=refus_modele)
    if stationnement and not contexte_saisi:
        erreur_qualification = 'Précisez si le stationnement est loué indépendamment ou comme accessoire d’un logement.'
    elif contexte_saisi == 'autonome' and loc.get('regime_location') == 'Meublé':
        erreur_qualification = 'Le régime Meublé est incohérent avec ce modèle autonome. Vérifiez le régime du bien.'
    if not ctx['is_parking'] and not ctx['is_commercial']:
        try:
            date_conclusion_bail(loc)
        except ValueError as exc:

            message_date = message_pour_utilisateur(exc)
            erreur_qualification = erreur_qualification or message_date
    if erreur_qualification:
        return render_template('bail_generation_qualification.html', loc=loc,
                               stationnement=stationnement, erreur=erreur_qualification,
                               retour=fallback_url, saisie=saisie_qualif,
                               date_conclusion_requise=date_conclusion_requise)

    controle_dpe = bail_data is not None or _acte_neuf(
        _bail_pour_controle(id_locataire, id_bail, bail))
    dpe = _dpe_du_bien(id_bien, loc.get('date_signature')) if controle_dpe else None

    erreur = _valider_dpe_bail(id_locataire, id_bien, bien, dpe, loc) if controle_dpe else None
    if erreur:
        if id_bien:
            _flash_blocage(_blocage_reglementaire(
                id_locataire, id_bien, bien, dpe, erreur, loc.get('date_signature')))
        else:
            flash(erreur, 'danger')
        return redirect(fallback_url)

    try:
        base_url = request.url_root.rstrip('/')
    except Exception:  # noqa: BLE001 — hors contexte requête
        base_url = ''
    buf, filename = generer_docx_bail(
        loc, bien, id_locataire,
        filename_suffix=filename_suffix,
        base_url=base_url,
        secret_key=current_app.secret_key,
    )
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )

@bp.route('/baux')
def baux_global():
    """Documentation retirée de la version publique."""
    page      = safe_int(request.args.get('page'), 1)
    recherche = request.args.get('q', '').strip()
    statut    = request.args.get('statut', '')
    baux_all  = get_baux_tous(statut if statut else None)
    stats     = get_stats_baux()
    locataires = get_locataires('Actif')
    if recherche:
        r = recherche.lower()
        baux_all = [b for b in baux_all
                    if r in (b.get('id_locataire') or '').lower()
                    or r in (b.get('type_bail') or '').lower()
                    or r in (b.get('statut') or '').lower()]
    baux, pg = paginer(baux_all, page, par_page=25)
    return _rendre_fiche('baux_global.html',
                           baux=baux, pg=pg, stats=stats,
                           statut_filtre=statut,
                           locataires=locataires,
                           recherche=recherche, placeholder="Rechercher un bail…",
                           today_date=date.today().isoformat())

@bp.route('/locataire/<id_locataire>/baux')
def baux_liste(id_locataire):
    """Documentation retirée de la version publique."""
    loc   = get_locataire(id_locataire)
    if not loc:
        abort(404)
    baux  = get_baux_locataire(id_locataire)
    actif = get_bail_actif(id_locataire)

    docs_bail = [d for d in get_documents_locataire(id_locataire)
                 if d.get('categorie') == 'bail']
    return _rendre_fiche('baux_liste.html',
                           loc=loc, baux=baux, bail_actif=actif,
                           docs_bail=docs_bail,
                           today_date=date.today().isoformat())

_ASSISTANT_ETAPES = ('bien-locataire', 'regime', 'dates', 'controles', 'sortie')

def _assistant_diagnostic_regime(loc):
    """Documentation retirée de la version publique."""
    contexte = construire_contexte_bail(loc)
    incoherences = []
    type_lot_absent = not (loc.get('type_lot') or '').strip()
    regime_absent = not (loc.get('regime_location') or '').strip()

    if ((loc.get('type_lot') or '').lower() in ('parking', 'garage', 'box', 'cave', 'cellier')
            and loc.get('regime_location') == 'Meublé'):
        incoherences.append(
            "Ce lot est un emplacement (parking, garage, box…) mais le régime "
            "« Meublé » est renseigné. Le régime meublé ne s'applique pas : le "
            "bail sera généré comme location d'emplacement."
        )
    if contexte['is_commercial'] and contexte['zone_tendue']:
        incoherences.append(
            "Ce lot est commercial : l'encadrement des loyers en zone tendue "
            "(logement d'habitation) ne s'y applique pas."
        )
    return {
        'contexte': contexte,
        'incoherences': incoherences,
        'type_lot_absent': type_lot_absent,
        'regime_absent': regime_absent,
    }

@bp.route('/locataire/<id_locataire>/bail/assistant')
def bail_assistant(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire_pour_avis(id_locataire)
    if not loc:
        abort(404)
    loc = dict(loc)

    etape = (request.args.get('etape') or 'bien-locataire').strip()
    if etape not in _ASSISTANT_ETAPES:
        etape = 'bien-locataire'

    cle_dates = f'assistant_bail_dates_{id_locataire}'
    if etape == 'bien-locataire':
        session.pop(cle_dates, None)
    dates_session = dict(session.get(cle_dates) or {})
    for champ in ('date_debut', 'date_fin', 'date_conclusion'):
        if champ in request.args:
            dates_session[champ] = request.args[champ].strip()
    session[cle_dates] = dates_session

    diag_regime = _assistant_diagnostic_regime(loc)
    blocages = _diagnostic_generation_bail(
        id_locataire, loc=loc, date_acte=dates_session.get('date_conclusion') or '')
    bail_actif = get_bail_actif(id_locataire)

    dates = {
        'date_debut': dates_session.get('date_debut', loc.get('date_entree_bail') or ''),
        'date_fin': dates_session.get('date_fin', loc.get('date_expiration_bail') or ''),
        'date_conclusion': dates_session.get('date_conclusion') or '',
    }

    if etape in ('controles', 'sortie'):
        refus_dates = _refus_dates_bail(dates['date_debut'], dates['date_fin'])
        if refus_dates:
            flash(refus_dates, 'danger')
            etape = 'dates'

    etape_regime_utile = bool(
        diag_regime['type_lot_absent']
        or diag_regime['regime_absent']
        or diag_regime['incoherences']
    )

    return _rendre_fiche(
        'bail_assistant.html',
        loc=loc,
        etape=etape,
        etapes=_ASSISTANT_ETAPES,
        diag_regime=diag_regime,
        etape_regime_utile=etape_regime_utile,
        blocages=blocages,
        avertissements=_avertissements_dpe_bail(
            loc, dates_session.get('date_conclusion') or ''),
        bail_actif=bail_actif,
        dates=dates,
        today_date=date.today().isoformat(),
    )

@bp.route('/locataire/<id_locataire>/bail/echeance')
def bail_echeance(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire_pour_avis(id_locataire)
    if not loc:
        abort(404)
    loc = dict(loc)
    bail_actuel = get_bail_en_cours(id_locataire)

    eligible_reconduction, motif_reconduction = (
        _calculer_eligibilite_reconduction_tacite(loc, bail_actuel)
    )

    irl_ctx = _calculer_irl_pre_remplissage(loc, bail_actuel)
    revision_disponible = bool(irl_ctx and irl_ctx.get('loyer_indexe_suggere_cents'))

    if irl_ctx and irl_ctx.get('commercial'):

        recommandation = 'reconduction'
        recommandation_motif = irl_ctx['message']
    elif revision_disponible:
        recommandation = 'renouvellement'
        recommandation_motif = (
            "Une indexation IRL est disponible pour ce bail : le renouvellement "
            "structuré permet d'enregistrer le nouveau loyer et de chaîner les "
            "versions du bail."
        )
    else:
        recommandation = 'reconduction'
        recommandation_motif = (
            "Aucune révision de loyer n'est due à cette échéance. Un simple "
            "courrier d'information de reconduction tacite suffit ; le bail se "
            "poursuit automatiquement aux mêmes conditions."
        )

    return _rendre_fiche(
        'bail_echeance.html',
        loc=loc,
        bail_actuel=bail_actuel,
        loyer_appele=_loyer_appele_affiche(loc, bail_actuel),
        eligible_reconduction=eligible_reconduction,
        motif_reconduction=motif_reconduction,
        irl_ctx=irl_ctx,
        revision_disponible=revision_disponible,
        recommandation=recommandation,
        recommandation_motif=recommandation_motif,
    )

@bp.route('/locataire/<id_locataire>/baux/generer', methods=['POST'])
def baux_generer(id_locataire):
    """Documentation retirée de la version publique."""
    flash(
        "Le workflow a evolue : utilisez les actions Generer un apercu, Telecharger a faire signer ou Enregistrer comme brouillon.",
        'info'
    )
    return redirect(url_for('baux.baux_liste', id_locataire=id_locataire))

@bp.route('/locataire/<id_locataire>/baux/apercu-ephemere', methods=['POST'])
def baux_apercu_ephemere(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire_pour_avis(id_locataire)
    if not loc:
        abort(404)
    date_debut, date_fin, erreur = _lire_dates_bail_formulaire(
        id_locataire,
        "La date de debut est obligatoire pour generer un apercu.",
    )
    if erreur:
        return erreur
    bail_data = _construire_bail_ephemere(loc, date_debut, date_fin)
    bail_data['date_signature'] = request.form.get('date_conclusion', '').strip()
    loc_context = _fusionner_locataire_et_bail(loc, bail_data)
    loc_context['date_signature'] = bail_data['date_signature']
    blocages = _diagnostic_generation_bail(id_locataire, loc=loc_context)
    return _rendre_apercu(
        loc_context, _donnees_du_contrat(id_locataire, loc_context), fiche_etat_saisie='propre',
        today=date.today().strftime('%d/%m/%Y'),
        bail=bail_data,
        ephemere=True,
        blocages_dpe=blocages,
        impression_bloquee=bool(blocages),
    )

@bp.route('/locataire/<id_locataire>/baux/telecharger-ephemere', methods=['POST'])
def baux_telecharger_ephemere(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire_pour_avis(id_locataire)
    if not loc:
        abort(404)
    date_debut, date_fin, erreur = _lire_dates_bail_formulaire(
        id_locataire,
        "La date de debut est obligatoire pour telecharger le bail.",
    )
    if erreur:
        return erreur

    bail_data = _construire_bail_ephemere(loc, date_debut, date_fin)
    return _bail_telecharger_inner(
        id_locataire,
        bail_data=bail_data,
        filename_suffix='a-signer',
    )

@bp.route('/locataire/<id_locataire>/baux/enregistrer-brouillon', methods=['POST'])
def baux_enregistrer_brouillon(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire(id_locataire)
    if not loc:
        abort(404)
    date_debut, date_fin, erreur = _lire_dates_bail_formulaire(
        id_locataire,
        "La date de debut est obligatoire pour enregistrer un brouillon.",
    )
    if erreur:
        return erreur
    date_conclusion = request.form.get('date_conclusion', '').strip()
    try:
        date.fromisoformat(date_conclusion)
    except ValueError:
        flash("Renseignez une date prévue de conclusion valide avant d'enregistrer le brouillon.", 'danger')
        return redirect(url_for('baux.bail_assistant', id_locataire=id_locataire, etape='dates'))
    id_bien = loc.get('id_bien_affecte') or loc.get('id_bien')
    bien = dict(fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien,)) or {}) if id_bien else {}
    dpe_brouillon = _dpe_du_bien(id_bien, date_conclusion)
    erreur_dpe = _valider_dpe_bail(
        id_locataire, id_bien, bien, dpe_brouillon, {**loc, 'date_signature': date_conclusion})
    if erreur_dpe:
        return _refus_dpe(id_locataire, id_bien, bien, dpe_brouillon, erreur_dpe, date_conclusion,
                          url_for('baux.bail_assistant', id_locataire=id_locataire, etape='controles'))
    id_bail = creer_bail_record(id_locataire, type_bail='Nouveau', date_debut=date_debut, date_fin=date_fin)
    bail_cree = get_bail(id_bail)
    version = bail_cree['version'] if bail_cree else '?'
    flash(
        f"Brouillon v{version} enregistre. Vous pouvez le modifier, le telecharger, ou l'importer signe plus tard.",
        'success'
    )

    _avert_regime = _incoherence_regime_bail(loc.get('id_bien_affecte'))
    if _avert_regime:
        flash(_avert_regime, 'warning')
    enregistrer_action(
        'generation_bail_brouillon',
        'bail',
        str(id_bail),
        f"Brouillon v{version} cree pour {loc['identite_complete']}",
        ip_source=request.remote_addr,
    )
    return redirect(url_for('baux.baux_liste', id_locataire=id_locataire))

def _refus_renouvellement_a_signer(id_locataire):
    """Documentation retirée de la version publique."""
    en_attente = fetchone("SELECT 1 AS n FROM baux WHERE id_locataire = ? AND type_bail = 'Renouvellement' "
                          "AND statut = 'Brouillon' AND COALESCE(date_generation, '') != ''", (id_locataire,))
    return ("Un renouvellement attend sa signature : marquez-le signé, ou supprimez-le, puis importez le PDF."
            if en_attente else None)

@bp.route('/locataire/<id_locataire>/baux/importer', methods=['GET', 'POST'])
def baux_importer(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire(id_locataire)
    if not loc:
        abort(404)
    if request.method == 'POST':
        f = request.form

        refus_dates = (_refus_dates_bail(f.get('date_debut'), f.get('date_fin'))
                       or _refus_renouvellement_a_signer(id_locataire))
        if refus_dates:
            joint = request.files.get('fichier_bail')
            if joint and joint.filename:
                refus_dates += " Votre fichier n'a pas été gardé : choisissez-le de nouveau."
            flash(refus_dates, 'danger')
            return _rendre_fiche(
                'bail_import_form.html', fiche_etat_saisie='refus', loc=loc,
                badge_provenance_import=_badge_provenance_bail('reprise_non_prouvee'),
            )

        blocage_dpe = _blocage_dpe_import(id_locataire, loc, f.get('date_signature'))
        if blocage_dpe:
            if est_navigation_unifiee():
                return _refus_avec_lien(blocage_dpe, url_for('baux.baux_importer', id_locataire=id_locataire))
            _flash_blocage(blocage_dpe)
            return _rendre_fiche(
                'bail_import_form.html', fiche_etat_saisie='refus', loc=loc,
                badge_provenance_import=_badge_provenance_bail('reprise_non_prouvee'),
            )

        try:
            verifier_periode_libre_pour_import(id_locataire, f.get('date_debut', ''), f.get('date_fin', ''))
        except ValueError as exc:
            refus_periode = message_pour_utilisateur(exc)
            joint = request.files.get('fichier_bail')
            if joint and joint.filename:
                refus_periode += " Votre fichier n'a pas été gardé : choisissez-le de nouveau."
            flash(refus_periode, 'danger')
            return _rendre_fiche(
                'bail_import_form.html', fiche_etat_saisie='refus', loc=loc,
                badge_provenance_import=_badge_provenance_bail('reprise_non_prouvee'),
            )

        chemin_fichier = ''
        nom_fichier_bail = ''
        fichier = request.files.get('fichier_bail')
        if fichier and fichier.filename:

            fichier.seek(0, 2)
            taille = fichier.tell()
            fichier.seek(0)
            if taille > 10 * 1024 * 1024:
                logging.warning(
                    f"Upload bail import locataire {id_locataire} : "
                    f"fichier volumineux {taille / 1024 / 1024:.1f} Mo"
                )
            try:
                nom_fichier_bail, chemin_fichier = save_uploaded_file(
                    fichier,
                    'docs_locataire',
                    id_locataire,
                    sous_dossier='bail',
                )
            except ValueError as exc:

                flash(message_pour_utilisateur(exc), 'danger')
                return _rendre_fiche(
                    'bail_import_form.html', fiche_etat_saisie='refus', loc=loc,
                    badge_provenance_import=_badge_provenance_bail('reprise_non_prouvee'),
                )
            if not chemin_fichier:
                flash("Format de fichier non accepté (PDF, DOCX, JPG, PNG uniquement).", 'warning')

        try:
            new_id, nb_remplaces = importer_bail_ancien(
                id_locataire,
                date_debut     = f.get('date_debut', ''),
                date_fin       = f.get('date_fin', ''),
                date_signature = f.get('date_signature', ''),
                notes          = f.get('notes', ''),
                chemin_fichier = chemin_fichier,
            )
        except ValueError as exc:
            if chemin_fichier:
                return resultat_a_verifier(
                    f'bail_import_form:1:{id_locataire}',
                    url_for('baux.baux_importer', id_locataire=id_locataire),
                    url_for('baux.baux_liste', id_locataire=id_locataire))
            flash(message_pour_utilisateur(exc), 'danger')
            return _rendre_fiche(
                'bail_import_form.html', fiche_etat_saisie='refus', loc=loc,
                badge_provenance_import=_badge_provenance_bail('reprise_non_prouvee'),
            )

        if chemin_fichier and nom_fichier_bail:
            ajouter_document_locataire(
                id_locataire, 'bail', nom_fichier_bail, chemin_fichier,
                notes=f'Bail importé (bail #{new_id})'
            )

        flash('Bail importé avec succès.', 'success')
        if nb_remplaces:
            flash(
                f"Le bail auto-généré précédent a été remplacé par votre bail importé.",
                'info'
            )
        if est_navigation_unifiee():
            return reponse_navigation('succes', nav_url('baux.baux_liste', id_locataire=id_locataire, nav_conserver_retour=True))
        return redirect(url_for('baux.baux_liste', id_locataire=id_locataire))
    return _rendre_fiche(
        'bail_import_form.html', loc=loc,
        badge_provenance_import=_badge_provenance_bail('reprise_non_prouvee'),
    )

MESSAGE_HAUSSE_AU_RENOUVELLEMENT = (
    "Au renouvellement, le loyer ne peut être réévalué que s'il est manifestement sous-évalué, sur proposition faite "
    "six mois au moins avant le terme (loi du 6 juillet 1989, art. 17-2), et la hausse s'étale. Saisissez le loyer "
    "de la première année.")

def _date_ou_none(valeur):
    try:
        return date.fromisoformat(str(valeur or '').strip()[:10])
    except ValueError:
        return None

def _appele_aujourdhui(loc):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        fiche = fiche_pour_mois(conn, loc, date.today().strftime('%Y-%m'))
    return get_montants_appel_locataire(fiche)

def _loyer_appele_affiche(loc, bail_actuel):
    """Documentation retirée de la version publique."""
    try:
        loyer = _appele_aujourdhui(loc)[0]
    except (TypeError, ValueError) as exc:
        flash(message_pour_utilisateur(exc), 'warning')
        loyer = get_montants_appel_locataire(loc)[0]
    return loyer or int((bail_actuel and bail_actuel.get('loyer_hc_bail')) or 0)

def _montant_ou_inchange(saisie, inchange, nom):
    """Documentation retirée de la version publique."""
    if not (saisie or '').strip():
        return inchange
    centimes = euros_to_cents_ou_none(saisie)
    if centimes is None or centimes < 0:
        raise RefusMetier(f"Montant de {nom} illisible : « {saisie.strip()} ». Saisissez un montant, par exemple 750,00.")
    return centimes

def _hausse_au_renouvellement(id_bien, regime_bail, ancien, nouveau):
    """Documentation retirée de la version publique."""
    if not ancien or nouveau <= ancien:
        return None, None
    bien = fetchone("SELECT dpe_classe, regime_location FROM biens WHERE id_bien = ?", (id_bien,)) if id_bien else None
    bien = dict(bien or {})
    if est_regime_commercial(regime_bail or bien.get('regime_location') or ''):
        return None, None
    dpe = bien.get('dpe_classe') or ''
    if revision_bloquee_dpe(dpe, (nouveau - ancien) * 100 / ancien, False):
        return f"Hausse de loyer refusée : DPE {dpe}. {DPE_GEL_TEXTE}", None
    return None, MESSAGE_HAUSSE_AU_RENOUVELLEMENT

def _signaler_mois_deja_appeles(id_locataire, debut, ancien, nouveau):
    """Documentation retirée de la version publique."""

    reference = debut - timedelta(days=1) if debut.day == 1 else debut
    with get_db_context() as conn:
        rappel = rappel_flux_deja_appeles(conn, id_locataire, reference, ancien, nouveau)
    if rappel['mois']:
        flash("Loyers déjà appelés, non réécrits : " + ", ".join(mois_en_lettres(m) for m in rappel['mois'])
              + f". Écart total hors charges : {montant_fr(rappel['montant'])}.", 'warning')

def _annoncer_effet(bail, loc, ecrits, appele_avant):
    """Documentation retirée de la version publique."""
    debut = _date_ou_none(bail['date_debut'])
    if not debut:
        flash("Sans date de début, le nouveau loyer de ce bail ne sera pas appelé.", 'warning')
        return
    mois = mois_en_lettres(_mois_d_effet(debut))
    if any(e['id_locataire'] == bail['id_locataire'] for e in ecrits or []):
        flash(f"Le nouveau loyer de {montant_fr(bail['loyer_hc_bail'])} est inscrit sur la fiche : il est appelé à "
              f"partir de {mois}.", 'info')
    elif debut > date.today():
        flash(f"Le nouveau loyer sera appelé à partir de {mois}.", 'info')
    else:
        flash("La fiche du locataire n'a pas été mise à jour avec ce bail : vérifiez son statut et ses montants.",
              'warning')
    _signaler_mois_deja_appeles(bail['id_locataire'], debut, appele_avant, int(bail['loyer_hc_bail'] or 0))

@bp.route('/bail/<int:id_bail>/signer', methods=['POST'])
def bail_signer(id_bail):
    bail = get_bail(id_bail)
    if not bail:
        abort(404)
    date_sig = request.form.get('date_signature', '')
    loc = get_locataire_pour_avis(bail['id_locataire'])
    id_bien = (loc or {}).get('id_bien_affecte') or (loc or {}).get('id_bien')
    bien = dict(fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien,)) or {}) if id_bien else {}

    dpe_signature = _dpe_du_bien(id_bien, date_sig) if _acte_neuf(bail) else None
    erreur_dpe = (_valider_dpe_bail(
        bail['id_locataire'], id_bien, bien, dpe_signature, {**(loc or {}), 'date_signature': date_sig})
        if _acte_neuf(bail) else None)
    if erreur_dpe:
        return _refus_dpe(bail['id_locataire'], id_bien, bien, dpe_signature, erreur_dpe, date_sig,
                          url_for('baux.baux_liste', id_locataire=bail['id_locataire'],
                                  carte_refus=f"bail_signer:{id_bail}"),
                          champ_date="Date de signature")

    renouvellement = (bail.get('type_bail') == 'Renouvellement' and bool(bail.get('date_generation'))
                      and _acte_neuf(bail))
    refus_hausse, rappel_hausse, appele_avant = None, None, 0
    if renouvellement:
        try:
            appele_avant = _appele_aujourdhui(loc or {})[0]
            refus_hausse, rappel_hausse = _hausse_au_renouvellement(
                id_bien, bail['regime_location'], appele_avant, int(bail['loyer_hc_bail'] or 0))
        except (TypeError, ValueError) as exc:
            refus_hausse = message_pour_utilisateur(exc)
    if refus_hausse:
        flash(refus_hausse, 'danger')
        retour = url_for('baux.baux_liste', id_locataire=bail['id_locataire'], carte_refus=f"bail_signer:{id_bail}")
        if est_navigation_unifiee():
            return reponse_navigation('refus', retour)
        return redirect(retour)
    try:
        ecrits = marquer_bail_signe(id_bail, date_sig)
    except ValueError as exc:
        flash(message_pour_utilisateur(exc), 'danger')
        if est_navigation_unifiee():
            return reponse_navigation('refus', url_for('baux.baux_liste', id_locataire=bail['id_locataire'],
                                carte_refus=f"bail_signer:{id_bail}"))
        return redirect(url_for('baux.baux_liste', id_locataire=bail['id_locataire'],
                                carte_refus=f"bail_signer:{id_bail}"))
    flash('Bail marqué comme signé.', 'success')
    if renouvellement:
        _annoncer_effet(bail, loc or {}, ecrits, appele_avant)
        if rappel_hausse:
            flash(rappel_hausse, 'warning')
    enregistrer_action('signature_bail', 'bail', str(id_bail),
                       "Bail marqué comme signé", ip_source=request.remote_addr)
    if est_navigation_unifiee():
        return reponse_navigation('succes', nav_url('baux.baux_liste', id_locataire=bail['id_locataire'], nav_conserver_retour=True))
    return redirect(url_for('baux.baux_liste', id_locataire=bail['id_locataire']))

@bp.route('/bail/<int:id_bail>/archiver', methods=['POST'])
def bail_archiver(id_bail):
    bail = get_bail(id_bail)
    if not bail:
        abort(404)

    enregistrer_action('archivage', 'bail', str(id_bail),
                       f"Bail #{id_bail} archivé pour locataire {bail['id_locataire']}",
                       ip_source=request.remote_addr)
    archiver_bail(id_bail)
    flash('Bail archivé (Remplacé).', 'info')
    if est_navigation_unifiee():
        return reponse_navigation('succes', nav_url('baux.baux_liste', id_locataire=bail['id_locataire'], nav_conserver_retour=True))
    return redirect(url_for('baux.baux_liste', id_locataire=bail['id_locataire']))

@bp.route('/bail/<int:id_bail>/supprimer', methods=['POST'])
def bail_supprimer(id_bail):
    bail = get_bail(id_bail)
    if not bail:
        abort(404)
    id_locataire = bail['id_locataire']

    enregistrer_action('suppression', 'bail', str(id_bail),
                       f"Bail #{id_bail} supprimé pour locataire {id_locataire}",
                       ip_source=request.remote_addr)
    supprimer_bail(id_bail)
    flash('Bail supprimé.', 'warning')
    if est_navigation_unifiee():
        return reponse_navigation('succes', nav_url('baux.baux_liste', id_locataire=id_locataire, nav_conserver_retour=True))
    return redirect(url_for('baux.baux_liste', id_locataire=id_locataire))

@bp.route('/bail/<int:id_bail>/modifier', methods=['GET', 'POST'])
def bail_modifier(id_bail):
    """Documentation retirée de la version publique."""
    bail = get_bail(id_bail)
    if not bail:
        abort(404)
    if bail['statut'] != 'Brouillon':
        flash(
            "Seuls les brouillons peuvent etre modifies. Un bail signe ou importe est immuable juridiquement.",
            'warning'
        )
        if est_navigation_unifiee():
            return reponse_navigation('refus', url_for('baux.baux_liste', id_locataire=bail['id_locataire']))
        return redirect(url_for('baux.baux_liste', id_locataire=bail['id_locataire']))

    loc = get_locataire(bail['id_locataire'])
    if not loc:
        abort(404)

    if request.method == 'POST':
        date_debut = request.form.get('date_debut', '').strip()
        date_fin = request.form.get('date_fin', '').strip()
        notes = request.form.get('notes', '').strip()
        if date_fin and date_debut and date_fin <= date_debut:
            flash("La date de fin doit etre posterieure a la date de debut.", 'danger')
            bail = {**dict(bail), 'date_debut': date_debut, 'date_fin': date_fin, 'notes': notes}
            return _rendre_fiche('bail_modifier_brouillon.html', fiche_etat_saisie='refus', bail=bail, loc=loc)
        if not date_debut:
            flash("La date de debut est obligatoire.", 'danger')
            bail = {**dict(bail), 'date_debut': date_debut, 'date_fin': date_fin, 'notes': notes}
            return _rendre_fiche('bail_modifier_brouillon.html', fiche_etat_saisie='refus', bail=bail, loc=loc)

        ancien_renouvellement = bail['type_bail'] == 'Renouvellement' and not bail['date_generation']
        execute(
            """UPDATE baux
               SET date_debut=?, date_fin=?, date_generation=?, notes=?
               WHERE id_bail=?""",
            (date_debut, date_fin, '' if ancien_renouvellement else date.today().isoformat(), notes, id_bail),
        )
        flash(f"Brouillon v{bail['version']} mis a jour.", 'success')

        _avert_regime = _incoherence_regime_bail(
            loc.get('id_bien_affecte'), regime_bail_existant=bail.get('regime_location'))
        if _avert_regime:
            flash(_avert_regime, 'warning')
        if est_navigation_unifiee():
            return reponse_navigation('succes', nav_url('baux.baux_liste', id_locataire=bail['id_locataire'], nav_conserver_retour=True))
        return redirect(url_for('baux.baux_liste', id_locataire=bail['id_locataire']))

    return _rendre_fiche('bail_modifier_brouillon.html', bail=bail, loc=loc)

def _calculer_irl_pre_remplissage(loc, bail_actuel):
    """Documentation retirée de la version publique."""
    contexte = {
        'message': '',
        'trimestre_ref_utilise': '',
        'trimestre_cible_utilise': '',
        'irl_ref': None,
        'irl_cible': None,
        'loyer_actuel_cents': 0,
        'loyer_indexe_suggere_cents': None,
        'variation_pct': None,
    }

    try:
        loyer_actuel = _appele_aujourdhui(loc)[0] if loc else 0
    except (TypeError, ValueError):
        loyer_actuel = 0
    if not loyer_actuel and bail_actuel and bail_actuel.get('loyer_hc_bail'):
        loyer_actuel = int(bail_actuel['loyer_hc_bail'] or 0)
    contexte['loyer_actuel_cents'] = loyer_actuel

    id_loc = (loc or {}).get('id_locataire')
    ligne_bien = fetchone('SELECT b.regime_location FROM locataires l LEFT JOIN biens b ON b.id_bien=l.id_bien_affecte '
                          'WHERE l.id_locataire=?', (id_loc,)) if id_loc else None
    if ligne_bien and est_regime_commercial(ligne_bien['regime_location']):
        contexte['commercial'] = True
        contexte['message'] = MESSAGE_BAIL_COMMERCIAL
        contexte['lien_references_commerciales'] = url_for('locatif.revision_references_commerciales',
                                                           id_locataire=id_loc)
        return contexte

    trim_ref = ((loc or {}).get('trimestre_irl_ref') or '').strip()
    if not trim_ref:
        contexte['message'] = "Trimestre IRL de référence non renseigné sur la fiche locataire."
        return contexte

    if trim_ref.upper().startswith('IRL-'):
        trim_ref = trim_ref[4:]
    trim_ref = trim_ref.replace(' ', '-')
    contexte['trimestre_ref_utilise'] = trim_ref

    date_effet = None
    if bail_actuel and bail_actuel.get('date_fin'):
        try:
            d_fin = date.fromisoformat(str(bail_actuel['date_fin'])[:10])
            date_effet = d_fin + timedelta(days=1)
        except (ValueError, TypeError):
            date_effet = None
    if date_effet is None:
        date_effet = date.today()

    trim_cible = deduire_trimestre_irl(date_effet.isoformat(), type_indice='IRL')
    if not trim_cible:
        contexte['message'] = (
            f"IRL non disponible pour la date d'effet du renouvellement "
            f"({date_effet.isoformat()}). Saisissez le loyer manuellement."
        )
        return contexte
    contexte['trimestre_cible_utilise'] = trim_cible

    irl_ref_row = fetchone(
        "SELECT valeur FROM indices_irl WHERE cle = ?",
        (f"IRL-{trim_ref}",),
    )
    irl_cible_row = fetchone(
        "SELECT valeur FROM indices_irl WHERE cle = ?",
        (f"IRL-{trim_cible}",),
    )
    if not irl_ref_row or not irl_cible_row:
        manquant = trim_ref if not irl_ref_row else trim_cible
        contexte['message'] = (
            f"IRL non disponible pour {manquant}. Saisissez le loyer manuellement."
        )
        return contexte

    val_ref = float(irl_ref_row['valeur'])
    val_cible = float(irl_cible_row['valeur'])
    contexte['irl_ref'] = val_ref
    contexte['irl_cible'] = val_cible

    if val_ref <= 0 or loyer_actuel <= 0:
        contexte['message'] = (
            "Données insuffisantes pour calculer le loyer indexé "
            "(loyer actuel ou indice de référence non valides)."
        )
        return contexte

    loyer_indexe = int(round(loyer_actuel * val_cible / val_ref))
    variation_pct = round((val_cible / val_ref - 1) * 100, 2)
    contexte['loyer_indexe_suggere_cents'] = loyer_indexe
    contexte['variation_pct'] = variation_pct
    return contexte

def _calculer_encadrement_pre_remplissage(loc):
    """Documentation retirée de la version publique."""
    id_bien = (loc or {}).get('id_bien_affecte') or ''
    if not id_bien:
        return None
    bien = get_bien(id_bien)
    if not bien:
        return None
    if not bool(bien.get('zone_tendue')):
        return None
    loyer_ref = int(bien.get('loyer_reference') or 0)
    if loyer_ref <= 0:
        return None
    loyer_ref_majore = int(bien.get('loyer_reference_majore') or 0)
    loyer_ref_majore_saisi = loyer_ref_majore > 0
    if loyer_ref_majore <= 0:

        loyer_ref_majore = int(round(loyer_ref * 1.20))
    return {
        'zone_tendue': True,
        'loyer_reference_cents':        loyer_ref,
        'loyer_reference_majore_cents': loyer_ref_majore,
        'loyer_reference_majore_saisi': loyer_ref_majore_saisi,
        'complement_loyer_cents':       int(bien.get('complement_loyer') or 0),
        'surface_m2':                   float(bien.get('surface_m2') or 0),
        'adresse':                      bien.get('adresse_complete') or '',
        'id_bien':                      id_bien,
    }

def _calculer_eligibilite_reconduction_tacite(loc, bail_actuel):
    """Documentation retirée de la version publique."""
    if not loc:
        return False, "Locataire introuvable."

    statut_loc = (loc.get('statut_locataire') or '').strip()
    if statut_loc and statut_loc not in ('Actif', 'En cours', 'En place'):
        return False, (
            f"Locataire au statut « {statut_loc} » : la reconduction tacite "
            f"ne s'applique pas."
        )

    if not bail_actuel:
        return False, (
            "Aucun bail en cours pour ce locataire (ni en table baux, ni en "
            "colonnes legacy). Saisissez d'abord le bail initial."
        )

    date_fin = (bail_actuel.get('date_fin') or '').strip()
    if not date_fin:
        return False, "Le bail en cours n'a pas de date de fin renseignée."

    try:
        d_fin = date.fromisoformat(str(date_fin)[:10])
    except (ValueError, TypeError):
        return False, f"Date de fin du bail illisible : {date_fin!r}."

    horizon = date.today() + timedelta(days=365)
    if d_fin > horizon:
        return False, (
            f"Échéance trop lointaine ({d_fin.isoformat()}) : la reconduction "
            f"tacite ne devient pertinente que dans les 12 mois précédant la "
            f"fin du bail."
        )

    conge_bailleur = (loc.get('date_conge_bailleur') or '').strip()
    conge_locataire = (loc.get('date_conge_locataire') or '').strip()
    if conge_bailleur:
        from db.fin_loyer import conge_bailleur_trop_tard
        from db.gestion import contexte_bail_locataire
        if conge_bailleur_trop_tard(conge_bailleur, loc.get('date_expiration_bail') or date_fin, contexte_bail_locataire(loc),
                                    loc.get('date_entree_bail')):
            recu = date.fromisoformat(conge_bailleur[:10])
            return False, (f"Un congé bailleur est posé au {recu:%d/%m/%Y} : reçu trop tard, il est nul. Si le locataire "
                           "reste, videz cette date sur sa fiche, puis revenez ici.")
        return False, (
            f"Un congé bailleur est posé au {conge_bailleur} : le bail ne sera "
            f"pas reconduit tacitement."
        )
    if conge_locataire:
        return False, (
            f"Un congé locataire est posé au {conge_locataire} : le bail ne "
            f"sera pas reconduit tacitement."
        )

    return True, ''

def _calculer_duree_reconduction_annees(regime_location):
    """Documentation retirée de la version publique."""
    regime = (regime_location or '').strip()
    if not regime:
        return None
    if regime == 'Meublé':
        return 1
    return 3

def _construire_contexte_acte_reconduction(id_locataire, indexation_appliquee=True):
    """Documentation retirée de la version publique."""
    loc = get_locataire_pour_avis(id_locataire)
    if not loc:
        return None, None, None
    bail_actuel = get_bail_en_cours(id_locataire)

    regime = ''
    if bail_actuel and (bail_actuel.get('regime_location') or '').strip():
        regime = bail_actuel['regime_location'].strip()
    elif loc and (loc.get('regime_location') or '').strip():
        regime = loc['regime_location'].strip()
    duree_annees = _calculer_duree_reconduction_annees(regime)

    date_effet = None
    date_fin_str = ''
    if bail_actuel and bail_actuel.get('date_fin'):
        try:
            d_fin = date.fromisoformat(str(bail_actuel['date_fin'])[:10])
            date_effet = d_fin + timedelta(days=1)
            date_fin_str = d_fin.isoformat()
        except (ValueError, TypeError):
            date_effet = None
    if date_effet is None:
        date_effet = date.today()

    date_fin_nouvelle = None
    if duree_annees:
        try:
            date_fin_nouvelle = date_effet.replace(year=date_effet.year + duree_annees)
        except ValueError:

            date_fin_nouvelle = date_effet.replace(
                year=date_effet.year + duree_annees, day=28,
            )

    irl_ctx = _calculer_irl_pre_remplissage(loc, bail_actuel)
    encadrement_ctx = _calculer_encadrement_pre_remplissage(loc)

    loyer_actuel_cents = _loyer_appele_affiche(loc, bail_actuel)
    loyer_indexe_cents = None
    if indexation_appliquee and irl_ctx and irl_ctx.get('loyer_indexe_suggere_cents'):
        loyer_indexe_cents = int(irl_ctx['loyer_indexe_suggere_cents'])

    ville_signature = ''
    adresse = (loc.get('adresse_complete') or '').strip()
    if adresse:

        parts = [p.strip() for p in adresse.split(',') if p.strip()]
        if parts:
            dernier = parts[-1]

            tokens = dernier.split()
            ville_tokens = [t for t in tokens if not (t.isdigit() and len(t) == 5)]
            ville_signature = ' '.join(ville_tokens).strip()

    ctx = {
        'date_effet':                 date_effet.isoformat(),
        'date_fin_actuelle':          date_fin_str,
        'date_fin_nouvelle_periode':  date_fin_nouvelle.isoformat() if date_fin_nouvelle else '',
        'duree_annees':               duree_annees,
        'regime_location':            regime,
        'irl_ctx':                    irl_ctx,
        'encadrement_ctx':            encadrement_ctx,
        'loyer_actuel_cents':         loyer_actuel_cents,
        'loyer_indexe_cents':         loyer_indexe_cents,
        'indexation_appliquee':       bool(indexation_appliquee and loyer_indexe_cents),
        'date_courrier':              date.today().isoformat(),
        'ville_signature':            ville_signature,
    }
    return loc, bail_actuel, ctx

def _generer_acte_reconduction_tacite_docx(loc, bail_actuel, ctx):
    """Documentation retirée de la version publique."""
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = Document()

    for section in doc.sections:
        section.top_margin    = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin   = Cm(2.5)
        section.right_margin  = Cm(2.5)

    def add_paragraph(text, *, bold=False, align='left', size=10, after=6):
        p = doc.add_paragraph()
        if align == 'center':
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align == 'right':
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(after)
        run = p.add_run(text)
        run.font.size = Pt(size)
        run.bold = bold
        return p

    today_fr = date.today().strftime('%d/%m/%Y')
    date_effet_iso = ctx['date_effet']
    date_fin_actuelle_iso = ctx.get('date_fin_actuelle') or ''
    date_fin_nouvelle_iso = ctx['date_fin_nouvelle_periode']
    duree_annees = ctx['duree_annees']
    regime = (ctx.get('regime_location') or '').strip()
    if not regime or not duree_annees:

        raise ValueError("Courrier de reconduction impossible : le régime du bien n'est pas renseigné.")
    is_meuble = (regime == 'Meublé')

    def fr_date(iso_str):
        if not iso_str:
            return '—'
        try:
            d = date.fromisoformat(str(iso_str)[:10])
            return d.strftime('%d/%m/%Y')
        except (ValueError, TypeError):
            return iso_str

    duree_litt = {1: 'un (1) an', 3: 'trois (3) ans', 6: 'six (6) ans'}.get(
        duree_annees, f'{duree_annees} an(s)'
    )

    nom_societe = (loc.get('nom_societe') or '').strip() or '—'
    forme = (loc.get('forme_juridique') or '').strip()
    adresse_siege = (loc.get('adresse_siege') or '').strip()
    siret = (loc.get('siret') or '').strip()
    representant = (loc.get('representant_legal') or '').strip()

    bloc_bailleur_lignes = [nom_societe]
    if forme:
        bloc_bailleur_lignes.append(forme)
    if adresse_siege:
        bloc_bailleur_lignes.append(adresse_siege)
    if siret:
        bloc_bailleur_lignes.append(f'SIRET : {siret}')
    if representant:
        bloc_bailleur_lignes.append(f'Représenté par : {representant}')
    for ligne in bloc_bailleur_lignes:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(ligne)
        run.font.size = Pt(10)

    doc.add_paragraph()

    identite = (loc.get('identite_complete') or '—').strip()
    adresse_logement = (loc.get('adresse_complete') or '—').strip()

    p_loc = doc.add_paragraph()
    p_loc.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_loc.paragraph_format.space_after = Pt(0)
    p_loc.add_run(identite).font.size = Pt(10)
    p_loc2 = doc.add_paragraph()
    p_loc2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_loc2.paragraph_format.space_after = Pt(0)
    p_loc2.add_run(adresse_logement).font.size = Pt(10)

    doc.add_paragraph()
    add_paragraph(f"Fait le {today_fr}", align='right', size=10, after=12)

    p_objet = doc.add_paragraph()
    p_objet.paragraph_format.space_after = Pt(12)
    r = p_objet.add_run(
        "Objet : Courrier d'information — reconduction tacite de votre contrat de location"
    )
    r.bold = True
    r.font.size = Pt(11)

    add_paragraph("Madame, Monsieur,", size=10, after=8)

    date_signature_initiale = ''
    if bail_actuel:
        for k in ('date_signature', 'date_debut'):
            v = (bail_actuel.get(k) or '').strip()
            if v:
                date_signature_initiale = v
                break
    if not date_signature_initiale:
        date_signature_initiale = (loc.get('date_entree_bail') or '').strip()

    article_visee = "25-7" if is_meuble else "10"
    articles_conge = "de l'article 25-8" if is_meuble else "des articles 12 et 15"

    add_paragraph(
        f"Nous tenons à vous informer que votre bail portant sur le logement "
        f"situé {adresse_logement}, conclu le {fr_date(date_signature_initiale)} "
        f"pour une durée initiale, arrive à échéance le "
        f"{fr_date(date_fin_actuelle_iso)}. À défaut de congé donné dans les "
        f"conditions {articles_conge} de la loi du 6 juillet 1989, ce bail "
        f"sera reconduit tacitement de plein droit, conformément à l'article "
        f"{article_visee} de la même loi, pour une nouvelle période de "
        f"{duree_litt}, à compter du {fr_date(date_effet_iso)}.",
        size=10, after=10,
    )

    add_paragraph(
        "Les conditions de la location sont reconduites en l'état, sous réserve "
        "de l'application de l'indexation annuelle du loyer prévue à l'article "
        "17-1 de la même loi (Indice de Référence des Loyers publié par l'INSEE).",
        size=10, after=10,
    )

    irl_ctx = ctx.get('irl_ctx') or {}
    if ctx.get('indexation_appliquee') and ctx.get('loyer_indexe_cents'):
        trim_ref = irl_ctx.get('trimestre_ref_utilise') or '—'
        trim_cible = irl_ctx.get('trimestre_cible_utilise') or '—'
        irl_ref_val = irl_ctx.get('irl_ref') or 0
        irl_cible_val = irl_ctx.get('irl_cible') or 0
        variation_pct = irl_ctx.get('variation_pct') or 0
        add_paragraph(
            f"À la date d'effet de la reconduction, le loyer mensuel hors "
            f"charges sera révisé selon l'évolution de l'IRL entre le "
            f"trimestre de référence {trim_ref} (indice {nombre_fr(irl_ref_val)}) "
            f"et le trimestre {trim_cible} (indice {nombre_fr(irl_cible_val)}), soit "
            f"une variation de {nombre_fr(variation_pct, signe=True)}\u00a0%, portant le loyer "
            f"mensuel hors charges de {montant_fr(ctx.get('loyer_actuel_cents'))} à "
            f"{montant_fr(ctx['loyer_indexe_cents'])}.",
            size=10, after=10,
        )
    else:
        add_paragraph(
            f"Aucune révision IRL n'est appliquée à cette échéance ; le loyer "
            f"mensuel hors charges reste fixé à {montant_fr(ctx.get('loyer_actuel_cents'))}.",
            size=10, after=10,
        )

    add_paragraph(
        "Les charges (provisions ou forfait selon le bail) ainsi que le dépôt "
        "de garantie restent inchangés.",
        size=10, after=10,
    )

    add_paragraph(
        f"Cette nouvelle période courra du {fr_date(date_effet_iso)} au "
        f"{fr_date(date_fin_nouvelle_iso)}. Sauf congé donné dans les "
        f"conditions {articles_conge} de la loi du 6 juillet 1989, la "
        f"location se renouvellera ensuite de plein droit dans les mêmes "
        f"conditions.",
        size=10, after=10,
    )

    encadrement_ctx = ctx.get('encadrement_ctx')
    if encadrement_ctx:

        loyer_reconduit = (
            ctx['loyer_indexe_cents']
            if ctx.get('indexation_appliquee') and ctx.get('loyer_indexe_cents')
            else ctx.get('loyer_actuel_cents') or 0
        )
        complement = encadrement_ctx.get('complement_loyer_cents') or 0
        loyer_base = loyer_reconduit - complement
        if not encadrement_ctx.get('loyer_reference_majore_saisi'):
            texte_encadrement = (
                "Encadrement local non contrôlé : le loyer de référence majoré "
                "n'est pas renseigné. La référence majorée estimée ne permet "
                "pas d'attester le plafond applicable."
            )
        elif complement < 0 or loyer_base < 0:
            texte_encadrement = (
                "Encadrement local non contrôlé : le complément de loyer saisi "
                "est incohérent avec le loyer hors charges."
            )
        else:
            comparaison = (
                "ne dépasse pas" if loyer_base <= encadrement_ctx['loyer_reference_majore_cents']
                else "dépasse"
            )
            texte_encadrement = (
                f"Comparaison sur les références saisies : le loyer reconduit "
                f"hors charges et hors complément ({montant_fr(loyer_base)}/mois) "
                f"{comparaison} le loyer de référence majoré saisi "
                f"({montant_fr(encadrement_ctx.get('loyer_reference_majore_cents'))}/mois ; référence "
                f"{montant_fr(encadrement_ctx.get('loyer_reference_cents'))}/mois). "
            )
            if complement:
                texte_encadrement += (
                    f"Cette comparaison suppose que le complément saisi de "
                    f"{montant_fr(complement)}/mois est inclus dans le loyer hors "
                    f"charges annoncé ; son montant et sa justification "
                    f"contractuelle restent à vérifier. "
                )
        add_paragraph(
            texte_encadrement + " Vérifier le périmètre de l'encadrement local "
            "et les références de l'arrêté applicable à la date concernée. "
            "Cette comparaison ne constitue pas une attestation de conformité "
            "et ne modifie pas le loyer contractuel.",
            size=10, after=10,
        )

    add_paragraph(
        "Nous restons à votre disposition pour tout complément d'information.",
        size=10, after=12,
    )

    article_disclaimer = "25-7" if is_meuble else "10"
    p_disclaimer = doc.add_paragraph()
    p_disclaimer.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_disclaimer.paragraph_format.space_before = Pt(6)
    p_disclaimer.paragraph_format.space_after = Pt(12)
    run_disclaimer = p_disclaimer.add_run(
        f"Le présent courrier est strictement informatif. Conformément à "
        f"l'article {article_disclaimer} de la loi n° 89-462 du 6 juillet 1989, "
        f"la reconduction tacite du bail s'opère automatiquement de plein droit, "
        f"sans qu'aucun document ne soit légalement requis. Ce courrier est "
        f"établi à titre de courtoisie pour clarifier les nouvelles conditions "
        f"et échéances avec le locataire."
    )
    run_disclaimer.font.size = Pt(9)
    run_disclaimer.italic = True

    ville_signature = ctx.get('ville_signature') or '_______________________'
    add_paragraph(
        f"Fait à {ville_signature}, le {today_fr}.",
        size=10, after=14,
    )

    add_paragraph(
        "Le Bailleur",
        bold=True, align='right', size=10, after=2,
    )
    add_paragraph(
        nom_societe,
        align='right', size=10, after=0,
    )
    if representant:
        add_paragraph(
            f"Représenté par {representant}",
            align='right', size=9, after=0,
        )
    add_paragraph(' ', size=10, after=24)
    add_paragraph(' ', size=10, after=0)

    p_mention = doc.add_paragraph(
        "Document généré automatiquement par Gestion Locative — "
        f"{today_fr}. Courrier d'information — reconduction tacite (art. 10 / 25-7 "
        "loi n° 89-462 du 6 juillet 1989). Ce document n'a pas valeur "
        "d'avenant et ne crée pas un nouveau contrat ; il informe le locataire "
        "de la reconduction de plein droit du bail en cours."
    )
    p_mention.paragraph_format.space_before = Pt(20)
    for run in p_mention.runs:
        run.font.size = Pt(7.5)
        run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

    _ajouter_trace_authenticite_docx(doc, {
        'type': 'courrier_reconduction_tacite_docx',
        'id': f"Reconduction-{loc.get('id_locataire', '')}-{ctx.get('date_effet', '')}",
        'id_locataire': loc.get('id_locataire', ''),
        'locataire': loc.get('identite_complete', ''),
        'id_bien': loc.get('id_bien_affecte') or loc.get('id_bien') or '',
        'date_effet': ctx.get('date_effet', ''),
        'date_fin_nouvelle_periode': ctx.get('date_fin_nouvelle_periode', ''),
        'date_generation': today_fr,
    })

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf

def _nom_fichier_acte_reconduction(id_locataire, ctx):
    """Documentation retirée de la version publique."""
    date_effet = (ctx.get('date_effet') or date.today().isoformat()).replace('-', '')

    brut = f"Courrier_Reconduction_Tacite_{id_locataire}_{date_effet}.docx"
    nom = secure_filename(brut)
    if nom != brut:
        empreinte = hashlib.sha256(str(id_locataire).encode('utf-8')).hexdigest()[:8]
        base_nom, extension = os.path.splitext(nom)
        nom = f"{base_nom}_{empreinte}{extension}"
    return nom

def _lien_regime_reconduction(id_locataire, loc, bail_actuel, ctx):
    """Documentation retirée de la version publique."""
    if (ctx.get('regime_location') or '').strip():
        return None
    id_bien = (bail_actuel or {}).get('id_bien') or (loc or {}).get('id_bien_affecte') or ''
    return _lien_regime_bien_a_renseigner(id_locataire, id_bien)

def _refus_reconduction_regime(id_locataire, loc, bail_actuel, ctx):
    """Documentation retirée de la version publique."""
    lien = _lien_regime_reconduction(id_locataire, loc, bail_actuel, ctx)
    if lien is None:
        return None
    return _refus_avec_lien(
        {'message': ("Reconduction tacite non éligible : le régime du bien (location vide, meublée, commerciale…) n'est pas "
                     "renseigné, or la durée de la nouvelle période et l'article de loi du courrier en dépendent. "
                     "Aucun courrier n'a été produit et rien n'a été écrit."),
         'url': lien[0], 'lien_libelle': lien[1]},
        url_for('locataires.locataires_modifier', id_locataire=id_locataire))

@bp.route('/locataire/<id_locataire>/acte-reconduction-tacite', methods=['GET'])
def acte_reconduction_tacite_apercu(id_locataire):
    """Documentation retirée de la version publique."""
    loc, bail_actuel, ctx = _construire_contexte_acte_reconduction(
        id_locataire, indexation_appliquee=True,
    )
    if loc is None:
        abort(404)

    eligible, motif = _calculer_eligibilite_reconduction_tacite(loc, bail_actuel)
    if not eligible:
        flash(
            f"Reconduction tacite non éligible : {motif}",
            'warning',
        )
        return redirect(url_for(
            'locataires.locataires_modifier', id_locataire=id_locataire,
        ))

    return _rendre_fiche(
        'acte_reconduction_tacite_apercu.html',
        locataire=loc, bail_actuel=bail_actuel, ctx=ctx,
        regime_lien=_lien_regime_reconduction(id_locataire, loc, bail_actuel, ctx),
    )

@bp.route(
    '/locataire/<id_locataire>/acte-reconduction-tacite/telecharger',
    methods=['POST'],
)
def acte_reconduction_tacite_telecharger(id_locataire):
    """Documentation retirée de la version publique."""
    indexation_appliquee = (request.form.get('indexation_appliquee') == '1')
    loc, bail_actuel, ctx = _construire_contexte_acte_reconduction(
        id_locataire, indexation_appliquee=indexation_appliquee,
    )
    if loc is None:
        abort(404)

    eligible, motif = _calculer_eligibilite_reconduction_tacite(loc, bail_actuel)
    if not eligible:
        flash(
            f"Reconduction tacite non éligible : {motif}",
            'warning',
        )
        return redirect(url_for(
            'locataires.locataires_modifier', id_locataire=id_locataire,
        ))

    refus = _refus_reconduction_regime(id_locataire, loc, bail_actuel, ctx)
    if refus:
        return refus
    buf = _generer_acte_reconduction_tacite_docx(loc, bail_actuel, ctx)
    filename = _nom_fichier_acte_reconduction(id_locataire, ctx)

    enregistrer_action(
        'acte_reconduction_tacite_telecharger',
        'locataire', id_locataire,
        f"DOCX éphémère — date_effet {ctx['date_effet']}, indexation="
        f"{'oui' if ctx.get('indexation_appliquee') else 'non'}",
        ip_source=request.remote_addr,
    )
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )

@bp.route(
    '/locataire/<id_locataire>/acte-reconduction-tacite/enregistrer',
    methods=['POST'],
)
def acte_reconduction_tacite_enregistrer(id_locataire):
    """Documentation retirée de la version publique."""
    indexation_appliquee = (request.form.get('indexation_appliquee') == '1')
    loc, bail_actuel, ctx = _construire_contexte_acte_reconduction(
        id_locataire, indexation_appliquee=indexation_appliquee,
    )
    if loc is None:
        abort(404)

    eligible, motif = _calculer_eligibilite_reconduction_tacite(loc, bail_actuel)
    if not eligible:
        flash(
            f"Reconduction tacite non éligible : {motif}",
            'warning',
        )
        return redirect(url_for(
            'locataires.locataires_modifier', id_locataire=id_locataire,
        ))

    refus = _refus_reconduction_regime(id_locataire, loc, bail_actuel, ctx)
    if refus:
        return refus
    if bail_actuel.get('reconstitue'):

        return _refus_bail_a_creer(id_locataire, bail_actuel, 'reconduction')

    buf = _generer_acte_reconduction_tacite_docx(loc, bail_actuel, ctx)
    filename = _nom_fichier_acte_reconduction(id_locataire, ctx)

    annee = (ctx.get('date_courrier') or date.today().isoformat())[:4]
    sous_dossier_rel = os.path.join('actes_reconduction', annee)
    chemin_relatif = os.path.join(sous_dossier_rel, filename).replace('\\', '/')
    try:

        chemin_absolu = chemin_document_confine(chemin_relatif, racine=UPLOAD_DIR)
    except ValueError:
        flash("Le courrier n'est pas enregistré : son nom de fichier n'est pas accepté. "
              "Vous pouvez le télécharger sans l'enregistrer.", 'warning')
        return redirect(url_for('baux.acte_reconduction_tacite_apercu', id_locataire=id_locataire))
    os.makedirs(os.path.dirname(chemin_absolu), exist_ok=True)
    with open(chemin_absolu, 'wb') as fh:
        fh.write(buf.getvalue())

    id_document = f"acte-reconduction-{id_locataire}-{uuid.uuid4().hex[:12]}"
    id_bien = (loc.get('id_bien_affecte') or '').strip()
    biens_lies = [id_bien] if id_bien else None
    notes = (
        f"Courrier d'information de reconduction tacite généré via T-7 le "
        f"{ctx.get('date_courrier')}. Période : {ctx.get('date_effet')} → "
        f"{ctx.get('date_fin_nouvelle_periode')}. "
        f"Indexation appliquée : {'oui' if ctx.get('indexation_appliquee') else 'non'}."
    )
    ajouter_document_enrichi(
        id_document=id_document,
        type_entite='locataire',
        id_entite=id_locataire,
        type_document='Courrier reconduction tacite (info)',
        nom_fichier=filename,
        date_emission=date.today().isoformat(),
        date_expiration='',
        statut='Valide',
        notes=notes,
        chemin_fichier=chemin_relatif,
        nom_affiche=f"Courrier reconduction tacite — {ctx.get('date_effet')}",
        chemin_fichier_absolu=chemin_absolu,
        niveau_exploitation='exploite',
        annee_document=int(annee) if annee.isdigit() else None,
        biens_lies=biens_lies,
    )

    enregistrer_action(
        'acte_reconduction_tacite_enregistrer',
        'locataire', id_locataire,
        f"DOCX persisté id_document={id_document} — {chemin_relatif}",
        ip_source=request.remote_addr,
    )

    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )

@bp.route('/locataire/<id_locataire>/bail/renouveler', methods=['GET', 'POST'])
def bail_renouveler(id_locataire):
    """Documentation retirée de la version publique."""
    loc = get_locataire(id_locataire)
    if not loc:
        abort(404)
    bail_actuel = get_bail_en_cours(id_locataire)

    if request.method == 'POST':
        if bail_actuel and bail_actuel.get('reconstitue'):

            return _refus_bail_a_creer(id_locataire, bail_actuel, 'renouveler')
        f = request.form

        refus_dates = _refus_dates_bail(f.get('date_debut'), f.get('date_fin'))
        if refus_dates:
            flash(refus_dates, 'danger')
            retour_refus = url_for('baux.bail_renouveler', id_locataire=id_locataire,
                                   carte_refus=f'bail_renouveler:1:{id_locataire}')
            if est_navigation_unifiee():
                return reponse_navigation('refus', retour_refus)
            return redirect(retour_refus)
        id_bien_loc = loc.get('id_bien_affecte') or ''
        bien = dict(fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien_loc,)) or {}) if id_bien_loc else {}
        dpe_renouvellement = _dpe_du_bien(id_bien_loc, f.get('date_debut'))
        erreur_dpe = _valider_dpe_bail(
            id_locataire, id_bien_loc, bien, dpe_renouvellement,
            {**loc, 'date_signature': f.get('date_debut')})
        if erreur_dpe:
            return _refus_dpe(id_locataire, id_bien_loc, bien, dpe_renouvellement, erreur_dpe, f.get('date_debut'),
                              url_for('baux.bail_renouveler', id_locataire=id_locataire,
                                      carte_refus=f'bail_renouveler:1:{id_locataire}'))

        try:
            appele_loyer, appele_charges = _appele_aujourdhui(loc)
            loyer_hc_propose_cents = _montant_ou_inchange(f.get('loyer_hc_bail'), appele_loyer, 'loyer')
            charges_cents = _montant_ou_inchange(f.get('charges_bail'), appele_charges, 'charges')
            if loyer_hc_propose_cents <= 0:
                raise RefusMetier('Saisissez le loyer hors charges du nouveau bail.')
            refus_hausse, rappel_hausse = _hausse_au_renouvellement(
                id_bien_loc, f.get('regime_location'), appele_loyer, loyer_hc_propose_cents)
            if refus_hausse:
                raise RefusMetier(refus_hausse)
        except (TypeError, ValueError) as exc:
            flash(message_pour_utilisateur(exc), 'danger')
            retour_refus = url_for('baux.bail_renouveler', id_locataire=id_locataire,
                                   carte_refus=f'bail_renouveler:1:{id_locataire}')
            if est_navigation_unifiee():
                return reponse_navigation('refus', retour_refus)
            return redirect(retour_refus)
        nouveau_bail_data = {
            'type_bail':     'Renouvellement',
            'motif':         f.get('motif_renouvellement', 'Tacite'),
            'date_debut':    f.get('date_debut', ''),
            'date_fin':      f.get('date_fin', ''),
            'loyer_hc':      loyer_hc_propose_cents,
            'charges':       charges_cents,
            'depot_garantie':euros_to_cents(f.get('depot_garantie_bail')),
            'regime':        f.get('regime_location', loc.get('regime_location', '')),
            'notes':         f.get('notes', ''),
        }

        id_bien_loc = loc.get('id_bien_affecte') or ''
        if id_bien_loc and loyer_hc_propose_cents:
            enc = verifier_encadrement_loyer(id_bien_loc)
            if (enc and enc.get('zone_tendue')
                    and enc.get('loyer_max_legal', 0) > 0
                    and loyer_hc_propose_cents > enc['loyer_max_legal']):
                plafond_euros = enc['loyer_max_legal'] / 100.0
                propose_euros = loyer_hc_propose_cents / 100.0
                flash(
                    f"Le loyer proposé ({propose_euros:.2f} €) dépasse "
                    f"le loyer de référence majoré ({plafond_euros:.2f} €) "
                    f"pour ce bien en zone tendue. Vérifiez la justification "
                    f"du complément de loyer si applicable.",
                    'warning',
                )
                logging.info(
                    "T-3 encadrement: dépassement non bloquant pour locataire=%s "
                    "id_bien=%s loyer_propose=%s plafond=%s",
                    id_locataire, id_bien_loc,
                    loyer_hc_propose_cents, enc['loyer_max_legal'],
                )

        try:
            id_bail_prec = int(f.get('id_bail_precedent', 0) or 0) or None
        except (TypeError, ValueError):
            flash("Identifiant de bail précédent invalide.", 'danger')
            if est_navigation_unifiee():
                return reponse_navigation('refus', url_for('baux.bail_renouveler', id_locataire=id_locataire,
                                    carte_refus=f'bail_renouveler:1:{id_locataire}'))
            return redirect(url_for('baux.bail_renouveler', id_locataire=id_locataire,
                                    carte_refus=f'bail_renouveler:1:{id_locataire}'))
        id_nouveau = renouveler_bail(id_locataire, nouveau_bail_data, id_bail_prec)
        new_version = (bail_actuel['version'] + 1) if bail_actuel and bail_actuel.get('version') else 1
        flash(f"Bail renouvelé (version {new_version}). Ancien bail marqué comme 'Renouvelé'.", 'success')

        debut = _date_ou_none(f.get('date_debut'))
        if debut:
            flash(f"Le nouveau loyer sera appelé à partir de {mois_en_lettres(_mois_d_effet(debut))}, "
                  "une fois ce bail marqué signé.", 'info')
            _signaler_mois_deja_appeles(id_locataire, debut, appele_loyer, loyer_hc_propose_cents)
        else:
            flash("Sans date de début, le nouveau loyer de ce bail ne sera pas appelé.", 'warning')
        if rappel_hausse:
            flash(rappel_hausse, 'warning')

        _avert_regime = _incoherence_regime_bail(
            loc.get('id_bien_affecte'), regime_bail=nouveau_bail_data.get('regime'),
            regime_bail_existant=(bail_actuel or {}).get('regime_location'))
        if _avert_regime:
            flash(_avert_regime, 'warning')
        enregistrer_action('renouvellement_bail', 'locataire', id_locataire,
                           f"Bail renouvelé — nouveau bail #{id_nouveau}",
                           ip_source=request.remote_addr)
        if est_navigation_unifiee():
            return reponse_navigation('succes', nav_url('baux.baux_liste', id_locataire=id_locataire, nav_conserver_retour=True))
        return redirect(url_for('baux.baux_liste', id_locataire=id_locataire))

    historique = get_historique_baux(id_locataire)
    try:
        loyer_appele, charges_appelees = _appele_aujourdhui(loc)
    except (TypeError, ValueError) as exc:
        flash(message_pour_utilisateur(exc), 'danger')
        loyer_appele, charges_appelees = 0, 0
    irl_ctx = _calculer_irl_pre_remplissage(loc, bail_actuel)
    encadrement_ctx = _calculer_encadrement_pre_remplissage(loc)

    if irl_ctx and irl_ctx.get('loyer_indexe_suggere_cents'):
        badge_loyer_provenance = _badge_provenance_bail('calcul_indexation')
    else:
        badge_loyer_provenance = _badge_provenance_bail('manuel_ui')
    return _rendre_fiche('bail_renouveler.html',
                           locataire=loc, bail_actuel=bail_actuel,
                           historique=historique,
                           loyer_appele=loyer_appele, charges_appelees=charges_appelees,
                           irl_ctx=irl_ctx,
                           encadrement_ctx=encadrement_ctx,
                           badge_loyer_provenance=badge_loyer_provenance)

@bp.route('/bail/<int:id_bail>/upload-fichier', methods=['POST'])
def bail_upload_fichier(id_bail):
    """Documentation retirée de la version publique."""
    bail = get_bail(id_bail)
    if not bail:
        abort(404)
    id_locataire = bail['id_locataire']

    fichier = request.files.get('fichier_bail')
    if not fichier or not fichier.filename:
        flash("Aucun fichier sélectionné.", 'warning')
        if est_navigation_unifiee():
            return reponse_navigation('refus', url_for('baux.baux_liste', id_locataire=id_locataire,
                                carte_refus=f'baux_liste:1:{id_locataire}:{id_bail}'))
        return redirect(url_for('baux.baux_liste', id_locataire=id_locataire,
                                carte_refus=f'baux_liste:1:{id_locataire}:{id_bail}'))

    fichier.seek(0, 2)
    taille = fichier.tell()
    fichier.seek(0)
    if taille > 10 * 1024 * 1024:
        logging.warning(
            f"Upload fichier bail #{id_bail} : fichier volumineux "
            f"{taille / 1024 / 1024:.1f} Mo"
        )

    try:
        nom_fichier, chemin_fichier = save_uploaded_file(
            fichier,
            'docs_locataire',
            id_locataire,
            sous_dossier='bail',
        )
    except ValueError as exc:

        flash(message_pour_utilisateur(exc), 'warning')
        if est_navigation_unifiee():
            return reponse_navigation('refus', url_for('baux.baux_liste', id_locataire=id_locataire,
                                carte_refus=f'baux_liste:1:{id_locataire}:{id_bail}'))
        return redirect(url_for('baux.baux_liste', id_locataire=id_locataire,
                                carte_refus=f'baux_liste:1:{id_locataire}:{id_bail}'))
    if not chemin_fichier:
        flash("Format de fichier non accepté (PDF, DOCX, JPG, PNG uniquement).", 'warning')
        if est_navigation_unifiee():
            return reponse_navigation('refus', url_for('baux.baux_liste', id_locataire=id_locataire,
                                carte_refus=f'baux_liste:1:{id_locataire}:{id_bail}'))
        return redirect(url_for('baux.baux_liste', id_locataire=id_locataire,
                                carte_refus=f'baux_liste:1:{id_locataire}:{id_bail}'))

    attacher_fichier_bail(id_bail, chemin_fichier)

    docs_existants = get_documents_locataire(id_locataire)
    if not any(d['chemin_fichier'] == chemin_fichier for d in docs_existants):
        ajouter_document_locataire(
            id_locataire, 'bail', nom_fichier, chemin_fichier,
            notes=f'Bail #{id_bail} — fichier joint depuis la liste des baux'
        )

    flash(f"Fichier «\u00a0{nom_fichier}\u00a0» joint au bail.", 'success')
    if est_navigation_unifiee():
        return reponse_navigation('succes', nav_url('baux.baux_liste', id_locataire=id_locataire, nav_conserver_retour=True))
    return redirect(url_for('baux.baux_liste', id_locataire=id_locataire))

@bp.route('/bail/<int:id_bail>/fichier')
def bail_voir_fichier(id_bail):
    """Documentation retirée de la version publique."""
    bail = get_bail(id_bail)
    if not bail or not bail['chemin_fichier']:
        abort(404)
    chemin_complet = chemin_fichier_servable(bail['chemin_fichier'], UPLOAD_DIR)
    if not chemin_complet:
        flash("Le fichier attaché à ce bail est introuvable sur le disque.", 'warning')
        return redirect(url_for('baux.baux_liste', id_locataire=bail['id_locataire']))
    dossier    = os.path.dirname(chemin_complet)
    nom_fichier = os.path.basename(chemin_complet)
    return send_from_directory(dossier, nom_fichier, as_attachment=False)

