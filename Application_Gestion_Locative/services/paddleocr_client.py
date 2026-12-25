"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging
import time
from typing import Any

_TAGS_PADDLEOCR_CANDIDATS: list[str] = [
    'paddleocr-vl',
    'paddleocr-vl:1.5',
    'MedAIBase/PaddleOCR-VL',
    'PaddlePaddle/PaddleOCR-VL',
]

def est_disponible(modeles_ollama: list[str] | None = None) -> bool:
    """Documentation retirée de la version publique."""
    if not modeles_ollama:
        return False
    tags_norm = [t.lower() for t in modeles_ollama]
    for candidat in _TAGS_PADDLEOCR_CANDIDATS:
        if candidat.lower() in tags_norm:
            return True
    return False

def analyser_document_paddleocr(
    chemin_fichier: str,
    timeout: float = 120,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    logging.info(
        "analyser_document_paddleocr : PaddleOCR-VL indisponible sur "
        "Ollama (tag introuvable ou non GGUF). Voir paddleocr_client.py."
    )
    return {
        'statut': 'erreur',
        'erreur': (
            "PaddleOCR-VL 1.5 n'est pas disponible sur Ollama au 2026-04-22. "
            "Tag MedAIBase/PaddleOCR-VL introuvable et depot officiel "
            "PaddlePaddle/PaddleOCR-VL non compatible llama.cpp (format "
            "PaddlePaddle natif, pas GGUF). Voir services/paddleocr_client.py."
        ),
        'donnees': {},
        'duree_ms': 0,
        'runtime_utilise': None,
        'modele_utilise': None,
        'nb_pages_analysees': 0,
    }

__all__ = [
    'est_disponible',
    'analyser_document_paddleocr',
    '_TAGS_PADDLEOCR_CANDIDATS',
]
