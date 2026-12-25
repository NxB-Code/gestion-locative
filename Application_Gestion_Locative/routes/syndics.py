"""Documentation retirée de la version publique."""
import logging
import sqlite3
from datetime import date

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, abort, session,
)

from database import (
    get_biens,
    get_documents,
    TYPES_DOCS_SYNDIC,
)
from db.syndics import (
    get_syndics,
    get_syndic,
    insert_syndic,
    update_syndic,
    delete_syndic,
    get_biens_par_syndic,
    get_syndics_par_bien,
    get_syndic_actuel_du_bien,
    lier_bien_syndic,
    delier_bien_syndic,

    get_locataires_par_syndic,
    get_regularisations_par_syndic,

    get_versements_gestionnaire_par_syndic,
)
from db.core import fetchall as _fetchall
from services.gestion_deleguee_synthese import calculer_ecart_versement
from services.carte_interne import est_carte_interne, refus_carte_interne
from routes._patrimoine_contextuel import resultat_a_verifier as _resultat_a_verifier_carte
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation
from database import get_bien
from helpers import paginer, safe_int
from helpers_flash import flash_db_error
from services.refus_metier import message_pour_utilisateur
from db.choix_formulaire import (
    AUCUNE, resoudre_choix, construire_choix, nul_conserve, LISTES_SYNDICS, DEFAUTS_CREATION_SYNDICS, FORMES_JURIDIQUES_SYNDIC_CHOIX,
    centimes_saisis,
)

bp = Blueprint("syndics", __name__)

_LOGGER = logging.getLogger(__name__)

FORMES_JURIDIQUES_SYNDIC = [v for v, _ in FORMES_JURIDIQUES_SYNDIC_CHOIX]

def _refus_operation(cle, action, message, retour):
    if est_navigation_unifiee():
        return reponse_navigation('refus', messages=[message])
    if est_carte_interne():
        return refus_carte_interne(cle, action, message)
    flash(message, 'danger')
    return retour

def resultat_a_verifier(cle, action, consultation):
    if est_navigation_unifiee():
        return reponse_navigation('a_verifier', consultation, messages=[
            "Le résultat doit être vérifié avant toute nouvelle opération."])
    return _resultat_a_verifier_carte(cle, action, consultation)

def _rendre_fiche(template, *, fiche_etat_saisie=None, **contexte):
    """Documentation retirée de la version publique."""
    if fiche_etat_saisie is None:
        if request.method != 'GET':
            raise ValueError('Le résultat de la soumission doit être explicite.')
        fiche_etat_saisie = 'propre'
    entite = 'syndic'
    identifiant = (request.view_args or {}).get('id_' + entite)
    persistant = get_syndic(identifiant) if identifiant else None
    libelle = 'Syndics'
    titre = (persistant or {}).get('nom') or (persistant or {}).get('objet') or libelle
    retour = url_for('syndics.syndics_liste')
    contexte['fiche_mode'] = ('lecture' if request.method == 'GET' and (
        template.endswith('_liste.html') or template.endswith('_detail.html')
        or (persistant and request.args.get('vue_fiche') == 'lecture')) else 'edition')
    contexte['fiche_contexte'] = {'chemin': ['Interlocuteurs', libelle], 'titre': titre,
                                  'retour_url': retour, 'retour_libelle': 'Syndics'}
    if fiche_etat_saisie in ('refus', 'a_verifier') and est_navigation_unifiee():
        return reponse_navigation(fiche_etat_saisie, contexte['fiche_contexte']['retour_url'])
    contexte['fiche_etat_saisie'] = fiche_etat_saisie
    contexte['fiche_cle'] = entite + ':enregistrer:' + (str(identifiant) if identifiant else 'nouveau')
    contexte['fiche_action_url'] = url_for(request.endpoint, **(request.view_args or {}))
    contexte['fiche_tiers_persistant'] = persistant
    if template == 'syndics_form.html':

        contexte['choix'] = construire_choix(LISTES_SYNDICS, contexte.get('syndic'), persistant)
    return render_template(template, **contexte)

@bp.route("/syndics")
def syndics_liste():
    """Documentation retirée de la version publique."""
    page = max(1, safe_int(request.args.get("page"), 1))
    recherche = request.args.get("q", "").strip()
    filtre_statut = request.args.get("statut", "")

    actifs_seulement = filtre_statut == "Actif"
    tous = get_syndics(
        actifs_seulement=actifs_seulement,
        recherche=recherche,
    )

    syndics_page, pg = paginer(tous, page, par_page=25)
    return _rendre_fiche(
        "syndics_liste.html",
        syndics=syndics_page,
        pg=pg,
        recherche=recherche,
        filtre_statut=filtre_statut,
        placeholder="Rechercher un syndic...",
    )

@bp.route("/syndics/ajouter", methods=["GET", "POST"])
def syndics_ajouter():
    """Documentation retirée de la version publique."""

    retour = request.args.get("retour", "")
    id_bien_retour = request.args.get("id_bien", "")

    if request.method == "POST":
        f = request.form
        retour = f.get("retour", "")
        id_bien_retour = f.get("id_bien_retour", "")
        try:
            donnees = _form_to_dict(f)
            id_syn = insert_syndic(donnees)
            flash(f"Syndic « {donnees.get('nom', '')} » cree.", "success")
            if retour == "biens_form" and id_bien_retour:
                if est_navigation_unifiee():
                    return reponse_navigation('succes', url_for("biens.biens_modifier", id_bien=id_bien_retour)
                    + "#accordion-syndic")
                return redirect(
                    url_for("biens.biens_modifier", id_bien=id_bien_retour)
                    + "#accordion-syndic"
                )
            if est_navigation_unifiee():
                return reponse_navigation('succes', destination_navigation(url_for("syndics.syndics_liste")))
            return redirect(url_for("syndics.syndics_liste"))
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _rendre_fiche(
                "syndics_form.html", fiche_etat_saisie='refus',
                syndic=dict(f),
                action="Ajouter",
                formes_juridiques=FORMES_JURIDIQUES_SYNDIC,
                retour=retour,
                id_bien_retour=id_bien_retour,
            )
        except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier('syndic:enregistrer:nouveau', url_for('syndics.syndics_ajouter'), url_for('syndics.syndics_liste'))
        except Exception as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier('syndic:enregistrer:nouveau', url_for('syndics.syndics_ajouter'), url_for('syndics.syndics_liste'))

    return _rendre_fiche(
        "syndics_form.html",
        syndic=None,
        action="Ajouter",
        formes_juridiques=FORMES_JURIDIQUES_SYNDIC,
        retour=retour,
        id_bien_retour=id_bien_retour,
    )

def _biens_mandatables_syndic(id_syndic):
    """Documentation retirée de la version publique."""
    id_societe = session.get('id_societe')
    tous = get_biens(id_societe) if id_societe else get_biens()
    deja_rattaches = {
        b['id_bien'] for b in get_biens_par_syndic(id_syndic, actifs_seulement=True)
    }
    return [b for b in tous if b.get('id_bien') not in deja_rattaches]

@bp.route("/syndics/<id_syndic>")
def syndic_detail(id_syndic):
    """Documentation retirée de la version publique."""
    syndic = get_syndic(id_syndic)
    if not syndic:
        abort(404)

    biens_rattaches = get_biens_par_syndic(id_syndic, actifs_seulement=False)
    quittances = get_quittances_par_syndic(id_syndic)
    documents = get_documents(type_entite="syndic", id_entite=id_syndic)

    locataires_lies = get_locataires_par_syndic(id_syndic)
    regularisations_liees = get_regularisations_par_syndic(id_syndic)

    biens_mandatables = _biens_mandatables_syndic(id_syndic)

    versements_gestionnaire = get_versements_gestionnaire_par_syndic(id_syndic)
    for _v in versements_gestionnaire:
        _v['ecart_info'] = calculer_ecart_versement(_v)

    return _rendre_fiche(
        "syndic_detail.html",
        syndic=syndic,
        biens_rattaches=biens_rattaches,
        quittances=quittances,
        documents=documents,
        types_docs=TYPES_DOCS_SYNDIC,

        locataires_lies=locataires_lies,
        regularisations_liees=regularisations_liees,

        biens_mandatables=biens_mandatables,
        versements_gestionnaire=versements_gestionnaire,
    )

@bp.route("/syndics/<id_syndic>/modifier", methods=["GET", "POST"])
def syndics_modifier(id_syndic):
    """Documentation retirée de la version publique."""
    syndic = get_syndic(id_syndic)
    if not syndic:
        abort(404)

    if request.method == "POST":
        f = request.form
        try:
            donnees = _form_to_dict(f, actuel=syndic)
            update_syndic(id_syndic, donnees)
            flash("Syndic mis a jour.", "success")
            if est_navigation_unifiee():
                return reponse_navigation('succes', url_for("syndics.syndic_detail", id_syndic=id_syndic))
            return redirect(
                url_for("syndics.syndic_detail", id_syndic=id_syndic)
            )
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _rendre_fiche(
                "syndics_form.html", fiche_etat_saisie='refus',
                syndic=dict(f),
                action="Modifier",
                formes_juridiques=FORMES_JURIDIQUES_SYNDIC,
                retour="",
                id_bien_retour="",
            )
        except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier(f'syndic:enregistrer:{id_syndic}', url_for('syndics.syndics_modifier', id_syndic=id_syndic), url_for('syndics.syndics_modifier', id_syndic=id_syndic))
        except Exception as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier(f'syndic:enregistrer:{id_syndic}', url_for('syndics.syndics_modifier', id_syndic=id_syndic), url_for('syndics.syndics_modifier', id_syndic=id_syndic))

    return _rendre_fiche(
        "syndics_form.html",
        syndic=syndic,
        action="Modifier",
        formes_juridiques=FORMES_JURIDIQUES_SYNDIC,
        retour="",
        id_bien_retour="",
    )

@bp.route("/syndics/<id_syndic>/supprimer", methods=["POST"])
def syndics_supprimer(id_syndic):
    objet = get_syndic(id_syndic)
    if not objet:
        abort(404)
    cle = f'syndic:supprimer:{id_syndic}'
    action = url_for('syndics.syndics_supprimer', id_syndic=id_syndic)
    consultation = url_for('syndics.syndic_detail', id_syndic=id_syndic)
    try:
        succes, raison = delete_syndic(id_syndic)
    except Exception:
        _LOGGER.error('Résultat de suppression à vérifier', exc_info=True)
        return resultat_a_verifier(cle, action, consultation)
    if not succes:
        return _refus_operation(cle, action, raison, redirect(consultation))
    flash('Syndic supprimé.', 'success')
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination_navigation(url_for('syndics.syndics_liste')))
    return redirect(url_for('syndics.syndics_liste'))

def _redirection_apres_mandat_syndic(id_bien, id_syndic):
    """Documentation retirée de la version publique."""
    retour = request.form.get("retour", "").strip()
    if retour == "syndic_detail" and id_syndic:
        return redirect(
            url_for("syndics.syndic_detail", id_syndic=id_syndic)
        )
    return redirect(
        url_for("biens.biens_modifier", id_bien=id_bien) + "#accordion-syndic"
    )

@bp.route("/biens/<id_bien>/syndics/lier", methods=["POST"])
def biens_syndics_lier(id_bien):
    if not get_bien(id_bien):
        abort(404)
    id_syndic = request.form.get('id_syndic', '').strip()
    date_debut = request.form.get('date_debut', '').strip()
    notes = request.form.get('notes_mandat', '').strip()
    cle = f'mandat:syndic:lier:{id_bien}'
    action = url_for('syndics.biens_syndics_lier', id_bien=id_bien)
    retour = _redirection_apres_mandat_syndic(id_bien, id_syndic)
    if not id_syndic:
        return _refus_operation(cle, action, 'Veuillez sélectionner un syndic.', retour)
    if not date_debut:
        return _refus_operation(cle, action, 'La date de début du mandat est obligatoire.', retour)
    try:
        lier_bien_syndic(id_bien, id_syndic, date_debut, notes)
    except ValueError as erreur:

        return _refus_operation(cle, action, message_pour_utilisateur(erreur), retour)
    except Exception:
        _LOGGER.error('Résultat du mandat à vérifier', exc_info=True)
        return resultat_a_verifier(cle, action, url_for('biens.biens_modifier', id_bien=id_bien))
    flash('Syndic rattaché à ce bien.', 'success')
    if est_navigation_unifiee():
        return reponse_navigation('succes', retour.location)
    return retour

@bp.route("/biens/<id_bien>/syndics/<id_syndic>/delier", methods=["POST"])
def biens_syndics_delier(id_bien, id_syndic):
    if not get_bien(id_bien) or not get_syndic(id_syndic):
        abort(404)
    date_debut = request.form.get('date_debut', '').strip()
    if date_debut == 'None':
        date_debut = ''
    cle = f'mandat:syndic:delier:{id_bien}:{id_syndic}:{date_debut}'
    action = url_for('syndics.biens_syndics_delier', id_bien=id_bien, id_syndic=id_syndic)
    consultation = url_for('biens.biens_modifier', id_bien=id_bien) + '#accordion-syndic'
    if not date_debut:
        return _refus_operation(cle, action, 'Date de début du mandat introuvable.', redirect(consultation))
    try:
        ok = delier_bien_syndic(id_bien, id_syndic, date_debut, date.today().isoformat())
    except Exception:
        _LOGGER.error('Résultat de résiliation à vérifier', exc_info=True)
        return resultat_a_verifier(cle, action, consultation)
    if not ok:

        return resultat_a_verifier(cle, action, consultation)
    flash('Mandat résilié.', 'success')
    if est_navigation_unifiee():
        return reponse_navigation('succes', consultation)
    return redirect(consultation)

def _form_to_dict(f, actuel=AUCUNE) -> dict:
    """Documentation retirée de la version publique."""
    choix = resoudre_choix(f, LISTES_SYNDICS, actuel=actuel, defauts=DEFAUTS_CREATION_SYNDICS)

    honoraires = centimes_saisis(f, "honoraires_syndic_annuel_centimes", "Honoraires forfaitaires syndic (EUR/an)")
    return {
        "nom":                                (f.get("nom") or "").strip(),
        "forme_juridique":                    choix["forme_juridique"],
        "siret":                              (f.get("siret") or "").strip(),
        "numero_carte_pro_g":                 (f.get("numero_carte_pro_g") or "").strip(),
        "contact_principal":                  (f.get("contact_principal") or "").strip(),
        "contact_fonction":                   (f.get("contact_fonction") or "").strip(),
        "telephone":                          (f.get("telephone") or "").strip(),
        "email":                              (f.get("email") or "").strip(),
        "adresse":                            (f.get("adresse") or "").strip(),
        "portail_url":                        (f.get("portail_url") or "").strip(),
        "portail_identifiant":                (f.get("portail_identifiant") or "").strip(),
        "numero_registre_copros":             (f.get("numero_registre_copros") or "").strip(),

        "honoraires_syndic_annuel_centimes":  nul_conserve(f, "honoraires_syndic_annuel_centimes", actuel, honoraires),
        "date_debut_relation":                (f.get("date_debut_relation") or "").strip(),
        "date_fin_relation":                  (f.get("date_fin_relation") or "").strip(),
        "notes":                              (f.get("notes") or "").strip(),
        "statut":                             choix["statut"],
    }

def get_quittances_par_syndic(id_syndic: str) -> list:
    """Documentation retirée de la version publique."""
    return _fetchall(
        """
        SELECT qi.*, b.adresse_complete
        FROM quittances_importees qi
        JOIN biens b ON qi.id_bien = b.id_bien
        WHERE qi.id_emetteur_syndic = ?
        ORDER BY qi.mois_couvert DESC
        """,
        (id_syndic,),
    )
