"""Documentation retirée de la version publique."""
from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, send_from_directory

from database import (
    get_societes, get_biens, get_locataires, get_flux, get_annees_flux,
    get_synthese_fiscale, get_synthese_fiscale_v2,

    generer_export_fiscal, get_rentabilite_biens,
    REGIMES_FISCAUX, CASES_2044, CASES_2042_FONCIER,
    enregistrer_action, fetchall,

    get_synthese_2044,

    get_synthese_2072, points_provisoires_2072, LIGNES_2072, get_associe, get_associes,

    _REGIMES_AMORTISSABLES,

    get_tva_collectee_lmnp,

    get_crl_societe,
)

from db.gestion_deleguee import get_totaux_versements_gestionnaire_annee
from db.fiscal._commun import est_frais_bancaire_au_forfait
from db.fiscal.par_regime import regimes_contradictoires

from db.fiscal import (
    get_reintegration_copro,
    reintegration_copro_existe,
    enregistrer_reintegration_copro,
    calculer_proposition_reintegration_copro,
    empreinte_acquittement_qp_nr,
    acquitter_qp_nr_nulles,
    revenir_sur_acquittement_qp_nr,
)
import io
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file, euros_to_cents_ou_none
from services.export_fiscal_service import valeur_case_fiscale_en_euros

from services.preparation_fiscale_assistee import (
    get_preparation_fiscale_assistee,
    resumer_statuts_toutes_societes,
)
import os, re, logging, secrets
from datetime import date, datetime, timedelta

from routes.comptabilite import _vc05_cibles, _vc05_contexte, _vc05_refus, _vc05_incertain
from services.carte_interne import est_carte_interne
from db.plancher import annee_plancher, libelle_plancher
from db.fiscal.tva_lmnp import get_tva_collectee_lmnp_debits
from db.entites import get_societe
from db.tva_exigibilite import (exigibilite_tva, variantes_a_montrer, ecarts_ca3_de_la_societe, societe_concernee_tva,
                                LIBELLES_EXIGIBILITE)
from modules import module_actif, ENDPOINT_ECRAN_MODULES
from db import is_taux_reduit, journal_clotures
from db.fiscal_preparation import regime_effectif
from db.fiscal import d2065_balance
from services import liasse_is_ecran
from db.faits_declares import periode_annuelle
from db.fiscal.controle_liasse import controle_pour_ecran
from routes.controle_liasse import EXCEPTIONS_DU_CONTROLE, texte_etat, texte_recu
from services.comptes_exercices import lister_exercices_comptables
from werkzeug.routing import BuildError
from db.core import get_db_context
from services.ecart_pret_depose import depot_de_l_annee
from db.fiscal.moteur_ir import resultat_ir, point_parts_incoherentes
from db.fiscal.associes import parts_a_corriger
from db.fonds_travaux_copro import (
    PartFondsInvalide, ReponseFondsInvalide, enregistrer_parts_fonds_travaux, enregistrer_reponse_fonds_229_deposee,
    etat_depot_fonds, reponse_fonds_229_deposee, reponse_valide,
)
from db.fiscal.refs_2072 import base_p229_n1
from db.repartition import RepartitionRefusee
from services.refus_metier import message_pour_utilisateur
from db.cles_repartition import (
    archiver_cle, biens_admis_dans_une_cle, biens_hors_cadre_des_cles, changements_apres_depot, choisir_cle, creer_cle, description_choix_cle, description_reponse_immeuble,
    lire_cles, modifier_cle, pourcentage_affiche, repondre_immeuble, REFUS_LOGEMENT_OFFERT,
)

LIBELLE_LIEN_MISE_EN_LOCATION = "Indiquer la date de mise en location"
from db.declarations_deposees import date_fr as _date_fr_depot
from helpers import montant_fr as _montant_fr_fonds
from db.formes_juridiques import (nature_fiscale_entite, entite_depose_2072, formulaire_revenus_fonciers, A_CONFIRMER,
                                  SOCIETE_CIVILE)
from db.fiscal.emprunts_fiscal import biens_couverts
from db.constats_charges import (
    carte_constats, enregistrer_constat, retirer_constat, lire_montant_saisi, ConstatInvalide,
)

bp = Blueprint('fiscal', __name__)

def _annee_par_defaut():
    """Documentation retirée de la version publique."""
    from db import revision_irl
    return max(revision_irl.aujourdhui().year - 1, annee_plancher())

def _lire_annee(brut):
    """Documentation retirée de la version publique."""
    try:
        return int(brut)
    except (TypeError, ValueError):
        return _annee_par_defaut()

def _message_avant_demarrage(annee_int):
    """Documentation retirée de la version publique."""
    if annee_int >= annee_plancher():
        return None
    return (f"Le logiciel ne contient pas de données avant le {libelle_plancher()} : "
            "cette année ne peut pas être déclarée depuis le logiciel.")

def _page_avant_demarrage(titre, annee_int, message, id_societe='', retour=None):
    """Documentation retirée de la version publique."""
    return render_template(
        'fiscal_avant_demarrage.html',
        **_vc05_contexte(titre, annee_int, id_societe or None, fixer=bool(id_societe),
                         retour=retour or url_for('fiscal.fiscal_hub')),
        titre=titre, annee=str(annee_int), annees=get_annees_flux(), message=message,
        id_societe=id_societe or '', annee_plancher=annee_plancher())

@bp.route('/rentabilite')
def rentabilite_liste():
    biens = get_rentabilite_biens()
    return render_template('rentabilite_liste.html', **_vc05_contexte('Rentabilité — tous les biens'), biens=biens)

@bp.route('/fiscal')
def fiscal_synthese():

    annee_int = _lire_annee(request.args.get('annee'))
    annee = str(annee_int)

    annees   = get_annees_flux()
    societes = get_societes()
    id_societe = request.args.get('societe', societes[0]['id_societe'] if societes else '')

    _vc05_cibles(id_societe)

    message_avant = _message_avant_demarrage(annee_int)
    if message_avant:
        return _page_avant_demarrage('Synthèse fiscale', annee_int, message_avant, id_societe)

    calculs_ir = {}
    agrege_cartes = _agreger_syntheses_par_societe(annee_int, calculs_ir)

    synthese = get_synthese_fiscale(annee_int, calculs_ir)
    recettes_imposables_cartes = sum(
        (l['totaux'].get('loyers_bruts', 0) or 0) for l in agrege_cartes['societes']
    )

    net_imposable_cartes = sum(
        (l['totaux'].get('revenu_imposable', 0) or 0) for l in agrege_cartes['societes']
    )

    from db.ventilation_loyers import appel_propre_flux, sql_tva_figee
    flux_impayes_annee = fetchall(
        f"""SELECT f.loyer_hc_appele AS loyer_hc,
                  f.charges_appelees AS charges,
                  f.loyer_hc_appele, f.charges_appelees, {sql_tva_figee('f')},
                  f.remise_base, f.remise_taxe,
                  COALESCE(f.total_appele, 0)     AS total_appele,
                  COALESCE(f.total_encaisse_reel, 0) AS encaisse
           FROM flux_financiers f
           LEFT JOIN locataires loc ON loc.id_locataire = f.id_locataire
           LEFT JOIN biens      b   ON b.id_bien = loc.id_bien_affecte
           WHERE f.mois_facturation LIKE ? AND f.archive = 0
             AND COALESCE(b.gestion_deleguee, 0) = 0""",
        (f"{annee_int}-%",),
    )
    impayes_cartes = 0
    for f in flux_impayes_annee:

        if f['loyer_hc'] is None and f['charges'] is None:
            attendu = f['total_appele']
        else:
            attendu = appel_propre_flux(f)

        if attendu <= 0:
            continue
        ecart = attendu - f['encaisse']
        if ecart > 0:
            impayes_cartes += ecart

    cartes_synthese = {
        'recettes_imposables': recettes_imposables_cartes,
        'net_imposable':       net_imposable_cartes,
        'impayes':             impayes_cartes,
    }

    regime_soc = ''
    regimes_a_verifier = False
    if id_societe:
        soc_obj = next((s for s in societes if s['id_societe'] == id_societe), None)
        regime_soc = (soc_obj.get('regime_fiscal') or '').strip() if soc_obj else ''
        regimes_a_verifier = bool(soc_obj) and regimes_contradictoires(soc_obj)

    synthese_2044 = None
    regime_info   = {}
    if id_societe and regime_soc not in _REGIMES_AMORTISSABLES and not regimes_a_verifier:
        synthese_2044 = get_synthese_2044(id_societe, annee_int, resultat=calculs_ir.get(id_societe))
        if synthese_2044:
            loyers_bruts   = synthese_2044.get('loyers_bruts', 0) or 0
            imposable_reel = synthese_2044.get('revenu_net', 0) or 0

            regime_info = {
                'regime_obligatoire': '',
                'regime_optimal':     '',
                'message':            '',
                'type':               'info',
                'abattement_micro':   0,
                'imposable_micro':    0,
                'imposable_reel':     imposable_reel,

                'charges_deduites':   (synthese_2044.get('total_charges', 0) or 0)
                                      + (((synthese_2044.get('lignes') or {}).get('250') or {}).get('montant') or 0),
            }

            nature_entite = nature_fiscale_entite(soc_obj.get('forme_juridique') if soc_obj else None)
            reserve_foyer = (" (seuil de 15 000 € apprécié sur l'ensemble des"
                             " revenus fonciers bruts de votre foyer, toutes"
                             " entités et parts confondues)")

            seuil_micro_cents = REGIMES_FISCAUX['Micro-foncier']['seuil_max'] * 100
            if nature_entite in (SOCIETE_CIVILE, A_CONFIRMER):
                regime_info['regime_obligatoire'] = 'réel'
                if nature_entite == A_CONFIRMER:
                    regime_info['message'] = (
                        "Forme juridique à renseigner : le micro-foncier n'est jamais proposé tant que la forme "
                        "n'est pas connue (les revenus perçus via une société en sont exclus, art. 32 du CGI) — "
                        "régime réel.")
                else:
                    regime_info['message'] = (
                        "SCI à l'IR : les revenus perçus via la société ne sont "
                        "pas éligibles au micro-foncier (art. 32 du CGI) — "
                        "régime réel (2072, quote-parts en 4BA/4BB/4BC).")
                regime_info['type']    = 'info'
            elif loyers_bruts > seuil_micro_cents:
                regime_info['regime_obligatoire'] = 'réel'
                regime_info['message'] = "Revenus fonciers > 15 000 € : le régime réel est obligatoire."
                regime_info['type']    = 'info'
            else:
                abattement_micro = int(round(loyers_bruts * 0.30))
                imposable_micro  = int(round(loyers_bruts - abattement_micro))
                economie         = int(round(imposable_micro - imposable_reel))

                regime_info['abattement_micro'] = abattement_micro
                regime_info['imposable_micro']  = imposable_micro

                if imposable_reel < imposable_micro:
                    regime_info['regime_optimal'] = 'réel'
                    regime_info['message'] = (f"Le régime réel est plus avantageux : revenu imposable de "
                                              f"{imposable_reel / 100:.0f} € vs {imposable_micro / 100:.0f} € en "
                                              f"micro-foncier (économie de {economie / 100:.0f} €).")
                    regime_info['type']    = 'success'
                else:
                    regime_info['regime_optimal'] = 'micro-foncier'
                    regime_info['message'] = (f"Le micro-foncier est plus avantageux : revenu imposable de "
                                              f"{imposable_micro / 100:.0f} € vs {imposable_reel / 100:.0f} € en réel"
                                              f"{reserve_foyer}.")
                    regime_info['type']    = 'info'

    synthese_v2 = None
    if id_societe and (regime_soc in _REGIMES_AMORTISSABLES or regimes_a_verifier):
        sv2 = get_synthese_fiscale_v2(annee_int, id_societe)
        if sv2 and sv2['societes']:
            synthese_v2 = sv2['societes'][0]

    gestion_deleguee_fiscal = None
    if id_societe:
        biens_gd = fetchall("""
            SELECT id_bien, adresse_complete, gestionnaire_nom,
                   gestionnaire_loyer_garanti, gestionnaire_commission_pct
            FROM biens
            WHERE gestion_deleguee = 1 AND id_societe = ?
              AND (archive = 0 OR archive IS NULL)
        """, (id_societe,))
        totaux_reels = get_totaux_versements_gestionnaire_annee(id_societe, annee_int)

        calcul_gd = ((calculs_ir.get(id_societe) or {}).get('temoins') or {}).get('gestion_deleguee')
        if biens_gd or totaux_reels['nb_versements'] > 0:
            total_loyers_garantis_fixe = sum(b['gestionnaire_loyer_garanti'] or 0 for b in biens_gd) * 12
            total_commissions_fixe = sum(
                round((b['gestionnaire_loyer_garanti'] or 0) * (b['gestionnaire_commission_pct'] or 0) / 100)
                for b in biens_gd
            ) * 12

            avertissements_gd = []
            autres_retenues_gd = 0

            nb_versements_gd = calcul_gd['nb_versements'] if calcul_gd else totaux_reels['nb_versements']
            if nb_versements_gd > 0:
                source_gd = 'reel'
                if calcul_gd:
                    total_loyers_garantis = calcul_gd['loyers_bruts']
                    total_commissions = calcul_gd['honoraires'] + calcul_gd['autres_retenues']
                    autres_retenues_gd = calcul_gd['autres_retenues']
                else:
                    total_loyers_garantis = totaux_reels['total_loyer_brut']
                    total_commissions = totaux_reels['total_honoraires'] + totaux_reels['total_autres_retenues']

                total_net_recu = totaux_reels['total_net_recu']

                if total_loyers_garantis_fixe > 0 and total_loyers_garantis != total_loyers_garantis_fixe:
                    avertissements_gd.append(
                        "Gestion déléguée — loyers : loyers BRUTS réellement encaissés "
                        f"par le gestionnaire retenus ({total_loyers_garantis / 100:.2f} € "
                        f"sur {nb_versements_gd} versement(s) saisi(s) en {annee_int}) — "
                        "loyer garanti théorique des fiches biens "
                        f"({total_loyers_garantis_fixe / 100:.2f} €/an) ignoré. "
                        f"Différence de {abs(total_loyers_garantis - total_loyers_garantis_fixe) / 100:.2f} € "
                        "(une année incomplète explique une partie de la différence)."
                    )
                if total_commissions_fixe > 0 and total_commissions != total_commissions_fixe:
                    avertissements_gd.append(
                        "Gestion déléguée — retenues du gestionnaire (honoraires + autres) : "
                        f"réel retenu ({total_commissions / 100:.2f} € sur "
                        f"{nb_versements_gd} versement(s)) — commission théorique des fiches "
                        f"biens ({total_commissions_fixe / 100:.2f} €/an) ignorée. "
                        f"Différence de {abs(total_commissions - total_commissions_fixe) / 100:.2f} €."
                    )
            else:

                source_gd = 'aucun'
                total_loyers_garantis = total_commissions = total_net_recu = 0

            gestion_deleguee_fiscal = {
                'biens': biens_gd,
                'total_loyers_garantis': total_loyers_garantis,
                'total_commissions': total_commissions,
                'total_net_recu': total_net_recu,
                'nb_versements': nb_versements_gd,
                'source': source_gd,
                'avertissements': avertissements_gd,
                'moteur': bool(calcul_gd),
                'autres_retenues': autres_retenues_gd,
            }

    tva_granularite = request.args.get('tva_periode', 'annee')
    if tva_granularite not in ('annee', 'trimestre', 'mois'):
        tva_granularite = 'annee'
    tva_lmnp = None

    from db.fiscal.tva_lmnp import get_tva_collectee_is, regime_carte_tva
    from db.fiscal.par_regime import regime_lu_par_la_synthese
    regime_tva = regime_carte_tva(soc_obj) if id_societe else None
    tva_regime_is = regime_tva == 'IS'
    tva_prefixe = 'tva-is-' if tva_regime_is else 'tva-'
    if tva_regime_is:
        tva_lmnp = get_tva_collectee_is(annee_int, id_societe, granularite=tva_granularite)
    elif id_societe and soc_obj and regime_lu_par_la_synthese(soc_obj) in ('LMNP', 'LMP'):
        tva_lmnp = get_tva_collectee_lmnp(annee_int, id_societe,
                                          granularite=tva_granularite)

    tva_exigibilite = None
    tva_exigibilite_modifiable = False
    tva_variantes = variantes_a_montrer(None)
    tva_lmnp_debits = None
    tva_ecarts = {}
    if id_societe and tva_lmnp and tva_lmnp['has_assujetti']:
        tva_exigibilite = exigibilite_tva(id_societe)

        societe_en_base = get_societe(id_societe)
        tva_exigibilite_modifiable = bool(societe_en_base) and societe_concernee_tva(societe_en_base)
        tva_variantes = variantes_a_montrer(tva_exigibilite)
        if 'debits' in tva_variantes:
            if tva_regime_is:
                tva_lmnp_debits = get_tva_collectee_is(annee_int, id_societe, granularite=tva_granularite,
                                                       variante='debits')
            else:
                tva_lmnp_debits = get_tva_collectee_lmnp_debits(annee_int, id_societe, granularite=tva_granularite)
        if tva_granularite != 'annee' and module_actif('tva'):
            with get_db_context() as conn_ca3:
                for variante, calcul in (('encaissements', tva_lmnp), ('debits', tva_lmnp_debits)):
                    if variante in tva_variantes and calcul:

                        tva_ecarts[variante] = ecarts_ca3_de_la_societe(conn_ca3, id_societe, calcul['periodes'])

    crl = None
    if id_societe and regime_soc == 'IS':
        try:
            crl = get_crl_societe(id_societe, annee_int)
        except Exception:
            crl = None

    statut_qualite = None
    statut_qualite_agrege = None
    if id_societe:
        try:

            dossier_qualite = get_preparation_fiscale_assistee(
                id_societe, annee_int, resultat=calculs_ir.get(id_societe))
        except Exception:
            dossier_qualite = None
        if dossier_qualite:
            statut_qualite = (dossier_qualite.get('preuves_p6') or {}).get('controle_qualite_fiscale')
    if statut_qualite is None:
        try:
            statut_qualite_agrege = resumer_statuts_toutes_societes(annee_int, calculs_ir)
        except Exception:
            statut_qualite_agrege = None

    if id_societe:
        biens_pour_manques = fetchall(
            "SELECT id_bien, adresse_complete, interet_emprunt, frais_gestion_pct "
            "FROM biens WHERE id_societe = ? AND (archive = 0 OR archive IS NULL)",
            (id_societe,),
        )
    else:
        biens_pour_manques = fetchall(
            "SELECT id_bien, adresse_complete, interet_emprunt, frais_gestion_pct "
            "FROM biens WHERE (archive = 0 OR archive IS NULL)"
        )
    biens_champs_manquants = []

    biens_avec_tableau = biens_couverts(fetchall, annee_int, id_societe or None)
    for b in biens_pour_manques:
        champs_manquants = []
        if not b['interet_emprunt'] and b['id_bien'] not in biens_avec_tableau:
            champs_manquants.append("les intérêts d'emprunt")
        if not b['frais_gestion_pct']:
            champs_manquants.append('les frais de gestion')
        if champs_manquants:
            biens_champs_manquants.append({
                'id_bien': b['id_bien'],
                'adresse': b['adresse_complete'],
                'champs_manquants': champs_manquants,
            })

    carte_2072 = None
    soc_carte = next((s for s in societes if s['id_societe'] == id_societe), None) if id_societe else None
    if soc_carte and regime_soc == 'IR' and not regimes_a_verifier:
        carte_2072 = 'societe' if entite_depose_2072(regime_soc, soc_carte.get('forme_juridique')) else 'complements'

    points_provisoires_ir = (synthese_2044 or {}).get('alertes_provisoires') or []
    if id_societe and regime_soc == 'IR' and not regimes_a_verifier:
        liste_2072 = points_provisoires_2072(id_societe, annee_int, resultat=calculs_ir.get(id_societe))
        if liste_2072 is not None:
            points_provisoires_ir = liste_2072

    non_deductibles_ir = list((synthese_2044 or {}).get('depenses_non_deductibles') or [])
    if (synthese_v2 or {}).get('regime_fiscal') == 'IR':
        non_deductibles_ir += list(synthese_v2.get('depenses_non_deductibles') or [])
    categories_nd_forfait = [c['categorie'] for c in non_deductibles_ir if est_frais_bancaire_au_forfait(c['categorie'])]

    return render_template('fiscal_synthese.html', **_vc05_contexte('Synthèse fiscale — détail société et vue globale',annee,id_societe,fixer=bool(request.args.get('societe')),retour=url_for('fiscal.fiscal_hub')), synthese=synthese,
                           cartes_synthese=cartes_synthese, categories_nd_forfait=categories_nd_forfait,
                           carte_2072=carte_2072, soc_carte=soc_carte, regime_soc=regime_soc,
                           formulaire_ir=formulaire_revenus_fonciers(entite_depose_2072(regime_soc, (soc_carte or {}).get('forme_juridique'))),
                           annee=annee, annees=annees,
                           societes=societes, id_societe=id_societe,
                           synthese_2044=synthese_2044, regime_info=regime_info,
                           points_provisoires_ir=points_provisoires_ir,
                           synthese_v2=synthese_v2,
                           gestion_deleguee_fiscal=gestion_deleguee_fiscal,
                           tva_lmnp=tva_lmnp, tva_granularite=tva_granularite,
                           tva_exigibilite=tva_exigibilite, tva_variantes=tva_variantes,
                           tva_exigibilite_modifiable=tva_exigibilite_modifiable,
                           libelles_exigibilite=LIBELLES_EXIGIBILITE,
                           tva_lmnp_debits=tva_lmnp_debits, tva_ecarts=tva_ecarts,
                           statut_qualite=statut_qualite,
                           statut_qualite_agrege=statut_qualite_agrege,
                           biens_champs_manquants=biens_champs_manquants,
                           crl=crl)

@bp.route('/fiscal/export/<id_societe>')
def fiscal_export(id_societe):
    """Documentation retirée de la version publique."""
    import io
    from services.preparation_fiscale_assistee import LIBELLES_QUALITE_FISCALE, get_preparation_fiscale_assistee
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        flash("La bibliothèque openpyxl est requise pour l'export Excel.", "danger")
        return redirect(url_for('fiscal.fiscal_synthese'))

    _vc05_cibles(id_societe)
    annee_int = _lire_annee(request.args.get('annee'))

    message_avant = _message_avant_demarrage(annee_int)
    if message_avant:
        flash(message_avant, "warning")
        return redirect(url_for('fiscal.fiscal_synthese', societe=id_societe, annee=annee_int))

    export = generer_export_fiscal(annee_int, id_societe)
    if not export:
        flash("Société introuvable ou aucune donnée fiscale disponible.", "warning")
        return redirect(url_for('fiscal.fiscal_synthese'))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Fiscal {annee_int}"

    BLUE_DARK  = "1F3864"
    BLUE_LIGHT = "BDD7EE"
    GREY_LIGHT = "F2F2F2"
    thin_side  = Side(style='thin', color="AAAAAA")
    thin_border = Border(left=thin_side, right=thin_side,
                         top=thin_side, bottom=thin_side)

    def style_header(cell, bg=BLUE_DARK, fg="FFFFFF", bold=True, size=11):
        cell.font      = Font(bold=bold, color=fg, size=size)
        cell.fill      = PatternFill("solid", fgColor=bg)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border    = thin_border

    def style_data(cell, bg=None, bold=False):
        cell.font      = Font(bold=bold, size=10)
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border    = thin_border
        if bg:
            cell.fill  = PatternFill("solid", fgColor=bg)

    def style_amount(cell, bg=None, bold=False):
        cell.number_format = '#,##0.00 €'
        cell.font          = Font(bold=bold, size=10)
        cell.alignment     = Alignment(horizontal="right", vertical="center")
        cell.border        = thin_border
        if bg:
            cell.fill      = PatternFill("solid", fgColor=bg)

    ws.column_dimensions['A'].width = 10
    ws.column_dimensions['B'].width = 55
    ws.column_dimensions['C'].width = 18
    ws.column_dimensions['D'].width = 45

    ws.merge_cells('A1:D1')
    titre = ws['A1']
    titre.value = (
        f"EXPORT FISCAL {annee_int} — {export['societe']} "
        f"| Régime : {export['regime']} | Formulaire : {export['formulaire']}"
    )
    style_header(titre, bg=BLUE_DARK, size=12)
    ws.row_dimensions[1].height = 28

    ws.row_dimensions[2].height = 22
    for col, label in [(1, "N° Case"), (2, "Libellé"), (3, "Montant (€)"), (4, "Commentaire")]:
        c = ws.cell(row=2, column=col, value=label)
        style_header(c, bg=BLUE_LIGHT, fg="000000")

    alertes_export = list(export.get('alertes', []))
    from db.fiscal.tva_echeance import TvaIllisible
    try:
        dossier_assiste = get_preparation_fiscale_assistee(id_societe, annee_int)
    except TvaIllisible:
        raise
    except Exception:
        dossier_assiste = None
    controle_qualite = (
        ((dossier_assiste or {}).get("preuves_p6") or {}).get("controle_qualite_fiscale") or {}
    )
    if controle_qualite and controle_qualite.get("statut") != "pret":
        alertes_export.append(
            f"Réserve sur le dossier ({LIBELLES_QUALITE_FISCALE.get(controle_qualite.get('statut'), {}).get('label', controle_qualite.get('statut'))}) : "
            "voir les points ci-dessous avant toute déclaration."
        )
        for cause in (controle_qualite.get("causes_principales") or [])[:3]:
            texte_cause = f"{cause.get('titre')} - {cause.get('detail')}"
            if cause.get("action_url"):
                texte_cause += f" | {cause.get('action_label')}: {cause.get('action_url')}"
            alertes_export.append(texte_cause)

    row = 3
    for alerte in alertes_export:
        ws.merge_cells(f'A{row}:D{row}')
        c = ws.cell(row=row, column=1, value=f"⚠ {alerte}")
        c.font      = Font(bold=True, color="C00000", size=10)
        c.fill      = PatternFill("solid", fgColor="FFF2CC")
        c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        c.border    = thin_border
        ws.row_dimensions[row].height = 18
        row += 1

    for i, (case_id, info) in enumerate(export['cases'].items()):
        bg = GREY_LIGHT if i % 2 == 0 else None
        ws.row_dimensions[row].height = 18

        c_case    = ws.cell(row=row, column=1, value=case_id)
        c_label   = ws.cell(row=row, column=2, value=info['label'])
        c_montant = ws.cell(row=row, column=3, value=valeur_case_fiscale_en_euros(info))
        c_comment = ws.cell(row=row, column=4, value=info.get('commentaire', ''))

        style_data(c_case,  bg=bg, bold=True)
        style_data(c_label, bg=bg)
        style_amount(c_montant, bg=bg, bold=True)
        style_data(c_comment, bg=bg)
        row += 1

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    nom_fichier = f"fiscal_{annee_int}_{id_societe}.xlsx"

    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', as_attachment=True,
                     download_name=nom_fichier)

def _agreger_syntheses_par_societe(annee_int, calculs_ir=None):
    """Documentation retirée de la version publique."""

    societes = get_societes()
    regimes_bruts = {
        s['id_societe']: (s.get('regime_fiscal') or '').strip()
        for s in societes
    }
    formulaires = {
        s['id_societe']: formulaire_revenus_fonciers(entite_depose_2072(s.get('regime_fiscal'), s.get('forme_juridique')))
        for s in societes
    }

    if calculs_ir is None:
        calculs_ir = {}
    synthese_v2 = get_synthese_fiscale_v2(annee_int, id_societe=None, resultats_ir=calculs_ir)

    lignes_societes = []
    total_global = {
        'loyers_bruts': 0,
        'charges_deductibles': 0,
        'amortissements': 0,
        'revenu_net': 0,
        'revenu_imposable': 0,
        'impot_estime': 0,
    }

    for s in synthese_v2['societes']:
        regime_brut = regimes_bruts.get(s['id_societe'], s['regime_fiscal'])

        if s.get('regime_a_verifier'):

            lignes_societes.append(dict(s))
            continue

        if regime_brut == 'IR':

            s2044   = get_synthese_2044(s['id_societe'], annee_int, resultat=calculs_ir.get(s['id_societe']))
            loyers  = s2044.get('loyers_bruts', 0) or 0
            net     = s2044.get('revenu_net', 0) or 0

            charges = loyers - net
            alertes = []
            non_mappees = s2044.get('categories_non_mappees') or []
            if non_mappees:
                detail = ', '.join(
                    f"{c['categorie']} ({c['montant'] / 100:.2f} €)"
                    for c in non_mappees
                )
                alertes.append(
                    "Dépenses hors calcul 2044 (exclues du total, à vérifier "
                    "sur la page fiscale de la société) : " + detail
                )
            if s2044.get('avertissement_travaux'):
                alertes.append(s2044['avertissement_travaux'])
            ligne = {
                'id_societe':     s['id_societe'],
                'nom_societe':    s['nom_societe'],
                'regime_fiscal':  'IR',
                'formulaire':     formulaires.get(s['id_societe'], '2044'),
                'moteur_utilise': 'moteur 2044 — dépenses réelles',
                'lignes':         [],
                'totaux': {
                    'loyers_bruts':        loyers,
                    'charges_deductibles': charges,
                    'amortissements':      0,
                    'revenu_net':          net,
                    'revenu_imposable':    net,
                    'impot_estime':        0,
                },
                'alertes':           alertes,
                'lignes_formulaire': s2044.get('lignes', {}),
            }
        else:
            ligne = dict(s)

            if s['regime_fiscal'] == 'IR':
                ligne['moteur_utilise'] = 'calcul de la déclaration 2044' + (
                    '' if regime_brut else ' (régime non renseigné)')
            elif s['regime_fiscal'] == 'Micro-foncier':
                ligne['moteur_utilise'] = 'micro-foncier : 4BE = loyers de la 2044'
            else:
                ligne['moteur_utilise'] = 'moteur v2 — champs fixes du bien'
            if not regime_brut:

                ligne['regime_fiscal'] = 'Non renseigné'
                ligne['alertes'] = list(ligne.get('alertes') or []) + [
                    "Régime fiscal non renseigné : calcul par défaut avec les "
                    "règles de la déclaration 2044 (revenus fonciers). Renseignez "
                    "le régime sur la fiche de la société pour un calcul fiable."
                ]

        for k in total_global:
            total_global[k] += ligne['totaux'].get(k, 0) or 0
        lignes_societes.append(ligne)

    return {'societes': lignes_societes, 'total_global': total_global}

@bp.route('/fiscal/consolidee')
def fiscal_consolidee():
    """Documentation retirée de la version publique."""
    annees = get_annees_flux()
    annee_int = _lire_annee(request.args.get('annee'))

    message_avant = _message_avant_demarrage(annee_int)
    if message_avant:
        return _page_avant_demarrage('Fiscalité consolidée', annee_int, message_avant)

    calculs_ir = {}
    agrege = _agreger_syntheses_par_societe(annee_int, calculs_ir)

    synthese = {
        'annee':        annee_int,
        'societes':     agrege['societes'],
        'total_global': agrege['total_global'],
    }

    try:
        statut_qualite_agrege = resumer_statuts_toutes_societes(annee_int, calculs_ir)
    except Exception:
        statut_qualite_agrege = None

    boutons_2072 = {
        s['id_societe']: ('societe' if entite_depose_2072(s.get('regime_fiscal'), s.get('forme_juridique'))
                          else 'complements')
        for s in get_societes() if (s.get('regime_fiscal') or '').strip() == 'IR'}

    return render_template(
        'fiscal_consolidee.html', **_vc05_contexte('Fiscalité consolidée — toutes sociétés',str(annee_int),retour=url_for('fiscal.fiscal_hub')),
        synthese=synthese,
        boutons_2072=boutons_2072,
        annee=str(annee_int),
        annees=annees,
        regimes_amortissables=_REGIMES_AMORTISSABLES,
        statut_qualite_agrege=statut_qualite_agrege,
    )

@bp.route('/fiscal/hub')
def fiscal_hub():
    """Documentation retirée de la version publique."""
    return render_template('fiscal_hub.html', **_vc05_contexte('Déclarations'))

LIBELLE_LIASSE_IS = "Liasse de l'IS"
LIBELLE_ACTIVER_COMPTA_AILLEURS = "Activer le module Comptabilité tenue ailleurs"

def _controle_du_releve(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    debut, fin = periode_annuelle(conn, id_societe, '2065', annee)
    lien = url_for('controle_liasse.voir', id_societe=id_societe, nature='2065', periode_debut=debut, periode_fin=fin)
    try:
        controle = controle_pour_ecran(conn, id_societe, annee)
    except EXCEPTIONS_DU_CONTROLE:
        logging.exception("liasse IS : contrôle du relevé impossible (%s, %s)", id_societe, annee)
        return None, None, None, True, lien
    return (controle, {cle: texte_etat(ligne) for cle, ligne in controle.lignes.items()},
            {cle: texte_recu(ligne) for cle, ligne in controle.lignes.items()}, False, lien)

def _lien_issue_2065(issue, id_societe, annee):
    """Documentation retirée de la version publique."""
    if not issue:
        return None
    endpoint, libelle = issue.get('endpoint'), issue.get('libelle')
    params = dict(issue.get('params') or {})
    try:
        if endpoint == 'societes.societes_modifier':
            return {'libelle': libelle, 'url': url_for(endpoint, **params)}
        if endpoint == 'fiscal.fiscal_synthese':
            if 'code' in params:
                return None
            return {'libelle': libelle, 'url': url_for('fiscal.fiscal_synthese', societe=id_societe, annee=annee)}
        if endpoint == 'comptabilite_import.import_balance':
            if module_actif('compta_ailleurs'):
                return {'libelle': libelle, 'url': url_for(endpoint, **params)}
            return {'libelle': LIBELLE_ACTIVER_COMPTA_AILLEURS, 'url': url_for(ENDPOINT_ECRAN_MODULES)}
        if endpoint == 'comptabilite.exercice_cloture':
            return {'libelle': libelle, 'url': url_for(endpoint, **params)}
    except BuildError:
        logging.warning("liasse IS : lien d'issue introuvable pour %r", endpoint)
    return None

def _detail_issue_2065(issue):
    """Documentation retirée de la version publique."""
    if issue and 'code' in dict(issue.get('params') or {}):
        return issue.get('libelle') or None
    return None

def _annee_liasse_is(id_societe, brut):
    """Documentation retirée de la version publique."""
    annee = safe_int(brut, None)
    if annee is not None and 1 <= annee <= 9999:
        return annee
    from db import revision_irl
    jour = revision_irl.aujourdhui().isoformat()
    clos = [e['date_fin'] for e in lister_exercices_comptables(id_societe) if e['date_fin'] and e['date_fin'] <= jour]
    derniere = safe_int(max(clos)[:4], None) if clos else None
    return derniere if derniere is not None else _annee_par_defaut()

def _options_exercices_2065(id_societe, annee_int):
    """Documentation retirée de la version publique."""
    options, vues = [], set()
    for exercice in lister_exercices_comptables(id_societe):
        annee = safe_int((exercice['date_fin'] or '')[:4], None)
        if annee is None or annee in vues:
            continue
        vues.add(annee)
        options.append({'annee': annee, 'libelle': f"Exercice du {_date_fr_depot(exercice['date_debut'])} au {_date_fr_depot(exercice['date_fin'])}"})
    if annee_int not in vues:
        options.append({'annee': annee_int, 'libelle': str(annee_int)})
    return sorted(options, key=lambda option: option['annee'], reverse=True)

@bp.route('/fiscal/2065')
def fiscal_2065_choix():
    """Documentation retirée de la version publique."""
    brut = request.args.get('annee')
    annee = brut if safe_int(brut, None) is not None else None
    entites = [s for s in get_societes() if is_taux_reduit.societe_a_l_is(s)]
    if len(entites) == 1:
        params = {'id_societe': entites[0]['id_societe']}
        if annee:
            params['annee'] = annee
        return redirect(url_for('fiscal.fiscal_2065', **params))
    return render_template('fiscal_2065_choix.html', **_vc05_contexte(LIBELLE_LIASSE_IS + " — choisir une entité", annee),
                           entites=entites, annee=annee)

MOTIF_PAGE_PERIMEE = "Page périmée : rechargez la liasse."
MOTIF_COMPLEMENTS_ILLISIBLES = "compléments illisibles en base : à corriger avant de saisir"

def _garde_liasse_is(id_societe):
    """Documentation retirée de la version publique."""
    soc = get_societe(id_societe)
    if not soc:
        if est_carte_interne():
            abort(404, description="Société indisponible pour cette liasse.")
        flash("Société introuvable.", "danger")
        return None, redirect(url_for('fiscal.fiscal_hub'))
    if not is_taux_reduit.societe_a_l_is(soc):
        if est_carte_interne():
            abort(400, description="La liasse de l'impôt sur les sociétés n'est pas disponible pour le régime de cette entité.")
        if not regime_effectif(soc).strip():
            flash(d2065_balance.MOTIF_REGIME_VIDE, "warning")
            return None, redirect(url_for('societes.societes_modifier', id_societe=id_societe))
        flash("La liasse de l'impôt sur les sociétés ne concerne que les entités à l'IS.", "warning")
        return None, redirect(url_for('fiscal.fiscal_synthese', societe=id_societe))
    return soc, None

def _formulaire_demande(demande):
    return demande if demande in liasse_is_ecran.FORMULAIRES_ASSEMBLES or demande == liasse_is_ecran.CHOIX_TOUT else ''

def _cases_de_la_page(calcul, tables, formulaire):
    """Documentation retirée de la version publique."""
    cibles = (liasse_is_ecran.FORMULAIRES_ASSEMBLES if formulaire == liasse_is_ecran.CHOIX_TOUT
              else (formulaire or liasse_is_ecran.FORMULAIRE_TETE,))
    return [c for c in liasse_is_ecran.cases_saisissables(tables, d2065_balance.d65.INJECTEES, calcul.resultat.nombres) if c['form'] in cibles]

def _issue_du_coeur(conn, id_societe, id_exercice):
    """Documentation retirée de la version publique."""
    try:
        d2065_balance.enregistrer_complements_liasse_is(conn, id_societe, id_exercice, {})
    except d2065_balance.ComplementRefuse as exc:
        return exc.issue
    finally:
        conn.rollback()
    return None

def _contexte_complements(conn, id_societe, calcul, tables, formulaire, saisie):
    """Documentation retirée de la version publique."""
    complements, lecture = d2065_balance.lire_complements_liasse_is(conn, id_societe, calcul.id_exercice)
    verrou = journal_clotures.message_exercice_verrouille(conn, calcul.id_exercice)
    groupes = {}
    for case in _cases_de_la_page(calcul, tables, formulaire):
        nom = liasse_is_ecran.nom_du_champ(case['form'], case['case'])
        valeur = saisie[nom] if saisie and not verrou and nom in saisie else liasse_is_ecran.valeur_de_champ(
            case, complements.get(case['form'], {}).get(case['case']))
        groupes.setdefault(case['form'], []).append({**case, 'nom': nom, 'valeur': valeur})
    issue = _issue_du_coeur(conn, id_societe, calcul.id_exercice) if verrou else None
    return {'groupes': groupes, 'avertissements': lecture, 'verrou': verrou, 'id_exercice': calcul.id_exercice,
            'lien_verrou': _lien_issue_2065(issue, id_societe, calcul.annee) if issue else None}

def _page_liasse_is(id_societe, soc, annee_int, formulaire, saisie=None, refus_complements=None):
    """Documentation retirée de la version publique."""
    message_avant = _message_avant_demarrage(annee_int)
    if message_avant:
        return _page_avant_demarrage(LIBELLE_LIASSE_IS, annee_int, message_avant, id_societe, retour=url_for('fiscal.fiscal_hub'))
    refus, pres, complements, lien_releve = None, None, None, None
    try:
        with get_db_context() as conn:
            calcul = d2065_balance.calculer_depuis_la_balance(conn, id_societe, annee_int)
            if isinstance(calcul, d2065_balance.Refus2065):
                refus = {'message': calcul.motif, 'lien': _lien_issue_2065(calcul.issue, id_societe, annee_int),
                         'detail': _detail_issue_2065(calcul.issue)}
            else:
                tables = d2065_balance.charger_tables_is()[calcul.resultat.millesime]
                comparaison = d2065_balance.comparer_au_flux(conn, calcul)
                controle, textes_etat, textes_recu, echec_controle, lien_releve = _controle_du_releve(conn, id_societe, annee_int)
                pres = liasse_is_ecran.presenter(calcul, tables, formulaire, comparaison, controle, textes_etat, echec_controle,
                                                 textes_recu=textes_recu)
                complements = _contexte_complements(conn, id_societe, calcul, tables, formulaire, saisie)
    except Exception:
        logging.exception("liasse IS : calcul ou présentation impossible (%s, %s)", id_societe, annee_int)
        return _vc05_incertain(url_for('fiscal.fiscal_hub'))
    return render_template('fiscal_2065.html', **_vc05_contexte(LIBELLE_LIASSE_IS, annee_int, id_societe, fixer=True,
                                                               retour=url_for('fiscal.fiscal_hub')),
                           soc=soc, id_societe=id_societe, annee=annee_int, formulaire=formulaire, refus=refus, pres=pres,
                           complements=complements, refus_complements=refus_complements, lien_releve=lien_releve,
                           options_exercices=_options_exercices_2065(id_societe, annee_int),
                           lien_fiche=url_for('societes.societes_modifier', id_societe=id_societe))

@bp.route('/fiscal/2065/<id_societe>')
def fiscal_2065(id_societe):
    """Documentation retirée de la version publique."""
    soc, reponse = _garde_liasse_is(id_societe)
    if reponse is not None:
        return reponse
    return _page_liasse_is(id_societe, soc, _annee_liasse_is(id_societe, request.args.get('annee')),
                           _formulaire_demande(request.args.get('formulaire', '')))

def _ecrire_complements_2065(conn, id_societe, annee, formulaire):
    """Documentation retirée de la version publique."""

    exercice = d2065_balance._exercice(conn, id_societe, annee) if annee is not None and 1 <= annee <= 9999 else None
    if not isinstance(exercice, dict) or str(exercice['id_exercice']) != request.form.get('id_exercice', ''):
        return MOTIF_PAGE_PERIMEE, None
    calcul = d2065_balance.calculer_depuis_la_balance(conn, id_societe, annee)
    if isinstance(calcul, d2065_balance.Refus2065):
        return calcul.motif, None
    en_base, lecture = d2065_balance.lire_complements_liasse_is(conn, id_societe, calcul.id_exercice)
    if lecture:
        return MOTIF_COMPLEMENTS_ILLISIBLES, None
    offertes = _cases_de_la_page(calcul, d2065_balance.charger_tables_is()[calcul.resultat.millesime], formulaire)
    try:
        fusion = liasse_is_ecran.fusionner_complements(en_base, liasse_is_ecran.lire_saisie(request.form, offertes), offertes)
        d2065_balance.enregistrer_complements_liasse_is(conn, id_societe, calcul.id_exercice, fusion)
        conn.commit()
    except (liasse_is_ecran.SaisieIllisible, d2065_balance.ComplementRefuse) as exc:
        conn.rollback()
        return message_pour_utilisateur(exc), getattr(exc, 'issue', None)
    return None

@bp.route('/fiscal/2065/<id_societe>/complements', methods=['POST'])
def fiscal_2065_complements(id_societe):
    """Documentation retirée de la version publique."""
    soc, reponse = _garde_liasse_is(id_societe)
    if reponse is not None:
        return reponse
    annee, formulaire = safe_int(request.form.get('annee'), None), _formulaire_demande(request.form.get('formulaire', ''))
    destination = url_for('fiscal.fiscal_2065', id_societe=id_societe, annee=annee, formulaire=formulaire or None) + '#complements'
    try:
        with get_db_context() as conn:
            refus = _ecrire_complements_2065(conn, id_societe, annee, formulaire)
    except Exception:
        logging.exception("liasse IS : enregistrement des compléments à vérifier (%s, %s)", id_societe, annee)
        return _vc05_incertain(destination)
    if refus is None:
        flash("Compléments enregistrés.", "success")

        succes = url_for('fiscal.fiscal_2065', id_societe=id_societe, annee=annee, formulaire=formulaire or None,
                         maj=secrets.token_hex(4)) + '#complements'
        return reponse_navigation('succes', destination=succes) if est_navigation_unifiee() else redirect(succes)
    motif, issue = refus
    if est_carte_interne() or est_navigation_unifiee():
        return _vc05_refus(motif)
    lien = _lien_issue_2065(issue, id_societe, annee) if issue and issue.get('endpoint') == 'comptabilite.exercice_cloture' else None
    saisie = {nom: valeur for nom, valeur in request.form.items() if nom.startswith(liasse_is_ecran.PREFIXE_CHAMP)}
    page = _page_liasse_is(id_societe, soc, _annee_liasse_is(id_societe, request.form.get('annee')), formulaire, saisie,
                           {'message': motif, 'lien': lien})
    return (page, 422) if isinstance(page, str) else page

@bp.route('/fiscal/2072')
def fiscal_2072_choix():
    """Documentation retirée de la version publique."""
    annee = request.args.get('annee')
    societes = get_societes()
    biens = get_biens()

    nb_biens_par_societe = {}
    for bien in biens:
        id_societe = bien.get('id_societe')
        if id_societe:
            nb_biens_par_societe[id_societe] = nb_biens_par_societe.get(id_societe, 0) + 1

    societes_ir = []
    for societe in societes:

        if entite_depose_2072(societe.get('regime_fiscal'), societe.get('forme_juridique')):
            societe_avec_compteur = dict(societe)
            societe_avec_compteur['nb_biens_rattaches'] = nb_biens_par_societe.get(
                societe.get('id_societe'),
                0,
            )
            societes_ir.append(societe_avec_compteur)

    if len(societes_ir) == 1:
        route_params = {'id_societe': societes_ir[0]['id_societe']}
        if annee:
            route_params['annee'] = annee
        return redirect(url_for('fiscal.fiscal_2072', **route_params))

    return render_template(
        'fiscal_2072_choix.html', **_vc05_contexte('Déclaration 2072 — choisir une société',annee),
        societes_ir=societes_ir,
        annee=annee,
    )

@bp.route('/fiscal/2072/<id_societe>')
def fiscal_2072(id_societe):
    """Documentation retirée de la version publique."""

    societes = get_societes()
    soc = next((s for s in societes if s['id_societe'] == id_societe), None)
    if not soc:
        if est_carte_interne():
            abort(404, description="Société indisponible pour cette déclaration.")
        flash("Société introuvable.", "danger")
        return redirect(url_for('fiscal.fiscal_synthese'))

    regime = (soc.get('regime_fiscal') or '').strip()
    if regime != 'IR':
        if est_carte_interne():
            abort(400, description="La déclaration 2072 n'est pas disponible pour le régime de cette société.")
        flash("La déclaration 2072 ne concerne que les sociétés au régime IR.", "warning")
        return redirect(url_for('fiscal.fiscal_synthese'))

    annee_int = _lire_annee(request.args.get('annee'))

    message_avant = _message_avant_demarrage(annee_int)
    if message_avant:
        titre = ('Déclaration 2072' if entite_depose_2072(regime, soc.get('forme_juridique'))
                 else 'Compléments de la 2044')
        return _page_avant_demarrage(titre, annee_int, message_avant, id_societe,
                                     retour=url_for('fiscal.fiscal_synthese', societe=id_societe))

    return _rendre_page_2072(id_societe, soc, societes, annee_int, dupliquer=request.args.get('dupliquer'))

def _copie_de_cle(synthese, brut):
    """Documentation retirée de la version publique."""
    try:
        id_cle = int(str(brut).strip())
    except ValueError:
        return None
    cle = next((c for c in (synthese.get('charges_communes') or {}).get('cles') or [] if c['id_cle'] == id_cle), None)
    if cle is None:
        return None
    return {'quoi': 'dupliquer', 'nom': f"{cle['nom']} (copie)", 'note': cle['note'],
            'parts': {bien: pourcentage_affiche(part) for bien, part in cle['parts'].items()}}

def _texte_presomption(etat):
    """Documentation retirée de la version publique."""
    motif = etat.get('motif')
    if motif == 'atteste':
        return "envoi attesté par le référentiel des échéances"
    if motif == 'echeance_passee':
        jour = _date_fr_depot(str(etat.get('echeance') or ''))
        if etat.get('echeance_etablie'):
            return f"échéance du {jour} passée"
        return f"date limite prudente du {jour} dépassée, le délai de l'année n'est pas encore publié"
    return "table des échéances illisible"

def _depot_fonds_de_l_annee(id_societe, annee, depose_une_2072):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn_depots:
        etat = etat_depot_fonds(conn_depots, id_societe, annee, depose_une_2072)
        reponse = reponse_fonds_229_deposee(conn_depots, id_societe, annee) if etat['code'] == 'a_confirmer' else None
    if etat['code'] == 'depose':
        return {'cas': 'depose', 'nature': etat['nature'], 'date_depot': etat['dernier']['date_depot'],
                'presomption': '', 'motif': None, 'date_reponse': '', 'signature': etat['signature']}
    if etat['code'] != 'a_confirmer':
        return None
    if reponse is not None and reponse['reponse'] == 'non_deposee' and reponse_valide(reponse, etat, None):
        return {'cas': 'non_deposee', 'nature': etat['nature'], 'date_depot': '', 'presomption': '', 'motif': 'non_deposee',
                'date_reponse': _date_fr_depot(str(reponse['date_saisie'])[:10])}
    return {'cas': 'presumee', 'nature': etat['nature'], 'date_depot': '', 'presomption': _texte_presomption(etat),
            'motif': etat['motif'], 'date_reponse': ''}

def _cartes_provisions(calcul):
    """Documentation retirée de la version publique."""
    return {cle: (int(ligne.get('229') or 0), int(ligne.get('230') or 0)) for cle, ligne in (calcul.get('par_bien') or {}).items()}

def _photo_fonds_avant(id_societe, annee, depose_une_2072):
    """Documentation retirée de la version publique."""
    try:
        depot = _depot_fonds_de_l_annee(id_societe, annee, depose_une_2072)
        if not depot:
            return None
        calcul = resultat_ir(id_societe, annee)
        return {'depot': depot, 'avant': int(calcul['lignes']['261']), 'cartes': _cartes_provisions(calcul)}
    except Exception:
        logging.error("Écart d'une année déposée (fonds de travaux) : calcul d'avant impossible", exc_info=True)
        return None

def _ecart_fonds_annee_deposee(id_societe, annee, photo):
    """Documentation retirée de la version publique."""
    if not photo:
        return None
    depot = photo['depot']
    try:
        calcul = resultat_ir(id_societe, annee)
        apres = int(calcul['lignes']['261'])
        cartes_apres = _cartes_provisions(calcul)
        fonds_apres = int((calcul['temoins'].get('fonds_travaux_229') or {}).get('fonds') or 0)
        reponse = None
        if depot['cas'] == 'depose':
            with get_db_context() as conn_reponse:
                reponse = reponse_fonds_229_deposee(conn_reponse, id_societe, annee)
    except Exception:
        logging.error("Écart d'une année déposée (fonds de travaux) : calcul d'après impossible", exc_info=True)
        return None
    if apres == photo['avant'] and cartes_apres == photo.get('cartes', cartes_apres):
        return None
    nature = depot['nature']
    if depot['cas'] == 'non_deposee':
        return ('info', f"Votre réponse du {depot['date_reponse']} : déclaration de {annee} non déposée. Si elle a été déposée "
                        "depuis, saisissez son dépôt au registre des déclarations : la réintégration en ligne 230 de "
                        f"{annee + 1} en dépend.")
    if apres != photo['avant']:
        decrit = (f"revenu net {_montant_fr_fonds(photo['avant'])} → {_montant_fr_fonds(apres)} (écart "
                  f"{_montant_fr_fonds(apres - photo['avant'])})")
    else:
        decrit = ("ligne des provisions pour charges de copropriété modifiée pour au moins un immeuble, revenu net inchangé "
                  f"({_montant_fr_fonds(apres)})")
    if fonds_apres <= 0:
        phrase_fonds = f"La ligne des provisions de {annee} ne contient plus de fonds de travaux saisi."
    else:

        if depot['cas'] == 'depose' and reponse is not None and reponse['reponse'] == 'compris' \
                and reponse_valide(reponse, {'signature': depot.get('signature')}, None):
            suite = " : votre réponse « elle la comprenait » reste valable, la réintégration suit vos parts."
        else:
            suite = (f" : la question sur le fonds de travaux est posée sur la page de {annee + 1} (de nouveau, si vous "
                     "aviez répondu « elle l'excluait »).")
        phrase_fonds = ("Si la ligne des provisions pour charges de copropriété déposée comprenait ce fonds de travaux : le "
                        f"logiciel propose de les réintégrer en ligne 230 de {annee + 1}{suite}")
    ecart = (f"{decrit}. Rien n'est envoyé. {phrase_fonds} La correction d'une déclaration déposée passe en principe par une "
             f"déclaration rectificative de {annee} : à trancher avec le cabinet. Jamais les deux.")
    if depot['cas'] == 'presumee':
        return ('warning', f"La {nature} de {annee} est présumée déposée ({depot['presomption']}, dépôt non saisi au "
                           f"registre) : elle change : {ecart} Si elle est déposée, saisissez son dépôt au registre des "
                           "déclarations.")
    return ('warning', f"La {nature} de {annee} (déposée le {_date_fr_depot(depot['date_depot'])}) change : {ecart}")

def _contexte_fonds_travaux(id_societe, annee_int, synthese, complements_2044, saisie_fonds=None):
    """Documentation retirée de la version publique."""
    temoin = resultat_ir(id_societe, annee_int)['temoins'].get('fonds_travaux_229') or {}
    lignes = temoin.get('lignes') or []
    adresses = {m: i['adresse'] for i in (synthese.get('immeubles') or []) for m in i['biens']}
    depot = _depot_fonds_de_l_annee(id_societe, annee_int, not complements_2044) if temoin.get('fonds') else None
    if depot:
        depot = dict(depot, date_fr=_date_fr_depot(depot['date_depot']) if depot['date_depot'] else '')

    saisie = saisie_fonds or {}
    return {'lignes': [dict(l, bien=adresses.get(l['id_bien'], ''), date_fr=_date_fr_depot(l['date']),
                            valeur_saisie=(saisie[str(l['id_depense'])] if str(l['id_depense']) in saisie
                                           else ('' if l['part'] is None
                                                 else ('-' if l['part'] < 0 else '') + '%d,%02d' % divmod(abs(l['part']), 100))))
                       for l in lignes],
            'fonds': temoin.get('fonds', 0), 'brut': temoin.get('brut', 0),
            'sans_part': temoin.get('sans_part') or [],
            'depot': depot or None}

_CLES_I_REINTEGRATION = (
    'fonds_travaux_n1', 'rnr_quote_parts_partielles', 'rnr_quote_parts_partielles_acquittees',
    'regularisations_sans_ventilation', 'regularisations_ventilation_incomplete',
    'regularisations_sans_societe', 'regularisations_bien_retire',
)

def _vue_cles_i(proposition):
    """Documentation retirée de la version publique."""
    vue = {cle: proposition[cle] for cle in _CLES_I_REINTEGRATION if cle in proposition}
    vue['calculable'] = proposition.get('proposition') is not None
    vue['rnr_quote_parts_absentes'] = bool(proposition.get('rnr_quote_parts_absentes'))
    vue['p229_positif'] = (proposition.get('p229') or 0) > 0
    return vue

def _rendre_page_2072(id_societe, soc, societes, annee_int, saisie_constat=None, saisie_fonds=None, saisie_reponse=None,
                      saisie_cle=None, saisie_offre=None, dupliquer=None):
    """Documentation retirée de la version publique."""
    annees = get_annees_flux()

    synthese = get_synthese_2072(id_societe, annee_int)
    if not synthese:
        if est_carte_interne():
            abort(503, description="Synthèse indisponible pour cette société et cet exercice.")
        flash("Impossible de générer la synthèse 2072 pour cette société.", "warning")
        return redirect(url_for('fiscal.fiscal_synthese'))

    if dupliquer not in (None, '') and not saisie_cle:
        saisie_cle = _copie_de_cle(synthese, dupliquer)
        if saisie_cle is None:
            flash("Clé inconnue pour cette société.", "danger")

    try:
        dossier_qualite = get_preparation_fiscale_assistee(id_societe, annee_int)
    except Exception:
        dossier_qualite = None
    statut_qualite = (
        (dossier_qualite.get('preuves_p6') or {}).get('controle_qualite_fiscale')
        if dossier_qualite else None
    )

    reintegration_active = get_reintegration_copro(id_societe, annee_int)
    reintegration_existe = reintegration_copro_existe(id_societe, annee_int)
    proposition_reintegration = _vue_cles_i(calculer_proposition_reintegration_copro(id_societe, annee_int))

    carte_225 = carte_constats(id_societe, annee_int)

    complements_2044 = not entite_depose_2072(soc.get('regime_fiscal'), soc.get('forme_juridique'))

    depot_pret = None
    if any(bp.get('partiel') for bp in synthese.get('biens_pretes_gratuitement') or []):

        with get_db_context() as conn_depots:
            depot_pret = depot_de_l_annee(conn_depots, id_societe, annee_int, not complements_2044)

    cc_charges = (synthese.get('charges_communes') or {}).get('charges') or []
    charge_repartie = any(c.get('repartissable') and not c.get('fermee') for c in cc_charges)
    depot_immeubles = None
    depot_charges = None
    nb_changements_depot = 0
    if synthese.get('rattachement_existe') or charge_repartie:
        with get_db_context() as conn_depots:
            depot_lu = depot_de_l_annee(conn_depots, id_societe, annee_int, not complements_2044)
            if charge_repartie and depot_lu:
                depot_charges = depot_lu
                nb_changements_depot = changements_apres_depot(conn_depots, id_societe, annee_int, depot_lu['date_depot'])
        if synthese.get('rattachement_existe'):
            depot_immeubles = depot_lu

    cles_carte = (synthese.get('charges_communes') or {}).get('cles') or []

    biens_hors_cadre = {}
    biens_rattaches_nommes = {}
    if cles_carte:
        with get_db_context() as conn_cles:
            membres_du_cadre = [m for im in synthese.get('immeubles') or [] for m in im['biens']]
            biens_hors_cadre = biens_hors_cadre_des_cles(conn_cles, cles_carte, membres_du_cadre)
            non_principaux = biens_hors_cadre_des_cles(conn_cles, cles_carte, [im['id_bien'] for im in synthese.get('immeubles') or []])
            biens_rattaches_nommes = {bien: nom for bien, nom in non_principaux.items() if bien not in biens_hors_cadre}

    categories_nd_forfait = [c['categorie'] for c in (synthese.get('depenses_non_deductibles') or {}).get('categories') or []
                             if est_frais_bancaire_au_forfait(c['categorie'])]

    return render_template('fiscal_2072.html', **_vc05_contexte('Compléments de la 2044' if complements_2044 else 'Déclaration 2072',annee_int,id_societe,fixer=True,retour=url_for('fiscal.fiscal_synthese',societe=id_societe,annee=annee_int)),
                           complements_2044=complements_2044,
                           categories_nd_forfait=categories_nd_forfait,
                           depot_pret=depot_pret, depot_immeubles=depot_immeubles,
                           fonds_travaux=_contexte_fonds_travaux(id_societe, annee_int, synthese, complements_2044, saisie_fonds),
                           saisie_fonds=saisie_fonds or {},
                           saisie_reponse=saisie_reponse or {},
                           saisie_cle=saisie_cle or {},
                           pourcentage_affiche=pourcentage_affiche,
                           biens_hors_cadre=biens_hors_cadre,
                           biens_rattaches_nommes=biens_rattaches_nommes,
                           saisie_offre=saisie_offre or {},
                           depot_charges=depot_charges, nb_changements_depot=nb_changements_depot,
                           carte_225=carte_225,
                           saisie_constat=saisie_constat or {},
                           synthese=synthese,
                           parts_a_corriger=parts_a_corriger(synthese.get('repartition')),
                           annee=str(annee_int),
                           annees=annees,
                           societes=societes,
                           id_societe=id_societe,
                           soc=soc,
                           statut_qualite=statut_qualite,
                           reintegration_active=reintegration_active,
                           reintegration_existe=reintegration_existe,
                           proposition_reintegration=proposition_reintegration)

@bp.route('/fiscal/2072/<id_societe>/reintegration', methods=['POST'])
def fiscal_2072_reintegration(id_societe):
    """Documentation retirée de la version publique."""

    societes = get_societes()
    soc = next((s for s in societes if s['id_societe'] == id_societe), None)
    if not soc:
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Société indisponible pour cette déclaration.")
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Société introuvable.")
        flash("Société introuvable.", "danger")
        return redirect(url_for('fiscal.fiscal_synthese'))

    regime = (soc.get('regime_fiscal') or '').strip()
    if regime != 'IR':
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("La déclaration 2072 ne concerne que les sociétés au régime IR.")
        flash("La déclaration 2072 ne concerne que les sociétés au régime IR.", "warning")
        return redirect(url_for('fiscal.fiscal_synthese'))

    annee_raw = request.form.get('annee', '')
    try:
        annee_int = int(annee_raw)
    except (TypeError, ValueError):
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Année invalide.")
        flash("Année invalide.", "danger")
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe))

    if not (2000 <= annee_int <= 2100):
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Année invalide.")
        flash("Année invalide.", "danger")
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe))

    if request.form.get('confirmer') != '1':
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Confirmation requise pour enregistrer la réintégration des "
            "provisions de copropriété.")
        flash(
            "Confirmation requise pour enregistrer la réintégration des "
            "provisions de copropriété.",
            'warning',
        )
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))

    montant_raw = (request.form.get('montant') or '').strip()
    forme_ecrite = bool(montant_raw) and re.fullmatch(r"-?[0-9\s .,]+", montant_raw) is not None
    montant_cents = euros_to_cents_ou_none(montant_raw) if forme_ecrite else None
    if montant_cents is None:
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Montant invalide : saisissez un montant en euros (ex. 123,45 — "
            "ou 0 pour « rien à réintégrer »).")
        flash(
            "Montant invalide : saisissez un montant en euros (ex. 123,45 — "
            "ou 0 pour « rien à réintégrer »).",
            "danger",
        )
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))
    if montant_cents < 0 or montant_raw.startswith('-'):
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Le montant de réintégration ne peut pas être négatif.")
        flash("Le montant de réintégration ne peut pas être négatif.", "danger")
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))

    notes = (request.form.get('notes') or '').strip()

    proposition = calculer_proposition_reintegration_copro(id_societe, annee_int)
    detail = proposition if proposition.get('proposition') is not None else None

    try:
        enregistrer_reintegration_copro(
            id_societe, annee_int, montant_cents, notes=notes, detail=detail,
        )
    except Exception as exc:
        logging.error("Réintégration fiscale à vérifier : %s",exc,exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072',id_societe=id_societe,annee=annee_int))
    flash("Réintégration des provisions de copropriété enregistrée.", "success")
    destination = url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int)
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

def _societe_ir_pour_constat(id_societe):
    """Documentation retirée de la version publique."""
    societes = get_societes()
    soc = next((s for s in societes if s['id_societe'] == id_societe), None)
    if not soc:
        message = "Société introuvable."
    elif (soc.get('regime_fiscal') or '').strip() != 'IR':
        message = "Les constats de la ligne 225 ne concernent que les sociétés au régime IR."
    else:
        return soc, societes, None
    if est_carte_interne() or est_navigation_unifiee():
        return None, None, _vc05_refus(message)
    flash(message, "warning")
    return None, None, redirect(url_for('fiscal.fiscal_synthese'))

def _annee_du_constat(id_societe):
    """Documentation retirée de la version publique."""
    try:
        annee = int(request.form.get('annee', ''))
    except (TypeError, ValueError):
        return None
    return annee if 2000 <= annee <= 2100 else None

@bp.route('/fiscal/2072/<id_societe>/constats-225', methods=['POST'])
def fiscal_2072_constat_valider(id_societe):
    """Documentation retirée de la version publique."""
    soc, societes, refus = _societe_ir_pour_constat(id_societe)
    if refus is not None:
        return refus
    annee_int = _annee_du_constat(id_societe)
    if annee_int is None:
        message = "Année invalide."
        if est_carte_interne() or est_navigation_unifiee():
            return _vc05_refus(message)
        flash(message, "danger")
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe))

    motif = (request.form.get('motif') or '').strip()
    id_locataire = (request.form.get('id_locataire') or '').strip() or None
    id_bien = (request.form.get('id_bien') or '').strip() or None
    cle = f"{motif}:{id_locataire or id_bien or ''}"
    saisie = {'cle': cle, 'montant': request.form.get('montant', ''), 'notes': request.form.get('notes', ''),
              'date_evenement': request.form.get('date_evenement', ''), 'motif': motif,
              'id_locataire': id_locataire or '', 'id_bien': id_bien or ''}
    try:
        montant = lire_montant_saisi(request.form.get('montant'))
        enregistrer_constat(id_societe, annee_int, motif, montant, id_locataire=id_locataire, id_bien=id_bien,
                            date_evenement=(request.form.get('date_evenement') or '').strip(),
                            notes=(request.form.get('notes') or '').strip())
    except ConstatInvalide as exc:
        if est_carte_interne() or est_navigation_unifiee():
            return _vc05_refus(message_pour_utilisateur(exc))
        flash(message_pour_utilisateur(exc), "danger")
        return _rendre_page_2072(id_societe, soc, societes, annee_int, saisie_constat=saisie)
    except Exception as exc:
        logging.error("Constat de charges non récupérées à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))
    flash("Constat enregistré : la ligne 225 est mise à jour.", "success")
    destination = url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int) + '#constats-225'
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/fiscal/2072/<id_societe>/fonds-travaux', methods=['POST'])
def fiscal_2072_fonds_travaux(id_societe):
    """Documentation retirée de la version publique."""
    societes = get_societes()
    soc = next((s for s in societes if s['id_societe'] == id_societe), None)
    message = None
    if not soc:
        message = "Société introuvable."
    elif (soc.get('regime_fiscal') or '').strip() != 'IR':
        message = "Le fonds de travaux de la copropriété ne concerne que les sociétés au régime IR."
    annee_int = _annee_du_constat(id_societe)
    if message is None and annee_int is None:
        message = "Année invalide."
    elif message is None and annee_int < annee_plancher():
        message = (f"Les parts du fonds de travaux de {annee_int} ne peuvent pas être saisies : le logiciel ne contient pas de "
                   f"données avant le {libelle_plancher()}.")
    if message:
        if est_carte_interne() or est_navigation_unifiee():
            return _vc05_refus(message)
        flash(message, "warning")
        return redirect(url_for('fiscal.fiscal_synthese'))
    saisies, saisie_fonds = [], {}
    for ident in request.form.getlist('id_depense'):
        texte = request.form.get(f'part_{ident}', '')
        saisie_fonds[ident] = texte
        try:
            vu = int(request.form.get(f'montant_vu_{ident}', ''))
        except (TypeError, ValueError):
            vu = None
        saisies.append((ident, texte, vu))
    depose_2072 = entite_depose_2072(soc.get('regime_fiscal'), soc.get('forme_juridique'))
    photo = _photo_fonds_avant(id_societe, annee_int, depose_2072)
    try:
        with get_db_context(commit=True) as conn:
            annees = enregistrer_parts_fonds_travaux(conn, id_societe, annee_int, saisies)
    except PartFondsInvalide as exc:
        if est_carte_interne() or est_navigation_unifiee():
            return _vc05_refus(message_pour_utilisateur(exc))
        flash(message_pour_utilisateur(exc), "danger")
        return _rendre_page_2072(id_societe, soc, societes, annee_int, saisie_fonds=saisie_fonds)
    except Exception as exc:
        logging.error("Part du fonds de travaux à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))
    flash("Parts du fonds de travaux enregistrées : la ligne des provisions pour charges de copropriété est mise à jour.",
          "success")
    ecart = _ecart_fonds_annee_deposee(id_societe, annee_int, photo) if annees else None
    if ecart:
        flash(ecart[1], ecart[0])
    destination = url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int) + '#fonds-travaux'
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/fiscal/2072/<id_societe>/fonds-travaux-depose', methods=['POST'])
def fiscal_2072_fonds_travaux_depose(id_societe):
    """Documentation retirée de la version publique."""
    societes = get_societes()
    soc = next((s for s in societes if s['id_societe'] == id_societe), None)
    message = None
    if not soc:
        message = "Société introuvable."
    elif (soc.get('regime_fiscal') or '').strip() != 'IR':
        message = "Le fonds de travaux de la copropriété ne concerne que les sociétés au régime IR."
    annee_int = _annee_du_constat(id_societe)
    if message is None and annee_int is None:
        message = "Année invalide."
    elif message is None and annee_int - 1 < annee_plancher():
        message = (f"La déclaration de {annee_int - 1} précède le démarrage des données du logiciel ({libelle_plancher()}) : "
                   "aucune réponse sur son fonds de travaux n'est enregistrée.")
    if message:
        if est_carte_interne() or est_navigation_unifiee():
            return _vc05_refus(message)
        flash(message, "warning")
        return redirect(url_for('fiscal.fiscal_synthese'))
    depose_2072 = entite_depose_2072(soc.get('regime_fiscal'), soc.get('forme_juridique'))
    note = (request.form.get('note', '') or '').strip()[:500]
    try:
        fonds_vu = int(request.form.get('fonds_vu', ''))
    except (TypeError, ValueError):
        fonds_vu = None
    try:
        with get_db_context(commit=True) as conn:
            etat = etat_depot_fonds(conn, id_societe, annee_int - 1, depose_2072)

            base = base_p229_n1(conn, id_societe, annee_int - 1)
            enregistrer_reponse_fonds_229_deposee(
                conn, id_societe, annee_int - 1, request.form.get('reponse', ''), request.form.get('depot_vu', ''), etat,
                note=note, fonds_vu=fonds_vu, fonds_courant=base['fonds'], brut_courant=base['brut'])
    except ReponseFondsInvalide as exc:
        if est_carte_interne() or est_navigation_unifiee():
            return _vc05_refus(message_pour_utilisateur(exc))
        flash(message_pour_utilisateur(exc), "danger")
        return _rendre_page_2072(id_societe, soc, societes, annee_int, saisie_reponse={'note': note})
    except Exception as exc:
        logging.error("Réponse sur le fonds de travaux de la déclaration déposée à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))
    flash("Réponse enregistrée : la régularisation des provisions (230 de la 2044) est recalculée.", "success")
    destination = url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int) + '#fonds-travaux-n1'
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/fiscal/2072/<id_societe>/constats-225/<int:id_constat>/retirer', methods=['POST'])
def fiscal_2072_constat_retirer(id_societe, id_constat):
    """Documentation retirée de la version publique."""
    soc, societes, refus = _societe_ir_pour_constat(id_societe)
    if refus is not None:
        return refus
    try:
        annee_int = retirer_constat(id_societe, id_constat)
    except ConstatInvalide as exc:
        if est_carte_interne() or est_navigation_unifiee():
            return _vc05_refus(message_pour_utilisateur(exc))
        flash(message_pour_utilisateur(exc), "warning")
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe))
    except Exception as exc:
        logging.error("Retrait de constat à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072', id_societe=id_societe))
    flash("Constat retiré : la ligne 225 est mise à jour.", "success")
    destination = url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int) + '#constats-225'
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/fiscal/2072/<id_societe>/qp-nr-acquittement', methods=['POST'])
def fiscal_2072_qp_nr_acquittement(id_societe):
    """Documentation retirée de la version publique."""
    suffixe='-'+(request.form.get('id_reg') or '').strip()+'-'+(request.form.get('action') or '').strip()

    societes = get_societes()
    soc = next((s for s in societes if s['id_societe'] == id_societe), None)
    if not soc:
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Société indisponible pour cette déclaration.",suffixe=suffixe)
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Société introuvable.",suffixe=suffixe)
        flash("Société introuvable.", "danger")
        return redirect(url_for('fiscal.fiscal_synthese'))

    regime = (soc.get('regime_fiscal') or '').strip()
    if regime != 'IR':
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("La déclaration 2072 ne concerne que les sociétés au régime IR.",suffixe=suffixe)
        flash("La déclaration 2072 ne concerne que les sociétés au régime IR.", "warning")
        return redirect(url_for('fiscal.fiscal_synthese'))

    annee_raw = request.form.get('annee', '')
    try:
        annee_int = int(annee_raw)
    except (TypeError, ValueError):
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Année invalide.",suffixe=suffixe)
        flash("Année invalide.", "danger")
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe))
    if not (2000 <= annee_int <= 2100):
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Année invalide.",suffixe=suffixe)
        flash("Année invalide.", "danger")
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe))

    retour = redirect(url_for('fiscal.fiscal_2072',
                              id_societe=id_societe, annee=annee_int))

    id_reg = (request.form.get('id_reg') or '').strip()
    if not id_reg:
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Régularisation non identifiée : aucun acquittement n'a été "
              "enregistré. Rechargez la page et réessayez.",suffixe=suffixe)
        flash("Régularisation non identifiée : aucun acquittement n'a été "
              "enregistré. Rechargez la page et réessayez.", "danger")
        return retour

    action = (request.form.get('action') or '').strip()

    if action == 'revenir':

        try:
            issue = revenir_sur_acquittement_qp_nr(id_reg, id_societe)
        except Exception as exc:
            logging.error("Retrait d'acquittement à vérifier : %s",exc,exc_info=True)
            return _vc05_incertain(url_for('fiscal.fiscal_2072',id_societe=id_societe,annee=annee_int),suffixe=suffixe)
        if issue == 'retire':
            flash("Acquittement retiré : les quotes-parts non récupérables "
                  "restées à 0 vous seront de nouveau signalées.", "success")
        elif issue == 'rien_a_retirer':
            flash("Aucune vérification n'était enregistrée sur cette "
                  "régularisation : rien n'a été modifié.", "info")
        else:

            if (est_carte_interne() or est_navigation_unifiee()):
                return _vc05_refus("Cette régularisation est introuvable dans cette société : "
                  "rien n'a été modifié.",suffixe=suffixe)
            flash("Cette régularisation est introuvable dans cette société : "
                  "rien n'a été modifié.", "warning")
        if est_navigation_unifiee():
            return reponse_navigation('succes', destination=retour.location)
        return retour

    if action != 'acquitter':
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Action inconnue : aucun acquittement n'a été enregistré.",suffixe=suffixe)
        flash("Action inconnue : aucun acquittement n'a été enregistré.",
              "danger")
        return retour

    annee_regularisation = annee_int - 1

    empreinte_courante = empreinte_acquittement_qp_nr(id_reg)
    if not empreinte_courante:

        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Rien à acquitter sur cette régularisation : aucune quote-part "
              "non récupérable n'y est restée à 0. Rechargez la page pour "
              "voir son état actuel.",suffixe=suffixe)
        flash("Rien à acquitter sur cette régularisation : aucune quote-part "
              "non récupérable n'y est restée à 0. Rechargez la page pour "
              "voir son état actuel.", "warning")
        return retour

    proposition = calculer_proposition_reintegration_copro(id_societe, annee_int)
    visibles = {e['id_reg'] for e in
                (proposition.get('rnr_quote_parts_partielles') or [])}
    visibles |= {e['id_reg'] for e in
                 (proposition.get('rnr_quote_parts_partielles_acquittees') or [])}
    if id_reg not in visibles:
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Cette régularisation n'est pas signalée sur cet écran : il n'y "
              "a rien à y vérifier pour l'instant. Rechargez la page pour voir "
              "les avertissements en cours.",suffixe=suffixe)
        flash("Cette régularisation n'est pas signalée sur cet écran : il n'y "
              "a rien à y vérifier pour l'instant. Rechargez la page pour voir "
              "les avertissements en cours.", "warning")
        return retour

    empreinte_vue = (request.form.get('empreinte_vue') or '').strip()
    if empreinte_vue != empreinte_courante:

        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("La ventilation de cette régularisation a changé depuis "
              "l'affichage de cette page : l'acquittement n'a pas été "
              "enregistré, pour ne pas vous faire valider un état que vous "
              "n'avez pas vu. Rechargez la page, vérifiez les quotes-parts "
              "affichées, puis acquittez de nouveau.",suffixe=suffixe)
        flash("La ventilation de cette régularisation a changé depuis "
              "l'affichage de cette page : l'acquittement n'a pas été "
              "enregistré, pour ne pas vous faire valider un état que vous "
              "n'avez pas vu. Rechargez la page, vérifiez les quotes-parts "
              "affichées, puis acquittez de nouveau.", "warning")
        return retour

    try:
        acquitte=acquitter_qp_nr_nulles(id_reg,id_societe,annee_regularisation,empreinte_courante)
    except Exception as exc:
        logging.error("Acquittement fiscal à vérifier : %s",exc,exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072',id_societe=id_societe,annee=annee_int),suffixe=suffixe)
    if acquitte:
        flash("Acquitté : ces quotes-parts non récupérables sont bien à 0. "
              "L'avertissement reviendra automatiquement si la ventilation "
              "de cette régularisation change.", "success")
    else:
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Acquittement impossible : cette régularisation n'est pas une "
              f"régularisation « Régularisé » non archivée de {annee_regularisation} "
              "rattachée à cette société. Rechargez la page pour voir la "
              "liste à jour.",suffixe=suffixe)
        flash("Acquittement impossible : cette régularisation n'est pas une "
              f"régularisation « Régularisé » non archivée de {annee_regularisation} "
              "rattachée à cette société. Rechargez la page pour voir la "
              "liste à jour.", "danger")
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=retour.location)
    return retour

def _garde_cles_2072(id_societe, suffixe=''):
    """Documentation retirée de la version publique."""
    societes = get_societes()
    soc = next((s for s in societes if s['id_societe'] == id_societe), None)
    message = None
    if not soc:
        message = "Société introuvable."
    elif (soc.get('regime_fiscal') or '').strip() != 'IR':
        message = "La déclaration 2072 ne concerne que les sociétés au régime IR."
    elif not entite_depose_2072(soc.get('regime_fiscal'), soc.get('forme_juridique')):
        message = "Les clés de répartition ne concernent que la déclaration 2072."
    annee_int = _annee_du_constat(id_societe)
    if message is None and annee_int is None:
        message = "Année invalide."
    elif message is None and annee_int < annee_plancher():
        message = (f"La répartition de {annee_int} ne peut pas être modifiée : le logiciel ne contient pas de données avant "
                   f"le {libelle_plancher()}.")
    if message:
        if est_carte_interne() or est_navigation_unifiee():
            return None, None, None, _vc05_refus(message, suffixe=suffixe)
        flash(message, "warning")
        return None, None, None, redirect(url_for('fiscal.fiscal_synthese'))
    return soc, societes, annee_int, None

def _refus_cle(message, id_societe, soc, societes, annee_int, saisie, suffixe='', saisie_offre=None):
    """Documentation retirée de la version publique."""
    if est_carte_interne() or est_navigation_unifiee():
        return _vc05_refus(message, suffixe=suffixe)
    flash(message, "danger")
    return _rendre_page_2072(id_societe, soc, societes, annee_int, saisie_cle=saisie, saisie_offre=saisie_offre)

def _noms_connus_des_biens(conn, parts):
    """Documentation retirée de la version publique."""
    noms = {}
    for bien, valeur in (parts or {}).items():
        if not str(valeur or '').strip():
            continue
        for type_action, motif in (('creation', 'Bien « %'), ('modification', 'Immeuble %')):
            try:
                ligne = conn.execute(
                    "SELECT description FROM journal_audit WHERE entite_type = 'bien' AND entite_id = ? AND type_action = ? "
                    "AND description LIKE ? ORDER BY id_action DESC LIMIT 1", (str(bien), type_action, motif)).fetchone()
            except Exception:
                ligne = None
            texte = str(ligne[0] or '') if ligne else ''
            if texte.startswith('Bien « ') and texte.endswith(' » créé'):
                adresse = texte[len('Bien « '):-len(' » créé')]
            elif texte.startswith('Immeuble ') and ' : ' in texte:
                adresse = texte[len('Immeuble '):].split(' : ', 1)[0]
            else:
                continue
            if adresse.strip():
                noms[str(bien)] = adresse.strip()
                break
    return noms

def _synthese_indisponible(suffixe=''):
    """Documentation retirée de la version publique."""
    message = "Impossible de générer la synthèse 2072 pour cette société."
    if est_carte_interne() or est_navigation_unifiee():
        return _vc05_refus(message, suffixe=suffixe)
    flash(message, "warning")
    return redirect(url_for('fiscal.fiscal_synthese'))

def _depot_pour_geste(id_societe, annee_int):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn_depot:
        return depot_de_l_annee(conn_depot, id_societe, annee_int, True)

def _succes_cle(id_societe, annee_int, message, ancre, categorie="success"):
    flash(message, categorie)
    if est_navigation_unifiee():

        destination = url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int, maj=secrets.token_hex(4)) + ancre
        return reponse_navigation('succes', destination=destination)
    return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int) + ancre)

def _journaliser_cle(type_action, id_societe, entite_id, description, avant='', apres='', entite_type='cle_repartition'):
    """Documentation retirée de la version publique."""
    try:
        enregistrer_action(type_action, entite_type, str(entite_id), description, avant, apres, id_societe=id_societe)
    except Exception as exc:
        logging.error("Journal d'une clé de répartition à vérifier : %s", exc, exc_info=True)

@bp.route('/fiscal/2072/<id_societe>/cle-charge', methods=['POST'])
def fiscal_2072_cle_charge(id_societe):
    """Documentation retirée de la version publique."""
    origine = (request.form.get('origine') or '').strip()
    id_origine = (request.form.get('id_origine') or '').strip()
    suffixe = f'-{origine}-{id_origine}'
    soc, societes, annee_int, refus = _garde_cles_2072(id_societe, suffixe)
    if refus is not None:
        return refus
    brut = (request.form.get('id_cle') or '').strip()
    confirmer = bool(request.form.get('confirmer_depose'))
    motif = request.form.get('motif', '')
    saisie = {'quoi': 'charge', 'origine': origine, 'id_origine': id_origine, 'id_cle': brut,
              'confirmer_depose': confirmer, 'motif': motif}
    synthese = get_synthese_2072(id_societe, annee_int)
    if not synthese:
        return _synthese_indisponible(suffixe)
    charges = synthese['charges_communes']['charges']
    admises = {(c['origine'], str(c['id'])) for c in charges if c['repartissable'] and not c.get('fermee')}
    libelle = next((c['libelle'] for c in charges if (c['origine'], str(c['id'])) == (origine, id_origine)), id_origine)
    depot = _depot_pour_geste(id_societe, annee_int)
    try:
        with get_db_context(commit=True) as conn:
            resultat = choisir_cle(conn, id_societe, annee_int, origine, id_origine, brut or None, admises,
                                   depot=depot, confirmer_depose=confirmer, motif=motif)
    except RepartitionRefusee as exc:
        return _refus_cle(message_pour_utilisateur(exc), id_societe, soc, societes, annee_int, saisie, suffixe)
    except Exception as exc:
        logging.error("Clé d'une charge commune à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int), suffixe=suffixe)
    ancre = '#fiscal-2072-charges-communes'
    if not resultat['change']:
        return _succes_cle(id_societe, annee_int, "Rien à changer : cette clé est déjà appliquée.", ancre, "info")
    _journaliser_cle('modification', id_societe, id_origine,
                     description_choix_cle(libelle, annee_int, resultat['avant'], resultat['apres'], motif if depot else ''),
                     resultat['avant'], resultat['apres'])
    return _succes_cle(id_societe, annee_int, "Répartition de la charge mise à jour.", ancre)

@bp.route('/fiscal/2072/<id_societe>/cles', methods=['POST'])
def fiscal_2072_cles(id_societe):
    """Documentation retirée de la version publique."""
    soc, societes, annee_int, refus = _garde_cles_2072(id_societe)
    if refus is not None:
        return refus
    nom, note = request.form.get('nom', ''), request.form.get('note', '')
    parts = {champ[len('part_'):]: valeur for champ, valeur in request.form.items() if champ.startswith('part_')}
    saisie = {'quoi': 'creer', 'nom': nom, 'note': note, 'parts': parts}
    try:
        with get_db_context(commit=True) as conn:

            admis = biens_admis_dans_une_cle(conn, id_societe, annee_int, parts, noms_connus=_noms_connus_des_biens(conn, parts))
            id_cle = creer_cle(conn, id_societe, nom, note, parts, admis)
    except RepartitionRefusee as exc:
        return _refus_cle(message_pour_utilisateur(exc), id_societe, soc, societes, annee_int, saisie)
    except Exception as exc:
        logging.error("Création d'une clé de répartition à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))
    _journaliser_cle('creation', id_societe, id_cle, f"Clé de répartition « {nom.strip()} » créée",
                     '', ', '.join(f"{bien} {valeur.strip()} %" for bien, valeur in sorted(parts.items()) if valeur.strip()))
    return _succes_cle(id_societe, annee_int, "Clé enregistrée.", '#fiscal-2072-cles')

@bp.route('/fiscal/2072/<id_societe>/cles/<int:id_cle>', methods=['POST'])
def fiscal_2072_cle(id_societe, id_cle):
    """Documentation retirée de la version publique."""
    action = (request.form.get('action') or '').strip()
    soc, societes, annee_int, refus = _garde_cles_2072(id_societe, f'-{action}')
    if refus is not None:
        return refus
    suffixe = f'-{action}'
    ancre = '#fiscal-2072-cles'
    nom, note = request.form.get('nom', ''), request.form.get('note', '')
    saisie = {'quoi': 'modifier', 'id_cle': id_cle, 'nom': nom, 'note': note} if action == 'modifier' else {}
    try:
        with get_db_context(commit=True) as conn:
            if action == 'modifier':
                resultat = modifier_cle(conn, id_societe, id_cle, nom, note)
            elif action in ('archiver', 'reactiver'):
                resultat = archiver_cle(conn, id_societe, id_cle, archive=(action == 'archiver'))
            else:
                raise RepartitionRefusee("Cette action n'est pas reconnue par le logiciel : rien n'a été enregistré. "
                                         "Rechargez la page de la déclaration 2072, puis refaites votre choix avec les boutons de la page.")
    except RepartitionRefusee as exc:
        return _refus_cle(message_pour_utilisateur(exc), id_societe, soc, societes, annee_int, saisie, suffixe)
    except Exception as exc:
        logging.error("Geste sur une clé de répartition à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int), suffixe=suffixe)
    if action == 'modifier':
        if resultat['change']:
            avant, apres = resultat['avant'], resultat['apres']
            _journaliser_cle('modification', id_societe, id_cle, f"Clé de répartition « {avant['nom']} » modifiée",
                             f"nom : {avant['nom']} ; note : {avant['note']}", f"nom : {apres['nom']} ; note : {apres['note']}")
        return _succes_cle(id_societe, annee_int, "Clé modifiée.", ancre)
    if resultat['change']:
        _journaliser_cle('modification', id_societe, id_cle,
                         f"Clé de répartition « {resultat['nom']} » {'archivée' if action == 'archiver' else 'réactivée'}")
    return _succes_cle(id_societe, annee_int, "Clé archivée." if action == 'archiver' else "Clé réactivée.", ancre)

@bp.route('/fiscal/2072/<id_societe>/immeuble-offre', methods=['POST'])
def fiscal_2072_immeuble_offre(id_societe):
    """Documentation retirée de la version publique."""
    id_bien = (request.form.get('id_bien') or '').strip()
    offre = (request.form.get('offre') or '').strip()
    suffixe = f'-{id_bien}-{offre or "annuler"}'
    soc, societes, annee_int, refus = _garde_cles_2072(id_societe, suffixe)
    if refus is not None:
        return refus
    confirmer = bool(request.form.get('confirmer_depose'))
    motif = request.form.get('motif', '')
    saisie = {'id_bien': id_bien, 'offre': offre, 'confirmer_depose': confirmer, 'motif': motif}
    synthese = get_synthese_2072(id_societe, annee_int)
    if not synthese:
        return _synthese_indisponible(suffixe)
    vides = synthese['charges_communes']['immeubles_vides']
    admis = {v['id_bien']: v['a_un_logement'] for v in vides}
    adresse = next((v['adresse'] for v in vides if v['id_bien'] == id_bien), id_bien)
    depot = _depot_pour_geste(id_societe, annee_int)
    try:
        with get_db_context(commit=True) as conn:
            resultat = repondre_immeuble(conn, id_societe, annee_int, id_bien, offre, admis,
                                         depot=depot, confirmer_depose=confirmer, motif=motif)
    except RepartitionRefusee as exc:
        fiche = next((v.get('id_bien_fiche') for v in vides if v['id_bien'] == id_bien and v['a_un_logement']), None)
        if est_navigation_unifiee() and fiche and offre == 'offert' and exc.message_utilisateur == REFUS_LOGEMENT_OFFERT:

            bloc = render_template('_navigation_refus_lien.html', action=request.path, url=url_for('biens.biens_modifier', id_bien=fiche) + '#mise-en-location',
                                   libelle=LIBELLE_LIEN_MISE_EN_LOCATION,
                                   nav_formulaire=request.form.get('nav_formulaire') or request.headers.get('X-Nav-Formulaire', ''))
            return reponse_navigation('refus', messages=[message_pour_utilisateur(exc)], formulaire_html=bloc)
        return _refus_cle(message_pour_utilisateur(exc), id_societe, soc, societes, annee_int, {}, suffixe, saisie_offre=saisie)
    except Exception as exc:
        logging.error("Réponse sur un immeuble vide à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int), suffixe=suffixe)
    ancre = '#fiscal-2072-charges-communes'
    if not resultat['change']:
        return _succes_cle(id_societe, annee_int, "Rien à changer : cette réponse est déjà enregistrée.", ancre, "info")
    _journaliser_cle('modification', id_societe, id_bien,
                     description_reponse_immeuble(adresse, annee_int, offre, motif if depot else ''),
                     resultat['avant'], resultat['apres'], entite_type='bien')
    return _succes_cle(id_societe, annee_int, "Réponse annulée." if offre == '' else "Réponse enregistrée.", ancre)

@bp.route('/fiscal/2072/<id_societe>/attestation/<id_associe>')
def fiscal_2072_attestation(id_societe, id_associe):
    """Documentation retirée de la version publique."""

    societes = get_societes()
    soc = next((s for s in societes if s['id_societe'] == id_societe), None)
    if not soc:
        if est_carte_interne():
            abort(404, description="Société indisponible pour cette déclaration.")
        flash("Société introuvable.", "danger")
        return redirect(url_for('fiscal.fiscal_synthese'))

    if not entite_depose_2072(soc.get('regime_fiscal'), soc.get('forme_juridique')):
        flash("Attestation 2072 non applicable à cette société.", "warning")
        return redirect(url_for('fiscal.fiscal_synthese'))

    annee_int = _lire_annee(request.args.get('annee'))

    message_avant = _message_avant_demarrage(annee_int)
    if message_avant:
        flash(message_avant, 'warning')
        return redirect(url_for('fiscal.fiscal_synthese', societe=id_societe, annee=annee_int))

    synthese = get_synthese_2072(id_societe, annee_int)
    if not synthese:
        flash("Impossible de générer l'attestation.", "warning")
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))

    points_provisoires = points_provisoires_2072(id_societe, annee_int, synthese=synthese) or []

    repartition = synthese.get('repartition') or {}
    a_corriger = parts_a_corriger(repartition)

    motif_parts = None
    if a_corriger:
        if repartition.get('parts_coherentes') is False:

            motif_parts = (repartition.get('alertes') or [None])[0] or (
                f"total = {repartition.get('total_pct', 0):.2f} %, attendu 100 %")
        else:
            motif_parts = point_parts_incoherentes(id_societe, soc.get('nom_societe'))['message']
    if a_corriger:
        motif = str(motif_parts).rstrip('.')
        flash(
            f"Attestation non générée : la répartition des parts associés est "
            f"incohérente ({motif}). "
            f"Corrigez la répartition avant de générer une attestation.",
            'danger'
        )
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))

    personnes = repartition.get('personnes', [])
    associe_data = next((p for p in personnes if id_associe in p['ids_associe']), None)

    if not associe_data:
        flash("Associé introuvable dans la répartition.", "warning")
        return redirect(url_for('fiscal.fiscal_2072', id_societe=id_societe, annee=annee_int))

    associe_complet = get_associe(id_associe)
    lignes_adresse = [(l.get('date_entree') or '', i, get_associe(l['id_associe']))
                      for i, l in enumerate(associe_data['lignes'])]
    lignes_adresse = [t for t in lignes_adresse if t[2] and str(t[2].get('adresse') or '').strip()]
    if lignes_adresse:
        associe_complet = max(lignes_adresse, key=lambda t: (t[0], t[1]))[2]

    try:
        dossier_qualite = get_preparation_fiscale_assistee(id_societe, annee_int)
    except Exception:
        dossier_qualite = None
    statut_qualite = (
        (dossier_qualite.get('preuves_p6') or {}).get('controle_qualite_fiscale')
        if dossier_qualite else None
    )

    immeubles_cadre = synthese.get('immeubles') or []
    tous_immeubles_prets = bool(immeubles_cadre) and all(im.get('retire') for im in immeubles_cadre)
    return render_template('fiscal_2072_attestation.html',
                           tous_immeubles_prets=tous_immeubles_prets,
                           synthese=synthese,
                           parts_a_corriger=a_corriger, motif_parts=motif_parts,
                           points_provisoires=points_provisoires,
                           associe=associe_data,
                           associe_complet=associe_complet,
                           annee=str(annee_int),
                           soc=soc,
                           date_emission=date.today().strftime('%d/%m/%Y'),
                           statut_qualite=statut_qualite)

def _annee_preparation_fiscale(raw_value=None):
    plancher = annee_plancher()
    try:
        annee_int = (
            int(raw_value)
            if raw_value is not None
            else plancher
        )
    except (TypeError, ValueError):
        annee_int = plancher
    return max(plancher, annee_int)

@bp.route('/fiscal/preparation')
def fiscal_preparation():
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import MENTION_PREPARATION
    from services.preparation_fiscale_assistee import (
        get_preparation_toutes_societes_assistee,
    )

    annees = get_annees_flux()
    annee_int = _annee_preparation_fiscale(request.args.get('annee'))

    dossiers = get_preparation_toutes_societes_assistee(annee_int)

    return render_template(
        'fiscal_preparation.html', **_vc05_contexte('Préparation fiscale — toutes sociétés',annee_int,retour=url_for('fiscal.fiscal_hub')),
        dossiers=dossiers,
        annee=str(annee_int),
        annees=annees,
        mention=MENTION_PREPARATION,
    )

@bp.route('/fiscal/preparation/export/<id_societe>')
def fiscal_preparation_export(id_societe):
    """Documentation retirée de la version publique."""
    from services.preparation_fiscale_assistee import construire_export_csv_assistee

    annee_int = _annee_preparation_fiscale(request.args.get('annee'))

    _vc05_cibles(id_societe)
    contenu = construire_export_csv_assistee(id_societe, annee_int)
    if contenu is None:
        flash("Societe introuvable.", "danger")
        return redirect(url_for('fiscal.fiscal_preparation', annee=annee_int))

    payload = '﻿'.encode('utf-8') + contenu.encode('utf-8')
    nom_fichier = f"preparation_fiscale_{annee_int}_{id_societe}.csv"

    return send_file(io.BytesIO(payload), mimetype='text/csv', as_attachment=True, download_name=nom_fichier)

