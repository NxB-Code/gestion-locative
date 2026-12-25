"""Documentation retirée de la version publique."""
from __future__ import annotations

import io
import os
import sqlite3
import sys
from unittest.mock import MagicMock

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RACINE not in sys.path:
    sys.path.insert(0, _RACINE)

def test_T1_table_cache_extraction_ia_creee_par_init_db(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:

        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='cache_extraction_ia'"
        ).fetchone()
        assert row is not None, (
            "La table cache_extraction_ia doit etre creee par init_db."
        )

        cols_pk = conn.execute(
            "PRAGMA table_info(cache_extraction_ia)"
        ).fetchall()

        pk_cols = sorted(c[1] for c in cols_pk if c[5] > 0)
        assert pk_cols == sorted([
            'hash_md5_pdf', 'type_document_selectionne', 'modele_utilise',
        ])

        idx = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' "
            "AND name='idx_cache_extraction_date'"
        ).fetchone()
        assert idx is not None, (
            "L'index idx_cache_extraction_date doit exister."
        )
    finally:
        conn.close()

def test_T2_ecrire_cache_insere_ligne(db_test):
    """Documentation retirée de la version publique."""
    from services.cache_ia import ecrire_cache

    ok = ecrire_cache(
        hash_md5='a' * 32,
        type_document='Contrat de bail',
        modele='maternion/qianfan-ocr:4b',
        pipeline='multimodal_direct',
        donnees={'date_debut': '2024-09-01', 'loyer_hc_eur': 850.0},
        warnings=[{'champ': 'loyer_hc_eur', 'message': 'cas test'}],
        duree_ms=4200,
    )
    assert ok is True

    conn = sqlite3.connect(db_test)
    try:
        row = conn.execute(
            "SELECT hash_md5_pdf, type_document_selectionne, modele_utilise, "
            "pipeline_utilise, donnees_extraction_json, warnings_json, "
            "duree_ms FROM cache_extraction_ia"
        ).fetchone()
        assert row is not None
        assert row[0] == 'a' * 32
        assert row[1] == 'Contrat de bail'
        assert row[2] == 'maternion/qianfan-ocr:4b'
        assert row[3] == 'multimodal_direct'
        assert '"date_debut"' in row[4]
        assert '"loyer_hc_eur"' in row[4]
        assert 'cas test' in row[5]
        assert row[6] == 4200
    finally:
        conn.close()

def test_T3_lire_cache_hit_retourne_donnees(db_test):
    """Documentation retirée de la version publique."""
    from services.cache_ia import ecrire_cache, lire_cache

    ecrire_cache(
        hash_md5='b' * 32,
        type_document='Quittance',
        modele='maternion/qianfan-ocr:4b',
        pipeline='multimodal_direct',
        donnees={'mois': '2024-10', 'montant_eur': 950.0},
        warnings=[],
        duree_ms=3800,
    )
    hit = lire_cache('b' * 32, 'Quittance', 'maternion/qianfan-ocr:4b')
    assert hit is not None
    assert hit['source'] == 'cache'
    assert hit['duree_ms_cache'] == 0
    assert hit['donnees'] == {'mois': '2024-10', 'montant_eur': 950.0}
    assert hit['warnings'] == []
    assert hit['pipeline_utilise'] == 'multimodal_direct'
    assert hit['modele_utilise'] == 'maternion/qianfan-ocr:4b'
    assert hit['duree_ms'] == 3800
    assert hit['date_cache']

def test_T4_lire_cache_miss_hash_inconnu(db_test):
    """Documentation retirée de la version publique."""
    from services.cache_ia import lire_cache
    assert lire_cache('z' * 32, 'Contrat de bail',
                      'maternion/qianfan-ocr:4b') is None

def test_T4b_lire_cache_miss_si_type_different(db_test):
    """Documentation retirée de la version publique."""
    from services.cache_ia import ecrire_cache, lire_cache

    ecrire_cache(
        hash_md5='c' * 32, type_document='Contrat de bail',
        modele='m1', pipeline='multimodal_direct',
        donnees={'a': 1}, warnings=[], duree_ms=100,
    )
    assert lire_cache('c' * 32, 'Quittance', 'm1') is None

    assert lire_cache('c' * 32, 'Contrat de bail', 'm1') is not None

def test_T4c_lire_cache_miss_si_modele_different(db_test):
    """Documentation retirée de la version publique."""
    from services.cache_ia import ecrire_cache, lire_cache

    ecrire_cache(
        hash_md5='d' * 32, type_document='Contrat de bail',
        modele='qianfan', pipeline='multimodal_direct',
        donnees={'a': 1}, warnings=[], duree_ms=100,
    )
    assert lire_cache('d' * 32, 'Contrat de bail', 'gemma') is None

def test_T5_insert_or_replace_ecrase_meme_cle(db_test):
    """Documentation retirée de la version publique."""
    from services.cache_ia import ecrire_cache, lire_cache

    ecrire_cache(
        hash_md5='e' * 32, type_document='Contrat de bail',
        modele='m1', pipeline='multimodal_direct',
        donnees={'loyer_hc_eur': 800.0}, warnings=[], duree_ms=3000,
    )
    ecrire_cache(
        hash_md5='e' * 32, type_document='Contrat de bail',
        modele='m1', pipeline='ocr_cascade',
        donnees={'loyer_hc_eur': 850.0}, warnings=[], duree_ms=12000,
    )

    conn = sqlite3.connect(db_test)
    try:
        n = conn.execute(
            "SELECT COUNT(*) FROM cache_extraction_ia "
            "WHERE hash_md5_pdf = ? AND type_document_selectionne = ? "
            "AND modele_utilise = ?",
            ('e' * 32, 'Contrat de bail', 'm1'),
        ).fetchone()[0]
        assert n == 1
    finally:
        conn.close()

    hit = lire_cache('e' * 32, 'Contrat de bail', 'm1')
    assert hit is not None
    assert hit['donnees']['loyer_hc_eur'] == 850.0
    assert hit['pipeline_utilise'] == 'ocr_cascade'
    assert hit['duree_ms'] == 12000

@pytest.fixture
def db_import_cache(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_cache', 'SCI Cache Test'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
            ('bien_cache_A', 'soc_cache', '5 rue du Cache',
             40.0, 80000),
        )

        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete,
                   date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail,
                   depot_garantie, nb_mois_dg, statut_locataire)
               VALUES (?, ?, 'MARTIN Claire', '2025-03-01', '2028-02-29',
                       85000, 5000, 85000, 1, 'Actif')""",
            ('loc_cache_A', 'bien_cache_A'),
        )
        conn.commit()
    finally:
        conn.close()
    return {'db_path': db_test, 'id_bien_A': 'bien_cache_A', 'id_locataire': 'loc_cache_A'}

@pytest.fixture
def client_cache(db_import_cache):
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-cache'
    return app_module.app.test_client()

def _resultat_extraction_pure_succes(verdict='correct'):
    """Documentation retirée de la version publique."""
    return {
        'statut': 'ok',
        'erreur': None,
        'type_document_selectionne': 'Contrat de bail',
        'type_resolu_schema': 'Contrat de bail',
        'donnees': {
            'date_debut': '2024-09-01', 'date_fin': '2027-08-31',
            'loyer_hc_eur': 850.0, 'charges_eur': 50.0,
        },
        'duree_ms': 4200,
        'score_confiance': None,
        'timeout_depasse': False,
        'verdict_local': verdict,
        'details_validation': {},
        'runtime_utilise': 'ollama',
        'modele_utilise': 'maternion/qianfan-ocr:4b',
        'longueur_prompt': 600, 'timeout_configure_s': 20,
    }

def _patcher_pipeline_pour_route(monkeypatch, resultat_pur):
    """Documentation retirée de la version publique."""
    import services.scan_detector as scan_detector
    import services.ia.gemma_import_client as gic
    import services.cache_ia as cache_ia

    monkeypatch.setattr(
        scan_detector, 'analyser_extractibilite_pdf',
        lambda chemin: {
            'nb_pages': 1, 'nb_chars_total': 5000,
            'nb_chars_par_page': [5000],
            'moyenne_chars_par_page': 5000.0,
            'est_scan_degrade': False, 'raison': 'natif',
            'erreur': None,
        },
    )

    appel_compteur = {'n': 0}

    def _fake_extraction(chemin, type_sel, timeout=20):
        appel_compteur['n'] += 1
        return resultat_pur

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _fake_extraction,
    )

    monkeypatch.setattr(
        cache_ia, 'obtenir_modele_actif_pour_cache',
        lambda: 'maternion/qianfan-ocr:4b',
    )
    return appel_compteur

def test_T6_cache_hit_court_circuite_appel_ia(
    client_cache, db_import_cache, monkeypatch,
):
    """Documentation retirée de la version publique."""
    from services.cache_ia import ecrire_cache

    pdf = b'%PDF-1.4\n%%EOF cache_t6\n'
    import hashlib
    hash_md5 = hashlib.md5(pdf).hexdigest()

    ecrire_cache(
        hash_md5=hash_md5,
        type_document='Contrat de bail',
        modele='maternion/qianfan-ocr:4b',
        pipeline='multimodal_direct',
        donnees={'date_debut': '2023-01-01', 'loyer_hc_eur': 700.0},
        warnings=[],
        duree_ms=3800,
    )

    appel = _patcher_pipeline_pour_route(
        monkeypatch, _resultat_extraction_pure_succes('correct'),
    )

    data = {
        'bien': db_import_cache['id_bien_A'],
        'type_document_selectionne': 'Contrat de bail',
        'origine': 'locataire',
        'id_entite_source': db_import_cache['id_locataire'],
        'fichier': (io.BytesIO(pdf), 'bail_cache_T6.pdf'),
    }
    response = client_cache.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=True,
    )
    assert response.status_code == 200
    html = response.data.decode('utf-8', errors='ignore')
    assert "deja analyse" in html, (
        "Le flash info 'Document deja analyse precedemment' doit "
        "s'afficher en cache hit."
    )
    assert appel['n'] == 0, (
        "Aucun appel IA ne doit avoir lieu en cache hit "
        f"(observe : {appel['n']})."
    )

def test_T7_cache_miss_appelle_ia_et_ecrit_cache(
    client_cache, db_import_cache, monkeypatch,
):
    """Documentation retirée de la version publique."""
    pdf = b'%PDF-1.4\n%%EOF cache_t7\n'
    import hashlib
    hash_md5 = hashlib.md5(pdf).hexdigest()

    appel = _patcher_pipeline_pour_route(
        monkeypatch, _resultat_extraction_pure_succes('correct'),
    )

    data = {
        'bien': db_import_cache['id_bien_A'],
        'type_document_selectionne': 'Contrat de bail',
        'origine': 'locataire',
        'id_entite_source': db_import_cache['id_locataire'],
        'fichier': (io.BytesIO(pdf), 'bail_miss_T7.pdf'),
    }
    response = client_cache.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=True,
    )
    assert response.status_code == 200
    assert appel['n'] == 1, (
        f"L'IA doit etre appelee exactement une fois (observe : {appel['n']})."
    )

    conn = sqlite3.connect(db_import_cache['db_path'])
    try:
        row = conn.execute(
            "SELECT hash_md5_pdf, type_document_selectionne, modele_utilise, "
            "pipeline_utilise FROM cache_extraction_ia "
            "WHERE hash_md5_pdf = ?",
            (hash_md5,),
        ).fetchone()
        assert row is not None, (
            "L'extraction reussie doit etre ecrite en cache."
        )
        assert row[1] == 'Contrat de bail'
        assert row[2] == 'maternion/qianfan-ocr:4b'
        assert row[3] == 'multimodal_direct'
    finally:
        conn.close()

@pytest.mark.parametrize('verdict_echec', ['rate_contenu', 'rate_timeout'])
def test_T8_pas_de_cache_si_verdict_rate(
    client_cache, db_import_cache, monkeypatch, verdict_echec,
):
    """Documentation retirée de la version publique."""
    pdf = (b'%PDF-1.4\n%%EOF cache_t8 ' + verdict_echec.encode() + b'\n')
    import hashlib
    hash_md5 = hashlib.md5(pdf).hexdigest()

    resultat = _resultat_extraction_pure_succes(verdict_echec)

    resultat['donnees'] = {}
    if verdict_echec == 'rate_timeout':
        resultat['timeout_depasse'] = True
    appel = _patcher_pipeline_pour_route(monkeypatch, resultat)

    data = {
        'bien': db_import_cache['id_bien_A'],
        'type_document_selectionne': 'Contrat de bail',
        'origine': 'locataire',
        'id_entite_source': db_import_cache['id_locataire'],
        'fichier': (io.BytesIO(pdf), f'bail_t8_{verdict_echec}.pdf'),
    }
    response = client_cache.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=True,
    )

    assert response.status_code == 200

    conn = sqlite3.connect(db_import_cache['db_path'])
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM cache_extraction_ia "
            "WHERE hash_md5_pdf = ?",
            (hash_md5,),
        ).fetchone()
        assert row[0] == 0, (
            f"Aucun cache attendu pour verdict={verdict_echec} "
            f"(observe : {row[0]} ligne(s))."
        )
    finally:
        conn.close()

def test_T8c_pas_de_cache_si_statut_erreur(
    client_cache, db_import_cache, monkeypatch,
):
    """Documentation retirée de la version publique."""
    pdf = b'%PDF-1.4\n%%EOF cache_t8c\n'
    import hashlib
    hash_md5 = hashlib.md5(pdf).hexdigest()

    resultat_erreur = {
        'statut': 'erreur',
        'erreur': "Ollama n'est pas joignable sur 127.0.0.1:11434.",
        'donnees': {},
        'duree_ms': 0,
        'modele_utilise': None,
    }
    _patcher_pipeline_pour_route(monkeypatch, resultat_erreur)

    data = {
        'bien': db_import_cache['id_bien_A'],
        'type_document_selectionne': 'Contrat de bail',
        'origine': 'locataire',
        'id_entite_source': db_import_cache['id_locataire'],
        'fichier': (io.BytesIO(pdf), 'bail_t8c_erreur.pdf'),
    }
    response = client_cache.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=True,
    )
    assert response.status_code == 200
    conn = sqlite3.connect(db_import_cache['db_path'])
    try:
        n = conn.execute(
            "SELECT COUNT(*) FROM cache_extraction_ia "
            "WHERE hash_md5_pdf = ?",
            (hash_md5,),
        ).fetchone()[0]
        assert n == 0, "Erreur Ollama -> aucune ecriture cache."
    finally:
        conn.close()

def test_T9_purger_cache_ancien_supprime_lignes_anciennes(db_test):
    """Documentation retirée de la version publique."""
    from services.cache_ia import ecrire_cache, purger_cache_ancien

    ecrire_cache(
        hash_md5='r' * 32, type_document='X', modele='m1',
        pipeline='multimodal_direct',
        donnees={}, warnings=[], duree_ms=0,
    )

    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            """INSERT INTO cache_extraction_ia (
                hash_md5_pdf, type_document_selectionne, modele_utilise,
                pipeline_utilise, donnees_extraction_json, warnings_json,
                duree_ms, date_cache
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            ('o' * 32, 'X', 'm1', 'multimodal_direct',
             '{}', '[]', 0, '2020-01-01 00:00:00'),
        )
        conn.commit()
    finally:
        conn.close()
    n_supprimes = purger_cache_ancien(jours_max=30)
    assert n_supprimes >= 1

    conn = sqlite3.connect(db_test)
    try:
        n_total = conn.execute(
            "SELECT COUNT(*) FROM cache_extraction_ia"
        ).fetchone()[0]
        assert n_total == 1
        nom_restant = conn.execute(
            "SELECT hash_md5_pdf FROM cache_extraction_ia"
        ).fetchone()[0]
        assert nom_restant == 'r' * 32
    finally:
        conn.close()

def test_T10_purge_cache_ia_declenchee_une_fois_hors_testing(
    db_test, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import app as app_module
    from services import cache_ia

    monkeypatch.setattr(app_module, '_db_initialized', False)
    appels: list[int] = []
    monkeypatch.setattr(
        cache_ia, 'purger_cache_ancien',
        lambda jours_max=90: appels.append(jours_max) or 0,
    )
    monkeypatch.setattr(app_module, 'backup_db_auto', lambda **kw: None)
    monkeypatch.setattr(app_module, 'cleanup_old_backups', lambda **kw: None)

    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['TESTING'] = False
    monkeypatch.setattr(app_module, '_cache_ia_purge_fait', False)

    with app_module.app.test_client() as client:
        client.get('/verifier/token-inexistant-t10')
    assert appels == [app_module.CACHE_IA_RETENTION_JOURS], (
        f"La purge cache IA doit etre declenchee 1 fois hors TESTING avec "
        f"la retention nommee CACHE_IA_RETENTION_JOURS, observe : {appels}"
    )

    with app_module.app.test_client() as client:
        client.get('/verifier/token-inexistant-t10-bis')
    assert appels == [app_module.CACHE_IA_RETENTION_JOURS], (
        "La purge cache IA ne doit avoir lieu qu'une seule fois par "
        f"process, observe : {appels}"
    )

    app_module.app.config['TESTING'] = True

def test_T10b_purge_cache_ia_jamais_declenchee_en_testing(
    db_test, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import app as app_module
    from services import cache_ia

    monkeypatch.setattr(app_module, '_db_initialized', False)
    appels: list[int] = []
    monkeypatch.setattr(
        cache_ia, 'purger_cache_ancien',
        lambda jours_max=90: appels.append(jours_max) or 0,
    )

    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    monkeypatch.setattr(app_module, '_cache_ia_purge_fait', False)

    with app_module.app.test_client() as client:
        client.get('/verifier/token-inexistant-t10b')

    assert appels == [], (
        f"Aucune purge cache IA ne doit avoir lieu en mode TESTING, "
        f"observe : {appels}"
    )
