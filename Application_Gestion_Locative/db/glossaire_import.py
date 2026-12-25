"""Documentation retirée de la version publique."""
from __future__ import annotations

import unicodedata

GLOSSAIRE_IMPORT_FR: dict[str, str | None] = {

    'attestation proprietaire immobilier':   'Assurance PNO (Propriétaire Non Occupant)',
    'attestation assurance bailleur':        'Assurance PNO (Propriétaire Non Occupant)',
    'attestation assurance pno':             'Assurance PNO (Propriétaire Non Occupant)',
    'attestation proprietaire non occupant': 'Assurance PNO (Propriétaire Non Occupant)',
    'assurance proprietaire non occupant':   'Assurance PNO (Propriétaire Non Occupant)',
    'assurance pno':                         'Assurance PNO (Propriétaire Non Occupant)',
    'attestation pno':                       'Assurance PNO (Propriétaire Non Occupant)',
    'contrat pno':                           'Assurance PNO (Propriétaire Non Occupant)',
    "contrat d'assurance pno":               "Contrat d'assurance PNO",

    'attestation mrh':                       'Attestation assurance MRH',
    'attestation multirisque habitation':    'Attestation assurance MRH',
    'multirisque habitation':                'Attestation assurance MRH',
    'assurance habitation':                  'Attestation assurance MRH',

    'quittance de loyer':                    'Quittances de loyer',
    'quittance loyer':                       'Quittances de loyer',
    'quittance mensuelle':                   'Quittances de loyer',

    "avis d'echeance":                       'Autre',
    'avis echeance':                         'Autre',
    "appel de loyer":                        'Autre',
    'appel loyer':                           'Autre',

    'compte rendu de gestion':               'Autre',
    'compte-rendu de gestion':               'Autre',
    'compte rendu gestion':                  'Autre',
    'compte gestion deleguee':               'Autre',
    'compte de gestion':                     'Autre',

    'contrat de bail':                       'Contrat de bail',
    'contrat de location':                   'Contrat de bail',
    "bail d'habitation":                     'Contrat de bail',
    'bail commercial':                       'Contrat de bail',
    'avenant au bail':                       'Avenant au bail',
    "avenant bail":                          'Avenant au bail',

    'etat des lieux entree':                 'État des lieux entrée',
    "etat des lieux d'entree":               'État des lieux entrée',
    'etat des lieux sortie':                 'État des lieux sortie',
    "etat des lieux de sortie":              'État des lieux sortie',
    'etat des lieux':                        'État des lieux entrée',

    'diagnostic de performance energetique': 'DPE (Diagnostic de Performance Énergétique)',
    'diagnostic performance energetique':    'DPE (Diagnostic de Performance Énergétique)',
    'dpe':                                   'DPE (Diagnostic de Performance Énergétique)',
    'etiquette energie':                     'DPE (Diagnostic de Performance Énergétique)',
    'diagnostic amiante':                    'Diagnostic amiante (DTA — avant 1997)',
    'dta':                                   'Diagnostic amiante (DTA — avant 1997)',
    'diagnostic plomb':                      'Diagnostic plomb (CREP — avant 1949)',
    'crep':                                  'Diagnostic plomb (CREP — avant 1949)',
    'constat de risque plomb':               'Diagnostic plomb (CREP — avant 1949)',
    'diagnostic electricite':                'Diagnostic électricité (installation > 15 ans)',
    'diag electricite':                      'Diagnostic électricité (installation > 15 ans)',
    'diagnostic gaz':                        'Diagnostic gaz (installation > 15 ans)',
    'diag gaz':                              'Diagnostic gaz (installation > 15 ans)',
    'etat des risques et pollutions':        'État des risques et pollutions (ERP)',
    'erp':                                   'État des risques et pollutions (ERP)',
    'etat des risques':                      'État des risques et pollutions (ERP)',
    'mesurage loi boutin':                   'Mesurage loi Boutin (surface habitable)',
    'loi boutin':                            'Mesurage loi Boutin (surface habitable)',
    'surface habitable':                     'Mesurage loi Boutin (surface habitable)',
    'diagnostic termites':                   'Diagnostic termites',
    'assainissement non collectif':          'Assainissement non collectif (SPANC)',
    'spanc':                                 'Assainissement non collectif (SPANC)',

    'taxe fonciere':                         'Taxe foncière',
    'avis de taxe fonciere':                 'Taxe foncière',
    "avis d'imposition":                     'Déclaration fiscale annuelle (2044/2031/2065)',
    'avis d imposition':                     'Déclaration fiscale annuelle (2044/2031/2065)',
    'declaration 2044':                      'Déclaration fiscale annuelle (2044/2031/2065)',
    'declaration 2031':                      'Déclaration fiscale annuelle (2044/2031/2065)',
    'declaration 2065':                      'Déclaration fiscale annuelle (2044/2031/2065)',
    'liasse fiscale':                        'Liasse fiscale',
    'attestation de regularite fiscale':     'Attestation de régularité fiscale',

    'statuts signes':                        'Statuts signés (version en vigueur)',
    'statuts':                               'Statuts signés (version en vigueur)',
    'k-bis':                                 'K-bis (extrait RCS)',
    'kbis':                                  'K-bis (extrait RCS)',
    'extrait rcs':                           'K-bis (extrait RCS)',
    'extrait kbis':                          'K-bis (extrait RCS)',
    'immatriculation rcs':                   'K-bis (extrait RCS)',
    'avis de situation sirene':              'Avis de situation SIRENE',
    'avis situation sirene':                 'Avis de situation SIRENE',
    'attestation immatriculation':           "Attestation d'immatriculation",
    "attestation d'immatriculation":         "Attestation d'immatriculation",
    "pv d'assemblee":                        'PV Assemblée Générale Ordinaire (AGO)',
    "proces-verbal d'assemblee":             'PV Assemblée Générale Ordinaire (AGO)',
    "proces verbal d'assemblee":             'PV Assemblée Générale Ordinaire (AGO)',
    'ago':                                   'PV Assemblée Générale Ordinaire (AGO)',
    'age':                                   'PV Assemblée Générale Extraordinaire (AGE)',
    'rapport de gestion':                    'Rapport de gestion annuel',
    'comptes annuels':                       'Comptes annuels approuvés',
    'mandat de gerance':                     'Mandat de gérance',
    'procuration':                           'Procuration (pouvoir de représentation)',
    'acte de nomination':                    'Acte de nomination du gérant',
    'rib':                                   'RIB professionnel',
    'releve identite bancaire':              'RIB professionnel',
    'convention de compte':                  'Convention de compte bancaire',
    'convention compte bancaire':            'Convention de compte bancaire',
    'cession de parts':                      'Acte de cession de parts',
    'journal d annonces legales':            "Publication JAL (Journal d'Annonces Légales)",
    "journal d'annonces legales":            "Publication JAL (Journal d'Annonces Légales)",

    'facture travaux':                       'Facture travaux',
    'facture de travaux':                    'Facture travaux',
    'devis travaux':                         'Devis',
    'devis accepte':                         'Devis',
    'devis':                                 'Devis',
    "bon d'intervention":                    "Bon d'intervention",
    'bon intervention':                      "Bon d'intervention",
    'garantie decennale':                    'Garantie décennale',
    'attestation decennale':                 'Garantie décennale',
    'assurance artisan':                     'Attestation assurance artisan',

    'declaration de sinistre':               'Déclaration de sinistre',
    'declaration sinistre':                  'Déclaration de sinistre',
    'rapport expertise':                     "Rapport d'expertise",
    "rapport d'expertise":                   "Rapport d'expertise",
    "courrier compagnie d'assurance":        "Courrier compagnie d'assurance",
    'courrier compagnie assurance':          "Courrier compagnie d'assurance",
    'remboursement assurance':               'Remboursement / indemnisation',
    'indemnisation':                         'Remboursement / indemnisation',

    'appel de charges':                      'Appel de charges syndic',
    'appel charges syndic':                  'Appel de charges syndic',
    'decompte de charges':                   'Décompte de charges définitif',
    'decompte charges':                      'Décompte de charges définitif',
    "proces-verbal d'assemblee generale":    "PV d'assemblée générale",
    "pv assemblee generale":                 "PV d'assemblée générale",
    'budget previsionnel copropriete':       'Budget prévisionnel copropriété',
    'budget previsionnel':                   'Budget prévisionnel copropriété',

    'contrat de syndic':                     'Contrat de syndic',
    'contrat syndic':                        'Contrat de syndic',
    'releve de compteur':                    'Relevé de compteur',
    'releve compteur':                       'Relevé de compteur',

    'piece identite':                        "Pièce d'identité",
    "piece d'identite":                      "Pièce d'identité",
    'carte nationale identite':              "Pièce d'identité",
    'passeport':                             "Pièce d'identité",
    'titre de sejour':                       "Pièce d'identité",
    'justificatif domicile':                 'Justificatif de domicile',
    'justificatif de domicile':              'Justificatif de domicile',
    'avis taxe habitation':                  'Justificatif de domicile',
    'avis edf':                              'Justificatif de domicile',
    'facture edf':                           'Justificatif de domicile',
    'justificatifs revenus':                 'Justificatifs revenus',
    'bulletin de paie':                      'Justificatifs revenus',
    'bulletin de salaire':                   'Justificatifs revenus',
    'fiche de paie':                         'Justificatifs revenus',
    'avis imposition revenus':               'Justificatifs revenus',
    "acte de cautionnement":                 'Acte de cautionnement (garant)',
    'cautionnement':                         'Acte de cautionnement (garant)',
    'caution solidaire':                     'Acte de cautionnement (garant)',

    'titre de propriete':                    'Titre de propriété',
    'acte de vente':                         'Titre de propriété',
    'acte notarie':                          'Titre de propriété',
    'reglement de copropriete':              'Règlement de copropriété',
    'reglement copropriete':                 'Règlement de copropriété',
}

CATEGORIES_CANONIQUES = [
    'Bien immobilier',
    'Locataire',
    'Société / Structure',
    'Artisan / Travaux',
    'Assurance / Litige',
    'Régularisation',
    'Gestionnaire',
    'Syndic',
]

def normaliser_libelle_doc(libelle: str) -> str:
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

def chercher_type_canonique(libelle: str) -> str | None:
    """Documentation retirée de la version publique."""
    texte = normaliser_libelle_doc(libelle)
    if not texte:
        return None

    for motif, type_canonique in GLOSSAIRE_IMPORT_FR.items():
        if motif in texte:
            return type_canonique

    return None

def construire_bloc_glossaire_prompt(max_entrees: int = 30) -> str:
    """Documentation retirée de la version publique."""
    entrees_prioritaires = [

        ('attestation proprietaire immobilier', 'Assurance PNO (Propriétaire Non Occupant)'),
        ('attestation assurance bailleur',       'Assurance PNO (Propriétaire Non Occupant)'),
        ('attestation pno',                      'Assurance PNO (Propriétaire Non Occupant)'),

        ('attestation multirisque habitation',   'Attestation assurance MRH'),
        ('multirisque habitation',               'Attestation assurance MRH'),

        ('quittance de loyer',                   'Quittances de loyer'),
        ("avis d'echeance",                      'Autre (avis echeance / appel loyer)'),

        ('compte rendu de gestion (crg)',        'Autre (Compte Rendu de Gestion)'),

        ('contrat de bail / contrat de location', 'Contrat de bail'),
        ('avenant au bail',                      'Avenant au bail'),

        ("etat des lieux d'entree",              'État des lieux entrée'),
        ('etat des lieux de sortie',             'État des lieux sortie'),

        ('diagnostic de performance energetique (dpe)', 'DPE (Diagnostic de Performance Énergétique)'),
        ('diagnostic amiante (dta)',             'Diagnostic amiante (DTA — avant 1997)'),
        ('diagnostic plomb (crep)',              'Diagnostic plomb (CREP — avant 1949)'),
        ('diagnostic electricite / diagnostic gaz', 'Diagnostic électricité ou gaz (>15 ans)'),
        ('etat des risques et pollutions (erp)', 'État des risques et pollutions (ERP)'),
        ('mesurage loi boutin',                  'Mesurage loi Boutin (surface habitable)'),

        ('avis de taxe fonciere',                'Taxe foncière'),
        ("avis d'imposition / declaration 2044/2031/2065", 'Déclaration fiscale annuelle (2044/2031/2065)'),

        ('k-bis / extrait rcs',                  'K-bis (extrait RCS)'),
        ('avis de situation sirene',             'Avis de situation SIRENE'),
        ('statuts signes',                       'Statuts signés (version en vigueur)'),

        ('appel de charges syndic',              'Appel de charges syndic'),
        ('decompte de charges definitif',        'Décompte de charges définitif'),

        ("piece d'identite / passeport",         "Pièce d'identité"),
        ('justificatif de domicile',             'Justificatif de domicile'),
        ('bulletin de paie / avis imposition',   'Justificatifs revenus'),
        ('acte de cautionnement',                'Acte de cautionnement (garant)'),

        ('titre de propriete / acte notarie',    'Titre de propriété'),
        ('reglement de copropriete',             'Règlement de copropriété'),
    ]
    lignes = []
    for libelle, type_canonique in entrees_prioritaires[:max_entrees]:
        lignes.append(f"  - {libelle!r} -> {type_canonique}")
    return '\n'.join(lignes)
