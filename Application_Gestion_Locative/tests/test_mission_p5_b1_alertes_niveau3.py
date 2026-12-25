"""Documentation retirée de la version publique."""
import sqlite3
import pytest

def test_seed_documents_obligatoires_insert_20_lignes(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    cur = conn.execute("SELECT COUNT(*) FROM documents_obligatoires_par_usage")
    nb = cur.fetchone()[0]
    conn.close()
    assert nb == 20, f"Attendu 20 lignes seed, obtenu {nb}"

def test_seed_documents_obligatoires_idempotent(db_test):
    """Documentation retirée de la version publique."""
    import database

    database.init_db()
    database.init_db()
    conn = sqlite3.connect(db_test)
    cur = conn.execute("SELECT COUNT(*) FROM documents_obligatoires_par_usage")
    nb = cur.fetchone()[0]
    conn.close()
    assert nb == 20, f"Seed non idempotent : {nb} lignes après 3 init_db"

def test_seed_couvre_4_usages(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    rows = conn.execute(
        "SELECT DISTINCT usage_bien FROM documents_obligatoires_par_usage"
    ).fetchall()
    usages = {r[0] for r in rows}
    conn.close()
    assert 'habitation_nu' in usages
    assert 'habitation_meuble' in usages
    assert 'commercial' in usages
    assert 'professionnel' in usages

def test_seed_contient_declaration_tva_commercial(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        """SELECT duree_validite_mois, obligatoire FROM documents_obligatoires_par_usage
           WHERE usage_bien='commercial' AND type_document='declaration_tva'"""
    ).fetchone()
    conn.close()
    assert row is not None, "Ligne TVA commerciale manquante"
    assert row[0] == 12
    assert row[1] == 0

def test_documents_expirants_detecte_niveau3_via_liaisons(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_e', 'SCI Test Expir'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, surface_m2) "
        "VALUES (?, ?, ?, ?, ?)",
        ('B_EXPIR', 'soc_e', '1 rue Test', 'habitation_nu', 30),
    )

    conn.execute(
        "INSERT INTO documents (id_document, type_document, annee_document, statut) "
        "VALUES (?, ?, ?, ?)",
        ('DOC_DPE_EXP', 'diagnostic_dpe', 2010, 'Valide'),
    )
    conn.execute(
        "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
        ('DOC_DPE_EXP', 'B_EXPIR', 'direct'),
    )
    conn.execute(
        "INSERT INTO documents (id_document, type_document, date_emission, date_expiration, statut) "
        "VALUES (?, ?, ?, ?, ?)",
        ('DOC_DPE_2018', 'diagnostic_dpe', '2018-01-01', '2030-01-01', 'Valide'),
    )
    conn.execute(
        "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
        ('DOC_DPE_2018', 'B_EXPIR', 'direct'),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_documents_expirants
    rows = get_documents_expirants(jours=60)
    ids = {r['id_document']: r for r in rows}

    assert ids['DOC_DPE_EXP']['a_verifier_date_emission'] is True
    assert ids['DOC_DPE_EXP']['statut'] == 'À vérifier'
    assert ids['DOC_DPE_EXP']['date_expiration'] == ''
    assert ids['DOC_DPE_2018']['date_expiration'] == '2025-01-01'
    assert ids['DOC_DPE_2018']['statut'] == 'Expiré'

def test_documents_expirants_doc_recent_pas_alerte(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_r', 'SCI Récent'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, surface_m2) "
        "VALUES (?, ?, ?, ?, ?)",
        ('B_REC', 'soc_r', '2 rue Récent', 'habitation_nu', 30),
    )

    conn.execute(
        "INSERT INTO documents (id_document, type_document, annee_document, date_emission, statut) "
        "VALUES (?, ?, ?, ?, ?)",
        ('DOC_DPE_REC', 'diagnostic_dpe', 2025, '2025-01-01', 'Valide'),
    )
    conn.execute(
        "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
        ('DOC_DPE_REC', 'B_REC', 'direct'),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_documents_expirants
    rows = get_documents_expirants(jours=60)
    ids = [r.get('id_document') for r in rows]
    assert 'DOC_DPE_REC' not in ids, "DPE 2025 ne devrait pas expirer en 2026"

def test_documents_manquants_biens_lit_table_seedee(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_m', 'SCI Manquants'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, "
        "annee_construction, statut_bien, regime_location, surface_m2) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ('B_M1', 'soc_m', '10 rue Manquant', 'habitation_nu', 2020, 'Loué', 'Vide', 30),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_documents_manquants_biens
    rows = get_documents_manquants_biens()
    mine = [r for r in rows if r['id_bien'] == 'B_M1']
    labels = [r['document_manquant'] for r in mine]
    assert any('DPE' in l for l in labels), f"DPE manquant non détecté : {labels}"
    assert any('ERP' in l or 'risques' in l for l in labels), \
        f"ERP manquant non détecté : {labels}"
    assert any('PNO' in l for l in labels), f"PNO manquant non détecté : {labels}"

def test_documents_manquants_biens_parking_aucune_obligation(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_p', 'SCI Parking'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, statut_bien, surface_m2) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ('B_PARK', 'soc_p', 'Place 1', 'parking', 'Loué', 15),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_documents_manquants_biens
    rows = get_documents_manquants_biens()
    mine = [r for r in rows if r['id_bien'] == 'B_PARK']
    assert mine == [], f"Parking ne devrait avoir aucune obligation : {mine}"

def test_documents_manquants_biens_niveau3_couvre_obligation(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_c', 'SCI Couverture'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, "
        "annee_construction, statut_bien, regime_location, surface_m2) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ('B_CUV', 'soc_c', '20 rue Couverture', 'habitation_nu', 2020, 'Loué', 'Vide', 30),
    )
    conn.execute(
        "INSERT INTO documents (id_document, type_document, annee_document, statut) "
        "VALUES (?, ?, ?, ?)",
        ('D_DPE_C', 'diagnostic_dpe', 2025, 'Valide'),
    )
    conn.execute(
        "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
        ('D_DPE_C', 'B_CUV', 'direct'),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_documents_manquants_biens
    rows = get_documents_manquants_biens()
    mine = [r for r in rows if r['id_bien'] == 'B_CUV']
    labels = [r['document_manquant'] for r in mine]
    assert not any('DPE' in l for l in labels), \
        f"DPE niveau 3 non pris en compte comme présent : {labels}"

def test_documents_manquants_locataires_niveau3_couvre_bail(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_l', 'SCI Loc'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, statut_bien, surface_m2) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ('B_L1', 'soc_l', '30 rue Loc', 'habitation_nu', 'Loué', 30),
    )
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
        "statut_locataire) VALUES (?, ?, ?, ?)",
        ('L_TEST', 'Martin Jean', 'B_L1', 'Actif'),
    )
    conn.execute(
        "INSERT INTO documents (id_document, type_document, annee_document, statut) "
        "VALUES (?, ?, ?, ?)",
        ('D_BAIL_1', 'bail_nu', 2024, 'Valide'),
    )
    conn.execute(
        "INSERT INTO document_locataires (id_document, id_locataire) VALUES (?, ?)",
        ('D_BAIL_1', 'L_TEST'),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_documents_manquants_locataires
    rows = get_documents_manquants_locataires()
    mine = [r for r in rows if r['id_locataire'] == 'L_TEST']
    labels = [r['document_manquant'] for r in mine]
    assert 'Contrat de bail' not in labels, \
        f"Bail niveau 3 non pris en compte : {labels}"

def test_completude_bien_0_pourcent_si_aucun_doc(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_z', 'SCI Zéro'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, "
        "annee_construction, statut_bien, regime_location, surface_m2) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ('B_Z', 'soc_z', '40 rue Zéro', 'habitation_nu', 2020, 'Loué', 'Vide', 30),
    )
    conn.commit()
    conn.close()

    from db.alertes import calculer_completude_bien
    c = calculer_completude_bien('B_Z')
    assert c['pourcentage'] == 0
    assert c['niveau'] == 'rouge'
    assert c['documents_presents'] == 0
    assert c['documents_attendus'] > 0
    assert len(c['liste_manquants']) > 0

def test_completude_bien_parking_100_pourcent(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_pk', 'SCI Pk'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, statut_bien, surface_m2) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ('B_PK', 'soc_pk', 'Place 2', 'parking', 'Loué', 15),
    )
    conn.commit()
    conn.close()

    from db.alertes import calculer_completude_bien
    c = calculer_completude_bien('B_PK')
    assert c['pourcentage'] == 100
    assert c['niveau'] == 'vert'
    assert c['documents_attendus'] == 0

def test_completude_bien_partielle_jaune(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_pa', 'SCI Part'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, "
        "annee_construction, statut_bien, regime_location, surface_m2) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ('B_PA', 'soc_pa', '50 rue Part', 'habitation_nu', 2020, 'Loué', 'Vide', 30),
    )

    for i, (typ, _lbl) in enumerate([
        ('diagnostic_dpe', 'DPE'),
        ('diagnostic_erp', 'ERP'),
        ('assurance_pno', 'PNO'),
        ('diagnostic_surface', 'Surface'),
    ]):
        did = f'D_PA_{i}'
        conn.execute(
            "INSERT INTO documents (id_document, type_document, annee_document, statut) "
            "VALUES (?, ?, ?, ?)",
            (did, typ, 2025, 'Valide'),
        )
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) "
            "VALUES (?, ?, ?)", (did, 'B_PA', 'direct'),
        )
    conn.commit()
    conn.close()

    from db.alertes import calculer_completude_bien
    c = calculer_completude_bien('B_PA')

    assert c['documents_attendus'] >= 4
    assert c['pourcentage'] >= 70

def test_completude_bien_inexistant_renvoie_100(db_test):
    """Documentation retirée de la version publique."""
    from db.alertes import calculer_completude_bien
    c = calculer_completude_bien('BIEN_INEXISTANT_XYZ')
    assert c['pourcentage'] == 100
    assert c['niveau'] == 'vert'

def test_indice_revision_commercial_detecte_IRL(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_ic', 'SCI Com'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, statut_bien, surface_m2) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ('B_COM', 'soc_ic', '60 rue Com', 'commercial', 'Loué', 100),
    )
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
        "statut_locataire) VALUES (?, ?, ?, ?)",
        ('L_COM', 'Société Cliente SARL', 'B_COM', 'Actif'),
    )
    conn.execute(
        "INSERT INTO baux (id_locataire, indice_revision_applicable, statut) "
        "VALUES (?, ?, ?)",
        ('L_COM', 'IRL', 'Actif'),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_alertes_indice_revision_commercial
    rows = get_alertes_indice_revision_commercial()
    ids = [r['id_locataire'] for r in rows]
    assert 'L_COM' in ids, f"Bail commercial avec IRL non détecté : {rows}"

def test_indice_revision_commercial_ilat_pas_alerte(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        ('soc_ok', 'SCI Ok'),
    )
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, statut_bien, surface_m2) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ('B_OK', 'soc_ok', '61 rue Ok', 'commercial', 'Loué', 100),
    )
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
        "statut_locataire) VALUES (?, ?, ?, ?)",
        ('L_OK', 'Société OK SARL', 'B_OK', 'Actif'),
    )
    conn.execute(
        "INSERT INTO baux (id_locataire, indice_revision_applicable, statut) "
        "VALUES (?, ?, ?)",
        ('L_OK', 'ILAT', 'Actif'),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_alertes_indice_revision_commercial
    rows = get_alertes_indice_revision_commercial()
    ids = [r['id_locataire'] for r in rows]
    assert 'L_OK' not in ids, f"ILAT commercial ne devrait pas alerter : {rows}"

def test_echeance_tva_societe_assujettie_sans_declaration(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, assujetti_tva, regime_fiscal) "
        "VALUES (?, ?, ?, ?)",
        ('soc_tva', 'SCI TVA', 1, '2072-IR'),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_alertes_echeance_tva
    rows = [r for r in get_alertes_echeance_tva() if r['id_societe'] == 'soc_tva']
    assert [r['type'] for r in rows] == ['periodicite_a_renseigner'], \
        f"Société assujettie sans périodicité : « à renseigner » attendu, pas une CA12 : {rows}"

def test_echeance_tva_societe_assujettie_annuelle_sans_declaration(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, assujetti_tva) "
        "VALUES (?, ?, ?)",
        ('soc_tva_ann', 'SCI TVA ANNUELLE', 1),
    )
    conn.execute(
        "INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
        ('tva_periodicite', 'annuelle', 'soc_tva_ann'),
    )
    conn.commit()
    conn.close()

    from datetime import date
    from db.alertes import get_alertes_echeance_tva
    rows = [r for r in get_alertes_echeance_tva(aujourd_hui=date(2027, 3, 1))
            if r['id_societe'] == 'soc_tva_ann']
    assert [r['type'] for r in rows] == ['ca12'], f"Société annuelle sans CA12 non détectée : {rows}"

def test_echeance_tva_societe_non_assujettie_pas_alerte(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, assujetti_tva) "
        "VALUES (?, ?, ?)",
        ('soc_no_tva', 'SCI Sans TVA', 0),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_alertes_echeance_tva
    rows = get_alertes_echeance_tva()
    ids = [r['id_societe'] for r in rows]
    assert 'soc_no_tva' not in ids, f"Société non TVA ne devrait pas alerter : {rows}"

def test_echeance_tva_avec_declaration_recente_pas_alerte(db_test):
    """Documentation retirée de la version publique."""
    from datetime import date
    jour = date(2027, 3, 1)
    annee_precedente = jour.year - 1

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, assujetti_tva) "
        "VALUES (?, ?, ?)",
        ('soc_tva_ok', 'SCI TVA OK', 1),
    )

    conn.execute(
        "INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
        ('tva_periodicite', 'annuelle', 'soc_tva_ok'),
    )
    conn.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, "
        "type_document, annee_document, statut) VALUES (?, ?, ?, ?, ?, ?)",
        ('D_TVA_OK', 'societe', 'soc_tva_ok', 'declaration_tva', annee_precedente, 'Valide'),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_alertes_echeance_tva
    rows = get_alertes_echeance_tva(aujourd_hui=jour)
    ids = [r['id_societe'] for r in rows]
    assert 'soc_tva_ok' not in ids, \
        f"Société avec CA12 récent ne devrait pas alerter : {rows}"

def test_categorie_fiscal_presente_dans_categories_alertes(db_test):
    """Documentation retirée de la version publique."""
    from db.alertes import CATEGORIES_ALERTES
    assert 'fiscal' in CATEGORIES_ALERTES
    meta = CATEGORIES_ALERTES['fiscal']
    assert meta.get('label')
    assert meta.get('icone')

def test_get_toutes_alertes_inclut_fiscal_tva(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, assujetti_tva) "
        "VALUES (?, ?, ?)",
        ('soc_ftva', 'SCI Fiscal TVA', 1),
    )
    conn.commit()
    conn.close()

    from db.alertes import get_toutes_alertes
    toutes = get_toutes_alertes()
    fiscales = [a for a in toutes if a.get('categorie') == 'fiscal']
    assert len(fiscales) >= 1, \
        f"Aucune alerte fiscale retournée alors qu'une société TVA est sans périodicité (« à renseigner », ECH-1)"
