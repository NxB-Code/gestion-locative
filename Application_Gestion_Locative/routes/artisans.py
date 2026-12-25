"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory

from database import (
    get_artisans, get_artisan, get_metiers_artisans, increment_intervention_artisan,
    get_biens, execute, enregistrer_action, archiver_entite,
    METIERS_ARTISAN,
    TYPES_DOCS_ARTISAN, get_documents,
)
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file
import os, re, logging, sqlite3
from datetime import date, datetime, timedelta
from helpers_flash import flash_db_error
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation
from services.carte_interne import est_carte_interne, refus_carte_interne, verification_carte_interne

from db.choix_formulaire import ChoixRefuse, resoudre_choix, construire_choix, nul_conserve, LISTES_ARTISANS, DEFAUTS_CREATION_ARTISANS

bp = Blueprint('artisans', __name__)

def _filtres_retour():
    return {k: request.args[k] for k in ('q', 'page', 'metier') if request.args.get(k)}

def _action_fiche():
    return url_for(request.endpoint, **(request.view_args or {}), **_filtres_retour())

def _cle_fiche():
    action = request.endpoint.rsplit('_', 1)[-1]
    return 'artisans-' + action + '-' + str((request.view_args or {}).get('id_artisan', 'nouveau'))

def _retour_liste():
    return destination_navigation(url_for('artisans.artisans_liste', **_filtres_retour()))

def _refuser_choix(refus, artisan, action):
    """Documentation retirée de la version publique."""
    if est_navigation_unifiee():
        return reponse_navigation('refus', messages=refus.erreurs)
    if est_carte_interne():
        return refus_carte_interne(_cle_fiche(), _action_fiche(), ' '.join(refus.erreurs))
    for erreur in refus.erreurs:
        flash(erreur, 'danger')
    return _rendre('artisans_form.html', artisan=artisan, action=action, tous_metiers=METIERS_ARTISAN)

def _rendre(template, **donnees):
    objet = donnees.get('artisan') or {}
    if template == 'artisans_form.html':

        persistant = get_artisan(objet['id_artisan']) if (
            donnees.get('action') == 'Modifier' and objet.get('id_artisan')) else None
        donnees['choix'] = construire_choix(LISTES_ARTISANS, objet or None, persistant)
    chemin = ['Artisans — liste globale']
    bien_id = objet.get('id_bien') or donnees.get('filtre_bien') or donnees.get('pre_bien')
    bien = next((b for b in donnees.get('biens', []) if b['id_bien'] == bien_id), None)
    societe = next((v for v in donnees.get('societes', [])
                    if v['id_societe'] == donnees.get('filtre_societe')), None)
    if societe:
        chemin = [societe.get('nom_societe') or societe['id_societe']]
    if bien:
        chemin = [bien.get('id_societe') or 'Société non renseignée',
                  bien['id_bien'] + ' · ' + (bien.get('adresse_complete') or '')]
    if objet.get('id_artisan'):
        chemin.append(str(objet['id_artisan']))
    titre = 'Artisans'
    if donnees.get('action'):
        titre = objet.get('nom') or objet.get('description') or objet.get('nature') or ('Nouvelle fiche' if donnees['action'] == 'Ajouter' else 'Artisans')
    lecture = (donnees.get('action') == 'Modifier' and request.method == 'GET'
               and request.args.get('vue_fiche') == 'lecture')
    contexte = {'chemin': chemin, 'titre': titre}
    if donnees.get('action'):
        contexte.update(retour_url=_retour_liste(), retour_libelle='Retour à la liste')
    return render_template(template, **donnees, fiche_contexte=contexte,
                           fiche_mode='lecture' if lecture or not donnees.get('action') else 'edition',
                           fiche_action=_action_fiche(), fiche_cle=_cle_fiche(),
                           fiche_filtres=_filtres_retour(), fiche_retour=_retour_liste(),
                           fiche_etat='propre')

@bp.route('/artisans')
def artisans_liste():
    page          = safe_int(request.args.get('page'), 1)
    recherche     = request.args.get('q', '').strip()
    filtre_metier = request.args.get('metier', '')
    artisans_all  = get_artisans(filtre_metier if filtre_metier else None)
    metiers       = get_metiers_artisans()
    biens         = get_biens()
    if recherche:
        r = recherche.lower()
        artisans_all = [a for a in artisans_all
                        if r in (a.get('nom') or '').lower()
                        or r in (a.get('metier') or '').lower()
                        or r in (a.get('telephone') or '').lower()
                        or r in (a.get('email') or '').lower()]
    artisans, pg = paginer(artisans_all, page, par_page=25)
    return _rendre('artisans_liste.html',
                           artisans=artisans, pg=pg, metiers=metiers,
                           filtre_metier=filtre_metier,
                           tous_metiers=METIERS_ARTISAN,
                           biens=biens,
                           recherche=recherche, placeholder="Rechercher un artisan…")

@bp.route('/artisans/ajouter', methods=['GET', 'POST'])
def artisans_ajouter():
    if request.method == 'POST':
        import uuid
        f = request.form
        nom = f.get('nom','').strip()
        if not nom:
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Le nom de l’artisan est obligatoire."])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), "Le nom de l’artisan est obligatoire.")
            flash("Le nom de l'artisan est obligatoire.", 'danger')
            return _rendre('artisans_form.html',
                                   artisan=dict(request.form), action='Ajouter',
                                   tous_metiers=METIERS_ARTISAN)
        id_art = f"ART-{uuid.uuid4().hex[:8].upper()}"
        try:
            choix = resoudre_choix(f, LISTES_ARTISANS, defauts=DEFAUTS_CREATION_ARTISANS)
        except ChoixRefuse as refus:
            return _refuser_choix(refus, dict(request.form), 'Ajouter')
        try:
            execute("""INSERT INTO artisans
                       (id_artisan, nom, metier, telephone, email, adresse,
                        note_perso, nb_interventions, derniere_intervention, notes)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""", (
                id_art,
                nom,
                choix['metier'],
                f.get('telephone',''),
                f.get('email',''),
                f.get('adresse',''),
                int(f.get('note_perso') or 0),
                0,
                '',
                f.get('notes',''),
            ))
            flash(f"Artisan « {f.get('nom','')} » ajouté.", 'success')
            return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())
        except sqlite3.IntegrityError as e:
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité."])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), "Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité.")
            flash_db_error(e, "cet artisan")
            return _rendre('artisans_form.html',
                                   artisan=dict(request.form), action='Ajouter',
                                   tous_metiers=METIERS_ARTISAN)
        except sqlite3.OperationalError as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie.", _retour_liste())
            flash_db_error(e, "cet artisan")
            return _rendre('artisans_form.html',
                                   artisan=dict(request.form), action='Ajouter',
                                   tous_metiers=METIERS_ARTISAN)
        except Exception as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération.", _retour_liste())
            logging.critical(f"Erreur inattendue ajout artisan : {e}", exc_info=True)
            flash("Une erreur inattendue s'est produite. Contactez l'administrateur.", 'danger')
    return _rendre('artisans_form.html',
                           artisan=None, action='Ajouter',
                           tous_metiers=METIERS_ARTISAN)

@bp.route('/artisans/<id_artisan>/modifier', methods=['GET', 'POST'])
def artisans_modifier(id_artisan):
    artisan = get_artisan(id_artisan)
    if not artisan: abort(404)
    if request.method == 'POST':
        f = request.form
        nom = f.get('nom','').strip()
        if not nom:
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Le nom de l’artisan est obligatoire."])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), "Le nom de l’artisan est obligatoire.")
            flash("Le nom de l'artisan est obligatoire.", 'danger')
            return _rendre('artisans_form.html',
                                   artisan={**dict(request.form), "id_artisan": id_artisan}, action='Modifier',
                                   tous_metiers=METIERS_ARTISAN)
        try:
            choix = resoudre_choix(f, LISTES_ARTISANS, actuel=artisan)
        except ChoixRefuse as refus:
            return _refuser_choix(refus, {**dict(request.form), "id_artisan": id_artisan}, 'Modifier')
        try:
            execute("""UPDATE artisans SET nom=?, metier=?, telephone=?, email=?,
                       adresse=?, note_perso=?, notes=?
                       WHERE id_artisan=?""", (
                nom,
                choix['metier'],
                f.get('telephone',''),
                f.get('email',''),
                f.get('adresse',''),

                nul_conserve(f, 'note_perso', artisan, int(f.get('note_perso') or 0), zero_affiche_vide=True),
                f.get('notes',''),
                id_artisan,
            ))
            flash('Artisan mis à jour.', 'success')
            return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())
        except sqlite3.IntegrityError as e:
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité."])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), "Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité.")
            flash_db_error(e, "cet artisan")
            return _rendre('artisans_form.html',
                                   artisan={**dict(request.form), "id_artisan": id_artisan}, action='Modifier',
                                   tous_metiers=METIERS_ARTISAN)
        except sqlite3.OperationalError as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie.", _retour_liste())
            flash_db_error(e, "cet artisan")
            return _rendre('artisans_form.html',
                                   artisan={**dict(request.form), "id_artisan": id_artisan}, action='Modifier',
                                   tous_metiers=METIERS_ARTISAN)
        except Exception as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération.", _retour_liste())
            logging.critical(f"Erreur inattendue modification artisan {id_artisan} : {e}", exc_info=True)
            flash("Une erreur inattendue s'est produite. Contactez l'administrateur.", 'danger')
    return _rendre('artisans_form.html',
                           artisan=artisan, action='Modifier',
                           tous_metiers=METIERS_ARTISAN)

@bp.route('/artisans/<id_artisan>/supprimer', methods=['POST'])
def artisans_supprimer(id_artisan):
    if not get_artisan(id_artisan):
        abort(404)
    try:
        archiver_entite('artisans', 'id_artisan', id_artisan)
        enregistrer_action('ARCHIVER', 'artisan', id_artisan, "Artisan archivé",
                           ip_source=request.remote_addr)
        flash('Artisan archivé.', 'success')
    except sqlite3.OperationalError as e:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["Le résultat de cette opération doit être vérifié dans la liste."])
        if est_carte_interne():
            return verification_carte_interne(_cle_fiche(), _action_fiche(), "Le résultat de cette opération doit être vérifié dans la liste.", _retour_liste())
        flash_db_error(e, "cet artisan")
    except Exception as e:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["Le résultat de cette opération doit être vérifié dans la liste."])
        if est_carte_interne():
            return verification_carte_interne(_cle_fiche(), _action_fiche(), "Le résultat de cette opération doit être vérifié dans la liste.", _retour_liste())
        logging.critical(f"Erreur inattendue archivage artisan {id_artisan} : {e}", exc_info=True)
        flash("Opération impossible. Veuillez réessayer.", 'danger')
    return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())

@bp.route('/artisans/<id_artisan>/intervention', methods=['POST'])
def artisans_intervention(id_artisan):
    """Documentation retirée de la version publique."""
    if not get_artisan(id_artisan):
        abort(404)
    try:
        increment_intervention_artisan(id_artisan)
        flash('Intervention enregistrée.', 'success')
    except sqlite3.OperationalError as e:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["Le résultat de cette opération doit être vérifié dans la liste."])
        if est_carte_interne():
            return verification_carte_interne(_cle_fiche(), _action_fiche(), "Le résultat de cette opération doit être vérifié dans la liste.", _retour_liste())
        flash_db_error(e, "cet artisan")
    except Exception as e:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["Le résultat de cette opération doit être vérifié dans la liste."])
        if est_carte_interne():
            return verification_carte_interne(_cle_fiche(), _action_fiche(), "Le résultat de cette opération doit être vérifié dans la liste.", _retour_liste())
        logging.critical(f"Erreur inattendue intervention artisan {id_artisan} : {e}", exc_info=True)
        flash("Une erreur inattendue s'est produite. Contactez l'administrateur.", 'danger')
    return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())

