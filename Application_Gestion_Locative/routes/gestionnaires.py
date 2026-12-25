"""Documentation retirée de la version publique."""
import logging
import re
import sqlite3
from datetime import date

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, abort, session,
)

from database import (
    get_biens, get_bien,
    get_documents,
    TYPES_DOCS_GESTIONNAIRE,
)
from db.gestionnaires import (
    get_gestionnaires,
    get_gestionnaire,
    insert_gestionnaire,
    update_gestionnaire,
    delete_gestionnaire,
    get_biens_par_gestionnaire,
    get_gestionnaires_par_bien,
    get_gestionnaire_actuel_du_bien,
    lier_bien_gestionnaire,
    delier_bien_gestionnaire,

    get_locataires_par_gestionnaire,
    get_baux_actifs_par_gestionnaire,
    get_regularisations_par_gestionnaire,
)
from db.gestion_deleguee import get_versements_gestionnaire
from services.gestion_deleguee_synthese import calculer_ecart_versement
from services.carte_interne import est_carte_interne, refus_carte_interne
from routes._patrimoine_contextuel import resultat_a_verifier as _resultat_a_verifier_carte
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation
from helpers import paginer, safe_int
from helpers_flash import flash_db_error
from services.refus_metier import RefusMetier, message_pour_utilisateur
from db.choix_formulaire import (
    AUCUNE, resoudre_choix, construire_choix, nul_conserve, LISTES_GESTIONNAIRES, DEFAUTS_CREATION_GESTIONNAIRES,
    FORMES_JURIDIQUES_GESTIONNAIRE_CHOIX, centimes_saisis, taux_saisi,
)

bp = Blueprint("gestionnaires", __name__)

_LOGGER = logging.getLogger(__name__)

TYPES_MANDAT = [
    ("gestion_locative", "Gestion locative"),
    ("recouvrement", "Recouvrement"),
    ("autre", "Autre"),
]

FORMES_JURIDIQUES = [v for v, _ in FORMES_JURIDIQUES_GESTIONNAIRE_CHOIX]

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
    entite = 'gestionnaire'
    identifiant = (request.view_args or {}).get('id_' + entite)
    persistant = get_gestionnaire(identifiant) if identifiant else None
    libelle = 'Gestionnaires'
    titre = (persistant or {}).get('nom') or (persistant or {}).get('objet') or libelle
    retour = url_for('gestionnaires.gestionnaires_liste')
    contexte['fiche_mode'] = ('lecture' if request.method == 'GET' and (
        template.endswith('_liste.html') or template.endswith('_detail.html')
        or (persistant and request.args.get('vue_fiche') == 'lecture')) else 'edition')
    contexte['fiche_contexte'] = {'chemin': ['Interlocuteurs', libelle], 'titre': titre,
                                  'retour_url': retour, 'retour_libelle': 'Gestionnaires'}
    if fiche_etat_saisie in ('refus', 'a_verifier') and est_navigation_unifiee():
        return reponse_navigation(fiche_etat_saisie, contexte['fiche_contexte']['retour_url'])
    contexte['fiche_etat_saisie'] = fiche_etat_saisie
    contexte['fiche_cle'] = entite + ':enregistrer:' + (str(identifiant) if identifiant else 'nouveau')
    contexte['fiche_action_url'] = url_for(request.endpoint, **(request.view_args or {}))
    contexte['fiche_tiers_persistant'] = persistant
    if template == 'gestionnaires_form.html':

        contexte['choix'] = construire_choix(LISTES_GESTIONNAIRES, contexte.get('gestionnaire'), persistant)
    return render_template(template, **contexte)

@bp.route("/gestionnaires")
def gestionnaires_liste():
    """Documentation retirée de la version publique."""
    page = max(1, safe_int(request.args.get("page"), 1))
    recherche = request.args.get("q", "").strip()
    filtre_statut = request.args.get("statut", "")

    actifs_seulement = filtre_statut == "Actif"
    tous = get_gestionnaires(
        actifs_seulement=actifs_seulement,
        recherche=recherche,
    )

    gestionnaires_page, pg = paginer(tous, page, par_page=25)
    return _rendre_fiche(
        "gestionnaires_liste.html",
        gestionnaires=gestionnaires_page,
        pg=pg,
        recherche=recherche,
        filtre_statut=filtre_statut,
        placeholder="Rechercher un gestionnaire…",
    )

@bp.route("/gestionnaires/ajouter", methods=["GET", "POST"])
def gestionnaires_ajouter():
    """Documentation retirée de la version publique."""

    retour = request.args.get("retour", "")
    id_bien_retour = request.args.get("id_bien", "")

    if request.method == "POST":
        f = request.form
        retour = f.get("retour", "")
        id_bien_retour = f.get("id_bien_retour", "")
        try:
            donnees = _form_to_dict(f)
            for _avert_iban in _controler_iban_saisi(donnees):
                flash(_avert_iban, "warning")
            id_gest = insert_gestionnaire(donnees)
            flash(f"Gestionnaire « {donnees.get('nom', '')} » créé.", "success")
            if retour == "biens_form" and id_bien_retour:
                if est_navigation_unifiee():
                    return reponse_navigation('succes', url_for("biens.biens_modifier", id_bien=id_bien_retour)
                    + "#accordion-gestionnaire")
                return redirect(
                    url_for("biens.biens_modifier", id_bien=id_bien_retour)
                    + "#accordion-gestionnaire"
                )
            if est_navigation_unifiee():
                return reponse_navigation('succes', destination_navigation(url_for("gestionnaires.gestionnaires_liste")))
            return redirect(url_for("gestionnaires.gestionnaires_liste"))
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _rendre_fiche(
                "gestionnaires_form.html", fiche_etat_saisie='refus',
                gestionnaire=dict(f),
                action="Ajouter",
                types_mandat=TYPES_MANDAT,
                formes_juridiques=FORMES_JURIDIQUES,
                retour=retour,
                id_bien_retour=id_bien_retour,
            )
        except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier('gestionnaire:enregistrer:nouveau', url_for('gestionnaires.gestionnaires_ajouter'), url_for('gestionnaires.gestionnaires_liste'))
        except Exception as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier('gestionnaire:enregistrer:nouveau', url_for('gestionnaires.gestionnaires_ajouter'), url_for('gestionnaires.gestionnaires_liste'))

    return _rendre_fiche(
        "gestionnaires_form.html",
        gestionnaire=None,
        action="Ajouter",
        types_mandat=TYPES_MANDAT,
        formes_juridiques=FORMES_JURIDIQUES,
        retour=retour,
        id_bien_retour=id_bien_retour,
    )

def _biens_mandatables(id_gestionnaire):
    """Documentation retirée de la version publique."""
    id_societe = session.get('id_societe')
    tous = get_biens(id_societe) if id_societe else get_biens()
    deja_mandates = {
        b['id_bien'] for b in get_biens_par_gestionnaire(id_gestionnaire, actifs_seulement=True)
    }
    return [b for b in tous if b.get('id_bien') not in deja_mandates]

@bp.route("/gestionnaires/<id_gestionnaire>")
def gestionnaire_detail(id_gestionnaire):
    """Documentation retirée de la version publique."""
    gestionnaire = get_gestionnaire(id_gestionnaire)
    if not gestionnaire:
        abort(404)

    biens_mandates = get_biens_par_gestionnaire(id_gestionnaire, actifs_seulement=False)
    versements = get_versements_gestionnaire_par_gest(id_gestionnaire)

    for _v in versements:
        _v['ecart_info'] = calculer_ecart_versement(_v)
    documents = get_documents(type_entite="gestionnaire", id_entite=id_gestionnaire)

    locataires_lies = get_locataires_par_gestionnaire(id_gestionnaire)
    baux_actifs = get_baux_actifs_par_gestionnaire(id_gestionnaire)
    regularisations_liees = get_regularisations_par_gestionnaire(id_gestionnaire)

    biens_mandatables = _biens_mandatables(id_gestionnaire)

    return _rendre_fiche(
        "gestionnaire_detail.html",
        gestionnaire=gestionnaire,
        biens_mandates=biens_mandates,
        versements=versements,
        documents=documents,
        types_docs=TYPES_DOCS_GESTIONNAIRE,

        locataires_lies=locataires_lies,
        baux_actifs=baux_actifs,
        regularisations_liees=regularisations_liees,

        biens_mandatables=biens_mandatables,
        types_mandat=TYPES_MANDAT,
    )

@bp.route("/gestionnaires/<id_gestionnaire>/modifier", methods=["GET", "POST"])
def gestionnaires_modifier(id_gestionnaire):
    """Documentation retirée de la version publique."""
    gestionnaire = get_gestionnaire(id_gestionnaire)
    if not gestionnaire:
        abort(404)

    if request.method == "POST":
        f = request.form
        try:
            donnees = _form_to_dict(f, actuel=gestionnaire)
            for _avert_iban in _controler_iban_saisi(donnees):
                flash(_avert_iban, "warning")
            update_gestionnaire(id_gestionnaire, donnees)
            flash("Gestionnaire mis à jour.", "success")
            if est_navigation_unifiee():
                return reponse_navigation('succes', url_for("gestionnaires.gestionnaire_detail",
                        id_gestionnaire=id_gestionnaire))
            return redirect(
                url_for("gestionnaires.gestionnaire_detail",
                        id_gestionnaire=id_gestionnaire)
            )
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _rendre_fiche(
                "gestionnaires_form.html", fiche_etat_saisie='refus',
                gestionnaire=dict(f),
                action="Modifier",
                types_mandat=TYPES_MANDAT,
                formes_juridiques=FORMES_JURIDIQUES,
                retour="",
                id_bien_retour="",
            )
        except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier(f'gestionnaire:enregistrer:{id_gestionnaire}', url_for('gestionnaires.gestionnaires_modifier', id_gestionnaire=id_gestionnaire), url_for('gestionnaires.gestionnaires_modifier', id_gestionnaire=id_gestionnaire))
        except Exception as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier(f'gestionnaire:enregistrer:{id_gestionnaire}', url_for('gestionnaires.gestionnaires_modifier', id_gestionnaire=id_gestionnaire), url_for('gestionnaires.gestionnaires_modifier', id_gestionnaire=id_gestionnaire))

    return _rendre_fiche(
        "gestionnaires_form.html",
        gestionnaire=gestionnaire,
        action="Modifier",
        types_mandat=TYPES_MANDAT,
        formes_juridiques=FORMES_JURIDIQUES,
        retour="",
        id_bien_retour="",
    )

@bp.route("/gestionnaires/<id_gestionnaire>/supprimer", methods=["POST"])
def gestionnaires_supprimer(id_gestionnaire):
    objet = get_gestionnaire(id_gestionnaire)
    if not objet:
        abort(404)
    cle = f'gestionnaire:supprimer:{id_gestionnaire}'
    action = url_for('gestionnaires.gestionnaires_supprimer', id_gestionnaire=id_gestionnaire)
    consultation = url_for('gestionnaires.gestionnaire_detail', id_gestionnaire=id_gestionnaire)
    try:
        succes, raison = delete_gestionnaire(id_gestionnaire)
    except Exception:
        _LOGGER.error('Résultat de suppression à vérifier', exc_info=True)
        return resultat_a_verifier(cle, action, consultation)
    if not succes:
        return _refus_operation(cle, action, raison, redirect(consultation))
    flash('Gestionnaire supprimé.', 'success')
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination_navigation(url_for('gestionnaires.gestionnaires_liste')))
    return redirect(url_for('gestionnaires.gestionnaires_liste'))

def _redirection_apres_mandat_gestionnaire(id_bien, id_gestionnaire):
    """Documentation retirée de la version publique."""
    retour = request.form.get("retour", "").strip()
    if retour == "gestionnaire_detail" and id_gestionnaire:
        return redirect(
            url_for("gestionnaires.gestionnaire_detail", id_gestionnaire=id_gestionnaire)
        )
    return redirect(
        url_for("biens.biens_modifier", id_bien=id_bien) + "#accordion-gestionnaire"
    )

@bp.route("/biens/<id_bien>/gestionnaires/lier", methods=["POST"])
def biens_gestionnaires_lier(id_bien):
    if not get_bien(id_bien):
        abort(404)
    id_gestionnaire = request.form.get('id_gestionnaire', '').strip()
    date_debut = request.form.get('date_debut_mandat', '').strip()
    notes = request.form.get('notes_mandat', '').strip()
    type_mandat = request.form.get('type_mandat', 'gestion_locative').strip()
    cle = f'mandat:gestionnaire:lier:{id_bien}'
    action = url_for('gestionnaires.biens_gestionnaires_lier', id_bien=id_bien)
    retour = _redirection_apres_mandat_gestionnaire(id_bien, id_gestionnaire)
    if not id_gestionnaire:
        return _refus_operation(cle, action, 'Veuillez sélectionner un gestionnaire.', retour)
    if not date_debut:
        return _refus_operation(cle, action, 'La date de début du mandat est obligatoire.', retour)
    try:
        lier_bien_gestionnaire(id_bien, id_gestionnaire, date_debut, type_mandat, notes)
    except ValueError as erreur:

        return _refus_operation(cle, action, message_pour_utilisateur(erreur), retour)
    except Exception:
        _LOGGER.error('Résultat du mandat à vérifier', exc_info=True)
        return resultat_a_verifier(cle, action, url_for('biens.biens_modifier', id_bien=id_bien))
    flash('Gestionnaire rattaché à ce bien.', 'success')
    if est_navigation_unifiee():
        return reponse_navigation('succes', retour.location)
    return retour

@bp.route("/biens/<id_bien>/gestionnaires/<id_gestionnaire>/delier", methods=["POST"])
def biens_gestionnaires_delier(id_bien, id_gestionnaire):
    if not get_bien(id_bien) or not get_gestionnaire(id_gestionnaire):
        abort(404)
    date_debut = request.form.get('date_debut_mandat', '').strip()
    if date_debut == 'None':
        date_debut = ''
    cle = f'mandat:gestionnaire:delier:{id_bien}:{id_gestionnaire}:{date_debut}'
    action = url_for('gestionnaires.biens_gestionnaires_delier', id_bien=id_bien, id_gestionnaire=id_gestionnaire)
    consultation = url_for('biens.biens_modifier', id_bien=id_bien) + '#accordion-gestionnaire'
    if not date_debut:
        return _refus_operation(cle, action, 'Date de début du mandat introuvable.', redirect(consultation))
    try:
        ok = delier_bien_gestionnaire(id_bien, id_gestionnaire, date_debut, date.today().isoformat())
    except Exception:
        _LOGGER.error('Résultat de résiliation à vérifier', exc_info=True)
        return resultat_a_verifier(cle, action, consultation)
    if not ok:

        return resultat_a_verifier(cle, action, consultation)
    flash('Mandat résilié.', 'success')
    if est_navigation_unifiee():
        return reponse_navigation('succes', consultation)
    return redirect(consultation)

def _controler_iban_saisi(donnees: dict) -> list[str]:
    """Documentation retirée de la version publique."""
    iban = donnees.get('iban') or ''
    if not iban:
        return []
    from services.validations_metier import (
        valider_checksum_iban, valider_cle_rib_francaise,
    )
    s = re.sub(r'\s', '', iban).upper()
    if not valider_checksum_iban(s):
        raise RefusMetier(
            f"IBAN « {iban} » invalide (échec du contrôle mod-97). "
            "Vérifiez-le chiffre à chiffre — rien n'a été enregistré."
        )
    if s.startswith(('FR', 'MC')):
        if not valider_cle_rib_francaise(s):
            raise RefusMetier(
                f"IBAN « {iban} » : longueur invalide (un IBAN {s[:2]} "
                "fait 27 caractères) ou clé RIB incohérente (le contrôle "
                "interne banque/guichet/compte échoue alors que la clé "
                "IBAN passe — saisie très probablement erronée). "
                "Vérifiez-le chiffre à chiffre — rien n'a été enregistré."
            )
        if s.startswith('MC'):
            return [
                f"IBAN monégasque « {iban} » : clés de contrôle vérifiées "
                "(mod-97 et clé RIB), mais compte hors France — "
                "contrôlez-le avant tout virement."
            ]
        return []
    return [
        f"IBAN « {iban} » non français ({s[:2]}) : la double vérification "
        "(clé RIB) n'est pas possible. Contrôlez-le chiffre à chiffre "
        "avant tout virement."
    ]

def _form_to_dict(f, actuel=AUCUNE) -> dict:
    """Documentation retirée de la version publique."""
    choix = resoudre_choix(f, LISTES_GESTIONNAIRES, actuel=actuel, defauts=DEFAUTS_CREATION_GESTIONNAIRES)

    taux = taux_saisi(f, "taux_honoraires_pct", "Taux honoraires (%)")
    forfait = centimes_saisis(f, "forfait_honoraires_centimes", "Forfait honoraires (€/mois)")
    return {
        "nom":                       (f.get("nom") or "").strip(),
        "forme_juridique":           choix["forme_juridique"],
        "siret":                     (f.get("siret") or "").strip(),
        "contact_principal":         (f.get("contact_principal") or "").strip(),
        "contact_fonction":          (f.get("contact_fonction") or "").strip(),
        "telephone":                 (f.get("telephone") or "").strip(),
        "email":                     (f.get("email") or "").strip(),
        "adresse":                   (f.get("adresse") or "").strip(),
        "portail_url":               (f.get("portail_url") or "").strip(),
        "portail_identifiant":       (f.get("portail_identifiant") or "").strip(),
        "iban":                      (f.get("iban") or "").strip(),
        "bic":                       (f.get("bic") or "").strip(),

        "taux_honoraires_pct":       nul_conserve(f, "taux_honoraires_pct", actuel, taux),

        "forfait_honoraires_centimes": nul_conserve(f, "forfait_honoraires_centimes", actuel, forfait),
        "date_debut_relation":       (f.get("date_debut_relation") or "").strip(),
        "date_fin_relation":         (f.get("date_fin_relation") or "").strip(),
        "notes":                     (f.get("notes") or "").strip(),
        "statut":                    choix["statut"],
    }

def get_versements_gestionnaire_par_gest(id_gestionnaire: str) -> list:
    """Documentation retirée de la version publique."""
    from db.core import fetchall as _fetchall
    return _fetchall(
        """
        SELECT v.*, b.adresse_complete
        FROM versements_gestionnaire v
        JOIN biens b ON v.id_bien = b.id_bien
        WHERE v.id_gestionnaire = ?
        ORDER BY v.date_versement DESC
        """,
        (id_gestionnaire,),
    )
