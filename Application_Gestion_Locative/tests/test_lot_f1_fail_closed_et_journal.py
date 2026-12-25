"""Documentation retirée de la version publique."""
from __future__ import annotations

import io
import logging
import sqlite3

import pytest

TYPE_QUITTANCE = 'Quittances de loyer'
TYPE_BAIL = 'Contrat de bail'

_PDF_FICTIF = b'%PDF-1.4\n%fake\n%%EOF\n'

@pytest.fixture
def db_f1fc(db_test):
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_f1fc', 'SCI Test F1FC'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                   surface_m2, loyer_hc_base, archive)
                   VALUES (?, ?, ?, ?, ?, 0)""",
            ('bien_f1fc', 'soc_f1fc', '2 rue Fail Closed', 42.0, 70000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                        identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_f1fc', 'bien_f1fc', 'Locataire Fail Closed', 'Actif'),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        'db_path': db_test,
        'id_bien': 'bien_f1fc',
        'id_locataire': 'loc_f1fc',
    }

@pytest.fixture
def client_f1fc(db_f1fc):
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-lot-f1-fail-closed'
    return app_module.app.test_client()

def _mock_quittance_parfaite(chemin, type_sel, modele=None, timeout=20):
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'donnees': {
            'periode': '06/2025',
            'montant_eur': 900.0,
            'locataire_nom': 'Locataire Fail Closed',
            'bailleur_nom': 'SCI Test F1FC',
            'adresse_bien': '2 rue Fail Closed',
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

def _poster_quittance_auto(client, db_info, nom_fichier):
    data = {
        'type_document_selectionne': TYPE_QUITTANCE,
        'bien': db_info['id_bien'],
        'locataire': db_info['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(_PDF_FICTIF), nom_fichier),
    }
    return client.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )

def _compter(db_path, table):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()

def _flashes(client):
    with client.session_transaction() as sess:
        return list(sess.get('_flashes') or [])

def _assert_repli_preview_sans_ecriture(reponse, db_info):
    assert reponse.status_code in (302, 303)
    assert '/documents/importer/preview/' in reponse.headers.get('Location', ''), (
        "Repli sur le flux preview attendu (decision 'preparer'), "
        f"vu {reponse.headers.get('Location', '')}"
    )
    assert _compter(db_info['db_path'], 'documents') == 0, (
        "AUCUN document ne doit etre ecrit quand un controle n'est pas prouve"
    )
    assert _compter(db_info['db_path'], 'journal_imports_auto') == 0

def test_g1_panne_garde_fous_auto_refusee(client_f1fc, db_f1fc, monkeypatch):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_quittance_parfaite,
    )

    def _garde_fous_ko(*args, **kwargs):
        raise RuntimeError("panne simulee garde-fous (Lot F1 G1)")

    monkeypatch.setattr(gic, 'appliquer_gardes_fous', _garde_fous_ko)
    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True

    r = _poster_quittance_auto(client_f1fc, db_f1fc, 'quittance_g1.pdf')
    _assert_repli_preview_sans_ecriture(r, db_f1fc)

    with client_f1fc.session_transaction() as sess:
        cle = next((k for k in sess.keys() if k.startswith('import_ia_')), None)
        assert cle is not None
        assert sess[cle].get('garde_fous_erreur_technique') is True

def test_g2_panne_detection_ecarts_auto_refusee(
    client_f1fc, db_f1fc, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    import services.detection_ecarts as de
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_quittance_parfaite,
    )

    def _comparer_ko(*args, **kwargs):
        raise RuntimeError("panne simulee detection ecarts (Lot F1 G2)")

    monkeypatch.setattr(de, 'comparer_ia_vs_base', _comparer_ko)
    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True

    r = _poster_quittance_auto(client_f1fc, db_f1fc, 'quittance_g2.pdf')
    _assert_repli_preview_sans_ecriture(r, db_f1fc)

def test_g3_panne_validations_metier_auto_refusee(
    client_f1fc, db_f1fc, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    import services.validations_metier as vm
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_quittance_parfaite,
    )

    def _validations_ko(*args, **kwargs):
        raise RuntimeError("panne simulee validations metier (Lot F1 G3)")

    monkeypatch.setattr(vm, 'valider_donnees_extraction', _validations_ko)
    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True

    r = _poster_quittance_auto(client_f1fc, db_f1fc, 'quittance_g3.pdf')
    _assert_repli_preview_sans_ecriture(r, db_f1fc)

def test_g4_severite_inconnue_critique_auto_refusee(
    client_f1fc, db_f1fc, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    import services.detection_ecarts as de
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_quittance_parfaite,
    )

    def _comparer_severite_inconnue(*args, **kwargs):
        return [{
            'champ_ia': 'locataire_nom', 'valeur_ia': 'x',
            'champ_base': 'identite_complete', 'valeur_base': 'y',
            'severite': 'critique',
            'message': 'ecart de test a severite inconnue',
            'categorie': 'ecart_base',
        }]

    monkeypatch.setattr(de, 'comparer_ia_vs_base', _comparer_severite_inconnue)
    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True

    r = _poster_quittance_auto(client_f1fc, db_f1fc, 'quittance_g4.pdf')
    _assert_repli_preview_sans_ecriture(r, db_f1fc)

def _resultat_controles_ok(type_document=TYPE_QUITTANCE):
    return {
        'type_document_selectionne': type_document,
        'verdict_local': 'correct',
        'ecarts_base': [],
        'warnings_ia': [],
        'controles_complets': True,
    }

def test_g5a_controles_complets_absent_ou_false_donne_preparer(db_test):

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_CONTROLE_NON_PROUVE,
        MOTIF_SCORE_INSUFFISANT,
    )
    definir_mode_import(TYPE_QUITTANCE, 'auto')

    resultat = _resultat_controles_ok()
    del resultat['controles_complets']
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_CONTROLE_NON_PROUVE, MOTIF_SCORE_INSUFFISANT]

    resultat = _resultat_controles_ok()
    resultat['controles_complets'] = False
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_CONTROLE_NON_PROUVE, MOTIF_SCORE_INSUFFISANT]

def test_g5b_garde_fous_erreur_technique_donne_preparer(db_test):
    """Documentation retirée de la version publique."""

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_CONTROLE_NON_PROUVE,
        MOTIF_SCORE_INSUFFISANT,
    )
    definir_mode_import(TYPE_QUITTANCE, 'auto')
    resultat = _resultat_controles_ok()
    resultat['garde_fous_erreur_technique'] = True
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_CONTROLE_NON_PROUVE, MOTIF_SCORE_INSUFFISANT]

def test_g5c_severite_inconnue_donne_preparer(db_test):

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_SEVERITE_INCONNUE,
        MOTIF_SCORE_INSUFFISANT,
    )
    definir_mode_import(TYPE_QUITTANCE, 'auto')

    resultat = _resultat_controles_ok()
    resultat['ecarts_base'] = [{
        'champ_ia': 'x', 'valeur_ia': 'v', 'champ_base': '',
        'valeur_base': '', 'severite': 'critique', 'message': 't',
        'categorie': 'validation_metier', 'valeur_suggeree': '',
    }]
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_SEVERITE_INCONNUE, MOTIF_SCORE_INSUFFISANT]

    resultat = _resultat_controles_ok()
    resultat['warnings_ia'] = [{
        'champ': 'x', 'code': 'w', 'message': 't', 'severite': 'bloquante',
    }]
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert MOTIF_SEVERITE_INCONNUE in motifs

    resultat = _resultat_controles_ok()
    resultat['ecarts_base'] = [{
        'champ_ia': 'x', 'valeur_ia': 'v', 'champ_base': '',
        'valeur_base': '', 'severite': 'info', 'message': 't',
        'categorie': 'ecart_base', 'valeur_suggeree': '',
    }]
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_SCORE_INSUFFISANT]

def test_g5d_type_autre_jamais_auto_dans_le_decider(db_test):
    """Documentation retirée de la version publique."""
    from services.import_auto import (
        decider_auto_acceptation, MOTIF_TYPE_AUTRE_JAMAIS_AUTO,
        _cle_parametre_mode_import,
    )
    from db.operations import set_parametre

    set_parametre(_cle_parametre_mode_import('Autre'), 'auto')

    resultat = _resultat_controles_ok('Autre')
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert MOTIF_TYPE_AUTRE_JAMAIS_AUTO in motifs

def test_g6_definir_mode_import_refuse_autre_en_auto(db_test):
    from services.import_auto import (
        definir_mode_import, lire_mode_import, MODE_PREPARER,
    )
    assert definir_mode_import('Autre', 'auto') is False
    assert lire_mode_import('Autre') == MODE_PREPARER

    assert definir_mode_import('Autre', 'preparer') is True
    assert lire_mode_import('Autre') == MODE_PREPARER

    from db.core import DB_PATH
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'import_auto_mode_autre'"
        ).fetchone()
        assert row is None or row[0] != 'auto'
    finally:
        conn.close()

def test_g6b_route_reglage_autre_auto_refusee_proprement(client_f1fc, db_f1fc):
    """Documentation retirée de la version publique."""
    from services.import_auto import lire_mode_import, MODE_PREPARER

    r = client_f1fc.post(
        '/parametres/import_auto',
        data={'type_document': 'Autre', 'mode': 'auto', 'page': '1'},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    assert lire_mode_import('Autre') == MODE_PREPARER
    categories = [cat for cat, _ in _flashes(client_f1fc)]
    assert 'danger' in categories, (
        "Un flash d'erreur est attendu quand le reglage est refuse, "
        f"vu {_flashes(client_f1fc)}"
    )

def _mock_bail_parfait_journal(chemin, type_sel, modele=None, timeout=20):
    """Documentation retirée de la version publique."""
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'donnees': {
            'date_debut': '2026-01-01',
            'loyer_hc_eur': 900.0,
            'locataire_nom': 'Locataire Fail Closed',
            'bailleur_nom': 'SCI Test F1FC',
            'adresse_bien': '2 rue Fail Closed',
        },
        'duree_ms': 1500,
        'verdict_local': 'correct',
        'details_validation': {
            'champs_obligatoires_total': 3,
            'champs_obligatoires_presents': 3,
            'champs_mal_types': [], 'champs_manquants': [],
        },
        'runtime_utilise': 'ollama',
        'modele_utilise': 'qwen3-vl:4b-instruct',
        'timeout_depasse': False, 'texte_natif': '',
    }

def _poster_bail_auto(client, db_info, nom_fichier):
    data = {
        'type_document_selectionne': TYPE_BAIL,
        'bien': db_info['id_bien'],
        'locataire': db_info['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(_PDF_FICTIF), nom_fichier),
    }
    return client.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )

def test_g7_echec_trace_journal_avant_ecriture_suspend_l_auto(
    client_f1fc, db_f1fc, monkeypatch, caplog,
):
    """Documentation retirée de la version publique."""

    import services.ia.gemma_import_client as gic
    import services.import_auto as ia_mod
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_bail_parfait_journal,
    )

    def _journal_ko(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked (simule G7)")

    monkeypatch.setattr(ia_mod, 'enregistrer_import_auto', _journal_ko)
    assert definir_mode_import(TYPE_BAIL, 'auto') is True

    with caplog.at_level(logging.CRITICAL):
        r = _poster_bail_auto(client_f1fc, db_f1fc, 'bail_g7.pdf')

    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' in r.headers.get('Location', '')
    assert _compter(db_f1fc['db_path'], 'documents') == 0, (
        "AUCUN document ne doit etre ecrit si la trace journal a echoue"
    )
    assert _compter(db_f1fc['db_path'], 'journal_imports_auto') == 0

    flashes = _flashes(client_f1fc)
    warnings = [msg for cat, msg in flashes if cat == 'warning']
    assert any('suspendu' in str(m).lower() for m in warnings), (
        f"Flash veridique de suspension attendu, vu {flashes}"
    )
    assert any(
        rec.levelno == logging.CRITICAL for rec in caplog.records
    ), "logging.critical attendu sur l'echec de trace journal"

def test_g8_echec_journal_apres_insertion_reussie_statut_succes_conserve(
    client_f1fc, db_f1fc, monkeypatch, caplog,
):
    """Documentation retirée de la version publique."""

    import services.ia.gemma_import_client as gic
    import services.import_auto as ia_mod
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_bail_parfait_journal,
    )

    def _completion_ko(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked (simule G8)")

    monkeypatch.setattr(ia_mod, 'completer_import_auto', _completion_ko)
    assert definir_mode_import(TYPE_BAIL, 'auto') is True

    with caplog.at_level(logging.CRITICAL):
        r = _poster_bail_auto(client_f1fc, db_f1fc, 'bail_g8.pdf')

    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' not in r.headers.get('Location', ''), (
        "PAS de repli preview apres une insertion REUSSIE (l'ancien flux "
        "renvoyait le bailleur confirmer un document deja en base -> "
        f"doublon PK), vu {r.headers.get('Location', '')}"
    )

    conn = sqlite3.connect(db_f1fc['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        docs = conn.execute("SELECT * FROM documents").fetchall()
        assert len(docs) == 1
        lignes = conn.execute("SELECT * FROM journal_imports_auto").fetchall()
        assert len(lignes) == 1, (
            "La trace d'intention (Phase A) doit exister meme si sa "
            "confirmation (Phase C) a echoue"
        )
        assert lignes[0]['id_document_cree'] == docs[0]['id_document']
    finally:
        conn.close()

    flashes = _flashes(client_f1fc)
    succes = [msg for cat, msg in flashes if cat == 'success']
    warnings = [msg for cat, msg in flashes if cat == 'warning']
    assert any(
        'automatiquement' in str(m).lower() for m in succes
    ), f"Flash succes veridique attendu, vu {flashes}"
    assert any(
        'journal' in str(m).lower() for m in warnings
    ), f"Avertissement sur la trace de journal attendu, vu {flashes}"
    assert any(
        rec.levelno == logging.CRITICAL for rec in caplog.records
    ), "logging.critical attendu sur l'echec de confirmation de trace"

def test_g9_echec_insertion_compense_la_trace_et_reconfirmation_saine(
    client_f1fc, db_f1fc, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    from db.documents import ajouter_document_enrichi
    from services.import_auto import definir_mode_import

    ajouter_document_enrichi(
        id_document='DOC-BAIL-G9',
        type_entite='locataire',
        id_entite=db_f1fc['id_locataire'],
        type_document=TYPE_BAIL,
        nom_fichier='bail_existant.pdf',
        date_emission='2024-01-01',
        chemin_fichier_absolu='',
        hash_md5='deadbeefg9',
        niveau_exploitation='A',
        locataires_lies=[db_f1fc['id_locataire']],
    )

    def _mock_bail_parfait(chemin, type_sel, modele=None, timeout=20):
        return {
            'statut': 'ok', 'erreur': None,
            'donnees': {
                'date_debut': '2026-01-01',
                'loyer_hc_eur': 900.0,
                'locataire_nom': 'Locataire Fail Closed',
                'bailleur_nom': 'SCI Test F1FC',
                'adresse_bien': '2 rue Fail Closed',
            },
            'duree_ms': 1500,
            'verdict_local': 'correct',
            'details_validation': {
                'champs_obligatoires_total': 3,
                'champs_obligatoires_presents': 3,
                'champs_mal_types': [], 'champs_manquants': [],
            },
            'runtime_utilise': 'ollama',
            'modele_utilise': 'qwen3-vl:4b-instruct',
            'timeout_depasse': False, 'texte_natif': '',
        }

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_bail_parfait,
    )
    assert definir_mode_import(TYPE_BAIL, 'auto') is True

    data = {
        'type_document_selectionne': TYPE_BAIL,
        'bien': db_f1fc['id_bien'],
        'locataire': db_f1fc['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(_PDF_FICTIF), 'bail_g9.pdf'),
    }
    r = client_f1fc.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    location = r.headers.get('Location', '')
    assert '/documents/importer/preview/' in location, (
        f"Echec d'ecriture -> repli preview attendu, vu {location}"
    )

    conn = sqlite3.connect(db_f1fc['db_path'])
    try:
        docs = [
            r0[0] for r0 in conn.execute(
                "SELECT id_document FROM documents"
            ).fetchall()
        ]
        assert docs == ['DOC-BAIL-G9'], f"Aucun document fantome, vu {docs}"
        assert conn.execute(
            "SELECT COUNT(*) FROM journal_imports_auto"
        ).fetchone()[0] == 0, (
            "La trace d'intention doit etre COMPENSEE apres echec d'insertion"
        )
    finally:
        conn.close()

    conn = sqlite3.connect(db_f1fc['db_path'])
    try:
        conn.execute(
            "DELETE FROM document_locataires WHERE id_document = 'DOC-BAIL-G9'"
        )
        conn.execute(
            "DELETE FROM document_biens WHERE id_document = 'DOC-BAIL-G9'"
        )
        conn.execute("DELETE FROM documents WHERE id_document = 'DOC-BAIL-G9'")
        conn.commit()
    finally:
        conn.close()

    id_session = location.rsplit('/', 1)[-1]
    r2 = client_f1fc.post(
        '/documents/importer/sauvegarder',
        data={
            'id_session': id_session,
            'type_document': TYPE_BAIL,
            'id_bien': db_f1fc['id_bien'],
            'id_locataire': db_f1fc['id_locataire'],
        },
        follow_redirects=False,
    )
    assert r2.status_code in (302, 303)
    assert '/documents/importer/preview/' not in r2.headers.get('Location', ''), (
        "La re-confirmation doit aboutir (pas de renvoi preview), "
        f"vu {r2.headers.get('Location', '')}"
    )
    conn = sqlite3.connect(db_f1fc['db_path'])
    try:
        assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 1
    finally:
        conn.close()
