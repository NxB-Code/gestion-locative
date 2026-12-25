"""Documentation retirée de la version publique."""
from __future__ import annotations

import atexit
import base64
import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import requests

try:
    from db.glossaire_syndic import (
        chercher_dans_glossaire as _glossaire_chercher,
    )
except Exception:  # pragma: no cover — fallback defensif
    def _glossaire_chercher(libelle: str) -> tuple[str | None, bool]:
        return (None, True)

_DIR_SERVICES = Path(__file__).resolve().parent
_DIR_APP = _DIR_SERVICES.parent
_DIR_TOOLS = _DIR_APP / 'tools'
_DIR_LLAMA = _DIR_TOOLS / 'llama-cpp'
_DIR_MODELS = _DIR_TOOLS / 'modeles_gemma'

CHEMIN_LLAMA_SERVER = _DIR_LLAMA / 'llama-server.exe'
NOM_MODELE_E2B = 'gemma-3-e2b-it-q4_k_m.gguf'
NOM_MODELE_4B = 'gemma-3-4b-it-q4_k_m.gguf'

DEFAULT_HOST = '127.0.0.1'
DEFAULT_PORT_LLAMA_CPP = 8081
DEFAULT_PORT_OLLAMA = 11434
OLLAMA_BASE_URL = f'http://{DEFAULT_HOST}:{DEFAULT_PORT_OLLAMA}'
DEFAULT_TIMEOUT_EXTRACTION = 60

KEEP_ALIVE_OLLAMA = '5m'

POSTES_GEMMA_STANDARDS: list[str] = [
    'ordures_menageres',
    'eau_froide',
    'eau_chaude',
    'chauffage_collectif',
    'ascenseur',
    'entretien_communs',
    'electricite_communs',
    'concierge_gardien',
    'espaces_verts',
    'sortie_poubelles',
    'menage',
]

_PREFERENCE_MODELES_OLLAMA: list[str] = [
    'gemma4:e4b',
    'gemma4:e2b',
    'gemma4:4b',
    'gemma4:2b',
    'gemma3:4b',
    'gemma3:2b',
]

MODELES_SELECTIONNABLES: list[str] = [
    'auto',

    'gemma4:e4b',
    'qwen3-vl:4b',

    'qwen3-vl:8b',
    'maternion/qianfan-ocr:4b',
    'openbmb/minicpm-v4.5:8b',

    'glm-ocr',
    'yasserrmd/nanonets-ocr2-3b',

    'qwen3-vl:4b-instruct',
]

_PREFERENCE_MODELES_QWEN_VL: list[str] = [
    'qwen3-vl:4b',
    'qwen3-vl:latest',
    'qwen2-vl:2b',
]

_PARAMETRES_PAR_MODELE: dict[str, dict[str, Any]] = {
    'gemma': {

        'temperature': 0.0,
        'format': 'json',
    },
    'qwen': {

        'temperature': 0.0,
        'format': 'json',
        'num_ctx': 16384,
        'num_predict': 4096,
    },
    'qianfan': {

        'temperature': 0.0,
        'format': 'json',
        'num_ctx': 16384,
        'num_predict': 4096,
    },
    'minicpm': {

        'temperature': 0.0,
        'format': 'json',
        'num_ctx': 8192,
        'num_predict': 2048,
    },
    'paddleocr': {

        'temperature': 0.0,
        'format': 'json',
        'num_ctx': 4096,
        'num_predict': 2048,
    },

    'glm_ocr': {

        'temperature': 0.0,
        'format': 'json',
        'num_ctx': 4096,
        'num_predict': 2048,
    },
    'nanonets': {

        'temperature': 0.0,
        'format': 'json',
        'num_ctx': 16384,
        'num_predict': 4096,
    },
    'dots_ocr': {

        'temperature': 0.0,
        'format': 'json',
        'num_ctx': 16384,
        'num_predict': 2048,
    },
}

_MAX_TOKENS_FALLBACK_LLAMA_CPP_DEFAUT = 3072

def _famille_modele(modele: str | None) -> str:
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

def _parametres_ollama_pour_modele(modele: str | None) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    famille = _famille_modele(modele)
    return dict(_PARAMETRES_PAR_MODELE.get(famille, _PARAMETRES_PAR_MODELE['gemma']))

def get_chemins_gemma() -> dict[str, str]:
    """Documentation retirée de la version publique."""
    return {
        'dossier_llama': str(_DIR_LLAMA),
        'dossier_modeles': str(_DIR_MODELS),
        'chemin_llama_server': str(CHEMIN_LLAMA_SERVER),
        'chemin_modele_e2b': str(_DIR_MODELS / NOM_MODELE_E2B),
        'chemin_modele_4b': str(_DIR_MODELS / NOM_MODELE_4B),
    }

def resoudre_chemin_modele(code_modele: str) -> str | None:
    """Documentation retirée de la version publique."""
    code = (code_modele or 'e2b').strip().lower()
    if code == '4b':
        p = _DIR_MODELS / NOM_MODELE_4B
    else:
        p = _DIR_MODELS / NOM_MODELE_E2B
    return str(p) if p.exists() else None

def _detecter_ollama(timeout: float = 2.0) -> list[str] | None:
    """Documentation retirée de la version publique."""
    try:
        resp = requests.get(f'{OLLAMA_BASE_URL}/api/tags', timeout=timeout)
        if resp.status_code != 200:
            return None
        data = resp.json()
        modeles = data.get('models', []) if isinstance(data, dict) else []
        noms: list[str] = []
        for m in modeles:
            if isinstance(m, dict) and 'name' in m:
                noms.append(str(m['name']))
            elif isinstance(m, str):
                noms.append(m)
        return noms
    except Exception:  # noqa: BLE001 — toute erreur reseau = pas d'Ollama
        return None

def _selectionner_modele_ollama(
    modeles_disponibles: list[str] | None,
    selectionne: str | None = None,
) -> str | None:
    """Documentation retirée de la version publique."""
    if not modeles_disponibles:
        return None

    modeles_sans_cloud = [
        m for m in modeles_disponibles if 'cloud' not in m.lower()
    ]
    if not modeles_sans_cloud:
        return None

    valeur = (selectionne or '').strip().lower() if selectionne else ''
    if not valeur or valeur == 'auto':
        valeur = 'auto'

    if valeur == 'gemma4:e4b':

        for dispo in modeles_sans_cloud:
            if dispo.lower() == 'gemma4:e4b':
                return dispo

        for modele_pref in _PREFERENCE_MODELES_OLLAMA:
            for dispo in modeles_sans_cloud:
                if dispo.lower() == modele_pref.lower():
                    return dispo
        for dispo in modeles_sans_cloud:
            if 'gemma' in dispo.lower():
                return dispo
        return None

    if valeur == 'qwen3-vl:4b':

        for modele_pref in _PREFERENCE_MODELES_QWEN_VL:
            for dispo in modeles_sans_cloud:
                if dispo.lower() == modele_pref.lower():
                    return dispo

        for dispo in modeles_sans_cloud:
            name = dispo.lower()
            if 'qwen' in name and 'vl' in name:
                return dispo
        return None

    for tag_force in ('qwen3-vl:8b', 'maternion/qianfan-ocr:4b',
                      'openbmb/minicpm-v4.5:8b', 'qwen3-vl:4b-instruct'):
        if valeur == tag_force:
            for dispo in modeles_sans_cloud:
                if dispo.lower() == tag_force:
                    return dispo
            return None

    for dispo in modeles_sans_cloud:
        if dispo.lower() == 'qwen3-vl:4b-instruct':
            return dispo

    for modele_pref in _PREFERENCE_MODELES_OLLAMA:
        for dispo in modeles_sans_cloud:
            if dispo.lower() == modele_pref.lower():
                return dispo

    for dispo in modeles_sans_cloud:
        if 'gemma' in dispo.lower():
            return dispo

    return None

def lire_modele_selectionne() -> str:
    """Documentation retirée de la version publique."""
    try:
        from db.core import get_db_context  # noqa: PLC0415 — import tardif

        with get_db_context() as conn:
            row = conn.execute(
                "SELECT valeur FROM parametres WHERE cle = ?",
                ('gemma_modele_selectionne',),
            ).fetchone()
        if row is None:
            return 'auto'
        valeur = row[0] if not isinstance(row, dict) else row.get('valeur')
        valeur_norm = (str(valeur).strip().lower() if valeur else '') or 'auto'
        if valeur_norm not in [v.lower() for v in MODELES_SELECTIONNABLES]:
            return 'auto'
        return valeur_norm
    except Exception as exc:  # noqa: BLE001
        logging.info(
            "lire_modele_selectionne : %s -> defaut 'auto'", exc,
        )
        return 'auto'

def _recuperer_corrections_recentes(limit: int = 5) -> list[dict[str, Any]]:
    """Documentation retirée de la version publique."""
    try:

        from db.core import get_db_context  # noqa: PLC0415

        with get_db_context() as conn:
            rows = conn.execute(
                """
                SELECT poste_extrait, poste_corrige,
                       poste_standard_extrait, poste_standard_corrige,
                       montant_total_extrait, montant_total_corrige,
                       quote_part_extraite, quote_part_corrigee,
                       nature_correction
                FROM gemma_corrections_historique
                WHERE contexte = 'regularisation_syndic'
                ORDER BY date_correction DESC, id_correction DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        corrections: list[dict[str, Any]] = []
        for row in rows:
            corrections.append(dict(row))
        return corrections
    except Exception as exc:  # noqa: BLE001
        logging.info("_recuperer_corrections_recentes : %s", exc)
        return []

def _construire_prompt_avec_corrections(
    prompt_base: str, corrections_recentes: list[dict[str, Any]]
) -> str:
    """Documentation retirée de la version publique."""
    if not corrections_recentes:
        return prompt_base

    bloc_lignes: list[str] = [
        "",
        "## Corrections recentes de l'utilisateur (a titre d'exemples)",
        "",
        "Voici des corrections que l'utilisateur a faites sur des extractions",
        "precedentes. Applique les memes conventions pour ce document :",
        "",
    ]

    for idx, corr in enumerate(corrections_recentes, start=1):
        bloc_lignes.append(f"Exemple {idx} :")
        poste_ex = (corr.get('poste_extrait') or '').strip()
        poste_co = (corr.get('poste_corrige') or '').strip()
        if poste_ex and poste_co and poste_ex.lower() != poste_co.lower():
            bloc_lignes.append(
                f"  - Extrait par toi : {poste_ex!r}"
            )
            bloc_lignes.append(
                f"  - Corrige en : {poste_co!r}"
            )
        code_ex = (corr.get('poste_standard_extrait') or '').strip()
        code_co = (corr.get('poste_standard_corrige') or '').strip()
        if code_co and code_co != code_ex:
            bloc_lignes.append(f"  - Code standard : {code_co}")
        nature = (corr.get('nature_correction') or '').strip()
        if nature:
            bloc_lignes.append(f"  - Nature : {nature}")
        bloc_lignes.append('')

    return prompt_base + '\n' + '\n'.join(bloc_lignes)

def _mapper_poste_libre_vers_standard(
    libelle: str,
) -> tuple[str | None, bool]:
    """Documentation retirée de la version publique."""
    if not libelle:
        return (None, True)
    code, recup = _glossaire_chercher(libelle)

    if code is not None and code not in POSTES_GEMMA_STANDARDS:
        code = None
    return (code, recup)

def _construire_prompt_systeme() -> str:
    """Documentation retirée de la version publique."""
    codes = ', '.join(POSTES_GEMMA_STANDARDS)
    return f"""Tu es un assistant specialise dans l'extraction de la ventilation des
charges d'un decompte de charges annuel produit par un syndic de copropriete
francais.

Tu dois retourner UNIQUEMENT un objet JSON valide, sans texte avant ni apres,
au format suivant :

{{
  "lignes": [
    {{
      "poste": "libelle original du poste (tel que dans le document)",
      "poste_standard": "code_parmi_la_liste_ou_null",
      "poste_parent": "libelle de la categorie parent ou chaine vide",
      "montant_total_syndic_euros": 0.0,
      "quote_part_locataire_euros": 0.0,
      "recuperable": true,
      "source_colonne_recuperable": "nom de la colonne utilisee pour la quote-part recuperable ou chaine vide"
    }}
  ],
  "meta": {{
    "syndic_detecte": "nom du syndic ou null",
    "immeuble": "nom de l'immeuble / copropriete ou null",
    "periode_debut": "YYYY-MM-DD ou null",
    "periode_fin": "YYYY-MM-DD ou null"
  }}
}}

Les codes standards autorises pour `poste_standard` sont : {codes}.
Si un poste ne correspond a aucun code, mets `poste_standard` a null.

## Instruction A — Colonne "quote-part recuperable"

La colonne qui represente la quote-part recuperable sur le locataire peut
s'appeler differemment selon le syndic. Exemples rencontres :
- "Dont locatif"
- "Charges locatives"
- "Ch. locatives"
- "Ch.locatives"
- "Charges recuperables"
- "Part locataire"
- "Recuperable"

C'est une colonne DISTINCTE de la quote-part totale du coproprietaire (souvent
appelee "Montant du", "Quote-part", "Votre Q/part"). Tu dois extraire LA
COLONNE RECUPERABLE, pas la quote-part totale du coproprietaire.

Indique le nom de la colonne que tu as utilisee dans `source_colonne_recuperable`.
Si une ligne n'a pas de valeur dans la colonne recuperable (vide ou 0), mets
`quote_part_locataire_euros` a 0 et marque la ligne `recuperable: false`.

## Instruction B — Structure hierarchique

Les decomptes de charges ont souvent une structure hierarchique :
- Une ligne "categorie" (ex: CHAUFFAGE, ASCENSEUR, CHARGES COMMUNES GENERALES,
  CHARGES COURANTES) qui donne un sous-total.
- Plusieurs lignes "sous-postes" (ex: CHAUFFAGE DE BASE, DEP N/RECU CHAUFFAGE)
  qui detaillent la categorie.

Tu dois extraire UNIQUEMENT les sous-postes, avec leur libelle de categorie
parent dans le champ `poste_parent`. Ne pas extraire les lignes categorie comme
des postes separes (sinon les montants sont comptes deux fois). Si une ligne
n'a pas de sous-poste, elle est elle-meme le poste et `poste_parent` vaut une
chaine vide.

## Instruction C — Libelles non standards et abreviations

Les libelles des syndics francais utilisent souvent des abreviations. Voici
des exemples courants (non exhaustif) :
- "DEP N/RECUP" ou "DEP N/RECU" = depense non recuperable → `recuperable: false`
- "N/RECUPERABLE" ou "NR" = non recuperable
- "CHAUFFAGE DE BASE" = chauffage collectif
- "ENTREPRISE DE NETTOYAGE" = nettoyage parties communes
- "DEP N/RECU CHAUFFAGE" = partie non recuperable du chauffage
- "PORTAIL MAINTENANCE" = entretien portail
- "DESINSECTISATION" / "DERATISATION" = traitement parasites
- "EAU FROIDE" = eau froide parties communes
- "REMUN. SYNDIC" / "REMUNERATION DU SYNDIC" = honoraires syndic → NON recuperable
- "PRIMES D'ASSURANCES" = assurance immeuble → NON recuperable
- "FRAIS POSTAUX" / "FONDS TRAVAUX" / "TAXE FONCIERE" = NON recuperables
- "SALAIRES" / "CHARGES SOCIALES" / "TAXE SUR LES SALAIRES" = NON recuperables
  (sauf quote-part gardien, qui est a part)

Utilise le code `poste_standard` correspondant si tu le reconnais. Sinon,
laisse `poste_standard` a null et garde le libelle original dans `poste`.

## Instruction D — Montants en euros francais

Les montants utilisent la VIRGULE DECIMALE et un ESPACE comme separateur de
milliers (ex: "12 345,67" ou "23 456,78"). Convertis-les en float decimaux
standard JSON (ex: 12345.67 ou 23456.78).

Ne confonds pas les montants avec les tantiemes / consommations qui apparaissent
souvent dans une colonne adjacente (ex: "150 / 10000" ou "4200 / 100000"). Ces
chiffres ne sont PAS des montants.

## Instruction E — Ne jamais inventer

Si tu n'es pas certain d'un montant, retourne `null` pour ce champ.
Si tu ne comprends pas la structure, retourne une liste vide `"lignes": []`.
NE FABRIQUE JAMAIS DE CHIFFRES.

Si aucune valeur dans la colonne recuperable n'est trouvee pour une ligne,
mets `quote_part_locataire_euros` a 0 et `recuperable` a false plutot que de
deviner.

Reponds uniquement par le JSON, sans markdown, sans texte avant ni apres."""

class GemmaClient:
    """Documentation retirée de la version publique."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout_ping: float = 2.0,
        timeout_extraction: float = DEFAULT_TIMEOUT_EXTRACTION,
    ) -> None:
        """Documentation retirée de la version publique."""
        self._base_url_override = (
            base_url.rstrip('/') if base_url else None
        )
        self.timeout_ping = timeout_ping
        self.timeout_extraction = timeout_extraction

        self._runtime_actif: str | None = None
        self._modele_actif: str | None = None
        self._base_url_actif: str | None = None

    def resoudre_runtime(self) -> tuple[str | None, str | None, str | None]:
        """Documentation retirée de la version publique."""

        if self._base_url_override is not None:
            modele_override = _lire_parametre_str('gemma_modele_actif', 'e2b')
            chemin = resoudre_chemin_modele(modele_override)
            self._runtime_actif = 'llama_cpp_embarque'
            self._modele_actif = chemin or modele_override
            self._base_url_actif = self._base_url_override
            return (
                self._runtime_actif,
                self._modele_actif,
                self._base_url_actif,
            )

        runtime_pref = _lire_parametre_str('gemma_runtime', 'auto').lower()

        if runtime_pref == 'ollama':
            modele = _resoudre_runtime_ollama()
            if modele is None:
                self._runtime_actif = None
                self._modele_actif = None
                self._base_url_actif = None
            else:
                self._runtime_actif = 'ollama'
                self._modele_actif = modele
                self._base_url_actif = OLLAMA_BASE_URL
            return (
                self._runtime_actif,
                self._modele_actif,
                self._base_url_actif,
            )

        if runtime_pref == 'llama_cpp_embarque':
            url = _resoudre_url_llama_cpp()
            chemin_modele = _resoudre_runtime_llama_cpp()
            if chemin_modele is None:
                self._runtime_actif = None
                self._modele_actif = None
                self._base_url_actif = None
            else:
                self._runtime_actif = 'llama_cpp_embarque'
                self._modele_actif = chemin_modele
                self._base_url_actif = url
            return (
                self._runtime_actif,
                self._modele_actif,
                self._base_url_actif,
            )

        modele_ollama = _resoudre_runtime_ollama()
        if modele_ollama is not None:
            self._runtime_actif = 'ollama'
            self._modele_actif = modele_ollama
            self._base_url_actif = OLLAMA_BASE_URL
        else:
            chemin_modele = _resoudre_runtime_llama_cpp()
            if chemin_modele is not None:
                self._runtime_actif = 'llama_cpp_embarque'
                self._modele_actif = chemin_modele
                self._base_url_actif = _resoudre_url_llama_cpp()
            else:
                self._runtime_actif = None
                self._modele_actif = None
                self._base_url_actif = None

        return (
            self._runtime_actif,
            self._modele_actif,
            self._base_url_actif,
        )

    @property
    def base_url(self) -> str:
        """Documentation retirée de la version publique."""
        if self._base_url_override:
            return self._base_url_override
        if self._base_url_actif:
            return self._base_url_actif
        return f'http://{DEFAULT_HOST}:{DEFAULT_PORT_LLAMA_CPP}'

    @property
    def runtime_actif(self) -> str | None:
        """Documentation retirée de la version publique."""
        return self._runtime_actif

    @property
    def modele_actif(self) -> str | None:
        """Documentation retirée de la version publique."""
        return self._modele_actif

    def est_disponible(self) -> bool:
        """Documentation retirée de la version publique."""

        if self._base_url_override is not None:
            try:
                resp = requests.get(
                    f'{self._base_url_override}/health',
                    timeout=self.timeout_ping,
                )
                return resp.status_code == 200
            except Exception:  # noqa: BLE001
                return False

        runtime, _modele, _url = self.resoudre_runtime()
        return runtime is not None

    def extraire_decompte_syndic(self, chemin_pdf: str) -> dict[str, Any]:
        """Documentation retirée de la version publique."""
        t_debut = time.time()

        if not os.path.exists(chemin_pdf):
            return self._resultat_erreur(
                f"Fichier PDF introuvable : {chemin_pdf}",
                t_debut=t_debut,
            )

        runtime, modele, base_url = self.resoudre_runtime()
        if runtime is None:
            return self._resultat_erreur(
                "Aucun runtime Gemma disponible (ni Ollama ni llama.cpp "
                "embarque). Verifiez vos parametres dans "
                "Parametres > IA locale.",
                t_debut=t_debut,
            )

        if self._base_url_override is not None and not self.est_disponible():
            return self._resultat_erreur(
                'Service Gemma indisponible (llama-server ne repond pas).',
                t_debut=t_debut,
            )

        try:
            images_b64, texte_natif, nb_pages = _pdf_vers_donnees_multimodales(
                chemin_pdf
            )
        except Exception:  # noqa: BLE001

            logging.warning("Gemma extract : conversion PDF echouee", exc_info=True)
            return self._resultat_erreur(
                "Conversion PDF impossible ; le détail est dans le journal.", t_debut=t_debut
            )

        if not images_b64:
            return self._resultat_erreur(
                'Aucune page exploitable dans le PDF.', t_debut=t_debut
            )

        prompt_systeme = _construire_prompt_systeme()
        corrections = _recuperer_corrections_recentes(limit=5)
        prompt_systeme = _construire_prompt_avec_corrections(
            prompt_systeme, corrections
        )

        try:
            if runtime == 'ollama':
                contenu_texte = _appel_ollama(
                    base_url=base_url or OLLAMA_BASE_URL,
                    modele=modele or '',
                    prompt_systeme=prompt_systeme,
                    texte_natif=texte_natif,
                    images_b64=images_b64,
                    timeout=self.timeout_extraction,
                )
            else:
                contenu_texte = _appel_llama_cpp(
                    base_url=base_url
                    or f'http://{DEFAULT_HOST}:{DEFAULT_PORT_LLAMA_CPP}',
                    modele=modele or 'gemma',
                    prompt_systeme=prompt_systeme,
                    texte_natif=texte_natif,
                    images_b64=images_b64,
                    timeout=self.timeout_extraction,
                )
        except requests.Timeout:
            return self._resultat_erreur(
                f"Timeout apres {self.timeout_extraction}s — modele trop lent "
                "ou PDF trop volumineux.",
                t_debut=t_debut,
                nb_pages=nb_pages,
            )
        except Exception:  # noqa: BLE001

            logging.warning("Gemma extract : erreur du moteur %s", runtime, exc_info=True)
            return self._resultat_erreur(
                f"Erreur du moteur {runtime} ; le détail est dans le journal.",
                t_debut=t_debut,
                nb_pages=nb_pages,
            )

        lignes, meta = _extraire_depuis_json(contenu_texte)

        for ligne in lignes:

            if not ligne.get('poste_standard'):
                code, recup_glossaire = _mapper_poste_libre_vers_standard(
                    ligne.get('poste', '')
                )
                if code is not None:
                    ligne['poste_standard'] = code
                if recup_glossaire is False and ligne.get('recuperable', True):

                    ligne['recuperable'] = False

        statut = 'ok' if lignes else 'partiel'
        return {
            'statut': statut,
            'erreur': None if statut == 'ok' else 'Aucune ligne detectee.',
            'lignes': lignes,
            'nb_pages_analysees': nb_pages,
            'duree_ms': int((time.time() - t_debut) * 1000),
            'runtime_utilise': runtime,
            'modele_utilise': modele,
            'meta': meta,
        }

    def _resultat_erreur(
        self, message: str, t_debut: float, nb_pages: int = 0
    ) -> dict[str, Any]:
        return {
            'statut': 'erreur',
            'erreur': message,
            'lignes': [],
            'nb_pages_analysees': nb_pages,
            'duree_ms': int((time.time() - t_debut) * 1000),
            'runtime_utilise': self._runtime_actif,
            'modele_utilise': self._modele_actif,
            'meta': {},
        }

def _lire_parametre_str(cle: str, defaut: str) -> str:
    """Documentation retirée de la version publique."""
    try:
        from database import get_parametre  # noqa: PLC0415

        valeur = get_parametre(cle, defaut)
        return (valeur or defaut).strip()
    except Exception:  # noqa: BLE001
        return defaut

def _resoudre_runtime_ollama() -> str | None:
    """Documentation retirée de la version publique."""
    modeles = _detecter_ollama()
    if modeles is None:
        return None
    return _selectionner_modele_ollama(modeles)

def _resoudre_runtime_llama_cpp() -> str | None:
    """Documentation retirée de la version publique."""
    if not CHEMIN_LLAMA_SERVER.exists():
        return None
    modele_code = _lire_parametre_str('gemma_modele_actif', 'e2b')
    return resoudre_chemin_modele(modele_code)

def _resoudre_url_llama_cpp() -> str:
    """Documentation retirée de la version publique."""
    port_str = _lire_parametre_str('gemma_port', str(DEFAULT_PORT_LLAMA_CPP))
    try:
        port_val = int(port_str)
        if port_val <= 0 or port_val > 65535:
            raise ValueError
    except ValueError:
        port_val = DEFAULT_PORT_LLAMA_CPP
    return f'http://{DEFAULT_HOST}:{port_val}'

_BACKOFFS_APPEL_OLLAMA_S: tuple[float, ...] = (2.0, 5.0)

def _est_erreur_reseau_transitoire(exc: BaseException) -> bool:
    """Documentation retirée de la version publique."""
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    try:
        import requests as _requests  # noqa: PLC0415
        if isinstance(exc, (_requests.exceptions.ConnectionError,
                            _requests.exceptions.Timeout)):
            return True
    except Exception:  # noqa: BLE001
        pass
    nom_type = type(exc).__name__.lower()
    message = str(exc).lower()
    if 'timeout' in nom_type or 'timeout' in message or 'timed out' in message:
        return True
    if 'connection' in nom_type and 'error' in nom_type:
        return True
    return False

class ReponseOllama(str):
    """Documentation retirée de la version publique."""

    done_reason: str | None = None

    def __new__(cls, contenu: str = '', done_reason: str | None = None):
        obj = super().__new__(cls, contenu)
        obj.done_reason = done_reason
        return obj

def _appel_ollama_une_fois(
    base_url: str,
    modele: str,
    prompt_systeme: str,
    texte_natif: str,
    images_b64: list[str],
    timeout: float,
) -> str:
    """Documentation retirée de la version publique."""

    contenu_user = _texte_user_pour_prompt(texte_natif)
    messages: list[dict[str, Any]] = [
        {'role': 'system', 'content': prompt_systeme},
        {
            'role': 'user',
            'content': contenu_user,
            'images': images_b64,
        },
    ]

    params_modele = _parametres_ollama_pour_modele(modele)
    format_ollama = params_modele.pop('format', 'json')
    options_ollama: dict[str, Any] = dict(params_modele)

    payload: dict[str, Any] = {
        'model': modele,
        'messages': messages,
        'format': format_ollama,
        'stream': False,
        'options': options_ollama,

        'keep_alive': KEEP_ALIVE_OLLAMA,
    }

    if _famille_modele(modele) in ('qwen', 'qianfan'):
        payload['think'] = False

    resp = requests.post(
        f'{base_url}/api/chat',
        json=payload,
        timeout=timeout,
    )
    if resp.status_code != 200:
        raise RuntimeError(
            f'Ollama HTTP {resp.status_code} : {resp.text[:200]}'
        )
    data = resp.json()
    if isinstance(data, dict):

        done_reason_brut = data.get('done_reason')
        done_reason = (
            str(done_reason_brut).strip().lower()
            if isinstance(done_reason_brut, str) and done_reason_brut.strip()
            else None
        )
        msg = data.get('message') or {}
        if isinstance(msg, dict):
            return ReponseOllama(
                str(msg.get('content') or ''), done_reason=done_reason,
            )
    return ReponseOllama('')

def _appel_ollama(
    base_url: str,
    modele: str,
    prompt_systeme: str,
    texte_natif: str,
    images_b64: list[str],
    timeout: float,
) -> str:
    """Documentation retirée de la version publique."""
    derniere_exc: BaseException | None = None
    tentative_max = 1 + len(_BACKOFFS_APPEL_OLLAMA_S)
    for num_tentative in range(tentative_max):
        try:
            return _appel_ollama_une_fois(
                base_url=base_url,
                modele=modele,
                prompt_systeme=prompt_systeme,
                texte_natif=texte_natif,
                images_b64=images_b64,
                timeout=timeout,
            )
        except Exception as exc:  # noqa: BLE001
            derniere_exc = exc
            if not _est_erreur_reseau_transitoire(exc):

                raise
            if num_tentative >= tentative_max - 1:

                break
            backoff = _BACKOFFS_APPEL_OLLAMA_S[num_tentative]
            logging.info(
                "_appel_ollama: erreur reseau transitoire (tentative %d/%d, "
                "type=%s). Retry dans %.1fs. Detail: %s",
                num_tentative + 1, tentative_max,
                type(exc).__name__, backoff, exc,
            )
            time.sleep(backoff)

    raise RuntimeError(
        f"Ollama indisponible apres {tentative_max} tentatives "
        f"(derniere erreur : {type(derniere_exc).__name__} : {derniere_exc})"
    ) from derniere_exc

def _appel_llama_cpp(
    base_url: str,
    modele: str,
    prompt_systeme: str,
    texte_natif: str,
    images_b64: list[str],
    timeout: float,
) -> str:
    """Documentation retirée de la version publique."""
    contenu_user: list[dict[str, Any]] = [
        {'type': 'text', 'text': _texte_user_pour_prompt(texte_natif)}
    ]
    for b64 in images_b64:
        contenu_user.append(
            {
                'type': 'image_url',
                'image_url': {'url': f'data:image/jpeg;base64,{b64}'},
            }
        )
    messages = [
        {'role': 'system', 'content': prompt_systeme},
        {'role': 'user', 'content': contenu_user},
    ]

    params_modele = _parametres_ollama_pour_modele(modele)
    temperature = params_modele.get('temperature', 0.0)
    max_tokens = params_modele.get(
        'num_predict', _MAX_TOKENS_FALLBACK_LLAMA_CPP_DEFAUT
    )

    resp = requests.post(
        f'{base_url}/v1/chat/completions',
        json={
            'model': modele or 'gemma',
            'messages': messages,
            'temperature': temperature,
            'max_tokens': max_tokens,
            'response_format': {'type': 'json_object'},
        },
        timeout=timeout,
    )
    if resp.status_code != 200:
        raise RuntimeError(
            f'llama-server HTTP {resp.status_code} : {resp.text[:200]}'
        )
    data = resp.json()
    if isinstance(data, dict):
        choices = data.get('choices') or []
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get('message') or {}
            if isinstance(msg, dict):
                return str(msg.get('content') or '')
    return ''

def _texte_user_pour_prompt(texte_natif: str) -> str:
    """Documentation retirée de la version publique."""
    if texte_natif:
        return (
            "Voici le texte natif extrait du PDF (peut etre incomplet "
            "ou truncate) :\n---\n"
            + texte_natif[:6000]
            + "\n---\nAnalyse egalement les images des pages fournies et "
            "retourne le JSON demande."
        )
    return (
        "Voici les images des pages du decompte a analyser. Retourne "
        "le JSON demande par le systeme."
    )

def _pdf_vers_donnees_multimodales(
    chemin_pdf: str,
    image_scale: float = 1.5,
) -> tuple[list[str], str, int]:
    """Documentation retirée de la version publique."""

    texte_natif = ''
    try:
        import pdfplumber  # noqa: PLC0415

        with pdfplumber.open(chemin_pdf) as pdf:
            morceaux = []
            for page in pdf.pages[:10]:
                texte_page = page.extract_text() or ''
                if texte_page.strip():
                    morceaux.append(texte_page)
            texte_natif = '\n\n'.join(morceaux).strip()
    except Exception as exc:  # noqa: BLE001
        logging.info("pdfplumber indisponible ou echec : %s", exc)

    images_b64: list[str] = []
    nb_pages = 0
    try:
        import pypdfium2  # noqa: PLC0415

        pdf = pypdfium2.PdfDocument(chemin_pdf)
        nb_pages = len(pdf)
        max_pages = min(nb_pages, 5)

        try:
            scale_effectif = float(image_scale)
        except (TypeError, ValueError):
            scale_effectif = 1.5
        if scale_effectif <= 0:
            scale_effectif = 1.5
        if scale_effectif > 4.0:
            scale_effectif = 4.0
        for i in range(max_pages):
            page = pdf[i]
            image = page.render(scale=scale_effectif).to_pil()
            import io  # noqa: PLC0415

            buf = io.BytesIO()
            image.save(buf, format='JPEG', quality=85)
            b64 = base64.b64encode(buf.getvalue()).decode('ascii')
            images_b64.append(b64)
        pdf.close()
    except Exception as exc:  # noqa: BLE001
        logging.warning("pypdfium2 indisponible ou echec : %s", exc)
        raise

    return images_b64, texte_natif, nb_pages

def _extraire_depuis_json(
    texte_reponse: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Documentation retirée de la version publique."""
    if not texte_reponse:
        return ([], {})

    texte = texte_reponse.strip()
    texte = re.sub(r'^```(?:json)?', '', texte).strip()
    texte = re.sub(r'```$', '', texte).strip()

    try:
        data = json.loads(texte)
    except json.JSONDecodeError:
        match = re.search(r'\{.*\}', texte, re.DOTALL)
        if not match:
            return ([], {})
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return ([], {})

    if not isinstance(data, dict):
        return ([], {})

    lignes_brutes = data.get('lignes', [])
    meta_brute = data.get('meta', {})
    meta: dict[str, Any] = meta_brute if isinstance(meta_brute, dict) else {}

    resultat: list[dict[str, Any]] = []
    for item in lignes_brutes:
        if not isinstance(item, dict):
            continue
        try:
            montant_total = float(item.get('montant_total_syndic_euros') or 0)
            quote_part = float(item.get('quote_part_locataire_euros') or 0)
        except (TypeError, ValueError):
            continue
        poste_libelle = str(item.get('poste') or '').strip()
        if not poste_libelle and not quote_part and not montant_total:
            continue

        poste_parent = str(item.get('poste_parent') or '').strip()
        recuperable_raw = item.get('recuperable', True)
        if isinstance(recuperable_raw, str):
            recuperable = recuperable_raw.strip().lower() in (
                'true',
                '1',
                'yes',
                'oui',
            )
        else:
            recuperable = bool(recuperable_raw)
        source_col = str(item.get('source_colonne_recuperable') or '').strip()

        poste_standard = item.get('poste_standard')
        if poste_standard == 'null' or not poste_standard:
            poste_standard = None
        elif (
            isinstance(poste_standard, str)
            and poste_standard not in POSTES_GEMMA_STANDARDS
        ):

            poste_standard = None

        resultat.append(
            {
                'poste': poste_libelle,
                'poste_standard': poste_standard,
                'poste_parent': poste_parent,
                'montant_total_syndic_euros': round(montant_total, 2),
                'quote_part_locataire_euros': round(quote_part, 2),
                'recuperable': recuperable,
                'source_colonne_recuperable': source_col,
                'confiance': 1.0,
            }
        )
    return (resultat, meta)

_processus_llama: subprocess.Popen | None = None
_verrou_processus = threading.Lock()

def _port_est_utilise(host: str, port: int) -> bool:
    """Documentation retirée de la version publique."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        try:
            sock.connect((host, port))
            return True
        except (OSError, socket.timeout):
            return False

def demarrer_llama_server(
    code_modele: str = 'e2b',
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT_LLAMA_CPP,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    global _processus_llama

    with _verrou_processus:

        if _port_est_utilise(host, port):
            logging.info(
                "Gemma : llama-server deja actif sur %s:%d (rien a faire).",
                host,
                port,
            )
            return {
                'statut': 'deja_actif',
                'pid': None,
                'message': f'llama-server deja en ecoute sur {host}:{port}',
            }

        if not CHEMIN_LLAMA_SERVER.exists():
            msg = (
                "llama-server.exe introuvable — lancer scripts/install_gemma.ps1 "
                "pour installer les binaires."
            )
            logging.info("Gemma : %s", msg)
            return {'statut': 'echec', 'pid': None, 'message': msg}

        chemin_modele = resoudre_chemin_modele(code_modele)
        if not chemin_modele:
            msg = (
                f"Modele Gemma '{code_modele}' introuvable dans "
                f"{_DIR_MODELS} — relancer scripts/install_gemma.ps1."
            )
            logging.info("Gemma : %s", msg)
            return {'statut': 'echec', 'pid': None, 'message': msg}

        cmd = [
            str(CHEMIN_LLAMA_SERVER),
            '-m', chemin_modele,
            '--host', host,
            '--port', str(port),
            '-c', '4096',
        ]
        try:
            creationflags = 0
            if sys.platform.startswith('win'):

                creationflags = 0x08000000
            _processus_llama = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=creationflags,
                cwd=str(_DIR_LLAMA),
            )
            atexit.register(arreter_llama_server)
            logging.info(
                "Gemma : llama-server lance (pid=%s, modele=%s, port=%d)",
                _processus_llama.pid,
                code_modele,
                port,
            )
            return {
                'statut': 'demarre',
                'pid': _processus_llama.pid,
                'message': f'llama-server lance sur {host}:{port}',
            }
        except Exception as exc:  # noqa: BLE001
            logging.warning("Gemma : echec du lancement subprocess : %s", exc)
            _processus_llama = None
            return {
                'statut': 'echec',
                'pid': None,
                'message': f'Impossible de lancer llama-server : {exc}',
            }

def arreter_llama_server() -> None:
    """Documentation retirée de la version publique."""
    global _processus_llama
    with _verrou_processus:
        if _processus_llama is None:
            return
        if _processus_llama.poll() is None:
            try:
                _processus_llama.terminate()
                try:
                    _processus_llama.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    _processus_llama.kill()
                logging.info(
                    "Gemma : llama-server arrete proprement (pid=%s).",
                    _processus_llama.pid,
                )
            except Exception as exc:  # noqa: BLE001
                logging.warning("Gemma : erreur a l'arret : %s", exc)
        _processus_llama = None
