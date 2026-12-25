"""Documentation retirée de la version publique."""
from __future__ import annotations

import base64
import io
import logging
import os
import time
from typing import Any

try:
    from services.gemma_client import (
        _detecter_ollama,
        _pdf_vers_donnees_multimodales,
        OLLAMA_BASE_URL,
    )
except ImportError:  # pragma: no cover — fallback defensif
    _detecter_ollama = None  # type: ignore[assignment]
    _pdf_vers_donnees_multimodales = None  # type: ignore[assignment]
    OLLAMA_BASE_URL = 'http://127.0.0.1:11434'

MODELE_NANONETS_OCR = 'yasserrmd/Nanonets-OCR2-3B'

MODELES_NANONETS_TOLERES = (
    'yasserrmd/Nanonets-OCR2-3B',
    'yasserrmd/nanonets-ocr2-3b',
    'nanonets-ocr2-3b',
)

TIMEOUT_NANONETS_PAR_PAGE_S = 90

MAX_PAGES_OCR = 10

SCALE_IMAGE_NANONETS = 3.0

PROMPT_NANONETS_OCR = "Transcribe this document into structured markdown."

def _trouver_modele_nanonets(modeles_disponibles: list[str] | None) -> str | None:
    """Documentation retirée de la version publique."""
    if not modeles_disponibles:
        return None
    dispo_lower = {m.lower(): m for m in modeles_disponibles if isinstance(m, str)}
    for candidat in MODELES_NANONETS_TOLERES:
        if candidat.lower() in dispo_lower:
            return dispo_lower[candidat.lower()]

        for tag_local, tag_original in dispo_lower.items():
            if tag_local.startswith(candidat.lower() + ':'):
                return tag_original
    return None

def nanonets_est_disponible(
    modeles_disponibles: list[str] | None = None,
) -> bool:
    """Documentation retirée de la version publique."""
    if modeles_disponibles is None:
        if _detecter_ollama is None:
            return False
        modeles_disponibles = _detecter_ollama()
    return _trouver_modele_nanonets(modeles_disponibles) is not None

def _rendre_pdf_en_images_b64(
    chemin_pdf: str,
    scale: float = SCALE_IMAGE_NANONETS,
    max_pages: int = MAX_PAGES_OCR,
) -> list[str]:
    """Documentation retirée de la version publique."""
    images_b64: list[str] = []
    if not os.path.isfile(chemin_pdf):
        return images_b64
    try:
        import pypdfium2  # noqa: PLC0415
    except ImportError as exc:
        logging.warning("ocr_cascade : pypdfium2 indisponible (%s)", exc)
        return images_b64

    try:
        pdf = pypdfium2.PdfDocument(chemin_pdf)
    except Exception as exc:  # noqa: BLE001
        logging.warning("ocr_cascade : echec ouverture PDF (%s)", exc)
        return images_b64

    try:
        nb_pages = len(pdf)
        n = min(nb_pages, max_pages)

        try:
            scale_effectif = float(scale)
        except (TypeError, ValueError):
            scale_effectif = SCALE_IMAGE_NANONETS
        if scale_effectif <= 0:
            scale_effectif = SCALE_IMAGE_NANONETS
        if scale_effectif > 4.0:
            scale_effectif = 4.0
        for i in range(n):
            page = pdf[i]
            image = page.render(scale=scale_effectif).to_pil()
            buf = io.BytesIO()
            image.save(buf, format='JPEG', quality=85)
            images_b64.append(base64.b64encode(buf.getvalue()).decode('ascii'))
    except Exception as exc:  # noqa: BLE001
        logging.warning("ocr_cascade : echec rendu pages (%s)", exc)
    finally:
        try:
            pdf.close()
        except Exception:  # noqa: BLE001
            pass
    return images_b64

def _appel_nanonets_ocr_page(
    base_url: str,
    modele: str,
    image_b64: str,
    timeout: float,
) -> str:
    """Documentation retirée de la version publique."""
    try:
        import requests  # noqa: PLC0415
    except ImportError as exc:

        logging.warning("ocr_cascade : requests indisponible (%s)", exc)
        raise RuntimeError("requests indisponible ; le detail est dans le journal") from exc

    messages: list[dict[str, Any]] = [
        {'role': 'system', 'content': PROMPT_NANONETS_OCR},
        {
            'role': 'user',
            'content': "Transcribe the document image into markdown.",
            'images': [image_b64],
        },
    ]
    payload = {
        'model': modele,
        'messages': messages,
        'stream': False,

        'options': {
            'temperature': 0.0,
            'num_predict': 4096,
        },
    }

    resp = requests.post(
        f'{base_url}/api/chat',
        json=payload,
        timeout=timeout,
    )
    if resp.status_code != 200:
        raise RuntimeError(
            f"Nanonets HTTP {resp.status_code} : {resp.text[:200]}"
        )
    data = resp.json()
    if isinstance(data, dict):
        msg = data.get('message') or {}
        if isinstance(msg, dict):
            return str(msg.get('content') or '')
    return ''

def transcrire_pdf_via_nanonets(
    chemin_pdf: str,
    timeout_par_page: int = TIMEOUT_NANONETS_PAR_PAGE_S,
    max_pages: int = MAX_PAGES_OCR,
    modele: str | None = None,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    t_debut = time.time()
    resultat_defaut: dict[str, Any] = {
        'statut': 'erreur',
        'markdown': '',
        'nb_pages': 0,
        'duree_ms': 0,
        'duree_par_page_ms': [],
        'erreur': None,
        'modele_utilise': None,
    }

    if _detecter_ollama is None:
        resultat_defaut['erreur'] = (
            "Module services.gemma_client indisponible."
        )
        resultat_defaut['duree_ms'] = int((time.time() - t_debut) * 1000)
        return resultat_defaut

    if modele is None:
        modeles = _detecter_ollama()
        if not modeles:
            resultat_defaut['erreur'] = (
                "Ollama n'est pas joignable pour l'OCR cascade."
            )
            resultat_defaut['duree_ms'] = int((time.time() - t_debut) * 1000)
            return resultat_defaut
        modele_trouve = _trouver_modele_nanonets(modeles)
        if modele_trouve is None:
            resultat_defaut['erreur'] = (
                f"Modele Nanonets ({MODELE_NANONETS_OCR}) non disponible "
                "localement. Le scan ne peut pas etre transcrit en cascade."
            )
            resultat_defaut['duree_ms'] = int((time.time() - t_debut) * 1000)
            return resultat_defaut
        modele_utilise = modele_trouve
    else:
        modele_utilise = modele
    resultat_defaut['modele_utilise'] = modele_utilise

    images = _rendre_pdf_en_images_b64(
        chemin_pdf, scale=SCALE_IMAGE_NANONETS, max_pages=max_pages,
    )
    if not images:

        logging.warning(
            "ocr_cascade : rendu PDF echoue ou fichier vide (%r)", chemin_pdf,
        )
        resultat_defaut['erreur'] = (
            "Rendu PDF echoue ou fichier vide ; le detail est dans le journal"
        )
        resultat_defaut['duree_ms'] = int((time.time() - t_debut) * 1000)
        return resultat_defaut

    morceaux_markdown: list[str] = []
    durees_par_page: list[int] = []
    erreur_page: str | None = None
    for idx, image_b64 in enumerate(images, start=1):
        t_page = time.time()
        try:
            contenu = _appel_nanonets_ocr_page(
                base_url=OLLAMA_BASE_URL,
                modele=modele_utilise,
                image_b64=image_b64,
                timeout=float(timeout_par_page),
            )
            if contenu:
                morceaux_markdown.append(
                    f"<!-- Page {idx} -->\n{contenu.strip()}"
                )
        except Exception as exc:  # noqa: BLE001
            erreur_page = f"page {idx} : echec de l'OCR ; le detail est dans le journal"
            logging.warning(
                "ocr_cascade : echec OCR page %d (%s)", idx, exc,
            )

        durees_par_page.append(int((time.time() - t_page) * 1000))

    markdown_complet = '\n\n'.join(morceaux_markdown).strip()
    duree_totale = int((time.time() - t_debut) * 1000)

    if not markdown_complet:
        return {
            'statut': 'erreur',
            'markdown': '',
            'nb_pages': len(images),
            'duree_ms': duree_totale,
            'duree_par_page_ms': durees_par_page,
            'erreur': (
                f"Aucune page transcrite (derniere erreur : {erreur_page})"
                if erreur_page else
                "Aucune page transcrite (reponses vides)."
            ),
            'modele_utilise': modele_utilise,
        }

    return {
        'statut': 'ok',
        'markdown': markdown_complet,
        'nb_pages': len(images),
        'duree_ms': duree_totale,
        'duree_par_page_ms': durees_par_page,
        'erreur': erreur_page,
        'modele_utilise': modele_utilise,
    }
