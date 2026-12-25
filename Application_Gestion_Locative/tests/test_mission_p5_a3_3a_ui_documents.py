"""Documentation retirée de la version publique."""
import os
import sqlite3
import pytest
from pathlib import Path

@pytest.fixture
def db_docs_ui(db_test, tmp_path):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_ui', 'SCI Exemple UI'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
            ('bien_A', 'soc_ui', '10 rue Martin', 40.0, 50000),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
            ('bien_B', 'soc_ui', '12 rue Martin', 60.0, 80000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                       identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_X', 'bien_A', 'Dupont Jean', 'Actif'),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                       identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_Y', 'bien_B', 'Martin Marie', 'Actif'),
        )

        uploads_dir = os.path.join(db_core.BASE_DIR, 'uploads')
        os.makedirs(uploads_dir, exist_ok=True)
        chemin_pdf = os.path.join(uploads_dir, '__test_a3_3a_doc1.pdf')
        with open(chemin_pdf, 'wb') as fp:
            fp.write(b'%PDF-1.4\n%fake pdf content for tests\n')
        project_root = os.path.dirname(db_core.BASE_DIR)
        import_extranets_dir = os.path.join(project_root, 'Import_Extranets', '__test_a3_3a')
        os.makedirs(import_extranets_dir, exist_ok=True)
        chemin_extranet_pdf = os.path.join(import_extranets_dir, '__test_a3_3a_extranet.pdf')
        with open(chemin_extranet_pdf, 'wb') as fp:
            fp.write(b'%PDF-1.4\n%fake extranet pdf content for tests\n')

        conn.execute(
            """INSERT INTO documents (
                    id_document, type_document, nom_fichier,
                    chemin_fichier_absolu, niveau_exploitation,
                    annee_document, score_classification, archive)
               VALUES (?, ?, ?, ?, ?, ?, ?, 0)""",
            ('DOC-TEST-1', 'bail', 'bail_2024.pdf', chemin_pdf, 'A', 2024, 95),
        )
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
            ('DOC-TEST-1', 'bien_A', 'direct'),
        )

        conn.execute(
            """INSERT INTO documents (
                    id_document, type_document, nom_fichier,
                    chemin_fichier_absolu, niveau_exploitation,
                    annee_document, archive)
               VALUES (?, ?, ?, ?, ?, ?, 0)""",
            ('DOC-TEST-2', 'appel_charges', 'appel.pdf', chemin_pdf, 'B', 2024),
        )
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
            ('DOC-TEST-2', 'bien_A', 'multi-biens'),
        )
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
            ('DOC-TEST-2', 'bien_B', 'multi-biens'),
        )

        conn.execute(
            """INSERT INTO documents (
                    id_document, type_document, nom_fichier,
                    chemin_fichier_absolu, niveau_exploitation,
                    annee_document, archive)
               VALUES (?, ?, ?, ?, ?, ?, 0)""",
            ('DOC-TEST-3', 'quittance_loyer', 'quittance.pdf', chemin_pdf, 'A', 2024),
        )
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
            ('DOC-TEST-3', 'bien_A', 'direct'),
        )
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES (?, ?)",
            ('DOC-TEST-3', 'loc_X'),
        )

        conn.execute(
            """INSERT INTO documents (
                    id_document, type_document, nom_fichier,
                    chemin_fichier_absolu, archive)
               VALUES (?, ?, ?, ?, 0)""",
            ('DOC-TEST-4', 'etat_des_lieux_entree', 'edl.pdf', chemin_pdf),
        )
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
            ('DOC-TEST-4', 'bien_A', 'direct'),
        )
        conn.execute(
            """INSERT INTO documents (
                    id_document, type_document, nom_fichier,
                    chemin_fichier_absolu, archive)
               VALUES (?, ?, ?, ?, 0)""",
            ('DOC-TEST-EXTRANET', 'appel_charges', 'extranet.pdf', chemin_extranet_pdf),
        )
        conn.commit()
    finally:
        conn.close()

    yield {
        'db_path': db_test,
        'chemin_pdf': chemin_pdf,
        'chemin_extranet_pdf': chemin_extranet_pdf,
    }

    try:
        if os.path.isfile(chemin_pdf):
            os.remove(chemin_pdf)
        if os.path.isfile(chemin_extranet_pdf):
            os.remove(chemin_extranet_pdf)
        if os.path.isdir(import_extranets_dir) and not os.listdir(import_extranets_dir):
            os.rmdir(import_extranets_dir)
    except OSError:
        pass

def test_orphelins_locataire_pour_bien_retourne_seuls_types_pertinents(db_docs_ui):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents_orphelins_locataire_pour_bien
    orphelins = get_documents_orphelins_locataire_pour_bien('bien_A')
    ids = [d['id_document'] for d in orphelins]

    assert 'DOC-TEST-1' in ids

    assert 'DOC-TEST-4' in ids

    assert 'DOC-TEST-2' not in ids

    assert 'DOC-TEST-3' not in ids

def test_orphelins_bien_pour_locataire_retourne_docs_biens_du_locataire(db_docs_ui):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents_orphelins_bien_pour_locataire
    orphelins = get_documents_orphelins_bien_pour_locataire('loc_X')
    ids = [d['id_document'] for d in orphelins]

    assert 'DOC-TEST-1' in ids
    assert 'DOC-TEST-4' in ids
    assert 'DOC-TEST-3' not in ids

def test_get_documents_par_bien_retourne_direct_et_multi_biens(db_docs_ui):
    """Documentation retirée de la version publique."""
    from db.documents import get_documents_par_bien
    docs = get_documents_par_bien('bien_A')
    ids = {d['id_document']: d['type_lien'] for d in docs}
    assert ids.get('DOC-TEST-1') == 'direct'
    assert ids.get('DOC-TEST-2') == 'multi-biens'
    assert ids.get('DOC-TEST-3') == 'direct'
    assert ids.get('DOC-TEST-4') == 'direct'

def test_chemin_autorise_refuse_chemin_vide():
    from routes.documents import _chemin_est_autorise
    assert _chemin_est_autorise('') is False

def test_chemin_autorise_refuse_directory_traversal():
    from routes.documents import _chemin_est_autorise
    assert _chemin_est_autorise('../../../etc/passwd') is False
    assert _chemin_est_autorise('..\\..\\..\\Windows\\System32\\config\\SAM') is False

def test_chemin_autorise_refuse_zone_systeme():
    from routes.documents import _chemin_est_autorise
    assert _chemin_est_autorise('C:/Windows/System32/drivers/etc/hosts') is False
    assert _chemin_est_autorise('/etc/passwd') is False

def test_chemin_autorise_accepte_uploads():
    from routes.documents import _chemin_est_autorise
    from db.core import BASE_DIR
    chemin = os.path.join(BASE_DIR, 'uploads', 'test.pdf')
    assert _chemin_est_autorise(chemin) is True

def test_chemin_autorise_accepte_import_vague_2_source():
    from routes.documents import _chemin_est_autorise
    from db.core import BASE_DIR
    project_root = os.path.dirname(BASE_DIR)
    chemin = os.path.join(project_root, 'Import_Vague_2_Source', 'SCI X', 'doc.pdf')
    assert _chemin_est_autorise(chemin) is True

def test_chemin_autorise_accepte_import_extranets():
    from routes.documents import _chemin_est_autorise
    from db.core import BASE_DIR
    project_root = os.path.dirname(BASE_DIR)
    chemin = os.path.join(project_root, 'Import_Extranets', 'gerimmo', 'doc.pdf')
    assert _chemin_est_autorise(chemin) is True

@pytest.fixture
def client_app(db_docs_ui):
    """Documentation retirée de la version publique."""
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    return app_module.app.test_client()

def test_apercu_niveau3_chemin_autorise_retourne_200(client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/documents/DOC-TEST-1/apercu')
    assert response.status_code == 200

    assert response.content_type.startswith('application/pdf')

def test_apercu_niveau3_import_extranets_retourne_200(client_app):
    response = client_app.get('/documents/DOC-TEST-EXTRANET/apercu')
    assert response.status_code == 200
    assert response.content_type.startswith('application/pdf')

def test_apercu_niveau3_document_inexistant_retourne_404(client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/documents/DOC-INEXISTANT/apercu')
    assert response.status_code == 404

def test_apercu_niveau3_chemin_hors_zone_retourne_403(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""

    conn = sqlite3.connect(db_docs_ui['db_path'])
    try:
        conn.execute(
            """INSERT INTO documents (id_document, type_document, nom_fichier,
                                      chemin_fichier_absolu, archive)
                   VALUES (?, ?, ?, ?, 0)""",
            ('DOC-HORS-ZONE', 'autre', 'passwd', '/etc/passwd'),
        )
        conn.commit()
    finally:
        conn.close()
    response = client_app.get('/documents/DOC-HORS-ZONE/apercu')
    assert response.status_code == 403

def test_apercu_niveau3_directory_traversal_retourne_403(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_docs_ui['db_path'])
    try:
        conn.execute(
            """INSERT INTO documents (id_document, type_document, nom_fichier,
                                      chemin_fichier_absolu, archive)
                   VALUES (?, ?, ?, ?, 0)""",
            ('DOC-TRAVERSAL', 'autre', 'evil.pdf', '../../../etc/passwd'),
        )
        conn.commit()
    finally:
        conn.close()
    response = client_app.get('/documents/DOC-TRAVERSAL/apercu')
    assert response.status_code == 403

def test_telecharger_niveau3_retourne_attachment(client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/documents/DOC-TEST-1/telecharger_niveau3')
    assert response.status_code == 200
    disposition = response.headers.get('Content-Disposition', '')
    assert 'attachment' in disposition.lower()

def test_telecharger_niveau3_import_extranets_retourne_attachment(client_app):
    response = client_app.get('/documents/DOC-TEST-EXTRANET/telecharger_niveau3')
    assert response.status_code == 200
    disposition = response.headers.get('Content-Disposition', '')
    assert 'attachment' in disposition.lower()

def test_telecharger_niveau3_hors_zone_retourne_403(db_docs_ui, client_app):
    conn = sqlite3.connect(db_docs_ui['db_path'])
    try:
        conn.execute(
            """INSERT INTO documents (id_document, type_document, nom_fichier,
                                      chemin_fichier_absolu, archive)
                   VALUES (?, ?, ?, ?, 0)""",
            ('DOC-HZ-DL', 'autre', 'shadow', '/etc/shadow'),
        )
        conn.commit()
    finally:
        conn.close()
    response = client_app.get('/documents/DOC-HZ-DL/telecharger_niveau3')
    assert response.status_code == 403

def test_rattacher_locataire_coherent_avec_bien_reussit(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""
    response = client_app.post(
        '/documents/DOC-TEST-1/rattacher_locataire',
        data={'id_locataire': 'loc_X', 'retour': '/biens/bien_A/modifier'},
        follow_redirects=False,
    )
    assert response.status_code in (302, 303)

    conn = sqlite3.connect(db_docs_ui['db_path'])
    try:
        row = conn.execute(
            "SELECT 1 FROM document_locataires WHERE id_document=? AND id_locataire=?",
            ('DOC-TEST-1', 'loc_X'),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None

def test_rattacher_locataire_incoherent_retourne_400(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""

    response = client_app.post(
        '/documents/DOC-TEST-1/rattacher_locataire',
        data={'id_locataire': 'loc_Y', 'retour': '/biens/bien_A/modifier'},
        follow_redirects=False,
    )
    assert response.status_code == 400

    conn = sqlite3.connect(db_docs_ui['db_path'])
    try:
        row = conn.execute(
            "SELECT 1 FROM document_locataires WHERE id_document=? AND id_locataire=?",
            ('DOC-TEST-1', 'loc_Y'),
        ).fetchone()
    finally:
        conn.close()
    assert row is None

def test_rattacher_sans_id_locataire_retourne_400(client_app):
    """Documentation retirée de la version publique."""
    response = client_app.post(
        '/documents/DOC-TEST-1/rattacher_locataire',
        data={'retour': '/biens/bien_A/modifier'},
    )
    assert response.status_code == 400

def test_delier_locataire_reussit(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""

    response = client_app.post(
        '/documents/DOC-TEST-3/delier_locataire',
        data={'id_locataire': 'loc_X', 'retour': '/locataires/loc_X/modifier'},
        follow_redirects=False,
    )
    assert response.status_code in (302, 303)
    conn = sqlite3.connect(db_docs_ui['db_path'])
    try:
        row = conn.execute(
            "SELECT 1 FROM document_locataires WHERE id_document=? AND id_locataire=?",
            ('DOC-TEST-3', 'loc_X'),
        ).fetchone()
    finally:
        conn.close()
    assert row is None

def test_fiche_bien_GET_contient_volet_documents_niveau3(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/biens/bien_A/modifier')
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert 'accordion-documents-niveau3' in html

    assert 'documentPreviewModal' in html

    assert 'Documents' in html

    assert 'direct' in html.lower()
    assert 'multi-biens' in html.lower()

def test_fiche_bien_GET_affiche_documents_lies(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/biens/bien_A/modifier')
    html = response.get_data(as_text=True)

    assert 'DOC-TEST-1' in html
    assert 'DOC-TEST-2' in html
    assert 'DOC-TEST-3' in html
    assert 'DOC-TEST-4' in html

def test_fiche_bien_GET_affiche_orphelins_pour_rattachement(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/biens/bien_A/modifier')
    html = response.get_data(as_text=True)

    assert 'rattacher_locataire' in html

    assert 'loc_X' in html

def test_fiche_locataire_GET_contient_volet_documents_niveau3(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/locataires/loc_X/modifier')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'accordion-documents-niveau3' in html

    assert 'DOC-TEST-3' in html

def test_fiche_locataire_GET_n_affiche_pas_colonne_lien(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/locataires/loc_X/modifier')
    html = response.get_data(as_text=True)

    assert 'form-select-sm js-filtre-lien' not in html

    assert '<th>Lien</th>' not in html

def test_fiche_bien_count_documents_correspond_aux_liaisons_NN(db_docs_ui, client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/biens/bien_A/modifier')
    html = response.get_data(as_text=True)

    assert html.count('data-document-id="DOC-TEST-1"') >= 1 or 'DOC-TEST-1' in html

    assert '3 direct' in html
    assert '1 multi-biens' in html
