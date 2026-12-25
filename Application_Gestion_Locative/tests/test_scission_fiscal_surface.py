"""Documentation retirée de la version publique."""
import sqlite3

import db.fiscal as fiscal

def test_import_db_fiscal_sans_exception():
    """Documentation retirée de la version publique."""
    assert fiscal is not None

SURFACE_AVANT = [

    'CASES_2042_FONCIER',
    'CASES_2044',
    'COLONNES_ASSOCIE',
    'COMPOSANTS_AMORTISSEMENT',
    'DUREE_ELIGIBILITE_CRL_ANNEES',
    'LIGNES_2072',
    'REGIMES_FISCAUX',
    'SEUIL_EXONERATION_CRL_CENTIMES',
    'TAUX_CRL_PCT',
    '_CHAMPS_FIXES_PAR_CASE',
    '_REGIMES_AMORTISSABLES',

    '_arrondi_demi_haut',
    '_bien_soumis_tva_crl',
    '_calcul_charges_bien',
    '_case_pour_categorie',
    '_depenses_reelles_par_case',
    '_format_euros_fr',
    '_libelle_periode_tva',
    '_premiere_annee_avec_donnees_societe',
    '_resultat_avant_amort_bic',
    '_societe_pour_export',
    'calculer_amortissements',
    'calculer_proposition_reintegration_copro',
    'calculer_repartition_resultat',
    'calculer_stock_39c',
    'enregistrer_reintegration_copro',
    'generer_export_fiscal',
    'generer_tableau_amortissement',
    'get_associe',
    'get_associes',
    'get_crl_societe',
    'get_reintegration_copro',
    'get_reliquat_39c_initial',
    'get_rentabilite_biens',
    'get_synthese_2044',
    'get_synthese_2072',
    'get_synthese_fiscale',
    'get_synthese_fiscale_v2',
    'get_tva_collectee_lmnp',
    'initialiser_amortissements_bien',
    'recalculer_pourcentages',
    'reintegration_copro_existe',
    'save_reliquat_39c_initial',
    'simuler_regime_optimal',
    'supprimer_associe',
    'supprimer_reliquat_39c_initial',
    'upsert_associe',
    'verifier_coherence_societe',

    'BASE_DIR',
    'date',
    'datetime',
    'execute',
    'fetchall',
    'fetchone',
    'get_db_context',
    'json',
    'logging',
    'os',
    'poste_est_fonds_travaux',
    'relativedelta',
]

def test_surface_avant_integralement_presente():
    """Documentation retirée de la version publique."""
    assert len(SURFACE_AVANT) == 60
    manquants = [nom for nom in SURFACE_AVANT if not hasattr(fiscal, nom)]
    assert manquants == [], f"noms de la surface AVANT absents après scission : {manquants}"

def test_noms_prives_consommes_hors_module_importables_nommement():
    """Documentation retirée de la version publique."""
    from db.fiscal import (
        _calcul_charges_bien,
        _case_pour_categorie,
        _arrondi_demi_haut,
        _resultat_avant_amort_bic,
        _REGIMES_AMORTISSABLES,
    )
    assert callable(_calcul_charges_bien)
    assert callable(_case_pour_categorie)
    assert callable(_arrondi_demi_haut)
    assert callable(_resultat_avant_amort_bic)
    assert isinstance(_REGIMES_AMORTISSABLES, tuple)

def _seed_scenario(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        ('SOC-SCISSION', 'SCI Scission Test', 'IR'),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, archive)
           VALUES (?, ?, ?, 70000, 6000, 40.0, 0)""",
        ('BIEN-SCISSION', 'SOC-SCISSION', '1 rue de la Scission'),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2025-01-01', 'Actif', 70000)""",
        ('LOC-SCISSION', 'Locataire Scission', 'BIEN-SCISSION'),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                total_appele, total_encaisse_reel, charges_appelees,
                statut_paiement, archive)
           VALUES (?, ?, ?, ?, ?, ?, 'Soldé', 0)""",
        ('FLX-SCISSION', '2026-01', 'LOC-SCISSION', 100000, 100000, 0),
    )
    conn.execute(
        """INSERT OR IGNORE INTO associes
               (id_associe, id_societe, nom_complet, pourcentage, statut,
                numero_fiscal)
           VALUES (?, ?, ?, ?, 'Actif', ?)""",
        ('ASSOC-A-SCISSION', 'SOC-SCISSION', 'Associe A Scission', 60.0,
         '1111111111111'),
    )
    conn.execute(
        """INSERT OR IGNORE INTO associes
               (id_associe, id_societe, nom_complet, pourcentage, statut,
                numero_fiscal)
           VALUES (?, ?, ?, ?, 'Actif', ?)""",
        ('ASSOC-B-SCISSION', 'SOC-SCISSION', 'Associe B Scission', 40.0,
         '2222222222222'),
    )
    conn.commit()
    conn.close()

def test_get_associes_valeurs_exactes(db_test):
    """Documentation retirée de la version publique."""
    _seed_scenario(db_test)

    associes = fiscal.get_associes('SOC-SCISSION')

    assert len(associes) == 2
    par_id = {a['id_associe']: a for a in associes}
    assert par_id['ASSOC-A-SCISSION']['nom_complet'] == 'Associe A Scission'
    assert par_id['ASSOC-A-SCISSION']['pourcentage'] == 60.0
    assert par_id['ASSOC-B-SCISSION']['nom_complet'] == 'Associe B Scission'
    assert par_id['ASSOC-B-SCISSION']['pourcentage'] == 40.0

def test_get_synthese_2044_valeurs_exactes(db_test):
    """Documentation retirée de la version publique."""
    _seed_scenario(db_test)

    s2044 = fiscal.get_synthese_2044('SOC-SCISSION', 2026)

    assert s2044['lignes']['211']['montant'] == 100000
    assert s2044['lignes']['261']['montant'] == 98000

def test_get_synthese_2072_traverse_le_graphe_inter_sous_modules(db_test):
    """Documentation retirée de la version publique."""
    _seed_scenario(db_test)

    s2072 = fiscal.get_synthese_2072('SOC-SCISSION', 2026)

    assert s2072['lignes']['1']['montant'] == 100000
    assert s2072['lignes']['4']['montant'] == 98000
    assert s2072['resultat_fiscal'] == 98000

    repartition = s2072['repartition']
    quote_parts = {a['id_associe']: a['quote_part'] for a in repartition['associes']}
    assert quote_parts['ASSOC-A-SCISSION'] == 58800
    assert quote_parts['ASSOC-B-SCISSION'] == 39200
