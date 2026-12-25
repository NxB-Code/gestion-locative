"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys

import pytest

@pytest.fixture
def db_archivage(db_test):
    """Documentation retirée de la version publique."""
    from db import core as db_core

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('SOC_A', 'SCI Alpha'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
               VALUES (?, ?, ?, 40.0, ?)""",
            ('BIEN_A1', 'SOC_A', '1 rue Alpha', 50000),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
               VALUES (?, ?, ?, 40.0, ?)""",
            ('BIEN_A2', 'SOC_A', '2 rue Alpha', 50000),
        )

        uploads_dir = os.path.join(db_core.BASE_DIR, 'uploads')
        os.makedirs(uploads_dir, exist_ok=True)
        chemin_pdf = os.path.join(uploads_dir, '__test_archivage_doc.pdf')
        with open(chemin_pdf, 'wb') as fp:
            fp.write(b'%PDF-1.4\n%pdf test archivage\n')

        docs = [
            ('DOC-KBIS-OLD',    'kbis',                2020, 'Valide', True,  'BIEN_A1'),
            ('DOC-KBIS-NEW',    'kbis',                2024, 'Valide', True,  'BIEN_A1'),
            ('DOC-STATS-OLD',   'statuts_sci',         2018, 'Valide', True,  'BIEN_A1'),
            ('DOC-STATS-NEW',   'statuts_sci',         2022, 'Valide', True,  'BIEN_A1'),
            ('DOC-BAIL-OLD',    'bail',                2019, 'Valide', True,  'BIEN_A1'),
            ('DOC-QUIT-2022',   'quittance_loyer',     2022, 'Valide', True,  'BIEN_A1'),
            ('DOC-DPE-2022',    'diagnostic_dpe',      2022, 'Valide', True,  'BIEN_A2'),
            ('DOC-DPE-2010',    'diagnostic_dpe',      2010, 'Valide', True,  'BIEN_A2'),
            ('DOC-POST-2027',   'quittance_loyer',     2027, 'Valide', True,  'BIEN_A1'),
            ('DOC-NULL-ANNEE',  'autre',               None, 'Valide', True,  'BIEN_A1'),
        ]
        for idd, tdoc, annee, statut, with_abs, id_bien in docs:
            conn.execute(
                """INSERT INTO documents (
                        id_document, type_document, nom_fichier,
                        chemin_fichier_absolu, annee_document, statut,
                        type_entite, id_entite, archive)
                   VALUES (?, ?, ?, ?, ?, ?, 'bien', '', 0)""",
                (idd, tdoc, f'{idd}.pdf',
                 chemin_pdf if with_abs else None,
                 annee, statut),
            )
            conn.execute(
                "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, 'direct')",
                (idd, id_bien),
            )
        conn.commit()
    finally:
        conn.close()

    yield {'db_path': db_test, 'chemin_pdf': chemin_pdf}

    try:
        if os.path.isfile(chemin_pdf):
            os.remove(chemin_pdf)
    except OSError:
        pass

def test_get_documents_expose_chemin_fichier_absolu(db_archivage):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents
    docs = list(get_documents(type_entite='bien'))

    found = next((d for d in docs if d['id_document'] == 'DOC-KBIS-NEW'), None)
    assert found is not None

    assert 'chemin_fichier_absolu' in found.keys()
    assert found['chemin_fichier_absolu']
    assert 'annee_document' in found.keys()
    assert found['annee_document'] == 2024

def test_get_documents_expose_colonnes_dans_mode_tous(db_archivage):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents
    docs = list(get_documents())
    assert len(docs) > 0
    premier = docs[0]

    for col in ('chemin_fichier_absolu', 'annee_document', 'niveau_exploitation'):
        assert col in premier.keys(), f"colonne {col} manquante"

@pytest.fixture
def client_app(db_archivage):
    """Documentation retirée de la version publique."""
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    return app_module.app.test_client()

def test_documents_liste_contient_bouton_telecharger_pour_niveau3(client_app):
    """Documentation retirée de la version publique."""
    resp = client_app.get('/documents')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert '/telecharger_niveau3' in html

    assert 'bi-download' in html

def test_documents_liste_contient_bouton_apercu_pour_niveau3(client_app):
    """Documentation retirée de la version publique."""
    resp = client_app.get('/documents')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'documentPreviewModal' in html
    assert '/apercu' in html

    assert 'bi-eye' in html

def test_documents_liste_toggle_archives_par_defaut_masque(client_app, db_archivage):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_archivage['db_path'])
    try:
        conn.execute(
            "UPDATE documents SET statut='Archive' WHERE id_document='DOC-QUIT-2022'"
        )
        conn.commit()
    finally:
        conn.close()

    resp_defaut = client_app.get('/documents')
    assert resp_defaut.status_code == 200
    html_defaut = resp_defaut.get_data(as_text=True)

    assert 'DOC-QUIT-2022' not in html_defaut

    resp_archives = client_app.get('/documents?archives=1')
    assert resp_archives.status_code == 200
    html_archives = resp_archives.get_data(as_text=True)
    assert 'DOC-QUIT-2022' in html_archives

def test_script_archivage_respecte_regles_conservation(db_archivage, tmp_path):
    """Documentation retirée de la version publique."""
    from scripts.archiver_documents_pre2026 import analyser_documents

    conn = sqlite3.connect(db_archivage['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        resultat = analyser_documents(conn)
    finally:
        conn.close()

    ids_archive = {d['id_document'] for d in resultat.a_archiver}
    ids_conserve = {d['id_document'] for d in resultat.a_conserver}
    ids_hors_scope = {d['id_document'] for d in resultat.hors_scope}

    assert 'DOC-POST-2027' in ids_hors_scope
    assert 'DOC-NULL-ANNEE' in ids_hors_scope

    assert 'DOC-KBIS-NEW' in ids_conserve, "Dernier K-bis societe A conserve"
    assert 'DOC-STATS-NEW' in ids_conserve, "Derniers statuts societe A conserve"
    assert 'DOC-BAIL-OLD' in ids_conserve, "Bail toujours conserve (potentiellement actif)"
    assert 'DOC-DPE-2022' in ids_conserve, "DPE recent (2022, valide 10 ans)"

    assert 'DOC-KBIS-OLD' in ids_archive, "Ancien K-bis archive"
    assert 'DOC-STATS-OLD' in ids_archive, "Anciens statuts archives"
    assert 'DOC-QUIT-2022' in ids_archive, "Quittance archivee (pas dans regles)"
    assert 'DOC-DPE-2010' in ids_archive, "DPE expire (> 10 ans) archive"

def test_script_archivage_idempotent(db_archivage):
    """Documentation retirée de la version publique."""
    from scripts.archiver_documents_pre2026 import (
        analyser_documents, appliquer_archivage,
    )

    conn = sqlite3.connect(db_archivage['db_path'])
    conn.row_factory = sqlite3.Row
    try:

        r1 = analyser_documents(conn)
        ids1 = [d['id_document'] for d in r1.a_archiver]
        nb1 = appliquer_archivage(conn, ids1)
        assert nb1 > 0, "premier run doit archiver"

        r2 = analyser_documents(conn)

        ids_deja = {d['id_document'] for d in r2.deja_archives}
        assert set(ids1).issubset(ids_deja), "docs deja archives reconnus en idempotence"

        assert len(r2.a_archiver) == 0, "rien a refaire"
        nb2 = appliquer_archivage(conn, [d['id_document'] for d in r2.a_archiver])
        assert nb2 == 0
    finally:
        conn.close()

def test_script_resolution_societe_via_document_biens(db_archivage):
    """Documentation retirée de la version publique."""
    from scripts.archiver_documents_pre2026 import _resoudre_id_societe

    conn = sqlite3.connect(db_archivage['db_path'])
    try:
        cur = conn.cursor()

        doc = {
            'id_document': 'DOC-KBIS-OLD',
            'type_entite': 'bien',
            'id_entite': '',
        }
        assert _resoudre_id_societe(cur, doc) == 'SOC_A'
    finally:
        conn.close()

def test_get_documents_masque_archives_par_defaut(db_archivage):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents

    conn = sqlite3.connect(db_archivage['db_path'])
    try:
        conn.execute(
            "UPDATE documents SET statut='Archive' WHERE id_document='DOC-QUIT-2022'"
        )
        conn.commit()
    finally:
        conn.close()

    docs_defaut = list(get_documents(type_entite='bien'))
    ids_defaut = {d['id_document'] for d in docs_defaut}
    assert 'DOC-QUIT-2022' not in ids_defaut

    docs_tout = list(get_documents(type_entite='bien', inclure_archives=True))
    ids_tout = {d['id_document'] for d in docs_tout}
    assert 'DOC-QUIT-2022' in ids_tout

def test_get_documents_par_bien_masque_archives_par_defaut(db_archivage):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents_par_bien

    conn = sqlite3.connect(db_archivage['db_path'])
    try:
        conn.execute(
            "UPDATE documents SET statut='Archive' WHERE id_document='DOC-QUIT-2022'"
        )
        conn.commit()
    finally:
        conn.close()

    docs_defaut = list(get_documents_par_bien('BIEN_A1'))
    ids_defaut = {d['id_document'] for d in docs_defaut}
    assert 'DOC-QUIT-2022' not in ids_defaut

    docs_tout = list(get_documents_par_bien('BIEN_A1', inclure_archives=True))
    ids_tout = {d['id_document'] for d in docs_tout}
    assert 'DOC-QUIT-2022' in ids_tout

def test_rechercher_documents_masque_archives_par_defaut(db_archivage):
    """Documentation retirée de la version publique."""
    from db.recherche import rechercher_documents

    conn = sqlite3.connect(db_archivage['db_path'])
    try:
        conn.execute(
            "UPDATE documents SET ocr_texte_integral='quittance test' "
            "WHERE id_document='DOC-QUIT-2022'"
        )

        conn.execute("DELETE FROM documents_fts")
        conn.execute(
            """INSERT INTO documents_fts(rowid, id_document, nom_fichier,
                                          type_document, ocr_texte_integral)
               SELECT rowid, id_document, nom_fichier, type_document,
                      COALESCE(ocr_texte_integral, '')
                 FROM documents"""
        )
        conn.commit()
    finally:
        conn.close()

    res = rechercher_documents('quittance')
    ids = {r['id_document'] for r in res['resultats']}
    assert 'DOC-QUIT-2022' in ids

    conn = sqlite3.connect(db_archivage['db_path'])
    try:
        conn.execute(
            "UPDATE documents SET statut='Archive' WHERE id_document='DOC-QUIT-2022'"
        )
        conn.commit()
    finally:
        conn.close()

    res_masque = rechercher_documents('quittance')
    ids_masque = {r['id_document'] for r in res_masque['resultats']}
    assert 'DOC-QUIT-2022' not in ids_masque

    res_inclus = rechercher_documents('quittance', inclure_archives=True)
    ids_inclus = {r['id_document'] for r in res_inclus['resultats']}
    assert 'DOC-QUIT-2022' in ids_inclus

def test_completude_bien_voit_archives_comme_presentes(db_archivage):
    """Documentation retirée de la version publique."""
    from db.alertes import _types_presents_bien

    types_avant = _types_presents_bien('BIEN_A2')
    assert 'diagnostic_dpe' in types_avant

    conn = sqlite3.connect(db_archivage['db_path'])
    try:
        conn.execute(
            "UPDATE documents SET statut='Archive' "
            "WHERE id_document IN ('DOC-DPE-2022', 'DOC-DPE-2010')"
        )
        conn.commit()
    finally:
        conn.close()

    types_apres = _types_presents_bien('BIEN_A2')
    assert 'diagnostic_dpe' in types_apres, (
        "Un DPE archive (metier) doit rester compte comme present pour la completude"
    )
