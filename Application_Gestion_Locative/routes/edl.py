"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file
from database import (
    get_etat_lieux, creer_etat_lieux, get_etats_lieux_bien,
    sauvegarder_edl_elements, get_locataire, get_bien,
    ETATS_ELEMENT, comparer_edl_entree_sortie, enregistrer_action,
    execute, fetchall, fetchone,
    get_elements_edl_non_renseignes,
    synchroniser_checklist_edl_sortie, edl_entree_validee_existe,
)
import hashlib
import os
import shutil
from helpers import save_uploaded_file, safe_int, chemin_fichier_servable
from db.core import UPLOAD_DIR
from db.documents import ranger_document_etat_des_lieux
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation, nav_url
from services.carte_interne import est_carte_interne, refus_carte_interne, verification_carte_interne
from services.refus_metier import RefusMetier, message_pour_utilisateur

bp = Blueprint('edl', __name__)

def _cle_edl():
    cible = (request.view_args or {}).get('id_edl', (request.view_args or {}).get('id_bien', 'nouveau'))
    return 'edl-' + request.endpoint.rsplit('_', 1)[-1] + '-' + str(cible)

def _action_edl():
    return url_for(request.endpoint, **(request.view_args or {}))

def _rendre_edl(template, **donnees):
    bien, edl = donnees.get('bien') or {}, donnees.get('edl') or {}
    chemin = [bien.get('id_societe') or 'Société non renseignée',
              (bien.get('id_bien') or '') + ' · ' + (bien.get('adresse_complete') or '')]
    if edl:
        chemin.append('Dossier ' + str(edl.get('id_locataire') or 'non renseigné'))
    if donnees.get('locataire'):
        loc = donnees['locataire']
        chemin.append(str(loc['id_locataire']) + ' · ' + (loc.get('identite_complete') or ''))
    titre = 'États des lieux'
    if template == 'edl_nouveau.html':
        titre = 'Nouvel état des lieux'
    elif edl:
        titre = 'État des lieux ' + str(edl['id_edl']) + ' · ' + edl['type_edl']
    elif template == 'edl_comparaison.html':
        titre = 'Comparaison entrée / sortie'
    contexte = {'chemin': chemin, 'titre': titre}
    if edl.get('date_edl'):
        contexte['periode'] = edl['date_edl']
    if bien:
        contexte.update(retour_url=url_for('edl.edl_liste', id_bien=bien['id_bien']),
                        retour_libelle='Retour aux états des lieux')
        if template == 'edl_liste.html':
            contexte.update(retour_url=url_for('biens.biens_modifier', id_bien=bien['id_bien'], vue_fiche='lecture'), retour_libelle='Retour au bien')
    lecture = template in ('edl_liste.html', 'edl_comparaison.html') or (
        template == 'edl_detail.html' and request.method == 'GET' and request.args.get('vue_fiche') == 'lecture')
    return render_template(template, **donnees, fiche_contexte=contexte,
                           fiche_mode='lecture' if lecture else 'edition',
                           fiche_cle=_cle_edl(), fiche_action=_action_edl())

def _supprimer_fichier_edl_si_present(chemin_relatif):
    if not chemin_relatif:
        return
    chemin_abs = chemin_relatif if os.path.isabs(chemin_relatif) else os.path.join(UPLOAD_DIR, chemin_relatif)
    try:
        os.remove(chemin_abs)
    except FileNotFoundError:
        return
    dossier = os.path.dirname(chemin_abs)
    if os.path.isdir(dossier) and not os.listdir(dossier):
        os.rmdir(dossier)

def _supprimer_edl_incomplet(id_edl):
    if id_edl:
        execute("DELETE FROM etats_lieux WHERE id_edl=?", (id_edl,))

def _supprimer_dossier_edl_si_present(id_edl):
    if not id_edl:
        return
    dossier = os.path.join(UPLOAD_DIR, 'edl', str(id_edl))
    try:
        shutil.rmtree(dossier)
    except FileNotFoundError:
        pass

@bp.route('/bien/<id_bien>/edl')
def edl_liste(id_bien):
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    edls = get_etats_lieux_bien(id_bien)

    edls = [dict(e) for e in edls]
    for e in edls:
        e['comparaison_possible'] = (
            (e.get('type_edl') or '') == 'Sortie'
            and (e.get('statut') or '') in ('Validé', 'Signé')
            and bool(e.get('id_locataire'))
            and edl_entree_validee_existe(e['id_locataire'], id_bien)
        )
    return _rendre_edl('edl_liste.html', bien=bien, edls=edls)

@bp.route('/bien/<id_bien>/edl/nouveau', methods=['GET', 'POST'])
def edl_nouveau(id_bien):
    bien = get_bien(id_bien)
    if not bien:
        abort(404)
    locataires = fetchall(
        "SELECT * FROM locataires WHERE id_bien_affecte=? AND statut_locataire='Actif'",
        (id_bien,))
    if request.method == 'POST':
        f = request.form
        if not f.get('id_locataire'):
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=['Veuillez sélectionner un locataire.'])
            if est_carte_interne():
                return refus_carte_interne(_cle_edl(), _action_edl(), 'Veuillez sélectionner un locataire.')
            flash("Veuillez sélectionner un locataire.", 'danger')
            return _rendre_edl('edl_nouveau.html', bien=bien, locataires=locataires)
        if not f.get('date_edl'):
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["La date de l'état des lieux est obligatoire."])
            if est_carte_interne():
                return refus_carte_interne(_cle_edl(), _action_edl(), "La date de l'état des lieux est obligatoire.")
            flash("La date de l'état des lieux est obligatoire.", 'danger')
            return _rendre_edl('edl_nouveau.html', bien=bien, locataires=locataires)

        locataire = fetchone(
            """SELECT id_locataire FROM locataires
               WHERE id_locataire=? AND id_bien_affecte=? AND statut_locataire='Actif'""",
            (f.get('id_locataire'), id_bien))
        if not locataire:
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Le locataire selectionne n'est pas rattache a ce bien."])
            if est_carte_interne():
                return refus_carte_interne(_cle_edl(), _action_edl(), "Le locataire selectionne n'est pas rattache a ce bien.")
            flash("Le locataire selectionne n'est pas rattache a ce bien.", 'danger')
            return _rendre_edl('edl_nouveau.html', bien=bien, locataires=locataires)
        fichier_edl = request.files.get('document_edl')
        if not fichier_edl or fichier_edl.filename == '':
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=["Le document de l'état des lieux est obligatoire."])
            if est_carte_interne():
                return refus_carte_interne(_cle_edl(), _action_edl(), "Le document de l'état des lieux est obligatoire.")
            flash("Le document de l'état des lieux est obligatoire.", 'danger')
            return _rendre_edl('edl_nouveau.html', bien=bien, locataires=locataires)
        id_edl = None
        chemin_relatif = None
        try:
            id_edl = creer_etat_lieux(
                f['id_locataire'], id_bien,
                f.get('type_edl', 'Entree'),
                f.get('date_edl', ''),
                f.get('realise_par', ''))

            empreinte = hashlib.md5(fichier_edl.read()).hexdigest()
            fichier_edl.seek(0)
            nom_affiche, chemin_relatif = save_uploaded_file(fichier_edl, 'edl', id_edl)
            if not chemin_relatif:
                _supprimer_dossier_edl_si_present(id_edl)
                _supprimer_edl_incomplet(id_edl)
                if est_navigation_unifiee():
                    return reponse_navigation('refus', messages=["Le document de l'etat des lieux n'a pas pu etre enregistre."])
                if est_carte_interne():
                    return refus_carte_interne(_cle_edl(), _action_edl(), "Le document de l'etat des lieux n'a pas pu etre enregistre.")
                flash("Le document de l'etat des lieux n'a pas pu etre enregistre.", 'danger')
                return _rendre_edl('edl_nouveau.html', bien=bien, locataires=locataires)
            execute(
                "UPDATE etats_lieux SET document_chemin=?, document_nom_affiche=? WHERE id_edl=?",
                (chemin_relatif, nom_affiche or fichier_edl.filename, id_edl)
            )

            ranger_document_etat_des_lieux(id_edl, empreinte)
        except Exception as exc_creation:

            texte_echec = (message_pour_utilisateur(exc_creation) if isinstance(exc_creation, RefusMetier)
                           else "La creation de l'etat des lieux a echoue. Aucune donnee partielle n'a ete conservee.")
            try:
                try:
                    _supprimer_fichier_edl_si_present(chemin_relatif)
                    if not chemin_relatif:
                        _supprimer_dossier_edl_si_present(id_edl)
                finally:

                    _supprimer_edl_incomplet(id_edl)
            except Exception:
                if est_navigation_unifiee():
                    return reponse_navigation('a_verifier', destination=url_for('edl.edl_liste', id_bien=id_bien), messages=["La création ou son nettoyage n’a pas pu être confirmé. Vérifiez les états des lieux avant de recommencer."])
                if est_carte_interne():
                    return verification_carte_interne(_cle_edl(), _action_edl(), "La création ou son nettoyage n’a pas pu être confirmé. Vérifiez les états des lieux avant de recommencer.", url_for('edl.edl_liste', id_bien=id_bien))
                raise
            if est_navigation_unifiee():
                return reponse_navigation('refus', messages=[texte_echec])
            if est_carte_interne():
                return refus_carte_interne(_cle_edl(), _action_edl(), texte_echec)
            flash(texte_echec, 'danger')
            return _rendre_edl('edl_nouveau.html', bien=bien, locataires=locataires)
        try:
            enregistrer_action('creation', 'edl', str(id_edl),
                               f"EDL {f.get('type_edl', 'Entree')} créé",
                               ip_source=request.remote_addr)
        except Exception:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=url_for('edl.edl_detail', id_edl=id_edl, vue_fiche='lecture'), messages=["L’état des lieux a été créé mais sa confirmation a échoué. Consultez le résultat."])
            if est_carte_interne():
                return verification_carte_interne(_cle_edl(), _action_edl(), "L’état des lieux a été créé mais sa confirmation a échoué. Consultez le résultat.", url_for('edl.edl_detail', id_edl=id_edl, vue_fiche='lecture'))
            raise
        flash("État des lieux créé. Complétez les observations par pièce.", 'success')
        return reponse_navigation('succes', nav_url('edl.edl_detail', id_edl=id_edl, nav_conserver_retour=True)) or redirect(url_for('.edl_detail', id_edl=id_edl))
    return _rendre_edl('edl_nouveau.html', bien=bien, locataires=locataires)

@bp.route('/edl/<int:id_edl>', methods=['GET', 'POST'])
def edl_detail(id_edl):
    edl = get_etat_lieux(id_edl)
    if not edl:
        abort(404)
    bien = get_bien(edl['id_bien'])
    if request.method == 'POST':
        elements_data = []
        for key, val in request.form.items():
            if key.startswith('etat_'):
                id_elem = key.replace('etat_', '')

                id_element = safe_int(id_elem, None)
                if id_element is None:
                    continue
                elements_data.append({
                    'id_element': id_element,
                    'etat': val,
                    'commentaire': request.form.get(f'commentaire_{id_elem}', '')
                })
        try:
            sauvegarder_edl_elements(id_edl, elements_data)
            execute("""UPDATE etats_lieux SET
                releve_compteur_eau=?, releve_compteur_elec=?, releve_compteur_gaz=?,
                nb_jeux_cles=?, observations_generales=?
                WHERE id_edl=?""",
                (request.form.get('compteur_eau', ''),
                 request.form.get('compteur_elec', ''),
                 request.form.get('compteur_gaz', ''),
                 safe_int(request.form.get('nb_cles'), 0),
                 request.form.get('observations', ''),
                 id_edl))
        except Exception:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=url_for('edl.edl_detail', id_edl=id_edl, vue_fiche='lecture'), messages=["La sauvegarde des éléments ou des relevés doit être vérifiée avant une nouvelle opération."])
            if est_carte_interne():
                return verification_carte_interne(_cle_edl(), _action_edl(), "La sauvegarde des éléments ou des relevés doit être vérifiée avant une nouvelle opération.", url_for('edl.edl_detail', id_edl=id_edl, vue_fiche='lecture'))
            raise
        flash("État des lieux sauvegardé.", 'success')
        return reponse_navigation('succes', nav_url('edl.edl_detail', id_edl=id_edl, nav_conserver_retour=True)) or redirect(url_for('.edl_detail', id_edl=id_edl))
    return _rendre_edl('edl_detail.html', edl=edl, bien=bien, etats=ETATS_ELEMENT)

@bp.route('/edl/<int:id_edl>/valider', methods=['POST'])
def edl_valider(id_edl):
    """Documentation retirée de la version publique."""
    edl = get_etat_lieux(id_edl)
    if not edl:
        abort(404)
    force = request.form.get('force') == '1'
    if not force:
        manquants = get_elements_edl_non_renseignes(id_edl)
        if manquants:
            return _rendre_edl('edl_valider_confirmation.html',
                                   edl=edl, bien=get_bien(edl['id_bien']), manquants=manquants)
    try:
        execute("UPDATE etats_lieux SET statut='Validé' WHERE id_edl=?", (id_edl,))
        enregistrer_action('modification', 'edl', str(id_edl),
                           "État des lieux validé" + (
                               " (avec éléments non renseignés, validation forcée)" if force else ""
                           ),
                           ip_source=request.remote_addr)

        if (edl.get('type_edl') or '') == 'Sortie' and edl.get('id_locataire'):
            synchroniser_checklist_edl_sortie(edl['id_locataire'])
    except Exception:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=url_for('edl.edl_detail', id_edl=id_edl, vue_fiche='lecture'), messages=["La validation ou sa synchronisation doit être vérifiée dans l’état des lieux."])
        if est_carte_interne():
            return verification_carte_interne(_cle_edl(), _action_edl(), "La validation ou sa synchronisation doit être vérifiée dans l’état des lieux.", url_for('edl.edl_detail', id_edl=id_edl, vue_fiche='lecture'))
        raise
    flash("État des lieux validé.", 'success')
    return reponse_navigation('succes', nav_url('edl.edl_liste', id_bien=edl['id_bien'], nav_conserver_retour=True)) or redirect(url_for('edl.edl_liste', id_bien=edl['id_bien']))

@bp.route('/edl/<int:id_edl>/pdf')
def edl_pdf(id_edl):
    """Documentation retirée de la version publique."""
    from datetime import date, datetime
    from flask import current_app, request
    from pdf_service import calculer_code_verification, generer_qr_authenticite, get_pdf_engine
    from helpers import generer_pdf_depuis_template

    if not get_pdf_engine():
        flash("Aucun moteur PDF installé. Exécutez : pip install weasyprint  ou  pip install xhtml2pdf", 'danger')
        return redirect(url_for('edl.edl_detail', id_edl=id_edl))

    edl = get_etat_lieux(id_edl)
    if not edl:
        abort(404)
    bien = get_bien(edl['id_bien'])
    locataire = get_locataire(edl['id_locataire'])
    societe = None
    if bien and bien.get('id_societe'):
        societe = fetchone("SELECT * FROM societes WHERE id_societe = ?",
                           (bien['id_societe'],))
    est_brouillon = (edl.get('statut') or 'Brouillon') not in ('Validé', 'Signé')
    today = date.today().strftime('%d/%m/%Y')

    donnees_qr = {
        'type': 'etat_des_lieux',
        'id_edl': id_edl,
        'type_edl': edl.get('type_edl', ''),
        'id_locataire': edl.get('id_locataire', ''),
        'id_bien': edl.get('id_bien', ''),
        'date_edl': edl.get('date_edl', ''),
        'statut': edl.get('statut', ''),
        'date_generation': datetime.now().isoformat(),
    }
    base_url = request.url_root.rstrip('/')
    qr_base64 = generer_qr_authenticite(donnees_qr, current_app.secret_key, base_url)
    code_verification = calculer_code_verification(donnees_qr, current_app.secret_key)

    nom = (f"EDL_{edl.get('type_edl', '')}_{(bien or {}).get('adresse_complete', '')}"
           f"_{edl.get('date_edl', '')}.pdf").replace(' ', '_')
    return generer_pdf_depuis_template('edl_pdf.html', {
        'edl': edl, 'bien': bien, 'locataire': locataire, 'societe': societe,
        'est_brouillon': est_brouillon, 'today': today,
        'qr_base64': qr_base64, 'code_verification': code_verification,
    }, nom)

@bp.route('/edl/<int:id_edl>/document')
def telecharger_document_edl(id_edl):
    """Documentation retirée de la version publique."""
    edl = get_etat_lieux(id_edl)
    if not edl or not edl.get('document_chemin'):
        abort(404)

    chemin_abs = chemin_fichier_servable(edl['document_chemin'], UPLOAD_DIR)
    if not chemin_abs:
        abort(404)

    ext = os.path.splitext(chemin_abs)[1].lower()
    mimetypes_map = {
        '.pdf':  'application/pdf',
        '.jpg':  'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png':  'image/png',
        '.doc':  'application/msword',
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    }
    mimetype = mimetypes_map.get(ext, 'application/octet-stream')
    return send_file(
        chemin_abs,
        mimetype=mimetype,
        as_attachment=False,
        download_name=edl.get('document_nom_affiche') or 'document_edl',
    )

@bp.route('/edl/comparer/<id_locataire>/<id_bien>')
def edl_comparer(id_locataire, id_bien):
    bien = get_bien(id_bien)
    loc = get_locataire(id_locataire)
    if not bien or not loc:
        abort(404)
    if not any(e.get('id_locataire') == id_locataire for e in get_etats_lieux_bien(id_bien)):
        abort(404)
    degradations = comparer_edl_entree_sortie(id_locataire, id_bien)
    return _rendre_edl('edl_comparaison.html',
                           degradations=degradations, bien=bien, locataire=loc)
