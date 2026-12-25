"""Documentation retirée de la version publique."""
from db.core import fetchone
from .regimes_fiscaux import REGIMES_FISCAUX
from .par_regime import get_synthese_fiscale_v2




def simuler_regime_optimal(annee, id_societe):
    """Documentation retirée de la version publique."""
    soc = fetchone("SELECT * FROM societes WHERE id_societe=?", (id_societe,))
    if not soc:
        return None
    soc = dict(soc)
    regime_actuel = (soc.get('regime_fiscal') or 'IR').strip() or 'IR'


    synthese = get_synthese_fiscale_v2(annee, id_societe)
    if not synthese['societes']:
        return None
    s = synthese['societes'][0]
    tot_loyers  = s['totaux']['loyers_bruts']
    tot_charges = s['totaux']['charges_deductibles']
    revenu_reel = s['totaux']['revenu_net']

    comparaisons = []


    comparaisons.append({
        'regime':           'Réel (2044)',
        'revenu_imposable': revenu_reel,
        'eligible':         True,
        'raison_ineligibilite': '',
    })


    seuil_micro = REGIMES_FISCAUX['Micro-foncier']['seuil_max'] * 100
    eligible_micro = tot_loyers <= seuil_micro
    comparaisons.append({
        'regime':           'Micro-foncier (2042 case 4BE)',
        'revenu_imposable': int(round(tot_loyers * 0.70)),
        'eligible':         eligible_micro,
        'raison_ineligibilite': (
            f"Recettes ({tot_loyers/100:.0f}€) > seuil de {seuil_micro/100:.0f}€"
            if not eligible_micro else ''
        ),
    })


    seuil_bic = REGIMES_FISCAUX['LMNP']['seuil_micro_bic'] * 100
    eligible_micro_bic = tot_loyers <= seuil_bic
    comparaisons.append({
        'regime':           'Micro-BIC LMNP (abattement 50%)',
        'revenu_imposable': int(round(tot_loyers * 0.50)),
        'eligible':         eligible_micro_bic,
        'raison_ineligibilite': (
            f"Recettes ({tot_loyers/100:.0f}€) > seuil BIC de {seuil_bic/100:.0f}€"
            if not eligible_micro_bic else ''
        ),
    })


    comparaisons.append({
        'regime':           'BIC réel LMNP (2031)',
        'revenu_imposable': revenu_reel,
        'eligible':         True,
        'raison_ineligibilite': '',
    })


    eligibles = [c for c in comparaisons if c['eligible']]
    meilleur  = min(eligibles, key=lambda c: c['revenu_imposable']) if eligibles else None

    if meilleur:
        recommandation = meilleur['regime']

        actuel_comp = next(
            (c for c in comparaisons if regime_actuel in c['regime']),
            comparaisons[0]
        )
        economie = actuel_comp['revenu_imposable'] - meilleur['revenu_imposable']
        if economie > 0:
            message = (
                f"Le régime « {recommandation} » génère un revenu imposable de "
                f"{meilleur['revenu_imposable']/100:.0f}€, soit {economie/100:.0f}€ de moins "
                f"que votre régime actuel ({actuel_comp['regime']})."
            )
        else:
            message = (
                f"Votre régime actuel ({actuel_comp['regime']}) est déjà optimal "
                f"avec un revenu imposable de {actuel_comp['revenu_imposable']/100:.0f}€."
            )
            economie = 0
    else:
        recommandation = regime_actuel
        economie       = 0
        message        = "Aucune simulation disponible."

    return {
        'regime_actuel':    regime_actuel,
        'loyers_bruts':     tot_loyers,
        'charges_reelles':  tot_charges,
        'comparaisons':     comparaisons,
        'recommandation':   recommandation,
        'economie_estimee': economie,
        'message':          message,
    }




