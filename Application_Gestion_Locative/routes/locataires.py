"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory, session, current_app

from services.carte_interne import est_carte_interne, refus_carte_interne, verification_carte_interne

from database import (
    get_locataires, get_locataire, get_biens, get_biens_actifs, get_societes, execute,
    enregistrer_action, archiver_locataire, verifier_dependances_locataire,
    get_flux, get_documents, fetchone,
    get_solde_locataire, get_restitutions_dg, get_restitution_dg,
    get_baux_locataire,
    get_alertes_assurance_locataires, get_alertes_gli,
    get_indices_irl, get_indices_ilc_ilat, get_bien, verifier_encadrement_loyer,
    calculer_completude_locataire, calculer_completude_avec_documents,
    get_document_locataire_by_id, UPLOAD_DIR,
    initialiser_checklist_conge,
    calculer_solde_tout_compte,
    get_provenance_champs, upsert_provenance_champ,
)
from db.core import get_db_context
from db.avis_periodicite import TEXTE_RYTHME_VERROUILLE, bail_soumis_tva, periodicite_avis_a_ecrire
from db.adresse_preneur import adresse_preneur_a_ecrire
from db.depot_virements import enregistrer_avec_la_case
from db.pret_et_bail import messages_du_locataire
from db.operations import enregistrer_restitution_unique
from validators import ValidationError, valider_locataire, valider_depot_garantie, valider_duree_bail
from db.choix_formulaire import (
    ChoixRefuse, resoudre_choix, construire_choix, liste_actes_garant,
    LISTES_LOCATAIRES, DEFAUTS_CREATION_LOCATAIRES, vide_et_inconnu,
)
from db.deduction_loi import (
    est_mobilite, regles_creation_locataire, avertissements_indices, clause_precaire_incomplete, regime_loi_1989,
)
A_RENSEIGNER_LOCATAIRE = ('statut_locataire', 'type_charges', 'garant_type', 'indice_type_commercial',
                          'periodicite_revision')
from routes._patrimoine_contextuel import resultat_a_verifier
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file, log_action, euros_to_cents, cents_to_euros
from helpers import centimes_saisis_ou_none, chemin_fichier_servable, chemin_document_confine
from db.loyers import recaler_chaine_locataire
from db.point_de_reprise import (valider_mois_reprise, reprise_a_confirmer, etat_reprise_saisie, phrase_ecart,
                                 ecrire_reprise, date_reprise_fr, veille_reprise_fr, refus_reprise_regime)

TRIMESTRE_NON_REMPLI = ("Le loyer a une date de dernière révision, mais pas de trimestre d'indice : "
                        "choisissez-le dans la fiche.")

def _indices_irl_fiche():
    """Documentation retirée de la version publique."""
    from db.revision_irl import indices_pour_saisie_manuelle
    return [i for i in indices_pour_saisie_manuelle(get_indices_irl()) if i['cle'].count('-') == 2]

def _recaler_chaine_apres_fiche(id_locataire, cause):
    """Documentation retirée de la version publique."""
    try:
        with get_db_context(commit=True) as conn:
            recaler_chaine_locataire(id_locataire, conn, cause=cause)
    except Exception:
        logging.error("Recalage de la chaîne du locataire %s impossible après la fiche (%s)",
                      id_locataire, cause, exc_info=True)
        raise
from db.revision_irl import est_regime_commercial
from db.documents import (
    get_documents_par_locataire,
    get_documents_orphelins_bien_pour_locataire,
    ajouter_document_enrichi,
    mapper_categorie_locataire_vers_type_document,
    valider_document_bail_unique_locataire,
)
from services.dossier_legal import construire_dossier_legal_minimum
from services.controle_relationnel_documents import construire_controle_relationnel_locataire
from services.navigation_unifiee import destination_navigation, reponse_navigation, est_navigation_unifiee
from markupsafe import Markup
from services.refus_metier import MessageUtilisateur, RefusMetier, message_pour_utilisateur
import os, re, logging, sqlite3, io

def _trimestres_reference(contexte):
    """Documentation retirée de la version publique."""
    locataire = contexte.get('locataire') or {}
    try:
        locataire = dict(locataire)
    except (TypeError, ValueError):
        locataire = {}
    id_bien = locataire.get('id_bien_affecte') or contexte.get('id_bien_preselection') or ''
    bien = get_bien(id_bien) if id_bien else None
    if not est_regime_commercial((bien or {}).get('regime_location')):
        return {'commercial': False}
    type_indice = str(locataire.get('indice_type_commercial') or 'ILC').upper()
    if type_indice not in ('ILC', 'ILAT', 'ICC'):
        type_indice = 'ILC'

    indices = [dict(i, ref=f"T{str(i['trimestre']).strip().lstrip('Tt')}-{i['annee']}")
               for i in get_indices_ilc_ilat(type_indice)]
    valeurs = {i['ref'] for i in indices}
    valeurs |= {f"{type_indice}-{v}" for v in valeurs}
    stockee = str(locataire.get('trimestre_irl_ref') or '').strip()
    return {'commercial': True, 'type_indice': type_indice, 'indices': indices,
            'ancienne': stockee if stockee and stockee not in valeurs else ''}

TEXTE_SORTIE_DEJA_CLOSE = ("Rien n'a été changé : la sortie est déjà enregistrée et le dépôt de garantie est noté « Restitué ». "
                           "Pour corriger une erreur, utilisez « Corriger le dépôt de garantie » ; pour revoir le solde, "
                           "« Bilan de sortie et solde ». Date de départ fausse : repassez le dépôt « En cours » sur sa page, "
                           "puis enregistrez de nouveau la sortie avec le statut « Restitué ».")
TEXTE_SORTIE_PAR_LA_FICHE = ("Pour enregistrer un départ, utilisez « Enregistrer la sortie » : la date, le dépôt de garantie "
                             "et le solde y sont traités.")

def _traces_de_sortie(conn, id_locataire):
    """Documentation retirée de la version publique."""
    def existe(requete):
        return conn.execute(requete, (id_locataire,)).fetchone() is not None

    traces = []
    if existe("SELECT 1 FROM locataires WHERE id_locataire = ? AND COALESCE(archive, 0) != 0"):
        traces.append("la fiche est archivée")
    if existe("SELECT 1 FROM restitutions_dg WHERE id_locataire = ?"):
        traces.append("une restitution de dépôt de garantie est enregistrée")
    if existe("SELECT 1 FROM historique_occupation WHERE id_locataire = ? AND COALESCE(date_fin, '') != ''"):
        traces.append("l'historique d'occupation porte une date de fin")
    if (conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'journal_sorties_reserve'").fetchone()
            and existe("SELECT 1 FROM journal_sorties_reserve WHERE id_locataire = ?")):
        traces.append("la sortie figure au journal des sorties")
    return traces

def _motif_tape():
    """Documentation retirée de la version publique."""
    from db.fin_loyer import LIBELLES_MOTIFS
    for source in (request.form, request.args):
        if 'motif_fin' in source:
            motif = source.get('motif_fin')
            return (motif, source.get('date_fin') or '') if motif in LIBELLES_MOTIFS else ('', '')
    return None, None

def _bail_du_bien(id_bien, fiche=None):
    """Documentation retirée de la version publique."""
    from db.gestion import contexte_bail_locataire
    return contexte_bail_locataire({'id_bien_affecte': id_bien, 'logement_au_depart': (fiche or {}).get('logement_au_depart')})

def _contexte_du_conge(fiche, persistante):
    """Documentation retirée de la version publique."""
    from db.fin_loyer import motifs_d_un_mois, motifs_de_la_fiche, phrase_a_verifier, question_posee
    fiche = dict(fiche) if fiche else {}
    ctx = _bail_du_bien(fiche.get('id_bien_affecte'), persistante)
    question = request.method == 'POST' and question_posee(
        request.form.get('date_conge_locataire'), (persistante or {}).get('date_conge_locataire'), ctx)
    return {'motifs_fiche': motifs_de_la_fiche(fiche, ctx), 'question_motif': question,
            'motifs_d_un_mois': motifs_d_un_mois(ctx),
            'preavis_a_verifier': '' if request.method == 'POST' else phrase_a_verifier(fiche, ctx)}

def _cles_proposees(id_locataire, depot_rendu):
    """Documentation retirée de la version publique."""
    if (get_locataire(id_locataire) or {}).get('statut_locataire') == 'Sorti':
        from db.depot_virements import derniere_restitution
        ligne = derniere_restitution(id_locataire)
    else:
        ligne = depot_rendu
    return (ligne['date_remise_cles'] or '') if ligne else ''

def _rendre_fiche(template, *, fiche_etat_saisie=None, **contexte):
    """Documentation retirée de la version publique."""
    objet = contexte.get('locataire') or contexte.get('loc') or (contexte.get('dossier') or {}).get('locataire') or {}
    identifiant = (request.view_args or {}).get('id_locataire') or objet.get('id_locataire')

    if template == 'locataires_form.html':
        contexte['regime_loi_1989'] = regime_loi_1989
        id_persistant = (request.view_args or {}).get('id_locataire')
        contexte['fiche_locataire_persistant'] = get_locataire(id_persistant) if id_persistant else None

        contexte['retour_actif_possible'] = False
        if (contexte['fiche_locataire_persistant'] or {}).get('statut_locataire') == 'Sorti':
            with get_db_context() as _conn_sortie:
                contexte['retour_actif_possible'] = not _traces_de_sortie(_conn_sortie, id_persistant)

        from db.champs_quittance import lire_libelle_provisions
        contexte['libelle_provisions'] = (lire_libelle_provisions(id_persistant) if id_persistant
                                          else request.form.get('libelle_provisions', ''))

        _bien_en_base = (contexte['fiche_locataire_persistant'] or {}).get('id_bien_affecte')
        with get_db_context() as _conn_avis:
            contexte['bien_taxe_avis'] = _bien_en_base if bail_soumis_tva(_conn_avis, _bien_en_base) else ''
        objet = contexte['fiche_locataire_persistant'] or objet
        if contexte['fiche_locataire_persistant']:
            contexte['nav_scope'] = {
                'niveau': 'locataire',
                'libelle': objet.get('identite_complete') or objet.get('id_locataire'),
            }
    segments = [s['libelle'] for s in (contexte.get('vous_etes_ici') or {}).get('segments', [])]
    titre = objet.get('identite_complete') or identifiant or 'Dossiers locataires'
    if not segments:
        segments = ['Dossiers locataires']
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
        'retour_url': url_for('locataires.locataires_liste'), 'retour_libelle': 'Dossiers locataires',
    }
    if objet.get('id_bien_affecte'):
        contexte['fiche_contexte']['retour_url'] = url_for('locataires.locataires_liste', id_bien=objet['id_bien_affecte'])
    if template == 'locataires_form.html':

        _reprise_affichee = (objet.get('mois_reprise') if not contexte.get('locataire')
                             else contexte['locataire'].get('mois_reprise')) or ''
        if re.match(r'^\d{4}-(0[1-9]|1[0-2])$', str(_reprise_affichee)):
            contexte['reprise_affichee'] = {'mois': _reprise_affichee, 'date': date_reprise_fr(_reprise_affichee),
                                            'veille': veille_reprise_fr(_reprise_affichee)}
    if identifiant and template != 'locataires_form.html':
        contexte['fiche_contexte'].update(
            retour_url=url_for('locataires.locataires_modifier', id_locataire=identifiant, vue_fiche='lecture'),
            retour_libelle='Fiche du dossier')
    if contexte.get('bien_filtre'):
        bien_filtre = contexte['bien_filtre']
        contexte['fiche_contexte'].update(
            chemin=[bien_filtre.get('id_societe') or 'Société non renseignée', bien_filtre['id_bien']],
            titre='Dossiers et historique du bien ' + bien_filtre['id_bien'],
            retour_url=url_for('biens.biens_modifier', id_bien=bien_filtre['id_bien'], vue_fiche='lecture'),
            retour_libelle='Fiche du bien')
    if contexte.get('fiche_locataire_persistant') and template == 'locataires_form.html':
        from database import get_montants_appel_locataire
        contexte['fiche_montants'] = get_montants_appel_locataire(objet)
        if identifiant:
            contexte['fiche_solde'] = get_solde_locataire(identifiant)
    if template == 'locataire_sortie.html':
        import uuid
        contexte['jeton_restitution'] = request.form.get('jeton_restitution') or uuid.uuid4().hex
        from db.gestion import depot_deja_restitue, depot_rendu_avant_la_sortie, dire_depot_rendu, sortie_enregistree
        contexte['sortie_enregistree'] = sortie_enregistree(identifiant, objet)
        contexte['depot_restitue'] = depot_deja_restitue(identifiant)
        contexte['depot_rendu'] = depot_rendu_avant_la_sortie(identifiant)
        contexte['depot_rendu_dit'] = dire_depot_rendu(contexte['depot_rendu']) if contexte['depot_rendu'] else None
        from db.depot_garantie import aide_loyer_garde
        contexte['loyer_garde'] = None if contexte['depot_rendu'] else aide_loyer_garde(identifiant)
        contexte['cles_proposees'] = _cles_proposees(identifiant, contexte['depot_rendu'])

        contexte['avertissements_prescription'] = []
        if identifiant:
            from db.loyers import sommes_dues_suivies, get_locataire_pour_avis
            from routes.locatif.relances import avertissements_prescription
            _sommes = sommes_dues_suivies(identifiant)
            _bien = get_locataire_pour_avis(identifiant) if _sommes is not None else None
            if _bien:
                contexte['avertissements_prescription'] = avertissements_prescription(
                    _sommes, _bien.get('regime_location'), type_lot=_bien.get('type_lot'))
    if template == 'locataires_form.html':
        contexte['trimestres_ref'] = _trimestres_reference(contexte)

        if contexte.get('docs_acte_garant') is None:
            contexte['docs_acte_garant'] = (
                _options_documents_provenance_locataire(identifiant)
                if contexte.get('fiche_locataire_persistant') else [])
        listes_fiche = dict(LISTES_LOCATAIRES)
        _persistant = contexte.get('fiche_locataire_persistant')
        if _persistant and _persistant.get('statut_locataire') != 'Sorti':

            listes_fiche['statut_locataire'] = tuple(o for o in listes_fiche['statut_locataire'] if o[0] != 'Sorti')
        contexte['choix'] = construire_choix(
            {**listes_fiche, 'garant_acte_id_document': liste_actes_garant(contexte['docs_acte_garant'])},
            contexte.get('locataire'), contexte.get('fiche_locataire_persistant'),
            a_renseigner=A_RENSEIGNER_LOCATAIRE)
    if template in ('locataire_sortie.html', 'locataire_sortie_bilan.html') and identifiant:

        from db.gestion import point_loyer_du_preavis
        depart, motif, date_fin = None, None, None
        if template == 'locataire_sortie.html':
            depart = request.form.get('date_sortie') or request.args.get('date_sortie') or date.today().isoformat()
            motif, date_fin = _motif_tape()
            _fiche_sortie = get_locataire(identifiant)
            if _fiche_sortie:
                from db.fin_loyer import aides_de_la_date_de_sortie, choix_a_la_sortie, refus_du_motif
                from db.gestion import contexte_bail_locataire
                _bail = contexte_bail_locataire(_fiche_sortie)
                contexte['motifs_fin'] = choix_a_la_sortie(_fiche_sortie, _bail, motif, date_fin)
                contexte['aides_date'] = aides_de_la_date_de_sortie(_fiche_sortie, _bail)
                if request.method == 'GET':
                    contexte['motif_refuse'] = refus_du_motif(_fiche_sortie, _bail, motif, date_fin, depart)
        contexte['point_preavis'] = '' if contexte.get('dates_a_corriger') else point_loyer_du_preavis(
            identifiant, depart, motif=motif, date_fin=date_fin)
        if contexte.get('dates_a_corriger') and contexte.get('aides_date'):
            contexte['aides_date']['conge'] = ''
        if contexte.get('dates_a_corriger'):
            from db.dates_sortie import CHAMPS
            contexte['champs_dates'] = [(champ, nom, (request.form.get(champ) or objet.get(champ) or '')[:10]) for champ, nom in CHAMPS]
    if contexte.get('logement_depart'):
        from db.dates_sortie import choix_du_logement
        contexte['choix_logement'] = choix_du_logement(contexte['logement_depart'])
    if template == 'locataires_form.html':
        contexte.update(_contexte_du_conge(contexte.get('locataire'), contexte.get('fiche_locataire_persistant')))
    operation = {'locataire_sortie.html': 'Sortie du dossier',
     'locataire_sortie_bilan.html': 'Bilan de sortie',
     'locataire_dossier_legal.html': 'Dossier légal'}.get(template)
    if operation:
        contexte['fiche_contexte']['titre'] = operation + ' — ' + str(contexte['fiche_contexte']['titre'])
    if fiche_etat_saisie is None:
        if request.method != 'GET':
            raise ValueError('Le résultat du POST doit être explicite avant rendu.')
        fiche_etat_saisie = 'propre'
    contexte['fiche_etat_saisie'] = fiche_etat_saisie
    if fiche_etat_saisie == 'refus':
        reponse = reponse_navigation('refus')
        if reponse is not None:
            return reponse
    html = render_template(template, **contexte)
    if fiche_etat_saisie == 'confirmation':
        reponse = reponse_navigation('confirmation', formulaire_html=html)
        if reponse is not None:
            return reponse
    return html

def _retour_navigation(defaut):
    destination = destination_navigation(defaut)
    return reponse_navigation('succes', destination=destination) or redirect(destination)

def _resultat_a_verifier_navigation(cle, action, verification):
    reponse = reponse_navigation('a_verifier', destination=verification)
    return reponse or resultat_a_verifier(cle, action, verification)

def _contexte_documents_niveau3_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    documents = [dict(d) for d in (get_documents_par_locataire(id_locataire) or [])]
    orphelins = [dict(d) for d in (get_documents_orphelins_bien_pour_locataire(id_locataire) or [])]
    return {
        'documents_niveau3': documents,
        'documents_orphelins': orphelins,
    }

def _contexte_controle_relationnel_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    return {
        'controle_relationnel_documents': construire_controle_relationnel_locataire(id_locataire),
    }
from datetime import date, datetime, timedelta
from helpers_flash import flash_db_error

bp = Blueprint('locataires', __name__)

_DOC_CATEGORIES = ['identification', 'co_titulaire', 'bail', 'finances', 'garant', 'assurance', 'conge']

_STATUTS_EDL_VALIDES = {'valide', 'validé', 'signe', 'signé'}
_CHAMPS_PROVENANCE_LOT1 = (
    'date_entree_bail',
    'date_expiration_bail',
    'loyer_hc_bail',
    'charges_bail',
    'depot_garantie',
    'loyer_hc_indexe',
    'charges_actuelles',
    'date_derniere_revision',
)
_LIBELLES_CHAMPS_PROVENANCE_LOT1 = {
    'date_entree_bail': "Entree bail",
    'date_expiration_bail': "Prochaine echeance du bail",
    'loyer_hc_bail': "Loyer HC bail",
    'charges_bail': "Charges bail",
    'depot_garantie': "Depot de garantie",
    'loyer_hc_indexe': "Loyer HC actuel",
    'charges_actuelles': "Charges actuelles",
    'date_derniere_revision': "Date derniere revision",
}
_PROVENANCE_SOURCE_UI = {
    'manuel_ui': ('Saisie manuelle', 'bg-secondary'),
    'document_juridique': ('Doc. juridique', 'bg-info text-dark'),
    'calcul_indexation': ('Calcul / indexation', 'bg-primary'),
    'reprise_non_prouvee': ('Reprise non prouvée', 'bg-light text-dark border'),
}

def _extraire_renouvellement_tacite(donnees, valeur_par_defaut=1):
    """Documentation retirée de la version publique."""
    if ('renouvellement_tacite_present' not in donnees
            and 'renouvellement_tacite' not in donnees):
        return 1 if valeur_par_defaut else 0
    return 1 if donnees.get('renouvellement_tacite') else 0

_SOCLE_CHAMPS_MONTANTS = ('loyer_hc_bail', 'charges_bail', 'depot_garantie', 'solde_report', 'solde_ouverture')

TEXTE_IMPOTS_REFACTURES = ("Impôts refacturés par échéance : montant en euros, positif ou nul (exemple : 125,40), "
                           "ou laissez vide.")

def lire_impots_refactures(texte):
    """Documentation retirée de la version publique."""
    if (texte or '').strip() == '':
        return None, True
    centimes = centimes_saisis_ou_none(texte)
    return (None, False) if centimes is None or centimes < 0 else (centimes, True)

TEXTE_JOUR_LIMITE_PAIEMENT = "Jour limite de paiement : un nombre entier de 1 à 28 (exemple : 5), ou laissez vide."

def lire_jour_limite_paiement(texte):
    """Documentation retirée de la version publique."""
    brut = (texte or '').strip()
    if brut == '':
        return None, True
    if not (brut.isascii() and brut.isdigit()):
        return None, False
    jour = int(brut)
    if 1 <= jour <= 28:
        return jour, True
    return None, False

def _locataire_formulaire_soumis(donnees, renouvellement_tacite, base=None):
    """Documentation retirée de la version publique."""
    locataire = dict(base or {})
    locataire.update(donnees)
    for champ in _SOCLE_CHAMPS_MONTANTS:
        locataire.setdefault(champ, '')
    locataire['renouvellement_tacite'] = 1 if renouvellement_tacite else 0
    return locataire

def _statut_edl_normalise(statut):
    return (statut or '').strip().lower()

def _badge_provenance(source_type):
    libelle, classe = _PROVENANCE_SOURCE_UI.get(
        source_type or '',
        _PROVENANCE_SOURCE_UI['reprise_non_prouvee'],
    )
    return {'source_type': source_type or 'reprise_non_prouvee', 'libelle': libelle, 'classe': classe}

def _construire_badges_provenance(provenances):
    badges = {}
    for champ in _CHAMPS_PROVENANCE_LOT1:
        source = (provenances.get(champ) or {}).get('source_type') if provenances else None
        badges[champ] = _badge_provenance(source)
    return badges

def _libelle_court_document_provenance(document):
    if not document:
        return ""
    nom = (
        (document.get('nom_affiche') or '').strip()
        or (document.get('nom_fichier') or '').strip()
        or (document.get('id_document') or '').strip()
    )
    type_document = (document.get('type_document') or '').strip().replace('_', ' ')
    date_document = (document.get('date_emission') or '').strip()[:10]
    details = [valeur for valeur in (type_document, date_document) if valeur]
    if details:
        nom = f"{nom} ({' - '.join(details)})"
    if len(nom) > 180:
        nom = nom[:177].rstrip() + "..."
    return nom

def _options_documents_provenance_locataire(id_locataire):
    documents = [dict(d) for d in (get_documents_par_locataire(id_locataire) or [])]
    options = []
    for document in documents:
        id_document = str(document.get('id_document') or '').strip()
        if not id_document:
            continue
        options.append({
            'id_document': id_document,
            'libelle': _libelle_court_document_provenance(document),
        })
    return options

def _contexte_edl_sortie(id_locataire, id_bien):
    """Documentation retirée de la version publique."""
    contexte = {
        'edl_sortie': None,
        'edl_entree_valide': None,
        'edl_sortie_valide': False,
        'edl_statut_code': 'absent',
        'edl_statut_libelle': 'Absent',
        'comparaison_possible': False,
    }
    if not id_bien:
        return contexte

    edl_sortie = fetchone("""
        SELECT id_edl, date_edl, statut, document_chemin, document_nom_affiche
        FROM etats_lieux
        WHERE id_locataire=? AND id_bien=? AND type_edl='Sortie'
          AND (archive=0 OR archive IS NULL)
        ORDER BY date_edl DESC, id_edl DESC LIMIT 1
    """, (id_locataire, id_bien))
    edl_entree_valide = fetchone("""
        SELECT id_edl, date_edl, statut
        FROM etats_lieux
        WHERE id_locataire=? AND id_bien=? AND type_edl='Entree'
          AND LOWER(statut) IN ('valide', 'validé', 'signe', 'signé')
          AND (archive=0 OR archive IS NULL)
        ORDER BY date_edl DESC, id_edl DESC LIMIT 1
    """, (id_locataire, id_bien))

    contexte['edl_sortie'] = edl_sortie
    contexte['edl_entree_valide'] = edl_entree_valide
    if not edl_sortie:
        return contexte

    statut_normalise = _statut_edl_normalise(edl_sortie.get('statut'))
    contexte['edl_sortie_valide'] = statut_normalise in _STATUTS_EDL_VALIDES
    if statut_normalise in {'signe', 'signé'}:
        contexte['edl_statut_code'] = 'signe'
        contexte['edl_statut_libelle'] = 'Signé'
    elif statut_normalise in {'valide', 'validé'}:
        contexte['edl_statut_code'] = 'valide'
        contexte['edl_statut_libelle'] = 'Validé'
    else:
        contexte['edl_statut_code'] = 'brouillon'
        contexte['edl_statut_libelle'] = edl_sortie.get('statut') or 'Brouillon'
    contexte['comparaison_possible'] = bool(edl_entree_valide and contexte['edl_sortie_valide'])
    return contexte

def _sauvegarder_documents_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    from werkzeug.utils import secure_filename
    import uuid as _uuid
    from datetime import datetime as _dt
    bilan = {'enregistres': [], 'refuses': [], 'a_verifier': []}
    locataire_courant = get_locataire(id_locataire)
    id_bien_affecte = ((locataire_courant or {}).get('id_bien_affecte') or '').strip()

    date_attestation = str((locataire_courant or {}).get('date_attestation_assurance') or '').strip()
    attestation_jointe = False
    for cat in _DOC_CATEGORIES:
        fichiers = request.files.getlist(f'doc_{cat}')
        for fichier in fichiers:
            if not fichier or fichier.filename == '':
                continue
            original_name = fichier.filename
            from helpers import allowed_file as _allowed
            if not _allowed(original_name):
                bilan['refuses'].append({'nom': original_name, 'motif': 'Type de fichier non autorisé.'})
                continue
            if not id_bien_affecte:
                bilan['refuses'].append({'nom': original_name, 'motif': 'Aucun bien affecté au locataire.'})
                continue
            type_document, note_categorie = mapper_categorie_locataire_vers_type_document(cat)
            id_document = 'DOC-' + _uuid.uuid4().hex[:12]

            try:
                valider_document_bail_unique_locataire(
                    id_document, id_locataire, type_document=type_document, statut='Valide')
            except ValueError as erreur:
                bilan['refuses'].append({'nom': original_name, 'motif': message_pour_utilisateur(erreur)})
                continue
            try:
                safe_name = secure_filename(original_name)

                try:
                    folder = chemin_document_confine(os.path.join('docs_locataire', str(id_locataire), cat), UPLOAD_DIR)
                except ValueError:
                    bilan['refuses'].append({'nom': original_name, 'motif': 'Dossier documentaire non autorisé.'})
                    continue
                os.makedirs(folder, exist_ok=True)
                dest = os.path.join(folder, safe_name)
                if os.path.exists(dest):
                    safe_name = _dt.now().strftime('%Y%m%d_%H%M%S_') + safe_name
                    dest = os.path.join(folder, safe_name)
                fichier.save(dest)
                chemin_relatif = os.path.join('docs_locataire', str(id_locataire), cat, safe_name)
                ajouter_document_enrichi(
                    id_document=id_document,
                    type_entite='',
                    id_entite='',
                    type_document=type_document,
                    nom_fichier=original_name,
                    nom_affiche=original_name,
                    chemin_fichier=chemin_relatif,
                    chemin_fichier_absolu=dest,
                    statut='Valide',
                    notes=note_categorie,
                    date_emission=date_attestation if cat == 'assurance' else _dt.now().strftime('%Y-%m-%d'),
                    date_indexation=_dt.now().strftime('%Y-%m-%dT%H:%M:%S'),
                    niveau_exploitation='A',
                    biens_lies=[(id_bien_affecte, 'direct')],
                    locataires_lies=[id_locataire],
                )
            except Exception as erreur:
                logging.error(
                    "Echec enregistrement document locataire %s (categorie=%s, fichier=%s) : %s",
                    id_locataire, cat, original_name, erreur, exc_info=True,
                )

                motif = message_pour_utilisateur(erreur) if isinstance(erreur, MessageUtilisateur) else (
                    "Erreur technique pendant l'enregistrement ; vérifiez la présence de la pièce et ses liens.")
                bilan['a_verifier'].append({'nom': original_name, 'motif': motif})
            else:
                bilan['enregistres'].append(original_name)
                attestation_jointe = attestation_jointe or cat == 'assurance'
    if attestation_jointe:
        if date_attestation:
            from db.loyers import date_saisie_affichee
            flash(f"Attestation d'assurance ajoutée à la date de la fiche : {date_saisie_affichee(date_attestation)}. "
                  "Si la nouvelle est plus récente, corrigez « Date de l'attestation ».", 'info')
        else:
            flash("Attestation d'assurance ajoutée sans date. Écrivez « Date de l'attestation » : sans elle, "
                  "l'alerte reste.", 'warning')
    return bilan

def _reponse_documents_partiels(id_locataire, bilan, *, creation=False):
    """Documentation retirée de la version publique."""
    cle = 'locataires_form:1::dossier' if creation else f'locataires_form:1:{id_locataire}:dossier'
    action = (url_for('locataires.locataires_ajouter') if creation else
              url_for('locataires.locataires_modifier', id_locataire=id_locataire))
    verification_url = url_for('locataires.locataires_modifier', id_locataire=id_locataire,
                               _anchor='accordion-documents-niveau3')
    phrases = [f'La fiche locataire « {id_locataire} » est enregistrée.']
    if bilan['enregistres']:
        phrases.append('Pièces enregistrées : ' + ', '.join(bilan['enregistres']) + '.')
    for piece in bilan['refuses']:
        phrases.append(f"Pièce « {piece['nom']} » non enregistrée : {piece['motif']}")
    for piece in bilan['a_verifier']:
        phrases.append(f"Pièce « {piece['nom']} » : résultat à vérifier. {piece['motif']}")
    phrases.append("Consultez la fiche et ses documents pour traiter la pièce existante. "
                   "Ne renvoyez pas l'ensemble de cette mise à jour : les données enregistrées ne sont pas annulées.")
    message = ' '.join(phrases)
    reponse = reponse_navigation('a_verifier', destination=verification_url, messages=phrases)
    if reponse is not None:
        return reponse
    if est_carte_interne():
        return verification_carte_interne(cle, action, message, verification_url,
                                         'Consulter la fiche et ses documents')
    return render_template('locataire_documents_resultat_partiel.html',
                           message=message, verification_url=verification_url), 500

def _confirmation_changement_dg(locataire, montant_propose, mois_retenus, loyer_contractuel, id_bien, *,
                                consommer=True, forcer=False):
    """Documentation retirée de la version publique."""
    import secrets
    id_locataire = locataire['id_locataire']
    attendu = {'id_locataire': id_locataire, 'avant': locataire.get('depot_garantie'),
               'apres': montant_propose, 'mois': mois_retenus,
               'loyer_contractuel': loyer_contractuel, 'id_bien': id_bien}
    precedent = session.get('_confirmation_dg') or {}
    if montant_propose == attendu['avant']:
        if precedent.get('id_locataire') == id_locataire:
            session.pop('_confirmation_dg', None)
        return None
    if (not forcer and request.form.get('confirmer_changement_dg') == '1'
            and {k: precedent.get(k) for k in attendu} == attendu
            and precedent.get('jeton')
            and secrets.compare_digest(precedent['jeton'], request.form.get('confirmation_dg_jeton', ''))):
        if consommer:
            session.pop('_confirmation_dg', None)
        return None
    confirmation = {**attendu, 'jeton': secrets.token_urlsafe(24)}
    session['_confirmation_dg'] = confirmation
    return confirmation

def _confirmation_changement_reprise(id_locataire, apres_reprise, apres_ouverture, etat, *, consommer=True, forcer=False):
    """Documentation retirée de la version publique."""
    import secrets
    attendu = {'id_locataire': id_locataire, 'reprise': apres_reprise or None, 'ouverture': int(apres_ouverture or 0)}
    precedent = session.get('_confirmation_reprise') or {}
    if (not forcer and request.form.get('confirmer_changement_reprise') == '1'
            and {k: precedent.get(k) for k in attendu} == attendu
            and precedent.get('jeton')
            and secrets.compare_digest(precedent['jeton'], request.form.get('confirmation_reprise_jeton', ''))):
        if consommer:
            session.pop('_confirmation_reprise', None)
        return None
    confirmation = {**attendu, 'jeton': secrets.token_urlsafe(24), 'phrase': phrase_ecart(etat),
                    'date_reprise': etat['date_reprise']}
    session['_confirmation_reprise'] = {k: confirmation[k] for k in (*attendu, 'jeton')}
    return confirmation

@bp.route('/locataires')
def locataires_liste():
    page       = safe_int(request.args.get('page'), 1)
    recherche  = request.args.get('q', '').strip()
    statut     = request.args.get('statut', '')

    id_societe = request.args.get('id_societe') or request.args.get('societe', '')
    id_bien = (request.args.get('id_bien') or '').strip()
    bien_filtre = get_bien(id_bien) if id_bien else None
    if id_bien and not bien_filtre:
        abort(404)
    origine    = (request.args.get('origine') or '').strip().lower()
    retour     = (request.args.get('retour') or '').strip()
    focus_bien = (request.args.get('focus_bien') or '').strip()
    action_code = (request.args.get('action_code') or '').strip()
    if origine == 'saisie-guidee' and not retour:
        retour = '/parametres/saisie-guidee'
    locataires_all = get_locataires(statut if statut else None, id_societe if id_societe else None)
    if id_bien:
        locataires_all = [l for l in locataires_all if l.get('id_bien_affecte') == id_bien]
    societes   = get_societes()
    contexte_saisie_guidee = None
    if origine == 'saisie-guidee':
        bien_cible = get_bien(focus_bien) if focus_bien else None
        societe_cible = None
        societe_cible_id = id_societe or (bien_cible.get('id_societe') if bien_cible else '')
        if societe_cible_id:
            societe_cible = next(
                (s for s in societes if s.get('id_societe') == societe_cible_id),
                None,
            )
        action_libelle = {
            'rattacher_locataire_actif': 'Rattacher un locataire actif',
        }.get(action_code) or 'Action de saisie guidée'
        contexte_saisie_guidee = {
            'retour': retour,
            'focus_bien': focus_bien,
            'action_code': action_code,
            'action_libelle': action_libelle,
            'nom_societe': (societe_cible or {}).get('nom_societe') or '',
            'etapes': [
                "Vérifiez qu'aucun locataire actif n'est déjà rattaché à ce bien.",
                "Si la liste est vide, utilisez « Ajouter un locataire ».",
                "Rattachez le locataire au bien ciblé puis enregistrez.",
            ],
        }

    nb_total     = len(locataires_all)
    nb_actifs    = sum(1 for l in locataires_all if l['statut_locataire'] == 'Actif')
    nb_sortis    = sum(1 for l in locataires_all if l['statut_locataire'] != 'Actif')
    nb_sans_bien = sum(1 for l in locataires_all if not l['id_bien_affecte'])

    from database import get_montants_appel_locataire
    loyer_total  = sum(
        sum(get_montants_appel_locataire(l))
        for l in locataires_all if l['statut_locataire'] == 'Actif')
    if recherche:
        r = recherche.lower()
        locataires_all = [l for l in locataires_all
                          if r in (l['identite_complete'] or '').lower()
                          or r in (l['email_contact'] or '').lower()
                          or r in (l['telephone'] or '').lower()
                          or r in (l['id_bien_affecte'] or '').lower()]

    for loc in locataires_all:
        loc['completude'] = calculer_completude_locataire(loc)

        _loyer_act, _charges_act = get_montants_appel_locataire(loc)
        loc['_loyer_actuel']    = _loyer_act
        loc['_charges_actuelles'] = _charges_act
        loc['_total_actuel']    = _loyer_act + _charges_act
    nb_dossiers_incomplets = sum(1 for loc in locataires_all
                                 if loc['completude']['niveau'] == 'rouge')
    locataires, pg = paginer(locataires_all, page, par_page=25)

    args_navigation = {}
    if id_bien:
        args_navigation['id_bien'] = id_bien
    if recherche:
        args_navigation['q'] = recherche
    if statut:
        args_navigation['statut'] = statut
    if id_societe:
        args_navigation['societe'] = id_societe
    if contexte_saisie_guidee:
        args_navigation['origine'] = 'saisie-guidee'
        if retour:
            args_navigation['retour'] = retour
        if focus_bien:
            args_navigation['focus_bien'] = focus_bien
        if action_code:
            args_navigation['action_code'] = action_code
    args_recherche = {k: v for k, v in args_navigation.items() if k != 'q'}
    return _rendre_fiche('locataires_liste.html', locataires=locataires, pg=pg,
                           statut_filtre=statut, societes=societes, filtre_societe=id_societe,
                           filtre_bien=id_bien, bien_filtre=bien_filtre,
                           recherche=recherche, placeholder="Rechercher un locataire…",
                           nb_total=nb_total,
                           nb_actifs=nb_actifs, nb_sortis=nb_sortis,
                           nb_sans_bien=nb_sans_bien, loyer_total=loyer_total,
                           nb_dossiers_incomplets=nb_dossiers_incomplets,
                           contexte_saisie_guidee=contexte_saisie_guidee,
                           args_recherche=args_recherche,
                           args_pagination=args_navigation)

@bp.route('/locataires/ajouter', methods=['GET','POST'])
def locataires_ajouter():
    ecriture_effectuee = False
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    carte = preparer_retour_carte('bien', 'id_bien_affecte')

    _id_soc_filtre_ajout = session.get('id_societe')
    if _id_soc_filtre_ajout:
        biens = [b for b in get_biens_actifs() if b['id_societe'] == _id_soc_filtre_ajout]
    else:
        biens = get_biens_actifs()
    id_bien_preselection = ''
    bien_preselection = None
    if request.method == 'GET':
        id_bien_demande = (
            request.args.get('id_bien')
            or request.args.get('id_bien_affecte')
            or ''
        ).strip()
        bien_preselection = next(
            (b for b in biens if b.get('id_bien') == id_bien_demande), None)
        if bien_preselection:
            id_bien_preselection = id_bien_demande
    if request.method == 'POST':
        f = request.form.to_dict(flat=True)
        f['date_expiration_bail'] = (f.get('date_expiration_bail') or '').strip()
        _renouvellement_tacite = _extraire_renouvellement_tacite(f, valeur_par_defaut=1)

        _bien_regle = get_bien(f.get('id_bien_affecte', '')) if f.get('id_bien_affecte') else None
        _regime_regle = (_bien_regle or {}).get('regime_location')
        if est_mobilite(_regime_regle):
            _renouvellement_tacite = 0
            if (f.get('nb_mois_dg') or '').strip() == '':
                f['nb_mois_dg'] = '0'
        if carte and not carte['valide']:
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite),
                                   biens=biens, action='Ajouter', indices_irl=_indices_irl_fiche(), docs_par_cat=None)

        _deduits, _obligatoires, _imposes, _refus_loi = regles_creation_locataire(
            _regime_regle, f.get('garant_nom'), (_bien_regle or {}).get('type_lot'),
            (_bien_regle or {}).get('indice_revision'))
        try:
            choix = resoudre_choix(
                f, {**LISTES_LOCATAIRES, 'garant_acte_id_document': liste_actes_garant([])},
                defauts=DEFAUTS_CREATION_LOCATAIRES, obligatoires=_obligatoires, deduits=_deduits,
                imposes=_imposes, refus=_refus_loi, sans_defaut=True)
            _clause = clause_precaire_incomplete(_regime_regle, choix['periodicite_revision'], choix['indice_type_commercial'],
                                                 (_bien_regle or {}).get('indice_revision'))
            if _clause:
                raise ChoixRefuse(_clause)
        except ChoixRefuse as refus:
            for erreur in refus.erreurs:
                flash(erreur, 'danger')
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite),
                                   biens=biens, action='Ajouter', indices_irl=_indices_irl_fiche(), docs_par_cat=None)

        _impots_new, _impots_lisible = lire_impots_refactures(f.get('impots_refactures'))
        if not _impots_lisible:
            flash(TEXTE_IMPOTS_REFACTURES, 'danger')
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite),
                                   biens=biens, action='Ajouter', indices_irl=_indices_irl_fiche(), docs_par_cat=None)

        _jour_new, _jour_lisible = lire_jour_limite_paiement(f.get('jour_limite_paiement'))
        if not _jour_lisible:
            flash(TEXTE_JOUR_LIMITE_PAIEMENT, 'danger')
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite),
                                   biens=biens, action='Ajouter', indices_irl=_indices_irl_fiche(), docs_par_cat=None)
        _bien_val = get_bien(f.get('id_bien_affecte', ''))
        _regime_val = (_bien_val['regime_location'] if _bien_val else None) if _bien_val else None
        _regime_logement = regime_loi_1989(_regime_val, (_bien_val or {}).get('type_lot'))
        try:
            _res_val_loc = valider_locataire({**f, **choix}, mode='creation', regime_location=_regime_logement)
            for _avert in _res_val_loc.get('avertissements', []):
                flash(_avert, 'warning')

            for _avert in avertissements_indices(_regime_val, (_bien_val or {}).get('indice_revision'),
                                                 choix['indice_type_commercial'],
                                                 type_lot=(_bien_val or {}).get('type_lot')):
                flash(_avert, 'warning')
        except ValidationError as ve:
            for err in ve.erreurs:
                flash(err, 'danger')
            indices_irl = _indices_irl_fiche()
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(
                                       f, _renouvellement_tacite
                                   ),
                                   biens=biens, action='Ajouter', indices_irl=indices_irl,
                                   docs_par_cat=None)

        _err_duree = valider_duree_bail(
            f.get('date_entree_bail', ''),
            f.get('date_expiration_bail', ''),
            _regime_logement
        )
        if _err_duree:
            for e in _err_duree:
                flash(e, 'danger')
            indices_irl = _indices_irl_fiche()
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(
                                       f, _renouvellement_tacite
                                   ),
                                   biens=biens, action='Ajouter', indices_irl=indices_irl,
                                   docs_par_cat=None)
        try:
            loyer = euros_to_cents(f.get('loyer_hc_bail') or 0)
            charges = euros_to_cents(f.get('charges_bail') or 0)
            from services.depot_garantie import calculer_depot

            _loyer_actuel_str = f.get('loyer_hc_actuel', '').strip()
            _charges_act_str  = f.get('charges_actuelles', '').strip()
            loyer_hc_indexe   = euros_to_cents(_loyer_actuel_str) if _loyer_actuel_str else 0
            charges_act       = euros_to_cents(_charges_act_str) if _charges_act_str else 0

            if not loyer_hc_indexe or loyer_hc_indexe <= 0:
                loyer_hc_indexe = loyer
            bien_sel = get_bien(f.get('id_bien_affecte',''))
            regime_loc = regime_loi_1989((bien_sel['regime_location'] if bien_sel else 'Vide') or 'Vide',
                                         (bien_sel or {}).get('type_lot'))
            zone_tendue_bien = bool(bien_sel and bien_sel.get('zone_tendue'))

            _id_soc_session = session.get('id_societe')
            if bien_sel and _id_soc_session and bien_sel.get('id_societe') != _id_soc_session:
                flash("Ce bien appartient à une autre société. "
                      "Changez de société ou sélectionnez un autre bien.", 'danger')
                indices_irl = _indices_irl_fiche()
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=_locataire_formulaire_soumis(
                                           f, _renouvellement_tacite
                                       ),
                                       biens=biens, action='Ajouter', indices_irl=indices_irl,
                                       docs_par_cat=None)
            nb_mois_dg, dg = calculer_depot(f.get('nb_mois_dg'), loyer, regime_loc)

            _type_charges_new = choix['type_charges']
            if regime_loc == 'Vide' and _type_charges_new == 'Forfait':
                flash("⚠ Attention : les charges au forfait sont interdites en location vide "
                      "(Art. 23 loi 89-462, décret 87-713). Seules les provisions sur charges "
                      "avec régularisation annuelle sont autorisées.", 'warning')

            try:
                _quote_part_new = round(float(f.get('quote_part_charges', 100) or 100) / 100.0, 4)
            except (ValueError, TypeError):
                flash("La quote-part de charges doit être un nombre entre 0% et 100%.", 'danger')
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite),
                                       biens=biens, action='Ajouter', indices_irl=_indices_irl_fiche(),
                                       docs_par_cat=None)

            if _quote_part_new < 0 or _quote_part_new > 1:
                flash(
                    "La quote-part de charges doit être comprise entre 0 et 1 (0% à 100%).",
                    "danger"
                )
                indices_irl = _indices_irl_fiche()
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=_locataire_formulaire_soumis(
                                           f, _renouvellement_tacite
                                       ),
                                       biens=biens, action='Ajouter',
                                       indices_irl=indices_irl, docs_par_cat=None)

            _trimestre_irl_ref_new = (f.get('trimestre_irl_ref') or '').strip()
            if ((f.get('date_derniere_revision') or '').strip() and not _trimestre_irl_ref_new
                    and not est_mobilite(_regime_val)):
                flash(TRIMESTRE_NON_REMPLI, 'warning')
            from db.fin_loyer import QUESTION_SANS_REPONSE, motif_a_ecrire
            _motif_fin, _date_fin, _sans_reponse = motif_a_ecrire(f, {}, _bail_du_bien(f.get('id_bien_affecte')))
            if _sans_reponse:
                flash(QUESTION_SANS_REPONSE, 'danger')
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='confirmation',
                                       locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite),
                                       biens=biens, action='Ajouter', indices_irl=_indices_irl_fiche(),
                                       docs_par_cat=None)

            with get_db_context() as _conn_avis:
                _avis_new = periodicite_avis_a_ecrire(
                    _conn_avis, f['id_bien_affecte'], choix['periodicite_avis'], 'mensuel')

                _adresse_new = adresse_preneur_a_ecrire(_conn_avis, f['id_bien_affecte'], f.get('adresse_preneur'), '')
            execute("""INSERT INTO locataires
                (id_locataire, id_bien_affecte, identite_complete, email_contact,
                 telephone, date_entree_bail, date_expiration_bail, trimestre_irl_ref,
                 renouvellement_tacite,
                 loyer_hc_bail, charges_bail, depot_garantie, nb_mois_dg,
                 loyer_hc_indexe, variation_pct, consentement_email, statut_locataire,
                 notes, periodicite_revision, solde_ouverture, periodicite_quittance,
                 garant_nom, garant_email, garant_telephone, garant_adresse, garant_type,
                 garant_acte_type, garant_acte_date, garant_acte_id_document,
                 desactiver_alerte_email, date_derniere_revision,
                 type_charges, date_conge_bailleur, date_conge_locataire, motif_conge,
                 assurance_nom, assurance_numero_contrat,
                 assurance_date_debut, assurance_date_fin, assurance_attestation_ok,
                 date_attestation_assurance,
                 charges_actuelles,
                 co_titulaire_nom, co_titulaire_email, co_titulaire_telephone,
                 indice_type_commercial, quote_part_charges,
                 mode_charges_commercial, libelle_provisions,
                 provisions_regularisees, impots_refactures, jour_limite_paiement, periodicite_avis, adresse_preneur,
                 motif_fin_loyer, date_fin_loyer)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (f['id_locataire'].strip(), f['id_bien_affecte'],

                 _res_val_loc['identite_complete'], _res_val_loc['email_contact'],
                 f.get('telephone',''), f.get('date_entree_bail',''),
                 f.get('date_expiration_bail',''), _trimestre_irl_ref_new,
                 _renouvellement_tacite,
                 loyer, charges, dg, nb_mois_dg, loyer_hc_indexe, 0,
                 1 if f.get('consentement_email') else 0,
                 choix['statut_locataire'],
                 f.get('notes',''), choix['periodicite_revision'],
                 euros_to_cents(f.get('solde_ouverture') or 0),
                 choix['periodicite_quittance'],
                 f.get('garant_nom',''), f.get('garant_email',''),
                 f.get('garant_telephone',''), f.get('garant_adresse',''),
                 choix['garant_type'],
                 choix['garant_acte_type'], f.get('garant_acte_date',''),
                 choix['garant_acte_id_document'],
                 1 if f.get('desactiver_alerte_email') else 0,
                 f.get('date_derniere_revision', ''),
                 choix['type_charges'],
                 f.get('date_conge_bailleur',''),
                 f.get('date_conge_locataire',''),
                 choix['motif_conge'],
                 f.get('assurance_nom', ''),
                 f.get('assurance_numero_contrat', ''),
                 f.get('assurance_date_debut', ''),
                 f.get('assurance_date_fin', ''),
                 1 if f.get('assurance_attestation_ok') else 0,
                 f.get('date_attestation_assurance', ''),
                 charges_act,
                 f.get('co_titulaire_nom','').strip(),
                 f.get('co_titulaire_email','').strip(),
                 f.get('co_titulaire_telephone','').strip(),
                 choix['indice_type_commercial'],
                 _quote_part_new,
                 choix['mode_charges_commercial'],

                 (f.get('libelle_provisions') or '').strip(),

                 choix['provisions_regularisees'] or None, _impots_new,

                 _jour_new,

                 _avis_new,

                 _adresse_new, _motif_fin, _date_fin))
            ecriture_effectuee = True

            _recaler_chaine_apres_fiche(f['id_locataire'].strip(), "création de la fiche du locataire")
            _lot1_creation = {
                'date_entree_bail': (f.get('date_entree_bail') or '').strip(),
                'date_expiration_bail': (f.get('date_expiration_bail') or '').strip(),
                'loyer_hc_bail': (f.get('loyer_hc_bail') or '').strip(),
                'charges_bail': (f.get('charges_bail') or '').strip(),
                'depot_garantie': (f.get('depot_garantie') or '').strip(),
                'loyer_hc_indexe': _loyer_actuel_str,
                'charges_actuelles': _charges_act_str,
                'date_derniere_revision': (f.get('date_derniere_revision') or '').strip(),
            }
            for _champ, _saisie in _lot1_creation.items():
                if _saisie != '':
                    upsert_provenance_champ('locataire', f['id_locataire'].strip(), _champ, 'manuel_ui')

            bilan_documents = _sauvegarder_documents_locataire(f['id_locataire'].strip())

            enregistrer_action('creation', 'locataire', f['id_locataire'].strip(),
                               f"Locataire « {_res_val_loc['identite_complete']} » créé",
                               ip_source=request.remote_addr)
            if bilan_documents['refuses'] or bilan_documents['a_verifier']:
                return _reponse_documents_partiels(f['id_locataire'].strip(), bilan_documents, creation=True)
            flash(f"Locataire « {_res_val_loc['identite_complete']} » ajouté.", 'success')
            for avertissement in messages_du_locataire(f['id_locataire'].strip()):
                flash(avertissement, 'warning')
            return _retour_navigation(
                url_retour_carte('locataire', f['id_locataire'].strip())
                or url_for('locataires.locataires_liste'))
        except sqlite3.IntegrityError as e:

            if not ecriture_effectuee:
                if 'CHEVAUCHEMENT' in str(e):
                    flash("Ce bien est déjà occupé par un locataire actif sur cette période. "
                          "Vérifiez les dates du bail ou le statut du locataire existant.", 'danger')
                else:
                    flash_db_error(e, "ce locataire")
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=_locataire_formulaire_soumis(
                                           f, _renouvellement_tacite
                                       ),
                                       biens=biens, action='Ajouter',
                                       indices_irl=_indices_irl_fiche(), docs_par_cat=None)
            logging.error('Résultat à vérifier : locataires_ajouter', exc_info=True)
            return _resultat_a_verifier_navigation('locataires_form:1::dossier', url_for('locataires.locataires_ajouter'), url_for('locataires.locataires_liste'))
        except sqlite3.OperationalError as e:
            logging.error('Résultat à vérifier : locataires_ajouter', exc_info=True)
            return _resultat_a_verifier_navigation('locataires_form:1::dossier', url_for('locataires.locataires_ajouter'), url_for('locataires.locataires_liste'))
        except Exception as e:
            logging.error('Résultat à vérifier : locataires_ajouter', exc_info=True)
            return _resultat_a_verifier_navigation('locataires_form:1::dossier', url_for('locataires.locataires_ajouter'), url_for('locataires.locataires_liste'))
    indices_irl = _indices_irl_fiche()
    provenance_badges = _construire_badges_provenance({})
    return _rendre_fiche('locataires_form.html', locataire=None, biens=biens,
                           action='Ajouter', indices_irl=indices_irl, docs_par_cat=None,
                           id_bien_preselection=id_bien_preselection,
                           nav_scope=(
                               {'niveau': 'bien',
                                'libelle': bien_preselection.get('adresse_complete') or id_bien_preselection}
                               if bien_preselection else None),
                           provenance_badges=provenance_badges)

def _appele_apres_correction_du_bail(conn, id_locataire, locataire, form, loyer_saisi, charges_saisies):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    borne = conn.execute("SELECT MAX(substr(date_revision, 1, 10)) FROM historique_revisions WHERE id_locataire = ? "
                         "AND indice = 'Renouvellement'", (id_locataire,)).fetchone()[0] or ''
    date_fiche = str(form.get('date_derniere_revision') or locataire.get('date_derniere_revision') or '').strip()[:10]
    revise = bool(date_fiche and date_fiche >= borne) or conn.execute(
        "SELECT 1 FROM historique_revisions WHERE id_locataire = ? AND indice != 'Renouvellement' "
        "AND date_revision >= ?", (id_locataire, borne)).fetchone()
    messages = []

    def _bail(cle):
        ancien = int(locataire.get(cle) or 0)
        if vide_et_inconnu(form.get(cle), locataire.get(cle)):
            return ancien, ancien
        return ancien, euros_to_cents(form.get(cle) or 0)

    def _decider(cle_actuel, saisi, ancien_bail, bail, bloque, suit, message):
        stocke = int(locataire.get(cle_actuel) or 0)
        if saisi is not None and saisi != stocke:
            return saisi
        if bail == ancien_bail:
            return None
        if stocke == 0 or (not bloque and stocke == ancien_bail):
            messages.append(suit.format(montant_fr(stocke or ancien_bail), montant_fr(bail)))
            return bail
        messages.append(message.format(montant_fr(stocke)))
        return None

    ancien_loyer, loyer_bail = _bail('loyer_hc_bail')
    if 'loyer_hc_actuel' in form and not form['loyer_hc_actuel'].strip() and loyer_bail:
        loyer = loyer_bail
    else:

        loyer = _decider('loyer_hc_indexe', loyer_saisi, ancien_loyer, loyer_bail, revise or not loyer_bail,
                         "Le loyer appelé passe de {} à {}. Pour un autre montant, modifiez Loyer HC actuel.",
                         "Le loyer appelé reste {}. Pour le changer, modifiez Loyer HC actuel.")
    charges = None
    ancien_charges, charges_bail = _bail('charges_bail')
    if not ('charges_actuelles' in form and not form['charges_actuelles'].strip()):
        charges = _decider('charges_actuelles', charges_saisies, ancien_charges, charges_bail, False,
                           "Les charges appelées passent de {} à {}. Pour un autre montant, modifiez Charges actuelles.",
                           "Les charges appelées restent {}. Pour les changer, modifiez Charges actuelles.")
    return loyer, charges, messages

def _montants_ou_fin_changes(locataire, form, loyer_saisi, charges_saisies):
    """Documentation retirée de la version publique."""
    for cle in ('loyer_hc_bail', 'charges_bail'):
        if (not vide_et_inconnu(form.get(cle), locataire.get(cle))
                and euros_to_cents(form.get(cle) or 0) != int(locataire.get(cle) or 0)):
            return True
    for cle, saisi, cle_bail in (('loyer_hc_indexe', loyer_saisi, 'loyer_hc_bail'),
                                 ('charges_actuelles', charges_saisies, 'charges_bail')):
        en_base = int(locataire.get(cle) or 0)
        if saisi is None:
            saisi = en_base and int(locataire.get(cle_bail) or 0)
        if saisi != en_base:
            return True
    return (form.get('date_expiration_bail') or '')[:10] != str(locataire.get('date_expiration_bail') or '').strip()[:10]

def _inscrire_le_renouvellement_echu(id_locataire):
    """Documentation retirée de la version publique."""
    from db.loyer_du_bail import appliquer_renouvellements_echus
    from helpers import montant_fr
    with get_db_context(commit=True) as conn:
        inscrits = appliquer_renouvellements_echus(conn, seulement=id_locataire)
    if not inscrits:
        return None
    dernier = inscrits[-1]
    jour = date.fromisoformat(dernier['date_effet']).strftime('%d/%m/%Y')
    return (f"Le bail renouvelé au {jour} vient d'être inscrit sur la fiche : loyer "
            f"{montant_fr(dernier['nouveau_loyer'])}. Refaites votre modification.")

def _nommer_les_mois_deja_appeles(id_locataire, ancien, nouveau):
    """Documentation retirée de la version publique."""
    from db.revision_irl import rappel_flux_deja_appeles
    from db.quittances_presentation import mois_en_lettres
    from helpers import montant_fr
    with get_db_context() as conn:
        rappel = rappel_flux_deja_appeles(conn, id_locataire, date.today().replace(day=1) - timedelta(days=1),
                                          ancien, nouveau)
    if rappel['mois']:
        flash("Loyers déjà appelés, non réécrits : " + ", ".join(mois_en_lettres(m) for m in rappel['mois'])
              + f". Écart total hors charges : {montant_fr(rappel['montant'])}.", 'warning')

@bp.route('/locataires/<id_locataire>/modifier', methods=['GET','POST'])
def locataires_modifier(id_locataire):
    ecriture_effectuee = False
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    carte = preparer_retour_carte()
    locataire = get_locataire(id_locataire)

    _id_soc_filtre_mod = session.get('id_societe')
    if _id_soc_filtre_mod:
        biens = [b for b in get_biens_actifs() if b['id_societe'] == _id_soc_filtre_mod]
    else:
        biens = get_biens_actifs()

    if locataire and locataire['id_bien_affecte']:
        ids_biens = [b['id_bien'] for b in biens]
        if locataire['id_bien_affecte'] not in ids_biens:
            bien_actuel = get_bien(locataire['id_bien_affecte'])
            if bien_actuel:
                biens = list(biens) + [bien_actuel]
    if not locataire: abort(404)

    def _construire_vous_etes_ici_locataire():
        """Documentation retirée de la version publique."""
        try:
            from urllib.parse import quote
            segments = []
            id_bien_loc = locataire.get('id_bien_affecte') or ''
            bien_vei = get_bien(id_bien_loc) if id_bien_loc else None
            if bien_vei:
                id_societe_bien = bien_vei.get('id_societe') or ''
                societe_vei = next(
                    (s for s in get_societes() if s.get('id_societe') == id_societe_bien),
                    None
                )
                nom_societe = (societe_vei.get('nom_societe') if societe_vei else '') or id_societe_bien
                if nom_societe:
                    url_societe = None
                    try:
                        url_societe = url_for('societes.societes_modifier', id_societe=id_societe_bien)
                    except Exception:
                        url_societe = None
                    segments.append({'libelle': nom_societe, 'url': url_societe})
                url_bien = None
                try:
                    url_bien = url_for('biens.biens_modifier', id_bien=id_bien_loc)
                except Exception:
                    url_bien = None
                segments.append({'libelle': id_bien_loc, 'url': url_bien})
            nom_locataire = (locataire.get('identite_complete') or '').strip() or id_locataire
            segments.append({'libelle': nom_locataire, 'url': None})
            if not segments:
                return None
            return {
                'segments': segments,
                'url_carte': (
                    url_for('parametres.cartographie_patrimoine')
                    + '#noeud=locataire:' + quote(id_locataire, safe='')
                ),
            }
        except Exception:
            return None

    vous_etes_ici = _construire_vous_etes_ici_locataire()

    if request.method == 'POST':

        if locataire.get('statut_locataire') == 'Sorti':
            champs_autorises_sorti = {
                'email_contact', 'telephone', 'notes',
                'co_titulaire_nom', 'co_titulaire_email', 'co_titulaire_telephone',
            }
            contacts = {champ: request.form.get(champ, locataire.get(champ))
                        for champ in champs_autorises_sorti}
            locataire_affiche = {**locataire, **contacts}

            def reafficher_contacts_sorti():
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus', locataire=locataire_affiche,
                                       biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                       vous_etes_ici=vous_etes_ici, docs_par_cat=None)

            champs_modifies = set()
            for key in request.form:
                if carte and key in ('origine', 'carte_noeud', 'carte_etat', 'carte_interne', 'carte_actualiser'):
                    continue
                if key == 'confirmation_bail_signe' and request.form[key] == '0':
                    continue
                if key in ('nav_formulaire', 'nav_retour'):
                    continue
                if key != 'csrf_token' and (key not in locataire or request.form[key] != str(locataire.get(key, '') or '')):
                    champs_modifies.add(key)
            champs_interdits = champs_modifies - champs_autorises_sorti
            if champs_interdits:
                flash("Ce locataire est sorti. Seuls les champs de contact (email, téléphone, notes) "
                      "peuvent être modifiés. Champs bloqués : " + ", ".join(sorted(champs_interdits)),
                      'danger')
                return reafficher_contacts_sorti()
            try:

                validation_contacts = valider_locataire({
                    'identite_complete': locataire['identite_complete'],
                    'id_bien_affecte': locataire['id_bien_affecte'],
                    'statut_locataire': 'Sorti', **contacts,
                }, mode='modification')
            except ValidationError as ve:
                for erreur in ve.erreurs:
                    flash(erreur, 'danger')
                return reafficher_contacts_sorti()
            if 'email_contact' in request.form:
                contacts['email_contact'] = validation_contacts['email_contact']
            for champ in ('co_titulaire_nom', 'co_titulaire_email', 'co_titulaire_telephone'):
                if champ in request.form:
                    contacts[champ] = contacts[champ].strip()
            try:
                execute("""UPDATE locataires SET email_contact=?, telephone=?, notes=?,
                           co_titulaire_nom=?, co_titulaire_email=?, co_titulaire_telephone=?
                           WHERE id_locataire=?""",
                        (contacts['email_contact'], contacts['telephone'], contacts['notes'],
                         contacts['co_titulaire_nom'], contacts['co_titulaire_email'],
                         contacts['co_titulaire_telephone'], id_locataire))
                ecriture_effectuee = True
                enregistrer_action('modification', 'locataire', id_locataire,
                                   "Coordonnées du locataire sorti modifiées", ip_source=request.remote_addr)
            except sqlite3.Error as erreur:
                logging.error('Résultat à vérifier : locataires_modifier', exc_info=True)
                return _resultat_a_verifier_navigation(f'locataires_form:1:{id_locataire}:dossier', url_for('locataires.locataires_modifier', id_locataire=id_locataire), url_for('locataires.locataires_modifier', id_locataire=id_locataire))
            flash('Coordonnées du locataire mises à jour.', 'success')
            return _retour_navigation(
                url_retour_carte() or url_for('locataires.locataires_liste'))
        f = request.form.to_dict(flat=True)
        f['date_expiration_bail'] = (f.get('date_expiration_bail') or '').strip()
        _renouvellement_tacite_mod = _extraire_renouvellement_tacite(
            f, valeur_par_defaut=locataire.get('renouvellement_tacite', 1)
        )

        try:
            choix = resoudre_choix(
                f, {**LISTES_LOCATAIRES,
                    'garant_acte_id_document': liste_actes_garant(_options_documents_provenance_locataire(id_locataire))},
                actuel=locataire)
        except ChoixRefuse as refus:
            for erreur in refus.erreurs:
                flash(erreur, 'danger')
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite_mod, locataire),
                                   biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                   vous_etes_ici=vous_etes_ici, docs_par_cat=None)

        if choix['statut_locataire'] == 'Sorti':
            url_sortie = url_for('locataires.locataire_sortie', id_locataire=id_locataire)
            if est_navigation_unifiee():
                bloc = render_template(
                    '_navigation_refus_lien.html', action=request.path, url=url_sortie, libelle='Enregistrer la sortie',
                    nav_formulaire=request.form.get('nav_formulaire') or request.headers.get('X-Nav-Formulaire', ''))
                return reponse_navigation('refus', messages=[TEXTE_SORTIE_PAR_LA_FICHE], formulaire_html=bloc)
            flash(Markup('{} <a href="{}" class="alert-link">Enregistrer la sortie</a>').format(
                TEXTE_SORTIE_PAR_LA_FICHE, url_sortie), 'danger')
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(
                                       {**f, 'statut_locataire': locataire.get('statut_locataire')},
                                       _renouvellement_tacite_mod, locataire),
                                   biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                   vous_etes_ici=vous_etes_ici, docs_par_cat=None)

        _impots_mod_poste = 'impots_refactures' in f
        _impots_mod, _impots_lisible = lire_impots_refactures(f.get('impots_refactures'))
        if not _impots_lisible:
            flash(TEXTE_IMPOTS_REFACTURES, 'danger')
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite_mod, locataire),
                                   biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                   vous_etes_ici=vous_etes_ici, docs_par_cat=None)

        _jour_mod_poste = 'jour_limite_paiement' in f
        _jour_mod, _jour_lisible = lire_jour_limite_paiement(f.get('jour_limite_paiement'))
        if not _jour_lisible:
            flash(TEXTE_JOUR_LIMITE_PAIEMENT, 'danger')
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite_mod, locataire),
                                   biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                   vous_etes_ici=vous_etes_ici, docs_par_cat=None)

        _bien_poste_g1 = (f.get('id_bien_affecte') or '').strip()
        if 'id_bien_affecte' in f:
            f['id_bien_affecte'] = _bien_poste_g1
        _bien_stocke_g1 = (locataire.get('id_bien_affecte') or '').strip()

        _bien_stocke_fiche_g1 = get_bien(_bien_stocke_g1) if _bien_stocke_g1 else None
        if _bien_poste_g1 != _bien_stocke_g1 and _bien_stocke_fiche_g1:
            _flux_g1 = fetchone(
                "SELECT 1 AS n FROM flux_financiers WHERE id_locataire = ? AND COALESCE(archive, 0) = 0 LIMIT 1",
                (id_locataire,))
            if _flux_g1:
                _designation_g1 = _bien_stocke_g1
                if _bien_stocke_fiche_g1 and _bien_stocke_fiche_g1.get('adresse_complete'):
                    _designation_g1 = f"{_bien_stocke_g1} — {_bien_stocke_fiche_g1['adresse_complete']}"
                flash(f"Ce locataire a déjà des loyers enregistrés sur le bien {_designation_g1}. "
                      "Changer de bien déplacerait ces loyers, y compris ceux des années déjà déclarées. "
                      "Pour un déménagement : enregistrez sa sortie, puis créez une nouvelle fiche sur le nouveau bien.",
                      'danger')
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=_locataire_formulaire_soumis(
                                           {**f, 'id_bien_affecte': locataire.get('id_bien_affecte')},
                                           _renouvellement_tacite_mod, locataire
                                       ),
                                       biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                       vous_etes_ici=vous_etes_ici, docs_par_cat=None)

        from db.tva_saisie import rythme_avis_verrouille
        with get_db_context() as _conn_rythme:
            _rythme_nouveau = periodicite_avis_a_ecrire(_conn_rythme, f.get('id_bien_affecte', locataire['id_bien_affecte']),
                                                        choix['periodicite_avis'], locataire.get('periodicite_avis'))
            _rythme_verrouille = (_rythme_nouveau != (locataire.get('periodicite_avis') or 'mensuel')
                                  and rythme_avis_verrouille(_conn_rythme, id_locataire))
        if _rythme_verrouille:
            flash(TEXTE_RYTHME_VERROUILLE, 'danger')
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(
                                       {**f, 'periodicite_avis': locataire.get('periodicite_avis')},
                                       _renouvellement_tacite_mod, locataire
                                   ),
                                   biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                   vous_etes_ici=vous_etes_ici, docs_par_cat=None)

        _bien_mod = get_bien(f.get('id_bien_affecte', locataire['id_bien_affecte'] or ''))
        _regime_mod = (_bien_mod['regime_location'] if _bien_mod else None) if _bien_mod else None
        _regime_logement_mod = regime_loi_1989(_regime_mod, (_bien_mod or {}).get('type_lot'))
        try:
            _res_val_mod = valider_locataire({**f, **choix}, mode='modification', regime_location=_regime_logement_mod)
            for _avert in _res_val_mod.get('avertissements', []):
                flash(_avert, 'warning')

            if (_bien_mod and ((choix['indice_type_commercial'] or '') != (locataire.get('indice_type_commercial') or '')
                               or (f.get('id_bien_affecte') or locataire['id_bien_affecte'] or '')
                               != (locataire['id_bien_affecte'] or ''))):
                for _avert in avertissements_indices(_regime_mod, _bien_mod.get('indice_revision'),
                                                     choix['indice_type_commercial'],
                                                     type_lot=_bien_mod.get('type_lot')):
                    flash(_avert, 'warning')
        except ValidationError as ve:
            for err in ve.erreurs:
                flash(err, 'danger')
            indices_irl = _indices_irl_fiche()
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(
                                       f, _renouvellement_tacite_mod, locataire
                                   ),
                                   biens=biens, action='Modifier', indices_irl=indices_irl,
                                   vous_etes_ici=vous_etes_ici,
                                   docs_par_cat=None)

        _err_duree_mod = valider_duree_bail(
            f.get('date_entree_bail', ''),
            f.get('date_expiration_bail', ''),
            _regime_logement_mod
        )
        if _err_duree_mod:
            for e in _err_duree_mod:
                flash(e, 'danger')
            indices_irl = _indices_irl_fiche()
            return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                   locataire=_locataire_formulaire_soumis(
                                       f, _renouvellement_tacite_mod, locataire
                                   ),
                                   biens=biens, action='Modifier', indices_irl=indices_irl,
                                   vous_etes_ici=vous_etes_ici,
                                   docs_par_cat=None)
        try:

            from services.depot_garantie import calculer_depot
            _bien_m  = get_bien(f.get('id_bien_affecte', locataire['id_bien_affecte']))

            _id_soc_session_m = session.get('id_societe')
            if _bien_m and _id_soc_session_m and _bien_m.get('id_societe') != _id_soc_session_m:
                flash("Ce bien appartient à une autre société. "
                      "Changez de société ou sélectionnez un autre bien.", 'danger')
                indices_irl = _indices_irl_fiche()
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=_locataire_formulaire_soumis(
                                           f, _renouvellement_tacite_mod, locataire
                                       ),
                                       biens=biens, action='Modifier', indices_irl=indices_irl,
                                       vous_etes_ici=vous_etes_ici,
                                       docs_par_cat=None)
            _regime  = regime_loi_1989((_bien_m['regime_location'] if _bien_m else 'Vide') or 'Vide',
                                       (_bien_m or {}).get('type_lot'))
            _loyer_for_dg = euros_to_cents(f.get('loyer_hc_bail') or 0)
            if f.get('modifier_depot_garantie') == '1':
                _nb_mois, _dg = calculer_depot(f.get('nb_mois_dg'), _loyer_for_dg, _regime)
            else:
                _nb_mois, _dg = locataire.get('nb_mois_dg'), locataire.get('depot_garantie')

            _loyer_actuel_str_m = f.get('loyer_hc_actuel', '').strip()
            _charges_act_str_m  = f.get('charges_actuelles', '').strip()
            _loyer_hc_indexe_m  = euros_to_cents(_loyer_actuel_str_m) if _loyer_actuel_str_m else None
            _charges_act_m      = euros_to_cents(_charges_act_str_m) if _charges_act_str_m else 0

            _phrase_inscrit = (_montants_ou_fin_changes(
                locataire, f, _loyer_hc_indexe_m, _charges_act_m if _charges_act_str_m else None)
                and _inscrire_le_renouvellement_echu(id_locataire))
            if _phrase_inscrit:
                ecriture_effectuee = True
                enregistrer_action('modification', 'locataire', id_locataire,
                                   "Bail renouvelé inscrit sur la fiche", ip_source=request.remote_addr)
                flash(_phrase_inscrit, 'warning')
                from services.navigation_unifiee import nav_url
                return (reponse_navigation('succes', destination=nav_url(
                            'locataires.locataires_modifier', id_locataire=id_locataire, nav_conserver_retour=True))
                        or redirect(url_for('locataires.locataires_modifier', id_locataire=id_locataire)))

            try:
                _loyer_bail_f   = float(f.get('loyer_hc_bail') or 0)
                _loyer_indexe_f = float(_loyer_actuel_str_m) if _loyer_actuel_str_m else 0.0
                if _loyer_bail_f > 0 and _loyer_indexe_f > _loyer_bail_f * 3:
                    flash(
                        f"Le loyer indexé ({_loyer_indexe_f:,.2f} €) est plus de 3× supérieur "
                        f"au loyer du bail ({_loyer_bail_f:,.2f} €). Vérifiez la saisie.",
                        'warning'
                    )
            except (ValueError, TypeError):
                pass

            _type_charges_mod = choix['type_charges']
            if _regime == 'Vide' and _type_charges_mod == 'Forfait':
                flash("⚠ Attention : les charges au forfait sont interdites en location vide "
                      "(Art. 23 loi 89-462, décret 87-713). Seules les provisions sur charges "
                      "avec régularisation annuelle sont autorisées.", 'warning')

            try:
                _quote_part_mod = round(float(f.get('quote_part_charges', 100) or 100) / 100.0, 4)
            except (ValueError, TypeError):
                flash("La quote-part de charges doit être un nombre entre 0% et 100%.", 'danger')
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite_mod, locataire),
                                       biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                       vous_etes_ici=vous_etes_ici, docs_par_cat=None)

            if _quote_part_mod < 0 or _quote_part_mod > 1:
                flash(
                    "La quote-part de charges doit être comprise entre 0 et 1 (0% à 100%).",
                    "danger"
                )
                indices_irl = _indices_irl_fiche()
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=_locataire_formulaire_soumis(
                                           f, _renouvellement_tacite_mod, locataire
                                       ),
                                       biens=biens, action='Modifier',
                                       indices_irl=indices_irl,
                                       vous_etes_ici=vous_etes_ici,
                                       docs_par_cat=None)

            _date_rev_mod = (f.get('date_derniere_revision') or '').strip()[:10]
            _date_rev_stockee_mod = str(locataire.get('date_derniere_revision') or '').strip()[:10]
            _trimestre_irl_ref_mod = (f.get('trimestre_irl_ref') or '').strip()
            _regime_rev_mod = (_bien_m or {}).get('regime_location')
            if (_date_rev_mod and _date_rev_mod != _date_rev_stockee_mod
                    and _trimestre_irl_ref_mod == (locataire.get('trimestre_irl_ref') or '').strip()
                    and not est_regime_commercial(_regime_rev_mod) and not est_mobilite(_regime_rev_mod)):
                flash(f"Date de dernière révision changée : le trimestre de l'indice reste {_trimestre_irl_ref_mod}. "
                      "S'il a changé aussi, choisissez-le dans la fiche."
                      if _trimestre_irl_ref_mod else TRIMESTRE_NON_REMPLI, 'warning')

            if 'mois_reprise' in f:
                _reprise_poste, _err_reprise = valider_mois_reprise(f.get('mois_reprise'))
            else:
                _reprise_poste, _err_reprise = (locataire.get('mois_reprise') or None), None
            if _err_reprise:
                flash(_err_reprise, 'danger')
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite_mod, locataire),
                                       biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                       vous_etes_ici=vous_etes_ici, docs_par_cat=None)
            from db.fin_loyer import QUESTION_SANS_REPONSE, motif_a_ecrire
            _motif_fin, _date_fin, _sans_reponse = motif_a_ecrire(f, locataire, _bail_du_bien(f.get('id_bien_affecte'), locataire))
            if _sans_reponse:
                flash(QUESTION_SANS_REPONSE, 'danger')
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='confirmation',
                                       locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite_mod, locataire),
                                       biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                       vous_etes_ici=vous_etes_ici, docs_par_cat=None)
            _ouverture_poste = euros_to_cents(f.get('solde_ouverture') or 0)
            _phrase_reprise = ''
            with get_db_context() as _lecture_reprise:
                _reprise_touchee = reprise_a_confirmer(_lecture_reprise, id_locataire, _reprise_poste, _ouverture_poste)
                _etat_reprise = (etat_reprise_saisie(_lecture_reprise, id_locataire, _reprise_poste, _ouverture_poste)
                                 if _reprise_touchee else None)

            if _reprise_touchee and _reprise_poste:
                _refus_regime = refus_reprise_regime(id_locataire)
                if _refus_regime:
                    flash(_refus_regime, 'danger')
                    return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                           locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite_mod, locataire),
                                           biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                                           vous_etes_ici=vous_etes_ici, docs_par_cat=None)

            confirmation_dg = _confirmation_changement_dg(
                locataire, _dg, _nb_mois, _loyer_for_dg, f['id_bien_affecte'], consommer=False)
            confirmation_reprise = (_confirmation_changement_reprise(
                id_locataire, _reprise_poste, _ouverture_poste, _etat_reprise, consommer=False)
                if _reprise_touchee else None)
            if confirmation_dg or confirmation_reprise:
                if confirmation_reprise and not confirmation_dg and _dg != locataire.get('depot_garantie'):
                    confirmation_dg = _confirmation_changement_dg(
                        locataire, _dg, _nb_mois, _loyer_for_dg, f['id_bien_affecte'], consommer=False, forcer=True)
                if confirmation_dg and not confirmation_reprise and _reprise_touchee:
                    confirmation_reprise = _confirmation_changement_reprise(
                        id_locataire, _reprise_poste, _ouverture_poste, _etat_reprise, consommer=False, forcer=True)
                return _rendre_fiche(
                    'locataires_form.html', fiche_etat_saisie='confirmation',
                    locataire=_locataire_formulaire_soumis(f, _renouvellement_tacite_mod, locataire),
                    biens=biens, action='Modifier', indices_irl=_indices_irl_fiche(),
                    vous_etes_ici=vous_etes_ici, docs_par_cat=None,
                    confirmation_dg=confirmation_dg, confirmation_reprise=confirmation_reprise)

            session.pop('_confirmation_dg', None)
            session.pop('_confirmation_reprise', None)

            _libelle_prov_mod = (f.get('libelle_provisions') or '').strip() if 'libelle_provisions' in f else None
            with get_db_context(commit=True) as _conn_fiche:

                _avis_mod = periodicite_avis_a_ecrire(
                    _conn_fiche, f['id_bien_affecte'], choix['periodicite_avis'], locataire['periodicite_avis'])

                _adresse_mod = adresse_preneur_a_ecrire(
                    _conn_fiche, f['id_bien_affecte'], f.get('adresse_preneur'), locataire['adresse_preneur'])

                _loyer_hc_indexe_m, _charges_decidees, _messages_appel = _appele_apres_correction_du_bail(
                    _conn_fiche, id_locataire, locataire, f, _loyer_hc_indexe_m,
                    euros_to_cents(_charges_act_str_m) if _charges_act_str_m else None)
                if _charges_decidees is not None:
                    _charges_act_m = _charges_decidees
                if _reprise_touchee:
                    _phrase_reprise = ecrire_reprise(_conn_fiche, id_locataire, _reprise_poste, _ouverture_poste)
                _conn_fiche.execute("""UPDATE locataires SET
                id_bien_affecte=?, identite_complete=?, email_contact=?,
                telephone=?, date_entree_bail=?, date_expiration_bail=?,
                renouvellement_tacite=?,
                trimestre_irl_ref=?, loyer_hc_bail=?, charges_bail=?,
                depot_garantie=?, nb_mois_dg=?,
                consentement_email=?, statut_locataire=?,
                notes=?, periodicite_revision=?, solde_ouverture=?,
                periodicite_quittance=?,
                garant_nom=?, garant_email=?, garant_telephone=?,
                garant_adresse=?, garant_type=?,
                garant_acte_type=?, garant_acte_date=?, garant_acte_id_document=?,
                desactiver_alerte_email=?,
                date_derniere_revision=?,
                type_charges=?, date_conge_bailleur=?, date_conge_locataire=?,
                motif_conge=?,
                assurance_nom=?, assurance_numero_contrat=?,
                assurance_date_debut=?, assurance_date_fin=?,
                assurance_attestation_ok=?,
                date_attestation_assurance=?,
                charges_actuelles=?,
                loyer_hc_indexe=CASE WHEN ? IS NOT NULL THEN ? ELSE loyer_hc_indexe END,
                co_titulaire_nom=?, co_titulaire_email=?, co_titulaire_telephone=?,
                indice_type_commercial=?, quote_part_charges=?,
                mode_charges_commercial=?,
                libelle_provisions=CASE WHEN ? IS NOT NULL THEN ? ELSE libelle_provisions END,
                provisions_regularisees=?,
                impots_refactures=CASE WHEN ? THEN ? ELSE impots_refactures END,
                jour_limite_paiement=CASE WHEN ? THEN ? ELSE jour_limite_paiement END,
                periodicite_avis=?,
                adresse_preneur=?,
                motif_fin_loyer=?, date_fin_loyer=?
                WHERE id_locataire=?""",
                (f['id_bien_affecte'],

                 _res_val_mod['identite_complete'], _res_val_mod['email_contact'],
                 f.get('telephone',''),
                 f.get('date_entree_bail',''), f.get('date_expiration_bail',''),
                 _renouvellement_tacite_mod,
                 _trimestre_irl_ref_mod,

                 (None if vide_et_inconnu(f.get('loyer_hc_bail'), locataire.get('loyer_hc_bail'))
                  else euros_to_cents(f.get('loyer_hc_bail') or 0)),
                 (None if vide_et_inconnu(f.get('charges_bail'), locataire.get('charges_bail'))
                  else euros_to_cents(f.get('charges_bail') or 0)),
                 _dg, _nb_mois,
                 1 if f.get('consentement_email') else 0,
                 choix['statut_locataire'],
                 f.get('notes',''), choix['periodicite_revision'],
                 euros_to_cents(f.get('solde_ouverture') or 0),
                 choix['periodicite_quittance'],
                 f.get('garant_nom',''), f.get('garant_email',''),
                 f.get('garant_telephone',''), f.get('garant_adresse',''),
                 choix['garant_type'],
                 choix['garant_acte_type'], f.get('garant_acte_date',''),
                 choix['garant_acte_id_document'],
                 1 if f.get('desactiver_alerte_email') else 0,
                 f.get('date_derniere_revision', ''),
                 choix['type_charges'],
                 f.get('date_conge_bailleur',''),
                 f.get('date_conge_locataire',''),
                 choix['motif_conge'],
                 f.get('assurance_nom', ''),
                 f.get('assurance_numero_contrat', ''),
                 f.get('assurance_date_debut', ''),
                 f.get('assurance_date_fin', ''),
                 1 if f.get('assurance_attestation_ok') else 0,
                 f.get('date_attestation_assurance', ''),
                 (None if vide_et_inconnu(f.get('charges_actuelles'), locataire.get('charges_actuelles'))
                  else _charges_act_m),
                 _loyer_hc_indexe_m, _loyer_hc_indexe_m,
                 f.get('co_titulaire_nom','').strip(),
                 f.get('co_titulaire_email','').strip(),
                 f.get('co_titulaire_telephone','').strip(),
                 choix['indice_type_commercial'],
                 _quote_part_mod,
                 choix['mode_charges_commercial'],

                 _libelle_prov_mod, _libelle_prov_mod,

                 choix['provisions_regularisees'] or None,
                 1 if _impots_mod_poste else 0, _impots_mod,

                 1 if _jour_mod_poste else 0, _jour_mod,

                 _avis_mod,

                 _adresse_mod,
                 _motif_fin, _date_fin,
                 id_locataire))
            ecriture_effectuee = True

            if _bien_poste_g1 != _bien_stocke_g1:
                enregistrer_action('modification', 'locataire', id_locataire,
                                   'Bien affecté modifié',
                                   detail_avant=f"id_bien_affecte={_bien_stocke_g1}",
                                   detail_apres=f"id_bien_affecte={_bien_poste_g1}",
                                   ip_source=request.remote_addr)

            _recaler_chaine_apres_fiche(id_locataire, "modification de la fiche du locataire (solde d'ouverture)")
            _comparaisons_lot1 = {
                'date_entree_bail': ((locataire.get('date_entree_bail') or ''), (f.get('date_entree_bail') or '')),
                'date_expiration_bail': ((locataire.get('date_expiration_bail') or ''), (f.get('date_expiration_bail') or '')),
                'loyer_hc_bail': (int(locataire.get('loyer_hc_bail') or 0), euros_to_cents(f.get('loyer_hc_bail') or 0)),
                'charges_bail': (int(locataire.get('charges_bail') or 0), euros_to_cents(f.get('charges_bail') or 0)),
                'depot_garantie': (locataire.get('depot_garantie'), _dg),
                'loyer_hc_indexe': (
                    int(locataire.get('loyer_hc_indexe') or 0),
                    int(_loyer_hc_indexe_m if _loyer_hc_indexe_m is not None else (locataire.get('loyer_hc_indexe') or 0)),
                ),
                'charges_actuelles': (int(locataire.get('charges_actuelles') or 0), int(_charges_act_m or 0)),
                'date_derniere_revision': (
                    (locataire.get('date_derniere_revision') or ''),
                    (f.get('date_derniere_revision') or ''),
                ),
            }
            for _champ, (_avant, _apres) in _comparaisons_lot1.items():
                if _avant != _apres:
                    upsert_provenance_champ('locataire', id_locataire, _champ, 'manuel_ui')

            if not any(p.filename for p in request.files.getlist('doc_assurance')):
                from db.documents import dater_la_derniere_attestation
                if dater_la_derniere_attestation(id_locataire, locataire.get('date_attestation_assurance'),
                                                 f.get('date_attestation_assurance')):
                    from db.loyers import date_saisie_affichee
                    flash("La dernière attestation d'assurance jointe porte maintenant la date de la fiche : "
                          f"{date_saisie_affichee(f.get('date_attestation_assurance'))}.", 'info')

            bilan_documents = _sauvegarder_documents_locataire(id_locataire)

            if f.get('date_conge_bailleur') or f.get('date_conge_locataire'):
                initialiser_checklist_conge(id_locataire)
            for _message in _messages_appel:
                flash(_message, 'info')
            from database import get_montants_appel_locataire
            _ancien_appele = get_montants_appel_locataire(locataire)[0]
            _nouvel_appele = get_montants_appel_locataire({
                'loyer_hc_indexe': _loyer_hc_indexe_m if _loyer_hc_indexe_m is not None
                else locataire.get('loyer_hc_indexe'),
                'loyer_hc_bail': euros_to_cents(f.get('loyer_hc_bail') or 0) or locataire.get('loyer_hc_bail')})[0]
            if _nouvel_appele != _ancien_appele:
                _nommer_les_mois_deja_appeles(id_locataire, _ancien_appele, _nouvel_appele)

            _new_loyer_bail   = euros_to_cents(f.get('loyer_hc_bail') or 0)
            _new_charges_bail = euros_to_cents(f.get('charges_bail') or 0)
            _old_loyer_bail   = locataire.get('loyer_hc_bail') or 0
            _old_charges_bail = locataire.get('charges_bail') or 0
            _nb_baux = 0
            if _new_loyer_bail != _old_loyer_bail or _new_charges_bail != _old_charges_bail:

                with get_db_context(commit=True) as _conn_baux:
                    _nb_baux = _conn_baux.execute(
                        "UPDATE baux SET loyer_hc_bail=?, charges_bail=? "
                        "WHERE id_locataire=? AND statut IN ('Signé','Importé') "
                        "AND NOT (type_bail='Renouvellement' AND substr(COALESCE(date_debut,''),1,10) > ?) "
                        "AND NOT (type_bail='Renouvellement' AND COALESCE(date_generation,'') != '' "
                        "AND NOT EXISTS (SELECT 1 FROM historique_revisions h WHERE h.id_locataire=baux.id_locataire "
                        "AND h.indice='Renouvellement' AND h.date_revision=substr(baux.date_debut,1,10)))",
                        (_new_loyer_bail, _new_charges_bail, id_locataire, date.today().isoformat())).rowcount
            if _nb_baux:
                ecriture_effectuee = True
                flash('Le bail actif a été mis à jour avec les nouveaux montants loyer/charges.', 'info')

                if request.form.get('confirmation_bail_signe') == '1':
                    enregistrer_action(
                        'modification', 'bail', id_locataire,
                        f"Bail Signé/Importé modifié depuis la fiche locataire : "
                        f"loyer HC {cents_to_euros(_old_loyer_bail):.2f} € → {cents_to_euros(_new_loyer_bail):.2f} €, "
                        f"charges {cents_to_euros(_old_charges_bail):.2f} € → {cents_to_euros(_new_charges_bail):.2f} € "
                        f"(confirmé par le bailleur)",
                        detail_avant=f"loyer_hc_bail={_old_loyer_bail};charges_bail={_old_charges_bail}",
                        detail_apres=f"loyer_hc_bail={_new_loyer_bail};charges_bail={_new_charges_bail}",
                        ip_source=request.remote_addr,
                    )
            if _dg != locataire.get('depot_garantie'):
                enregistrer_action('modification', 'locataire', id_locataire,
                                   'Dépôt corrigé volontairement après confirmation',
                                   detail_avant=str(locataire.get('depot_garantie')),
                                   detail_apres=str(_dg), ip_source=request.remote_addr)
            enregistrer_action('modification', 'locataire', id_locataire,
                               "Locataire modifié", ip_source=request.remote_addr)

            from db.fin_loyer import message_du_conge
            _message_conge = message_du_conge(
                dict(locataire, **dict(f, motif_fin_loyer=_motif_fin, date_fin_loyer=_date_fin)),
                _bail_du_bien(f.get('id_bien_affecte', locataire['id_bien_affecte'] or ''), locataire))
            if _message_conge:
                flash(*_message_conge)

            if bilan_documents['refuses'] or bilan_documents['a_verifier']:
                return _reponse_documents_partiels(id_locataire, bilan_documents)
            if _phrase_reprise:
                flash(_phrase_reprise, 'info')
            flash('Locataire mis à jour.', 'success')
            for avertissement in messages_du_locataire(id_locataire):
                flash(avertissement, 'warning')
            return _retour_navigation(
                url_retour_carte() or url_for('locataires.locataires_liste'))
        except sqlite3.IntegrityError as e:

            if not ecriture_effectuee:
                if 'CHEVAUCHEMENT' in str(e):
                    flash("Ce bien est déjà occupé par un locataire actif sur cette période. "
                          "Vérifiez les dates du bail ou le statut du locataire existant.", 'danger')
                else:
                    flash_db_error(e, "ce locataire")
                locataire = _locataire_formulaire_soumis(f, _renouvellement_tacite_mod, locataire)
                return _rendre_fiche('locataires_form.html', fiche_etat_saisie='refus',
                                       locataire=locataire, biens=biens, action='Modifier',
                                       indices_irl=_indices_irl_fiche(), vous_etes_ici=vous_etes_ici, docs_par_cat=None)
            logging.error('Résultat à vérifier : locataires_modifier', exc_info=True)
            return _resultat_a_verifier_navigation(f'locataires_form:1:{id_locataire}:dossier', url_for('locataires.locataires_modifier', id_locataire=id_locataire), url_for('locataires.locataires_modifier', id_locataire=id_locataire))
        except sqlite3.OperationalError as e:
            logging.error('Résultat à vérifier : locataires_modifier', exc_info=True)
            return _resultat_a_verifier_navigation(f'locataires_form:1:{id_locataire}:dossier', url_for('locataires.locataires_modifier', id_locataire=id_locataire), url_for('locataires.locataires_modifier', id_locataire=id_locataire))
        except Exception as e:
            logging.error('Résultat à vérifier : locataires_modifier', exc_info=True)
            return _resultat_a_verifier_navigation(f'locataires_form:1:{id_locataire}:dossier', url_for('locataires.locataires_modifier', id_locataire=id_locataire), url_for('locataires.locataires_modifier', id_locataire=id_locataire))
    indices_irl = _indices_irl_fiche()

    docs_par_cat = None

    encadrement = None

    _bien_encadrement = get_bien(locataire['id_bien_affecte']) if locataire and locataire['id_bien_affecte'] else None
    if (locataire and locataire['id_bien_affecte']
            and not est_regime_commercial((_bien_encadrement or {}).get('regime_location'))):
        encadrement = verifier_encadrement_loyer(locataire['id_bien_affecte'], locataire)

    completude = calculer_completude_avec_documents(id_locataire, locataire) if locataire else None

    nb_revisions = 0
    bail_ancien  = False
    regime_bien  = ''
    if locataire:
        _row_rev = fetchone(
            "SELECT COUNT(*) AS n FROM historique_revisions WHERE id_locataire = ? AND indice IS NOT 'Renouvellement'",
            (id_locataire,)
        )
        nb_revisions = (_row_rev['n'] if _row_rev else 0)

        _date_entree = locataire.get('date_entree_bail') or ''
        if _date_entree:
            try:
                from datetime import date as _date_cls, timedelta as _td
                _d = _date_cls.fromisoformat(_date_entree)
                bail_ancien = _d <= (_date_cls.today() - _td(days=395))
            except ValueError:
                pass

        if locataire.get('id_bien_affecte'):
            _bien_alerte = get_bien(locataire['id_bien_affecte'])
            regime_bien  = (_bien_alerte.get('regime_location') or '') if _bien_alerte else ''

    irl_ref_info = None
    if locataire and locataire.get('trimestre_irl_ref'):
        _tri_ref = (locataire['trimestre_irl_ref'] or '').strip()
        _indice_type = (locataire.get('indice_revision') or 'IRL').strip()

        if _tri_ref.upper().startswith(f"{_indice_type.upper()}-"):
            _tri_ref = _tri_ref[len(_indice_type)+1:]
        _cle_lookup = f"{_indice_type}-{_tri_ref}" if _tri_ref else None
        if _cle_lookup:
            _irl_row = next((i for i in _indices_irl_fiche() if i['cle'] == _cle_lookup), None)
            if _irl_row:
                irl_ref_info = {'cle': _irl_row['cle'], 'valeur': _irl_row['valeur']}

    ctx_documents_niveau3 = _contexte_documents_niveau3_locataire(id_locataire)
    ctx_controle_relationnel = _contexte_controle_relationnel_locataire(id_locataire)
    provenance_lot1 = get_provenance_champs('locataire', id_locataire, _CHAMPS_PROVENANCE_LOT1)
    provenance_badges = _construire_badges_provenance(provenance_lot1)
    provenance_documents_options = _options_documents_provenance_locataire(id_locataire)

    docs_acte_garant = provenance_documents_options

    bail_signe_ou_importe = any(
        b.get('statut') in ('Signé', 'Importé') for b in get_baux_locataire(id_locataire)
    ) if locataire else False
    return _rendre_fiche('locataires_form.html', locataire=locataire, biens=biens,
                           action='Modifier', indices_irl=indices_irl,
                           docs_acte_garant=docs_acte_garant,
                           docs_par_cat=docs_par_cat, encadrement=encadrement,
                           completude=completude,
                           nb_revisions=nb_revisions,
                           bail_ancien=bail_ancien,
                           bail_signe_ou_importe=bail_signe_ou_importe,
                           regime_bien=regime_bien,
                           irl_ref_info=irl_ref_info,
                           provenance_badges=provenance_badges,
                           provenance_champs_lot1=provenance_lot1,
                           champs_provenance_lot1=_CHAMPS_PROVENANCE_LOT1,
                           libelles_champs_provenance_lot1=_LIBELLES_CHAMPS_PROVENANCE_LOT1,
                           provenance_documents_options=provenance_documents_options,
                           vous_etes_ici=vous_etes_ici,
                           **ctx_documents_niveau3,
                           **ctx_controle_relationnel)

@bp.route('/locataires/<id_locataire>/provenance/document', methods=['POST'])
def locataire_lier_provenance_document(id_locataire):
    locataire = get_locataire(id_locataire)
    if not locataire:
        abort(404)

    nom_champ = (request.form.get('nom_champ') or '').strip()
    id_document = (request.form.get('id_document') or '').strip()
    if nom_champ not in _CHAMPS_PROVENANCE_LOT1:
        flash("Champ de provenance invalide.", 'danger')
        return redirect(url_for('locataires.locataires_modifier', id_locataire=id_locataire,
                                carte_refus=f'locataires_form:2:{id_locataire}:{nom_champ}'))
    if not id_document:
        flash("Selectionnez un document juridique a lier.", 'warning')
        return redirect(url_for('locataires.locataires_modifier', id_locataire=id_locataire,
                                carte_refus=f'locataires_form:2:{id_locataire}:{nom_champ}'))

    documents_rattaches = {
        str(d.get('id_document') or '').strip(): dict(d)
        for d in (get_documents_par_locataire(id_locataire) or [])
    }
    document = documents_rattaches.get(id_document)
    if not document:
        flash("Le document selectionne n'est pas rattache a ce locataire.", 'danger')
        return redirect(url_for('locataires.locataires_modifier', id_locataire=id_locataire,
                                carte_refus=f'locataires_form:2:{id_locataire}:{nom_champ}'))

    libelle_champ = _LIBELLES_CHAMPS_PROVENANCE_LOT1.get(nom_champ, nom_champ)
    source_details = _libelle_court_document_provenance(document)
    upsert_provenance_champ(
        'locataire',
        id_locataire,
        nom_champ,
        'document_juridique',
        source_reference=id_document,
        source_details=source_details,
    )
    flash(f"Provenance mise a jour : {libelle_champ} lie a un document juridique.", 'success')
    return redirect(url_for('locataires.locataires_modifier', id_locataire=id_locataire))

@bp.route('/locataires/<id_locataire>/remettre-actif', methods=['POST'])
def locataire_remettre_actif(id_locataire):
    """Documentation retirée de la version publique."""
    fiche = url_for('locataires.locataires_modifier', id_locataire=id_locataire)
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            ligne = conn.execute("SELECT statut_locataire FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
            if ligne is None:
                abort(404)
            if ligne['statut_locataire'] != 'Sorti':
                flash("Ce locataire n'est pas « Sorti » : rien n'a été changé.", 'info')
                return redirect(fiche)
            traces = _traces_de_sortie(conn, id_locataire)
            if traces:
                flash("Ce locataire ne peut pas être remis « Actif » : " + ', '.join(traces) + ". Rien n'a été changé.",
                      'danger')
                return redirect(fiche)
            conn.execute("UPDATE locataires SET statut_locataire = 'Actif' WHERE id_locataire = ?", (id_locataire,))
    except sqlite3.IntegrityError:
        logging.warning("Retour à « Actif » refusé par la base", exc_info=True)
        autre = fetchone(
            "SELECT a.identite_complete FROM locataires a JOIN locataires b ON a.id_bien_affecte = b.id_bien_affecte "
            "AND a.id_locataire != b.id_locataire WHERE b.id_locataire = ? AND a.statut_locataire = 'Actif' "
            "ORDER BY a.date_entree_bail DESC LIMIT 1", (id_locataire,))
        cause = (f"{autre['identite_complete']} occupe déjà ce bien sur cette période. Enregistrez d'abord sa sortie, ou "
                 "corrigez les dates de bail" if autre else "la base refuse ce changement")
        flash(f"Impossible de remettre ce locataire « Actif » : {cause}. Rien n'a été changé.", 'danger')
        return redirect(fiche)
    enregistrer_action('modification', 'locataire', id_locataire,
                       "Statut remis à « Actif » : « Sorti » avait été choisi par erreur",
                       detail_avant='statut=Sorti', detail_apres='statut=Actif', ip_source=request.remote_addr)
    flash("Ce locataire est de nouveau « Actif » : ses loyers peuvent être appelés.", 'success')
    return redirect(fiche)

@bp.route('/locataires/<id_locataire>/supprimer', methods=['POST'])
def locataires_supprimer(id_locataire):
    succes, message = archiver_locataire(id_locataire)
    flash(message, 'success' if succes else 'danger')
    if not succes and est_carte_interne():
        return refus_carte_interne(
            f'locataires_liste:1::{id_locataire}',
            url_for('locataires.locataires_supprimer', id_locataire=id_locataire), message)
    return redirect(url_for('locataires.locataires_liste'))

@bp.route('/locataires/<id_locataire>/dossier-legal')
def locataire_dossier_legal(id_locataire):
    dossier = construire_dossier_legal_minimum(id_locataire)
    if not dossier.get('locataire'):
        abort(404)

    loc_complet = get_locataire(id_locataire) or {}
    dossier['locataire']['identite_complete'] = loc_complet.get('identite_complete') or ''
    return _rendre_fiche('locataire_dossier_legal.html', dossier=dossier)

@bp.route('/locataires/<id_locataire>/exporter_dossier')
def locataire_exporter_dossier(id_locataire):
    """Documentation retirée de la version publique."""
    if not get_locataire(id_locataire):
        abort(404)
    try:
        from services.export_dossier import generer_export_dossier_locataire
        zip_bytes, nom_archive = generer_export_dossier_locataire(id_locataire)
    except ValueError:
        abort(404)
    except Exception as exc:  # noqa: BLE001
        logging.error("locataire_exporter_dossier(%s): %s", id_locataire, exc, exc_info=True)
        flash("Erreur lors de la generation du dossier locataire. Voir les logs.", 'danger')
        return redirect(url_for('locataires.locataires_modifier', id_locataire=id_locataire))

    return send_file(
        io.BytesIO(zip_bytes),
        mimetype='application/zip',
        as_attachment=True,
        download_name=nom_archive,
    )

@bp.route('/locataires/document/<int:id_document>/telecharger')
def telecharger_document_locataire(id_document):
    doc = get_document_locataire_by_id(id_document)
    if not doc:
        abort(404)

    chemin_complet = chemin_fichier_servable(doc['chemin_fichier'], UPLOAD_DIR)
    if not chemin_complet:
        abort(404)
    dossier = os.path.dirname(chemin_complet)
    nom_fichier = os.path.basename(chemin_complet)
    return send_from_directory(dossier, nom_fichier,
                               as_attachment=False,
                               download_name=doc['nom_fichier'])

def garde_tva_solde(id_locataire):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import ventiler_chaine_locataire
    from db.relances_tva import garde_solde
    from routes.locatif.relances import mois_en_clair
    with get_db_context() as conn:
        ventilation = ventiler_chaine_locataire(id_locataire, conn=conn)
        citees = [(mois_en_clair(m.mois), m.id_transaction) for m in (ventilation.mois if ventilation else ())]
        if not citees:
            return None
        garde = garde_solde(conn, {id_locataire: citees})[id_locataire]
    if garde['bloquant']:
        logging.warning("TVA-LOY : solde de tout compte bloqué pour %s (mois en cause : %s)",
                        id_locataire, ", ".join(garde['mois_bloquants']))
    return garde

@bp.route('/locataires/<id_locataire>/sortie', methods=['GET', 'POST'])
def locataire_sortie(id_locataire):
    loc    = get_locataire(id_locataire)
    if not loc: abort(404)
    solde  = get_solde_locataire(id_locataire, pour_sortie=True)
    today  = date.today().isoformat()
    contexte_edl = _contexte_edl_sortie(id_locataire, loc.get('id_bien_affecte'))

    if request.method == 'POST':
        f = request.form
        date_sortie      = f.get('date_sortie') or today

        dg_montant       = euros_to_cents(f.get('dg_montant') or 0)
        dg_loyers        = euros_to_cents(f.get('dg_loyers') or 0)
        dg_degradations  = euros_to_cents(f.get('dg_degradations') or 0)
        dg_nettoyage     = euros_to_cents(f.get('dg_nettoyage') or 0)
        dg_autres        = euros_to_cents(f.get('dg_autres') or 0)
        dg_deductions    = dg_loyers + dg_degradations + dg_nettoyage + dg_autres
        dg_restitue      = max(0, dg_montant - dg_deductions)
        notes_edl        = f.get('notes_edl', '').strip()
        etat_lieux_fait  = 1 if f.get('etat_lieux_fait') else 0
        remise_cles      = (f.get('remise_cles') or '').strip()
        liberer_bien     = 1 if f.get('liberer_bien') else 0
        exception_edl    = 1 if f.get('exception_edl_sortie') else 0
        exception_note   = (f.get('exception_edl_note') or '').strip()

        from routes.locatif.dg import (controler_montants_dg_lisibles,
                                       MSG_DEPOT_ILLISIBLE, MSG_RETENUE_ILLISIBLE)
        messages_illisibles = controler_montants_dg_lisibles(
            f, (('dg_montant', MSG_DEPOT_ILLISIBLE),
                ('dg_loyers', MSG_RETENUE_ILLISIBLE),
                ('dg_degradations', MSG_RETENUE_ILLISIBLE),
                ('dg_nettoyage', MSG_RETENUE_ILLISIBLE),
                ('dg_autres', MSG_RETENUE_ILLISIBLE)))
        if messages_illisibles:
            for _msg in messages_illisibles:
                flash(_msg, 'danger')
            return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus',
                                   loc=loc, solde=solde,
                                   today=today,
                                   penalite_dg=None,
                                   stc=None,
                                   edl_contexte=contexte_edl)

        from db.dates_sortie import refus_des_dates
        refus_dates = refus_des_dates(id_locataire, date_sortie)
        if refus_dates:
            flash('Sortie non enregistrée : les dates se contredisent.', 'danger')
            return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus', loc=loc, solde=solde, dates_a_corriger=refus_dates,
                                   today=today, penalite_dg=None, stc=None, edl_contexte=contexte_edl)

        motif, date_fin = _motif_tape()
        from db.fin_loyer import MOTIFS_DATES, refus_du_motif
        from db.gestion import contexte_bail_locataire
        refus_motif = refus_du_motif(loc, contexte_bail_locataire(loc), motif, date_fin, date_sortie) if motif else ''
        if refus_motif:
            flash(refus_motif, 'danger')
            return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus', loc=loc, solde=solde,
                                   today=today, penalite_dg=None, stc=None, edl_contexte=contexte_edl)
        date_fin = date_fin if motif in MOTIFS_DATES else ''
        motif_change = 'motif_propose' in f and motif is not None and (motif, date_fin) != (
            f.get('motif_propose'), f.get('date_fin_proposee') if motif in MOTIFS_DATES else '')
        date_proposee, proposee = f.get('date_proposee'), f.get('retenue_proposee')
        if (date_proposee and proposee and (date_proposee != date_sortie or motif_change)
                and dg_loyers == euros_to_cents(proposee)):
            try:
                stc_envoye = calculer_solde_tout_compte(id_locataire, date_sortie, motif=motif, date_fin=date_fin)
            except Exception as e:
                logging.warning(f"Erreur calcul solde tout compte {id_locataire} : {e}")
                stc_envoye = None
            retenue = stc_envoye['retenues_dg']['retenue_loyers'] if stc_envoye else dg_loyers
            if retenue != dg_loyers:
                montant = current_app.jinja_env.filters['montant_fr']
                jour = date.fromisoformat(stc_envoye['date_sortie']).strftime('%d/%m/%Y')
                flash(f"Retenue sur loyers recalculée au {jour} : {montant(retenue)} au lieu de {montant(dg_loyers)}. "
                      "Vérifiez, puis confirmez de nouveau.", 'warning')
                return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus',
                                       loc=loc, solde=solde, today=today, penalite_dg=None, stc=stc_envoye,
                                       retenue_recalculee='%.2f' % (retenue / 100), edl_contexte=contexte_edl)

        if not remise_cles:
            flash("Indiquez la date de remise des clés.", 'danger')
            return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus',
                                   loc=loc, solde=solde,
                                   today=today,
                                   penalite_dg=None,
                                   stc=None,
                                   edl_contexte=contexte_edl)

        from routes.locatif.dg import controler_date_restitution
        statut_dg_saisi    = f.get('statut_dg', 'En cours')
        date_restitution   = (f.get('date_restitution') or '').strip()
        refus_date = controler_date_restitution(statut_dg_saisi, date_restitution, remise_cles)
        if refus_date:
            flash(refus_date, 'danger')
            return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus',
                                   loc=loc, solde=solde,
                                   today=today,
                                   penalite_dg=None,
                                   stc=None,
                                   edl_contexte=contexte_edl)
        if not contexte_edl.get('edl_sortie_valide'):
            if not exception_edl:
                flash("EDL de sortie absent ou non valide : cochez l'exception explicite et motivez-la pour enregistrer quand meme la sortie.", 'danger')
                return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus',
                                       loc=loc, solde=solde,
                                       today=today,
                                       penalite_dg=None,
                                       stc=None,
                                       edl_contexte=contexte_edl)
            if not exception_note:
                flash("La note d'exception EDL est obligatoire si la sortie est enregistree sans EDL de sortie valide.", 'danger')
                return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus',
                                       loc=loc, solde=solde,
                                       today=today,
                                       penalite_dg=None,
                                       stc=None,
                                       edl_contexte=contexte_edl)
            notes_edl = (notes_edl + "\n\n" if notes_edl else "") + f"Exception EDL sortie : {exception_note}"

        if dg_deductions > dg_montant:
            flash(
                f"Les déductions ({cents_to_euros(dg_deductions):.2f} €) dépassent le "
                f"dépôt de garantie ({cents_to_euros(dg_montant):.2f} €) : le "
                f"décompte remis au locataire ne peut pas retenir plus que le "
                f"dépôt. Vérifiez les montants (le surplus éventuel relève d'une "
                f"créance distincte, pas de la restitution du dépôt).",
                'danger'
            )
            return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus',
                                   loc=loc, solde=solde,
                                   today=today,
                                   penalite_dg=None,
                                   stc=None,
                                   edl_contexte=contexte_edl)

        from routes.locatif.dg import phrase_regularisation_en_double, question_a_la_saisie
        try:
            stc_depart = calculer_solde_tout_compte(id_locataire, date_sortie, motif=motif, date_fin=date_fin)
        except Exception as e:
            logging.warning(f"Question sur « Autres retenues » : calcul impossible {id_locataire} : {e}")
            stc_depart = None
        question, a_part = question_a_la_saisie(id_locataire, stc_depart, dict(
            retenue_loyers=dg_loyers, retenue_degradations=dg_degradations, retenue_nettoyage=dg_nettoyage,
            retenue_autres=dg_autres), dg_montant, f.get('autre_somme') == '1')
        if question:
            return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus', loc=loc, solde=solde, today=today,
                                   penalite_dg=None, stc=None, edl_contexte=contexte_edl,
                                   question_regul=phrase_regularisation_en_double(question))

        notes_edl += ("\n\n" if notes_edl else "") + (
            f"Motif de sortie : {f.get('motif_sortie') or 'Congé'}\n"
            f"Libération du bien demandée : {'oui' if liberer_bien else 'non'}")
        try:
            valeurs = dict(id_locataire=id_locataire, date_restitution=date_restitution or None,
                           depot_initial=dg_montant, montant_dg=dg_montant,
                           retenue_loyers=dg_loyers, retenue_degradations=dg_degradations,
                           retenue_nettoyage=dg_nettoyage, retenue_autres=dg_autres,
                           montant_restitue=dg_restitue, notes=notes_edl,
                           statut=f.get('statut_dg', 'En cours'), date_remise_cles=remise_cles,

                           presence_degradations=1 if (dg_degradations > 0 or dg_nettoyage > 0
                                                       or f.get('presence_notee') == '1') else 0)
            if f.get('motif_note'):
                valeurs['motif_deductions'] = f['motif_note']
            if a_part is not None:
                valeurs['regularisation_dite_a_part'] = a_part
            from routes.locatif.dg import motif_a_garder
            motif_garde = '' if 'motif_note' in f else motif_a_garder(id_locataire, dict(
                retenue_loyers=dg_loyers, retenue_degradations=dg_degradations, retenue_nettoyage=dg_nettoyage,
                retenue_autres=dg_autres))
            with get_db_context(commit=True) as conn:
                conn.execute('BEGIN IMMEDIATE')
                from db.gestion import depot_deja_restitue, depot_rendu_avant_la_sortie, refus_depot_deja_rendu

                def lire(sql, p):
                    return conn.execute(sql, p).fetchone()
                rendu = depot_rendu_avant_la_sortie(id_locataire, lire)
                refus = (TEXTE_SORTIE_DEJA_CLOSE if depot_deja_restitue(id_locataire, lire)
                         else refus_depot_deja_rendu(rendu, valeurs) if rendu else None)
                if rendu and 'motif_note' not in f:
                    valeurs['presence_degradations'] = 1 if rendu['presence_degradations'] else valeurs['presence_degradations']
                    valeurs['motif_deductions'] = rendu['motif_deductions'] or ''

                def enregistrer(*envoi):
                    return enregistrer_restitution_unique(*envoi, refus=refus)

                id_rest, cree = enregistrer_avec_la_case(enregistrer, conn, valeurs, f.get('jeton_restitution'), 'sortie', True)
                from services.journal_sortie import reserver_sortie, recuperer_sortie
                if not cree:
                    from db.dates_sortie import SORTIE_RENVOYEE, sortie_renvoyee_autrement
                    if sortie_renvoyee_autrement(conn, loc, date_sortie, motif, date_fin):
                        raise RefusMetier(refus or SORTIE_RENVOYEE)
                    reserve_message = recuperer_sortie(conn, id_rest)
                    if reserve_message:
                        flash(reserve_message, 'warning')
                    flash('Cette sortie a déjà été enregistrée.', 'info')
                    return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire))
                if rendu:
                    motif_garde = ''
                elif motif_garde:
                    conn.execute('UPDATE restitutions_dg SET motif_deductions=? WHERE id_restitution=?', (motif_garde, id_rest))

                from db.loyer_du_bail import appliquer_renouvellements_echus
                try:
                    depart = date.fromisoformat(date_sortie)
                except ValueError:
                    depart = date.today()
                appliquer_renouvellements_echus(conn, depart, seulement=id_locataire)
                conn.execute("""UPDATE locataires SET statut_locataire='Sorti',
                    fin_bail_a_la_sortie=CASE WHEN COALESCE(date_expiration_bail,'')='' THEN ? ELSE fin_bail_a_la_sortie END,
                    date_expiration_bail=COALESCE(NULLIF(date_expiration_bail,''), ?)
                    WHERE id_locataire=?""", (date_sortie, date_sortie, id_locataire))
                if motif is not None:
                    conn.execute('UPDATE locataires SET motif_fin_loyer=?, date_fin_loyer=? WHERE id_locataire=?',
                                 (motif, date_fin, id_locataire))
                if liberer_bien and loc.get('id_bien_affecte'):
                    conn.execute("UPDATE biens SET statut_bien='Vacant' WHERE id_bien=?",
                                 (loc['id_bien_affecte'],))
                if loc.get('id_bien_affecte'):

                    historique = conn.execute("""SELECT id FROM historique_occupation
                        WHERE id_locataire=? AND id_bien=? AND date_debut=?
                        ORDER BY id DESC LIMIT 1""", (id_locataire, loc['id_bien_affecte'],
                                                       loc.get('date_entree_bail', ''))).fetchone()
                    if historique:
                        conn.execute('UPDATE historique_occupation SET date_fin=?, motif_fin=? WHERE id=?',
                                     (date_sortie, f.get('motif_sortie') or 'Congé', historique['id']))
                    else:
                        conn.execute("""INSERT INTO historique_occupation
                            (id_bien, id_locataire, date_debut, date_fin, type_bail, loyer_initial, motif_fin)
                            VALUES (?, ?, ?, ?, ?, ?, ?)""",
                            (loc['id_bien_affecte'], id_locataire, loc.get('date_entree_bail', ''),
                             date_sortie, loc.get('type_bail', ''), loc.get('loyer_hc_bail', 0) or 0,
                             f.get('motif_sortie') or 'Congé'))

                from db.depot_garantie import noter_la_provision
                noter_la_provision(conn, id_rest, stc_depart, dire=False)
                reserver_sortie(conn, id_rest, valeurs, loc, request.remote_addr)
                reserve_message = recuperer_sortie(conn, id_rest)
                if reserve_message:
                    flash(reserve_message, 'warning')

            flash(f'Sortie enregistrée. Restitution DG : {cents_to_euros(dg_restitue):.2f} €', 'success')
            if motif_garde:
                flash(f'Motif des retenues gardé : « {motif_garde} ». Il se change à la page du dépôt de garantie.', 'info')

            try:
                from db.loyers import calculer_charges_reelles
                from services.mention_decompte import (PHRASE_TVA, PHRASE_TVA_A_RENSEIGNER, PHRASE_TVA_ILLISIBLE,
                                                       raison_sans_regularisation)
                annee_sortie = int(date_sortie[:4])
                raison = raison_sans_regularisation(id_locataire)

                if raison in (PHRASE_TVA, PHRASE_TVA_A_RENSEIGNER, PHRASE_TVA_ILLISIBLE):
                    message = Markup('{}').format(raison)
                    if raison == PHRASE_TVA_A_RENSEIGNER and loc.get('id_bien_affecte'):
                        message += Markup(' <a href="{}" class="alert-link">Ouvrir la fiche du bien</a>').format(
                            url_for('biens.biens_modifier', id_bien=loc['id_bien_affecte']))
                    flash(message, 'warning')

                if raison or fetchone(
                        "SELECT 1 FROM regularisations_charges WHERE id_locataire = ? AND annee = ? AND (archive = 0 OR archive IS NULL)"
                        " AND (COALESCE(charges_reelles, 0) != 0 OR statut = 'Régularisé'"
                        " OR COALESCE(date_envoi_decompte, '') != '')", (id_locataire, annee_sortie)):
                    return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire))
                from services.annees_regularisation import loyers_a_creer
                manque = loyers_a_creer(id_locataire, annee_sortie)
                reg = calculer_charges_reelles(id_locataire, annee_sortie)
                ecart = reg.get('ecart', 0)
                inconnues = reg.get('total') == 0 and ecart < 0

                for _point in reg.get('points', []):
                    if _point['niveau'] == 'bloquant':
                        flash(_point['message'] + (' Le complément annoncé pour la sortie est donc incomplet.'
                                                   if ecart and not inconnues and not manque else ''), 'warning')
                if inconnues:
                    flash(f'Les charges réelles de {annee_sortie} ne sont pas encore connues : la régularisation se fera avec '
                          'le décompte.', 'info')
                elif manque:
                    flash(Markup('Charges de {} à régulariser. {} <a href="{}#mois_sans_loyer" class="alert-link">Voir ces loyers</a>').format(
                        annee_sortie, manque, url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire)), 'warning')
                elif ecart > 0:
                    lien_reg = url_for('locatif.regularisation_ajouter',
                                       locataire=id_locataire, annee=annee_sortie)
                    flash(Markup('Régularisation nécessaire : le locataire doit {:.2f} € de complément de charges. '
                                 '<a href="{}" class="alert-link">Créer la régularisation</a>').format(
                        ecart / 100, lien_reg), 'warning')
                elif ecart < 0:
                    lien_reg = url_for('locatif.regularisation_ajouter',
                                       locataire=id_locataire, annee=annee_sortie)
                    flash(Markup('Régularisation nécessaire : {:.2f} € de trop-perçu à rembourser au locataire. '
                                 'À confirmer avec le décompte définitif avant tout remboursement. '
                                 '<a href="{}" class="alert-link">Créer la régularisation</a>').format(
                        abs(ecart) / 100, lien_reg), 'warning')
                else:
                    flash(f'Aucune régularisation de charges à effectuer pour {annee_sortie}.', 'info')
            except Exception as _e_reg:

                logging.warning(f"[P2_03] Erreur calcul régularisation sortie {id_locataire} : {_e_reg}")
                flash(
                    "La régularisation de charges n'a pas pu être calculée "
                    "automatiquement à la sortie. Vérifiez-la manuellement dans "
                    "l'onglet Régularisations.",
                    'warning',
                )

            return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire))

        except ValueError as e:

            flash(message_pour_utilisateur(e), 'danger')
            return _rendre_fiche('locataire_sortie.html', fiche_etat_saisie='refus',
                                loc=loc, solde=solde, today=today, penalite_dg=None,
                                stc=None, edl_contexte=contexte_edl)
        except sqlite3.IntegrityError as e:
            logging.error('Résultat à vérifier : locataire_sortie', exc_info=True)
            return resultat_a_verifier(f'locataire_sortie:1:{id_locataire}', url_for('locataires.locataire_sortie', id_locataire=id_locataire), url_for('locataires.locataires_modifier', id_locataire=id_locataire))
        except sqlite3.OperationalError as e:
            logging.error('Résultat à vérifier : locataire_sortie', exc_info=True)
            return resultat_a_verifier(f'locataire_sortie:1:{id_locataire}', url_for('locataires.locataire_sortie', id_locataire=id_locataire), url_for('locataires.locataires_modifier', id_locataire=id_locataire))
        except Exception as e:
            logging.error('Résultat à vérifier : locataire_sortie', exc_info=True)
            return resultat_a_verifier(f'locataire_sortie:1:{id_locataire}', url_for('locataires.locataire_sortie', id_locataire=id_locataire), url_for('locataires.locataires_modifier', id_locataire=id_locataire))

    penalite_dg = None
    restitution = fetchone("""
        SELECT * FROM restitutions_dg
        WHERE id_locataire = ?
        ORDER BY rowid DESC LIMIT 1
    """, (id_locataire,))
    if restitution and restitution.get('statut') != 'Restitué' and restitution.get('date_remise_cles'):
        from db.depot_garantie import (
            calculer_majoration_dg, MajorationDGIncalculable, mention_majoration_a_verifier)
        try:
            res_maj = calculer_majoration_dg(
                id_locataire, restitution, loc.get('depot_garantie'), aujourdhui=date.today())
            if res_maj['qualification'] == 'hors_loi_89':

                penalite_dg = {'erreur': None, 'a_verifier': None,
                               'hors_loi_89': res_maj['mention_hors_loi_89']}
            elif res_maj['qualification'] == 'a_verifier' and res_maj['nb_mois'] > 0:

                penalite_dg = {'erreur': None,
                               'a_verifier': mention_majoration_a_verifier(res_maj['nb_mois'])}
            elif res_maj['nb_mois'] > 0:
                penalite_dg = {
                    'nb_mois': res_maj['nb_mois'],
                    'majoration': res_maj['majoration'],
                    'date_limite': res_maj['date_limite'].isoformat(),
                    'date_limite_fr': res_maj['date_limite'].strftime('%d/%m/%Y'),
                    'net_restant_du': res_maj['net_restant_du'],
                    'total_a_restituer': res_maj['total_a_restituer'],
                    'erreur': None,
                    'a_verifier': None,
                }
        except MajorationDGIncalculable as exc:

            penalite_dg = {'erreur': message_pour_utilisateur(exc)}
        except (ValueError, TypeError):
            logging.warning("Majoration DG non calculée pour %s", id_locataire, exc_info=True)

    from db.operations import date_sortie_proposee
    date_sortie_calc = date_sortie_proposee(id_locataire)
    demandee = request.args.get('date_sortie')
    if demandee:
        try:
            date_sortie_calc = date.fromisoformat(demandee).isoformat()
        except ValueError:
            flash("Date de sortie illisible : les montants sont ceux de la date proposée.", 'warning')
    from db.dates_sortie import logement_du_depart, refus_des_dates
    dates_a_corriger = refus_des_dates(id_locataire, None if loc['statut_locataire'] == 'Sorti' else date_sortie_calc)
    stc = None
    try:
        motif, date_fin = _motif_tape()
        if not dates_a_corriger:
            stc = calculer_solde_tout_compte(id_locataire, date_sortie_calc, motif=motif, date_fin=date_fin)
        if demandee and stc and stc['date_sortie'] != date_sortie_calc:
            jour = date.fromisoformat(stc['date_sortie']).strftime('%d/%m/%Y')
            flash(f"Départ déjà enregistré au {jour} : les montants sont ceux de cette date.", 'warning')
    except RefusMetier as refus:
        flash(message_pour_utilisateur(refus), 'danger')
    except Exception as e:
        logging.warning(f"Erreur calcul solde tout compte {id_locataire} : {e}")

    return _rendre_fiche('locataire_sortie.html',
                           loc=loc, solde=solde,
                           today=today,
                           penalite_dg=penalite_dg,
                           stc=stc, dates_a_corriger=dates_a_corriger, logement_depart=logement_du_depart(id_locataire),
                           garde_tva=garde_tva_solde(id_locataire),
                           edl_contexte=contexte_edl)

@bp.route('/locataires/<id_locataire>/sortie/bilan')
def locataire_sortie_bilan(id_locataire):
    loc  = get_locataire(id_locataire)
    if not loc: abort(404)

    from services.journal_sortie import recuperer_sortie
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='journal_sorties_reserve'").fetchone():
            incomplets = conn.execute("SELECT id_operation FROM journal_sorties_reserve WHERE id_locataire=? AND id_journal IS NULL", (id_locataire,)).fetchall()
            for incomplet in incomplets:
                message = recuperer_sortie(conn, incomplet['id_operation'])
                if message:
                    flash(message, 'warning')
    solde = get_solde_locataire(id_locataire, pour_sortie=True)
    rest  = fetchone("""SELECT * FROM restitutions_dg
                        WHERE id_locataire=?
                        ORDER BY rowid DESC LIMIT 1""",
                     (id_locataire,))
    today_str = date.today().strftime('%d/%m/%Y')

    from db.operations import date_sortie_proposee
    date_sortie_bilan = date_sortie_proposee(id_locataire)
    from db.dates_sortie import logement_du_depart, refus_des_dates
    dates_a_corriger = refus_des_dates(id_locataire)
    stc = None
    try:
        if not dates_a_corriger:
            stc = calculer_solde_tout_compte(id_locataire, date_sortie_bilan)
    except RefusMetier as refus:
        flash(message_pour_utilisateur(refus), 'danger')
    except Exception as e:
        logging.warning(f"Erreur calcul STC bilan {id_locataire} : {e}")

    from routes.locatif.dg import (alerte_retenue_loyers, du_compare, phrase_regularisation_en_double,
                                    provision_pas_dite, question_sur_restitution, retenue_en_trop_refusee,
                                    retenue_loyers_a_completer, retenue_pas_a_jour)
    from db.depot_garantie import lignes_de_retenue_si_lisibles, provision_a_imprimer, LIBELLES_BILAN
    return _rendre_fiche('locataire_sortie_bilan.html',
                           loc=loc, solde=solde, rest=rest,
                           retenues=lignes_de_retenue_si_lisibles(rest, LIBELLES_BILAN, provision_a_imprimer(rest, stc)),
                           today=today_str, stc=stc, dates_a_corriger=dates_a_corriger,
                           logement_depart=logement_du_depart(id_locataire),
                           alerte_retenue_loyers=alerte_retenue_loyers(id_locataire, stc),
                           retenue_a_completer=retenue_loyers_a_completer(rest, stc), retenue_perimee=retenue_pas_a_jour(rest, stc),
                           retenue_en_trop=retenue_en_trop_refusee(rest, stc), provision_pas_dite=provision_pas_dite(rest, stc),
                           question_regul=phrase_regularisation_en_double(question_sur_restitution(rest, stc)),
                           du_case=du_compare(rest, stc, bool(retenue_en_trop_refusee(rest, stc))) if rest and stc else None,
                           garde_tva=garde_tva_solde(id_locataire))

def _geste_apres_la_sortie(id_locataire, geste):
    """Documentation retirée de la version publique."""
    if not get_locataire(id_locataire):
        abort(404)
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            phrase = geste(conn)
        flash(phrase, 'success')
    except RefusMetier as refus:
        flash(message_pour_utilisateur(refus), 'danger')
    except sqlite3.Error:
        logging.error('Correction après la sortie non enregistrée', exc_info=True)
        flash("La correction n'a pas été enregistrée. Rechargez le bilan avant de recommencer.", 'danger')
    return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire))

@bp.route('/locataires/<id_locataire>/sortie/dates', methods=['POST'])
def locataire_sortie_dates(id_locataire):
    """Documentation retirée de la version publique."""
    from db.dates_sortie import corriger_les_dates
    return _geste_apres_la_sortie(id_locataire, lambda conn: corriger_les_dates(conn, id_locataire, request.form, request.remote_addr))

@bp.route('/locataires/<id_locataire>/sortie/logement', methods=['POST'])
def locataire_sortie_logement(id_locataire):
    """Documentation retirée de la version publique."""
    from db.dates_sortie import ecrire_le_logement
    return _geste_apres_la_sortie(id_locataire, lambda conn: ecrire_le_logement(conn, id_locataire, request.form, request.remote_addr))

@bp.route('/locataires/<id_locataire>/sortie/bilan/pdf')
def locataire_sortie_bilan_pdf(id_locataire):
    """Documentation retirée de la version publique."""
    from pdf_service import calculer_code_verification, html_vers_pdf, generer_qr_authenticite, get_pdf_engine

    garde_tva = garde_tva_solde(id_locataire)
    if garde_tva and garde_tva['bloquant']:
        from flask import Response
        from db.quittances_tva import page_document_bloque
        return Response(page_document_bloque(garde_tva['message']), status=409, mimetype='text/html')
    loc = get_locataire(id_locataire)
    if not loc:
        abort(404)

    from db.dates_sortie import refus_des_dates
    refus_dates = refus_des_dates(id_locataire)
    if refus_dates:
        flash('PDF du solde refusé : les dates de la fiche se contredisent.', 'danger')
        return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire))

    from db.operations import date_sortie_proposee
    from routes.locatif.dg import refus_loyers_non_crees, retenue_pas_a_jour
    refus = refus_loyers_non_crees(id_locataire, 'PDF du solde refusé')
    if refus:
        flash(refus, 'danger')
        return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire))

    if not get_pdf_engine():
        flash("Aucun moteur PDF installé. Exécutez : pip install weasyprint  ou  pip install xhtml2pdf", 'danger')
        return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire))

    solde = get_solde_locataire(id_locataire, pour_sortie=True)
    rest  = fetchone("""SELECT * FROM restitutions_dg
                        WHERE id_locataire=?
                        ORDER BY rowid DESC LIMIT 1""",
                     (id_locataire,))
    today_str = date.today().strftime('%d/%m/%Y')

    date_sortie_pdf = date_sortie_proposee(id_locataire)
    try:
        stc = calculer_solde_tout_compte(id_locataire, date_sortie_pdf)
        motif = None if stc else "Le solde de tout compte n'a pas pu être calculé : le PDF n'est pas produit."
    except RefusMetier as refus:
        stc, motif = None, message_pour_utilisateur(refus)
    except Exception as e:
        logging.warning(f"Erreur calcul STC PDF {id_locataire} : {e}")
        stc, motif = None, "Le solde de tout compte n'a pas pu être calculé : le PDF n'est pas produit."
    if not stc:
        flash(motif, 'danger')
        return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire))

    from routes.locatif.dg import question_sur_restitution
    if question_sur_restitution(rest, stc):
        flash('PDF du solde refusé : répondez d\'abord à la question sur les « Autres retenues ».', 'danger')
        return redirect(url_for('locataires.locataire_sortie_bilan', id_locataire=id_locataire, _anchor='question_regularisation'))

    qr_payload = {
        'type': 'solde_tout_compte',
        'id_locataire': id_locataire,
        'date_sortie': date_sortie_pdf,
        'solde_final': stc['synthese']['solde_final'],
        'sens': stc['synthese']['sens'],
    }
    base_url = request.url_root.rstrip('/')
    qr_data_uri = generer_qr_authenticite(
        qr_payload,
        current_app.secret_key,
        base_url,
    )
    code_verification = calculer_code_verification(qr_payload, current_app.secret_key)

    from helpers import generer_pdf_depuis_template
    from db.depot_garantie import lignes_de_retenue_si_lisibles, provision_a_imprimer, LIBELLES_BILAN_PDF
    nom_loc = loc.get('identite_complete', id_locataire).replace(' ', '_')
    nom_fichier = f"Solde_Tout_Compte_{nom_loc}_{date_sortie_pdf}.pdf"
    return generer_pdf_depuis_template('locataire_sortie_bilan_pdf.html', {
        'loc': loc,
        'solde': solde,
        'rest': rest,
        'retenues': lignes_de_retenue_si_lisibles(rest, LIBELLES_BILAN_PDF, provision_a_imprimer(rest, stc)),
        'today': today_str,
        'stc': stc, 'retenue_perimee': retenue_pas_a_jour(rest, stc),
        'phrase_tva': garde_tva['phrase'] if garde_tva else None,
        'qr_data_uri': qr_data_uri,
        'code_verification': code_verification,
        'mode_pdf': True,
    }, nom_fichier, as_attachment=False)

