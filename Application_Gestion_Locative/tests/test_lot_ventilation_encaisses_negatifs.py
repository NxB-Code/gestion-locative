"""Documentation retirée de la version publique."""
import sqlite3

def _seed_societe(db_path, id_societe, regime='IR', nom=None):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, nom or f"SCI {id_societe}", regime))
    conn.commit()
    conn.close()

def _seed_bien_locataire(db_path, id_bien, id_societe, id_locataire,
                          loyer_hc_bail=100000):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, ?, 40.0, 0)""",
        (id_bien, id_societe, f"Adresse {id_bien}"))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2024-01-01', 'Actif', ?)""",
        (id_locataire, f"Locataire {id_locataire}", id_bien, loyer_hc_bail))
    conn.commit()
    conn.close()

def _insert_flux(db_path, idtx, id_loc, mois, loyer_hc, charges, encaisse,
                  report=0, statut='Soldé'):
    total_appele = max(0, loyer_hc + charges + report)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, report_mois_precedent,
                statut_paiement, type_document, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Quittance', 0)""",
        (idtx, mois, id_loc, loyer_hc, charges, total_appele, encaisse,
         report, statut))
    conn.commit()
    conn.close()

def _insert_depense_recup(db_path, id_dep, id_societe, id_bien, montant,
                           date_depense='2026-06-01'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES (?, ?, 'Charges de copropriété', 'Quote-part récupérable',
                   ?, ?, ?, 1, 0)""",
        (id_dep, date_depense, montant, id_societe, id_bien))
    conn.commit()
    conn.close()

def _provisions_encaissees(db_path, id_locataire, annee=2026):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import repartir_pour_annee
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    flux = [dict(r) for r in conn.execute(
        "SELECT id_transaction, mois_facturation, date_encaissement, loyer_hc_appele, charges_appelees, "
        "report_mois_precedent, total_encaisse_reel, taux_tva_pdm, tva_appelee "
        "FROM flux_financiers WHERE id_locataire=?",
        (id_locataire,))]
    conn.close()
    return repartir_pour_annee(flux, annee)['provisions']

class TestVentilationEncaissesNegatifs:

    def test_t1_remboursement_integral_ventile_au_prorata(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        _seed_societe(db_test, 'SOC_T1')
        _seed_bien_locataire(db_test, 'BIEN_T1', 'SOC_T1', 'LOC_T1')
        _insert_flux(db_test, 'T1_JAN', 'LOC_T1', '2026-01',
                     70000, 6000, -76000)

        s = get_synthese_2044('SOC_T1', 2026)

        assert s['lignes']['211']['montant'] == -70000
        assert _provisions_encaissees(db_test, 'LOC_T1') == -6000
        assert s['lignes']['225']['montant'] == 0

    def test_t2_remboursement_partiel_parite_exacte_avec_helper(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        from services.comptabilite_controle import _ventiler_encaissement

        loyer_hc, charges, encaisse = 70000, 6000, -12345
        part_loyer_attendu, part_charges_attendu = _ventiler_encaissement(
            loyer_hc, charges, encaisse)

        assert part_loyer_attendu == -11371
        assert part_charges_attendu == -974
        assert part_loyer_attendu + part_charges_attendu == encaisse

        _seed_societe(db_test, 'SOC_T2')
        _seed_bien_locataire(db_test, 'BIEN_T2', 'SOC_T2', 'LOC_T2')
        _insert_flux(db_test, 'T2_JAN', 'LOC_T2', '2026-01',
                     loyer_hc, charges, encaisse)

        s = get_synthese_2044('SOC_T2', 2026)

        assert s['lignes']['211']['montant'] == part_loyer_attendu

        assert part_charges_attendu <= 0
        assert _provisions_encaissees(db_test, 'LOC_T2') == part_charges_attendu
        assert s['lignes']['225']['montant'] == 0

    def test_t3_mois_mixte_positif_et_negatif_sommes(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        _seed_societe(db_test, 'SOC_T3')
        _seed_bien_locataire(db_test, 'BIEN_T3', 'SOC_T3', 'LOC_T3')

        _insert_flux(db_test, 'T3_JAN', 'LOC_T3', '2026-01',
                     70000, 6000, 76000)

        _insert_flux(db_test, 'T3_FEV', 'LOC_T3', '2026-02',
                     70000, 6000, -38000)
        _insert_depense_recup(db_test, 'DEP_T3', 'SOC_T3', 'BIEN_T3', 5000)

        s = get_synthese_2044('SOC_T3', 2026)

        assert s['lignes']['211']['montant'] == 35000

        assert _provisions_encaissees(db_test, 'LOC_T3') == 3000
        assert s['lignes']['225']['montant'] == 0
        assert s['recuperables_payees']['montant'] == 5000

    def test_t4_charges_appelees_nulles_tout_au_loyer_negatif_compris(
            self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        _seed_societe(db_test, 'SOC_T4')
        _seed_bien_locataire(db_test, 'BIEN_T4', 'SOC_T4', 'LOC_T4')
        _insert_flux(db_test, 'T4_JAN', 'LOC_T4', '2026-01',
                     70000, 0, -12345)

        s = get_synthese_2044('SOC_T4', 2026)

        assert s['lignes']['211']['montant'] == -12345
        assert s['lignes']['225']['montant'] == 0

    def test_t5_appels_propres_nuls_repli_inchange_negatif(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        _seed_societe(db_test, 'SOC_T5')
        _seed_bien_locataire(db_test, 'BIEN_T5', 'SOC_T5', 'LOC_T5')
        _insert_flux(db_test, 'T5_JAN', 'LOC_T5', '2026-01',
                     0, 0, -5000)

        s = get_synthese_2044('SOC_T5', 2026)

        assert s['lignes']['211']['montant'] == -5000
        assert s['lignes']['225']['montant'] == 0

    def test_t6_impact_225_augmente_de_la_part_charges_du_remboursement(
            self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044

        _seed_societe(db_test, 'SOC_T6A')
        _seed_bien_locataire(db_test, 'BIEN_T6A', 'SOC_T6A', 'LOC_T6A')
        _insert_flux(db_test, 'T6A_JAN', 'LOC_T6A', '2026-01',
                     70000, 6000, 76000)
        _insert_depense_recup(db_test, 'DEP_T6A', 'SOC_T6A', 'BIEN_T6A', 10000)
        s_avant = get_synthese_2044('SOC_T6A', 2026)

        _seed_societe(db_test, 'SOC_T6B')
        _seed_bien_locataire(db_test, 'BIEN_T6B', 'SOC_T6B', 'LOC_T6B')
        _insert_flux(db_test, 'T6B_JAN', 'LOC_T6B', '2026-01',
                     70000, 6000, 76000)

        _insert_flux(db_test, 'T6B_MAR', 'LOC_T6B', '2026-03',
                     70000, 6000, -76000)
        _insert_depense_recup(db_test, 'DEP_T6B', 'SOC_T6B', 'BIEN_T6B', 10000)
        s_apres = get_synthese_2044('SOC_T6B', 2026)

        assert s_avant['lignes']['225']['montant'] == 0
        assert s_apres['lignes']['225']['montant'] == 0
        assert (_provisions_encaissees(db_test, 'LOC_T6A')
                - _provisions_encaissees(db_test, 'LOC_T6B')) == 6000
        assert s_avant['recuperables_payees']['montant'] == s_apres['recuperables_payees']['montant'] == 10000

    def test_t7_parite_2072_ligne4_egale_2044_ligne261(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044, get_synthese_2072

        _seed_societe(db_test, 'SOC_T7', regime='IR')
        _seed_bien_locataire(db_test, 'BIEN_T7', 'SOC_T7', 'LOC_T7')
        _insert_flux(db_test, 'T7_JAN', 'LOC_T7', '2026-01',
                     70000, 6000, 76000)
        _insert_flux(db_test, 'T7_FEV', 'LOC_T7', '2026-02',
                     70000, 6000, -12345)

        s2044 = get_synthese_2044('SOC_T7', 2026)
        s2072 = get_synthese_2072('SOC_T7', 2026)

        assert s2072 is not None
        assert s2072['lignes']['4']['montant'] == s2044['lignes']['261']['montant']
