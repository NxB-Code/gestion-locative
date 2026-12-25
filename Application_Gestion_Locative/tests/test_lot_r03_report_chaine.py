"""Documentation retirée de la version publique."""
import sqlite3

from db.loyers import (
    ajouter_paiement_detail,
    determiner_statut_paiement,
    generer_flux_mensuels,
    recaler_chaine_locataire,
)

def _seed_locataire(db_path, id_loc, loyer=100000, charges=0,
                     id_bien=None, id_societe=None, nom='Locataire R-03'):
    """Documentation retirée de la version publique."""
    id_bien = id_bien or f'bien_{id_loc}'
    id_societe = id_societe or f'soc_{id_loc}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI R-03 Test', 0)", (id_societe,))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, '1 rue R-03', 40.0, 0)""",
        (id_bien, id_societe))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail, charges_bail)
           VALUES (?, ?, ?, '2024-01-01', 'Actif', ?, ?)""",
        (id_loc, nom, id_bien, loyer, charges))
    conn.commit()
    conn.close()
    return id_bien, id_societe

def _flux_row(db_path, id_transaction):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM flux_financiers WHERE id_transaction=?",
        (id_transaction,)).fetchone()
    conn.close()
    return dict(row) if row else None

def _get_solde_report(db_path, id_locataire):
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT solde_report FROM locataires WHERE id_locataire=?",
        (id_locataire,)).fetchone()
    conn.close()
    return row[0]

class TestGenerationEnMasseCoherenteAvecSaisieUnitaire:
    """Documentation retirée de la version publique."""

    def test_chaine_complete_janvier_a_mai_sans_flux_preexistant(self, app_test, db_test):
        id_loc = 'loc_masse_r03'
        _seed_locataire(db_test, id_loc, loyer=100000)

        nb_crees, _, _ = generer_flux_mensuels('2026-01')
        assert nb_crees == 1
        jan = _flux_row(db_test, f'Q-2026-01-{id_loc}')
        assert jan['total_appele'] == 100000
        assert jan['solde_comptable'] == 100000

        ajouter_paiement_detail(jan['id_transaction'], '2026-01-15', 350000,
                                 'Virement', 'REF-MASSE', '',
                                 autoriser_trop_percu=True)
        jan = _flux_row(db_test, jan['id_transaction'])
        assert jan['total_encaisse_reel'] == 350000
        assert jan['solde_comptable'] == -250000
        assert jan['statut_paiement'] == 'Trop-perçu'

        assert _flux_row(db_test, f'Q-2026-02-{id_loc}') is None

        for mois in ('2026-02', '2026-03'):
            nb_crees, _, _ = generer_flux_mensuels(mois)
            assert nb_crees == 1

        fev = _flux_row(db_test, f'Q-2026-02-{id_loc}')
        assert fev['total_appele'] == 0
        assert fev['solde_comptable'] == -150000
        assert fev['report_mois_precedent'] == -250000

        mars = _flux_row(db_test, f'Q-2026-03-{id_loc}')
        assert mars['total_appele'] == 0
        assert mars['solde_comptable'] == -50000
        assert mars['report_mois_precedent'] == -150000

        nb_crees, _, _ = generer_flux_mensuels('2026-04')
        assert nb_crees == 1
        avril = _flux_row(db_test, f'Q-2026-04-{id_loc}')

        assert avril['total_appele'] == 50000
        assert avril['solde_comptable'] == 50000
        assert avril['report_mois_precedent'] == -50000

        assert 100000 + 100000 + 100000 + 50000 == 350000

        ajouter_paiement_detail(avril['id_transaction'], '2026-04-05', 50000,
                                 'Virement', '', '')
        avril = _flux_row(db_test, avril['id_transaction'])
        assert avril['solde_comptable'] == 0
        assert avril['statut_paiement'] == 'Soldé'

        nb_crees, _, _ = generer_flux_mensuels('2026-05')
        assert nb_crees == 1
        mai = _flux_row(db_test, f'Q-2026-05-{id_loc}')
        assert mai['total_appele'] == 100000
        assert mai['solde_comptable'] == 100000
        assert mai['report_mois_precedent'] == 0

class TestSoldeReportLitteralRevue2500_1500:
    """Documentation retirée de la version publique."""

    def test_solde_report_egale_le_credit_reel_pas_la_somme_des_flux(
            self, app_test, db_test):
        id_loc = 'loc_litteral_r03'
        _seed_locataire(db_test, id_loc, loyer=100000)

        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement, rapproche)
               VALUES ('FLX-LIT-01', '2026-01', ?, 100000, 0, 100000, 0,
                       'En attente', 0)""", (id_loc,))
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement, rapproche)
               VALUES ('FLX-LIT-02', '2026-02', ?, 100000, 0, 100000, 0,
                       'En attente', 0)""", (id_loc,))
        conn.commit()
        conn.close()

        ajouter_paiement_detail('FLX-LIT-01', '2026-01-10', 350000,
                                 'Virement', '', '', autoriser_trop_percu=True)

        jan = _flux_row(db_test, 'FLX-LIT-01')
        fev = _flux_row(db_test, 'FLX-LIT-02')
        assert jan['solde_comptable'] == -250000
        assert fev['solde_comptable'] == -150000

        solde_report = _get_solde_report(db_test, id_loc)
        assert solde_report == -150000
        assert solde_report != jan['solde_comptable']
        assert solde_report != jan['solde_comptable'] + fev['solde_comptable']

class TestSymetrieImpayeDoubleCompteCorrige:
    """Documentation retirée de la version publique."""

    def test_impaye_cascade_toujours_correctement_et_solde_report_juste(
            self, app_test, db_test):
        id_loc = 'loc_impaye_r03'
        _seed_locataire(db_test, id_loc, loyer=100000)

        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, solde_comptable, statut_paiement, rapproche)
               VALUES ('FLX-IMP-01', '2026-01', ?, 100000, 0, 100000, 0, 100000,
                       'Impayé', 0)""", (id_loc,))
        conn.commit()
        conn.close()

        nb_crees, _, _ = generer_flux_mensuels('2026-02')
        assert nb_crees == 1
        fev = _flux_row(db_test, f'Q-2026-02-{id_loc}')
        assert fev['total_appele'] == 200000
        assert fev['solde_comptable'] == 200000
        assert fev['report_mois_precedent'] == 100000

        ajouter_paiement_detail(fev['id_transaction'], '2026-02-10', 50000,
                                 'Virement', '', '')
        fev = _flux_row(db_test, fev['id_transaction'])
        assert fev['solde_comptable'] == 150000
        assert fev['statut_paiement'] == 'Partiel'

        jan = _flux_row(db_test, 'FLX-IMP-01')
        assert jan['solde_comptable'] == 100000

        solde_report = _get_solde_report(db_test, id_loc)
        assert solde_report == 150000
        assert solde_report != jan['solde_comptable'] + fev['solde_comptable']

class TestIdempotencePropagation:
    """Documentation retirée de la version publique."""

    def test_rejouer_trois_fois_ne_double_pas(self, app_test, db_test):
        id_loc = 'loc_idemp_r03'
        _seed_locataire(db_test, id_loc, loyer=100000)

        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement, rapproche)
               VALUES ('FLX-IDEMP-01', '2026-01', ?, 100000, 0, 100000, 0,
                       'En attente', 0)""", (id_loc,))
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement, rapproche)
               VALUES ('FLX-IDEMP-02', '2026-02', ?, 100000, 0, 100000, 0,
                       'En attente', 0)""", (id_loc,))
        conn.commit()
        conn.close()

        ajouter_paiement_detail('FLX-IDEMP-01', '2026-01-10', 350000,
                                 'Virement', '', '', autoriser_trop_percu=True)
        fev_apres_1 = _flux_row(db_test, 'FLX-IDEMP-02')
        assert fev_apres_1['solde_comptable'] == -150000
        assert fev_apres_1['total_appele'] == 0
        assert fev_apres_1['report_mois_precedent'] == -250000

        for _ in range(3):
            conn = sqlite3.connect(db_test)
            conn.row_factory = sqlite3.Row
            try:
                assert recaler_chaine_locataire(id_loc, conn, cause='rejeu') == 0
                conn.commit()
            finally:
                conn.close()
            fev_rejeu = _flux_row(db_test, 'FLX-IDEMP-02')
            assert fev_rejeu['solde_comptable'] == -150000
            assert fev_rejeu['total_appele'] == 0
            assert fev_rejeu['report_mois_precedent'] == -250000

class TestDeterminerStatutPaiementReordonnancement:
    """Documentation retirée de la version publique."""

    def test_appele_negatif_encaisse_nul_est_trop_percu(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(-150000, 0) == 'Trop-perçu'
        assert determiner_statut_paiement(-3, 0) == 'Trop-perçu'

    def test_appele_negatif_minimal_reste_trop_percu(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(-1, 0) == 'Trop-perçu'
        assert determiner_statut_paiement(-2, 0) == 'Trop-perçu'

    def test_cas_historiques_inchanges(self):
        """Documentation retirée de la version publique."""
        assert determiner_statut_paiement(52520, 52520) == 'Soldé'
        assert determiner_statut_paiement(52520, 0) == 'Impayé'
        assert determiner_statut_paiement(52520, 50000) == 'Partiel'
        assert determiner_statut_paiement(52520, 90000) == 'Trop-perçu'
        assert determiner_statut_paiement(0, 0) == 'Soldé'
