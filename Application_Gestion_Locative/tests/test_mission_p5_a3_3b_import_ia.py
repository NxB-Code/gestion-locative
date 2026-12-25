"""Documentation retirée de la version publique."""
import hashlib
import io
import os
import sqlite3
from pathlib import Path

import pytest

from tests import aides_html

@pytest.fixture
def db_import(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_imp', 'SCI Exemple Import'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
            ('bien_imp_A', 'soc_imp', '10 rue Test Import', 40.0, 50000),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
            ('bien_imp_B', 'soc_imp', '12 rue Test Import', 50.0, 60000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                       identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_imp_X', 'bien_imp_A', 'Dupont Exemple', 'Actif'),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        'db_path': db_test,
        'id_bien_A': 'bien_imp_A',
        'id_bien_B': 'bien_imp_B',
        'id_locataire': 'loc_imp_X',
    }

@pytest.fixture
def client_app(db_import, monkeypatch):
    """Documentation retirée de la version publique."""
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-secret-key-import-ia'

    try:
        from flask_wtf.csrf import CSRFProtect

        csrf_obj = None
        for ext in app_module.app.extensions.values():
            if isinstance(ext, CSRFProtect):
                csrf_obj = ext
                break
    except Exception:
        pass
    return app_module.app.test_client()

@pytest.fixture
def pdf_bytes_valide():
    """Documentation retirée de la version publique."""
    return b'%PDF-1.4\n%test pdf content for unit tests\n%%EOF\n'

@pytest.fixture
def png_bytes_valide():
    """Documentation retirée de la version publique."""

    return (
        b'\x89PNG\r\n\x1a\n'
        b'\x00\x00\x00\rIHDR'
        b'\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00'
        b'\x90wS\xde'
        b'\x00\x00\x00\x00IEND\xaeB`\x82'
    )

def _blanchir(contenu):
    """Documentation retirée de la version publique."""
    import re
    contenu = re.sub(r'\{#.*?#\}', lambda m: ' ' * len(m.group(0)), contenu, flags=re.S)
    return aides_html.sans_elements(contenu, ('script',), commentaires=True,
                                    remplacement=lambda bloc: ' ' * len(bloc))

def _fin_du_div_ouvert_par(contenu, balise_ouvrante):
    """Documentation retirée de la version publique."""
    import re
    contenu = _blanchir(contenu)
    debut = contenu.index(balise_ouvrante)
    profondeur = 0
    for m in re.finditer(r'<div\b|</div>', contenu[debut:]):
        profondeur += 1 if m.group(0) != '</div>' else -1
        if profondeur == 0:
            return debut + m.end()
    raise AssertionError("Balise fermante introuvable pour " + balise_ouvrante)

def test_fix_a1_volet_documents_hors_accordion_bien():
    """Documentation retirée de la version publique."""
    racine = Path(__file__).resolve().parent.parent
    contenu = (racine / 'templates' / 'biens_form.html').read_text(encoding='utf-8')
    pos_accordion_fin = _fin_du_div_ouvert_par(contenu, '<div class="accordion" id="accordionBien">')
    pos_include = _blanchir(contenu).find("_documents_niveau3_tab.html")
    assert pos_include > 0, "Inclusion _documents_niveau3_tab.html absente"
    assert pos_include > pos_accordion_fin, (
        "L'inclusion du volet Documents doit etre APRES la fermeture de "
        "#accordionBien (fix A1)."
    )

def test_fix_a1_volet_documents_hors_form_locataire():
    """Documentation retirée de la version publique."""
    racine = Path(__file__).resolve().parent.parent
    contenu = (racine / 'templates' / 'locataires_form.html').read_text(encoding='utf-8')

    pos_accordion_fin = _fin_du_div_ouvert_par(contenu, '<div class="accordion" id="formLocataire">')
    pos_include = _blanchir(contenu).find("_documents_niveau3_tab.html")
    assert pos_include > 0
    assert pos_include > pos_accordion_fin, (
        "L'inclusion du volet Documents doit etre APRES la fermeture de "
        "#formLocataire (fix A1)."
    )

def test_fix_a1_partial_ne_porte_plus_classe_accordion_item():
    """Documentation retirée de la version publique."""
    racine = Path(__file__).resolve().parent.parent
    contenu = (racine / 'templates' / '_documents_niveau3_tab.html').read_text(
        encoding='utf-8'
    )

    premiere_ligne_card = None
    for ligne in contenu.split('\n'):
        if 'id="accordion-documents-niveau3"' in ligne:
            premiere_ligne_card = ligne
            break
    assert premiere_ligne_card is not None, "Conteneur racine du partial introuvable"
    assert 'accordion-item' not in premiere_ligne_card, (
        "Le conteneur racine du partial ne doit plus porter la classe "
        "`accordion-item` (fix A1)."
    )

def test_get_document_par_hash_md5_trouve(db_import):
    """Documentation retirée de la version publique."""
    from db.documents import get_document_par_hash_md5
    conn = sqlite3.connect(db_import['db_path'])
    try:
        conn.execute(
            """INSERT INTO documents (id_document, type_document, nom_fichier,
                                      hash_md5, archive)
                   VALUES (?, ?, ?, ?, 0)""",
            ('DOC-HASH-1', 'autre', 'test.pdf', 'abc123', ),
        )
        conn.commit()
    finally:
        conn.close()
    doc = get_document_par_hash_md5('abc123')
    assert doc is not None
    assert doc['id_document'] == 'DOC-HASH-1'

def test_get_document_par_hash_md5_absent(db_import):
    """Documentation retirée de la version publique."""
    from db.documents import get_document_par_hash_md5
    assert get_document_par_hash_md5('hash_inexistant') is None

def test_get_document_par_hash_md5_hash_vide_retourne_none(db_import):
    """Documentation retirée de la version publique."""
    from db.documents import get_document_par_hash_md5
    assert get_document_par_hash_md5('') is None
    assert get_document_par_hash_md5(None) is None

def test_securite_upload_pdf_valide_accepte(pdf_bytes_valide):
    from routes.documents import _verifier_fichier_importable
    ok, msg = _verifier_fichier_importable(pdf_bytes_valide, 'doc.pdf')
    assert ok is True
    assert msg == ''

def test_securite_upload_png_valide_accepte(png_bytes_valide):
    from routes.documents import _verifier_fichier_importable
    ok, msg = _verifier_fichier_importable(png_bytes_valide, 'image.png')
    assert ok is True
    assert msg == ''

def test_securite_upload_extension_inconnue_refuse(pdf_bytes_valide):
    from routes.documents import _verifier_fichier_importable
    ok, msg = _verifier_fichier_importable(pdf_bytes_valide, 'doc.exe')
    assert ok is False
    assert 'Extension' in msg

def test_securite_upload_magic_bytes_incorrects_refuse():
    """Documentation retirée de la version publique."""
    from routes.documents import _verifier_fichier_importable
    contenu = b'Not a PDF content at all, just text'
    ok, msg = _verifier_fichier_importable(contenu, 'malicieux.pdf')
    assert ok is False
    assert 'Signature' in msg or 'usurpe' in msg.lower() or 'corrompu' in msg.lower()

def test_securite_upload_taille_excessive_refuse():
    """Documentation retirée de la version publique."""
    from routes.documents import _verifier_fichier_importable, _TAILLE_MAX_IMPORT
    contenu = b'%PDF-1.4\n' + b'0' * (_TAILLE_MAX_IMPORT + 1)
    ok, msg = _verifier_fichier_importable(contenu, 'big.pdf')
    assert ok is False
    assert 'trop volumineux' in msg.lower()

def test_securite_upload_fichier_vide_refuse():
    from routes.documents import _verifier_fichier_importable
    ok, msg = _verifier_fichier_importable(b'', 'vide.pdf')
    assert ok is False
    assert 'vide' in msg.lower()

def test_securite_upload_webp_sans_marqueur_refuse():
    """Documentation retirée de la version publique."""
    from routes.documents import _verifier_fichier_importable

    contenu = b'RIFF\x00\x00\x00\x00WAVEautre contenu'
    ok, msg = _verifier_fichier_importable(contenu, 'fake.webp')
    assert ok is False

def test_route_importer_formulaire_200(client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/documents/importer')
    assert response.status_code == 200
    assert b'Importer' in response.data or b'importer' in response.data

def test_route_importer_formulaire_preselection_bien(client_app, db_import):
    """Documentation retirée de la version publique."""
    response = client_app.get(f"/documents/importer?bien={db_import['id_bien_A']}")
    assert response.status_code == 200

    assert db_import['id_bien_A'].encode() in response.data

def test_route_analyser_fichier_manquant_redirige(client_app):
    """Documentation retirée de la version publique."""
    response = client_app.post('/documents/importer/analyser', data={})

    assert response.status_code in (302, 303)

def test_route_analyser_extension_invalide_refusee(client_app, db_import):
    """Documentation retirée de la version publique."""
    response = client_app.post(
        '/documents/importer/analyser',
        data={
            'bien': db_import['id_bien_A'],
            'fichier': (io.BytesIO(b'MZ\x90\x00'), 'malware.exe'),
        },
        content_type='multipart/form-data',
    )
    assert response.status_code in (302, 303)

    conn = sqlite3.connect(db_import['db_path'])
    try:
        nb = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    finally:
        conn.close()
    assert nb == 0

def test_route_analyser_idempotence_hash_existant(client_app, db_import, pdf_bytes_valide, monkeypatch):
    """Documentation retirée de la version publique."""

    hash_existant = hashlib.md5(pdf_bytes_valide).hexdigest()
    conn = sqlite3.connect(db_import['db_path'])
    try:
        conn.execute(
            """INSERT INTO documents (id_document, type_document, nom_fichier,
                                      hash_md5, archive)
                   VALUES (?, ?, ?, ?, 0)""",
            ('DOC-DEJA-EN-BASE', 'autre', 'deja.pdf', hash_existant),
        )
        conn.commit()
    finally:
        conn.close()

    import services.ia.gemma_import_client as gic_module
    monkeypatch.setattr(
        gic_module, 'analyser_document',
        lambda chemin, timeout=120: {'statut': 'ok', 'donnees': {}},
    )

    response = client_app.post(
        '/documents/importer/analyser',
        data={
            'bien': db_import['id_bien_A'],
            'fichier': (io.BytesIO(pdf_bytes_valide), 'doublon.pdf'),
        },
        content_type='multipart/form-data',
    )
    assert response.status_code in (302, 303)

    conn = sqlite3.connect(db_import['db_path'])
    try:
        nb = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    finally:
        conn.close()
    assert nb == 1

def test_route_analyser_succes_cree_session_et_redirige_preview(
    client_app, db_import, pdf_bytes_valide, monkeypatch
):
    """Documentation retirée de la version publique."""

    faux_donnees = {
        'type_document': 'quittance_loyer',
        'type_document_sous_type': 'quittance mensuelle',
        'annee_document': 2026,
        'date_document': '2026-03-15',
        'montant_euros': 1234.56,
        'numero_piece': 'QUIT-2026-03',
        'locataire_nom': 'Dupont Exemple',
        'bailleur_nom': 'SCI Exemple',
        'adresse_bien': '10 rue Test Import',
        'score_confiance': 0.92,
    }
    import services.ia.gemma_import_client as gic_module
    monkeypatch.setattr(
        gic_module, 'analyser_document',
        lambda chemin, timeout=120: {
            'statut': 'ok',
            'erreur': None,
            'donnees': faux_donnees,
            'duree_ms': 5000,
            'runtime_utilise': 'ollama',
            'modele_utilise': 'gemma4:e4b',
            'nb_pages_analysees': 1,
        },
    )

    with client_app.session_transaction() as sess:
        sess.clear()

    response = client_app.post(
        '/documents/importer/analyser',
        data={
            'bien': db_import['id_bien_A'],
            'fichier': (io.BytesIO(pdf_bytes_valide), 'quittance.pdf'),
        },
        content_type='multipart/form-data',
        follow_redirects=False,
    )
    assert response.status_code in (302, 303)
    assert '/documents/importer/preview/' in response.headers['Location']

def test_route_analyser_fallback_mode_manuel_quand_gemma_echoue(
    client_app, db_import, pdf_bytes_valide, monkeypatch
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic_module
    monkeypatch.setattr(
        gic_module, 'analyser_document',
        lambda chemin, timeout=120: {
            'statut': 'erreur',
            'erreur': 'Ollama injoignable',
            'donnees': {},
            'duree_ms': 100,
            'runtime_utilise': None,
            'modele_utilise': None,
        },
    )

    response = client_app.post(
        '/documents/importer/analyser',
        data={
            'bien': db_import['id_bien_A'],
            'fichier': (io.BytesIO(pdf_bytes_valide), 'fallback.pdf'),
        },
        content_type='multipart/form-data',
        follow_redirects=False,
    )

    assert response.status_code in (302, 303)
    assert '/documents/importer/preview/' in response.headers['Location']

def test_route_sauvegarder_cree_document_et_liaisons(
    client_app, db_import, pdf_bytes_valide, monkeypatch
):
    """Documentation retirée de la version publique."""

    import services.ia.gemma_import_client as gic_module
    monkeypatch.setattr(
        gic_module, 'analyser_document',
        lambda chemin, timeout=120: {
            'statut': 'ok', 'erreur': None,
            'donnees': {
                'type_document': 'facture',
                'annee_document': 2026,
                'date_document': '2026-02-10',
                'montant_euros': 450.00,
            },
            'duree_ms': 3000,
        },
    )

    response = client_app.post(
        '/documents/importer/analyser',
        data={
            'bien': db_import['id_bien_A'],
            'fichier': (io.BytesIO(pdf_bytes_valide), 'facture.pdf'),
        },
        content_type='multipart/form-data',
        follow_redirects=False,
    )

    location = response.headers['Location']
    id_session = location.rsplit('/', 1)[-1]

    response2 = client_app.post(
        '/documents/importer/sauvegarder',
        data={
            'id_session': id_session,
            'type_document': 'facture',
            'type_document_sous_type': 'facture plomberie',
            'annee_document': '2026',
            'date_document': '2026-02-10',
            'montant_euros': '450.00',
            'numero_piece': 'FACT-2026-001',
            'id_bien': db_import['id_bien_A'],
            'id_locataire': db_import['id_locataire'],
        },
        follow_redirects=False,
    )
    assert response2.status_code in (302, 303)

    conn = sqlite3.connect(db_import['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        docs = conn.execute("SELECT * FROM documents").fetchall()
        assert len(docs) == 1
        doc = docs[0]
        assert doc['type_document'] == 'facture'
        assert doc['annee_document'] == 2026
        assert doc['montant_cents'] == 45000
        assert doc['hash_md5'] != ''

        liaisons_biens = conn.execute(
            "SELECT * FROM document_biens WHERE id_document = ?",
            (doc['id_document'],)
        ).fetchall()
        assert len(liaisons_biens) == 1
        assert liaisons_biens[0]['id_bien'] == db_import['id_bien_A']

        liaisons_locs = conn.execute(
            "SELECT * FROM document_locataires WHERE id_document = ?",
            (doc['id_document'],)
        ).fetchall()
        assert len(liaisons_locs) == 1
        assert liaisons_locs[0]['id_locataire'] == db_import['id_locataire']
    finally:
        conn.close()

def test_route_sauvegarder_session_invalide_redirige(client_app):
    """Documentation retirée de la version publique."""
    response = client_app.post(
        '/documents/importer/sauvegarder',
        data={'id_session': 'session_inconnue'},
        follow_redirects=False,
    )
    assert response.status_code in (302, 303)

def test_route_sauvegarder_sans_bien_reste_en_preview(
    client_app, db_import, pdf_bytes_valide, monkeypatch
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic_module
    monkeypatch.setattr(
        gic_module, 'analyser_document',
        lambda chemin, timeout=120: {'statut': 'ok', 'donnees': {}},
    )

    response = client_app.post(
        '/documents/importer/analyser',
        data={
            'bien': db_import['id_bien_A'],
            'fichier': (io.BytesIO(pdf_bytes_valide), 'doc.pdf'),
        },
        content_type='multipart/form-data',
        follow_redirects=False,
    )
    id_session = response.headers['Location'].rsplit('/', 1)[-1]

    response2 = client_app.post(
        '/documents/importer/sauvegarder',
        data={
            'id_session': id_session,
            'type_document': 'facture',
            'id_bien': '',
        },
        follow_redirects=False,
    )
    _assert_preview_reponse(response2, id_session, etat='refus')
    with sqlite3.connect(db_import['db_path']) as conn:
        assert conn.execute('SELECT COUNT(*) FROM documents').fetchone()[0] == 0

def test_parser_reponse_json_format_standard():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _parser_reponse_json
    texte = (
        '{"type_document": "Quittances de loyer", '
        '"annee_document": 2026, "montant_euros": 1234.56}'
    )
    d = _parser_reponse_json(texte)
    assert d['type_document'] == 'Quittances de loyer'
    assert d['annee_document'] == 2026
    assert d['montant_euros'] == 1234.56

def test_parser_reponse_json_avec_fences_markdown():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _parser_reponse_json
    texte = '```json\n{"type_document": "bail"}\n```'
    d = _parser_reponse_json(texte)
    assert d['type_document'] == 'Contrat de bail'

def test_parser_reponse_json_montant_francais_avec_virgule():
    from services.ia.gemma_import_client import _parser_reponse_json
    texte = '{"montant_euros": "1234,56"}'
    d = _parser_reponse_json(texte)
    assert d['montant_euros'] == 1234.56

def test_parser_reponse_json_invalide_retourne_defauts():
    from services.ia.gemma_import_client import _parser_reponse_json
    d = _parser_reponse_json('pas du JSON du tout')
    assert d['type_document'] is None
    assert d['montant_euros'] is None

def test_parser_reponse_json_vide_retourne_defauts():
    from services.ia.gemma_import_client import _parser_reponse_json
    d = _parser_reponse_json('')
    assert d['type_document'] is None

def test_parser_reponse_json_valeurs_null_normalisees():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _parser_reponse_json
    texte = '{"type_document": "null", "numero_piece": "None", "bailleur_nom": ""}'
    d = _parser_reponse_json(texte)
    assert d['type_document'] is None
    assert d['numero_piece'] is None
    assert d['bailleur_nom'] is None

def test_non_regression_route_apercu_niveau3_existe_toujours(client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/documents/DOC-INCONNU/apercu')

    assert response.status_code == 404

def _assert_preview_reponse(response, id_session, etat='confirmation'):
    """Documentation retirée de la version publique."""
    from bs4 import BeautifulSoup
    from urllib.parse import urlsplit
    assert response.status_code == 200
    form = BeautifulSoup(response.text, 'html.parser').select_one(
        f'form[data-carte-formulaire="import-sauvegarde-{id_session}"]')
    assert form is not None
    assert form['data-carte-etat-saisie'] == etat
    assert form.select_one('[name=id_session]')['value'] == id_session
    assert urlsplit(form['action']).path == '/documents/importer/sauvegarder'
    assert f'/documents/importer/preview/{id_session}/fichier' in response.text
