"""Documentation retirée de la version publique."""
from __future__ import annotations

import io
import logging
import sqlite3

import pytest

TYPE_QUITTANCE = 'Quittances de loyer'
TYPE_BAIL = 'Contrat de bail'

_PDF_FICTIF = b'%PDF-1.4\n%fake-f4\n%%EOF\n'

@pytest.fixture
def db_f4(db_test):
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_f4', 'SCI Test F4'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                   surface_m2, loyer_hc_base, archive)
                   VALUES (?, ?, ?, ?, ?, 0)""",
            ('bien_f4', 'soc_f4', '4 rue Cloture', 40.0, 60000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                        identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_f4', 'bien_f4', 'Locataire Cloture', 'Actif'),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        'db_path': db_test,
        'id_bien': 'bien_f4',
        'id_locataire': 'loc_f4',
    }

@pytest.fixture
def client_f4(db_f4):
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-lot-f4-cloture'
    return app_module.app.test_client()

def _mock_quittance_parfaite(chemin, type_sel, modele=None, timeout=20):
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'donnees': {
            'periode': '06/2025',
            'montant_eur': 900.0,
            'locataire_nom': 'Locataire Cloture',
            'bailleur_nom': 'SCI Test F4',
            'adresse_bien': '4 rue Cloture',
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

def _poster_quittance(client, db_info, nom_fichier, contenu=_PDF_FICTIF):
    data = {
        'type_document_selectionne': TYPE_QUITTANCE,
        'bien': db_info['id_bien'],
        'locataire': db_info['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(contenu), nom_fichier),
    }
    return client.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )

def _mock_bail_parfait_f4(chemin, type_sel, modele=None, timeout=20):
    """Documentation retirée de la version publique."""
    return {
        'statut': 'ok', 'erreur': None,
        'type_document_selectionne': type_sel,
        'donnees': {
            'date_debut': '2025-06-01',
            'loyer_hc_eur': 900.0,
            'locataire_nom': 'Locataire Cloture',
            'bailleur_nom': 'SCI Test F4',
            'adresse_bien': '4 rue Cloture',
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

def _poster_bail(client, db_info, nom_fichier, contenu=_PDF_FICTIF):
    data = {
        'type_document_selectionne': TYPE_BAIL,
        'bien': db_info['id_bien'],
        'locataire': db_info['id_locataire'],
        'origine': 'global',
        'fichier': (io.BytesIO(contenu), nom_fichier),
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

def test_f4_b1a_fenetre_post_commit_document_et_trace_conserves(
    client_f4, db_f4, monkeypatch, caplog,
):
    """Documentation retirée de la version publique."""

    import services.ia.gemma_import_client as gic
    import db.documents as db_docs
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_bail_parfait_f4,
    )

    def _liaison_ko(*args, **kwargs):
        raise sqlite3.OperationalError(
            "database is locked (panne simulee fenetre post-commit F4)"
        )

    monkeypatch.setattr(db_docs, 'lier_document_a_locataire', _liaison_ko)
    assert definir_mode_import(TYPE_BAIL, 'auto') is True

    with caplog.at_level(logging.CRITICAL):
        r = _poster_bail(client_f4, db_f4, 'bail_f4_b1a.pdf')

    assert r.status_code in (302, 303)
    location = r.headers.get('Location', '')
    assert '/documents/importer/preview/' not in location, (
        "PAS de repli preview quand le document EST en base (la "
        f"re-confirmation produirait un doublon PK), vu {location}"
    )

    conn = sqlite3.connect(db_f4['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        docs = conn.execute("SELECT * FROM documents").fetchall()
        lignes = conn.execute("SELECT * FROM journal_imports_auto").fetchall()
        assert len(docs) == 1, "Le document committe doit rester en base"
        assert len(lignes) == 1, (
            "La trace journal Phase A ne doit PLUS etre supprimee quand le "
            "document est reellement en base (violation D2 prouvee par la "
            "revue de cloture)"
        )
        assert lignes[0]['id_document_cree'] == docs[0]['id_document'], (
            "La trace doit etre completee avec l'id du document en base"
        )
    finally:
        conn.close()

    flashes = _flashes(client_f4)
    tous_les_messages = [str(m) for _, m in flashes]
    assert not any(
        'aucun document' in m.lower() for m in tous_les_messages
    ), f"Plus jamais de flash mensonger « aucun document », vu {flashes}"
    warnings = [str(m) for cat, m in flashes if cat == 'warning']
    assert any(
        'enregistr' in m.lower()
        and 'journal des imports automatiques' in m.lower()
        for m in warnings
    ), f"Flash veridique de succes partiel attendu, vu {flashes}"

    with client_f4.session_transaction() as sess:
        cles_import = [k for k in sess.keys() if k.startswith('import_ia_')]
    assert cles_import == [], (
        f"Aucune session preview ne doit subsister, vu {cles_import}"
    )

    r2 = client_f4.post(
        '/documents/importer/sauvegarder',
        data={
            'id_session': 'session-inexistante-f4',
            'type_document': TYPE_BAIL,
            'id_bien': db_f4['id_bien'],
            'id_locataire': db_f4['id_locataire'],
        },
        follow_redirects=False,
    )
    assert r2.status_code in (302, 303)
    assert _compter(db_f4['db_path'], 'documents') == 1, (
        "Pas de doublon apres tentative de re-confirmation"
    )

    assert any(
        rec.levelno == logging.CRITICAL for rec in caplog.records
    ), "logging.critical attendu sur l'echec post-commit"

def test_f4_b1b_echec_avant_insertion_compensation_et_repli_inchanges(
    client_f4, db_f4, monkeypatch,
):
    """Documentation retirée de la version publique."""

    import services.ia.gemma_import_client as gic
    import db.documents as db_docs
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_bail_parfait_f4,
    )

    def _validation_ko(*args, **kwargs):
        raise ValueError("panne simulee AVANT insertion (F4-B1b)")

    monkeypatch.setattr(
        db_docs, 'valider_liaison_document_locataire', _validation_ko,
    )
    assert definir_mode_import(TYPE_BAIL, 'auto') is True

    r = _poster_bail(client_f4, db_f4, 'bail_f4_b1b.pdf')

    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' in r.headers.get('Location', ''), (
        "Echec pre-insertion -> repli preview attendu (comportement F1), "
        f"vu {r.headers.get('Location', '')}"
    )
    assert _compter(db_f4['db_path'], 'documents') == 0
    assert _compter(db_f4['db_path'], 'journal_imports_auto') == 0, (
        "La trace d'intention doit etre COMPENSEE quand le document n'est "
        "pas en base"
    )
    warnings = [str(m) for cat, m in _flashes(client_f4) if cat == 'warning']
    assert any('aucun document' in m.lower() for m in warnings), (
        f"Flash veridique « aucun document » attendu, vu {warnings}"
    )

def test_f4_m1a_faux_positifs_prouves_par_la_revue_ne_declenchent_plus():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction

    cas = [

        (
            {'loyer_encaisse_eur': 1200.0},
            "Remboursement du capital de l'emprunt : 450,00 EUR. "
            "Loyers encaisses : 1 200,00 EUR",
        ),

        (
            {'montant_total_charges_eur': 850.0},
            "Honoraires de gestion a deduire du prochain appel",
        ),

        (
            {'montant_budget_eur': 12000.0},
            "L'excedent budgetaire de l'exercice precedent est reporte",
        ),

        (
            {'montant_eur': 900.0},
            "Pour toute demande de remboursement de caution, adressez-vous "
            "au bailleur",
        ),
    ]
    for donnees, texte in cas:
        alertes = valider_donnees_extraction(donnees, texte_source=texte)
        bloquantes = [a for a in alertes if a.get('severite') == 'bloquant']
        assert bloquantes == [], (
            f"Aucune alerte BLOQUANTE attendue pour {texte!r}, "
            f"vu {bloquantes}"
        )

def test_f4_m1b_locutions_discriminantes_toujours_positives():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction

    for texte in (
        "solde crediteur constate sur votre compte",
        "solde excedentaire reporte a votre credit",
        "excedent en votre faveur",
        "un trop-percu vous sera restitue",
        "montant trop verse sur l'appel de fonds",
    ):
        alertes = valider_donnees_extraction(
            {'montant_eur': 85.2}, texte_source=texte,
        )
        cibles = [a for a in alertes if a['champ_ia'] == 'montant_eur']
        assert len(cibles) == 1, (
            f"Alerte crediteur attendue pour {texte!r}, vu {alertes}"
        )
        assert cibles[0]['severite'] == 'bloquant'
        assert cibles[0]['valeur_suggeree'] == '-85.2'

def test_f4_m1c_mots_isoles_retires_de_la_liste():
    """Documentation retirée de la version publique."""
    from services.validations_metier import MOTS_CLEFS_CREDITEUR

    retires = {
        'remboursement', 'remboursements',
        'excedent', 'excedents',
        'a deduire',
    }
    presents = retires.intersection(MOTS_CLEFS_CREDITEUR)
    assert presents == set(), (
        f"Mots isoles sur-declenchants reintroduits : {presents}"
    )

def _confirmer_manuellement_avec_montant(
    client, db_info, monkeypatch, montant_str, nom_fichier, contenu,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_quittance_parfaite,
    )
    r = _poster_quittance(client, db_info, nom_fichier, contenu=contenu)
    assert r.status_code in (302, 303)
    location = r.headers.get('Location', '')
    assert '/documents/importer/preview/' in location, (
        f"Flux preview attendu (mode 'preparer' par defaut), vu {location}"
    )
    id_session = location.rsplit('/', 1)[-1]

    r2 = client.post(
        '/documents/importer/sauvegarder',
        data={
            'id_session': id_session,
            'type_document': TYPE_QUITTANCE,
            'id_bien': db_info['id_bien'],
            'id_locataire': db_info['id_locataire'],
            'montant_euros': montant_str,
        },
        follow_redirects=False,
    )
    assert r2.status_code in (302, 303)
    assert '/documents/importer/preview/' not in r2.headers.get('Location', ''), (
        "La confirmation manuelle doit aboutir, "
        f"vu {r2.headers.get('Location', '')}"
    )
    conn = sqlite3.connect(db_info['db_path'])
    try:
        rows = conn.execute(
            "SELECT montant_cents FROM documents ORDER BY date_indexation"
        ).fetchall()
        return rows[-1][0]
    finally:
        conn.close()

def test_f4_m1_chemin_manuel_montant_separateur_u202f(
    client_f4, db_f4, monkeypatch,
):
    """Documentation retirée de la version publique."""
    montant_cents = _confirmer_manuellement_avec_montant(
        client_f4, db_f4, monkeypatch,
        montant_str='1 234,56',
        nom_fichier='quittance_f4_m1_u202f.pdf',
        contenu=_PDF_FICTIF + b'%u202f\n',
    )
    assert montant_cents == 123456

def test_f4_m1_chemin_manuel_montant_separateur_u00a0(
    client_f4, db_f4, monkeypatch,
):
    """Documentation retirée de la version publique."""
    montant_cents = _confirmer_manuellement_avec_montant(
        client_f4, db_f4, monkeypatch,
        montant_str='1 234,56',
        nom_fichier='quittance_f4_m1_u00a0.pdf',
        contenu=_PDF_FICTIF + b'%u00a0\n',
    )
    assert montant_cents == 123456

def test_f4_m2_deux_alertes_distinctes_meme_champ_message_journalisees():
    """Documentation retirée de la version publique."""
    from services.import_auto import construire_alertes_journal

    e1 = {
        'champ_ia': 'periode', 'valeur_ia': '06/2025',
        'champ_base': '', 'valeur_base': '',
        'severite': 'info', 'message': 'valeur inhabituelle',
        'categorie': 'ecart_base', 'valeur_suggeree': '',
    }
    e2 = {**e1, 'valeur_ia': '07/2025'}

    alertes = construire_alertes_journal([e1, e2], [])
    assert len(alertes) == 2, (
        f"Deux alertes distinctes doivent laisser DEUX traces, vu {alertes}"
    )
    assert {a['valeur_ia'] for a in alertes} == {'06/2025', '07/2025'}

def test_f4_m2_vraie_copie_toujours_dedupliquee():
    """Documentation retirée de la version publique."""
    from services.import_auto import construire_alertes_journal

    e1 = {
        'champ_ia': 'periode', 'valeur_ia': '06/2025',
        'champ_base': '', 'valeur_base': '',
        'severite': 'mineur', 'message': 'copie exacte',
        'categorie': 'ecart_base', 'valeur_suggeree': '',
    }
    alertes = construire_alertes_journal([e1, dict(e1)], [])
    assert len(alertes) == 1, f"Une seule entree attendue, vu {alertes}"

def test_f4_m3_symbole_euro_colle_et_separe():
    """Documentation retirée de la version publique."""
    from services.validations_metier import to_float_tolerant

    assert to_float_tolerant('1234,56€') == 1234.56
    assert to_float_tolerant('€ 1 234,56') == 1234.56
    assert to_float_tolerant('900€') == 900.0
    assert to_float_tolerant('€ 900') == 900.0

def test_f4_m3_aucune_regression_des_cas_historiques():
    """Documentation retirée de la version publique."""
    from services.validations_metier import to_float_tolerant

    assert to_float_tolerant('12.34.56') is None
    assert to_float_tolerant(True) is None
    assert to_float_tolerant(False) is None
    assert to_float_tolerant(None) is None
    assert to_float_tolerant('') is None
    assert to_float_tolerant('   ') is None
    assert to_float_tolerant('1 234,56') == 1234.56
    assert to_float_tolerant('1 234,56') == 1234.56
    assert to_float_tolerant('1 234,56') == 1234.56
    assert to_float_tolerant('1,5') == 1.5
    assert to_float_tolerant('-85,2') == -85.2
    assert to_float_tolerant(1234) == 1234.0
    assert to_float_tolerant(12.5) == 12.5

    assert to_float_tolerant('12€34') is None
    assert to_float_tolerant('€') is None
    assert to_float_tolerant('abc€') is None
