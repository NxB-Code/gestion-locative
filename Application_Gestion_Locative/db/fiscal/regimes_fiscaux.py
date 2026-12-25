"""Documentation retirée de la version publique."""




REGIMES_FISCAUX = {
    'IR': {
        'label': "SCI / Personne physique à l'IR (revenus fonciers)",
        'formulaire_principal': '2044',
        'formulaire_recapitulatif': '2042 (case 4BA ou 4BB/4BC si déficit)',
        'charges_deductibles': True,
        'amortissement': False,
        'seuil_micro': 15000,
        'description': 'Revenus fonciers déclarés au réel sur la 2044, reportés en 2042.',
    },
    'Micro-foncier': {
        'label': 'Micro-foncier (abattement 30%)',
        'formulaire_principal': '2042 (case 4BE)',
        'formulaire_recapitulatif': '2042',
        'charges_deductibles': False,
        'amortissement': False,
        'abattement_pct': 30,
        'seuil_max': 15000,
        'description': 'Abattement forfaitaire de 30% sur les revenus bruts. Pas de déduction de charges.',
    },
    'LMNP': {
        'label': 'LMNP — Loueur Meublé Non Professionnel',
        'formulaire_principal': '2031 (liasse BIC simplifiée) ou 2042-C-PRO (micro-BIC)',
        'formulaire_recapitulatif': '2042-C-PRO',
        'charges_deductibles': True,
        'amortissement': True,

        'seuil_micro_bic': 77700,
        'micro_bic_par_annee': {
            2025: {'seuil_meuble': 77700, 'abattement_meuble': 50,
                   'seuil_non_classe': 15000, 'abattement_non_classe': 30,
                   'abattement_minimum_cents': 30500},
            2026: {'seuil_meuble': 83600, 'abattement_meuble': 50,
                   'seuil_non_classe': 15000, 'abattement_non_classe': 30,
                   'abattement_minimum_cents': 30500},
        },




        'seuil_micro_bic_tourisme': 15000,
        'abattement_micro_bic': 50,
        'description': 'BIC au réel ou micro-BIC selon activité, millésime et conditions ; éligibilité à vérifier.',
    },
    'LMP': {
        'label': 'LMP — Loueur Meublé Professionnel',
        'formulaire_principal': '2031 (liasse BIC)',
        'formulaire_recapitulatif': '2042-C-PRO',
        'charges_deductibles': True,
        'amortissement': True,
        'seuil_recettes': 23000,
        'condition': "Recettes > 23 000€ ET > 50% des revenus professionnels du foyer",
        'description': "Régime professionnel. Amortissements + imputation des déficits sur le revenu global.",
    },
    'IS': {
        'label': "SCI / SARL à l'IS (Impôt sur les Sociétés)",
        'formulaire_principal': '2065 (liasse IS)',
        'formulaire_recapitulatif': '2065',
        'charges_deductibles': True,
        'amortissement': True,
        'taux_is_reduit': 15,
        'seuil_taux_reduit': 42500,

        'plafond_ca_taux_reduit': 10000000,
        'taux_is_normal': 25,
        'description': 'Imposition au niveau de la société. Amortissements comptables. Distribution = dividendes.',
    },
}



