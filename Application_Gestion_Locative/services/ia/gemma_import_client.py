"""Documentation retirée de la version publique."""
from __future__ import annotations

import base64
import concurrent.futures
import io
import json
import logging
import mimetypes
import os
import re
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

try:
    from services.gemma_client import (
        _detecter_ollama,
        _appel_ollama,
        _selectionner_modele_ollama,
        _pdf_vers_donnees_multimodales,
        lire_modele_selectionne,
        OLLAMA_BASE_URL,
    )
except ImportError:  # pragma: no cover — fallback defensif
    _detecter_ollama = None  # type: ignore[assignment]
    _appel_ollama = None  # type: ignore[assignment]
    _selectionner_modele_ollama = None  # type: ignore[assignment]
    _pdf_vers_donnees_multimodales = None  # type: ignore[assignment]
    lire_modele_selectionne = None  # type: ignore[assignment]
    OLLAMA_BASE_URL = 'http://127.0.0.1:11434'

MESSAGE_FICHIER_INTROUVABLE = "Fichier introuvable."
MESSAGE_PREPARATION_IMPOSSIBLE = (
    "Impossible de preparer le fichier pour l'analyse ; le detail est dans le journal."
)
MESSAGE_APPEL_OLLAMA = "Erreur lors de l'appel Ollama ; le detail est dans le journal."
MESSAGE_APPEL_OLLAMA_TEXTE = (
    "Erreur lors de l'appel Ollama (texte-only) ; le detail est dans le journal."
)

MESSAGE_OLLAMA_EPUISE = (
    "Ollama indisponible apres plusieurs tentatives : verifiez qu'il est lance, "
    "puis reessayez ou utilisez le mode de saisie manuelle."
)

def _texte_erreur_appel_ollama(exc: BaseException, texte_fixe: str) -> str:
    """Documentation retirée de la version publique."""
    logging.warning("Import IA : appel Ollama en echec", exc_info=exc)
    if 'ollama indisponible' in str(exc).lower():
        return MESSAGE_OLLAMA_EPUISE
    return texte_fixe

TIMEOUT_EXTRACTION_IMPORT = 120

_EXTENSIONS_IMAGE_SUPPORTEES = {'.jpg', '.jpeg', '.png', '.webp'}

_MAX_CONTEXT_SOCIETES = 12
_MAX_CONTEXT_BIENS = 15

_PLAFOND_FEW_SHOT_DUR = 5

_PROMPT_SYSTEME_IMPORT_BASE = """Tu es un assistant specialise dans l'extraction de metadonnees d'un document
lie a la gestion locative d'un bailleur FRANCAIS (quittance, CRG, facture,
avis d'echeance, bail, attestation assurance, K-bis, diagnostic, courrier, etc.).

Tu dois retourner UNIQUEMENT un objet JSON valide, sans texte avant ni apres,
au format suivant :

{
  "type_document": "<valeur canonique exacte parmi la liste fournie ci-dessous, ou \\"Autre\\">",
  "type_document_sous_type": "chaine libre pour preciser (ex : quittance mensuelle, facture plomberie)",
  "annee_document": 2026,
  "date_document": "YYYY-MM-DD ou null",
  "montant_euros": 1234.56,
  "numero_piece": "chaine ou null",
  "locataire_nom": "nom du locataire si identifiable ou null",
  "bailleur_nom": "nom exact de la societe/bailleur tel que lu en en-tete, ou null",
  "id_societe_candidat": "id_societe parmi la liste des societes connues si tu peux matcher, sinon null",
  "adresse_bien": "adresse courte du bien concerne si identifiable, ou null",
  "id_bien_candidat": "id_bien parmi la liste des biens connus si tu peux matcher, sinon null",
  "score_confiance": 0.85
}

## Instructions A-E (priorite decroissante)

A. RECONNAISSANCE HIERARCHIQUE : lis d'abord l'en-tete (logo, raison sociale),
   puis le corps (adresse du bien, identite du locataire, montants), puis le
   pied de page (mentions legales, RCS, numero de contrat).

B. PRIORITE D'IDENTIFICATION :
   1. Entite bailleresse (societe proprietaire) — souvent en en-tete sous forme
      "SCI XXX" ou "SARL YYY" ou nom propre. Cherche les mentions "proprietaire",
      "bailleur", "SIREN", "K-bis".
   2. Adresse du bien — dans le corps du document, sous la mention "bien concerne",
      "logement sis", "immeuble", "objet". Format FR : n° + rue + CP + ville.
   3. Type du document — deduit de la formule standard francaise et du glossaire
      fourni ci-dessous.

C. GESTION DE L'AMBIGUITE : si plusieurs societes/biens sont possibles, choisis
   le plus probable ET fixe `score_confiance` < 0.7 pour signaler l'ambiguite.
   Si aucun match raisonnable, `id_societe_candidat` et `id_bien_candidat`
   restent null.

D. MAPPING STRICT DU TYPE : `type_document` DOIT etre EXACTEMENT une des valeurs
   canoniques listees ci-dessous. Si aucun type canonique ne convient, renvoie
   la chaine "Autre" et precise dans `type_document_sous_type`. Ne fabrique
   JAMAIS un type qui n'est pas dans la liste.

E. FORMATS FRANCAIS : toujours interpreter en francais :
   - Montants : virgule decimale (ex : "1 234,56 €" -> 1234.56).
   - Dates : JJ/MM/AAAA a convertir en ISO YYYY-MM-DD.
   - Adresses : format FR (n° rue / code postal 5 chiffres / ville).

F. PRIORITE FACTURE : si le document comporte clairement le mot "FACTURE"
   en en-tete avec un numero de facture (pattern "Facture n°...",
   "FACTURE N°...", "Facture numero ..." ou equivalent), le champ
   `type_document` DOIT etre "Facture travaux" (ou le type artisan le plus
   approprie), JAMAIS "Autre" et JAMAIS un type de categorie Regularisation.

Si tu n'es pas certain d'une valeur, retourne null pour ce champ. NE FABRIQUE
JAMAIS de valeurs. `score_confiance` est un flottant 0.0 a 1.0 (0.5 si doute,
> 0.8 si clair).

Reponds uniquement par le JSON, sans markdown, sans texte avant ni apres."""

def construire_prompt_qwen_optimise(
    societes: list | None = None,
    biens: list | None = None,
) -> str:
    """Documentation retirée de la version publique."""

    types_frequents = TYPES_LEGACY_FREQUENTS

    parties = [
        "Analyse ce document (quittance, facture, bail, attestation, etc.) "
        "et retourne UNIQUEMENT un JSON valide.",
        "",
        "Schema JSON :",
        "{",
        '  "type_document": "<type exact ci-dessous, ou \\"Autre\\">",',
        '  "type_document_sous_type": "precision libre ou \\"\\"",',
        '  "annee_document": <entier ou null>,',
        '  "date_document": "YYYY-MM-DD ou null",',
        '  "montant_euros": <nombre ou null>,',
        '  "numero_piece": "chaine ou null",',
        '  "locataire_nom": "chaine ou null",',
        '  "bailleur_nom": "chaine ou null",',
        '  "id_societe_candidat": "id societe ou null",',
        '  "adresse_bien": "chaine ou null",',
        '  "id_bien_candidat": "id bien ou null",',
        '  "score_confiance": <0.0 a 1.0>',
        "}",
        "",
        "Regles :",
        "- Dates JJ/MM/AAAA -> ISO YYYY-MM-DD.",
        "- Montants 1 234,56 -> 1234.56.",
        "- 'FACTURE' + numero en en-tete -> 'Facture travaux'.",
        "- Aucun type ne convient -> 'Autre'.",
        "- Doute -> null plutot qu'inventer.",
        "",
        "Types les plus frequents (valeur EXACTE) :",
    ]
    for t in types_frequents:
        parties.append(f"  - {t}")

    if societes is None:
        societes = _recuperer_societes_actives()
    if biens is None:
        biens = _recuperer_biens_actifs()

    if societes:
        parties.append('')
        parties.append("Societes (id : nom) :")
        for soc in societes[:_MAX_CONTEXT_SOCIETES]:
            id_soc = _safe_get(soc, 'id_societe')
            nom = _safe_get(soc, 'nom_societe')
            if id_soc and nom:
                parties.append(f"  - {id_soc} : {nom}")

    if biens:
        parties.append('')
        parties.append("Biens (id : adresse) :")
        for bien in biens[:_MAX_CONTEXT_BIENS]:
            id_bien = _safe_get(bien, 'id_bien')
            adresse = _safe_get(bien, 'adresse_complete') or _safe_get(bien, 'adresse')
            if id_bien and adresse:
                parties.append(f"  - {id_bien} : {adresse}")

    parties.append('')
    parties.append("Reponds uniquement par le JSON.")

    return '\n'.join(parties)

def _est_modele_qwen(modele: str | None) -> bool:
    """Documentation retirée de la version publique."""
    return bool(modele) and 'qwen' in str(modele).lower()

def _famille_modele_import(modele: str | None) -> str:
    """Documentation retirée de la version publique."""
    if not modele:
        return 'gemma'
    nom = str(modele).lower()
    if 'nanonets' in nom:
        return 'nanonets'
    if 'glm-ocr' in nom or 'glmocr' in nom:
        return 'glm_ocr'
    if 'dots.ocr' in nom or 'dots-ocr' in nom or 'dotsocr' in nom:
        return 'dots_ocr'
    if 'paddleocr' in nom or 'paddle-ocr' in nom:
        return 'paddleocr'
    if 'minicpm' in nom:
        return 'minicpm'
    if 'qianfan' in nom:
        return 'qianfan'
    if 'qwen' in nom:
        return 'qwen'
    return 'gemma'

_IMAGE_SCALE_PAR_FAMILLE: dict[str, float] = {
    'gemma': 1.5,
}

_IMAGE_SCALE_DEFAUT = 1.0

_IMAGE_SCALE_PAR_TYPE_QWEN: dict[str, float] = {
    'Décompte de charges définitif': 0.8,
    'DPE (Diagnostic de Performance Énergétique)': 0.8,
    'K-bis (extrait RCS)': 0.8,
}

_IMAGE_SCALE_OVERRIDE_MIN = 0.5
_IMAGE_SCALE_OVERRIDE_MAX = 2.0

_ENV_IMAGE_SCALE_OVERRIDE = 'IMAGE_SCALE_OVERRIDE'

def _resoudre_image_scale(famille_import: str, type_resolu: str | None = None) -> float:
    """Documentation retirée de la version publique."""
    echelle_defaut = _IMAGE_SCALE_PAR_FAMILLE.get(
        famille_import, _IMAGE_SCALE_DEFAUT,
    )

    if famille_import == 'qwen' and type_resolu in _IMAGE_SCALE_PAR_TYPE_QWEN:
        try:
            from services.import_auto import MODE_AUTO, lire_mode_import
            mode_type = lire_mode_import(type_resolu)
        except Exception:  # noqa: BLE001
            mode_type = None
        if mode_type is not None and mode_type != MODE_AUTO:
            echelle_defaut = _IMAGE_SCALE_PAR_TYPE_QWEN[type_resolu]

    override_brut = os.environ.get(_ENV_IMAGE_SCALE_OVERRIDE)
    if not override_brut:
        return echelle_defaut

    try:
        override_valeur = float(override_brut)
    except (TypeError, ValueError):
        logging.warning(
            "IMAGE_SCALE_OVERRIDE=%r ignore (valeur non convertible en "
            "flottant) ; echelle par defaut conservee (%.2f, famille=%r).",
            override_brut, echelle_defaut, famille_import,
        )
        return echelle_defaut

    if not (_IMAGE_SCALE_OVERRIDE_MIN <= override_valeur <= _IMAGE_SCALE_OVERRIDE_MAX):
        logging.warning(
            "IMAGE_SCALE_OVERRIDE=%r ignore (hors bornes [%.1f ; %.1f]) ; "
            "echelle par defaut conservee (%.2f, famille=%r).",
            override_valeur, _IMAGE_SCALE_OVERRIDE_MIN, _IMAGE_SCALE_OVERRIDE_MAX,
            echelle_defaut, famille_import,
        )
        return echelle_defaut

    logging.warning(
        "IMAGE_SCALE_OVERRIDE actif = %.2f (defaut aurait ete %.2f pour "
        "famille=%r). Hook de mesure Lot A3 — a ne pas laisser defini en "
        "usage normal.",
        override_valeur, echelle_defaut, famille_import,
    )
    return override_valeur

def construire_prompt_qianfan(
    societes: list | None = None,
    biens: list | None = None,
) -> str:
    """Documentation retirée de la version publique."""

    types_frequents = TYPES_LEGACY_FREQUENTS

    parties = [
        "Extract structured metadata from this French real estate document.",
        "Return ONLY valid JSON, nothing else.",
        "",
        "JSON schema:",
        "{",
        '  "type_document": "<one of the types below, or Autre>",',
        '  "type_document_sous_type": "<free precision>",',
        '  "annee_document": <int or null>,',
        '  "date_document": "YYYY-MM-DD or null",',
        '  "montant_euros": <number or null>,',
        '  "numero_piece": "<string or null>",',
        '  "locataire_nom": "<string or null>",',
        '  "bailleur_nom": "<string or null>",',
        '  "id_societe_candidat": "<id or null>",',
        '  "adresse_bien": "<string or null>",',
        '  "id_bien_candidat": "<id or null>",',
        '  "score_confiance": <0.0 to 1.0>',
        "}",
        "",
        "Rules:",
        "- Dates: JJ/MM/AAAA -> YYYY-MM-DD",
        "- Amounts: 1 234,56 -> 1234.56",
        "- If 'FACTURE' + number in header -> 'Facture travaux'",
        "- Otherwise match strictly one of:",
    ]
    for t in types_frequents:
        parties.append(f"  {t}")

    if societes is None:
        societes = _recuperer_societes_actives()
    if biens is None:
        biens = _recuperer_biens_actifs()

    if societes:
        parties.append('')
        parties.append("Known bailleur entities (id : name):")
        for soc in societes[:_MAX_CONTEXT_SOCIETES]:
            id_soc = _safe_get(soc, 'id_societe')
            nom = _safe_get(soc, 'nom_societe')
            if id_soc and nom:
                parties.append(f"  {id_soc} : {nom}")

    if biens:
        parties.append('')
        parties.append("Known properties (id : address):")
        for bien in biens[:_MAX_CONTEXT_BIENS]:
            id_bien = _safe_get(bien, 'id_bien')
            adresse = _safe_get(bien, 'adresse_complete') or _safe_get(bien, 'adresse')
            if id_bien and adresse:
                parties.append(f"  {id_bien} : {adresse}")

    parties.append('')
    parties.append("JSON only:")
    return '\n'.join(parties)

def construire_prompt_minicpm(
    societes: list | None = None,
    biens: list | None = None,
) -> str:
    """Documentation retirée de la version publique."""

    types_frequents = TYPES_LEGACY_FREQUENTS

    parties = [
        "You are a French real estate document analyzer. Analyze the "
        "document image and extract structured metadata.",
        "",
        "Respond ONLY with valid JSON matching this schema. No markdown "
        "fences, no prose, no explanation, JSON only:",
        "",
        "{",
        '  "type_document": "<exact type from list below, or Autre>",',
        '  "type_document_sous_type": "<free text precision or empty string>",',
        '  "annee_document": <integer or null>,',
        '  "date_document": "YYYY-MM-DD or null",',
        '  "montant_euros": <number or null>,',
        '  "numero_piece": "<string or null>",',
        '  "locataire_nom": "<string or null>",',
        '  "bailleur_nom": "<string or null>",',
        '  "id_societe_candidat": "<id from list or null>",',
        '  "adresse_bien": "<string or null>",',
        '  "id_bien_candidat": "<id from list or null>",',
        '  "score_confiance": <float 0.0 to 1.0>',
        "}",
        "",
        "Rules:",
        "- French dates JJ/MM/AAAA must be converted to ISO YYYY-MM-DD.",
        "- French amounts '1 234,56 EUR' -> 1234.56.",
        "- If 'FACTURE' with invoice number in header -> 'Facture travaux'.",
        "- If no type matches exactly, use 'Autre'.",
        "- If unsure, use null (never fabricate).",
        "",
        "Valid types (use EXACT value, copy-paste):",
    ]
    for t in types_frequents:
        parties.append(f"  - {t}")

    if societes is None:
        societes = _recuperer_societes_actives()
    if biens is None:
        biens = _recuperer_biens_actifs()

    if societes:
        parties.append('')
        parties.append("Known lessor companies (id : name):")
        for soc in societes[:_MAX_CONTEXT_SOCIETES]:
            id_soc = _safe_get(soc, 'id_societe')
            nom = _safe_get(soc, 'nom_societe')
            if id_soc and nom:
                parties.append(f"  - {id_soc} : {nom}")

    if biens:
        parties.append('')
        parties.append("Known properties (id : address):")
        for bien in biens[:_MAX_CONTEXT_BIENS]:
            id_bien = _safe_get(bien, 'id_bien')
            adresse = _safe_get(bien, 'adresse_complete') or _safe_get(bien, 'adresse')
            if id_bien and adresse:
                parties.append(f"  - {id_bien} : {adresse}")

    parties.append('')
    parties.append("Reply with JSON only. No markdown.")
    return '\n'.join(parties)

def construire_prompt_glm_ocr(
    societes: list | None = None,
    biens: list | None = None,
) -> str:
    """Documentation retirée de la version publique."""

    types_frequents: list[str] = [
        'Quittance loyer recue',
        'Bail signe',
        'Facture travaux',
        'Attestation assurance habitation (locataire)',
        'Assurance PNO (Proprietaire Non Occupant)',
        'RIB professionnel',
        'DPE (Diagnostic de Performance Energetique)',
        'Taxe fonciere',
        'Autre',
    ]

    parties = [
        "Extract structured metadata from this French document. "
        "Return ONLY valid JSON matching the schema below.",
        "",
        "Schema:",
        "{",
        '  "type_document": "<exact value from list>",',
        '  "date_document": "YYYY-MM-DD or null",',
        '  "montant_euros": <number or null>,',
        '  "numero_piece": "<string or null>",',
        '  "locataire_nom": "<string or null>",',
        '  "bailleur_nom": "<string or null>",',
        '  "id_societe_candidat": "<id or null>",',
        '  "adresse_bien": "<string or null>",',
        '  "id_bien_candidat": "<id or null>",',
        '  "score_confiance": <0.0 to 1.0>',
        "}",
        "",
        "Types (use EXACT string, case sensitive):",
    ]
    for t in types_frequents:
        parties.append(f"  - {t}")
    parties.append("")
    parties.append(
        "Rules: dates JJ/MM/AAAA -> YYYY-MM-DD ; "
        "'1 234,56' -> 1234.56 ; no match -> 'Autre'."
    )

    if societes is None:
        societes = _recuperer_societes_actives()
    if biens is None:
        biens = _recuperer_biens_actifs()

    if societes:
        parties.append('')
        parties.append("Companies (id:name):")
        for soc in societes[:8]:
            id_soc = _safe_get(soc, 'id_societe')
            nom = _safe_get(soc, 'nom_societe')
            if id_soc and nom:
                parties.append(f"  {id_soc}:{nom}")
    if biens:
        parties.append('')
        parties.append("Properties (id:address):")
        for bien in biens[:8]:
            id_bien = _safe_get(bien, 'id_bien')
            adresse = _safe_get(bien, 'adresse_complete') or _safe_get(bien, 'adresse')
            if id_bien and adresse:
                parties.append(f"  {id_bien}:{adresse}")

    parties.append('')
    parties.append("JSON only:")
    return '\n'.join(parties)

def construire_prompt_nanonets(
    societes: list | None = None,
    biens: list | None = None,
) -> str:
    """Documentation retirée de la version publique."""

    types_frequents = TYPES_LEGACY_FREQUENTS

    parties = [
        "Task: extract structured metadata from the French real estate "
        "document. Do NOT return markdown. Do NOT describe the layout.",
        "Return ONLY a valid JSON object matching this schema:",
        "",
        "{",
        '  "type_document": "<exact label from list below>",',
        '  "type_document_sous_type": "<optional free text>",',
        '  "date_document": "YYYY-MM-DD or null",',
        '  "montant_euros": <number or null>,',
        '  "numero_piece": "<string or null>",',
        '  "locataire_nom": "<string or null>",',
        '  "bailleur_nom": "<string or null>",',
        '  "id_societe_candidat": "<id from list or null>",',
        '  "adresse_bien": "<string or null>",',
        '  "id_bien_candidat": "<id from list or null>",',
        '  "score_confiance": <float 0.0 to 1.0>',
        "}",
        "",
        "Rules:",
        "- French dates JJ/MM/AAAA must be converted to ISO YYYY-MM-DD.",
        "- French amounts like '1 234,56 EUR' must become 1234.56.",
        "- If the document is a 'FACTURE' invoice with invoice number -> "
        "type_document='Facture travaux'.",
        "- If no type matches, use 'Autre' with score_confiance < 0.5.",
        "- If unsure about a field, use null (never fabricate).",
        "",
        "Valid document types (copy EXACTLY):",
    ]
    for t in types_frequents:
        parties.append(f"  - {t}")

    if societes is None:
        societes = _recuperer_societes_actives()
    if biens is None:
        biens = _recuperer_biens_actifs()

    if societes:
        parties.append('')
        parties.append("Known lessor companies (id : name):")
        for soc in societes[:_MAX_CONTEXT_SOCIETES]:
            id_soc = _safe_get(soc, 'id_societe')
            nom = _safe_get(soc, 'nom_societe')
            if id_soc and nom:
                parties.append(f"  - {id_soc} : {nom}")

    if biens:
        parties.append('')
        parties.append("Known properties (id : address):")
        for bien in biens[:_MAX_CONTEXT_BIENS]:
            id_bien = _safe_get(bien, 'id_bien')
            adresse = _safe_get(bien, 'adresse_complete') or _safe_get(bien, 'adresse')
            if id_bien and adresse:
                parties.append(f"  - {id_bien} : {adresse}")

    parties.append('')
    parties.append("Reply with the JSON object only. No markdown fences.")
    return '\n'.join(parties)

def construire_prompt_dots_ocr(
    societes: list | None = None,
    biens: list | None = None,
) -> str:
    """Documentation retirée de la version publique."""

    return construire_prompt_qwen_optimise(societes=societes, biens=biens)

SCHEMAS_CHAMPS_PAR_TYPE: dict[str, list[str]] = {

    'Contrat de bail': [
        'date_debut_bail', 'date_fin_bail', 'loyer_hc_euros',
        'locataire_nom', 'bailleur_nom', 'adresse_bien',
    ],
    'Avenant au bail': [
        'date_avenant', 'locataire_nom', 'bailleur_nom',
        'nature_modification',
    ],

    'Bail garage / parking': [
        'date_debut', 'date_fin', 'loyer', 'locataire_nom',
        'bailleur_nom', 'adresse_garage',
    ],
    'État des lieux entrée': [
        'date_edl', 'locataire_nom', 'adresse_bien', 'bailleur_nom',
    ],
    'État des lieux sortie': [
        'date_edl', 'locataire_nom', 'adresse_bien', 'bailleur_nom',
    ],
    'Solde de tout compte signé': [
        'date_stc', 'locataire_nom', 'montant_euros', 'adresse_bien',
    ],
    'Attestation assurance MRH': [
        'date_emission', 'date_expiration', 'locataire_nom',
        'numero_contrat', 'assureur_nom',
    ],
    'Justificatif de domicile': [
        'date_document', 'locataire_nom', 'adresse_bien',
    ],
    "Pièce d'identité": [
        'locataire_nom', 'date_naissance', 'date_validite',
    ],
    'Justificatifs revenus': [
        'date_document', 'locataire_nom', 'montant_euros',
    ],
    'Quittances de loyer': [
        'periode', 'montant_euros', 'locataire_nom', 'bailleur_nom',
        'adresse_bien',
    ],
    'Acte de cautionnement (garant)': [
        'date_document', 'garant_nom', 'locataire_nom', 'montant_loyer_euros',
    ],

    'DPE (Diagnostic de Performance Énergétique)': [
        'date_diagnostic', 'classe_energie', 'classe_ges', 'adresse_bien',
    ],
    'Diagnostic amiante (DTA — avant 1997)': [
        'date_diagnostic', 'adresse_bien', 'diagnostiqueur_nom',
    ],
    'Diagnostic plomb (CREP — avant 1949)': [
        'date_diagnostic', 'adresse_bien', 'presence_plomb',
    ],
    'Diagnostic électricité (installation > 15 ans)': [
        'date_diagnostic', 'adresse_bien', 'anomalies_constatees',
    ],
    'Diagnostic gaz (installation > 15 ans)': [
        'date_diagnostic', 'adresse_bien', 'anomalies_constatees',
    ],
    'État des risques et pollutions (ERP)': [
        'date_diagnostic', 'adresse_bien',
    ],
    'Mesurage loi Boutin (surface habitable)': [
        'date_mesurage', 'surface_habitable_m2', 'adresse_bien',
    ],
    'Diagnostic termites': [
        'date_diagnostic', 'adresse_bien', 'presence_termites',
    ],
    'Assurance PNO (Propriétaire Non Occupant)': [
        'date_emission', 'date_expiration', 'assureur_nom',
        'numero_contrat', 'adresse_bien', 'bailleur_nom',
    ],
    'Taxe foncière': [
        'annee_document', 'montant_euros', 'adresse_bien', 'bailleur_nom',
    ],
    'Titre de propriété': [
        'date_acte', 'adresse_bien', 'bailleur_nom', 'notaire_nom',
    ],
    'Règlement de copropriété': [
        'date_document', 'adresse_bien', 'syndic_nom',
    ],
    'Procès-verbal AG copropriété': [
        'date_ag', 'adresse_bien', 'syndic_nom',
    ],

    'Contrat de syndic': [
        'date_debut', 'date_fin', 'syndic_nom', 'adresse_bien',
    ],
    "PV d'AG": [
        'date_ag', 'adresse_bien', 'syndic_nom',
    ],
    'PV conseil syndical': [
        'date_reunion', 'adresse_bien', 'syndic_nom',
    ],
    'Budget previsionnel': [
        'annee_document', 'montant_euros', 'adresse_bien', 'syndic_nom',
    ],
    'Decompte annuel de charges': [
        'exercice_debut', 'exercice_fin', 'montant_euros', 'adresse_bien',
        'syndic_nom',
    ],
    'Reglement de copropriete': [
        'date_document', 'adresse_bien', 'syndic_nom',
    ],
    "Carnet d'entretien": [
        'date_document', 'adresse_bien', 'syndic_nom',
    ],
    'Contrat fournisseur': [
        'date_debut', 'date_fin', 'fournisseur_nom', 'montant_euros',
        'adresse_bien',
    ],
    'Document technique': [
        'date_document', 'adresse_bien', 'description',
    ],

    'Statuts signés (version en vigueur)': [
        'date_document', 'nom_societe', 'forme_juridique', 'capital_euros',
    ],
    'K-bis (extrait RCS)': [
        'date_emission', 'nom_societe', 'siren', 'rcs_ville',
    ],
    'Avis de situation SIRENE': [
        'date_emission', 'nom_societe', 'siren',
    ],
    "Attestation d'immatriculation": [
        'date_emission', 'nom_societe', 'siren',
    ],
    'PV Assemblée Générale Ordinaire (AGO)': [
        'date_ag', 'nom_societe', 'resolutions_principales',
    ],
    'PV Assemblée Générale Extraordinaire (AGE)': [
        'date_ag', 'nom_societe', 'nature_modification',
    ],
    'Rapport de gestion annuel': [
        'annee_document', 'nom_societe',
    ],
    'Comptes annuels approuvés': [
        'annee_document', 'nom_societe', 'resultat_exercice_euros',
    ],
    'Déclaration fiscale annuelle (2044/2031/2065)': [
        'annee_document', 'nom_societe', 'formulaire',
    ],
    'RIB professionnel': [
        'nom_societe', 'iban', 'bic', 'banque_nom',
    ],
    'Acte de cession de parts': [
        'date_acte', 'nom_societe', 'cedant_nom', 'cessionnaire_nom',
        'nb_parts', 'prix_euros',
    ],
    'Convention de compte bancaire': [
        'date_document', 'nom_societe', 'banque_nom', 'iban',
    ],
    'Assurance responsabilité civile professionnelle': [
        'date_emission', 'date_expiration', 'nom_societe', 'assureur_nom',
    ],

    'Facture travaux': [
        'date_facture', 'montant_total_euros', 'numero_facture',
        'artisan_nom', 'description_travaux',
    ],
    'Devis': [
        'date_devis', 'montant_total_euros', 'numero_devis',
        'artisan_nom', 'description_travaux',
    ],
    "Bon d'intervention": [
        'date_intervention', 'artisan_nom', 'description_travaux',
    ],
    'Garantie décennale': [
        'date_emission', 'date_expiration', 'artisan_nom',
        'assureur_nom', 'numero_contrat',
    ],
    'Attestation assurance artisan': [
        'date_emission', 'date_expiration', 'artisan_nom',
        'assureur_nom', 'numero_contrat',
    ],
    "Contrat d'entretien": [
        'date_debut', 'date_fin', 'artisan_nom', 'montant_euros',
        'description_prestation',
    ],

    'Autre': [
        'date_document', 'montant_euros', 'numero_piece', 'description',
    ],
}

SCHEMAS_EXTRACTION_PURE: dict[str, dict[str, Any]] = {

    'Contrat de bail': {
        'champs': [
            {'nom': 'date_debut', 'type_python': 'date',
             'desc': "Date de debut du bail (ISO YYYY-MM-DD)",
             'optionnel': False},
            {'nom': 'date_fin', 'type_python': 'date',
             'desc': "Date de fin (duree determinee)",
             'optionnel': True},
            {'nom': 'loyer_hc_eur', 'type_python': 'float',
             'desc': "Loyer hors charges en euros", 'optionnel': False},
            {'nom': 'charges_eur', 'type_python': 'float',
             'desc': "Charges forfaitaires ou provision", 'optionnel': True},
            {'nom': 'locataire_nom', 'type_python': 'str',
             'desc': "Nom complet du locataire principal",
             'optionnel': False},
            {'nom': 'bailleur_nom', 'type_python': 'str',
             'desc': "Nom de la societe bailleuse", 'optionnel': True},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du logement loue", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais les champs d'un contrat de bail francais. Dates ISO "
            "YYYY-MM-DD, montants en float euros. JSON uniquement, null si "
            "champ absent."
        ),
        'exemple': {
            'date_debut': '2025-03-01', 'date_fin': '2028-02-29',
            'loyer_hc_eur': 760.0, 'charges_eur': 45.0,
            'locataire_nom': 'MARTIN Claire',
            'bailleur_nom': 'SCI EXEMPLE',
            'adresse_bien': '5 rue des Essais, 99100 Villefictive',
        },
    },
    'Avenant au bail': {
        'champs': [
            {'nom': 'date_avenant', 'type_python': 'date',
             'desc': "Date de signature de l'avenant", 'optionnel': False},
            {'nom': 'locataire_nom', 'type_python': 'str',
             'desc': "Nom du locataire", 'optionnel': False},
            {'nom': 'bailleur_nom', 'type_python': 'str',
             'desc': "Nom du bailleur", 'optionnel': True},
            {'nom': 'nature_modification', 'type_python': 'str',
             'desc': "Objet de l'avenant (loyer, duree, etc.)",
             'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais les champs d'un avenant au bail. Dates ISO, JSON strict."
        ),
        'exemple': {
            'date_avenant': '2025-01-15',
            'locataire_nom': 'MARTIN Paul',
            'bailleur_nom': 'SCI DURAND',
            'nature_modification': "Revision annuelle de loyer IRL",
        },
    },
    'Bail garage / parking': {
        'champs': [
            {'nom': 'date_debut', 'type_python': 'date',
             'desc': "Date de debut", 'optionnel': False},
            {'nom': 'date_fin', 'type_python': 'date',
             'desc': "Date de fin", 'optionnel': True},
            {'nom': 'loyer_eur', 'type_python': 'float',
             'desc': "Loyer mensuel du garage en euros",
             'optionnel': False},
            {'nom': 'locataire_nom', 'type_python': 'str',
             'desc': "Nom du locataire", 'optionnel': False},
            {'nom': 'bailleur_nom', 'type_python': 'str',
             'desc': "Nom du bailleur", 'optionnel': True},
            {'nom': 'adresse_garage', 'type_python': 'str',
             'desc': "Adresse du garage ou parking", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais les champs d'un bail garage / parking. Dates ISO, JSON."
        ),
        'exemple': {
            'date_debut': '2025-03-01', 'date_fin': None,
            'loyer_eur': 65.0, 'locataire_nom': 'MARTIN Claire',
            'bailleur_nom': 'SCI EXEMPLE',
            'adresse_garage': 'Garage 5 rue des Essais, 99100 Villefictive',
        },
    },
    'État des lieux entrée': {
        'champs': [
            {'nom': 'date_edl', 'type_python': 'date',
             'desc': "Date de l'etat des lieux", 'optionnel': False},
            {'nom': 'locataire_nom', 'type_python': 'str',
             'desc': "Nom du locataire entrant", 'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du logement", 'optionnel': True},
            {'nom': 'bailleur_nom', 'type_python': 'str',
             'desc': "Nom du bailleur", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais la date, le locataire, l'adresse d'un etat des lieux "
            "d'entree. Date ISO, JSON strict."
        ),
        'exemple': {
            'date_edl': '2025-03-01',
            'locataire_nom': 'MARTIN Claire',
            'adresse_bien': '5 rue des Essais, 99100 Villefictive',
            'bailleur_nom': 'SCI EXEMPLE',
        },
    },
    'État des lieux sortie': {
        'champs': [
            {'nom': 'date_edl', 'type_python': 'date',
             'desc': "Date de l'etat des lieux", 'optionnel': False},
            {'nom': 'locataire_nom', 'type_python': 'str',
             'desc': "Nom du locataire sortant", 'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du logement", 'optionnel': True},
            {'nom': 'bailleur_nom', 'type_python': 'str',
             'desc': "Nom du bailleur", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais la date, le locataire, l'adresse d'un etat des lieux "
            "de sortie. Date ISO, JSON strict."
        ),
        'exemple': {
            'date_edl': '2028-02-29',
            'locataire_nom': 'MARTIN Claire',
            'adresse_bien': '5 rue des Essais, 99100 Villefictive',
            'bailleur_nom': 'SCI EXEMPLE',
        },
    },
    'Quittances de loyer': {
        'champs': [
            {'nom': 'periode', 'type_python': 'str',
             'desc': "Periode de la quittance (MM/YYYY ou T2/2025)",
             'optionnel': False},
            {'nom': 'montant_eur', 'type_python': 'float',
             'desc': "Montant total quittance (CC) en euros",
             'optionnel': False},
            {'nom': 'locataire_nom', 'type_python': 'str',
             'desc': "Nom du locataire", 'optionnel': False},
            {'nom': 'bailleur_nom', 'type_python': 'str',
             'desc': "Nom du bailleur", 'optionnel': True},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du logement", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais periode / montant / locataire d'une quittance de loyer. "
            "JSON strict, null si champ absent."
        ),
        'exemple': {
            'periode': '04/2026', 'montant_eur': 805.0,
            'locataire_nom': 'MARTIN Claire',
            'bailleur_nom': 'SCI EXEMPLE',
            'adresse_bien': '5 rue des Essais, 99100 Villefictive',
        },
    },
    'Attestation assurance MRH': {
        'champs': [
            {'nom': 'date_emission', 'type_python': 'date',
             'desc': "Date d'emission de l'attestation",
             'optionnel': False},
            {'nom': 'date_expiration', 'type_python': 'date',
             'desc': "Date d'expiration de la garantie",
             'optionnel': True},
            {'nom': 'locataire_nom', 'type_python': 'str',
             'desc': "Nom de l'assure (locataire)", 'optionnel': False},
            {'nom': 'numero_contrat', 'type_python': 'str',
             'desc': "Numero du contrat d'assurance", 'optionnel': True},
            {'nom': 'assureur_nom', 'type_python': 'str',
             'desc': "Compagnie d'assurance", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais dates / assure / numero / assureur d'une attestation MRH. "
            "Dates ISO, JSON strict."
        ),
        'exemple': {
            'date_emission': '2025-02-20', 'date_expiration': '2026-02-20',
            'locataire_nom': 'MARTIN Claire',
            'numero_contrat': 'MRH-0123456',
            'assureur_nom': 'ASSUREUR EXEMPLE',
        },
    },

    'DPE (Diagnostic de Performance Énergétique)': {
        'champs': [
            {'nom': 'date_diagnostic', 'type_python': 'date',
             'desc': "Date du diagnostic DPE", 'optionnel': False},
            {'nom': 'classe_energie', 'type_python': 'str',
             'desc': "Classe energetique (A a G)", 'optionnel': False},
            {'nom': 'classe_ges', 'type_python': 'str',
             'desc': "Classe GES (A a G)", 'optionnel': True},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du logement diagnostique",
             'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / classe energie / classe GES / adresse d'un DPE. "
            "Date ISO, JSON strict."
        ),
        'exemple': {
            'date_diagnostic': '2024-05-01',
            'classe_energie': 'D', 'classe_ges': 'E',
            'adresse_bien': '5 rue des Essais, 99100 Villefictive',
        },
    },
    'Assurance PNO (Propriétaire Non Occupant)': {
        'champs': [
            {'nom': 'date_emission', 'type_python': 'date',
             'desc': "Date d'emission", 'optionnel': False},
            {'nom': 'date_expiration', 'type_python': 'date',
             'desc': "Date d'expiration (echeance)",
             'optionnel': True},
            {'nom': 'assureur_nom', 'type_python': 'str',
             'desc': "Compagnie d'assurance", 'optionnel': True},
            {'nom': 'numero_contrat', 'type_python': 'str',
             'desc': "Numero du contrat", 'optionnel': True},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du bien assure", 'optionnel': True},
            {'nom': 'bailleur_nom', 'type_python': 'str',
             'desc': "Nom du bailleur / societe assuree",
             'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais dates / assureur / numero / bien d'une attestation "
            "d'assurance PNO. Dates ISO, JSON strict."
        ),
        'exemple': {
            'date_emission': '2024-01-01', 'date_expiration': '2024-12-31',
            'assureur_nom': 'AssurExemple', 'numero_contrat': 'PNO-98765',
            'adresse_bien': '7 allée des Tests, 99100 Villefictive',
            'bailleur_nom': 'SCI EXEMPLE',
        },
    },
    'Taxe foncière': {
        'champs': [
            {'nom': 'annee_document', 'type_python': 'int',
             'desc': "Annee d'imposition", 'optionnel': False},
            {'nom': 'montant_eur', 'type_python': 'float',
             'desc': "Montant TF total en euros", 'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du bien impose", 'optionnel': True},
            {'nom': 'bailleur_nom', 'type_python': 'str',
             'desc': "Nom du bailleur / redevable",
             'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais annee / montant / adresse / redevable d'un avis de "
            "taxe fonciere. JSON strict."
        ),
        'exemple': {
            'annee_document': 2024, 'montant_eur': 1234.0,
            'adresse_bien': '12 rue Résidences fictives, 99100 Villefictive',
            'bailleur_nom': 'SCI ABC',
        },
    },
    'Titre de propriété': {
        'champs': [
            {'nom': 'date_acte', 'type_python': 'date',
             'desc': "Date de l'acte notarie", 'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du bien objet de l'acte",
             'optionnel': False},
            {'nom': 'bailleur_nom', 'type_python': 'str',
             'desc': "Nom de l'acquereur", 'optionnel': True},
            {'nom': 'notaire_nom', 'type_python': 'str',
             'desc': "Nom du notaire", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / bien / acquereur / notaire d'un titre de "
            "propriete. Date ISO, JSON strict."
        ),
        'exemple': {
            'date_acte': '2018-07-01',
            'adresse_bien': '7 allée des Tests, 99100 Villefictive',
            'bailleur_nom': 'SCI EXEMPLE',
            'notaire_nom': 'Maitre DUPONT',
        },
    },
    'Procès-verbal AG copropriété': {
        'champs': [
            {'nom': 'date_ag', 'type_python': 'date',
             'desc': "Date de l'assemblee generale", 'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': True},
            {'nom': 'syndic_nom', 'type_python': 'str',
             'desc': "Nom du cabinet syndic (entite professionnelle signataire)",
             'optionnel': True},
        ],

        'prompt_specialise': (
            "Extrais date AG / adresse copro / syndic d'un PV AG copropriete. "
            "Le SYNDIC est l'entite professionnelle qui REDIGE le PV (cabinet "
            "immobilier signataire), pas le gestionnaire locatif. "
            "Si le texte du document n'est pas lisible, retourne null pour les "
            "champs concernes plutot que d'inventer un nom plausible. "
            "Date ISO YYYY-MM-DD, JSON uniquement."
        ),
        'exemple': {
            'date_ag': '2024-06-01',
            'adresse_bien': 'Residence <NOM_COPRO>, 99100 Villefictive',
            'syndic_nom': '<NOM_SYNDIC>',
        },
    },

    "PV d'AG": {
        'champs': [
            {'nom': 'date_ag', 'type_python': 'date',
             'desc': "Date de l'assemblee generale", 'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': True},
            {'nom': 'syndic_nom', 'type_python': 'str',
             'desc': "Nom du syndic signataire", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date AG / adresse copro / syndic d'un PV d'AG de "
            "copropriete. Date ISO YYYY-MM-DD, JSON uniquement."
        ),
        'exemple': {
            'date_ag': '2024-04-01',
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
            'syndic_nom': '<NOM_SYNDIC>',
        },
    },
    'PV conseil syndical': {
        'champs': [
            {'nom': 'date_reunion', 'type_python': 'date',
             'desc': "Date de reunion du conseil syndical",
             'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': True},
            {'nom': 'syndic_nom', 'type_python': 'str',
             'desc': "Nom du syndic", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date reunion / adresse copro / syndic d'un PV de conseil "
            "syndical. Date ISO, JSON uniquement."
        ),
        'exemple': {
            'date_reunion': '2024-03-01',
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
            'syndic_nom': '<NOM_SYNDIC>',
        },
    },
    'Budget previsionnel': {
        'champs': [
            {'nom': 'annee_document', 'type_python': 'int',
             'desc': "Annee du budget previsionnel", 'optionnel': False},
            {'nom': 'montant_budget_eur', 'type_python': 'float',
             'desc': "Montant total du budget en euros", 'optionnel': True},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': True},
            {'nom': 'syndic_nom', 'type_python': 'str',
             'desc': "Nom du syndic", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais annee / montant / adresse / syndic d'un budget "
            "previsionnel de copropriete. JSON uniquement."
        ),
        'exemple': {
            'annee_document': 2025, 'montant_budget_eur': None,
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
            'syndic_nom': '<NOM_SYNDIC>',
        },
    },
    'Decompte annuel de charges': {
        'champs': [
            {'nom': 'exercice_debut', 'type_python': 'date',
             'desc': "Debut de l'exercice", 'optionnel': False},
            {'nom': 'exercice_fin', 'type_python': 'date',
             'desc': "Fin de l'exercice", 'optionnel': False},
            {'nom': 'montant_total_charges_eur', 'type_python': 'float',
             'desc': "Total des charges en euros", 'optionnel': True},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': True},
            {'nom': 'syndic_nom', 'type_python': 'str',
             'desc': "Nom du syndic", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais exercice / total charges / adresse / syndic d'un "
            "decompte annuel de charges copropriete. Dates ISO, JSON."
        ),
        'exemple': {
            'exercice_debut': '2024-01-01',
            'exercice_fin': '2024-12-31',
            'montant_total_charges_eur': None,
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
            'syndic_nom': '<NOM_SYNDIC>',
        },
    },
    'Reglement de copropriete': {
        'champs': [
            {'nom': 'date_document', 'type_python': 'date',
             'desc': "Date du reglement ou modificatif", 'optionnel': True},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': False},
            {'nom': 'notaire_nom', 'type_python': 'str',
             'desc': "Nom du notaire si present", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais adresse copro / date / notaire d'un reglement de "
            "copropriete. Date ISO, JSON uniquement."
        ),
        'exemple': {
            'date_document': None,
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
            'notaire_nom': None,
        },
    },
    "Carnet d'entretien": {
        'champs': [
            {'nom': 'date_document', 'type_python': 'date',
             'desc': "Date du carnet ou de sa mise a jour",
             'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': True},
            {'nom': 'syndic_nom', 'type_python': 'str',
             'desc': "Nom du syndic", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / adresse / syndic d'un carnet d'entretien de "
            "copropriete. Date ISO, JSON uniquement."
        ),
        'exemple': {
            'date_document': '2026-01-01',
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
            'syndic_nom': '<NOM_SYNDIC>',
        },
    },
    'Contrat fournisseur': {
        'champs': [
            {'nom': 'date_debut', 'type_python': 'date',
             'desc': "Date de debut du contrat", 'optionnel': True},
            {'nom': 'date_fin', 'type_python': 'date',
             'desc': "Date de fin ou echeance", 'optionnel': True},
            {'nom': 'fournisseur_nom', 'type_python': 'str',
             'desc': "Nom du fournisseur", 'optionnel': False},
            {'nom': 'montant_eur', 'type_python': 'float',
             'desc': "Montant annuel ou principal en euros",
             'optionnel': True},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais fournisseur / dates / montant / adresse d'un contrat "
            "fournisseur de copropriete. JSON uniquement."
        ),
        'exemple': {
            'date_debut': '2021-01-01', 'date_fin': None,
            'fournisseur_nom': '<NOM_FOURNISSEUR>',
            'montant_eur': None,
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
        },
    },
    'Document technique': {
        'champs': [
            {'nom': 'date_document', 'type_python': 'date',
             'desc': "Date du document si identifiable", 'optionnel': True},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du bien concerne", 'optionnel': True},
            {'nom': 'description', 'type_python': 'str',
             'desc': "Nature du document technique", 'optionnel': False},
        ],
        'prompt_specialise': (
            "Extrais date / adresse / description d'un document technique "
            "(plan, rapport ou annexe). JSON uniquement."
        ),
        'exemple': {
            'date_document': None,
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
            'description': 'Plan RDC',
        },
    },
    'Diagnostic plomb (CREP — avant 1949)': {
        'champs': [
            {'nom': 'date_diagnostic', 'type_python': 'date',
             'desc': "Date du diagnostic", 'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du bien diagnostique", 'optionnel': True},
            {'nom': 'presence_plomb', 'type_python': 'str',
             'desc': "Presence ou absence de plomb", 'optionnel': True},
            {'nom': 'diagnostiqueur_nom', 'type_python': 'str',
             'desc': "Nom du diagnostiqueur", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / adresse / presence plomb / diagnostiqueur d'un "
            "CREP. Date ISO, JSON uniquement."
        ),
        'exemple': {
            'date_diagnostic': '2008-06-01',
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
            'presence_plomb': None,
            'diagnostiqueur_nom': None,
        },
    },
    'Diagnostic termites': {
        'champs': [
            {'nom': 'date_diagnostic', 'type_python': 'date',
             'desc': "Date du diagnostic", 'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du bien diagnostique", 'optionnel': True},
            {'nom': 'presence_termites', 'type_python': 'str',
             'desc': "Presence ou absence de termites", 'optionnel': True},
            {'nom': 'diagnostiqueur_nom', 'type_python': 'str',
             'desc': "Nom du diagnostiqueur", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / adresse / presence termites / diagnostiqueur d'un "
            "diagnostic termites. Date ISO, JSON uniquement."
        ),
        'exemple': {
            'date_diagnostic': '2024-01-01',
            'adresse_bien': '3 impasse des Modèles, 99100 Villefictive',
            'presence_termites': None,
            'diagnostiqueur_nom': None,
        },
    },

    'K-bis (extrait RCS)': {
        'champs': [
            {'nom': 'date_emission', 'type_python': 'date',
             'desc': "Date d'emission du K-bis", 'optionnel': False},
            {'nom': 'nom_societe', 'type_python': 'str',
             'desc': "Denomination sociale", 'optionnel': False},
            {'nom': 'siren', 'type_python': 'str',
             'desc': "Numero SIREN (9 chiffres)", 'optionnel': False},
            {'nom': 'rcs_ville', 'type_python': 'str',
             'desc': "Ville du greffe RCS", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / denomination / SIREN / ville RCS d'un K-bis. "
            "Date ISO, SIREN en chaine, JSON."
        ),
        'exemple': {
            'date_emission': '2025-04-14',
            'nom_societe': 'SCI TAMARINS',
            'siren': '123456789', 'rcs_ville': 'VALMOUTIER',
        },
    },
    'Statuts signés (version en vigueur)': {
        'champs': [
            {'nom': 'date_document', 'type_python': 'date',
             'desc': "Date de signature des statuts",
             'optionnel': False},
            {'nom': 'nom_societe', 'type_python': 'str',
             'desc': "Denomination sociale", 'optionnel': False},
            {'nom': 'forme_juridique', 'type_python': 'str',
             'desc': "Forme juridique (SCI, SARL, etc.)",
             'optionnel': True},
            {'nom': 'capital_euros', 'type_python': 'float',
             'desc': "Capital social en euros", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / denomination / forme / capital de statuts "
            "sociaux. Date ISO, JSON."
        ),
        'exemple': {
            'date_document': '2019-06-03',
            'nom_societe': 'SCI TAMARINS',
            'forme_juridique': 'SCI', 'capital_euros': 1000.0,
        },
    },
    'RIB professionnel': {
        'champs': [
            {'nom': 'nom_societe', 'type_python': 'str',
             'desc': "Nom du titulaire du compte", 'optionnel': False},
            {'nom': 'iban', 'type_python': 'str',
             'desc': "IBAN", 'optionnel': False},
            {'nom': 'bic', 'type_python': 'str',
             'desc': "BIC / SWIFT", 'optionnel': True},
            {'nom': 'banque_nom', 'type_python': 'str',
             'desc': "Nom de la banque", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais nom / IBAN / BIC / banque d'un RIB. "
            "JSON strict."
        ),
        'exemple': {
            'nom_societe': 'SCI TAMARINS',
            'iban': 'FR76 1234 5678 9012 3456 7890 123',
            'bic': 'FICTFRPPXXX', 'banque_nom': 'Banque Témoin',
        },
    },

    'Facture travaux': {
        'champs': [
            {'nom': 'date_facture', 'type_python': 'date',
             'desc': "Date d'emission de la facture",
             'optionnel': False},
            {'nom': 'montant_total_eur', 'type_python': 'float',
             'desc': "Montant TTC total en euros", 'optionnel': False},
            {'nom': 'numero_facture', 'type_python': 'str',
             'desc': "Numero de facture", 'optionnel': True},
            {'nom': 'artisan_nom', 'type_python': 'str',
             'desc': "Raison sociale de l'artisan", 'optionnel': False},
            {'nom': 'description_travaux', 'type_python': 'str',
             'desc': "Description des travaux", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / montant TTC / numero / artisan / description "
            "d'une facture travaux. Date ISO, JSON."
        ),
        'exemple': {
            'date_facture': '2021-06-14',
            'montant_total_eur': 1640.0,
            'numero_facture': 'FA-2021-017',
            'artisan_nom': 'EXEMPLE Plomberie',
            'description_travaux': 'Remplacement chaudiere gaz',
        },
    },
    'Devis': {
        'champs': [
            {'nom': 'date_devis', 'type_python': 'date',
             'desc': "Date d'emission du devis", 'optionnel': False},
            {'nom': 'montant_total_eur', 'type_python': 'float',
             'desc': "Montant TTC total en euros", 'optionnel': False},
            {'nom': 'numero_devis', 'type_python': 'str',
             'desc': "Numero de devis", 'optionnel': True},
            {'nom': 'artisan_nom', 'type_python': 'str',
             'desc': "Raison sociale de l'artisan", 'optionnel': False},
            {'nom': 'description_travaux', 'type_python': 'str',
             'desc': "Description des prestations proposees",
             'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / montant TTC / numero / artisan / description "
            "d'un devis travaux. Date ISO, JSON."
        ),
        'exemple': {
            'date_devis': '2024-02-01',
            'montant_total_eur': 2350.0, 'numero_devis': 'DV-2024-031',
            'artisan_nom': 'EXEMPLE Peinture',
            'description_travaux': 'Peinture sejour',
        },
    },

    'Décompte de charges définitif': {
        'champs': [
            {'nom': 'annee_document', 'type_python': 'int',
             'desc': "Annee de regularisation", 'optionnel': False},
            {'nom': 'montant_eur', 'type_python': 'float',
             'desc': "Montant total regularise en euros",
             'optionnel': False},
            {'nom': 'adresse_bien', 'type_python': 'str',
             'desc': "Adresse du bien / de la copropriete",
             'optionnel': True},
            {'nom': 'syndic_nom', 'type_python': 'str',
             'desc': "Nom du syndic emetteur", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais annee / montant total / adresse / syndic d'un "
            "decompte de charges definitif. JSON strict."
        ),
        'exemple': {
            'annee_document': 2024, 'montant_eur': 398.4,
            'adresse_bien': 'Residence Exemple, 99100 Villefictive',
            'syndic_nom': 'Cabinet SYNDICEX',
        },
    },

    'Appel de fonds copropriété': {
        'champs': [
            {'nom': 'date_emission', 'type_python': 'date',
             'desc': "Date d'emission de l'appel (ISO YYYY-MM-DD)",
             'optionnel': False},
            {'nom': 'periode_debut', 'type_python': 'date',
             'desc': "Debut de la periode appelee (ISO YYYY-MM-DD)",
             'optionnel': False},
            {'nom': 'periode_fin', 'type_python': 'date',
             'desc': "Fin de la periode appelee (ISO YYYY-MM-DD)",
             'optionnel': False},
            {'nom': 'montant_total_eur', 'type_python': 'float',
             'desc': "Montant total appele en euros", 'optionnel': False},
            {'nom': 'emetteur_nom', 'type_python': 'str',
             'desc': "Nom du syndic ou gestionnaire emetteur",
             'optionnel': False},
            {'nom': 'numero_lot', 'type_python': 'str',
             'desc': "Numero de lot du coproprietaire", 'optionnel': True},
            {'nom': 'bien_adresse', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': True},
            {'nom': 'type_appel', 'type_python': 'str',
             'desc': "Type : provision, travaux, regularisation ou autre",
             'optionnel': True},
            {'nom': 'proprietaire_nom', 'type_python': 'str',
             'desc': "Nom du coproprietaire destinataire",
             'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / periode / montant / emetteur d'un appel de fonds "
            "copropriete. Le SYNDIC est l'emetteur (pas le coproprietaire). "
            "Dates ISO YYYY-MM-DD, montant en float euros, JSON uniquement."
        ),
        'exemple': {
            'date_emission': '2026-03-10',
            'periode_debut': '2026-04-01',
            'periode_fin': '2026-06-30',
            'montant_total_eur': 412.50,
            'emetteur_nom': '<NOM_SYNDIC>',
            'numero_lot': None,
            'bien_adresse': None,
            'type_appel': 'provision',
            'proprietaire_nom': None,
        },
    },

    'Attestation fiscale copropriété': {
        'champs': [
            {'nom': 'annee_fiscale', 'type_python': 'int',
             'desc': "Annee couverte par l'attestation (ex : 2024)",
             'optionnel': False},
            {'nom': 'montant_total_charges_eur', 'type_python': 'float',
             'desc': "Montant total des charges de l'exercice en euros",
             'optionnel': False},
            {'nom': 'emetteur_nom', 'type_python': 'str',
             'desc': "Nom du syndic emetteur de l'attestation",
             'optionnel': False},
            {'nom': 'montant_recuperable_eur', 'type_python': 'float',
             'desc': "Part recuperable sur le locataire en euros",
             'optionnel': True},
            {'nom': 'montant_non_recuperable_eur', 'type_python': 'float',
             'desc': "Part non recuperable en euros", 'optionnel': True},
            {'nom': 'numero_lot', 'type_python': 'str',
             'desc': "Numero de lot", 'optionnel': True},
            {'nom': 'bien_adresse', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais annee fiscale / montant charges / emetteur d'une "
            "attestation fiscale copropriete. "
            "Si plusieurs montants, retourne le total global (pas par lot). "
            "Annee en entier, montant en float euros, JSON uniquement."
        ),
        'exemple': {
            'annee_fiscale': 2024,
            'montant_total_charges_eur': 251.80,
            'emetteur_nom': '<NOM_SYNDIC>',
            'montant_recuperable_eur': None,
            'montant_non_recuperable_eur': None,
            'numero_lot': None,
            'bien_adresse': None,
        },
    },

    'Compte rendu de gestion': {
        'champs': [
            {'nom': 'periode_debut', 'type_python': 'date',
             'desc': "Debut de la periode du compte rendu (ISO YYYY-MM-DD)",
             'optionnel': False},
            {'nom': 'periode_fin', 'type_python': 'date',
             'desc': "Fin de la periode du compte rendu (ISO YYYY-MM-DD)",
             'optionnel': False},
            {'nom': 'montant_loyer_brut_eur', 'type_python': 'float',
             'desc': "Total loyers bruts encaisses en euros",
             'optionnel': False},
            {'nom': 'montant_honoraires_eur', 'type_python': 'float',
             'desc': "Honoraires du gestionnaire en euros",
             'optionnel': False},
            {'nom': 'montant_net_verse_eur', 'type_python': 'float',
             'desc': "Montant net verse au proprietaire en euros",
             'optionnel': False},
            {'nom': 'gestionnaire_nom', 'type_python': 'str',
             'desc': "Nom du cabinet gestionnaire locatif",
             'optionnel': False},
            {'nom': 'bien_adresse', 'type_python': 'str',
             'desc': "Adresse du bien gere", 'optionnel': True},
            {'nom': 'locataire_nom', 'type_python': 'str',
             'desc': "Nom du locataire (anonymise dans les rapports)",
             'optionnel': True},
            {'nom': 'autres_retenues_eur', 'type_python': 'float',
             'desc': "Autres retenues (assurance, frais divers) en euros",
             'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais periode / loyers / honoraires / net verse / gestionnaire "
            "d'un compte rendu de gestion locative. "
            "Le GESTIONNAIRE est le cabinet qui gere le bien (different du "
            "syndic de copropriete). Dates ISO YYYY-MM-DD, montants float "
            "euros, JSON uniquement."
        ),
        'exemple': {
            'periode_debut': '2026-01-01',
            'periode_fin': '2026-03-31',
            'montant_loyer_brut_eur': 1500.00,
            'montant_honoraires_eur': 90.00,
            'montant_net_verse_eur': 1410.00,
            'gestionnaire_nom': '<NOM_GESTIONNAIRE>',
            'bien_adresse': None,
            'locataire_nom': None,
            'autres_retenues_eur': None,
        },
    },

    'État comptable copropriété': {
        'champs': [
            {'nom': 'exercice_debut', 'type_python': 'date',
             'desc': "Debut de l'exercice comptable (ISO YYYY-MM-DD)",
             'optionnel': False},
            {'nom': 'exercice_fin', 'type_python': 'date',
             'desc': "Fin de l'exercice comptable (ISO YYYY-MM-DD)",
             'optionnel': False},
            {'nom': 'montant_total_charges_exercice_eur', 'type_python': 'float',
             'desc': "Total des charges de l'exercice en euros",
             'optionnel': False},
            {'nom': 'syndic_nom', 'type_python': 'str',
             'desc': "Nom du syndic de la copropriete", 'optionnel': False},
            {'nom': 'solde_coproprietaire_eur', 'type_python': 'float',
             'desc': "Solde du coproprietaire (peut etre negatif) en euros",
             'optionnel': True},
            {'nom': 'numero_lot', 'type_python': 'str',
             'desc': "Numero de lot du coproprietaire", 'optionnel': True},
            {'nom': 'tantiemes', 'type_python': 'int',
             'desc': "Quote-part en milliemes", 'optionnel': True},
        ],

        'prompt_specialise': (
            "Extrais exercice comptable / total charges / syndic d'un etat "
            "comptable copropriete (balance, etat des depenses, annexe). "
            "IMPORTANT : les dates a extraire sont celles de l'EXERCICE "
            "COMPTABLE (ex : 2024-01-01 / 2024-12-31), pas la date d'edition "
            "du document. "
            "Le SYNDIC est l'entite signataire, pas le gestionnaire locatif. "
            "Montants float euros, JSON uniquement."
        ),
        'exemple': {
            'exercice_debut': '2024-01-01',
            'exercice_fin': '2024-12-31',
            'montant_total_charges_exercice_eur': 8000.00,
            'syndic_nom': '<NOM_SYNDIC>',
            'solde_coproprietaire_eur': None,
            'numero_lot': None,
            'tantiemes': None,
        },
    },

    'Fiche synthétique copropriété': {
        'champs': [
            {'nom': 'annee_reference', 'type_python': 'int',
             'desc': "Annee de reference de la fiche (ex : 2022)",
             'optionnel': False},
            {'nom': 'bien_adresse', 'type_python': 'str',
             'desc': "Adresse de la copropriete", 'optionnel': False},
            {'nom': 'proprietaire_nom', 'type_python': 'str',
             'desc': "Nom du coproprietaire concerne", 'optionnel': False},
            {'nom': 'montant_charges_annuelles_eur', 'type_python': 'float',
             'desc': "Total charges annuelles en euros", 'optionnel': True},
            {'nom': 'montant_loyer_annuel_eur', 'type_python': 'float',
             'desc': "Total loyers annuels en euros", 'optionnel': True},
            {'nom': 'numero_lot', 'type_python': 'str',
             'desc': "Numero de lot", 'optionnel': True},
            {'nom': 'tantiemes', 'type_python': 'int',
             'desc': "Quote-part en milliemes", 'optionnel': True},
            {'nom': 'surface_m2', 'type_python': 'float',
             'desc': "Surface du lot en m2", 'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais annee de reference / adresse copropriete / proprietaire "
            "d'une fiche synthetique copropriete. "
            "L'annee est celle inscrite sur la fiche (annee de l'exercice). "
            "Annee en entier, montants float euros, JSON uniquement."
        ),
        'exemple': {
            'annee_reference': 2022,
            'bien_adresse': '<ADRESSE_COPROPRIETE>',
            'proprietaire_nom': '<NOM_PROPRIETAIRE>',
            'montant_charges_annuelles_eur': None,
            'montant_loyer_annuel_eur': None,
            'numero_lot': None,
            'tantiemes': None,
            'surface_m2': None,
        },
    },

    'Autre': {
        'champs': [
            {'nom': 'date_document', 'type_python': 'date',
             'desc': "Date du document si identifiable",
             'optionnel': True},
            {'nom': 'montant_euros', 'type_python': 'float',
             'desc': "Montant principal si present", 'optionnel': True},
            {'nom': 'numero_piece', 'type_python': 'str',
             'desc': "Numero de reference", 'optionnel': True},
            {'nom': 'description', 'type_python': 'str',
             'desc': "Description courte du document",
             'optionnel': True},
        ],
        'prompt_specialise': (
            "Extrais date / montant / numero / description d'un document "
            "non classe. JSON strict, null si champ absent."
        ),
        'exemple': {
            'date_document': '2024-06-01', 'montant_euros': None,
            'numero_piece': None, 'description': 'Courrier divers',
        },
    },
}

TYPES_LEGACY_FREQUENTS: list[str] = [
    t for t in SCHEMAS_EXTRACTION_PURE.keys() if t != 'Autre'
]

_PLAFOND_PROMPT_CIBLE_CHARS = 1500

_PLAFOND_PROMPT_EXTRACTION_PURE_CHARS = 500

TIMEOUT_EXTRACTION_PURE_DEFAUT = 20

_MAX_TYPES_DANS_PROMPT = 15

def construire_prompt_cible(
    famille: str,
    types_attendus: list[str],
    societes: list | None = None,
    biens: list | None = None,
) -> str:
    """Documentation retirée de la version publique."""
    if not types_attendus:

        types_attendus = ['Autre']

    if len(types_attendus) > _MAX_TYPES_DANS_PROMPT:
        sans_autre = [t for t in types_attendus if t != 'Autre']
        tronques = sans_autre[:_MAX_TYPES_DANS_PROMPT - 1]
        if 'Autre' in types_attendus:
            tronques.append('Autre')
        types_attendus = tronques

    libelle_famille = str(famille or 'inconnue').strip() or 'inconnue'

    champs_noyau = {
        'type_document', 'type_document_sous_type',
        'date_document', 'montant_euros', 'numero_piece',
        'locataire_nom', 'bailleur_nom', 'id_societe_candidat',
        'adresse_bien', 'id_bien_candidat', 'score_confiance',
    }

    champs_extras: list[str] = []
    vus: set[str] = set(champs_noyau)
    for t in types_attendus:
        for champ in SCHEMAS_CHAMPS_PAR_TYPE.get(t, []):
            if champ not in vus:
                vus.add(champ)
                champs_extras.append(champ)

    champs_extras = champs_extras[:8]

    schema_lignes = [
        "{",
        '  "type_document": "<type ci-dessous ou Autre>",',
        '  "type_document_sous_type": "",',
        '  "date_document": null, "montant_euros": null, "numero_piece": null,',
        '  "locataire_nom": null, "bailleur_nom": null, "adresse_bien": null,',
        '  "id_societe_candidat": null, "id_bien_candidat": null,',
        '  "score_confiance": 0.0,',
    ]
    if champs_extras:

        extras_str = ", ".join(f'"{c}": null' for c in champs_extras)
        schema_lignes.append(f"  {extras_str}")
    schema_lignes.append("}")

    parties: list[str] = [
        f"Ce document provient de la fiche {libelle_famille}. "
        "Confirme le type parmi la liste et extrais les champs.",
        "",
        "JSON uniquement, schema :",
    ] + schema_lignes + [
        "",
        "Types attendus (valeur EXACTE) :",
    ]
    for t in types_attendus:
        parties.append(f"  - {t}")
    parties.append("")
    parties.append(
        "Regles : dates JJ/MM/AAAA -> YYYY-MM-DD ; 1 234,56 -> 1234.56 ; "
        "si rien ne colle -> 'Autre' + confiance < 0.5 ; doute -> null."
    )

    if societes is None:
        societes = _recuperer_societes_actives()
    if biens is None:
        biens = _recuperer_biens_actifs()

    prompt_noyau = '\n'.join(parties)
    budget_restant = _PLAFOND_PROMPT_CIBLE_CHARS - len(prompt_noyau)

    if budget_restant <= 50:
        return prompt_noyau

    contexte_lignes: list[str] = []
    if societes:
        contexte_lignes.append('')
        contexte_lignes.append("Societes connues (id : nom) :")
        for soc in societes[:_MAX_CONTEXT_SOCIETES]:
            id_soc = _safe_get(soc, 'id_societe')
            nom = _safe_get(soc, 'nom_societe')
            if id_soc and nom:
                contexte_lignes.append(f"  - {id_soc} : {nom}")
    if biens:
        contexte_lignes.append('')
        contexte_lignes.append("Biens connus (id : adresse) :")
        for bien in biens[:_MAX_CONTEXT_BIENS]:
            id_bien = _safe_get(bien, 'id_bien')
            adresse = _safe_get(bien, 'adresse_complete') or _safe_get(bien, 'adresse')
            if id_bien and adresse:
                contexte_lignes.append(f"  - {id_bien} : {adresse}")

    finale = "Reponds uniquement par le JSON."
    budget_cible = _PLAFOND_PROMPT_CIBLE_CHARS - len(finale) - 2

    accumule = prompt_noyau
    for ligne in contexte_lignes:
        if len(accumule) + 1 + len(ligne) > budget_cible:
            break
        accumule = accumule + '\n' + ligne

    accumule = accumule + '\n' + finale
    return accumule

def _schema_extraction_pure(
    type_document_selectionne: str | None,
) -> tuple[str, dict[str, Any]]:
    """Documentation retirée de la version publique."""
    if not type_document_selectionne:
        return ('Autre', SCHEMAS_EXTRACTION_PURE['Autre'])
    brut = str(type_document_selectionne).strip()

    if brut in SCHEMAS_EXTRACTION_PURE:
        return (brut, SCHEMAS_EXTRACTION_PURE[brut])

    canonique = _canoniser_type_retourne(brut)
    if canonique in SCHEMAS_EXTRACTION_PURE:
        return (canonique, SCHEMAS_EXTRACTION_PURE[canonique])

    return ('Autre', SCHEMAS_EXTRACTION_PURE['Autre'])

def construire_prompt_extraction_pure(
    type_document: str,
    champs: list[dict[str, Any]],
    prompt_specialise: str,
    exemple: dict[str, Any] | None = None,
) -> str:
    """Documentation retirée de la version publique."""
    type_propre = str(type_document or 'Document').strip() or 'Document'
    consigne = (prompt_specialise or '').strip()

    lignes_champs: list[str] = []
    for c in champs or []:
        nom = str(c.get('nom') or '').strip()
        if not nom:
            continue
        tp = str(c.get('type_python') or 'str').strip()
        obligatoire = not bool(c.get('optionnel'))
        marqueur = '*' if obligatoire else ''
        lignes_champs.append(f"{nom}({tp}){marqueur}")

    parties_completes: list[str] = [
        f"Document type='{type_propre}'. Extrais champs JSON.",
    ]
    if consigne:
        parties_completes.append(consigne)
    parties_completes.append("Champs (* = obligatoire) : " + ', '.join(lignes_champs))
    if exemple:
        try:

            parties_completes.append(
                "Exemple : " + json.dumps(exemple, ensure_ascii=False, separators=(',', ':'))
            )
        except (TypeError, ValueError):
            pass
    parties_completes.append("Repond JSON uniquement, null si champ absent.")

    candidat = '\n'.join(parties_completes)
    if len(candidat) < _PLAFOND_PROMPT_EXTRACTION_PURE_CHARS:
        return candidat

    parties_sans_exemple = [
        p for p in parties_completes
        if not p.startswith('Exemple : ')
    ]
    candidat2 = '\n'.join(parties_sans_exemple)
    if len(candidat2) < _PLAFOND_PROMPT_EXTRACTION_PURE_CHARS:
        return candidat2

    parties_minimales = [
        f"Document type='{type_propre}'. Extrais champs JSON.",
        "Champs (* = obligatoire) : " + ', '.join(lignes_champs),
        "JSON uniquement, null si absent.",
    ]
    return '\n'.join(parties_minimales)

def _appel_ollama_borne(
    *,
    base_url: str,
    modele: str,
    prompt_systeme: str,
    texte_natif: str,
    images_b64: list[str],
    timeout: float,
) -> str:
    """Documentation retirée de la version publique."""
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    future = executor.submit(
        _appel_ollama,
        base_url,
        modele,
        prompt_systeme,
        texte_natif,
        images_b64,
        timeout,
    )
    try:
        return future.result(timeout=max(0.1, float(timeout)))
    except concurrent.futures.TimeoutError as exc:
        future.cancel()
        raise TimeoutError(
            f"Delai extraction pure depasse ({timeout:.1f}s)"
        ) from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

def _valider_extraction_pure(
    donnees: dict[str, Any],
    schema: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Documentation retirée de la version publique."""
    champs = schema.get('champs') or []
    obligatoires = [c for c in champs if not c.get('optionnel')]

    details = {
        'champs_obligatoires_total': len(obligatoires),
        'champs_obligatoires_presents': 0,
        'champs_mal_types': [],
        'champs_manquants': [],
    }

    if not isinstance(donnees, dict) or not donnees:
        return ('rate_contenu', details)

    for c in obligatoires:
        nom = c.get('nom')
        type_py = (c.get('type_python') or 'str').lower()
        val = donnees.get(nom) if isinstance(donnees, dict) else None
        if val is None or (isinstance(val, str) and not val.strip()):
            details['champs_manquants'].append(nom)
            continue

        type_ok = False
        if type_py == 'date':
            if isinstance(val, str) and re.match(r'^\d{4}-\d{2}-\d{2}$', val.strip()):
                type_ok = True
        elif type_py == 'int':
            if isinstance(val, int) and not isinstance(val, bool):
                type_ok = True
            else:
                try:
                    int(str(val))
                    type_ok = True
                except (TypeError, ValueError):
                    type_ok = False
        elif type_py == 'float':
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                type_ok = True
            else:
                try:
                    float(str(val).replace(',', '.'))
                    type_ok = True
                except (TypeError, ValueError):
                    type_ok = False
        else:
            type_ok = isinstance(val, str) and bool(val.strip())

        if type_ok:
            details['champs_obligatoires_presents'] += 1
        else:
            details['champs_mal_types'].append(nom)

    if details['champs_obligatoires_presents'] == details['champs_obligatoires_total'] \
            and not details['champs_mal_types']:
        return ('correct', details)
    if details['champs_obligatoires_presents'] == 0:
        return ('rate_contenu', details)
    return ('partiel', details)

def detecter_pdf_natif_ou_scan(chemin_pdf: str) -> str:
    """Documentation retirée de la version publique."""
    import pdfplumber
    try:
        with pdfplumber.open(chemin_pdf) as pdf:
            total_text = ''
            for page in pdf.pages[:3]:
                t = page.extract_text() or ''
                total_text += t
                if len(total_text) >= 50:
                    return 'natif'
        return 'scan'
    except Exception:  # noqa: BLE001

        return 'scan'

def _extraire_texte_pdf_natif_rapide(chemin_pdf: str) -> tuple[str, int]:
    """Documentation retirée de la version publique."""
    import pdfplumber

    morceaux: list[str] = []
    nb_pages = 0
    with pdfplumber.open(chemin_pdf) as pdf:
        nb_pages = len(pdf.pages)
        for page in pdf.pages[:10]:
            texte_page = page.extract_text() or ''
            if texte_page.strip():
                morceaux.append(texte_page)
    return ('\n\n'.join(morceaux).strip(), nb_pages)

def analyser_document_extraction_pure(
    chemin_fichier: str,
    type_document_selectionne: str,
    modele: str | None = None,
    timeout: float = TIMEOUT_EXTRACTION_PURE_DEFAUT,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    t_debut = time.time()

    type_resolu, schema = _schema_extraction_pure(type_document_selectionne)

    if _detecter_ollama is None or _appel_ollama is None \
            or _selectionner_modele_ollama is None \
            or _pdf_vers_donnees_multimodales is None:
        return _resultat_extraction_pure_erreur(
            "Module services.gemma_client indisponible.",
            t_debut, type_document_selectionne, type_resolu, timeout,
            timeout_depasse=False,
        )

    if not chemin_fichier or not os.path.isfile(chemin_fichier):
        return _resultat_extraction_pure_erreur(
            MESSAGE_FICHIER_INTROUVABLE,
            t_debut, type_document_selectionne, type_resolu, timeout,
            timeout_depasse=False,
        )

    if modele is None:
        modeles = _detecter_ollama()
        if not modeles:
            return _resultat_extraction_pure_erreur(
                "Ollama n'est pas joignable sur 127.0.0.1:11434.",
                t_debut, type_document_selectionne, type_resolu, timeout,
                timeout_depasse=False,
            )
        selectionne = (
            lire_modele_selectionne() if lire_modele_selectionne else 'auto'
        )
        modele_utilise = _selectionner_modele_ollama(
            modeles, selectionne=selectionne,
        )
        if modele_utilise is None:
            return _resultat_extraction_pure_erreur(
                "Aucun modele local utilisable pour l'extraction pure.",
                t_debut, type_document_selectionne, type_resolu, timeout,
                timeout_depasse=False,
            )
    else:
        modele_utilise = modele

    famille_import = _famille_modele_import(modele_utilise)

    image_scale_modele = _resoudre_image_scale(
        famille_import, type_resolu=type_resolu,
    )
    try:
        if Path(chemin_fichier).suffix.lower() == '.pdf' \
                and detecter_pdf_natif_ou_scan(chemin_fichier) == 'natif':
            texte_natif, nb_pages = _extraire_texte_pdf_natif_rapide(
                chemin_fichier,
            )
            images_b64 = []
        else:
            images_b64, texte_natif, nb_pages = _preparer_donnees_multimodales(
                chemin_fichier,
                image_scale=image_scale_modele,
            )
    except Exception:  # noqa: BLE001
        logging.warning("Extraction pure : preparation du fichier impossible", exc_info=True)
        return _resultat_extraction_pure_erreur(
            MESSAGE_PREPARATION_IMPOSSIBLE,
            t_debut, type_document_selectionne, type_resolu, timeout,
            timeout_depasse=False, runtime='ollama', modele=modele_utilise,
        )

    if not images_b64 and not texte_natif:
        return _resultat_extraction_pure_erreur(
            "Fichier vide ou format non supporte pour l'analyse.",
            t_debut, type_document_selectionne, type_resolu, timeout,
            timeout_depasse=False, runtime='ollama', modele=modele_utilise,
        )

    prompt_systeme = construire_prompt_extraction_pure(
        type_document=type_resolu,
        champs=schema.get('champs') or [],
        prompt_specialise=schema.get('prompt_specialise') or '',
        exemple=schema.get('exemple'),
    )
    longueur_prompt = len(prompt_systeme)
    logging.info(
        "analyser_document_extraction_pure : type=%r, schema_type=%r, "
        "modele=%r, prompt=%d chars, timeout=%.1fs",
        type_document_selectionne, type_resolu, modele_utilise,
        longueur_prompt, timeout,
    )

    timeout_depasse = False
    try:
        contenu_texte = _appel_ollama_borne(
            base_url=OLLAMA_BASE_URL,
            modele=modele_utilise,
            prompt_systeme=prompt_systeme,
            texte_natif=texte_natif,
            images_b64=images_b64,
            timeout=timeout,
        )
    except Exception as exc:  # noqa: BLE001

        message = str(exc).lower()
        est_timeout = (
            isinstance(exc, TimeoutError)
            or 'timeout' in type(exc).__name__.lower()
            or 'timeout' in message
            or 'timed out' in message
        )
        if est_timeout:
            timeout_depasse = True
            verdict = 'rate_timeout'
            details_validation = {
                'champs_obligatoires_total': len(
                    [c for c in (schema.get('champs') or [])
                     if not c.get('optionnel')]
                ),
                'champs_obligatoires_presents': 0,
                'champs_mal_types': [],
                'champs_manquants': [
                    c.get('nom') for c in (schema.get('champs') or [])
                    if not c.get('optionnel')
                ],
            }
            return {
                'statut': 'ok',
                'erreur': None,
                'type_document_selectionne': type_document_selectionne,
                'type_resolu_schema': type_resolu,
                'donnees': {},
                'duree_ms': int((time.time() - t_debut) * 1000),
                'score_confiance': None,
                'timeout_depasse': True,
                'verdict_local': verdict,
                'details_validation': details_validation,
                'runtime_utilise': 'ollama',
                'modele_utilise': modele_utilise,
                'longueur_prompt': longueur_prompt,
                'timeout_configure_s': timeout,

                'image_scale_utilise': image_scale_modele,

                'done_reason': None,
                'scores_confiance': None,
            }

        return _resultat_extraction_pure_erreur(
            _texte_erreur_appel_ollama(exc, MESSAGE_APPEL_OLLAMA),
            t_debut, type_document_selectionne, type_resolu, timeout,
            timeout_depasse=False, runtime='ollama', modele=modele_utilise,
        )

    donnees = _parser_reponse_extraction_pure(contenu_texte, schema)

    score_confiance = None

    done_reason = getattr(contenu_texte, 'done_reason', None)

    verdict, details_validation = _valider_extraction_pure(donnees, schema)

    resultat = {
        'statut': 'ok',
        'erreur': None,
        'type_document_selectionne': type_document_selectionne,
        'type_resolu_schema': type_resolu,
        'donnees': donnees,
        'duree_ms': int((time.time() - t_debut) * 1000),
        'score_confiance': score_confiance,
        'timeout_depasse': timeout_depasse,
        'verdict_local': verdict,
        'details_validation': details_validation,
        'runtime_utilise': 'ollama',
        'modele_utilise': modele_utilise,
        'longueur_prompt': longueur_prompt,
        'timeout_configure_s': timeout,

        'texte_natif': texte_natif,

        'image_scale_utilise': image_scale_modele,

        'done_reason': done_reason,
    }

    try:
        from services.score_confiance import calculer_scores  # noqa: PLC0415
        resultat['scores_confiance'] = calculer_scores(resultat)
    except Exception as exc_scores:  # noqa: BLE001
        logging.warning(
            "Score de confiance : calcul impossible (%s) — badge absent, "
            "protections existantes intactes.", exc_scores,
        )
        resultat['scores_confiance'] = None
    return resultat

def _parser_reponse_extraction_pure(
    texte_reponse: str,
    schema: dict[str, Any],
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    if not texte_reponse:
        return {}

    texte = str(texte_reponse).strip()

    texte = re.sub(r'^```(?:json)?', '', texte).strip()
    texte = re.sub(r'```$', '', texte).strip()

    try:
        data = json.loads(texte)
    except json.JSONDecodeError:
        match = re.search(r'\{.*\}', texte, re.DOTALL)
        if not match:
            return {}
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}

    if not isinstance(data, dict):
        return {}

    resultat: dict[str, Any] = {}
    for c in schema.get('champs') or []:
        nom = c.get('nom')
        if not nom:
            continue
        type_py = (c.get('type_python') or 'str').lower()
        val_brute = data.get(nom)
        if val_brute is None:
            resultat[nom] = None
            continue
        if type_py == 'int':
            resultat[nom] = _int_ou_none(val_brute)
        elif type_py == 'float':
            resultat[nom] = _float_ou_none(val_brute)
        elif type_py == 'date':
            val_str = _str_ou_none(val_brute)

            if val_str:
                m = re.match(r'^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$', val_str)
                if m:
                    j, mo, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
                    try:
                        date(a, mo, j)
                    except ValueError:
                        pass
                    else:
                        val_str = f"{a:04d}-{mo:02d}-{j:02d}"
                elif re.match(r'^\d{4}-\d{2}-\d{2}$', val_str):
                    pass

            resultat[nom] = val_str
        else:
            resultat[nom] = _str_ou_none(val_brute)

    return resultat

def _resultat_extraction_pure_erreur(
    message: str,
    t_debut: float,
    type_document_selectionne: str,
    type_resolu: str,
    timeout: float,
    *,
    timeout_depasse: bool,
    runtime: str | None = None,
    modele: str | None = None,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    return {
        'statut': 'erreur',
        'erreur': message,
        'type_document_selectionne': type_document_selectionne,
        'type_resolu_schema': type_resolu,
        'donnees': {},
        'duree_ms': int((time.time() - t_debut) * 1000),
        'score_confiance': None,
        'timeout_depasse': timeout_depasse,
        'verdict_local': 'rate_timeout' if timeout_depasse else 'rate_contenu',
        'details_validation': {
            'champs_obligatoires_total': 0,
            'champs_obligatoires_presents': 0,
            'champs_mal_types': [],
            'champs_manquants': [],
        },
        'runtime_utilise': runtime,
        'modele_utilise': modele,
        'longueur_prompt': 0,
        'timeout_configure_s': timeout,
    }

_PLAFOND_MARKDOWN_PROMPT_CHARS = 12000

TIMEOUT_EXTRACTION_TEXTE_DEFAUT = 20

def construire_prompt_extraction_pure_texte(
    type_document: str,
    champs: list[dict[str, Any]],
    prompt_specialise: str,
    texte_markdown: str,
    exemple: dict[str, Any] | None = None,
) -> str:
    """Documentation retirée de la version publique."""
    type_propre = str(type_document or 'Document').strip() or 'Document'
    consigne = (prompt_specialise or '').strip()

    lignes_champs: list[str] = []
    for c in champs or []:
        nom = str(c.get('nom') or '').strip()
        if not nom:
            continue
        tp = str(c.get('type_python') or 'str').strip()
        obligatoire = not bool(c.get('optionnel'))
        marqueur = '*' if obligatoire else ''
        lignes_champs.append(f"{nom}({tp}){marqueur}")

    texte_effectif = str(texte_markdown or '').strip()
    if len(texte_effectif) > _PLAFOND_MARKDOWN_PROMPT_CHARS:
        texte_effectif = (
            texte_effectif[:_PLAFOND_MARKDOWN_PROMPT_CHARS]
            + "\n\n[... texte tronque ...]"
        )

    parties: list[str] = [
        f"Document type='{type_propre}'. Extrais les champs JSON depuis le "
        "texte ci-dessous (transcription OCR).",
    ]
    if consigne:
        parties.append(consigne)
    parties.append("Champs (* = obligatoire) : " + ', '.join(lignes_champs))
    if exemple:
        try:
            parties.append(
                "Exemple : " + json.dumps(exemple, ensure_ascii=False,
                                          separators=(',', ':'))
            )
        except (TypeError, ValueError):
            pass
    parties.append("Texte du document :")
    parties.append("---")
    parties.append(texte_effectif)
    parties.append("---")
    parties.append("Reponds UNIQUEMENT en JSON, null si champ absent.")

    return '\n'.join(parties)

def analyser_document_extraction_pure_texte(
    texte_markdown: str,
    type_document_selectionne: str,
    modele: str | None = None,
    timeout: float = TIMEOUT_EXTRACTION_TEXTE_DEFAUT,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    t_debut = time.time()

    type_resolu, schema = _schema_extraction_pure(type_document_selectionne)

    if _detecter_ollama is None or _appel_ollama is None \
            or _selectionner_modele_ollama is None:
        return _resultat_extraction_pure_erreur(
            "Module services.gemma_client indisponible.",
            t_debut, type_document_selectionne, type_resolu, timeout,
            timeout_depasse=False,
        )

    if not texte_markdown or not str(texte_markdown).strip():
        return _resultat_extraction_pure_erreur(
            "Texte markdown vide : rien a extraire.",
            t_debut, type_document_selectionne, type_resolu, timeout,
            timeout_depasse=False,
        )

    if modele is None:
        modeles = _detecter_ollama()
        if not modeles:
            return _resultat_extraction_pure_erreur(
                "Ollama n'est pas joignable sur 127.0.0.1:11434.",
                t_debut, type_document_selectionne, type_resolu, timeout,
                timeout_depasse=False,
            )
        selectionne = (
            lire_modele_selectionne() if lire_modele_selectionne else 'auto'
        )
        modele_utilise = _selectionner_modele_ollama(
            modeles, selectionne=selectionne,
        )
        if modele_utilise is None:
            return _resultat_extraction_pure_erreur(
                "Aucun modele local utilisable pour l'extraction texte-only.",
                t_debut, type_document_selectionne, type_resolu, timeout,
                timeout_depasse=False,
            )
    else:
        modele_utilise = modele

    prompt_systeme = construire_prompt_extraction_pure_texte(
        type_document=type_resolu,
        champs=schema.get('champs') or [],
        prompt_specialise=schema.get('prompt_specialise') or '',
        texte_markdown=texte_markdown,
        exemple=schema.get('exemple'),
    )
    longueur_prompt = len(prompt_systeme)
    logging.info(
        "analyser_document_extraction_pure_texte : type=%r, schema_type=%r, "
        "modele=%r, prompt=%d chars, timeout=%.1fs (texte-only)",
        type_document_selectionne, type_resolu, modele_utilise,
        longueur_prompt, timeout,
    )

    timeout_depasse = False
    try:
        contenu_texte = _appel_ollama_borne(
            base_url=OLLAMA_BASE_URL,
            modele=modele_utilise,
            prompt_systeme=prompt_systeme,
            texte_natif='',
            images_b64=[],
            timeout=timeout,
        )
    except Exception as exc:  # noqa: BLE001
        message = str(exc).lower()
        est_timeout = (
            isinstance(exc, TimeoutError)
            or 'timeout' in type(exc).__name__.lower()
            or 'timeout' in message
            or 'timed out' in message
        )
        if est_timeout:
            timeout_depasse = True
            verdict = 'rate_timeout'
            details_validation = {
                'champs_obligatoires_total': len(
                    [c for c in (schema.get('champs') or [])
                     if not c.get('optionnel')]
                ),
                'champs_obligatoires_presents': 0,
                'champs_mal_types': [],
                'champs_manquants': [
                    c.get('nom') for c in (schema.get('champs') or [])
                    if not c.get('optionnel')
                ],
            }
            return {
                'statut': 'ok',
                'erreur': None,
                'type_document_selectionne': type_document_selectionne,
                'type_resolu_schema': type_resolu,
                'donnees': {},
                'duree_ms': int((time.time() - t_debut) * 1000),
                'score_confiance': None,
                'timeout_depasse': True,
                'verdict_local': verdict,
                'details_validation': details_validation,
                'runtime_utilise': 'ollama',
                'modele_utilise': modele_utilise,
                'longueur_prompt': longueur_prompt,
                'timeout_configure_s': timeout,
            }
        return _resultat_extraction_pure_erreur(
            _texte_erreur_appel_ollama(exc, MESSAGE_APPEL_OLLAMA_TEXTE),
            t_debut, type_document_selectionne, type_resolu, timeout,
            timeout_depasse=False, runtime='ollama', modele=modele_utilise,
        )

    donnees = _parser_reponse_extraction_pure(contenu_texte, schema)
    verdict, details_validation = _valider_extraction_pure(donnees, schema)

    return {
        'statut': 'ok',
        'erreur': None,
        'type_document_selectionne': type_document_selectionne,
        'type_resolu_schema': type_resolu,
        'donnees': donnees,
        'duree_ms': int((time.time() - t_debut) * 1000),
        'score_confiance': None,
        'timeout_depasse': timeout_depasse,
        'verdict_local': verdict,
        'details_validation': details_validation,
        'runtime_utilise': 'ollama',
        'modele_utilise': modele_utilise,
        'longueur_prompt': longueur_prompt,
        'timeout_configure_s': timeout,
    }

_TOLERANCE_ECART_ANNEE_FICHIER = 2

_ANNEE_PLANCHER = 2000

_CHAMPS_DATE_CANDIDATS = (
    'date_document', 'date_debut', 'date_fin', 'date_facture',
    'date_emission', 'date_expiration', 'date_acte', 'date_ag',
    'date_avenant', 'date_debut_bail', 'date_fin_bail',
    'date_diagnostic', 'date_edl', 'date_stc', 'date_mesurage',
    'date_devis',
)

_MOIS_FR = {
    'janv': 1, 'janvier': 1, 'jan': 1,
    'fev': 2, 'fevr': 2, 'fevrier': 2, 'feb': 2,
    'mars': 3, 'mar': 3,
    'avr': 4, 'avril': 4,
    'mai': 5,
    'juin': 6, 'jun': 6,
    'juil': 7, 'juillet': 7, 'jul': 7,
    'aout': 8, 'aou': 8,
    'sept': 9, 'septembre': 9, 'sep': 9,
    'oct': 10, 'octobre': 10,
    'nov': 11, 'novembre': 11,
    'dec': 12, 'decembre': 12,
}

def _normaliser_adresse(valeur: Any) -> str:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return ''
    s = str(valeur).strip().lower()
    if not s:
        return ''

    remplacements = {
        'à': 'a', 'â': 'a', 'ä': 'a',
        'é': 'e', 'è': 'e', 'ê': 'e', 'ë': 'e',
        'î': 'i', 'ï': 'i',
        'ô': 'o', 'ö': 'o',
        'ù': 'u', 'û': 'u', 'ü': 'u',
        'ç': 'c', 'ñ': 'n',
    }
    for k, v in remplacements.items():
        s = s.replace(k, v)

    s = re.sub(r"[,.;:'\"\-_/\\()\[\]]+", ' ', s)

    s = re.sub(r'\s+', ' ', s).strip()
    return s

def _verifier_adresse_contre_biens(
    adresse_extraite: Any,
    biens_actifs: list | None,
) -> bool:
    """Documentation retirée de la version publique."""

    if adresse_extraite is None or not str(adresse_extraite).strip():
        return True

    if not biens_actifs:

        return True

    cible = _normaliser_adresse(adresse_extraite)
    if not cible:
        return True

    for bien in biens_actifs:

        adresse_bien = None
        for cle in ('adresse_complete', 'adresse_numero_rue', 'adresse'):
            try:
                adresse_bien = bien[cle] if cle in bien.keys() \
                    else None  # type: ignore[attr-defined]
            except (TypeError, AttributeError, KeyError, IndexError):
                adresse_bien = None
                try:
                    adresse_bien = getattr(bien, cle, None)
                except Exception:  # noqa: BLE001
                    adresse_bien = None
            if not adresse_bien:

                try:
                    adresse_bien = bien.get(cle) if hasattr(bien, 'get') else None
                except Exception:  # noqa: BLE001
                    adresse_bien = None
            if adresse_bien:
                break
        if not adresse_bien:
            continue
        source = _normaliser_adresse(adresse_bien)
        if not source:
            continue

        if source in cible or cible in source:
            return True

        tokens_bien = [
            t for t in source.split()
            if len(t) >= 4 and t not in ('rue', 'avenue', 'boulevard',
                                          'place', 'chemin', 'impasse',
                                          'residence', 'apt', 'appartement')
        ]
        if len(tokens_bien) >= 2:
            nb_communs = sum(1 for t in tokens_bien if t in cible)
            if nb_communs >= 2:
                return True
    return False

def _extraire_annees_nom_fichier(nom_fichier: Any) -> list[int]:
    """Documentation retirée de la version publique."""
    if nom_fichier is None:
        return []
    texte = str(nom_fichier).lower()
    if not texte:
        return []

    annees: set[int] = set()

    for m in re.finditer(r'(?:^|[^0-9])(19|20)(\d{2})(?=[^0-9]|$)', texte):
        an = int(m.group(1) + m.group(2))
        annees.add(an)

    motif_mois = '|'.join(sorted(_MOIS_FR.keys(), key=len, reverse=True))
    pat = re.compile(
        rf'(?:^|[^a-z])({motif_mois})\.?[\s_\-]*(\d{{2,4}})(?=[^0-9]|$)',
        flags=re.IGNORECASE,
    )
    annee_courante = date.today().year
    for m in pat.finditer(texte):
        mois_tok = m.group(1).lower()
        annee_raw = m.group(2)
        if mois_tok not in _MOIS_FR:
            continue
        if len(annee_raw) == 4:
            an = int(annee_raw)
            if 1900 <= an <= 2099:
                annees.add(an)
        elif len(annee_raw) == 2:
            an_court = int(annee_raw)

            if an_court <= (annee_courante % 100) + 1:
                annees.add(2000 + an_court)
            else:
                annees.add(1900 + an_court)

    return sorted(annees)

def _verifier_date_vs_nom_fichier(
    date_extraite: Any,
    nom_fichier: Any,
) -> list[str]:
    """Documentation retirée de la version publique."""
    warnings: list[str] = []

    if date_extraite is None:
        return warnings
    val = str(date_extraite).strip()
    if not val:
        return warnings

    annee_extraite: int | None = None
    date_obj: date | None = None
    m_iso = re.match(r'^(\d{4})-(\d{1,2})-(\d{1,2})$', val)
    m_fr = re.match(r'^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$', val)
    if m_iso:
        a, mo, j = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        annee_extraite = a
        try:
            date_obj = date(a, mo, j)
        except ValueError:
            date_obj = None
    elif m_fr:
        j, mo, a = int(m_fr.group(1)), int(m_fr.group(2)), int(m_fr.group(3))
        annee_extraite = a
        try:
            date_obj = date(a, mo, j)
        except ValueError:
            date_obj = None
    else:

        m4 = re.match(r'^(\d{4})', val)
        if m4:
            try:
                annee_extraite = int(m4.group(1))
            except ValueError:
                annee_extraite = None

    aujourdhui = date.today()

    if date_obj is not None:
        try:
            limite_futur = date(aujourdhui.year + 1, aujourdhui.month,
                                aujourdhui.day)
        except ValueError:

            limite_futur = date(aujourdhui.year + 1, aujourdhui.month, 28)
        if date_obj > limite_futur:
            warnings.append('date_futur')
    elif annee_extraite is not None and annee_extraite > aujourdhui.year + 1:

        warnings.append('date_futur')

    if annee_extraite is not None and annee_extraite < _ANNEE_PLANCHER:
        warnings.append('date_tres_ancienne')

    if annee_extraite is not None and nom_fichier:
        annees_fichier = _extraire_annees_nom_fichier(nom_fichier)
        if annees_fichier:

            ecart_min = min(
                abs(annee_extraite - a) for a in annees_fichier
            )
            if ecart_min > _TOLERANCE_ECART_ANNEE_FICHIER:
                warnings.append('annee_incoherente_nom_fichier')

    return warnings

_MESSAGES_WARNING = {
    'adresse_inconnue': (
        "Adresse non reconnue dans vos biens actifs. "
        "Verifiez avant de valider."
    ),
    'date_futur': (
        "Date dans le futur (au-dela d'un an). "
        "Verifiez qu'il ne s'agit pas d'une hallucination du modele."
    ),
    'date_tres_ancienne': (
        "Date anterieure a l'an 2000. "
        "Verifiez qu'il ne s'agit pas d'une hallucination du modele."
    ),
    'annee_incoherente_nom_fichier': (
        "L'annee extraite s'ecarte de celle suggeree par le nom du fichier. "
        "Verifiez avant de valider."
    ),
}

def _message_warning(code: str) -> str:
    """Documentation retirée de la version publique."""
    return _MESSAGES_WARNING.get(code, code)

def appliquer_gardes_fous(
    donnees: dict | None,
    nom_fichier: Any,
    biens_actifs: list | None = None,
) -> list[dict]:
    """Documentation retirée de la version publique."""
    if not donnees:
        return []

    warnings: list[dict] = []

    adresse = donnees.get('adresse_bien') or donnees.get('adresse_garage')
    if adresse and not _verifier_adresse_contre_biens(adresse, biens_actifs):
        warnings.append({
            'champ': 'adresse_bien',
            'code': 'adresse_inconnue',
            'message': _message_warning('adresse_inconnue'),
        })

    for champ in _CHAMPS_DATE_CANDIDATS:
        val = donnees.get(champ)
        if val is None or (isinstance(val, str) and not val.strip()):
            continue
        codes = _verifier_date_vs_nom_fichier(val, nom_fichier)
        for code in codes:
            warnings.append({
                'champ': champ,
                'code': code,
                'message': _message_warning(code),
            })

    return warnings

def ollama_est_joignable(timeout: float = 2.0) -> bool:
    """Documentation retirée de la version publique."""
    if _detecter_ollama is None or _selectionner_modele_ollama is None:
        return False
    try:
        modeles = _detecter_ollama(timeout=timeout)
        if not modeles:
            return False
        selectionne = (
            lire_modele_selectionne() if lire_modele_selectionne else 'auto'
        )
        modele = _selectionner_modele_ollama(modeles, selectionne=selectionne)
        return modele is not None
    except Exception as exc:  # noqa: BLE001
        logging.info("ollama_est_joignable : erreur = %s", exc)
        return False

def analyser_document(
    chemin_fichier: str,
    timeout: float = TIMEOUT_EXTRACTION_IMPORT,
    types_attendus: list[str] | None = None,
    famille_origine: str | None = None,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    t_debut = time.time()

    if _detecter_ollama is None or _appel_ollama is None \
            or _selectionner_modele_ollama is None \
            or _pdf_vers_donnees_multimodales is None:
        return _resultat_erreur(
            "Module services.gemma_client indisponible.", t_debut
        )

    if not chemin_fichier or not os.path.isfile(chemin_fichier):
        return _resultat_erreur(MESSAGE_FICHIER_INTROUVABLE, t_debut)

    modeles = _detecter_ollama()
    if not modeles:
        return _resultat_erreur(
            "Ollama n'est pas joignable sur 127.0.0.1:11434. "
            "Verifiez qu'il est lance ou utilisez le mode de saisie manuelle.",
            t_debut,
        )
    selectionne = (
        lire_modele_selectionne() if lire_modele_selectionne else 'auto'
    )
    modele = _selectionner_modele_ollama(modeles, selectionne=selectionne)
    if modele is None:

        if selectionne == 'qwen3-vl:4b':
            message = (
                "Le modele Qwen3-VL selectionne n'est pas dispo dans Ollama. "
                "Lancez `ollama pull qwen3-vl:4b` ou basculez sur 'auto' "
                "dans /parametres/gemma."
            )
        elif selectionne == 'gemma4:e4b':
            message = (
                "Le modele Gemma E4B selectionne n'est pas dispo dans Ollama. "
                "Lancez `ollama pull gemma4:e4b` ou basculez sur 'auto' "
                "dans /parametres/gemma."
            )
        else:
            message = "Aucun modele Gemma local utilisable trouve dans Ollama."
        return _resultat_erreur(message, t_debut)

    famille_import = _famille_modele_import(modele)
    image_scale_modele = _resoudre_image_scale(famille_import)

    pipeline_utilise = 'multimodal_direct'
    images_b64: list[str] = []
    texte_natif = ''
    nb_pages = 0
    try:
        from services.scan_detector import (  # noqa: PLC0415
            analyser_extractibilite_pdf,
        )
        scan_info = analyser_extractibilite_pdf(chemin_fichier)
    except Exception as exc_scan:  # noqa: BLE001
        logging.info(
            "analyser_document : detection scan impossible, fallback "
            "multimodal (%s)", exc_scan,
        )
        scan_info = {'est_scan_degrade': False}

    if scan_info.get('est_scan_degrade'):
        logging.info(
            "analyser_document : scan degrade detecte (raison=%s), bascule "
            "cascade Nanonets -> texte (mode legacy).",
            scan_info.get('raison'),
        )
        try:
            from services.ocr_cascade import (  # noqa: PLC0415
                transcrire_pdf_via_nanonets,
            )
            cascade_meta = transcrire_pdf_via_nanonets(chemin_fichier)
        except Exception as exc_cascade:  # noqa: BLE001
            logging.warning(
                "analyser_document : echec OCR cascade Nanonets (%s). "
                "Retombee sur multimodal direct.", exc_cascade,
            )
            cascade_meta = {'statut': 'erreur'}
        if cascade_meta.get('statut') == 'ok' and cascade_meta.get('markdown'):
            texte_natif = cascade_meta['markdown']
            nb_pages = cascade_meta.get('nb_pages') or 0
            pipeline_utilise = 'ocr_cascade'

    if pipeline_utilise != 'ocr_cascade':
        try:
            images_b64, texte_natif, nb_pages = _preparer_donnees_multimodales(
                chemin_fichier,
                image_scale=image_scale_modele,
            )
        except Exception:  # noqa: BLE001
            logging.warning("analyser_document : preparation du fichier impossible", exc_info=True)
            return _resultat_erreur(
                MESSAGE_PREPARATION_IMPOSSIBLE,
                t_debut,
                runtime='ollama',
                modele=modele,
            )

        if not images_b64:
            return _resultat_erreur(
                "Fichier vide ou format non supporte pour l'analyse.",
                t_debut,
                runtime='ollama',
                modele=modele,
            )

    types_attendus_utilises = types_attendus or None
    if types_attendus_utilises:
        prompt_systeme = construire_prompt_cible(
            famille=famille_origine or '',
            types_attendus=list(types_attendus_utilises),
        )
        logging.info(
            "analyser_document : prompt cible utilise "
            "(famille=%r, n_types=%d, longueur=%d chars).",
            famille_origine, len(types_attendus_utilises), len(prompt_systeme),
        )

    elif famille_import == 'qwen':
        prompt_systeme = construire_prompt_qwen_optimise()
    elif famille_import == 'qianfan':
        prompt_systeme = construire_prompt_qianfan()
    elif famille_import == 'minicpm':
        prompt_systeme = construire_prompt_minicpm()
    elif famille_import == 'glm_ocr':
        prompt_systeme = construire_prompt_glm_ocr()
    elif famille_import == 'nanonets':
        prompt_systeme = construire_prompt_nanonets()
    elif famille_import == 'dots_ocr':
        logging.warning(
            "analyser_document : famille 'dots_ocr' detectee, "
            "fallback prompt Qwen (pas de tag Ollama dispo au 2026-04-23)."
        )
        prompt_systeme = construire_prompt_dots_ocr()
    elif famille_import == 'paddleocr':

        logging.warning(
            "analyser_document : famille 'paddleocr' detectee, "
            "fallback prompt Qwen (pas de pipeline markdown implemente)."
        )
        prompt_systeme = construire_prompt_qwen_optimise()
    else:
        prompt_systeme = construire_prompt_import_enrichi()

    try:
        contenu_texte = _appel_ollama(
            base_url=OLLAMA_BASE_URL,
            modele=modele,
            prompt_systeme=prompt_systeme,
            texte_natif=texte_natif,
            images_b64=images_b64,
            timeout=timeout,
        )
    except Exception as exc:  # noqa: BLE001
        return _resultat_erreur(
            _texte_erreur_appel_ollama(exc, MESSAGE_APPEL_OLLAMA),
            t_debut,
            runtime='ollama',
            modele=modele,
        )

    donnees = _parser_reponse_json(contenu_texte)
    return {
        'statut': 'ok',
        'erreur': None,
        'donnees': donnees,
        'duree_ms': int((time.time() - t_debut) * 1000),
        'runtime_utilise': 'ollama',
        'modele_utilise': modele,
        'nb_pages_analysees': nb_pages,

        'pipeline_utilise': pipeline_utilise,

        'image_scale_utilise': image_scale_modele,
    }

def construire_prompt_import_enrichi(
    societes: list | None = None,
    biens: list | None = None,
    exemples_few_shot: list[dict[str, Any]] | None = None,
) -> str:
    """Documentation retirée de la version publique."""
    blocs = [_PROMPT_SYSTEME_IMPORT_BASE, _bloc_types_canoniques()]

    bloc_contexte = _bloc_contexte_bailleur(societes=societes, biens=biens)
    if bloc_contexte:
        blocs.append(bloc_contexte)

    bloc_fs = _bloc_few_shot(exemples_few_shot=exemples_few_shot)
    if bloc_fs:
        blocs.append(bloc_fs)

    return '\n\n'.join(blocs)

def _bloc_types_canoniques() -> str:
    """Documentation retirée de la version publique."""
    from db.glossaire_import import (  # noqa: PLC0415 — import tardif
        CATEGORIES_CANONIQUES,
        construire_bloc_glossaire_prompt,
    )

    priorite_prompt = {
        'Bien immobilier':        0,
        'Locataire':              1,
        'Société / Structure':    2,
        'Artisan / Travaux':      3,
        'Assurance / Litige':     4,
        'Régularisation':         5,
    }
    categories_ordonnees = sorted(
        CATEGORIES_CANONIQUES,
        key=lambda c: priorite_prompt.get(c, 99),
    )

    lignes = [
        "## Categories canoniques",
        "",
        "Le type_document retourne DOIT etre l'une des valeurs exactes suivantes,",
        "ou la chaine \"Autre\". Categories regroupant ces types :",
        "",
    ]
    for cat in categories_ordonnees:
        lignes.append(f"  - {cat}")
    lignes.append('')
    lignes.append("## Glossaire des libelles courants francais")
    lignes.append('')
    lignes.append(
        "Mapping indicatif (libelle reel observe -> type canonique attendu) :"
    )
    lignes.append('')
    lignes.append(construire_bloc_glossaire_prompt())
    lignes.append('')
    lignes.append(
        "Si aucun mapping ne convient, renvoie `\"type_document\": \"Autre\"`."
    )
    return '\n'.join(lignes)

def _bloc_contexte_bailleur(
    societes: list | None = None,
    biens: list | None = None,
) -> str:
    """Documentation retirée de la version publique."""
    if societes is None:
        societes = _recuperer_societes_actives()
    if biens is None:
        biens = _recuperer_biens_actifs()

    if not societes and not biens:
        return ''

    lignes = ["## Contexte bailleur (entites connues a rattacher)"]
    lignes.append('')

    if societes:
        lignes.append("Societes actives du bailleur :")
        for soc in societes[:_MAX_CONTEXT_SOCIETES]:
            id_soc = _safe_get(soc, 'id_societe')
            nom = _safe_get(soc, 'nom_societe')
            if id_soc and nom:
                lignes.append(f"  - id_societe={id_soc!r} : {nom!r}")
        lignes.append('')

    if biens:
        lignes.append("Biens actifs du bailleur :")
        for bien in biens[:_MAX_CONTEXT_BIENS]:
            id_bien = _safe_get(bien, 'id_bien')
            adresse = _safe_get(bien, 'adresse_complete') or _safe_get(bien, 'adresse')
            if id_bien and adresse:
                lignes.append(f"  - id_bien={id_bien!r} : {adresse!r}")
        lignes.append('')

    lignes.append(
        "Si tu reconnais clairement l'entite proprietaire ou le bien concerne "
        "dans le document, renvoie l'identifiant correspondant dans "
        "`id_societe_candidat` ou `id_bien_candidat`. Sinon, laisse null."
    )
    return '\n'.join(lignes)

def _bloc_few_shot(
    exemples_few_shot: list[dict[str, Any]] | None = None,
) -> str:
    """Documentation retirée de la version publique."""

    if not _few_shot_est_actif():
        return ''

    if exemples_few_shot is None:
        exemples_few_shot = _recuperer_corrections_import_recentes(
            limit=_few_shot_n_max()
        )

    if not exemples_few_shot:
        return ''

    lignes = [
        "## Exemples de corrections utilisateur recentes",
        "",
        "Voici des corrections que l'utilisateur a faites sur des documents",
        "precedents. Applique les memes conventions pour ce document :",
        "",
    ]

    for idx, corr in enumerate(exemples_few_shot, start=1):
        champ = (corr.get('champ_corrige') or '').strip() or 'type_document'
        brut = (corr.get('valeur_brute_ia') or '').strip()
        corrige = (corr.get('valeur_corrigee_utilisateur') or '').strip()
        if not corrige:
            continue
        lignes.append(f"Exemple {idx} (champ={champ}) :")
        if brut:
            lignes.append(f"  - Extrait par toi : {brut!r}")
        lignes.append(f"  - Corrige par l'utilisateur : {corrige!r}")
        sig = (corr.get('signature_document') or '').strip()
        if sig:
            lignes.append(f"  - Indice document : {sig!r}")
        lignes.append('')

    return '\n'.join(lignes)

def _recuperer_societes_actives() -> list:
    """Documentation retirée de la version publique."""
    try:
        from db.entites import get_societes  # noqa: PLC0415
        res = get_societes()
        return list(res) if res else []
    except Exception as exc:  # noqa: BLE001
        logging.info("_recuperer_societes_actives : %s", exc)
        return []

def _recuperer_biens_actifs() -> list:
    """Documentation retirée de la version publique."""
    try:
        from db.entites import get_biens_actifs  # noqa: PLC0415
        res = get_biens_actifs()
        return list(res) if res else []
    except Exception as exc:  # noqa: BLE001
        logging.info("_recuperer_biens_actifs : %s", exc)
        return []

def _recuperer_corrections_import_recentes(
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Documentation retirée de la version publique."""
    try:
        limit = max(0, int(limit))
    except (TypeError, ValueError):
        limit = 3
    limit = min(limit, _PLAFOND_FEW_SHOT_DUR)
    if limit <= 0:
        return []

    try:
        from db.core import get_db_context  # noqa: PLC0415

        with get_db_context() as conn:
            rows = conn.execute(
                """
                SELECT champ_corrige, valeur_brute_ia,
                       valeur_corrigee_utilisateur, signature_document,
                       date_correction, id_correction
                FROM gemma_corrections_historique
                WHERE contexte = 'import_document'
                ORDER BY date_correction DESC, id_correction DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(row) for row in rows]
    except Exception as exc:  # noqa: BLE001
        logging.info("_recuperer_corrections_import_recentes : %s", exc)
        return []

def _few_shot_est_actif() -> bool:
    """Documentation retirée de la version publique."""
    try:
        from db.core import get_db_context  # noqa: PLC0415

        with get_db_context() as conn:
            row = conn.execute(
                "SELECT valeur FROM parametres WHERE cle = ?",
                ('gemma_import_few_shot_actif',),
            ).fetchone()
        if row is None:
            return True
        valeur = row[0] if not isinstance(row, dict) else row.get('valeur')
        return str(valeur).strip() == '1'
    except Exception as exc:  # noqa: BLE001
        logging.info("_few_shot_est_actif : %s -> desactive par securite", exc)
        return False

def _few_shot_n_max() -> int:
    """Documentation retirée de la version publique."""
    try:
        from db.core import get_db_context  # noqa: PLC0415

        with get_db_context() as conn:
            row = conn.execute(
                "SELECT valeur FROM parametres WHERE cle = ?",
                ('gemma_import_few_shot_n_max',),
            ).fetchone()
        if row is None:
            return 3
        valeur = row[0] if not isinstance(row, dict) else row.get('valeur')
        try:
            n = int(str(valeur).strip())
        except (TypeError, ValueError):
            return 3
        return max(1, min(n, _PLAFOND_FEW_SHOT_DUR))
    except Exception as exc:  # noqa: BLE001
        logging.info("_few_shot_n_max : %s -> defaut 3", exc)
        return 3

def _safe_get(obj: Any, cle: str, defaut: Any = None) -> Any:
    """Documentation retirée de la version publique."""
    if obj is None:
        return defaut

    if isinstance(obj, dict):
        return obj.get(cle, defaut)

    try:
        return obj[cle]
    except (KeyError, IndexError, TypeError):
        return getattr(obj, cle, defaut)

def enregistrer_correction_import(
    id_document: str | None,
    champ_corrige: str,
    valeur_brute_ia: str | None,
    valeur_corrigee_utilisateur: str | None,
    signature_document: str | None = None,
    date_correction: str | None = None,
) -> bool:
    """Documentation retirée de la version publique."""
    if not champ_corrige:
        return False

    if valeur_corrigee_utilisateur is None \
            or str(valeur_corrigee_utilisateur).strip() == '':
        return False

    if valeur_brute_ia is not None \
            and str(valeur_brute_ia).strip() == str(valeur_corrigee_utilisateur).strip():
        return False

    if date_correction is None:
        from datetime import date as _date  # noqa: PLC0415
        date_correction = _date.today().isoformat()

    try:
        from db.core import get_db_context  # noqa: PLC0415

        with get_db_context() as conn:
            conn.execute(
                """
                INSERT INTO gemma_corrections_historique
                    (date_correction, contexte, champ_corrige,
                     valeur_brute_ia, valeur_corrigee_utilisateur,
                     signature_document, id_document,
                     nom_fichier_source)
                VALUES (?, 'import_document', ?, ?, ?, ?, ?, ?)
                """,
                (
                    date_correction,
                    str(champ_corrige).strip(),
                    str(valeur_brute_ia or '').strip(),
                    str(valeur_corrigee_utilisateur).strip(),
                    str(signature_document or '').strip(),
                    str(id_document or '').strip(),
                    str(signature_document or '').strip(),
                ),
            )
            conn.commit()
        return True
    except Exception as exc:  # noqa: BLE001
        logging.warning("enregistrer_correction_import : %s", exc)
        return False

def compter_corrections_import_capitalisees() -> int:
    """Documentation retirée de la version publique."""
    try:
        from db.core import get_db_context  # noqa: PLC0415

        with get_db_context() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM gemma_corrections_historique "
                "WHERE contexte = 'import_document'"
            ).fetchone()
        if row is None:
            return 0
        return int(row[0] if not isinstance(row, dict) else list(row.values())[0])
    except Exception as exc:  # noqa: BLE001
        logging.info("compter_corrections_import_capitalisees : %s", exc)
        return 0

def _preparer_donnees_multimodales(
    chemin_fichier: str,
    image_scale: float = 1.5,
) -> tuple[list[str], str, int]:
    """Documentation retirée de la version publique."""
    extension = Path(chemin_fichier).suffix.lower()

    if extension == '.pdf':
        if _pdf_vers_donnees_multimodales is None:
            raise RuntimeError(
                "services.gemma_client._pdf_vers_donnees_multimodales "
                "indisponible."
            )

        try:
            return _pdf_vers_donnees_multimodales(
                chemin_fichier, image_scale=image_scale,
            )
        except TypeError:
            return _pdf_vers_donnees_multimodales(chemin_fichier)

    if extension in _EXTENSIONS_IMAGE_SUPPORTEES:
        with open(chemin_fichier, 'rb') as fp:
            contenu = fp.read()
        if not contenu:
            return ([], '', 0)
        b64 = base64.b64encode(contenu).decode('ascii')
        return ([b64], '', 1)

    raise ValueError(
        f"Extension non supportee pour l'analyse IA : {extension!r}. "
        "Attendu : PDF, JPG, JPEG, PNG, WEBP."
    )

def _canoniser_type_retourne(type_brut: str | None) -> str:
    """Documentation retirée de la version publique."""
    if type_brut is None:
        return 'Autre'
    brut = str(type_brut).strip()
    if not brut:
        return 'Autre'

    try:
        from db.documents import (  # noqa: PLC0415
            TYPES_DOCS_BIEN, TYPES_DOCS_LOCATAIRE, TYPES_DOCS_ARTISAN,
            TYPES_DOCS_ASSURANCE, TYPES_DOCS_REGULARISATION, TYPES_DOCS_SOCIETE,
            TYPES_DOCS_GESTIONNAIRE, TYPES_DOCS_SYNDIC,
        )
    except Exception as exc:  # noqa: BLE001
        logging.debug("_canoniser_type_retourne : import TYPES_DOCS_* echoue : %s", exc)
        return brut

    tous_canoniques: list[str] = []
    for liste in (TYPES_DOCS_BIEN, TYPES_DOCS_LOCATAIRE, TYPES_DOCS_ARTISAN,
                  TYPES_DOCS_ASSURANCE, TYPES_DOCS_REGULARISATION,
                  TYPES_DOCS_SOCIETE, TYPES_DOCS_GESTIONNAIRE, TYPES_DOCS_SYNDIC):
        for v in liste:
            if v not in tous_canoniques:
                tous_canoniques.append(v)

    if brut in tous_canoniques:
        return brut

    try:
        from db.glossaire_import import (  # noqa: PLC0415
            chercher_type_canonique, normaliser_libelle_doc,
        )
    except Exception as exc:  # noqa: BLE001
        logging.debug("_canoniser_type_retourne : import glossaire echoue : %s", exc)
        chercher_type_canonique = None  # type: ignore[assignment]
        normaliser_libelle_doc = None  # type: ignore[assignment]

    if chercher_type_canonique is not None:
        candidat_glossaire = chercher_type_canonique(brut)
        if candidat_glossaire:
            if candidat_glossaire in tous_canoniques:
                logging.debug(
                    "_canoniser_type_retourne : %r -> %r (via glossaire)",
                    brut, candidat_glossaire,
                )
                return candidat_glossaire

            if normaliser_libelle_doc is not None:
                cible_norm = normaliser_libelle_doc(candidat_glossaire)
                for canonique in tous_canoniques:
                    if normaliser_libelle_doc(canonique) == cible_norm:
                        logging.debug(
                            "_canoniser_type_retourne : %r -> %r "
                            "(via glossaire + realignement accent)",
                            brut, canonique,
                        )
                        return canonique

    if normaliser_libelle_doc is not None:
        brut_norm = normaliser_libelle_doc(brut)
        if brut_norm:

            for canonique in tous_canoniques:
                if normaliser_libelle_doc(canonique) == brut_norm:
                    logging.debug(
                        "_canoniser_type_retourne : %r -> %r "
                        "(via normalisation stricte)",
                        brut, canonique,
                    )
                    return canonique

            for canonique in tous_canoniques:
                if brut_norm in normaliser_libelle_doc(canonique):
                    logging.debug(
                        "_canoniser_type_retourne : %r -> %r "
                        "(via brut contenu dans canonique)",
                        brut, canonique,
                    )
                    return canonique

            for canonique in tous_canoniques:
                if canonique == 'Autre':
                    continue
                canonique_norm = normaliser_libelle_doc(canonique)
                if canonique_norm and canonique_norm in brut_norm:
                    logging.debug(
                        "_canoniser_type_retourne : %r -> %r "
                        "(via canonique contenu dans brut)",
                        brut, canonique,
                    )
                    return canonique

    logging.debug(
        "_canoniser_type_retourne : %r -> 'Autre' (aucun match)", brut,
    )
    return 'Autre'

def _parser_reponse_json(texte_reponse: str) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    donnees_defaut: dict[str, Any] = {
        'type_document': None,
        'type_document_sous_type': '',
        'annee_document': None,
        'date_document': None,
        'montant_euros': None,
        'numero_piece': None,
        'locataire_nom': None,
        'bailleur_nom': None,
        'id_societe_candidat': None,
        'adresse_bien': None,
        'id_bien_candidat': None,
        'score_confiance': None,
    }

    if not texte_reponse:
        return donnees_defaut

    texte = texte_reponse.strip()

    texte = re.sub(r'^```(?:json)?', '', texte).strip()
    texte = re.sub(r'```$', '', texte).strip()

    try:
        data = json.loads(texte)
    except json.JSONDecodeError:
        match = re.search(r'\{.*\}', texte, re.DOTALL)
        if not match:
            return donnees_defaut
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return donnees_defaut

    if not isinstance(data, dict):
        return donnees_defaut

    resultat = dict(donnees_defaut)

    type_brut = _str_ou_none(data.get('type_document'))

    resultat['type_document'] = (
        _canoniser_type_retourne(type_brut) if type_brut is not None else None
    )
    resultat['type_document_sous_type'] = (
        _str_ou_none(data.get('type_document_sous_type')) or ''
    )
    resultat['annee_document'] = _int_ou_none(data.get('annee_document'))
    resultat['date_document'] = _str_ou_none(data.get('date_document'))
    resultat['montant_euros'] = _float_ou_none(data.get('montant_euros'))
    resultat['numero_piece'] = _str_ou_none(data.get('numero_piece'))
    resultat['locataire_nom'] = _str_ou_none(data.get('locataire_nom'))
    resultat['bailleur_nom'] = _str_ou_none(data.get('bailleur_nom'))
    resultat['id_societe_candidat'] = _str_ou_none(data.get('id_societe_candidat'))
    resultat['adresse_bien'] = _str_ou_none(data.get('adresse_bien'))
    resultat['id_bien_candidat'] = _str_ou_none(data.get('id_bien_candidat'))
    resultat['score_confiance'] = _float_ou_none(data.get('score_confiance'))

    return resultat

def _str_ou_none(valeur: Any) -> str | None:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return None
    if isinstance(valeur, str):
        v = valeur.strip()
        if not v or v.lower() in ('null', 'none', ''):
            return None
        return v
    return str(valeur).strip() or None

def _int_ou_none(valeur: Any) -> int | None:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return None
    try:
        return int(valeur)
    except (TypeError, ValueError):
        try:
            return int(float(str(valeur).replace(',', '.').strip()))
        except (TypeError, ValueError):
            return None

def _float_ou_none(valeur: Any) -> float | None:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return None
    if isinstance(valeur, (int, float)):
        return float(valeur)
    try:
        texte = ''.join(c for c in str(valeur) if not c.isspace())
        texte = texte.replace(',', '.')
        return float(texte)
    except (TypeError, ValueError):
        return None

def _resultat_erreur(
    message: str,
    t_debut: float,
    runtime: str | None = None,
    modele: str | None = None,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    return {
        'statut': 'erreur',
        'erreur': message,
        'donnees': {},
        'duree_ms': int((time.time() - t_debut) * 1000),
        'runtime_utilise': runtime,
        'modele_utilise': modele,
        'nb_pages_analysees': 0,
    }
