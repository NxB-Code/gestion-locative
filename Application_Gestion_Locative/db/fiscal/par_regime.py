"""Documentation retirée de la version publique."""
import logging
from urllib.parse import quote

from db.biens_prets_gratuits import lire_prets_gratuits
from db.core import get_db_context
from ._commun import (_depenses_reelles_par_case, _calcul_charges_bien, cases_reelles_hors_teom, teom_227_par_bien, informations_rattachement, depenses_hors_banque,
                      corrections_proposees, point_tva_nom_facture)
from .regimes_fiscaux import REGIMES_FISCAUX
from .amortissements import (
    calculer_amortissements,
    _REGIMES_AMORTISSABLES,
    calculer_stock_39c,
    get_reliquat_39c_initial,
    travaux_engages_par_bien,
    travaux_en_charge_a_corriger,
    biens_travaux_retenus_ttc_sans_tva,
    CAUSE_DATE_FIN_MANQUANTE,
    CAUSE_MONTANT_HT_MANQUANT,
    texte_dotation_non_calculee,
)
from .synthese_2044 import travaux_payes_par_bien
from .moteur_ir import resultat_ir
from .immeubles_2072 import membre_sans_objet
from .creances import (
    bornes_annee_civile,
    filtre_mois_information,
    loyers_non_encaisses,
    mention_tva_impayes,
    point_flux_a_cheval,
    point_mois_mal_formes,
    point_montants_ht_ttc,
    recettes_dues,
    remises_accordees,
)
from db.plancher import date_plancher, libelle_plancher
from .deficits_is import calculer_stock_deficits_is
from .emprunts_fiscal import interets_emprunt
from .exercice import bornes_exercice, parametres_is

logger = logging.getLogger(__name__)






_CODES_POINTS_EMPRUNT = {'A1': 'emprunt_echeance_entiere', 'A2': 'emprunt_tableau_incomplet',
                         'A3': 'emprunt_depenses_absorbees'}
_NOTE_CAPITAL = " Le capital n'est pas une charge déductible (art. 39-1 CGI) : seuls les intérêts le sont."


def _points_emprunt(conn, id_societe, annee, bornes):
    """Documentation retirée de la version publique."""
    points = []
    for a in interets_emprunt(conn, id_societe, annee, bornes=bornes)['alertes']:
        a1 = a['code'] == 'A1'
        points.append({
            'code': _CODES_POINTS_EMPRUNT[a['code']], 'nombre': a.get('nombre', 1),
            'montant': a['nombre'] * a['montant'] if a1 else int(a.get('montant', 0)),
            'message': a['message'] + (_NOTE_CAPITAL if a1 else ''),
            'lien': a['lien'], 'libelle_lien': 'Ouvrir les emprunts', 'rend_provisoire': True,
        })
    return points


_TEXTE_TRAVAUX_FIN_MANQUANTE = "Date de fin des travaux manquante : saisissez-la pour que la dépense soit déduite."
_TEXTE_TRAVAUX_HT_MANQUANT = "Montant hors taxe des travaux à saisir."
TEXTE_BIEN_SANS_TVA = "Ce bien est noté loué sans TVA : ses travaux sont retenus TTC."
_POINTS_TRAVAUX = {
    CAUSE_DATE_FIN_MANQUANTE: ('travaux_date_fin_manquante', _TEXTE_TRAVAUX_FIN_MANQUANTE),
    CAUSE_MONTANT_HT_MANQUANT: ('travaux_montant_ht_manquant', _TEXTE_TRAVAUX_HT_MANQUANT),
}


def _points_travaux(conn, id_societe, bornes):
    """Documentation retirée de la version publique."""
    par_cause = {}
    for a in travaux_en_charge_a_corriger(conn, id_societe, *bornes):
        par_cause.setdefault(a['cause'], []).append(a)
    points = []
    for cause, (code, message) in _POINTS_TRAVAUX.items():
        lignes = par_cause.get(cause)
        if not lignes:
            continue
        seul = len(lignes) == 1
        points.append({
            'code': code, 'nombre': len(lignes), 'montant': sum(l['montant'] for l in lignes), 'message': message,
            'lien': f"/travaux/{quote(str(lignes[0]['id_travaux']), safe='')}/modifier" if seul else '/travaux',
            'libelle_lien': 'Ouvrir le travail' if seul else 'Ouvrir les travaux', 'rend_provisoire': True,
        })
    return points


def _point_dotation_non_calculee(messages):
    """Documentation retirée de la version publique."""
    if not messages:
        return None
    return {'code': 'dotation_non_calculee', 'nombre': len(messages), 'montant': 0, 'message': ' '.join(messages),
            'lien': '', 'libelle_lien': '', 'rend_provisoire': True}


def _point_stock_travaux_ht_manquant(exercices):
    """Documentation retirée de la version publique."""
    if not exercices:
        return None
    annees = [str(e) for e in exercices]
    if len(annees) == 1:
        precision = f"de l'exercice clos en {annees[0]}"
    else:
        precision = f"des exercices clos en {', '.join(annees[:-1])} et {annees[-1]}"
    return {'code': 'stock_travaux_ht_manquant', 'nombre': len(exercices), 'montant': 0,
            'message': ("Déficits et amortissements reportés provisoires : saisissez le montant hors taxe des travaux "
                        f"{precision}."),
            'lien': '/travaux', 'libelle_lien': 'Ouvrir les travaux', 'rend_provisoire': True}


def _point_stock_incomplet(id_societe, deficits):
    """Documentation retirée de la version publique."""
    if not deficits['utilisable']:
        return None
    incomplets, entiers = deficits['exercices_incomplets'], deficits['exercices_emprunt_entier']
    if not incomplets and not entiers:
        return None
    phrases = []
    if incomplets:
        phrases.append("Stock reconstitué sur des exercices antérieurs aux données : saisissez la 2058-B du dernier exercice "
                       f"clos. Exercices concernés : clos en {', '.join(str(e) for e in incomplets)}.")
    if entiers:
        phrases.append("Stock reconstitué sur des exercices qui déduisent des échéances d'emprunt entières, capital compris "
                       "(art. 39-1 CGI : seuls les intérêts sont déductibles) : saisissez la 2058-B du dernier exercice clos. "
                       f"Exercices concernés : clos en {', '.join(str(e) for e in entiers)}.")
    return {'code': 'deficits_is_stock_incomplet', 'nombre': len(set(incomplets) | set(entiers)), 'montant': 0,
            'message': ' '.join(phrases),
            'lien': f"/societes/{quote(str(id_societe), safe='')}/modifier", 'libelle_lien': 'Saisir la 2058-B',
            'rend_provisoire': True}


def _fr(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def _point_exercice_incomplet(conn, exercice):
    """Documentation retirée de la version publique."""
    depuis = date_plancher(conn)
    if exercice['debut'] >= depuis:
        return None
    periode = f"du {_fr(exercice['debut'])} au {_fr(exercice['fin'])}"
    if exercice['fin'] < depuis:
        message = (f"Exercice sans donnée : le logiciel ne contient rien avant le {libelle_plancher(conn)} et cet exercice "
                   f"({periode}) est antérieur. Le résultat affiché est vide, ce n'est pas une déclaration.")
    else:
        message = (f"Exercice incomplet : les données commencent le {libelle_plancher(conn)} alors que l'exercice {periode} "
                   f"commence le {_fr(exercice['debut'])}. Le résultat ne porte que sur la période à partir du "
                   f"{libelle_plancher(conn)} : estimation partielle, qui ne vaut pas déclaration.")
    return {'code': 'exercice_incomplet', 'nombre': 1, 'montant': 0, 'message': message, 'lien': '', 'libelle_lien': '',
            'rend_provisoire': True, 'donnees_depuis': depuis}









_CODES_CHARGES_BIEN = ('221', '222', '223', '224', '225', '227', '229', '250')

_CODES_SANS_BIEN = ('221', '223', '224', '227', '229', '250')

_NOTE_ASSIETTE_FONCIER = (
    "Assiette alignée le 18/07 sur la règle 2044 (part LOYER "
    "des encaissements, hors charges — CGI art. 29) : les "
    "années passées affichées suivent la même règle."
)


def _alerte_sans_bien(montant):
    """Documentation retirée de la version publique."""
    return (
        f"Dépenses déductibles sans bien rattaché : "
        f"{montant / 100:.2f} € intégrées au total de la "
        f"société (rattachez-les à un bien pour un détail par bien exact)."
    )


def _alerte_a_classer(montants_par_categorie, amortissable):
    """Documentation retirée de la version publique."""
    detail = ', '.join(
        f"{cat} ({montant / 100:.2f} €)"
        for cat, montant in sorted(montants_par_categorie.items())
    )
    geste = (
        " — à immobiliser ou à passer en charge : ouvrez Dépenses, "
        "filtrez la catégorie et choisissez la bonne catégorie."
        if amortissable else
        " — ouvrez Dépenses, filtrez la catégorie et choisissez la "
        "bonne catégorie (une charge, ou une catégorie « non "
        "déductible »)."
    )
    return "Dépenses à classer (exclues du total) : " + detail + geste


def presenter_v2_ir(resultat, soc, biens_params):
    """Documentation retirée de la version publique."""
    lignes_ir = resultat['lignes']
    par_bien = resultat['par_bien']
    tresorerie = resultat['tresorerie_par_bien']
    temoins = resultat['temoins']

    lignes = []
    for id_bien, flux in tresorerie.items():
        pb = par_bien[id_bien]
        charges = sum(pb[code] for code in _CODES_CHARGES_BIEN)
        lignes.append({
            'id_bien':           id_bien,
            'adresse':           biens_params.get(id_bien, {}).get('adresse_complete'),
            'loyers_bruts':      pb['211'],
            'loyers_appeles':    flux['loyers_appeles'],
            'loyers_encaisses':  flux['encaisse_ttc'],
            'taxe_fonciere':     pb['227'],
            'assurance':         pb['223'],
            'interet_emprunt':   pb['250'],
            'frais_gestion':     pb['221'],
            'travaux':           pb['224'],
            'copro':             pb['229'],
            'charges_encaissees': flux['charges_appelees'],
            'total_charges':     charges,
            'amortissements':    0,
            'revenu_net':        pb['211'] - charges,
            'part_loyer_encaissee':  pb['211'],
            'provisions_encaissees': pb['provisions'],
        })

    alertes = []

    sans_bien = sum(par_bien.get('', {}).get(code, 0) - resultat['reste_arrondi'].get(code, 0)
                    for code in _CODES_SANS_BIEN)
    if sans_bien:
        alertes.append(_alerte_sans_bien(sans_bien))
    if temoins.get('avertissement_travaux'):
        alertes.append(temoins['avertissement_travaux'])
    a_classer = {c['categorie']: c['montant'] for c in temoins.get('categories_non_mappees') or []}
    if a_classer:
        alertes.append(_alerte_a_classer(a_classer, amortissable=False))
    seuil_micro_cents = REGIMES_FISCAUX['Micro-foncier']['seuil_max'] * 100
    if lignes_ir['211'] < seuil_micro_cents:
        alertes.append(
            f"Comparaison indicative micro-foncier : recettes de cette entité "
            f"({lignes_ir['211'] / 100:.0f}€), seuil de 15 000€ apprécié au foyer. "
            "Éligibilité non déterminée par ce montant : vérifier les revenus bruts "
            "du foyer, les exclusions et les options en cours ; les seuls revenus "
            "de parts de SCI/FPI ne suffisent pas."
        )
    alertes.append(_NOTE_ASSIETTE_FONCIER)

    revenu = lignes_ir['261']
    totaux = {
        'loyers_bruts':        lignes_ir['211'],
        'charges_deductibles': lignes_ir['211'] - revenu,
        'amortissements':      0,
        'revenu_net':          revenu,
        'revenu_imposable':    revenu,
        'impot_estime':        0,
    }
    return {
        'id_societe':    soc['id_societe'],
        'nom_societe':   soc['nom_societe'],
        'regime_fiscal': 'IR',
        'formulaire':    '2044',
        'lignes':        lignes,
        'totaux':        totaux,
        'alertes':       alertes,
        'depenses_non_deductibles': [dict(x) for x in sorted(temoins.get('depenses_non_deductibles') or [],
                                                             key=lambda x: x['categorie'])],



        'depenses_hors_bien': sans_bien,
        'lignes_formulaire': {
            '110': lignes_ir['211'],
            '221': lignes_ir['221'],
            '222': lignes_ir['222'],
            '223': lignes_ir['223'],
            '224': lignes_ir['224'],
            '225': lignes_ir['225'],
            '227': lignes_ir['227'],
            '229': lignes_ir['229'],
            '230': lignes_ir['230'],
            '250': lignes_ir['250'],
            '260': lignes_ir['240'] + lignes_ir['250'],
            '420': max(revenu, 0),
            '430': max(-revenu, 0),
        },
        'estimations':   [],
    }








_CHAMPS_FIXES_PAR_CASE = {
    '227': ('taxe_fonciere',      'Taxe foncière (hors TEOM)'),
    '223': ('assurance_annuelle', 'Assurance'),
    '250': ('interet_emprunt',    "Intérêts d'emprunt"),
    '221': ('frais_gestion_pct',  'Frais de gestion'),
}









REGIMES_A_PROVISION_CREANCES = ('LMNP', 'LMP', 'IS')


def regime_lu_par_la_synthese(soc):
    """Documentation retirée de la version publique."""
    regime = (soc.get('regime_fiscal') or 'IR').strip() or 'IR'
    return regime if regime in REGIMES_FISCAUX else 'IR'





TEXTE_REGIMES_CONTRADICTOIRES = (
    "Régime à vérifier : la fiche de la société indique deux régimes qui se contredisent "
    "(« Régime fiscal » et « Regime fiscal 2026 »). Corrigez-la avant de lire ses montants.")
LIBELLE_LIEN_REGIMES_CONTRADICTOIRES = "Ouvrir la fiche de la société"







_FAMILLES_REGIME_FISCAL = {'IR': 'IR', 'Micro-foncier': 'IR', 'LMNP': 'IR', 'LMP': 'IR', 'IS': 'IS'}
_FAMILLES_REGIME_2026 = {'2072-IR': 'IR', 'LMNP-BIC': 'IR', 'mixte-BIC-2044': 'IR', '2065-IS': 'IS'}


def regimes_contradictoires(soc):
    """Documentation retirée de la version publique."""
    historique = _FAMILLES_REGIME_FISCAL.get((soc.get('regime_fiscal') or '').strip())
    de_2026 = _FAMILLES_REGIME_2026.get((soc.get('regime_fiscal_2026') or '').strip())
    return bool(historique) and bool(de_2026) and historique != de_2026


def _ligne_regime_a_verifier(soc):
    """Documentation retirée de la version publique."""
    return {
        'id_societe':    soc['id_societe'],
        'nom_societe':   soc['nom_societe'],
        'regime_fiscal': (soc.get('regime_fiscal') or '').strip(),
        'formulaire':    '',
        'lignes':        [],
        'totaux':        {'loyers_bruts': 0, 'charges_deductibles': 0, 'amortissements': 0, 'revenu_net': 0,
                          'revenu_imposable': 0, 'impot_estime': 0},
        'alertes':       [],
        'depenses_non_deductibles': [],
        'depenses_hors_bien': 0,
        'lignes_formulaire': {},
        'estimations':   [],
        'regime_a_verifier': {'message': TEXTE_REGIMES_CONTRADICTOIRES, 'libelle_lien': LIBELLE_LIEN_REGIMES_CONTRADICTOIRES},
    }


def provision_creances_lue(soc):
    """Documentation retirée de la version publique."""
    return regime_lu_par_la_synthese(soc) in REGIMES_A_PROVISION_CREANCES


def get_synthese_fiscale_v2(annee, id_societe=None, resultat=None, resultats_ir=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:


        if id_societe:
            societes_rows = conn.execute(
                "SELECT * FROM societes WHERE id_societe=?", (id_societe,)
            ).fetchall()
        else:
            societes_rows = conn.execute("SELECT * FROM societes").fetchall()

















        travaux_maps = {}

        def travaux_map_du_regime(regime_lu, id_soc=None, bornes_ex=None):
            """Documentation retirée de la version publique."""
            cle = ('engagement', id_soc, bornes_ex) if regime_lu in _REGIMES_AMORTISSABLES else ('paiement',)
            if cle not in travaux_maps:
                if cle[0] == 'paiement':
                    travaux_maps[cle] = travaux_payes_par_bien(conn, annee)
                else:
                    travaux_maps[cle] = travaux_engages_par_bien(conn, id_soc, *bornes_ex)
            return travaux_maps[cle]

        biens_params = {r['id_bien']: dict(r) for r in conn.execute("SELECT * FROM biens").fetchall()}

        result_societes = []
        total_global = {
            'loyers_bruts': 0,
            'charges_deductibles': 0,
            'amortissements': 0,
            'revenu_net': 0,
            'revenu_imposable': 0,
            'impot_estime': 0,
        }


        if resultat is not None:
            if not id_societe:
                raise ValueError("`resultat=` demande `id_societe` : un calcul est celui d'UNE société.")
            resultats_ir = {} if resultats_ir is None else resultats_ir
            resultats_ir[id_societe] = resultat_ir(id_societe, annee, resultat)
        elif resultats_ir is None:
            resultats_ir = {}

        def calcul_unique(id_soc):
            """Documentation retirée de la version publique."""
            resultats_ir[id_soc] = resultat_ir(id_soc, annee, resultats_ir.get(id_soc))
            return resultats_ir[id_soc]

        for soc in societes_rows:
            soc = dict(soc)


            if regimes_contradictoires(soc):
                result_societes.append(_ligne_regime_a_verifier(soc))
                continue
            regime = regime_lu_par_la_synthese(soc)
            ref = REGIMES_FISCAUX[regime]


            if regime == 'IR':
                societe_ir = presenter_v2_ir(calcul_unique(soc['id_societe']), soc, biens_params)
                for k in total_global:
                    total_global[k] = total_global[k] + societe_ir['totaux'][k]
                result_societes.append(societe_ir)
                continue




            amortit = regime in _REGIMES_AMORTISSABLES
            if amortit:
                exercice = bornes_exercice(conn, soc['id_societe'], annee)
                bornes_ex = (exercice['debut'], exercice['fin'])
                periode_flux = (exercice['debut_flux'], exercice['fin'])

                point_exercice_incomplet = _point_exercice_incomplet(conn, exercice)
                points_emprunt = _points_emprunt(conn, soc['id_societe'], annee, bornes_ex)
                points_travaux = _points_travaux(conn, soc['id_societe'], bornes_ex)
            else:
                exercice, bornes_ex, periode_flux = None, None, bornes_annee_civile(annee)
                point_exercice_incomplet, points_emprunt, points_travaux = None, [], []


            messages_dotation = []
            total_amort_a_servir = False



            sql_mois, params_mois = filtre_mois_information(*periode_flux, annee_ir=None if amortit else annee)





            loyers = conn.execute("""
                SELECT b.id_bien, b.adresse_complete,
                       COALESCE(SUM(f.loyer_hc_appele),0)     AS loyers_appeles,
                       COALESCE(SUM(f.total_encaisse_reel),0)  AS loyers_encaisses,
                       COALESCE(SUM(f.charges_appelees),0)    AS charges_encaissees
                FROM biens b
                LEFT JOIN locataires l ON l.id_bien_affecte = b.id_bien
                LEFT JOIN flux_financiers f ON f.id_locataire = l.id_locataire
                                           AND """ + sql_mois + """
                                           AND f.archive = 0
                WHERE b.id_societe = ?
                GROUP BY b.id_bien
                ORDER BY b.id_bien
            """, (*params_mois, soc['id_societe'])).fetchall()















            flux_ventilation = conn.execute("""
                SELECT b.id_bien, f.loyer_hc_appele, f.charges_appelees,
                       f.total_encaisse_reel,
                       COALESCE(b.gestion_deleguee, 0) AS gestion_deleguee
                FROM flux_financiers f
                JOIN locataires l ON l.id_locataire = f.id_locataire
                JOIN biens b ON b.id_bien = l.id_bien_affecte
                WHERE b.id_societe = ?
                  AND """ + sql_mois + """
                  AND f.archive = 0
            """, (soc['id_societe'], *params_mois)).fetchall()
            part_loyer_par_bien = {}
            provisions_par_bien = {}
            for fx in flux_ventilation:
                loyer_hc_fx       = int(fx['loyer_hc_appele'] or 0)
                charges_fx        = int(fx['charges_appelees'] or 0)
                encaisse_fx       = int(fx['total_encaisse_reel'] or 0)
                appels_propres_fx = loyer_hc_fx + charges_fx
                if appels_propres_fx > 0 and encaisse_fx != 0:
                    part_loyer_fx = (encaisse_fx * loyer_hc_fx) // appels_propres_fx
                else:
                    part_loyer_fx = encaisse_fx
                bid = fx['id_bien']
                part_loyer_par_bien[bid] = part_loyer_par_bien.get(bid, 0) + part_loyer_fx
                provisions_par_bien[bid] = provisions_par_bien.get(bid, 0) + (encaisse_fx - part_loyer_fx)










            depenses_case_bien, depenses_case_total, dep_non_mappees, \
                dep_non_deductibles = _depenses_reelles_par_case(
                    conn, soc['id_societe'], annee,
                    regime=('bic_is' if regime in _REGIMES_AMORTISSABLES
                            else 'foncier'),
                    avec_information=True, bornes=bornes_ex)
            cases_reelles = cases_reelles_hors_teom(depenses_case_bien, regime in _REGIMES_AMORTISSABLES)



            creances_bic = (recettes_dues(conn, soc['id_societe'], *periode_flux) if amortit else {})


            remises_bic = (remises_accordees(conn, soc['id_societe'], *bornes_ex) if amortit else {})

            lignes       = []
            alertes      = []
            estimations  = []
            fixes_total  = {case: 0 for case in _CHAMPS_FIXES_PAR_CASE}
            tot_loyers   = 0
            tot_charges  = 0
            tot_amort    = 0
            tot_travaux_module = 0





            lignes_form  = {}

            travaux_map = travaux_map_du_regime(regime, soc['id_societe'], bornes_ex)
            for b in loyers:
                b = dict(b)
                params = biens_params.get(b['id_bien'], {})
                du_bien = creances_bic.get(b['id_bien']) or {}
                if regime in _REGIMES_AMORTISSABLES:


                    b['charges_encaissees'] = int(du_bien.get('provisions', 0))
                    b['loyers_appeles'] = int(du_bien.get('loyer_hc', 0))
                depenses_bien = {
                    case: mapping.get(b['id_bien'], 0)
                    for case, mapping in depenses_case_bien.items()
                }
                ch     = _calcul_charges_bien(b, params, travaux_map,
                                              depenses_bien=depenses_bien,
                                              cases_reelles=cases_reelles,
                                              teom_227=teom_227_par_bien(depenses_case_bien, regime in _REGIMES_AMORTISSABLES).get(b['id_bien'], 0))
                tot_travaux_module += int(travaux_map.get(b['id_bien'], 0))




                valeurs_fixes = {
                    '227': params.get('taxe_fonciere') or 0,
                    '223': params.get('assurance_annuelle') or 0,
                    '250': params.get('interet_emprunt') or 0,
                    '221': ch['gestion_estimee'],
                }
                for case, montant_fixe in valeurs_fixes.items():
                    if montant_fixe <= 0:
                        continue
                    fixes_total[case] += montant_fixe
                    if case not in cases_reelles:
                        champ, label = _CHAMPS_FIXES_PAR_CASE[case]
                        estimations.append({
                            'champ':   champ,
                            'label':   label,
                            'id_bien': b['id_bien'],
                            'adresse': b['adresse_complete'],
                            'montant': montant_fixe,
                        })



                loyers_encaisses = int(b['loyers_encaisses'])
                loyers_appeles   = int(b['loyers_appeles'])
                remise_bien = int(remises_bic.get(b['id_bien'], 0))
                recette_bien = (int(du_bien.get('total', 0)) - remise_bien if regime in _REGIMES_AMORTISSABLES
                                else loyers_encaisses)
                revenu_net_bien  = recette_bien - ch['total']



                part_loyer_bien = part_loyer_par_bien.get(b['id_bien'], 0)
                provisions_bien = provisions_par_bien.get(b['id_bien'], 0)

                tot_loyers  += recette_bien
                tot_charges += ch['total']


                amort_bien = 0
                dotation_en_echec = False
                if regime in _REGIMES_AMORTISSABLES:
                    try:
                        a = calculer_amortissements(b['id_bien'], annee, bornes=bornes_ex)
                        amort_bien = int(a['total_dotation'])
                    except Exception:

                        logger.warning("Dotation non calculée pour le bien %s (exercice %s)", b['id_bien'], annee,
                                       exc_info=True)
                        amort_bien = 0
                        dotation_en_echec = total_amort_a_servir = True
                        messages_dotation.append(texte_dotation_non_calculee(b['adresse_complete'] or b['id_bien']))
                    tot_amort += amort_bien

                ligne = {
                    'id_bien':           b['id_bien'],
                    'adresse':           b['adresse_complete'],
                    'loyers_bruts':      recette_bien,
                    'loyers_appeles':    loyers_appeles,
                    'loyers_encaisses':  loyers_encaisses,
                    'remises_709':       remise_bien,
                    'taxe_fonciere':     ch['taxe_fonciere'],
                    'assurance':         ch['assurance'],
                    'interet_emprunt':   ch['interet_emprunt'],
                    'frais_gestion':     ch['frais_gestion'],
                    'travaux':           ch['travaux'],
                    'copro':             ch['copro'],
                    'charges_encaissees': ch['charges_encaissees'],
                    'total_charges':     ch['total'],
                    'amortissements':    amort_bien,
                    **({'amortissements_a_servir': True} if dotation_en_echec else {}),
                    'revenu_net':        revenu_net_bien,

                    'part_loyer_encaissee':  part_loyer_bien,
                    'provisions_encaissees': provisions_bien,
                }
                lignes.append(ligne)






            ids_biens_soc = {l['id_bien'] for l in lignes}


            depenses_hors_bien = sum(
                montant
                for mapping in depenses_case_bien.values()
                for bien_id, montant in mapping.items()
                if bien_id not in ids_biens_soc
            )
            if depenses_hors_bien:
                tot_charges += depenses_hors_bien
                alertes.append(_alerte_sans_bien(depenses_hors_bien))




            for case, (champ, label) in _CHAMPS_FIXES_PAR_CASE.items():
                if case in cases_reelles and fixes_total[case] > 0:
                    reel = depenses_case_total.get(case, 0)
                    if case == '227':
                        reel -= sum(teom_227_par_bien(depenses_case_bien, regime in _REGIMES_AMORTISSABLES).values())
                    alertes.append(
                        f"{label} : dépenses réelles retenues "
                        f"({reel / 100:.2f} €) — champ fixe des fiches biens "
                        f"({fixes_total[case] / 100:.2f} €) ignoré "
                        f"(écart de {abs(reel - fixes_total[case]) / 100:.2f} €)."
                    )




            depenses_travaux = depenses_case_total.get('224', 0)
            if tot_travaux_module > 0 and depenses_travaux > 0:
                alertes.append(
                    f"Les charges additionnent le module Travaux "
                    f"({tot_travaux_module / 100:.2f} €) et les dépenses "
                    f"« Travaux / Entretien » ({depenses_travaux / 100:.2f} €). "
                    f"Vérifiez qu'une même facture n'est pas saisie dans les "
                    f"deux modules (règle : une facture = un seul module)."
                )



            if dep_non_mappees:
                alertes.append(_alerte_a_classer(
                    dep_non_mappees, amortissable=regime in _REGIMES_AMORTISSABLES))

            revenu_net  = tot_loyers - tot_charges
            point_is    = None
            point_deficits_is = None
            point_stock_incomplet = None
            point_stock_ht = None



            seuil_micro_cents = REGIMES_FISCAUX['Micro-foncier']['seuil_max'] * 100


            if regime == 'Micro-foncier':










                calcul_micro = calcul_unique(soc['id_societe'])
                tot_part_loyer = calcul_micro['lignes']['211']




                for ligne in lignes:
                    pb = calcul_micro['par_bien'][ligne['id_bien']]
                    ligne['loyers_bruts'] = ligne['part_loyer_encaissee'] = pb['211']
                    ligne['provisions_encaissees'] = pb['provisions']
                    ligne['revenu_net'] = None
                if tot_part_loyer > seuil_micro_cents:
                    tot_part_loyer_eur = tot_part_loyer / 100
                    alertes.append(
                        f"⚠ Seuil micro-foncier dépassé ({tot_part_loyer_eur:.0f}€ > 15 000€) : "
                        "Vérifier le régime réel (2044) avec les revenus bruts du foyer, "
                        "les exclusions et les options en cours ; calcul affiché sous le régime saisi."
                    )












                revenu_imposable = int(round(tot_part_loyer * 0.70))
                abattement       = tot_part_loyer - revenu_imposable
                lignes_form      = {'4BE': tot_part_loyer}
                formulaire       = '2042 (case 4BE)'
                impot_estime     = 0
                tot_loyers       = tot_part_loyer
                tot_charges      = abattement
                revenu_net       = revenu_imposable

            elif regime in ('LMNP', 'LMP'):

                resultat_avant_amort = revenu_net

                if regime == 'LMNP':








                    plafond = max(0, resultat_avant_amort)
                    stock_39c = calculer_stock_39c(soc['id_societe'], annee)
                    messages_dotation.extend(
                        m for m in stock_39c.get('alertes_dotation') or [] if m not in messages_dotation)
                    point_stock_ht = _point_stock_travaux_ht_manquant(stock_39c.get('exercices_ht_manquant'))
                    stock_39c_anterieur = int(stock_39c['stock_anterieur'])
                    saisie_39c_posterieure = stock_39c.get('saisie_posterieure', False)
                    saisie_39c_annee_reference = stock_39c.get('annee_reference')
                    disponible_39c = tot_amort + stock_39c_anterieur
                    amort_deductible = min(disponible_39c, plafond)
                    conso_stock_39c   = max(0, amort_deductible - tot_amort)
                    differe_39c_annee = max(0, tot_amort - amort_deductible)
                    stock_39c_final   = disponible_39c - amort_deductible




                    amort_differe = stock_39c_final
                    resultat_fiscal_bic = resultat_avant_amort - amort_deductible
                else:
                    amort_deductible = tot_amort
                    amort_differe = 0
                    stock_39c_anterieur = 0
                    conso_stock_39c     = 0
                    differe_39c_annee   = 0
                    stock_39c_final     = 0
                    saisie_39c_posterieure = False
                    resultat_fiscal_bic = resultat_avant_amort - tot_amort






                    if get_reliquat_39c_initial(soc['id_societe']):
                        alertes.append(
                            "L'art. 39 C II ne plafonne que le loueur NON "
                            "professionnel : le reliquat saisi est sans "
                            "effet en LMP."
                        )

                revenu_imposable = resultat_fiscal_bic




                micro_ref = REGIMES_FISCAUX['LMNP']['micro_bic_par_annee'].get(int(annee))
                activites = {(biens_params[l['id_bien']].get('type_activite_lmnp') or '').strip()
                             for l in lignes}
                precaution = (
                    "Éligibilité non déterminée : vérifier le foyer, les années de référence, "
                    "l'activité, les exclusions et les options en cours."
                )
                if micro_ref is None:
                    alertes.append(f"Micro-BIC : millésime non référencé ({annee}). " + precaution)
                else:
                    non_classe = activites == {'tourisme_non_classe'}
                    activite_connue = non_classe or activites == {'tourisme_classe'}
                    if activite_connue:
                        suffixe = 'non_classe' if non_classe else 'meuble'
                        seuil_bic = micro_ref['seuil_' + suffixe]
                        abattement = micro_ref['abattement_' + suffixe]
                        micro_bic = int(round(tot_loyers * (100 - abattement) / 100))
                        minimum_cents = micro_ref['abattement_minimum_cents']

                        micro_bic = max(0, min(micro_bic, tot_loyers - minimum_cents))
                        alertes.append(
                            f"Comparaison indicative micro-BIC, revenus {annee} : "
                            f"seuil {seuil_bic}€, abattement {abattement}% "
                            f"({'tourisme non classé' if non_classe else 'tourisme classé'}), "
                            f"minimum {minimum_cents // 100}€ dans la limite des recettes. "
                            f"Sous hypothèse d'accès au régime, revenu imposable au micro = "
                            f"{micro_bic/100:.0f}€ vs réel = {resultat_fiscal_bic/100:.0f}€. "
                            + ("" if exercice['civil'] else
                               "Recettes de l'exercice ; le micro-BIC s'apprécie par année civile : comparaison à "
                               "confirmer. ")
                            + precaution
                        )
                    else:
                        alertes.append(
                            f"Micro-BIC, revenus {annee} : activité non déterminée ou multiple. "
                            f"Repères : meublé hors tourisme non classé {micro_ref['seuil_meuble']}€ / "
                            f"{micro_ref['abattement_meuble']}% ; tourisme non classé "
                            f"{micro_ref['seuil_non_classe']}€ / {micro_ref['abattement_non_classe']}%. "
                            "Pas de comparaison chiffrée unique sans qualification de l'activité. "
                            + precaution
                        )
                if regime == 'LMP':
                    seuil_recettes_cents = REGIMES_FISCAUX['LMP']['seuil_recettes'] * 100
                    if tot_loyers < seuil_recettes_cents:
                        alertes.append(
                            f"Recettes ({tot_loyers/100:.0f}€) < 23 000€ : "
                            "conditions LMP peut-être non remplies."
                        )
                if tot_amort == 0:
                    alertes.append(
                        "Aucun amortissement configuré. Renseignez la valeur d'achat "
                        "des biens pour bénéficier de la déduction."
                    )




                if saisie_39c_posterieure:
                    alertes.append(
                        f"Le reliquat 39 C saisi est l'état au "
                        f"31/12/{saisie_39c_annee_reference} : il ne "
                        "s'applique pas à cet exercice antérieur — affichage "
                        "calculé sans la saisie."
                    )







                if stock_39c_anterieur or conso_stock_39c or differe_39c_annee or stock_39c_final:
                    alertes.append(
                        f"Report 39 C : stock antérieur {stock_39c_anterieur/100:.0f}€ ; "
                        f"imputé cette année {conso_stock_39c/100:.0f}€ (en plus de la "
                        f"dotation) ; différé généré {differe_39c_annee/100:.0f}€ ; "
                        f"stock restant {stock_39c_final/100:.0f}€ — reportable sans "
                        "limite (art. 39 C II). Chiffres proposés à reporter sur la "
                        "liasse : vérifier la reprise."
                    )

                formulaire   = ref['formulaire_principal']
                impot_estime = 0
                lignes_form  = {
                    'recettes_bic':       tot_loyers,
                    'charges_bic':        tot_charges,
                    'amortissements_bic': tot_amort,
                    'amort_deductible':   amort_deductible,
                    'amort_differe':      amort_differe,
                    'resultat_avant_amort': resultat_avant_amort,
                    'resultat_bic':       resultat_fiscal_bic,

                    'stock_39c_anterieur': stock_39c_anterieur,
                    'conso_stock_39c':     conso_stock_39c,
                    'differe_39c_annee':   differe_39c_annee,
                    'stock_39c_final':     stock_39c_final,
                }

            elif regime == 'IS':
                alertes.append(
                    "Impôt estimé sous hypothèse d'éligibilité au taux réduit IS : "
                    "conditions de chiffre d'affaires, capital et détention à vérifier ; "
                    "le bénéfice seul ne détermine pas cette éligibilité."
                )
                resultat_avant_amort = revenu_net
                resultat_apres_amort = revenu_net - tot_amort



                deficits_is = calculer_stock_deficits_is(
                    conn, soc['id_societe'], annee, resultat_exercice=(resultat_avant_amort, tot_amort))
                messages_dotation.extend(
                    m for m in deficits_is.get('alertes_dotation') or [] if m not in messages_dotation)
                point_stock_ht = _point_stock_travaux_ht_manquant(deficits_is.get('exercices_ht_manquant'))
                base_is = deficits_is['base']
                revenu_imposable = base_is
                if not deficits_is['utilisable']:
                    point_deficits_is = {
                        'code': 'deficits_is_a_confirmer', 'nombre': 1, 'montant': 0,
                        'message': ("Déficits antérieurs à confirmer (2058-B) : saisissez-les sur la fiche de la société "
                                    "(0,00 € si aucun)."),
                        'lien': f"/societes/{quote(str(soc['id_societe']), safe='')}/modifier",
                        'libelle_lien': 'Saisir les déficits', 'rend_provisoire': True,
                    }
                point_stock_incomplet = _point_stock_incomplet(soc['id_societe'], deficits_is)
                if deficits_is['saisie_posterieure']:
                    alertes.append("Saisie des déficits postérieure à cet exercice : ignorée ici.")
                if resultat_apres_amort < 0 and (deficits_is['base_precedente'] or 0) > 0:
                    alertes.append(
                        "Report en arrière possible sur option (art. 220 quinquies CGI) : à décider avec le comptable.")



                parametres_is_ex = parametres_is(exercice)
                taux_r = parametres_is_ex['taux_reduit']
                taux_n = parametres_is_ex['taux_normal']
                seuil  = parametres_is_ex['seuil']
                if parametres_is_ex['prorata']:
                    alertes.append(
                        f"Exercice de {exercice['duree_360']} jours (sur 360) : le plafond du taux réduit est ajusté "
                        f"au prorata de la durée, soit {seuil / 100:.2f} € (CGI art. 219-I-b)."
                    )
                if parametres_is_ex['point']:
                    point_is = parametres_is_ex['point']
                if base_is > 0:
                    tranche_r = min(base_is, seuil)
                    tranche_n = max(base_is - seuil, 0)
                    impot_estime = int(round(tranche_r * taux_r + tranche_n * taux_n))
                else:
                    impot_estime = 0

                if tot_amort == 0 and any(1 for l in lignes if l['loyers_bruts'] > 0):
                    alertes.append(
                        "Aucun amortissement configuré pour cette SCI IS. "
                        "Renseignez la valeur d'achat des biens."
                    )

                formulaire  = '2065'
                lignes_form = {
                    'resultat_avant_amort_is': resultat_avant_amort,
                    'amortissements_is':       tot_amort,

                    'resultat_fiscal_is':      base_is,
                    'is_tranche_reduite': int(round(min(max(base_is, 0), seuil) * taux_r)),
                    'is_tranche_normale': int(round(max(base_is - seuil, 0) * taux_n)),
                    'is_total':           impot_estime,
                    'resultat_is_avant_imputation':   resultat_apres_amort,
                    'deficits_anterieurs_disponibles': deficits_is['ouverture'],
                    'deficits_anterieurs_imputes':     deficits_is['impute'],
                    'deficits_restant_a_reporter':     deficits_is['restant'],
                }
            else:
                revenu_imposable = revenu_net
                formulaire       = ''
                impot_estime     = 0

            points_bic = []
            point_dotation = _point_dotation_non_calculee(messages_dotation)




            if regime == 'Micro-foncier':
                alertes.append(_NOTE_ASSIETTE_FONCIER)
            elif provision_creances_lue(soc):


                alertes.append(
                    "Recettes : loyers et charges dus pour les mois de l'exercice "
                    "(créances acquises, CGI art. 38, 2 bis, a), payés ou non. Les impayés "
                    "sortent par une provision ou une perte validée."
                )
                impayes = loyers_non_encaisses(conn, soc['id_societe'], *periode_flux)
                if impayes['nombre']:
                    alertes.append(
                        f"Loyers de l'exercice non encaissés, à provisionner ou à suivre : "
                        f"{impayes['nombre']} loyer(s), {impayes['montant'] / 100:.2f} € dus et non payés "
                        f"à ce jour{mention_tva_impayes(impayes)}, compris dans les recettes ci-dessus."
                    )

                point_ht_ttc = point_montants_ht_ttc(conn, soc['id_societe'], creances_bic)


                for point in (exercice['point'], point_ht_ttc,
                              point_flux_a_cheval(conn, soc['id_societe'], *periode_flux,
                                                  deduire=not exercice['civil']),
                              point_mois_mal_formes(conn, soc['id_societe'], *periode_flux), point_is,
                              point_deficits_is, point_stock_incomplet, point_exercice_incomplet, *points_emprunt,
                              *points_travaux, point_stock_ht, point_dotation,
                              point_tva_nom_facture(conn, soc['id_societe'], exercice)):
                    if point:
                        points_bic.append(point)
                        alertes.append(point['message'])

            totaux = {
                'loyers_bruts':        tot_loyers,
                'charges_deductibles': tot_charges,
                'amortissements':      tot_amort,
                'revenu_net':          revenu_net,
                'revenu_imposable':    revenu_imposable,
                'impot_estime':        impot_estime,

                **({'amortissements_a_servir': True} if total_amort_a_servir else {}),
            }


            for k in ('loyers_bruts', 'charges_deductibles', 'amortissements',
                      'revenu_net', 'revenu_imposable', 'impot_estime'):
                total_global[k] = total_global[k] + totaux[k]




            informations = []
            if regime in _REGIMES_AMORTISSABLES:
                for id_bien, pret in lire_prets_gratuits(conn, soc['id_societe'], annee).items():



                    if (biens_params.get(id_bien) or {}).get('archive') and membre_sans_objet(
                            True, calcul_unique(soc['id_societe'])['par_bien'].get(id_bien)):
                        continue
                    informations.append({
                        'code': 'bien_prete_gratuitement', 'id_bien': id_bien,
                        'adresse': (biens_params.get(id_bien) or {}).get('adresse_complete') or id_bien,
                        'occupant': pret['occupant'],
                        'message': (f"Bien prêté gratuitement dans une société au régime {regime} : avantage "
                                    "consenti à examiner avec le comptable (acte anormal de gestion possible). "
                                    "Aucun calcul n'est modifié."),
                    })


                for id_bien in biens_travaux_retenus_ttc_sans_tva(conn, soc['id_societe'], *bornes_ex):
                    adresse = (biens_params.get(id_bien) or {}).get('adresse_complete') or id_bien
                    informations.append({'code': 'travaux_bien_sans_tva', 'id_bien': id_bien, 'adresse': adresse,
                                         'message': TEXTE_BIEN_SANS_TVA})
                    alertes.append(f"{adresse} : {TEXTE_BIEN_SANS_TVA}")


            infos_rattachement = (informations_rattachement(conn, soc['id_societe'], exercice, regime)
                                  if (regime in _REGIMES_AMORTISSABLES and exercice) else [])
            hors_banque = (depenses_hors_banque(conn, soc['id_societe'], exercice, regime)
                           if (regime in _REGIMES_AMORTISSABLES and exercice) else [])
            corrections = (corrections_proposees(conn, soc['id_societe'], exercice, regime)
                           if (regime in _REGIMES_AMORTISSABLES and exercice) else None)

            result_societes.append({
                'id_societe':    soc['id_societe'],
                'nom_societe':   soc['nom_societe'],
                'regime_fiscal': regime,
                'formulaire':    formulaire,
                'lignes':        lignes,
                'totaux':        totaux,
                'alertes':       alertes,

                **({'libelle_exercice': exercice['libelle'],
                    'exercice': {k: exercice[k] for k in ('debut', 'fin', 'nb_jours', 'douze_mois', 'civil')}}
                   if exercice else {}),
                **({'informations': informations} if informations else {}),
                **({'informations_rattachement': infos_rattachement} if infos_rattachement else {}),
                **({'depenses_hors_banque': hors_banque} if hors_banque else {}),
                **({'corrections_proposees': corrections} if corrections else {}),

                **({'alertes_provisoires': points_bic} if points_bic else {}),

                **({'exercice_incomplet': {'donnees_depuis': point_exercice_incomplet['donnees_depuis']}}
                   if point_exercice_incomplet else {}),


                'depenses_non_deductibles': dep_non_deductibles,


                'depenses_hors_bien': depenses_hors_bien,
                'lignes_formulaire': lignes_form,



                'estimations':   estimations,
            })

    return {
        'annee':        annee,
        'societes':     result_societes,
        'total_global': total_global,
    }




