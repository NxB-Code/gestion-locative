"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging
import os
import re
from typing import Any

SEUIL_CHARS_PAR_PAGE = 100

MAX_PAGES_ANALYSEES = 10

_PATTERN_CHARS_SIGNIFICATIFS = re.compile(r"[0-9A-Za-zÀ-ÿ.,;:!?()\[\]{}'\"@#%&+=/\-]")

def _compter_chars_significatifs(texte: str) -> int:
    """Documentation retirée de la version publique."""
    if not texte:
        return 0
    return sum(1 for _ in _PATTERN_CHARS_SIGNIFICATIFS.finditer(texte))

def analyser_extractibilite_pdf(chemin_pdf: str) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    resultat_defaut: dict[str, Any] = {
        'nb_pages': 0,
        'nb_chars_total': 0,
        'nb_chars_par_page': [],
        'moyenne_chars_par_page': 0.0,
        'est_scan_degrade': False,
        'raison': 'non analyse',
        'erreur': None,
    }

    if not chemin_pdf or not os.path.isfile(chemin_pdf):
        resultat_defaut['erreur'] = f"Fichier introuvable : {chemin_pdf!r}"
        resultat_defaut['raison'] = 'fichier_introuvable'
        return resultat_defaut

    extension = os.path.splitext(chemin_pdf)[1].lower()
    if extension != '.pdf':
        resultat_defaut['raison'] = 'non_pdf'
        return resultat_defaut

    try:
        import pdfplumber  # noqa: PLC0415
    except ImportError as exc:
        logging.warning("scan_detector : pdfplumber indisponible (%s)", exc)
        resultat_defaut['erreur'] = f"pdfplumber indisponible : {exc}"
        resultat_defaut['raison'] = 'pdfplumber_indisponible'
        return resultat_defaut

    chars_par_page: list[int] = []
    try:
        with pdfplumber.open(chemin_pdf) as pdf:
            pages = pdf.pages[:MAX_PAGES_ANALYSEES]
            for page in pages:
                try:
                    texte_page = page.extract_text() or ''
                except Exception as exc_page:  # noqa: BLE001
                    logging.info(
                        "scan_detector : extraction page impossible (%s)",
                        exc_page,
                    )
                    texte_page = ''
                chars_par_page.append(_compter_chars_significatifs(texte_page))
    except Exception as exc:  # noqa: BLE001
        logging.warning("scan_detector : echec ouverture PDF (%s)", exc)
        resultat_defaut['erreur'] = f"echec ouverture PDF : {exc}"
        resultat_defaut['raison'] = 'echec_ouverture'
        return resultat_defaut

    nb_pages = len(chars_par_page)
    nb_chars_total = sum(chars_par_page)
    if nb_pages == 0:
        moyenne = 0.0
    else:
        moyenne = nb_chars_total / nb_pages

    est_scan_degrade = (nb_pages > 0) and (moyenne < SEUIL_CHARS_PAR_PAGE)

    if nb_pages == 0:
        raison = 'pdf_vide'
    elif est_scan_degrade:
        raison = (
            f'scan_degrade (moyenne {moyenne:.1f} chars/page < '
            f'seuil {SEUIL_CHARS_PAR_PAGE})'
        )
    else:
        raison = (
            f'pdf_natif (moyenne {moyenne:.1f} chars/page >= '
            f'seuil {SEUIL_CHARS_PAR_PAGE})'
        )

    return {
        'nb_pages': nb_pages,
        'nb_chars_total': nb_chars_total,
        'nb_chars_par_page': chars_par_page,
        'moyenne_chars_par_page': moyenne,
        'est_scan_degrade': est_scan_degrade,
        'raison': raison,
        'erreur': None,
    }
