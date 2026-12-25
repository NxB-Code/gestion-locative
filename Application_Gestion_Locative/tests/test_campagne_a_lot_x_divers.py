"""Documentation retirée de la version publique."""
import sqlite3

def _seed_bien(db_path, id_bien, dpe='', archive=0):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC_X', 'SCI Divers', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive,
                dpe_classe)
           VALUES (?, 'SOC_X', ?, 40.0, ?, ?)""",
        (id_bien, f'1 rue {id_bien}', archive, dpe))
    conn.commit()
    conn.close()

def _seed_locataire(db_path, id_loc, id_bien, statut='Actif'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2024-01-01', ?, 60000)""",
        (id_loc, f'Locataire {id_loc}', id_bien, statut))
    conn.commit()
    conn.close()

class TestScoreSante:
    def test_x1_flux_impaye_archive_ne_penalise_pas(self, db_test):
        """Documentation retirée de la version publique."""
        from database import calculer_score_sante
        _seed_bien(db_test, 'BIEN_X1')
        _seed_locataire(db_test, 'LOC_X1', 'BIEN_X1')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, total_appele, total_encaisse_reel,
                    statut_paiement, archive)
               VALUES ('X1_JAN', '2026-01', 'LOC_X1', 60000, 60000, 0,
                       'Impayé', 1)""")
        conn.commit()
        conn.close()
        sante = calculer_score_sante()
        impayes = next((a for a in sante['anomalies']
                        if a['type'] == 'Impayés > 1 mois'), None)
        assert impayes is None or impayes['count'] == 0

    def test_x2_penalite_dpe_f_g_loues_dedupliquee(self, db_test):
        """Documentation retirée de la version publique."""
        from database import calculer_score_sante
        _seed_bien(db_test, 'BIEN_XF', dpe='F')
        _seed_bien(db_test, 'BIEN_XE', dpe='E')
        _seed_bien(db_test, 'BIEN_XD', dpe='D')
        _seed_bien(db_test, 'BIEN_XG', dpe='G', archive=1)
        _seed_locataire(db_test, 'LOC_XF1', 'BIEN_XF')
        _seed_locataire(db_test, 'LOC_XF2', 'BIEN_XF')
        _seed_locataire(db_test, 'LOC_XE', 'BIEN_XE')
        sante = calculer_score_sante()
        dpe = next((a for a in sante['anomalies']
                    if a['type'] == 'DPE classe F ou G sur bien loué'), None)
        assert dpe is not None
        assert dpe['count'] == 1

class TestPreviewEmailQuittance:
    def test_x3_preview_affiche_le_meme_total_que_l_email_envoye(
            self, db_test, app_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import re
        import smtplib
        from email import message_from_string
        from database import set_parametre
        set_parametre('smtp_host', 'smtp.example.test')
        set_parametre('smtp_user', 'bailleur@example.test')
        set_parametre('envoi_courriels_actif', '1')
        envoyes = []

        class FauxSMTP:
            def __init__(self, *a, **k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *e):
                return False

            def starttls(self):
                pass

            def login(self, *a):
                pass

            def sendmail(self, expediteur, destinataires, message):
                corps = message_from_string(message).get_payload(0).get_payload(decode=True).decode('utf-8')
                envoyes.append(corps.replace('\xa0', ' ').replace('\u202f', ' '))
        monkeypatch.setattr(smtplib, 'SMTP', FauxSMTP)
        _seed_bien(db_test, 'BIEN_X3')
        _seed_locataire(db_test, 'LOC_X3', 'BIEN_X3')
        conn = sqlite3.connect(db_test)
        conn.execute(
            "UPDATE locataires SET email_contact='x3@example.test', consentement_email=1 "
            "WHERE id_locataire='LOC_X3'")
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, report_mois_precedent,
                    statut_paiement, type_document, archive)
               VALUES ('X3_JUIN', '2026-06', 'LOC_X3', 60000, 10000, 75000,
                       70000, 5000, 'Soldé', 'Quittance', 0)""")
        conn.commit()
        conn.close()
        resp = app_test.get('/quittances/X3_JUIN/envoyer')
        html = resp.data.decode('utf-8').replace('\xa0', ' ').replace('\u202f', ' ')
        total_apercu = re.search(r'Total    : ([\d ,]+ €)', html)
        assert total_apercu and total_apercu.group(1) == '700,00 €'
        assert '700.00' not in html and '750,00' not in html and '750.00' not in html

        assert app_test.post('/quittances/X3_JUIN/envoyer').status_code == 302
        assert len(envoyes) == 1
        total_courriel = re.search(r'Total TTC : ([\d ,]+ €)', envoyes[0])
        assert total_courriel and total_courriel.group(1) == total_apercu.group(1)

class TestLoyersNonEncaissesFranchise:
    def test_b3_mois_franchise_explicite_non_double_compte(self, db_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_alertes import loyers_non_encaisses
        _seed_bien(db_test, 'BIEN_B3')
        _seed_locataire(db_test, 'LOC_B3', 'BIEN_B3')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, report_mois_precedent,
                    statut_paiement, type_document, archive)
               VALUES ('B3_JAN', '2026-01', 'LOC_B3', 100000, 20000, 120000,
                       0, 0, 'Impayé', 'Quittance', 0)""")
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, report_mois_precedent,
                    statut_paiement, type_document, archive)
               VALUES ('B3_FEV', '2026-02', 'LOC_B3', 0, 0, 120000,
                       0, 120000, 'Impayé', 'Quittance', 0)""")
        conn.commit()
        conn.close()
        lignes = loyers_non_encaisses(id_societe='SOC_X', annee=2026,
                                      limite_jours=30)
        total = sum(l['montant_attendu_centimes'] for l in lignes)
        assert total == 120000
        assert len(lignes) == 1
        assert lignes[0]['mois_facturation'] == '2026-01'
