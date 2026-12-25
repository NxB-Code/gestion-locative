"""Documentation retirée de la version publique."""
import sqlite3

from db.loyers import (
    ajouter_paiement_detail,
    generer_flux_mensuels,
    get_flux_locataire_mois,
    get_quittance_annuelle,
    get_quittance_trimestrielle,
)
from routes.locatif.avis import _calculer_montants_avis

def _seed_locataire(db_path, id_loc, loyer=100000, charges=0,
                    solde_ouverture=0, nom='Locataire sémantique'):
    id_bien = f'bien_{id_loc}'
    id_societe = f'soc_{id_loc}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Sémantique', 0)", (id_societe,))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, '1 rue de la Sémantique', 40.0, 0)""",
        (id_bien, id_societe))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail,
                charges_bail, solde_ouverture)
           VALUES (?, ?, ?, '2024-01-01', 'Actif', ?, ?, ?)""",
        (id_loc, nom, id_bien, loyer, charges, solde_ouverture))
    conn.commit()
    conn.close()
    return id_bien

def _insert_flux(db_path, id_transaction, id_loc, mois, loyer, charges=0,
                 report=0, encaisse=0, archive=0):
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
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'En attente', 'Quittance', 0, ?)""",
        (id_transaction, mois, id_loc, loyer, charges, total_appele,
         encaisse, solde, report, archive))
    conn.commit()
    conn.close()

def _solde_report(db_path, id_loc):
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT solde_report FROM locataires WHERE id_locataire=?",
                       (id_loc,)).fetchone()
    conn.close()
    return row[0]

def _locataire_dict(db_path, id_loc):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM locataires WHERE id_locataire=?",
                       (id_loc,)).fetchone()
    conn.close()
    return dict(row)

class TestGenerationRecalculeSoldeReport:
    def test_impaye_chronique_solde_report_egal_somme_des_appeles(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_impaye', loyer=100000)
        generer_flux_mensuels('2026-01')
        assert _solde_report(db_test, 'loc_impaye') == 100000
        generer_flux_mensuels('2026-02')

        assert _solde_report(db_test, 'loc_impaye') == 200000

    def test_generation_avec_ouverture_compte_une_seule_fois(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_ouv', loyer=70000, solde_ouverture=50000)
        generer_flux_mensuels('2026-01')

        assert _solde_report(db_test, 'loc_ouv') == 120000
        flux = get_flux_locataire_mois('loc_ouv', '2026-01')
        assert flux['report_mois_precedent'] == 50000
        assert flux['total_appele'] == 120000

    def test_cloture_et_ecran_flux_voient_la_dette(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_clot', loyer=80000)
        generer_flux_mensuels('2026-03')
        loc = _locataire_dict(db_test, 'loc_clot')
        assert loc['solde_report'] == 80000

class TestAvisLitLeFluxDuMois:
    def test_avis_mois_genere_paiement_partiel_facture_le_restant_du(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_avis', loyer=100000)
        generer_flux_mensuels('2026-01')
        generer_flux_mensuels('2026-02')
        flux_fev = get_flux_locataire_mois('loc_avis', '2026-02')
        statut = ajouter_paiement_detail(flux_fev['id_transaction'],
                                         '2026-02-05', 50000, mode='Virement')
        assert statut
        assert _solde_report(db_test, 'loc_avis') == 150000

        loc = _locataire_dict(db_test, 'loc_avis')
        montants = _calculer_montants_avis(loc, '2026-02')
        assert montants['loyer'] == 100000
        assert montants['report'] == 100000
        assert montants['encaisse'] == 50000
        assert montants['total'] == 150000

    def test_avis_mois_non_genere_replie_sur_loyer_plus_solde_report(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_avis2', loyer=100000)
        generer_flux_mensuels('2026-01')
        loc = _locataire_dict(db_test, 'loc_avis2')
        montants = _calculer_montants_avis(loc, '2026-02')
        assert montants['report'] == 100000
        assert montants['encaisse'] == 0
        assert montants['total'] == 200000

    def test_avis_sans_mois_comportement_inchange(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_avis3', loyer=100000)
        generer_flux_mensuels('2026-01')
        loc = _locataire_dict(db_test, 'loc_avis3')
        montants = _calculer_montants_avis(loc)
        assert montants['total'] == 200000

    def test_avis_flux_crediteur_ne_facture_pas_negatif(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_avis4', loyer=100000,
                        solde_ouverture=-150000)
        _insert_flux(db_test, 'FLX-CRED', 'loc_avis4', '2026-01',
                     loyer=100000, report=-150000)
        loc = _locataire_dict(db_test, 'loc_avis4')
        montants = _calculer_montants_avis(loc, '2026-01')
        assert montants['report'] == -150000
        assert montants['report_type'] == 'credit'
        assert montants['total'] == 0

    def test_avis_ignore_le_flux_archive(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_avis5', loyer=100000)
        _insert_flux(db_test, 'FLX-ARCH', 'loc_avis5', '2026-01',
                     loyer=999999, archive=1)
        assert get_flux_locataire_mois('loc_avis5', '2026-01') is None
        loc = _locataire_dict(db_test, 'loc_avis5')
        montants = _calculer_montants_avis(loc, '2026-01')
        assert montants['loyer'] == 100000

class TestQuittanceSoldeChaineIndependant:
    def _seed_report_traversant(self, db_path, id_loc):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_path, id_loc, loyer=70000)
        _insert_flux(db_path, f'FLX-{id_loc}-01', id_loc, '2026-01',
                     loyer=70000, encaisse=150000)
        _insert_flux(db_path, f'FLX-{id_loc}-02', id_loc, '2026-02',
                     loyer=70000, report=-80000)
        _insert_flux(db_path, f'FLX-{id_loc}-03', id_loc, '2026-03',
                     loyer=60000, report=-10000, encaisse=50000)

    def test_trimestrielle_report_traversant_solde_reel(self, db_test):
        """Documentation retirée de la version publique."""
        self._seed_report_traversant(db_test, 'loc_quit')
        loc, data = get_quittance_trimestrielle('loc_quit', '2026', 1)
        assert loc is not None
        assert data['total']['nb_mois'] == 3
        assert data['total']['encaisse'] == 200000

        assert data['total']['document_paiement']['solde_compte'] == 0

        assert data['lignes'][-1].solde_apres == 0

    def test_trimestrielle_report_entrant_rattache_la_dette_anterieure(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_quit2', loyer=70000)
        _insert_flux(db_test, 'FLX-QT2-03', 'loc_quit2', '2026-03',
                     loyer=70000)
        _insert_flux(db_test, 'FLX-QT2-04', 'loc_quit2', '2026-04',
                     loyer=70000, report=70000, encaisse=70000)
        loc, data = get_quittance_trimestrielle('loc_quit2', '2026', 2)

        doc = data['total']['document_paiement']
        assert doc['solde_compte'] == 70000
        assert (doc['paye'], doc['encaisse_rattache'], doc['reste_loyer']) == (0, 70000, 70000)
        assert doc['code'] == 'aucun'
        assert data['lignes'][-1].solde_apres == 70000

    def test_trimestrielle_exclut_les_flux_archives(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_quit3', loyer=70000)
        _insert_flux(db_test, 'FLX-QT3-01', 'loc_quit3', '2026-01',
                     loyer=70000, encaisse=70000)
        _insert_flux(db_test, 'FLX-QT3-02', 'loc_quit3', '2026-02',
                     loyer=999999, archive=1)
        loc, data = get_quittance_trimestrielle('loc_quit3', '2026', 1)
        assert data['total']['nb_mois'] == 1
        assert data['total']['loyer_hc'] == 70000
        assert data['total']['document_paiement']['solde_compte'] == 0

    def test_annuelle_report_traversant_solde_reel(self, db_test):
        """Documentation retirée de la version publique."""
        self._seed_report_traversant(db_test, 'loc_quit4')
        loc, data = get_quittance_annuelle('loc_quit4', 2026)
        assert data is not None

        assert data['total']['document_paiement']['solde_compte'] == 0

    def test_periode_sans_report_comportement_identique(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_quit5', loyer=70000)
        _insert_flux(db_test, 'FLX-QT5-01', 'loc_quit5', '2026-01',
                     loyer=70000, encaisse=70000)
        _insert_flux(db_test, 'FLX-QT5-02', 'loc_quit5', '2026-02',
                     loyer=70000, encaisse=30000)
        loc, data = get_quittance_trimestrielle('loc_quit5', '2026', 1)
        assert data['total']['document_paiement']['solde_compte'] == 40000

class TestRobustesseChainePerimee:
    def test_avis_flux_manuel_affiche_l_arriere_anterieur(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_rev1', loyer=100000)
        generer_flux_mensuels('2026-01')
        _insert_flux(db_test, 'FLX-MANU-02', 'loc_rev1', '2026-02',
                     loyer=100000)
        loc = _locataire_dict(db_test, 'loc_rev1')
        montants = _calculer_montants_avis(loc, '2026-02')
        assert montants['report'] == 100000
        assert montants['total'] == 200000

    def test_avis_apres_paiement_par_edition_sans_propagation(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_rev2', loyer=100000)
        generer_flux_mensuels('2026-01')
        generer_flux_mensuels('2026-02')
        conn = sqlite3.connect(db_test)
        conn.execute(
            "UPDATE flux_financiers SET total_encaisse_reel=100000, "
            "solde_comptable=0, statut_paiement='Soldé' "
            "WHERE id_locataire='loc_rev2' AND mois_facturation='2026-01'")
        conn.commit()
        conn.close()
        loc = _locataire_dict(db_test, 'loc_rev2')
        montants = _calculer_montants_avis(loc, '2026-02')

        assert montants['report'] == 0
        assert montants['total'] == 100000

    def test_avis_mois_passe_n_inclut_pas_les_mois_posterieurs(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_rev3', loyer=100000)
        generer_flux_mensuels('2026-01')
        generer_flux_mensuels('2026-02')
        generer_flux_mensuels('2026-03')
        loc = _locataire_dict(db_test, 'loc_rev3')
        montants = _calculer_montants_avis(loc, '2026-02')
        assert montants['report'] == 100000
        assert montants['total'] == 200000

    def test_avis_mois_non_canonique_equivaut_au_canonique(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_rev4', loyer=100000)
        generer_flux_mensuels('2026-01')
        loc = _locataire_dict(db_test, 'loc_rev4')
        canonique = _calculer_montants_avis(loc, '2026-01')
        non_canonique = _calculer_montants_avis(loc, '2026-1')
        assert non_canonique['total'] == canonique['total'] == 100000

    def test_relance_montant_total_sans_double_compte(self, db_test):
        """Documentation retirée de la version publique."""
        from db.gestion import get_montant_du_et_detail
        _seed_locataire(db_test, 'loc_rev5', loyer=100000)
        generer_flux_mensuels('2026-01')
        generer_flux_mensuels('2026-02')
        detail = get_montant_du_et_detail('loc_rev5')
        assert len(detail['flux_impayes']) == 2
        assert detail['montant_total_centimes'] == 200000

    def test_relance_sans_flux_impaye_ne_reclame_rien(self, db_test):
        """Documentation retirée de la version publique."""
        from db.gestion import get_montant_du_et_detail
        _seed_locataire(db_test, 'loc_rev6', loyer=100000)
        detail = get_montant_du_et_detail('loc_rev6')
        assert detail['flux_impayes'] == []
        assert detail['montant_total_centimes'] == 0

    def test_backfill_one_shot_rattrape_les_soldes_perimes(self, db_test):
        """Documentation retirée de la version publique."""
        import database
        _seed_locataire(db_test, 'loc_rev7', loyer=100000)
        _insert_flux(db_test, 'FLX-BF-01', 'loc_rev7', '2026-01', loyer=100000)
        conn = sqlite3.connect(db_test)

        conn.execute("UPDATE locataires SET solde_report=0, "
                     "statut_locataire='Sorti' WHERE id_locataire='loc_rev7'")
        conn.execute("DELETE FROM parametres "
                     "WHERE cle='solde_report_backfill_semantique_fait'")
        conn.commit()
        conn.close()
        database.init_db()
        assert _solde_report(db_test, 'loc_rev7') == 100000

        conn = sqlite3.connect(db_test)
        conn.execute("UPDATE locataires SET solde_report=42 "
                     "WHERE id_locataire='loc_rev7'")
        conn.commit()
        conn.close()
        database.init_db()
        assert _solde_report(db_test, 'loc_rev7') == 42
