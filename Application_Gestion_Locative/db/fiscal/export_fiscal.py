"""Documentation retirée de la version publique."""
from db.core import fetchone
from db.formes_juridiques import nature_fiscale_entite, SOCIETE_CIVILE, A_CONFIRMER
from .par_regime import get_synthese_fiscale_v2, regimes_contradictoires
from .synthese_2044 import get_synthese_2044
from .refs_2072 import points_provisoires_2072
from .associes import calculer_repartition_resultat, parts_a_corriger, parts_sommant_a_100
from ._commun import ventiler_deficit_foncier





POINTS_MEUBLE_EXPORT = ('bien_meuble_hors_2044', 'sci_ir_bien_meuble', 'regime_location_a_renseigner',
                        'charges_communes_a_ventiler')


TEXTE_2072_PROVISOIRE_EXPORT = "2072 PROVISOIRE : points à confirmer avant de déclarer"

TEXTE_PARTS_A_CORRIGER_EXPORT = "2072 PROVISOIRE : parts des associés à corriger (total {total} %)"



TEXTE_PARTS_NON_RENSEIGNEES_EXPORT = "2072 PROVISOIRE : parts des associés non renseignées"

CASES_2044 = {
    '110': "Montant brut des loyers encaissés",
    '111': "Recettes brutes diverses (subventions, indemnités)",
    '112': "Total des recettes (110 + 111)",
    '221': "Frais d'administration et de gestion (gérance, concierge, honoraires)",
    '222': "Autres frais de gestion — forfait 20 € par local",
    '223': "Primes d'assurance",
    '224': "Dépenses de réparation, entretien, amélioration",
    '225': "Charges récupérables non récupérées (constats validés)",
    '227': "Taxes (taxe foncière hors TEOM)",
    '229': "Provisions pour charges de copropriété",
    '230': "Régularisation des provisions de copropriété déduites l'année précédente (à retrancher)",
    '250': "Intérêts d'emprunt",
    '260': "Total des frais et charges (221 à 250, moins la 230)",
    '420': "Bénéfice foncier (112 - 260) si positif",
    '430': "Déficit foncier (260 - 112) si négatif",
}





LIBELLES_IS = {
    'resultat_is_avant_imputation':    "Résultat avant imputation des déficits",
    'deficits_anterieurs_disponibles': "Déficits antérieurs disponibles",
    'deficits_anterieurs_imputes':     "Déficits antérieurs imputés",
    'deficits_restant_a_reporter':     "Déficits restant à reporter",
}


CASES_2042_FONCIER = {
    '4BA': "Bénéfice foncier (report de la ligne 420 de la 2044)",
    '4BB': "Déficit foncier imputable sur revenus fonciers (report 430)",
    '4BC': "Déficit foncier imputable sur revenu global (max 10 700€)",
    '4BE': "Micro-foncier : revenus fonciers bruts (abattement 30% automatique)",
}




def _detention_libelle(a):
    """Documentation retirée de la version publique."""
    libelle = f"{a['pourcentage_parts']:g} % des parts"
    if a['jours_detention'] < a['jours_annee']:
        libelle += f", {a['jours_detention']} j sur {a['jours_annee']}"
    return libelle


def _libelle_personne(personne):
    """Documentation retirée de la version publique."""
    return ' + '.join(_detention_libelle(l) for l in personne['lignes'])


def _societe_pour_export(id_societe):
    """Documentation retirée de la version publique."""
    return fetchone(
        "SELECT nom_societe, regime_fiscal, regime_fiscal_2026, forme_juridique FROM societes WHERE id_societe=?",
        (id_societe,),
    )




def generer_export_fiscal(annee, id_societe):
    """Documentation retirée de la version publique."""






    from db.fiscal import _societe_pour_export, get_synthese_fiscale_v2
    soc_row = _societe_pour_export(id_societe)
    if soc_row is None:
        return None
    regime_brut = (soc_row['regime_fiscal'] or '').strip()



    if regime_brut == 'IR' and not regimes_contradictoires(soc_row):
        s2044 = get_synthese_2044(id_societe, annee)
        cases = {
            case_id: {'label': l['label'], 'valeur': l['montant'], 'commentaire': ''}
            for case_id, l in s2044['lignes'].items()
        }

        revenu_net = s2044['revenu_net']







        repartition = calculer_repartition_resultat(
            id_societe, annee,
            resultat_fiscal=revenu_net,
            total_interets=s2044['lignes']['250']['montant'],
            recettes_brutes=s2044['lignes']['215']['montant'],
        ) or {}

        associes_rep = repartition.get('personnes') or []
        cas_multi_associes = (
            len(associes_rep) >= 2
            or (len(associes_rep) == 1
                and not parts_sommant_a_100(associes_rep[0].get('pourcentage') or 0))
        )


        a_corriger = (nature_fiscale_entite(soc_row.get('forme_juridique')) in (SOCIETE_CIVILE, A_CONFIRMER)
                      and (parts_a_corriger(repartition) or not associes_rep))


        parts_entieres_seules = a_corriger and bool(associes_rep) and repartition.get('parts_coherentes') is not False
        if not a_corriger and revenu_net >= 0:
            if cas_multi_associes:





                for i, a in enumerate(associes_rep, 1):
                    cases[f"4BA — {i}. {a['nom_complet']} ({_libelle_personne(a)})"] = {
                        'label': 'Quote-part de bénéfice foncier de cet associé',
                        'valeur': a['montant_4ba'],
                        'commentaire': 'Quote-part PERSONNELLE à reporter sur '
                                       'SA 2042 (identique à son attestation 2072)',
                    }
            else:
                cases['4BA'] = {
                    'label': 'Bénéfice foncier (report de la ligne 261 de la 2044)',
                    'valeur': revenu_net,
                    'commentaire': 'Report depuis la ligne 261 de la 2044',
                }
        elif not a_corriger:






            if cas_multi_associes:


                for i, a in enumerate(associes_rep, 1):
                    nom_pct = f"{i}. {a['nom_complet']} ({_libelle_personne(a)})"
                    cases[f"4BC — {nom_pct}"] = {
                        'label': 'Quote-part de déficit imputable sur le revenu '
                                 'global de cet associé (hors intérêts, max 10 700€)',
                        'valeur': a['deficit_hors_interets'],
                        'commentaire': 'Part personnelle HORS intérêts, plafond '
                                       '10 700 € apprécié PAR associé (CGI 156-I-3°)',
                    }
                    cases[f"4BB — {nom_pct}"] = {
                        'label': 'Quote-part de déficit reportable sur ses '
                                 'revenus fonciers futurs',
                        'valeur': a['deficit_interets'],
                        'commentaire': "Part personnelle reportable (inclut la "
                                       "part issue des intérêts d'emprunt)",
                    }
            else:
                deficit = -revenu_net


                interets = s2044['lignes']['250']['montant']
                recettes = s2044['lignes']['215']['montant']
                imputable_global, imputable_foncier = ventiler_deficit_foncier(
                    deficit, max(0, interets - recettes))
                cases['4BB'] = {
                    'label': 'Déficit foncier imputable sur revenus fonciers futurs '
                             '(report de la ligne 261 de la 2044)',
                    'valeur': imputable_foncier,
                    'commentaire': 'Déficit imputable sur revenus fonciers futurs '
                                   "(inclut la part issue des intérêts d'emprunt)",
                }
                cases['4BC'] = {
                    'label': 'Déficit foncier imputable sur revenu global '
                             '(part hors intérêts, max 10 700€)',
                    'valeur': imputable_global,
                    'commentaire': "Part du déficit HORS intérêts d'emprunt, "
                                   'plafonnée à 10 700€ (CGI art. 156-I-3°)',
                }


        alertes = []
        if a_corriger and not parts_entieres_seules:
            if round(float(repartition.get('total_pct') or 0), 2) == 0:
                alertes.append(TEXTE_PARTS_NON_RENSEIGNEES_EXPORT)
            else:
                total_pct = f"{float(repartition['total_pct']):.2f}".replace('.', ',')
                alertes.append(TEXTE_PARTS_A_CORRIGER_EXPORT.format(total=total_pct))
        if cas_multi_associes and not a_corriger:
            alertes.append(
                "Société à plusieurs associés : les cases 2042 ci-dessous "
                "sont PERSONNELLES — chaque associé ne reporte que SA "
                "quote-part (jamais le total de la société), conformément "
                "à son attestation 2072."
            )
        non_mappees = s2044.get('categories_non_mappees') or []
        if non_mappees:
            detail = ', '.join(
                f"{c['categorie']} ({c['montant'] / 100:.2f} €)"
                for c in non_mappees
            )
            alertes.append(
                "Dépenses hors calcul 2044 (exclues du total, à vérifier sur "
                "la page fiscale de la société) : " + detail
            )
        if s2044.get('avertissement_travaux'):
            alertes.append(s2044['avertissement_travaux'])








        nature = nature_fiscale_entite(soc_row.get('forme_juridique'))


        if nature in (SOCIETE_CIVILE, A_CONFIRMER):
            alertes.extend(repartition.get('alertes') or [])




        provisoires = []
        points = s2044.get('alertes_provisoires') or []
        if nature in (SOCIETE_CIVILE, A_CONFIRMER):



            liste_2072 = points_provisoires_2072(id_societe, annee)
            if liste_2072 is not None:
                parts_deja_dites = a_corriger and not parts_entieres_seules
                points = [p for p in liste_2072 if not (parts_deja_dites and p.get('code') == 'parts_associes_incoherentes')]
        for p in points:
            if (p.get('code') in POINTS_MEUBLE_EXPORT or not p.get('information')) and p.get('message'):
                provisoires.append(p['message'])
        provisoires.extend(a['message'] for a in s2044.get('alertes_emprunt') or [] if a.get('message'))
        if provisoires:
            alertes.append(TEXTE_2072_PROVISOIRE_EXPORT)
            alertes.extend(m for i, m in enumerate(provisoires) if m not in provisoires[:i])
        if s2044.get('note_assiette'):
            alertes.append(s2044['note_assiette'])
        return {
            'formulaire': '2072 + 2042 (attestations)' if nature == SOCIETE_CIVILE else '2044 + 2042',
            'regime':     'IR',
            'societe':    soc_row['nom_societe'],
            'annee':      annee,
            'cases':      cases,
            'alertes':    alertes,
        }

    synthese = get_synthese_fiscale_v2(annee, id_societe)
    if not synthese['societes']:
        return None
    s      = synthese['societes'][0]
    regime = s['regime_fiscal']
    lf     = s['lignes_formulaire']
    lignes = s['lignes']

    cases   = {}
    alertes = list(s['alertes'])
    if s.get('regime_a_verifier'):

        alertes.append(s['regime_a_verifier']['message'])
        return {'formulaire': '', 'regime': regime_brut, 'societe': s['nom_societe'], 'annee': annee, 'cases': {}, 'alertes': alertes}
    if not regime_brut:



        alertes.append(
            "Régime fiscal non renseigné : export calculé par défaut avec les "
            "règles de la déclaration 2044 (revenus fonciers). Renseignez le "
            "régime sur la fiche de la société pour un export fiable."
        )

    if regime == 'IR':
        ref_cases = CASES_2044
        for case_id, label in ref_cases.items():
            valeur = lf.get(case_id, 0.0)

            if case_id == '110':
                commentaire = ' + '.join(
                    f"{l['adresse']} : {l['loyers_bruts'] / 100:.0f}€" for l in lignes
                )
            elif case_id == '224':
                commentaire = ' + '.join(
                    f"{l['adresse']} : {l['travaux'] / 100:.0f}€" for l in lignes
                )
            elif case_id == '223':
                commentaire = ' + '.join(
                    f"{l['adresse']} : {l['assurance'] / 100:.0f}€" for l in lignes
                )
            elif case_id == '227':
                commentaire = ' + '.join(
                    f"{l['adresse']} : {l['taxe_fonciere'] / 100:.0f}€" for l in lignes
                )
            elif case_id == '250':
                commentaire = ' + '.join(
                    f"{l['adresse']} : {l['interet_emprunt'] / 100:.0f}€" for l in lignes
                )
            else:
                commentaire = ''
            cases[case_id] = {'label': label, 'valeur': valeur, 'commentaire': commentaire}

        revenu_net = s['totaux']['revenu_net']
        if revenu_net >= 0:
            cases['4BA'] = {
                'label': CASES_2042_FONCIER['4BA'],
                'valeur': int(round(revenu_net)),
                'commentaire': 'Report depuis ligne 420 de la 2044',
            }
        else:
            deficit = int(round(-revenu_net))








            interets = int(lf.get('250', 0) or 0)
            recettes = int(round(lf.get('110', 0) or 0))
            imputable_global, imputable_foncier = ventiler_deficit_foncier(
                deficit, max(0, interets - recettes))
            cases['4BB'] = {
                'label': CASES_2042_FONCIER['4BB'],
                'valeur': imputable_foncier,
                'commentaire': "Déficit imputable sur revenus fonciers futurs "
                               "(inclut la part issue des intérêts d'emprunt)",
            }
            cases['4BC'] = {
                'label': CASES_2042_FONCIER['4BC'],
                'valeur': imputable_global,
                'commentaire': "Part du déficit HORS intérêts d'emprunt, "
                               'plafonnée à 10 700€ (CGI art. 156-I-3°)',
            }
        formulaire = '2044 + 2042'

    elif regime == 'Micro-foncier':
        cases['4BE'] = {
            'label': CASES_2042_FONCIER['4BE'],
            'valeur': lf.get('4BE', 0.0),
            'commentaire': "Revenus bruts à déclarer — l'abattement de 30% est appliqué automatiquement",
        }
        formulaire = '2042 (case 4BE)'

    elif regime in ('LMNP', 'LMP'):
        for k, v in lf.items():
            cases[k] = {'label': k.replace('_', ' ').capitalize(), 'valeur': v, 'commentaire': ''}
        formulaire = s['formulaire']

    elif regime == 'IS':
        for k, v in lf.items():
            cases[k] = {'label': LIBELLES_IS.get(k) or k.replace('_', ' ').capitalize(), 'valeur': v, 'commentaire': ''}
        formulaire = '2065'

    else:
        formulaire = ''

    return {
        'formulaire': formulaire,



        'regime':     'Non renseigné' if not regime_brut else regime,
        'societe':    s['nom_societe'],
        'annee':      annee,
        'cases':      cases,
        'alertes':    alertes,
    }




