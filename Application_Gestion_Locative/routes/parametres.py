"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory, jsonify, g, current_app, session

from routes._global_contextuel import contexte_global, portee_filtree, periode_dates
from services.carte_interne import est_carte_interne, refus_carte_interne, verification_carte_interne
from services.navigation_unifiee import destination_navigation, _url_locale, rediriger_localement
from urllib.parse import urlsplit
from services.refus_metier import MESSAGE_ERREUR_INTERNE, message_pour_utilisateur
from db.declencheurs_connus import message_declencheur
from helpers_flash import TEXTE_DETAIL_DANS_LE_FICHIER
from werkzeug.exceptions import NotFound

from database import (
    get_parametre, set_parametre, get_parametres_smtp,
    get_modeles_email, get_modele_email, sauvegarder_modele_email,
    rendre_template_email, MODELES_EMAIL_DEFAUT,
    enregistrer_action, get_journal_audit, compter_journal_audit,
    get_stats_journal, purger_journal_audit, compter_journal_audit_a_purger,
    get_archives, restaurer_entite,
    backup_db,
    get_societes, get_biens, get_locataires, get_db_context,
    MODE_SUIVI_DEFAUT, MODES_SUIVI, normaliser_mode_suivi, mode_suivi_effectif,
    impact_mode_suivi,
    UPLOAD_DIR,

    get_qif_mapping_comptes, set_qif_mapping_compte, delete_qif_mapping_compte,

    resoudre_destination_backup, valider_destination_backup, definir_destination_backup,
    list_backups_consolides, supprimer_backup,
    preparer_restauration, annuler_restauration_en_attente,
    lire_marqueur_restauration, lire_marqueur_echec_restauration,
    effacer_marqueur_echec_restauration,
)
from db.operations import base_de_preuve_courante, envoi_courriels_actif, get_parametres_smtp_bruts
from db.documents import (
    analyser_modele_email, variables_du_modele, decrire_problemes_modele, rendre_apercu_email,
    phrase_refus_enregistrement_modele,
)
import io, os, tempfile
from helpers import paginer, paginer_info, safe_int, safe_float, save_uploaded_file, allowed_file, get_base_url, OCR_UPLOAD_DIR, EXTENSIONS_OCR, TYPES_DOCUMENT_OCR
import os, re, logging, sqlite3, json
import legifrance_api
from werkzeug.utils import secure_filename
from datetime import date, datetime
from db.biens_prets_gratuits import lire_prets_gratuits, pret_couvrant
from db.prets_occupants import personnes_du_pret
from services.mode_suivi_retour import (
    annuler_mode_suivi_depuis_audit,
    enrichir_retours_mode_suivi,
)

bp = Blueprint('parametres', __name__)

TEXTE_T5 = "La situation a changé depuis l'affichage de cette page. Relisez la liste, puis confirmez de nouveau."
TEXTE_T9 = ("Une restauration précédente n'est pas terminée : sa trace n'est pas encore écrite. Relancez le logiciel, "
            "puis préparez de nouveau cette restauration. Rien n'est modifié.")
TEXTE_REFUS_MOTIF = "Écrivez le motif de la restauration (lettres ou chiffres)."
TEXTE_REFUS_CASE = "Cochez la case avant de continuer."

@bp.before_app_request
def _verrou_requetes_recuperation():

    from db.recovery_bundle import REQUEST_LOCK
    REQUEST_LOCK.acquire()
    g._verrou_recuperation_acquis = True

@bp.teardown_app_request
def _liberer_requetes_recuperation(error=None):
    if getattr(g, '_verrou_recuperation_acquis', False):
        from db.recovery_bundle import REQUEST_LOCK
        g._verrou_recuperation_acquis = False
        REQUEST_LOCK.release()

TEXTE_PANNE_SAUVEGARDE = "vérifiez l'espace libre et les droits du dossier de sauvegarde ; le détail est dans le journal."
TEXTE_PANNE_RESTAURATION = "vérifiez l'espace libre et les droits du dossier choisi ; le détail est dans le journal."
TEXTE_ENSEMBLE_ILLISIBLE = ("ce fichier n'est pas un ensemble ZIP lisible : choisissez l'ensemble produit par la sauvegarde "
                            "complète ; le détail est dans le journal.")

def _texte_refus_ensemble(exc, texte_panne):
    """Documentation retirée de la version publique."""
    import zipfile
    if isinstance(exc, zipfile.BadZipFile):
        logging.warning("Ensemble de restauration illisible : %s", exc, exc_info=exc)
        return TEXTE_ENSEMBLE_ILLISIBLE
    if isinstance(exc, (OSError, sqlite3.Error)):
        logging.warning("Panne non montrée (sauvegarde ou restauration complète) : %s", exc, exc_info=exc)
        return texte_panne
    return message_pour_utilisateur(exc)

@bp.route('/backup/complet/creer', methods=['POST'])
def backup_complet_creer():
    from db.recovery_bundle import creer_ensemble
    if request.form.get('fermeture_autres_instances') != 'oui':
        flash('Fermez les autres instances du logiciel et les fichiers ouverts avant cette sauvegarde.', 'warning')
        return redirect(url_for('parametres.backup'))
    try:
        chemin = creer_ensemble(resoudre_destination_backup(), secret_key=current_app.secret_key)
        return send_file(chemin, as_attachment=True, download_name=os.path.basename(chemin), mimetype='application/zip')
    except (ValueError, OSError, sqlite3.Error) as exc:
        flash('Sauvegarde complete refusee : ' + _texte_refus_ensemble(exc, TEXTE_PANNE_SAUVEGARDE), 'danger')
        return redirect(url_for('parametres.backup'))

@bp.route('/backup/complet/restaurer', methods=['POST'])
def backup_complet_restaurer():
    from db.recovery_bundle import restaurer_ensemble, espace_temporaire
    import zipfile
    archive = request.files.get('ensemble')
    archive_local = (request.form.get('chemin_ensemble') or '').strip().strip('"')
    destination = (request.form.get('nouveau_dossier') or '').strip()
    session['recovery_form'] = {'nouveau_dossier': destination, 'chemin_ensemble': archive_local}
    if bool(archive) == bool(archive_local) or not destination or not os.path.isabs(destination):
        flash('Choisissez votre ensemble ZIP et le chemin complet d un nouveau dossier.', 'warning')
        return redirect(url_for('parametres.backup'))
    if archive_local and (not os.path.isabs(archive_local) or not archive_local.lower().endswith('.zip')):
        flash('Le chemin de l ensemble doit designer un fichier ZIP local.', 'warning')
        return redirect(url_for('parametres.backup'))
    try:
        with espace_temporaire(tempfile.gettempdir(), 'reception_ensemble_') as temp:

            if archive:
                chemin = os.path.join(temp, 'ensemble.zip')
                archive.save(chemin)
            else:
                chemin = archive_local
            nouveau = restaurer_ensemble(chemin, destination)
        flash(f'Restauration complete verifiee dans {nouveau}. Fermez cette application, ouvrez ce nouveau dossier puis suivez REPRENDRE.txt pour l\'installer et le lancer.', 'success')
        session.pop('recovery_form', None)
    except (ValueError, OSError, sqlite3.Error, zipfile.BadZipFile, KeyError, json.JSONDecodeError) as exc:
        flash('Restauration complete refusee ; le dossier actuel est conserve : '
              + _texte_refus_ensemble(exc, TEXTE_PANNE_RESTAURATION), 'danger')
    return redirect(url_for('parametres.backup'))

NIVEAU_AFFICHAGE_DEFAUT = 'complet'
NIVEAUX_AFFICHAGE = ('complet', 'essentiel')
DENSITE_CARTE_DEFAUT = 'confort'
DENSITES_CARTE = ('confort', 'compact')

def _normaliser_niveau_affichage(valeur):
    """Documentation retirée de la version publique."""
    v = (valeur or '').strip().lower()
    return v if v in NIVEAUX_AFFICHAGE else NIVEAU_AFFICHAGE_DEFAUT

def _normaliser_densite_carte(valeur):
    """Documentation retirée de la version publique."""
    v = (valeur or '').strip().lower()
    return v if v in DENSITES_CARTE else DENSITE_CARTE_DEFAUT

def niveau_affichage_effectif():
    """Documentation retirée de la version publique."""
    return _normaliser_niveau_affichage(get_parametre('niveau_affichage', NIVEAU_AFFICHAGE_DEFAUT))

def densite_carte_effective():
    """Documentation retirée de la version publique."""
    return _normaliser_densite_carte(get_parametre('densite_carte', DENSITE_CARTE_DEFAUT))

def _retour_page_d_origine(defaut):
    """Documentation retirée de la version publique."""
    if not request.referrer:
        return defaut
    try:
        cible = urlsplit(request.referrer)
        origine = urlsplit(request.host_url)
    except ValueError:
        return defaut
    if (cible.scheme, cible.netloc.lower()) != (origine.scheme, origine.netloc.lower()):
        return defaut
    local = cible.path + ('?' + cible.query if cible.query else '')
    return _url_locale(local) or defaut

@bp.route('/affichage/basculer-niveau', methods=['POST'])
def basculer_niveau_affichage():
    """Documentation retirée de la version publique."""
    niveau_actuel = niveau_affichage_effectif()
    nouveau_niveau = 'essentiel' if niveau_actuel == 'complet' else 'complet'
    set_parametre('niveau_affichage', nouveau_niveau)
    return rediriger_localement(_retour_page_d_origine(url_for('dashboard.index')), url_for('dashboard.index'))

@bp.route('/affichage/basculer-densite', methods=['POST'])
def basculer_densite_carte():
    """Documentation retirée de la version publique."""
    densite_actuelle = densite_carte_effective()
    nouvelle_densite = 'compact' if densite_actuelle == 'confort' else 'confort'
    set_parametre('densite_carte', nouvelle_densite)
    return rediriger_localement(_retour_page_d_origine(url_for('dashboard.index')), url_for('dashboard.index'))

def _mode_suivi_normalise(mode, *, autoriser_vide=False):
    try:
        return normaliser_mode_suivi(mode, autoriser_vide=autoriser_vide)
    except ValueError:
        return MODE_SUIVI_DEFAUT

def _mode_suivi_form(mode, *, autoriser_vide=False):
    try:
        return normaliser_mode_suivi(mode, autoriser_vide=autoriser_vide)
    except ValueError:
        return None

def _mode_suivi_label(mode):
    try:
        return impact_mode_suivi(mode)['label']
    except ValueError:
        return impact_mode_suivi(MODE_SUIVI_DEFAUT)['label']

def _mode_suivi_info(mode):
    mode_normalise = _mode_suivi_normalise(mode)
    impact = impact_mode_suivi(mode_normalise)
    return {
        'mode': mode_normalise,
        'libelle': impact['label'],
        'resume': impact['resume'],
        'suivi': impact['suivi'],
        'allege': impact['allege'],
        'locatif': impact['locatif'],
        'cockpit_bancaire': impact['cockpit_bancaire'],
        'consequences': impact['suivi'] + impact['allege'],
    }

def _phrase_biens_suivant_societe(nb):
    if nb <= 0:
        return "Aucun bien ne suit desormais ce choix."
    if nb == 1:
        return "1 bien suit desormais ce choix."
    return f"{nb} biens suivent desormais ce choix."

def _phrase_biens_choix_propre(nb):
    if nb <= 0:
        return "Aucun bien ne garde de choix propre."
    if nb == 1:
        return "1 bien garde un choix propre."
    return f"{nb} biens gardent un choix propre."

def _source_mode_suivi_override(mode_override):
    if mode_override:
        return f"choix propre au bien : {_mode_suivi_label(mode_override)}"
    return "choix de la societe"

def _mode_override_audit(mode_override):
    return mode_override or 'heritage'

def _construire_perimetre_suivi():
    societes = get_societes()
    biens = get_biens()
    societes_par_id = {s.get('id_societe'): s for s in societes}
    nb_biens_par_societe = {}
    nb_choix_propres_par_societe = {}
    for bien in biens:
        id_societe = bien.get('id_societe') or ''
        nb_biens_par_societe[id_societe] = nb_biens_par_societe.get(id_societe, 0) + 1
        if (bien.get('mode_suivi_override') or '').strip():
            nb_choix_propres_par_societe[id_societe] = nb_choix_propres_par_societe.get(id_societe, 0) + 1

    societes_suivi = []
    for societe in societes:
        info = _mode_suivi_info(societe.get('mode_suivi_defaut'))
        societes_suivi.append({
            'id_societe': societe.get('id_societe') or '',
            'nom_societe': (
                societe.get('nom_societe')
                or societe.get('id_societe')
                or 'Société sans nom'
            ),
            'mode': info['mode'],
            'mode_libelle': info['libelle'],
            'resume': info['resume'],
            'nb_biens': nb_biens_par_societe.get(societe.get('id_societe'), 0),
            'nb_biens_suivant_societe': (
                nb_biens_par_societe.get(societe.get('id_societe'), 0)
                - nb_choix_propres_par_societe.get(societe.get('id_societe'), 0)
            ),
            'nb_biens_choix_propre': nb_choix_propres_par_societe.get(societe.get('id_societe'), 0),
            'biens': [],
        })

    biens_suivi = []
    for bien in biens:
        societe = societes_par_id.get(bien.get('id_societe')) or {}
        override = _mode_suivi_normalise(
            bien.get('mode_suivi_override'),
            autoriser_vide=True,
        )
        mode_effectif = mode_suivi_effectif(
            bien={**bien, 'mode_suivi_override': override},
            societe=societe,
        )
        info_effectif = _mode_suivi_info(mode_effectif)
        info_societe = _mode_suivi_info(societe.get('mode_suivi_defaut'))
        biens_suivi.append({
            'id_bien': bien.get('id_bien') or '',
            'adresse': (
                bien.get('adresse_complete')
                or bien.get('adresse_numero_rue')
                or bien.get('id_bien')
                or 'Bien sans adresse'
            ),
            'id_societe': bien.get('id_societe') or '',
            'nom_societe': (
                societe.get('nom_societe')
                or bien.get('nom_societe')
                or 'Société non renseignée'
            ),
            'mode_societe': info_societe['mode'],
            'mode_effectif': info_effectif['mode'],
            'mode_effectif_libelle': info_effectif['libelle'],
            'mode_societe_libelle': info_societe['libelle'],
            'mode_override': override,
            'mode_override_libelle': _mode_suivi_info(override)['libelle'] if override else '',
            'origine': 'Choix propre au bien' if override else 'Suit la société',
            'a_choix_propre': bool(override),
        })

    societes_suivi_par_id = {societe['id_societe']: societe for societe in societes_suivi}
    for bien in biens_suivi:
        societe = societes_suivi_par_id.get(bien['id_societe'])
        if societe is not None:
            societe['biens'].append(bien)

    return {
        'modes_suivi': [_mode_suivi_info(mode) for mode in MODES_SUIVI],
        'societes_suivi': societes_suivi,
        'biens_suivi': biens_suivi,
        'compteurs_suivi': {
            'societes': len(societes_suivi),
            'biens': len(biens_suivi),
            'choix_propres': sum(1 for bien in biens_suivi if bien['a_choix_propre']),
            'suivant_societe': sum(1 for bien in biens_suivi if not bien['a_choix_propre']),
        },
    }

def _preparer_changements_perimetre(form, perimetre):
    erreurs = []
    societes_changes = []
    biens_changes = []
    modes_societes_apres = {}

    for societe in perimetre['societes_suivi']:
        id_societe = societe['id_societe']
        if not id_societe:
            continue
        mode_avant = societe['mode']
        mode_apres = _mode_suivi_form(
            form.get(f"mode_societe_{id_societe}", mode_avant)
        )
        if mode_apres is None:
            erreurs.append(f"Mode invalide pour la societe {societe['nom_societe']}.")
            continue
        modes_societes_apres[id_societe] = mode_apres
        if mode_apres != mode_avant:
            societes_changes.append({
                'id': id_societe,
                'nom': societe['nom_societe'],
                'avant': mode_avant,
                'apres': mode_apres,
                'avant_label': _mode_suivi_label(mode_avant),
                'apres_label': _mode_suivi_label(mode_apres),
                'suivant_societe': societe['nb_biens_suivant_societe'],
                'choix_propres': societe['nb_biens_choix_propre'],
            })

    for bien in perimetre['biens_suivi']:
        id_bien = bien['id_bien']
        if not id_bien:
            continue
        override_avant = bien['mode_override']
        override_apres = _mode_suivi_form(
            form.get(f"mode_bien_{id_bien}", override_avant),
            autoriser_vide=True,
        )
        if override_apres is None:
            erreurs.append(f"Mode invalide pour le bien {bien['adresse']}.")
            continue
        mode_societe_apres = modes_societes_apres.get(
            bien['id_societe'],
            bien['mode_societe'],
        )
        effectif_avant = bien['mode_effectif']
        effectif_apres = override_apres or mode_societe_apres or MODE_SUIVI_DEFAUT
        if override_apres != override_avant:
            source_avant = _source_mode_suivi_override(override_avant)
            source_apres = _source_mode_suivi_override(override_apres)
            biens_changes.append({
                'id': id_bien,
                'adresse': bien['adresse'],
                'id_societe': bien['id_societe'],
                'nom_societe': bien['nom_societe'],
                'avant': override_avant,
                'apres': override_apres,
                'avant_audit': _mode_override_audit(override_avant),
                'apres_audit': _mode_override_audit(override_apres),
                'source_avant': source_avant,
                'source_apres': source_apres,
                'effectif_avant': effectif_avant,
                'effectif_apres': effectif_apres,
                'avant_label': 'Suit la société' if not override_avant else _mode_suivi_label(override_avant),
                'apres_label': 'Suit la société' if not override_apres else _mode_suivi_label(override_apres),
            })

    return {
        'societes': societes_changes,
        'biens': biens_changes,
        'erreurs': erreurs,
    }

def _appliquer_changements_perimetre(changements):
    with get_db_context(commit=True) as conn:
        for societe in changements['societes']:
            conn.execute(
                "UPDATE societes SET mode_suivi_defaut=? WHERE id_societe=?",
                (societe['apres'], societe['id']),
            )
        for bien in changements['biens']:
            conn.execute(
                "UPDATE biens SET mode_suivi_override=? WHERE id_bien=?",
                (bien['apres'], bien['id']),
            )

def _journaliser_changements_perimetre(changements, ip_source=''):
    audit_ids = []
    for societe in changements['societes']:
        detail_avant = (
            f"entite_id={societe['id']}; mode_suivi_defaut={societe['avant']}; "
            f"consequence={societe['suivant_societe']} biens suivaient le choix de la societe, "
            f"{societe['choix_propres']} biens avaient un choix propre"
        )
        detail_apres = (
            f"entite_id={societe['id']}; mode_suivi_defaut={societe['apres']}; "
            f"consequence={_phrase_biens_suivant_societe(societe['suivant_societe'])} "
            f"{_phrase_biens_choix_propre(societe['choix_propres'])}"
        )
        audit_id = enregistrer_action(
            'modification',
            'societe',
            societe['id'],
            "Mode de suivi societe modifie depuis le perimetre de suivi",
            detail_avant=detail_avant,
            detail_apres=detail_apres,
            ip_source=ip_source,
        )
        if audit_id:
            audit_ids.append(audit_id)

    for bien in changements['biens']:
        consequence = (
            f"Ce bien passe de {bien['source_avant']} a {bien['source_apres']}."
        )
        detail_avant = (
            f"entite_id={bien['id']}; mode_suivi_override={bien['avant_audit']}; "
            f"source={bien['source_avant']}; mode_effectif={bien['effectif_avant']}"
        )
        detail_apres = (
            f"entite_id={bien['id']}; mode_suivi_override={bien['apres_audit']}; "
            f"source={bien['source_apres']}; mode_effectif={bien['effectif_apres']}; "
            f"consequence={consequence}"
        )
        audit_id = enregistrer_action(
            'modification',
            'bien',
            bien['id'],
            "Mode de suivi bien modifie depuis le perimetre de suivi",
            detail_avant=detail_avant,
            detail_apres=detail_apres,
            ip_source=ip_source,
        )
        if audit_id:
            audit_ids.append(audit_id)

    return audit_ids

def _flasher_resume_changements(changements, audit_ids):
    nb_societes = len(changements['societes'])
    nb_biens = len(changements['biens'])
    flash(
        f"Perimetre de suivi enregistre : {nb_societes} societe(s) et {nb_biens} bien(s) modifies.",
        'success',
    )
    if changements['societes']:
        resume = '; '.join(
            f"{c['nom']} : {c['avant_label']} -> {c['apres_label']}"
            for c in changements['societes'][:4]
        )
        if len(changements['societes']) > 4:
            resume += '; ...'
        flash(f"Societes modifiees : {resume}", 'info')
    if changements['biens']:
        resume = '; '.join(
            f"{c['adresse']} : {c['avant_label']} -> {c['apres_label']}"
            for c in changements['biens'][:4]
        )
        if len(changements['biens']) > 4:
            resume += '; ...'
        flash(f"Biens modifies : {resume}", 'info')
    if audit_ids:
        flash(
            "Chaque modification est inscrite au journal d'audit ; le retour arriere reste disponible depuis le journal tant que c'est le dernier changement.",
            'info',
        )

@bp.route('/journal')
def journal_audit_page():
    """Documentation retirée de la version publique."""
    entite_type = request.args.get('entite_type', '')
    type_action = request.args.get('type_action', '')
    date_debut  = request.args.get('date_debut', '')
    date_fin    = request.args.get('date_fin', '')
    limite      = safe_int(request.args.get('limite'), 200)
    recherche   = request.args.get('q', '').strip()
    page        = safe_int(request.args.get('page'), 1)

    filtres = dict(
        entite_type=entite_type or None,
        type_action=type_action or None,
        date_debut=date_debut or None,
        date_fin=date_fin or None,
        recherche=recherche or None,
    )

    total_filtre   = compter_journal_audit(**filtres)
    total_effectif = min(total_filtre, max(limite, 0))
    pg = paginer_info(total_effectif, page, par_page=50)
    offset    = (pg['page'] - 1) * pg['par_page']
    sql_limit = max(0, min(pg['par_page'], total_effectif - offset))
    entries = get_journal_audit(limite=sql_limit, offset=offset, **filtres)
    stats = get_stats_journal()

    entries = enrichir_retours_mode_suivi(entries)

    return render_template('journal_audit.html',
                           entries=entries, stats=stats, pg=pg,
                           filtre_entite=entite_type,
                           filtre_action=type_action,
                           filtre_date_debut=date_debut,
                           filtre_date_fin=date_fin,
                           filtre_limite=limite,

                           total_reel=total_filtre,
                           recherche=recherche,
                           placeholder="Rechercher dans le journal…",
                               fiche_mode='lecture', fiche_contexte=contexte_global('Journal des modifications', periode=periode_dates(date_debut, date_fin)))

@bp.route('/journal/automatique')
def journal_actions_auto_page():
    """Documentation retirée de la version publique."""
    id_societe = request.args.get('id_societe', '').strip()
    type_action = request.args.get('type_action', '').strip()
    date_debut  = request.args.get('date_debut', '').strip()
    date_fin    = request.args.get('date_fin', '').strip()
    page        = safe_int(request.args.get('page'), 1)

    filtres = dict(
        est_automatique=True,
        id_societe=id_societe or None,
        type_action=type_action or None,
        date_debut=date_debut or None,
        date_fin=date_fin or None,
    )
    total = compter_journal_audit(**filtres)
    pg = paginer_info(total, page, par_page=50)
    offset = (pg['page'] - 1) * pg['par_page']
    entries = get_journal_audit(limite=pg['par_page'], offset=offset, **filtres)

    for e in entries:
        e['resultat_lisible'] = ''
        e['lien_objet'] = ''
        brut = e.get('detail_apres') or ''
        if brut:
            try:
                donnees = json.loads(brut)
                e['resultat_lisible'] = donnees.get('resultat', '')
                e['lien_objet'] = donnees.get('lien_url', '')
            except (ValueError, TypeError, AttributeError):
                pass

    return render_template('journal_actions_auto.html',
                           entries=entries, pg=pg,
                           societes=get_societes(),
                           filtre_societe=id_societe,
                           filtre_action=type_action,
                           filtre_date_debut=date_debut,
                           filtre_date_fin=date_fin,
                               fiche_mode='lecture', fiche_contexte=contexte_global('Actions automatiques', portee=portee_filtree(id_societe, societes=get_societes()), periode=periode_dates(date_debut, date_fin)))

@bp.route('/journal/purger/apercu')
def journal_purger_apercu():
    """Documentation retirée de la version publique."""
    nb_jours_raw = (request.args.get('nb_jours') or '').strip()
    try:
        nb_jours = int(nb_jours_raw)
        if nb_jours <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'erreur': 'Durée invalide.'}), 400
    nb = compter_journal_audit_a_purger(nb_jours)
    return jsonify({'ok': True, 'nb_jours': nb_jours, 'nb_entrees': nb})

@bp.route('/journal/purger', methods=['POST'])
def journal_purger():
    """Documentation retirée de la version publique."""
    nb_jours_raw = (request.form.get('nb_jours') or '').strip()
    try:
        nb_jours = int(nb_jours_raw)
        if nb_jours <= 0:
            raise ValueError
    except (TypeError, ValueError):
        if request.method == 'POST' and est_carte_interne():
            return refus_carte_interne('journal-purger', request.url, "Duree de purge invalide : aucune entree du journal n'a ete supprimee.")
        flash("Duree de purge invalide : aucune entree du journal n'a ete supprimee.", 'warning')
        return redirect(url_for('parametres.journal_audit_page'))
    if request.form.get('confirmation_purge_journal') != '1':
        if request.method == 'POST' and est_carte_interne():
            return refus_carte_interne('journal-purger', request.url, "Purge annulée : la case de confirmation n'a pas été cochée.")
        flash("Purge annulée : la case de confirmation n'a pas été cochée.", 'warning')
        return redirect(url_for('parametres.journal_audit_page'))
    try:
        nb = purger_journal_audit(nb_jours)
        flash(f"{nb} entrée(s) supprimée(s) du journal (> {nb_jours} jours).", 'success')
        return redirect(url_for('parametres.journal_audit_page'))
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : journal_purger")
            return verification_carte_interne(
                'journal-purger', request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                url_for('parametres.journal_audit_page'))
        raise

@bp.route('/journal/mode-suivi/<int:id_action>/retour', methods=['POST'])
def journal_retour_mode_suivi(id_action):
    """Documentation retirée de la version publique."""

    next_url = _url_locale(request.form.get('next')) or url_for('parametres.journal_audit_page')

    if request.form.get('confirmation_retour_mode_suivi') != '1':
        if request.method == 'POST' and est_carte_interne():
            return refus_carte_interne('journal-mode-suivi:' + str(id_action), request.url, 'Retour arriere refuse : confirmation explicite manquante.')
        flash("Retour arriere refuse : confirmation explicite manquante.", 'warning')
        return rediriger_localement(next_url, url_for('parametres.journal_audit_page'))

    try:
        succes, message = annuler_mode_suivi_depuis_audit(
            id_action,
            ip_source=request.remote_addr,
        )
        if not succes and est_carte_interne():
            return refus_carte_interne('journal-mode-suivi:' + str(id_action), request.url, message)
        flash(message, 'success' if succes else 'warning')
        return rediriger_localement(next_url, url_for('parametres.journal_audit_page'))
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : journal_retour_mode_suivi")
            return verification_carte_interne(
                'journal-mode-suivi:' + str(id_action), request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                next_url)
        raise

@bp.route('/parametres/emails')
def modeles_email_liste():
    """Documentation retirée de la version publique."""
    modeles = get_modeles_email()
    categories = sorted(set(m.get('categorie', 'general') for m in modeles))
    return render_template('modeles_email_liste.html',
                           modeles=modeles,
                           categories=categories,
                               fiche_mode='lecture', fiche_contexte=contexte_global('Modèles d’email'))

def _exemple_modele_email():
    """Documentation retirée de la version publique."""
    return {
        'identite_complete':   'M. Jean Dupont',
        'adresse_complete':    '12 rue des Lilas, 75001 Paris',
        'mois_facturation':    '2024-01',
        'loyer_hc':            '800.00',
        'charges':             '50.00',
        'total':               '850.00',
        'url_quittance':       f'{get_base_url()}/quittances/1',
        'montant_total':       '850.00',
        'lignes_detail':       '  - 2024-01 : 850.00 €',
        'bailleur':            'Le bailleur (exemple)',
        'nom_societe':         'SCI Exemple',
        'representant_legal':  'Le bailleur (exemple)',
        'date_expiration_bail': '2024-12-31',
    }

@bp.route('/parametres/emails/<id_modele>', methods=['GET', 'POST'])
def modeles_email_modifier(id_modele):
    """Documentation retirée de la version publique."""
    modele = get_modele_email(id_modele)
    if not modele:
        if request.method == 'POST' and est_carte_interne():
            return refus_carte_interne('modele-modifier:' + id_modele, request.url, 'Modèle introuvable.')
        flash('Modèle introuvable.', 'danger')
        return redirect(url_for('parametres.modeles_email_liste'))

    modele_affiche = modele
    apercu_saisi = None
    if request.method == 'POST':
        nom    = request.form.get('nom', '').strip()
        sujet  = request.form.get('sujet', '').strip()
        corps  = request.form.get('corps', '').strip()

        geste = request.form.get('geste', 'enregistrer')
        if geste == 'apercu':
            modele_affiche = {**modele, 'nom': nom, 'sujet': sujet, 'corps': corps}
            apercu_saisi = rendre_apercu_email(sujet, corps, _exemple_modele_email())
            if apercu_saisi['erreur']:
                flash(phrase_refus_enregistrement_modele(apercu_saisi['erreur']), 'warning')
        elif not nom or not sujet or not corps:
            if request.method == 'POST' and est_carte_interne():
                return refus_carte_interne('modele-modifier:' + id_modele, request.url, 'Nom, sujet et corps sont obligatoires.')
            flash('Nom, sujet et corps sont obligatoires.', 'warning')
        elif (problemes := analyser_modele_email(sujet, corps, variables_du_modele(modele))):

            phrase = phrase_refus_enregistrement_modele(decrire_problemes_modele(problemes))
            if est_carte_interne():
                return refus_carte_interne('modele-modifier:' + id_modele, request.url, phrase)
            flash(phrase, 'warning')
            modele_affiche = {**modele, 'nom': nom, 'sujet': sujet, 'corps': corps}
        else:
            try:
                sauvegarder_modele_email(
                    id_modele,
                    nom=nom,
                    sujet=sujet,
                    corps=corps,
                    variables=modele.get('variables', ''),
                    categorie=modele.get('categorie', 'general'),
                )
                enregistrer_action('modification', 'systeme', id_modele,
                                   f"Modèle email modifié : {nom}",
                                   ip_source=request.remote_addr)
                flash(f'Modèle « {nom} » sauvegardé.', 'success')
                return redirect(url_for('parametres.modeles_email_liste'))
            except Exception:
                if est_carte_interne():
                    logging.exception("Résultat à vérifier : modeles_email_modifier")
                    return verification_carte_interne(
                        'modele-modifier:' + id_modele, request.url,
                        "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                        url_for('parametres.modeles_email_modifier', id_modele=id_modele))
                raise

    apercu = apercu_saisi or rendre_apercu_email(
        modele_affiche['sujet'], modele_affiche['corps'], _exemple_modele_email())
    if apercu['erreur']:
        apercu = None

    return render_template('modeles_email_form.html',
                           modele=modele_affiche,
                           apercu=apercu,
                               fiche_mode='edition', fiche_contexte=contexte_global('Modifier le modèle d’email', retour_url=url_for('parametres.modeles_email_liste'), retour_libelle='Modèles d’email'))

@bp.route('/parametres/emails/<id_modele>/reinitialiser', methods=['POST'])
def modeles_email_reinitialiser(id_modele):
    """Documentation retirée de la version publique."""
    defaut = next((m for m in MODELES_EMAIL_DEFAUT if m['id_modele'] == id_modele), None)
    if not defaut:
        if request.method == 'POST' and est_carte_interne():
            return refus_carte_interne('modele-reinitialiser:' + id_modele, request.url, 'Aucune valeur par défaut disponible pour ce modèle.')
        flash('Aucune valeur par défaut disponible pour ce modèle.', 'warning')
        return redirect(url_for('parametres.modeles_email_modifier', id_modele=id_modele))
    try:
        sauvegarder_modele_email(
            defaut['id_modele'],
            nom=defaut['nom'],
            sujet=defaut['sujet'],
            corps=defaut['corps'],
            variables=defaut.get('variables', ''),
            categorie=defaut.get('categorie', 'general'),
        )
        enregistrer_action('modification', 'systeme', id_modele,
                           f"Modèle email réinitialisé : {defaut['nom']}",
                           ip_source=request.remote_addr)
        flash(f'Modèle « {defaut["nom"]} » réinitialisé aux valeurs par défaut.', 'success')
        return redirect(url_for('parametres.modeles_email_modifier', id_modele=id_modele))
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : modeles_email_reinitialiser")
            return verification_carte_interne(
                'modele-reinitialiser:' + id_modele, request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                url_for('parametres.modeles_email_modifier', id_modele=id_modele))
        raise

@bp.route('/parametres/api-legifrance', methods=['GET', 'POST'])
def parametres_api_legifrance():
    """Documentation retirée de la version publique."""
    if request.method == 'POST':
        try:
            f = request.form
            set_parametre('piste_client_id',     f.get('piste_client_id', '').strip())
            set_parametre('piste_client_secret', f.get('piste_client_secret', '').strip())
            flash("Cles API PISTE enregistrees. Le registre local fonctionne aussi sans cette option.", 'success')

            return redirect(url_for('parametres.parametres_api_legifrance'))
        except Exception:
            if est_carte_interne():
                logging.exception("Résultat à vérifier : parametres_api_legifrance")
                return verification_carte_interne(
                    'parametres-legifrance', request.url,
                    "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                    url_for('parametres.parametres_api_legifrance'))
            raise

    client_id     = get_parametre('piste_client_id', '')
    client_secret = get_parametre('piste_client_secret', '')
    api_ok        = legifrance_api.api_configuree()
    test_resultat = None

    if request.args.get('action') == 'tester':
        if not api_ok:
            test_resultat = {
                'ok': False,
                'message': "Aucune cle PISTE n'est configuree pour le test.",
            }
        elif legifrance_api.connexion_active():
            test_resultat = {
                'ok': True,
                'message': "Connexion API PISTE reussie.",
            }
        else:
            test_resultat = {
                'ok': False,
                'message': "Connexion API PISTE echouee. Verifiez vos cles et votre acces reseau.",
            }

    return render_template('parametres_api_legifrance.html',
                           client_id=client_id,
                           client_secret=client_secret,
                           api_ok=api_ok,
                           test_resultat=test_resultat,
                               fiche_mode='edition', fiche_contexte=contexte_global('Accès API Légifrance'))

@bp.route('/parametres/modules', methods=['GET', 'POST'])
def parametres_modules():
    """Documentation retirée de la version publique."""
    import modules
    if request.method == 'POST':
        if request.form.get('section_modules') != '1':
            flash("Aucun changement : formulaire incomplet. Rechargez l'écran des modules, puis enregistrez de nouveau.", 'warning')
            return redirect(destination_navigation(url_for('parametres.parametres_modules')))
        for module in modules.MODULES:
            cle = modules.cle_parametre(module['id'])
            set_parametre(cle, '1' if request.form.get(cle) in ('1', 'on') else '0')
        flash('Modules enregistrés.', 'success')
        return redirect(destination_navigation(url_for('parametres.parametres_modules')))
    coupes = modules.modules_coupes()
    liste = [dict(module, champ=modules.cle_parametre(module['id']), actif=module['id'] not in coupes) for module in modules.MODULES]
    return render_template('parametres_modules.html', modules=liste)

@bp.route('/parametres', methods=['GET','POST'])
def parametres_smtp():
    if request.method == 'POST':
        try:
            f = request.form

            for cle in ('smtp_host','smtp_port','smtp_user','smtp_from',
                        'alertes_bail_actif',
                        'alertes_bail_dest','alertes_bail_jours'):
                if cle in f:
                    set_parametre(cle, f.get(cle,''))

            if f.get('effacer_smtp_mdp') == '1':
                set_parametre('smtp_mdp', '')
                set_parametre('smtp_password', '')
            elif f.get('smtp_mdp', ''):
                set_parametre('smtp_mdp', f.get('smtp_mdp', ''))

            if 'alertes_bail_actif' not in f and ('alertes_bail_dest' in f or 'alertes_bail_jours' in f):
                set_parametre('alertes_bail_actif', '')

            if 'niveau_affichage' in f:
                set_parametre('niveau_affichage', _normaliser_niveau_affichage(f.get('niveau_affichage', '')))
            if 'densite_carte' in f:
                set_parametre('densite_carte', _normaliser_densite_carte(f.get('densite_carte', '')))

            id_societe_active = session.get('id_societe')
            if f.get('section_quittances') == '1' and id_societe_active:
                from db.champs_quittance import enregistrer_reglages_quittance
                enregistrer_reglages_quittance(f, id_societe_active)
            flash('Paramètres sauvegardés.', 'success')
            return redirect(destination_navigation(url_for('parametres.parametres_smtp')))
        except Exception:
            if est_carte_interne():
                logging.exception("Résultat à vérifier : parametres_smtp")
                return verification_carte_interne(
                    'parametres-smtp', request.url,
                    "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                    url_for('parametres.parametres_smtp'))
            raise

    smtp  = {k: v for k, v in get_parametres_smtp_bruts().items() if k not in ('smtp_mdp', 'smtp_password')}
    from db.quittances_presentation import reglage_quittance_qr
    id_societe_active = session.get('id_societe')
    extra = {
        'quittance_qr'         : reglage_quittance_qr(id_societe_active),
        'envoi_actif'          : envoi_courriels_actif(),
        'alertes_bail_actif'   : get_parametre('alertes_bail_actif', '0'),
        'alertes_bail_dest'    : get_parametre('alertes_bail_dest', ''),
        'alertes_bail_jours'   : get_parametre('alertes_bail_jours', '90'),
        'niveau_affichage'     : niveau_affichage_effectif(),
        'densite_carte'        : densite_carte_effective(),
    }
    return render_template('parametres_smtp.html', smtp=smtp, extra=extra,
        fiche_mode='edition', fiche_contexte=contexte_global(
            'Email, alertes et affichage' if envoi_courriels_actif() and not base_de_preuve_courante()
            else 'Affichage et quittances'))

@bp.route('/parametres/automatisation', methods=['GET', 'POST'])
def parametres_automatisation():
    """Documentation retirée de la version publique."""
    from db.automatisation import (
        liste_actes_automatisables, definir_mode_automatisation, ACTES_AUTOMATISABLES,
    )
    from flask import session

    id_societe = session.get('id_societe') or None

    if request.method == 'POST':
        try:
            code_acte = (request.form.get('code_acte') or '').strip()
            valeur = (request.form.get('mode') or '').strip()
            if code_acte not in ACTES_AUTOMATISABLES:
                if request.method == 'POST' and est_carte_interne():
                    return refus_carte_interne('automatisation:' + code_acte, request.url, "Type d'acte inconnu.")
                flash("Type d'acte inconnu.", 'danger')
            elif not definir_mode_automatisation(code_acte, valeur, id_societe=id_societe):
                if request.method == 'POST' and est_carte_interne():
                    return refus_carte_interne('automatisation:' + code_acte, request.url, 'Valeur de réglage invalide.')
                flash("Valeur de réglage invalide.", 'danger')
            else:
                libelle_valeur = 'Automatique' if valeur == 'automatique' else 'Préparer et me demander'
                enregistrer_action(
                    'modification', 'parametre', code_acte,
                    f"Réglage d'automatisation « {ACTES_AUTOMATISABLES[code_acte]['libelle']} » "
                    f"changé en « {libelle_valeur} »"
                )
                flash("Réglage enregistré.", 'success')
            return redirect(url_for('parametres.parametres_automatisation'))
        except Exception:
            if est_carte_interne():
                logging.exception("Résultat à vérifier : parametres_automatisation")
                return verification_carte_interne(
                    'automatisation:' + (request.form.get('code_acte') or '').strip(), request.url,
                    "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                    url_for('parametres.parametres_automatisation'))
            raise

    actes = liste_actes_automatisables(id_societe=id_societe)
    return render_template('parametres_automatisation.html', actes=actes,
        fiche_mode='edition', fiche_contexte=contexte_global('Automatisation des actes', portee=portee_filtree(id_societe, societes=get_societes()) if id_societe else 'Réglages globaux par défaut'))

_PAR_PAGE_JOURNAL_IMPORT_AUTO = 20

def _horodatage_fr(horodatage):
    """Documentation retirée de la version publique."""
    if not horodatage:
        return horodatage
    try:
        dt = datetime.strptime(horodatage, '%Y-%m-%d %H:%M:%S')
    except (ValueError, TypeError):
        return horodatage
    return dt.strftime('%d/%m/%Y %H:%M')

@bp.route('/parametres/import_auto', methods=['GET', 'POST'])
def parametres_import_auto():
    """Documentation retirée de la version publique."""
    from services.import_auto import (
        lire_mode_import, definir_mode_import, MODE_AUTO, MODES_AUTORISES, TYPE_DOCUMENT_JAMAIS_AUTO,
        lister_imports_auto, compter_imports_auto,
        libelle_affichage_type_document,
    )
    from services.ia.gemma_import_client import SCHEMAS_EXTRACTION_PURE

    page = max(1, safe_int(request.args.get('page'), 1))

    if request.method == 'POST':
        try:
            type_document = (request.form.get('type_document') or '').strip()
            mode = (request.form.get('mode') or '').strip()
            page_retour = safe_int(request.form.get('page'), page)
            if type_document not in SCHEMAS_EXTRACTION_PURE:
                if request.method == 'POST' and est_carte_interne():
                    return refus_carte_interne('import-auto:' + type_document, request.url, 'Type de document inconnu.')
                flash("Type de document inconnu.", 'danger')
            elif est_carte_interne() and (mode.lower() not in MODES_AUTORISES
                    or (mode.lower() == MODE_AUTO and type_document == TYPE_DOCUMENT_JAMAIS_AUTO)):
                return refus_carte_interne('import-auto:' + type_document, request.url,
                                          'Valeur de réglage invalide pour ce type de document.')
            elif not definir_mode_import(type_document, mode):
                if est_carte_interne():
                    return verification_carte_interne('import-auto:' + type_document, request.url,
                        'L’enregistrement du réglage n’a pas pu être confirmé. Vérifiez sa valeur actuelle.',
                        url_for('parametres.parametres_import_auto', page=page_retour))
                flash("Valeur de réglage invalide.", 'danger')
            else:
                libelle_valeur = 'Automatique' if mode == MODE_AUTO else 'Préparer et me demander'
                enregistrer_action(
                    'modification', 'parametre', type_document,
                    f"Réglage d'import automatique « {type_document} » "
                    f"changé en « {libelle_valeur} »"
                )
                flash("Réglage enregistré.", 'success')
            return redirect(destination_navigation(url_for('parametres.parametres_import_auto', page=page_retour)))
        except Exception:
            if est_carte_interne():
                logging.exception("Résultat à vérifier : parametres_import_auto")
                return verification_carte_interne(
                    'import-auto:' + (request.form.get('type_document') or '').strip(), request.url,
                    "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                    url_for('parametres.parametres_import_auto'))
            raise

    types = [
        {
            'type_document': t,
            'libelle_affichage': libelle_affichage_type_document(t),
            'mode': lire_mode_import(t),
        }
        for t in SCHEMAS_EXTRACTION_PURE
    ]

    total_journal = compter_imports_auto()
    pg = paginer_info(total_journal, page, _PAR_PAGE_JOURNAL_IMPORT_AUTO)
    offset = (pg['page'] - 1) * _PAR_PAGE_JOURNAL_IMPORT_AUTO
    journal = lister_imports_auto(limit=_PAR_PAGE_JOURNAL_IMPORT_AUTO, offset=offset)
    for ligne in journal:
        ligne['horodatage'] = _horodatage_fr(ligne.get('horodatage'))

        ligne['type_document_affichage'] = libelle_affichage_type_document(
            ligne.get('type_document'),
        )
    nb_non_revus = compter_imports_auto(revu=False)

    return render_template(
        'parametres_import_auto.html',
        types=types, journal=journal, pg=pg, nb_non_revus=nb_non_revus,
        fiche_mode='edition', fiche_contexte=contexte_global('Import automatique : réglages et revue'))

@bp.route('/parametres/import_auto/marquer_revu/<int:id_journal>', methods=['POST'])
def parametres_import_auto_marquer_revu(id_journal):
    """Documentation retirée de la version publique."""
    from services.import_auto import marquer_revu

    page_retour = safe_int(request.form.get('page'), 1)
    try:
        if marquer_revu(id_journal, True):
            flash("Import marqué comme revu.", 'success')
        else:
            if request.method == 'POST' and est_carte_interne():
                return refus_carte_interne('import-auto-revu:' + str(id_journal), request.url, 'Entrée de journal introuvable.')
            flash("Entrée de journal introuvable.", 'warning')
        return redirect(url_for('parametres.parametres_import_auto', page=page_retour))
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : parametres_import_auto_marquer_revu")
            return verification_carte_interne(
                'import-auto-revu:' + str(id_journal), request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                url_for('parametres.parametres_import_auto', page=page_retour))
        raise

@bp.route('/parametres/qif-mapping', methods=['GET', 'POST'])
def qif_mapping():
    """Documentation retirée de la version publique."""
    if request.method == 'POST':
        try:
            compte_qif = (request.form.get('compte_qif') or '').strip()
            id_societe = (request.form.get('id_societe') or '').strip()
            societes_valides = {s['id_societe'] for s in get_societes()}
            if not compte_qif:
                if request.method == 'POST' and est_carte_interne():
                    return refus_carte_interne('qif-correspondance', request.url, 'Le libellé du compte QIF est obligatoire.')
                flash("Le libellé du compte QIF est obligatoire.", 'warning')
            elif id_societe not in societes_valides:
                if request.method == 'POST' and est_carte_interne():
                    return refus_carte_interne('qif-correspondance', request.url, 'Société invalide ou inconnue.')
                flash("Société invalide ou inconnue.", 'danger')
            else:
                set_qif_mapping_compte(compte_qif, id_societe)
                enregistrer_action(
                    'modification', 'parametre', compte_qif,
                    f"Correspondance QIF enregistrée : « {compte_qif} » -> {id_societe}",
                    ip_source=request.remote_addr,
                )
                flash(f"Correspondance enregistrée : « {compte_qif} » -> {id_societe}.", 'success')
            return redirect(url_for('parametres.qif_mapping'))
        except Exception:
            if est_carte_interne():
                logging.exception("Résultat à vérifier : qif_mapping")
                return verification_carte_interne(
                    'qif-correspondance', request.url,
                    "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                    url_for('parametres.qif_mapping'))
            raise

    return render_template(
        'parametres_qif_mapping.html',
        mappings=get_qif_mapping_comptes(),
        societes=get_societes(),
        fiche_mode='edition', fiche_contexte=contexte_global('Correspondances des comptes QIF'))

@bp.route('/parametres/qif-mapping/supprimer', methods=['POST'])
def qif_mapping_supprimer():
    """Documentation retirée de la version publique."""
    compte_qif = (request.form.get('compte_qif') or '').strip()
    try:
        if compte_qif:
            delete_qif_mapping_compte(compte_qif)
            enregistrer_action(
                'suppression', 'parametre', compte_qif,
                f"Correspondance QIF supprimée : « {compte_qif} »",
                ip_source=request.remote_addr,
            )
            flash(f"Correspondance « {compte_qif} » supprimée.", 'success')
        return redirect(url_for('parametres.qif_mapping'))
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : qif_mapping_supprimer")
            return verification_carte_interne(
                'qif-supprimer:' + compte_qif, request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                url_for('parametres.qif_mapping'))
        raise

def _trouver_backup_consolide(nom_fichier, emplacement):
    """Documentation retirée de la version publique."""
    for entree in list_backups_consolides():
        if entree['nom'] == nom_fichier and entree['emplacement'] == emplacement:
            return entree
    return None

@bp.route('/backup', methods=['GET', 'POST'])
def backup():
    if request.method == 'POST':
        try:
            action = request.form.get('action', 'sauvegarder')
            if action == 'sauvegarder':
                chemin = backup_db()
                if chemin:
                    flash(f'Sauvegarde créée : {os.path.basename(chemin)}', 'success')
                    enregistrer_action('backup', 'systeme', '',
                                       "Sauvegarde manuelle effectuée",
                                       ip_source=request.remote_addr)
                else:
                    if request.method == 'POST' and est_carte_interne():
                        return refus_carte_interne('backup-creer', request.url, 'Base de données introuvable.')
                    flash('Base de données introuvable.', 'danger')
            elif action == 'definir_destination':
                chemin_saisi = (request.form.get('destination') or '').strip()
                resultat = definir_destination_backup(chemin_saisi)
                if resultat['ok']:
                    msg = f"Destination des sauvegardes enregistrée : {resultat['chemin']}"
                    if resultat.get('avertissement_dans_app'):
                        msg += (" — ATTENTION : ce dossier est À L'INTÉRIEUR du dossier "
                                "de l'application. En cas de perte du dossier applicatif, "
                                "les sauvegardes seraient perdues avec lui. Un dossier "
                                "extérieur est recommandé.")
                        flash(msg, 'warning')
                    else:
                        flash(msg, 'success')
                    enregistrer_action('modification', 'parametre', 'backup_destination',
                                       f"Destination des sauvegardes modifiée : {resultat['chemin']}",
                                       ip_source=request.remote_addr)
                else:
                    if request.method == 'POST' and est_carte_interne():
                        return refus_carte_interne('backup-destination', request.url, f"Destination refusée : {resultat['erreur']}")
                    flash(f"Destination refusée : {resultat['erreur']}", 'danger')
            return redirect(url_for('parametres.backup'))
        except Exception:
            if est_carte_interne():
                logging.exception("Résultat à vérifier : backup")
                return verification_carte_interne(
                    'backup-destination' if request.form.get('action') == 'definir_destination' else 'backup-creer', request.url,
                    "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                    url_for('parametres.backup'))
            raise

    sauvegardes = list_backups_consolides()
    destination_configuree = get_parametre('backup_destination', '')
    destination_effective   = resoudre_destination_backup()

    derniere_str = get_parametre('derniere_sauvegarde_auto', '')
    derniere_dt  = None
    sauvegarde_du_jour = False
    derniere_sauvegarde_corrompue = False
    if derniere_str:
        try:
            from db.backup import heure_sauvegarde
            derniere_dt   = datetime.fromisoformat(derniere_str)
            sauvegarde_du_jour = derniere_dt.date() == heure_sauvegarde().date()
        except Exception as exc:

            from helpers import log_exception_visible
            log_exception_visible(
                "routes/parametres.py:backup — date derniere_sauvegarde_auto corrompue",
                exc,
            )
            derniere_sauvegarde_corrompue = True

    from db.backup import instant_en_clair
    marqueur_attente = lire_marqueur_restauration()
    preparee_le = instant_en_clair((marqueur_attente or {}).get('horodatage'))
    marqueur_echec    = lire_marqueur_echec_restauration()
    derniere_restauration_str = get_parametre('derniere_restauration', '')
    derniere_restauration = None
    if derniere_restauration_str:
        try:
            derniere_restauration = json.loads(derniere_restauration_str)
        except (ValueError, TypeError):
            derniere_restauration = None

    copie_securite_retrouvee = None
    if derniere_restauration and derniere_restauration.get('copie_securite'):
        for s in sauvegardes:
            if s['nom'] == derniere_restauration['copie_securite']:
                copie_securite_retrouvee = {'nom': s['nom'], 'emplacement': s['emplacement']}
                break
    etat_restauration = []
    etat_restauration_str = get_parametre('restauration_a_verifier', '')
    if etat_restauration_str:
        try:
            lu = json.loads(etat_restauration_str)
        except (ValueError, TypeError):
            lu = []
        etat_restauration = [e for e in lu if isinstance(e, dict)] if isinstance(lu, list) else []
    exercices_a_verifier = []
    situation_exercices_illisible = False
    if etat_restauration:

        from db.retours_restauration import situation_exercices_a_verifier
        from db import journal_clotures as jc_restauration
        try:
            situations = situation_exercices_a_verifier(etat_restauration)
        except Exception:  # noqa: BLE001 — m-5 : la page Sauvegardes porte le premier recours, elle ne doit jamais tomber
            logging.exception("Résultat à vérifier : backup — situation des exercices à vérifier illisible")
            situations = []
            situation_exercices_illisible = True
        for entree_etat, situation in zip(etat_restauration, situations):
            raisons = entree_etat.get('raisons') or {}
            verrouille = bool(situation.get('verrouille'))
            avec_registre = situation.get('avec_registre', entree_etat.get('avec_registre'))
            exercices_a_verifier.append({
                'id_societe': entree_etat.get('id_societe', ''), 'nom_societe': entree_etat.get('nom_societe', ''),
                'date_debut': entree_etat.get('date_debut', ''), 'date_fin': entree_etat.get('date_fin', ''),
                'id_exercice': situation.get('id_exercice') or entree_etat.get('id_exercice') or '',
                'existe': bool(situation.get('existe', entree_etat.get('id_exercice'))),
                'verrouille': verrouille, 'avec_registre': bool(avec_registre),
                'raisons_texte': jc_restauration.raisons_en_texte(entree_etat),
                'ecritures': raisons.get('ecritures') or [],
                'comptes_arretes_perdus': bool((raisons.get('rang') or {}).get('etat') == 'arrete' and verrouille),
                'verrou_ne_se_leve_plus': bool(situation.get('verrou_ne_se_leve_plus')),
                'second_libelle': bool(verrouille or not avec_registre),
                'phrase_issue': jc_restauration.PHRASE_ISSUE,
            })

    from db import journal_externe
    carnet_ecran = journal_externe.etat_pour_ecran()
    alteration_carnet = carnet_ecran.get('alteration') or {}
    carnet_securite = {'genre': alteration_carnet.get('genre') or '', 'rang': alteration_carnet.get('rang') or 0,
                       'pas_a_jour': bool(carnet_ecran.get('pas_a_jour')), 'raison': carnet_ecran.get('raison') or '',
                       'complete': carnet_ecran.get('complete_au_demarrage') or 0, 'liste': None}
    if carnet_securite['genre'] == 'coupe':
        try:
            from db import core as core_carnet
            from db import retours_restauration as rr_carnet
            ecarts_carnet = rr_carnet.comparer_faits(journal_externe.lire()['faits'], rr_carnet.lire_faits(core_carnet.DB_PATH))
            carnet_securite['liste'] = rr_carnet.retours_de(ecarts_carnet)
        except Exception:  # noqa: BLE001 — la page Sauvegardes ne doit jamais tomber ; sans liste, ni l'une ni l'autre phrase
            logging.exception("Résultat à vérifier : backup — comparaison du carnet de sécurité impossible")
    ecart_demarrage = None
    ecart_demarrage_str = get_parametre('dernier_ecart_demarrage', '')
    if ecart_demarrage_str:
        try:
            lu_ecart = json.loads(ecart_demarrage_str)
        except (ValueError, TypeError):
            lu_ecart = None

        encore_a_verifier = any(e.get('origine') == 'ecart_demarrage' for e in etat_restauration)
        if encore_a_verifier and isinstance(lu_ecart, dict) and isinstance(lu_ecart.get('retours'), dict):
            ecart_demarrage = {'date': str(lu_ecart.get('date') or '')[:10], 'retours': lu_ecart['retours']}

    from db.recovery_bundle import dossier_propose as proposer_un_dossier
    return render_template('backup.html',
                           dossier_propose=proposer_un_dossier(),
                           carnet_securite=carnet_securite,
                           ecart_demarrage=ecart_demarrage,
                           sauvegardes=sauvegardes,
                           derniere_dt=derniere_dt,
                           sauvegarde_du_jour=sauvegarde_du_jour,
                           derniere_sauvegarde_corrompue=derniere_sauvegarde_corrompue,
                           destination_configuree=destination_configuree,
                           destination_effective=destination_effective,
                           alerte_volume=len(sauvegardes) > 20,
                           marqueur_attente=marqueur_attente, preparee_le=preparee_le,
                           marqueur_echec=marqueur_echec,
                           derniere_restauration=derniere_restauration,
                           copie_securite_retrouvee=copie_securite_retrouvee,
                           exercices_a_verifier=exercices_a_verifier,
                           situation_exercices_illisible=situation_exercices_illisible,
                               fiche_mode='edition', fiche_contexte=contexte_global('Sauvegardes et restauration', portee='Application complète — toutes les sociétés et tous les biens'))

@bp.route('/backup/telecharger/<nom_fichier>')
def backup_telecharger(nom_fichier):
    """Documentation retirée de la version publique."""
    safe = secure_filename(nom_fichier)
    for entree in list_backups_consolides():
        if entree['nom'] == safe:
            dossier = os.path.dirname(entree['chemin'])
            return send_from_directory(dossier, safe, as_attachment=True)
    abort(404)

@bp.route('/backup/supprimer', methods=['POST'])
def backup_supprimer():
    """Documentation retirée de la version publique."""
    nom_fichier = (request.form.get('nom_fichier') or '').strip()
    emplacement = (request.form.get('emplacement') or '').strip()
    try:
        if nom_fichier and supprimer_backup(nom_fichier, emplacement or None):
            flash(f'Sauvegarde supprimée : {nom_fichier}', 'success')
            enregistrer_action('suppression', 'sauvegarde', nom_fichier,
                               f"Sauvegarde supprimée manuellement : {nom_fichier}",
                               ip_source=request.remote_addr)
        else:
            if request.method == 'POST' and est_carte_interne():
                return refus_carte_interne('backup-supprimer:' + emplacement + ':' + nom_fichier, request.url, "Sauvegarde introuvable — rien n'a été supprimé.")
            flash("Sauvegarde introuvable — rien n'a été supprimé.", 'danger')
        return redirect(url_for('parametres.backup'))
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : backup_supprimer")
            return verification_carte_interne(
                'backup-supprimer:' + emplacement + ':' + nom_fichier, request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                url_for('parametres.backup'))
        raise

def _ouverture_restauration(dans_une_carte=False):
    """Documentation retirée de la version publique."""
    from db.backup import marqueur_reprise_present
    if marqueur_reprise_present():
        flash(TEXTE_T9, 'danger')
        return '', '', None, redirect(url_for('parametres.backup'))
    nom_fichier = (request.form.get('nom_fichier') or '').strip()
    emplacement = (request.form.get('emplacement') or '').strip()
    entree = _trouver_backup_consolide(nom_fichier, emplacement) if nom_fichier else None
    if entree:
        return nom_fichier, emplacement, entree, None
    introuvable = "Sauvegarde introuvable — impossible de préparer la restauration."
    if dans_une_carte and est_carte_interne():
        return nom_fichier, emplacement, None, refus_carte_interne('backup-preparer:' + emplacement + ':' + nom_fichier, request.url, introuvable)
    flash(introuvable, 'danger')
    return nom_fichier, emplacement, None, redirect(url_for('parametres.backup'))

@bp.route('/backup/restaurer/preparer', methods=['POST'])
def backup_restaurer_preparer():
    """Documentation retirée de la version publique."""
    nom_fichier, emplacement, entree, reponse = _ouverture_restauration(dans_une_carte=True)
    if reponse is not None:
        return reponse
    try:

        from db.backup import refus_version_du_candidat
        refus_version = refus_version_du_candidat(entree['chemin'])
        if refus_version is not None:
            return _suite_preparation({'ok': False, 'motif': refus_version, 'marqueur': None}, nom_fichier, emplacement,
                                      entree)

        from db import retours_restauration as rr
        comparaison = rr.comparer_avec_donnees_actuelles(entree['chemin'])
        if rr.a_confirmer(comparaison):
            return _page_confirmation_restauration(entree, comparaison)
        arguments = {'complement': rr.complement_de_confirmation(comparaison, '', '')} if comparaison.get('etat_reference') else {}
        resultat = preparer_restauration(entree['chemin'], **arguments)
        return _suite_preparation(resultat, nom_fichier, emplacement, entree)
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : backup_restaurer_preparer")
            return verification_carte_interne(
                'backup-preparer:' + emplacement + ':' + nom_fichier, request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                url_for('parametres.backup'))
        raise

def _suite_preparation(resultat, nom_fichier, emplacement, entree):
    """Documentation retirée de la version publique."""
    if resultat['ok']:
        from db.factures_reprise import factures_gardees_prevues
        gardees = factures_gardees_prevues(entree['chemin'])
        flash(
            f"Restauration préparée depuis « {nom_fichier} ». "
            f"Tout ce qui a été saisi depuis le {entree['date_saisie']} sera retiré (loyers, paiements, dépenses, documents). "
            "Une copie de vos données actuelles est gardée. "
            "Fermez la fenêtre noire du logiciel (pas seulement cette page), puis relancez-le."
            + (f" {gardees}" if gardees else ''),
            'warning',
        )
        enregistrer_action('restauration', 'systeme', nom_fichier,
                           f"Préparation d'une restauration depuis « {nom_fichier} » "
                           "(appliquée au prochain démarrage).",
                           ip_source=request.remote_addr)
    else:
        if request.method == 'POST' and est_carte_interne():
            return refus_carte_interne('backup-preparer:' + emplacement + ':' + nom_fichier, request.url, f"Préparation refusée : {resultat['motif']}")
        flash(f"Préparation refusée : {resultat['motif']}", 'danger')
    return redirect(url_for('parametres.backup'))

def _page_confirmation_restauration(entree, comparaison, refus='', periodee=False):
    """Documentation retirée de la version publique."""
    from db import retours_restauration as rr
    from db.journal_clotures import fr
    retours = rr.retours_de(comparaison)
    entrees_etat = rr.entrees_de_la_comparaison(retours, '', '') if retours else []

    def nom_exercice(e):
        return f"{e['nom_societe']}, exercice du {fr(e['date_debut'])} au {fr(e['date_fin'])}"
    avec = [nom_exercice(e) for e in entrees_etat if e.get('avec_registre') and not (e.get('raisons') or {}).get('ecritures')]
    avec_ecritures = [nom_exercice(e) for e in entrees_etat if e.get('avec_registre') and (e.get('raisons') or {}).get('ecritures')]
    sans = [nom_exercice(e) for e in entrees_etat if not e.get('avec_registre')]
    from db.factures_reprise import factures_gardees_prevues
    return render_template('backup_restauration_confirmer.html', factures_gardees=factures_gardees_prevues(entree['chemin']),
                           entree=entree, comparaison=comparaison, impossible=comparaison['comparaison'] == 'impossible',
                           cote=comparaison.get('cote'), retours=retours, jeton=comparaison['jeton'],
                           exercices_etat=[nom_exercice(e) for e in entrees_etat], exercices_avec_registre=avec, exercices_registre_ecritures=avec_ecritures,
                           exercices_sans_registre=sans, refus=refus, periodee=periodee,
                           fiche_mode='edition',
                           fiche_contexte=contexte_global('Restaurer une sauvegarde', portee='Application complète — toutes les sociétés et tous les biens',
                                                          retour_url=url_for('parametres.backup'), retour_libelle='Sauvegardes')
                           ), (422 if (refus or periodee) else 200)

@bp.route('/backup/restaurer/confirmer', methods=['POST'])
def backup_restaurer_confirmer():
    """Documentation retirée de la version publique."""
    nom_fichier, emplacement, entree, reponse = _ouverture_restauration()
    if reponse is not None:
        return reponse
    from db.backup import refus_version_du_candidat
    refus_version = refus_version_du_candidat(entree['chemin'])
    if refus_version is not None:
        return _suite_preparation({'ok': False, 'motif': refus_version, 'marqueur': None}, nom_fichier, emplacement,
                                  entree)
    from db import retours_restauration as rr
    comparaison = rr.comparer_avec_donnees_actuelles(entree['chemin'])
    if not rr.a_confirmer(comparaison):
        if comparaison['comparaison'] == 'complete' and request.form.get('jeton', '') != comparaison['jeton']:
            flash(TEXTE_T5, 'warning')
            return redirect(url_for('parametres.backup'))
        resultat = preparer_restauration(entree['chemin'])
        return _suite_preparation(resultat, nom_fichier, emplacement, entree)
    if request.form.get('jeton', '') != comparaison['jeton']:
        return _page_confirmation_restauration(entree, comparaison, periodee=True)
    motif = (request.form.get('motif') or '').strip()
    initiales = (request.form.get('initiales') or '').strip()
    if not any(c.isalnum() for c in motif):
        return _page_confirmation_restauration(entree, comparaison, refus=TEXTE_REFUS_MOTIF)
    if request.form.get('lu') != 'oui':
        return _page_confirmation_restauration(entree, comparaison, refus=TEXTE_REFUS_CASE)
    resultat = preparer_restauration(entree['chemin'], complement=rr.complement_de_confirmation(comparaison, motif, initiales))
    return _suite_preparation(resultat, nom_fichier, emplacement, entree)

@bp.route('/backup/restauration/confirmer-reouverture', methods=['POST'])
def backup_restauration_confirmer_reouverture():
    """Documentation retirée de la version publique."""
    from db import retours_restauration as rr
    id_societe = request.form.get('id_societe', '')
    date_debut = request.form.get('date_debut', '')
    date_fin = request.form.get('date_fin', '')
    try:
        with get_db_context(commit=True) as conn:
            conn.execute("BEGIN IMMEDIATE")
            rr.confirmer_reouverture(conn, id_societe, date_debut, date_fin,
                                     request.form.get('motif', ''), request.form.get('initiales', ''))
    except rr.ReouvertureRefusee as exc:
        flash(str(exc), 'danger')
        return redirect(url_for('parametres.backup'))
    from db.journal_clotures import fr
    from db import journal_externe
    journal_externe.consigner()
    flash(f"Exercice du {fr(date_debut)} au {fr(date_fin)} : réouverture confirmée.", 'success')
    return redirect(url_for('parametres.backup'))

@bp.route('/backup/carnet/repartir', methods=['POST'])
def backup_carnet_repartir():
    """Documentation retirée de la version publique."""
    from db import journal_externe
    motif = (request.form.get('motif') or '').strip()
    initiales = (request.form.get('initiales') or '').strip()
    if not any(c.isalnum() for c in motif):
        flash("Écrivez pourquoi vous repartez d'un carnet neuf (lettres ou chiffres).", 'danger')
        return redirect(url_for('parametres.backup'))
    try:
        info = journal_externe.repartir(motif, initiales)
    except (journal_externe.CarnetNeufRefuse, OSError):

        return redirect(url_for('parametres.backup'), code=303)
    flash(f"Carnet de sécurité neuf commencé le {datetime.now().strftime('%d/%m/%Y')}. "
          f"L'ancien est gardé : « {info['ancien_nom']} ».", 'info')
    return redirect(url_for('parametres.backup'))

@bp.route('/backup/restaurer/annuler', methods=['POST'])
def backup_restaurer_annuler():
    """Documentation retirée de la version publique."""
    try:
        if annuler_restauration_en_attente():
            flash('Restauration en attente annulée. La base actuelle reste inchangée.', 'success')
            enregistrer_action('restauration', 'systeme', '',
                               "Restauration en attente annulée par le bailleur.",
                               ip_source=request.remote_addr)
        else:
            flash("Aucune restauration en attente à annuler.", 'info')
        return redirect(url_for('parametres.backup'))
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : backup_restaurer_annuler")
            return verification_carte_interne(
                'backup-annuler', request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                url_for('parametres.backup'))
        raise

@bp.route('/backup/restaurer/effacer-erreur', methods=['POST'])
def backup_restaurer_effacer_erreur():
    """Documentation retirée de la version publique."""
    try:
        effacer_marqueur_echec_restauration()
        return redirect(url_for('parametres.backup'))
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : backup_restaurer_effacer_erreur")
            return verification_carte_interne(
                'backup-effacer-erreur', request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                url_for('parametres.backup'))
        raise

_SUFFIXES_OCR = {
    'pdf': '.pdf',
    'png': '.png',
    'jpg': '.jpg',
    'jpeg': '.jpeg',
    'tiff': '.tiff',
    'tif': '.tif',
    'bmp': '.bmp',
    'webp': '.webp',
}

@bp.route('/ocr', methods=['GET', 'POST'])
def ocr_analyser():
    from services import lecture_ia
    if not lecture_ia.lecture_ia_active():
        return render_template('ocr_eteinte.html', phrase=lecture_ia.PHRASE_A_VENIR, fiche_mode='lecture',
                               fiche_contexte=contexte_global('Lecture des documents', portee='Aucun document lu'))
    from ocr_service import analyser_document, extraire_donnees_structurees
    resultat            = None
    erreur              = None
    donnees_structurees = None
    type_document       = 'autre'

    if request.method == 'POST':
        type_document = request.form.get('type_document', 'autre')
        if type_document not in TYPES_DOCUMENT_OCR:
            type_document = 'autre'

        fichier = request.files.get('document')
        if not fichier or fichier.filename == '':
            erreur = "Aucun fichier sélectionné."
        else:
            ext = fichier.filename.rsplit('.', 1)[-1].lower() if '.' in fichier.filename else ''
            if ext not in EXTENSIONS_OCR:
                erreur = f"Format non supporté ({ext}). Utilisez PDF, PNG, JPG, TIFF."
            else:

                suffixe = _SUFFIXES_OCR.get(ext)
                tmp = tempfile.NamedTemporaryFile(
                    delete=False,
                    dir=OCR_UPLOAD_DIR,
                    prefix='ocr_',
                    suffix=suffixe,
                )
                chemin_tmp = tmp.name
                tmp.close()
                fichier.save(chemin_tmp)
                try:
                    resultat = analyser_document(chemin_tmp)
                    if resultat and resultat.get('texte'):
                        try:
                            donnees_structurees = extraire_donnees_structurees(
                                resultat['texte'], type_document
                            )
                        except Exception:
                            logging.exception("Erreur extraction données structurées OCR")
                            donnees_structurees = None
                except Exception as e:
                    logging.error(f"Erreur lors de l'analyse OCR : {e}", exc_info=True)
                    erreur = "Erreur lors de l'analyse. Veuillez réessayer."
                finally:

                    try:
                        os.remove(chemin_tmp)
                    except OSError:
                        pass

    return render_template(
        'ocr.html',
        resultat=resultat,
        erreur=erreur,
        donnees_structurees=donnees_structurees,
        type_document=type_document,
        types_document_ocr=TYPES_DOCUMENT_OCR,
        fiche_mode='edition', fiche_contexte=contexte_global('Analyser un document', portee='Document choisi — aucune donnée locative modifiée par l’analyse'))

def _loyers_annules():
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import sql_appel_propre
    with get_db_context() as conn:
        lignes = conn.execute(
            "SELECT f.id_transaction, f.mois_facturation, f.id_locataire, " + sql_appel_propre('f') + " AS appel_propre, "
            "COALESCE(f.total_encaisse_reel, 0) AS encaisse, "
            "COALESCE(l.identite_complete, f.id_locataire, '') AS nom_locataire, "
            "COALESCE(l.archive, 0) AS locataire_archive, "
            "(SELECT MAX(j.date_action) FROM journal_audit j WHERE j.type_action = 'ARCHIVER' "
            " AND j.entite_type = 'flux' AND j.entite_id = f.id_transaction) AS date_archive "
            "FROM flux_financiers f LEFT JOIN locataires l ON l.id_locataire = f.id_locataire "
            "WHERE f.archive = 1 ORDER BY f.mois_facturation DESC, nom_locataire, f.id_transaction").fetchall()
    return [dict(r) for r in lignes]

@bp.route('/archives')
def archives_liste():
    societes   = get_archives('societes', 'id_societe')
    biens      = get_archives('biens', 'id_bien')
    locataires = get_archives('locataires', 'id_locataire')
    travaux    = get_archives('travaux', 'id_travaux')
    sinistres  = get_archives('sinistres', 'id_sinistre')
    depenses   = get_archives('depenses', 'id_depense')
    artisans   = get_archives('artisans', 'id_artisan')
    documents  = get_archives('documents', 'id_document')
    return render_template('archives.html',
                           societes=societes, biens=biens,
                           locataires=locataires, travaux=travaux,
                           sinistres=sinistres, depenses=depenses,
                           artisans=artisans, documents=documents,
                           loyers_annules=_loyers_annules(),
                               fiche_mode='lecture', fiche_contexte=contexte_global('Archives du patrimoine'))

@bp.route('/parametres/hub')
def parametres_hub():
    """Documentation retirée de la version publique."""
    return render_template('parametres_hub.html',
        fiche_mode='lecture', fiche_contexte=contexte_global('Paramètres et suivi', retour_url=url_for('parametres.cartographie_patrimoine')))

@bp.route('/parametres/perimetre-suivi')
def perimetre_suivi():
    """Documentation retirée de la version publique."""
    return render_template(
        'parametres_perimetre_suivi.html',
        **_construire_perimetre_suivi(),
        fiche_mode='lecture', fiche_contexte=contexte_global('Périmètre de suivi'))

def _enrichir_liens_cartographie_patrimoine(graph_data: dict) -> None:
    """Documentation retirée de la version publique."""

    def _url_projection_carte(endpoint, **params):
        fiches = {
            'societes.societes_modifier': ('societe', 'id_societe'),
            'biens.biens_modifier': ('bien', 'id_bien'),
            'locataires.locataires_modifier': ('locataire', 'id_locataire'),
        }
        noeud = None
        if endpoint in fiches:
            type_noeud, champ = fiches[endpoint]
            noeud = type_noeud + ':' + params[champ]
        elif endpoint == 'flux.flux_liste':
            for type_noeud, champ in (('locataire', 'locataire'), ('bien', 'bien'), ('societe', 'societe')):
                if params.get(champ):
                    noeud = type_noeud + ':' + params[champ]
                    break
        elif endpoint == 'depenses.depenses_liste':
            noeud = ('bien:' + params['id_bien']) if params.get('id_bien') else ('societe:' + params['id_societe'])
        if noeud:
            params.update(origine='carte', carte_noeud=noeud)
        return url_for(endpoint, **params)

    def _destination(libelle: str, endpoint: str, **params):

        try:
            return {"libelle": libelle, "url": _url_projection_carte(endpoint, **params)}
        except Exception:  # noqa: BLE001 — dégradation volontaire (BuildError notamment)
            return None

    def _destinations(*candidats):
        return [d for d in candidats if d]

    for societe in graph_data.get("societes") or []:
        societe["url_fiche"] = _url_projection_carte('societes.societes_modifier', id_societe=societe["id_societe"], vue_fiche="lecture")
        societe["destinations"] = _destinations(
            _destination("Ouvrir la fiche société", 'societes.societes_modifier', id_societe=societe["id_societe"], vue_fiche="lecture"),
            _destination("Compta entité", 'comptabilite.vue_entite', id_societe=societe["id_societe"]),
            _destination("Cockpit bancaire", 'comptabilite.cockpit_pre_comptabilite', id_societe=societe["id_societe"]),
            _destination("Flux", 'flux.flux_liste', societe=societe["id_societe"]),
            _destination("Dépenses", 'depenses.depenses_liste', id_societe=societe["id_societe"]),
            _destination("Locataires", 'locataires.locataires_liste', id_societe=societe["id_societe"]),
            _destination("Créer un bien", 'biens.biens_ajouter', id_societe=societe["id_societe"], origine='carte', carte_noeud='societe:' + societe["id_societe"]),
            _destination("Saisir une dépense", 'depenses.depense_ajouter', id_societe=societe["id_societe"], origine='carte', carte_noeud='societe:' + societe["id_societe"]),
        )
        for bien in societe.get("biens") or []:
            bien["url_fiche"] = _url_projection_carte('biens.biens_modifier', id_bien=bien["id_bien"], vue_fiche="lecture")
            bien["destinations"] = _destinations(
                _destination("Ouvrir la fiche bien", 'biens.biens_modifier', id_bien=bien["id_bien"], vue_fiche="lecture"),
                _destination("Dossiers / historique du bien", 'locataires.locataires_liste', id_bien=bien["id_bien"], origine="carte", carte_noeud="bien:" + bien["id_bien"]),
                _destination("Compta du bien", 'comptabilite.vue_bien', id_bien=bien["id_bien"]),
                _destination("Flux", 'flux.flux_liste', bien=bien["id_bien"]),
                _destination("Dépenses", 'depenses.depenses_liste', id_societe=societe["id_societe"], id_bien=bien["id_bien"]),
                _destination("Timeline", 'biens.bien_timeline', id_bien=bien["id_bien"]),
                _destination("Documents", 'biens.bien_checklist_documents', id_bien=bien["id_bien"]),
                _destination("EDL", 'edl.edl_liste', id_bien=bien["id_bien"]),
                _destination("Créer un locataire", 'locataires.locataires_ajouter', id_bien_affecte=bien["id_bien"], origine='carte', carte_noeud='bien:' + bien["id_bien"]),
                _destination("Saisir une dépense", 'depenses.depense_ajouter', id_societe=societe["id_societe"], id_bien=bien["id_bien"], origine='carte', carte_noeud='bien:' + bien["id_bien"]),
            )
            dossiers = bien.get("locataires_actifs")
            if dossiers is None:
                dossiers = [bien["locataire_actif"]] if bien.get("locataire_actif") else []
            for locataire in dossiers:
                locataire["url_fiche"] = _url_projection_carte('locataires.locataires_modifier', id_locataire=locataire["id_locataire"], vue_fiche="lecture")
                locataire["destinations"] = _destinations(
                    _destination("Ouvrir la fiche locataire", 'locataires.locataires_modifier', id_locataire=locataire["id_locataire"], vue_fiche="lecture"),
                    _destination("Bail", 'baux.bail_apercu', id_locataire=locataire["id_locataire"]),
                    _destination("Baux", 'baux.baux_liste', id_locataire=locataire["id_locataire"]),
                    _destination("Quittances", 'flux.quittances_liste', id_locataire=locataire["id_locataire"], _anchor='quittance-a-la-demande'),
                    _destination("Flux", 'flux.flux_liste', locataire=locataire["id_locataire"]),
                    _destination("Saisir un paiement", 'flux.flux_ajouter', id_locataire=locataire["id_locataire"], origine='carte', carte_noeud='locataire:' + locataire["id_locataire"]),
                    _destination("Régularisations", 'locatif.regularisation_liste', locataire=locataire["id_locataire"], origine='carte', carte_noeud='locataire:' + locataire["id_locataire"]),
                    _destination("Régulariser les charges", 'locatif.regularisation_ajouter', locataire=locataire["id_locataire"], origine='carte', carte_noeud='locataire:' + locataire["id_locataire"]),
                )

            if bien.get("statut_occupation") == "anomalie":
                params_guidage = {
                    "origine": "saisie-guidee",
                    "retour": "/parametres/saisie-guidee",
                    "focus_bien": bien["id_bien"],
                    "action_code": "rattacher_locataire_actif",
                    "q": bien["id_bien"],
                    "statut": "Actif",
                }
                if societe.get("id_societe"):
                    params_guidage["id_societe"] = societe["id_societe"]
                bien["url_rattacher_locataire_actif"] = _url_projection_carte('locataires.locataires_liste', **params_guidage)

    intermediaires = graph_data.get("intermediaires") or {}
    for gestionnaire in intermediaires.get("gestionnaires") or []:
        gestionnaire["url_fiche"] = _url_projection_carte('gestionnaires.gestionnaire_detail', id_gestionnaire=gestionnaire["id_gestionnaire"])
        gestionnaire["destinations"] = _destinations(
            _destination("Ouvrir la fiche gestionnaire", 'gestionnaires.gestionnaire_detail', id_gestionnaire=gestionnaire["id_gestionnaire"]),
            _destination("Gestion déléguée", 'flux.gestion_deleguee_synthese'),
        )
        for bien in gestionnaire.get("biens") or []:
            bien["url_fiche"] = _url_projection_carte('biens.biens_modifier', id_bien=bien["id_bien"], vue_fiche="lecture")
    for syndic in intermediaires.get("syndics") or []:
        syndic["url_fiche"] = _url_projection_carte('syndics.syndic_detail', id_syndic=syndic["id_syndic"])
        syndic["destinations"] = _destinations(
            _destination("Ouvrir la fiche syndic", 'syndics.syndic_detail', id_syndic=syndic["id_syndic"]),
            _destination("Gestion déléguée", 'flux.gestion_deleguee_synthese'),
        )
        for bien in syndic.get("biens") or []:
            bien["url_fiche"] = _url_projection_carte('biens.biens_modifier', id_bien=bien["id_bien"], vue_fiche="lecture")
    for bien in (intermediaires.get("gestion_directe") or {}).get("biens") or []:
        bien["url_fiche"] = _url_projection_carte('biens.biens_modifier', id_bien=bien["id_bien"], vue_fiche="lecture")

    for fournisseur in intermediaires.get("fournisseurs") or []:
        fournisseur["url_fiche"] = _url_projection_carte(
            'fournisseurs.fournisseurs_liste', id_fournisseur=fournisseur["id_fournisseur"]
        )
        fournisseur["destinations"] = _destinations(
            _destination(
                "Ouvrir l'écran fournisseurs", 'fournisseurs.fournisseurs_liste',
                id_fournisseur=fournisseur["id_fournisseur"],
            ),
        )
        for rattachement in fournisseur.get("rattachements") or []:
            if rattachement.get("type") == "bien":
                rattachement["url_fiche"] = _url_projection_carte('biens.biens_modifier', id_bien=rattachement["id"], vue_fiche="lecture")
            elif rattachement.get("type") == "societe":
                rattachement["url_fiche"] = _url_projection_carte('societes.societes_modifier', id_societe=rattachement["id"], vue_fiche="lecture")

    detenteurs = graph_data.get("detenteurs") or {}
    for personne in detenteurs.get("personnes") or []:
        for societe_det in personne.get("societes") or []:
            societe_det["url_fiche"] = _url_projection_carte('societes.societes_modifier', id_societe=societe_det["id_societe"], vue_fiche="lecture")
            for bien in societe_det.get("biens") or []:
                bien["url_fiche"] = _url_projection_carte('biens.biens_modifier', id_bien=bien["id_bien"], vue_fiche="lecture")
    for entite in (detenteurs.get("sans_detenteur") or {}).get("entites") or []:
        entite["url_fiche"] = _url_projection_carte('societes.societes_modifier', id_societe=entite["id_societe"], vue_fiche="lecture")
        for bien in entite.get("biens") or []:
            bien["url_fiche"] = _url_projection_carte('biens.biens_modifier', id_bien=bien["id_bien"], vue_fiche="lecture")

@bp.route('/portefeuille')
def portefeuille_visuel():
    """Documentation retirée de la version publique."""
    from flask import current_app
    from services.portefeuille_visuel import construire_portefeuille_visuel
    id_societe = (request.args.get('id_societe') or '').strip()
    try:
        portefeuille = construire_portefeuille_visuel(id_societe)
    except ValueError:
        abort(404)
    return render_template('portefeuille_visuel.html', portefeuille=portefeuille,
        retour_params={'origine': 'portefeuille', 'portefeuille_societe': id_societe},
        demonstration=bool(current_app.config.get('PORTEFEUILLE_DEMONSTRATION', False)))

@bp.route('/espace/<espace>')
def espace_navigation(espace):
    from navigation import construire_navigation, sous_groupes_actifs
    societe_id = (request.args.get('id_societe') or '').strip() if espace != 'reglages' else ''
    societes = get_societes() if espace != 'reglages' else []
    selection = next((s for s in societes if s['id_societe'] == societe_id), None)
    if societe_id and selection is None:
        abort(404)
    groupe = next((g for g in construire_navigation(contexte_societe=societe_id) if g['id'] == espace), None)
    if groupe is None:
        abort(404)
    index = {l['id']: l for l in groupe['liens']}

    sections = [{'titre': titre, 'liens': [index[cle] for cle in cles if cle in index]} for titre, cles in sous_groupes_actifs()[espace]]
    creations = [l for l in groupe['liens'] if l['id'].startswith('creer_')]
    if espace != 'patrimoine' and request.args.get('vue') != 'fonctions':
        return _rendre_espace_operationnel(espace, groupe, societe_id, societes, selection)
    return render_template('espace_navigation.html', espace=groupe, sections=sections, creations=creations,
        societes_navigation=societes, societe_navigation=selection,
        nav_scope={'niveau': 'societe' if selection else 'global', 'libelle': selection['nom_societe'] if selection else ('Ensemble du logiciel' if espace == 'reglages' else 'Toutes les sociétés')})

def _rendre_espace_operationnel(espace, groupe, societe_id, societes, societe):
    from datetime import date
    from services.espaces_operationnels import construire_bureau, construire_pilotage
    from services.portefeuille_visuel import date_portefeuille
    from services.navigation_unifiee import signer_retour
    periode = request.args.get('periode', date.today().strftime('%Y-%m') if espace == 'gestion_locative' else '')
    if periode and not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', periode):
        abort(400, description='Période invalide')
    vue = request.args.get('vue', 'bureau')
    section = request.args.get('section', 'affichage')
    donnees = {}
    try:
        if espace == 'gestion_locative':
            if vue not in ('bureau', 'mois'):
                abort(404)
            donnees = construire_bureau(societe_id, request.args.get('id_bien', ''),
                request.args.get('id_locataire', ''), periode)
        elif espace == 'finances':
            from services.espace_finances import construire_operations
            donnees = construire_operations(societe_id, request.args.get('source', 'depenses'),
                request.args.get('selection', ''), periode)
        elif espace == 'documents':
            from services.espace_documents import construire_bibliotheque
            donnees = construire_bibliotheque(societe_id, request.args.get('selection', ''), request.args.get('q', ''))
        elif espace == 'pilotage':
            donnees = construire_pilotage(societe_id, request.args.get('selection', ''))
        elif espace == 'reglages':
            if section not in ('affichage', 'courriers', 'imports'):
                abort(404)
            if section == 'courriers':

                smtp = get_parametres_smtp_bruts()
                donnees = {'smtp':{k: smtp[k] for k in ('smtp_host','smtp_port','smtp_user','smtp_from')}}
            elif section == 'imports':
                from services.import_auto import lire_mode_import, libelle_affichage_type_document
                from services.ia.gemma_import_client import SCHEMAS_EXTRACTION_PURE
                donnees = {'types': [{'type_document': t, 'libelle': libelle_affichage_type_document(t),
                                     'mode': lire_mode_import(t)} for t in SCHEMAS_EXTRACTION_PURE]}
    except ValueError as exc:
        abort(404, description=message_pour_utilisateur(exc))
    def espace_url(**modifications):
        args = {k: request.args[k] for k in ('vue','periode','id_bien','id_locataire','source','selection','q','section') if k in request.args}
        if espace != 'reglages':
            args['id_societe'] = societe_id
        args.update(modifications)
        return url_for('parametres.espace_navigation', espace=espace, **args)
    retour_formulaire = signer_retour(espace_url())
    if espace == 'pilotage':
        from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
        for tache in donnees['taches']:
            lien = tache.get('lien_action', '')
            if lien.startswith('/') and not lien.startswith('//'):
                cible = urlsplit(lien)
                params = [(k,v) for k,v in parse_qsl(cible.query) if k != 'nav_retour']
                params.append(('nav_retour', retour_formulaire))
                tache['lien_action'] = urlunsplit(('', '', cible.path, urlencode(params), cible.fragment))
    return render_template('espaces_operationnels.html', espace=groupe, donnees=donnees,
        societes_navigation=societes, societe_navigation=societe, societe_id=societe_id,
        espace_url=espace_url, periode=periode, vue=vue, section=section, date_affichage=date_portefeuille,
        nav_retour_formulaire=retour_formulaire,
        nav_scope={'niveau': 'societe' if societe else 'global', 'libelle': societe['nom_societe'] if societe else
            ('Ensemble du logiciel' if espace == 'reglages' else 'Toutes les sociétés')})

def _rendre_portefeuille_fiche(id_bien=None, id_locataire=None):
    from flask import current_app
    from helpers import safe_int
    from services.portefeuille_visuel import construire_fiche_portefeuille
    rubrique = request.args.get('rubrique', 'apercu')
    if rubrique not in ('apercu', 'locataire', 'loyers', 'documents', 'proprietaire'):
        abort(404)
    if id_locataire and rubrique == 'locataire':
        rubrique = 'apercu'
    societe = (request.args.get('id_societe') or '').strip()
    filtres = {k: request.args.get(k, '') for k in ('mois_debut', 'mois_fin')}
    if any(v and not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', v) for v in filtres.values()):
        abort(400, description='Période invalide')

    from routes.flux import traduire_tri_flux
    filtres['tri'] = traduire_tri_flux(request.args.get('tri', 'mois_facturation'))
    if filtres['tri'] not in ('mois_facturation', 'appele', 'encaisse', 'reste'):
        filtres['tri'] = 'mois_facturation'
    filtres['ordre'] = request.args.get('ordre', 'DESC').upper()
    if filtres['ordre'] not in ('ASC', 'DESC'):
        filtres['ordre'] = 'DESC'
    page = max(1, safe_int(request.args.get('page'), 1))
    try:
        fiche = construire_fiche_portefeuille(id_bien=id_bien, id_locataire=id_locataire,
            id_societe=societe, rubrique=rubrique, filtres=filtres, page=page,
            aujourdhui=date.today())
    except ValueError as exc:
        abort(404, description=message_pour_utilisateur(exc))
    bien, personne = fiche['bien'], fiche['locataire']

    jour = date.today()
    with get_db_context() as conn_prets:
        prets_annee = lire_prets_gratuits(conn_prets, bien['id_societe'], jour.year)
        en_cours = pret_couvrant((prets_annee.get(bien['id_bien']) or {}).get('periodes'), jour)
        occupants = [x['nom'] for x in personnes_du_pret(conn_prets, en_cours)] if en_cours else []
    pret_gratuit_aujourdhui = en_cours is not None
    endpoint = 'parametres.portefeuille_locataire' if personne else 'parametres.portefeuille_bien'
    identifiant = {'id_locataire': personne['id_locataire']} if personne else {'id_bien': bien['id_bien']}
    from services.documents_fiche import projeter_documents
    selection_document = request.args.get('selection_document', '')
    try:
        documents_fiche, document_selectionne = projeter_documents(fiche['documents'],
            id_bien=bien['id_bien'], id_locataire=personne['id_locataire'] if personne else None,
            id_societe=societe, selection=selection_document)
    except ValueError as exc:
        abort(404, description=message_pour_utilisateur(exc))
    def fiche_url(rubrique_cible=None, **modifications):
        args = {**identifiant, **filtres, 'page': page, 'id_societe': societe,
                'rubrique': rubrique_cible or rubrique}
        if not rubrique_cible or rubrique_cible == rubrique:
            args['selection_document'] = selection_document
        args.update(modifications)
        return url_for(endpoint, **args)
    retour_params = {'origine': 'portefeuille', 'portefeuille_societe': societe,
                     'portefeuille_type': 'locataire' if personne else 'bien',
                     'portefeuille_id': personne['id_locataire'] if personne else bien['id_bien'],
                     'portefeuille_rubrique': rubrique,
                     'portefeuille_page': fiche['pagination']['page'] if fiche['pagination'] else page,
                     **{'portefeuille_' + k: v for k, v in filtres.items()}}
    return render_template('portefeuille_fiche.html', **fiche, filtres=filtres,
        documents_fiche=documents_fiche, document_selectionne=document_selectionne,
        id_societe_selection=societe, fiche_url=fiche_url, retour_params=retour_params,
        pret_gratuit_aujourdhui=pret_gratuit_aujourdhui, occupants_du_pret=occupants,
        demonstration=bool(current_app.config.get('PORTEFEUILLE_DEMONSTRATION', False)))

@bp.route('/portefeuille/biens/<id_bien>')
def portefeuille_bien(id_bien):
    return _rendre_portefeuille_fiche(id_bien=id_bien)

@bp.route('/portefeuille/locataires/<id_locataire>')
def portefeuille_locataire(id_locataire):
    return _rendre_portefeuille_fiche(id_locataire=id_locataire)

@bp.route('/portefeuille/documents/<id_document>/fichier')
def portefeuille_document(id_document):
    from services.portefeuille_visuel import construire_fiche_portefeuille
    from services.documents_fiche import fichier_document
    id_bien = request.args.get('id_bien', '')
    id_locataire = request.args.get('id_locataire', '')
    try:
        fiche = construire_fiche_portefeuille(id_bien=id_bien, id_locataire=id_locataire or None,
            id_societe=request.args.get('id_societe', ''), rubrique='documents')
    except ValueError:
        abort(404)
    if fiche['bien']['id_bien'] != id_bien:
        abort(404)
    doc = next((d for d in fiche['documents'] if str(d['id_document']) == id_document), None)
    if not doc:
        abort(404)
    chemin, mime = fichier_document(doc)
    if not chemin:
        abort(404)
    telecharger = request.args.get('telecharger') == '1' or mime is None
    reponse = send_file(chemin, mimetype=mime or 'application/octet-stream',
        as_attachment=telecharger, download_name=os.path.basename(chemin))
    reponse.headers['X-Content-Type-Options'] = 'nosniff'
    return reponse

def _groupes_vue_ensemble(graph_data, id_societe, lecture):
    from services.navigation_unifiee import nav_url
    societes = graph_data.get('societes', [])
    selection = next((s for s in societes if s['id_societe'] == id_societe), None)
    if id_societe and selection is None:
        abort(404)
    retenues = [selection] if selection else societes
    biens = {b['id_bien']: (s,b) for s in retenues for b in s.get('biens', [])}
    liens = {}
    for s in societes:
        liens['societe:'+s['id_societe']] = nav_url('parametres.portefeuille_visuel', id_societe=s['id_societe'])
        for b in s.get('biens', []):
            liens['bien:'+b['id_bien']] = nav_url('parametres.portefeuille_bien', id_bien=b['id_bien'], id_societe=s['id_societe'])
            for l in b.get('locataires_actifs', []):
                liens['locataire:'+l['id_locataire']] = nav_url('parametres.portefeuille_locataire', id_locataire=l['id_locataire'], id_societe=s['id_societe'])
    for famille, type_noeud, cle, endpoint in [('gestionnaires','gestionnaire','id_gestionnaire','gestionnaires.gestionnaire_detail'),('syndics','syndic','id_syndic','syndics.syndic_detail'),('fournisseurs','fournisseur','id_fournisseur','fournisseurs.fournisseurs_modifier')]:
        for obj in graph_data.get('intermediaires', {}).get(famille, []):
            liens[type_noeud+':'+obj[cle]] = nav_url(endpoint, vue_fiche='lecture', **{cle:obj[cle]})
    for p in graph_data.get('detenteurs', {}).get('personnes', []):
        liens['detenteur:'+p['cle']] = url_for('parametres.cartographie_patrimoine', lecture='detenteur', id_societe=id_societe or '')+'#detenteur-'+p['cle']
    liens['hors_perimetre:hors_perimetre'] = nav_url('dashboard.a_traiter')
    liens['mandat_non_reference:mandat_non_reference'] = url_for('parametres.cartographie_patrimoine', lecture='intermediaire', id_societe=id_societe or '')
    def bien_lien(b):
        return {'nom': b['nom_bien'], 'url': liens['bien:'+b['id_bien']],
                'detail': b.get('adresse_complete',''), 'actions': b.get('actions', [])}
    groupes = []
    if lecture == 'societe':
        for s in retenues:
            groupes.append({'titre': s['nom_societe'], 'detail': s.get('regime',''),
                           'url': liens['societe:'+s['id_societe']], 'biens': [bien_lien(b) for b in s.get('biens', [])]})
    elif lecture == 'intermediaire':
        inter = graph_data.get('intermediaires', {})
        for famille, label, cle, endpoint in [('gestionnaires','Gestionnaire','id_gestionnaire','gestionnaires.gestionnaire_detail'),('syndics','Syndic','id_syndic','syndics.syndic_detail')]:
            for obj in inter.get(famille, []):
                visibles = [biens[b['id_bien']][1] for b in obj.get('biens', []) if b['id_bien'] in biens]
                cible = nav_url(endpoint, **{cle:obj[cle]})
                liens[label.lower()+':'+obj[cle]] = cible
                if visibles: groupes.append({'titre':obj['nom'],'detail':label,'url':cible,'biens':[bien_lien(b) for b in visibles]})
        for obj in inter.get('fournisseurs', []):
            rattachements = [r for r in obj.get('rattachements', []) if (r['type']=='bien' and r['id'] in biens) or (r['type']=='societe' and any(s['id_societe']==r['id'] for s in retenues))]
            cible = nav_url('fournisseurs.fournisseurs_modifier', id_fournisseur=obj['id_fournisseur'], vue_fiche='lecture')
            liens['fournisseur:'+obj['id_fournisseur']] = cible
            if rattachements: groupes.append({'titre':obj['nom'],'detail':'Fournisseur · '+obj.get('famille',''),'url':cible,'biens':[{'nom':r['nom'],'url':liens[r['type']+':'+r['id']],'detail':r.get('objet',''),'actions':[]} for r in rattachements]})
        directs = [biens[b['id_bien']][1] for b in inter.get('gestion_directe',{}).get('biens',[]) if b['id_bien'] in biens]
        if directs: groupes.append({'titre':'Gestion directe','detail':'Sans intermédiaire actif','url':None,'biens':[bien_lien(b) for b in directs]})
        couverts = {b['id_bien'] for famille in ('gestionnaires','syndics') for obj in inter.get(famille,[]) for b in obj.get('biens',[])} | {b['id_bien'] for b in directs}
        autres = [b for _,b in biens.values() if b['id_bien'] not in couverts]
        if autres: groupes.append({'titre':'Autres biens du périmètre','detail':'Rattachement à consulter','url':None,'biens':[bien_lien(b) for b in autres]})
    else:
        detenteurs = graph_data.get('detenteurs', {})
        for p in detenteurs.get('personnes', []):
            parts = [s for s in p.get('societes',[]) if any(v['id_societe']==s['id_societe'] for v in retenues)]
            if parts:
                groupes.append({'titre':p['nom'],'detail':'Détenteur · parts enregistrées','url':None,'ancre':'detenteur-'+p['cle'],'biens':[{'nom':s['nom_societe'],'url':liens['societe:'+s['id_societe']],'detail':str(s.get('pourcentage',0))+' % · '+s.get('qualite','Associé'),'actions':[]} for s in parts]})
                liens['detenteur:'+p['cle']] = url_for('parametres.cartographie_patrimoine', lecture='detenteur', id_societe=id_societe or '')+'#detenteur-'+p['cle']
        for s in detenteurs.get('sans_detenteur', {}).get('entites', []):
            if any(v['id_societe']==s['id_societe'] for v in retenues):
                groupes.append({'titre':s['nom_societe'],'detail':{'nom_propre':'Détention en nom propre','a_renseigner':'Détention à renseigner'}.get(s.get('detention_affichage'),'Détention à consulter'),'url':liens['societe:'+s['id_societe']],'biens':[bien_lien(biens[b['id_bien']][1]) for b in s.get('biens',[]) if b['id_bien'] in biens]})
    return groupes, liens, selection

@bp.route('/cartographie-patrimoine')
def cartographie_patrimoine():
    """Documentation retirée de la version publique."""
    from services.cartographie_patrimoine import construire_cartographie_patrimoine

    id_societe = (request.args.get('id_societe') or '').strip() or None
    lecture = request.args.get('lecture', 'societe')
    if lecture not in ('societe','intermediaire','detenteur'):
        abort(404)

    try:
        graph_data = construire_cartographie_patrimoine(id_societe=id_societe)
        _enrichir_liens_cartographie_patrimoine(graph_data)
    except Exception:  # noqa: BLE001
        logging.exception("Erreur generation cartographie patrimoine")

        flash(MESSAGE_ERREUR_INTERNE + TEXTE_GESTE_RECHARGER, "danger")
        graph_data = {
            "generated_at": "",
            "annee_reference": None,
            "scope": {"id_societe": id_societe or ""},
            "synthese": {"nb_societes": 0, "nb_biens": 0, "nb_occupes": 0, "nb_vacants": 0, "nb_famille": 0, "nb_anomalies": 0},
            "societes": [],

            "intermediaires": {"gestionnaires": [], "syndics": [], "fournisseurs": [], "gestion_directe": {"nb_biens": 0, "biens": []}},

            "detenteurs": {"personnes": [], "sans_detenteur": {"entites": []}},

            "series_a3": {"encaissements_par_bien": {}, "mois": []},
            "warnings": [MESSAGE_ERREUR_INTERNE + TEXTE_GESTE_RECHARGER],
        }

    groupes, liens_compatibles, selection = _groupes_vue_ensemble(graph_data, id_societe, lecture)
    return render_template(
        'cartographie_patrimoine.html',
        graph_data=graph_data, groupes=groupes, liens_compatibles=liens_compatibles,
        lecture=lecture, selection_vue=selection, id_societe_vue=id_societe or '',
        nav_scope={'niveau':'societe' if selection else 'global','libelle':selection['nom_societe'] if selection else 'Toutes les sociétés'},
        warnings=graph_data.get("warnings") or [],
    )

_CLE_ANCIEN_REPERE_MAX = 200
TEXTE_GESTE_RECHARGER = " Rechargez la page."

def _parametres_vue_ensemble(id_societe, lecture):
    """Documentation retirée de la version publique."""
    parametres = {}
    if id_societe:
        parametres['id_societe'] = id_societe
    if lecture != 'societe':
        parametres['lecture'] = lecture
    return parametres

def _retour_vers_vue_ensemble(adresse, id_societe=None, lecture='societe'):
    """Documentation retirée de la version publique."""
    from urllib.parse import urlunsplit
    from services.navigation_unifiee import signer_retour

    morceaux = urlsplit(adresse)
    paires = morceaux.query.split('&') if morceaux.query else []
    if not any(p.split('=', 1)[0] == 'nav_retour' for p in paires):
        return adresse
    jeton = signer_retour(url_for('parametres.cartographie_patrimoine', **_parametres_vue_ensemble(id_societe, lecture)))
    paires = [('nav_retour=' + jeton) if p.split('=', 1)[0] == 'nav_retour' else p for p in paires]
    return urlunsplit(morceaux._replace(query='&'.join(paires)))

@bp.route('/cartographie-patrimoine/ancien-repere')
def ancien_repere_vue_ensemble():
    """Documentation retirée de la version publique."""
    from services.cartographie_patrimoine import construire_cartographie_patrimoine
    from services.navigation_unifiee import _url_locale

    cle = request.args.get('cle', '')

    id_societe = (request.args.get('id_societe') or '').strip() or None
    lecture = request.args.get('lecture', 'societe')
    if lecture not in ('societe', 'intermediaire', 'detenteur'):
        lecture = 'societe'
    cible = None
    echec_du_calcul = False
    if cle and len(cle) <= _CLE_ANCIEN_REPERE_MAX:
        try:

            graph_data = construire_cartographie_patrimoine(id_societe=id_societe)
            _enrichir_liens_cartographie_patrimoine(graph_data)
            _, liens, _ = _groupes_vue_ensemble(graph_data, id_societe, lecture)
            cible = _url_locale(liens.get(cle))
            if cible is not None:
                cible = _url_locale(_retour_vers_vue_ensemble(cible, id_societe, lecture))
        except NotFound:

            cible = None
            id_societe = None
        except Exception:  # noqa: BLE001

            cible = None
            echec_du_calcul = True
            logging.exception("Erreur de recalcul des liens de la vue d'ensemble (ancien repere)")
    if cible is None:
        logging.info("Ancien repere de la vue d'ensemble refuse (cle de %d caracteres)", len(cle))
        if echec_du_calcul:

            flash(MESSAGE_ERREUR_INTERNE + TEXTE_GESTE_RECHARGER, "warning")
        else:
            flash("Cet ancien repère n’est plus disponible. Choisissez un dossier dans la vue d’ensemble.", "info")
        return redirect(url_for('parametres.cartographie_patrimoine', **_parametres_vue_ensemble(id_societe, lecture)))
    return redirect(cible)

@bp.route('/parametres/controle-bascule')
def controle_bascule():
    """Documentation retirée de la version publique."""

    from services.controle_bascule import construire_diagnostic_bascule
    from db.core import get_db_context

    if request.args.get('export') == 'csv':
        import csv
        from io import StringIO
        from flask import Response

        with get_db_context() as conn:
            diag = construire_diagnostic_bascule(conn)

        buf = StringIO()
        writer = csv.writer(buf, delimiter=';')
        writer.writerow([
            'niveau', 'cible', 'severite', 'libelle',
        ])
        for s in diag['societes']:
            for c in s['constats']:
                writer.writerow([
                    'societe', s['nom_societe'], c['severite'], c['message'],
                ])
        for b in diag['biens']:
            for c in b['constats']:
                writer.writerow([
                    'bien', b['id_bien'], c['severite'], c['message'],
                ])
        for c in diag['orphelins']:
            writer.writerow([
                'global', '-', c['severite'], c['message'],
            ])

        return Response(
            buf.getvalue(),
            mimetype='text/csv; charset=utf-8',
            headers={
                'Content-Disposition':
                    'attachment; filename="controle_bascule.csv"',
            },
        )

    with get_db_context() as conn:
        diag = construire_diagnostic_bascule(conn)

    return render_template(
        'controle_bascule.html',
        diag=diag,
        fiche_mode='lecture', fiche_contexte=contexte_global('Contrôle avant bascule'))

@bp.route('/parametres/couverture-reelle', methods=['GET', 'POST'])
def couverture_reelle():
    """Documentation retirée de la version publique."""
    from db.plancher import annee_plancher
    from services.couverture_reelle import construire_cockpit_couverture_reelle

    plancher = annee_plancher()
    annee = safe_int(request.values.get('annee'), date.today().year)
    if annee < plancher:
        annee = plancher
    annees = list(range(plancher, date.today().year + 2))

    if request.method == 'POST':
        if request.form.get('confirmation_perimetre_suivi') != '1':
            if request.method == 'POST' and est_carte_interne():
                return refus_carte_interne('couverture-perimetre', request.url, 'Enregistrement refuse : cochez la confirmation explicite du perimetre de suivi.')
            flash(
                "Enregistrement refuse : cochez la confirmation explicite du perimetre de suivi.",
                'warning',
            )
            return redirect(url_for('parametres.couverture_reelle', annee=annee))

        perimetre = _construire_perimetre_suivi()
        changements = _preparer_changements_perimetre(request.form, perimetre)
        if changements['erreurs']:
            if est_carte_interne():
                return refus_carte_interne('couverture-perimetre', request.url, '\n'.join(changements['erreurs']))
            for erreur in changements['erreurs']:
                flash(erreur, 'danger')
            return redirect(url_for('parametres.couverture_reelle', annee=annee))

        if not changements['societes'] and not changements['biens']:
            flash("Aucun changement de perimetre de suivi a enregistrer.", 'info')
            return redirect(url_for('parametres.couverture_reelle', annee=annee))

        try:
            _appliquer_changements_perimetre(changements)
            audit_ids = _journaliser_changements_perimetre(
                changements,
                ip_source=request.remote_addr,
            )
            _flasher_resume_changements(changements, audit_ids)
            return redirect(url_for('parametres.couverture_reelle', annee=annee))
        except Exception:
            if est_carte_interne():
                logging.exception("Résultat à vérifier : couverture_reelle")
                return verification_carte_interne(
                    'couverture-perimetre', request.url,
                    "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                    url_for('parametres.couverture_reelle', annee=annee))
            raise

    with get_db_context() as conn:
        cockpit = construire_cockpit_couverture_reelle(conn, annee=annee)

    perimetre = _construire_perimetre_suivi()
    return render_template(
        'couverture_reelle.html',
        cockpit=cockpit,
        annee=annee,
        annees=annees,
        **perimetre,
        fiche_mode='edition', fiche_contexte=contexte_global('Suivi et diagnostic', periode=str(annee)))

@bp.route('/parametres/saisie-guidee')
def saisie_guidee():
    """Documentation retirée de la version publique."""
    from services.saisie_guidee import construire_parcours_saisie
    from db.core import get_db_context

    with get_db_context() as conn:
        parcours = construire_parcours_saisie(conn)

    return render_template(
        'saisie_guidee.html',
        parcours=parcours,
        fiche_mode='lecture', fiche_contexte=contexte_global('Saisie guidée'))

@bp.route('/parametres/gemma', methods=['GET', 'POST'])
def parametres_gemma():
    """Documentation retirée de la version publique."""
    import os as _os

    from services.gemma_client import (
        GemmaClient,
        get_chemins_gemma,
        resoudre_chemin_modele,
        _detecter_ollama,
        _selectionner_modele_ollama,
        lire_modele_selectionne,
        MODELES_SELECTIONNABLES,
        OLLAMA_BASE_URL,
    )

    RUNTIMES_AUTORISES = ('auto', 'ollama', 'llama_cpp_embarque')

    MODELES_SELECTIONNABLES_LOWER = tuple(
        m.lower() for m in MODELES_SELECTIONNABLES
    )

    if request.method == 'POST':
        try:
            f = request.form
            actif = '1' if f.get('gemma_actif') in ('1', 'on', 'true') else '0'
            modele = (f.get('gemma_modele_actif') or 'e2b').strip().lower()
            if modele not in ('e2b', '4b'):
                modele = 'e2b'
            port_raw = (f.get('gemma_port') or '8081').strip()
            try:
                port_val = int(port_raw)
                if port_val <= 0 or port_val > 65535:
                    raise ValueError
            except ValueError:
                if request.method == 'POST' and est_carte_interne():
                    return refus_carte_interne('parametres-gemma', request.url, 'Le port doit etre un nombre entier entre 1 et 65535.')
                flash("Le port doit etre un nombre entier entre 1 et 65535.", 'danger')
                return redirect(url_for('parametres.parametres_gemma'))

            runtime = (f.get('gemma_runtime') or 'auto').strip().lower()
            if runtime not in RUNTIMES_AUTORISES:
                runtime = 'auto'
            detection_auto = '1' if f.get('gemma_detection_auto_modele') in ('1', 'on', 'true') else '0'

            import_few_shot_actif = (
                '1' if f.get('gemma_import_few_shot_actif') in ('1', 'on', 'true')
                else '0'
            )

            modele_selectionne_raw = (
                f.get('gemma_modele_selectionne') or 'auto'
            ).strip().lower()
            if modele_selectionne_raw not in MODELES_SELECTIONNABLES_LOWER:
                modele_selectionne_raw = 'auto'

            set_parametre('gemma_actif', actif)
            set_parametre('gemma_modele_actif', modele)
            set_parametre('gemma_port', str(port_val))
            set_parametre('gemma_runtime', runtime)
            set_parametre('gemma_detection_auto_modele', detection_auto)
            set_parametre('gemma_import_few_shot_actif', import_few_shot_actif)
            set_parametre('gemma_modele_selectionne', modele_selectionne_raw)
            enregistrer_action(
                'modification', 'systeme', 'gemma',
                f"Parametres Gemma sauvegardes (actif={actif}, runtime={runtime}, "
                f"detection_auto={detection_auto}, modele={modele}, port={port_val}, "
                f"modele_selectionne={modele_selectionne_raw})",
                ip_source=request.remote_addr,
            )
            flash('Parametres Gemma sauvegardes.', 'success')
            return redirect(url_for('parametres.parametres_gemma'))
        except Exception:
            if est_carte_interne():
                logging.exception("Résultat à vérifier : parametres_gemma")
                return verification_carte_interne(
                    'parametres-gemma', request.url,
                    "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                    url_for('parametres.parametres_gemma'))
            raise

    actif = (get_parametre('gemma_actif', '0') or '0').strip()
    modele = (get_parametre('gemma_modele_actif', 'e2b') or 'e2b').strip().lower()
    port_str = (get_parametre('gemma_port', '8081') or '8081').strip()
    try:
        port_val = int(port_str)
    except ValueError:
        port_val = 8081
    runtime_pref = (get_parametre('gemma_runtime', 'auto') or 'auto').strip().lower()
    if runtime_pref not in RUNTIMES_AUTORISES:
        runtime_pref = 'auto'
    detection_auto = (get_parametre('gemma_detection_auto_modele', '1') or '1').strip()

    import_few_shot_actif = (
        get_parametre('gemma_import_few_shot_actif', '1') or '1'
    ).strip()
    import_few_shot_n_max = (
        get_parametre('gemma_import_few_shot_n_max', '3') or '3'
    ).strip()
    try:
        from services.ia.gemma_import_client import (
            compter_corrections_import_capitalisees,
        )
        nb_corrections_import_capitalisees = compter_corrections_import_capitalisees()
    except Exception:  # noqa: BLE001
        nb_corrections_import_capitalisees = 0

    chemins = get_chemins_gemma()
    chemin_modele_actif = resoudre_chemin_modele(modele)
    taille_modele_mo = 0
    if chemin_modele_actif and _os.path.exists(chemin_modele_actif):
        try:
            taille_modele_mo = round(
                _os.path.getsize(chemin_modele_actif) / (1024 * 1024), 1
            )
        except OSError:
            taille_modele_mo = 0

    modele_selectionne = lire_modele_selectionne()

    diagnostic_effectue = not est_carte_interne() or request.args.get('action') in ('tester', 'rafraichir_ollama')
    modeles_ollama_disponibles = (_detecter_ollama() or []) if diagnostic_effectue else []
    modele_ollama_choisi = _selectionner_modele_ollama(
        modeles_ollama_disponibles,
        selectionne=modele_selectionne,
    )
    ollama_present = bool(modele_ollama_choisi)

    qwen_disponible = any(
        ('qwen' in m.lower() and 'vl' in m.lower())
        for m in modeles_ollama_disponibles
    )
    gemma_disponible = any(
        ('gemma' in m.lower() and 'cloud' not in m.lower())
        for m in modeles_ollama_disponibles
    )

    modeles_lower = [m.lower() for m in modeles_ollama_disponibles]
    qwen8b_disponible = 'qwen3-vl:8b' in modeles_lower
    qianfan_disponible = 'maternion/qianfan-ocr:4b' in modeles_lower
    minicpm_disponible = 'openbmb/minicpm-v4.5:8b' in modeles_lower

    qwen_instruct_disponible = 'qwen3-vl:4b-instruct' in modeles_lower

    glm_ocr_disponible = any(
        m.startswith('glm-ocr') for m in modeles_lower
    )
    nanonets_disponible = any(
        m.startswith('yasserrmd/nanonets-ocr2-3b') for m in modeles_lower
    )

    runtime_effectif, modele_effectif, url_effective = None, None, None
    if diagnostic_effectue:
        client_live = GemmaClient()
        runtime_effectif, modele_effectif, url_effective = client_live.resoudre_runtime()

    llama_present = _os.path.exists(chemins['chemin_llama_server'])
    modele_present = chemin_modele_actif is not None

    if not diagnostic_effectue:
        statut_code = 'non_verifie'
        statut_label = 'Disponibilité non vérifiée — diagnostic sur demande'
        statut_couleur = 'secondary'
    elif runtime_effectif is None:
        statut_code = 'modele_manquant'
        statut_label = 'Aucun runtime disponible'
        statut_couleur = 'danger'
    elif runtime_effectif == 'ollama':
        statut_code = 'actif'
        statut_label = f'Actif via Ollama ({modele_effectif})'
        statut_couleur = 'success'
    else:

        client_llama = GemmaClient(
            base_url=f'http://127.0.0.1:{port_val}'
        )
        if client_llama.est_disponible():
            statut_code = 'actif'
            statut_label = 'Actif via llama.cpp embarque'
            statut_couleur = 'success'
        else:
            statut_code = 'inactif'
            statut_label = 'llama.cpp embarque configure mais pas encore demarre'
            statut_couleur = 'secondary'

    test_resultat = None
    if request.args.get('action') == 'tester':
        if runtime_effectif is None:
            test_resultat = {
                'ok': False,
                'message': (
                    'Aucun runtime utilisable. Installez Ollama avec un modele '
                    'Gemma (ex: `ollama pull gemma4:e4b`) ou lancez '
                    'scripts/install_gemma.ps1 pour le binaire llama.cpp embarque.'
                ),
            }
        elif runtime_effectif == 'ollama':
            test_resultat = {
                'ok': True,
                'message': f'Connexion Ollama OK — modele actif : {modele_effectif}',
            }
        else:
            client_llama = GemmaClient(base_url=f'http://127.0.0.1:{port_val}')
            if client_llama.est_disponible():
                test_resultat = {
                    'ok': True,
                    'message': f'Connexion llama.cpp OK sur port {port_val}',
                }
            else:
                test_resultat = {
                    'ok': False,
                    'message': (
                        f'llama-server ne repond pas sur le port {port_val}. '
                        'Verifier que Gemma est activee et que le logiciel a '
                        'demarre le subprocess.'
                    ),
                }
    elif request.args.get('action') == 'rafraichir_ollama':
        if modeles_ollama_disponibles:
            test_resultat = {
                'ok': True,
                'message': (
                    f'{len(modeles_ollama_disponibles)} modele(s) Ollama '
                    f'detecte(s). Preference retenue : {modele_ollama_choisi or "aucun modele Gemma utilisable"}'
                ),
            }
        else:
            test_resultat = {
                'ok': False,
                'message': (
                    'Aucun modele Ollama accessible sur 127.0.0.1:11434. '
                    'Verifiez que le service Ollama tourne (commande : `ollama list`).'
                ),
            }

    chemin_install = _os.path.join(
        _os.path.dirname(chemins['dossier_llama']), '..', 'scripts', 'install_gemma.ps1'
    )
    chemin_install = _os.path.normpath(chemin_install)

    return render_template(
        'parametres_gemma.html',
        actif=actif,
        modele=modele,
        port=port_val,
        runtime=runtime_pref,
        detection_auto=detection_auto,
        runtime_effectif=runtime_effectif,
        modele_effectif=modele_effectif,
        diagnostic_effectue=diagnostic_effectue,
        statut_code=statut_code,
        statut_label=statut_label,
        statut_couleur=statut_couleur,
        llama_present=llama_present,
        modele_present=modele_present,
        ollama_present=ollama_present,
        ollama_url=OLLAMA_BASE_URL,
        modeles_ollama_disponibles=modeles_ollama_disponibles,
        modele_ollama_choisi=modele_ollama_choisi,
        chemin_modele=chemin_modele_actif or chemins.get('chemin_modele_e2b', ''),
        taille_modele_mo=taille_modele_mo,
        chemin_install=chemin_install,
        test_resultat=test_resultat,

        import_few_shot_actif=import_few_shot_actif,
        import_few_shot_n_max=import_few_shot_n_max,
        nb_corrections_import_capitalisees=nb_corrections_import_capitalisees,

        modele_selectionne=modele_selectionne,
        qwen_disponible=qwen_disponible,
        gemma_disponible=gemma_disponible,

        qwen8b_disponible=qwen8b_disponible,
        qianfan_disponible=qianfan_disponible,
        minicpm_disponible=minicpm_disponible,

        qwen_instruct_disponible=qwen_instruct_disponible,

        glm_ocr_disponible=glm_ocr_disponible,
        nanonets_disponible=nanonets_disponible,
        fiche_mode='edition', fiche_contexte=contexte_global('Configuration de l’IA locale', portee='Application complète — configuration locale'))

def _message_lien_banque_non_revenu(id_depense):
    """Documentation retirée de la version publique."""
    import json
    import logging
    from db.operations import liens_ligne_releve
    from db.quittances_presentation import date_jj_mm_aaaa
    from helpers import montant_fr
    try:
        with get_db_context() as conn:
            trace = conn.execute("SELECT detail_avant FROM journal_audit WHERE type_action = 'ARCHIVER' AND "
                                 "entite_type = 'depense' AND entite_id = ? ORDER BY id_action DESC LIMIT 1",
                                 (id_depense,)).fetchone()
            id_ligne = json.loads(trace['detail_avant']).get('id_ligne_bancaire') if trace else None
            if not id_ligne:
                return None
            ligne = conn.execute("SELECT date_operation, montant FROM releve_bancaire WHERE id_ligne = ?",
                                 (id_ligne,)).fetchone()
            if not ligne:
                return None
            reprise = any(lien['genre'] not in ('statut', 'incoherent') and str(lien['id']) != str(id_depense)
                          for lien in liens_ligne_releve(id_ligne, conn))
        quoi = f"{date_jj_mm_aaaa(ligne['date_operation'])} ({montant_fr(abs(int(ligne['montant'] or 0)))})"
    except Exception:
        logging.warning('Lien bancaire de la dépense %s non relu après restauration', id_depense, exc_info=True)
        return None
    if reprise:
        return (f"La ligne de banque du {quoi}, rapprochée de cette dépense avant son archivage, sert maintenant à une "
                "autre écriture : vérifiez que la dépense n'est pas en double.")
    return (f"Cette dépense était rapprochée de la ligne de banque du {quoi}. Ce lien n'est pas revenu : refaites-le "
            "dans « Relevés bancaires ».")

@bp.route('/archives/<table>/<id_entite>/restaurer', methods=['POST'])
def archives_restaurer(table, id_entite):
    tables_autorisees = {
        'societes':   'id_societe',
        'biens':      'id_bien',
        'locataires': 'id_locataire',
        'travaux':    'id_travaux',
        'sinistres':  'id_sinistre',
        'depenses':   'id_depense',
        'artisans':   'id_artisan',
        'documents':  'id_document',
    }
    if table not in tables_autorisees:
        abort(404)
    try:
        textes_garde = []
        if table == 'depenses':

            from routes.depenses import _garde_depense, _journaliser_garde, _page_question_depense, _refus_plancher_depense
            with get_db_context(commit=True) as conn:
                conn.execute('BEGIN IMMEDIATE')
                dep = conn.execute("SELECT * FROM depenses WHERE id_depense = ?", (id_entite,)).fetchone()
                if not dep:
                    abort(404)
                if not dep['archive']:
                    flash("Cette dépense n'est pas archivée : il n'y a rien à restaurer. Rien n'a été modifié.", 'warning')
                    return redirect(url_for('parametres.archives_liste'))

                refus_plancher = _refus_plancher_depense(dep['date_depense'])
                if refus_plancher:
                    flash(refus_plancher + " Cette dépense reste dans les Archives ; rien n'a été modifié.", 'danger')
                    return redirect(url_for('parametres.archives_liste'))
                apres = dict(dep, archive=0)
                decision = _garde_depense(conn, None, apres, request.form)
                if decision['manque']:
                    conn.rollback()
                    return _page_question_depense(conn, decision, None, apres, 'restaurer cette dépense',
                                                  url_annuler=url_for('parametres.archives_liste'))
                textes_garde = _journaliser_garde(conn, decision)
                restaurer_entite(table, tables_autorisees[table], id_entite, conn=conn)
        else:
            restaurer_entite(table, tables_autorisees[table], id_entite)
        enregistrer_action('RESTAURER', table, id_entite, "Entité restaurée depuis les archives")
        for texte_garde in textes_garde:
            flash(texte_garde, 'warning')
        flash("Élément restauré avec succès.", 'success')
        if table == 'depenses' and (lien_perdu := _message_lien_banque_non_revenu(id_entite)):
            flash(lien_perdu, 'warning')

        from services.navigation_unifiee import reponse_navigation
        return (reponse_navigation('succes', destination=url_for('parametres.archives_liste'))
                or redirect(url_for('parametres.archives_liste')))
    except sqlite3.IntegrityError as refus:

        try:
            with get_db_context() as conn_declencheurs:
                declencheur = message_declencheur(conn_declencheurs, refus)
        except Exception:  # noqa: BLE001  (ronde 2 : une relecture impossible du schéma laisse le texte fixe)
            logging.warning("Lecture des déclencheurs de la base impossible", exc_info=True)
            declencheur = None
        if declencheur is not None:
            flash(f"Restauration refusée : {declencheur}", 'danger')
        else:
            logging.warning("Restauration refusée par la base : %s", refus, exc_info=refus)
            flash("Restauration refusée par la base : cet élément ne peut pas être restauré en l'état. "
                  + TEXTE_DETAIL_DANS_LE_FICHIER, 'danger')
        return redirect(url_for('parametres.archives_liste'))
    except Exception:
        if est_carte_interne():
            logging.exception("Résultat à vérifier : archives_restaurer")
            return verification_carte_interne(
                'archive-' + table + ':' + id_entite, request.url,
                "Le résultat de cette opération doit être vérifié avant toute nouvelle saisie.",
                url_for('parametres.archives_liste'))
        raise
