"""Documentation retirée de la version publique."""
import sqlite3

def _seed_societe_ir(db_path, suffixe='F1'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        f"VALUES ('SOC_{suffixe}', 'SCI F1', 'IR')")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, '1 rue de l Assiette', 40.0, 0)""",
        (f'BIEN_{suffixe}', f'SOC_{suffixe}'))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, 'Locataire F1', ?, '2024-01-01', 'Actif', 100000)""",
        (f'LOC_{suffixe}', f'BIEN_{suffixe}'))
    conn.commit()
    conn.close()

def _insert_flux(db_path, idtx, id_loc, mois, loyer, charges, report,
                 encaisse, statut='Soldé'):
    total_appele = max(0, loyer + charges + report)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, report_mois_precedent,
                statut_paiement, type_document, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Quittance', 0)""",
        (idtx, mois, id_loc, loyer, charges, total_appele, encaisse,
         report, statut))
    conn.commit()
    conn.close()

def _insert_depense_recup(db_path, id_dep, id_societe, id_bien, montant):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES (?, '2026-06-01', 'Charges de copropriété',
                   'Quote-part récupérable', ?, ?, ?, 1, 0)""",
        (id_dep, montant, id_societe, id_bien))
    conn.commit()
    conn.close()

class TestAssiette211Prorata:
    def test_f1_provisions_encaissees_exclues_des_loyers(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        _seed_societe_ir(db_test)
        for m in range(1, 13):
            _insert_flux(db_test, f'F1A_{m:02d}', 'LOC_F1', f'2026-{m:02d}',
                         60000, 10000, 0, 70000)
        _insert_depense_recup(db_test, 'DEPR_F1A', 'SOC_F1', 'BIEN_F1', 120000)
        s = get_synthese_2044('SOC_F1', 2026)
        assert s['lignes']['211']['montant'] == 720000

        assert s['lignes']['225']['montant'] == 0
        assert s['recuperables_payees']['montant'] == 120000

    def test_f2_locataire_ne_paie_pas_ses_charges_deduction_225_preservee(
            self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        _seed_societe_ir(db_test)
        _insert_flux(db_test, 'F1B_01', 'LOC_F1', '2026-01',
                     90000, 30000, 0, 90000, statut='Partiel')
        _insert_depense_recup(db_test, 'DEPR_F1B', 'SOC_F1', 'BIEN_F1', 30000)
        s = get_synthese_2044('SOC_F1', 2026)
        assert s['lignes']['211']['montant'] == 67500
        assert s['lignes']['225']['montant'] == 0
        assert s['recuperables_payees']['montant'] == 30000

    def test_f3_rattrapage_chaine_assiette_chaine_independante(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        _seed_societe_ir(db_test)
        _insert_flux(db_test, 'F1C_JAN', 'LOC_F1', '2026-01',
                     100000, 20000, 0, 0, statut='Impayé')
        _insert_flux(db_test, 'F1C_FEV', 'LOC_F1', '2026-02',
                     100000, 20000, 120000, 240000)
        _insert_depense_recup(db_test, 'DEPR_F1C', 'SOC_F1', 'BIEN_F1', 40000)
        s = get_synthese_2044('SOC_F1', 2026)
        assert s['lignes']['211']['montant'] == 200000

        assert s['lignes']['225']['montant'] == 0
        assert s['recuperables_payees']['montant'] == 40000

    def test_f4_flux_legacy_sans_composantes_repli_historique(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        _seed_societe_ir(db_test)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    total_appele, total_encaisse_reel, statut_paiement,
                    archive)
               VALUES ('F1D_LEG', '2026-03', 'LOC_F1', 110000, 110000,
                       'Soldé', 0)""")
        conn.commit()
        conn.close()
        s = get_synthese_2044('SOC_F1', 2026)
        assert s['lignes']['211']['montant'] == 110000

    def test_f5_note_de_regle_visible(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_2044
        _seed_societe_ir(db_test)
        s = get_synthese_2044('SOC_F1', 2026)
        assert 'ligne 211' in s['note_assiette']
        assert 'provisions de charges encaissées' in s['note_assiette']
