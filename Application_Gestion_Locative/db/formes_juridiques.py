"""Documentation retirée de la version publique."""
import re
import unicodedata

SOCIETE_CIVILE = 'societe_civile'
PERSONNE_PHYSIQUE = 'personne_physique'
INDIVISION = 'indivision'
A_CONFIRMER = 'a_confirmer'

_MOTS_SOCIETE_CIVILE = frozenset(('sci', 'sc'))

NATURES_SANS_2072 = (PERSONNE_PHYSIQUE, INDIVISION)

def _texte_simple(valeur):
    """Documentation retirée de la version publique."""
    texte = unicodedata.normalize('NFKD', str(valeur or '')).encode('ascii', 'ignore').decode('ascii').lower()
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', texte.replace('.', '')).split())

def nature_fiscale_entite(forme_juridique):
    """Documentation retirée de la version publique."""
    texte = _texte_simple(forme_juridique)
    mots = set(texte.split())
    if _MOTS_SOCIETE_CIVILE & mots or {'societe', 'civile'} <= mots:
        return SOCIETE_CIVILE
    if texte in ('nom propre', 'personne physique'):
        return PERSONNE_PHYSIQUE
    if texte == 'indivision':
        return INDIVISION
    return A_CONFIRMER

def entite_depose_2072(regime_fiscal, forme_juridique):
    """Documentation retirée de la version publique."""
    return (str(regime_fiscal or '').strip() == 'IR'
            and nature_fiscale_entite(forme_juridique) not in NATURES_SANS_2072)

def formulaire_revenus_fonciers(depose_2072):
    """Documentation retirée de la version publique."""
    return '2072 (société), puis 2044 ou 2042 de chaque associé' if depose_2072 else '2044'

def est_location_meublee(regime_location, type_lot=''):
    """Documentation retirée de la version publique."""
    texte = _texte_simple(regime_location)
    return texte == 'meuble' or texte.startswith('mobilit') or str(type_lot or '').strip() == 'Meublé'
