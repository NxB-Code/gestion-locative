"""Documentation retirée de la version publique."""
import sqlite3

def _seed_socle(db_path, quote_part=1.0, date_entree='2024-01-01'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC_G', 'SCI Réguls', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES ('BIEN_G', 'SOC_G', '1 rue des Réguls', 40.0, 0)""")
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail,
                charges_bail, quote_part_charges)
           VALUES ('LOC_G', 'Locataire Régul', 'BIEN_G', ?, 'Actif',
                   90000, 10000, ?)""", (date_entree, quote_part))
    conn.commit()
    conn.close()

def _seed_flux(db_path, idtx, mois, charges, archive=0, loyer=90000):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, statut_paiement, type_document, archive)
           VALUES (?, ?, 'LOC_G', ?, ?, ?, 0, 'En attente', 'Quittance', ?)""",
        (idtx, mois, loyer, charges, loyer + charges, archive))
    conn.commit()
    conn.close()

class TestChargesAppeleesArchive:
    def test_g1_mois_annule_exclu_des_provisions(self, db_test):
        """Documentation retirée de la version publique."""
        from db.loyers import calcul_charges_appelees, detail_charges_appelees
        _seed_socle(db_test)
        for m in range(1, 12):
            _seed_flux(db_test, f'G1_{m:02d}', f'2026-{m:02d}', 10000)
        _seed_flux(db_test, 'G1_ANNULE', '2026-12', 10000, archive=1)
        assert calcul_charges_appelees('LOC_G', 2026) == 110000
        assert len(detail_charges_appelees('LOC_G', 2026)) == 11

class TestWorkflowGuide:
    def test_g2_charges_reelles_saisies_en_euros_stockees_en_centimes(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        for m in range(1, 13):
            _seed_flux(db_test, f'G2_{m:02d}', f'2026-{m:02d}', 10000)
        resp = app_test.post(
            '/regularisation/guide',
            data={'annee': '2026', 'id_locataire': 'LOC_G',
                  'ca_LOC_G': '120000', 'cr_LOC_G': '1350.50',
                  'statut_LOC_G': 'A régulariser'},
            follow_redirects=True)
        assert resp.status_code == 200
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        reg = conn.execute(
            "SELECT * FROM regularisations_charges WHERE id_locataire='LOC_G'"
        ).fetchone()
        conn.close()
        assert reg['charges_appelees'] == 120000
        assert reg['charges_reelles'] == 135050
        assert reg['ecart'] == 15050

    def test_g3_sauvegarde_groupee_preserve_les_colonnes_de_rapprochement(
            self, db_test):
        """Documentation retirée de la version publique."""
        from db.loyers import sauvegarder_regularisations_groupees
        _seed_socle(db_test)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO regularisations_charges
                   (id_reg, annee, id_locataire, charges_appelees,
                    charges_reelles, ecart, statut, total_decompte_syndic,
                    delai_legal_respecte, statut_rapprochement,
                    chemin_decompte_syndic, archive)
               VALUES ('REG-2026-LOC_G', 2026, 'LOC_G', 120000, 135050,
                       15050, 'A régulariser', 135050, 0, 'rapproche_total',
                       'decomptes/syndic_2026.pdf', 0)""")
        conn.commit()
        conn.close()
        sauvegarder_regularisations_groupees(2026, [{
            'id_locataire': 'LOC_G', 'charges_appelees': 120000,
            'charges_reelles': 140000, 'id_reg': 'REG-2026-LOC_G',
            'statut': 'Régularisé', 'notes': 'Repassage guide',
        }])
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        reg = conn.execute(
            "SELECT * FROM regularisations_charges WHERE id_reg='REG-2026-LOC_G'"
        ).fetchone()
        conn.close()
        assert reg['charges_reelles'] == 140000
        assert reg['total_decompte_syndic'] == 135050
        assert reg['statut_rapprochement'] == 'ecart_a_verifier'
        assert reg['chemin_decompte_syndic'] == 'decomptes/syndic_2026.pdf'

    def test_g3b_montant_identique_preserve_le_statut_rapprochement(
            self, db_test):
        """Documentation retirée de la version publique."""
        from db.loyers import sauvegarder_regularisations_groupees
        _seed_socle(db_test)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO regularisations_charges
                   (id_reg, annee, id_locataire, charges_appelees,
                    charges_reelles, ecart, statut, total_decompte_syndic,
                    delai_legal_respecte, statut_rapprochement,
                    chemin_decompte_syndic, archive)
               VALUES ('REG-2026-LOC_G', 2026, 'LOC_G', 120000, 135050,
                       15050, 'A régulariser', 135050, 0, 'rapproche_total',
                       'decomptes/syndic_2026.pdf', 0)""")
        conn.commit()
        conn.close()
        sauvegarder_regularisations_groupees(2026, [{
            'id_locataire': 'LOC_G', 'charges_appelees': 120000,
            'charges_reelles': 135050, 'id_reg': 'REG-2026-LOC_G',
            'statut': 'Régularisé', 'notes': 'Repassage guide, rien ne change',
        }])
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        reg = conn.execute(
            "SELECT * FROM regularisations_charges WHERE id_reg='REG-2026-LOC_G'"
        ).fetchone()
        conn.close()
        assert reg['charges_reelles'] == 135050
        assert reg['statut_rapprochement'] == 'rapproche_total'

    def test_b1i_id_reg_dun_autre_locataire_refuse(self, db_test):
        """Documentation retirée de la version publique."""
        from db.loyers import sauvegarder_regularisations_groupees
        _seed_socle(db_test)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO locataires
                   (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, statut_locataire, loyer_hc_bail)
               VALUES ('LOC_G_AUTRE', 'Autre Locataire', 'BIEN_G',
                       '2024-01-01', 'Actif', 90000)""")
        conn.execute(
            """INSERT INTO regularisations_charges
                   (id_reg, annee, id_locataire, charges_appelees,
                    charges_reelles, ecart, statut)
               VALUES ('REG-2026-LOC_G', 2026, 'LOC_G_AUTRE', 120000, 135050,
                       15050, 'A régulariser')""")
        conn.commit()
        conn.close()
        crees, maj, traitees = sauvegarder_regularisations_groupees(2026, [{
            'id_locataire': 'LOC_G', 'charges_appelees': 120000,
            'charges_reelles': 999999, 'id_reg': 'REG-2026-LOC_G',
            'statut': 'Régularisé', 'notes': 'Collision de clé',
        }])
        assert crees == 0
        assert maj == 0
        assert len(traitees) == 1
        assert traitees[0]['cree'] is False
        assert 'refus' in traitees[0]
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        reg = conn.execute(
            "SELECT * FROM regularisations_charges WHERE id_reg='REG-2026-LOC_G'"
        ).fetchone()
        conn.close()

        assert reg['id_locataire'] == 'LOC_G_AUTRE'
        assert reg['charges_reelles'] == 135050

class TestPreviewQuotePartProrata:
    def test_g4_estime_auto_applique_quote_part_et_prorata(self, db_test):
        """Documentation retirée de la version publique."""
        from db.loyers import get_preview_regularisations, calculer_prorata_temporis
        _seed_socle(db_test, quote_part=0.5, date_entree='2026-07-01')
        for m in range(7, 13):
            _seed_flux(db_test, f'G4_{m:02d}', f'2026-{m:02d}', 10000)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO depenses
                   (id_depense, date_depense, categorie, libelle, montant,
                    id_societe, id_bien, recuperable, archive)
               VALUES ('DEP_G4', '2026-08-01', 'Charges de copropriété', 'Eau froide', 200000,
                       'SOC_G', 'BIEN_G', 1, 0)""")
        conn.commit()
        conn.close()
        preview = get_preview_regularisations(2026)
        ligne = next(p for p in preview if p['id_locataire'] == 'LOC_G')
        prorata = calculer_prorata_temporis('LOC_G', 2026)
        attendu = int(round(200000 * 0.5 * prorata))
        assert ligne['charges_reelles'] == attendu
        assert 0 < ligne['charges_reelles'] < 200000

class TestNoticeCoherente:
    def test_g5_detail_incoherent_replie_sur_montant_global(self, db_test):
        """Documentation retirée de la version publique."""
        from db.loyers import get_regularisation
        _seed_socle(db_test)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO depenses
                   (id_depense, date_depense, categorie, libelle, montant,
                    id_societe, id_bien, recuperable, archive)
               VALUES ('DEP_G5', '2026-05-01', 'Charges de copropriété', 'Eau froide', 120000,
                       'SOC_G', 'BIEN_G', 1, 0)""")
        conn.execute(
            """INSERT INTO regularisations_charges
                   (id_reg, annee, id_locataire, charges_appelees,
                    charges_reelles, ecart, statut)
               VALUES ('REG-2026-LOC_G', 2026, 'LOC_G', 120000, 135050,
                       15050, 'A régulariser')""")
        conn.commit()
        conn.close()
        reg = get_regularisation('REG-2026-LOC_G')
        assert reg['detail_postes'] == []

    def test_g6_detail_coherent_reste_joint(self, db_test):
        """Documentation retirée de la version publique."""
        from db.loyers import get_regularisation, calculer_charges_reelles
        _seed_socle(db_test)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO depenses
                   (id_depense, date_depense, categorie, libelle, montant,
                    id_societe, id_bien, recuperable, archive)
               VALUES ('DEP_G6', '2026-05-01', 'Charges de copropriété', 'Eau froide', 120000,
                       'SOC_G', 'BIEN_G', 1, 0)""")
        conn.commit()
        conn.close()
        total_live = calculer_charges_reelles('LOC_G', 2026)['total']
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO regularisations_charges
                   (id_reg, annee, id_locataire, charges_appelees,
                    charges_reelles, ecart, statut)
               VALUES ('REG-2026-LOC_G', 2026, 'LOC_G', 0, ?, ?, 'A régulariser')""",
            (total_live, total_live))
        conn.commit()
        conn.close()
        reg = get_regularisation('REG-2026-LOC_G')
        assert reg['detail_postes'] != []
        assert sum(d['montant'] for d in reg['detail_postes']) == \
            reg['charges_reelles']

class TestListesArchive:
    def test_g7_regul_archivee_invisible_des_listes_et_du_guide(self, db_test):
        """Documentation retirée de la version publique."""
        from db.loyers import get_regularisations, get_preview_regularisations
        _seed_socle(db_test)
        _seed_flux(db_test, 'G7_01', '2026-01', 10000)
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO regularisations_charges
                   (id_reg, annee, id_locataire, charges_appelees,
                    charges_reelles, ecart, statut, archive)
               VALUES ('REG-2026-LOC_G', 2026, 'LOC_G', 120000, 1350, -118650,
                       'A régulariser', 1)""")
        conn.commit()
        conn.close()
        assert all(r['id_reg'] != 'REG-2026-LOC_G'
                   for r in get_regularisations(2026))
        ligne = next(p for p in get_preview_regularisations(2026)
                     if p['id_locataire'] == 'LOC_G')
        assert ligne['deja_saisie'] is False

class TestRapprochementAppelsPropres:
    def test_g8_montant_candidat_chaine_independant(self, db_test):
        """Documentation retirée de la version publique."""
        from services.rapprochement_engine import _extraire_montant_centimes
        flux_chaine = {'loyer_hc_appele': 50000, 'charges_appelees': 10000,
                       'total_appele': 120000, 'taux_tva_pdm': None, 'tva_appelee': 0}
        assert _extraire_montant_centimes(flux_chaine, 'flux_financier') == 60000
        flux_legacy = {'loyer_hc_appele': None, 'charges_appelees': None, 'total_appele': 110000}
        assert _extraire_montant_centimes(flux_legacy, 'flux_financier') == 110000
