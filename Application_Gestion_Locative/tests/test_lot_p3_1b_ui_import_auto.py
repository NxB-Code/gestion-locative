"""Documentation retirée de la version publique."""
from __future__ import annotations

import html
import io
import re
import sqlite3

import pytest

def test_T1_get_affiche_les_34_types_mode_defaut_preparer(app_test, db_test):
    from services.ia.gemma_import_client import SCHEMAS_EXTRACTION_PURE

    r = app_test.get('/parametres/import_auto')
    assert r.status_code == 200

    body = html.unescape(r.get_data(as_text=True))

    for type_document in SCHEMAS_EXTRACTION_PURE:
        assert type_document in body, f"Type {type_document!r} absent de la page"

    assert body.count('value="preparer" selected>') == len(SCHEMAS_EXTRACTION_PURE)
    assert body.count('value="auto" selected>') == 0

def test_T2_post_change_mode_persiste_et_reaffiche(app_test, db_test):
    from services.import_auto import lire_mode_import, MODE_AUTO

    r = app_test.post(
        '/parametres/import_auto',
        data={'type_document': 'Quittances de loyer', 'mode': 'auto', 'page': '1'},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    assert lire_mode_import('Quittances de loyer') == MODE_AUTO

    r2 = app_test.get('/parametres/import_auto')
    body = r2.get_data(as_text=True)
    assert body.count('value="auto" selected>') == 1

    assert body.count('value="preparer" selected>') == 33

def test_T3_post_type_inconnu_rejete_aucune_ecriture(app_test, db_test):
    from services.import_auto import lire_mode_import, MODE_PREPARER

    r = app_test.post(
        '/parametres/import_auto',
        data={'type_document': 'Type Bidon Inexistant', 'mode': 'auto'},
        follow_redirects=True,
    )
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'Type de document inconnu' in body
    assert lire_mode_import('Type Bidon Inexistant') == MODE_PREPARER

def test_T4_post_mode_invalide_rejete_type_connu_inchange(app_test, db_test):
    from services.import_auto import lire_mode_import, MODE_PREPARER

    r = app_test.post(
        '/parametres/import_auto',
        data={'type_document': 'Devis', 'mode': 'valeur_bidon'},
        follow_redirects=True,
    )
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'invalide' in body.lower()
    assert lire_mode_import('Devis') == MODE_PREPARER

def test_T5_post_vers_preparer_repasse_le_reglage(app_test, db_test):
    from services.import_auto import definir_mode_import, lire_mode_import, MODE_PREPARER

    assert definir_mode_import('Devis', 'auto') is True
    r = app_test.post(
        '/parametres/import_auto',
        data={'type_document': 'Devis', 'mode': 'preparer'},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    assert lire_mode_import('Devis') == MODE_PREPARER

def test_T6_journal_vide_message_et_badge_absent(app_test, db_test):
    r = app_test.get('/parametres/import_auto')
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'Aucun import automatique' in body

    assert 'badge-imports-auto-non-revus' not in body
    assert 'Tout est revu' not in body

def test_T7_journal_affiche_entree_complete(app_test, db_test):
    from services.import_auto import enregistrer_import_auto

    enregistrer_import_auto(
        type_document='Quittances de loyer',
        nom_fichier='quittance_x.pdf',
        donnees={'montant_euros': 900.0},
        alertes_mineures=[{
            'champ_ia': 'periode', 'severite': 'mineur',
            'message': 'Periode reformatee automatiquement',
        }],
        id_document_cree='DOC-TESTP31B',
    )
    r = app_test.get('/parametres/import_auto')
    body = r.get_data(as_text=True)
    assert 'quittance_x.pdf' in body
    assert 'DOC-TESTP31B' in body
    assert 'Periode reformatee automatiquement' in body
    assert '/documents/DOC-TESTP31B/modifier' in body
    m = re.search(
        r'data-testid="badge-imports-auto-non-revus">\s*(\d+)\s*non revu',
        body,
    )
    assert m and int(m.group(1)) == 1

def test_T8_marquer_revu_persiste_et_flash_succes(app_test, db_test):
    from services.import_auto import enregistrer_import_auto, lister_imports_auto

    id_ligne = enregistrer_import_auto(
        type_document='Devis', nom_fichier='devis_y.pdf', donnees={},
        alertes_mineures=[], id_document_cree='DOC-TESTP31B2',
    )
    r = app_test.post(
        f'/parametres/import_auto/marquer_revu/{id_ligne}',
        data={'page': '1'}, follow_redirects=True,
    )
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'marqué comme revu' in body.lower() or 'marque comme revu' in body.lower()

    lignes_revues = lister_imports_auto(revu=True)
    assert any(l['id'] == id_ligne for l in lignes_revues)

def test_T9_marquer_revu_id_inconnu_flash_avertissement(app_test, db_test):
    r = app_test.post(
        '/parametres/import_auto/marquer_revu/999999',
        data={'page': '1'}, follow_redirects=True,
    )
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'introuvable' in body.lower()

def test_T10_pagination_journal_20_par_page(app_test, db_test):
    from services.import_auto import enregistrer_import_auto

    for i in range(25):
        enregistrer_import_auto(
            type_document='Devis', nom_fichier=f'devis_{i:02d}.pdf', donnees={},
            alertes_mineures=[], id_document_cree=f'DOC-PG{i:03d}',
        )
    r1 = app_test.get('/parametres/import_auto')
    body1 = r1.get_data(as_text=True)
    assert body1.count('data-testid="ligne-journal-import-auto"') == 20

    r2 = app_test.get('/parametres/import_auto?page=2')
    body2 = r2.get_data(as_text=True)
    assert body2.count('data-testid="ligne-journal-import-auto"') == 5

def test_T11_badge_documents_liste_absent_si_zero_non_revu(app_test, db_test):
    r = app_test.get('/documents')
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'badge-documents-imports-auto-non-revus' not in body

def test_T12_badge_documents_liste_present_avec_compte_exact(app_test, db_test):
    from services.import_auto import enregistrer_import_auto

    for i in range(2):
        enregistrer_import_auto(
            type_document='Devis', nom_fichier=f'devis_badge_{i}.pdf', donnees={},
            alertes_mineures=[], id_document_cree=f'DOC-BADGE{i}',
        )
    r = app_test.get('/documents')
    body = r.get_data(as_text=True)
    m = re.search(
        r'data-testid="badge-documents-imports-auto-non-revus">\s*(\d+)\s*<',
        body,
    )
    assert m and int(m.group(1)) == 2

def test_T13_encart_import_formulaire_absent_si_zero(app_test, db_test):
    r = app_test.get('/documents/importer')
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'en attente de vérification' not in body

def test_T14_encart_import_formulaire_present_si_non_revu(app_test, db_test):
    from services.import_auto import enregistrer_import_auto

    enregistrer_import_auto(
        type_document='Devis', nom_fichier='devis_badge2.pdf', donnees={},
        alertes_mineures=[], id_document_cree='DOC-BADGE2',
    )
    r = app_test.get('/documents/importer')
    body = r.get_data(as_text=True)
    assert 'en attente de vérification' in body
    assert '/parametres/import_auto' in body

def test_T15_hub_parametres_liste_la_nouvelle_page(app_test, db_test):
    r = app_test.get('/parametres/hub')
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert '/parametres/import_auto' in body
    assert 'Import automatique par type de document' in body

@pytest.fixture
def bien_pour_auto(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_p31b', 'SCI Test P31b'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                   surface_m2, loyer_hc_base, archive)
                   VALUES (?, ?, ?, ?, ?, 0)""",
            ('bien_p31b', 'soc_p31b', '1 rue Auto Test P31b', 42.0, 70000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                        identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_p31b', 'bien_p31b', 'Test Locataire P31b', 'Actif'),
        )
        conn.commit()
    finally:
        conn.close()
    return {'db_path': db_test, 'id_bien': 'bien_p31b', 'id_locataire': 'loc_p31b'}

def _mock_pure_quittance_parfaite(chemin, type_sel, modele=None, timeout=20):
    """Documentation retirée de la version publique."""
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'donnees': {
            'periode': '06/2025',
            'montant_eur': 900.0,
            'locataire_nom': 'Test Locataire P31b',
            'bailleur_nom': 'SCI Test P31b',
            'adresse_bien': '1 rue Auto Test P31b',
        },
        'duree_ms': 1500,
        'verdict_local': 'correct',
        'details_validation': {
            'champs_obligatoires_total': 3,
            'champs_obligatoires_presents': 3,
            'champs_mal_types': [],
            'champs_manquants': [],
        },
        'runtime_utilise': 'ollama',
        'modele_utilise': 'qwen3-vl:4b-instruct',
        'timeout_depasse': False,
        'texte_natif': '',
    }

def _mock_pure_rib_parfait(chemin, type_sel, modele=None, timeout=20):
    """Documentation retirée de la version publique."""
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'donnees': {
            'nom_societe': 'SCI Test P31b',
            'iban': 'FR7699999000011234567890152',
            'bic': 'FICAFRPP',
            'banque_nom': 'Banque Test',
        },
        'duree_ms': 1500,
        'verdict_local': 'correct',
        'details_validation': {
            'champs_obligatoires_total': 2,
            'champs_obligatoires_presents': 2,
            'champs_mal_types': [],
            'champs_manquants': [],
        },
        'runtime_utilise': 'ollama',
        'modele_utilise': 'qwen3-vl:4b-instruct',
        'timeout_depasse': False,
        'texte_natif': '',
    }

def test_T16_flash_auto_acceptation_contient_lien_document_et_journal(
    app_test, bien_pour_auto, monkeypatch,
):

    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_pure_rib_parfait,
    )
    assert definir_mode_import('RIB professionnel', 'auto') is True

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'RIB professionnel',
        'bien': bien_pour_auto['id_bien'],
        'locataire': bien_pour_auto['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'rib_p31b.pdf'),
    }
    r = app_test.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    conn = sqlite3.connect(bien_pour_auto['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        doc = conn.execute("SELECT id_document FROM documents").fetchone()
        assert doc is not None
        id_document_cree = doc['id_document']

        liaisons_biens = conn.execute(
            "SELECT id_bien FROM document_biens WHERE id_document = ?",
            (id_document_cree,)).fetchall()
        assert len(liaisons_biens) == 1
        assert liaisons_biens[0]['id_bien'] == bien_pour_auto['id_bien']
        liaisons_locs = conn.execute(
            "SELECT id_locataire FROM document_locataires WHERE id_document = ?",
            (id_document_cree,)).fetchall()
        assert len(liaisons_locs) == 1
        assert liaisons_locs[0]['id_locataire'] == bien_pour_auto['id_locataire']
    finally:
        conn.close()

    from services.import_auto import lister_imports_auto
    lignes_journal = lister_imports_auto()
    ligne_journal = next(
        l for l in lignes_journal if l.get('id_document_cree') == id_document_cree)
    assert ligne_journal['type_document'] == 'RIB professionnel'
    assert ligne_journal['nom_fichier'] == 'rib_p31b.pdf'
    assert ligne_journal['revu'] is False
    assert ligne_journal['alertes_mineures'] == []

    with app_test.session_transaction() as sess:
        flashes = list(sess.get('_flashes', []))
    assert flashes, "aucun flash trouve dans la session apres l'auto-acceptation"
    categorie, message = flashes[-1]
    assert categorie == 'success'
    message_str = str(message)
    assert f'/documents/{id_document_cree}/modifier' in message_str
    assert '/parametres/import_auto' in message_str
    assert 'journal des imports automatiques' in message_str.lower()

def test_T17_echec_construction_liens_flash_repli_sans_perte_ecriture(
    app_test, bien_pour_auto, monkeypatch,
):
    """Documentation retirée de la version publique."""

    import services.ia.gemma_import_client as gic

    import routes.documents_import as documents_route
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_pure_rib_parfait,
    )
    assert definir_mode_import('RIB professionnel', 'auto') is True

    url_for_original = documents_route.url_for
    liens_en_echec = []
    def _url_for_qui_echoue(endpoint, **kwargs):
        if endpoint in ('documents.documents_modifier', 'parametres.parametres_import_auto'):
            liens_en_echec.append(endpoint)
            raise RuntimeError("boom — lien de confirmation indisponible (test defensif)")
        return url_for_original(endpoint, **kwargs)

    monkeypatch.setattr(documents_route, 'url_for', _url_for_qui_echoue)

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'RIB professionnel',
        'bien': bien_pour_auto['id_bien'],
        'locataire': bien_pour_auto['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'rib_repli.pdf'),
    }
    r = app_test.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )

    assert r.status_code in (200, 302, 303)

    conn = sqlite3.connect(bien_pour_auto['db_path'])
    try:
        n = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    finally:
        conn.close()
    assert n == 1, "Le document deja ecrit ne doit jamais etre perdu"
    assert liens_en_echec == ['documents.documents_modifier']
