"""Documentation retirée de la version publique."""
import sqlite3
import pytest

@pytest.fixture
def db_avec_docs(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_p507j', 'SCI Archivage Test')
        )
        conn.execute(
            """INSERT OR IGNORE INTO biens
                (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
               VALUES (?, ?, ?, ?, ?)""",
            ('bien_p507j', 'soc_p507j', '99 rue Archivage', 50.0, 60000)
        )
        docs = [
            ('DOC-ARC-001', 'bien', 'bien_p507j', 'Facture', 2021, 0, None),
            ('DOC-ARC-002', 'bien', 'bien_p507j', 'Facture', 2022, 0, None),
            ('DOC-ARC-003', 'bien', 'bien_p507j', 'Facture', 2025, 0, None),
            ('DOC-ARC-004', 'bien', 'bien_p507j', 'Contrat de syndic', 2020, 0, None),
            ('DOC-ARC-005', 'bien', 'bien_p507j', 'Facture', None, 0, None),
            ('DOC-ARC-006', 'bien', 'bien_p507j', 'Devis',   None, 0, None),
            ('DOC-ARC-007', 'bien', 'bien_p507j', 'Facture', 2019, 1, '2026-01-01'),
        ]
        for (id_doc, type_e, id_e, type_d, annee, archive, date_a) in docs:
            conn.execute(
                """INSERT OR IGNORE INTO documents
                    (id_document, type_entite, id_entite, type_document,
                     annee_document, archive, date_archive, statut)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'Valide')""",
                (id_doc, type_e, id_e, type_d, annee, archive, date_a)
            )
            conn.execute(
                """INSERT OR IGNORE INTO document_biens (id_document, id_bien, type_lien)
                   VALUES (?, ?, 'direct')""",
                (id_doc, 'bien_p507j')
            )
        conn.commit()
    finally:
        conn.close()
    return db_test

def test_archiver_document_pose_archive_et_date(db_avec_docs):
    """Documentation retirée de la version publique."""
    from db.documents import archiver_document
    modifie = archiver_document('DOC-ARC-001', date_archive='2026-04-28')
    assert modifie is True
    conn = sqlite3.connect(db_avec_docs)
    row = conn.execute(
        "SELECT archive, date_archive FROM documents WHERE id_document='DOC-ARC-001'"
    ).fetchone()
    conn.close()
    assert row[0] == 1
    assert row[1] == '2026-04-28'

def test_archiver_document_idempotent(db_avec_docs):
    """Documentation retirée de la version publique."""
    from db.documents import archiver_document

    modifie = archiver_document('DOC-ARC-007')
    assert modifie is False

def test_desarchiver_document(db_avec_docs):
    """Documentation retirée de la version publique."""
    from db.documents import desarchiver_document

    modifie = desarchiver_document('DOC-ARC-007')
    assert modifie is True
    conn = sqlite3.connect(db_avec_docs)
    row = conn.execute(
        "SELECT archive, date_archive FROM documents WHERE id_document='DOC-ARC-007'"
    ).fetchone()
    conn.close()
    assert row[0] == 0
    assert row[1] is None

def test_desarchiver_document_idempotent(db_avec_docs):
    """Documentation retirée de la version publique."""
    from db.documents import desarchiver_document
    modifie = desarchiver_document('DOC-ARC-001')
    assert modifie is False

def test_archiver_documents_multiples_atomique(db_avec_docs):
    """Documentation retirée de la version publique."""
    from db.documents import archiver_documents_multiples
    ids = ['DOC-ARC-001', 'DOC-ARC-002']
    nb = archiver_documents_multiples(ids)
    assert nb == 2
    conn = sqlite3.connect(db_avec_docs)
    rows = conn.execute(
        "SELECT id_document, archive FROM documents WHERE id_document IN ('DOC-ARC-001','DOC-ARC-002')"
    ).fetchall()
    conn.close()
    for row in rows:
        assert row[1] == 1, f"{row[0]} devrait etre archive"

def test_archiver_documents_multiples_ignore_inexistant(db_avec_docs):
    """Documentation retirée de la version publique."""
    from db.documents import archiver_documents_multiples
    nb = archiver_documents_multiples(['DOC-INEXISTANT', 'DOC-ARC-001'])
    assert nb == 1

def test_get_documents_par_bien_exclut_archives(db_avec_docs):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents_par_bien, archiver_document

    archiver_document('DOC-ARC-001')
    docs = get_documents_par_bien('bien_p507j', inclure_archives=False)
    ids = [d['id_document'] for d in docs]
    assert 'DOC-ARC-001' not in ids, "DOC-ARC-001 archive ne doit pas apparaitre"
    assert 'DOC-ARC-002' in ids, "DOC-ARC-002 actif doit apparaitre"

def test_get_documents_par_bien_exclut_toujours_archive1(db_avec_docs):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents_par_bien, archiver_document
    archiver_document('DOC-ARC-001')

    docs_sans = get_documents_par_bien('bien_p507j', inclure_archives=False)
    ids_sans = [d['id_document'] for d in docs_sans]
    assert 'DOC-ARC-001' not in ids_sans

    docs_avec = get_documents_par_bien('bien_p507j', inclure_archives=True)
    ids_avec = [d['id_document'] for d in docs_avec]
    assert 'DOC-ARC-001' not in ids_avec

    assert 'DOC-ARC-002' in ids_avec

def test_route_documents_archivage_http200(app_test, db_avec_docs):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/documents/archivage')
    assert resp.status_code == 200

def test_route_documents_archivage_exclut_types_proteges(app_test, db_avec_docs):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/documents/archivage')
    assert resp.status_code == 200
    contenu = resp.data.decode('utf-8')

    assert 'DOC-ARC-004' not in contenu

def test_route_documents_sans_date_http200(app_test, db_avec_docs):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/documents/sans_date')
    assert resp.status_code == 200

def test_route_documents_sans_date_affiche_docs_sans_annee(app_test, db_avec_docs):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/documents/sans_date')
    assert resp.status_code == 200
    contenu = resp.data.decode('utf-8')
    assert 'DOC-ARC-005' in contenu or 'DOC-ARC-006' in contenu

def test_route_documents_archive_actifs(app_test, db_avec_docs):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/documents?archive=actifs')
    assert resp.status_code == 200
    contenu = resp.data.decode('utf-8')

    assert 'DOC-ARC-007' not in contenu

def test_route_documents_archive_archives(app_test, db_avec_docs):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/documents?archive=archives')
    assert resp.status_code == 200
    contenu = resp.data.decode('utf-8')

    assert 'DOC-ARC-007' in contenu

def test_route_documents_archive_tous(app_test, db_avec_docs):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/documents?archive=tous')
    assert resp.status_code == 200

def test_route_archiver_prudent_post(app_test, db_avec_docs):
    """Documentation retirée de la version publique."""
    resp = app_test.post(
        '/documents/DOC-ARC-001/archiver_prudent',
        data={'retour': '/documents/archivage'},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)
    conn = sqlite3.connect(db_avec_docs)
    row = conn.execute(
        "SELECT archive FROM documents WHERE id_document='DOC-ARC-001'"
    ).fetchone()
    conn.close()
    assert row[0] == 1
