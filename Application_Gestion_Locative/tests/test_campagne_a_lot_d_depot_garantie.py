"""Documentation retirée de la version publique."""
import sqlite3

def _seed_socle(db_path, loyer_hc=80000):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC_D', 'SCI Dépôt', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES ('BIEN_D', 'SOC_D', '1 rue du Dépôt', 40.0, 0)""")
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail,
                depot_garantie)
           VALUES ('LOC_D', 'Locataire Dépôt', 'BIEN_D', '2024-01-01',
                   'Sorti', ?, 100000)""", (loyer_hc,))
    conn.commit()
    conn.close()

def _seed_restitution(db_path, id_rest, date_restitution, montant_restitue,
                      statut='Restitué', deductions=0, motif='',
                      retenue_degradations=0, retenue_loyers=0,
                      date_remise_cles='2026-01-10', presence_deg=0,
                      montant_dg=100000):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO restitutions_dg
               (id_restitution, id_locataire, date_restitution,
                depot_initial, montant_restitue, montant_dg, deductions,
                motif_deductions, statut, date_remise_cles,
                presence_degradations, retenue_degradations, retenue_loyers)
           VALUES (?, 'LOC_D', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (id_rest, date_restitution, montant_dg, montant_restitue,
         montant_dg, deductions, motif, statut, date_remise_cles,
         presence_deg, retenue_degradations, retenue_loyers))
    conn.commit()
    conn.close()

class TestPenaliteBornee:
    def test_d1_restitution_dans_les_delais_zero_penalite(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_restitution(db_test, 'DG_D1', '2026-02-05', 100000)
        resp = app_test.get('/dg/LOC_D/lettre')
        html = resp.data.decode('utf-8')

        assert '80,00' not in html
        assert 'pénalité' not in html.lower() or '0,00' in html or \
            'pénalité de retard' not in html.lower()

    def test_d2_restitution_tardive_penalite_figee_a_la_date_effective(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_restitution(db_test, 'DG_D2', '2026-04-10', 100000)
        resp = app_test.get('/dg/LOC_D/lettre')
        html = resp.data.decode('utf-8')
        assert '160,00' in html
        assert '400,00' not in html

class TestGardeSurRetenue:
    def test_d3_deductions_superieures_au_depot_bloquees(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        resp = app_test.post(
            '/dg/LOC_D',
            data={'montant_dg': '1000.00', 'deductions': '1500.00',
                  'motif_deductions': 'Sur-retenue',
                  'date_remise_cles': '2026-01-10',
                  'date_restitution': '2026-02-01',
                  'statut': 'En cours'},
            follow_redirects=True)
        html = resp.data.decode('utf-8')
        assert 'dépassent le' in html
        conn = sqlite3.connect(db_test)
        n = conn.execute(
            "SELECT COUNT(*) FROM restitutions_dg WHERE id_locataire='LOC_D'"
        ).fetchone()[0]
        conn.close()
        assert n == 0

class TestDerniereRestitution:
    def test_d4_correction_du_meme_jour_fait_foi(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_restitution(db_test, 'DG_D4_A', '2026-07-16', 100000)
        _seed_restitution(db_test, 'DG_D4_B', '2026-07-16', 70000,
                          deductions=30000, motif='Correction')
        resp = app_test.get('/dg/LOC_D/apercu')
        html = resp.data.decode('utf-8')
        assert '700,00' in html
        assert 'Correction' in html

class TestDocumentsRestitution:
    def test_d5_retenues_du_flux_sortie_visibles_sur_l_apercu(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_restitution(db_test, 'DG_D5', '2026-02-05', 70000,
                          retenue_degradations=30000)
        resp = app_test.get('/dg/LOC_D/apercu')
        html = resp.data.decode('utf-8')
        assert 'Retenue — dégradations' in html
        assert '300,00' in html

    def test_d6_lettre_deductions_sous_leur_propre_libelle(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_restitution(db_test, 'DG_D6', '2026-02-05', 70000,
                          deductions=30000,
                          motif='Remplacement porte (devis)')
        resp = app_test.get('/dg/LOC_D/lettre')
        html = resp.data.decode('utf-8')
        assert '— Retenues sur dépôt' in html
        assert 'Détail des retenues : Remplacement porte (devis)' in html
        assert '— Loyers et charges dus' not in html

    def test_d7_apercu_sans_restitution_bandeau_projection(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        resp = app_test.get('/dg/LOC_D/apercu')
        html = resp.data.decode('utf-8')
        assert 'AUCUNE restitution enregistrée' in html

    def test_d8_qr_encode_des_euros(self, db_test, app_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import pdf_service
        _seed_socle(db_test)
        _seed_restitution(db_test, 'DG_D8', '2026-02-05', 70000,
                          deductions=30000)
        captures = {}

        def faux_qr(donnees, secret, base_url):
            captures['donnees'] = donnees
            return ''

        monkeypatch.setattr(pdf_service, 'generer_qr_authenticite', faux_qr)
        resp = app_test.get('/dg/LOC_D/pdf')
        assert resp.status_code == 200
        assert captures['donnees']['montant_restitue'] == 700.0
