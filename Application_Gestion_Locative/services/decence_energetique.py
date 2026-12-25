"""Documentation retirée de la version publique."""
from datetime import date

CALENDRIER_DECENCE = {
    'metropole': {'G': date(2025, 1, 1), 'F': date(2028, 1, 1), 'E': date(2034, 1, 1)},
    'outre_mer': {'G': date(2028, 1, 1), 'F': date(2031, 1, 1)},
}

def zone_decence(territoire):
    """Documentation retirée de la version publique."""
    return 'outre_mer' if territoire == 'article73' else 'metropole'

def territoire_connu(territoire):
    return territoire in ('continental', 'corse', 'article73')

def date_effet_interdiction(classe, territoire=None):
    """Documentation retirée de la version publique."""
    return CALENDRIER_DECENCE[zone_decence(territoire)].get((classe or '').strip().upper())

def classe_interdite(classe, date_acte, territoire=None):
    """Documentation retirée de la version publique."""
    effet = date_effet_interdiction(classe, territoire)
    return (effet is not None and date_acte >= effet), effet

def message_interdiction(classe, effet, territoire=None):
    """Documentation retirée de la version publique."""
    classe = (classe or '').strip().upper()
    texte = (f"Interdiction de location : les logements classés DPE {classe} ne peuvent plus "
             f"être loués depuis le {effet.strftime('%d/%m/%Y')} "
             "(loi n° 89-462 du 6 juillet 1989, art. 6, modifié par la loi Climat et résilience, art. 160")
    if zone_decence(territoire) == 'outre_mer':
        texte += ", calendrier de l'outre-mer"
    elif not territoire_connu(territoire):
        texte += ", calendrier de la métropole : territoire du contrat IRL non renseigné"
    return texte + ")."
