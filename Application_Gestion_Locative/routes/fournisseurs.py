"""Documentation retirée de la version publique."""
import logging
import sqlite3

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, abort,
)

from database import get_biens, get_societes, get_bien, get_societe
from db.choix_formulaire import (
    AUCUNE, resoudre_choix, construire_choix, nul_conserve, liste_entites, libelle_lien_actuel, LISTES_FOURNISSEURS,
    DEFAUTS_CREATION_FOURNISSEURS, LISTES_CONTRATS, DEFAUTS_CREATION_CONTRATS, LIBELLE_AUCUN_BIEN, LIBELLE_AUCUNE_SOCIETE,
    centimes_saisis, entier_saisi,
)
from db.fournisseurs import (
    FAMILLES_FOURNISSEUR,
    STATUTS_CONTRAT,
    get_fournisseurs,
    get_fournisseur,
    add_fournisseur,
    update_fournisseur,
    archive_fournisseur,
    get_contrats,
    get_contrat,
    add_contrat,
    update_contrat,
    archive_contrat,
    evaluer_alerte_contrat,
)
from services.carte_interne import est_carte_interne, refus_carte_interne
from routes._patrimoine_contextuel import resultat_a_verifier as _resultat_a_verifier_carte
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation
from helpers_flash import flash_db_error
from services.refus_metier import message_pour_utilisateur

bp = Blueprint("fournisseurs", __name__)

_LOGGER = logging.getLogger(__name__)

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
    entite = 'contrat' if template == 'contrat_fournisseur_form.html' else 'fournisseur'
    identifiant = (request.view_args or {}).get('id_' + entite)
    persistant = (get_contrat(identifiant) if entite == 'contrat' else get_fournisseur(identifiant)) if identifiant else None
    libelle = {'fournisseur': 'Fournisseurs', 'contrat': 'Contrats fournisseurs'}[entite]
    titre = (persistant or {}).get('nom') or (persistant or {}).get('objet') or libelle
    retour = url_for('fournisseurs.fournisseurs_liste')
    if entite == 'contrat' and persistant:
        retour = url_for('fournisseurs.fournisseurs_liste', id_fournisseur=persistant['id_fournisseur'])
    filtre = contexte.get('fournisseur_filtre')
    if filtre:
        titre = 'Contrats de ' + filtre['nom']
    contexte['fiche_mode'] = ('lecture' if request.method == 'GET' and (
        template.endswith('_liste.html') or template.endswith('_detail.html')
        or (persistant and request.args.get('vue_fiche') == 'lecture')) else 'edition')
    contexte['fiche_contexte'] = {'chemin': ['Interlocuteurs', libelle], 'titre': titre,
                                  'retour_url': retour, 'retour_libelle': 'Fournisseurs et contrats'}
    if fiche_etat_saisie in ('refus', 'a_verifier') and est_navigation_unifiee():
        return reponse_navigation(fiche_etat_saisie, contexte['fiche_contexte']['retour_url'])
    contexte['fiche_etat_saisie'] = fiche_etat_saisie
    contexte['fiche_cle'] = entite + ':enregistrer:' + (str(identifiant) if identifiant else 'nouveau')
    contexte['fiche_action_url'] = url_for(request.endpoint, **(request.view_args or {}))
    contexte['fiche_tiers_persistant'] = persistant

    if template == 'fournisseur_form.html':
        contexte['choix'] = construire_choix(LISTES_FOURNISSEURS, contexte.get('fournisseur'), persistant)
    elif template == 'contrat_fournisseur_form.html':
        contrat = contexte.get('contrat')
        contexte['choix'] = construire_choix(
            _listes_contrat(contexte.get('biens', []), contexte.get('societes', []), True), contrat, persistant,
            {'id_bien': libelle_lien_actuel((persistant or {}).get('id_bien'), get_bien, _libelle_bien, ' (bien archivé)'),
             'id_societe': libelle_lien_actuel((persistant or {}).get('id_societe'), get_societe,
                                               lambda s: s['nom_societe'] or s['id_societe'], ' (société archivée)')})
    return render_template(template, **contexte)

@bp.route("/fournisseurs")
def fournisseurs_liste():
    """Documentation retirée de la version publique."""
    filtre_famille = request.args.get("famille", "")
    filtre_statut = request.args.get("statut", "")
    filtre_fournisseur = request.args.get("id_fournisseur", "")

    contrats = get_contrats(
        id_fournisseur=filtre_fournisseur or None,
        famille=filtre_famille or None,
        statut=filtre_statut or None,
        archives=False,
    )
    for c in contrats:
        c["rattachement_nom"] = c.get("bien_nom") if c.get("id_bien") else c.get("societe_nom")
        c["alerte"] = evaluer_alerte_contrat(c.get("date_echeance"), c.get("preavis_jours"))

    fournisseurs = get_fournisseurs(archives=False)
    fournisseur_filtre = get_fournisseur(filtre_fournisseur) if filtre_fournisseur else None
    if filtre_fournisseur and not fournisseur_filtre:
        abort(404)

    return _rendre_fiche(
        "fournisseurs_liste.html",
        contrats=contrats,
        fournisseurs=fournisseurs,
        familles=FAMILLES_FOURNISSEUR,
        statuts=STATUTS_CONTRAT,
        filtre_famille=filtre_famille,
        filtre_statut=filtre_statut,
        filtre_fournisseur=filtre_fournisseur,
        fournisseur_filtre=fournisseur_filtre,
    )

@bp.route("/fournisseurs/ajouter", methods=["GET", "POST"])
def fournisseurs_ajouter():
    """Documentation retirée de la version publique."""
    if request.method == "POST":
        try:
            donnees = _form_fournisseur(request.form)
            add_fournisseur(donnees)
            flash(f"Fournisseur « {donnees.get('nom', '')} » créé.", "success")
            if est_navigation_unifiee():
                return reponse_navigation('succes', destination_navigation(url_for("fournisseurs.fournisseurs_liste")))
            return redirect(url_for("fournisseurs.fournisseurs_liste"))
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _rendre_fiche(
                "fournisseur_form.html", fiche_etat_saisie='refus',
                fournisseur=dict(request.form),
                action="Ajouter",
                familles=FAMILLES_FOURNISSEUR,
            )
        except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier('fournisseur:enregistrer:nouveau', url_for('fournisseurs.fournisseurs_ajouter'), url_for('fournisseurs.fournisseurs_liste'))
        except Exception as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier('fournisseur:enregistrer:nouveau', url_for('fournisseurs.fournisseurs_ajouter'), url_for('fournisseurs.fournisseurs_liste'))

    return _rendre_fiche(
        "fournisseur_form.html",
        fournisseur=None,
        action="Ajouter",
        familles=FAMILLES_FOURNISSEUR,
    )

@bp.route("/fournisseurs/<id_fournisseur>/modifier", methods=["GET", "POST"])
def fournisseurs_modifier(id_fournisseur):
    """Documentation retirée de la version publique."""
    fournisseur = get_fournisseur(id_fournisseur)
    if not fournisseur:
        abort(404)

    if request.method == "POST":
        try:

            donnees = _form_fournisseur(request.form, actuel=fournisseur)
            update_fournisseur(id_fournisseur, donnees)
            flash("Fournisseur mis à jour.", "success")
            if est_navigation_unifiee():
                return reponse_navigation('succes', destination_navigation(url_for("fournisseurs.fournisseurs_liste")))
            return redirect(url_for("fournisseurs.fournisseurs_liste"))
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _rendre_fiche(
                "fournisseur_form.html", fiche_etat_saisie='refus',
                fournisseur=dict(request.form),
                action="Modifier",
                familles=FAMILLES_FOURNISSEUR,
            )
        except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier(f'fournisseur:enregistrer:{id_fournisseur}', url_for('fournisseurs.fournisseurs_modifier', id_fournisseur=id_fournisseur), url_for('fournisseurs.fournisseurs_modifier', id_fournisseur=id_fournisseur))
        except Exception as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier(f'fournisseur:enregistrer:{id_fournisseur}', url_for('fournisseurs.fournisseurs_modifier', id_fournisseur=id_fournisseur), url_for('fournisseurs.fournisseurs_modifier', id_fournisseur=id_fournisseur))

    return _rendre_fiche(
        "fournisseur_form.html",
        fournisseur=fournisseur,
        action="Modifier",
        familles=FAMILLES_FOURNISSEUR,
    )

@bp.route("/fournisseurs/<id_fournisseur>/archiver", methods=["POST"])
def fournisseurs_archiver(id_fournisseur):
    """Documentation retirée de la version publique."""
    fournisseur = get_fournisseur(id_fournisseur)
    if not fournisseur:
        abort(404)
    try:
        archive_fournisseur(id_fournisseur)
        flash("Fournisseur archivé.", "success")
    except Exception as exc:
        _LOGGER.error('Archivage tiers à vérifier', exc_info=True)
        return resultat_a_verifier(f'fournisseur:archiver:{id_fournisseur}', url_for('fournisseurs.fournisseurs_archiver', id_fournisseur=id_fournisseur), url_for('fournisseurs.fournisseurs_liste'))
    return redirect(url_for("fournisseurs.fournisseurs_liste"))

@bp.route("/fournisseurs/contrats/ajouter", methods=["GET", "POST"])
def contrats_ajouter():
    """Documentation retirée de la version publique."""
    fournisseurs = get_fournisseurs(archives=False)
    biens = get_biens()
    societes = get_societes()

    contrat_initial = None
    if request.args.get('id_fournisseur'):
        fournisseur_initial = get_fournisseur(request.args['id_fournisseur'])
        if not fournisseur_initial:
            abort(404)
        contrat_initial = {'id_fournisseur': fournisseur_initial['id_fournisseur']}

    if request.method == "POST":
        try:
            donnees = _form_contrat(request.form, biens, societes)
            add_contrat(donnees)
            flash("Contrat créé.", "success")
            if est_navigation_unifiee():
                return reponse_navigation('succes', destination_navigation(url_for("fournisseurs.fournisseurs_liste")))
            return redirect(url_for("fournisseurs.fournisseurs_liste"))
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _rendre_fiche(
                "contrat_fournisseur_form.html", fiche_etat_saisie='refus',
                contrat=dict(request.form), action="Ajouter",
                fournisseurs=fournisseurs, biens=biens, societes=societes,
                statuts=STATUTS_CONTRAT,
            )
        except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier('contrat:enregistrer:nouveau', url_for('fournisseurs.contrats_ajouter'), url_for('fournisseurs.fournisseurs_liste'))
        except Exception as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier('contrat:enregistrer:nouveau', url_for('fournisseurs.contrats_ajouter'), url_for('fournisseurs.fournisseurs_liste'))

    return _rendre_fiche(
        "contrat_fournisseur_form.html",
        contrat=contrat_initial, action="Ajouter",
        fournisseurs=fournisseurs, biens=biens, societes=societes,
        statuts=STATUTS_CONTRAT,
    )

@bp.route("/fournisseurs/contrats/<id_contrat>/modifier", methods=["GET", "POST"])
def contrats_modifier(id_contrat):
    """Documentation retirée de la version publique."""
    contrat = get_contrat(id_contrat)
    if not contrat:
        abort(404)
    fournisseurs = get_fournisseurs(archives=False)
    fournisseur_courant = get_fournisseur(contrat['id_fournisseur'])
    if fournisseur_courant and not any(f['id_fournisseur'] == fournisseur_courant['id_fournisseur'] for f in fournisseurs):
        fournisseurs.insert(0, fournisseur_courant)
    biens = get_biens()
    societes = get_societes()

    if request.method == "POST":
        try:

            donnees = _form_contrat(request.form, biens, societes, actuel=contrat)
            if 'id_fournisseur' not in request.form:
                donnees.pop('id_fournisseur', None)
            update_contrat(id_contrat, donnees)
            flash("Contrat mis à jour.", "success")
            if est_navigation_unifiee():
                return reponse_navigation('succes', destination_navigation(url_for("fournisseurs.fournisseurs_liste")))
            return redirect(url_for("fournisseurs.fournisseurs_liste"))
        except ValueError as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _rendre_fiche(
                "contrat_fournisseur_form.html", fiche_etat_saisie='refus',
                contrat=dict(request.form), action="Modifier",
                fournisseurs=fournisseurs, biens=biens, societes=societes,
                statuts=STATUTS_CONTRAT,
            )
        except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier(f'contrat:enregistrer:{id_contrat}', url_for('fournisseurs.contrats_modifier', id_contrat=id_contrat), url_for('fournisseurs.contrats_modifier', id_contrat=id_contrat))
        except Exception as exc:
            _LOGGER.error('Résultat tiers à vérifier', exc_info=True)
            return resultat_a_verifier(f'contrat:enregistrer:{id_contrat}', url_for('fournisseurs.contrats_modifier', id_contrat=id_contrat), url_for('fournisseurs.contrats_modifier', id_contrat=id_contrat))

    return _rendre_fiche(
        "contrat_fournisseur_form.html",
        contrat=contrat, action="Modifier",
        fournisseurs=fournisseurs, biens=biens, societes=societes,
        statuts=STATUTS_CONTRAT,
    )

@bp.route("/fournisseurs/contrats/<id_contrat>/archiver", methods=["POST"])
def contrats_archiver(id_contrat):
    """Documentation retirée de la version publique."""
    contrat = get_contrat(id_contrat)
    if not contrat:
        abort(404)
    try:
        archive_contrat(id_contrat)
        flash("Contrat archivé.", "success")
    except Exception as exc:
        _LOGGER.error('Archivage tiers à vérifier', exc_info=True)
        return resultat_a_verifier(f'contrat:archiver:{id_contrat}', url_for('fournisseurs.contrats_archiver', id_contrat=id_contrat), url_for('fournisseurs.fournisseurs_liste'))
    return redirect(url_for("fournisseurs.fournisseurs_liste"))

@bp.app_template_global()
def get_contrats_fournisseurs_bien(id_bien):
    """Documentation retirée de la version publique."""
    return get_contrats(id_bien=id_bien, archives=False)

def _form_fournisseur(f, actuel=AUCUNE) -> dict:
    """Documentation retirée de la version publique."""
    choix = resoudre_choix(f, LISTES_FOURNISSEURS, actuel=actuel, defauts=DEFAUTS_CREATION_FOURNISSEURS)
    return {
        "nom":               (f.get("nom") or "").strip(),
        "famille":           choix["famille"],
        "contact_principal": (f.get("contact_principal") or "").strip(),
        "telephone":         (f.get("telephone") or "").strip(),
        "email":             (f.get("email") or "").strip(),
        "portail_url":       (f.get("portail_url") or "").strip(),
        "notes":             (f.get("notes") or "").strip(),
    }

def _libelle_bien(b):
    return b.get('adresse_complete') or b['id_bien']

def _listes_contrat(biens, societes, avec_liens):
    """Documentation retirée de la version publique."""
    listes = dict(LISTES_CONTRATS)
    if avec_liens:
        listes['id_bien'] = liste_entites(biens, 'id_bien', _libelle_bien, LIBELLE_AUCUN_BIEN)
        listes['id_societe'] = liste_entites(societes, 'id_societe', lambda s: s['nom_societe'] or s['id_societe'],
                                             LIBELLE_AUCUNE_SOCIETE)
    return listes

def _form_contrat(f, biens=(), societes=(), actuel=AUCUNE) -> dict:
    """Documentation retirée de la version publique."""
    choix = resoudre_choix(f, _listes_contrat(biens, societes, actuel is not AUCUNE), actuel=actuel,
                           defauts=DEFAUTS_CREATION_CONTRATS)
    return {
        "id_fournisseur":       (f.get("id_fournisseur") or "").strip(),
        "id_bien":               choix["id_bien"] if "id_bien" in choix else (f.get("id_bien") or "").strip(),
        "id_societe":            choix["id_societe"] if "id_societe" in choix else (f.get("id_societe") or "").strip(),
        "objet":                 (f.get("objet") or "").strip(),
        "reference":              (f.get("reference") or "").strip(),
        "date_debut":            (f.get("date_debut") or "").strip(),
        "date_echeance":         (f.get("date_echeance") or "").strip(),

        "preavis_jours":         nul_conserve(f, "preavis_jours", actuel, entier_saisi(f, "preavis_jours", "Préavis (jours)")),
        "reconduction_tacite":   f.get("reconduction_tacite") or "",

        "montant_annuel_cents": nul_conserve(f, "montant_annuel_cents", actuel,
                                             centimes_saisis(f, "montant_annuel_cents", "Montant annuel")),
        "statut":                choix["statut"],
        "notes":                 (f.get("notes") or "").strip(),
    }
