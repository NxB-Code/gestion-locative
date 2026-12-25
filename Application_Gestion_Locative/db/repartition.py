"""Documentation retirée de la version publique."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction

from db.factures_reparties import CLES_ADMISES
from services.refus_metier import RefusMetier

class RepartitionRefusee(RefusMetier):
    """Documentation retirée de la version publique."""

def _euros(centimes):
    c = abs(int(centimes))
    return f"{'-' if centimes < 0 else ''}{c // 100:,}".replace(',', ' ') + f",{c % 100:02d} €"

def _en_fraction(poids):
    """Documentation retirée de la version publique."""
    if poids is None or isinstance(poids, bool):
        raise RepartitionRefusee("Un poids de répartition est absent : chaque ligne doit en porter un.")
    try:
        valeur = Fraction(str(poids)) if isinstance(poids, float) else Fraction(poids)
    except (ValueError, TypeError, ZeroDivisionError):
        raise RepartitionRefusee("Un poids de répartition n'est pas un nombre lisible.") from None
    if valeur <= 0:
        raise RepartitionRefusee("Un poids de répartition doit être supérieur à 0.")
    return valeur

def repartir_detail(total, poids):
    """Documentation retirée de la version publique."""
    if isinstance(total, bool) or not isinstance(total, int) or total <= 0:
        raise RepartitionRefusee("Le montant à répartir doit être un nombre entier de centimes supérieur à 0.")
    poids = list(poids)
    if len(poids) < 2:
        raise RepartitionRefusee("Une répartition compte au moins deux lignes.")
    w = [_en_fraction(p) for p in poids]
    somme = sum(w)
    exact = [Fraction(total) * wi / somme for wi in w]
    entier = [e.numerator // e.denominator for e in exact]
    restes = [e - n for e, n in zip(exact, entier)]
    ecart = total - sum(entier)

    ordre = sorted(range(len(w)), key=lambda i: (-restes[i], i))
    ecarts = {}
    for i in ordre[:ecart]:
        entier[i] += 1
        ecarts[i + 1] = 1
    return entier, ecarts

def repartir_au_centime(total, poids):
    """Documentation retirée de la version publique."""
    return repartir_detail(total, poids)[0]

def poids_depuis_saisie(cle, valeurs):
    """Documentation retirée de la version publique."""
    if cle not in CLES_ADMISES:
        raise RepartitionRefusee("Clé de répartition inconnue : choisissez montants, pourcentages, parts égales, "
                                 "tantièmes ou surfaces.")
    valeurs = list(valeurs)

    if len(valeurs) < (1 if cle == 'montants' else 2):
        raise RepartitionRefusee("Une répartition compte au moins deux lignes.")
    if cle == 'parts_egales':
        return [Fraction(1) for _ in valeurs]
    if cle == 'surfaces':
        resultat = []
        for v in valeurs:
            if v is None or isinstance(v, bool):
                raise RepartitionRefusee("Une surface est absente : saisissez-la sur la fiche du bien.")
            try:
                d = Decimal(str(v)).quantize(Decimal('0.01'), ROUND_HALF_UP)
            except (InvalidOperation, ValueError):
                raise RepartitionRefusee("Une surface n'est pas un nombre lisible.") from None
            if d <= 0:
                raise RepartitionRefusee("Une surface doit être supérieure à 0.")
            resultat.append(Fraction(d))
        return resultat
    entiers = []
    for v in valeurs:
        if v is None or isinstance(v, bool) or not isinstance(v, int):
            raise RepartitionRefusee("Chaque ligne doit porter un nombre entier.")
        entiers.append(v)
    if cle == 'montants':
        if any(v < 0 for v in entiers):
            raise RepartitionRefusee("Un montant ne peut pas être négatif.")
        return [Fraction(v) for v in entiers]
    if any(v <= 0 for v in entiers):
        raise RepartitionRefusee("Chaque ligne doit porter un nombre supérieur à 0.")
    if cle == 'pourcentages' and sum(entiers) != 10000:
        s = sum(entiers)
        raise RepartitionRefusee(f"La somme des pourcentages fait {s // 100},{s % 100:02d} % : elle doit faire 100 %.")
    return [Fraction(v) for v in entiers]

def pourcentage_vers_dix_mille(texte):
    """Documentation retirée de la version publique."""
    brut = str(texte if texte is not None else '').strip().replace(',', '.').replace('%', '').replace(' ', '')
    try:
        d = Decimal(brut)
    except InvalidOperation:
        raise RepartitionRefusee(f"Le pourcentage « {str(texte).strip()} » n'est pas lisible.") from None
    if not d.is_finite() or d < 0:
        raise RepartitionRefusee("Un pourcentage ne peut pas être négatif.")
    dix_mille = d * 100
    if dix_mille != dix_mille.to_integral_value():
        raise RepartitionRefusee("Un pourcentage s'écrit avec deux décimales au plus.")
    return int(dix_mille)

def texte_poids(poids):
    """Documentation retirée de la version publique."""
    p = Fraction(poids)
    if p.denominator == 1:
        return str(p.numerator)
    return format(Decimal(p.numerator) / Decimal(p.denominator), '.2f')

def valider_parts(total, parts, id_societe_payeuse):
    """Documentation retirée de la version publique."""
    parts = list(parts)
    if len(parts) < 2:
        return "Une facture répartie compte au moins deux parts."
    montants = [p.get('montant') for p in parts]
    if any(isinstance(m, bool) or not isinstance(m, int) for m in montants):
        return "Le montant d'une part n'est pas un nombre entier de centimes."
    if any(m < 0 for m in montants):
        return "Le montant d'une part ne peut pas être négatif."
    if sum(montants) != total:
        return (f"La somme des parts ({_euros(sum(montants))}) n'est pas égale au montant de la facture "
                f"({_euros(total)}).")
    couples = [((p.get('id_societe') or ''), (p.get('id_bien') or '')) for p in parts]
    if len(set(couples)) != len(couples):
        return "Deux lignes portent la même société et le même bien : regroupez-les en une seule."
    for p in parts:
        if p['montant'] != 0:
            continue
        if id_societe_payeuse is None:
            return "Payeur hors logiciel : aucune part ne peut être à zéro, retirez cette ligne ou donnez-lui un montant."
        if p.get('id_societe') != id_societe_payeuse:
            return "Seule la société qui paie peut avoir une part à zéro : retirez cette ligne ou donnez-lui un montant."
    return None
