"""Documentation retirée de la version publique."""
from __future__ import annotations

import argparse
import io
import logging
import os
import shutil
import sqlite3
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

_TESSERACT_PATH_WINDOWS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
CONFIRM_WRITE_ENV = "L1_CONFIRM_WRITE"

def _confirmer_ecriture_l1() -> bool:
    """Documentation retirée de la version publique."""
    if os.environ.get(CONFIRM_WRITE_ENV) == "YES":
        return True
    print(
        "[L1-GUARD] Script write-capable bloque. "
        f"Relancer avec {CONFIRM_WRITE_ENV}=YES uniquement dans le contexte prevu.",
        file=sys.stderr,
    )
    return False

_POPPLER_BIN_PATH: str | None = None

def _configurer_poppler() -> str | None:
    """Documentation retirée de la version publique."""
    import glob as _glob

    candidats_glob = [
        r"C:\poppler\poppler-24.08.0\Library\bin",
        r"C:\poppler\*\Library\bin",
        r"C:\Program Files\poppler\*\Library\bin",
        r"C:\Program Files\poppler-*\Library\bin",
    ]

    for motif in candidats_glob:

        if "*" in motif:
            correspondances = _glob.glob(motif)
        else:
            correspondances = [motif] if os.path.isdir(motif) else []

        for dossier in sorted(correspondances, reverse=True):
            pdftoppm = os.path.join(dossier, "pdftoppm.exe")
            if os.path.isfile(pdftoppm):
                return dossier

    if shutil.which("pdftoppm") is not None:

        return None

    return None

def _configurer_pytesseract() -> str | None:
    """Documentation retirée de la version publique."""
    import pytesseract

    if shutil.which("tesseract") is None:

        if os.path.isfile(_TESSERACT_PATH_WINDOWS):
            pytesseract.pytesseract.tesseract_cmd = _TESSERACT_PATH_WINDOWS
        else:
            logging.error(
                "Tesseract introuvable : ni dans le PATH ni au chemin absolu "
                f"{_TESSERACT_PATH_WINDOWS}. Installer Tesseract ou ajuster "
                "le chemin dans _configurer_pytesseract()."
            )
            return None

    try:
        return str(pytesseract.get_tesseract_version())
    except Exception as e:
        logging.error(f"Tesseract détecté mais get_tesseract_version() échoue : {e}")
        return None

TIMEOUT_SECONDES = 60

LANG_OCR = "fra+eng"

MAX_CARACTERES = 500_000

def _normaliser_texte(texte: str) -> str:
    """Documentation retirée de la version publique."""
    if not texte:
        return ""

    import re
    texte = re.sub(r"[ \t\f\v]+", " ", texte)
    texte = re.sub(r"\n{3,}", "\n\n", texte)
    texte = texte.strip()
    if len(texte) > MAX_CARACTERES:
        texte = texte[:MAX_CARACTERES]
    return texte

def _extraire_pdf(chemin: str) -> tuple[str, str]:
    """Documentation retirée de la version publique."""
    import pdfplumber

    texte_natif = ""
    try:
        with pdfplumber.open(chemin) as pdf:
            morceaux = []
            for page in pdf.pages:
                t = page.extract_text() or ""
                morceaux.append(t)
        texte_natif = "\n\n".join(morceaux).strip()
    except Exception as e:
        logging.debug(f"pdfplumber échec sur {chemin} : {e}")
        texte_natif = ""

    if len(texte_natif) >= 200:
        return _normaliser_texte(texte_natif), "pdf_natif"

    try:
        from pdf2image import convert_from_path
        import pytesseract

        images = convert_from_path(chemin, dpi=200, poppler_path=_POPPLER_BIN_PATH)
        textes_ocr = []
        for img in images:
            t = pytesseract.image_to_string(img, lang=LANG_OCR) or ""
            textes_ocr.append(t)
        texte_ocr = "\n\n".join(textes_ocr).strip()

        if texte_natif:
            texte = (texte_natif + "\n\n" + texte_ocr).strip()
            return _normaliser_texte(texte), "pdf_mixte"
        return _normaliser_texte(texte_ocr), "pdf_ocr"
    except Exception as e:
        logging.debug(f"OCR PDF échec sur {chemin} : {e}")
        if texte_natif:
            return _normaliser_texte(texte_natif), "pdf_natif"
        raise

def _extraire_image(chemin: str) -> tuple[str, str]:
    """Documentation retirée de la version publique."""
    from PIL import Image
    import pytesseract
    with Image.open(chemin) as img:
        texte = pytesseract.image_to_string(img, lang=LANG_OCR) or ""
    return _normaliser_texte(texte), "image_ocr"

def _extraire_docx(chemin: str) -> tuple[str, str]:
    """Documentation retirée de la version publique."""
    import docx
    doc = docx.Document(chemin)
    morceaux = [p.text for p in doc.paragraphs if p.text]

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text:
                    morceaux.append(cell.text)
    return _normaliser_texte("\n".join(morceaux)), "docx"

def _extraire_xlsx(chemin: str) -> tuple[str, str]:
    """Documentation retirée de la version publique."""
    import openpyxl
    wb = openpyxl.load_workbook(chemin, data_only=True, read_only=True)
    morceaux = []
    for sheet in wb.worksheets:
        morceaux.append(f"[{sheet.title}]")
        for row in sheet.iter_rows(values_only=True):
            cells = [str(c) for c in row if c is not None and str(c).strip()]
            if cells:
                morceaux.append(" | ".join(cells))
    try:
        wb.close()
    except Exception:
        pass
    return _normaliser_texte("\n".join(morceaux)), "xlsx"

def _extraire_texte_brut(chemin: str) -> tuple[str, str]:
    """Documentation retirée de la version publique."""
    encodings = ["utf-8", "latin-1", "cp1252"]
    for enc in encodings:
        try:
            with open(chemin, "r", encoding=enc, errors="replace") as f:
                contenu = f.read()
            return _normaliser_texte(contenu), f"texte_brut_{enc}"
        except Exception:
            continue
    return "", "echec"

def extraire_texte_document(chemin: str) -> tuple[str, str]:
    """Documentation retirée de la version publique."""
    if not os.path.isfile(chemin):
        raise FileNotFoundError(f"Fichier introuvable : {chemin}")

    ext = Path(chemin).suffix.lower().lstrip(".")

    if ext == "pdf":
        return _extraire_pdf(chemin)
    if ext in ("jpg", "jpeg", "png", "gif", "webp", "bmp", "tiff", "tif"):
        return _extraire_image(chemin)
    if ext in ("docx", "doc"):

        if ext == "docx":
            return _extraire_docx(chemin)
        raise RuntimeError(f"Format .doc non supporté (convertir en .docx) : {chemin}")
    if ext in ("xlsx", "xlsm"):
        return _extraire_xlsx(chemin)
    if ext in ("txt", "csv", "md", "log"):
        return _extraire_texte_brut(chemin)

    return _extraire_texte_brut(chemin)

def _lister_documents_a_traiter(conn, limit: int | None = None) -> list[sqlite3.Row]:
    """Documentation retirée de la version publique."""
    sql = """
        SELECT id_document, nom_fichier, chemin_fichier_absolu, type_document
        FROM documents
        WHERE chemin_fichier_absolu IS NOT NULL
          AND TRIM(chemin_fichier_absolu) != ''
          AND (ocr_texte_integral IS NULL OR TRIM(ocr_texte_integral) = '')
        ORDER BY id_document
    """
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()

def _mettre_a_jour_document(conn, id_document: str, texte: str) -> None:
    """Documentation retirée de la version publique."""
    now_iso = datetime.now().isoformat(timespec="seconds")
    conn.execute(
        """
        UPDATE documents
        SET ocr_texte_integral = ?,
            date_ocr = ?
        WHERE id_document = ?
        """,
        (texte, now_iso, id_document),
    )

def _assurer_colonne_date_ocr(conn) -> None:
    """Documentation retirée de la version publique."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(documents)").fetchall()]
    if "date_ocr" not in cols:
        conn.execute("ALTER TABLE documents ADD COLUMN date_ocr TEXT DEFAULT ''")

def executer_batch(
    db_path: str | None = None,
    limit: int | None = None,
    rebuild_fts: bool = False,
    rapport_path: str | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    from db.core import DB_PATH as _DB_PATH

    db_path = db_path or _DB_PATH
    if not os.path.isfile(db_path):
        raise FileNotFoundError(f"Base SQLite introuvable : {db_path}")

    version_tess = _configurer_pytesseract()
    if version_tess:
        logging.info(f"Tesseract détecté : version {version_tess}")
    else:
        logging.warning(
            "Tesseract introuvable : extraction PDF natif / DOCX / XLSX / "
            "texte brut fonctionne, mais OCR scannés / images échouera."
        )

    global _POPPLER_BIN_PATH
    _POPPLER_BIN_PATH = _configurer_poppler()
    if _POPPLER_BIN_PATH is not None:
        logging.info(f"Poppler détecté : {_POPPLER_BIN_PATH}")
    elif shutil.which("pdftoppm") is not None:
        logging.info("Poppler détecté : pdftoppm trouvé dans le PATH système.")
    else:
        logging.warning(
            "Poppler non trouvé : PDFs scannés skippés (fallback vers "
            "pdfplumber natif uniquement). Installer poppler dans le PATH "
            "ou à l'un des emplacements standards pour activer l'OCR."
        )

    debut = time.time()
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    _assurer_colonne_date_ocr(conn)
    conn.commit()

    docs = _lister_documents_a_traiter(conn, limit=limit)
    total = len(docs)
    logging.info(f"Batch OCR : {total} document(s) à traiter.")

    stats = {
        "total": total,
        "traites": 0,
        "succes": 0,
        "echecs": 0,
        "timeouts": 0,
        "methodes": {},
        "taille_texte_total": 0,
        "erreurs": [],
        "duree_secondes": 0,
        "tesseract_version": version_tess,
        "db_path": db_path,
    }

    for i, doc in enumerate(docs, start=1):
        id_doc = doc["id_document"]
        chemin = (doc["chemin_fichier_absolu"] or "").strip()
        if not chemin or not os.path.isfile(chemin):
            stats["echecs"] += 1
            stats["erreurs"].append({
                "id_document": id_doc,
                "erreur": f"Fichier introuvable : {chemin}",
            })

            try:
                _mettre_a_jour_document(conn, id_doc, "[FICHIER_INTROUVABLE]")
                conn.commit()
            except Exception:
                pass
            continue

        stats["traites"] += 1
        t0 = time.time()
        try:

            texte, methode = extraire_texte_document(chemin)
            dt = time.time() - t0

            if dt > TIMEOUT_SECONDES:
                stats["timeouts"] += 1
                logging.warning(
                    f"[{i}/{total}] TIMEOUT {dt:.1f}s — {id_doc} ({chemin})"
                )

            if not texte.strip():
                texte = "[TEXTE_VIDE]"
                stats["echecs"] += 1
            else:
                stats["succes"] += 1
                stats["taille_texte_total"] += len(texte)
                stats["methodes"][methode] = stats["methodes"].get(methode, 0) + 1

            _mettre_a_jour_document(conn, id_doc, texte)
            conn.commit()

            if i % 20 == 0 or i == total:
                logging.info(
                    f"[{i}/{total}] {id_doc} · {methode} · {dt:.1f}s · "
                    f"{len(texte)} car. — OK ({stats['succes']} succès / "
                    f"{stats['echecs']} échecs)"
                )

        except Exception as e:
            dt = time.time() - t0
            stats["echecs"] += 1
            stats["erreurs"].append({
                "id_document": id_doc,
                "chemin": chemin,
                "erreur": str(e),
                "trace": traceback.format_exc(limit=3),
            })

            try:
                _mettre_a_jour_document(conn, id_doc, f"[OCR_ECHEC:{type(e).__name__}]")
                conn.commit()
            except Exception:
                pass
            logging.warning(
                f"[{i}/{total}] ÉCHEC — {id_doc} ({dt:.1f}s) : {e}"
            )

    stats["duree_secondes"] = round(time.time() - debut, 1)

    if rebuild_fts:
        try:
            conn.execute(
                "INSERT INTO documents_fts(documents_fts) VALUES('rebuild')"
            )
            conn.commit()
            nb_fts = conn.execute(
                "SELECT COUNT(*) FROM documents_fts"
            ).fetchone()[0]
            stats["fts_reconstruit"] = True
            stats["nb_documents_fts"] = int(nb_fts)
            logging.info(f"Index FTS5 reconstruit : {nb_fts} document(s).")
        except Exception as e:
            stats["fts_reconstruit"] = False
            stats["erreur_rebuild_fts"] = str(e)
            logging.warning(f"Rebuild FTS5 échoué : {e}")

    conn.close()

    if rapport_path is None:
        project_root = os.path.dirname(_BASE_DIR)
        imports_dir = os.path.join(project_root, "Imports")
        os.makedirs(imports_dir, exist_ok=True)
        rapport_path = os.path.join(
            imports_dir,
            f"Rapport_OCR_FTS5_{datetime.now().strftime('%Y-%m-%d')}.md",
        )
    _ecrire_rapport(rapport_path, stats)

    return stats

def _ecrire_rapport(chemin: str, stats: dict) -> None:
    """Documentation retirée de la version publique."""
    taille_moy = 0
    if stats["succes"]:
        taille_moy = stats["taille_texte_total"] // stats["succes"]

    lignes = [
        f"# Rapport OCR + FTS5 — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## Contexte",
        "",
        f"- Base : `{stats['db_path']}`",
        f"- Tesseract : `{stats.get('tesseract_version') or '(non détecté)'}`",
        f"- Langue OCR : `{LANG_OCR}`",
        f"- Timeout par doc : `{TIMEOUT_SECONDES}s`",
        "",
        "## Résultats",
        "",
        f"- Total à traiter : **{stats['total']}**",
        f"- Traités : **{stats['traites']}**",
        f"- Succès : **{stats['succes']}**",
        f"- Échecs : **{stats['echecs']}**",
        f"- Timeouts : **{stats['timeouts']}**",
        f"- Taille texte moyenne : **{taille_moy}** caractères",
        f"- Durée totale : **{stats['duree_secondes']}s** "
        f"({stats['duree_secondes']/60:.1f} min)",
        "",
        "## Méthodes d'extraction utilisées",
        "",
    ]
    for m, n in sorted(stats["methodes"].items(), key=lambda x: -x[1]):
        lignes.append(f"- `{m}` : {n}")
    lignes.append("")

    if stats.get("fts_reconstruit") is not None:
        lignes.extend([
            "## Index FTS5",
            "",
            f"- Rebuild : `{stats.get('fts_reconstruit')}`",
            f"- Documents indexés : {stats.get('nb_documents_fts', 'N/A')}",
            "",
        ])

    if stats["erreurs"]:
        lignes.extend(["## Échecs (détail)", ""])
        for e in stats["erreurs"][:50]:
            lignes.append(
                f"- `{e['id_document']}` — {e.get('erreur', 'inconnu')}"
            )
        if len(stats["erreurs"]) > 50:
            lignes.append(f"- … et {len(stats['erreurs']) - 50} autre(s).")
        lignes.append("")

    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\n".join(lignes))

    logging.info(f"Rapport écrit : {chemin}")

def _configurer_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s  %(message)s",
        datefmt="%H:%M:%S",
    )

def main(argv: list[str] | None = None) -> int:
    _configurer_logging()
    parser = argparse.ArgumentParser(
        description="Batch OCR + extraction texte pour Mission P5 C1 (DEC-023)"
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Nombre max de documents à traiter (test). Défaut : tous."
    )
    parser.add_argument(
        "--rebuild-fts", action="store_true",
        help="Reconstruit intégralement l'index FTS5 après le batch."
    )
    parser.add_argument(
        "--db", type=str, default=None,
        help="Chemin explicite de la base SQLite. Défaut : db.core.DB_PATH."
    )
    parser.add_argument(
        "--rapport", type=str, default=None,
        help="Chemin du rapport Markdown. Défaut : Imports/Rapport_OCR_FTS5_<date>.md."
    )
    args = parser.parse_args(argv)

    if not _confirmer_ecriture_l1():
        return 2

    try:
        stats = executer_batch(
            db_path=args.db,
            limit=args.limit,
            rebuild_fts=args.rebuild_fts,
            rapport_path=args.rapport,
        )
    except Exception as e:
        logging.error(f"Batch interrompu : {e}")
        traceback.print_exc()
        return 2

    logging.info(
        f"Terminé : {stats['succes']}/{stats['total']} succès, "
        f"{stats['echecs']} échecs, {stats['duree_secondes']}s."
    )
    return 0 if stats["echecs"] == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
