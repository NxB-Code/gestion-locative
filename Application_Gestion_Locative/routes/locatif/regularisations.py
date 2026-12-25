from services.delais_regularisation import delai_decompte_respecte, actualiser_delai_decompte
"""
routes/locatif/regularisations.py — Régularisations de charges annuelles (P3_05)

Fonctions :
  regularisation_liste, regularisation_ajouter,
  regularisation_charges_auto, regularisation_supprimer,
  regularisation_notice, regularisation_decompte_pdf
  (regularisation_guide : routes/locatif/regularisations_guide.py)
  regularisation_rapprochement (P5.07i)
  regularisation_rapprochement_proposer (P5.07i)
  regularisation_rapprochement_valider (P5.07i)
  regularisation_rapprochement_supprimer (P5.07i)
  regularisation_rapprochement_ignorer (P5.07i)
  regularisation_rapprochement_recalculer (P5.07i)
"""
import logging
import sqlite3
import uuid
from datetime import date, datetime
from helpers_flash import flash_db_error

from flask import render_template, request, redirect, url_for, flash, abort, jsonify, send_file, current_app
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, nav_url, rediriger_localement
from services.refus_metier import MESSAGE_ERREUR_INTERNE, RefusMetier, message_pour_utilisateur
from routes.locatif._vues_contextuelles import render_operations, perimetre_dossiers, flash_resultat_a_verifier
from markupsafe import Markup, escape
from services.mention_decompte import (avec_avertissement_regularisation, avec_decision_regularisation, avertissement_de_la_regularisation,
                                       contexte_document, issue_sans_regularisation, raison_sans_regularisation)

from database import (
    get_locataires, get_regularisation,
    get_regularisations, calcul_charges_appelees, detail_charges_appelees,
    execute, fetchone, fetchall,
    enregistrer_action,
    get_locataire_pour_avis,
    get_parametre,
    POSTES_CHARGES_RECUPERABLES_STANDARD,
    get_regularisation_lignes, save_regularisation_lignes, count_regularisation_lignes,
)
from helpers import (paginer, safe_int, safe_float, log_action, euros_to_cents,
                     euros_to_cents_ou_none, cents_to_euros, save_uploaded_file)

from db.rapprochement_regularisation import (
    proposer_rapprochements_auto,
    creer_rapprochement,
    supprimer_rapprochement,
    get_rapprochements_par_regularisation,
    calculer_statut_consolide,
    valider_rapprochement,
    ignorer_regularisation,
    get_regularisations as get_regularisations_etendues,
    get_auto_fill_tiers_pour_bien, lignes_manuelles_x100, lire_montant_et_score,
    STATUTS_VALIDES as STATUTS_RAPPROCHEMENT,
    TYPES_FLUX_VALIDES,
)
from db.syndics import get_syndics
from db.plancher import annee_plancher, libelle_plancher
from db.nature_fiscale_lignes import ControleNatures
from db.gestionnaires import get_gestionnaires

from db.loyers import (
    get_depense_generee_pour_regularisation,
    generer_depense_pour_regularisation,
    resoudre_cible_depense_regularisation,
    contexte_proposition_charges,
)
from db.regularisation_points import controle_enregistrement_a1
from db.regularisation_banque import noter_avant_validation
from db.regularisation_paiements import archiver_dossier_sans_paiement, avec_paiements
from services.annees_regularisation import (alerte_detail_incomplet, annee_proposee, annees_a_montrer,
                                            candidats_de_l_annee, dossier_fige, est_parti, parti_sans_loyer,
                                            partis_de_l_annee, phrases_d_annee, provisions_du_dossier)
from . import bp
bp.app_template_global()(lignes_manuelles_x100)
from .regularisations_statut import (
    appliquer_statut, phrase_statut, phrase_notes, phrase_archive, refus_regularise_sans_date,
    regularisations_sans_date, contexte_alerte_sans_date, _page_rapprochement_regularisation)

from ._tiers_regularisation import (  # noqa: E402
    _bien_du_locataire,
    _PHRASES_DETACHEMENT,
    _cause_detachement_tiers,
    _syndic_actif_rattache_au_bien,
    _gestionnaire_actif_rattache_au_bien,
    _geste_tiers_non_rattache,
)

def _gemma_est_actif() -> bool:
    """Documentation retirée de la version publique."""
    from services import lecture_ia
    return lecture_ia.lecture_ia_active()

def _enregistrer_corrections_gemma_si_possible(
    id_reg: str,
    nom_fichier_source: str,
    propositions_json: str,
    lignes_finales: list,
) -> None:
    """Documentation retirée de la version publique."""
    if not propositions_json or not propositions_json.strip():
        return
    try:
        import json as _json  # noqa: PLC0415
        propositions_brutes = _json.loads(propositions_json)
    except Exception as exc:  # noqa: BLE001
        logging.info(
            "Gemma corrections : JSON propositions invalide (%s), trace ignoree",
            exc,
        )
        return
    if not isinstance(propositions_brutes, list) or not propositions_brutes:
        return

    propositions: list[dict] = [
        p for p in propositions_brutes if isinstance(p, dict)
    ]
    if not propositions:
        return

    try:
        from db.core import get_db_context  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        logging.info("Gemma corrections : import db.core KO (%s)", exc)
        return

    from datetime import date as _date  # noqa: PLC0415
    today_iso = _date.today().isoformat()

    deltas: list[tuple] = []
    for idx, finale in enumerate(lignes_finales):
        if not isinstance(finale, dict):
            continue
        proposition = propositions[idx] if idx < len(propositions) else None
        if proposition is None:
            deltas.append(
                _construire_delta_ligne_ajoutee(
                    today_iso, id_reg, nom_fichier_source, finale
                )
            )
            continue

        poste_ex = str(proposition.get('poste') or '').strip()
        poste_fi = str(finale.get('poste') or '').strip()
        code_ex = str(proposition.get('poste_standard') or '').strip()
        code_fi = ''
        if int(finale.get('poste_libre', 0)) == 0:
            code_fi = poste_fi
        mt_ex = int(proposition.get('montant_total_cents') or 0)
        mt_fi = int(finale.get('montant_total_syndic') or 0)
        qp_ex = int(proposition.get('quote_part_cents') or 0)
        qp_fi = int(finale.get('quote_part_locataire') or 0)

        natures = []
        if poste_ex and poste_fi and poste_ex.lower() != poste_fi.lower():
            natures.append('libelle_change')
        if code_ex and code_fi and code_ex != code_fi:
            natures.append('poste_standard_remappe')
        if mt_ex != mt_fi and (mt_ex or mt_fi):
            natures.append('montant_change')
        if qp_ex != qp_fi and (qp_ex or qp_fi):
            natures.append('montant_change')
        if not natures:
            continue

        deltas.append((
            today_iso,
            id_reg,
            nom_fichier_source,
            '',
            poste_ex,
            poste_fi,
            code_ex,
            code_fi,
            mt_ex,
            mt_fi,
            qp_ex,
            qp_fi,
            ','.join(sorted(set(natures))),
        ))

    if not deltas:
        return

    try:
        with get_db_context(commit=True) as conn:
            conn.executemany(
                """
                INSERT INTO gemma_corrections_historique (
                    date_correction, id_reg, nom_fichier_source, hash_fichier_source,
                    poste_extrait, poste_corrige,
                    poste_standard_extrait, poste_standard_corrige,
                    montant_total_extrait, montant_total_corrige,
                    quote_part_extraite, quote_part_corrigee,
                    nature_correction
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                deltas,
            )
        logging.info(
            "Gemma corrections : %d delta(s) trace(s) pour %s", len(deltas), id_reg
        )
    except Exception as exc:  # noqa: BLE001
        logging.info("Gemma corrections : INSERT KO (%s), trace ignoree", exc)

def _construire_delta_ligne_ajoutee(
    today_iso: str, id_reg: str, nom_fichier: str, finale: dict
) -> tuple:
    """Documentation retirée de la version publique."""
    poste_fi = str(finale.get('poste') or '').strip()
    code_fi = poste_fi if int(finale.get('poste_libre', 0)) == 0 else ''
    return (
        today_iso,
        id_reg,
        nom_fichier,
        '',
        '',
        poste_fi,
        '',
        code_fi,
        0,
        int(finale.get('montant_total_syndic') or 0),
        0,
        int(finale.get('quote_part_locataire') or 0),
        'ligne_ajoutee_manuellement',
    )

@bp.route('/regularisation')
def regularisation_liste():
    """Documentation retirée de la version publique."""
    from services.retour_carte import preparer_retour_carte
    preparer_retour_carte()
    page                 = safe_int(request.args.get('page'), 1)
    recherche            = request.args.get('q', '').strip()
    annee                = request.args.get('annee')
    if annee is None:
        annee = annee_proposee()
    id_syndic_filtre     = request.args.get('id_syndic', '').strip()
    id_gest_filtre       = request.args.get('id_gestionnaire', '').strip()
    statut_rappr_filtre  = request.args.get('statut_rapprochement', '').strip()

    annee_filtre = _annee_plausible(annee, None) if annee else None
    if annee and annee_filtre is None:

        flash("Année illisible : toutes les années sont affichées.", 'warning')
        annee = ''

    if id_syndic_filtre or id_gest_filtre or statut_rappr_filtre:
        regs_all = get_regularisations_etendues(
            annee=annee_filtre,
            id_syndic=id_syndic_filtre or None,
            id_gestionnaire=id_gest_filtre or None,
            statut_rapprochement=statut_rappr_filtre or None,
        )
    else:
        regs_all = get_regularisations(annee_filtre)

    regs_all = [actualiser_delai_decompte(r) for r in regs_all]

    tous     = candidats_de_l_annee(get_locataires('Actif'), annee_filtre)
    ids_dossiers, chemin_dossiers, filtres_dossiers = perimetre_dossiers()
    if ids_dossiers is not None:
        regs_all = [r for r in regs_all if r['id_locataire'] in ids_dossiers]
        tous = [l for l in tous if l['id_locataire'] in ids_dossiers]
    ids_reg  = {r['id_locataire'] for r in regs_all}
    sans_reg = avec_decision_regularisation([l for l in tous if l['id_locataire'] not in ids_reg])
    if recherche:
        r = recherche.lower()
        regs_all = [rg for rg in regs_all
                    if r in (rg.get('id_locataire') or '').lower()
                    or r in str(rg.get('annee', '')).lower()
                    or r in (rg.get('statut') or '').lower()]
    sans_date = regularisations_sans_date(regs_all)
    if request.args.get('sans_date') == '1':
        regs_all, sans_reg = sans_date, []
    regs, pg = paginer(regs_all, page, par_page=25)
    regs = avec_paiements(avec_avertissement_regularisation(regs))
    parametres_retour = {**filtres_dossiers, 'annee': annee, 'q': recherche, 'page': pg['page'], 'id_syndic': id_syndic_filtre, 'id_gestionnaire': id_gest_filtre, 'statut_rapprochement': statut_rappr_filtre}
    parametres_retour.update({cle: request.args[cle] for cle in ('carte_interne', 'origine', 'carte_etat', 'carte_noeud', 'carte_actualiser') if request.args.get(cle)})
    retour_liste_normalise = url_for('locatif.regularisation_liste', **{cle: valeur for cle, valeur in parametres_retour.items() if cle == 'annee' or valeur not in ('', None)})
    return render_operations('regularisation_liste.html', regs=regs, pg=pg, retour_liste_normalise=retour_liste_normalise,
                           **contexte_alerte_sans_date(len(sans_date), annee, {c: v for c, v in parametres_retour.items()
                                                                                if c != 'page' and v not in ('', None)}),
                           chemin_dossiers=chemin_dossiers, filtres_dossiers=filtres_dossiers,
                           annee=annee, annees=annees_a_montrer(annee), sans_reg=sans_reg,
                           phrases_annee=phrases_d_annee(annee),
                           recherche=recherche, placeholder="Rechercher une régularisation…",
                           id_syndic_filtre=id_syndic_filtre,
                           id_gest_filtre=id_gest_filtre,
                           statut_rappr_filtre=statut_rappr_filtre,
                           statuts_rapprochement=sorted(STATUTS_RAPPROCHEMENT))

@bp.route('/regularisation/ajouter', methods=['GET','POST'])
def regularisation_ajouter():
    """Documentation retirée de la version publique."""
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    valeurs_carte = request.form if request.method == 'POST' else request.args
    champ_locataire = 'id_locataire' if request.method == 'POST' else 'locataire'
    locataire_cible = valeurs_carte.get(champ_locataire, '').strip()
    annee_cible = safe_int(valeurs_carte.get('annee'), 0)
    dossier_existant = (
        get_regularisation(f'REG-{annee_cible}-{locataire_cible}')
        if locataire_cible and annee_cible else None
    )
    if valeurs_carte.get('origine') == 'carte' and (
            (dossier_existant and dossier_existant['id_locataire'] == locataire_cible
             and dossier_existant['annee'] == annee_cible)
            or any(l['id_locataire'] == locataire_cible for l in partis_de_l_annee(annee_cible))):

        carte = preparer_retour_carte()
        carte['parent'] = locataire_cible
    else:
        carte = preparer_retour_carte('locataire', champ_locataire)

    dossier_reaffiche = dossier_existant
    if (not dossier_reaffiche and request.method == 'POST' and locataire_cible
            and valeurs_carte.get('saisie_source_loc') == locataire_cible):
        dossier_reaffiche = get_regularisation(
            f"REG-{safe_int(valeurs_carte.get('saisie_source_annee'), 0)}-{locataire_cible}")
    pre_loc    = carte['parent'] if carte else request.args.get('locataire','')

    pre_annee  = request.args.get('annee')
    if pre_annee is None:
        pre_annee = '' if carte else annee_proposee()
    elif not pre_annee.strip() and not carte:
        pre_annee = annee_proposee()
    annee_ecran = request.form.get('annee', '') if request.method == 'POST' else pre_annee
    locataires = get_locataires('Actif') + partis_de_l_annee(annee_ecran)

    if ((dossier_reaffiche or request.method == 'POST')
            and not any(l['id_locataire'] == locataire_cible for l in locataires)):
        locataire_sorti = fetchone(
            "SELECT id_locataire, identite_complete, statut_locataire FROM locataires "
            "WHERE id_locataire=? AND statut_locataire='Sorti' AND COALESCE(archive,0)=0",
            (locataire_cible,))
        if locataire_sorti:
            locataires.append(locataire_sorti)
    annees     = annees_a_montrer(pre_annee, annee_ecran)
    charges_pre = 0

    charges_pre_recalcul = 0
    charges_pre_detail = []
    saisie = None

    lignes_existantes = []
    if pre_loc and pre_annee:

        id_reg_a_charger = f"REG-{safe_int(pre_annee, 0)}-{pre_loc}"
        charges_pre = cents_to_euros(calcul_charges_appelees(pre_loc, pre_annee))
        charges_pre_recalcul = charges_pre

        charges_pre_detail = detail_charges_appelees(pre_loc, pre_annee)
        lignes_existantes = get_regularisation_lignes(id_reg_a_charger)

        if request.method == 'GET':
            saisie = get_regularisation(id_reg_a_charger)
            if saisie:

                if saisie.get('charges_appelees_modifiee_manuellement') == 1 or dossier_fige(saisie):
                    charges_pre = cents_to_euros(saisie.get('charges_appelees'))

                for _cle in ('charges_appelees', 'charges_reelles', 'ecart',
                             'total_decompte_syndic'):
                    saisie[_cle] = cents_to_euros(saisie.get(_cle))

                for _cle in ('notes', 'date_reg', 'date_envoi_decompte',
                             'statut', 'id_syndic', 'id_gestionnaire'):
                    if saisie.get(_cle) is None:
                        saisie[_cle] = ''

    syndics     = get_syndics(actifs_seulement=True)
    gestionnaires = get_gestionnaires(actifs_seulement=True)

    tiers_hors_liste = []
    _origine_tiers = saisie if saisie else (
        request.form if request.method == 'POST' else None)
    if carte and not carte['valide']:
        _origine_tiers = None

    _loc_tiers = (request.form.get('id_locataire', '')
                  if request.method == 'POST' else '') or pre_loc
    if _origine_tiers:
        _bien_saisie = _bien_du_locataire(_loc_tiers)
        for _libelle, _cle, _liste, _est_syndic, _table in (
                ('syndic', 'id_syndic', syndics, True, 'syndics'),
                ('gestionnaire', 'id_gestionnaire', gestionnaires, False,
                 'gestionnaires')):
            _id_tiers = (_origine_tiers.get(_cle) or '').strip()
            if not _id_tiers:
                continue
            if any((_t.get(_cle) or '') == _id_tiers for _t in _liste):
                continue
            _row = fetchone("SELECT * FROM %s WHERE %s = ?" % (_table, _cle),
                            (_id_tiers,))
            tiers_hors_liste.append({
                'libelle': _libelle,

                'cle': _cle,
                'id': _id_tiers,
                'nom': (_row or {}).get('nom') or _id_tiers,
                'phrase': _PHRASES_DETACHEMENT.get(
                    _cause_detachement_tiers(_id_tiers, _bien_saisie,
                                             _est_syndic),
                    _PHRASES_DETACHEMENT['indetermine']),

                'recuperable': _row is not None,
            })
            if _row:
                _option = dict(_row)
                _option['hors_liste'] = True
                _liste.append(_option)

    decompte_existant = None
    _reg_decompte = saisie if saisie else (
        get_regularisation(
            f"REG-{safe_int(request.form.get('annee'), 0)}-"
            f"{request.form.get('id_locataire', '')}")
        if request.method == 'POST' and (not carte or carte['valide']) else None)
    _chemin_dec = ((_reg_decompte or {}).get('chemin_decompte_syndic') or '').strip()
    if _chemin_dec:
        _doc_dec = fetchone(
            "SELECT nom_affiche, nom_fichier FROM documents "
            "WHERE type_entite = 'regularisation' AND chemin_fichier = ? "
            "AND COALESCE(archive, 0) = 0 LIMIT 1", (_chemin_dec,))
        decompte_existant = {

            'nom': ((_doc_dec or {}).get('nom_affiche')
                    or (_doc_dec or {}).get('nom_fichier')
                    or _chemin_dec.replace('\\', '/').rsplit('/', 1)[-1]),
        }

    saisie_source_loc = pre_loc if saisie else ''
    saisie_source_annee = str(pre_annee) if saisie else ''
    id_syndic_charge = (saisie.get('id_syndic') or '') if saisie else ''
    id_gestionnaire_charge = (saisie.get('id_gestionnaire') or '') if saisie else ''

    if request.method == 'POST':
        f = request.form

        lignes_ventilation = []

        existante_archivee = False
        existante_date_archive = ''

        def _reaffichage_saisie(**extra_ctx):
            """Documentation retirée de la version publique."""
            _id_loc = f.get('id_locataire', '')
            if carte and not carte['valide'] and not dossier_reaffiche:
                _id_loc = ''
            _annee_brute = f.get('annee', '')

            _ch_app_brut = f.get('charges_appelees')
            _ch_app_aff = euros_to_cents_ou_none(_ch_app_brut)
            _charges_pre_aff = cents_to_euros(_ch_app_aff) if _ch_app_aff is not None else 0
            _charges_appelees_aff = (
                _ch_app_brut if _ch_app_brut not in (None, '') else _charges_pre_aff)

            _ch_reel_aff_cents = euros_to_cents_ou_none(f.get('charges_reelles'))
            _ch_reel_aff = cents_to_euros(_ch_reel_aff_cents) if _ch_reel_aff_cents is not None else 0
            _ecart_aff = round(_ch_reel_aff - _charges_pre_aff, 2)

            ctx = dict(
                carte_etat_saisie='refus',
                locataires=locataires, annees=annees,
                pre_loc=_id_loc, pre_annee=_annee_brute,
                charges_pre=_charges_pre_aff,
                charges_appelees_aff=_charges_appelees_aff,
                ecart_pre=_ecart_aff,
                charges_pre_recalcul=(
                    cents_to_euros(calcul_charges_appelees(_id_loc, _annee_brute))
                    if _id_loc and _annee_brute else 0),
                charges_pre_detail=(
                    detail_charges_appelees(_id_loc, _annee_brute)
                    if _id_loc and _annee_brute else []),
                doublon_existant=False,
                postes=POSTES_CHARGES_RECUPERABLES_STANDARD,
                postes_libelles=dict(POSTES_CHARGES_RECUPERABLES_STANDARD),
                gemma_actif=_gemma_est_actif(),
                syndics=syndics,
                gestionnaires=gestionnaires,
                lignes_existantes=lignes_ventilation,
                ventilation_loc=_id_loc,
                ventilation_annee=_annee_brute,

                saisie_source_loc=f.get('saisie_source_loc', ''),
                saisie_source_annee=f.get('saisie_source_annee', ''),
                id_syndic_charge=f.get('id_syndic_charge', ''),
                id_gestionnaire_charge=f.get('id_gestionnaire_charge', ''),

                fiche_vide_signalee=f.get('fiche_vide_signalee', ''),

                saisie_archivee=existante_archivee,
                tiers_hors_liste=tiers_hors_liste,
                decompte_existant=decompte_existant,
                saisie_date_archive=existante_date_archive,
                **contexte_proposition_charges(_id_loc, _annee_brute, f.get('cle_teom', '')),
                **provisions_du_dossier(_id_loc, _annee_brute),
                phrases_annee=phrases_d_annee(_annee_brute, est_parti(_id_loc)),
                saisie=f,
            )
            ctx.update(extra_ctx)
            if ctx.get('fiche_vide_a_confirmer'):
                ctx['carte_etat_saisie'] = 'confirmation'
            return render_operations('regularisation_form.html', **ctx)

        def _refus(message, categorie='danger', **extra_ctx):
            """Documentation retirée de la version publique."""
            flash(message, categorie)
            return _reaffichage_saisie(**extra_ctx)

        reprise_sorti = bool(dossier_reaffiche and dossier_reaffiche.get('statut_locataire') == 'Sorti')

        creation_sorti_refusee = (not dossier_existant
                                 and _annee_plausible(f.get('annee'), None) is not None
                                 and parti_sans_loyer(f.get('id_locataire', ''), f.get('annee', '')))
        if carte and not carte['valide'] and not reprise_sorti:
            return _reaffichage_saisie()
        annee = safe_int(f.get('annee'), 0)

        _loc_archive = (f.get('id_locataire') or '').strip()
        if _loc_archive and annee:
            _etat_archive = fetchone(
                "SELECT archive, date_archive FROM regularisations_charges "
                "WHERE id_reg = ?", (f"REG-{annee}-{_loc_archive}",))
            if _etat_archive and _etat_archive['archive'] not in (0, None):
                existante_archivee = True
                existante_date_archive = (
                    _etat_archive['date_archive'] or '')[:10]

        _couple_source_loc = f.get('saisie_source_loc', '')
        _couple_source_annee = f.get('saisie_source_annee', '')

        _annee_cible_lisible = ((f.get('annee') or '').strip().isdecimal()
                               and (not reprise_sorti
                                    or _annee_plausible(f.get('annee'), None) is not None))
        _couple_a_change = (
            bool(_couple_source_loc or _couple_source_annee)
            and _annee_cible_lisible
            and not creation_sorti_refusee
            and (_couple_source_loc, _couple_source_annee)
               != (f.get('id_locataire', ''), f.get('annee', ''))
        )

        _temoins_couple_absents = not _couple_source_loc and not _couple_source_annee
        if _couple_a_change:

            f = f.copy()

            _id_reg_source = (
                f"REG-{safe_int(_couple_source_annee, 0)}-{_couple_source_loc}"
                if _couple_source_loc and _couple_source_annee else None
            )
            _source = get_regularisation(_id_reg_source) if _id_reg_source else None

            if _source and _source.get('statut_locataire') == 'Sorti':
                f.pop('confirmer_ecrasement', None)

            def _encore_la_source_texte(nom_champ, valeur_source):
                return (f.get(nom_champ) or '') == (valeur_source or '')

            def _encore_la_source_montant(nom_champ, cents_source):
                _c = euros_to_cents_ou_none(f.get(nom_champ))
                if _c is None:

                    return False
                return _c == (cents_source or 0)

            _tiers_detaches = []
            _champs_neutralises = []
            if _source is not None:
                if _encore_la_source_texte('statut', _source.get('statut')):
                    f['statut'] = 'A régulariser'
                    _champs_neutralises.append('le statut')
                if _encore_la_source_texte('notes', _source.get('notes')):
                    f['notes'] = ''
                    _champs_neutralises.append('les notes')
                if _encore_la_source_texte('date_reg', _source.get('date_reg')):
                    f['date_reg'] = ''
                    _champs_neutralises.append('la date de régularisation')
                if _encore_la_source_texte(
                        'date_envoi_decompte', _source.get('date_envoi_decompte')):
                    f['date_envoi_decompte'] = ''
                    _champs_neutralises.append("la date d'envoi du décompte")
                if _encore_la_source_montant(
                        'total_decompte_syndic', _source.get('total_decompte_syndic')):
                    f['total_decompte_syndic'] = '0'
                    _champs_neutralises.append('le décompte syndic')

                _bien_cible = _bien_du_locataire(f.get('id_locataire', ''))

                _cible_actuelle = get_regularisation(
                    f"REG-{safe_int(f.get('annee'), 0)}-{f.get('id_locataire', '')}")
                _syndic_deja_sur_la_cible = (_cible_actuelle or {}).get('id_syndic') or ''
                _gest_deja_sur_la_cible = (
                    (_cible_actuelle or {}).get('id_gestionnaire') or '')

                _syndic_poste = (f.get('id_syndic') or '').strip()
                if (_encore_la_source_texte('id_syndic', _source.get('id_syndic'))
                        and _syndic_poste
                        and _syndic_poste != _syndic_deja_sur_la_cible
                        and not _syndic_actif_rattache_au_bien(
                            _syndic_poste, _bien_cible)):

                    f['id_syndic'] = ''
                    _tiers_detaches.append(
                        ('le syndic',
                         _cause_detachement_tiers(_syndic_poste, _bien_cible, True)))

                _gest_poste = (f.get('id_gestionnaire') or '').strip()
                if (_encore_la_source_texte(
                            'id_gestionnaire', _source.get('id_gestionnaire'))
                        and _gest_poste
                        and _gest_poste != _gest_deja_sur_la_cible
                        and not _gestionnaire_actif_rattache_au_bien(
                            _gest_poste, _bien_cible)):

                    f['id_gestionnaire'] = ''
                    _tiers_detaches.append(
                        ('le gestionnaire',
                         _cause_detachement_tiers(_gest_poste, _bien_cible, False)))
                if _encore_la_source_montant(
                        'charges_reelles', _source.get('charges_reelles')):
                    f['charges_reelles'] = '0'
                    _champs_neutralises.append('les charges réelles')

                if _source.get('charges_appelees_modifiee_manuellement') == 1 or dossier_fige(_source):
                    _source_ch_app_affichee = _source.get('charges_appelees')
                else:
                    _source_ch_app_affichee = calcul_charges_appelees(
                        _couple_source_loc, _couple_source_annee)
                if _encore_la_source_montant('charges_appelees', _source_ch_app_affichee):
                    _gardees = provisions_du_dossier(f.get('id_locataire', ''), f.get('annee', ''))['charges_gardees']
                    if _gardees is None:
                        f['charges_appelees'] = str(cents_to_euros(calcul_charges_appelees(
                            f.get('id_locataire', ''), f.get('annee', ''))))
                        _champs_neutralises.append('les charges appelées (recalculées)')
                    else:
                        f['charges_appelees'] = str(cents_to_euros(_gardees))
                        _champs_neutralises.append('les charges appelées (celles du dossier)')

            else:

                _champs_neutralises = []

            f['charges_pre_calculee'] = str(cents_to_euros(calcul_charges_appelees(
                f.get('id_locataire', ''), f.get('annee', ''))))

            f['saisie_source_loc'] = f.get('id_locataire', '')
            f['saisie_source_annee'] = f.get('annee', '')

            _phrase_tiers = ''
            if _tiers_detaches:

                _phrase_tiers = " " + " ".join(
                    _lib.capitalize() + " n'a pas pu être conservé : " +

                    _PHRASES_DETACHEMENT.get(_cause,
                                             _PHRASES_DETACHEMENT['indetermine'])
                    for _lib, _cause in _tiers_detaches)

            _CLAUSE_VENT = (
                " La ventilation détaillée, elle, n'est jamais reportée d'un "
                "dossier à un autre : elle est à ressaisir pour cet exercice.")
            if _champs_neutralises:

                flash(
                    "Le locataire ou l'année sélectionné(e) diffère de ce qui avait été "
                    "rechargé à l'ouverture du formulaire : " + ", ".join(_champs_neutralises) +
                    " correspondaient encore au dossier précédemment chargé -- ils n'ont "
                    "donc PAS été reportés sur ce nouvel exercice " + (
                        "(les charges appelées sont celles enregistrées dans ce dossier)"
                        if 'les charges appelées (celles du dossier)' in _champs_neutralises
                        else "(les charges appelées ont été recalculées automatiquement)")
                    + ". Ce que vous avez saisi de DIFFÉRENT "
                    "depuis a été conservé -- mais si vous aviez retapé une valeur IDENTIQUE "
                    "à l'ancien dossier (le même statut, les mêmes notes...), elle n'a pas pu "
                    "être distinguée d'une valeur héritée et a donc été neutralisée elle "
                    "aussi. Vérifiez notamment le statut, et complétez si "
                    "nécessaire avant de valider à nouveau." + _phrase_tiers + _CLAUSE_VENT,
                    'warning'
                )
            elif _tiers_detaches:

                flash(
                    "Le locataire ou l'année sélectionné(e) diffère de ce qui avait été "
                    "rechargé à l'ouverture du formulaire. Tout ce que vous aviez saisi "
                    "par ailleurs a été conservé." + _phrase_tiers + _CLAUSE_VENT,
                    'warning'
                )
            else:
                flash(
                    "Le locataire ou l'année sélectionné(e) diffère de ce qui avait été "
                    "rechargé à l'ouverture du formulaire -- mais tout ce que vous aviez "
                    "saisi a été conservé, rien ne correspondait plus au dossier "
                    "précédemment chargé." + _CLAUSE_VENT,
                    'info'
                )

        _postes    = f.getlist('ligne_poste')
        _libelles  = f.getlist('ligne_libelle')
        _parents   = f.getlist('ligne_parent')
        _recups    = f.getlist('ligne_recuperable')
        _natures   = f.getlist('ligne_nature_fiscale')
        _mts       = f.getlist('ligne_montant_total_syndic')
        _qps       = f.getlist('ligne_quote_part')
        _notes_lg  = f.getlist('ligne_notes')
        nb_lignes_form = max(
            len(_postes), len(_libelles), len(_mts), len(_qps), len(_notes_lg)
        )

        def _slot(lst, idx, defaut):
            return lst[idx] if idx < len(lst) else defaut

        if nb_lignes_form and len(_recups) != nb_lignes_form:
            return _refus(
                "Le formulaire de ventilation est incomplet ou périmé "
                "(indicateurs « récupérable » manquants). Rien n'a été "
                "enregistré : rechargez l'écran et ressaisissez la "
                "ventilation.")

        natures = ControleNatures(_natures, nb_lignes_form)

        ventilation_illisible = []
        for i in range(nb_lignes_form):
            poste_raw   = _slot(_postes, i, '')
            libelle_raw = _slot(_libelles, i, '')
            parent_raw  = _slot(_parents, i, '')
            recup_raw   = _slot(_recups, i, '1')
            mt_raw      = _slot(_mts, i, '')
            qp_raw      = _slot(_qps, i, '')
            note_raw    = _slot(_notes_lg, i, '')

            mt = euros_to_cents_ou_none(mt_raw) if mt_raw else 0
            qp = euros_to_cents_ou_none(qp_raw) if qp_raw else 0
            if mt is None or qp is None:
                ventilation_illisible.append(
                    (libelle_raw.strip() or poste_raw or f"ligne {i + 1}"))
                continue
            if mt == 0 and qp == 0:
                continue
            poste_libre = 1 if poste_raw == '_libre' else 0
            poste_code  = libelle_raw.strip() if poste_libre else poste_raw

            recuperable = 1 if _case_cochee(recup_raw) else 0
            nature = natures.lire(i, recuperable, libelle_raw.strip() or poste_raw or f"ligne {i + 1}")
            lignes_ventilation.append({
                'poste':                poste_code,
                'poste_libre':          poste_libre,
                'poste_parent':         (parent_raw or '').strip(),
                'recuperable':          recuperable,
                'montant_total_syndic': mt,
                'quote_part_locataire': qp,
                'notes':                note_raw.strip(),
                'nature_fiscale':       nature,
            })

        if creation_sorti_refusee:
            return _refus(f"Ce locataire est sorti et n'a aucun loyer en {annee}. Aucune "
                          "régularisation n'existe pour cette année. Choisissez une année avec des "
                          "loyers, ou celle d'un dossier existant. Votre saisie est conservée, "
                          "sans enregistrement.")

        if _couple_a_change and lignes_ventilation:
            lignes_ventilation.clear()
        if _couple_a_change:
            natures.reinitialiser()

        if annee < _ANNEE_MIN or annee > _ANNEE_MAX:
            return _refus(
                f"L'année indiquée ({f.get('annee', '')!r}) est hors des "
                f"limites acceptées ({_ANNEE_MIN}-{_ANNEE_MAX}) : la "
                "régularisation n'a pas été enregistrée.")
        if annee < annee_plancher():
            flash(
                f"Régularisation {annee} : cette base ne conserve des flux "
                f"qu'à partir du {libelle_plancher()}, donc le calcul automatique des "
                "charges appelées ne trouve rien pour cet exercice et affiche probablement 0 € — vérifiez ce montant, ou "
                "saisissez-le à la main si vous le connaissez.",
                'warning')

        f, statut_refuse = appliquer_statut(f, annee)
        a1 = statut_refuse or refus_regularise_sans_date(f) or controle_enregistrement_a1(f, annee, lignes_ventilation)
        if a1['refus']:
            return _refus(("" if a1.get('brut') else "Enregistrement refusé : ") + a1['refus'], **a1['extra'])
        cle_teom_pdm, cle_posee, points_enreg = a1['cle_pdm'], a1['cle_posee'], a1['composition']['points']
        saisie_reelle_illisible = False

        if lignes_ventilation:
            ch_reel = a1['composition']['total']
        else:

            _ch_reel_saisi = euros_to_cents_ou_none(f.get('charges_reelles'))
            saisie_reelle_illisible = _ch_reel_saisi is None
            ch_reel = _ch_reel_saisi if _ch_reel_saisi is not None else 0

        _ch_app_brut = f.get('charges_appelees')
        appelees_illisibles = False
        if _ch_app_brut is None or str(_ch_app_brut).strip() == '':
            ch_app = 0
        else:
            _ch_app = euros_to_cents_ou_none(_ch_app_brut)
            appelees_illisibles = _ch_app is None
            ch_app = _ch_app if _ch_app is not None else 0

        total_decompte = euros_to_cents(f.get('total_decompte_syndic') or '0')

        montants_hors_bornes = (
            abs(ch_reel) > _MAX_ENTIER_SQLITE
            or abs(ch_app) > _MAX_ENTIER_SQLITE
            or abs(ch_reel - ch_app) > _MAX_ENTIER_SQLITE
            or abs(total_decompte) > _MAX_ENTIER_SQLITE
            or any(
                abs(lg['montant_total_syndic']) > _MAX_ENTIER_SQLITE
                or abs(lg['quote_part_locataire']) > _MAX_ENTIER_SQLITE
                for lg in lignes_ventilation
            )
        )
        if montants_hors_bornes:
            return _refus(
                "Montant de charges hors limites : la régularisation n'a pas été "
                "enregistrée. Vérifiez les montants saisis.")

        if ch_app < 0:
            return _refus(
                "Les charges appelées ne peuvent pas être négatives : ce montant est "
                "la somme des provisions appelées au locataire sur l'année.")

        if saisie_reelle_illisible:
            return _refus(
                "Le montant des charges réelles est inexploitable : la "
                "régularisation n'a pas été enregistrée. Saisissez un nombre, "
                "sans symbole € ni texte.")
        if appelees_illisibles:
            return _refus(
                "Le montant des charges appelées est inexploitable : la "
                "régularisation n'a pas été enregistrée. Saisissez un nombre, "
                "sans symbole € ni texte.")
        if natures.refus(f, annee):
            return _refus(natures.refus(f, annee))
        if ventilation_illisible:
            return _refus(
                "Montant inexploitable sur la ventilation, poste(s) : "
                f"{', '.join(ventilation_illisible)}. La régularisation n'a pas "
                "été enregistrée. Saisissez des nombres, sans symbole € ni texte.")

        if (ch_reel == 0 and ch_app > 0
                and not _case_cochee(f.get('confirmer_zero'))):

            _nom = _identites([f.get('id_locataire', '')])[0]
            return _refus(
                f"Charges réelles à 0 € pour {_nom} alors que "
                f"{cents_to_euros(ch_app):.2f} € ont été appelés sur l'année : "
                "la régularisation n'a pas été enregistrée. Vérifiez le montant, "
                "ou cochez « Confirmer 0 € » si l'absence de charges est bien "
                "volontaire.")

        _raison_sans_reg = raison_sans_regularisation(f.get('id_locataire', ''))
        if _raison_sans_reg:
            return _refus(_raison_sans_reg, issue=issue_sans_regularisation(f.get('id_locataire', '')))

        date_envoi  = f.get('date_envoi_decompte', '')
        date_reg_str = f.get('date_reg', '')
        delai_legal_respecte = None
        if date_envoi and date_reg_str:
            try:
                from datetime import datetime as _dt
                d_envoi = _dt.strptime(date_envoi, '%Y-%m-%d').date()
                d_reg   = _dt.strptime(date_reg_str, '%Y-%m-%d').date()
                delta   = (d_reg - d_envoi).days
                delai_legal_respecte = delai_decompte_respecte(date_envoi, date_reg_str)
                if delai_legal_respecte == 0:
                    flash(f"⚠ Attention : seulement {delta} jour(s) entre l'envoi du décompte "
                          f"({date_envoi}) et la régularisation ({date_reg_str}). "
                          f"L'article 23 de la loi 89-462 exige un délai minimum d’un mois calendaire. "
                          f"Le locataire pourrait contester cette régularisation.", 'warning')
            except ValueError:
                pass
        elif date_reg_str and not date_envoi:
            flash("⚠ Date d'envoi du décompte non renseignée. L'article 23 de la loi 89-462 "
                  "impose l'envoi d'un décompte détaillé au moins un mois calendaire avant la régularisation.", 'warning')

        _charges_pre_form = f.get('charges_pre_calculee', '')
        charges_appelees_modifiee_manuellement = 0
        if _charges_pre_form not in ('', None):
            try:
                ch_app_pre_cents = euros_to_cents(_charges_pre_form)
                charges_appelees_modifiee_manuellement = 1 if abs(ch_app - ch_app_pre_cents) > 1 else 0
            except (TypeError, ValueError):
                pass

        ecart     = round(ch_reel - ch_app, 2)

        id_reg_test = f"REG-{annee}-{f['id_locataire']}"

        existante = fetchone(
            "SELECT id_reg, statut, ecart, id_locataire, id_syndic, "
            "id_gestionnaire, archive, date_archive, cle_teom_pdm, charges_appelees, "
            "charges_appelees_modifiee_manuellement, date_envoi_decompte "
            "FROM regularisations_charges WHERE id_reg=?",
            (id_reg_test,)
        )

        if dossier_fige(existante) and ch_app == (existante['charges_appelees'] or 0):
            charges_appelees_modifiee_manuellement = existante['charges_appelees_modifiee_manuellement']

        existante_archivee = bool(
            existante and existante['archive'] not in (0, None))
        existante_date_archive = (
            (existante['date_archive'] or '')[:10] if existante_archivee else '')

        if existante_archivee:
            _bloquante = fetchone(
                "SELECT id_reg FROM regularisations_charges "
                "WHERE id_locataire = ? AND annee = ? AND id_reg != ? "
                "AND COALESCE(archive, 0) = 0",
                (f['id_locataire'], annee, id_reg_test))
            if _bloquante:
                return _refus(
                    "Cette régularisation est archivée et l'enregistrer la "
                    "réactiverait — mais une AUTRE régularisation active "
                    f"existe déjà pour ce locataire en {annee} "
                    f"({_bloquante['id_reg']}). Archivez-la d'abord depuis la "
                    "liste, puis revenez ici. Rien n'a été modifié.")

        if existante and existante['id_locataire'] != f['id_locataire']:
            _autre = fetchone(
                "SELECT identite_complete FROM locataires WHERE id_locataire=?",
                (existante['id_locataire'],)
            )
            _nom_autre = _autre['identite_complete'] if _autre else existante['id_locataire']

            flash(f"Régularisation refusée : cet identifiant est déjà utilisé par un autre "
                  f"locataire ({_nom_autre}). Aucune donnée n'a été modifiée.", 'danger')
            if est_navigation_unifiee():
                return reponse_navigation('refus', url_for('locatif.regularisation_liste', annee=annee))
            return rediriger_localement(url_retour_carte() or url_for('locatif.regularisation_liste', annee=annee), url_for('locatif.regularisation_liste', annee=annee))
        if existante and 'confirmer_ecrasement' not in f:

            _reg_existante_detail = get_regularisation(id_reg_test) or {}
            _nb_lignes_existantes = count_regularisation_lignes(id_reg_test)
            _parties_remplacees = []

            _fichier_joint = request.files.get('decompte_syndic_fichier')
            _un_fichier_est_joint = bool(_fichier_joint and _fichier_joint.filename)
            if _reg_existante_detail.get('total_decompte_syndic'):
                _parties_remplacees.append("le MONTANT du décompte syndic")
            if (_reg_existante_detail.get('chemin_decompte_syndic')
                    and _un_fichier_est_joint):
                _parties_remplacees.append("le FICHIER du décompte syndic")
            if _nb_lignes_existantes:
                _parties_remplacees.append(
                    f"la ventilation ({_nb_lignes_existantes} poste"
                    f"{'s' if _nb_lignes_existantes > 1 else ''})")
            if _reg_existante_detail.get('date_reg') or _reg_existante_detail.get('date_envoi_decompte'):
                _parties_remplacees.append("les dates")
            _phrase_notes = phrase_notes(_reg_existante_detail.get('notes') or '', f.get('notes', ''))
            _detail_remplace = (
                ', '.join(_parties_remplacees) if _parties_remplacees
                else "les informations déjà enregistrées")

            _phrase_archive = phrase_archive(existante) if existante_archivee else ''
            flash(
                f"Attention : une régularisation existe déjà pour ce locataire en {annee} "
                f"(écart : {(existante['ecart'] or 0) / 100:+.2f} €, statut : {existante['statut']}). "
                f"Après confirmation, l'enregistrement REMPLACERA {_detail_remplace}."
                f"{_phrase_archive}{_phrase_notes}{phrase_statut(existante['statut'], f.get('statut'))} Consultez la régularisation existante "
                "avec le lien ci-dessous avant de confirmer.", 'warning')
            return render_operations('regularisation_form.html',
                                   carte_etat_saisie='confirmation',
                                   locataires=locataires, annees=annees,
                                   pre_loc=f['id_locataire'], pre_annee=str(annee),
                                   charges_pre=cents_to_euros(ch_app),
                                   charges_appelees_aff=f.get('charges_appelees', ''),
                                   ecart_pre=cents_to_euros(ecart),
                                   charges_pre_recalcul=cents_to_euros(
                                       calcul_charges_appelees(f['id_locataire'], str(annee))),
                                   charges_pre_detail=detail_charges_appelees(f['id_locataire'], str(annee)),
                                   doublon_existant=True,
                                   **contexte_proposition_charges(f['id_locataire'], annee, f.get('cle_teom', '')),
                                   **provisions_du_dossier(f['id_locataire'], annee),
                                   phrases_annee=phrases_d_annee(annee, est_parti(f['id_locataire'])),

                                   saisie_archivee=existante_archivee,
                                   tiers_hors_liste=tiers_hors_liste,
                                   decompte_existant=decompte_existant,
                                   saisie_date_archive=existante_date_archive,
                                   postes=POSTES_CHARGES_RECUPERABLES_STANDARD,
                                   postes_libelles=dict(POSTES_CHARGES_RECUPERABLES_STANDARD),
                                   gemma_actif=_gemma_est_actif(),
                                   syndics=syndics,
                                   gestionnaires=gestionnaires,

                                   lignes_existantes=(
                                       lignes_ventilation
                                       if _case_cochee(f.get('ventilation_geree'))
                                       else get_regularisation_lignes(id_reg_test)),
                                   ventilation_loc=f.get('id_locataire', ''),
                                   ventilation_annee=str(annee),

                                   saisie_source_loc=f.get('saisie_source_loc', ''),
                                   saisie_source_annee=f.get('saisie_source_annee', ''),
                                   id_syndic_charge=f.get('id_syndic_charge', ''),
                                   id_gestionnaire_charge=f.get('id_gestionnaire_charge', ''),

                                   fiche_vide_signalee=f.get('fiche_vide_signalee', ''),
                                   saisie=f)

        _id_loc_reg = f.get('id_locataire', '')
        _loc_pour_reg = fetchone("SELECT id_bien_affecte FROM locataires WHERE id_locataire=?",
                                  (_id_loc_reg,))
        _id_bien_reg = _loc_pour_reg['id_bien_affecte'] if _loc_pour_reg else None

        _id_reg_check = f"REG-{annee}-{_id_loc_reg}"
        nb_justificatifs = fetchone("""
            SELECT COUNT(*) as n FROM documents
            WHERE (type_entite = 'regularisation' AND id_entite = ?)
               OR (type_entite = 'depense' AND id_entite IN (
                   SELECT id_depense FROM depenses
                   WHERE id_bien = ? AND strftime('%Y', date_depense) = ?
               ))
        """, (_id_reg_check, _id_bien_reg or '', str(annee)))
        if nb_justificatifs and nb_justificatifs['n'] == 0:
            flash("Attention : aucun justificatif n'est lié à cette régularisation. "
                  "Le locataire a le droit d'exiger les pièces justificatives "
                  "(art. 23 loi 89-462). Pensez à les joindre.", 'warning')

        if lignes_ventilation and total_decompte:
            somme_qp = sum(lg['quote_part_locataire'] for lg in lignes_ventilation)
            ecart_coherence = abs(total_decompte - somme_qp)
            if ecart_coherence > 100:
                flash(
                    f"Cohérence : écart de {ecart_coherence / 100:.2f} € entre le total "
                    f"du décompte syndic saisi et la somme ventilée par poste. "
                    f"Vérifiez que tous les postes sont bien intégrés.",
                    'warning'
                )

        id_syndic_form    = (f.get('id_syndic') or '').strip() or None
        id_gest_form      = (f.get('id_gestionnaire') or '').strip() or None

        if id_syndic_form and id_gest_form:
            return _refus(
                "Une régularisation ne peut être liée qu'à un syndic OU à un gestionnaire, pas aux deux.")

        _id_syndic_historique = existante['id_syndic'] if existante else None
        _id_gestionnaire_historique = existante['id_gestionnaire'] if existante else None
        _syndic_nouvellement_choisi = (
            id_syndic_form is not None
            and id_syndic_form != _id_syndic_historique)
        _gest_nouvellement_choisi = (
            id_gest_form is not None
            and id_gest_form != _id_gestionnaire_historique)
        if (id_syndic_form and _syndic_nouvellement_choisi
                and not _syndic_actif_rattache_au_bien(id_syndic_form, _id_bien_reg or '')):
            return _refus(
                "Régularisation refusée : le syndic sélectionné n'est pas rattaché au bien du locataire. "
                + _geste_tiers_non_rattache('syndic', id_syndic_form,
                                            _id_bien_reg or ''))
        if (id_gest_form and _gest_nouvellement_choisi
                and not _gestionnaire_actif_rattache_au_bien(id_gest_form, _id_bien_reg or '')):
            return _refus(
                "Régularisation refusée : le gestionnaire sélectionné n'est pas rattaché au bien du locataire. "
                + _geste_tiers_non_rattache('gestionnaire', id_gest_form,
                                            _id_bien_reg or ''))

        if _temoins_couple_absents and not existante and (
                f.get('statut', 'A régulariser') != 'A régulariser'
                or (f.get('notes') or '').strip()
                or (f.get('date_reg') or '').strip()
                or (f.get('date_envoi_decompte') or '').strip()
                or total_decompte != 0
                or id_syndic_form
                or id_gest_form):
            flash(
                "Aucune régularisation n'a été rechargée pour ce locataire et cette année à "
                "l'ouverture du formulaire, et pourtant certains champs (statut, notes, "
                "dates, décompte syndic, syndic ou gestionnaire) sont déjà renseignés. Rien "
                "n'a été effacé automatiquement : vérifiez qu'ils correspondent bien à ce "
                "dossier avant de valider.",
                'warning'
            )

        _fiche_deja_signalee = f.get('fiche_vide_signalee') == '1'
        _fiche_totalement_vide = (
            (_couple_a_change or _fiche_deja_signalee)
            and not existante
            and ch_app == 0
            and ch_reel == 0
            and not lignes_ventilation
            and f.get('statut', 'A régulariser') == 'A régulariser'
            and not (f.get('notes') or '').strip()
            and not (f.get('date_reg') or '').strip()
            and not (f.get('date_envoi_decompte') or '').strip()
            and total_decompte == 0

        )
        if _fiche_totalement_vide and not _case_cochee(f.get('confirmer_fiche_vide')):
            _nom_vide = _identites([f.get('id_locataire', '')])[0]
            return _refus(
                f"Aucune donnée ne resterait pour {_nom_vide} en {annee} après la "
                "neutralisation du changement de dossier : ni charges, ni ventilation, ni "
                "date, ni note. Un syndic ou un gestionnaire encore rattaché au bien ne "
                "compte pas comme une donnée d'exercice. Enregistrer maintenant créerait une "
                "régularisation entièrement vide, qui masquerait ce locataire dans le "
                "tableau « Locataires sans régularisation » sans rien corriger. Cochez "
                "« Confirmer l'enregistrement d'une fiche vide » si c'est bien volontaire.",
                'warning',
                fiche_vide_a_confirmer=True,
                fiche_vide_signalee='1',
            )

        fichier_syndic = request.files.get('decompte_syndic_fichier')
        try:
            nom_affiche_syndic, chemin_syndic = save_uploaded_file(
                fichier_syndic, 'regularisation', id_reg_test)
        except RefusMetier as refus_fichier:

            return _refus(message_pour_utilisateur(refus_fichier))

        try:

            if existante and 'confirmer_ecrasement' in f:
                execute("""UPDATE regularisations_charges SET
                    annee=?, id_locataire=?, charges_appelees=?, charges_reelles=?,
                    ecart=?, statut=?, date_reg=?, notes=?, date_envoi_decompte=?,
                    total_decompte_syndic=?,
                    chemin_decompte_syndic=CASE WHEN ? != '' THEN ? ELSE chemin_decompte_syndic END,
                    id_syndic=?, id_gestionnaire=?,
                    delai_legal_respecte=?, charges_appelees_modifiee_manuellement=?,
                    cle_teom_pdm=?, archive=0, date_archive=''
                    WHERE id_reg=?""",
                    (annee, f['id_locataire'], ch_app, ch_reel, ecart,
                     f.get('statut', 'A régulariser'), f.get('date_reg', ''),
                     f.get('notes', ''), f.get('date_envoi_decompte', ''),
                     total_decompte,
                     chemin_syndic or '', chemin_syndic or '',
                     id_syndic_form, id_gest_form,
                     delai_legal_respecte, charges_appelees_modifiee_manuellement,
                     cle_teom_pdm if cle_posee else existante['cle_teom_pdm'],
                     id_reg_test))

                if existante_archivee:

                    enregistrer_action(
                        'REACTIVER', 'regularisation', id_reg_test,
                        "Régularisation réactivée depuis le formulaire de "
                        "saisie (elle était archivée)")
                    flash(f'Régularisation mise à jour et RÉACTIVÉE (elle était '
                          f'archivée). Écart : {ecart / 100:+.2f} €', 'success')
                else:
                    flash(f'Régularisation mise à jour. Écart : {ecart / 100:+.2f} €', 'success')
            else:
                execute("""INSERT INTO regularisations_charges
                           (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                            ecart, statut, date_reg, notes, date_envoi_decompte,
                            total_decompte_syndic, chemin_decompte_syndic,
                            id_syndic, id_gestionnaire,
                            delai_legal_respecte, charges_appelees_modifiee_manuellement,
                            cle_teom_pdm)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (id_reg_test, annee, f['id_locataire'], ch_app, ch_reel, ecart,
                         f.get('statut', 'A régulariser'), f.get('date_reg', ''),
                         f.get('notes', ''), f.get('date_envoi_decompte', ''),
                         total_decompte, chemin_syndic or '',
                         id_syndic_form, id_gest_form,
                         delai_legal_respecte, charges_appelees_modifiee_manuellement,
                         cle_teom_pdm if cle_posee else None))

                log_action('Création', 'regularisation', id_reg_test, f"Annee {annee}, écart {ecart / 100:+.2f} €")
                flash(f'Régularisation enregistrée. Écart : {ecart / 100:+.2f} €', 'success')
            for _p in points_enreg:
                if _p['niveau'] == 'bloquant':
                    flash(_p['message'], 'warning')

            if ch_reel < 0:
                _nom_loc = _identites([f['id_locataire']])[0]
                flash(
                    f"Montant de charges réelles NÉGATIF enregistré pour : {_nom_loc}. "
                    "La saisie a bien été conservée — vérifiez qu'il s'agit bien d'un "
                    "avoir ou d'un remboursement exceptionnel, et non d'une erreur de signe.",
                    'warning',
                )

            if lignes_ventilation or (existante and _case_cochee(f.get('ventilation_geree'))):
                save_regularisation_lignes(id_reg_test, lignes_ventilation)
            if lignes_ventilation:

                _enregistrer_corrections_gemma_si_possible(
                    id_reg=id_reg_test,
                    nom_fichier_source=nom_affiche_syndic or '',
                    propositions_json=f.get('gemma_propositions_json', ''),
                    lignes_finales=lignes_ventilation,
                )

            if nom_affiche_syndic and chemin_syndic:

                from db.core import get_db_context  # noqa: PLC0415
                id_doc = f"DOC-{uuid.uuid4().hex[:10].upper()}"
                with get_db_context(commit=True) as _conn_doc:
                    _conn_doc.execute(
                        """UPDATE documents SET archive = 1, date_archive = ?
                           WHERE type_entite = 'regularisation'
                             AND id_entite = ?
                             AND type_document = 'Décompte syndic'
                             AND COALESCE(archive, 0) = 0""",
                        (date.today().isoformat(), id_reg_test))

                    if _chemin_dec and _chemin_dec != chemin_syndic:
                        _deja_ref = _conn_doc.execute(
                            "SELECT 1 FROM documents "
                            "WHERE type_entite = 'regularisation' "
                            "AND chemin_fichier = ? LIMIT 1",
                            (_chemin_dec,)).fetchone()
                        if not _deja_ref:
                            _nom_orphelin = _chemin_dec.replace('\\', '/').rsplit('/', 1)[-1]
                            _conn_doc.execute(
                                """INSERT INTO documents
                                   (id_document, type_entite, id_entite,
                                    type_document, nom_fichier, date_emission,
                                    statut, notes, chemin_fichier, nom_affiche,
                                    archive, date_archive)
                                   VALUES (?,?,?,?,?,?,?,?,?,?,1,?)""",
                                (f"DOC-{uuid.uuid4().hex[:10].upper()}",
                                 'regularisation', id_reg_test,
                                 'Décompte syndic', _nom_orphelin,
                                 date.today().isoformat(), 'Valide',
                                 "Decompte precedent, sans ligne documents "
                                 "d'origine : trace creee a l'archivage pour "
                                 "que le fichier reste reference.",
                                 _chemin_dec, _nom_orphelin,
                                 date.today().isoformat()))
                    _conn_doc.execute(
                        """INSERT INTO documents
                           (id_document, type_entite, id_entite, type_document,
                            nom_fichier, date_emission, statut, notes,
                            chemin_fichier, nom_affiche)
                           VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (id_doc, 'regularisation', id_reg_test,
                         'Décompte syndic',
                         nom_affiche_syndic,
                         date.today().isoformat(),
                         'Valide',
                         f"Décompte syndic {annee} — uploadé via formulaire régularisation",
                         chemin_syndic,
                         nom_affiche_syndic))

            _alerte_envoi = alerte_detail_incomplet(id_reg_test)
            if _alerte_envoi:
                flash(_alerte_envoi, 'warning')

            if est_navigation_unifiee():
                return reponse_navigation('succes', nav_url('locatif.regularisation_rapprochement',
                    id_reg=id_reg_test, nav_conserver_retour=True))
            return rediriger_localement(url_retour_carte() or url_for('locatif.regularisation_rapprochement', id_reg=id_reg_test), url_for('locatif.regularisation_rapprochement', id_reg=id_reg_test))

        except Exception as e:
            logging.error("Erreur enregistrement régularisation : %s", e, exc_info=True)
            flash_resultat_a_verifier()
            return _reaffichage_saisie(carte_etat_saisie='a_verifier',
                carte_verification_url=url_for('locatif.regularisation_rapprochement', id_reg=id_reg_test))

    _charges_reelles_get = (saisie.get('charges_reelles', 0) if saisie else 0) or 0
    ecart_pre_get = round(_charges_reelles_get - charges_pre, 2)

    saisie_archivee = bool(saisie and saisie.get('archive') not in (0, None))
    return render_operations('regularisation_form.html',
                           saisie_archivee=saisie_archivee,
                           **provisions_du_dossier(pre_loc, pre_annee),
                           phrases_annee=phrases_d_annee(pre_annee, est_parti(pre_loc)),
                           tiers_hors_liste=tiers_hors_liste,
                           decompte_existant=decompte_existant,
                           saisie_date_archive=(
                               (saisie.get('date_archive') or '')[:10]
                               if saisie else ''),
                           locataires=locataires, annees=annees,
                           pre_loc=pre_loc, pre_annee=pre_annee,
                           **contexte_proposition_charges(pre_loc, pre_annee),
                           charges_pre=charges_pre,
                           ecart_pre=ecart_pre_get,
                           charges_pre_recalcul=charges_pre_recalcul,
                           charges_pre_detail=charges_pre_detail,
                           doublon_existant=False,
                           postes=POSTES_CHARGES_RECUPERABLES_STANDARD,
                           gemma_actif=_gemma_est_actif(),
                           syndics=syndics,
                           gestionnaires=gestionnaires,
                           postes_libelles=dict(POSTES_CHARGES_RECUPERABLES_STANDARD),
                           lignes_existantes=lignes_existantes,

                           ventilation_loc=pre_loc,
                           ventilation_annee=str(pre_annee),

                           saisie_source_loc=saisie_source_loc,
                           saisie_source_annee=saisie_source_annee,
                           id_syndic_charge=id_syndic_charge,
                           id_gestionnaire_charge=id_gestionnaire_charge,

                           fiche_vide_signalee='',

                           saisie=saisie)

@bp.route('/regularisation/charges_auto')
def regularisation_charges_auto():
    """Documentation retirée de la version publique."""
    id_loc = request.args.get('locataire','')
    annee  = request.args.get('annee','')
    if id_loc and annee:
        montant = calcul_charges_appelees(id_loc, annee)
        detail  = detail_charges_appelees(id_loc, annee)
        ctx = contexte_proposition_charges(id_loc, annee, request.args.get('cle_teom'))
        return jsonify({'charges_appelees': montant, 'detail': detail, 'cle_teom_saisie': ctx['cle_teom_saisie'],
                        **provisions_du_dossier(id_loc, annee),
                        'proposition_html': render_template('regularisation_proposition.html', **ctx)})
    return jsonify({'charges_appelees': 0, 'detail': []})

@bp.route('/regularisation/<id_reg>/supprimer', methods=['POST'])
def regularisation_supprimer(id_reg):
    """Documentation retirée de la version publique."""
    reg = get_regularisation(id_reg)
    if not reg:
        flash(
            f"Régularisation {id_reg} introuvable : elle a pu être supprimée "
            "ou l'identifiant est incorrect.",
            'warning'
        )
        return redirect(url_for('locatif.regularisation_liste'))
    try:
        archiver_dossier_sans_paiement(id_reg)
        enregistrer_action(
            'ARCHIVER', 'regularisation', id_reg, "Régularisation archivée"
        )
        flash("Régularisation archivée avec succès.", 'success')
    except RefusMetier as refus:
        flash(message_pour_utilisateur(refus), 'warning')
    except sqlite3.OperationalError as exc:
        logging.error(
            "regularisation_supprimer(%s) : OperationalError=%s", id_reg, exc
        )
        flash(
            "Impossible d'archiver cette régularisation (erreur base de "
            "données). Si le problème persiste, contactez l'administrateur.",
            'danger'
        )
    except Exception as exc:  # pragma: no cover - defensif
        logging.error(
            "regularisation_supprimer(%s) : erreur inattendue=%s", id_reg, exc
        )
        flash(
            "Une erreur inattendue est survenue lors de l'archivage de la "
            "régularisation.",
            'danger'
        )
    return redirect(url_for('locatif.regularisation_liste', annee=reg['annee']))

@bp.route('/regularisation/<id_reg>/rapprochement', methods=['GET'])
def regularisation_rapprochement(id_reg):
    """Documentation retirée de la version publique."""
    return _page_rapprochement_regularisation(id_reg)

@bp.route('/regularisation/<id_reg>/generer_depense', methods=['POST'])
def regularisation_generer_depense(id_reg):
    """Documentation retirée de la version publique."""
    reg = get_regularisation(id_reg)
    if not reg:
        abort(404)

    if request.form.get('confirmer') != '1':
        flash("Confirmation requise pour générer la dépense déductible.", 'warning')
        return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg))

    ok, message, id_depense = generer_depense_pour_regularisation(id_reg)
    if ok:
        flash(message, 'success')
    else:
        flash(message, 'warning')
    return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg))

@bp.route('/regularisation/<id_reg>/rapprochement/proposer', methods=['POST'])
def regularisation_rapprochement_proposer(id_reg):
    """Documentation retirée de la version publique."""
    reg = get_regularisation(id_reg)
    if not reg:
        abort(404)

    try:
        candidats = proposer_rapprochements_auto(id_reg)
    except Exception:
        logging.exception("rapprochement_proposer(%s)", id_reg)
        return jsonify({'erreur': MESSAGE_ERREUR_INTERNE, 'candidats': []}), 500

    return jsonify({'candidats': candidats, 'nb': len(candidats)})

@bp.route('/regularisation/<id_reg>/rapprochement/creer', methods=['POST'])
def regularisation_rapprochement_creer(id_reg):
    """Documentation retirée de la version publique."""
    reg = get_regularisation(id_reg)
    if not reg:
        abort(404)

    type_flux        = (request.form.get('type_flux') or '').strip()
    id_flux          = (request.form.get('id_flux') or '').strip()
    methode          = (request.form.get('methode') or 'manuel').strip()
    notes            = (request.form.get('notes') or '').strip()
    montant_centimes, score, refus = lire_montant_et_score(request.form)
    if refus:
        flash(refus, 'danger')
        return _page_rapprochement_regularisation(id_reg, saisie=request.form.to_dict(flat=True))

    try:
        id_rappr = creer_rapprochement(
            id_reg=id_reg,
            type_flux=type_flux,
            id_flux=id_flux,
            montant_centimes=montant_centimes,
            methode=methode,
            score=score,
            notes=notes,
        )
        flash(f"Rapprochement #{id_rappr} créé avec succès.", 'success')
    except ValueError as exc:
        flash(message_pour_utilisateur(exc), 'warning')
    except Exception as exc:
        logging.error("rapprochement_creer(%s) : %s", id_reg, exc)
        flash("Erreur lors de la création du rapprochement.", 'danger')

    return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg))

@bp.route('/regularisation/<id_reg>/rapprochement/<int:id_rappr>/valider', methods=['POST'])
def regularisation_rapprochement_valider(id_reg, id_rappr):
    """Documentation retirée de la version publique."""
    try:
        if noter_avant_validation(id_reg, id_rappr, request.remote_addr or ''):
            flash("Paiement de la régularisation noté.", 'success')
    except RefusMetier as refus:
        flash(message_pour_utilisateur(refus), 'warning')
        return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg))
    ok = valider_rapprochement(id_rappr)
    if ok:
        flash("Rapprochement validé.", 'success')
    else:
        flash("Rapprochement introuvable.", 'warning')
    return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg))

@bp.route('/regularisation/<id_reg>/rapprochement/<int:id_rappr>/supprimer', methods=['POST'])
def regularisation_rapprochement_supprimer(id_reg, id_rappr):
    """Documentation retirée de la version publique."""
    try:
        ok = supprimer_rapprochement(id_rappr)
    except Exception as exc:

        from db.operations import AnnulationEchouee  # noqa: PLC0415
        logging.error("rapprochement_supprimer(%s) : %s", id_rappr, exc, exc_info=True)
        if isinstance(exc, AnnulationEchouee):
            flash("Le rapprochement n'a pas été supprimé : l'enregistrement a échoué et rien n'a été modifié. Vous pouvez réessayer.", 'danger')
        else:
            flash_resultat_a_verifier()
        return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg))
    if ok:
        flash("Rapprochement supprimé.", 'success')
    else:
        flash("Rapprochement introuvable.", 'warning')
    return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg))

@bp.route('/regularisation/<id_reg>/rapprochement/ignorer', methods=['POST'])
def regularisation_rapprochement_ignorer(id_reg):
    """Documentation retirée de la version publique."""
    ok = ignorer_regularisation(id_reg)
    if ok:
        flash("Régularisation marquée comme ignorée (hors scope rapprochement).", 'info')
    else:
        flash("Régularisation introuvable.", 'warning')
    return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg))

@bp.route('/regularisation/<id_reg>/rapprochement/recalculer', methods=['POST'])
def regularisation_rapprochement_recalculer(id_reg):
    """Documentation retirée de la version publique."""
    try:
        nouveau_statut = calculer_statut_consolide(id_reg)
        flash(f"Statut rapprochement recalculé : {nouveau_statut}.", 'info')
    except Exception as exc:
        logging.error("recalculer_statut(%s) : %s", id_reg, exc)
        flash("Erreur lors du recalcul.", 'danger')
    return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg))

@bp.route('/regularisation/auto_fill_tiers')
def regularisation_auto_fill_tiers():
    """Documentation retirée de la version publique."""
    id_locataire = request.args.get('id_locataire', '').strip()
    if not id_locataire:
        return jsonify({'id_syndic': '', 'id_gestionnaire': ''})
    loc = fetchone(
        "SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?",
        (id_locataire,)
    )
    if not loc or not loc.get('id_bien_affecte'):
        return jsonify({'id_syndic': '', 'id_gestionnaire': ''})
    tiers = get_auto_fill_tiers_pour_bien(loc['id_bien_affecte'])
    return jsonify(tiers)

@bp.route('/syndics/<id_syndic>/regularisations')
def syndic_regularisations(id_syndic):
    """Documentation retirée de la version publique."""
    return redirect(url_for('locatif.regularisation_liste', id_syndic=id_syndic))

@bp.route('/gestionnaires/<id_gestionnaire>/regularisations')
def gestionnaire_regularisations(id_gestionnaire):
    """Documentation retirée de la version publique."""
    return redirect(url_for('locatif.regularisation_liste', id_gestionnaire=id_gestionnaire))

_MAX_ENTIER_SQLITE = 9_223_372_036_854_775_807

_ANNEE_MIN, _ANNEE_MAX = 1900, 2200

def _annee_plausible(valeur, defaut):
    """Documentation retirée de la version publique."""
    annee = safe_int(valeur, None)
    if annee is None or not (_ANNEE_MIN <= annee <= _ANNEE_MAX):
        return defaut
    return annee

def _centimes_reelles(valeur):
    """Documentation retirée de la version publique."""
    cents = euros_to_cents_ou_none(valeur)
    if cents is None or abs(cents) > _MAX_ENTIER_SQLITE:
        return None
    return cents

def _centimes_appelees(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None or str(valeur).strip() == '':
        return 0
    v = safe_float(valeur, None)
    if v is None or abs(v) > _MAX_ENTIER_SQLITE:
        return None
    return int(v)

def _case_cochee(valeur):
    """Documentation retirée de la version publique."""
    return str(valeur or '').strip().lower() in ('1', 'on', 'true', 'oui')

def _identites(ids_locataires):
    """Documentation retirée de la version publique."""
    noms = []
    for id_loc in ids_locataires:
        loc = fetchone(
            "SELECT identite_complete FROM locataires WHERE id_locataire = ?",
            (id_loc,),
        )
        noms.append(loc['identite_complete'] if loc else id_loc)
    return noms

@bp.route('/regularisation/<id_reg>/notice')
def regularisation_notice(id_reg):
    """Documentation retirée de la version publique."""
    from database import get_regularisation, get_locataire_pour_avis
    from services.documents_regularisation import (avertissement_deja_remis, contexte_documents,
                                                   phrase_societe_incomplete)
    reg = get_regularisation(id_reg)
    if not reg:
        abort(404)
    loc = get_locataire_pour_avis(reg['id_locataire'])
    mention = contexte_document(loc)
    societe = fetchone("SELECT * FROM societes WHERE id_societe=?", ((loc or {}).get('id_societe', ''),))
    documents = dict(contexte_documents(reg, loc), societe=societe,
                     avertissement_remis=avertissement_deja_remis(reg, loc),
                     societe_incomplete=phrase_societe_incomplete(societe))
    today = date.today().strftime('%d/%m/%Y')
    from services.delais_regularisation import date_minimale_regularisation
    minimum = date_minimale_regularisation(reg.get('date_envoi_decompte'))
    date_exigible = minimum
    if minimum and reg.get('date_reg'):
        try:
            date_prevue = date.fromisoformat(reg['date_reg'])
            date_exigible = max(minimum, date_prevue)
        except ValueError:
            pass
    return render_template('regularisation_notice.html', reg=reg, loc=loc,
                           today=today, **mention, **documents,
                           date_exigible=date_exigible.strftime('%d/%m/%Y') if date_exigible else None)

@bp.route('/regularisation/gemma/analyser', methods=['POST'])
def regularisation_gemma_analyser():
    """Documentation retirée de la version publique."""
    import os as _os
    import tempfile as _tempfile

    if not _gemma_est_actif():
        from services.lecture_ia import PHRASE_A_VENIR
        return jsonify({
            'statut': 'erreur',
            'erreur': PHRASE_A_VENIR + ' : complétez les champs.',
            'lignes': [],
        }), 503

    fichier = request.files.get('decompte_syndic_fichier')
    if not fichier or not getattr(fichier, 'filename', ''):
        return jsonify({
            'statut': 'erreur',
            'erreur': 'Aucun fichier transmis. Uploadez un PDF de decompte syndic.',
            'lignes': [],
        }), 400

    ext = (fichier.filename.rsplit('.', 1)[-1] or '').lower() if '.' in fichier.filename else ''
    if ext not in ('pdf', 'jpg', 'jpeg', 'png', 'tiff'):
        return jsonify({
            'statut': 'erreur',
            'erreur': f"Format non supporte ({ext}). Utilisez PDF ou image.",
            'lignes': [],
        }), 400

    from services.gemma_client import GemmaClient

    port_str = (get_parametre('gemma_port', '8081') or '8081').strip()
    try:
        port_val = int(port_str)
    except ValueError:
        port_val = 8081
    client = GemmaClient(base_url=f'http://127.0.0.1:{port_val}')

    chemin_tmp = None
    try:
        suffixe = f'.{ext}' if ext else '.pdf'
        with _tempfile.NamedTemporaryFile(
            delete=False, suffix=suffixe, prefix='gemma_regul_'
        ) as tmp:
            fichier.save(tmp.name)
            chemin_tmp = tmp.name
        resultat = client.extraire_decompte_syndic(chemin_tmp)
    except Exception:  # noqa: BLE001
        logging.exception("regularisation_gemma_analyser")
        return jsonify({
            'statut': 'erreur',
            'erreur': MESSAGE_ERREUR_INTERNE,
            'lignes': [],
        }), 500
    finally:
        if chemin_tmp and _os.path.exists(chemin_tmp):
            try:
                _os.remove(chemin_tmp)
            except OSError:
                pass

    return jsonify(resultat), 200

@bp.route('/regularisation/<id_reg>/decompte/pdf')
def regularisation_decompte_pdf(id_reg):
    """Documentation retirée de la version publique."""
    from database import get_regularisation, get_locataire_pour_avis
    from db.core import fetchone as core_fetchone
    from pdf_service import calculer_code_verification, generer_qr_authenticite
    from services.documents_regularisation import contexte_documents
    reg = get_regularisation(id_reg)
    if not reg:
        abort(404)
    lignes = get_regularisation_lignes(id_reg)

    lignes_recup = [lg for lg in lignes if lg['recuperable'] == 1]
    total_recup = sum(int(lg['quote_part_locataire'] or 0) for lg in lignes_recup)

    if lignes_recup and not reg.get('detail_source'):
        logging.warning(
            "regularisation_decompte_pdf(%s) : ventilation incoherente "
            "(somme des lignes recuperables=%s, charges_reelles=%s) — tableau "
            "par poste NON imprime sur la piece du locataire",
            id_reg, total_recup, int(reg.get('charges_reelles') or 0),
        )
    loc = get_locataire_pour_avis(reg['id_locataire'])
    mention = contexte_document(loc)
    mention.pop('avertissement_regularisation')

    societe = None
    if loc:
        societe = fetchone("SELECT * FROM societes WHERE id_societe=?",
                           (loc.get('id_societe', ''),))
    today = date.today().strftime('%d/%m/%Y')
    donnees_qr = {
        'type': 'decompte_regularisation_charges',
        'id': id_reg,
        'id_locataire': reg.get('id_locataire', ''),
        'annee': reg.get('annee', ''),

        'charges_appelees': round(float(reg.get('charges_appelees', 0) or 0) / 100, 2),
        'charges_reelles': round(float(reg.get('charges_reelles', 0) or 0) / 100, 2),
        'ecart': round(float(reg.get('ecart', 0) or 0) / 100, 2),
        'date_generation': today,
    }
    base_url = request.url_root.rstrip('/')
    qr_base64 = generer_qr_authenticite(donnees_qr, current_app.secret_key, base_url)
    code_verification = calculer_code_verification(donnees_qr, current_app.secret_key)
    html = render_template(
        'regularisation_decompte_locataire_pdf.html',
        reg=reg, lignes=lignes, loc=loc, societe=societe, today=today,
        qr_base64=qr_base64, code_verification=code_verification,
        **mention, **contexte_documents(reg, loc),
    )
    try:
        from xhtml2pdf import pisa
        import io
        import pdf_service
        buf = io.BytesIO()
        html = pdf_service.remplir_cases_vides(html)
        pisa.CreatePDF(html.encode('utf-8'), dest=buf, encoding='utf-8')
        buf.seek(0)
        nom_loc = (loc.get('identite_complete') or id_reg).replace(' ', '_')
        filename = f"Decompte_charges_{reg.get('annee', '')}_{nom_loc}.pdf"
        return send_file(buf, mimetype='application/pdf', as_attachment=True, download_name=filename)
    except Exception as e:
        logging.error(f"regularisation_decompte_pdf({id_reg}) : erreur PDF : {e}", exc_info=True)
        flash("Impossible de générer le PDF. Vérifiez que xhtml2pdf est installé.", 'danger')
        return redirect(url_for('locatif.regularisation_liste'))
