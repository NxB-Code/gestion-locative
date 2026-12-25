"""Documentation retirée de la version publique."""
import sqlite3

def _seed_societe(db_path, id_soc, regime, suffixe=None):
    suffixe = suffixe or id_soc
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)", (id_soc, f'Société {suffixe}', regime))
    conn.commit()
    conn.close()

def _seed_bien_loc(db_path, id_soc, id_bien, id_loc, archive_bien=0,
                   taux_tva=0, type_activite=''):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive,
                taux_tva, type_activite_lmnp)
           VALUES (?, ?, ?, 40.0, ?, ?, ?)""",
        (id_bien, id_soc, f'1 rue {id_bien}', archive_bien, taux_tva,
         type_activite))
    if id_loc:
        conn.execute(
            """INSERT OR IGNORE INTO locataires
                   (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, statut_locataire, loyer_hc_bail)
               VALUES (?, ?, ?, '2024-01-01', 'Actif', 100000)""",
            (id_loc, f'Locataire {id_loc}', id_bien))
    conn.commit()
    conn.close()

def _seed_flux(db_path, idtx, id_loc, mois, loyer, charges, encaisse,
               statut='Soldé', archive=0):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, statut_paiement, type_document, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Quittance', ?)""",
        (idtx, mois, id_loc, loyer, charges, loyer + charges, encaisse,
         statut, archive))
    conn.commit()
    conn.close()

def _assujettir_ht(db_path, id_soc, id_bien):
    """Documentation retirée de la version publique."""
    from db.tva_nature_loyer import ecrire_nature_loyer_tva
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE societes SET assujetti_tva = 1 WHERE id_societe = ?", (id_soc,))
    ecrire_nature_loyer_tva(id_bien, id_soc, 'ht', conn)
    conn.commit()
    conn.close()

class TestArchiveEtTravaux:
    def test_f2a_flux_archives_exclus_de_la_v2(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_fiscale_v2
        _seed_societe(db_test, 'SOC_F2A', 'LMNP')
        _seed_bien_loc(db_test, 'SOC_F2A', 'B_F2A', 'L_F2A')
        _seed_flux(db_test, 'F2A_OK', 'L_F2A', '2026-05', 60000, 10000, 70000)
        _seed_flux(db_test, 'F2A_ARCH', 'L_F2A', '2026-06', 60000, 10000,
                   70000, archive=1)
        s = get_synthese_fiscale_v2(2026, 'SOC_F2A')['societes'][0]
        ligne = next(l for l in s['lignes'] if l['id_bien'] == 'B_F2A')
        assert ligne['loyers_encaisses'] == 70000

    def test_f2b_travaux_a_cheval_une_seule_annee(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_fiscale_v2
        _seed_societe(db_test, 'SOC_F2B', 'LMNP')
        _seed_bien_loc(db_test, 'SOC_F2B', 'B_F2B', 'L_F2B')
        _seed_flux(db_test, 'F2B_25', 'L_F2B', '2025-12', 60000, 0, 60000)
        _seed_flux(db_test, 'F2B_26', 'L_F2B', '2026-01', 60000, 0, 60000)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin,
                                    description, montant_ttc, statut, deductible)
               VALUES ('TRV_F2B', 'B_F2B', '2025-11-10', '2026-02-15',
                       'Chantier à cheval', 500000, 'Terminé', 1)""")
        conn.commit()
        conn.close()
        s25 = get_synthese_fiscale_v2(2025, 'SOC_F2B')['societes'][0]
        s26 = get_synthese_fiscale_v2(2026, 'SOC_F2B')['societes'][0]
        assert sum(l['travaux'] for l in s25['lignes']) == 0
        assert sum(l['travaux'] for l in s26['lignes']) == 500000

class TestAmortissementsBornes:
    def test_f2c_plan_acheve_ne_dote_plus(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import calculer_amortissements
        _seed_societe(db_test, 'SOC_F2C', 'LMNP')
        _seed_bien_loc(db_test, 'SOC_F2C', 'B_F2C', None)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO amortissements
                   (id_amort, id_bien, type_amort, libelle, valeur_origine,
                    duree_annees, date_debut, cumul_amorti, statut)
               VALUES ('AM_F2C', 'B_F2C', 'Mobilier', 'Plan mobilier',
                       700000, 7, '2015-01-01', 0, 'En cours')""")
        conn.commit()
        conn.close()
        assert calculer_amortissements('B_F2C', 2015)['total_dotation'] == 100000
        assert calculer_amortissements('B_F2C', 2021)['total_dotation'] == 100000
        assert calculer_amortissements('B_F2C', 2022)['total_dotation'] == 0
        assert calculer_amortissements('B_F2C', 2026)['total_dotation'] == 0

class TestExportV2Deficit:
    def test_f2d_4bc_regle_lf01_sur_le_chemin_v2(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import generer_export_fiscal
        _seed_societe(db_test, 'SOC_F2D', '')
        _seed_bien_loc(db_test, 'SOC_F2D', 'B_F2D', 'L_F2D')
        conn = sqlite3.connect(db_test)
        for id_dep, cat, montant in [
                ('DEP_F2D_INT', "Intérêts d'emprunt", 800000),
                ('DEP_F2D_TAX', 'Taxe foncière', 700000)]:
            conn.execute(
                """INSERT INTO depenses
                       (id_depense, date_depense, categorie, libelle, montant,
                        id_societe, id_bien, recuperable, archive)
                   VALUES (?, '2026-03-01', ?, ?, ?, 'SOC_F2D', 'B_F2D', 0, 0)""",
                (id_dep, cat, cat, montant))
        conn.commit()
        conn.close()
        export = generer_export_fiscal(2026, 'SOC_F2D')
        assert export['cases']['4BC']['valeur'] == 700000
        assert export['cases']['4BB']['valeur'] == 800000

class TestForfait222V2:
    def test_f2e_forfait_par_local_ayant_produit_des_recettes(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_fiscale_v2
        _seed_societe(db_test, 'SOC_F2E', '')
        _seed_bien_loc(db_test, 'SOC_F2E', 'B_F2E_LOUE', 'L_F2E')
        _seed_bien_loc(db_test, 'SOC_F2E', 'B_F2E_VACANT', None)
        _seed_bien_loc(db_test, 'SOC_F2E', 'B_F2E_ARCH', None, archive_bien=1)
        _seed_flux(db_test, 'F2E_01', 'L_F2E', '2026-01', 60000, 0, 60000)
        s = get_synthese_fiscale_v2(2026, 'SOC_F2E')['societes'][0]
        assert s['lignes_formulaire']['222'] == 2000

class TestTvaEncaissee:
    def test_f2f_tva_sur_la_part_loyer_encaissee(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_tva_collectee_lmnp
        _seed_societe(db_test, 'SOC_F2F', 'LMNP')
        _seed_bien_loc(db_test, 'SOC_F2F', 'B_F2F', 'L_F2F',
                       taux_tva=10, type_activite='Para-hôtelier')
        _seed_flux(db_test, 'F2F_MAR', 'L_F2F', '2026-03', 100000, 0, 50000,
                   statut='Partiel')
        _seed_flux(db_test, 'F2F_ARCH', 'L_F2F', '2026-04', 100000, 0,
                   100000, archive=1)
        _assujettir_ht(db_test, 'SOC_F2F', 'B_F2F')
        tva = get_tva_collectee_lmnp(2026, 'SOC_F2F')
        assert tva['tva_collectee'] == 4545

class TestRepartitionResidu:
    def test_f2g_somme_des_quotes_parts_egale_le_resultat(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import calculer_repartition_resultat
        _seed_societe(db_test, 'SOC_F2G', 'IR')
        conn = sqlite3.connect(db_test)
        for i, pct in enumerate([33.33, 33.33, 33.34], 1):
            conn.execute(
                """INSERT INTO associes
                       (id_associe, id_societe, nom_complet, pourcentage,
                        statut)
                   VALUES (?, 'SOC_F2G', ?, ?, 'Actif')""",
                (f'AS_F2G_{i}', f'Associé {i}', pct))
        conn.commit()
        conn.close()
        rep = calculer_repartition_resultat(
            'SOC_F2G', 2026, resultat_fiscal=100001, total_interets=0)
        somme = sum(a['quote_part'] for a in rep['associes'])
        assert somme == 100001
        assert rep['resultat_fiscal'] == 100001

class TestTvaCoalesceChargesNulles:
    def test_a2_charges_appelees_null_ne_perd_pas_la_tva(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_tva_collectee_lmnp
        _seed_societe(db_test, 'SOC_A2', 'LMNP')
        _seed_bien_loc(db_test, 'SOC_A2', 'B_A2', 'L_A2',
                       taux_tva=10, type_activite='Para-hôtelier')
        _seed_flux(db_test, 'A2_JAN', 'L_A2', '2026-01', 100000, 0, 100000)
        conn = sqlite3.connect(db_test)
        conn.execute(
            "UPDATE flux_financiers SET charges_appelees = NULL "
            "WHERE id_transaction = 'A2_JAN'")
        conn.commit()
        conn.close()
        _assujettir_ht(db_test, 'SOC_A2', 'B_A2')
        tva = get_tva_collectee_lmnp(2026, 'SOC_A2')
        assert tva['tva_collectee'] == 9091

class TestTravauxRepliDateFin:
    def test_c6_date_debut_vide_replie_sur_date_fin(self, db_test):
        """Documentation retirée de la version publique."""
        from db.fiscal import get_synthese_fiscale_v2
        _seed_societe(db_test, 'SOC_C6', 'LMNP')
        _seed_bien_loc(db_test, 'SOC_C6', 'B_C6', 'L_C6')
        _seed_flux(db_test, 'C6_JAN', 'L_C6', '2026-01', 60000, 0, 60000)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin,
                                    description, montant_ttc, statut, deductible)
               VALUES ('TRV_C6', 'B_C6', '', '2026-02-15',
                       'Chantier sans date de début', 500000, 'Terminé', 1)""")
        conn.commit()
        conn.close()
        s26 = get_synthese_fiscale_v2(2026, 'SOC_C6')['societes'][0]
        s25 = get_synthese_fiscale_v2(2025, 'SOC_C6')['societes'][0]
        assert sum(l['travaux'] for l in s26['lignes']) == 500000
        assert sum(l['travaux'] for l in s25['lignes']) == 0
