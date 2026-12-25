"""Documentation retirée de la version publique."""
from __future__ import annotations

from db.documents import (
    TYPES_DOCS_ARTISAN,
    TYPES_DOCS_BIEN,
    TYPES_DOCS_LOCATAIRE,
    TYPES_DOCS_SOCIETE,
    TYPES_DOCS_SYNDIC,
)

FAMILLE_LOCATAIRE: list[str] = [
    'Contrat de bail',
    'Avenant au bail',

    'Bail garage / parking',
    'État des lieux entrée',
    'État des lieux sortie',
    'Solde de tout compte signé',
    'Attestation assurance MRH',
    'Justificatif de domicile',
    "Pièce d'identité",
    'Justificatifs revenus',
    'Quittances de loyer',
    'Acte de cautionnement (garant)',
    'Notice information locataire (décret 2015-587)',
    'Autre',
]

FAMILLE_BIEN: list[str] = [
    'DPE (Diagnostic de Performance Énergétique)',
    'Diagnostic amiante (DTA — avant 1997)',
    'Diagnostic plomb (CREP — avant 1949)',
    'Diagnostic électricité (installation > 15 ans)',
    'Diagnostic gaz (installation > 15 ans)',
    'État des risques et pollutions (ERP)',
    'Mesurage loi Boutin (surface habitable)',
    'Diagnostic termites',
    'Assainissement non collectif (SPANC)',
    'Assurance PNO (Propriétaire Non Occupant)',
    'Taxe foncière',
    'Titre de propriété',
    'Règlement de copropriété',
    'Procès-verbal AG copropriété',

    'Contrat de syndic',
    'Autre',
]

FAMILLE_SOCIETE: list[str] = [
    'Statuts signés (version en vigueur)',
    'K-bis (extrait RCS)',
    'Avis de situation SIRENE',
    "Attestation d'immatriculation",
    'PV Assemblée Générale Ordinaire (AGO)',
    'PV Assemblée Générale Extraordinaire (AGE)',
    'Rapport de gestion annuel',
    'Comptes annuels approuvés',
    'Mandat de gérance',
    'Procuration (pouvoir de représentation)',
    'Acte de nomination du gérant',
    'Déclaration fiscale annuelle (2044/2031/2065)',
    'Liasse fiscale',
    'Attestation de régularité fiscale',
    'Option TVA (le cas échéant)',
    'Convention de compte bancaire',
    'RIB professionnel',
    'Acte de cession de parts',
    'Avenant aux statuts',
    "Publication JAL (Journal d'Annonces Légales)",
    'Assurance responsabilité civile professionnelle',
    'Attestation décennale (si applicable)',
    'Autre',
]

FAMILLE_ARTISAN: list[str] = [
    'Facture travaux',
    'Devis',
    "Bon d'intervention",
    'Garantie décennale',
    'Attestation assurance artisan',
    "Contrat d'entretien",
    'Autre',
]

FAMILLE_SYNDIC: list[str] = [
    'Contrat de syndic',
    "PV d'AG",
    'PV conseil syndical',
    'Appel de fonds',
    'Budget previsionnel',
    'Decompte annuel de charges',
    'Reglement de copropriete',
    "Carnet d'entretien",
    'Etat date',
    'Pre-etat date',
    'Convocation AG',
    'Honoraires syndic',
    'Contrat fournisseur',
    'Relevé de compte copropriétaire',
    'Autre',
]

FAMILLES_PAR_ORIGINE: dict[str, list[str] | None] = {
    'locataire': FAMILLE_LOCATAIRE,
    'bien':      FAMILLE_BIEN,
    'societe':   FAMILLE_SOCIETE,
    'artisan':   FAMILLE_ARTISAN,
    'syndic':    FAMILLE_SYNDIC,
    'global':    None,
}

LIBELLES_ORIGINE: dict[str, str] = {
    'locataire': 'fiche locataire',
    'bien':      'fiche bien',
    'societe':   'fiche société',
    'artisan':   'fiche artisan',
    'syndic':    'fiche syndic',
    'global':    '/documents (import global)',
}

def types_attendus_pour_origine(origine: str | None) -> list[str] | None:
    """Documentation retirée de la version publique."""
    if not origine:
        return None
    cle = origine.strip().lower()
    if cle not in FAMILLES_PAR_ORIGINE:
        return None
    return FAMILLES_PAR_ORIGINE[cle]

def libelle_origine(origine: str | None) -> str:
    """Documentation retirée de la version publique."""
    if not origine:
        return ''
    cle = origine.strip().lower()
    return LIBELLES_ORIGINE.get(cle, cle)

def _verifier_coherence_libelles() -> list[str]:
    """Documentation retirée de la version publique."""
    anomalies: list[str] = []

    correspondances = [
        ('locataire', FAMILLE_LOCATAIRE, TYPES_DOCS_LOCATAIRE),
        ('bien',      FAMILLE_BIEN,      TYPES_DOCS_BIEN),
        ('societe',   FAMILLE_SOCIETE,   TYPES_DOCS_SOCIETE),
        ('artisan',   FAMILLE_ARTISAN,   TYPES_DOCS_ARTISAN),
        ('syndic',    FAMILLE_SYNDIC,    TYPES_DOCS_SYNDIC),
    ]

    for origine, famille, liste_canonique in correspondances:
        for libelle in famille:
            if libelle not in liste_canonique:
                anomalies.append(
                    f"Famille {origine!r} : libelle {libelle!r} "
                    f"absent de la liste canonique correspondante."
                )

    return anomalies
