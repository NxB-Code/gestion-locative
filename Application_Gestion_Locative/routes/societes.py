"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory
from werkzeug.routing import BuildError

from services.carte_interne import est_carte_interne, refus_carte_interne

from database import (
    get_societes, get_societe, get_biens, execute,
    enregistrer_action, archiver_societe,
    get_associes, get_associe, upsert_associe, supprimer_associe,
    calculer_repartition_resultat, verifier_coherence_societe,
    get_documents,
    get_documents_manquants_societes,
    MODE_SUIVI_DEFAUT, MODES_SUIVI, normaliser_mode_suivi,
    impact_mode_suivi, impacts_mode_suivi,
    verifier_dependances_societe,

    get_reliquat_39c_initial, save_reliquat_39c_initial,
    supprimer_reliquat_39c_initial,
)
from db.core import get_db_context
from db import registre_cpt
from db.rattachement_referentiel import (
    CLE_AUCUN, MOTIF_DISCORDANT, PARAMETRE as CHAMP_CALENDRIER, ecrire_reglage,
    rattachement_de_la_societe, reglage_saisi, societe_portant_deja, valeurs_admises,
)

from db.fiscal.associes import EnregistrementAssocieRefuse
from db.fiscal.deficits_is import (
    ANNEE_REFERENCE_MINIMALE, enregistrer_deficits_is_initial, exercice_est_clos, exercices_clos_proposes,
    lire_deficits_is_initial, resume_saisie, supprimer_deficits_is_initial,
)
from routes._patrimoine_contextuel import resultat_a_verifier
from helpers import (
    paginer, safe_int, safe_float, save_uploaded_file, allowed_file, euros_to_cents, euros_to_cents_ou_none,
)
from validators import valider_date_cloture_exercice, identifiant_valide, MSG_IDENTIFIANT_SOCIETE_INVALIDE
from validators import lire_identifiant_societe
from db.choix_formulaire import (
    ChoixRefuse, resoudre_choix, construire_choix, LISTES_SOCIETES, DEFAUTS_CREATION_SOCIETES, vide_et_inconnu,
    OBLIGATOIRES_CREATION_SOCIETES, SaisieIllisible, entier_saisi, nul_conserve,
)
import os, re, logging, sqlite3
from datetime import date, datetime, timedelta
from helpers_flash import flash_db_error
from services.refus_metier import message_pour_utilisateur
from services.mode_suivi_retour import flasher_retour_mode_suivi
from services.navigation_unifiee import destination_navigation, reponse_navigation

bp = Blueprint('societes', __name__)

MESSAGE_OUVERTURE_COMPTABILITE_ECHOUEE = registre_cpt.MESSAGE_OUVERTURE_COMPTABILITE_ECHOUEE

class _OuvertureComptabiliteEchouee(Exception):
    """Documentation retirée de la version publique."""

def _ouvrir_comptabilite_societe(conn, id_societe, regime, forme_juridique):
    """Documentation retirée de la version publique."""
    try:
        registre_cpt.aligner_entite(conn, id_societe, regime, forme_juridique)
    except Exception as erreur:
        logging.error("Ouverture de la comptabilité de la société %s : échec", id_societe, exc_info=True)
        raise _OuvertureComptabiliteEchouee() from erreur

def _registre_a_ouvrir(societe_avant, regime, forme_juridique):
    """Documentation retirée de la version publique."""
    return ((societe_avant.get('regime_fiscal') or '') != (regime or '')
            or (societe_avant.get('forme_juridique') or '') != (forme_juridique or ''))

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

def _type_du_champ_date(valeur):
    """Documentation retirée de la version publique."""
    try:
        return 'date' if not valeur or date.fromisoformat(str(valeur)).isoformat() == str(valeur) else 'text'
    except ValueError:
        return 'text'

def _rendre_fiche(template, *, fiche_etat_saisie=None, **contexte):
    """Documentation retirée de la version publique."""
    objet = contexte.get('societe') or {}
    identifiant = (request.view_args or {}).get('id_societe') or objet.get('id_societe')

    if template == 'societes_form.html':
        id_persistant = (request.view_args or {}).get('id_societe')
        contexte['fiche_societe_persistant'] = get_societe(id_persistant) if id_persistant else None
        objet = contexte['fiche_societe_persistant'] or objet
        if contexte['fiche_societe_persistant']:
            contexte['nav_scope'] = {
                'niveau': 'societe',
                'libelle': objet.get('nom_societe') or objet.get('id_societe'),
            }

        contexte['choix'] = construire_choix(
            LISTES_SOCIETES, contexte.get('societe'), contexte['fiche_societe_persistant'],
            a_renseigner=OBLIGATOIRES_CREATION_SOCIETES)
        contexte['type_du_champ_date'] = _type_du_champ_date
    segments = [s['libelle'] for s in (contexte.get('vous_etes_ici') or {}).get('segments', [])]
    titre = objet.get('nom_societe') or identifiant or 'Sociétés'
    if not segments:
        segments = ['Sociétés']
        if identifiant:
            segments.append(str(identifiant))
    contexte['fiche_mode'] = ('lecture' if request.method == 'GET'
                             and request.args.get('vue_fiche') == 'lecture'
                             and identifiant and contexte.get('action') != 'Ajouter' else 'edition')
    contexte['fiche_contexte'] = {
        'chemin': segments, 'titre': titre,
        'retour_url': url_for('societes.societes_liste'), 'retour_libelle': 'Sociétés',
    }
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

def _lire_identifiants(f, societe=None):
    """Documentation retirée de la version publique."""
    valeurs, refus, avertissements = {}, [], []
    for champ in ('siren', 'siret', 'num_tva'):
        if societe is not None and champ not in f:
            valeurs[champ] = societe.get(champ)
            continue
        saisie = f.get(champ, '')
        valeur, motif = lire_identifiant_societe(champ, saisie)
        if motif and societe is not None and saisie == str(societe.get(champ) or ''):
            valeur = saisie
            avertissements.append(motif)
        elif motif:
            refus.append(motif)
        valeurs[champ] = valeur
    return valeurs, refus, avertissements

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

def _badge_mode_suivi_societe(mode):
    try:
        impact = impact_mode_suivi(normaliser_mode_suivi(mode))
    except ValueError:
        impact = impact_mode_suivi(MODE_SUIVI_DEFAUT)
    return {
        'mode': impact['mode'],
        'label': impact['label'],
        'source': 'Mode par défaut',
        'title': impact['resume'],
    }

def _phrase_biens_herites(nb):
    if nb <= 0:
        return "Aucun bien n'hérite désormais de ce choix."
    if nb == 1:
        return "1 bien hérite désormais de ce choix."
    return f"{nb} biens héritent désormais de ce choix."

def _phrase_biens_surcharges(nb):
    if nb <= 0:
        return "Aucun bien ne garde de surcharge propre."
    if nb == 1:
        return "1 bien garde une surcharge propre."
    return f"{nb} biens gardent une surcharge propre."

def _compteurs_biens_mode_suivi_societe(societe=None):
    id_societe = (societe or {}).get('id_societe') or ''
    if not id_societe:
        return {'total': 0, 'herites': 0, 'surcharges': 0}
    try:
        biens = get_biens(id_societe)
    except Exception as e:
        logging.warning(
            "Societes form: impossible de compter les biens mode_suivi (%s): %s",
            id_societe,
            e,
        )
        biens = []
    surcharges = sum(1 for bien in biens if (bien.get('mode_suivi_override') or '').strip())
    total = len(biens)
    return {
        'total': total,
        'herites': total - surcharges,
        'surcharges': surcharges,
    }

def _donnees_form_societe(societe=None):
    mode_actuel = (
        societe.get('mode_suivi_defaut')
        if societe else MODE_SUIVI_DEFAUT
    )
    contexte_mode_suivi = {
        'mode_suivi_options': _options_mode_suivi(),
        'mode_suivi_defaut_app': MODE_SUIVI_DEFAUT,
        'mode_suivi_impacts': impacts_mode_suivi(),
        'mode_suivi_biens_societe': _compteurs_biens_mode_suivi_societe(societe),
        'mode_suivi_badge_societe': _badge_mode_suivi_societe(mode_actuel),
    }
    if not societe:
        return {
            'associes': [],
            'alertes_coherence': [],
            'liens_societe': [],
            'documents_societe': [],
            'reliquat_39c': None,
            'deficits_is': None,
            'exercices_clos_is': [],
            **_contexte_calendrier(None),
            **contexte_mode_suivi,
        }
    id_societe = societe['id_societe']
    associes = []
    alertes_coherence = []
    documents_societe = []
    reliquat_39c = None

    try:
        associes = get_associes(id_societe)
    except Exception as e:
        logging.warning("Societes form: impossible de charger les associes (%s): %s", id_societe, e)

    try:
        alertes_coherence = verifier_coherence_societe(id_societe)
    except Exception as e:
        logging.warning("Societes form: impossible de verifier la coherence (%s): %s", id_societe, e)

    try:
        documents_societe = get_documents('societe', id_societe)
    except Exception as e:
        logging.warning("Societes form: impossible de charger les documents (%s): %s", id_societe, e)

    if (societe.get('regime_fiscal') or '').strip() in ('LMNP', 'LMP'):
        try:
            reliquat_39c = get_reliquat_39c_initial(id_societe)
        except Exception as e:
            logging.warning("Societes form: impossible de charger le reliquat 39C (%s): %s", id_societe, e)

    deficits_is = None
    deficits_is_resume = ''
    exercices_clos_is = []
    if (societe.get('regime_fiscal') or '').strip() == 'IS':
        try:
            deficits_is = lire_deficits_is_initial(id_societe)
            with get_db_context() as conn_is:
                exercices_clos_is = exercices_clos_proposes(
                    conn_is, id_societe,
                    inclure=deficits_is['exercice_reference'] if deficits_is else None)
                deficits_is_resume = resume_saisie(conn_is, id_societe, deficits_is)
        except Exception as e:
            logging.warning("Societes form: impossible de charger les déficits IS (%s): %s", id_societe, e)

    liens = []
    for libelle, endpoint, params in [
        ('Comptabilite entite', 'comptabilite.vue_entite', {'id_societe': id_societe}),
        ('Socle comptable', 'comptabilite.socle_comptes_exercices', {'id_societe': id_societe}),
        ('Fiscalite', 'fiscal.fiscal_synthese', {'societe': id_societe}),
        ('Documents societe', 'documents.documents_liste', {
            'type_entite': 'societe', 'id_entite': id_societe,
            'type': 'societe', 'entite': id_societe,
        }),
        ('Biens', 'biens.biens_liste', {'id_societe': id_societe}),
    ]:
        try:
            liens.append({'libelle': libelle, 'url': url_for(endpoint, **params)})
        except BuildError:
            continue
    return {
        'associes': associes,
        'alertes_coherence': alertes_coherence,
        'liens_societe': liens,
        'documents_societe': documents_societe,
        'reliquat_39c': reliquat_39c,
        'deficits_is': deficits_is,
        'deficits_is_resume': deficits_is_resume,
        'exercices_clos_is': exercices_clos_is,
        **_contexte_periodicite_tva(id_societe),
        **_contexte_capital_libere(societe),
        **_contexte_exigibilite_tva(societe),
        **_contexte_avis_facture(societe),
        **_contexte_calendrier(societe),
        **contexte_mode_suivi,
    }

def _contexte_avis_facture(societe):
    """Documentation retirée de la version publique."""
    from db.avis_facture import (AIDE_AVIS_FACTURE, LEGENDE_AVIS_FACTURE, OPTIONS_AVIS_FACTURE,
                                 avis_tient_lieu_de_facture)
    from db.tva_exigibilite import societe_concernee_tva
    id_societe = societe['id_societe']
    try:
        actuelle = 'oui' if avis_tient_lieu_de_facture(id_societe) else 'non'
    except Exception as e:
        logging.warning("Societes form: impossible de lire le réglage de l'avis tenant lieu de facture (%s): %s", id_societe, e)
        actuelle = 'non'
    return {

        'avis_facture_visible': societe_concernee_tva({'id_societe': id_societe, 'assujetti_tva': societe.get('assujetti_tva')}),
        'avis_facture_options': list(OPTIONS_AVIS_FACTURE),
        'avis_facture_actuelle': actuelle,
        'avis_facture_legende': LEGENDE_AVIS_FACTURE,
        'avis_facture_aide': AIDE_AVIS_FACTURE,
    }

def _contexte_exigibilite_tva(societe):
    """Documentation retirée de la version publique."""
    from db.fiscal.par_regime import regime_lu_par_la_synthese
    from db.fiscal.tva_lmnp import societe_tva_collectee_is
    from db.tva_exigibilite import exigibilite_tva, societe_concernee_tva
    id_societe = societe['id_societe']
    try:
        actuelle = exigibilite_tva(id_societe) or ''
    except Exception as e:
        logging.warning("Societes form: impossible de lire l'exigibilité de TVA (%s): %s", id_societe, e)
        actuelle = ''
    return {

        'exigibilite_tva_visible': societe_concernee_tva({'id_societe': id_societe,
                                                          'assujetti_tva': societe.get('assujetti_tva')}),
        'exigibilite_tva_options': [('', 'À renseigner'), ('encaissements', 'Sur les encaissements'),
                                    ('debits', 'Sur les débits (option)')],
        'exigibilite_tva_actuelle': actuelle,

        'exigibilite_tva_memoire': (regime_lu_par_la_synthese(societe) not in ('LMNP', 'LMP')
                                    and not societe_tva_collectee_is(societe)),
    }

def _calendrier_normalise(brut):
    """Documentation retirée de la version publique."""
    texte = str(brut if brut is not None else '').strip()
    if not texte:
        return ''
    admises = valeurs_admises()
    for candidat in (texte.upper(), texte.lower()):
        if candidat in admises:
            return candidat
    return None

MESSAGE_CALENDRIER_HORS_LISTE = ("Choix non reconnu pour le calendrier à appliquer. Rien n'a été enregistré. "
                                 "Choisissez un calendrier de la liste, « Aucun » ou « À renseigner ».")

MESSAGE_CALENDRIER_DISCORDANT = ("Le régime fiscal ou la forme juridique de cette fiche ne correspond pas au calendrier "
                                 "choisi : il n'est pas appliqué.")

def _signaler_discordance(id_societe):
    """Documentation retirée de la version publique."""
    try:
        if rattachement_de_la_societe(id_societe)[1] == MOTIF_DISCORDANT:
            flash(MESSAGE_CALENDRIER_DISCORDANT, 'warning')
    except Exception as e:
        logging.warning("Societes form: impossible de lire le rattachement après l'enregistrement (%s): %s", id_societe, e)

def _valider_calendrier_choisi(brut):
    """Documentation retirée de la version publique."""
    return _calendrier_normalise(brut)

def _societe_portant_le_calendrier(cle, id_societe):
    """Documentation retirée de la version publique."""
    if not cle:
        return None
    with get_db_context() as conn:
        id_porteuse = societe_portant_deja(conn, cle, sauf_id_societe=id_societe)
        if id_porteuse is None:
            return None
        ligne = conn.execute("SELECT nom_societe FROM societes WHERE id_societe = ?", (id_porteuse,)).fetchone()
    return (ligne[0] if ligne and ligne[0] else None) or id_porteuse

def _calendrier_actuel(id_societe):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        return _calendrier_normalise(reglage_saisi(conn, id_societe)) or ''

def _refuser_calendrier_deja_porte(nom, action, vous_etes_ici, societe_en_base):
    """Documentation retirée de la version publique."""
    return _refuser_calendrier(f"Ce calendrier est déjà appliqué à la société « {nom} ». Rien n'a été enregistré.",
                               action, vous_etes_ici, societe_en_base)

def _assujetti_saisi(f, societe):
    """Documentation retirée de la version publique."""
    if f.get('assujetti_tva'):
        return 1
    return 0 if 'assujetti_tva_affiche' in f else societe.get('assujetti_tva')

def _saisie_sur_la_fiche(societe):
    """Documentation retirée de la version publique."""
    return {**societe, **request.form.to_dict(), 'assujetti_tva': _assujetti_saisi(request.form, societe)}

def _refuser_calendrier(message, action, vous_etes_ici, societe_en_base):
    """Documentation retirée de la version publique."""
    flash(message, 'danger')
    if action == 'Ajouter':
        reponse = _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=dict(request.form),
                                action=action, **_donnees_form_societe(None))
    else:
        reponse = _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe_en_base),
                                action=action, vous_etes_ici=vous_etes_ici, **_donnees_form_societe(societe_en_base))
    return (reponse, 422) if isinstance(reponse, str) else reponse

def _contexte_calendrier(societe):
    """Documentation retirée de la version publique."""
    from db.echeances import ENTITES_REFERENTIEL
    options = [(cle, libelle) for cle, libelle in ENTITES_REFERENTIEL] + [(CLE_AUCUN, 'Aucun'), ('', 'À renseigner')]
    actuel, discordant = '', False
    if societe:
        id_societe = societe['id_societe']
        try:
            actuel = _calendrier_actuel(id_societe)
            discordant = rattachement_de_la_societe(id_societe)[1] == MOTIF_DISCORDANT
        except Exception as e:
            logging.warning("Societes form: impossible de lire le calendrier à appliquer (%s): %s", id_societe, e)
    return {'calendrier_champ': CHAMP_CALENDRIER, 'calendrier_options': options, 'calendrier_actuel': actuel,
            'calendrier_discordant': discordant, 'calendrier_discordance_texte': MESSAGE_CALENDRIER_DISCORDANT}

def _contexte_periodicite_tva(id_societe):
    """Documentation retirée de la version publique."""
    from db.tva_periodicite import periodicite_tva, periodicite_proposee
    proposee = periodicite_proposee(id_societe)
    try:
        actuelle = periodicite_tva(id_societe) or ''
    except Exception as e:
        logging.warning("Societes form: impossible de lire la périodicité de TVA (%s): %s", id_societe, e)
        actuelle = ''
    return {
        'periodicite_tva_options': [('', 'À renseigner'), ('mensuelle', 'Mensuelle (CA3)'),
                                    ('trimestrielle', 'Trimestrielle (CA3)'), ('annuelle', 'Annuelle (CA12)')],
        'periodicite_tva_actuelle': actuelle,
        'periodicite_tva_proposee': proposee or '',
    }

def _contexte_capital_libere(societe):
    """Documentation retirée de la version publique."""
    from db import is_taux_reduit as itr
    if not itr.societe_a_l_is(societe):
        return {'capital_libere_visible': False}
    try:
        actuelle = itr.capital_libere(societe['id_societe'])
    except Exception as e:
        logging.warning("Societes form: impossible de lire le capital libéré (%s): %s", societe['id_societe'], e)
        actuelle = ''
    return {'capital_libere_visible': True, 'capital_libere_options': list(itr.CHOIX), 'capital_libere_actuel': actuelle,
            'capital_libere_libelle': itr.LIBELLE, 'capital_libere_aide': itr.aide_sans_reponse()}

def _valeur_associe_form(f, cle, defaut='', associe=None):
    """Documentation retirée de la version publique."""
    if associe and cle not in f:
        return associe.get(cle) or defaut
    return (f.get(cle) or defaut).strip()

@bp.route('/societes')
def societes_liste():
    page      = safe_int(request.args.get('page'), 1)
    recherche = request.args.get('q', '').strip()
    societes_all = get_societes()
    if recherche:
        r = recherche.lower()
        societes_all = [s for s in societes_all
                        if r in (s['nom_societe'] or '').lower()
                        or r in (s['siren'] or '').lower()
                        or r in (s['forme_juridique'] or '').lower()]
    societes_all = [
        {
            **dict(s),
            'mode_suivi_badge': _badge_mode_suivi_societe(dict(s).get('mode_suivi_defaut')),
        }
        for s in societes_all
    ]
    nb_associes = {
        s['id_societe']: len(get_associes(s['id_societe']))
        for s in societes_all
    }
    societes, pg = paginer(societes_all, page, par_page=25)

    dependances_societes = {
        s['id_societe']: verifier_dependances_societe(s['id_societe'])
        for s in societes
    }
    return _rendre_fiche('societes_liste.html', societes=societes, pg=pg,
                           recherche=recherche,
                           nb_associes=nb_associes,
                           dependances_societes=dependances_societes,
                           placeholder="Rechercher une société…")

@bp.route('/societes/ajouter', methods=['GET','POST'])
def societes_ajouter():
    ecriture_effectuee = False
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    preparer_retour_carte()
    if request.method == 'POST':
        f = request.form
        mode_suivi_defaut = _normaliser_mode_suivi_form(f.get('mode_suivi_defaut'))
        if mode_suivi_defaut is None:
            flash("Choisissez un suivi par défaut valide pour cette entité.", 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=dict(request.form),
                                   action='Ajouter', **_donnees_form_societe(None))

        try:

            choix = resoudre_choix(f, LISTES_SOCIETES, defauts=DEFAUTS_CREATION_SOCIETES,
                                   obligatoires=OBLIGATOIRES_CREATION_SOCIETES, sans_defaut=True)
        except ChoixRefuse as refus:
            for erreur in refus.erreurs:
                flash(erreur, 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=dict(request.form),
                                   action='Ajouter', **_donnees_form_societe(None))

        cloture_valide, cloture_erreur = valider_date_cloture_exercice(f.get('date_cloture_exercice'))
        if not cloture_valide:
            flash(cloture_erreur, 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=dict(request.form),
                                   action='Ajouter', **_donnees_form_societe(None))

        id_nouvelle = (f.get('id_societe') or '').strip()

        if not identifiant_valide(id_nouvelle):
            flash(MSG_IDENTIFIANT_SOCIETE_INVALIDE, 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=dict(request.form),
                                 action='Ajouter', **_donnees_form_societe(None))
        identifiants, refus_identifiants, _ = _lire_identifiants(f)
        if refus_identifiants:
            for motif in refus_identifiants:
                flash(motif, 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=dict(request.form),
                                 action='Ajouter', **_donnees_form_societe(None))
        calendrier_choisi = _valider_calendrier_choisi(f.get(CHAMP_CALENDRIER))
        if calendrier_choisi is None:
            return _refuser_calendrier(MESSAGE_CALENDRIER_HORS_LISTE, 'Ajouter', None, None)
        nom_porteuse = _societe_portant_le_calendrier(calendrier_choisi, id_nouvelle)
        if nom_porteuse:
            return _refuser_calendrier_deja_porte(nom_porteuse, 'Ajouter', None, None)
        try:
            with get_db_context(commit=True) as conn_ecriture:
                conn_ecriture.execute("""INSERT INTO societes
                (id_societe, nom_societe, forme_juridique, siren, siret,
                 adresse_siege, rcs, capital_social, num_tva, email_gestion,
                 representant_legal, regime_fiscal, objet_social, date_creation,
                 duree_societe, date_cloture_exercice, greffe, code_ape,
                 nb_parts_total, valeur_nominale_part, assujetti_tva,
                 regime_fiscal_2026, mode_suivi_defaut)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (f['id_societe'].strip(), f['nom_societe'].strip(),
                 choix['forme_juridique'], identifiants['siren'],
                 identifiants['siret'], f.get('adresse_siege',''),
                 f.get('rcs',''), euros_to_cents(f.get('capital_social')),
                 identifiants['num_tva'], f.get('email_gestion',''),
                 f.get('representant_legal',''), choix['regime_fiscal'],
                 f.get('objet_social',''), f.get('date_creation',''),
                 safe_int(f.get('duree_societe'), None),
                 f.get('date_cloture_exercice',''), f.get('greffe',''),
                 f.get('code_ape',''), safe_int(f.get('nb_parts_total'), None),
                 euros_to_cents(f.get('valeur_nominale_part')),
                 1 if f.get('assujetti_tva') else 0,
                 f.get('regime_fiscal_2026',''), mode_suivi_defaut))

                if calendrier_choisi:
                    ecrire_reglage(conn_ecriture, id_nouvelle, calendrier_choisi)

                _ouvrir_comptabilite_societe(conn_ecriture, f['id_societe'].strip(), choix['regime_fiscal'],
                                             choix['forme_juridique'])
            ecriture_effectuee = True
            flash(f"Société « {f['nom_societe']} » ajoutée.", 'success')
            _signaler_discordance(id_nouvelle)
            enregistrer_action('creation', 'societe', f['id_societe'],
                               f"Société « {f['nom_societe']} » créée",
                               ip_source=request.remote_addr)
            if calendrier_choisi:
                enregistrer_action('modification', 'societe', id_nouvelle, "Calendrier à appliquer modifié",
                                   detail_avant=f"societe={id_nouvelle}; calendrier=à renseigner",
                                   detail_apres=f"societe={id_nouvelle}; calendrier={calendrier_choisi}",
                                   ip_source=request.remote_addr, id_societe=id_nouvelle)
            retour_carte = url_retour_carte('societe', f['id_societe'].strip())
            if not retour_carte and f.get('assujetti_tva'):

                flash("Complétez maintenant les réglages de TVA de cette société.", 'info')
                fiche = url_for('societes.societes_modifier', id_societe=f['id_societe'].strip())
                return reponse_navigation('succes', destination=fiche) or redirect(fiche)
            return _retour_navigation(retour_carte or url_for('societes.societes_liste'))
        except _OuvertureComptabiliteEchouee:
            flash(MESSAGE_OUVERTURE_COMPTABILITE_ECHOUEE, 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=dict(request.form),
                                   action='Ajouter', **_donnees_form_societe(None))
        except sqlite3.IntegrityError as e:
            if not ecriture_effectuee:
                flash_db_error(e, "cette société")
                return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=dict(request.form),
                                       action='Ajouter', **_donnees_form_societe(None))
            logging.error('Résultat à vérifier : societes_ajouter', exc_info=True)
            return _resultat_a_verifier_navigation('societes_form:1::nouveau', url_for('societes.societes_ajouter'), url_for('societes.societes_liste'))
        except sqlite3.OperationalError as e:
            logging.error('Résultat à vérifier : societes_ajouter', exc_info=True)
            return _resultat_a_verifier_navigation('societes_form:1::nouveau', url_for('societes.societes_ajouter'), url_for('societes.societes_liste'))
        except Exception as e:
            logging.error('Résultat à vérifier : societes_ajouter', exc_info=True)
            return _resultat_a_verifier_navigation('societes_form:1::nouveau', url_for('societes.societes_ajouter'), url_for('societes.societes_liste'))
    return _rendre_fiche('societes_form.html', societe=None, action='Ajouter',
                           **_donnees_form_societe(None))

@bp.route('/societes/<id_societe>/modifier', methods=['GET','POST'])
def societes_modifier(id_societe):
    ecriture_effectuee = False
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    carte = preparer_retour_carte()
    societe = get_societe(id_societe)
    if not societe: abort(404)

    def _construire_vous_etes_ici_societe():
        """Documentation retirée de la version publique."""
        try:
            from urllib.parse import quote
            nom_societe = (societe.get('nom_societe') or '').strip() or id_societe
            return {
                'segments': [{'libelle': nom_societe, 'url': None}],
                'url_carte': (
                    url_for('parametres.cartographie_patrimoine')
                    + '#noeud=societe:' + quote(id_societe, safe='')
                ),
            }
        except Exception:
            return None

    vous_etes_ici = _construire_vous_etes_ici_societe()

    if request.method == 'POST':
        f = request.form

        def saisi(champ, lire=str):
            """Documentation retirée de la version publique."""
            return lire(f.get(champ)) if champ in f else societe.get(champ)

        def montant(champ):

            return saisi(champ, lambda brut: None if vide_et_inconnu(brut, societe.get(champ)) else euros_to_cents(brut))

        mode_suivi_actuel = _normaliser_mode_suivi_form(societe.get('mode_suivi_defaut')) or MODE_SUIVI_DEFAUT
        mode_suivi_defaut = _normaliser_mode_suivi_form(
            f.get('mode_suivi_defaut', societe.get('mode_suivi_defaut'))
        )
        if mode_suivi_defaut is None:
            flash("Choisissez un suivi par défaut valide pour cette entité.", 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                   action='Modifier', vous_etes_ici=vous_etes_ici,
                                   **_donnees_form_societe(societe))

        try:
            choix = resoudre_choix(f, LISTES_SOCIETES, actuel=societe)
        except ChoixRefuse as refus:
            for erreur in refus.erreurs:
                flash(erreur, 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                   action='Modifier', vous_etes_ici=vous_etes_ici,
                                   **_donnees_form_societe(societe))

        cloture_valide, cloture_erreur = valider_date_cloture_exercice(f.get('date_cloture_exercice'))
        if not cloture_valide:
            flash(cloture_erreur, 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                   action='Modifier', vous_etes_ici=vous_etes_ici,
                                   **_donnees_form_societe(societe))
        identifiants, refus_identifiants, avis_identifiants = _lire_identifiants(f, societe)
        if refus_identifiants:
            for motif in refus_identifiants:
                flash(motif, 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                 action='Modifier', vous_etes_ici=vous_etes_ici, **_donnees_form_societe(societe))

        from db.tva_periodicite import periodicite_tva, valider_periodicite_tva, ecrire_periodicite_tva
        periodicite_choisie = None
        if 'periodicite_tva' in f:
            try:
                periodicite_choisie = valider_periodicite_tva(f.get('periodicite_tva'))
            except ValueError as erreur:
                flash(message_pour_utilisateur(erreur), 'danger')
                return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                       action='Modifier', vous_etes_ici=vous_etes_ici,
                                       **_donnees_form_societe(societe))

        from db import is_taux_reduit as itr
        capital_choisi = None
        if 'capital_libere' in f:
            try:
                capital_choisi = itr.valider_capital_libere(f.get('capital_libere'))
            except itr.CapitalLibereRefuse as erreur:
                flash(message_pour_utilisateur(erreur), 'danger')
                return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                       action='Modifier', vous_etes_ici=vous_etes_ici,
                                       **_donnees_form_societe(societe))
        capital_ecrivable = capital_choisi is not None and itr.societe_a_l_is(societe)

        from db.tva_exigibilite import (exigibilite_tva, valider_exigibilite_tva, ecrire_exigibilite_tva,
                                        societe_concernee_tva)
        exigibilite_choisie = None
        if 'exigibilite_tva' in f:
            try:
                exigibilite_choisie = valider_exigibilite_tva(f.get('exigibilite_tva'))
            except ValueError as erreur:
                flash(message_pour_utilisateur(erreur), 'danger')
                return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                       action='Modifier', vous_etes_ici=vous_etes_ici,
                                       **_donnees_form_societe(societe))

        exigibilite_ecrivable = False

        from db.avis_facture import (CHAMP_AVIS_FACTURE, JOURNAL_AVIS_FACTURE, avis_tient_lieu_de_facture,
                                     ecrire_avis_facture, valider_avis_facture)
        avis_facture_choisi = None
        if CHAMP_AVIS_FACTURE in f:
            try:
                avis_facture_choisi = valider_avis_facture(f.get(CHAMP_AVIS_FACTURE))
            except ValueError as erreur:
                flash(message_pour_utilisateur(erreur), 'danger')
                return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                       action='Modifier', vous_etes_ici=vous_etes_ici,
                                       **_donnees_form_societe(societe))
        avis_facture_ecrivable = False

        calendrier_choisi, calendrier_avant = None, ''
        if CHAMP_CALENDRIER in f:
            calendrier_choisi = _valider_calendrier_choisi(f.get(CHAMP_CALENDRIER))
            if calendrier_choisi is None:
                return _refuser_calendrier(MESSAGE_CALENDRIER_HORS_LISTE, 'Modifier', vous_etes_ici, societe)
            calendrier_avant = _calendrier_actuel(id_societe)

            nom_porteuse = (_societe_portant_le_calendrier(calendrier_choisi, id_societe)
                            if calendrier_choisi != calendrier_avant else None)
            if nom_porteuse:
                return _refuser_calendrier_deja_porte(nom_porteuse, 'Modifier', vous_etes_ici, societe)
        calendrier_change = calendrier_choisi is not None and calendrier_choisi != calendrier_avant
        mode_suivi_modifie = mode_suivi_actuel != mode_suivi_defaut
        compteurs_biens = _compteurs_biens_mode_suivi_societe(societe) if mode_suivi_modifie else None
        detail_avant_mode = ''
        detail_apres_mode = ''
        if mode_suivi_modifie:
            detail_avant_mode = (
                f"entite_id={id_societe}; mode_suivi_defaut={mode_suivi_actuel}; "
                f"consequence={compteurs_biens['herites']} biens suivaient le mode de l'entite, "
                f"{compteurs_biens['surcharges']} biens avaient une surcharge"
            )
            detail_apres_mode = (
                f"entite_id={id_societe}; mode_suivi_defaut={mode_suivi_defaut}; "
                f"consequence={_phrase_biens_herites(compteurs_biens['herites'])} "
                f"{_phrase_biens_surcharges(compteurs_biens['surcharges'])}"
            )
        try:
            with get_db_context(commit=True) as conn_ecriture:

                concernee_avant = (exigibilite_choisie is not None
                                   and societe_concernee_tva(societe, conn_ecriture))
                concernee_avant_avis = (avis_facture_choisi is not None
                                        and societe_concernee_tva(societe, conn_ecriture))
                conn_ecriture.execute("""UPDATE societes SET
                nom_societe=?, forme_juridique=?, siren=?, siret=?,
                adresse_siege=?, rcs=?, capital_social=?, num_tva=?,
                email_gestion=?, representant_legal=?, regime_fiscal=?,
                objet_social=?, date_creation=?, duree_societe=?,
                date_cloture_exercice=?, greffe=?, code_ape=?,
                nb_parts_total=?, valeur_nominale_part=?, assujetti_tva=?,
                regime_fiscal_2026=?, mode_suivi_defaut=?
                WHERE id_societe=?""",
                (saisi('nom_societe'), choix['forme_juridique'],
                 identifiants['siren'], identifiants['siret'],
                 saisi('adresse_siege'), saisi('rcs'),
                 montant('capital_social'), identifiants['num_tva'],
                 saisi('email_gestion'), saisi('representant_legal'),
                 choix['regime_fiscal'], saisi('objet_social'),
                 saisi('date_creation'), saisi('duree_societe', lambda brut: safe_int(brut, None)),
                 saisi('date_cloture_exercice'), saisi('greffe'),
                 saisi('code_ape'), saisi('nb_parts_total', lambda brut: safe_int(brut, None)),
                 montant('valeur_nominale_part'),
                 _assujetti_saisi(f, societe),
                 saisi('regime_fiscal_2026'), mode_suivi_defaut, id_societe))

                if calendrier_change:
                    ecrire_reglage(conn_ecriture, id_societe, calendrier_choisi)

                if _registre_a_ouvrir(societe, choix['regime_fiscal'], choix['forme_juridique']):
                    _ouvrir_comptabilite_societe(conn_ecriture, id_societe, choix['regime_fiscal'],
                                                 choix['forme_juridique'])

                exigibilite_ecrivable = (exigibilite_choisie is not None
                                         and (concernee_avant or societe_concernee_tva(societe, conn_ecriture)))

                avis_facture_ecrivable = (avis_facture_choisi is not None
                                          and (concernee_avant_avis or societe_concernee_tva(societe, conn_ecriture)))
            ecriture_effectuee = True
            if calendrier_change:

                enregistrer_action('modification', 'societe', id_societe, "Calendrier à appliquer modifié",
                                   detail_avant=f"societe={id_societe}; calendrier={calendrier_avant or 'à renseigner'}",
                                   detail_apres=f"societe={id_societe}; calendrier={calendrier_choisi or 'à renseigner'}",
                                   ip_source=request.remote_addr, id_societe=id_societe)

            if periodicite_choisie is not None and (periodicite_choisie or None) != periodicite_tva(id_societe):
                periodicite_avant = periodicite_tva(id_societe) or 'à renseigner'
                ecrire_periodicite_tva(id_societe, periodicite_choisie)

                enregistrer_action('modification', 'societe', id_societe, "Périodicité de la TVA modifiée",
                                   detail_avant=f"societe={id_societe}; periodicite_tva={periodicite_avant}",
                                   detail_apres=f"societe={id_societe}; periodicite_tva={periodicite_choisie or 'à renseigner'}",
                                   ip_source=request.remote_addr, id_societe=id_societe)

            if capital_ecrivable and capital_choisi != itr.capital_libere(id_societe):
                itr.ecrire_capital_libere(id_societe, capital_choisi)

            if exigibilite_ecrivable and (exigibilite_choisie or None) != exigibilite_tva(id_societe):
                exigibilite_avant = exigibilite_tva(id_societe) or 'à renseigner'
                ecrire_exigibilite_tva(id_societe, exigibilite_choisie)
                enregistrer_action('modification', 'societe', id_societe, "Exigibilité de la TVA modifiée",
                                   detail_avant=f"societe={id_societe}; exigibilite_tva={exigibilite_avant}",
                                   detail_apres=f"societe={id_societe}; exigibilite_tva={exigibilite_choisie or 'à renseigner'}",
                                   ip_source=request.remote_addr, id_societe=id_societe)

            if avis_facture_ecrivable:
                avis_facture_avant = 'oui' if avis_tient_lieu_de_facture(id_societe) else 'non'
                if avis_facture_choisi != avis_facture_avant:
                    ecrire_avis_facture(id_societe, avis_facture_choisi)
                    enregistrer_action('modification', 'societe', id_societe, JOURNAL_AVIS_FACTURE,
                                       detail_avant=f"societe={id_societe}; avis_facture={avis_facture_avant}",
                                       detail_apres=f"societe={id_societe}; avis_facture={avis_facture_choisi}",
                                       ip_source=request.remote_addr, id_societe=id_societe)
            flash('Société mise à jour.', 'success')
            for motif in avis_identifiants:
                flash(motif, 'warning')
            _signaler_discordance(id_societe)
            if mode_suivi_modifie:
                flash(
                    f"Mode changé de {_mode_suivi_label(mode_suivi_actuel)} vers {_mode_suivi_label(mode_suivi_defaut)}.",
                    'info'
                )
                flash(_phrase_biens_herites(compteurs_biens['herites']), 'info')
                flash(_phrase_biens_surcharges(compteurs_biens['surcharges']), 'info')
            audit_id = enregistrer_action('modification', 'societe', id_societe,
                                          "Société modifiée",
                                          detail_avant=detail_avant_mode,
                                          detail_apres=detail_apres_mode,
                                          ip_source=request.remote_addr)
            destination = destination_navigation(
                url_retour_carte() or url_for('societes.societes_liste'))
            if mode_suivi_modifie and audit_id:
                flasher_retour_mode_suivi(audit_id, next_url=destination)
            return reponse_navigation('succes', destination=destination) or redirect(destination)
        except _OuvertureComptabiliteEchouee:
            flash(MESSAGE_OUVERTURE_COMPTABILITE_ECHOUEE, 'danger')
            return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                   action='Modifier', vous_etes_ici=vous_etes_ici,
                                   **_donnees_form_societe(societe))
        except sqlite3.IntegrityError as e:
            if not ecriture_effectuee:
                flash_db_error(e, "cette société")
                return _rendre_fiche('societes_form.html', fiche_etat_saisie='refus', societe=_saisie_sur_la_fiche(societe),
                                       action='Modifier', vous_etes_ici=vous_etes_ici,
                                       **_donnees_form_societe(societe))
            logging.error('Résultat à vérifier : societes_modifier', exc_info=True)
            return _resultat_a_verifier_navigation(f'societes_form:1:{id_societe}:nouveau', url_for('societes.societes_modifier', id_societe=id_societe), url_for('societes.societes_modifier', id_societe=id_societe))
        except sqlite3.OperationalError as e:
            logging.error('Résultat à vérifier : societes_modifier', exc_info=True)
            return _resultat_a_verifier_navigation(f'societes_form:1:{id_societe}:nouveau', url_for('societes.societes_modifier', id_societe=id_societe), url_for('societes.societes_modifier', id_societe=id_societe))
        except Exception as e:
            logging.error('Résultat à vérifier : societes_modifier', exc_info=True)
            return _resultat_a_verifier_navigation(f'societes_form:1:{id_societe}:nouveau', url_for('societes.societes_modifier', id_societe=id_societe), url_for('societes.societes_modifier', id_societe=id_societe))
    return _rendre_fiche('societes_form.html', societe=societe, action='Modifier',
                           vous_etes_ici=vous_etes_ici,
                           **_donnees_form_societe(societe))

@bp.route('/societes/<id_societe>/associes/enregistrer', methods=['POST'])
def societes_associe_enregistrer(id_societe):
    societe = get_societe(id_societe)
    if not societe:
        abort(404)
    f = request.form
    id_associe = _valeur_associe_form(f, 'id_associe')
    associe = get_associe(id_associe) if id_associe else None
    if associe and associe.get('id_societe') != id_societe:
        abort(404)

    try:
        nb_parts = entier_saisi(f, 'nb_parts', 'Nombre de parts')

        connu = {'nb_parts': associe.get('nb_parts') or 0} if associe else None
        nb_parts = nul_conserve(f, 'nb_parts', connu, nb_parts, libelle='Nombre de parts', null_accepte=False)
    except SaisieIllisible as refus:
        flash(message_pour_utilisateur(refus), 'danger')
        cle = f"societes_form:2:{id_societe}:{id_associe}" if id_associe else f"societes_form:4:{id_societe}:nouveau"
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe, carte_refus=cle))
    try:
        upsert_associe(
            id_associe,
            id_societe,
            _valeur_associe_form(f, 'nom_complet', associe=associe),
            _valeur_associe_form(f, 'qualite', 'Associe', associe),
            nb_parts,
            date_entree=_valeur_associe_form(f, 'date_entree', associe=associe),
            date_sortie=_valeur_associe_form(f, 'date_sortie', associe=associe),
            adresse=_valeur_associe_form(f, 'adresse', associe=associe),
            email=_valeur_associe_form(f, 'email', associe=associe),
            telephone=_valeur_associe_form(f, 'telephone', associe=associe),
            numero_fiscal=_valeur_associe_form(f, 'numero_fiscal', associe=associe),
            statut=_valeur_associe_form(f, 'statut', 'Actif', associe),
            notes=_valeur_associe_form(f, 'notes', associe=associe),
        )
    except EnregistrementAssocieRefuse as e:
        logging.warning("Erreur enregistrement associe %s : %s", id_societe, e, exc_info=True)
        flash("Impossible d'enregistrer cet associe.", 'danger')
        cle = f"societes_form:2:{id_societe}:{id_associe}" if id_associe else f"societes_form:4:{id_societe}:nouveau"
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe, carte_refus=cle))
    except Exception:
        logging.error('Résultat associé à vérifier pour %s', id_societe, exc_info=True)
        return resultat_a_verifier((f'societes_form:2:{id_societe}:{id_associe}' if id_associe else f'societes_form:4:{id_societe}:nouveau'), url_for('societes.societes_associe_enregistrer', id_societe=id_societe), url_for('societes.societes_modifier', id_societe=id_societe, _anchor='associes'))
    flash('Associe enregistre.', 'success')
    return redirect(url_for('societes.societes_modifier', id_societe=id_societe))

@bp.route('/societes/<id_societe>/associes/<id_associe>/supprimer', methods=['POST'])
def societes_associe_supprimer(id_societe, id_associe):
    societe = get_societe(id_societe)
    associe = get_associe(id_associe)
    if not societe or not associe or associe.get('id_societe') != id_societe:
        abort(404)
    supprimer_associe(id_associe)
    flash('Associe supprime.', 'success')
    return redirect(url_for('societes.societes_modifier', id_societe=id_societe))

RIEN_A_ENREGISTRER = "Aucun montant saisi : rien n'a été enregistré ni supprimé."

def _suppression_demandee(f, champ):
    """Documentation retirée de la version publique."""
    return bool(f.get('supprimer')) or champ in f

@bp.route('/societes/<id_societe>/reliquat_39c/enregistrer', methods=['POST'])
def societes_reliquat_39c_enregistrer(id_societe):
    societe = get_societe(id_societe)
    if not societe:
        abort(404)
    f = request.form
    montant_str = (f.get('reliquat_39c_montant') or '').strip()
    if not montant_str and not (_suppression_demandee(f, 'reliquat_39c_montant') and get_reliquat_39c_initial(id_societe)):
        flash(RIEN_A_ENREGISTRER, 'warning')
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe,
                                carte_refus=f'societes_form:5:{id_societe}:nouveau'))
    if not montant_str:
        supprimer_reliquat_39c_initial(id_societe)
        flash("Stock d'amortissements différés (art. 39 C) supprimé.", 'success')
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe))

    regime_societe = (societe.get('regime_fiscal') or '').strip()
    if regime_societe not in ('LMNP', 'LMP'):
        flash(
            "Le stock d'amortissements différés (art. 39 C) n'est "
            "saisissable que pour les sociétés en régime LMNP ou LMP.",
            'danger',
        )
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe,
                                carte_refus=f'societes_form:5:{id_societe}:nouveau'))

    _texte_montant = montant_str
    for _espace in (' ', ' ', ' '):
        _texte_montant = _texte_montant.replace(_espace, '')
    if ',' in _texte_montant and '.' in _texte_montant:
        if _texte_montant.rfind(',') > _texte_montant.rfind('.'):
            _texte_montant = _texte_montant.replace('.', '').replace(',', '.')
        else:
            _texte_montant = _texte_montant.replace(',', '')
    elif ',' in _texte_montant:
        _texte_montant = _texte_montant.replace(',', '.')
    try:
        float(_texte_montant)
    except ValueError:
        flash(
            "Montant invalide pour le stock d'amortissements différés "
            "(art. 39 C) : saisissez un nombre.", 'danger'
        )
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe,
                                carte_refus=f'societes_form:5:{id_societe}:nouveau'))

    montant_centimes = euros_to_cents(montant_str)
    if montant_centimes < 0:
        flash(
            "Montant invalide pour le stock d'amortissements différés "
            "(art. 39 C) : doit être positif ou nul.", 'danger'
        )
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe,
                                carte_refus=f'societes_form:5:{id_societe}:nouveau'))

    annee_reference = safe_int(f.get('reliquat_39c_annee_reference'), None)
    annee_courante = date.today().year
    if annee_reference is None or annee_reference < 1990 or annee_reference >= annee_courante:
        flash(
            "Année de référence invalide pour le stock d'amortissements "
            f"différés (art. 39 C) : doit être un exercice clos, antérieur "
            f"à {annee_courante}.", 'danger'
        )
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe,
                                carte_refus=f'societes_form:5:{id_societe}:nouveau'))

    note = (f.get('reliquat_39c_note') or '').strip()
    save_reliquat_39c_initial(id_societe, annee_reference, montant_centimes, note)
    flash("Stock d'amortissements différés (art. 39 C) enregistré.", 'success')
    return redirect(url_for('societes.societes_modifier', id_societe=id_societe))

@bp.route('/societes/<id_societe>/deficits_is/enregistrer', methods=['POST'])
def societes_deficits_is_enregistrer(id_societe):
    societe = get_societe(id_societe)
    if not societe:
        abort(404)
    f = request.form

    def refuser(message):
        flash(message, 'danger')
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe,
                                carte_refus=f'societes_form:7:{id_societe}:nouveau'))

    if (societe.get('regime_fiscal') or '').strip() != 'IS':
        return refuser("Les déficits reportables ne se saisissent que pour une société à l'IS : "
                       "ce n'est pas le régime de cette société.")

    montant_str = (f.get('deficits_is_montant') or '').strip()
    if not montant_str and not (_suppression_demandee(f, 'deficits_is_montant') and lire_deficits_is_initial(id_societe)):
        return refuser(RIEN_A_ENREGISTRER)
    if not montant_str:
        supprimer_deficits_is_initial(id_societe)
        flash("Déficits reportables (IS) supprimés : l'état d'ouverture n'est plus renseigné.", 'success')
        return redirect(url_for('societes.societes_modifier', id_societe=id_societe))

    montant_centimes = euros_to_cents_ou_none(montant_str)
    if montant_centimes is None:
        return refuser("Montant invalide pour les déficits reportables (IS) : saisissez un nombre, "
                       "par exemple 123 456,00 (0,00 si aucun déficit).")
    if montant_centimes < 0:
        return refuser("Montant invalide pour les déficits reportables (IS) : il doit être positif ou nul.")

    exercice_reference = safe_int(f.get('deficits_is_exercice'), None)
    if exercice_reference is None or exercice_reference < ANNEE_REFERENCE_MINIMALE:
        return refuser("Choisissez l'exercice clos auquel se rapportent les déficits reportables (IS).")

    with get_db_context() as conn:
        clos = exercice_est_clos(conn, id_societe, exercice_reference)
    if not clos:
        return refuser("Cet exercice n'est pas encore clos : choisissez un exercice dont la clôture est passée "
                       "(les déficits se lisent sur la 2058-B de l'exercice clos).")

    note = (f.get('deficits_is_note') or '').strip()
    enregistrer_deficits_is_initial(id_societe, exercice_reference, montant_centimes, note)
    flash("Déficits reportables (IS) enregistrés.", 'success')
    return redirect(url_for('societes.societes_modifier', id_societe=id_societe))

@bp.route('/societes/<id_societe>/supprimer', methods=['POST'])
def societes_supprimer(id_societe):
    succes, message = archiver_societe(id_societe)
    flash(message, 'success' if succes else 'danger')
    if not succes and est_carte_interne():
        return refus_carte_interne(
            f'societes_liste:1::{id_societe}',
            url_for('societes.societes_supprimer', id_societe=id_societe), message)
    return redirect(url_for('societes.societes_liste'))

