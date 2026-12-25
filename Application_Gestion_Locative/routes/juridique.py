"""Documentation retirée de la version publique."""
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation
from flask import render_template, Blueprint, request, redirect, url_for, flash, abort, send_file, send_from_directory
from routes.locatif._vues_contextuelles import render_operations, flash_resultat_a_verifier

from database import (
    get_textes_juridiques, get_texte_juridique, get_texte_applicable,
    get_stats_textes_juridiques, upsert_texte_juridique, delete_texte_juridique,
    get_textes_avec_legifrance_id, get_alertes_juridiques, get_nb_alertes_juridiques,
    marquer_alerte_juridique, initialiser_hash_texte, marquer_verifie_juridique,
    add_rss_alerte, get_rss_alertes, marquer_rss_traite, get_nb_rss_alertes,
    get_indices_irl, save_indice_irl,
    MODULES_JURIDIQUES, enregistrer_action, execute, fetchall, fetchone,
)
import legifrance_api
from helpers_flash import flash_db_error
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file, get_base_url, envoyer_quittance_email
import os, re, logging, sqlite3, json, tempfile, uuid
from flask import session
from datetime import date, datetime, timedelta

from db.choix_formulaire import (
    ChoixRefuse, resoudre_choix, construire_choix, LISTES_TEXTES_JURIDIQUES, DEFAUTS_CREATION_TEXTES_JURIDIQUES,
)

bp = Blueprint('juridique', __name__)

def _rendre_texte(texte, mode, persistant=None):
    """Documentation retirée de la version publique."""

    affichee = texte if texte is not None else DEFAUTS_CREATION_TEXTES_JURIDIQUES
    return render_template('texte_juridique_form.html', texte=texte, modules=MODULES_JURIDIQUES, mode=mode,
                           choix=construire_choix(LISTES_TEXTES_JURIDIQUES, affichee, persistant))

def _refuser_choix_texte(refus, texte, mode, persistant=None):
    """Documentation retirée de la version publique."""
    for erreur in refus.erreurs:
        flash(erreur, 'danger')
    if est_navigation_unifiee():
        return reponse_navigation('refus', messages=refus.erreurs)
    return _rendre_texte(texte, mode, persistant)

def _confirmation_metier_recue() -> bool:
    return request.form.get('confirmation_metier') == '1'

@bp.route('/indices')
def indices_liste():
    """Documentation retirée de la version publique."""
    return redirect(url_for('juridique.indices_irl'))

@bp.route('/indices/hub')
def indices_hub():
    """Documentation retirée de la version publique."""
    return render_operations('indices_hub.html')

@bp.route('/textes_juridiques')
def textes_juridiques_liste():
    page          = safe_int(request.args.get('page'), 1)
    recherche     = request.args.get('q', '').strip()
    filtre_statut = request.args.get('statut', '')
    filtre_module = request.args.get('module', '')
    textes_all = get_textes_juridiques(
        statut=filtre_statut or None,
        module=filtre_module or None,
    )
    stats  = get_stats_textes_juridiques()
    date_ref    = request.args.get('date_ref', '')
    module_ref  = request.args.get('module_ref', '')
    texte_trouve = None
    if date_ref and module_ref:
        texte_trouve = get_texte_applicable(module_ref, date_ref)
    tous_textes_actifs = get_textes_juridiques(statut='En vigueur')
    textes_a_verifier  = legifrance_api.get_textes_a_verifier(tous_textes_actifs)
    if recherche:
        r = recherche.lower()
        textes_all = [t for t in textes_all
                      if r in (t.get('reference') or '').lower()
                      or r in (t.get('titre') or '').lower()
                      or r in (t.get('module_concerne') or '').lower()]
    textes, pg = paginer(textes_all, page, par_page=25)
    return render_template('textes_juridiques_liste.html',
                           textes=textes, pg=pg, stats=stats,
                           modules=MODULES_JURIDIQUES,
                           filtre_statut=filtre_statut,
                           filtre_module=filtre_module,
                           date_ref=date_ref, module_ref=module_ref,
                           texte_trouve=texte_trouve,
                           textes_a_verifier=textes_a_verifier,
                           api_configuree=legifrance_api.api_configuree(),
                           recherche=recherche,
                           placeholder="Rechercher un texte juridique…")

@bp.route('/textes_juridiques/ajouter', methods=['GET','POST'])
def texte_juridique_ajouter():
    if request.method == 'POST':
        f = request.form
        import re as _re
        slug = _re.sub(r'[^A-Z0-9-]', '', f.get('id_texte','').upper().replace(' ','-'))[:40]
        if not slug:
            flash('Identifiant invalide.', 'danger')
            if est_navigation_unifiee():
                return reponse_navigation('refus')
        else:
            statut = 'Abrogé' if f.get('date_abrogation') else 'En vigueur'
            try:
                choix = resoudre_choix(f, LISTES_TEXTES_JURIDIQUES, defauts=DEFAUTS_CREATION_TEXTES_JURIDIQUES)
            except ChoixRefuse as refus:
                return _refuser_choix_texte(refus, dict(f), 'ajouter')
            try:
                upsert_texte_juridique({
                    'id_texte':            slug,
                    'reference':           f.get('reference',''),
                    'titre':               f.get('titre',''),
                    'contenu':             f.get('contenu',''),
                    'module_concerne':     choix['module_concerne'],
                    'date_entree_vigueur': f.get('date_entree_vigueur',''),
                    'date_abrogation':     f.get('date_abrogation',''),
                    'statut':              statut,
                    'source_url':          f.get('source_url',''),
                    'notes':               f.get('notes',''),
                })
            except Exception:
                if est_navigation_unifiee():
                    return reponse_navigation('a_verifier', destination=url_for('juridique.textes_juridiques_liste'), messages=["Résultat à vérifier avant de répéter cet envoi."])
                raise
            flash('Texte juridique enregistré.', 'success')
            destination = destination_navigation(url_for('juridique.textes_juridiques_liste'))
            if est_navigation_unifiee():
                return reponse_navigation('succes', destination=destination)
            return redirect(destination)
    return _rendre_texte(None, 'ajouter')

@bp.route('/textes_juridiques/<id_texte>/modifier', methods=['GET','POST'])
def texte_juridique_modifier(id_texte):
    texte = get_texte_juridique(id_texte)
    if not texte: abort(404)
    if request.method == 'POST':
        f = request.form
        statut = 'Abrogé' if f.get('date_abrogation') else 'En vigueur'
        try:
            choix = resoudre_choix(f, LISTES_TEXTES_JURIDIQUES, actuel=texte)
        except ChoixRefuse as refus:
            return _refuser_choix_texte(refus, {**dict(f), 'id_texte': id_texte}, 'modifier', texte)
        try:
            upsert_texte_juridique({
                'id_texte':            id_texte,
                'reference':           f.get('reference',''),
                'titre':               f.get('titre',''),
                'contenu':             f.get('contenu',''),
                'module_concerne':     choix['module_concerne'],
                'date_entree_vigueur': f.get('date_entree_vigueur',''),
                'date_abrogation':     f.get('date_abrogation',''),
                'statut':              statut,
                'source_url':          f.get('source_url',''),
                'notes':               f.get('notes',''),
            })
        except Exception:
            if est_navigation_unifiee():
                return reponse_navigation('a_verifier', destination=url_for('juridique.textes_juridiques_liste'), messages=["Résultat à vérifier avant de répéter cet envoi."])
            raise
        flash('Texte mis à jour.', 'success')
        destination = destination_navigation(url_for('juridique.textes_juridiques_liste'))
        if est_navigation_unifiee():
            return reponse_navigation('succes', destination=destination)
        return redirect(destination)
    return _rendre_texte(texte, 'modifier', texte)

@bp.route('/textes_juridiques/<id_texte>/abroger', methods=['POST'])
def texte_juridique_abroger(id_texte):
    texte = get_texte_juridique(id_texte)
    if not texte: abort(404)
    date_abrog = request.form.get('date_abrogation', date.today().isoformat())
    try:
        upsert_texte_juridique({
            'id_texte':            id_texte,
            'reference':           texte['reference'],
            'titre':               texte['titre'],
            'contenu':             texte['contenu'],
            'module_concerne':     texte['module_concerne'],
            'date_entree_vigueur': texte['date_entree_vigueur'],
            'date_abrogation':     date_abrog,
            'statut':              'Abrogé',
            'source_url':          texte['source_url'],
            'notes':               texte['notes'],
        })
    except Exception:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=url_for('juridique.textes_juridiques_liste'), messages=["Résultat à vérifier avant de répéter cet envoi."])
        raise
    flash(f'Texte marqué comme abrogé au {date_abrog}.', 'success')
    destination = destination_navigation(url_for('juridique.textes_juridiques_liste'))
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/textes_juridiques/<id_texte>/supprimer', methods=['POST'])
def texte_juridique_supprimer(id_texte):
    try:
        delete_texte_juridique(id_texte)
    except Exception:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=url_for('juridique.textes_juridiques_liste'), messages=["Résultat à vérifier avant de répéter cet envoi."])
        raise
    flash('Texte supprimé.', 'success')
    destination = destination_navigation(url_for('juridique.textes_juridiques_liste'))
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/textes_juridiques/verifier', methods=['POST'])
def textes_juridiques_verifier():
    """Documentation retirée de la version publique."""
    if not legifrance_api.api_configuree():
        flash("API PISTE non configuree. Le registre local reste utilisable sans cette option.", 'warning')
        return redirect(url_for('juridique.textes_juridiques_liste'))

    if not legifrance_api.connexion_active():
        flash("Impossible de joindre l'API PISTE. Verifiez vos cles si vous souhaitez utiliser cette option legacy.", 'danger')
        return redirect(url_for('juridique.textes_juridiques_liste'))

    resultats = legifrance_api.verifier_tous_les_textes()

    if resultats['modifies'] > 0:
        flash(f"{resultats['modifies']} texte(s) modifies detectes via l'API PISTE. Controlez ensuite les rappels locaux.", 'warning')
    elif resultats['erreurs'] > 0:
        flash(f"Verification API partielle : {resultats['verifies']} OK, {resultats['erreurs']} erreur(s).", 'warning')
    else:
        flash(f"{resultats['verifies']} texte(s) verifies via l'API PISTE, sans modification detectee.", 'success')

    enregistrer_action('verification_juridique', 'systeme', '',
                       resultats.get('message', ''), ip_source=request.remote_addr)
    return redirect(url_for('juridique.textes_juridiques_liste'))

@bp.route('/textes_juridiques/<id_texte>/marquer_verifie_mensuel', methods=['POST'])
def texte_juridique_marquer_verifie_mensuel(id_texte):
    """Documentation retirée de la version publique."""
    texte = get_texte_juridique(id_texte)
    if not texte:
        abort(404)
    if not _confirmation_metier_recue():
        flash(
            "Verification non enregistree : confirmation metier requise avant de retirer le signal mensuel.",
            'warning',
        )
        return redirect(url_for('juridique.textes_juridiques_liste'))

    aujourd_hui = date.today().isoformat()
    execute(
        """UPDATE textes_juridiques
           SET alerte_modification=0,
               date_derniere_verification=?,
               date_modification=?
           WHERE id_texte=?""",
        (aujourd_hui, aujourd_hui, id_texte),
    )
    flash('Texte marque comme verifie ce mois-ci.', 'success')
    return redirect(url_for('juridique.textes_juridiques_liste'))

@bp.route('/textes_juridiques/<id_texte>/marquer_traite', methods=['POST'])
def texte_juridique_marquer_traite(id_texte):
    """Documentation retirée de la version publique."""
    texte = get_texte_juridique(id_texte)
    if not texte:
        abort(404)
    if not _confirmation_metier_recue():
        flash(
            "Alerte non acquittee : confirmation metier requise avant de faire disparaitre le signal.",
            'warning',
        )
        return redirect(url_for('juridique.textes_juridiques_liste'))

    aujourd_hui = date.today().isoformat()
    execute(
        """UPDATE textes_juridiques
           SET alerte_modification=0,
               date_derniere_verification=?,
               date_modification=?
           WHERE id_texte=?""",
        (aujourd_hui, aujourd_hui, id_texte),
    )
    flash('Alerte acquittee, texte marque comme verifie.', 'success')
    return redirect(url_for('juridique.textes_juridiques_liste'))

@bp.route('/textes_juridiques/initialiser-articles', methods=['POST'])
def textes_juridiques_initialiser():
    """Documentation retirée de la version publique."""
    if not _confirmation_metier_recue():
        if est_navigation_unifiee():
            return reponse_navigation('refus', messages=['Confirmez l’initialisation des références juridiques.'])
        flash('Confirmation requise avant initialisation.', 'warning')
        return redirect(url_for('juridique.textes_juridiques_liste'))
    try:
        legifrance_api.initialiser_articles_suivis()
    except Exception:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=url_for('juridique.textes_juridiques_liste'), messages=["Résultat à vérifier avant de répéter cet envoi."])
        raise
    flash("Articles de loi suivis initialisés dans la base (16 articles pré-configurés).", 'success')
    destination = destination_navigation(url_for('juridique.textes_juridiques_liste'))
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/textes_juridiques/<id_texte>/consulter-api')
def texte_juridique_consulter_api(id_texte):
    """Documentation retirée de la version publique."""
    texte = get_texte_juridique(id_texte)
    if not texte:
        abort(404)

    lid = texte.get('legifrance_id', '')
    if not lid:
        flash("Ce texte n'a pas d'identifiant Legifrance.", 'warning')
        return redirect(url_for('juridique.texte_juridique_detail', id_texte=id_texte))

    if not legifrance_api.api_configuree():
        flash("API PISTE non configuree. La fiche locale reste disponible sans cette option.", 'warning')
        return redirect(url_for('juridique.texte_juridique_detail', id_texte=id_texte))

    article = legifrance_api.recuperer_article(lid)
    if not article:
        flash("Impossible de recuperer l'article via l'API PISTE.", 'danger')
        return redirect(url_for('juridique.texte_juridique_detail', id_texte=id_texte))

    consequence = legifrance_api.CONSEQUENCES_PAR_MODULE.get(
        texte.get('module_concerne', ''), legifrance_api.CONSEQUENCES_PAR_MODULE['autre']
    )
    return render_template('texte_juridique_detail.html',
                           texte=texte, article=article,
                           url_legifrance=legifrance_api.url_legifrance(lid),
                           consequence_module=consequence,
                           api_configuree=True)

@bp.route('/rss_alertes/<int:id_alerte>/marquer_traite', methods=['POST'])
def rss_alerte_marquer_traite(id_alerte):
    """Documentation retirée de la version publique."""
    try:
        marquer_rss_traite(id_alerte)
    except Exception:
        if est_navigation_unifiee():
            return reponse_navigation('a_verifier', destination=url_for('juridique.textes_juridiques_liste'), messages=["Résultat à vérifier avant de répéter cet envoi."])
        raise
    flash('Alerte Journal Officiel acquittée.', 'success')
    destination = destination_navigation(url_for('dashboard.aujourdhui'))
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/indices-irl', methods=['GET', 'POST'])
def indices_irl():
    if request.method == 'POST':
        trimestre = request.form.get('trimestre', '').strip().upper()
        annee     = request.form.get('annee', '').strip()
        valeur    = request.form.get('valeur', '').strip()
        variation = request.form.get('variation', '').strip()
        remplacer = request.form.get('remplacer') == '1'
        added_cle = None
        etat_resultat = 'refus'
        if trimestre and annee and valeur:

            valeur_float = safe_float(valeur, None)
            if valeur_float is None:
                flash(
                    f"La valeur « {valeur} » n'est pas un nombre valide pour l'indice IRL. "
                    "Rien n'a été enregistré.",
                    'danger'
                )
            elif valeur_float <= 0:
                flash(
                    "La valeur de l'indice IRL doit être strictement positive. "
                    "Rien n'a été enregistré.",
                    'danger'
                )
            else:
                if valeur_float > 500:
                    flash(
                        f"Valeur inhabituelle pour un indice IRL : {valeur_float:.2f} "
                        "(un IRL est habituellement de l'ordre de 140 à 150 en 2026). "
                        "Vérifiez la saisie.",
                        'warning'
                    )
                cle_verif = f"IRL-{trimestre}-{annee}"
                existant = fetchone("SELECT valeur FROM indices_irl WHERE cle = ?", (cle_verif,))
                valeur_existante = existant['valeur'] if existant else None
                doublon_meme_valeur = (
                    valeur_existante is not None
                    and round(valeur_existante, 4) == round(valeur_float, 4)
                )
                doublon_valeur_differente = (
                    valeur_existante is not None and not doublon_meme_valeur
                )
                if doublon_meme_valeur:

                    flash(
                        f"Indice {trimestre}-{annee} déjà enregistré avec la même valeur "
                        f"({valeur_float:.2f}) — aucune modification nécessaire.",
                        'info'
                    )
                    added_cle = cle_verif
                elif doublon_valeur_differente and not remplacer:
                    etat_resultat = 'confirmation'

                    flash(
                        f"Un indice {trimestre}-{annee} existe déjà : ancien "
                        f"{valeur_existante:.2f} → nouveau {valeur_float:.2f}. Cochez "
                        "« Remplacer la valeur existante » puis revalidez pour confirmer.",
                        'warning'
                    )
                else:
                    try:

                        variation_val = None
                        if variation not in ('', None):
                            variation_val = safe_float(variation, 0.0)
                        else:
                            from database import calculer_variation_indice_irl
                            variation_val = calculer_variation_indice_irl(
                                trimestre, int(annee), valeur_float
                            )
                        etat_resultat = 'a_verifier'
                        save_indice_irl(trimestre, int(annee), valeur_float, float(variation_val or 0))
                        if doublon_valeur_differente and remplacer:
                            flash(
                                f"Indice {trimestre}-{annee} remplacé : ancien "
                                f"{valeur_existante:.2f} → nouveau {valeur_float:.2f}.",
                                'success'
                            )
                        elif variation in ('', None) and variation_val is not None:
                            flash(
                                f'Indice {trimestre}-{annee} enregistré (variation calculée '
                                f'automatiquement : {variation_val:+.2f} % contre {trimestre}-{int(annee)-1}).',
                                'success'
                            )
                        else:
                            flash(f'Indice {trimestre}-{annee} enregistré avec succès.', 'success')
                        added_cle = f'IRL-{trimestre}-{annee}'
                    except Exception as e:
                        logging.error("Erreur enregistrement indice IRL : %s", e, exc_info=True)
                        if etat_resultat == 'a_verifier':
                            flash_resultat_a_verifier()
                        else:
                            flash("L'indice n'a pas été enregistré. Vérifiez les valeurs saisies.", 'danger')
        else:
            flash('Trimestre, année et valeur sont obligatoires.', 'warning')
        if est_navigation_unifiee():
            if not added_cle:
                return reponse_navigation('a_verifier' if etat_resultat == 'a_verifier' else 'refus', destination=url_for('juridique.indices_irl'))
            destination = url_for('juridique.indices_irl', added=added_cle)
            if request.form.get('redirect_to') == 'revision_liste':
                destination = url_for('locatif.revision_liste')
            elif request.form.get('redirect_to') == 'revision_manuelle':
                destination = url_for('locatif.revision_manuelle')
            return reponse_navigation('succes', destination=destination)
        if not added_cle and (etat_resultat == 'a_verifier' or request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1'):
            return render_operations('indices_irl.html', indices=get_indices_irl(),
                                     carte_etat_saisie=etat_resultat, carte_formulaire='indices_irl-1',
                                     carte_verification_url=url_for('juridique.indices_irl'))

        redirect_to = request.form.get('redirect_to', '').strip()
        if redirect_to == 'revision_liste':
            return redirect(url_for('locatif.revision_liste'))
        if redirect_to == 'revision_manuelle':
            return redirect(url_for('locatif.revision_manuelle'))

        if added_cle:
            return redirect(url_for('juridique.indices_irl', added=added_cle))
        return redirect(url_for('juridique.indices_irl'))
    preview = session.get('nav_irl_apercu') or {}
    if request.args.get('apercu') and request.args.get('apercu') == preview.get('token'):
        try:
            with open(preview['path'], encoding='utf-8') as fichier:
                contenu = json.load(fichier)
            return render_operations('indices_irl_import_apercu.html', **contenu)
        except (OSError, ValueError, KeyError):
            flash('Aperçu indisponible. Préparez un nouvel aperçu.', 'warning')
    indices = get_indices_irl()
    return render_operations('indices_irl.html', indices=indices)

@bp.route('/indices-irl/import', methods=['POST'])
def indices_irl_import_apercu():
    """Documentation retirée de la version publique."""
    from database import parser_csv_indices_irl, construire_apercu_import_irl

    fichier = request.files.get('fichier_indices')
    if not fichier or not fichier.filename:
        flash("Aucun fichier sélectionné pour l'import.", 'warning')
        if est_navigation_unifiee():
            return reponse_navigation('refus')
        return (render_operations('indices_irl.html', indices=get_indices_irl(), carte_etat_saisie='refus')
                if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1'
                else redirect(url_for('juridique.indices_irl')))
    try:
        brut = fichier.read()

        for encodage in ('utf-8-sig', 'utf-8', 'latin-1'):
            try:
                contenu = brut.decode(encodage)
                break
            except UnicodeDecodeError:
                contenu = None
        if contenu is None:
            flash("Fichier illisible (encodage non reconnu). "
                  "Vérifiez qu'il s'agit bien d'un CSV/texte exporté depuis l'INSEE.", 'danger')
            if est_navigation_unifiee():
                return reponse_navigation('refus')
            return (render_operations('indices_irl.html', indices=get_indices_irl(), carte_etat_saisie='refus')
                if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1'
                else redirect(url_for('juridique.indices_irl')))
        parse = parser_csv_indices_irl(contenu)
    except Exception as e:
        logging.error(f"Import indices IRL — parsing échoué : {e}", exc_info=True)
        flash("Impossible d'analyser le fichier importé. Vérifiez son format.", 'danger')
        if est_navigation_unifiee():
            return reponse_navigation('refus')
        return (render_operations('indices_irl.html', indices=get_indices_irl(), carte_etat_saisie='refus')
                if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1'
                else redirect(url_for('juridique.indices_irl')))

    apercu = construire_apercu_import_irl(parse['lignes'])
    nb_nouveaux = sum(1 for a in apercu if a['statut'] == 'nouveau')
    nb_ecarts = sum(1 for a in apercu if a['statut'] == 'ecart')
    if not apercu:
        flash(
            f"Aucune valeur d'indice IRL exploitable détectée dans le fichier "
            f"({parse['ignorees']} ligne(s) ignorée(s)). Vérifiez le format INSEE.",
            'warning'
        )
        if est_navigation_unifiee():
            return reponse_navigation('refus')
        return (render_operations('indices_irl.html', indices=get_indices_irl(), carte_etat_saisie='refus')
                if request.args.get('carte_interne') == '1' or request.form.get('carte_interne') == '1'
                else redirect(url_for('juridique.indices_irl')))
    flash(
        f"{len(apercu)} valeur(s) détectée(s) : {nb_nouveaux} nouvelle(s), "
        f"{nb_ecarts} en écart avec la base. Vérifiez puis validez ci-dessous — "
        "rien n'est enregistré tant que vous n'avez pas confirmé.",
        'info'
    )
    if est_navigation_unifiee():
        precedent = session.pop('nav_irl_apercu', None) or {}
        if precedent.get('path'):
            try:
                os.remove(precedent['path'])
            except FileNotFoundError:
                pass
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', suffix='.irl-preview.json', delete=False) as fichier_apercu:
            json.dump({'apercu': apercu, 'nb_ignorees': parse['ignorees'], 'nom_fichier': fichier.filename}, fichier_apercu, ensure_ascii=False)
            chemin = fichier_apercu.name
        token = uuid.uuid4().hex
        session['nav_irl_apercu'] = {'token': token, 'path': chemin}
        from services.navigation_unifiee import nav_url
        return reponse_navigation('succes', destination=nav_url('juridique.indices_irl', apercu=token, nav_conserver_retour=True))
    return render_operations('indices_irl_import_apercu.html',
                           apercu=apercu, nb_ignorees=parse['ignorees'],
                           nom_fichier=fichier.filename)

@bp.route('/indices-irl/import/confirmer', methods=['POST'])
def indices_irl_import_confirmer():
    """Documentation retirée de la version publique."""
    from database import calculer_variation_indice_irl

    cles = request.form.getlist('importer')
    if not cles:
        if est_navigation_unifiee():
            return reponse_navigation('refus', messages=['Cochez les lignes à importer. Aucun indice enregistré.'])
        flash("Aucune ligne cochée : aucun indice importé.", 'warning')
        return redirect(url_for('juridique.indices_irl'))

    nb_ok = 0
    nb_erreurs = 0
    for cle in cles:
        trimestre = request.form.get(f'trimestre_{cle}', '').strip().upper()
        annee = request.form.get(f'annee_{cle}', '').strip()
        valeur = request.form.get(f'valeur_{cle}', '').strip()
        variation = request.form.get(f'variation_{cle}', '').strip()
        if not (trimestre and annee and valeur):
            nb_erreurs += 1
            continue
        try:
            variation_val = None
            if variation not in ('', None):
                variation_val = safe_float(variation, 0.0)
            else:
                variation_val = calculer_variation_indice_irl(
                    trimestre, int(annee), float(valeur)
                )
            save_indice_irl(trimestre, int(annee), float(valeur), float(variation_val or 0))
            nb_ok += 1
        except Exception as e:
            logging.error(f"Import indices IRL — écriture {cle} échouée : {e}", exc_info=True)
            nb_erreurs += 1

    if nb_ok:
        enregistrer_action(
            'import_indices_irl', 'systeme', '',
            f"Import INSEE : {nb_ok} indice(s) IRL enregistré(s)/mis à jour.",
            ip_source=request.remote_addr,
        )
        flash(f"{nb_ok} indice(s) IRL importé(s) avec succès.", 'success')
    if nb_erreurs:
        flash(f"{nb_erreurs} ligne(s) n'ont pas pu être importées (données incomplètes).", 'warning')
    if est_navigation_unifiee():
        preview = session.pop('nav_irl_apercu', None) or {}
        if preview.get('path'):
            try:
                os.remove(preview['path'])
            except FileNotFoundError:
                pass
        return reponse_navigation('a_verifier' if nb_erreurs else 'succes', destination=url_for('juridique.indices_irl'))
    return redirect(url_for('juridique.indices_irl'))

@bp.route('/textes_juridiques/<id_texte>')
def texte_juridique_detail(id_texte):
    """Documentation retirée de la version publique."""
    texte = get_texte_juridique(id_texte)
    if not texte:
        abort(404)

    module = texte.get('module_concerne', '') or 'autre'
    url_legifrance = ''
    if texte.get('legifrance_id'):
        url_legifrance = legifrance_api.url_legifrance(texte['legifrance_id'])

    return render_template(
        'texte_juridique_detail.html',
        texte=texte,
        article=None,
        url_legifrance=url_legifrance,
        consequence_module=legifrance_api.CONSEQUENCES_PAR_MODULE.get(
            module,
            legifrance_api.CONSEQUENCES_PAR_MODULE['autre'],
        ),
        api_configuree=legifrance_api.api_configuree(),
    )
