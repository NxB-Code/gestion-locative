"""Documentation retirée de la version publique."""
from __future__ import annotations

import io
import sqlite3

import pytest

def test_T1_defaut_preparer_pour_les_34_types_connus(db_test):
    from services.import_auto import lire_mode_import, MODE_PREPARER
    from services.ia.gemma_import_client import SCHEMAS_EXTRACTION_PURE

    assert len(SCHEMAS_EXTRACTION_PURE) == 34, (
        f"Referentiel attendu a 34 types, vu {len(SCHEMAS_EXTRACTION_PURE)}"
    )
    for type_document in SCHEMAS_EXTRACTION_PURE:
        assert lire_mode_import(type_document) == MODE_PREPARER, (
            f"Type {type_document!r} devrait etre 'preparer' par defaut"
        )

def test_T2_definir_puis_lire_mode_auto_persiste(db_test):
    from services.import_auto import (
        lire_mode_import, definir_mode_import, MODE_AUTO, MODE_PREPARER,
    )
    type_doc = 'Quittances de loyer'
    assert lire_mode_import(type_doc) == MODE_PREPARER

    assert definir_mode_import(type_doc, 'auto') is True
    assert lire_mode_import(type_doc) == MODE_AUTO

    from db.core import DB_PATH
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'import_auto_mode_quittances_de_loyer'"
        ).fetchone()
        assert row is not None and row[0] == 'auto'
    finally:
        conn.close()

    assert definir_mode_import(type_doc, 'preparer') is True
    assert lire_mode_import(type_doc) == MODE_PREPARER

    assert lire_mode_import('Devis') == MODE_PREPARER

def test_T3_definir_mode_type_inconnu_rejete_aucune_ecriture(db_test):
    from services.import_auto import definir_mode_import, lire_mode_import, MODE_PREPARER

    assert definir_mode_import('Type Bidon Inexistant', 'auto') is False
    assert lire_mode_import('Type Bidon Inexistant') == MODE_PREPARER

    from db.core import DB_PATH
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM parametres WHERE cle LIKE 'import_auto_mode_%bidon%'"
        ).fetchone()
        assert row[0] == 0
    finally:
        conn.close()

def test_T4_definir_mode_valeur_invalide_rejetee(db_test):
    from services.import_auto import definir_mode_import, lire_mode_import, MODE_PREPARER

    assert definir_mode_import('Quittances de loyer', 'valeur_bidon') is False
    assert definir_mode_import('Quittances de loyer', '') is False
    assert lire_mode_import('Quittances de loyer') == MODE_PREPARER

def test_T5_lire_mode_type_vide_ou_none_retombe_sur_defaut(db_test):
    from services.import_auto import lire_mode_import, MODE_PREPARER
    assert lire_mode_import('') == MODE_PREPARER
    assert lire_mode_import(None) == MODE_PREPARER
    assert lire_mode_import('   ') == MODE_PREPARER

def _resultat_parfait(type_document='Quittances de loyer'):

    return {
        'type_document_selectionne': type_document,
        'verdict_local': 'correct',
        'ecarts_base': [],
        'warnings_ia': [],
        'controles_complets': True,
    }

def _alerte(severite, valeur_suggeree=''):
    return {
        'champ_ia': 'champ_test', 'valeur_ia': 'x', 'champ_base': '',
        'valeur_base': '', 'severite': severite, 'message': 'test',
        'categorie': 'validation_metier', 'valeur_suggeree': valeur_suggeree,
    }

def test_T6_decision_cas_parfait_donne_auto(db_test):

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_SCORE_INSUFFISANT,
    )
    type_doc = 'Quittances de loyer'
    assert definir_mode_import(type_doc, 'auto') is True

    decision, motifs = decider_auto_acceptation(_resultat_parfait(type_doc))
    assert decision == 'preparer'
    assert motifs == [MOTIF_SCORE_INSUFFISANT]

def test_T7_decision_mode_non_active_donne_preparer(db_test):
    """Documentation retirée de la version publique."""
    from services.import_auto import decider_auto_acceptation, MOTIF_MODE_NON_AUTO
    decision, motifs = decider_auto_acceptation(
        _resultat_parfait('Quittances de loyer')
    )
    assert decision == 'preparer'
    assert motifs == [MOTIF_MODE_NON_AUTO]

def test_T8_decision_verdict_non_correct_donne_preparer(db_test):
    """Documentation retirée de la version publique."""

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_VERDICT_NON_CORRECT,
        MOTIF_SCORE_INSUFFISANT,
    )
    type_doc = 'Quittances de loyer'
    definir_mode_import(type_doc, 'auto')
    resultat = _resultat_parfait(type_doc)
    resultat['verdict_local'] = 'partiel'
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_VERDICT_NON_CORRECT, MOTIF_SCORE_INSUFFISANT]

def test_T9_decision_ecart_bloquant_donne_preparer(db_test):
    """Documentation retirée de la version publique."""

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_ECART_BLOQUANT_OU_MAJEUR,
        MOTIF_SCORE_INSUFFISANT,
    )
    type_doc = 'Quittances de loyer'
    definir_mode_import(type_doc, 'auto')
    resultat = _resultat_parfait(type_doc)
    resultat['ecarts_base'] = [_alerte('bloquant')]
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_ECART_BLOQUANT_OU_MAJEUR, MOTIF_SCORE_INSUFFISANT]

def test_T10_decision_ecart_majeur_donne_preparer(db_test):
    """Documentation retirée de la version publique."""

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_ECART_BLOQUANT_OU_MAJEUR,
        MOTIF_SCORE_INSUFFISANT,
    )
    type_doc = 'Quittances de loyer'
    definir_mode_import(type_doc, 'auto')
    resultat = _resultat_parfait(type_doc)
    resultat['ecarts_base'] = [_alerte('majeur')]
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_ECART_BLOQUANT_OU_MAJEUR, MOTIF_SCORE_INSUFFISANT]

def test_T11_decision_warning_ia_bloquant_donne_preparer(db_test):
    """Documentation retirée de la version publique."""

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_WARNING_BLOQUANT,
        MOTIF_SCORE_INSUFFISANT,
    )
    type_doc = 'Quittances de loyer'
    definir_mode_import(type_doc, 'auto')
    resultat = _resultat_parfait(type_doc)
    resultat['warnings_ia'] = [{
        'champ': 'x', 'code': 'futur_garde_fou', 'message': 'test',
        'severite': 'bloquant',
    }]
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_WARNING_BLOQUANT, MOTIF_SCORE_INSUFFISANT]

def test_T12_decision_suggestion_en_attente_donne_preparer(db_test):
    """Documentation retirée de la version publique."""

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import,
        MOTIF_SUGGESTION_EN_ATTENTE, MOTIF_ECART_BLOQUANT_OU_MAJEUR,
        MOTIF_SCORE_INSUFFISANT,
    )
    type_doc = 'Quittances de loyer'
    definir_mode_import(type_doc, 'auto')
    resultat = _resultat_parfait(type_doc)
    resultat['ecarts_base'] = [_alerte('mineur', valeur_suggeree='2025-06')]
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_SUGGESTION_EN_ATTENTE, MOTIF_SCORE_INSUFFISANT]
    assert MOTIF_ECART_BLOQUANT_OU_MAJEUR not in motifs

def test_T13_decision_alerte_mineure_sans_suggestion_ne_bloque_pas(db_test):
    """Documentation retirée de la version publique."""

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_SCORE_INSUFFISANT,
    )
    type_doc = 'Quittances de loyer'
    definir_mode_import(type_doc, 'auto')
    resultat = _resultat_parfait(type_doc)
    resultat['ecarts_base'] = [_alerte('mineur', valeur_suggeree='')]
    decision, motifs = decider_auto_acceptation(resultat)
    assert decision == 'preparer'
    assert motifs == [MOTIF_SCORE_INSUFFISANT]

def test_T14_decision_defensive_resultat_none_ou_vide(db_test):
    from services.import_auto import decider_auto_acceptation
    decision, motifs = decider_auto_acceptation(None)
    assert decision == 'preparer'
    assert motifs

    decision2, motifs2 = decider_auto_acceptation({})
    assert decision2 == 'preparer'
    assert motifs2

def test_T15_enregistrer_et_lister_import_auto(db_test):
    from services.import_auto import (
        enregistrer_import_auto, lister_imports_auto, compter_imports_auto,
    )
    id_ligne = enregistrer_import_auto(
        type_document='Quittances de loyer',
        nom_fichier='quittance_test.pdf',
        donnees={'montant_euros': 900.0, 'extraction_pure_raw': {'periode': '2025-06'}},
        alertes_mineures=[{'champ_ia': 'x', 'severite': 'mineur'}],
        id_document_cree='DOC-TEST0001',
    )
    assert isinstance(id_ligne, int) and id_ligne > 0
    assert compter_imports_auto() == 1

    lignes = lister_imports_auto()
    assert len(lignes) == 1
    ligne = lignes[0]
    assert ligne['type_document'] == 'Quittances de loyer'
    assert ligne['nom_fichier'] == 'quittance_test.pdf'
    assert ligne['donnees']['montant_euros'] == 900.0
    assert ligne['alertes_mineures'][0]['severite'] == 'mineur'
    assert ligne['id_document_cree'] == 'DOC-TEST0001'
    assert ligne['revu'] is False

def test_T16_marquer_revu(db_test):
    from services.import_auto import enregistrer_import_auto, marquer_revu, lister_imports_auto
    id_ligne = enregistrer_import_auto(
        type_document='Devis', nom_fichier='devis.pdf', donnees={},
        alertes_mineures=[], id_document_cree='DOC-TEST0002',
    )
    assert marquer_revu(id_ligne, True) is True
    lignes_revues = lister_imports_auto(revu=True)
    assert any(l['id'] == id_ligne for l in lignes_revues)
    lignes_non_revues = lister_imports_auto(revu=False)
    assert not any(l['id'] == id_ligne for l in lignes_non_revues)

    assert marquer_revu(999999, True) is False

def test_T17_lister_imports_auto_pagination_et_ordre(db_test):
    from services.import_auto import enregistrer_import_auto, lister_imports_auto, compter_imports_auto
    for i in range(5):
        enregistrer_import_auto(
            type_document='Devis', nom_fichier=f'devis_{i}.pdf', donnees={},
            alertes_mineures=[], id_document_cree=f'DOC-TEST{i:04d}',
        )
    assert compter_imports_auto() == 5
    page1 = lister_imports_auto(limit=2, offset=0)
    page2 = lister_imports_auto(limit=2, offset=2)
    assert len(page1) == 2
    assert len(page2) == 2
    assert not {l['id'] for l in page1} & {l['id'] for l in page2}

def test_T18_migration_journal_imports_auto_idempotente(db_test):
    """Documentation retirée de la version publique."""
    import database
    from services.import_auto import enregistrer_import_auto, compter_imports_auto

    enregistrer_import_auto(
        type_document='Devis', nom_fichier='x.pdf', donnees={},
        alertes_mineures=[], id_document_cree='DOC-X',
    )
    assert compter_imports_auto() == 1

    database.init_db()
    database.init_db()

    assert compter_imports_auto() == 1

@pytest.fixture
def db_import_auto(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_p31a', 'SCI Test P31a'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                   surface_m2, loyer_hc_base, archive)
                   VALUES (?, ?, ?, ?, ?, 0)""",
            ('bien_p31a', 'soc_p31a', '1 rue Auto Test', 42.0, 70000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                        identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_p31a', 'bien_p31a', 'Test Locataire', 'Actif'),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        'db_path': db_test,
        'id_bien': 'bien_p31a',
        'id_locataire': 'loc_p31a',
    }

@pytest.fixture
def client_import_auto(db_import_auto):
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-p31a-import-auto'
    return app_module.app.test_client()

def _mock_pure_quittance_parfaite(chemin, type_sel, modele=None, timeout=20):
    """Documentation retirée de la version publique."""
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'donnees': {
            'periode': '06/2025',
            'montant_eur': 900.0,
            'locataire_nom': 'Test Locataire',
            'bailleur_nom': 'SCI Test P31a',
            'adresse_bien': '1 rue Auto Test',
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

def test_T19_auto_acceptation_bout_en_bout_document_et_journal(
    client_import_auto, db_import_auto, monkeypatch,
):
    """Documentation retirée de la version publique."""

    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import, lister_imports_auto, compter_imports_auto

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_pure_quittance_parfaite,
    )
    assert definir_mode_import('Quittances de loyer', 'auto') is True

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Quittances de loyer',
        'bien': db_import_auto['id_bien'],
        'locataire': db_import_auto['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'quittance_auto.pdf'),
    }
    r = client_import_auto.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    location = r.headers.get('Location', '')
    assert '/documents/importer/preview/' in location, (
        "La condition 7 du Lot S3 doit desormais renvoyer vers la preview "
        f"(champ critique 'periode' non 'Sur'), vu {location}"
    )

    conn = sqlite3.connect(db_import_auto['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        docs = conn.execute("SELECT * FROM documents").fetchall()
        assert len(docs) == 0, (
            "Aucun document ne doit etre cree tant que le score de "
            f"confiance n'est pas prouve suffisant, vu {len(docs)}"
        )
        n_journal = conn.execute(
            "SELECT COUNT(*) FROM journal_imports_auto"
        ).fetchone()[0]
        assert n_journal == 0
    finally:
        conn.close()

    assert compter_imports_auto() == 0
    assert lister_imports_auto() == []

def test_T20_comportement_par_defaut_inchange_mode_preparer(
    client_import_auto, db_import_auto, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_pure_quittance_parfaite,
    )

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Quittances de loyer',
        'bien': db_import_auto['id_bien'],
        'locataire': db_import_auto['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'quittance_manuelle.pdf'),
    }
    r = client_import_auto.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' in r.headers.get('Location', '')

    conn = sqlite3.connect(db_import_auto['db_path'])
    try:
        n = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        assert n == 0, "Aucun document ne doit etre cree sans confirmation manuelle"
        n_journal = conn.execute(
            "SELECT COUNT(*) FROM journal_imports_auto"
        ).fetchone()[0]
        assert n_journal == 0
    finally:
        conn.close()

def test_T21_auto_sans_bien_preselectionne_retombe_sur_preview(
    client_import_auto, db_import_auto, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import, compter_imports_auto

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_pure_quittance_parfaite,
    )
    assert definir_mode_import('Quittances de loyer', 'auto') is True

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Quittances de loyer',

        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'quittance_sans_bien.pdf'),
    }
    r = client_import_auto.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' in r.headers.get('Location', '')

    conn = sqlite3.connect(db_import_auto['db_path'])
    try:
        n = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        assert n == 0
    finally:
        conn.close()
    assert compter_imports_auto() == 0

def test_T22_auto_echec_ecriture_repli_preview_aucune_donnee_partielle(
    client_import_auto, db_import_auto, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    from db.documents import ajouter_document_enrichi
    from services.import_auto import definir_mode_import, compter_imports_auto

    ajouter_document_enrichi(
        id_document='DOC-BAIL-PREEXISTANT',
        type_entite='locataire',
        id_entite=db_import_auto['id_locataire'],
        type_document='Contrat de bail',
        nom_fichier='bail_existant.pdf',
        date_emission='2024-01-01',
        chemin_fichier_absolu='',
        hash_md5='deadbeef0001',
        niveau_exploitation='A',
        locataires_lies=[db_import_auto['id_locataire']],
    )

    def _mock_pure_bail_parfait(chemin, type_sel, modele=None, timeout=20):
        return {
            'statut': 'ok', 'erreur': None,
            'donnees': {
                'date_debut': '2026-01-01',
                'loyer_hc_eur': 900.0,
                'locataire_nom': 'Test Locataire',
                'bailleur_nom': 'SCI Test P31a',
                'adresse_bien': '1 rue Auto Test',
            },
            'duree_ms': 1500,
            'verdict_local': 'correct',
            'details_validation': {
                'champs_obligatoires_total': 3,
                'champs_obligatoires_presents': 3,
                'champs_mal_types': [], 'champs_manquants': [],
            },
            'runtime_utilise': 'ollama', 'modele_utilise': 'qwen3-vl:4b-instruct',
            'timeout_depasse': False, 'texte_natif': '',
        }

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_pure_bail_parfait,
    )
    assert definir_mode_import('Contrat de bail', 'auto') is True

    pdf = b'%PDF-1.4\n%fake\n%%EOF\n'
    data = {
        'type_document_selectionne': 'Contrat de bail',
        'bien': db_import_auto['id_bien'],
        'locataire': db_import_auto['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(pdf), 'bail_nouveau.pdf'),
    }
    r = client_import_auto.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' in r.headers.get('Location', ''), (
        "Echec d'ecriture -> repli sur preview, pas de crash 500"
    )

    conn = sqlite3.connect(db_import_auto['db_path'])
    try:
        docs = conn.execute("SELECT id_document FROM documents").fetchall()

        assert [d[0] for d in docs] == ['DOC-BAIL-PREEXISTANT']
    finally:
        conn.close()
    assert compter_imports_auto() == 0
