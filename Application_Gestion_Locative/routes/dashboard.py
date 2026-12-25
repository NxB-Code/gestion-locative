"""Documentation retirée de la version publique."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory, current_app, jsonify, session
from werkzeug.routing import BuildError

from routes._global_contextuel import contexte_global, portee_filtree
from services.carte_interne import est_carte_interne, refus_carte_interne as _ancien_refus, verification_carte_interne as _ancienne_verification
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, nav_url
from services.refus_metier import RefusMetier, message_pour_utilisateur

def refus_carte_interne(formulaire, action, message):
    if est_navigation_unifiee():
        return reponse_navigation('refus', messages=[message])
    return _ancien_refus(formulaire, action, message)

def verification_carte_interne(formulaire, action, message, destination, libelle=None):
    if est_navigation_unifiee():
        return reponse_navigation('a_verifier', destination=destination, messages=[message])
    if libelle is None:
        return _ancienne_verification(formulaire, action, message, destination)
    return _ancienne_verification(formulaire, action, message, destination, libelle)

def _apercu_navigation(cle, donnees, onglet):
    """Documentation retirée de la version publique."""
    if not est_navigation_unifiee():
        return None
    preview = session.get(cle) or {}
    with open(preview['tmp_path'] + '.preview.json', 'w', encoding='utf-8') as fichier:
        json.dump(donnees, fichier, ensure_ascii=False)
    return reponse_navigation('succes', destination=nav_url(
        'dashboard.import_excel', tab=onglet, nav_conserver_retour=True))

def _lire_apercu_navigation(cle):
    preview = session.get(cle) or {}
    chemin = preview.get('tmp_path')
    if not chemin or not os.path.isfile(chemin):
        return None
    try:
        with open(chemin + '.preview.json', encoding='utf-8') as fichier:
            return json.load(fichier)
    except (OSError, ValueError):
        return None

from database import (
    get_societes, get_biens, get_locataires, get_flux, get_stats,
    get_graphique_revenus, get_impayes, get_alertes_encadrement,
    get_baux_expirants, get_documents_expirants, get_alertes_irl,
    get_alertes_dg_delai, get_alertes_dpe, get_alertes_assurance_locataires,
    get_alertes_gli, get_alertes_sinistres, get_nb_alertes_juridiques,
    get_nb_rss_alertes, get_alertes_juridiques, get_alertes_dg_manquantes,
    get_documents_manquants_biens, get_documents_manquants_locataires,
    get_tresorerie_previsionnelle,
    get_echeances, fetchall, fetchone, execute,
    enregistrer_action, get_annees_flux,
    UPLOAD_DIR,
    get_stats_rapprochement, tenter_rapprochement_auto, get_rss_alertes, get_textes_juridiques,
    get_baux_a_renouveler, get_db,

    get_revenus_par_bien, get_alertes_baux_dashboard, get_alertes_dg_non_restituees, get_alertes_travaux_en_cours, get_export_locataires, get_export_biens, get_export_travaux, get_export_documents, get_export_regularisations, get_export_releve_bancaire,
    get_sinistres,

    get_export_locataires_filtre, get_export_biens_filtre, get_export_flux_filtre,
    get_export_travaux_filtre, get_export_sinistres_filtre, get_export_documents_filtre,
    get_export_regularisations_filtre, get_export_releve_bancaire_filtre,
    get_export_baux_filtre,

    get_entretiens_en_retard,

    get_export_historique_revisions, get_export_etats_lieux,

    get_toutes_alertes, compter_alertes_rapide,
    MODE_SUIVI_DEFAUT, normaliser_mode_suivi, impact_mode_suivi,

    enregistrer_rapport_import, get_rapport_import,
    CATEGORIES_DEPENSES,
)
import io
import tempfile
import json
import re
import legifrance_api
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file, cents_to_euros, euros_to_cents, texte_montant_saisi_ou_none
from db.recherche import recherche_globale
from db.loyers import statut_affiche_flux
from db.ventilation_loyers import appel_affiche_flux, remise_flux
from db.plancher import annee_plancher, date_plancher
from services.couverture_navigation import (
    DOMAINE_BANCAIRE,
    DOMAINE_LOCATIF,
    DOMAINE_PATRIMONIAL,
    STATUT_PARTIEL,
    construire_couverture_navigation,
    domaine_actif,
    ids_biens_couverts_domaine,
    message_domaine,
    statut_domaine,
)
import os, re, logging, sqlite3, uuid
from datetime import date, datetime, timedelta

bp = Blueprint('dashboard', __name__)

QIF_PREVIEW_SESSION_KEY = "qif_import_preview"

EXCEL_PREVIEW_SESSION_KEY = "excel_import_preview"
ACEMONEY_PREVIEW_SESSION_KEY = "acemoney_import_preview"

ACEMONEY_OUVERT = False
MESSAGE_ACEMONEY_FERME = "Cet import n'est pas ouvert dans cette version. Utilisez l'import QIF."

@bp.app_context_processor
def _interrupteur_acemoney():
    return {'acemoney_ouvert': ACEMONEY_OUVERT}

def _cleanup_tmp_file(tmp_path):
    if tmp_path:
        try:
            os.remove(tmp_path + '.preview.json')
        except FileNotFoundError:
            pass
    """Supprime un fichier temporaire d'import s'il existe encore (helper générique)."""
    if tmp_path and os.path.exists(tmp_path):
        os.unlink(tmp_path)

_cleanup_qif_preview_file = _cleanup_tmp_file

def _pop_preview_session(session_key):
    """Documentation retirée de la version publique."""
    payload = session.pop(session_key, None) or {}
    _cleanup_tmp_file(payload.get("tmp_path", ""))

def _pop_qif_preview_session():
    _pop_preview_session(QIF_PREVIEW_SESSION_KEY)

def _motifs_ignorance_qif(plan, hors_scope):
    motifs = []
    if plan.get("total_duplicates", 0):
        motifs.append({
            "libelle": "Doublons deja presents",
            "nombre": plan.get("total_duplicates", 0),
            "raison": "meme societe, date et montant deja trouves dans le releve bancaire",
        })
    compteurs = {}
    for candidat in plan.get("to_verify", []):
        for motif in candidat.get("motifs") or ["controle_manuel"]:
            compteurs[motif] = compteurs.get(motif, 0) + 1
    libelles = {
        "compte_2026_non_unique_ou_absent": f"Compte bancaire {annee_plancher()} absent ou ambigu",
        "exercice_couvrant_date_non_unique_ou_absent": "Exercice couvrant la date absent ou ambigu",
        "controle_manuel": "Controle manuel requis",
    }
    for code, nombre in sorted(compteurs.items()):
        motifs.append({
            "libelle": libelles.get(code, code),
            "nombre": nombre,
            "raison": "la ligne reste hors ecriture automatique et doit etre controlee",
        })
    if hors_scope:
        motifs.append({
            "libelle": "Hors scope import automatique",
            "nombre": hors_scope,
            "raison": f"compte QIF non reconnu ou mouvement avant la date active {date_plancher()}",
        })
    return motifs

_MODE_SUIVI_UI_LABELS = {
    'suivi_complet': 'Suivi complet bailleur',
    'suivi_locatif_limite': 'Suivi locatif allégé',
    'suivi_bancaire': 'Suivi bancaire',
    'suivi_patrimonial_veille': 'Suivi patrimonial / veille',
}

def _contexte_mode_suivi_ui(id_societe=None, id_bien=None):
    mode = MODE_SUIVI_DEFAUT
    if id_societe:
        try:
            row = fetchone(
                "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
                (id_societe,),
            )
            if row and row.get('mode_suivi_defaut'):
                mode = row.get('mode_suivi_defaut')
        except Exception:
            mode = MODE_SUIVI_DEFAUT
    try:
        impact = impact_mode_suivi(normaliser_mode_suivi(mode))
    except ValueError:
        impact = impact_mode_suivi(MODE_SUIVI_DEFAUT)
    mode = impact['mode']
    couverture_navigation = construire_couverture_navigation(
        ids_societes=[id_societe] if id_societe else None,
        ids_biens=[id_bien] if id_bien else None,
    )
    return {
        'mode_suivi_ui': mode,
        'mode_suivi_ui_label': impact['label'],
        'mode_suivi_ui_resume': impact['resume'],
        'mode_suivi_badge': {
            'mode': mode,
            'label': impact['label'],
            'source': 'Mode société' if id_societe else 'Mode par défaut',
            'title': impact['resume'],
        },
        'mode_suivi_ui_locatif': mode in ('suivi_complet', 'suivi_locatif_limite'),
        'mode_suivi_ui_bancaire': mode == 'suivi_bancaire',
        'mode_suivi_ui_patrimonial': mode == 'suivi_patrimonial_veille',
        'mode_suivi_ui_filtre_entite': bool(id_societe or id_bien),
        'couverture_navigation': couverture_navigation,
        'couverture_locatif_active': domaine_actif(couverture_navigation, DOMAINE_LOCATIF),
        'couverture_bancaire_active': domaine_actif(couverture_navigation, DOMAINE_BANCAIRE),
        'couverture_patrimonial_active': domaine_actif(couverture_navigation, DOMAINE_PATRIMONIAL),
        'couverture_locatif_statut': statut_domaine(couverture_navigation, DOMAINE_LOCATIF),
        'couverture_bancaire_statut': statut_domaine(couverture_navigation, DOMAINE_BANCAIRE),
        'couverture_patrimonial_statut': statut_domaine(couverture_navigation, DOMAINE_PATRIMONIAL),
        'couverture_locatif_message': message_domaine(couverture_navigation, DOMAINE_LOCATIF),
        'couverture_bancaire_message': message_domaine(couverture_navigation, DOMAINE_BANCAIRE),
        'couverture_patrimonial_message': message_domaine(couverture_navigation, DOMAINE_PATRIMONIAL),
        'couverture_locatif_ids_biens_couverts': ids_biens_couverts_domaine(
            couverture_navigation,
            DOMAINE_LOCATIF,
        ),
    }

def _ids_biens_locatifs_partiels(contexte_mode_suivi):
    if not contexte_mode_suivi.get('mode_suivi_ui_filtre_entite'):
        return None
    if contexte_mode_suivi.get('couverture_locatif_statut') != STATUT_PARTIEL:
        return None
    return set(contexte_mode_suivi.get('couverture_locatif_ids_biens_couverts') or [])

def _filtrer_lignes_par_biens_couverts(lignes, ids_biens_couverts, *cles):
    if ids_biens_couverts is None:
        return list(lignes or [])
    resultat = []
    cles = cles or ('id_bien',)
    for ligne in lignes or []:
        id_ligne = ''
        for cle in cles:
            id_ligne = str(ligne.get(cle) or '').strip()
            if id_ligne:
                break
        if id_ligne in ids_biens_couverts:
            resultat.append(ligne)
    return resultat

def _filtrer_echeances_locatives_partielles(items, ids_biens_couverts):
    if ids_biens_couverts is None:
        return list(items or [])
    items_filtres = []
    for item in items or []:
        if item.get('type_echeance') not in ('flux', 'bail'):
            items_filtres.append(item)
            continue
        if str(item.get('id_bien') or '').strip() in ids_biens_couverts:
            items_filtres.append(item)
    return items_filtres

def _compter_alertes_depuis_liste(alertes):
    """Documentation retirée de la version publique."""
    critique = sum(1 for a in alertes if a.get('severite') == 'critique')
    avertissement = sum(1 for a in alertes if a.get('severite') == 'avertissement')
    return {
        'critique': critique,
        'avertissement': avertissement,
        'info': 0,
        'total': critique + avertissement,
    }

def _prioriser_actions_aujourdhui(actions, limite=6):
    """Documentation retirée de la version publique."""
    return list(actions or [])[:limite]

def _selectionner_echeances_proches(alertes, limite=5):
    """Documentation retirée de la version publique."""
    echeances = []
    for alerte in alertes or []:
        date_txt = (alerte.get('date_echeance') or '').strip()
        if not date_txt:
            continue
        date_iso = date_txt[:10]
        try:
            sort_key = datetime.strptime(date_iso, '%Y-%m-%d').date()
        except ValueError:
            sort_key = date.max
        echeances.append({**alerte, 'date_courte': date_iso, '_sort_key': sort_key})

    echeances.sort(key=lambda a: (a.get('_sort_key') or date.max, a.get('message') or ''))
    for item in echeances:
        item.pop('_sort_key', None)
    return echeances[:limite]

def _resume_actions_aujourdhui(id_societe=None, annee=None):
    """Documentation retirée de la version publique."""
    from services.a_traiter import construire_vue_a_traiter

    regroupements_vides = {
        'total': 0,
        'par_priorite': {},
        'par_module': {},
        'par_statut': {},
        'nb_p0': 0,
        'nb_p1': 0,
        'nb_p2': 0,
    }
    try:
        vue = construire_vue_a_traiter(
            id_societe=id_societe or '',
            annee=annee or datetime.now().year,
        )
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (routes/dashboard.py:_resume_actions_aujourdhui) — dette 12d", exc_info=True)
        return {
            'actions': [],
            'prioritaires': [],
            'regroupements': regroupements_vides,
            'erreur': True,
        }

    actions = vue.get('actions') or []
    return {
        'actions': actions,
        'prioritaires': _prioriser_actions_aujourdhui(actions),
        'regroupements': vue.get('regroupements') or regroupements_vides,
        'erreur': False,
    }

_CARTE_PATRIMOINE_VIDE = {
    'societes': [],

    'intermediaires': {'gestionnaires': [], 'syndics': [], 'fournisseurs': [], 'gestion_directe': {'nb_biens': 0, 'biens': []}},

    'detenteurs': {'personnes': [], 'sans_detenteur': {'entites': []}},

    'series_a3': {'encaissements_par_bien': {}, 'mois': []},
    'hors_perimetre': {'nb_actions': 0, 'couleur_pastille': None, 'actions': []},
    'warnings': [],

    'scope': {'id_societe': ''},
}

def _construire_carte_patrimoine_aujourdhui(id_societe, actions_aujourdhui):
    """Documentation retirée de la version publique."""
    if actions_aujourdhui.get('erreur'):
        return dict(_CARTE_PATRIMOINE_VIDE)
    try:
        from services.cartographie_patrimoine import construire_cartographie_patrimoine

        carte = construire_cartographie_patrimoine(
            id_societe=id_societe or None,
            actions=actions_aujourdhui.get('actions') or [],

            seulement_perimetre_locatif=True,
        )

        carte['intermediaires'] = {
            'gestionnaires': [],
            'syndics': [],

            'fournisseurs': [],
            'gestion_directe': {'nb_biens': 0, 'biens': []},
        }

        carte['detenteurs'] = {'personnes': [], 'sans_detenteur': {'entites': []}}

        carte['series_a3'] = {'encaissements_par_bien': {}, 'mois': []}
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (routes/dashboard.py:_construire_carte_patrimoine_aujourdhui) — dette 12d", exc_info=True)
        return dict(_CARTE_PATRIMOINE_VIDE)

    if id_societe:
        societes_toutes = carte.get('societes') or []
        carte['societes'] = [s for s in societes_toutes if s.get('id_societe') == id_societe]

        actions_ecartees = [
            a
            for s in societes_toutes
            if s.get('id_societe') != id_societe
            for a in s.get('actions') or []
        ]
        if actions_ecartees:
            from services.a_traiter import couleur_pastille

            hors = carte.get('hors_perimetre') or {}
            hors['actions'] = (hors.get('actions') or []) + actions_ecartees
            hors['nb_actions'] = len(hors['actions'])
            hors['couleur_pastille'] = couleur_pastille(hors['actions'])
            carte['hors_perimetre'] = hors
    else:

        societes_disponibles = carte.get('societes') or []
        if societes_disponibles:
            meilleure = max(
                societes_disponibles,
                key=lambda s: (s.get('nb_actions') or 0, len(s.get('biens') or [])),
            )
            carte['scope'] = {**(carte.get('scope') or {}), 'id_societe': meilleure.get('id_societe') or ''}

    try:
        from routes.parametres import _enrichir_liens_cartographie_patrimoine

        _enrichir_liens_cartographie_patrimoine(carte)
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (routes/dashboard.py:_construire_carte_patrimoine_aujourdhui, enrichissement liens) — dette 12d", exc_info=True)

    return carte

def _resume_couverture_reelle(annee=None, id_societe=None):
    """Documentation retirée de la version publique."""
    resume_indisponible = {
        'statut_global': 'a_verifier',
        'statut_confiance': 'a verifier',
        'totaux': {'prouve': 0, 'a_verifier': 0, 'manquant': 0, 'total': 0},
        'modules_focus': [],
        'limites': [
            "Lecture seule : aucun correctif ni ecriture en base depuis l'accueil.",
            "Fiscalite : preparation uniquement, sans conclusion declarative.",
        ],
        'indisponible': True,
    }
    try:
        from db.core import get_db_context
        from services.couverture_reelle import construire_cockpit_couverture_reelle

        with get_db_context() as conn:
            cockpit = construire_cockpit_couverture_reelle(
                conn,
                annee=annee,
                id_societe=id_societe,
            )
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (routes/dashboard.py:_resume_couverture_reelle) — dette 12d", exc_info=True)
        return resume_indisponible

    modules = cockpit.get('modules') or []
    priorite_confiance = {
        'a arbitrer': 0,
        'controle manuel ponctuel': 1,
        'double suivi': 1,
        'hors scope': 2,
        'a verifier': 3,
        'logiciel reference': 4,
    }
    modules_focus = sorted(
        modules,
        key=lambda m: (
            priorite_confiance.get(m.get('statut_confiance'), 9),
            0 if m.get('statut_dominant') == 'manquant' else 1 if m.get('statut_dominant') == 'a_verifier' else 2,
            m.get('titre') or '',
        ),
    )[:3]
    statut_confiance_global = 'a verifier'
    if modules:
        statuts_modules = [m.get('statut_confiance') for m in modules if m.get('statut_confiance')]
        if statuts_modules:
            statut_confiance_global = sorted(
                statuts_modules,
                key=lambda s: priorite_confiance.get(s, 9),
            )[0]

    return {
        'statut_global': cockpit.get('statut_global') or 'a_verifier',
        'statut_confiance': statut_confiance_global,
        'mode_suivi': cockpit.get('mode_suivi') or 'suivi_complet',
        'totaux': cockpit.get('totaux') or resume_indisponible['totaux'],
        'modules_focus': modules_focus,
        'limites': cockpit.get('limites') or resume_indisponible['limites'],
        'indisponible': False,
    }

def _hydrater_urls_recherche(resultats):
    """Documentation retirée de la version publique."""
    if not resultats:
        return resultats
    def _url_for_recherche(endpoint, params):
        essais = [endpoint] if endpoint else []
        if endpoint and '.' not in endpoint:
            essais.extend(f'{bp_name}.{endpoint}' for bp_name in current_app.blueprints)
        for candidat in essais:
            try:
                return url_for(candidat, **params)
            except BuildError:
                continue
        q = request.args.get('q', '')
        for candidat in ('dashboard.recherche', 'recherche'):
            try:
                return url_for(candidat, q=q)
            except BuildError:
                continue
        return '#'

    for item in resultats.get('items', []):
        endpoint = item.get('endpoint')
        params = item.get('params') or {}
        if item.get('type') == 'action':
            from navigation import parametres_navigation
            societe = (request.args.get('id_societe') or request.args.get('societe') or '').strip()
            params = {**parametres_navigation(item.get('id'), endpoint, societe), **params}

        item['url'] = (url_for(endpoint, **params) if item.get('source') == 'navigation'
                       else _url_for_recherche(endpoint, params))
    return resultats

def _suggestions_json_recherche(resultats):
    suggestions = []
    for item in (resultats or {}).get('suggestions', []):
        suggestions.append({
            'type': item.get('type'),
            'type_label': item.get('type_label'),
            'label': item.get('label'),
            'libelle': item.get('libelle') or item.get('label'),
            'sub': item.get('sub') or item.get('contexte'),
            'contexte': item.get('contexte') or item.get('sub'),
            'action': item.get('action'),
            'url': item.get('url'),
            'statut': item.get('statut') or '',
            'archive': bool(item.get('archive')),
        })
    return suggestions

@bp.route('/')
def index():

    endpoint = 'parametres.portefeuille_visuel'
    societe = (request.args.get('id_societe') or request.args.get('societe') or '').strip()
    return redirect(url_for(endpoint, **({'id_societe': societe} if societe else {})))

@bp.route('/navigation/presentation', methods=['POST'])
def navigation_presentation():
    presentation = request.form.get('presentation')
    if presentation not in ('classique', 'arborescence'):
        abort(400)
    session.pop('navigation_classique', None)

    return redirect(url_for('dashboard.index'), code=303)

@bp.route('/aujourdhui')
def aujourdhui():
    import json

    id_societe = request.args.get('id_societe', '').strip() or None
    societes   = get_societes()
    contexte_mode_suivi = _contexte_mode_suivi_ui(id_societe)

    ids_biens_locatifs_partiels = _ids_biens_locatifs_partiels(contexte_mode_suivi)

    stats = get_stats(id_societe=id_societe)
    biens_tous = get_biens(id_societe=id_societe)
    biens_recents = _filtrer_lignes_par_biens_couverts(
        biens_tous,
        ids_biens_locatifs_partiels,
        'id_bien',
    )[:5]
    flux_recents = _filtrer_lignes_par_biens_couverts(
        get_flux(id_societe=id_societe),
        ids_biens_locatifs_partiels,
        'id_bien_affecte',
        'id_bien',
    )[:8]

    from db.entites import enrichir_lignes_flux
    enrichir_lignes_flux(flux_recents)

    revenus_raw    = get_graphique_revenus(id_societe=id_societe)
    chart_labels   = [r['mois_facturation'] for r in revenus_raw]
    chart_appele   = [round(r['appele']   / 100, 2) for r in revenus_raw]
    chart_encaisse = [round(r['encaisse'] / 100, 2) for r in revenus_raw]

    nb_famille = stats.get('nb_famille', 0)
    chart_occup = [stats['nb_loues'], max(0, stats['nb_biens'] - stats['nb_loues'] - nb_famille)]
    if nb_famille:
        chart_occup.append(nb_famille)

    limite_biens_revenus = 8
    if ids_biens_locatifs_partiels is not None:
        limite_biens_revenus = max(8, len(biens_tous))
    biens_revenus = _filtrer_lignes_par_biens_couverts(
        get_revenus_par_bien(limite_biens_revenus, id_societe=id_societe),
        ids_biens_locatifs_partiels,
        'id_bien',
    )[:8]
    def _libelle_bien(r):
        nom = (r['nom_societe'] or '').strip() or r['id_societe']
        adresse = (r['adresse_complete'] or '').strip() or r['id_bien']
        return f"{nom} — {adresse}"
    chart_biens_labels = [_libelle_bien(r) for r in biens_revenus]
    chart_biens_data   = [round(r['total_encaisse'] / 100, 2) for r in biens_revenus]

    alertes_completes  = get_toutes_alertes(id_societe=id_societe)

    alertes_count      = _compter_alertes_depuis_liste(alertes_completes)
    annee_reference    = max(datetime.now().year, annee_plancher())
    actions_aujourdhui = _resume_actions_aujourdhui(id_societe=id_societe, annee=annee_reference)

    carte_patrimoine = _construire_carte_patrimoine_aujourdhui(id_societe, actions_aujourdhui)
    echeances_proches  = _selectionner_echeances_proches(alertes_completes)
    couverture_reelle_resume = _resume_couverture_reelle(
        annee=annee_reference,
        id_societe=id_societe,
    )

    from services.taches_a_faire import get_taches_a_faire
    taches_a_faire_total = len(get_taches_a_faire(id_societe=id_societe))

    return render_template('index.html', nav_scope={'niveau': 'societe' if id_societe else 'global', 'libelle': portee_filtree(id_societe, societes=societes)}, stats=stats,
                           id_societe=id_societe,
                           societes=societes,
                           biens_recents=biens_recents,
                           flux_recents=flux_recents,
                           alertes_count=alertes_count,
                           actions_aujourdhui=actions_aujourdhui,
                           carte_patrimoine=carte_patrimoine,
                           echeances_proches=echeances_proches,
                           taches_a_faire_total=taches_a_faire_total,
                           couverture_reelle_resume=couverture_reelle_resume,
                           annee_reference=annee_reference,
                           **contexte_mode_suivi,
                           chart_labels=chart_labels,
                           chart_appele=chart_appele,
                           chart_encaisse=chart_encaisse,
                           chart_occup=chart_occup,
                           chart_biens_labels=chart_biens_labels,
                           chart_biens_data=chart_biens_data,
                               fiche_mode='lecture', fiche_contexte=contexte_global('Aujourd’hui', portee=portee_filtree(id_societe, societes=societes)))

@bp.route('/alertes')
def alertes_page():
    """Documentation retirée de la version publique."""
    id_societe = request.args.get('id_societe', '').strip()
    categorie  = request.args.get('categorie', '').strip()
    params = {}
    if id_societe:
        params['id_societe'] = id_societe
    if categorie:
        params['categorie'] = categorie
    return redirect(url_for('dashboard.a_traiter', **params), code=302)

@bp.route('/a-traiter')
def a_traiter():
    """Documentation retirée de la version publique."""
    from services.taches_a_faire import construire_vue_a_faire
    from database import calculer_score_sante

    id_societe = request.args.get('id_societe', '').strip()
    id_bien = request.args.get('id_bien', '').strip()

    categorie = request.args.get('categorie', '').strip() or request.args.get('module', '').strip()
    urgence = request.args.get('urgence', '').strip()
    annee = safe_int(request.args.get('annee'), datetime.now().year)

    vue = construire_vue_a_faire(
        id_societe=id_societe,
        id_bien=id_bien,
        categorie=categorie,
        urgence=urgence,
        annee=annee,
    )

    contexte_mode_suivi = _contexte_mode_suivi_ui(id_societe or None, id_bien or None)

    score_sante = calculer_score_sante(id_societe=id_societe or None)
    return render_template('a_faire.html', nav_scope={'niveau': 'bien' if id_bien else 'societe' if id_societe else 'global', 'libelle': 'Actions : ' + portee_filtree(id_societe, id_bien, vue.get('societes', ()), vue.get('biens', ())) + (' · Score de santé : ' + portee_filtree(id_societe, societes=vue.get('societes', ())) if id_bien else '')}, **vue, **contexte_mode_suivi, score_sante=score_sante,
        fiche_mode='lecture', fiche_contexte=contexte_global('À faire', portee=portee_filtree(id_societe, id_bien, vue.get('societes', ()), vue.get('biens', ())), periode=str(annee)))

@bp.route('/a-faire')
def a_faire():
    """Documentation retirée de la version publique."""
    return redirect(url_for('dashboard.a_traiter', **request.args))

@bp.route('/alertes/echeancier')
def alertes_echeancier():
    """Documentation retirée de la version publique."""
    id_societe = request.args.get('id_societe', '').strip()
    params = {'categorie': 'documents'}
    if id_societe:
        params['id_societe'] = id_societe
    return redirect(url_for('dashboard.a_traiter', **params), code=302)

_FEUILLES_EXCEL = ('societes', 'biens', 'locataires')

def enregistrer_rapport_import_generique(type_import, id_societe, stats, erreurs, extra=None, nb_doublons=0):
    """Documentation retirée de la version publique."""

    _cles_exclues_du_compte = {'ignores'}
    if type_import == 'excel':

        nb_importees = sum(
            v for k, v in (stats or {}).items()
            if k in _FEUILLES_EXCEL and isinstance(v, int) and not isinstance(v, bool)
        )
        if not nb_doublons:
            nb_doublons = sum(
                v for k, v in (stats or {}).items()
                if k.endswith('_deja_presentes') and isinstance(v, int) and not isinstance(v, bool)
            )
    else:
        nb_importees = sum(
            v for k, v in (stats or {}).items()
            if isinstance(v, int)
            and not k.endswith('_a_creer')
            and not k.endswith('_a_modifier')
            and k not in _cles_exclues_du_compte
        )
    if isinstance(erreurs, dict):
        nb_erreurs = sum(len(v) for v in erreurs.values())

        liste_erreurs = [(str(e) if type_import == 'excel' else f"{feuille} — {e}")
                         for feuille, errs in erreurs.items() for e in errs]
    else:
        liste_erreurs = list(erreurs or [])
        nb_erreurs = len(liste_erreurs)

    resume_extra = {'type_import': type_import, 'stats': stats or {}}
    if extra:
        resume_extra.update(extra)
    id_import = f"IMP-{type_import.upper()}-{uuid.uuid4().hex[:8].upper()}"
    return enregistrer_rapport_import(
        id_societe or '',
        nb_importees,
        nb_doublons,
        [resume_extra],
        liste_erreurs,
        None,
        id_import=id_import,
    )

@bp.route('/import/rapport/<id_import>')
def import_rapport(id_import):
    """Documentation retirée de la version publique."""
    rapport = get_rapport_import(id_import)
    if not rapport:
        flash("Compte-rendu d'import introuvable.", 'warning')
        return redirect(url_for('dashboard.import_excel'))

    rejets = rapport.get('rejets') or []
    detail = rejets[0] if rejets and isinstance(rejets[0], dict) else {}
    rapport['type_import'] = detail.get('type_import', '')
    rapport['stats_detail'] = detail.get('stats', {})
    rapport['reclassements'] = detail.get('reclassements', [])
    rapport['categories_non_reconnues'] = detail.get('categories_non_reconnues', [])

    rapport['details_excel'] = {cle: (detail.get(cle) or {}) for cle in (
        'colonnes_ignorees', 'modifications', 'deja_presentes', 'chaines_recalees', 'feuilles_non_importees')}
    return render_template('import_rapport.html', rapport=rapport,
        fiche_mode='lecture', fiche_contexte=contexte_global('Compte-rendu d’import', retour_url=url_for('dashboard.import_excel'), retour_libelle='Importer des données'))

@bp.route('/import', methods=['GET','POST'])
def import_excel():
    """Documentation retirée de la version publique."""
    result = None
    tab = request.args.get('tab', '')
    if tab == 'acemoney' and not ACEMONEY_OUVERT:
        tab = ''
    excel_preview = None

    if request.method == 'POST':
        import importer as imp
        action = (request.form.get('excel_action') or 'preview').strip().lower()

        cles_details = ('colonnes_ignorees', 'modifications', 'deja_presentes', 'chaines_recalees',
                        'feuilles_non_importees')

        if action == 'confirm':
            preview = session.get(EXCEL_PREVIEW_SESSION_KEY) or {}
            token_attendu = preview.get('token', '')
            token_recu = (request.form.get('excel_preview_token') or '').strip()
            tmp_path = preview.get('tmp_path', '')
            mode = preview.get('mode', 'insert')
            if (not token_recu) or (not token_attendu) or (token_recu != token_attendu) or (not tmp_path) or (not os.path.exists(tmp_path)):
                _pop_preview_session(EXCEL_PREVIEW_SESSION_KEY)
                if (est_carte_interne() or est_navigation_unifiee()):
                    return refus_carte_interne('import-excel-confirmer', request.url,
                        'Confirmation invalide ou expirée. Préparez un nouvel aperçu avec votre fichier.')
                flash("Confirmation invalide ou expirée. Relancez un aperçu.", 'warning')
                return redirect(url_for('dashboard.import_excel', tab='excel'))
            try:
                result = imp.importer_excel(tmp_path, mode=mode, dry_run=False)
                result['success'] = True
            except sqlite3.OperationalError as e:
                logging.error(f"Erreur base de données import Excel : {e}")
                result = {
                    'success': False,
                    'erreur_global': "Erreur base de données lors de l'import.",
                    'traceback': '',
                }
            except Exception as e:
                logging.critical(f"Erreur inattendue import Excel : {e}", exc_info=True)
                result = {
                    'success': False,
                    'erreur_global': "Erreur inattendue lors de l'import.",
                    'traceback': '',
                }
            finally:
                _pop_preview_session(EXCEL_PREVIEW_SESSION_KEY)

            if not result.get('success') and (est_carte_interne() or est_navigation_unifiee()):
                return verification_carte_interne('import-excel-confirmer', request.url,
                    'L’import a pu modifier des données. Vérifiez le journal et les données concernées avant toute nouvelle saisie.',
                    url_for('parametres.journal_audit_page'), 'Consulter le journal')
            if result.get('success'):
                try:
                    id_import = enregistrer_rapport_import_generique(
                        'excel', '', result.get('stats', {}), result.get('erreurs', {}),
                        extra={cle: (result.get(cle) or {}) for cle in cles_details},
                    )
                    if est_navigation_unifiee():
                        return reponse_navigation('succes', destination=nav_url('dashboard.import_rapport', id_import=id_import, nav_conserver_retour=True))
                    return redirect(url_for('dashboard.import_rapport', id_import=id_import))
                except Exception:
                    if (est_carte_interne() or est_navigation_unifiee()):
                        logging.exception('Compte-rendu indisponible après import Excel')
                        return verification_carte_interne('import-excel-confirmer', request.url,
                            'L’import a été exécuté mais son compte-rendu n’a pas pu être confirmé. Vérifiez les données avant toute nouvelle saisie.',
                            url_for('parametres.journal_audit_page'), 'Consulter le journal')
                    raise
        else:
            fichier = request.files.get('fichier')
            mode = request.form.get('mode', 'insert')
            if fichier and fichier.filename.endswith('.xlsx'):
                _pop_preview_session(EXCEL_PREVIEW_SESSION_KEY)
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx')
                tmp_path = tmp.name
                tmp.close()
                try:
                    fichier.save(tmp_path)
                    plan = imp.importer_excel(tmp_path, mode=mode, dry_run=True)
                    if plan.get('aucune_feuille_reconnue'):

                        _cleanup_tmp_file(tmp_path)
                        result = {'success': False, 'erreur_global': plan.get('message_aucune_feuille', ''),
                                  'lien_paiements': 'flux' in (plan.get('feuilles_non_importees') or {})}
                    else:
                        token = uuid.uuid4().hex
                        session[EXCEL_PREVIEW_SESSION_KEY] = {
                            'token': token,
                            'tmp_path': tmp_path,
                            'mode': mode,
                        }
                        excel_preview = {
                            'token': token,
                            'mode': mode,
                            'stats': plan.get('stats', {}),
                            'erreurs': plan.get('erreurs', {}),
                            **{cle: (plan.get(cle) or {}) for cle in cles_details},
                        }
                except sqlite3.OperationalError as e:
                    _cleanup_tmp_file(tmp_path)
                    logging.error(f"Erreur base de données aperçu import Excel : {e}")
                    result = {
                        'success': False,
                        'erreur_global': "Erreur base de données lors de l'aperçu.",
                        'traceback': '',
                    }
                except Exception as e:
                    _cleanup_tmp_file(tmp_path)
                    logging.critical(f"Erreur inattendue aperçu import Excel : {e}", exc_info=True)
                    result = {
                        'success': False,
                        'erreur_global': "Erreur inattendue lors de l'aperçu.",
                        'traceback': '',
                    }
            else:
                result = {'success': False, 'erreur_global': 'Veuillez sélectionner un fichier .xlsx valide.'}
            if result and not result.get('success') and (est_carte_interne() or est_navigation_unifiee()):
                return refus_carte_interne('import-excel-apercu', request.url, result['erreur_global'])
    if excel_preview is not None:
        navigation = _apercu_navigation(EXCEL_PREVIEW_SESSION_KEY, excel_preview, 'excel')
        if navigation is not None:
            return navigation
    if request.method == 'GET':
        excel_preview = _lire_apercu_navigation(EXCEL_PREVIEW_SESSION_KEY)
    societes = get_societes()
    biens    = get_biens()
    return render_template('import.html', result=result,
                           societes=societes, biens=biens, tab=tab,
                           qif_preview=_lire_apercu_navigation(QIF_PREVIEW_SESSION_KEY), excel_preview=excel_preview,
                           acemoney_preview=_lire_apercu_navigation(ACEMONEY_PREVIEW_SESSION_KEY),
                               fiche_mode='edition', fiche_contexte=contexte_global('Importer des données', portee='Import global — les rattachements viennent du fichier et des choix validés'))

@bp.route('/import/qif', methods=['POST'])
def import_qif():
    """Documentation retirée de la version publique."""
    from services.qif_import import import_qif_file, nom_compte_depuis_fichier

    action = (request.form.get('qif_action') or 'preview').strip().lower()
    if action == 'confirm':
        preview = session.get(QIF_PREVIEW_SESSION_KEY) or {}
        token_attendu = preview.get("token", "")
        token_recu = (request.form.get('qif_preview_token') or '').strip()
        tmp_path = preview.get("tmp_path", "")
        if (not token_recu) or (not token_attendu) or (token_recu != token_attendu) or (not tmp_path):
            _pop_qif_preview_session()
            if (est_carte_interne() or est_navigation_unifiee()):
                return refus_carte_interne('import-qif-confirmer', request.url,
                    'Confirmation QIF invalide ou expirée. Préparez un nouvel aperçu avec votre fichier.')
            flash("Confirmation QIF invalide ou expiree. Relancez un apercu.", 'warning')
            return redirect(url_for('dashboard.import_excel', tab='qif'))
        try:
            result = import_qif_file(
                tmp_path,
                execute=True,
                create_backup=not current_app.config.get('TESTING'),

                nom_compte_defaut=preview.get("nom_compte_defaut", ""),
            )
            phrases_rappro = []
            for id_societe in result.get("affected_societes", []):
                conn = get_db()
                try:
                    from db.operations import phrases_rapprochement_a_verifier
                    phrases_rappro += phrases_rapprochement_a_verifier(
                        tenter_rapprochement_auto(conn, id_societe=id_societe))
                    conn.commit()
                finally:
                    conn.close()

            plan = result.get("plan", {})
            msg = (
                f"{result.get('inserted_count', 0)} ligne(s) QIF importee(s). "
                f"{plan.get('total_duplicates', 0)} doublon(s) ignore(s)."
            )
            if plan.get("total_to_verify", 0):
                msg += f" {plan.get('total_to_verify', 0)} ligne(s) restent a verifier."
            if result.get("unmapped_or_before_active_date", 0):
                msg += (
                    f" {result.get('unmapped_or_before_active_date', 0)} ligne(s) hors scope "
                    "ou compte non reconnu."
                )
            flash(msg, 'success')

            for phrase in phrases_rappro:
                flash(phrase, 'warning')

            for alerte in result.get("alertes_fichier", []):
                flash(alerte, 'warning')

            for alerte in result.get("alertes_comptes_non_mappes", []):
                flash(alerte, 'warning')
        except sqlite3.OperationalError as e:
            logging.error(f"Erreur base de donnees import QIF : {e}")
            if (est_carte_interne() or est_navigation_unifiee()):
                return verification_carte_interne('import-qif-confirmer', request.url,
                    'L’import QIF a pu modifier des données. Vérifiez les relevés avant toute nouvelle saisie.',
                    url_for('rapprochement.rapprochement'), 'Consulter les relevés')
            flash("Erreur base de donnees lors de l'import QIF.", 'danger')
        except Exception as e:
            logging.critical(f"Erreur inattendue import QIF : {e}", exc_info=True)
            if (est_carte_interne() or est_navigation_unifiee()):
                return verification_carte_interne('import-qif-confirmer', request.url,
                    'L’import QIF a pu modifier des données. Vérifiez les relevés avant toute nouvelle saisie.',
                    url_for('rapprochement.rapprochement'), 'Consulter les relevés')
            flash("Erreur inattendue lors de l'import QIF.", 'danger')
        finally:
            _cleanup_tmp_file(tmp_path)
            session.pop(QIF_PREVIEW_SESSION_KEY, None)
        if est_navigation_unifiee():
            return reponse_navigation('succes', destination=nav_url('dashboard.import_excel', tab='qif', nav_conserver_retour=True))
        return redirect(url_for('dashboard.import_excel', tab='qif'))

    fichier = request.files.get('fichier')
    if not fichier or not fichier.filename:
        if (est_carte_interne() or est_navigation_unifiee()):
            return refus_carte_interne('import-qif-apercu', request.url, 'Aucun fichier fourni.')
        flash('Aucun fichier fourni.', 'warning')
        return redirect(url_for('dashboard.import_excel', tab='qif'))
    if not fichier.filename.lower().endswith('.qif'):
        if (est_carte_interne() or est_navigation_unifiee()):
            return refus_carte_interne('import-qif-apercu', request.url, 'Veuillez sélectionner un fichier .qif valide.')
        flash('Veuillez selectionner un fichier .qif valide.', 'warning')
        return redirect(url_for('dashboard.import_excel', tab='qif'))

    _pop_qif_preview_session()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.qif')
    tmp_path = tmp.name
    tmp.close()
    try:
        fichier.save(tmp_path)

        nom_compte_defaut = nom_compte_depuis_fichier(fichier.filename)
        result = import_qif_file(
            tmp_path,
            execute=False,
            create_backup=False,
            nom_compte_defaut=nom_compte_defaut,
        )
        token = uuid.uuid4().hex
        session[QIF_PREVIEW_SESSION_KEY] = {
            "token": token,
            "tmp_path": tmp_path,
            "nom_compte_defaut": nom_compte_defaut,
        }
        societes = get_societes()
        biens = get_biens()
        qif_preview = {
            "token": token,
            "plan": result.get("plan", {}),
            "accounts": result.get("accounts", []),
            "total_transactions": result.get("total_transactions", 0),
            "doublons_exacts": result.get("doublons_exacts", 0),
            "unmapped_or_before_active_date": result.get("unmapped_or_before_active_date", 0),

            "comptes_non_mappes": result.get("comptes_non_mappes", {}),
            "alertes_comptes_non_mappes": result.get("alertes_comptes_non_mappes", []),
            "alertes_fichier": result.get("alertes_fichier", []),
        }
        qif_preview["motifs_ignorance"] = _motifs_ignorance_qif(
            qif_preview["plan"],
            qif_preview["unmapped_or_before_active_date"],
        )
        navigation = _apercu_navigation(QIF_PREVIEW_SESSION_KEY, qif_preview, 'qif')
        if navigation is not None:
            return navigation
        return render_template(
            'import.html',
            result=None,
            societes=societes,
            biens=biens,
            tab='qif',
            qif_preview=qif_preview,
            excel_preview=None,
            acemoney_preview=None,
            fiche_mode='edition', fiche_contexte=contexte_global('Importer un fichier QIF', portee='Comptes du fichier — correspondances société validées avant écriture'))
    except sqlite3.OperationalError as e:
        _cleanup_qif_preview_file(tmp_path)
        logging.error(f"Erreur base de donnees import QIF : {e}")
        if (est_carte_interne() or est_navigation_unifiee()):
            return refus_carte_interne('import-qif-apercu', request.url, 'L’aperçu QIF n’a pas pu être préparé. Aucun import n’a été exécuté.')
        flash("Erreur base de donnees lors de l'apercu QIF.", 'danger')
    except Exception as e:
        _cleanup_qif_preview_file(tmp_path)
        logging.critical(f"Erreur inattendue import QIF : {e}", exc_info=True)
        if (est_carte_interne() or est_navigation_unifiee()):
            return refus_carte_interne('import-qif-apercu', request.url, 'L’aperçu QIF n’a pas pu être préparé. Aucun import n’a été exécuté.')
        flash("Erreur inattendue lors de l'apercu QIF.", 'danger')
    return redirect(url_for('dashboard.import_excel', tab='qif'))

MAPPING_CATEGORIES_ACEMONEY = [
    (['travaux', 'entretien', 'reparation', 'réparation', 'renovation', 'rénovation'],
     'Travaux / Entretien'),
    (['assurance'],                                  'Assurance'),

    (['taxe fonciere', 'taxe foncière', 'foncier'], 'Taxe foncière'),
    (['syndic', 'copro', 'charges copropr'], 'Charges de copropriété'),
    (['frais bancaire', 'agios', 'commission', 'cotisation carte'], 'Frais bancaires'),
    (['honoraire', 'comptable', 'avocat', 'notaire', 'juriste'],
     'Honoraires (comptable / avocat)'),
    (['gestion locative', 'frais de gestion'],       'Frais de gestion'),

    (['emprunt', 'credit immo', 'crédit immo'], 'Autre'),
    (['interet', 'intérêt'], "Intérêts d'emprunt"),
    (['remboursement dg', 'restitution dg', 'depot de garantie retour'],
     'Remboursement DG'),
]
MOTS_CLES_REVENUS_ACEMONEY = {
    'loyer', 'dg', 'depot de garantie', 'dépôt de garantie',
    'apl', 'allocation logement', 'aide au logement',
    'remboursement assurance', 'indemnite', 'indemnité',
}

def _socle_unique_acemoney(conn, id_societe, date_op):
    """Documentation retirée de la version publique."""
    comptes = conn.execute(
        """SELECT id_compte FROM comptes_bancaires
           WHERE id_societe = ? AND COALESCE(actif, 1) = 1
             AND COALESCE(archive, 0) = 0
           ORDER BY id_compte""",
        (id_societe,),
    ).fetchall()
    exercices = conn.execute(
        """SELECT id_exercice FROM exercices_comptables
           WHERE id_societe = ? AND COALESCE(archive, 0) = 0
             AND date_debut <= ? AND date_fin >= ?
           ORDER BY date_debut, id_exercice""",
        (id_societe, date_op, date_op),
    ).fetchall()
    id_compte = comptes[0]['id_compte'] if len(comptes) == 1 else ''
    id_exercice = exercices[0]['id_exercice'] if len(exercices) == 1 else ''
    return id_compte, id_exercice

def _normaliser_date_acemoney(val):
    from datetime import datetime as _dt
    val = (val or '').strip()
    for fmt in ('%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%d.%m.%Y'):
        try:
            return _dt.strptime(val, fmt).strftime('%Y-%m-%d')
        except ValueError:
            continue
    return val

def _lire_montant_acemoney(brut, libelle):
    """Documentation retirée de la version publique."""
    if not brut:
        return 0.0
    texte = texte_montant_saisi_ou_none(brut)
    if texte is None:
        from helpers import avec_raison
        raise RefusMetier(avec_raison(f"Montant illisible dans la colonne « {libelle} » : « {brut} » n'est pas un nombre ; "
                          "corrigez-le dans le fichier, puis recommencez.", brut))
    return float(texte)

def _mapper_categorie_acemoney(cat_acemoney, mapping_manuel=None):
    """Documentation retirée de la version publique."""
    c = (cat_acemoney or '').lower().strip()
    if mapping_manuel and c in mapping_manuel:
        return mapping_manuel[c]
    return _categorie_par_mots_cles_acemoney(c) or 'Autre'

def _categorie_par_mots_cles_acemoney(c):
    """Documentation retirée de la version publique."""
    for mots_cles, cat_app in MAPPING_CATEGORIES_ACEMONEY:
        if any(mk in c for mk in mots_cles):
            return cat_app
    return None

def _est_revenu_acemoney(cat_acemoney):
    c = (cat_acemoney or '').lower().strip()
    return any(k in c for k in MOTS_CLES_REVENUS_ACEMONEY)

def _decoder_csv_acemoney(raw_bytes):
    """Documentation retirée de la version publique."""
    for enc in ('utf-8-sig', 'utf-8', 'latin-1', 'cp1252'):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode('latin-1', errors='replace')

def _analyser_lignes_acemoney(content, id_societe, mapping_manuel=None):
    """Documentation retirée de la version publique."""
    import csv as _csv
    import io as _io
    import hashlib as _hl

    reader = _csv.DictReader(_io.StringIO(content), delimiter=',')
    lignes = []
    categories_non_reconnues = {}

    for i, row in enumerate(reader):
        numero = i + 2
        try:
            date_brut = (row.get('Date') or row.get('date') or '').strip()
            if not date_brut:
                lignes.append({'numero': numero, 'statut': 'ignoree_sans_date'})
                continue
            date_op = _normaliser_date_acemoney(date_brut)

            categorie = (row.get('Catégorie') or row.get('Categorie')
                         or row.get('Category') or '').strip()

            if 'virement' in categorie.lower():
                lignes.append({'numero': numero, 'statut': 'ignoree_virement'})
                continue

            tiers       = (row.get('Tiers') or '').strip()
            commentaire = (row.get('Commentaire') or '').strip()
            if commentaire and tiers and tiers not in commentaire:
                libelle = f"{tiers} — {commentaire}"
            else:
                libelle = commentaire or tiers or '(sans libellé)'

            retrait_str = (row.get('Retrait') or row.get('Débit')
                           or row.get('Debit') or '').strip()
            depot_str   = (row.get('Dépôt') or row.get('Depot')
                           or row.get('Crédit') or row.get('Credit') or '').strip()

            retrait = _lire_montant_acemoney(retrait_str, 'Retrait')
            depot   = _lire_montant_acemoney(depot_str, 'Dépôt')
            retrait_centimes = euros_to_cents(retrait)
            depot_centimes = euros_to_cents(depot)

            if not retrait_centimes and not depot_centimes:
                lignes.append({'numero': numero, 'statut': 'ignoree_sans_montant'})
                continue

            montant = depot_centimes - retrait_centimes
            total_str = (row.get('Total') or row.get('Solde') or '').strip()
            cle_hash  = f"{id_societe}|{date_op}|{tiers}|{round(montant, 2)}|{total_str}"
            hash_hex  = _hl.sha1(cle_hash.encode('utf-8')).hexdigest()[:12].upper()
            id_ligne  = f"ACM-{hash_hex}"

            categorie_reconnue = True
            cat_app = None
            if retrait_centimes > 0 and not _est_revenu_acemoney(categorie):
                c_norm = categorie.lower().strip()

                regle_cat = _categorie_par_mots_cles_acemoney(c_norm)
                reconnue_par_mots_cles = regle_cat is not None and regle_cat != 'Autre'
                if c_norm and not reconnue_par_mots_cles:
                    categorie_reconnue = False
                    entry = categories_non_reconnues.setdefault(
                        categorie or '(catégorie vide)', {'nb': 0, 'montant_centimes': 0}
                    )
                    entry['nb'] += 1
                    entry['montant_centimes'] += retrait_centimes
                cat_app = _mapper_categorie_acemoney(categorie, mapping_manuel)

            lignes.append({
                'numero': numero,
                'statut': 'a_importer',
                'date_op': date_op,
                'categorie': categorie,
                'categorie_reconnue': categorie_reconnue,
                'categorie_app': cat_app,
                'tiers': tiers,
                'libelle': libelle,
                'retrait_centimes': retrait_centimes,
                'depot_centimes': depot_centimes,
                'montant': montant,
                'id_ligne': id_ligne,
                'hash_hex': hash_hex,
            })
        except Exception as e:
            logging.warning(f"Erreur analyse apercu AceMoney ligne {numero} : {e}")

            lignes.append({'numero': numero, 'statut': 'erreur', 'message': message_pour_utilisateur(e)})

    return {'lignes': lignes, 'categories_non_reconnues': categories_non_reconnues}

@bp.route('/import/acemoney', methods=['POST'])
def import_acemoney():
    """Documentation retirée de la version publique."""
    if not ACEMONEY_OUVERT:
        _pop_preview_session(ACEMONEY_PREVIEW_SESSION_KEY)
        if (est_carte_interne() or est_navigation_unifiee()):
            return refus_carte_interne('import-acemoney-apercu', request.url, MESSAGE_ACEMONEY_FERME)
        flash(MESSAGE_ACEMONEY_FERME, 'warning')
        return redirect(url_for('dashboard.import_excel'))

    action = (request.form.get('acemoney_action') or 'preview').strip().lower()

    if action == 'confirm':
        preview = session.get(ACEMONEY_PREVIEW_SESSION_KEY) or {}
        token_attendu = preview.get('token', '')
        token_recu = (request.form.get('acemoney_preview_token') or '').strip()
        tmp_path = preview.get('tmp_path', '')
        id_societe = preview.get('id_societe', '')
        id_bien = preview.get('id_bien') or None
        if (not token_recu) or (not token_attendu) or (token_recu != token_attendu) or (not tmp_path) or (not os.path.exists(tmp_path)):
            _pop_preview_session(ACEMONEY_PREVIEW_SESSION_KEY)
            if (est_carte_interne() or est_navigation_unifiee()):
                return refus_carte_interne('import-acemoney-confirmer', request.url, 'Confirmation invalide ou expirée. Préparez un nouvel aperçu avec votre fichier.')
            flash("Confirmation invalide ou expiree. Relancez un apercu.", 'warning')
            return redirect(url_for('dashboard.import_excel', tab='acemoney'))

        mapping_manuel = {}
        for cle, valeur in request.form.items():
            if cle.startswith('reclassement__') and (valeur or '').strip():
                cat_source = cle[len('reclassement__'):]
                mapping_manuel[cat_source.lower().strip()] = valeur.strip()

        with open(tmp_path, 'rb') as f:
            content = _decoder_csv_acemoney(f.read())
        _pop_preview_session(ACEMONEY_PREVIEW_SESSION_KEY)

        analyse = _analyser_lignes_acemoney(content, id_societe, mapping_manuel)
        n_releve, n_depenses, n_ignores = 0, 0, 0
        n_a_classer = 0
        phrases_rappro = []
        depenses_a_classer = []
        lignes_a_classer = []
        erreurs = []
        resultat_incertain = False
        reclassements_appliques = []

        from database import get_db_context
        try:
            with get_db_context(commit=True) as conn:
                for ligne in analyse['lignes']:
                    statut = ligne['statut']
                    if statut != 'a_importer':
                        if statut == 'erreur':
                            erreurs.append(f"Ligne {ligne['numero']} : {ligne.get('message', 'erreur inattendue')}")
                        else:
                            n_ignores += 1
                        continue
                    try:
                        ref_bk = ligne['tiers'][:25] if ligne['tiers'] else ligne['id_ligne']

                        id_compte, id_exercice = _socle_unique_acemoney(
                            conn, id_societe, ligne['date_op'])
                        cur = conn.execute("""INSERT OR IGNORE INTO releve_bancaire
                                        (id_ligne, date_operation, libelle, montant,
                                         reference_banque, statut, id_societe,
                                         sens, id_compte, id_exercice)
                                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                                     (ligne['id_ligne'], ligne['date_op'], ligne['libelle'][:255],
                                      ligne['montant'], ref_bk, 'Non rapproché', id_societe,
                                      'debit' if ligne['montant'] < 0 else 'credit',
                                      id_compte, id_exercice))
                        if cur.rowcount == 0:
                            n_ignores += 1
                            continue
                        n_releve += 1

                        if ligne['retrait_centimes'] > 0 and not _est_revenu_acemoney(ligne['categorie']):
                            cat_app = _mapper_categorie_acemoney(ligne['categorie'], mapping_manuel)
                            if not ligne['categorie_reconnue'] and ligne['categorie'].lower().strip() in mapping_manuel:
                                reclassements_appliques.append({
                                    'categorie_source': ligne['categorie'],
                                    'categorie_cible': cat_app,
                                })
                            id_dep = f"DEP-{ligne['hash_hex']}"
                            if cat_app == 'Autre':

                                depenses_a_classer.append((
                                    id_dep, ligne['date_op'], ligne['retrait_centimes'],
                                    ligne['libelle'][:255], cat_app, ligne['categorie'],
                                    ligne['tiers'], id_societe, id_bien,
                                    f"A classer (import AceMoney, ligne bancaire {ligne['id_ligne']})"))
                                lignes_a_classer.append(ligne['id_ligne'])
                                continue
                            conn.execute("""INSERT OR IGNORE INTO depenses
                                            (id_depense, date_depense, montant, libelle,
                                             categorie, sous_categorie, fournisseur,
                                             id_societe, id_bien, rapproche, id_ligne_bancaire)
                                            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                                         (id_dep, ligne['date_op'], ligne['retrait_centimes'], ligne['libelle'][:255],
                                          cat_app, ligne['categorie'], ligne['tiers'],
                                          id_societe, id_bien, 1, ligne['id_ligne']))
                            conn.execute("""UPDATE releve_bancaire
                                            SET statut='Rapproché', id_transaction=?
                                            WHERE id_ligne=?""",
                                         (id_dep, ligne['id_ligne']))
                            n_depenses += 1
                    except sqlite3.IntegrityError as e:
                        resultat_incertain = True
                        logging.warning(f"Contrainte violee import ligne {ligne['numero']} : {e}")
                        erreurs.append(f"Ligne {ligne['numero']} : doublon ou contrainte de donnees")
                    except sqlite3.OperationalError as e:
                        resultat_incertain = True
                        logging.error(f"Erreur base de donnees import ligne {ligne['numero']} : {e}")
                        erreurs.append(f"Ligne {ligne['numero']} : erreur technique base de donnees")
                    except Exception as e:
                        resultat_incertain = True
                        logging.critical(f"Erreur inattendue import ligne {ligne['numero']} : {e}", exc_info=True)
                        erreurs.append(f"Ligne {ligne['numero']} : erreur inattendue")

                from db.operations import phrases_rapprochement_a_verifier
                phrases_rappro = phrases_rapprochement_a_verifier(tenter_rapprochement_auto(
                    conn, id_societe=id_societe, lignes_exclues=lignes_a_classer))

                for valeurs_dep in depenses_a_classer:
                    try:
                        cur_dep = conn.execute("""INSERT OR IGNORE INTO depenses
                                        (id_depense, date_depense, montant, libelle,
                                         categorie, sous_categorie, fournisseur,
                                         id_societe, id_bien, rapproche, id_ligne_bancaire,
                                         notes)
                                        VALUES (?,?,?,?,?,?,?,?,?,0,'',?)""", valeurs_dep)
                        if cur_dep.rowcount:
                            n_a_classer += 1
                    except sqlite3.Error as e:
                        resultat_incertain = True
                        logging.error(f"Erreur base de donnees depense a classer {valeurs_dep[0]} : {e}")
                        erreurs.append(f"Depense {valeurs_dep[0]} : erreur technique base de donnees")

            stats = {
                'releve': n_releve, 'depenses': n_depenses, 'ignores': n_ignores,
            }
            id_import = enregistrer_rapport_import_generique(
                'acemoney', id_societe, stats, erreurs,
                extra={'reclassements': reclassements_appliques, 'depenses_a_classer': n_a_classer},
                nb_doublons=n_ignores,
            )

            if resultat_incertain and (est_carte_interne() or est_navigation_unifiee()):
                return verification_carte_interne('import-acemoney-confirmer', request.url,
                    'Une partie de l’import nécessite une vérification. Consultez le compte-rendu avant toute nouvelle saisie.',
                    url_for('dashboard.import_rapport', id_import=id_import))

            if n_releve == 0 and n_ignores > 0 and not erreurs:
                msg = f'Aucune nouvelle ligne — {n_ignores} déjà présente(s) en base (import sans doublon).'
                flash(msg, 'info')
            else:
                msg = (f'{n_releve} nouvelle(s) ligne(s) importée(s) depuis AceMoney '
                       f'({n_depenses} dépense(s) créée(s) automatiquement).')
                if n_a_classer:
                    msg += (f' {n_a_classer} dépense(s) en catégorie « Autre » à classer '
                            '(non rapprochée(s), non déduite(s) tant qu’elles ne sont pas classées).')
                if n_ignores:
                    msg += f' {n_ignores} ligne(s) déjà en base ou ignorée(s) (doublons / virements).'
                if erreurs:
                    msg += f' Attention : {len(erreurs)} erreur(s).'
                msg += ' Voir le compte-rendu complet.'
                flash(msg, 'success' if not erreurs else 'warning')

            for phrase in phrases_rappro:
                flash(phrase, 'warning')
            if est_navigation_unifiee():
                return reponse_navigation('succes', destination=nav_url('dashboard.import_rapport', id_import=id_import, nav_conserver_retour=True))
            return redirect(url_for('dashboard.import_rapport', id_import=id_import))
        except Exception:
            if (est_carte_interne() or est_navigation_unifiee()):
                logging.exception("Résultat à vérifier après confirmation AceMoney")
                return verification_carte_interne(
                    'import-acemoney-confirmer', request.url,
                    "L’import a pu modifier les relevés et dépenses. Vérifiez les données de la société avant toute nouvelle saisie.",
                    url_for('dashboard.aujourdhui', id_societe=id_societe), 'Consulter la société')
            raise

    fichier    = request.files.get('fichier')
    id_societe = request.form.get('id_societe', '').strip()
    id_bien    = request.form.get('id_bien', '').strip() or None

    if not fichier or not fichier.filename:
        if (est_carte_interne() or est_navigation_unifiee()):
            return refus_carte_interne('import-acemoney-apercu', request.url, 'Aucun fichier fourni.')
        flash('Aucun fichier fourni.', 'warning')
        return redirect(url_for('dashboard.import_excel'))
    if not id_societe:
        if (est_carte_interne() or est_navigation_unifiee()):
            return refus_carte_interne('import-acemoney-apercu', request.url, 'Veuillez sélectionner la société.')
        flash('Veuillez sélectionner la société.', 'warning')
        return redirect(url_for('dashboard.import_excel'))

    societe_validee = fetchone('SELECT id_societe FROM societes WHERE id_societe=?', (id_societe,))
    bien_valide = not id_bien or fetchone('SELECT id_bien FROM biens WHERE id_bien=? AND id_societe=?', (id_bien, id_societe))
    if not societe_validee or not bien_valide:
        if est_navigation_unifiee():
            return reponse_navigation('refus', messages=['Choisissez une société existante et un bien de cette société.'])
        flash('Société ou rattachement du bien invalide.', 'warning')
        return redirect(url_for('dashboard.import_excel', tab='acemoney'))

    _pop_preview_session(ACEMONEY_PREVIEW_SESSION_KEY)
    raw_bytes = fichier.read()
    content = _decoder_csv_acemoney(raw_bytes)

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.csv')
    tmp_path = tmp.name
    tmp.close()
    try:
        with open(tmp_path, 'wb') as f:
            f.write(raw_bytes)

        analyse = _analyser_lignes_acemoney(content, id_societe)
        lignes = analyse['lignes']
        n_a_importer = sum(1 for l in lignes if l['statut'] == 'a_importer')
        n_recettes = sum(1 for l in lignes if l['statut'] == 'a_importer' and l['depot_centimes'] > 0)
        n_depenses_prevues = sum(1 for l in lignes if l['statut'] == 'a_importer' and l['retrait_centimes'] > 0)
        n_virements = sum(1 for l in lignes if l['statut'] == 'ignoree_virement')
        n_sans_date = sum(1 for l in lignes if l['statut'] == 'ignoree_sans_date')
        n_sans_montant = sum(1 for l in lignes if l['statut'] == 'ignoree_sans_montant')
        n_erreurs = sum(1 for l in lignes if l['statut'] == 'erreur')

        token = uuid.uuid4().hex
        session[ACEMONEY_PREVIEW_SESSION_KEY] = {
            'token': token,
            'tmp_path': tmp_path,
            'id_societe': id_societe,
            'id_bien': id_bien,
        }
        acemoney_preview = {
            'token': token,
            'id_societe': id_societe,
            'total_lignes': len(lignes),
            'n_a_importer': n_a_importer,
            'n_recettes': n_recettes,
            'n_depenses': n_depenses_prevues,
            'n_virements_ignores': n_virements,
            'n_sans_date': n_sans_date,
            'n_sans_montant': n_sans_montant,
            'n_erreurs': n_erreurs,
            'categories_non_reconnues': [
                {'categorie': cat, 'nb': info['nb'], 'montant_centimes': info['montant_centimes']}
                for cat, info in sorted(analyse['categories_non_reconnues'].items())
            ],
            'categories_disponibles': CATEGORIES_DEPENSES,
        }
        societes = get_societes()
        biens    = get_biens()
        navigation = _apercu_navigation(ACEMONEY_PREVIEW_SESSION_KEY, acemoney_preview, 'acemoney')
        if navigation is not None:
            return navigation
        return render_template('import.html', result=None,
                               societes=societes, biens=biens, tab='acemoney',
                               qif_preview=None, excel_preview=None,
                               acemoney_preview=acemoney_preview,
                                   fiche_mode='edition', fiche_contexte=contexte_global('Importer un fichier AceMoney', portee='Société choisie dans l’import — aucun rattachement déduit de l’arbre'))
    except Exception as e:
        _cleanup_tmp_file(tmp_path)
        logging.critical(f"Erreur inattendue apercu import AceMoney : {e}", exc_info=True)
        if (est_carte_interne() or est_navigation_unifiee()):
            return refus_carte_interne('import-acemoney-apercu', request.url, 'L’aperçu AceMoney n’a pas pu être préparé. Aucun import n’a été exécuté.')
        flash("Erreur inattendue lors de l'apercu AceMoney.", 'danger')
        return redirect(url_for('dashboard.import_excel', tab='acemoney'))

@bp.route('/import/template')
def import_template():
    """Documentation retirée de la version publique."""
    import importer as imp
    buf = imp.generer_template_excel()
    return send_file(
        buf,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='Template_Import_GestionLocative.xlsx'
    )

@bp.route('/import/template-csv-bancaire')
def import_template_csv_bancaire():
    """Documentation retirée de la version publique."""
    import csv as _csv

    buf = io.StringIO()
    writer = _csv.writer(buf, delimiter=',')
    writer.writerow(['Date', 'Catégorie', 'Tiers', 'Commentaire', 'Retrait', 'Dépôt', 'Total'])
    writer.writerow(['15/01/2026', 'Loyer', 'Martin Jean', 'Loyer janvier 2026', '', '950,00', '12500,00'])
    writer.writerow(['18/01/2026', 'Travaux / Entretien', 'Plombier Durand', 'Réparation fuite', '180,50', '', '12319,50'])

    contenu = buf.getvalue().encode('utf-8-sig')
    return send_file(
        io.BytesIO(contenu),
        mimetype='text/csv',
        as_attachment=True,
        download_name='Modele_Import_CSV_Bancaire.csv',
    )

@bp.route('/echeances')
def echeances():
    """Documentation retirée de la version publique."""
    id_societe = request.args.get('id_societe') or request.args.get('societe') or ''
    params = {}
    if id_societe:
        params['id_societe'] = id_societe
    return redirect(url_for('dashboard.a_traiter', **params), code=302)

@bp.route('/recherche')
def recherche():
    q = request.args.get('q', '').strip()
    if not q:
        return render_template('recherche.html', q='', resultats=None,
            fiche_mode='lecture', fiche_contexte=contexte_global('Recherche dans le patrimoine'))
    resultats = _hydrater_urls_recherche(recherche_globale(q, limite_par_type=20))

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify(_suggestions_json_recherche(resultats))
    return render_template('recherche.html', q=q, resultats=resultats,
        fiche_mode='lecture', fiche_contexte=contexte_global('Recherche dans le patrimoine'))

@bp.route('/tresorerie')
def tresorerie():
    nb_futur = safe_int(request.args.get('nb_futur'), 12)
    nb_passe = safe_int(request.args.get('nb_passe'), 6)
    nb_futur = max(3, min(nb_futur, 24))
    nb_passe = max(1, min(nb_passe, 12))
    mois_data = get_tresorerie_previsionnelle(nb_futur, nb_passe)
    return render_template('tresorerie.html',
                           mois_data=mois_data,
                           nb_futur=nb_futur,
                           nb_passe=nb_passe,
                               fiche_mode='lecture', fiche_contexte=contexte_global('Trésorerie prévisionnelle', periode=str(nb_passe) + ' derniers mois (mois en cours compris) · ' + str(nb_futur) + ' mois à venir'))

@bp.route('/export')
def export_page():
    """Documentation retirée de la version publique."""
    societes = get_societes()
    biens = get_biens()
    locataires = get_locataires()
    baux = fetchall("""
        SELECT b.id_bail, b.id_locataire, b.version, b.statut, b.type_bail,
               b.date_signature, l.identite_complete, bi.adresse_complete
        FROM baux b
        LEFT JOIN locataires l ON b.id_locataire = l.id_locataire
        LEFT JOIN biens bi ON l.id_bien_affecte = bi.id_bien
        ORDER BY b.date_signature DESC
    """)
    return render_template('export.html',
                           societes=societes,
                           biens=biens,
                           locataires=locataires,
                           baux=baux,
                               fiche_mode='lecture', fiche_contexte=contexte_global('Exporter des données', portee='Export global ou sélection explicite dans les critères ci-dessous'))

@bp.route('/export/excel')
def export_excel():
    """Documentation retirée de la version publique."""
    import io
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        from flask import send_file
    except ImportError:
        flash('openpyxl non installé. Lancez : pip install openpyxl', 'danger')
        return redirect(url_for('dashboard.index'))

    filtre_societe    = request.args.get('id_societe', '').strip()
    filtre_bien       = request.args.get('id_bien', '').strip()
    filtre_locataire  = request.args.get('id_locataire', '').strip()
    filtre_bail       = request.args.get('id_bail', '').strip()
    filtre_date_debut = request.args.get('date_debut', '').strip()
    filtre_date_fin   = request.args.get('date_fin', '').strip()

    from db.exports import resoudre_perimetre_export
    try:
        perimetre = resoudre_perimetre_export({
            'id_societe': filtre_societe, 'id_bien': filtre_bien,
            'id_locataire': filtre_locataire, 'id_bail': filtre_bail})
    except ValueError as exc:

        abort(400, description=message_pour_utilisateur(exc))
    filtre_societe = perimetre.get('id_societe') or ''
    filtre_bien = perimetre.get('id_bien') or ''
    filtre_locataire = perimetre.get('id_locataire') or ''

    wb = Workbook()

    HEADER_FILL  = PatternFill('solid', start_color='1A2035')
    HEADER_FONT  = Font(bold=True, color='FFFFFF', name='Arial', size=9)
    TITLE_FONT   = Font(bold=True, name='Arial', size=11, color='1A2035')
    CELL_FONT    = Font(name='Arial', size=9)
    BORDER_SIDE  = Side(style='thin', color='DDDDDD')
    THIN_BORDER  = Border(bottom=BORDER_SIDE)
    EVEN_FILL    = PatternFill('solid', start_color='F8F9FA')
    CENTER       = Alignment(horizontal='center', vertical='center')
    LEFT         = Alignment(horizontal='left',   vertical='center', wrap_text=True)
    RIGHT        = Alignment(horizontal='right',  vertical='center')

    def style_header(ws, headers, col_widths=None):

        merges_to_remove = [m for m in ws.merged_cells.ranges if m.min_row == 1]
        for m in merges_to_remove:
            ws.unmerge_cells(str(m))
        ws.row_dimensions[1].height = 20
        for c, h in enumerate(headers, 1):
            cell = ws.cell(1, c, h)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = CENTER
            cell.border = THIN_BORDER
        if col_widths:
            for c, w in enumerate(col_widths, 1):
                ws.column_dimensions[get_column_letter(c)].width = w

    def style_row(ws, row, even):
        for cell in ws[row]:
            cell.font = CELL_FONT
            cell.alignment = LEFT
            if even:
                cell.fill = EVEN_FILL

    ws = wb.active
    ws.title = 'Locataires'
    headers = ['ID', 'Identité', 'Co-titulaire', 'Bien', 'Email', 'Téléphone',
               'Entrée bail', 'Expiration bail', 'Loyer HC (€)', 'Charges (€)',
               'Total mensuel (€)', 'Dépôt garantie (€)', 'Statut', 'Notes']
    widths  = [14, 28, 26, 32, 26, 14, 12, 12, 12, 10, 14, 14, 12, 30]
    style_header(ws, headers, widths)
    locataires = get_export_locataires_filtre(filtre_societe or None, filtre_bien or None, filtre_locataire or None)
    for i, l in enumerate(locataires, 2):

        loyer = cents_to_euros(l['loyer_hc_indexe'] or l['loyer_hc_bail'] or 0)
        charges = cents_to_euros(l['charges_bail'] or 0)
        total = loyer + charges
        ws.append([
            l['id_locataire'], l['identite_complete'],
            l.get('co_titulaire_nom') or '',
            l['adresse_complete'] or '',
            l['email_contact'] or '', l['telephone'] or '',
            l['date_entree_bail'] or '', l['date_expiration_bail'] or '',
            loyer, charges, total,
            cents_to_euros(l['depot_garantie'] or 0), l['statut_locataire'] or '',
            l['notes'] or '',
        ])
        style_row(ws, i, i % 2 == 0)
    ws.freeze_panes = 'A2'

    ws2 = wb.create_sheet('Flux financiers')

    headers2 = ['ID Transaction', 'Mois', 'Locataire', 'Bien',
                 'Loyer HC appelé (€)', 'Charges appelées (€)', 'Total appelé (€)',
                 'Total encaissé (€)', 'Solde comptable (chaîné) (€)', 'Statut paiement',
                 'Date encaissement', 'Rapproché', 'Remise accordée']
    widths2  = [22, 10, 26, 32, 14, 14, 14, 14, 16, 16, 14, 10, 14]
    style_header(ws2, headers2, widths2)
    flux_rows = get_export_flux_filtre(filtre_societe or None, filtre_bien or None, filtre_locataire or None, filtre_bail or None, filtre_date_debut or None, filtre_date_fin or None)
    for i, f in enumerate(flux_rows, 2):

        ws2.append([
            f['id_transaction'], f['mois_facturation'],
            f['identite_complete'] or '', f['adresse_complete'] or '',
            cents_to_euros(f['loyer_hc_appele'] or 0),
            cents_to_euros(f['charges_appelees'] or 0),
            cents_to_euros(appel_affiche_flux(f)),
            cents_to_euros(f['total_encaisse_reel'] or 0),
            cents_to_euros(f['solde_comptable'] or 0),
            statut_affiche_flux(f) or '', f['date_encaissement'] or '',
            'Oui' if f['rapproche'] else 'Non',
            cents_to_euros(remise_flux(f)),
        ])
        style_row(ws2, i, i % 2 == 0)
    ws2.freeze_panes = 'A2'

    ws3 = wb.create_sheet('Biens')
    headers3 = ['ID Bien', 'Société', 'Adresse', 'Type', 'Régime',
                 'Surface (m²)', 'Loyer base HC (€)', 'Charges base (€)',
                 'DPE', 'Statut', 'Valeur achat (€)', 'Taxe foncière (€)']
    widths3  = [14, 18, 38, 14, 10, 10, 14, 14, 6, 12, 14, 14]
    style_header(ws3, headers3, widths3)
    biens_rows = get_export_biens_filtre(filtre_societe or None, filtre_bien or None)
    for i, b in enumerate(biens_rows, 2):

        ws3.append([
            b['id_bien'], b['nom_societe'] or '', b['adresse_complete'] or '',
            b['type_lot'] or '', b['regime_location'] or '',
            b['surface_m2'] or 0,
            cents_to_euros(b['loyer_hc_base'] or 0),
            cents_to_euros(b['charges_base'] or 0),
            b['dpe_classe'] or '',
            b['statut_bien'] or '',
            cents_to_euros(b['valeur_achat'] or 0),
            cents_to_euros(b['taxe_fonciere'] or 0),
        ])
        style_row(ws3, i, i % 2 == 0)
    ws3.freeze_panes = 'A2'

    ws4 = wb.create_sheet('Travaux')
    headers4 = ['ID', 'Bien', 'Type', 'Description', 'Prestataire',
                 'Date début', 'Date fin', 'Montant HT (€)', 'Montant TTC (€)',
                 'Statut', 'Déductible']
    widths4  = [16, 34, 14, 34, 22, 10, 10, 12, 12, 12, 10]
    style_header(ws4, headers4, widths4)
    travaux_rows = get_export_travaux_filtre(filtre_societe or None, filtre_bien or None, filtre_date_debut or None, filtre_date_fin or None)
    for i, t in enumerate(travaux_rows, 2):
        ws4.append([
            t['id_travaux'], t['adresse_complete'] or '', t['type_travaux'] or '',
            t['description'] or '', t['prestataire'] or '',
            t['date_debut'] or '', t['date_fin'] or '',
            cents_to_euros(t['montant_ht'] or 0), cents_to_euros(t['montant_ttc'] or 0),
            t['statut'] or '', 'Oui' if t['deductible'] else 'Non',
        ])
        style_row(ws4, i, i % 2 == 0)
    ws4.freeze_panes = 'A2'

    ws5 = wb.create_sheet('Sinistres')
    headers5 = ['ID', 'Bien', 'Date sinistre', 'Nature', 'Assureur',
                 'N° déclaration', 'Montant estimé (€)', 'Montant indemnisé (€)',
                 'Statut', 'Date déclaration', 'Date clôture', 'Notes']
    widths5  = [16, 34, 12, 20, 22, 18, 16, 18, 12, 14, 12, 30]
    style_header(ws5, headers5, widths5)
    sinistres_rows = get_export_sinistres_filtre(filtre_societe or None, filtre_bien or None, filtre_date_debut or None, filtre_date_fin or None)
    for i, s in enumerate(sinistres_rows, 2):
        ws5.append([
            s['id_sinistre'], s['adresse_complete'] or '', s['date_sinistre'] or '',
            s['nature'] or '', s['assureur'] or '', s['num_declaration'] or '',
            cents_to_euros(s['montant_estime'] or 0), cents_to_euros(s['montant_indemnise'] or 0),
            s['statut'] or '', s['date_declaration'] or '', s['date_cloture'] or '',
            s['notes'] or '',
        ])
        style_row(ws5, i, i % 2 == 0)
    ws5.freeze_panes = 'A2'

    ws_baux = wb.create_sheet('Baux')
    headers_baux = ['ID Bail', 'Locataire', 'Bien', 'Version', 'Type',
                    'Statut', 'Date signature', 'Date génération']
    widths_baux = [14, 28, 34, 8, 16, 14, 14, 14]
    style_header(ws_baux, headers_baux, widths_baux)
    baux_rows = get_export_baux_filtre(filtre_societe or None, filtre_bien or None,
                                       filtre_locataire or None, filtre_bail or None)
    for i, b in enumerate(baux_rows, 2):
        ws_baux.append([
            b['id_bail'], b['identite_complete'] or '', b['adresse_complete'] or '',
            b['version'], b['type_bail'] or '', b['statut'] or '',
            b['date_signature'] or '', b['date_generation'] or '',
        ])
        style_row(ws_baux, i, i % 2 == 0)
    ws_baux.freeze_panes = 'A2'

    ws6 = wb.create_sheet('Récapitulatif')
    ws6.column_dimensions['A'].width = 36
    ws6.column_dimensions['B'].width = 20
    today_str = date.today().strftime('%d/%m/%Y')
    ws6['A1'] = 'EXPORT GESTION LOCATIVE'
    ws6['A1'].font = Font(bold=True, name='Arial', size=14, color='1A2035')
    ws6['A2'] = f'Généré le {today_str}'
    ws6['A2'].font = Font(name='Arial', size=9, color='888888')
    ws6.row_dimensions[1].height = 22
    recap_data = [
        ('', ''),
        ('Nombre de biens',         len(biens_rows)),
        ('Nombre de locataires',    len(locataires)),
        ('Nombre de flux exportés', len(flux_rows)),
        ('Nombre de travaux',       len(travaux_rows)),
        ('Nombre de sinistres',     len(sinistres_rows)),
        ('Nombre de baux',          len(baux_rows)),
    ]
    for r, (label, val) in enumerate(recap_data, 4):
        ws6.cell(r, 1, label).font = CELL_FONT
        cell_val = ws6.cell(r, 2, val)
        cell_val.font = Font(bold=True, name='Arial', size=9)
        cell_val.alignment = RIGHT
        if r % 2 == 0 and label:
            ws6.cell(r, 1).fill = EVEN_FILL
            ws6.cell(r, 2).fill = EVEN_FILL

    filtre_row = 4 + len(recap_data) + 1
    if any([filtre_societe, filtre_bien, filtre_locataire, filtre_bail, filtre_date_debut, filtre_date_fin]):
        ws6.cell(filtre_row, 1, 'FILTRES APPLIQUÉS').font = Font(bold=True, name='Arial', size=10, color='E74C3C')
        filtre_row += 1
        if filtre_societe:
            ws6.cell(filtre_row, 1, 'Société').font = CELL_FONT
            ws6.cell(filtre_row, 2, filtre_societe).font = CELL_FONT
            filtre_row += 1
        if filtre_bien:
            ws6.cell(filtre_row, 1, 'Bien').font = CELL_FONT
            ws6.cell(filtre_row, 2, filtre_bien).font = CELL_FONT
            filtre_row += 1
        if filtre_locataire:
            ws6.cell(filtre_row, 1, 'Locataire').font = CELL_FONT
            ws6.cell(filtre_row, 2, filtre_locataire).font = CELL_FONT
            filtre_row += 1
        if filtre_bail:
            ws6.cell(filtre_row, 1, 'Bail').font = CELL_FONT
            ws6.cell(filtre_row, 2, filtre_bail).font = CELL_FONT
            filtre_row += 1
        if filtre_date_debut:
            ws6.cell(filtre_row, 1, 'Période du').font = CELL_FONT
            ws6.cell(filtre_row, 2, filtre_date_debut).font = CELL_FONT
            filtre_row += 1
        if filtre_date_fin:
            ws6.cell(filtre_row, 1, 'Période au').font = CELL_FONT
            ws6.cell(filtre_row, 2, filtre_date_fin).font = CELL_FONT

    ws7 = wb.create_sheet('Documents')
    style_header(ws7,
        ['ID Document', 'Entité', 'Nom entité', 'Type document',
         'Date émission', 'Date expiration', 'Statut', 'Jours restants', 'Chemin fichier'],
        [18, 12, 30, 35, 14, 16, 12, 14, 40])
    docs_rows = get_export_documents_filtre(filtre_societe or None, filtre_bien or None, filtre_locataire or None)
    for i, d in enumerate(docs_rows, 2):
        ws7.append([
            d['id_document'], d['type_entite'], d['nom_entite'] or '',
            d['type_document'], d['date_emission'], d['date_expiration'],
            d['statut'], d['jours_restants'], d['chemin_fichier'] or '',
        ])
        style_row(ws7, i, i % 2 == 0)

    ws8 = wb.create_sheet('Régularisations charges')
    style_header(ws8,
        ['ID Reg', 'Année', 'Locataire', 'Bien',
         'Charges appelées (€)', 'Charges réelles (€)', 'Écart (€)', 'Statut', 'Notes', 'Payé (€)', 'Reste (€)'],
        [18, 8, 30, 30, 20, 20, 12, 18, 30, 12, 12])
    regs_rows = get_export_regularisations_filtre(filtre_societe or None, filtre_bien or None, filtre_locataire or None, filtre_date_debut or None, filtre_date_fin or None)
    for i, r in enumerate(regs_rows, 2):
        ws8.append([
            r['id_reg'], r['annee'], r['identite_complete'] or '',
            r['adresse_complete'] or '',
            cents_to_euros(r['charges_appelees'] or 0),
            cents_to_euros(r['charges_reelles'] or 0),
            cents_to_euros(r['ecart'] or 0), r['statut'], r['notes'] or '',
            cents_to_euros(r['paye']), cents_to_euros(r['reste']),
        ])
        style_row(ws8, i, i % 2 == 0)

    ws9 = wb.create_sheet('Relevé bancaire')
    style_header(ws9,
        ['ID Ligne', 'Date opération', 'Libellé', 'Montant (€)',
         'Société', 'Statut', 'Transaction matchée', 'Référence banque'],
        [18, 14, 40, 14, 20, 22, 22, 20])
    releve_rows = get_export_releve_bancaire_filtre(filtre_societe or None, filtre_date_debut or None, filtre_date_fin or None, filtre_bien or None, filtre_locataire or None)
    for i, r in enumerate(releve_rows, 2):
        ws9.append([
            r['id_ligne'], r['date_operation'], r['libelle'],
            cents_to_euros(r['montant'] or 0), r.get('nom_societe') or '',
            r['statut'], r['id_transaction_matched'] or '',
            r.get('reference_banque') or '',
        ])
        style_row(ws9, i, i % 2 == 0)

    ws10 = wb.create_sheet('Score de santé')
    from database import calculer_score_sante as _score_fn
    sante = _score_fn(filtre_societe or None, filtre_bien or None)
    titre_sante = ('Score de santé du périmètre sélectionné (situation actuelle)'
                   if filtre_societe or filtre_bien else 'Score de santé du patrimoine')
    ws10.cell(1, 1, titre_sante).font = TITLE_FONT
    ws10.merge_cells('A1:C1')
    ws10.cell(3, 1, 'Score global').font = Font(bold=True, name='Arial', size=9)
    ws10.cell(3, 2, sante['score']).font  = Font(bold=True, name='Arial', size=12, color='1A2035')
    ws10.cell(4, 1, 'Grade').font = Font(bold=True, name='Arial', size=9)
    ws10.cell(4, 2, sante['grade']).font  = Font(bold=True, name='Arial', size=12)
    ws10.cell(5, 1, 'Anomalies totales').font = Font(bold=True, name='Arial', size=9)
    ws10.cell(5, 2, sante['nb_total_anomalies']).font = CELL_FONT
    ws10.column_dimensions['A'].width = 36
    ws10.column_dimensions['B'].width = 14
    ws10.column_dimensions['C'].width = 40
    ws10.column_dimensions['D'].width = 50

    ws10.row_dimensions[7].height = 16
    for c, h in enumerate(['Type d\'anomalie', 'Nombre', 'Pénalité (pts)', 'Détail'], 1):
        cell = ws10.cell(7, c, h)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
    for i, anom in enumerate(sante['anomalies'], 8):
        ws10.cell(i, 1, anom['type']).font = CELL_FONT
        ws10.cell(i, 2, anom['count']).font = CELL_FONT
        ws10.cell(i, 3, anom['penalite_totale']).font = CELL_FONT
        ws10.cell(i, 4, anom['detail']).font = CELL_FONT
        if i % 2 == 0:
            for c in range(1, 5):
                ws10.cell(i, c).fill = EVEN_FILL

    ws_rev = wb.create_sheet("Révisions")
    style_header(ws_rev,
                 ["Date", "Locataire", "Bien", "Ancien loyer (€)", "Nouveau loyer (€)",
                  "Variation %", "Indice", "Trim. réf.", "Trim. nouveau", "Plafonné", "Note"])
    for i, r in enumerate(get_export_historique_revisions(
            filtre_societe or None, filtre_bien or None, filtre_locataire or None,
            filtre_date_debut or None, filtre_date_fin or None), 2):
        row_data = [
            r['date_revision'], r['identite_complete'], r['adresse_complete'],
            cents_to_euros(r['ancien_loyer'] or 0),
            cents_to_euros(r['nouveau_loyer'] or 0), r['variation_pct'],
            r['indice'], r['trimestre_ref'], r['trimestre_nouveau'],
            'Oui' if r['plafonne'] else 'Non', r.get('notes') or ''
        ]
        for c, val in enumerate(row_data, 1):
            cell = ws_rev.cell(i, c, val)
            if c == 11 and isinstance(val, str):
                cell.data_type = 's'
            cell.font = CELL_FONT
            if i % 2 == 0:
                cell.fill = EVEN_FILL
    for col in range(1, 12):
        ws_rev.column_dimensions[get_column_letter(col)].width = 18
    ws_rev.freeze_panes = 'A2'

    ws_edl = wb.create_sheet("États des lieux")
    style_header(ws_edl,
                 ["Date", "Type", "Locataire", "Bien", "Réalisé par", "Statut",
                  "Nb pièces", "Dégradations", "Compteur eau", "Compteur élec",
                  "Compteur gaz", "Clés", "Observations"])
    for i, r in enumerate(get_export_etats_lieux(
            filtre_societe or None, filtre_bien or None, filtre_locataire or None,
            filtre_date_debut or None, filtre_date_fin or None), 2):
        row_data = [
            r['date_edl'], r['type_edl'], r['identite_complete'], r['adresse_complete'],
            r['realise_par'], r['statut'], r['nb_pieces'], r['nb_degradations'],
            r['releve_compteur_eau'], r['releve_compteur_elec'], r['releve_compteur_gaz'],
            r['nb_jeux_cles'], r['observations_generales']
        ]
        for c, val in enumerate(row_data, 1):
            cell = ws_edl.cell(i, c, val)
            cell.font = CELL_FONT
            if i % 2 == 0:
                cell.fill = EVEN_FILL
    for col in range(1, 14):
        ws_edl.column_dimensions[get_column_letter(col)].width = 18
    ws_edl.freeze_panes = 'A2'

    from services.export_excel_service import ajouter_feuilles_reversibilite
    ajouter_feuilles_reversibilite(wb, {
        'id_societe': filtre_societe,
        'id_bien': filtre_bien,
        'id_locataire': filtre_locataire,
        'id_bail': filtre_bail,
        'date_debut': filtre_date_debut or None,
        'date_fin': filtre_date_fin or None,
    }, {
        'biens': biens_rows,
        'locataires': locataires,
        'baux': baux_rows,
        'flux': flux_rows,
        'travaux': travaux_rows,
        'sinistres': sinistres_rows,
        'regs': regs_rows,
        'releve': releve_rows,
        'docs': docs_rows,
    }, style_header, style_row)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    suffix = '_filtre' if any([filtre_societe, filtre_bien, filtre_locataire, filtre_bail, filtre_date_debut, filtre_date_fin]) else ''
    filename = f"Export_GestionLocative_{date.today().strftime('%Y%m%d')}{suffix}.xlsx"
    return send_file(buf,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True,
                     download_name=filename)

