"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3

import pytest

def _inserer_societe_et_bien(conn, id_soc='SOC_TRI', id_bien='BIEN_TRI'):
    """Documentation retirée de la version publique."""
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        (id_soc, 'SCI Test Tri'),
    )
    conn.execute(
        """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                              surface_m2, loyer_hc_base)
           VALUES (?, ?, ?, 40.0, 60000)""",
        (id_bien, id_soc, '1 rue Tri'),
    )

def _inserer_document(conn, id_doc, *, date_indexation='', date_emission='',
                      statut='Valide', type_doc='bail',
                      type_entite='bien', id_entite='BIEN_TRI',
                      annee_document=None, id_bien_nn='BIEN_TRI'):
    """Documentation retirée de la version publique."""
    conn.execute(
        """INSERT INTO documents (
               id_document, type_document, nom_fichier,
               date_emission, date_indexation, statut,
               annee_document, type_entite, id_entite, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
        (id_doc, type_doc, f'{id_doc}.pdf',
         date_emission, date_indexation, statut,
         annee_document, type_entite, id_entite),
    )
    if id_bien_nn:
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) "
            "VALUES (?, ?, 'direct')",
            (id_doc, id_bien_nn),
        )

@pytest.fixture
def db_pagination_tri(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _inserer_societe_et_bien(conn)

        for i in range(1, 13):
            jour = f'2026-04-{i:02d}'
            _inserer_document(
                conn,
                id_doc=f'DOC-TRI-{i:03d}',
                date_indexation=f'{jour}T10:00:00',
                date_emission=f'2026-01-{i:02d}',
                annee_document=2026,
            )
        conn.commit()
    finally:
        conn.close()
    return {'db_path': db_test}

@pytest.fixture
def client_pagination(db_pagination_tri):
    """Documentation retirée de la version publique."""
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    return app_module.app.test_client()

def test_documents_liste_page1_affiche_au_plus_10_lignes(client_pagination):
    """Documentation retirée de la version publique."""
    resp = client_pagination.get('/documents')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    ids_affiches = [
        f'DOC-TRI-{i:03d}' for i in range(1, 13)
        if f'DOC-TRI-{i:03d}' in html
    ]
    assert len(ids_affiches) <= 10, (
        f"Page 1 doit afficher au plus 10 docs, trouve : {len(ids_affiches)}"
    )

    assert len(ids_affiches) == 10, (
        f"Page 1 doit afficher exactement 10 docs, trouve : {len(ids_affiches)}"
    )

def test_documents_page1_tries_par_date_ajout_desc(client_pagination):
    """Documentation retirée de la version publique."""
    resp = client_pagination.get('/documents')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    attendus_page1 = [f'DOC-TRI-{i:03d}' for i in range(12, 2, -1)]

    exclus_page1 = [f'DOC-TRI-{i:03d}' for i in (2, 1)]

    for id_doc in attendus_page1:
        assert id_doc in html, (
            f"Page 1 doit contenir {id_doc} (parmi les 10 plus recents)"
        )
    for id_doc in exclus_page1:
        assert id_doc not in html, (
            f"Page 1 ne doit pas contenir {id_doc} (parmi les plus anciens)"
        )

    idx_12 = html.find('DOC-TRI-012')
    idx_11 = html.find('DOC-TRI-011')
    idx_03 = html.find('DOC-TRI-003')
    assert idx_12 != -1 and idx_11 != -1 and idx_03 != -1
    assert idx_12 < idx_11 < idx_03, (
        "L'ordre d'apparition doit etre DESC : DOC-012 avant DOC-011 avant DOC-003. "
        f"Positions : 012={idx_12}, 011={idx_11}, 003={idx_03}"
    )

def test_documents_page2_affiche_les_docs_restants(client_pagination):
    """Documentation retirée de la version publique."""
    resp = client_pagination.get('/documents?page=2')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'DOC-TRI-002' in html, "Page 2 doit contenir DOC-TRI-002"
    assert 'DOC-TRI-001' in html, "Page 2 doit contenir DOC-TRI-001"

    for i in range(3, 13):
        id_doc = f'DOC-TRI-{i:03d}'
        assert id_doc not in html, (
            f"Page 2 ne doit pas contenir {id_doc} (deja sur page 1)"
        )

def test_documents_archives_conserve_pagination_10_et_tri_desc(
    client_pagination, db_pagination_tri
):
    """Documentation retirée de la version publique."""

    conn = sqlite3.connect(db_pagination_tri['db_path'])
    try:
        conn.execute(
            "UPDATE documents SET statut='Archive', date_archive='2026-04-15' "
            "WHERE id_document IN ('DOC-TRI-001','DOC-TRI-002','DOC-TRI-003')"
        )
        conn.commit()
    finally:
        conn.close()

    resp = client_pagination.get('/documents?archives=1')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    attendus_page1 = [f'DOC-TRI-{i:03d}' for i in range(12, 2, -1)]
    for id_doc in attendus_page1:
        assert id_doc in html, (
            f"Page 1 avec archives=1 doit contenir {id_doc}"
        )

    for id_doc in ('DOC-TRI-001', 'DOC-TRI-002'):
        assert id_doc not in html, (
            f"Page 1 ne doit pas contenir {id_doc} (en page 2)"
        )

    idx_12 = html.find('DOC-TRI-012')
    idx_03 = html.find('DOC-TRI-003')
    assert idx_12 != -1 and idx_03 != -1
    assert idx_12 < idx_03, "Tri DESC doit etre preserve avec archives=1"

def test_filtre_par_societe_conserve_tri_desc(
    client_pagination, db_pagination_tri
):
    """Documentation retirée de la version publique."""

    resp = client_pagination.get('/documents?entite=SOC_TRI')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    idx_12 = html.find('DOC-TRI-012')
    idx_11 = html.find('DOC-TRI-011')
    idx_03 = html.find('DOC-TRI-003')
    assert idx_12 != -1, "DOC-TRI-012 doit apparaitre avec filtre societe"
    assert idx_11 != -1, "DOC-TRI-011 doit apparaitre avec filtre societe"
    assert idx_03 != -1, "DOC-TRI-003 doit apparaitre avec filtre societe"
    assert idx_12 < idx_11 < idx_03, (
        "Tri DESC doit etre preserve avec filtre societe : "
        f"012={idx_12}, 011={idx_11}, 003={idx_03}"
    )

    assert 'DOC-TRI-002' not in html
    assert 'DOC-TRI-001' not in html
