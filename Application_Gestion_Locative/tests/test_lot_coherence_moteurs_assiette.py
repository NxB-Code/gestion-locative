"""Documentation retirée de la version publique."""
import sqlite3

from db.fiscal import get_synthese_2044, get_synthese_fiscale_v2

def _inserer_societe(conn, id_societe, regime):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, f"Société {id_societe}", regime),
    )

def _inserer_bien(conn, id_bien, id_societe, suffixe):
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base,
                surface_m2, archive)
           VALUES (?, ?, ?, 0, 0, 60.0, 0)""",
        (id_bien, id_societe, f"1 rue {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2025-01-01', 'Actif', 0)""",
        (f"loc-{suffixe}", f"Locataire {suffixe}", id_bien),
    )
    return id_bien

def _inserer_flux(conn, id_bien, suffixe, mois, loyer_hc, charges, encaisse):
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'Soldé', 0)""",
        (f"FLX-{suffixe}-{mois}", mois, f"loc-{suffixe}", loyer_hc, charges,
         loyer_hc + charges, encaisse),
    )

def _inserer_depense(conn, id_depense, id_societe, id_bien, categorie, montant):
    conn.execute(
        """INSERT OR IGNORE INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES (?, '2026-03-01', ?, ?, ?, ?, ?, 0, 0)""",
        (id_depense, categorie, categorie, montant, id_societe, id_bien),
    )

def _societe_1_bien_1_mois(conn, id_societe, regime, suffixe, loyer_hc,
                            charges, encaisse, mois="2026-01"):
    """Documentation retirée de la version publique."""
    _inserer_societe(conn, id_societe, regime)
    id_bien = _inserer_bien(conn, f"bien-{suffixe}", id_societe, suffixe)
    _inserer_flux(conn, id_bien, suffixe, mois, loyer_hc, charges, encaisse)
    return id_bien

def test_micro_foncier_tout_paye_12_mois(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "COH-MICRO-12M", "Micro-foncier")
    id_bien = _inserer_bien(conn, "bien-coh12m", "COH-MICRO-12M", "coh12m")
    for m in range(1, 13):
        _inserer_flux(conn, id_bien, "coh12m", f"2026-{m:02d}",
                      loyer_hc=60000, charges=10000, encaisse=70000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-MICRO-12M")["societes"][0]

    assert s["lignes_formulaire"]["4BE"] == 720000
    assert s["totaux"]["revenu_imposable"] == 504000
    assert s["totaux"]["loyers_bruts"] == 720000

    assert not any("dépassé" in a for a in s["alertes"])

def test_micro_foncier_impaye_partiel_miroir_rg01(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _societe_1_bien_1_mois(conn, "COH-MICRO-PART", "Micro-foncier", "cohpart",
                            loyer_hc=450000, charges=50000, encaisse=300000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-MICRO-PART")["societes"][0]
    assert s["lignes_formulaire"]["4BE"] == 270000

def test_remboursement_negatif_ventile_au_prorata(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _societe_1_bien_1_mois(conn, "COH-REMB-NEG", "IR", "cohremb",
                            loyer_hc=60000, charges=10000, encaisse=-70000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-REMB-NEG")["societes"][0]
    ligne = s["lignes"][0]
    assert ligne["part_loyer_encaissee"] == -60000
    assert ligne["provisions_encaissees"] == -10000

    assert ligne["part_loyer_encaissee"] != -70000

def test_seuil_micro_foncier_a_cheval_pas_alerte(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _societe_1_bien_1_mois(conn, "COH-SEUIL", "Micro-foncier", "cohseuil",
                            loyer_hc=1440000, charges=120000, encaisse=1560000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-SEUIL")["societes"][0]
    assert s["lignes_formulaire"]["4BE"] == 1440000
    assert not any("dépassé" in a for a in s["alertes"])

def test_ir_repli_110_260_420_coherents(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    id_bien = _societe_1_bien_1_mois(conn, "COH-IR-REPLI", "IR", "cohir",
                                     loyer_hc=450000, charges=50000, encaisse=500000)
    _inserer_depense(conn, "DEP-cohir-TF", "COH-IR-REPLI", id_bien,
                     "Taxe foncière", 90000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-IR-REPLI")["societes"][0]
    lf = s["lignes_formulaire"]

    assert lf["110"] == 450000
    assert lf["222"] == 2000
    assert lf["260"] == 90000 + 2000
    assert lf["420"] == 358000
    assert lf["430"] == 0
    assert s["totaux"]["revenu_imposable"] == 358000

def test_forfait_20_local_cas_0_euro_2044(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "COH-FORFAIT-2044", "IR")
    id_bien_zero  = _inserer_bien(conn, "bien-cohf0-a", "COH-FORFAIT-2044", "cohf0a")
    id_bien_actif = _inserer_bien(conn, "bien-cohf0-b", "COH-FORFAIT-2044", "cohf0b")
    _inserer_flux(conn, id_bien_zero,  "cohf0a", "2026-01", loyer_hc=0, charges=0, encaisse=0)
    _inserer_flux(conn, id_bien_actif, "cohf0b", "2026-01",
                 loyer_hc=450000, charges=50000, encaisse=500000)
    conn.commit()
    conn.close()

    s2044 = get_synthese_2044("COH-FORFAIT-2044", 2026)
    assert s2044["nb_locaux"] == 1
    assert s2044["lignes"]["222"]["montant"] == 2000

def test_forfait_20_local_cas_0_euro_v2_non_regression(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "COH-FORFAIT-V2", "IR")
    id_bien_zero  = _inserer_bien(conn, "bien-cohfv2-a", "COH-FORFAIT-V2", "cohfv2a")
    id_bien_actif = _inserer_bien(conn, "bien-cohfv2-b", "COH-FORFAIT-V2", "cohfv2b")
    _inserer_flux(conn, id_bien_zero,  "cohfv2a", "2026-01", loyer_hc=0, charges=0, encaisse=0)
    _inserer_flux(conn, id_bien_actif, "cohfv2b", "2026-01",
                 loyer_hc=450000, charges=50000, encaisse=500000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-FORFAIT-V2")["societes"][0]
    assert s["lignes_formulaire"]["222"] == 2000

def test_note_assiette_micro_foncier_et_ir(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _societe_1_bien_1_mois(conn, "COH-NOTE-MICRO", "Micro-foncier", "cohnm",
                            loyer_hc=450000, charges=50000, encaisse=500000)
    _societe_1_bien_1_mois(conn, "COH-NOTE-IR", "IR", "cohni",
                            loyer_hc=450000, charges=50000, encaisse=500000)
    conn.commit()
    conn.close()

    s_micro = get_synthese_fiscale_v2(2026, "COH-NOTE-MICRO")["societes"][0]
    s_ir     = get_synthese_fiscale_v2(2026, "COH-NOTE-IR")["societes"][0]

    attendu = "Assiette alignée le 18/07 sur la règle 2044"
    assert any(attendu in a for a in s_micro["alertes"])
    assert any(attendu in a for a in s_ir["alertes"])

def test_note_assiette_lmnp(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _societe_1_bien_1_mois(conn, "COH-NOTE-LMNP", "LMNP", "cohnl",
                            loyer_hc=450000, charges=50000, encaisse=500000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-NOTE-LMNP")["societes"][0]

    assert any(a.startswith("Recettes : loyers et charges dus pour les mois de l'exercice") for a in s["alertes"])

def test_lmnp_recettes_bic_charges_comprises_inchange(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _societe_1_bien_1_mois(conn, "COH-LMNP-VERROU", "LMNP", "cohlv",
                            loyer_hc=450000, charges=50000, encaisse=500000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-LMNP-VERROU")["societes"][0]

    assert s["lignes_formulaire"]["recettes_bic"] == 500000

def test_ir_repli_totaux_identite_verrouillee(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _societe_1_bien_1_mois(conn, "COH-G1-IR", "", "cohg1",
                            loyer_hc=450000, charges=50000, encaisse=200000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-G1-IR")["societes"][0]
    t = s["totaux"]
    lf = s["lignes_formulaire"]

    assert t["loyers_bruts"] == 180000
    assert t["charges_deductibles"] == 2000
    assert t["revenu_net"] == 178000
    assert t["revenu_imposable"] == 178000
    assert t["loyers_bruts"] - t["charges_deductibles"] == t["revenu_net"]
    assert t["revenu_net"] == t["revenu_imposable"]
    assert lf["420"] - lf["430"] == 178000

def test_micro_totaux_identite_verrouillee_abattement_complement(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _societe_1_bien_1_mois(conn, "COH-G2-MICRO", "Micro-foncier", "cohg2",
                            loyer_hc=450000, charges=50000, encaisse=200000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "COH-G2-MICRO")["societes"][0]
    t = s["totaux"]

    assert t["loyers_bruts"] == 180000
    assert t["revenu_imposable"] == 126000
    assert t["charges_deductibles"] == 54000
    assert t["revenu_net"] == 126000
    assert t["loyers_bruts"] - t["charges_deductibles"] == t["revenu_net"]
    assert t["revenu_net"] == t["revenu_imposable"]

def test_parite_multiflux_v2_4be_egale_2044_211(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "COH-S3-PARITE", "Micro-foncier")
    _inserer_bien(conn, "bien-cohs3", "COH-S3-PARITE", "cohs3")

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES ('FLX-S3-01', '2026-01', 'loc-cohs3', 33300, 10000, 43300, 25000, 'Partiel', 0)"""
    )

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES ('FLX-S3-02', '2026-02', 'loc-cohs3', 60000, 10000, 70000, -25000, 'Trop-perçu', 0)"""
    )

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES ('FLX-S3-03', '2026-03', 'loc-cohs3', NULL, NULL, NULL, 50000, 'Soldé', 0)"""
    )

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES ('FLX-S3-04', '2026-04', 'loc-cohs3', 0, 0, 0, 45700, 'Soldé', 0)"""
    )
    conn.commit()
    conn.close()

    s2044 = get_synthese_2044("COH-S3-PARITE", 2026)
    v2 = get_synthese_fiscale_v2(2026, "COH-S3-PARITE")["societes"][0]

    assert s2044["lignes"]["211"]["montant"] == 93497
    assert v2["lignes_formulaire"]["4BE"] == 93497

