"""Documentation retirée de la version publique."""
import sqlite3

from db.loyers import (
    ajouter_paiement_detail,
    base_solde_non_ecretee,
    recalculer_solde_report,
)

def _seed_locataire(db_path, id_loc, loyer=100000, charges=0,
                    solde_ouverture=0, nom='Locataire R-03 rework'):
    id_bien = f'bien_{id_loc}'
    id_societe = f'soc_{id_loc}'
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI R-03 Rework', 0)", (id_societe,))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, '1 rue Rework', 40.0, 0)""",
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

def _insert_flux(db_path, id_transaction, id_loc, mois, loyer, charges,
                 report=0, encaisse=0, archive=0):
    """Documentation retirée de la version publique."""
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

def _flux(db_path, id_transaction):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction=?",
                       (id_transaction,)).fetchone()
    conn.close()
    return dict(row) if row else None

def _solde_report(db_path, id_loc):
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT solde_report FROM locataires WHERE id_locataire=?",
                       (id_loc,)).fetchone()
    conn.close()
    return row[0]

class TestBaseNonEcretee:
    def test_dict_et_row_donnent_le_meme_resultat(self, db_test):
        _seed_locataire(db_test, 'loc_base', loyer=100000)
        _insert_flux(db_test, 'FLX-BASE', 'loc_base', '2026-01',
                     loyer=100000, charges=0, report=-150000)
        row = _flux(db_test, 'FLX-BASE')
        assert base_solde_non_ecretee(row) == -50000

        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        raw = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction=?",
                           ('FLX-BASE',)).fetchone()
        conn.close()
        assert base_solde_non_ecretee(raw) == -50000

    def test_champs_absents_tombent_a_zero(self):
        assert base_solde_non_ecretee({}) == 0
        assert base_solde_non_ecretee({'loyer_hc_appele': 70000, 'taux_tva_pdm': None, 'tva_appelee': 0}) == 70000

class TestAjouterPaiementDetailPreserveResidu:
    def test_paiement_sur_flux_a_residu_ne_detruit_pas_le_credit(self, app_test, db_test):
        """Documentation retirée de la version publique."""

        _seed_locataire(db_test, 'loc_bloq', loyer=100000, solde_ouverture=-150000)
        _insert_flux(db_test, 'FLX-BLOQ', 'loc_bloq', '2026-03',
                     loyer=100000, charges=0, report=-150000, encaisse=0)
        avant = _flux(db_test, 'FLX-BLOQ')
        assert avant['total_appele'] == 0
        assert avant['solde_comptable'] == -50000

        ajouter_paiement_detail('FLX-BLOQ', '2026-03-10', 30000,
                                'Virement', 'REF', '', autoriser_trop_percu=True)

        apres = _flux(db_test, 'FLX-BLOQ')
        assert apres['total_encaisse_reel'] == 30000
        assert apres['solde_comptable'] == -80000
        assert apres['statut_paiement'] == 'Trop-perçu'

class TestSoldeReportChaineIndependant:
    def test_deux_flux_impayes_non_chaines_somment_la_dette(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_sr', loyer=100000, solde_ouverture=0)
        _insert_flux(db_test, 'FLX-SR-01', 'loc_sr', '2026-01',
                     loyer=100000, charges=0, report=0, encaisse=0)
        _insert_flux(db_test, 'FLX-SR-02', 'loc_sr', '2026-02',
                     loyer=100000, charges=0, report=0, encaisse=0)
        recalculer_solde_report('loc_sr')
        solde_report = _solde_report(db_test, 'loc_sr')
        assert solde_report == 200000

        assert solde_report != _flux(db_test, 'FLX-SR-02')['solde_comptable']

    def test_solde_ouverture_compte_une_seule_fois(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_sr2', loyer=100000, solde_ouverture=-50000)
        _insert_flux(db_test, 'FLX-SR2-01', 'loc_sr2', '2026-01',
                     loyer=100000, charges=0, report=-50000, encaisse=0)
        recalculer_solde_report('loc_sr2')

        assert _solde_report(db_test, 'loc_sr2') == 50000

class TestRoutesFluxPreserventResidu:
    def test_flux_ajouter_ouverture_crediteur_superieur_premier_mois(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_add', loyer=70000, charges=6000,
                        solde_ouverture=-150000)
        resp = app_test.post('/flux/ajouter', data={
            'id_transaction': 'FLX-ADD-1', 'mois_facturation': '2026-01',
            'id_locataire': 'loc_add',
            'loyer_hc_appele': '700', 'charges_appelees': '60',
            'total_encaisse_reel': '0', 'date_encaissement': '',
            'type_document': 'Quittance', 'notes_paiement': '',
        }, follow_redirects=True)
        assert resp.status_code == 200
        flux = _flux(db_test, 'FLX-ADD-1')
        assert flux is not None
        assert flux['total_appele'] == 0
        assert flux['report_mois_precedent'] == -150000
        assert flux['solde_comptable'] == -74000

    def test_flux_modifier_preserve_le_report(self, app_test, db_test):
        """Documentation retirée de la version publique."""

        _seed_locataire(db_test, 'loc_mod', loyer=100000, solde_ouverture=-150000)
        _insert_flux(db_test, 'FLX-MOD-1', 'loc_mod', '2026-02',
                     loyer=100000, charges=0, report=-150000, encaisse=0)
        resp = app_test.post('/flux/FLX-MOD-1/modifier', data={
            'mois_facturation': '2026-02', 'id_locataire': 'loc_mod',
            'loyer_hc_appele': '1000', 'charges_appelees': '0',
            'total_encaisse_reel': '0', 'date_encaissement': '',
            'type_document': 'Quittance', 'notes_paiement': 'edite',
        }, follow_redirects=True)
        assert resp.status_code == 200
        flux = _flux(db_test, 'FLX-MOD-1')
        assert flux['total_appele'] == 0
        assert flux['solde_comptable'] == -50000

    def test_flux_marquer_paye_conserve_le_credit_reporte(self, app_test, db_test):
        """Documentation retirée de la version publique."""

        _seed_locataire(db_test, 'loc_mp', loyer=100000, solde_ouverture=-150000)
        _insert_flux(db_test, 'FLX-MP-1', 'loc_mp', '2026-04',
                     loyer=100000, charges=0, report=-150000, encaisse=0)
        avant = _flux(db_test, 'FLX-MP-1')
        resp = app_test.post('/flux/FLX-MP-1/marquer_paye', data={},
                             follow_redirects=True)
        assert resp.status_code == 200
        flux = _flux(db_test, 'FLX-MP-1')
        assert flux['total_encaisse_reel'] == 0
        assert flux['solde_comptable'] == -50000

        assert flux == avant
        assert 'déjà couvert par les paiements imputés' in resp.get_data(as_text=True)

class TestReworkRevue2:
    def test_flux_modifier_changement_locataire_prend_le_report_de_la_chaine_du_nouveau(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_src', loyer=100000, solde_ouverture=-150000)
        _seed_locataire(db_test, 'loc_dst', loyer=100000)
        _insert_flux(db_test, 'FLX-DST-JAN', 'loc_dst', '2026-01', loyer=100000, charges=0, report=0, encaisse=0)
        _insert_flux(db_test, 'FLX-MOVE', 'loc_src', '2026-02',
                     loyer=100000, charges=0, report=-150000, encaisse=0)
        resp = app_test.post('/flux/FLX-MOVE/modifier', data={
            'mois_facturation': '2026-02', 'id_locataire': 'loc_dst',
            'loyer_hc_appele': '1000', 'charges_appelees': '0',
            'total_encaisse_reel': '0', 'date_encaissement': '',
            'type_document': 'Quittance', 'notes_paiement': '',
        }, follow_redirects=True)
        assert resp.status_code == 200
        flux = _flux(db_test, 'FLX-MOVE')
        assert flux['id_locataire'] == 'loc_dst'
        assert flux['report_mois_precedent'] == 100000
        assert flux['total_appele'] == 200000
        assert flux['solde_comptable'] == 200000
        assert _solde_report(db_test, 'loc_src') == -150000
        assert _solde_report(db_test, 'loc_dst') == 200000

    def test_flux_modifier_meme_position_conserve_le_report(self, app_test, db_test):
        """Documentation retirée de la version publique."""

        _seed_locataire(db_test, 'loc_same', loyer=100000, solde_ouverture=-150000)
        _insert_flux(db_test, 'FLX-SAME', 'loc_same', '2026-02',
                     loyer=100000, charges=0, report=-150000, encaisse=0)
        resp = app_test.post('/flux/FLX-SAME/modifier', data={
            'mois_facturation': '2026-02', 'id_locataire': 'loc_same',
            'loyer_hc_appele': '1000', 'charges_appelees': '0',
            'total_encaisse_reel': '0', 'date_encaissement': '',
            'type_document': 'Quittance', 'notes_paiement': 'x',
        }, follow_redirects=True)
        assert resp.status_code == 200
        flux = _flux(db_test, 'FLX-SAME')
        assert flux['report_mois_precedent'] == -150000
        assert flux['solde_comptable'] == -50000

    def test_flux_archiver_recalcule_solde_report(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_locataire(db_test, 'loc_arch', loyer=100000)
        _insert_flux(db_test, 'FLX-ARCH', 'loc_arch', '2026-03',
                     loyer=100000, charges=0, report=0, encaisse=0)
        conn = sqlite3.connect(db_test)
        conn.execute("UPDATE locataires SET solde_report=70000 WHERE id_locataire='loc_arch'")
        conn.commit()
        conn.close()
        resp = app_test.post('/flux/FLX-ARCH/supprimer', data={}, follow_redirects=True)
        assert resp.status_code == 200

        assert _solde_report(db_test, 'loc_arch') == 0
