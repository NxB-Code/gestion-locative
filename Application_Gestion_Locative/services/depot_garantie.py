"""Documentation retirée de la version publique."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from services.refus_metier import RefusMetier

def calculer_depot(mois, loyer_centimes, regime):

    if mois is None or str(mois).strip() == '':
        raise RefusMetier('Renseignez le nombre de mois de dépôt : 0 signifie aucun dépôt, une valeur absente reste inconnue.')
    try:
        nombre = Decimal(str(mois).replace(',', '.'))
    except InvalidOperation:
        raise RefusMetier('Le nombre de mois de dépôt doit être un nombre fini valide.') from None
    if not nombre.is_finite() or nombre < 0:
        raise RefusMetier('Le nombre de mois de dépôt doit être un nombre fini positif ou nul.')
    plafonds = {'vide': 1, 'nu': 1, 'non meublé': 1, 'meublé': 2, 'meuble': 2, 'mobilité': 0}
    plafond = plafonds.get((regime or '').strip().lower())
    if plafond is not None and nombre > plafond:
        raise RefusMetier(f'Dépôt refusé : {regime}, maximum {plafond} mois de loyer HC (loi 89-462, art. 22, 25-6 ou 25-17). La zone tendue ne modifie pas ce plafond.')
    montant = (Decimal(loyer_centimes) * nombre).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    if montant > 9223372036854775807:
        raise RefusMetier('Le montant du dépôt est trop élevé.')
    return float(nombre), int(montant)
