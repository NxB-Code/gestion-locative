"""Documentation retirée de la version publique."""
import smtplib
import sqlite3

def _seed_socle(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC_R', 'SCI Relances', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES ('BIEN_R', 'SOC_R', '1 rue des Relances', 40.0, 0)""")
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail,
                charges_bail, solde_ouverture, email_contact)
           VALUES ('LOC_R', 'Locataire Relance', 'BIEN_R', '2024-01-01',
                   'Actif', 90000, 10000, 0, 'locataire@example.test')""")
    conn.commit()
    conn.close()

def _chaine_impayee(db_path, id_loc='LOC_R'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    for idtx, mois, report in [('R_M1', '2026-05', 0),
                               ('R_M2', '2026-06', 100000)]:
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, report_mois_precedent,
                    statut_paiement, type_document, archive)
               VALUES (?, ?, ?, 90000, 10000, ?, 0, ?, 'Impayé',
                       'Quittance', 0)""",
            (idtx, mois, id_loc, 100000 + report, report))
    conn.commit()
    conn.close()

class TestOuvertureContentieux:
    def test_r1_creance_chaine_independante_et_journal_lisible(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        from helpers import montant_fr
        _seed_socle(db_test)
        _chaine_impayee(db_test)
        resp = app_test.post('/contentieux/LOC_R/ouvrir',
                             follow_redirects=True)
        assert resp.status_code == 200
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        c = conn.execute(
            "SELECT * FROM contentieux WHERE id_locataire='LOC_R'").fetchone()
        action = conn.execute(
            "SELECT description FROM actions_contentieux "
            "WHERE id_contentieux = ? AND type_action = 'Ouverture du dossier'",
            (c['id_contentieux'],)).fetchone()
        conn.close()
        assert c['montant_initial'] == 200000
        assert c['montant_actuel'] == 200000
        assert montant_fr(200000) in action['description']

    def test_r2_recouvrement_saisi_en_euros_convertit_en_centimes(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        from database import ouvrir_contentieux
        _seed_socle(db_test)
        _chaine_impayee(db_test)
        id_c = ouvrir_contentieux('LOC_R', 85000)
        resp = app_test.post(
            '/contentieux/LOC_R/action',
            data={'type_action': 'Paiement partiel',
                  'description': 'Virement reçu',
                  'montant_recouvre': '300'},
            follow_redirects=True)
        assert resp.status_code == 200
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        c = conn.execute(
            "SELECT montant_actuel FROM contentieux WHERE id_contentieux=?",
            (id_c,)).fetchone()
        conn.close()
        assert c['montant_actuel'] == 55000

    def test_c1_montant_recouvre_virgule_francaise_toleree(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        from database import ouvrir_contentieux
        _seed_socle(db_test)
        _chaine_impayee(db_test)
        id_c = ouvrir_contentieux('LOC_R', 85000)
        resp = app_test.post(
            '/contentieux/LOC_R/action',
            data={'type_action': 'Paiement partiel',
                  'description': 'Virement reçu',
                  'montant_recouvre': '300,50'},
            follow_redirects=True)
        assert resp.status_code == 200
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        c = conn.execute(
            "SELECT montant_actuel FROM contentieux WHERE id_contentieux=?",
            (id_c,)).fetchone()
        conn.close()
        assert c['montant_actuel'] == 85000 - 30050

class _FauxSMTP:
    """Documentation retirée de la version publique."""
    dernier = {}

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self):
        pass

    def starttls(self):
        pass

    def login(self, *args):
        pass

    def sendmail(self, exp, dest, contenu):
        _FauxSMTP.dernier = {'de': exp, 'a': dest, 'contenu': contenu}

class TestEmailRelance:
    def test_r3_email_porte_le_montant_et_les_mois(
            self, db_test, app_test, monkeypatch):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _chaine_impayee(db_test)
        conn = sqlite3.connect(db_test)
        for cle, val in [('smtp_host', 'smtp.example.test'),
                         ('smtp_user', 'bailleur@example.test'),
                         ('smtp_from', 'bailleur@example.test'),
                         ('envoi_courriels_actif', '1')]:
            conn.execute(
                "INSERT OR REPLACE INTO parametres (cle, valeur) VALUES (?, ?)",
                (cle, val))
        conn.commit()
        conn.close()
        monkeypatch.setattr(smtplib, 'SMTP', _FauxSMTP)

        resp = app_test.post('/relances/LOC_R/email', follow_redirects=True)
        assert resp.status_code == 200

        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        com = conn.execute(
            "SELECT objet, contenu FROM communications "
            "WHERE id_locataire='LOC_R' "
            "AND type_communication='Relance email'").fetchone()
        conn.close()
        assert com is not None, 'Aucune communication enregistrée (envoi échoué ?)'

        assert 'Montant dû : 2\xa0000,00 €' in com['contenu'] and '2000.00' not in com['contenu']
        assert 'Montant dû :  €' not in com['contenu']
        assert '2026-05' in com['objet'] or '2026-05' in com['contenu']

class TestQrRelance:
    def test_r4_qr_encode_des_euros(self, db_test, app_test, monkeypatch):
        """Documentation retirée de la version publique."""

        import pdf_service
        _seed_socle(db_test)
        _chaine_impayee(db_test)
        captures = {}

        def faux_qr(donnees, secret, base_url):
            captures['donnees'] = donnees
            return ''

        monkeypatch.setattr(pdf_service, 'generer_qr_authenticite', faux_qr)
        resp = app_test.get('/relances/LOC_R/pdf')
        assert resp.status_code == 200
        assert captures['donnees']['montant_total'] == 2000.0
