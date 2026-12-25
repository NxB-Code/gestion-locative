"""Documentation retirée de la version publique."""
from calendar import monthrange
from datetime import date

def date_minimale_regularisation(date_envoi):
    try:
        envoi = date.fromisoformat(date_envoi)
        annee = envoi.year + (envoi.month == 12)
        mois = envoi.month % 12 + 1
        return date(annee, mois, min(envoi.day, monthrange(annee, mois)[1]))
    except (ValueError, TypeError):
        return None

def delai_decompte_respecte(date_envoi, date_reg):
    minimum = date_minimale_regularisation(date_envoi)
    try:
        reg = date.fromisoformat(date_reg)
    except (ValueError, TypeError):
        return None
    return int(reg >= minimum) if minimum else None

def actualiser_delai_decompte(reg):
    """Documentation retirée de la version publique."""
    result = dict(reg)
    result['delai_legal_respecte'] = delai_decompte_respecte(
        result.get('date_envoi_decompte'), result.get('date_reg'))
    return result
