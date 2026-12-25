"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parent.parent

def _inserer_docs_test(db_path: str, nb: int = 25) -> list[str]:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    ids = []
    for i in range(nb):
        id_doc = f"TEST-DOC-{i:04d}"
        conn.execute(
            """INSERT OR IGNORE INTO documents
               (id_document, type_entite, id_entite, type_document,
                nom_fichier, archive, ocr_texte_integral)
               VALUES (?, 'bien', 'bien_test', 'Autre', ?, 0, ?)""",
            (id_doc, f"fichier_{i}.pdf", f"texte ocr document numero {i}" * 5)
        )
        ids.append(id_doc)
    conn.commit()
    conn.close()
    return ids

def test_get_documents_limit_offset_page1(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    _inserer_docs_test(db_test, nb=25)

    from db.documents import get_documents
    docs = list(get_documents(limit=10, offset=0))
    assert len(docs) == 10, (
        f"Attendu 10 documents pour limit=10 offset=0, obtenu {len(docs)}"
    )

def test_get_documents_limit_offset_page2(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    _inserer_docs_test(db_test, nb=25)

    from db.documents import get_documents
    page1 = [d['id_document'] for d in get_documents(limit=10, offset=0)]
    page2 = [d['id_document'] for d in get_documents(limit=10, offset=10)]

    assert len(page2) == 10, (
        f"Attendu 10 documents pour limit=10 offset=10, obtenu {len(page2)}"
    )
    assert set(page1).isdisjoint(set(page2)), (
        "La page 2 contient des documents déjà présents en page 1 (offset SQL défaillant)"
    )

def test_get_documents_sans_limit_retourne_tout(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    _inserer_docs_test(db_test, nb=15)

    from db.documents import get_documents
    docs = list(get_documents())
    assert len(docs) == 15, (
        f"Sans limit, attendu 15 documents, obtenu {len(docs)}"
    )

def test_get_documents_limit_last_page(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    _inserer_docs_test(db_test, nb=12)

    from db.documents import get_documents
    page2 = list(get_documents(limit=10, offset=10))

    assert len(page2) == 2, (
        f"Dernière page : attendu 2 documents, obtenu {len(page2)}"
    )

def test_count_documents_total(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    _inserer_docs_test(db_test, nb=18)

    from db.documents import count_documents, get_documents
    total_count = count_documents()
    total_list = len(list(get_documents()))
    assert total_count == total_list == 18, (
        f"count_documents()={total_count}, len(get_documents())={total_list}, attendu 18"
    )

def test_count_documents_coherent_avec_get_documents(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    conn = sqlite3.connect(db_test)
    for i in range(5):
        conn.execute(
            """INSERT OR IGNORE INTO documents
               (id_document, type_entite, id_entite, type_document, nom_fichier, archive)
               VALUES (?, 'bien', 'b1', 'Autre', ?, 0)""",
            (f"BIEN-{i}", f"b{i}.pdf")
        )
    for i in range(3):
        conn.execute(
            """INSERT OR IGNORE INTO documents
               (id_document, type_entite, id_entite, type_document, nom_fichier, archive)
               VALUES (?, 'societe', 's1', 'Autre', ?, 0)""",
            (f"SOC-{i}", f"s{i}.pdf")
        )
    conn.commit()
    conn.close()

    from db.documents import count_documents, get_documents

    assert count_documents() == 8

    n_bien_count = count_documents(type_entite='bien')
    n_bien_list = len(list(get_documents(type_entite='bien')))
    assert n_bien_count == n_bien_list == 5

    n_soc = count_documents(type_entite='societe')
    assert n_soc == 3

def test_get_documents_exclu_ocr_par_defaut(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    _inserer_docs_test(db_test, nb=3)

    from db.documents import get_documents
    docs = list(get_documents(inclure_ocr=False))
    assert len(docs) > 0, "Aucun document retourné"
    for doc in docs:
        keys = doc.keys() if hasattr(doc, 'keys') else doc._fields if hasattr(doc, '_fields') else list(dict(doc).keys())
        assert 'ocr_texte_integral' not in keys, (
            f"ocr_texte_integral présent dans le résultat (inclure_ocr=False)"
        )

def test_get_documents_inclure_ocr_true(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    _inserer_docs_test(db_test, nb=3)

    from db.documents import get_documents
    docs = list(get_documents(inclure_ocr=True))
    assert len(docs) > 0, "Aucun document retourné"
    for doc in docs:
        assert 'ocr_texte_integral' in doc.keys(), (
            "ocr_texte_integral absent du résultat (inclure_ocr=True)"
        )

def test_get_document_inclure_ocr_true(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    ids = _inserer_docs_test(db_test, nb=1)

    from db.documents import get_document
    doc = get_document(ids[0], inclure_ocr=True)
    assert doc is not None
    assert 'ocr_texte_integral' in doc.keys(), (
        "ocr_texte_integral absent quand inclure_ocr=True"
    )

def test_get_document_inclure_ocr_false(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    ids = _inserer_docs_test(db_test, nb=1)

    from db.documents import get_document
    doc = get_document(ids[0], inclure_ocr=False)
    assert doc is not None
    assert 'ocr_texte_integral' not in doc.keys(), (
        "ocr_texte_integral présent quand inclure_ocr=False"
    )

def test_get_document_defaut_inclut_ocr(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    ids = _inserer_docs_test(db_test, nb=1)

    from db.documents import get_document
    doc = get_document(ids[0])
    assert doc is not None
    assert 'ocr_texte_integral' in doc.keys(), (
        "get_document() sans argument doit inclure ocr_texte_integral par compatibilité"
    )

NB_DOCS_VOLUMETRIE = 3000

def test_get_documents_perf_base_fictive_sous_100ms(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core as db_core
    import database as db_module
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(db_module, 'DB_PATH', db_test)

    conn = sqlite3.connect(db_test)
    try:
        conn.executemany(
            """INSERT INTO documents
               (id_document, type_entite, id_entite, type_document,
                nom_fichier, archive, ocr_texte_integral)
               VALUES (?, 'bien', ?, 'Autre', ?, 0, ?)""",
            [
                (f"PERF-DOC-{i:05d}", f"bien_perf_{i % 40}", f"perf_{i}.pdf",
                 "texte ocr fictif " * 20)
                for i in range(NB_DOCS_VOLUMETRIE)
            ],
        )
        conn.commit()
    finally:
        conn.close()

    from db.documents import get_documents
    t0 = time.perf_counter()
    docs = list(get_documents(limit=10, offset=0))
    elapsed_ms = (time.perf_counter() - t0) * 1000

    assert len(docs) == 10, f"Retourne {len(docs)} docs (attendu 10 sur {NB_DOCS_VOLUMETRIE})"
    assert elapsed_ms < 100, (
        f"get_documents(limit=10) a pris {elapsed_ms:.1f}ms sur {NB_DOCS_VOLUMETRIE} "
        f"documents fictifs (seuil : 100ms). Verifier les index idx_docs_archive "
        f"et idx_docs_entite."
    )
