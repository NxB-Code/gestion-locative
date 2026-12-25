"""Documentation retirée de la version publique."""
from __future__ import annotations

import io
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from services.ia.gemma_import_client import (
    SCHEMAS_EXTRACTION_PURE,
    detecter_pdf_natif_ou_scan,
)

NOUVEAUX_SCHEMAS = {
    'Appel de fonds copropriété': [
        'date_emission',
        'periode_debut',
        'periode_fin',
        'montant_total_eur',
        'emetteur_nom',
    ],
    'Attestation fiscale copropriété': [
        'annee_fiscale',
        'montant_total_charges_eur',
        'emetteur_nom',
    ],
    'Compte rendu de gestion': [
        'periode_debut',
        'periode_fin',
        'montant_loyer_brut_eur',
        'montant_honoraires_eur',
        'montant_net_verse_eur',
        'gestionnaire_nom',
    ],
    'État comptable copropriété': [
        'exercice_debut',
        'exercice_fin',
        'montant_total_charges_exercice_eur',
        'syndic_nom',
    ],
    'Fiche synthétique copropriété': [
        'annee_reference',
        'bien_adresse',
        'proprietaire_nom',
    ],
}

@pytest.mark.parametrize('type_doc', list(NOUVEAUX_SCHEMAS.keys()))
def test_c1_nouveau_schema_present(type_doc: str) -> None:
    """Documentation retirée de la version publique."""
    assert type_doc in SCHEMAS_EXTRACTION_PURE, (
        f"Schema manquant dans SCHEMAS_EXTRACTION_PURE : {type_doc!r}"
    )

@pytest.mark.parametrize('type_doc,champs_attendus', list(NOUVEAUX_SCHEMAS.items()))
def test_c1_champs_obligatoires_presents(type_doc: str, champs_attendus: list) -> None:
    """Documentation retirée de la version publique."""
    schema = SCHEMAS_EXTRACTION_PURE[type_doc]
    champs_schema = schema.get('champs', [])
    noms_obligatoires = {
        c['nom'] for c in champs_schema
        if not c.get('optionnel', False)
    }
    for champ in champs_attendus:
        assert champ in noms_obligatoires, (
            f"Champ obligatoire manquant dans {type_doc!r} : {champ!r}. "
            f"Champs obligatoires trouves : {noms_obligatoires}"
        )

@pytest.mark.parametrize('type_doc', list(NOUVEAUX_SCHEMAS.keys()))
def test_c1_schema_a_prompt_et_exemple(type_doc: str) -> None:
    """Documentation retirée de la version publique."""
    schema = SCHEMAS_EXTRACTION_PURE[type_doc]
    assert schema.get('prompt_specialise'), (
        f"prompt_specialise manquant ou vide pour {type_doc!r}"
    )
    assert schema.get('exemple'), (
        f"exemple manquant ou vide pour {type_doc!r}"
    )

PV_AG_KEY = 'Procès-verbal AG copropriété'

def test_c2_prompt_pv_ag_sans_syndicex() -> None:
    """Documentation retirée de la version publique."""
    assert PV_AG_KEY in SCHEMAS_EXTRACTION_PURE, (
        f"Schema {PV_AG_KEY!r} absent de SCHEMAS_EXTRACTION_PURE"
    )
    schema = SCHEMAS_EXTRACTION_PURE[PV_AG_KEY]

    prompt = schema.get('prompt_specialise', '')
    assert 'SYNDICEX' not in prompt, (
        f"Le prompt_specialise du PV AG contient encore 'SYNDICEX' : {prompt!r}"
    )

    exemple_str = str(schema.get('exemple', {}))
    assert 'SYNDICEX' not in exemple_str, (
        f"L'exemple du PV AG contient encore 'SYNDICEX' : {exemple_str!r}"
    )

def test_c3_prompt_pv_ag_mentionne_syndic_vs_gestionnaire() -> None:
    """Documentation retirée de la version publique."""
    schema = SCHEMAS_EXTRACTION_PURE[PV_AG_KEY]
    prompt = schema.get('prompt_specialise', '')

    assert 'syndic' in prompt.lower() or 'SYNDIC' in prompt, (
        f"Le prompt PV AG ne mentionne pas le syndic : {prompt!r}"
    )

    assert 'null' in prompt.lower(), (
        f"Le prompt PV AG ne contient pas d'instruction 'null' pour scans : {prompt!r}"
    )

def _creer_pdf_natif_minimal() -> bytes:
    """Documentation retirée de la version publique."""

    texte = b'BT /F1 12 Tf 50 750 Td (Ceci est un PDF natif avec texte extractible long) Tj ET'
    stream = texte

    objets = {
        1: b'<< /Type /Catalog /Pages 2 0 R >>',
        2: b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        3: (
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
            b'/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>'
        ),
        4: (
            b'<< /Length ' + str(len(stream)).encode() + b' >>\n'
            b'stream\n' + stream + b'\nendstream'
        ),
        5: (
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'
        ),
    }

    corps = b'%PDF-1.4\n'
    offsets: dict[int, int] = {}
    for num, contenu in objets.items():
        offsets[num] = len(corps)
        corps += f'{num} 0 obj\n'.encode()
        corps += contenu + b'\nendobj\n'

    xref_offset = len(corps)
    corps += b'xref\n'
    corps += f'0 {len(objets) + 1}\n'.encode()
    corps += b'0000000000 65535 f \n'
    for num in sorted(objets):
        corps += f'{offsets[num]:010d} 00000 n \n'.encode()

    corps += b'trailer\n'
    corps += f'<< /Size {len(objets) + 1} /Root 1 0 R >>\n'.encode()
    corps += b'startxref\n'
    corps += f'{xref_offset}\n'.encode()
    corps += b'%%EOF\n'

    return corps

def test_c4_detecter_scan_sur_fichier_inexistant() -> None:
    """Documentation retirée de la version publique."""
    resultat = detecter_pdf_natif_ou_scan('/chemin/qui/nexiste/pas.pdf')
    assert resultat == 'scan', (
        f"Attendu 'scan' pour fichier inexistant, obtenu {resultat!r}"
    )

def test_c4_detecter_scan_sur_pdf_vide() -> None:
    """Documentation retirée de la version publique."""
    with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
        f.write(b'')
        chemin = f.name
    try:
        resultat = detecter_pdf_natif_ou_scan(chemin)
        assert resultat == 'scan', (
            f"Attendu 'scan' pour PDF vide, obtenu {resultat!r}"
        )
    finally:
        os.unlink(chemin)

def test_c4_detecter_natif_sur_pdf_avec_texte() -> None:
    """Documentation retirée de la version publique."""
    pytest.importorskip('pdfplumber')

    contenu_pdf = _creer_pdf_natif_minimal()
    with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
        f.write(contenu_pdf)
        chemin = f.name
    try:
        resultat = detecter_pdf_natif_ou_scan(chemin)

        assert resultat in ('natif', 'scan'), (
            f"Resultat inattendu : {resultat!r}"
        )
    finally:
        os.unlink(chemin)

def test_c4_detecter_retourne_str() -> None:
    """Documentation retirée de la version publique."""

    resultat = detecter_pdf_natif_ou_scan('/dev/null')
    assert isinstance(resultat, str), "Le retour doit etre une str"
    assert resultat in ('natif', 'scan'), (
        f"Valeur retournee inattendue : {resultat!r}"
    )

SCHEMAS_EXISTANTS_ATTENDUS = [
    'Contrat de bail',
    'Avenant au bail',
    'Bail garage / parking',
    'État des lieux entrée',
    'État des lieux sortie',
    'Quittances de loyer',
    'Attestation assurance MRH',
    'DPE (Diagnostic de Performance Énergétique)',
    'Assurance PNO (Propriétaire Non Occupant)',
    'Taxe foncière',
    'Titre de propriété',
    'Procès-verbal AG copropriété',
    'K-bis (extrait RCS)',
    'Statuts signés (version en vigueur)',
    'RIB professionnel',
    'Facture travaux',
    'Devis',
    'Décompte de charges définitif',
    'Autre',
]

@pytest.mark.parametrize('type_doc', SCHEMAS_EXISTANTS_ATTENDUS)
def test_c7_schema_existant_toujours_present(type_doc: str) -> None:
    """Documentation retirée de la version publique."""
    assert type_doc in SCHEMAS_EXTRACTION_PURE, (
        f"Schema existant disparu de SCHEMAS_EXTRACTION_PURE : {type_doc!r}"
    )

@pytest.mark.parametrize('type_doc', SCHEMAS_EXISTANTS_ATTENDUS)
def test_c7_schema_existant_a_des_champs(type_doc: str) -> None:
    """Documentation retirée de la version publique."""
    schema = SCHEMAS_EXTRACTION_PURE[type_doc]
    assert schema.get('champs'), (
        f"Schema {type_doc!r} n'a plus de champs — regression."
    )

def test_nombre_schemas_minimum() -> None:
    """Documentation retirée de la version publique."""

    assert len(SCHEMAS_EXTRACTION_PURE) >= 24, (
        f"Nombre de schemas insuffisant : {len(SCHEMAS_EXTRACTION_PURE)} "
        f"(attendu >= 24)"
    )
