"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

@pytest.fixture
def db_documents_modes(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ("SOC-MODES", "SCI Modes"),
        )
        conn.execute(
            """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
               VALUES (?, ?, ?, ?, ?)""",
            ("BIEN-MODES", "SOC-MODES", "10 rue des modes", 42.0, 70000),
        )
        conn.execute(
            """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte)
               VALUES (?, ?, ?)""",
            ("LOC-MODES", "Locataire Modes", "BIEN-MODES"),
        )

        exp_10j = (date.today() + timedelta(days=10)).isoformat()
        docs = [

            ("DOC-MODE-NORMAL", "bien", "BIEN-MODES", "Bail", "normal.pdf", "normal.pdf",
             "2026-01-15", "", 2026, 0, "Valide", "uploads/2026/normal.pdf", "",
             "ocr present", "2026-01-16", "2026-01-16T10:00:00"),

            ("DOC-MODE-EXP", "bien", "BIEN-MODES", "Assurance", "exp.pdf", "exp.pdf",
             "2026-01-01", exp_10j, 2026, 0, "A renouveler", "uploads/2026/exp.pdf", "",
             "ocr exp", "2026-01-01", "2026-01-01T10:00:00"),

            ("DOC-MODE-SANSDATE", "bien", "BIEN-MODES", "Facture", "sd.pdf", "sd.pdf",
             "2026-02-01", "", None, 0, "Valide", "uploads/2026/sd.pdf", "",
             "ocr sd", "2026-02-02", "2026-02-02T10:00:00"),

            ("DOC-MODE-SANSOCR", "bien", "BIEN-MODES", "Facture", "so.pdf", "so.pdf",
             "2026-02-10", "", 2026, 0, "Valide", "uploads/2026/so.pdf", "",
             "", "", "2026-02-10T10:00:00"),

            ("DOC-MODE-ORPHAN", "bien", "BIEN-INEX", "Autre", "orphan.pdf", "orphan.pdf",
             "2026-03-01", "", 2026, 0, "Valide", "uploads/2026/orphan.pdf", "",
             "ocr orphan", "2026-03-02", "2026-03-02T10:00:00"),

            ("DOC-MODE-NNOK", "document", "GEN", "Autre", "nn.pdf", "nn.pdf",
             "2026-03-05", "", 2026, 0, "Valide", "", "C:/imports/nn.pdf",
             "ocr nn", "2026-03-06", "2026-03-06T10:00:00"),

            ("DOC-MODE-ARCHCOL", "bien", "BIEN-MODES", "Facture", "arc.pdf", "arc.pdf",
             "2025-12-01", "", 2025, 1, "Valide", "uploads/2025/arc.pdf", "",
             "ocr arc", "2025-12-02", "2025-12-02T10:00:00"),

            ("DOC-MODE-ARCHLEG", "bien", "BIEN-MODES", "Facture", "archleg.pdf", "archleg.pdf",
             "2025-11-01", "", 2025, 0, "Archive", "uploads/2025/archleg.pdf", "",
             "ocr archleg", "2025-11-02", "2025-11-02T10:00:00"),
        ]
        for doc in docs:
            conn.execute(
                """INSERT OR REPLACE INTO documents
                   (id_document, type_entite, id_entite, type_document, nom_fichier, nom_affiche,
                    date_emission, date_expiration, annee_document, archive, statut,
                    chemin_fichier, chemin_fichier_absolu, ocr_texte_integral, date_ocr, date_indexation)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                doc,
            )

        conn.execute(
            "INSERT OR IGNORE INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
            ("DOC-MODE-NNOK", "BIEN-MODES", "direct"),
        )

        conn.execute(
            """INSERT INTO documents_locataire
               (id_locataire, categorie, nom_fichier, chemin_fichier, date_ajout, notes, archive)
               VALUES (?, ?, ?, ?, ?, ?, 0)""",
            ("LOC-MODES", "autre", "dl-source.pdf", "uploads/loc/dl-source.pdf", "2026-03-10 10:00:00", "dl",),
        )
        conn.commit()
    finally:
        conn.close()
    return db_test

def _row_segment(html: str, doc_id: str) -> str:
    marker = f'data-document-row="{doc_id}"'
    assert marker in html, f"Ligne {doc_id} absente"
    return html.split(marker, 1)[1].split("</tr>", 1)[0]

def test_modes_retrocompat_archives(app_test, db_documents_modes):
    """Documentation retirée de la version publique."""
    resp_mode = app_test.get("/documents?mode=archives")
    assert resp_mode.status_code == 200
    html_mode = resp_mode.get_data(as_text=True)
    assert "DOC-MODE-ARCHCOL" in html_mode
    assert "DOC-MODE-NORMAL" not in html_mode

    resp_archive = app_test.get("/documents?archive=archives")
    assert resp_archive.status_code == 200
    html_archive = resp_archive.get_data(as_text=True)
    assert "DOC-MODE-ARCHCOL" in html_archive

    resp_legacy = app_test.get("/documents?archives=1")
    assert resp_legacy.status_code == 200
    html_legacy = resp_legacy.get_data(as_text=True)
    assert "DOC-MODE-ARCHLEG" in html_legacy
    assert "DOC-MODE-NORMAL" in html_legacy

def test_modes_anomalies_filtrent_correctement(app_test, db_documents_modes):
    """Documentation retirée de la version publique."""
    html_exp = app_test.get("/documents?mode=expirants").get_data(as_text=True)
    assert "DOC-MODE-EXP" in html_exp
    assert "DOC-MODE-NORMAL" not in html_exp

    html_sd = app_test.get("/documents?mode=sans_date").get_data(as_text=True)
    assert "DOC-MODE-SANSDATE" in html_sd
    assert "DOC-MODE-NORMAL" not in html_sd

    html_so = app_test.get("/documents?mode=sans_ocr").get_data(as_text=True)
    assert "DOC-MODE-SANSOCR" in html_so
    assert "DOC-MODE-NORMAL" not in html_so

    html_sr = app_test.get("/documents?mode=sans_rattachement").get_data(as_text=True)
    assert "DOC-MODE-ORPHAN" in html_sr
    assert "DOC-MODE-NNOK" not in html_sr
    assert "DOC-MODE-NORMAL" not in html_sr

def test_preuve_ligne_affiche_lien_et_source(app_test, db_documents_modes):
    """Documentation retirée de la version publique."""
    resp = app_test.get("/documents?mode=tous")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    row_normal = _row_segment(html, "DOC-MODE-NORMAL")
    assert "Lien: Rattachement direct" in row_normal
    assert "Source: Upload application" in row_normal

    row_n3 = _row_segment(html, "DOC-MODE-NNOK")
    assert "Lien: Liaison N-N" in row_n3
    assert "Source: Indexation niveau 3" in row_n3

    assert "Source: Fiche locataire" in html
