"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory

from database import (
    get_sinistres, get_sinistre, get_alertes_sinistres, get_sinistres_stats,
    get_biens, get_bien, get_societes, execute, enregistrer_action, archiver_entite,
    NATURES_SINISTRE, STATUTS_SINISTRE,
)
from helpers import (
    paginer, safe_int, safe_float, save_uploaded_file, allowed_file,
    euros_to_cents, valider_montant_saisi,
)
import os, re, logging, sqlite3
from datetime import date, datetime, timedelta
from helpers_flash import flash_db_error
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation
from services.carte_interne import est_carte_interne, refus_carte_interne, verification_carte_interne
from services.refus_metier import RefusMetier, message_pour_utilisateur

from db.choix_formulaire import (
    ChoixRefuse, resoudre_choix, construire_choix, nul_conserve, liste_entites, libelle_lien_actuel, LISTES_SINISTRES,
    DEFAUTS_CREATION_SINISTRES, LIBELLE_CHOISIR_BIEN,
)

bp = Blueprint('sinistres', __name__)

def _valider_saisie_sinistre(formulaire):
    for champ, libelle in (('montant_estime', 'Montant estimé'),
                           ('montant_indemnise', 'Montant indemnisé')):
        valeur = formulaire.get(champ)
        valider_montant_saisi(valeur, libelle)

        if valeur and valeur.strip() and float(valeur) < 0:
            raise RefusMetier(f'{libelle} ne peut pas être négatif.')
    for champ, libelle in (('date_sinistre', 'Date du sinistre'),
                           ('date_declaration', 'Date de déclaration'),
                           ('date_cloture', 'Date de clôture')):
        valeur = formulaire.get(champ, '')
        if valeur:
            try:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', valeur):
                    raise ValueError
                date.fromisoformat(valeur)
            except ValueError:
                raise RefusMetier(f'{libelle} doit être une date valide au format AAAA-MM-JJ.') from None

def _filtres_retour():
    return {k: request.args[k] for k in ('q', 'page', 'bien', 'societe', 'statut') if request.args.get(k)}

def _action_fiche():
    return url_for(request.endpoint, **(request.view_args or {}), **_filtres_retour())

def _cle_fiche():
    action = request.endpoint.rsplit('_', 1)[-1]
    return 'sinistres-' + action + '-' + str((request.view_args or {}).get('id_sinistre', 'nouveau'))

def _retour_liste():
    return destination_navigation(url_for('sinistres.sinistres_liste', **_filtres_retour()))

def _libelle_bien(b):
    return b.get('adresse_complete') or b['id_bien']

def _listes_sinistre(biens):
    """Documentation retirée de la version publique."""
    return {**LISTES_SINISTRES,
            'id_bien': liste_entites(biens, 'id_bien', _libelle_bien, LIBELLE_CHOISIR_BIEN)}

def _refuser_choix(refus, sinistre, biens, action, pre_bien):
    """Documentation retirée de la version publique."""
    if est_navigation_unifiee():
        return reponse_navigation('refus', messages=refus.erreurs)
    if est_carte_interne():
        return refus_carte_interne(_cle_fiche(), _action_fiche(), ' '.join(refus.erreurs))
    for erreur in refus.erreurs:
        flash(erreur, 'danger')
    return _rendre('sinistres_form.html', sinistre=sinistre, biens=biens, action=action,
                   natures=NATURES_SINISTRE, statuts=STATUTS_SINISTRE, pre_bien=pre_bien,
                   today_iso=date.today().isoformat())

def _rendre(template, **donnees):
    objet = donnees.get('sinistre') or {}
    if template == 'sinistres_form.html':

        persistant = get_sinistre(objet['id_sinistre']) if (
            donnees.get('action') == 'Modifier' and objet.get('id_sinistre')) else None
        pre_bien = donnees.get('pre_bien')
        donnees['choix'] = construire_choix(
            _listes_sinistre(donnees.get('biens', [])), objet or ({'id_bien': pre_bien} if pre_bien else None), persistant,
            {'id_bien': libelle_lien_actuel((persistant or {}).get('id_bien'), get_bien, _libelle_bien, ' (bien archivé)')})
    chemin = ['Sinistres — liste globale']
    bien_id = objet.get('id_bien') or donnees.get('filtre_bien') or donnees.get('pre_bien')
    bien = next((b for b in donnees.get('biens', []) if b['id_bien'] == bien_id), None)
    if not bien and objet.get('id_bien'):
        bien = get_bien(objet['id_bien'])
    societe = next((v for v in donnees.get('societes', [])
                    if v['id_societe'] == donnees.get('filtre_societe')), None)
    if societe:
        chemin = [societe.get('nom_societe') or societe['id_societe']]
    if bien:
        chemin = [bien.get('id_societe') or 'Société non renseignée',
                  bien['id_bien'] + ' · ' + (bien.get('adresse_complete') or '')]
    if objet.get('id_sinistre'):
        chemin.append(str(objet['id_sinistre']))
    titre = 'Sinistres'
    if donnees.get('action'):
        titre = objet.get('nom') or objet.get('description') or objet.get('nature') or ('Nouvelle fiche' if donnees['action'] == 'Ajouter' else 'Sinistres')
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

@bp.route('/sinistres')
def sinistres_liste():
    page           = safe_int(request.args.get('page'), 1)
    recherche      = request.args.get('q', '').strip()
    filtre_bien    = request.args.get('bien', '')
    filtre_statut  = request.args.get('statut', '')
    filtre_societe = request.args.get('societe', '')
    tous_biens = get_biens()
    societes   = get_societes()
    bien_filtre = next((b for b in tous_biens if b['id_bien'] == filtre_bien), None)
    if filtre_bien and not bien_filtre:
        abort(404)
    if filtre_societe and not any(s['id_societe'] == filtre_societe for s in societes):
        abort(404)
    if bien_filtre and filtre_societe and bien_filtre['id_societe'] != filtre_societe:
        abort(404)
    sinistres_all = get_sinistres(filtre_bien if filtre_bien else None)
    if filtre_statut:
        sinistres_all = [s for s in sinistres_all if s['statut'] == filtre_statut]
    if filtre_societe:
        biens_soc = {b['id_bien'] for b in tous_biens if b['id_societe'] == filtre_societe}
        sinistres_all = [s for s in sinistres_all if s['id_bien'] in biens_soc]
    biens = [b for b in tous_biens if b['id_societe'] == filtre_societe] if filtre_societe else tous_biens
    stats = get_sinistres_stats()
    if recherche:
        r = recherche.lower()
        sinistres_all = [s for s in sinistres_all
                         if r in (s.get('id_bien') or '').lower()
                         or r in (s.get('nature') or '').lower()
                         or r in (s.get('description') or '').lower()
                         or r in (s.get('assureur') or '').lower()
                         or r in (s.get('num_declaration') or '').lower()]
    sinistres, pg = paginer(sinistres_all, page, par_page=25)
    return _rendre('sinistres_liste.html',
                           sinistres=sinistres, pg=pg, biens=biens, stats=stats,
                           filtre_bien=filtre_bien, filtre_statut=filtre_statut,
                           filtre_societe=filtre_societe,
                           societes=societes, statuts=STATUTS_SINISTRE,
                           recherche=recherche, placeholder="Rechercher un sinistre…")

@bp.route('/sinistres/ajouter', methods=['GET', 'POST'])
def sinistres_ajouter():
    biens = get_biens()
    pre_bien = request.args.get('id_bien', '')
    if pre_bien and not any(b['id_bien'] == pre_bien for b in biens):
        abort(404)
    if request.method == 'POST':
        import uuid
        f = request.form
        id_sin = f"SIN-{uuid.uuid4().hex[:10].upper()}"

        try:
            _valider_saisie_sinistre(f)
        except ValueError as exc:
            texte_refus = message_pour_utilisateur(exc)
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=[texte_refus])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), texte_refus)
            flash(texte_refus, 'danger')
            return _rendre('sinistres_form.html',
                                   sinistre=dict(request.form), biens=biens, action='Ajouter',
                                   natures=NATURES_SINISTRE, statuts=STATUTS_SINISTRE,
                                   pre_bien=pre_bien,
                                   today_iso=date.today().isoformat())
        try:
            choix = resoudre_choix(f, LISTES_SINISTRES, defauts=DEFAUTS_CREATION_SINISTRES)
        except ChoixRefuse as refus:
            return _refuser_choix(refus, dict(request.form), biens, 'Ajouter', pre_bien)
        try:
            execute("""INSERT INTO sinistres
                       (id_sinistre, id_bien, date_sinistre, nature, description,
                        assureur, num_declaration, montant_estime, montant_indemnise,
                        statut, date_declaration, date_cloture, notes)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                id_sin,
                f.get('id_bien',''),
                f.get('date_sinistre',''),
                choix['nature'],
                f.get('description',''),
                f.get('assureur',''),
                f.get('num_declaration',''),
                euros_to_cents(f.get('montant_estime')),
                euros_to_cents(f.get('montant_indemnise')),
                choix['statut'],
                f.get('date_declaration',''),
                f.get('date_cloture',''),
                f.get('notes',''),
            ))
            flash('Sinistre enregistré.', 'success')
            return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())
        except sqlite3.IntegrityError as e:
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité."])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), "Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité.")
            flash_db_error(e, "ce sinistre")
            return _rendre('sinistres_form.html',
                                   sinistre=dict(request.form), biens=biens, action='Ajouter',
                                   natures=NATURES_SINISTRE, statuts=STATUTS_SINISTRE,
                                   pre_bien=pre_bien,
                                   today_iso=date.today().isoformat())
        except sqlite3.OperationalError as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie.", _retour_liste())
            flash_db_error(e, "ce sinistre")
            return _rendre('sinistres_form.html',
                                   sinistre=dict(request.form), biens=biens, action='Ajouter',
                                   natures=NATURES_SINISTRE, statuts=STATUTS_SINISTRE,
                                   pre_bien=pre_bien,
                                   today_iso=date.today().isoformat())
        except Exception as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération.", _retour_liste())
            logging.critical(f"Erreur inattendue ajout sinistre : {e}", exc_info=True)
            flash("Une erreur inattendue s'est produite. Contactez l'administrateur.", 'danger')
    return _rendre('sinistres_form.html',
                           sinistre=None, biens=biens, action='Ajouter',
                           natures=NATURES_SINISTRE, statuts=STATUTS_SINISTRE,
                           pre_bien=pre_bien,
                           today_iso=date.today().isoformat())

@bp.route('/sinistres/<id_sinistre>/modifier', methods=['GET', 'POST'])
def sinistres_modifier(id_sinistre):
    sinistre = get_sinistre(id_sinistre)
    if not sinistre: abort(404)
    biens = get_biens()
    if request.method == 'POST':
        f = request.form
        try:
            _valider_saisie_sinistre(f)
        except ValueError as exc:
            texte_refus = message_pour_utilisateur(exc)
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=[texte_refus])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), texte_refus)
            flash(texte_refus, 'danger')
            return _rendre('sinistres_form.html',
                                   sinistre={**dict(request.form), "id_sinistre": id_sinistre}, biens=biens, action='Modifier',
                                   natures=NATURES_SINISTRE, statuts=STATUTS_SINISTRE,
                                   pre_bien='',
                                   today_iso=date.today().isoformat())

        try:
            choix = resoudre_choix(f, _listes_sinistre(biens), actuel=sinistre)
        except ChoixRefuse as refus:
            return _refuser_choix(refus, {**dict(request.form), "id_sinistre": id_sinistre}, biens, 'Modifier', '')
        try:
            execute("""UPDATE sinistres SET id_bien=?, date_sinistre=?, nature=?,
                       description=?, assureur=?, num_declaration=?,
                       montant_estime=?, montant_indemnise=?, statut=?,
                       date_declaration=?, date_cloture=?, notes=?
                       WHERE id_sinistre=?""", (
                choix['id_bien'],
                f.get('date_sinistre',''),
                choix['nature'],
                f.get('description',''),
                f.get('assureur',''),
                f.get('num_declaration',''),

                nul_conserve(f, 'montant_estime', sinistre, euros_to_cents(f.get('montant_estime')), zero_affiche_vide=True),
                nul_conserve(f, 'montant_indemnise', sinistre, euros_to_cents(f.get('montant_indemnise')), zero_affiche_vide=True),
                choix['statut'],
                f.get('date_declaration',''),
                f.get('date_cloture',''),
                f.get('notes',''),
                id_sinistre,
            ))
            flash('Sinistre mis à jour.', 'success')
            return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())
        except sqlite3.IntegrityError as e:
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité."])
            if est_carte_interne():
                return refus_carte_interne(_cle_fiche(), _action_fiche(), "Enregistrement refusé par la base ; corrigez les valeurs ou vérifiez la disponibilité.")
            flash_db_error(e, "ce sinistre")
            return _rendre('sinistres_form.html',
                                   sinistre={**dict(request.form), "id_sinistre": id_sinistre}, biens=biens, action='Modifier',
                                   natures=NATURES_SINISTRE, statuts=STATUTS_SINISTRE,
                                   pre_bien='',
                                   today_iso=date.today().isoformat())
        except sqlite3.OperationalError as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "La base n’a pas confirmé l’opération. Consultez la liste avant une nouvelle saisie.", _retour_liste())
            flash_db_error(e, "ce sinistre")
            return _rendre('sinistres_form.html',
                                   sinistre={**dict(request.form), "id_sinistre": id_sinistre}, biens=biens, action='Modifier',
                                   natures=NATURES_SINISTRE, statuts=STATUTS_SINISTRE,
                                   pre_bien='',
                                   today_iso=date.today().isoformat())
        except Exception as e:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération."])
            if est_carte_interne():
                return verification_carte_interne(_cle_fiche(), _action_fiche(), "L’enregistrement n’a pas pu être confirmé. Consultez la liste avant toute nouvelle opération.", _retour_liste())
            logging.critical(f"Erreur inattendue modification sinistre : {e}", exc_info=True)
            flash("Une erreur inattendue s'est produite. Contactez l'administrateur.", 'danger')
    return _rendre('sinistres_form.html',
                           sinistre=sinistre, biens=biens, action='Modifier',
                           natures=NATURES_SINISTRE, statuts=STATUTS_SINISTRE,
                           pre_bien='',
                           today_iso=date.today().isoformat())

@bp.route('/sinistres/<id_sinistre>/supprimer', methods=['POST'])
def sinistres_supprimer(id_sinistre):
    if not get_sinistre(id_sinistre):
        abort(404)
    try:
        archiver_entite('sinistres', 'id_sinistre', id_sinistre)
        enregistrer_action('ARCHIVER', 'sinistre', id_sinistre, "Sinistre archivé")
        flash("Sinistre archivé avec succès.", 'success')
        return reponse_navigation('succes', _retour_liste()) or redirect(_retour_liste())
    except Exception:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=_retour_liste(), messages=["L’archivage doit être vérifié dans la liste et les archives."])
        if est_carte_interne():
            return verification_carte_interne(_cle_fiche(), _action_fiche(), "L’archivage doit être vérifié dans la liste et les archives.", _retour_liste())
        raise

