"""Documentation retirée de la version publique."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any

from db.core import get_db_context

def lire_cache(
    hash_md5: str,
    type_document: str,
    modele: str,
) -> dict[str, Any] | None:
    """Documentation retirée de la version publique."""
    if not hash_md5 or not type_document or not modele:
        return None

    try:
        with get_db_context(commit=False) as conn:
            row = conn.execute(
                """
                SELECT hash_md5_pdf, type_document_selectionne, modele_utilise,
                       pipeline_utilise, donnees_extraction_json,
                       warnings_json, duree_ms, date_cache
                FROM cache_extraction_ia
                WHERE hash_md5_pdf = ?
                  AND type_document_selectionne = ?
                  AND modele_utilise = ?
                LIMIT 1
                """,
                (hash_md5, type_document, modele),
            ).fetchone()
    except Exception as exc:  # noqa: BLE001

        logging.warning(
            "Cache IA : echec lecture pour hash=%s type=%s modele=%s : %s",
            hash_md5[:8] if hash_md5 else '?', type_document, modele, exc,
        )
        return None

    if not row:
        return None

    try:
        donnees = json.loads(row[4]) if row[4] else {}
    except json.JSONDecodeError:
        donnees = {}
    try:
        warnings = json.loads(row[5]) if row[5] else []
    except json.JSONDecodeError:
        warnings = []

    return {
        'donnees': donnees if isinstance(donnees, dict) else {},
        'warnings': warnings if isinstance(warnings, list) else [],
        'duree_ms_cache': 0,
        'source': 'cache',
        'date_cache': row[7],
        'modele_utilise': row[2],
        'pipeline_utilise': row[3],
        'duree_ms': row[6],
    }

def ecrire_cache(
    hash_md5: str,
    type_document: str,
    modele: str,
    pipeline: str,
    donnees: dict[str, Any],
    warnings: list[Any] | None,
    duree_ms: int | None,
) -> bool:
    """Documentation retirée de la version publique."""
    if not hash_md5 or not type_document or not modele:
        return False

    try:
        donnees_json = json.dumps(
            donnees if isinstance(donnees, dict) else {},
            ensure_ascii=False,
        )
        warnings_json = json.dumps(
            warnings if isinstance(warnings, list) else [],
            ensure_ascii=False,
        )
    except (TypeError, ValueError) as exc:
        logging.warning(
            "Cache IA : serialisation JSON impossible (hash=%s) : %s",
            hash_md5[:8] if hash_md5 else '?', exc,
        )
        return False

    date_cache = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    try:
        with get_db_context(commit=True) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO cache_extraction_ia (
                    hash_md5_pdf, type_document_selectionne, modele_utilise,
                    pipeline_utilise, donnees_extraction_json, warnings_json,
                    duree_ms, date_cache
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    hash_md5, type_document, modele,
                    pipeline or 'multimodal_direct',
                    donnees_json, warnings_json,
                    int(duree_ms) if duree_ms is not None else None,
                    date_cache,
                ),
            )
        return True
    except Exception as exc:  # noqa: BLE001

        logging.warning(
            "Cache IA : echec ecriture pour hash=%s type=%s modele=%s : %s",
            hash_md5[:8] if hash_md5 else '?', type_document, modele, exc,
        )
        return False

def obtenir_modele_actif_pour_cache() -> str | None:
    """Documentation retirée de la version publique."""
    try:
        from services.gemma_client import (  # noqa: PLC0415
            _detecter_ollama,
            _selectionner_modele_ollama,
            lire_modele_selectionne,
        )
    except Exception:  # noqa: BLE001
        return None

    if (
        _detecter_ollama is None
        or _selectionner_modele_ollama is None
    ):
        return None

    selectionne = 'auto'
    if lire_modele_selectionne is not None:
        try:
            selectionne = lire_modele_selectionne() or 'auto'
        except Exception:  # noqa: BLE001
            selectionne = 'auto'

    if selectionne and selectionne.lower() != 'auto':
        return selectionne

    try:
        modeles = _detecter_ollama()
    except Exception:  # noqa: BLE001
        return None
    if not modeles:
        return None
    try:
        return _selectionner_modele_ollama(modeles, selectionne='auto')
    except Exception:  # noqa: BLE001
        return None

def purger_cache_ancien(jours_max: int = 90) -> int:
    """Documentation retirée de la version publique."""
    if jours_max <= 0:
        return 0

    seuil = (datetime.now() - timedelta(days=jours_max)).strftime(
        '%Y-%m-%d %H:%M:%S'
    )
    try:
        with get_db_context(commit=True) as conn:
            cur = conn.execute(
                "DELETE FROM cache_extraction_ia WHERE date_cache < ?",
                (seuil,),
            )
            return cur.rowcount or 0
    except Exception as exc:  # noqa: BLE001
        logging.warning("Cache IA : echec purge (seuil=%s) : %s", seuil, exc)
        return 0
