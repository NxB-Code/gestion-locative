"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory, session
from db.prets_occupants import (ajouter_personne, enregistrer_pret_avec_personnes, etat_des_personnes, personnes_des_prets,
                               personnes_du_pret, preciser_lien, retirer_personne, texte_des_personnes)
from db.pret_et_bail import conflits_du_bien
from db.biens_prets_gratuits import (
    MESSAGE_LOGEMENT_PAS_DEPENDANCE, PretInvalide, basculer_dates_a_confirmer, changer_fin_pret, lister_prets_du_bien,
    pret_couvrant, retirer_pret, usage_est_logement,
)
from services.ecart_pret_depose import instantane as ecart_avant_geste, messages as ecart_apres_geste
from db.fiscal.par_regime import regime_lu_par_la_synthese
from db.plancher import libelle_plancher
from db.premiere_location import (
    DateInvalide, LIBELLE_SOURCE, enregistrer_destine_location, est_logement_candidat, etat_mise_en_location, jjmmaaaa,
    lire_destine_du_formulaire,
)
from db.avis_taxe_fonciere import ANNEE_MAX as ANNEE_MAX_AVIS
from db.biens_immeubles import (
    RattachementImmeubleInvalide, candidats_principaux, enregistrer_rattachement, etat_rattachement,
    normaliser_rattachement, refus_changement_societe, valider_rattachement,
)

from db.fiscal.amortissements import (
    preparer_initialisation_amortissements, supprimer_ancienne_ligne_travaux,
)

from services.carte_interne import est_carte_interne, refus_carte_interne

from database import (
    get_biens, get_bien, get_societes, execute, fetchone, get_db_context, get_associes,
    enregistrer_action, archiver_bien, compter_locataires_actifs_bien,
    calculer_amortissements, initialiser_amortissements_bien,
    generer_tableau_amortissement,
    get_historique_bien,
    verifier_encadrement_loyer,
    get_locataires,

    ajouter_photo_bien, get_photos_bien, get_photo_bien,
    supprimer_photo_bien, modifier_photo_bien,
    CATEGORIES_PHOTOS_BIEN,

    ajouter_entretien_bien, get_entretiens_bien, get_entretien,
    marquer_entretien_fait, supprimer_entretien_bien,
    TYPES_ENTRETIEN,
    MODE_SUIVI_DEFAUT, MODES_SUIVI, normaliser_mode_suivi, mode_suivi_effectif,
    impact_mode_suivi, impacts_mode_suivi,
)
from validators import ValidationError, valider_bien
from db.documents import EXTENSIONS_PHOTOS_BIEN, LIBELLE_FORMATS_PHOTOS
from services.photos_miniatures import effacer_miniature, miniature, version_photo
from db.choix_formulaire import (
    ChoixRefuse, resoudre_choix, construire_choix, LISTES_BIENS, DEFAUTS_CREATION_BIENS, LIBELLES_CODES_MANDAT,
    vide_et_inconnu, OBLIGATOIRES_CREATION_BIENS, nul_conserve, SaisieIllisible, image_type_lot,
    STATUT_BIEN_FAMILLE,
)
from services.refus_metier import message_pour_utilisateur
from db.deduction_loi import (
    indice_revision_deduit, avertissements_indices, refus_indice, usage_bien_deduit, table_usages_deduits,
)
from routes._patrimoine_contextuel import resultat_a_verifier
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file, euros_to_cents, montant_fr
from helpers import chemin_document_confine
from werkzeug.utils import secure_filename
import os, re, logging, time, sqlite3, io
from datetime import date, datetime, timedelta
from helpers_flash import flash_db_error
from services.mode_suivi_retour import flasher_retour_mode_suivi
from db.alertes import evaluer_zone_tendue, ZONE_A_CONFIRMER
from db.documents import (
    get_documents_par_bien,
    get_documents_orphelins_locataire_pour_bien,
)
from db.gestionnaires import get_gestionnaire_actuel_du_bien, get_gestionnaires, get_regularisations_par_bien
from db.syndics import get_syndic_actuel_du_bien, get_syndics
from services.navigation_unifiee import destination_navigation, reponse_navigation
from db.tva_nature_loyer import (
    OPTIONS_NATURE_LOYER, NATURES_LOYER_TVA, LIBELLES_NATURE_LOYER, MSG_REFUS_NATURE,
    nature_loyer_tva, valider_nature_loyer_tva, ecrire_nature_loyer_tva, nature_loyer_tva_hors_liste,
)
from db.fiscal.tva_lmnp import regime_carte_tva, societe_tva_collectee_is
from db.entites import get_societe
from db.quittances_presentation import MESSAGE_TAUX_SAISI_INVALIDE, taux_tva_saisi

def _rendre_fiche(template, *, fiche_etat_saisie=None, **contexte):
    """Documentation retirée de la version publique."""
    objet = contexte.get('bien') or {}
    identifiant = (request.view_args or {}).get('id_bien') or objet.get('id_bien')

    if template == 'biens_form.html':
        id_persistant = (request.view_args or {}).get('id_bien')
        contexte['fiche_bien_persistant'] = get_bien(id_persistant) if id_persistant else None
        objet = contexte['fiche_bien_persistant'] or objet
        if contexte['fiche_bien_persistant']:
            contexte['nav_scope'] = {
                'niveau': 'bien',
                'libelle': objet.get('adresse_complete') or objet.get('id_bien'),
            }
            contexte['fiche_mode_suivi_persistant'] = _contexte_mode_suivi_bien(
                contexte['fiche_bien_persistant'], get_societes())

            with get_db_context() as conn_rattachement:
                contexte['rattachement'] = dict(etat_rattachement(conn_rattachement, id_persistant),
                                                candidats=candidats_principaux(conn_rattachement, id_persistant))

        from db.choix_formulaire import REGIMES_LOCATION, TYPES_LOT
        contexte['usages_deduits'] = table_usages_deduits(REGIMES_LOCATION, TYPES_LOT)
        contexte['choix'] = construire_choix(
            LISTES_BIENS, contexte.get('bien'), contexte['fiche_bien_persistant'],
            {'gestionnaire_type_mandat': LIBELLES_CODES_MANDAT}, a_renseigner=OBLIGATOIRES_CREATION_BIENS)

        contexte['tva_societes_is'] = [s['id_societe'] for s in (contexte.get('societes') or get_societes())
                                       if societe_tva_collectee_is(s)]

        _persistant_tva = contexte['fiche_bien_persistant']
        contexte['tva_nature_regime'] = (
            regime_carte_tva(get_societe(_persistant_tva['id_societe']))
            if _persistant_tva and _persistant_tva.get('id_societe') else None)
        contexte['tva_nature_loyer_visible'] = contexte['tva_nature_regime'] is not None

        contexte['tva_documents_ajoutent_tva'] = bool(
            _persistant_tva and (_persistant_tva.get('type_activite_lmnp') or '').strip()
            and float(_persistant_tva.get('taux_tva') or 0) > 0)
        if contexte['tva_nature_loyer_visible']:
            _hors_liste_tva = nature_loyer_tva_hors_liste(_persistant_tva['id_bien'], _persistant_tva['id_societe'])
            contexte['tva_nature_loyer_hors_liste'] = _hors_liste_tva

            contexte['tva_nature_loyer_options'] = (
                [(_hors_liste_tva, "valeur enregistrée hors liste : « %s » (à vérifier)" % _hors_liste_tva)] + list(OPTIONS_NATURE_LOYER)
                if _hors_liste_tva is not None else OPTIONS_NATURE_LOYER)
            _poste_tva = (request.form.get('tva_nature_loyer') or '').strip().lower() \
                if request.method == 'POST' and 'tva_nature_loyer' in request.form else None
            contexte['tva_nature_loyer_actuelle'] = (
                _poste_tva if _poste_tva is not None and (_poste_tva == '' or _poste_tva in NATURES_LOYER_TVA)
                else (_hors_liste_tva if _hors_liste_tva is not None
                      else (nature_loyer_tva(_persistant_tva['id_bien'], _persistant_tva['id_societe']) or '')))
    segments = [s['libelle'] for s in (contexte.get('vous_etes_ici') or {}).get('segments', [])]
    titre = objet.get('adresse_complete') or identifiant or 'Biens'
    if not segments:
        segments = ['Biens']
        if identifiant:
            segments.append(str(identifiant))
    contexte['fiche_mode'] = ('lecture' if request.method == 'GET'
                             and request.args.get('vue_fiche') == 'lecture'
                             and identifiant and contexte.get('action') != 'Ajouter' else 'edition')
    contexte['fiche_contexte'] = {
        'chemin': segments, 'titre': titre,
        'retour_url': url_for('biens.biens_liste'), 'retour_libelle': 'Biens',
    }
    if objet.get('id_societe'):
        contexte['fiche_contexte']['retour_url'] = url_for('biens.biens_liste', societe=objet['id_societe'])
    if identifiant and template != 'biens_form.html':
        contexte['fiche_contexte'].update(
            retour_url=url_for('biens.biens_modifier', id_bien=identifiant, vue_fiche='lecture'),
            retour_libelle='Fiche du bien')
    if contexte.get('filtre_societe'):
        societe_cible = next((s for s in contexte.get('societes', [])
                             if s['id_societe'] == contexte['filtre_societe']), None)
        if societe_cible:
            contexte['fiche_contexte']['chemin'] = [societe_cible['nom_societe'], 'Biens']
    operation = {'bien_photos.html': 'Photos',
     'bien_entretien.html': 'Entretien',
     'biens_timeline.html': 'Timeline',
     'bien_checklist_documents.html': 'Documents obligatoires',
     'bien_reprise_direct.html': 'Reprise en direct',
     'bien_amortissement.html': 'Amortissement',
     'bien_historique.html': 'Historique du bien'}.get(template)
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
    return render_template(template, **contexte)

def _retour_navigation(defaut):
    destination = destination_navigation(defaut)
    return reponse_navigation('succes', destination=destination) or redirect(destination)

def _resultat_a_verifier_navigation(cle, action, verification):
    reponse = reponse_navigation('a_verifier', destination=verification)
    return reponse or resultat_a_verifier(cle, action, verification)

def _retour_sous_etape_navigation(endpoint, **params):
    """Documentation retirée de la version publique."""
    defaut = url_for(endpoint, **params)
    jeton = (request.form.get('nav_retour') or '').strip()
    destination = url_for(endpoint, nav_retour=jeton, **params) if jeton else defaut
    return reponse_navigation('succes', destination=destination) or redirect(defaut)

def _contexte_documents_niveau3_bien(id_bien):
    """Documentation retirée de la version publique."""
    documents = [dict(d) for d in (get_documents_par_bien(id_bien) or [])]
    nb_direct = sum(1 for d in documents if (d.get('type_lien') or '') == 'direct')
    nb_multi = sum(1 for d in documents if (d.get('type_lien') or '') == 'multi-biens')

    locataires_du_bien = [dict(l) for l in (get_locataires() or [])
                          if l.get('id_bien_affecte') == id_bien]
    orphelins = [dict(d) for d in (get_documents_orphelins_locataire_pour_bien(id_bien) or [])]

    try:
        from db.alertes import calculer_completude_bien
        completude = calculer_completude_bien(id_bien)
    except Exception:
        completude = None

    alertes_bien = []
    alertes_bien_par_categorie = {}
    alertes_bien_stats = {'total': 0, 'critique': 0, 'avertissement': 0, 'info': 0}
    categories_alertes = {}
    try:
        from db.alertes import get_alertes_pour_bien, CATEGORIES_ALERTES as _CATS
        categories_alertes = _CATS
        alertes_bien = get_alertes_pour_bien(id_bien) or []
        for a in alertes_bien:
            cat = a.get('categorie') or 'autres'
            alertes_bien_par_categorie.setdefault(cat, []).append(a)
            sev = a.get('severite') or 'info'
            if sev in alertes_bien_stats:
                alertes_bien_stats[sev] += 1
        alertes_bien_stats['total'] = len(alertes_bien)
    except Exception:  # noqa: BLE001

        alertes_bien = []
        alertes_bien_par_categorie = {}
        alertes_bien_stats = {'total': 0, 'critique': 0, 'avertissement': 0, 'info': 0}

    return {
        'documents_niveau3': documents,
        'nb_direct': nb_direct,
        'nb_multi': nb_multi,
        'locataires_du_bien': locataires_du_bien,
        'documents_orphelins': orphelins,
        'completude_bien': completude,

        'alertes_bien': alertes_bien,
        'alertes_bien_par_categorie': alertes_bien_par_categorie,
        'alertes_bien_stats': alertes_bien_stats,
        'categories_alertes': categories_alertes,
    }

UPLOAD_DIR_PHOTOS = os.path.join(os.path.dirname(__file__), '..', 'uploads', 'photos_biens')

bp = Blueprint('biens', __name__)

_MODE_SUIVI_LIBELLES = {
    'suivi_complet': 'Suivi complet bailleur',
    'suivi_locatif_limite': 'Suivi locatif allégé',
    'suivi_bancaire': 'Suivi bancaire',
    'suivi_patrimonial_veille': 'Suivi patrimonial / veille',
}

_MODE_SUIVI_AIDES = {
    'suivi_complet': 'Loyers, paiements, documents et alertes restent suivis ici.',
    'suivi_locatif_limite': 'Gardez les informations locatives utiles sans piloter tous les flux.',
    'suivi_bancaire': 'Priorité aux encaissements et aux rapprochements bancaires.',
    'suivi_patrimonial_veille': 'Fiche, documents et rappels essentiels, sans suivi locatif poussé.',
}

def _options_mode_suivi():
    return [
        {
            'value': mode,
            'label': impact_mode_suivi(mode)['label'],
            'description': impact_mode_suivi(mode)['resume'],
        }
        for mode in MODES_SUIVI
    ]

def _normaliser_mode_suivi_form(value, *, autoriser_vide=False):
    try:
        return normaliser_mode_suivi(value, autoriser_vide=autoriser_vide)
    except ValueError:
        return None

def _mode_suivi_label(mode):
    try:
        return impact_mode_suivi(mode)['label']
    except ValueError:
        return impact_mode_suivi(MODE_SUIVI_DEFAUT)['label']

def _badge_mode_suivi(mode, source):
    try:
        impact = impact_mode_suivi(normaliser_mode_suivi(mode))
    except ValueError:
        impact = impact_mode_suivi(MODE_SUIVI_DEFAUT)
    return {
        'mode': impact['mode'],
        'label': impact['label'],
        'source': source,
        'title': impact['resume'],
    }

def _source_mode_suivi_override(mode_override):
    if mode_override:
        return f"surcharge {_mode_suivi_label(mode_override)}"
    return "mode hérité"

def _trouver_societe(societes, id_societe):
    for societe in societes or []:
        if societe.get('id_societe') == id_societe:
            return societe
    return None

def _modes_suivi_societes(societes):
    modes = {}
    for societe in societes or []:
        id_societe = societe.get('id_societe') or ''
        if not id_societe:
            continue
        mode = normaliser_mode_suivi(societe.get('mode_suivi_defaut'))
        modes[id_societe] = {
            'mode': mode,
            'label': _mode_suivi_label(mode),
        }
    return modes

def _contexte_mode_suivi_bien(bien=None, societes=None):
    bien = bien or {}
    override = _normaliser_mode_suivi_form(
        bien.get('mode_suivi_override'),
        autoriser_vide=True,
    )
    if override is None:
        override = ''
    bien_mode_suivi = dict(bien)
    bien_mode_suivi['mode_suivi_override'] = override
    id_societe = bien.get('id_societe') or ''
    societe = _trouver_societe(societes, id_societe)
    mode_effectif = mode_suivi_effectif(bien=bien_mode_suivi, societe=societe)
    mode_entite = normaliser_mode_suivi(
        societe.get('mode_suivi_defaut') if societe else None
    )
    return {
        'mode_suivi_options': _options_mode_suivi(),
        'mode_suivi_impacts': impacts_mode_suivi(),
        'mode_suivi_societes': _modes_suivi_societes(societes),
        'mode_suivi_source_bien': (
            'Surcharge propre au bien' if override else 'Hérité de l’entité'
        ),
        'mode_suivi_effectif_bien': mode_effectif,
        'mode_suivi_effectif_label_bien': _mode_suivi_label(mode_effectif),
        'mode_suivi_defaut_entite': mode_entite,
        'mode_suivi_defaut_entite_label': _mode_suivi_label(mode_entite),
        'mode_suivi_badge_bien': _badge_mode_suivi(
            mode_effectif,
            'Surcharge bien' if override else 'Héritage société',
        ),
    }

def _safe_int_or_none(value):
    """Documentation retirée de la version publique."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        return int(s)
    except (ValueError, TypeError):
        return None

def _safe_cents_or_none(value):
    """Documentation retirée de la version publique."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        v = float(s)
        return int(round(v * 100))
    except (ValueError, TypeError):
        return None

def _construire_adresse_complete(numero_rue, complement, code_postal, ville):
    """Documentation retirée de la version publique."""
    parties = []
    if numero_rue and numero_rue.strip():
        parties.append(numero_rue.strip())
    if complement and complement.strip():
        parties.append(complement.strip())
    cp_ville = ' '.join(p.strip() for p in [code_postal, ville] if p and p.strip())
    if cp_ville:
        parties.append(cp_ville)
    return ', '.join(parties)

def _injecter_adresse_complete_dans_form(formulaire):
    """Documentation retirée de la version publique."""
    formulaire_prepare = formulaire.to_dict(flat=True)
    adresse_complete = _construire_adresse_complete(
        formulaire_prepare.get('adresse_numero_rue', ''),
        formulaire_prepare.get('adresse_complement', ''),
        formulaire_prepare.get('adresse_code_postal', ''),
        formulaire_prepare.get('adresse_ville', ''),
    )
    if adresse_complete and not (formulaire_prepare.get('adresse_complete') or '').strip():
        formulaire_prepare['adresse_complete'] = adresse_complete
    return formulaire_prepare

def _fusionner_bien_et_formulaire(bien_source, formulaire):
    """Documentation retirée de la version publique."""
    bien_rendu = dict(bien_source) if bien_source else {}
    bien_rendu.update(formulaire.to_dict(flat=True))
    return bien_rendu

_RE_CODE_POSTAL = re.compile(r'^\d{5}$')

EPOQUES_CONSTRUCTION = ('Avant 1946', '1946-1970', '1971-1990', '1991-2005', 'Après 2005')

def _cle_epoque(valeur):
    """Documentation retirée de la version publique."""
    import unicodedata
    texte = unicodedata.normalize('NFKD', str(valeur or '')).encode('ascii', 'ignore').decode('ascii').lower()
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', texte).split())

def _epoque_stockee(bien):
    try:
        return str(bien['epoque_construction'] or '').strip()
    except (KeyError, IndexError, TypeError):
        return ''

@bp.app_template_global('options_epoque')
def options_epoque(bien):
    """Documentation retirée de la version publique."""
    stocke = _epoque_stockee(bien)
    cle = _cle_epoque(stocke)
    options, trouvee = [], False
    for libelle in EPOQUES_CONSTRUCTION:
        choisie = bool(stocke) and _cle_epoque(libelle) == cle
        options.append((stocke if choisie else libelle, libelle, choisie))
        trouvee = trouvee or choisie
    ancienne = (stocke, f'valeur ancienne : {stocke}') if stocke and not trouvee else None
    return options, ancienne

def _epoque_a_enregistrer(f, bien):
    """Documentation retirée de la version publique."""
    if 'epoque_construction' in f:
        return f.get('epoque_construction', '')
    return _epoque_stockee(bien)

def _nul_conserve(f, bien, champ, valeur, libelle=None, null_accepte=True):
    """Documentation retirée de la version publique."""
    return nul_conserve(f, champ, bien, valeur, libelle=libelle, null_accepte=null_accepte, zero_affiche_vide=True)

def _annee_a_enregistrer(f, bien):
    """Documentation retirée de la version publique."""
    brut = f.get('annee_construction')
    if (brut is None or str(brut).strip() == '') and bien.get('annee_construction') in (None, 0):
        return bien.get('annee_construction')
    return _safe_int_or_none(brut)

def _date_acquisition_lisible(valeur):
    """Documentation retirée de la version publique."""
    brut = (valeur or '').strip()
    if not brut:
        return 'inconnue'
    morceaux = re.fullmatch(r'([0-9]{4})-([0-9]{2})-([0-9]{2})', brut)
    return '%s/%s/%s' % (morceaux.group(3), morceaux.group(2), morceaux.group(1)) if morceaux else brut

def _date_acquisition_a_enregistrer(f, bien=None):
    """Documentation retirée de la version publique."""
    if 'date_acquisition' not in f:
        return bien.get('date_acquisition') if bien else ''
    brut = (f.get('date_acquisition') or '').strip()
    if not brut:
        return None
    try:
        if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', brut):
            raise ValueError(brut)
        acquisition = date.fromisoformat(brut)
    except ValueError:
        raise ValidationError(["Date d'acquisition : cette date est illisible ou n'existe pas, choisissez une date du calendrier "
                               "(ou laissez le champ vide si elle est inconnue)."]) from None

    derniere = min(date.today().year + 1, ANNEE_MAX_AVIS)
    if acquisition.year > derniere:
        raise ValidationError(["Date d'acquisition : l'année %d est trop éloignée (au plus %d) ; vérifiez la saisie, ou laissez le "
                               "champ vide si la date est inconnue." % (acquisition.year, derniere)])
    return brut

def _calculer_zone_tendue_auto(f):
    """Documentation retirée de la version publique."""

    from db.revision_irl import est_regime_commercial
    if est_regime_commercial(f.get('regime_location')):
        return 0, None, None
    cp = f.get('adresse_code_postal', '').strip()
    ville = f.get('adresse_ville', '').strip()
    if not cp and not ville:
        return 0, None, None
    if cp and not _RE_CODE_POSTAL.match(cp):
        msg = (
            f"Le code postal « {cp} » n'est pas valide (5 chiffres attendus) : "
            "la détection de zone tendue n'a pas pu être effectuée. Vérifiez ce "
            "code postal. "
            "En habitation principale, le plafond du dépôt dépend du régime : "
            "1 mois de loyer HC en vide, 2 mois en meublé, indépendamment de la zone tendue. Aucun dépôt de garantie en bail mobilité."
        )
        return 0, msg, 'warning'
    etat_zone, ville_detectee = evaluer_zone_tendue(code_postal=cp, ville=ville)
    if etat_zone == ZONE_A_CONFIRMER:

        return 0, ("Ce code postal couvre des communes en zone tendue et d'autres hors zone tendue : "
                   "vérifiez le nom de la commune pour que la zone soit reconnue."), 'warning'
    if ville_detectee:
        msg = (f"Zone tendue détectée automatiquement ({ville_detectee} — CP {cp or '—'}). "
               "En habitation principale : dépôt plafonné à 1 mois de loyer HC en vide, 2 mois en meublé ; la zone tendue ne détermine pas ce plafond. Aucun dépôt de garantie en bail mobilité.")
        return 1, msg, 'info'
    return 0, None, None

def _calculer_loyer_reference_majore(f, enregistre=None):
    """Documentation retirée de la version publique."""
    loyer_reference_cents = euros_to_cents(f.get('loyer_reference'))
    saisie_majore = (f.get('loyer_reference_majore') or '').strip()
    if saisie_majore and enregistre:
        ancienne = enregistre.get('loyer_reference') or 0
        ancien_majore = enregistre.get('loyer_reference_majore') or 0
        if loyer_reference_cents != ancienne and ancien_majore and euros_to_cents(saisie_majore) == ancien_majore:
            if ancienne and ancien_majore == int(round(ancienne * 1.20)):
                saisie_majore = ''
            else:
                return ancien_majore, 'Référence changée : vérifiez le majoré de l’arrêté.'
    if saisie_majore:

        return euros_to_cents(saisie_majore), None
    if loyer_reference_cents <= 0:

        return 0, None
    majore_cents = int(round(loyer_reference_cents * 1.20))
    message = (
        f"Loyer de référence majoré calculé automatiquement à {montant_fr(majore_cents)} "
        f"(= {montant_fr(loyer_reference_cents)} × 1,20) et enregistré."
    )
    return majore_cents, message

@bp.route('/biens')
def biens_liste():
    page       = safe_int(request.args.get('page'), 1)
    recherche  = request.args.get('q', '').strip()

    id_societe = request.args.get('id_societe') or request.args.get('societe', '')
    biens_all  = get_biens(id_societe if id_societe else None)
    societes   = get_societes()
    societes_par_id = {s.get('id_societe'): s for s in societes}
    biens_all = [dict(b) for b in biens_all]
    for bien in biens_all:
        override = _normaliser_mode_suivi_form(
            bien.get('mode_suivi_override'),
            autoriser_vide=True,
        )
        if override is None:
            override = ''
        bien['mode_suivi_override'] = override
        bien['illustration'] = image_type_lot(bien.get('type_lot'))
        mode_effectif = mode_suivi_effectif(
            bien=bien,
            societe=societes_par_id.get(bien.get('id_societe')),
        )
        bien['mode_suivi_effectif'] = mode_effectif
        bien['mode_suivi_badge'] = _badge_mode_suivi(
            mode_effectif,
            'Surcharge bien' if override else 'Héritage société',
        )

    nb_total    = len(biens_all)
    nb_loues    = sum(1 for b in biens_all if b['statut_bien'] == 'Loué')
    nb_dispo    = sum(1 for b in biens_all if b['statut_bien'] == 'Disponible')
    nb_famille  = sum(1 for b in biens_all if b['statut_bien'] == STATUT_BIEN_FAMILLE)
    loyer_total = sum((b['loyer_hc_base'] or 0) for b in biens_all if b['statut_bien'] == 'Loué')
    if recherche:
        r = recherche.lower()
        biens_all = [b for b in biens_all
                     if r in (b['adresse_complete'] or '').lower()
                     or r in (b['type_lot'] or '').lower()
                     or r in (b['id_bien'] or '').lower()]
    biens, pg = paginer(biens_all, page, par_page=25)
    from services.portefeuille_visuel import photos_de_presentation
    photos = photos_de_presentation([b['id_bien'] for b in biens])
    for bien in biens:
        bien['photo'] = photos.get(bien['id_bien'])
    return _rendre_fiche('biens_liste.html', biens=biens, pg=pg, societes=societes,
                           filtre_societe=id_societe, recherche=recherche,
                           placeholder="Rechercher un bien…",
                           nb_total=nb_total,
                           nb_loues=nb_loues, nb_dispo=nb_dispo, nb_famille=nb_famille, loyer_total=loyer_total)

@bp.route('/biens/ajouter', methods=['GET','POST'])
def biens_ajouter():
    ecriture_effectuee = False
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    carte = preparer_retour_carte('societe', 'id_societe')
    societes = get_societes()
    id_societe_preselection = ''
    societe_preselection = None
    if request.method == 'GET':
        id_societe_demande = (request.args.get('id_societe') or '').strip()
        societe_preselection = next(
            (s for s in societes if s.get('id_societe') == id_societe_demande), None)

        if societe_preselection and not (carte and not carte['valide']):
            id_societe_preselection = id_societe_demande
    if request.method == 'POST':
        f = request.form
        if carte and not carte['valide']:
            bien_form = _fusionner_bien_et_formulaire(None, f)
            return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_form, societes=societes,
                                   action='Ajouter', mode_ecran='creation_rapide',
                                   **_contexte_mode_suivi_bien(bien_form, societes))
        mode_suivi_override = _normaliser_mode_suivi_form(
            f.get('mode_suivi_override'),
            autoriser_vide=True,
        )
        if mode_suivi_override is None:
            flash("Choisissez un suivi valide pour ce bien.", 'danger')
            bien_form = _fusionner_bien_et_formulaire(None, f)
            return _rendre_fiche(
                'biens_form.html', fiche_etat_saisie='refus',
                bien=bien_form,
                societes=societes,
                action='Ajouter',
                mode_ecran='creation_rapide',
                **_contexte_mode_suivi_bien(bien_form, societes),
            )

        try:
            choix = resoudre_choix(
                f, LISTES_BIENS, defauts=DEFAUTS_CREATION_BIENS, obligatoires=OBLIGATOIRES_CREATION_BIENS,
                deduits={'indice_revision': indice_revision_deduit(f.get('regime_location'), f.get('type_lot')),
                         'usage_bien': usage_bien_deduit(f.get('regime_location'), f.get('type_lot'))}, sans_defaut=True)
        except ChoixRefuse as refus:
            for erreur in refus.erreurs:
                flash(erreur, 'danger')
            bien_form = _fusionner_bien_et_formulaire(None, f)
            return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_form, societes=societes,
                                   action='Ajouter', mode_ecran='creation_rapide',
                                   **_contexte_mode_suivi_bien(bien_form, societes))
        f_ecr = {**f.to_dict(flat=True), **choix}
        f_validation = _injecter_adresse_complete_dans_form(f)
        f_validation.update(choix)

        try:
            result_val = valider_bien(f_validation, mode='creation')
            date_acquisition = _date_acquisition_a_enregistrer(f)

            for avert in result_val.get('avertissements', []):
                flash(avert, 'warning')
            refus = refus_indice(choix['regime_location'], f_ecr.get('type_lot'), choix['indice_revision'])
            if refus:
                flash(refus, 'danger')
                bien_form = _fusionner_bien_et_formulaire(None, f)
                return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_form, societes=societes,
                                     action='Ajouter', mode_ecran='creation_rapide',
                                     **_contexte_mode_suivi_bien(bien_form, societes))
            for avert in avertissements_indices(choix['regime_location'], choix['indice_revision'],
                                                type_lot=f_ecr.get('type_lot')):
                flash(avert, 'warning')
        except ValidationError as ve:
            for err in ve.erreurs:
                flash(err, 'danger')
            return _rendre_fiche(
                'biens_form.html', fiche_etat_saisie='refus',
                bien=_fusionner_bien_et_formulaire(None, f),
                societes=societes,
                action='Ajouter',
                mode_ecran='creation_rapide',
                **_contexte_mode_suivi_bien(_fusionner_bien_et_formulaire(None, f), societes),
            )

        _tva_type = (choix['type_activite_lmnp'] or '').strip()

        _taux_tva_val = taux_tva_saisi(f.get('taux_tva'))
        if _taux_tva_val is None:
            flash(MESSAGE_TAUX_SAISI_INVALIDE, 'danger')
            return _rendre_fiche(
                'biens_form.html', fiche_etat_saisie='refus',
                bien=_fusionner_bien_et_formulaire(None, f),
                societes=societes,
                action='Ajouter',
                mode_ecran='creation_rapide',
                **_contexte_mode_suivi_bien(_fusionner_bien_et_formulaire(None, f), societes),
            )
        if _tva_type and _taux_tva_val == 0:
            flash("Le taux de TVA est à 0% — vérifiez la configuration TVA du bien.", 'warning')
        if _tva_type:

            _soc_tva = fetchone("SELECT num_tva, nom_societe FROM societes WHERE id_societe=?",
                                (f.get('id_societe'),))
            if _soc_tva and not (_soc_tva.get('num_tva') or '').strip():
                flash(f"Numéro de TVA non renseigné pour l'entité « {_soc_tva['nom_societe']} » — "
                      f"complétez-le dans la fiche société avant d'émettre des quittances.", 'warning')
        try:

            _nr  = f.get('adresse_numero_rue', '').strip()
            _cpl = f.get('adresse_complement', '').strip()
            _cp  = f.get('adresse_code_postal', '').strip()
            _vl  = f.get('adresse_ville', '').strip()

            adresse_complete_calc = result_val['adresse_complete']
            zt_final, msg_zt, niveau_zt = _calculer_zone_tendue_auto(f_ecr)
            if msg_zt:
                flash(msg_zt, niveau_zt or 'info')

            loyer_reference_majore_cents, msg_loyer_majore = _calculer_loyer_reference_majore(f)
            execute("""INSERT INTO biens
                (id_bien, id_societe, adresse_complete, type_lot, regime_location,
                 surface_m2, loyer_hc_base, charges_base, annee_construction,
                 dpe_classe, nb_pieces, statut_bien, indice_revision,
                 valeur_achat, taxe_fonciere, assurance_annuelle,
                 frais_gestion_pct, interet_emprunt, zone_tendue,
                 loyer_reference, loyer_reference_majore, complement_loyer,
                 justif_complement, nb_pieces_principales,
                 epoque_construction, secteur_geographique,
                 gli_active, gli_assureur, gli_numero_contrat,
                 gli_date_echeance, gli_prime_annuelle,
                 gestion_deleguee, gestionnaire_nom, gestionnaire_siret,
                 gestionnaire_adresse, gestionnaire_telephone, gestionnaire_email,
                 gestionnaire_type_mandat, gestionnaire_date_debut, gestionnaire_date_fin,
                 gestionnaire_commission_pct, gestionnaire_loyer_garanti,
                 gestionnaire_notes,
                 adresse_numero_rue, adresse_complement, adresse_code_postal, adresse_ville,
                 type_activite_lmnp, taux_tva, dispense_locataire_actif,
                 mode_suivi_override, reserve_pilotage, usage_bien, date_acquisition)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,
                        ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (f['id_bien'].strip(), f['id_societe'],
                 adresse_complete_calc, choix['type_lot'],
                 choix['regime_location'],
                 (float(f.get('surface_m2')) if str(f.get('surface_m2', '')).strip() else None),
                 euros_to_cents(f.get('loyer_hc_base')),
                 euros_to_cents(f.get('charges_base')),
                 _safe_int_or_none(f.get('annee_construction')),
                 choix['dpe_classe'], _safe_int_or_none(f.get('nb_pieces')),
                 choix['statut_bien'], choix['indice_revision'],

                 _safe_cents_or_none(f.get('valeur_achat')),
                 _safe_cents_or_none(f.get('taxe_fonciere')),
                 _safe_cents_or_none(f.get('assurance_annuelle')),
                 float(f.get('frais_gestion_pct') or 0),
                 _safe_cents_or_none(f.get('interet_emprunt')),
                 zt_final,
                 euros_to_cents(f.get('loyer_reference')),
                 loyer_reference_majore_cents,
                 euros_to_cents(f.get('complement_loyer')),
                 f.get('justif_complement', ''),
                 _safe_int_or_none(f.get('nb_pieces_principales')),
                 f.get('epoque_construction', ''),
                 f.get('secteur_geographique', ''),
                 1 if f.get('gli_active') else 0,
                 f.get('gli_assureur', ''),
                 f.get('gli_numero_contrat', ''),
                 f.get('gli_date_echeance', ''),
                 _safe_cents_or_none(f.get('gli_prime_annuelle')),

                 1 if f.get('gestion_deleguee') else 0,
                 f.get('gestionnaire_nom', '').strip(),
                 f.get('gestionnaire_siret', '').strip(),
                 f.get('gestionnaire_adresse', ''),
                 f.get('gestionnaire_telephone', ''),
                 f.get('gestionnaire_email', ''),
                 choix['gestionnaire_type_mandat'],
                 f.get('gestionnaire_date_debut', ''),
                 f.get('gestionnaire_date_fin', ''),
                 float(f.get('gestionnaire_commission_pct') or 0),
                 euros_to_cents(f.get('gestionnaire_loyer_garanti')),
                 f.get('gestionnaire_notes', ''),

                 _nr, _cpl, _cp, _vl,

                 _tva_type, _taux_tva_val,
                 1 if f.get('dispense_locataire_actif') else 0,
                 mode_suivi_override,

                 choix['reserve_pilotage'],

                 choix['usage_bien'],
                 date_acquisition))
            ecriture_effectuee = True

            if 'identifiant_fiscal_local' in f:
                from db.champs_quittance import ecrire_identifiant_fiscal_local
                ecrire_identifiant_fiscal_local(f['id_bien'].strip(), f.get('identifiant_fiscal_local'))

            verif = verifier_encadrement_loyer(f['id_bien'].strip())
            if verif and verif['conforme'] is False:
                flash(verif['message'], 'warning')
            if msg_loyer_majore:
                flash(msg_loyer_majore, 'info')

            if carte:
                flash(f"Bien « {f['id_bien']} » ajouté. Dans la carte, choisissez « Ouvrir la fiche bien » pour le compléter.", 'success')
            else:
                flash(f"Bien « {f['id_bien']} » ajouté. Vous pouvez compléter ses informations depuis son dossier.", 'success')
            enregistrer_action('creation', 'bien', f['id_bien'].strip(),
                               f"Bien « {adresse_complete_calc} » créé",
                               ip_source=request.remote_addr)
            return _retour_navigation(
                url_retour_carte('bien', f['id_bien'].strip())
                or url_for('.biens_modifier', id_bien=f['id_bien'].strip()))
        except sqlite3.IntegrityError as e:
            if not ecriture_effectuee:
                flash_db_error(e, "ce bien")
                return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=dict(request.form),
                                       societes=societes, action='Ajouter',
                                       mode_ecran='creation_rapide',
                                       **_contexte_mode_suivi_bien(dict(request.form), societes))
            logging.error('Résultat à vérifier : biens_ajouter', exc_info=True)
            return _resultat_a_verifier_navigation('biens_form:1:', url_for('biens.biens_ajouter'), url_for('biens.biens_liste'))
        except sqlite3.OperationalError as e:
            logging.error('Résultat à vérifier : biens_ajouter', exc_info=True)
            return _resultat_a_verifier_navigation('biens_form:1:', url_for('biens.biens_ajouter'), url_for('biens.biens_liste'))
        except Exception as e:
            logging.error('Résultat à vérifier : biens_ajouter', exc_info=True)
            return _resultat_a_verifier_navigation('biens_form:1:', url_for('biens.biens_ajouter'), url_for('biens.biens_liste'))
    return _rendre_fiche('biens_form.html', bien=None, societes=societes, action='Ajouter',
                           id_societe_preselection=id_societe_preselection,
                           nav_scope=(
                               {'niveau': 'societe',
                                'libelle': societe_preselection.get('nom_societe') or id_societe_preselection}
                               if societe_preselection else None),
                           mode_ecran='creation_rapide',
                           **_contexte_mode_suivi_bien(None, societes))

@bp.route('/biens/<id_bien>/modifier', methods=['GET','POST'])
def biens_modifier(id_bien):
    ecriture_effectuee = False
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    carte = preparer_retour_carte()
    bien     = get_bien(id_bien)
    societes = get_societes()
    if not bien: abort(404)

    def _construire_vous_etes_ici_bien():
        """Documentation retirée de la version publique."""
        try:
            from urllib.parse import quote
            segments = []
            id_societe_bien = bien.get('id_societe') or ''
            societe_bien = _trouver_societe(societes, id_societe_bien)
            nom_societe = (societe_bien.get('nom_societe') if societe_bien else '') or id_societe_bien
            if nom_societe:
                url_societe = None
                try:
                    url_societe = url_for('societes.societes_modifier', id_societe=id_societe_bien)
                except Exception:
                    url_societe = None
                segments.append({'libelle': nom_societe, 'url': url_societe})
            adresse_bien = (bien.get('adresse_complete') or '').strip()
            if adresse_bien:
                segments.append({'libelle': adresse_bien, 'url': None})
            segments.append({'libelle': id_bien, 'url': None})
            if not segments:
                return None
            return {
                'segments': segments,
                'url_carte': (
                    url_for('parametres.cartographie_patrimoine')
                    + '#noeud=bien:' + quote(id_bien, safe='')
                ),
            }
        except Exception:
            return None

    vous_etes_ici = _construire_vous_etes_ici_bien()

    if request.method == 'POST':
        f = request.form
        mode_suivi_override_actuel = _normaliser_mode_suivi_form(
            bien.get('mode_suivi_override') or '',
            autoriser_vide=True,
        )
        if mode_suivi_override_actuel is None:
            mode_suivi_override_actuel = ''
        mode_suivi_override = _normaliser_mode_suivi_form(
            f.get('mode_suivi_override', bien.get('mode_suivi_override') or ''),
            autoriser_vide=True,
        )
        if mode_suivi_override is None:
            flash("Choisissez un suivi valide pour ce bien.", 'danger')
            bien_form = _fusionner_bien_et_formulaire(bien, f)
            return _rendre_fiche(
                'biens_form.html', fiche_etat_saisie='refus',
                bien=bien_form,
                societes=societes,
                action='Modifier',
                gestionnaire_actuel=None,
                gestionnaires_actifs=[],
                syndic_actuel=None,
                syndics_actifs=[],
                vous_etes_ici=vous_etes_ici,
                **_contexte_mode_suivi_bien(bien_form, societes),
            )

        try:
            choix = resoudre_choix(f, LISTES_BIENS, actuel=bien)
        except ChoixRefuse as refus:
            for erreur in refus.erreurs:
                flash(erreur, 'danger')
            bien_form = _fusionner_bien_et_formulaire(bien, f)
            return _rendre_fiche(
                'biens_form.html', fiche_etat_saisie='refus',
                bien=bien_form,
                societes=societes,
                action='Modifier',
                vous_etes_ici=vous_etes_ici,
                **_contexte_mode_suivi_bien(bien_form, societes),
            )
        f_ecr = {**f.to_dict(flat=True), **choix}
        f_validation = _injecter_adresse_complete_dans_form(f)
        f_validation.update(choix)

        try:
            result_val = valider_bien(f_validation, mode='modification')
            date_acquisition = _date_acquisition_a_enregistrer(f, bien)

            for avert in result_val.get('avertissements', []):
                flash(avert, 'warning')

            if ((choix['indice_revision'] or '') != (bien.get('indice_revision') or '')
                    or (choix['regime_location'] or '') != (bien.get('regime_location') or '')
                    or (f_ecr.get('type_lot') or bien.get('type_lot') or '') != (bien.get('type_lot') or '')):
                refus = refus_indice(choix['regime_location'], f_ecr.get('type_lot') or bien.get('type_lot'),
                                     choix['indice_revision'])
                if refus:
                    flash(refus, 'danger')
                    bien_form = _fusionner_bien_et_formulaire(bien, f)
                    return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_form, societes=societes,
                                         action='Modifier', vous_etes_ici=vous_etes_ici,
                                         **_contexte_mode_suivi_bien(bien_form, societes))
                for avert in avertissements_indices(choix['regime_location'], choix['indice_revision'],
                                                    type_lot=f_ecr.get('type_lot') or bien.get('type_lot')):
                    flash(avert, 'warning')
        except ValidationError as ve:
            for err in ve.erreurs:
                flash(err, 'danger')
            return _rendre_fiche(
                'biens_form.html', fiche_etat_saisie='refus',
                bien=_fusionner_bien_et_formulaire(bien, f),
                societes=societes,
                action='Modifier',
                vous_etes_ici=vous_etes_ici,
                **_contexte_mode_suivi_bien(_fusionner_bien_et_formulaire(bien, f), societes),
            )

        champ_rattache = f.get('id_bien_principal') if 'id_bien_principal' in f else None
        rattachement_avant = normaliser_rattachement(bien.get('id_bien_principal'))
        rattachement_apres = rattachement_avant if champ_rattache is None else normaliser_rattachement(champ_rattache)

        if f.get('id_societe') and f['id_societe'] != (bien.get('id_societe') or ''):
            _nb_loc_actifs = fetchone(
                "SELECT COUNT(*) AS cnt FROM locataires "
                "WHERE id_bien_affecte=? AND statut_locataire='Actif' "
                "AND (archive=0 OR archive IS NULL)",
                (id_bien,)
            )
            if _nb_loc_actifs and _nb_loc_actifs['cnt'] > 0:
                flash(
                    "Impossible de changer la société : ce bien a des locataires actifs. "
                    "Enregistrez d'abord la sortie du ou des locataire(s).",
                    'danger'
                )
                bien_refuse = _fusionner_bien_et_formulaire(bien, f) if carte else bien
                return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_refuse, societes=societes, action='Modifier',
                                       gestionnaire_actuel=None, gestionnaires_actifs=[],
                                       syndic_actuel=None, syndics_actifs=[],
                                       vous_etes_ici=vous_etes_ici,
                                       **_contexte_mode_suivi_bien(bien_refuse, societes))
            _nb_flux = fetchone(
                "SELECT COUNT(*) AS cnt FROM flux_financiers ff "
                "JOIN locataires l ON ff.id_locataire = l.id_locataire "
                "WHERE l.id_bien_affecte=?",
                (id_bien,)
            )
            if _nb_flux and _nb_flux['cnt'] > 0:
                flash(
                    "Impossible de changer la société : ce bien a un historique de flux financiers. "
                    "Pour changer de société, archivez ce bien puis créez-en un nouveau "
                    "dans la société cible.",
                    'danger'
                )
                bien_refuse = _fusionner_bien_et_formulaire(bien, f) if carte else bien
                return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_refuse, societes=societes, action='Modifier',
                                       gestionnaire_actuel=None, gestionnaires_actifs=[],
                                       syndic_actuel=None, syndics_actifs=[],
                                       vous_etes_ici=vous_etes_ici,
                                       **_contexte_mode_suivi_bien(bien_refuse, societes))

            with get_db_context() as conn_rattachement:
                refus_societe = refus_changement_societe(conn_rattachement, id_bien, champ_rattache)
            if refus_societe:
                flash(refus_societe, 'danger')
                bien_refuse = _fusionner_bien_et_formulaire(bien, f) if carte else bien
                return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_refuse, societes=societes, action='Modifier',
                                       gestionnaire_actuel=None, gestionnaires_actifs=[],
                                       syndic_actuel=None, syndics_actifs=[],
                                       vous_etes_ici=vous_etes_ici,
                                       **_contexte_mode_suivi_bien(bien_refuse, societes))

        if rattachement_apres != rattachement_avant:
            try:
                with get_db_context() as conn_rattachement:
                    valider_rattachement(conn_rattachement, id_bien, f.get('id_societe') or bien.get('id_societe') or '',
                                         rattachement_apres)
            except RattachementImmeubleInvalide as refus_rattachement:
                flash(str(refus_rattachement), 'danger')
                bien_refuse = _fusionner_bien_et_formulaire(bien, f)
                return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_refuse, societes=societes, action='Modifier',
                                       gestionnaire_actuel=None, gestionnaires_actifs=[],
                                       syndic_actuel=None, syndics_actifs=[],
                                       vous_etes_ici=vous_etes_ici,
                                       **_contexte_mode_suivi_bien(bien_refuse, societes))
        mode_suivi_modifie = mode_suivi_override_actuel != mode_suivi_override
        id_societe_cible = f.get('id_societe') or bien.get('id_societe') or ''
        societe_avant = _trouver_societe(societes, bien.get('id_societe') or '')
        societe_cible = _trouver_societe(societes, id_societe_cible)
        mode_entite_avant = normaliser_mode_suivi(
            societe_avant.get('mode_suivi_defaut') if societe_avant else None
        )
        mode_entite_apres = normaliser_mode_suivi(
            societe_cible.get('mode_suivi_defaut') if societe_cible else None
        )
        mode_effectif_avant = mode_suivi_override_actuel or mode_entite_avant
        mode_effectif_apres = mode_suivi_override or mode_entite_apres
        detail_avant_mode = ''
        detail_apres_mode = ''
        flash_mode_suivi = ''
        if mode_suivi_modifie:
            source_avant = _source_mode_suivi_override(mode_suivi_override_actuel)
            source_apres = _source_mode_suivi_override(mode_suivi_override)
            flash_mode_suivi = f"Ce bien passe de {source_avant} à {source_apres}."
            detail_avant_mode = (
                f"entite_id={id_bien}; mode_suivi_override={mode_suivi_override_actuel or 'heritage'}; "
                f"source={source_avant}; mode_effectif={mode_effectif_avant}"
            )
            detail_apres_mode = (
                f"entite_id={id_bien}; mode_suivi_override={mode_suivi_override or 'heritage'}; "
                f"source={source_apres}; mode_effectif={mode_effectif_apres}; consequence={flash_mode_suivi}"
            )

        _nature_tva_postee = None

        _nature_tva_hors_liste = nature_loyer_tva_hors_liste(id_bien, bien.get('id_societe'))
        if 'tva_nature_loyer' in f and _nature_tva_hors_liste is not None and f['tva_nature_loyer'] == _nature_tva_hors_liste:
            pass
        elif 'tva_nature_loyer' in f:
            try:
                _nature_tva_postee = valider_nature_loyer_tva(f['tva_nature_loyer'])
            except ValueError:
                flash(MSG_REFUS_NATURE, 'danger')
                bien_refuse = _fusionner_bien_et_formulaire(bien, f)
                return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_refuse, societes=societes, action='Modifier',
                                       gestionnaire_actuel=None, gestionnaires_actifs=[],
                                       syndic_actuel=None, syndics_actifs=[],
                                       vous_etes_ici=vous_etes_ici,
                                       **_contexte_mode_suivi_bien(bien_refuse, societes))

        _tva_type = (choix['type_activite_lmnp'] or '').strip()

        _taux_tva_val = taux_tva_saisi(f.get('taux_tva'))
        if _taux_tva_val is None:
            flash(MESSAGE_TAUX_SAISI_INVALIDE, 'danger')
            bien_refuse = _fusionner_bien_et_formulaire(bien, f)
            return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_refuse, societes=societes, action='Modifier',
                                   gestionnaire_actuel=None, gestionnaires_actifs=[],
                                   syndic_actuel=None, syndics_actifs=[],
                                   vous_etes_ici=vous_etes_ici,
                                   **_contexte_mode_suivi_bien(bien_refuse, societes))

        try:
            _nul_conserve(f, bien, 'gestionnaire_commission_pct', 0.0, libelle='Commission (%)', null_accepte=False)
        except SaisieIllisible as refus_commission:
            flash(message_pour_utilisateur(refus_commission), 'danger')
            bien_refuse = _fusionner_bien_et_formulaire(bien, f)
            return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=bien_refuse, societes=societes, action='Modifier',
                                   gestionnaire_actuel=None, gestionnaires_actifs=[],
                                   syndic_actuel=None, syndics_actifs=[],
                                   vous_etes_ici=vous_etes_ici,
                                   **_contexte_mode_suivi_bien(bien_refuse, societes))
        if _tva_type and _taux_tva_val == 0:
            flash("Le taux de TVA est à 0% — vérifiez la configuration TVA du bien.", 'warning')
        if _tva_type:
            _soc_tva_m = fetchone("SELECT num_tva, nom_societe FROM societes WHERE id_societe=?",
                                  (f.get('id_societe'),))
            if _soc_tva_m and not (_soc_tva_m.get('num_tva') or '').strip():
                flash(f"Numéro de TVA non renseigné pour l'entité « {_soc_tva_m['nom_societe']} ».", 'warning')
        try:

            _nr  = f.get('adresse_numero_rue', '').strip()
            _cpl = f.get('adresse_complement', '').strip()
            _cp  = f.get('adresse_code_postal', '').strip()
            _vl  = f.get('adresse_ville', '').strip()

            adresse_complete_calc = result_val['adresse_complete']
            zt_final, msg_zt, niveau_zt = _calculer_zone_tendue_auto(f_ecr)
            if msg_zt:
                flash(msg_zt, niveau_zt or 'info')

            loyer_reference_majore_cents, msg_loyer_majore = _calculer_loyer_reference_majore(f, bien)
            execute("""UPDATE biens SET
                id_societe=?, adresse_complete=?, type_lot=?, regime_location=?,
                surface_m2=?, loyer_hc_base=?, charges_base=?,
                annee_construction=?, dpe_classe=?, nb_pieces=?,
                statut_bien=?, indice_revision=?,
                valeur_achat=?, taxe_fonciere=?, assurance_annuelle=?,
                frais_gestion_pct=?, interet_emprunt=?, zone_tendue=?,
                loyer_reference=?, loyer_reference_majore=?, complement_loyer=?,
                justif_complement=?, nb_pieces_principales=?,
                epoque_construction=?, secteur_geographique=?,
                gli_active=?, gli_assureur=?, gli_numero_contrat=?,
                gli_date_echeance=?, gli_prime_annuelle=?,
                gestion_deleguee=?, gestionnaire_nom=?, gestionnaire_siret=?,
                gestionnaire_adresse=?, gestionnaire_telephone=?, gestionnaire_email=?,
                gestionnaire_type_mandat=?, gestionnaire_date_debut=?, gestionnaire_date_fin=?,
                gestionnaire_commission_pct=?, gestionnaire_loyer_garanti=?,
                gestionnaire_notes=?,
                adresse_numero_rue=?, adresse_complement=?,
                adresse_code_postal=?, adresse_ville=?,
                type_activite_lmnp=?, taux_tva=?,
                dispense_locataire_actif=?, mode_suivi_override=?,
                reserve_pilotage=?, usage_bien=?, date_acquisition=?
                WHERE id_bien=?""",
                (f['id_societe'], adresse_complete_calc,
                 choix['type_lot'], choix['regime_location'],
                 (float(f.get('surface_m2')) if str(f.get('surface_m2', '')).strip() else None),

                 _nul_conserve(f, bien, 'loyer_hc_base', euros_to_cents(f.get('loyer_hc_base'))),
                 _nul_conserve(f, bien, 'charges_base', euros_to_cents(f.get('charges_base'))),
                 _annee_a_enregistrer(f, bien),
                 choix['dpe_classe'], _safe_int_or_none(f.get('nb_pieces')),
                 choix['statut_bien'], choix['indice_revision'],

                 _safe_cents_or_none(f.get('valeur_achat')),
                 _safe_cents_or_none(f.get('taxe_fonciere')),
                 _safe_cents_or_none(f.get('assurance_annuelle')),
                 _nul_conserve(f, bien, 'frais_gestion_pct', float(f.get('frais_gestion_pct') or 0)),
                 _safe_cents_or_none(f.get('interet_emprunt')),
                 zt_final,
                 _nul_conserve(f, bien, 'loyer_reference', euros_to_cents(f.get('loyer_reference'))),

                 (None if (vide_et_inconnu(f.get('loyer_reference_majore'), bien.get('loyer_reference_majore'))
                           and vide_et_inconnu(f.get('loyer_reference'), None))
                  else loyer_reference_majore_cents),
                 _nul_conserve(f, bien, 'complement_loyer', euros_to_cents(f.get('complement_loyer'))),
                 f.get('justif_complement', ''),
                 _safe_int_or_none(f.get('nb_pieces_principales')),
                 _epoque_a_enregistrer(f, bien),
                 f.get('secteur_geographique', ''),
                 1 if f.get('gli_active') else 0,
                 f.get('gli_assureur', ''),
                 f.get('gli_numero_contrat', ''),
                 f.get('gli_date_echeance', ''),
                 _safe_cents_or_none(f.get('gli_prime_annuelle')),

                 1 if f.get('gestion_deleguee') else 0,
                 f.get('gestionnaire_nom', '').strip(),
                 f.get('gestionnaire_siret', '').strip(),
                 f.get('gestionnaire_adresse', ''),
                 f.get('gestionnaire_telephone', ''),
                 f.get('gestionnaire_email', ''),
                 choix['gestionnaire_type_mandat'],
                 f.get('gestionnaire_date_debut', ''),
                 f.get('gestionnaire_date_fin', ''),
                 _nul_conserve(f, bien, 'gestionnaire_commission_pct', float(f.get('gestionnaire_commission_pct') or 0),
                               libelle='Commission (%)', null_accepte=False),
                 _nul_conserve(f, bien, 'gestionnaire_loyer_garanti', euros_to_cents(f.get('gestionnaire_loyer_garanti'))),
                 f.get('gestionnaire_notes', ''),

                 _nr, _cpl, _cp, _vl,

                 _tva_type, _nul_conserve(f, bien, 'taux_tva', _taux_tva_val),
                 1 if f.get('dispense_locataire_actif') else 0,
                 mode_suivi_override,

                 choix['reserve_pilotage'], choix['usage_bien'],
                 date_acquisition,
                 id_bien))
            ecriture_effectuee = True

            if 'identifiant_fiscal_local' in f:
                from db.champs_quittance import ecrire_identifiant_fiscal_local
                ecrire_identifiant_fiscal_local(id_bien, f.get('identifiant_fiscal_local'))

            verif = verifier_encadrement_loyer(id_bien)
            if verif and verif['conforme'] is False:
                flash(verif['message'], 'warning')
            if msg_loyer_majore:
                flash(msg_loyer_majore, 'info')
            flash('Bien mis à jour.', 'success')
            _prevenir_famille_sans_pret(id_bien, choix['statut_bien'])
            from db.dates_sortie import partis_au_logement_corrige
            if any((bien.get(champ) or '') != (valeur or '') for champ, valeur in (
                    ('regime_location', choix['regime_location']), ('type_lot', choix['type_lot']), ('zone_tendue', zt_final))):
                for parti in partis_au_logement_corrige(id_bien):
                    flash(f"{parti['nom']} est parti de ce logement : son solde le compte toujours {parti['garde']}, loyer dû jusqu'au "
                          f"{parti['jour']}. Si vous venez de corriger une erreur de saisie, corrigez aussi son bilan de sortie.", 'warning')
            if mode_suivi_modifie:
                flash(flash_mode_suivi, 'info')
            audit_id = enregistrer_action('modification', 'bien', id_bien,
                                          "Bien modifié",
                                          detail_avant=detail_avant_mode,
                                          detail_apres=detail_apres_mode,
                                          ip_source=request.remote_addr)
            if rattachement_apres != rattachement_avant:
                with get_db_context(commit=True) as conn_rattachement:
                    enregistrer_rattachement(conn_rattachement, id_bien, rattachement_apres)
            if rattachement_apres != rattachement_avant:
                enregistrer_action('modification', 'bien', id_bien,
                                   "Rattachement à l'immeuble modifié : %s → %s" % (
                                       rattachement_avant or 'aucun', rattachement_apres or 'aucun'),
                                   detail_avant=f"entite_id={id_bien}; rattache_a={rattachement_avant or 'aucun'}",
                                   detail_apres=f"entite_id={id_bien}; rattache_a={rattachement_apres or 'aucun'}",
                                   ip_source=request.remote_addr)

            if (bien.get('date_acquisition') or '') != (date_acquisition or ''):

                enregistrer_action('modification', 'bien', id_bien,
                                   "Date d'acquisition du bien modifiée : %s → %s" % (
                                       _date_acquisition_lisible(bien.get('date_acquisition')), _date_acquisition_lisible(date_acquisition)),
                                   detail_avant=f"entite_id={id_bien}; date_acquisition={bien.get('date_acquisition') or 'inconnue'}",
                                   detail_apres=f"entite_id={id_bien}; date_acquisition={date_acquisition or 'inconnue'}",
                                   ip_source=request.remote_addr)

            if _nature_tva_postee is not None:
                apres = get_bien(id_bien)
                if apres and regime_carte_tva(get_societe(apres['id_societe'])) is not None:
                    avant_nature = nature_loyer_tva(id_bien, apres['id_societe']) or ''

                    brute_hors_liste = nature_loyer_tva_hors_liste(id_bien, apres['id_societe'])
                    if _nature_tva_postee != avant_nature or brute_hors_liste is not None:
                        ecrire_nature_loyer_tva(id_bien, apres['id_societe'], _nature_tva_postee)
                        libelle_avant = ("valeur hors liste « %s »" % brute_hors_liste if brute_hors_liste is not None
                                         else LIBELLES_NATURE_LOYER[avant_nature])
                        valeur_avant = brute_hors_liste if brute_hors_liste is not None else (avant_nature or 'à renseigner')
                        enregistrer_action('modification', 'bien', id_bien,
                                           "Loyers du bien pour la TVA : %s → %s" % (
                                               libelle_avant, LIBELLES_NATURE_LOYER[_nature_tva_postee]),
                                           detail_avant=f"entite_id={id_bien}; tva_nature_loyer={valeur_avant}",
                                           detail_apres=f"entite_id={id_bien}; tva_nature_loyer={_nature_tva_postee or 'à renseigner'}",
                                           ip_source=request.remote_addr)
            destination = destination_navigation(
                url_retour_carte() or url_for('.biens_liste'))
            if mode_suivi_modifie and audit_id:
                flasher_retour_mode_suivi(audit_id, next_url=destination)
            return reponse_navigation('succes', destination=destination) or redirect(destination)
        except sqlite3.IntegrityError as e:
            if not ecriture_effectuee:
                from db.emprunts import PREFIXE_BIEN_AVEC_EMPRUNT
                if str(e).startswith(PREFIXE_BIEN_AVEC_EMPRUNT):
                    flash("Impossible de changer la société : " + str(e).removeprefix('Garde base : '), 'danger')
                else:
                    flash_db_error(e, "ce bien")
                return _rendre_fiche('biens_form.html', fiche_etat_saisie='refus', bien=dict(request.form),
                                       societes=societes, action='Modifier',
                                       gestionnaire_actuel=None, gestionnaires_actifs=[],
                                           syndic_actuel=None, syndics_actifs=[],
                                       vous_etes_ici=vous_etes_ici,
                                       **_contexte_mode_suivi_bien(dict(request.form), societes))
            logging.error('Résultat à vérifier : biens_modifier', exc_info=True)
            return _resultat_a_verifier_navigation(f'biens_form:1:{id_bien}', url_for('biens.biens_modifier', id_bien=id_bien), url_for('biens.biens_modifier', id_bien=id_bien))
        except sqlite3.OperationalError as e:
            logging.error('Résultat à vérifier : biens_modifier', exc_info=True)
            return _resultat_a_verifier_navigation(f'biens_form:1:{id_bien}', url_for('biens.biens_modifier', id_bien=id_bien), url_for('biens.biens_modifier', id_bien=id_bien))
        except Exception as e:
            logging.error('Résultat à vérifier : biens_modifier', exc_info=True)
            return _resultat_a_verifier_navigation(f'biens_form:1:{id_bien}', url_for('biens.biens_modifier', id_bien=id_bien), url_for('biens.biens_modifier', id_bien=id_bien))

    ctx_documents = _contexte_documents_niveau3_bien(id_bien)

    gestionnaire_actuel = get_gestionnaire_actuel_du_bien(id_bien)
    gestionnaires_actifs = get_gestionnaires(actifs_seulement=True)

    syndic_actuel = get_syndic_actuel_du_bien(id_bien)
    syndics_actifs = get_syndics(actifs_seulement=True)

    regularisations_bien = get_regularisations_par_bien(id_bien)

    _locataire_actif_bien = fetchone(
        "SELECT id_locataire FROM locataires "
        "WHERE id_bien_affecte=? AND COALESCE(archive,0)=0 AND statut_locataire='Actif' "
        "LIMIT 1",
        (id_bien,)
    )
    bien_anomalie_locataire_actif = (
        (bien.get('statut_bien') or '') == 'Loué' and not _locataire_actif_bien
    )
    url_rattacher_locataire_actif = ''
    if bien_anomalie_locataire_actif:

        _params_guidage_anomalie = {
            'origine': 'saisie-guidee',
            'retour': '/parametres/saisie-guidee',
            'focus_bien': id_bien,
            'action_code': 'rattacher_locataire_actif',
            'q': id_bien,
            'statut': 'Actif',
        }
        if bien.get('id_societe'):
            _params_guidage_anomalie['id_societe'] = bien.get('id_societe')

        try:
            url_rattacher_locataire_actif = url_for(
                'locataires.locataires_liste', **_params_guidage_anomalie)
        except Exception:
            url_rattacher_locataire_actif = ''
    return _rendre_fiche('biens_form.html', bien=bien, societes=societes,
                           action='Modifier',
                           gestionnaire_actuel=gestionnaire_actuel,
                           gestionnaires_actifs=gestionnaires_actifs,
                           syndic_actuel=syndic_actuel,
                           syndics_actifs=syndics_actifs,
                           regularisations_bien=regularisations_bien,
                           bien_anomalie_locataire_actif=bien_anomalie_locataire_actif,
                           url_rattacher_locataire_actif=url_rattacher_locataire_actif,
                           vous_etes_ici=vous_etes_ici,
                           **_contexte_pret_gratuit(bien),
                           **_contexte_mise_en_location(bien),
                           **_contexte_mode_suivi_bien(bien, societes),
                           **ctx_documents)

def _jjmmaaaa(iso):
    """Documentation retirée de la version publique."""
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if re.fullmatch(r'\d{4}-\d{2}-\d{2}', iso or '') else (iso or '')

def _iso_depuis_saisie(texte):
    """Documentation retirée de la version publique."""
    brut = (texte or '').strip()
    m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', brut)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else brut

def _famille_sans_pret(statut_bien, periodes):
    """Documentation retirée de la version publique."""
    return statut_bien == STATUT_BIEN_FAMILLE and pret_couvrant(periodes, date.today()) is None

def _famille_sans_membre(statut_bien, periodes):
    """Documentation retirée de la version publique."""
    en_cours = pret_couvrant(periodes, date.today())
    return (statut_bien == STATUT_BIEN_FAMILLE and en_cours is not None
            and not any(x['lien'] == 'famille' for x in en_cours['personnes']))

def _prets_et_personnes(id_bien):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        periodes = lister_prets_du_bien(conn, id_bien)
        personnes = personnes_des_prets(conn, periodes)
    for p in periodes:
        p['personnes'] = personnes[p['id_pret']]
        p['etat'] = etat_des_personnes(p['personnes'])
    return periodes

def _prevenir_famille_sans_pret(id_bien, statut_bien):
    """Documentation retirée de la version publique."""
    if statut_bien != STATUT_BIEN_FAMILLE:
        return
    periodes = _prets_et_personnes(id_bien)
    if _famille_sans_pret(statut_bien, periodes):
        flash("Ce bien est occupé par un membre de la famille, mais aucun prêt gratuit n'est déclaré à ce jour : ses charges "
              "pourraient être déduites à tort. Ouvrez sa fiche, carte « Occupation gratuite », pour le déclarer.", 'warning')
    elif _famille_sans_membre(statut_bien, periodes):
        flash("Aucune personne de ce prêt n'est notée « Membre de la famille ». Précisez le lien dans la carte « Occupation "
              "gratuite ».", 'warning')

def _contexte_pret_gratuit(bien):
    """Documentation retirée de la version publique."""
    id_bien = bien['id_bien']
    periodes = _prets_et_personnes(id_bien)
    for p in periodes:
        p['debut_aff'] = _jjmmaaaa(p['date_debut'])
        p['fin_aff'] = _jjmmaaaa(p['date_fin'])
    refus = session.pop('pret_gratuit_refus', None)
    if refus and refus.get('id_bien') != id_bien:
        refus = None
    associes = [a for a in get_associes(bien.get('id_societe')) if a.get('nom_complet')] if bien.get('id_societe') else []

    logements = [b for b in get_biens(bien['id_societe']) if b['id_bien'] != id_bien and usage_est_logement(b.get('usage_bien'))
                 ] if bien.get('id_societe') else []
    return {'prets_gratuits': periodes, 'associes_pret': associes, 'pret_refus': refus, 'logements_pret': logements,
            'conflits_bail': conflits_du_bien(id_bien),
            'famille_sans_pret': _famille_sans_pret(bien.get('statut_bien'), periodes),
            'famille_sans_membre': _famille_sans_membre(bien.get('statut_bien'), periodes)}

ISSUE_DEPENDANCE_USAGE = (" S'il s'agit d'un garage, d'une cave ou d'un parking, passez son usage à « parking » (Parking / box) "
                          "sur la fiche du bien, puis déclarez le lien.")

def _coche(valeurs):
    """Documentation retirée de la version publique."""
    return 1 if valeurs and valeurs[-1].strip() in ('1', 'on') else 0

def _retour_fiche_pret(id_bien, ancre=''):
    vue = (request.form.get('vue_fiche') or '').strip()
    return _retour_sous_etape_navigation('biens.biens_modifier', id_bien=id_bien, **({'vue_fiche': vue} if vue else {}),
                                         **({'_anchor': ancre} if ancre else {}))

def _personnes_saisies(f):
    """Documentation retirée de la version publique."""
    noms, liens, associes = f.getlist('occupant'), f.getlist('lien'), f.getlist('id_associe')
    lignes = []
    for i in range(max(len(noms), len(liens), len(associes))):
        nom = noms[i].strip() if i < len(noms) else ''
        id_associe = associes[i].strip() if i < len(associes) else ''
        lien = (liens[i].strip() if i < len(liens) else '') if 'lien' in f else None
        if nom or id_associe or lien:
            lignes.append({'nom': nom, 'lien': lien, 'id_associe': id_associe})
    return lignes

def _geste_sur_les_personnes(id_bien, id_pret, geste, libelle):
    """Documentation retirée de la version publique."""
    if not get_bien(id_bien):
        abort(404)
    with get_db_context() as conn:
        periode = next((p for p in lister_prets_du_bien(conn, id_bien) if p['id_pret'] == id_pret), None)
    if periode is None:
        flash("Cette période n'existe pas sur ce bien (ou elle est déjà retirée).", 'danger')
        return _retour_fiche_pret(id_bien)
    ecart = ecart_avant_geste(id_bien, periode['date_debut'], periode['date_fin'])
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            avant = texte_des_personnes(personnes_du_pret(conn, periode))
            geste(conn)
            apres = texte_des_personnes(personnes_du_pret(conn, periode))
    except PretInvalide as erreur:
        flash(message_pour_utilisateur(erreur), 'danger')
        return _retour_fiche_pret(id_bien)
    enregistrer_action('modification', 'bien', id_bien, f"Prêt gratuit {_jjmmaaaa(periode['date_debut'])} : {libelle}",
                       detail_avant=f"entite_id={id_bien}; personnes={avant}",
                       detail_apres=f"entite_id={id_bien}; personnes={apres}")
    flash(f"Prêt gratuit : {libelle}.", 'success')
    _prevenir_annee_deposee(ecart)
    return _retour_fiche_pret(id_bien)

@bp.route('/biens/<id_bien>/pret-gratuit/<int:id_pret>/personnes/ajouter', methods=['POST'])
def bien_pret_gratuit_personne_ajouter(id_bien, id_pret):
    f = request.form
    saisie = {'nom': f.get('occupant', ''), 'lien': f.get('lien', ''), 'id_associe': f.get('id_associe', '')}
    return _geste_sur_les_personnes(id_bien, id_pret, lambda conn: ajouter_personne(
        conn, id_bien, id_pret, saisie, f.get('etat', '')), 'personne ajoutée')

@bp.route('/biens/<id_bien>/pret-gratuit/<int:id_pret>/personnes/retirer', methods=['POST'])
def bien_pret_gratuit_personne_retirer(id_bien, id_pret):
    f = request.form
    return _geste_sur_les_personnes(id_bien, id_pret, lambda conn: retirer_personne(
        conn, id_bien, id_pret, f.get('id_occupant', ''), f.get('etat', '')), 'personne retirée')

@bp.route('/biens/<id_bien>/pret-gratuit/<int:id_pret>/personnes/lien', methods=['POST'])
def bien_pret_gratuit_personne_lien(id_bien, id_pret):
    f = request.form
    return _geste_sur_les_personnes(id_bien, id_pret, lambda conn: preciser_lien(
        conn, id_bien, id_pret, f.get('id_occupant', ''), f.get('lien', ''), f.get('etat', '')), 'lien précisé')

@bp.route('/biens/<id_bien>/pret-gratuit', methods=['POST'])
def bien_pret_gratuit_ajouter(id_bien):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    f = request.form
    debut, fin = _iso_depuis_saisie(f.get('date_debut')), _iso_depuis_saisie(f.get('date_fin'))
    personnes = _personnes_saisies(f)
    id_logement = (f.get('id_bien_logement') or '').strip()
    a_confirmer = _coche(f.getlist('dates_a_confirmer'))
    ecart = ecart_avant_geste(id_bien, debut, fin)
    try:
        with get_db_context(commit=True) as conn:
            id_pret = enregistrer_pret_avec_personnes(conn, id_bien, debut, fin, personnes,
                                                      id_bien_logement=id_logement or None, dates_a_confirmer=a_confirmer)
            noms = texte_des_personnes(personnes_du_pret(conn, {'id_pret': id_pret, 'occupant': '', 'id_associe': None}))
    except PretInvalide as erreur:
        message = str(erreur)
        if message == MESSAGE_LOGEMENT_PAS_DEPENDANCE:
            message += ISSUE_DEPENDANCE_USAGE
        session['pret_gratuit_refus'] = {'id_bien': id_bien, 'message': message, 'date_debut': debut,
                                         'date_fin': fin, 'personnes': personnes,
                                         'id_bien_logement': id_logement, 'dates_a_confirmer': a_confirmer}
        return _retour_fiche_pret(id_bien)
    enregistrer_action('creation', 'bien', id_bien, f"Prêt gratuit déclaré : {noms}, depuis le {_jjmmaaaa(debut)}")
    flash('Prêt gratuit déclaré.', 'success')
    _prevenir_annee_deposee(ecart)
    _prevenir_pret_et_bail(id_bien)
    return _retour_fiche_pret(id_bien)

def _prevenir_pret_et_bail(id_bien):
    """Documentation retirée de la version publique."""
    for conflit in conflits_du_bien(id_bien):
        flash(conflit['message'], 'warning')

@bp.route('/biens/<id_bien>/pret-gratuit/<int:id_pret>/fin', methods=['POST'])
def bien_pret_gratuit_fin(id_bien, id_pret):
    """Documentation retirée de la version publique."""
    if not get_bien(id_bien):
        abort(404)
    with get_db_context() as conn:
        periode = next((p for p in lister_prets_du_bien(conn, id_bien) if p['id_pret'] == id_pret), None)
    if periode is None:
        flash("Cette période n'existe pas sur ce bien (ou elle est déjà retirée).", 'danger')
        return _retour_fiche_pret(id_bien)
    fin = _iso_depuis_saisie(request.form.get('date_fin'))

    plus_tardive = max(periode['date_fin'], fin) if periode['date_fin'] and fin else ''
    ecart = ecart_avant_geste(id_bien, periode['date_debut'], plus_tardive)
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            _bien, ancienne, nouvelle = changer_fin_pret(conn, id_pret, fin, request.form.get('etat', ''))
    except PretInvalide as erreur:
        flash(message_pour_utilisateur(erreur), 'danger')
        return _retour_fiche_pret(id_bien)
    enregistrer_action('modification', 'bien', id_bien,
                       f"Prêt gratuit {_jjmmaaaa(periode['date_debut'])} : fin modifiée",
                       detail_avant=f"entite_id={id_bien}; date_fin={ancienne or 'en cours'}",
                       detail_apres=f"entite_id={id_bien}; date_fin={nouvelle or 'en cours'}")
    flash('Fin du prêt gratuit enregistrée.', 'success')
    _prevenir_annee_deposee(ecart)
    _prevenir_pret_et_bail(id_bien)
    return _retour_fiche_pret(id_bien)

def _bien_a_mise_en_location(bien):
    """Documentation retirée de la version publique."""
    societe = _trouver_societe(get_societes(), bien.get('id_societe')) if bien.get('id_societe') else None
    return (societe is not None and regime_lu_par_la_synthese(societe) == 'IR'
            and est_logement_candidat(bien.get('usage_bien'), bien.get('type_lot')))

def _contexte_mise_en_location(bien):
    """Documentation retirée de la version publique."""
    if not _bien_a_mise_en_location(bien):
        return {'mise_en_location': None}
    with get_db_context() as conn:
        etat = etat_mise_en_location(conn, [bien['id_bien']]).get(bien['id_bien'])
        plancher = libelle_plancher(conn)
    if etat is None:
        return {'mise_en_location': None}
    if etat['premiere']:
        premiere = f"{jjmmaaaa(etat['premiere'])} ({LIBELLE_SOURCE[etat['source']]})"
    elif etat['historique_complet']:
        premiere = 'aucune dans le logiciel'
    else:
        premiere = f'historique antérieur au {plancher} : non vérifié'
    return {'mise_en_location': {'premiere': premiere, 'destine': etat['destine_depuis']}}

@bp.route('/biens/<id_bien>/destine-location', methods=['POST'])
def bien_destine_location(id_bien):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    if not _bien_a_mise_en_location(bien):

        flash("Cette date ne s'applique qu'à un logement d'une société au régime réel (déclaration 2072) : "
              "rien n'a été enregistré.", 'danger')
        return _retour_fiche_pret(id_bien, 'mise-en-location')
    try:
        iso = lire_destine_du_formulaire(request.form.get('destine_location_depuis'))
    except DateInvalide as erreur:
        flash(str(erreur), 'danger')
        return _retour_fiche_pret(id_bien, 'mise-en-location')
    avant = (bien.get('destine_location_depuis') or '').strip()
    if iso != (bien.get('destine_location_depuis') or ''):
        with get_db_context(commit=True) as conn:
            enregistrer_destine_location(conn, id_bien, iso)
        enregistrer_action('modification', 'bien', id_bien,
                           (f"Destiné à la location depuis le {jjmmaaaa(iso)} (déclaré par le bailleur)" if iso
                            else "Destiné à la location : date retirée (déclaré par le bailleur)"),
                           detail_avant=f"entite_id={id_bien}; destine_location_depuis={avant or 'vide'}",
                           detail_apres=f"entite_id={id_bien}; destine_location_depuis={iso or 'vide'}")
        flash('Date enregistrée.' if iso else 'Date retirée.', 'success')
    return _retour_fiche_pret(id_bien, 'mise-en-location')

def _prevenir_annee_deposee(ecart):
    """Documentation retirée de la version publique."""
    for message in ecart_apres_geste(ecart):
        flash(message, 'warning')

@bp.route('/biens/<id_bien>/pret-gratuit/<int:id_pret>/retirer', methods=['POST'])
def bien_pret_gratuit_retirer(id_bien, id_pret):
    """Documentation retirée de la version publique."""
    if not get_bien(id_bien):
        abort(404)
    with get_db_context() as conn:
        periode = next((p for p in lister_prets_du_bien(conn, id_bien) if p['id_pret'] == id_pret), None)
    ecart = ecart_avant_geste(id_bien, periode['date_debut'], periode['date_fin']) if periode else None
    retiree = False
    try:
        with get_db_context(commit=True) as conn:
            if retirer_pret_du_bien(conn, id_bien, id_pret):
                flash('Prêt gratuit retiré.', 'success')
                retiree = True
            else:
                flash("Cette période n'existe pas sur ce bien (ou elle est déjà retirée).", 'danger')
    except PretInvalide as erreur:
        flash(str(erreur), 'danger')
    if retiree and ecart:
        _prevenir_annee_deposee(ecart)
    return _retour_fiche_pret(id_bien)

@bp.route('/biens/<id_bien>/pret-gratuit/<int:id_pret>/dates', methods=['POST'])
def bien_pret_gratuit_dates(id_bien, id_pret):
    """Documentation retirée de la version publique."""
    if not get_bien(id_bien):
        abort(404)
    f = request.form
    geste, etat = (f.get('geste') or '').strip(), (f.get('etat') or '').strip()
    if geste not in ('confirmer', 'a_confirmer') or etat not in ('0', '1'):
        flash("Ce geste n'est pas reconnu : rechargez la fiche du bien et recommencez.", 'danger')
        return _retour_fiche_pret(id_bien)
    with get_db_context() as conn:
        periode = next((p for p in lister_prets_du_bien(conn, id_bien) if p['id_pret'] == id_pret), None)
    if periode is None:
        flash("Cette période n'existe pas sur ce bien (ou elle est déjà retirée).", 'danger')
        return _retour_fiche_pret(id_bien)
    valeur = 0 if geste == 'confirmer' else 1
    ecart = ecart_avant_geste(id_bien, periode['date_debut'], periode['date_fin'])
    try:
        with get_db_context(commit=True) as conn:
            basculer_dates_a_confirmer(conn, id_pret, valeur, int(etat))
    except PretInvalide as erreur:
        flash(str(erreur), 'danger')
        return _retour_fiche_pret(id_bien)
    enregistrer_action('modification', 'bien', id_bien,
                       f"Prêt gratuit {_jjmmaaaa(periode['date_debut'])} : dates "
                       f"{'à confirmer' if valeur else 'confirmées'}")
    flash('Dates du prêt gratuit marquées à confirmer.' if valeur else 'Dates du prêt gratuit confirmées.', 'success')
    _prevenir_annee_deposee(ecart)
    return _retour_fiche_pret(id_bien)

def retirer_pret_du_bien(conn, id_bien, id_pret):
    """Documentation retirée de la version publique."""
    if id_pret not in {p['id_pret'] for p in lister_prets_du_bien(conn, id_bien)}:
        return False
    retirer_pret(conn, id_pret)
    return True

@bp.route('/biens/<id_bien>/supprimer', methods=['POST'])
def biens_supprimer(id_bien):

    nb_actifs = compter_locataires_actifs_bien(id_bien)
    if nb_actifs > 0:
        bien = get_bien(id_bien)
        nom = bien['adresse_complete'] if bien else id_bien
        flash(f"Impossible d'archiver le bien « {nom} » : "
              f"{nb_actifs} locataire(s) actif(s) rattaché(s). "
              f"Veuillez d'abord enregistrer la sortie de tous les locataires.", 'danger')
        if est_carte_interne():
            return refus_carte_interne(
                f'biens_liste:1::{id_bien}',
                url_for('biens.biens_supprimer', id_bien=id_bien),
                'Archivage refusé : ce bien possède encore des locataires actifs.')
        return redirect(url_for('.biens_liste'))
    succes, message = archiver_bien(id_bien)
    flash(message, 'success' if succes else 'danger')
    if not succes and est_carte_interne():
        return refus_carte_interne(
            f'biens_liste:1::{id_bien}',
            url_for('biens.biens_supprimer', id_bien=id_bien), message)
    return redirect(url_for('.biens_liste'))

@bp.route('/biens/<id_bien>/historique')
def bien_historique(id_bien):
    bien = get_bien(id_bien)
    if not bien: abort(404)
    historique = get_historique_bien(id_bien)
    return _rendre_fiche('bien_historique.html', bien=bien, historique=historique)

@bp.route('/biens/<id_bien>/timeline')
def bien_timeline(id_bien):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    try:
        from db.timeline import get_timeline_bien
        evenements = get_timeline_bien(id_bien) or []
    except Exception as exc:  # noqa: BLE001
        logging.warning("bien_timeline(%s): %s", id_bien, exc)
        evenements = []
    return _rendre_fiche('biens_timeline.html', bien=bien, evenements=evenements)

@bp.route('/biens/<id_bien>/checklist-documents')
def bien_checklist_documents(id_bien):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        abort(404)

    from services.checklist_documents import construire_checklist_bien
    checklist = construire_checklist_bien(id_bien)

    if request.args.get('export') == 'csv':
        import csv
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=';')
        writer.writerow([
            'Bien', 'Usage', 'Date évaluation',
            'Obligation', 'Type technique', 'Statut', 'Statut preuve',
            'Raison preuve', 'Document principal', 'Date expiration', 'Jours restants',
        ])
        adresse = (checklist.get('bien') or {}).get('adresse_complete', '')
        usage_lib = checklist.get('usage_bien_libelle', '')
        date_eval = checklist.get('date_evaluation', '')
        for o in checklist['obligations_actives']:
            doc = o.get('document_principal') or {}
            writer.writerow([
                adresse, usage_lib, date_eval,
                o['label'], o['type_technique'], o['libelle_statut'],
                o.get('libelle_statut_preuve', ''),
                o.get('raison_preuve', ''),
                doc.get('nom_affiche') or doc.get('nom_fichier') or '',
                doc.get('date_expiration') or '',
                o.get('jours_restants') if o.get('jours_restants') is not None else '',
            ])
        for na in checklist['non_applicables']:
            writer.writerow([
                adresse, usage_lib, date_eval,
                na['label'], na['type_technique'], 'Non applicable',
                na.get('libelle_statut_preuve', 'Non evaluable'),
                na.get('raison_non_applicable', ''),
                '', '', '',
            ])
        contenu = buffer.getvalue()

        return send_file(
            io.BytesIO(b'\xef\xbb\xbf' + contenu.encode('utf-8')),
            mimetype='text/csv; charset=utf-8',
            as_attachment=True,
            download_name=f'checklist_documents_{id_bien}.csv',
        )

    return _rendre_fiche(
        'bien_checklist_documents.html',
        bien=bien,
        checklist=checklist,
    )

@bp.route('/biens/<id_bien>/reprise-direct')
def bien_reprise_direct(id_bien):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        abort(404)

    from services.checklist_documents import construire_checklist_reprise_direct_bien
    checklist = construire_checklist_reprise_direct_bien(id_bien)
    return _rendre_fiche(
        'bien_reprise_direct.html',
        bien=bien,
        checklist=checklist,
    )

@bp.route('/biens/<id_bien>/exporter_dossier')
def bien_exporter_dossier(id_bien):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    try:
        from services.export_dossier import generer_export_dossier_bien
        zip_bytes, nom_archive = generer_export_dossier_bien(id_bien)
    except ValueError:
        abort(404)
    except ImportError as exc:
        logging.error("bien_exporter_dossier(%s) — moteur PDF indisponible : %s", id_bien, exc)
        flash("Moteur PDF indisponible. Contactez l'administrateur.", 'danger')
        return redirect(url_for('biens.biens_modifier', id_bien=id_bien))
    except Exception as exc:  # noqa: BLE001
        logging.error("bien_exporter_dossier(%s): %s", id_bien, exc, exc_info=True)
        flash("Erreur lors de la génération du dossier. Voir les logs.", 'danger')
        return redirect(url_for('biens.biens_modifier', id_bien=id_bien))

    return send_file(
        io.BytesIO(zip_bytes),
        mimetype='application/zip',
        as_attachment=True,
        download_name=nom_archive,
    )

def _aujourdhui():
    """Documentation retirée de la version publique."""
    return date.today()

def _exercice_du_jour_a_l_is(bien, jour):
    """Documentation retirée de la version publique."""
    from db.fiscal.exercice import bornes_exercice
    from db.fiscal_preparation import regime_effectif
    id_societe = (bien['id_societe'] if 'id_societe' in bien.keys() else None) if bien else None
    if not id_societe:
        return None
    societe = fetchone("SELECT * FROM societes WHERE id_societe = ?", (id_societe,))
    if societe is None or regime_effectif(societe) != '2065-IS':
        return None
    iso = jour.isoformat()
    with get_db_context() as conn:

        for annee in (jour.year, jour.year + 1):
            exercice = bornes_exercice(conn, id_societe, annee)
            if exercice['debut'] <= iso <= exercice['fin']:
                return exercice
    return None

@bp.route('/biens/<id_bien>/amortissement')
def bien_amortissement(id_bien):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        abort(404)

    jour = _aujourdhui()
    annee_courante = jour.year
    exercice_bien = _exercice_du_jour_a_l_is(bien, jour)

    apercu_initialisation = preparer_initialisation_amortissements(id_bien)

    tableau        = generer_tableau_amortissement(id_bien)
    nb_annees      = len(tableau['lignes']) if tableau else 0
    if exercice_bien:
        amort_annee = calculer_amortissements(id_bien, annee_courante, bornes=(exercice_bien['debut'], exercice_bien['fin']))
        periode_dotation = "l'" + exercice_bien['libelle'][:1].lower() + exercice_bien['libelle'][1:]
    else:
        amort_annee = calculer_amortissements(id_bien, annee_courante)
        periode_dotation = None

    return _rendre_fiche(
        'bien_amortissement.html',
        bien=bien,
        tableau=tableau,
        amort_annee=amort_annee,
        annee_courante=annee_courante,
        periode_dotation=periode_dotation,
        apercu_initialisation=apercu_initialisation,
        nb_annees=nb_annees,
    )

@bp.route('/biens/<id_bien>/amortissement/init', methods=['POST'])
def bien_amortissement_init(id_bien):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    result = initialiser_amortissements_bien(id_bien)
    flash(result['message'], result['categorie'])
    return _retour_sous_etape_navigation(
        'biens.bien_amortissement', id_bien=id_bien)

@bp.route('/biens/<id_bien>/amortissement/<id_amort>/supprimer-ancienne', methods=['POST'])
def bien_amortissement_supprimer_ancienne(id_bien, id_amort):
    """Documentation retirée de la version publique."""
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    result = supprimer_ancienne_ligne_travaux(id_bien, id_amort)
    flash(result['message'], result['categorie'])
    return _retour_sous_etape_navigation(
        'biens.bien_amortissement', id_bien=id_bien)

@bp.route('/biens/<id_bien>/photos')
def bien_photos(id_bien):
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    categorie = request.args.get('categorie', '')
    photos = get_photos_bien(id_bien, categorie if categorie else None)
    categorie_ajout = request.args.get('categorie_ajout', '')
    return _rendre_fiche('bien_photos.html', bien=bien, photos=photos,
                           categories=CATEGORIES_PHOTOS_BIEN,
                           categorie_ajout=categorie_ajout if categorie_ajout in CATEGORIES_PHOTOS_BIEN else '',
                           formats=EXTENSIONS_PHOTOS_BIEN, formats_libelle=LIBELLE_FORMATS_PHOTOS,
                           filtre_categorie=categorie)

@bp.route('/biens/<id_bien>/photos/upload', methods=['POST'])
def bien_photos_upload(id_bien):
    bien = get_bien(id_bien)
    if not bien:
        abort(404)

    try:
        dossier = chemin_document_confine(id_bien, racine=UPLOAD_DIR_PHOTOS)
    except ValueError:
        abort(404)
    fichiers = [f for f in request.files.getlist('photos') if f and f.filename]
    categorie = request.form.get('categorie', 'Général')
    legende = request.form.get('legende', '')
    date_prise = request.form.get('date_prise', '')
    nb = 0
    refuses = []
    for f in fichiers:
        ext = f.filename.rsplit('.', 1)[-1].lower() if '.' in f.filename else ''
        if ext not in EXTENSIONS_PHOTOS_BIEN:
            refuses.append(f.filename)
            continue
        nom_securise = secure_filename(f.filename)
        ts = int(time.time())
        nom_final = f"{ts}_{nom_securise}"
        os.makedirs(dossier, exist_ok=True)
        chemin = chemin_document_confine(
            os.path.join(id_bien, nom_final), racine=UPLOAD_DIR_PHOTOS)
        f.save(chemin)
        ajouter_photo_bien(
            id_bien=id_bien,
            nom_fichier=nom_securise,
            chemin_fichier=chemin,
            legende=legende,
            categorie=categorie,
            date_prise=date_prise,
        )
        nb += 1
    if not fichiers:
        flash("Choisissez d'abord une photo.", 'warning')
    if nb:
        flash(f"{nb} photo{'s' if nb > 1 else ''} ajoutée{'s' if nb > 1 else ''}.", 'success')
    if refuses:
        noms = ', '.join(refuses[:3]) + (f' et {len(refuses) - 3} autre(s)' if len(refuses) > 3 else '')
        sujet = 'Photos non ajoutées' if len(refuses) > 1 else 'Photo non ajoutée'
        flash(f'{sujet} : {noms}. Formats acceptés : {LIBELLE_FORMATS_PHOTOS}.', 'warning')

    a_refaire = {'categorie_ajout': categorie} if refuses or not fichiers else {}
    return _retour_sous_etape_navigation('biens.bien_photos', id_bien=id_bien, **a_refaire)

def _fichier_de_la_photo(photo):
    """Documentation retirée de la version publique."""
    try:
        chemin = chemin_document_confine(
            photo['chemin_fichier'], racine=UPLOAD_DIR_PHOTOS, autoriser_absolu=True)
    except ValueError:
        return None
    return chemin if os.path.exists(chemin) else None

@bp.route('/biens/photo/<int:id_photo>')
def bien_photo_afficher(id_photo):
    from flask import send_file as _send_file
    photo = get_photo_bien(id_photo)
    chemin = _fichier_de_la_photo(photo) if photo else None
    if not chemin:
        abort(404)
    return _send_file(chemin, download_name=photo['nom_fichier'])

@bp.app_template_global('url_miniature')
def url_miniature(photo):
    """Documentation retirée de la version publique."""
    chemin = _fichier_de_la_photo(photo)
    return url_for('biens.bien_photo_miniature', id_photo=photo['id_photo'], v=version_photo(chemin) if chemin else None)

@bp.route('/biens/photo/<int:id_photo>/miniature')
def bien_photo_miniature(id_photo):
    from flask import send_file as _send_file
    photo = get_photo_bien(id_photo)
    chemin = _fichier_de_la_photo(photo) if photo else None
    if not chemin:
        abort(404)
    copie = None if photo['archive'] else miniature(chemin, UPLOAD_DIR_PHOTOS)
    durable = request.args.get('v') == version_photo(chemin)
    reponse = _send_file(copie or chemin, download_name=photo['nom_fichier'] + ('.jpg' if copie else ''),
                         max_age=31536000 if durable else None)
    if durable:
        reponse.cache_control.public = False
        reponse.cache_control.private = True
        reponse.cache_control.immutable = True
    return reponse

@bp.route('/biens/photo/<int:id_photo>/supprimer', methods=['POST'])
def bien_photo_supprimer(id_photo):
    photo = get_photo_bien(id_photo)
    if not photo:
        abort(404)
    supprimer_photo_bien(id_photo)
    if _fichier_de_la_photo(photo):
        effacer_miniature(_fichier_de_la_photo(photo), UPLOAD_DIR_PHOTOS)
    flash('Photo supprimée.', 'success')
    return _retour_sous_etape_navigation(
        'biens.bien_photos', id_bien=photo['id_bien'])

@bp.route('/biens/photo/<int:id_photo>/modifier', methods=['POST'])
def bien_photo_modifier(id_photo):
    photo = get_photo_bien(id_photo)
    if not photo:
        abort(404)
    legende = request.form.get('legende', '')
    categorie = request.form.get('categorie', photo['categorie'])
    date_prise = request.form.get('date_prise', photo['date_prise'])
    modifier_photo_bien(id_photo, legende, categorie, date_prise)
    flash('Photo mise à jour.', 'success')
    return _retour_sous_etape_navigation(
        'biens.bien_photos', id_bien=photo['id_bien'])

@bp.route('/biens/<id_bien>/entretien')
def bien_entretien(id_bien):
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    entretiens = get_entretiens_bien(id_bien)
    today = date.today().isoformat()
    return _rendre_fiche('bien_entretien.html', bien=bien,
                           entretiens=entretiens,
                           types=TYPES_ENTRETIEN, today=today)

@bp.route('/biens/<id_bien>/entretien/ajouter', methods=['POST'])
def bien_entretien_ajouter(id_bien):
    f = request.form
    ajouter_entretien_bien(
        id_bien=id_bien,
        type_entretien=f.get('type_entretien', ''),
        periodicite_mois=safe_int(f.get('periodicite_mois', 12)),
        date_derniere=f.get('date_derniere', ''),
        prestataire=f.get('prestataire', ''),
        cout_estime=euros_to_cents(f.get('cout_estime', 0)),
        responsable=f.get('responsable', 'Propriétaire'),
        notes=f.get('notes', ''),
    )
    flash('Entretien ajouté au carnet.', 'success')
    return _retour_sous_etape_navigation(
        'biens.bien_entretien', id_bien=id_bien)

@bp.route('/biens/entretien/<int:id_entretien>/fait', methods=['POST'])
def bien_entretien_fait(id_entretien):
    date_fait = request.form.get('date_fait', '')
    marquer_entretien_fait(id_entretien, date_fait)
    ent = get_entretien(id_entretien)
    flash('Entretien marqué comme réalisé. Prochaine échéance mise à jour.', 'success')
    if ent:
        return _retour_sous_etape_navigation(
            'biens.bien_entretien', id_bien=ent['id_bien'])
    return _retour_sous_etape_navigation('biens.biens_liste')

@bp.route('/biens/entretien/<int:id_entretien>/supprimer', methods=['POST'])
def bien_entretien_supprimer(id_entretien):
    ent = get_entretien(id_entretien)
    supprimer_entretien_bien(id_entretien)
    flash('Entretien supprimé.', 'success')
    if ent:
        return _retour_sous_etape_navigation(
            'biens.bien_entretien', id_bien=ent['id_bien'])
    return _retour_sous_etape_navigation('biens.biens_liste')

