"""Documentation retirée de la version publique."""
from __future__ import annotations

import unicodedata

NON_RECUPERABLE = None

GLOSSAIRE_SYNDIC_FR: dict[str, str | None] = {

    'dep n/recup ensemble':           NON_RECUPERABLE,
    'dep n/recuperables':             NON_RECUPERABLE,
    'dep n/recup ascenseur':          'ascenseur',
    'dep n/recu chauffage':           'chauffage_collectif',
    'dep n/recup':                    NON_RECUPERABLE,
    'dep n/recu':                     NON_RECUPERABLE,
    'n/recuperable':                  NON_RECUPERABLE,
    'n/recup':                        NON_RECUPERABLE,
    'ent et rep nr':                  NON_RECUPERABLE,
    'entretien et rep nr':            NON_RECUPERABLE,
    'entretien tv (nr)':              NON_RECUPERABLE,

    'chauffage de base':              'chauffage_collectif',
    'chauffage collectif':            'chauffage_collectif',
    'chauffage, energie et combustibles': 'chauffage_collectif',
    'chauffage energie et combustibles':  'chauffage_collectif',
    'chauffage du batiment':             'chauffage_collectif',
    'chauffage':                      'chauffage_collectif',

    'contrat maintenance ascenseur':  'ascenseur',
    'entretien ascenseur':            'ascenseur',
    'contrat ascenseur':              'ascenseur',
    'p.a.f ascenseur':                'ascenseur',
    'edf ascenseur':                  'ascenseur',
    'telesurveillance ascenseur':     'ascenseur',
    'ascenseur':                      'ascenseur',

    'eau froide compteur':            'eau_froide',
    'eau froide individuelle':        'eau_froide',
    'eau froide':                     'eau_froide',
    'eau commune':                    'eau_froide',
    'eau consommation':               'eau_froide',
    'location et ent compteurs eau':  'eau_froide',

    'eau chaude individuelle':        'eau_chaude',
    'eau chaude collective':          'eau_chaude',
    'eau chaude':                     'eau_chaude',

    'entreprise de nettoyage':        'entretien_communs',
    'nettoyage des locaux':           'entretien_communs',
    'nettoyage commun':               'entretien_communs',
    'nettoyage parties communes':     'entretien_communs',
    'entretien petites reparations':  'entretien_communs',
    'entretien et petites reparations': 'entretien_communs',
    'entretien parties communes':     'entretien_communs',
    'contrat desinsectisation':       'entretien_communs',
    'desinsectisation':               'entretien_communs',
    'contrat deratisation':           'entretien_communs',
    'deratisation':                   'entretien_communs',
    'contrat entretien securite':     'entretien_communs',
    'contrat entretien v.m.c.':       'entretien_communs',
    'contrat entretien vmc':          'entretien_communs',
    'entretien vmc':                  'entretien_communs',
    'contrats de maintenance':        'entretien_communs',
    'contrat porte garages':          'entretien_communs',
    'entretien reparation garages':   'entretien_communs',
    'entretien et rep':               'entretien_communs',
    'entretien reparation':           'entretien_communs',
    'entretien':                      'entretien_communs',
    'menage parties communes':        'menage',
    'menage':                         'menage',

    'contrat espaces verts':          'espaces_verts',
    'entretien espaces verts':        'espaces_verts',
    'espaces verts':                  'espaces_verts',
    'jardin':                         'espaces_verts',

    'concierge':                      'concierge_gardien',
    'gardien':                        'concierge_gardien',

    'electricite bat':                'electricite_communs',
    'electricite communs':            'electricite_communs',
    'electricite parties communes':   'electricite_communs',
    'electricite':                    'electricite_communs',

    'ordures menageres':              'ordures_menageres',
    'teom':                           'ordures_menageres',
    'taxe ordures':                   'ordures_menageres',
    'sortie poubelles':               'sortie_poubelles',
    'sortie poubelle':                'sortie_poubelles',
    'poubelles':                      'sortie_poubelles',

    'portail maintenance':            'entretien_communs',
    'contrat portail':                'entretien_communs',

    "primes d'assurances":            NON_RECUPERABLE,
    'primes d assurances':            NON_RECUPERABLE,
    'primes dassurances':             NON_RECUPERABLE,
    "prime d'assurance":              NON_RECUPERABLE,
    'prime d assurance':              NON_RECUPERABLE,
    'assurance incendie':             NON_RECUPERABLE,
    'indemnites d assurances':        NON_RECUPERABLE,
    "indemnites d'assurances":        NON_RECUPERABLE,
    'suivi sinistre assurance':       NON_RECUPERABLE,

    'remun. syndic':                  NON_RECUPERABLE,
    'remun syndic':                   NON_RECUPERABLE,
    'remuneration du syndic':         NON_RECUPERABLE,
    'remuneration syndic':            NON_RECUPERABLE,
    'honoraires syndic':              NON_RECUPERABLE,
    'gestion courante':               NON_RECUPERABLE,
    'remun. tiers intervenants':      NON_RECUPERABLE,
    'remun tiers':                    NON_RECUPERABLE,

    'frais postaux':                  NON_RECUPERABLE,
    'frais de gestion':               NON_RECUPERABLE,
    'frais du conseil syndical':      NON_RECUPERABLE,
    'conseil syndical':               NON_RECUPERABLE,
    'autres charges financieres':     NON_RECUPERABLE,
    'charges financieres':            NON_RECUPERABLE,
    'agios':                          NON_RECUPERABLE,
    'rompus de repartition':          NON_RECUPERABLE,

    'fonds travaux':                  NON_RECUPERABLE,
    'fonds travaux obligatoire':      NON_RECUPERABLE,
    'fonds alur':                     NON_RECUPERABLE,
    'provision travaux':              NON_RECUPERABLE,
    'charges exceptionnelles':        NON_RECUPERABLE,
    'recherches de fuites':           NON_RECUPERABLE,
    'achat telecommandes':            NON_RECUPERABLE,
    'telecommandes':                  NON_RECUPERABLE,
    'refection etancheite':           NON_RECUPERABLE,
    'remplacement portail':           NON_RECUPERABLE,
    'engagement pppt':                NON_RECUPERABLE,
    'fournitures':                    NON_RECUPERABLE,
    'materiel':                       NON_RECUPERABLE,

    'taxe fonciere':                  NON_RECUPERABLE,
    'taxe sur les salaires':          NON_RECUPERABLE,
    'salaires':                       NON_RECUPERABLE,
    'charges sociales':               NON_RECUPERABLE,
    'organismes sociaux':             NON_RECUPERABLE,
    'medecine du travail':            NON_RECUPERABLE,
    'mutuelles':                      NON_RECUPERABLE,
}

def normaliser_libelle(libelle: str) -> str:
    """Documentation retirée de la version publique."""
    if not libelle:
        return ''
    texte = str(libelle).strip().lower()

    texte = unicodedata.normalize('NFD', texte)
    texte = ''.join(c for c in texte if unicodedata.category(c) != 'Mn')

    for apo in ('\u2019', '\u02bc', '`'):
        texte = texte.replace(apo, "'")

    for ponct in ('.', ',', ';', ':'):
        texte = texte.replace(ponct, ' ')

    while '  ' in texte:
        texte = texte.replace('  ', ' ')
    return texte.strip()

def chercher_dans_glossaire(libelle: str) -> tuple[str | None, bool]:
    """Documentation retirée de la version publique."""
    texte = normaliser_libelle(libelle)
    if not texte:
        return (None, True)

    for motif, code in GLOSSAIRE_SYNDIC_FR.items():
        if motif in texte:
            if code is NON_RECUPERABLE:
                return (None, False)
            return (code, True)

    return (None, True)

def poste_est_fonds_travaux(poste: str, poste_libre_libelle: str = '') -> bool:
    """Documentation retirée de la version publique."""
    for valeur in (poste, poste_libre_libelle):
        texte = normaliser_libelle(str(valeur or '').replace('_', ' '))
        if not texte:
            continue
        if 'fond' in texte and ('travaux' in texte or 'alur' in texte):
            return True
        if 'provision' in texte and 'travaux' in texte:
            return True
    return False
