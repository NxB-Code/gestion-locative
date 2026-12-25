"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

from db.entites import get_flux_synthese, get_solde_locataire
from db.gestion import get_montant_du_et_detail
from db.loyers import get_impayes
from db.operations import get_stats

def _seed_locataire(db_path, id_loc, loyer=100000, charges=0,
                    solde_ouverture=0, gestion_deleguee=0,
                    nom='Locataire agrégats'):
    id_bien = f'bien_{id_loc}'
    id_societe = f'soc_{id_loc}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Agrégats', 0)", (id_societe,))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2,
                gestion_deleguee, archive)
           VALUES (?, ?, '2 rue du Modèle, 99999 Ville-Exemple', 40.0, ?, 0)""",
        (id_bien, id_societe, gestion_deleguee))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail,
                charges_bail, solde_ouverture)
           VALUES (?, ?, ?, '2024-01-01', 'Actif', ?, ?, ?)""",
        (id_loc, nom, id_bien, loyer, charges, solde_ouverture))
    conn.commit()
    conn.close()
    return id_societe

def _insert_flux(db_path, id_transaction, id_loc, mois, loyer, charges=0,
                 report=0, encaisse=0, archive=0, statut='En attente'):
    base = loyer + charges + report
    total_appele = max(0, base)
    solde = base - encaisse
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, solde_comptable, report_mois_precedent,
                statut_paiement, type_document, rapproche, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Quittance', 0, ?)""",
        (id_transaction, mois, id_loc, loyer, charges, total_appele,
         encaisse, solde, report, statut, archive))
    conn.commit()
    conn.close()

def _chaine_impayee_2_mois(db_path, id_loc, loyer=100000):
    """Documentation retirée de la version publique."""
    _insert_flux(db_path, f'{id_loc}_m1', id_loc, '2026-01', loyer)
    _insert_flux(db_path, f'{id_loc}_m2', id_loc, '2026-02', loyer,
                 report=loyer)

class TestGetImpayes:
    def test_t1_chaine_2_mois_montant_net_sans_double_compte(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_a')
        _chaine_impayee_2_mois(db_test, 'loc_a')
        rows = get_impayes()
        assert len(rows) == 1
        row = rows[0]
        assert row['montant_du'] == 200000
        assert row['nb_mois'] == 2
        assert '2026-01' in row['mois_concernes']
        assert '2026-02' in row['mois_concernes']
        detail = get_montant_du_et_detail('loc_a')
        assert row['montant_du'] == detail['montant_total_centimes']

    def test_t2_flux_archive_exclu_de_la_selection_et_du_montant(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_b')
        _chaine_impayee_2_mois(db_test, 'loc_b')
        _insert_flux(db_test, 'loc_b_m3', 'loc_b', '2026-03', 100000,
                     report=200000, archive=1)
        rows = get_impayes()
        assert len(rows) == 1
        assert rows[0]['montant_du'] == 200000
        assert rows[0]['nb_mois'] == 2
        assert '2026-03' not in rows[0]['mois_concernes']

    def test_t3_locataire_a_solde_net_nul_non_liste(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_c')
        _insert_flux(db_test, 'loc_c_m1', 'loc_c', '2026-01', 100000,
                     encaisse=50000, statut='Partiel')
        _insert_flux(db_test, 'loc_c_m2', 'loc_c', '2026-02', 100000,
                     encaisse=150000, statut='Soldé')
        assert get_impayes() == []

    def test_t4_solde_ouverture_integre(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_d', solde_ouverture=50000)
        _insert_flux(db_test, 'loc_d_m1', 'loc_d', '2026-01', 100000)
        rows = get_impayes()
        assert len(rows) == 1
        assert rows[0]['montant_du'] == 150000

    def test_t5_filtre_societe_meme_montant(self, db_test):
        """Documentation retirée de la version publique."""
        id_soc = _seed_locataire(db_test, 'loc_e')
        _chaine_impayee_2_mois(db_test, 'loc_e')
        rows = get_impayes(id_societe=id_soc)
        assert len(rows) == 1
        assert rows[0]['montant_du'] == 200000
        assert get_impayes(id_societe='soc_inexistante') == []

class TestGetStats:
    def test_t6_appele_mois_brut_et_solde_impaye_aligne_sur_relances(self, db_test):
        """Documentation retirée de la version publique."""
        mois = date.today().strftime('%Y-%m')
        _seed_locataire(db_test, 'loc_f')
        _insert_flux(db_test, 'loc_f_m1', 'loc_f', mois, 100000,
                     charges=20000, report=30000)

        from db.ventilation_loyers import dernier_mois_echu_defaut
        _insert_flux(db_test, 'loc_f_m0', 'loc_f', dernier_mois_echu_defaut(), 100000, charges=20000)

        _seed_locataire(db_test, 'loc_g', gestion_deleguee=1)
        _insert_flux(db_test, 'loc_g_m1', 'loc_g', mois, 80000)
        stats = get_stats()
        assert stats['appele_mois'] == 200000
        assert stats['encaisse_mois'] == 0

        assert stats['impaye_mois'] == sum(
            r['montant_du'] for r in get_impayes())
        assert stats['impaye_mois'] == 120000

class TestGetFluxSynthese:
    def test_t7_total_appele_brut_sur_l_ensemble_filtre(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_h')
        _chaine_impayee_2_mois(db_test, 'loc_h')
        synthese = get_flux_synthese(id_locataire='loc_h')
        assert synthese['nb_total'] == 2
        assert synthese['total_appele'] == 200000
        assert synthese['total_encaisse'] == 0
        assert synthese['nb_impayes'] == 2

class TestGetSoldeLocataire:
    def test_t8_solde_du_net_avec_ouverture_et_appele_brut(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_i', solde_ouverture=50000)
        _chaine_impayee_2_mois(db_test, 'loc_i')
        solde = get_solde_locataire('loc_i')
        assert solde['total_appele'] == 200000
        assert solde['total_encaisse'] == 0
        assert solde['solde_du'] == 250000
        assert solde['solde'] == -250000
        assert solde['nb_impayes'] == 2

    def test_t9_flux_archive_exclu_des_totaux(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_j')
        _insert_flux(db_test, 'loc_j_m1', 'loc_j', '2026-01', 100000)
        _insert_flux(db_test, 'loc_j_m2', 'loc_j', '2026-02', 100000,
                     report=100000, archive=1)
        solde = get_solde_locataire('loc_j')
        assert solde['total_appele'] == 100000
        assert solde['solde_du'] == 100000
        assert solde['solde'] == -100000

def _poser_depot(db_path, id_loc, centimes):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE locataires SET depot_garantie = ? WHERE id_locataire = ?", (centimes, id_loc))
    conn.commit()
    conn.close()

class TestSoldeToutCompte:
    """Documentation retirée de la version publique."""

    def test_t10_stc_retenue_loyers_nette_avec_ouverture(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import calculer_solde_tout_compte
        _seed_locataire(db_test, 'loc_k', solde_ouverture=50000)
        _chaine_impayee_2_mois(db_test, 'loc_k')
        _poser_depot(db_test, 'loc_k', 300000)
        stc = calculer_solde_tout_compte('loc_k', '2026-03-31')
        assert stc['bilan_flux']['total_appele'] == 200000
        assert stc['bilan_flux']['solde_ouverture'] == 50000
        assert stc['bilan_flux']['solde'] == -250000
        assert stc['retenues_dg']['retenue_loyers'] == 250000

    def test_t11_stc_trop_percu_prorata_sur_appele_brut(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import calculer_solde_tout_compte
        _seed_locataire(db_test, 'loc_l')
        _chaine_impayee_2_mois(db_test, 'loc_l')
        _insert_flux(db_test, 'loc_l_m3', 'loc_l', '2026-03', 100000,
                     report=200000)
        stc = calculer_solde_tout_compte('loc_l', '2026-03-15')
        prorata_attendu = round(100000 * 15 / 31)
        assert stc['prorata']['trop_percu_mois'] == 100000 - prorata_attendu

    def test_t12_retenues_dg_auto_nette(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import get_retenues_dg_auto
        _seed_locataire(db_test, 'loc_m')
        _chaine_impayee_2_mois(db_test, 'loc_m')
        _poser_depot(db_test, 'loc_m', 300000)
        ret = get_retenues_dg_auto('loc_m')
        assert ret['retenue_loyers'] == 200000

    def test_t17_pas_de_double_compte_du_trop_percu_prorata(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import calculer_solde_tout_compte
        import sqlite3
        _seed_locataire(db_test, 'loc_s')
        conn = sqlite3.connect(db_test)
        conn.execute("UPDATE locataires SET depot_garantie=100000 "
                     "WHERE id_locataire='loc_s'")
        conn.commit()
        conn.close()
        _insert_flux(db_test, 'loc_s_m3', 'loc_s', '2026-03', 100000,
                     encaisse=100000, statut='Soldé')
        stc = calculer_solde_tout_compte('loc_s', '2026-03-15')
        prorata = round(100000 * 15 / 31)
        trop_percu_reel = 100000 - prorata
        assert stc['prorata']['trop_percu_mois'] == trop_percu_reel
        assert stc['bilan_flux']['solde'] == trop_percu_reel
        assert stc['retenues_dg']['montant_restitue'] == 100000

        assert stc['synthese']['solde_final'] == 100000 + trop_percu_reel

    def test_t18_mois_de_sortie_impaye_aucun_credit_fantome(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import calculer_solde_tout_compte
        import sqlite3
        _seed_locataire(db_test, 'loc_t')
        conn = sqlite3.connect(db_test)
        conn.execute("UPDATE locataires SET depot_garantie=100000 "
                     "WHERE id_locataire='loc_t'")
        conn.commit()
        conn.close()
        _insert_flux(db_test, 'loc_t_m3', 'loc_t', '2026-03', 100000)
        stc = calculer_solde_tout_compte('loc_t', '2026-03-15')
        prorata = round(100000 * 15 / 31)

        assert stc['retenues_dg']['retenue_loyers'] == prorata
        assert stc['retenues_dg']['montant_restitue'] == 100000 - prorata

        assert stc['synthese']['solde_final'] == 100000 - prorata

class TestRapportMensuel:
    """Documentation retirée de la version publique."""

    def test_t13_impayes_cumules_nets_et_appele_brut(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import get_donnees_rapport_mensuel
        _seed_locataire(db_test, 'loc_n')
        _chaine_impayee_2_mois(db_test, 'loc_n')
        data = get_donnees_rapport_mensuel('2026-02')
        assert data['total_appele'] == 100000
        assert data['total_impayes'] == 200000
        assert len(data['impayes_cumul']) == 1
        assert data['impayes_cumul'][0]['montant_du'] == 200000
        assert data['total_impayes'] == sum(
            r['montant_du'] for r in get_impayes())

    def test_t14_statut_impaye_reintegre_dans_le_rapport(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import get_donnees_rapport_mensuel
        _seed_locataire(db_test, 'loc_o')
        _insert_flux(db_test, 'loc_o_m1', 'loc_o', '2026-01', 100000,
                     statut='Impayé')
        data = get_donnees_rapport_mensuel('2026-01')
        assert len(data['impayes_cumul']) == 1
        assert data['impayes_cumul'][0]['montant_du'] == 100000

class TestSurplusQuittancesGroupees:
    """Documentation retirée de la version publique."""

    def _seed_trop_percu_chaine(self, db_test, id_loc):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, id_loc)
        _insert_flux(db_test, f'{id_loc}_m1', id_loc, '2026-01', 100000,
                     encaisse=110000, statut='Trop-perçu')
        _insert_flux(db_test, f'{id_loc}_m2', id_loc, '2026-02', 100000,
                     report=-10000, encaisse=110000, statut='Trop-perçu')
        _insert_flux(db_test, f'{id_loc}_m3', id_loc, '2026-03', 100000,
                     report=-30000, encaisse=110000, statut='Trop-perçu')

    def test_t19_surplus_trimestriel_credit_reel(self, db_test):
        from db.loyers import get_quittance_trimestrielle
        self._seed_trop_percu_chaine(db_test, 'loc_u')
        loc, donnees = get_quittance_trimestrielle('loc_u', 2026, 1)
        doc = donnees['total']['document_paiement']
        assert doc['code'] == 'quittance'

        assert doc['solde_compte'] == -30000
        assert doc['credit'] == 30000

    def test_t20_surplus_annuel_credit_reel(self, db_test):
        from db.loyers import get_quittance_annuelle
        self._seed_trop_percu_chaine(db_test, 'loc_v')
        loc, donnees = get_quittance_annuelle('loc_v', 2026)
        doc = donnees['total']['document_paiement']
        assert doc['code'] == 'quittance'
        assert doc['credit'] == 30000

class TestGraphiqueEtHistorique:
    """Documentation retirée de la version publique."""

    def test_t15_graphique_revenus_brut_et_sans_archives(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import get_graphique_revenus
        mois = date.today().strftime('%Y-%m')
        _seed_locataire(db_test, 'loc_p')
        _insert_flux(db_test, 'loc_p_m1', 'loc_p', mois, 100000,
                     charges=20000, report=30000)
        _seed_locataire(db_test, 'loc_q')
        _insert_flux(db_test, 'loc_q_m1', 'loc_q', mois, 70000, archive=1)
        rows = get_graphique_revenus()
        ligne = next(r for r in rows if r['mois_facturation'] == mois)
        assert ligne['appele'] == 120000
        assert ligne['encaisse'] == 0

    def test_t16_historique_bien_brut_et_sans_archives(self, db_test):
        """Documentation retirée de la version publique."""
        from db.operations import get_historique_bien
        _seed_locataire(db_test, 'loc_r')
        _chaine_impayee_2_mois(db_test, 'loc_r')
        _insert_flux(db_test, 'loc_r_m3', 'loc_r', '2026-03', 100000,
                     report=200000, archive=1)
        rows = get_historique_bien('bien_loc_r')
        assert len(rows) == 1
        assert rows[0]['total_appele'] == 200000
        assert rows[0]['nb_flux'] == 2
