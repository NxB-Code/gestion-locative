"""Documentation retirée de la version publique."""
import sqlite3

def _seed_socle(db_path, id_loc='LOC_C', statut='Actif', archive_loc=0):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC_C', 'SCI Clôture', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2,
                gestion_deleguee, archive)
           VALUES ('BIEN_C', 'SOC_C', '1 rue de la Clôture', 40.0, 0, 0)""")
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail,
                charges_bail, solde_ouverture, archive)
           VALUES (?, ?, 'BIEN_C', '2024-01-01', ?, 60000, 10000, 0, ?)""",
        (id_loc, f'Locataire {id_loc}', statut, archive_loc))
    conn.commit()
    conn.close()

def _seed_flux(db_path, idtx, id_loc, mois, loyer, charges, report,
               encaisse, statut='En attente'):

    date_enc = f'{mois}-05' if encaisse > 0 else ''
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, solde_comptable, report_mois_precedent,
                statut_paiement, type_document, archive, date_encaissement)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Quittance', 0, ?)""",
        (idtx, mois, id_loc, loyer, charges,
         max(0, loyer + charges + report), encaisse,
         loyer + charges + report - encaisse, report, statut, date_enc))
    conn.commit()
    conn.close()

def _cloture(mois):
    from services.cloture_mensuelle_directe import (
        construire_cloture_mensuelle_locatif_direct)
    return construire_cloture_mensuelle_locatif_direct(mois)

class TestSoldeChaineIndependant:
    def test_c1_credit_roulant_visible_au_lieu_de_zero_ecrete(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_flux(db_test, 'C1_MAI', 'LOC_C', '2026-05',
                   60000, 10000, 0, 150000, statut='Trop-perçu')
        _seed_flux(db_test, 'C1_JUIN', 'LOC_C', '2026-06',
                   60000, 10000, -80000, 0)
        vue = _cloture('2026-06')
        ligne = next(l for l in vue['lignes'] if l['id_locataire'] == 'LOC_C')

        assert ligne['solde'] == -10000
        assert ligne['total_appele'] == 70000
        assert any('Trop-percu' in a for a in ligne['alertes'])

    def test_c2_chaine_perimee_sans_effet(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_flux(db_test, 'C2_MAI', 'LOC_C', '2026-05',
                   60000, 0, 0, 60000, statut='Soldé')

        _seed_flux(db_test, 'C2_JUIN', 'LOC_C', '2026-06',
                   60000, 0, 60000, 60000, statut='Soldé')
        vue = _cloture('2026-06')
        ligne = next(l for l in vue['lignes'] if l['id_locataire'] == 'LOC_C')
        assert ligne['solde'] == 0
        assert ligne['statut_cloture'] == 'pret'

    def test_c3_cartes_resume_appels_propres(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test, id_loc='LOC_C1')
        _seed_socle(db_test, id_loc='LOC_C2')

        _seed_flux(db_test, 'C3_L1_MAI', 'LOC_C1', '2026-05',
                   100000, 20000, 0, 0, statut='Impayé')
        _seed_flux(db_test, 'C3_L1_JUIN', 'LOC_C1', '2026-06',
                   100000, 20000, 120000, 60000, statut='Partiel')

        _seed_flux(db_test, 'C3_L2_MAI', 'LOC_C2', '2026-05',
                   100000, 20000, 0, 250000, statut='Trop-perçu')
        _seed_flux(db_test, 'C3_L2_JUIN', 'LOC_C2', '2026-06',
                   100000, 20000, -130000, 0)
        vue = _cloture('2026-06')

        assert vue['resume']['total_appele'] == 240000

        assert vue['resume']['solde'] == 170000

class TestPerimetreMoisPasse:
    def test_c4_locataire_parti_present_dans_la_cloture_du_mois(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test, id_loc='LOC_PARTI', statut='Sorti')
        _seed_socle(db_test, id_loc='LOC_ACTIF')
        _seed_flux(db_test, 'C4_P_MAI', 'LOC_PARTI', '2026-05',
                   80000, 0, 0, 80000, statut='Soldé')
        _seed_flux(db_test, 'C4_A_MAI', 'LOC_ACTIF', '2026-05',
                   60000, 0, 0, 60000, statut='Soldé')
        vue = _cloture('2026-05')
        ids = {l['id_locataire'] for l in vue['lignes']}
        assert 'LOC_PARTI' in ids
        assert vue['resume']['total_appele'] == 140000
        assert vue['resume']['total_encaisse'] == 140000
