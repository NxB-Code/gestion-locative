#!/usr/bin/env python3
"""Documentation retirée de la version publique."""
import sys, os, sqlite3, unittest, tempfile, shutil

def _create_test_db(path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE locataires (
        id_locataire TEXT PRIMARY KEY,
        identite_complete TEXT DEFAULT '',
        statut_locataire TEXT DEFAULT 'Actif',
        id_bien_affecte TEXT DEFAULT '',
        quote_part_charges REAL DEFAULT 1.0,
        loyer_hc_bail INTEGER DEFAULT 0,
        loyer_hc_indexe INTEGER DEFAULT 0,
        charges_bail INTEGER DEFAULT 0,
        charges_actuelles INTEGER DEFAULT 0,
        depot_garantie REAL DEFAULT 0,
        date_entree_bail TEXT DEFAULT '',
        date_expiration_bail TEXT DEFAULT '',
        date_sortie_effective TEXT DEFAULT '',
        type_charges TEXT DEFAULT 'Provision',
        solde_report INTEGER DEFAULT 0
    )""")
    conn.execute("""CREATE TABLE depenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_depense TEXT,
        id_bien TEXT,
        id_societe TEXT,
        categorie TEXT,
        montant INTEGER DEFAULT 0,
        date_depense TEXT,
        recuperable INTEGER DEFAULT 0,
        archive INTEGER DEFAULT 0,
        part_teom INTEGER DEFAULT NULL
    )""")
    conn.execute("""CREATE TABLE flux_financiers (
        id_transaction TEXT PRIMARY KEY,
        mois_facturation TEXT,
        id_locataire TEXT,
        loyer_hc_appele INTEGER DEFAULT 0,
        charges_appelees INTEGER DEFAULT 0,
        total_appele INTEGER DEFAULT 0,
        total_encaisse_reel INTEGER DEFAULT 0,
        date_encaissement TEXT DEFAULT '',
        solde_comptable INTEGER DEFAULT 0,
        statut_paiement TEXT DEFAULT 'En attente',
        type_document TEXT DEFAULT 'Quittance',
        numero_quittance TEXT DEFAULT '',
        notes_paiement TEXT DEFAULT '',
        rapproche INTEGER DEFAULT 0,
        report_mois_precedent INTEGER DEFAULT 0,
        archive INTEGER DEFAULT 0
    )""")
    conn.execute("""CREATE TABLE biens (
        id_bien TEXT PRIMARY KEY,
        id_societe TEXT DEFAULT '',
        adresse_complete TEXT DEFAULT '',
        statut_bien TEXT DEFAULT 'Loué'
    )""")
    conn.commit()
    return conn

class TestR7RecuperableFlag(unittest.TestCase):
    """Documentation retirée de la version publique."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, 'test.db')
        self.conn = _create_test_db(self.db_path)

        self.conn.execute("INSERT INTO locataires VALUES ('L1','Test','Actif','B1',1.0,50000,50000,10000,10000,100000,'2025-01-01','2026-12-31','','Provision',0)")
        self.conn.execute("INSERT INTO biens (id_bien, adresse_complete, statut_bien) VALUES ('B1','1 rue test','Loué')")

        for m in range(1, 13):
            self.conn.execute(f"INSERT INTO flux_financiers VALUES ('Q-2025-{m:02d}-L1','2025-{m:02d}','L1',50000,10000,60000,0,'',0,'En attente','Quittance','','',0,0,0)")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.tmpdir)

    def _calc(self, annee=2025):
        """Documentation retirée de la version publique."""
        from db.loyers import lire_charges_recuperables, composer_charges_reelles
        lecture = lire_charges_recuperables(self.conn, ['B1'], annee)['B1']
        return composer_charges_reelles(lecture, 1.0, 1.0, None, None, annee)['total']

    def test_depense_recuperable_1_incluse(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Eau',30000,'2025-06-15',1,0)")
        self.conn.commit()
        self.assertEqual(self._calc(), 30000)

    def test_depense_recuperable_0_exclue(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Eau',30000,'2025-06-15',0,0)")
        self.conn.commit()
        self.assertEqual(self._calc(), 0)

    def test_depense_recuperable_null_exclue(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Eau',30000,'2025-06-15',NULL,0)")
        self.conn.commit()
        self.assertEqual(self._calc(), 0)

    def test_mix_recuperable_et_non(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Eau',20000,'2025-03-01',1,0)")
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Eau',15000,'2025-04-01',0,0)")
        self.conn.commit()
        self.assertEqual(self._calc(), 20000)

    def test_depense_archivee_exclue(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Eau',30000,'2025-06-15',1,1)")
        self.conn.commit()
        self.assertEqual(self._calc(), 0)

    def test_toute_categorie_recuperable_est_incluse(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Travaux / Entretien',50000,'2025-06-15',1,0)")
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Charges de copropriété',20000,'2025-06-15',1,0)")
        self.conn.commit()
        self.assertEqual(self._calc(), 70000)

    def test_categorie_de_la_liste_fermee_est_reconnue_par_le_calcul(self):
        """Documentation retirée de la version publique."""
        from db.operations import CATEGORIES_DEPENSES
        for i, cat in enumerate(CATEGORIES_DEPENSES):
            self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1',?,100,'2025-06-15',1,0)", (cat,))
        self.conn.commit()

        from db.depenses_teom import est_rangee_en_227
        attendu = [c for c in CATEGORIES_DEPENSES if not est_rangee_en_227(c)]
        self.assertEqual(self._calc(), 100 * len(attendu))
        self.assertLess(len(attendu), len(CATEGORIES_DEPENSES))

    def test_montant_zero(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Eau',0,'2025-06-15',1,0)")
        self.conn.commit()
        self.assertEqual(self._calc(), 0)

    def test_montant_eleve(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Chauffage collectif',1500000,'2025-06-15',1,0)")
        self.conn.commit()
        self.assertEqual(self._calc(), 1500000)

    def test_ecart_positif(self):
        """Documentation retirée de la version publique."""

        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Eau',150000,'2025-06-15',1,0)")
        self.conn.commit()
        total_reelles = self._calc()
        charges_appelees = 10000 * 12
        ecart = total_reelles - charges_appelees
        self.assertEqual(ecart, 30000)

    def test_ecart_negatif(self):
        """Documentation retirée de la version publique."""
        self.conn.execute("INSERT INTO depenses (id_bien, categorie, montant, date_depense, recuperable, archive) VALUES ('B1','Eau',50000,'2025-06-15',1,0)")
        self.conn.commit()
        total_reelles = self._calc()
        charges_appelees = 10000 * 12
        ecart = total_reelles - charges_appelees
        self.assertEqual(ecart, -70000)

class TestR11BailExpireFlux(unittest.TestCase):
    """Documentation retirée de la version publique."""
    CTX = {'regime': 'Vide', 'type_lot': 'Appartement', 'zone_tendue': False, 'forme_juridique': '', 'id_societe': ''}
    JOUR = __import__('datetime').date(2026, 1, 15)

    def _exclu(self, mois, **loc):
        from db.gestion import analyser_fin_bail
        fin = analyser_fin_bail(loc, ctx=self.CTX, aujourd_hui=self.JOUR, avec_points=False)['fin'][:7]
        return bool(fin) and mois > fin

    def test_bail_expire_sans_reconduction_avant_mois(self):
        """Documentation retirée de la version publique."""
        self.assertTrue(self._exclu('2026-01', date_expiration_bail='2025-12-31', renouvellement_tacite=0))

    def test_bail_expire_reconduit_de_plein_droit_n_est_pas_exclu(self):
        """Documentation retirée de la version publique."""
        self.assertFalse(self._exclu('2026-01', date_expiration_bail='2025-12-31', renouvellement_tacite=1))

    def test_bail_expire_avec_conge_du_locataire_s_arrete_a_la_fin_du_preavis(self):
        """Documentation retirée de la version publique."""
        loc = dict(date_expiration_bail='2025-12-31', renouvellement_tacite=1, date_conge_locataire='2025-10-15')
        self.assertFalse(self._exclu('2026-01', **loc))
        self.assertTrue(self._exclu('2026-02', **loc))

    def test_bail_expire_avec_conge_du_bailleur_s_arrete_au_terme(self):
        self.assertTrue(self._exclu('2026-01', date_expiration_bail='2025-12-31', renouvellement_tacite=1,
                                    date_conge_bailleur='2025-06-30'))

    def test_bail_expire_d_un_locataire_sorti_s_arrete_a_l_echeance_sans_depart_enregistre(self):
        self.assertTrue(self._exclu('2026-01', date_expiration_bail='2025-12-31', renouvellement_tacite=1,
                                    statut_locataire='Sorti'))

    def test_bail_non_expire(self):
        """Documentation retirée de la version publique."""
        self.assertFalse(self._exclu('2026-01', date_expiration_bail='2026-06-30', renouvellement_tacite=0))

    def test_bail_sans_date_expiration(self):
        """Documentation retirée de la version publique."""
        self.assertFalse(self._exclu('2026-01', date_expiration_bail='', renouvellement_tacite=0))

    def test_bail_expire_meme_mois(self):
        """Documentation retirée de la version publique."""
        self.assertFalse(self._exclu('2026-01', date_expiration_bail='2026-01-31', renouvellement_tacite=0))

    def test_compteur_bail_expire(self):
        """Documentation retirée de la version publique."""
        locataires = [
            dict(date_expiration_bail='2025-12-31', renouvellement_tacite=0),
            dict(date_expiration_bail='2026-06-30', renouvellement_tacite=0),
            dict(date_expiration_bail='', renouvellement_tacite=0),
            dict(date_expiration_bail='2025-10-31', renouvellement_tacite=0),
            dict(date_expiration_bail='2025-10-31', renouvellement_tacite=1),
        ]
        self.assertEqual(sum(1 for l in locataires if self._exclu('2026-01', **l)), 2)

class TestQuotePartProrata(unittest.TestCase):
    """Documentation retirée de la version publique."""

    def test_quote_part_50pct(self):
        """Documentation retirée de la version publique."""
        montant = 100000
        qp = 0.5
        prorata = 1.0
        result = int(round(montant * qp * prorata))
        self.assertEqual(result, 50000)

    def test_prorata_6mois(self):
        """Documentation retirée de la version publique."""
        montant = 100000
        qp = 1.0
        prorata = 6 / 12
        result = int(round(montant * qp * prorata))
        self.assertEqual(result, 50000)

    def test_arrondi_centimes(self):
        """Documentation retirée de la version publique."""
        montant = 100000
        qp = 1.0
        prorata = 1 / 3
        result = int(round(montant * qp * prorata))
        self.assertEqual(result, 33333)

    def test_quote_part_et_prorata_combines(self):
        """Documentation retirée de la version publique."""
        montant = 200000
        result = int(round(montant * 0.3 * 0.5))
        self.assertEqual(result, 30000)

if __name__ == '__main__':
    print("=" * 70)
    print("  TESTS UNITAIRES P2_03 — Régularisation charges + Sortie")
    print("=" * 70)

    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(sys.modules[__name__])

    class _Reporter(unittest.TextTestResult):
        def addSuccess(self, test):
            super().addSuccess(test)
            print(f"  PASS  {test}")
        def addFailure(self, test, err):
            super().addFailure(test, err)
            print(f"  FAIL  {test}")
            print(f"         {err[1]}")
        def addError(self, test, err):
            super().addError(test, err)
            print(f"  ERROR {test}")
            print(f"         {err[1]}")

    runner = unittest.TextTestRunner(resultclass=_Reporter, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    fail = len(result.failures) + len(result.errors)
    print("=" * 70)
    if fail:
        print(f"  RÉSULTAT : {total - fail} PASS / {fail} FAIL sur {total} tests")
        print(f"  ❌ {fail} TEST(S) EN ÉCHEC")
    else:
        print(f"  RÉSULTAT : {total} PASS / 0 FAIL sur {total} tests")
        print(f"  ✅ TOUS LES TESTS PASSENT")
    print("=" * 70)
    sys.exit(0 if not fail else 1)
