"""Documentation retirée de la version publique."""
import sqlite3

def test_types_proteges_archivage_matchent_referentiel_canonique():
    """Documentation retirée de la version publique."""
    from db.documents import (
        TYPES_PROTEGES_ARCHIVAGE, TOUS_TYPES_DOCS, _normaliser_type_document,
    )

    tous_canoniques_norm = {
        _normaliser_type_document(t)
        for _, types in TOUS_TYPES_DOCS.values()
        for t in types
    }

    manquants = sorted(
        libelle for libelle in TYPES_PROTEGES_ARCHIVAGE
        if _normaliser_type_document(libelle) not in tous_canoniques_norm
    )
    assert manquants == [], (
        "TYPES_PROTEGES_ARCHIVAGE contient des libelles sans correspondance "
        f"canonique (arbitrage bailleur 2026-04-28 rendu inoperant) : {manquants}"
    )

def test_types_proteges_archivage_couvre_les_familles_arbitrees():
    """Documentation retirée de la version publique."""
    from db.documents import TYPES_PROTEGES_ARCHIVAGE

    for attendu in (
        'Contrat de bail', 'État des lieux entrée', 'État des lieux sortie',
        'Contrat de syndic', 'Mandat de gestion', 'K-bis (extrait RCS)',
        'Acte juridique',
    ):
        assert attendu in TYPES_PROTEGES_ARCHIVAGE, f"{attendu!r} manquant"

    diagnostics = {
        'DPE (Diagnostic de Performance Énergétique)',
        'Diagnostic amiante (DTA — avant 1997)',
        'Diagnostic plomb (CREP — avant 1949)',
        'Diagnostic électricité (installation > 15 ans)',
        'Diagnostic gaz (installation > 15 ans)',
        'État des risques et pollutions (ERP)',
        'Mesurage loi Boutin (surface habitable)',
        'Diagnostic termites',
        'Assainissement non collectif (SPANC)',
    }
    assert diagnostics <= TYPES_PROTEGES_ARCHIVAGE

def test_normaliser_type_document_casse_accents_espaces():
    """Documentation retirée de la version publique."""
    from db.documents import _normaliser_type_document

    assert _normaliser_type_document('ETAT DES LIEUX ENTREE') == \
        _normaliser_type_document('État des lieux entrée')
    assert _normaliser_type_document('K-bis (extrait RCS)') == \
        _normaliser_type_document('k bis extrait rcs')
    assert _normaliser_type_document(None) == ''
    assert _normaliser_type_document('') == ''
    assert _normaliser_type_document('   ') == ''

def test_get_candidats_archivage_protege_variante_casse_accents(db_test):
    """Documentation retirée de la version publique."""
    from db.documents import get_candidats_archivage

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_a5', 'SCI Lot A5 Test')
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
           VALUES (?, ?, ?, ?, ?)""",
        ('bien_a5', 'soc_a5', '1 rue Lot A5', 40.0, 50000)
    )
    docs = [

        ('DOC-A5-001', 'bien', 'bien_a5', 'CONTRAT DE BAIL', 2020, 0, None),

        ('DOC-A5-002', 'bien', 'bien_a5', 'Facture travaux', 2020, 0, None),
    ]
    for (id_doc, type_e, id_e, type_d, annee, archive, date_a) in docs:
        conn.execute(
            """INSERT OR IGNORE INTO documents
                (id_document, type_entite, id_entite, type_document,
                 annee_document, archive, date_archive, statut)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'Valide')""",
            (id_doc, type_e, id_e, type_d, annee, archive, date_a)
        )
        conn.execute(
            """INSERT OR IGNORE INTO document_biens (id_document, id_bien, type_lien)
               VALUES (?, ?, 'direct')""",
            (id_doc, 'bien_a5')
        )
    conn.commit()
    conn.close()

    candidats = get_candidats_archivage(annee_max=2024)
    ids = [d['id_document'] for d in candidats]
    assert 'DOC-A5-001' not in ids, (
        "'CONTRAT DE BAIL' (variante casse/accents de 'Contrat de bail', "
        "type protégé) ne doit PAS être candidat à l'archivage"
    )
    assert 'DOC-A5-002' in ids, "'Facture travaux' n'est pas protégé, doit rester candidat"

def test_count_candidats_archivage_coherent_avec_get(db_test):
    """Documentation retirée de la version publique."""
    from db.documents import get_candidats_archivage, count_candidats_archivage

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_a5b', 'SCI Lot A5 Test B')
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
           VALUES (?, ?, ?, ?, ?)""",
        ('bien_a5b', 'soc_a5b', '2 rue Lot A5', 40.0, 50000)
    )
    conn.execute(
        """INSERT OR IGNORE INTO documents
            (id_document, type_entite, id_entite, type_document,
             annee_document, archive, date_archive, statut)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'Valide')""",
        ('DOC-A5-003', 'bien', 'bien_a5b', 'Facture travaux', 2020, 0, None)
    )
    conn.commit()
    conn.close()

    total = count_candidats_archivage(annee_max=2024)
    docs = get_candidats_archivage(annee_max=2024)
    assert total == len(docs)

def test_glossaire_cibles_existent_dans_canonique_ou_schemas_extraction():
    """Documentation retirée de la version publique."""
    from db.glossaire_import import GLOSSAIRE_IMPORT_FR
    from db.documents import TOUS_TYPES_DOCS
    from services.ia.gemma_import_client import SCHEMAS_EXTRACTION_PURE

    tous_canoniques = {t for _, types in TOUS_TYPES_DOCS.values() for t in types}
    cibles_valides = tous_canoniques | set(SCHEMAS_EXTRACTION_PURE.keys())

    manquantes = sorted({
        cible for cible in GLOSSAIRE_IMPORT_FR.values()
        if cible and cible not in cibles_valides
    })
    assert manquantes == [], (
        "Cibles du glossaire absentes du referentiel canonique ET de "
        f"SCHEMAS_EXTRACTION_PURE : {manquantes}"
    )

def test_glossaire_pno_cible_accentuee():
    """Documentation retirée de la version publique."""
    from db.glossaire_import import GLOSSAIRE_IMPORT_FR
    from db.documents import TYPES_DOCS_BIEN

    cibles_pno = {
        v for k, v in GLOSSAIRE_IMPORT_FR.items()
        if 'pno' in k and v and 'Assurance PNO' in v
    }
    assert cibles_pno == {'Assurance PNO (Propriétaire Non Occupant)'}
    assert 'Assurance PNO (Propriétaire Non Occupant)' in TYPES_DOCS_BIEN

def test_glossaire_etat_des_lieux_cible_accentuee():
    """Documentation retirée de la version publique."""
    from db.glossaire_import import GLOSSAIRE_IMPORT_FR
    from db.documents import TYPES_DOCS_LOCATAIRE

    cibles_edl = {
        v for k, v in GLOSSAIRE_IMPORT_FR.items()
        if 'etat des lieux' in k and v
    }
    assert cibles_edl == {'État des lieux entrée', 'État des lieux sortie'}
    assert 'État des lieux entrée' in TYPES_DOCS_LOCATAIRE
    assert 'État des lieux sortie' in TYPES_DOCS_LOCATAIRE

def test_categories_canoniques_couvre_les_8_categories():
    """Documentation retirée de la version publique."""
    from db.glossaire_import import CATEGORIES_CANONIQUES
    from db.documents import TOUS_TYPES_DOCS

    libelles_reels = {label for label, _ in TOUS_TYPES_DOCS.values()}
    assert set(CATEGORIES_CANONIQUES) == libelles_reels
    assert 'Gestionnaire' in CATEGORIES_CANONIQUES
    assert 'Syndic' in CATEGORIES_CANONIQUES

def test_categories_canoniques_propagees_dans_prompt_gemma():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _bloc_types_canoniques

    bloc = _bloc_types_canoniques()
    assert 'Gestionnaire' in bloc
    assert 'Syndic' in bloc

    assert bloc.find('Artisan / Travaux') < bloc.find('Régularisation')

ORPHELINS_SCHEMAS_EXTRACTION_PURE = [
    'Appel de fonds copropriété',
    'Attestation fiscale copropriété',
    'Compte rendu de gestion',
    'État comptable copropriété',
    'Fiche synthétique copropriété',
]

def test_orphelins_schemas_extraction_pure_dans_referentiel_canonique():
    """Documentation retirée de la version publique."""
    from db.documents import TOUS_TYPES_DOCS

    tous_canoniques = {t for _, types in TOUS_TYPES_DOCS.values() for t in types}
    manquants = [t for t in ORPHELINS_SCHEMAS_EXTRACTION_PURE if t not in tous_canoniques]
    assert manquants == [], f"Orphelins encore absents du canonique : {manquants}"

def test_orphelins_toujours_presents_dans_schemas_extraction_pure():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import SCHEMAS_EXTRACTION_PURE

    manquants = [
        t for t in ORPHELINS_SCHEMAS_EXTRACTION_PURE
        if t not in SCHEMAS_EXTRACTION_PURE
    ]
    assert manquants == []

def test_compte_rendu_gestion_dans_types_docs_gestionnaire():
    """Documentation retirée de la version publique."""
    from db.documents import TYPES_DOCS_GESTIONNAIRE

    assert 'Compte rendu de gestion' in TYPES_DOCS_GESTIONNAIRE

def test_4_orphelins_copro_dans_types_docs_syndic():
    """Documentation retirée de la version publique."""
    from db.documents import TYPES_DOCS_SYNDIC

    for t in ('Appel de fonds copropriété', 'Attestation fiscale copropriété',
              'État comptable copropriété', 'Fiche synthétique copropriété'):
        assert t in TYPES_DOCS_SYNDIC, f"{t!r} absent de TYPES_DOCS_SYNDIC"

def test_familles_types_documents_coherence_toujours_ok():
    """Documentation retirée de la version publique."""
    from db.familles_types_documents import _verifier_coherence_libelles

    anomalies = _verifier_coherence_libelles()
    assert anomalies == [], anomalies

def test_contrat_syndic_sans_de_absent_du_referentiel_canonique():
    """Documentation retirée de la version publique."""
    from db.documents import TOUS_TYPES_DOCS

    for cle, (_, types) in TOUS_TYPES_DOCS.items():
        assert 'Contrat syndic' not in types, (
            f"'Contrat syndic' (doublon) encore présent dans {cle!r} : {types}"
        )

def test_contrat_de_syndic_present_dans_types_docs_bien():
    """Documentation retirée de la version publique."""
    from db.documents import TYPES_DOCS_BIEN

    assert 'Contrat de syndic' in TYPES_DOCS_BIEN
    assert 'Contrat syndic' not in TYPES_DOCS_BIEN

def test_glossaire_contrat_syndic_route_vers_libelle_retenu():
    """Documentation retirée de la version publique."""
    from db.glossaire_import import GLOSSAIRE_IMPORT_FR

    assert GLOSSAIRE_IMPORT_FR['contrat syndic'] == 'Contrat de syndic'
    assert GLOSSAIRE_IMPORT_FR['contrat de syndic'] == 'Contrat de syndic'

def test_schemas_champs_par_type_cle_renommee():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import SCHEMAS_CHAMPS_PAR_TYPE

    assert 'Contrat de syndic' in SCHEMAS_CHAMPS_PAR_TYPE
    assert 'Contrat syndic' not in SCHEMAS_CHAMPS_PAR_TYPE

def test_gemma_type_map_contrat_syndic_pointe_vers_libelle_retenu():
    """Documentation retirée de la version publique."""
    from routes.documents import _GEMMA_TYPE_MAP

    assert _GEMMA_TYPE_MAP['contrat_syndic'] == 'Contrat de syndic'

def test_migration_fusion_contrat_syndic_idempotente(db_test):
    """Documentation retirée de la version publique."""
    from db.schema import _fusion_contrat_syndic_doublon

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_a5_fusion', 'SCI Fusion Test')
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
           VALUES (?, ?, ?, ?, ?)""",
        ('bien_a5_fusion', 'soc_a5_fusion', '3 rue Fusion', 30.0, 40000)
    )
    conn.execute(
        """INSERT OR IGNORE INTO documents
            (id_document, type_entite, id_entite, type_document, statut)
           VALUES (?, ?, ?, ?, 'Valide')""",
        ('DOC-A5-FUSION-001', 'bien', 'bien_a5_fusion', 'Contrat syndic')
    )
    conn.commit()
    conn.close()

    conn = sqlite3.connect(db_test)
    _fusion_contrat_syndic_doublon(conn)
    conn.commit()
    row = conn.execute(
        "SELECT type_document FROM documents WHERE id_document = ?",
        ('DOC-A5-FUSION-001',)
    ).fetchone()
    assert row[0] == 'Contrat de syndic'

    _fusion_contrat_syndic_doublon(conn)
    conn.commit()
    row2 = conn.execute(
        "SELECT type_document FROM documents WHERE id_document = ?",
        ('DOC-A5-FUSION-001',)
    ).fetchone()
    assert row2[0] == 'Contrat de syndic'
    conn.close()

def test_migration_fusion_contrat_syndic_dans_registre_versionne():
    """Documentation retirée de la version publique."""
    from db.schema import MIGRATIONS_VERSIONNEES

    ids = [mig_id for mig_id, _, _ in MIGRATIONS_VERSIONNEES]
    assert 'lot_a5_fusion_contrat_syndic' in ids
