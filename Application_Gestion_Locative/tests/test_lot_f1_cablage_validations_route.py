"""Documentation retirée de la version publique."""
from __future__ import annotations

import io
import sqlite3

import pytest

TYPE_QUITTANCE = 'Quittances de loyer'
TYPE_KBIS = 'K-bis (extrait RCS)'
TYPE_RIB = 'RIB professionnel'
TYPE_DPE = 'DPE (Diagnostic de Performance Énergétique)'
TYPE_APPEL_FONDS = 'Appel de fonds copropriété'

_PDF_FICTIF = b'%PDF-1.4\n%fake\n%%EOF\n'

@pytest.fixture
def db_f1(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_f1', 'SCI Test F1'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                   surface_m2, loyer_hc_base, archive)
                   VALUES (?, ?, ?, ?, ?, 0)""",
            ('bien_f1', 'soc_f1', '1 rue Fable Test', 42.0, 70000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                        identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_f1', 'bien_f1', 'Locataire Fable', 'Actif'),
        )
        conn.commit()
    finally:
        conn.close()
    return {'db_path': db_test, 'id_bien': 'bien_f1', 'id_locataire': 'loc_f1'}

@pytest.fixture
def client_f1(db_f1):
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-lot-f1-cablage'
    return app_module.app.test_client()

def _mock_extraction_pure(donnees, texte_natif='', verdict='correct'):
    """Documentation retirée de la version publique."""
    def _mock(chemin, type_sel, modele=None, timeout=20):
        return {
            'statut': 'ok', 'erreur': None,
            'type_document_selectionne': type_sel,
            'type_resolu_schema': type_sel,
            'donnees': dict(donnees),
            'duree_ms': 1500,
            'score_confiance': None,
            'timeout_depasse': False,
            'verdict_local': verdict,
            'details_validation': {
                'champs_obligatoires_total': 3,
                'champs_obligatoires_presents': 3,
                'champs_mal_types': [],
                'champs_manquants': [],
            },
            'runtime_utilise': 'ollama',
            'modele_utilise': 'qwen3-vl:4b-instruct',
            'longueur_prompt': 300,
            'timeout_configure_s': 20,
            'texte_natif': texte_natif,
        }
    return _mock

def _poster_analyse(client, type_document, nom_fichier, bien='', locataire=''):
    data = {
        'type_document_selectionne': type_document,
        'origine': 'global',
        'fichier': (io.BytesIO(_PDF_FICTIF), nom_fichier),
    }
    if bien:
        data['bien'] = bien
    if locataire:
        data['locataire'] = locataire
    return client.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )

def _payload_session(client):
    with client.session_transaction() as sess:
        cle = next((k for k in sess.keys() if k.startswith('import_ia_')), None)
        assert cle is not None, "Payload de session d'import attendu"
        return sess[cle]

def _alertes_metier(payload):
    return [
        e for e in (payload.get('ecarts_base') or [])
        if e.get('categorie') == 'validation_metier'
    ]

def test_f1_periode_jun_2025_alerte_via_route(client_f1, db_f1, monkeypatch):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure({
            'periode': 'Jun/2025',
            'montant_eur': 900.0,
            'locataire_nom': 'Locataire Fable',
            'bailleur_nom': 'SCI Test F1',
            'adresse_bien': '1 rue Fable Test',
        }),
    )
    r = _poster_analyse(client_f1, TYPE_QUITTANCE, 'quittance_jun.pdf')
    assert r.status_code in (302, 303)
    payload = _payload_session(client_f1)
    cibles = [
        a for a in _alertes_metier(payload) if a.get('champ_ia') == 'periode'
    ]
    assert len(cibles) == 1, (
        f"Alerte periode attendue via la route, vu {payload.get('ecarts_base')}"
    )
    assert cibles[0]['severite'] == 'mineur'
    assert cibles[0]['valeur_suggeree'] == '06/2025'

def test_f2_siren_luhn_ko_alerte_bloquante_et_auto_refusee(
    client_f1, db_f1, monkeypatch,
):
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_checksum_siren
    from services.import_auto import definir_mode_import

    base = '90000000'
    siren_invalide = next(
        base + str(d) for d in range(10)
        if not valider_checksum_siren(base + str(d))
    )

    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure({
            'date_emission': '2026-01-15',
            'nom_societe': 'SCI Test F1',
            'siren': siren_invalide,
            'rcs_ville': 'Paris',
        }),
    )
    assert definir_mode_import(TYPE_KBIS, 'auto') is True

    r = _poster_analyse(
        client_f1, TYPE_KBIS, 'kbis_siren_ko.pdf',
        bien=db_f1['id_bien'],
    )
    assert r.status_code in (302, 303)

    assert '/documents/importer/preview/' in r.headers.get('Location', '')

    payload = _payload_session(client_f1)
    cibles = [
        a for a in _alertes_metier(payload) if a.get('champ_ia') == 'siren'
    ]
    assert len(cibles) == 1, (
        f"Alerte SIREN attendue via la route, vu {payload.get('ecarts_base')}"
    )
    assert cibles[0]['severite'] == 'bloquant'
    assert payload.get('comporte_ecart_bloquant') is True

    conn = sqlite3.connect(db_f1['db_path'])
    try:
        assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM journal_imports_auto"
        ).fetchone()[0] == 0
    finally:
        conn.close()

def test_f3_iban_invalide_alerte_bloquante_via_route(
    client_f1, db_f1, monkeypatch,
):
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure({
            'nom_societe': 'SCI Test F1',
            'iban': 'FR7699999000011234567890153',
            'bic': 'FICAFRPP',
            'banque_nom': 'Banque Fictive',
        }),
    )
    r = _poster_analyse(client_f1, TYPE_RIB, 'rib_iban_ko.pdf')
    assert r.status_code in (302, 303)
    payload = _payload_session(client_f1)
    cibles = [
        a for a in _alertes_metier(payload) if a.get('champ_ia') == 'iban'
    ]
    assert len(cibles) == 1, (
        f"Alerte IBAN attendue via la route, vu {payload.get('ecarts_base')}"
    )
    assert cibles[0]['severite'] == 'bloquant'
    assert payload.get('comporte_ecart_bloquant') is True

def test_f4_classe_energie_h_alerte_via_route(client_f1, db_f1, monkeypatch):
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure({
            'date_diagnostic': '2026-02-01',
            'classe_energie': 'H',
            'classe_ges': 'D',
            'adresse_bien': '1 rue Fable Test',
        }),
    )
    r = _poster_analyse(client_f1, TYPE_DPE, 'dpe_classe_h.pdf')
    assert r.status_code in (302, 303)
    payload = _payload_session(client_f1)
    cibles = [
        a for a in _alertes_metier(payload)
        if a.get('champ_ia') == 'classe_energie'
    ]
    assert len(cibles) == 1, (
        f"Alerte classe_energie attendue via la route, "
        f"vu {payload.get('ecarts_base')}"
    )
    assert cibles[0]['severite'] == 'majeur'

def test_f5_vitrine_quittance_parfaite_auto_acceptee(
    client_f1, db_f1, monkeypatch,
):
    """Documentation retirée de la version publique."""

    from services.import_auto import definir_mode_import

    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure({
            'periode': '06/2025',
            'montant_eur': 900.0,
            'locataire_nom': 'Locataire Fable',
            'bailleur_nom': 'SCI Test F1',
            'adresse_bien': '1 rue Fable Test',
        }),
    )
    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True

    r = _poster_analyse(
        client_f1, TYPE_QUITTANCE, 'quittance_vitrine.pdf',
        bien=db_f1['id_bien'], locataire=db_f1['id_locataire'],
    )
    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' in r.headers.get('Location', ''), (
        "La quittance parfaite doit desormais etre PREPAREE (condition 7 "
        f"du Lot S3), vu {r.headers.get('Location', '')}"
    )

    conn = sqlite3.connect(db_f1['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        docs = conn.execute("SELECT * FROM documents").fetchall()
        assert len(docs) == 0, (
            f"Aucun document ne doit etre cree avant confirmation, vu {len(docs)}"
        )

        lignes = conn.execute("SELECT * FROM journal_imports_auto").fetchall()
        assert len(lignes) == 0, (
            f"Aucune ligne journal_imports_auto attendue, vu {len(lignes)}"
        )
    finally:
        conn.close()

def test_f6_appel_de_fonds_periode_debut_iso_zero_alerte(
    client_f1, db_f1, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure({
            'date_emission': '2026-03-20',
            'periode_debut': '2026-04-01',
            'periode_fin': '2026-06-30',
            'montant_total_eur': 450.0,
            'emetteur_nom': 'Syndic Fable',
            'type_appel': 'Budget previsionnel',
        }),
    )
    r = _poster_analyse(client_f1, TYPE_APPEL_FONDS, 'appel_fonds_t2.pdf')
    assert r.status_code in (302, 303)
    payload = _payload_session(client_f1)
    alertes_periode = [
        a for a in _alertes_metier(payload)
        if a.get('champ_ia') in ('periode', 'periode_debut', 'periode_fin')
    ]
    assert alertes_periode == [], (
        "Aucune alerte de periode attendue pour des dates ISO parfaites, "
        f"vu {alertes_periode}"
    )
    assert payload.get('comporte_ecart_bloquant') is False

def test_f7_reconnait_avoir_recu_pas_dalerte_crediteur_via_route(
    client_f1, db_f1, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(
            {
                'periode': '06/2025',
                'montant_eur': 900.0,
                'locataire_nom': 'Locataire Fable',
                'bailleur_nom': 'SCI Test F1',
                'adresse_bien': '1 rue Fable Test',
            },
            texte_natif=(
                "QUITTANCE DE LOYER — juin 2025.\n"
                "Le bailleur reconnaît avoir reçu de son locataire la somme "
                "de 900 € au titre du loyer et des charges.\n"
                "Pour en savoir plus, contactez votre gestionnaire."
            ),
        ),
    )
    r = _poster_analyse(client_f1, TYPE_QUITTANCE, 'quittance_native.pdf')
    assert r.status_code in (302, 303)
    payload = _payload_session(client_f1)
    alertes_crediteur = [
        a for a in _alertes_metier(payload)
        if (a.get('severite') or '') == 'bloquant'
    ]
    assert alertes_crediteur == [], (
        "Aucune alerte crediteur attendue sur la formule « reconnait avoir "
        f"recu », vu {alertes_crediteur}"
    )
    assert payload.get('comporte_ecart_bloquant') is False
