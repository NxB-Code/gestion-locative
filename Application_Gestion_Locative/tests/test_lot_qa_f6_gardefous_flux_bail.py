"""Documentation retirée de la version publique."""
import uuid
import sqlite3
from datetime import date, timedelta

import pytest

from tests._aides_app_test import semer_dpe_valide
from db.loyers import generer_flux_mensuels

def _date_future_iso(jours=45):
    """Documentation retirée de la version publique."""
    return (date.today() + timedelta(days=jours)).isoformat()

def _seed_societe_bien_locataire(db_path, *, id_societe, id_bien, id_loc,
                                  regime_fiscal='', regime_fiscal_2026='',
                                  regime_location_bien='Vide',
                                  statut_locataire='Actif',
                                  loyer=70000, charges=0,
                                  nom_societe='SCI QA-F6 GardeFous'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes "
        "(id_societe, nom_societe, regime_fiscal, regime_fiscal_2026, archive) "
        "VALUES (?, ?, ?, ?, 0)",
        (id_societe, nom_societe, regime_fiscal, regime_fiscal_2026),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2,
                regime_location, archive)
           VALUES (?, ?, '10 rue QA-F6 GardeFous, 75000 Paris', 40.0, ?, 0)""",
        (id_bien, id_societe, regime_location_bien),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail, charges_bail)
           VALUES (?, 'Locataire QA-F6 GardeFous', ?, '2024-01-01', ?, ?, ?)""",
        (id_loc, id_bien, statut_locataire, loyer, charges),
    )
    conn.commit()
    conn.close()

    semer_dpe_valide(db_path, id_bien)

def _seed_flux(db_path, *, id_transaction, id_loc, mois, total_appele,
               total_encaisse_reel=0, statut='En attente'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, statut_paiement, rapproche)
           VALUES (?, ?, ?, ?, 0, ?, ?, ?, 0)""",
        (id_transaction, mois, id_loc, total_appele, total_appele,
         total_encaisse_reel, statut),
    )
    conn.commit()
    conn.close()

def _flux_row(db_path, id_transaction):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM flux_financiers WHERE id_transaction=?",
        (id_transaction,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None

def _paiements_details(db_path, id_transaction):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM flux_paiements_details WHERE id_transaction=?",
        (id_transaction,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def _bail_row(db_path, id_bail):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM baux WHERE id_bail=?", (id_bail,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None

class TestWarn3TropPercuAcceptePartout:

    def test_paiement_trop_percu_accepte_et_enregistre(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w3a', id_bien='bien_w3a', id_loc='loc_w3a')
        _seed_flux(db_test, id_transaction='FLX-W3A', id_loc='loc_w3a',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.post('/flux/FLX-W3A/paiement', data={'soumission_paiement': uuid.uuid4().hex, 
            'montant': '900.00',
            'date_paiement': '2026-06-15',
            'mode_paiement': 'Virement',
            'reference_paiement': 'REF-W3A',
            'notes': '',
        }, follow_redirects=True)

        page = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert 'Trop-per' in page
        assert '200.00' in page

        row = _flux_row(db_test, 'FLX-W3A')
        assert row['total_encaisse_reel'] == 90000
        assert row['statut_paiement'] == 'Trop-perçu'
        details = _paiements_details(db_test, 'FLX-W3A')
        assert len(details) == 1
        assert details[0]['montant_paye'] == 90000

    def test_modifier_trop_percu_deja_accepte_comportement_inchange(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w3b', id_bien='bien_w3b', id_loc='loc_w3b')
        _seed_flux(db_test, id_transaction='FLX-W3B', id_loc='loc_w3b',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.post('/flux/FLX-W3B/modifier', data={
            'mois_facturation': '2026-06',
            'id_locataire': 'loc_w3b',
            'loyer_hc_appele': '700.00',
            'charges_appelees': '0.00',
            'total_encaisse_reel': '900.00',
            'date_encaissement': '2026-06-15',
            'type_document': 'Quittance',
            'notes_paiement': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Trop-per' in page
        row = _flux_row(db_test, 'FLX-W3B')
        assert row['total_encaisse_reel'] == 90000
        assert row['statut_paiement'] == 'Trop-perçu'

    def test_ajouter_trop_percu_deja_accepte_comportement_inchange(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w3c', id_bien='bien_w3c', id_loc='loc_w3c')

        resp = app_test.post('/flux/ajouter', data={
            'id_transaction': 'FLX-W3C',
            'mois_facturation': '2026-06',
            'id_locataire': 'loc_w3c',
            'loyer_hc_appele': '700.00',
            'charges_appelees': '0.00',
            'total_encaisse_reel': '900.00',
            'date_encaissement': '2026-06-15',
            'type_document': 'Quittance',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Trop-per' in page
        row = _flux_row(db_test, 'FLX-W3C')
        assert row['statut_paiement'] == 'Trop-perçu'

    def test_ancien_refus_ne_se_produit_plus_message_absent(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w3d', id_bien='bien_w3d', id_loc='loc_w3d')
        _seed_flux(db_test, id_transaction='FLX-W3D', id_loc='loc_w3d',
                  mois='2026-06', total_appele=50000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.post('/flux/FLX-W3D/paiement', data={'soumission_paiement': uuid.uuid4().hex, 
            'montant': '600.00',
            'date_paiement': '2026-06-10',
            'mode_paiement': '',
            'reference_paiement': '',
            'notes': '',
        }, follow_redirects=True)
        page = resp.get_data(as_text=True)
        assert 'depasse le solde restant' not in page and 'dépasse le solde restant' not in page
        assert 'Reste autorise' not in page and 'Reste autorisé' not in page

    def test_paiement_dans_la_limite_reste_succes_sans_avertissement_trop_percu(
            self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w3e', id_bien='bien_w3e', id_loc='loc_w3e')
        _seed_flux(db_test, id_transaction='FLX-W3E', id_loc='loc_w3e',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.post('/flux/FLX-W3E/paiement', data={'soumission_paiement': uuid.uuid4().hex, 
            'montant': '700.00',
            'date_paiement': '2026-06-10',
            'mode_paiement': 'Virement',
            'reference_paiement': '',
            'notes': '',
        }, follow_redirects=True)
        page = resp.get_data(as_text=True)
        assert 'Trop-per' not in page
        row = _flux_row(db_test, 'FLX-W3E')
        assert row['statut_paiement'] == 'Soldé'
        assert row['total_encaisse_reel'] == 70000

    def test_affichage_badge_trop_percu_liste_flux(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w3f', id_bien='bien_w3f', id_loc='loc_w3f')
        _seed_flux(db_test, id_transaction='FLX-W3F', id_loc='loc_w3f',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=90000,
                  statut='Trop-perçu')

        resp = app_test.get('/flux?locataire=loc_w3f')
        page = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert 'ui-status-green' in page
        assert 'Trop-perçu' in page

    def test_affichage_bandeau_trop_percu_page_paiement(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w3g', id_bien='bien_w3g', id_loc='loc_w3g')
        _seed_flux(db_test, id_transaction='FLX-W3G', id_loc='loc_w3g',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=90000,
                  statut='Trop-perçu')

        resp = app_test.get('/flux/FLX-W3G/paiement')
        page = resp.get_data(as_text=True)
        assert resp.status_code == 200

        assert 'Compte créditeur de 200,00' in page and 'a payé plus' not in page and 'Trop-perçu de' not in page

        assert 'name="montant"' in page

    def test_route_refuse_toujours_paiement_sur_flux_rapproche(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w3h', id_bien='bien_w3h', id_loc='loc_w3h')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement, rapproche)
               VALUES ('FLX-W3H', '2026-06', 'loc_w3h', 70000, 0, 70000, 0,
                       'Impayé', 1)"""
        )
        conn.commit()
        conn.close()

        resp = app_test.post('/flux/FLX-W3H/paiement', data={'soumission_paiement': uuid.uuid4().hex, 
            'montant': '700.00',
            'date_paiement': '2026-06-15',
            'mode_paiement': 'Virement',
            'reference_paiement': '',
            'notes': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)

        assert "Ce loyer est rapproché d&#39;une ligne bancaire. Pour enregistrer un autre paiement, annulez d&#39;abord le rapprochement." in page
        assert 'Impossible de modifier un flux deja rapproche' not in page
        row = _flux_row(db_test, 'FLX-W3H')
        assert row['total_encaisse_reel'] == 0
        assert _paiements_details(db_test, 'FLX-W3H') == []

class TestDedupAjouterPaiementDetail:

    def test_defauts_false_refusent_toujours_depassement_et_date_future(self, db_test):
        from db.loyers import ajouter_paiement_detail
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_dedup_a', id_bien='bien_dedup_a', id_loc='loc_dedup_a')
        _seed_flux(db_test, id_transaction='FLX-DEDUP-A', id_loc='loc_dedup_a',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        with pytest.raises(ValueError, match='dépasse le solde restant'):
            ajouter_paiement_detail('FLX-DEDUP-A', '2026-06-10', 90000, 'Virement', '', '')
        with pytest.raises(ValueError, match='ne peut pas être dans le futur'):
            ajouter_paiement_detail('FLX-DEDUP-A', '2099-01-01', 1000, 'Virement', '', '')

        assert _paiements_details(db_test, 'FLX-DEDUP-A') == []

    def test_retour_enrichi_reste_comparable_a_une_chaine_de_statut(self, db_test):
        """Documentation retirée de la version publique."""
        from db.loyers import ajouter_paiement_detail
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_dedup_b', id_bien='bien_dedup_b', id_loc='loc_dedup_b')
        _seed_flux(db_test, id_transaction='FLX-DEDUP-B', id_loc='loc_dedup_b',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resultat = ajouter_paiement_detail('FLX-DEDUP-B', '2026-06-10', 70000, 'Virement', '', '')
        assert resultat == 'Soldé'
        assert isinstance(resultat, str)
        assert resultat.trop_percu_cents == 0

    def test_autoriser_trop_percu_accepte_le_depassement_et_expose_le_trop_percu(self, db_test):
        from db.loyers import ajouter_paiement_detail
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_dedup_c', id_bien='bien_dedup_c', id_loc='loc_dedup_c')
        _seed_flux(db_test, id_transaction='FLX-DEDUP-C', id_loc='loc_dedup_c',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resultat = ajouter_paiement_detail(
            'FLX-DEDUP-C', '2026-06-10', 90000, 'Virement', '', '',
            autoriser_trop_percu=True)
        assert resultat == 'Trop-perçu'
        assert resultat.trop_percu_cents == 20000
        row = _flux_row(db_test, 'FLX-DEDUP-C')
        assert row['total_encaisse_reel'] == 90000

    def test_autoriser_date_future_accepte_la_date_future(self, db_test):
        from db.loyers import ajouter_paiement_detail
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_dedup_d', id_bien='bien_dedup_d', id_loc='loc_dedup_d')
        _seed_flux(db_test, id_transaction='FLX-DEDUP-D', id_loc='loc_dedup_d',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resultat = ajouter_paiement_detail(
            'FLX-DEDUP-D', '2099-01-01', 70000, 'Virement', '', '',
            autoriser_date_future=True)
        assert resultat == 'Soldé'
        row = _flux_row(db_test, 'FLX-DEDUP-D')
        assert row['date_encaissement'] == '2099-01-01'

    def test_refus_flux_rapproche_reste_inconditionnel_avec_les_deux_autorisations(self, db_test):
        from db.loyers import ajouter_paiement_detail
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_dedup_e', id_bien='bien_dedup_e', id_loc='loc_dedup_e')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement, rapproche)
               VALUES ('FLX-DEDUP-E', '2026-06', 'loc_dedup_e', 70000, 0, 70000, 0,
                       'Impayé', 1)"""
        )
        conn.commit()
        conn.close()

        with pytest.raises(ValueError, match='déjà rapprochée'):
            ajouter_paiement_detail(
                'FLX-DEDUP-E', '2026-06-10', 70000, 'Virement', '', '',
                autoriser_trop_percu=True, autoriser_date_future=True)

class TestMitigationR03AvertissementTropPercu:
    """Documentation retirée de la version publique."""

    def test_message_sans_mois_suivant_dit_prochain_mois_genere(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_r03m_a', id_bien='bien_r03m_a', id_loc='loc_r03m_a')
        _seed_flux(db_test, id_transaction='FLX-R03M-A1', id_loc='loc_r03m_a',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.post('/flux/FLX-R03M-A1/paiement', data={'soumission_paiement': uuid.uuid4().hex,
            'montant': '1500.00',
            'date_paiement': '2026-06-15',
            'mode_paiement': 'Virement',
            'reference_paiement': '',
            'notes': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)

        assert "Le compte est créditeur de 800.00 € (imputé sur le prochain mois généré)" in page
        assert "statut : Trop-perçu" in page and "Trop-perçu de" not in page
        assert "(imputé sur les mois suivants)" not in page
        for ancien_aveu in ("Le trop-perçu dépasse un mois", "ne met à jour que le mois suivant",
                            "se poursuivra à la génération des mois ultérieurs", "absorption complète"):
            assert ancien_aveu not in page

        assert 'alert alert-warning alert-dismissible' in page

    def test_message_trop_percu_modeste_dit_aussi_ou_il_va(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_r03m_b', id_bien='bien_r03m_b', id_loc='loc_r03m_b')
        _seed_flux(db_test, id_transaction='FLX-R03M-B1', id_loc='loc_r03m_b',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.post('/flux/FLX-R03M-B1/paiement', data={'soumission_paiement': uuid.uuid4().hex,
            'montant': '900.00',
            'date_paiement': '2026-06-15',
            'mode_paiement': 'Virement',
            'reference_paiement': '',
            'notes': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert "Le compte est créditeur de 200.00 € (imputé sur le prochain mois généré)" in page
        assert "Trop-perçu de" not in page
        assert "Le trop-perçu dépasse un mois" not in page

    def test_message_avec_mois_suivant_dit_mois_suivants_et_la_chaine_est_recalee(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_r03m_c', id_bien='bien_r03m_c', id_loc='loc_r03m_c')
        _seed_flux(db_test, id_transaction='FLX-R03M-C1', id_loc='loc_r03m_c',
                  mois='2026-06', total_appele=30000, total_encaisse_reel=0,
                  statut='Impayé')
        _seed_flux(db_test, id_transaction='FLX-R03M-C2', id_loc='loc_r03m_c',
                  mois='2026-07', total_appele=150000, total_encaisse_reel=0,
                  statut='En attente')

        resp = app_test.post('/flux/FLX-R03M-C1/paiement', data={'soumission_paiement': uuid.uuid4().hex,
            'montant': '1000.00',
            'date_paiement': '2026-06-15',
            'mode_paiement': 'Virement',
            'reference_paiement': '',
            'notes': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)

        assert "Paiement de 1000.00 € enregistré. Statut : Soldé." in page
        assert "créditeur" not in page and "Trop-perçu de" not in page
        juillet = _flux_row(db_test, 'FLX-R03M-C2')
        assert juillet['total_appele'] == 80000
        assert juillet['report_mois_precedent'] == -70000
        assert juillet['statut_paiement'] == 'En attente'

    def test_message_de_credit_avec_mois_suivant_dit_mois_suivants(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_r03m_d', id_bien='bien_r03m_d', id_loc='loc_r03m_d')
        _seed_flux(db_test, id_transaction='FLX-R03M-D1', id_loc='loc_r03m_d',
                  mois='2026-06', total_appele=30000, total_encaisse_reel=0, statut='Impayé')
        _seed_flux(db_test, id_transaction='FLX-R03M-D2', id_loc='loc_r03m_d',
                  mois='2026-07', total_appele=150000, total_encaisse_reel=0, statut='En attente')

        resp = app_test.post('/flux/FLX-R03M-D1/paiement', data={'soumission_paiement': uuid.uuid4().hex,
            'montant': '2000.00', 'date_paiement': '2026-06-15', 'mode_paiement': 'Virement',
            'reference_paiement': '', 'notes': '',
        }, follow_redirects=True)

        page = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert "Le compte est créditeur de 200.00 € (imputé sur les mois suivants)" in page
        assert "imputé sur le prochain mois généré" not in page and "Trop-perçu de" not in page

class TestWarn4AvertissementsSaisie:

    def test_flux_ajouter_date_future_avertit_sans_bloquer(self, app_test, db_test):
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w4a', id_bien='bien_w4a', id_loc='loc_w4a')
        futur = _date_future_iso()

        resp = app_test.post('/flux/ajouter', data={
            'id_transaction': 'FLX-W4A',
            'mois_facturation': '2026-06',
            'id_locataire': 'loc_w4a',
            'loyer_hc_appele': '700.00',
            'charges_appelees': '0.00',
            'total_encaisse_reel': '700.00',
            'date_encaissement': futur,
            'type_document': 'Quittance',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)

        assert "postérieure à aujourd" in page
        row = _flux_row(db_test, 'FLX-W4A')
        assert row is not None
        assert row['date_encaissement'] == futur

    def test_flux_ajouter_locataire_sorti_avertit_sans_bloquer(self, app_test, db_test):
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w4b', id_bien='bien_w4b', id_loc='loc_w4b',
            statut_locataire='Sorti')

        resp = app_test.post('/flux/ajouter', data={
            'id_transaction': 'FLX-W4B',
            'mois_facturation': '2026-06',
            'id_locataire': 'loc_w4b',
            'loyer_hc_appele': '700.00',
            'charges_appelees': '0.00',
            'total_encaisse_reel': '700.00',
            'date_encaissement': '2026-06-05',
            'type_document': 'Quittance',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Sorti' in page
        row = _flux_row(db_test, 'FLX-W4B')
        assert row is not None

    def test_flux_modifier_date_future_avertit_sans_bloquer(self, app_test, db_test):
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w4c', id_bien='bien_w4c', id_loc='loc_w4c')
        _seed_flux(db_test, id_transaction='FLX-W4C', id_loc='loc_w4c',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.post('/flux/FLX-W4C/modifier', data={
            'mois_facturation': '2026-06',
            'id_locataire': 'loc_w4c',
            'loyer_hc_appele': '700.00',
            'charges_appelees': '0.00',
            'total_encaisse_reel': '700.00',
            'date_encaissement': _date_future_iso(),
            'type_document': 'Quittance',
            'notes_paiement': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)

        assert "postérieure à aujourd" in page
        row = _flux_row(db_test, 'FLX-W4C')
        assert row['total_encaisse_reel'] == 70000

    def test_flux_paiement_date_future_avertit_sans_bloquer(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w4d', id_bien='bien_w4d', id_loc='loc_w4d')
        _seed_flux(db_test, id_transaction='FLX-W4D', id_loc='loc_w4d',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.post('/flux/FLX-W4D/paiement', data={'soumission_paiement': uuid.uuid4().hex, 
            'montant': '700.00',
            'date_paiement': _date_future_iso(),
            'mode_paiement': 'Virement',
            'reference_paiement': '',
            'notes': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)

        assert "postérieure à aujourd" in page
        row = _flux_row(db_test, 'FLX-W4D')
        assert row['total_encaisse_reel'] == 70000
        assert row['statut_paiement'] == 'Soldé'
        details = _paiements_details(db_test, 'FLX-W4D')
        assert len(details) == 1

    def test_flux_paiement_locataire_sorti_avertit_sans_bloquer(self, app_test, db_test):
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w4e', id_bien='bien_w4e', id_loc='loc_w4e',
            statut_locataire='Sorti')
        _seed_flux(db_test, id_transaction='FLX-W4E', id_loc='loc_w4e',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.post('/flux/FLX-W4E/paiement', data={'soumission_paiement': uuid.uuid4().hex, 
            'montant': '700.00',
            'date_paiement': '2026-06-05',
            'mode_paiement': 'Virement',
            'reference_paiement': '',
            'notes': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Sorti' in page
        row = _flux_row(db_test, 'FLX-W4E')
        assert row['total_encaisse_reel'] == 70000

    def test_saisie_normale_aucun_avertissement_warn4(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w4f', id_bien='bien_w4f', id_loc='loc_w4f')

        resp = app_test.post('/flux/ajouter', data={
            'id_transaction': 'FLX-W4F',
            'mois_facturation': '2026-06',
            'id_locataire': 'loc_w4f',
            'loyer_hc_appele': '700.00',
            'charges_appelees': '0.00',
            'total_encaisse_reel': '700.00',
            'date_encaissement': '2026-06-05',
            'type_document': 'Quittance',
        }, follow_redirects=True)

        page = resp.get_data(as_text=True)
        assert 'postérieure à aujourd' not in page
        assert 'marqué « Sorti »' not in page

class TestWarn12CoherenceRegimeBail:

    def test_creation_bail_commercial_sur_societe_lmnp_avertit(self, app_test, db_test):
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12a', id_bien='bien_w12a', id_loc='loc_w12a',
            regime_fiscal_2026='LMNP-BIC', regime_location_bien='Commercial 3-6-9')

        resp = app_test.post('/locataire/loc_w12a/baux/enregistrer-brouillon', data={
            'date_debut': '2026-08-01', 'date_fin': '2029-07-31',
            'date_conclusion': '2026-08-01',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' in page
        assert 'commercial' in page.lower()

        conn = sqlite3.connect(db_test)
        n = conn.execute(
            "SELECT COUNT(*) FROM baux WHERE id_locataire='loc_w12a'"
        ).fetchone()[0]
        conn.close()
        assert n == 1

    def test_creation_bail_nu_sur_societe_lmp_avertit(self, app_test, db_test):
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12b', id_bien='bien_w12b', id_loc='loc_w12b',
            regime_fiscal='LMP', regime_location_bien='Vide')

        resp = app_test.post('/locataire/loc_w12b/baux/enregistrer-brouillon', data={
            'date_debut': '2026-08-01', 'date_fin': '2029-07-31',
            'date_conclusion': '2026-08-01',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' in page
        assert 'nue' in page.lower()

    def test_creation_bail_meuble_sur_societe_regime_ir_avertit(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12c', id_bien='bien_w12c', id_loc='loc_w12c',
            regime_fiscal='IR', regime_fiscal_2026='', regime_location_bien='Meublé')

        resp = app_test.post('/locataire/loc_w12c/baux/enregistrer-brouillon', data={
            'date_debut': '2026-08-01', 'date_fin': '2029-07-31',
            'date_conclusion': '2026-08-01',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' in page
        assert 'foncier nu' in page.lower() or 'meublé' in page.lower()

    def test_creation_bail_paire_coherente_aucun_avertissement(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12d', id_bien='bien_w12d', id_loc='loc_w12d',
            regime_fiscal_2026='LMNP-BIC', regime_location_bien='Meublé')

        resp = app_test.post('/locataire/loc_w12d/baux/enregistrer-brouillon', data={
            'date_debut': '2026-08-01', 'date_fin': '2029-07-31',
            'date_conclusion': '2026-08-01',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' not in page

    def test_paire_douteuse_mobilite_jamais_avertie(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12e', id_bien='bien_w12e', id_loc='loc_w12e',
            regime_fiscal_2026='LMNP-BIC', regime_location_bien='Mobilité')

        resp = app_test.post('/locataire/loc_w12e/baux/enregistrer-brouillon', data={
            'date_debut': '2026-08-01', 'date_fin': '2029-07-31',
            'date_conclusion': '2026-08-01',
        }, follow_redirects=True)

        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' not in page

    def test_societe_regime_is_jamais_avertie(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12f', id_bien='bien_w12f', id_loc='loc_w12f',
            regime_fiscal_2026='2065-IS', regime_location_bien='Commercial 3-6-9')

        resp = app_test.post('/locataire/loc_w12f/baux/enregistrer-brouillon', data={
            'date_debut': '2026-08-01', 'date_fin': '2029-07-31',
            'date_conclusion': '2026-08-01',
        }, follow_redirects=True)

        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' not in page

    def test_modification_bail_incoherent_avertit(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12g', id_bien='bien_w12g', id_loc='loc_w12g',
            regime_fiscal_2026='LMNP-BIC', regime_location_bien='Vide')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO baux (id_locataire, version, type_bail, statut,
                                  date_debut, date_fin)
               VALUES ('loc_w12g', 1, 'Nouveau', 'Brouillon', '2026-08-01', '2029-07-31')"""
        )
        conn.commit()
        id_bail = conn.execute(
            "SELECT id_bail FROM baux WHERE id_locataire='loc_w12g'"
        ).fetchone()[0]
        conn.close()

        resp = app_test.post(f'/bail/{id_bail}/modifier', data={
            'date_debut': '2026-09-01', 'date_fin': '2029-08-31', 'notes': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' in page
        row = _bail_row(db_test, id_bail)
        assert row['date_debut'] == '2026-09-01'

    def test_renouvellement_bail_incoherent_avertit(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12h', id_bien='bien_w12h', id_loc='loc_w12h',
            regime_fiscal_2026='LMNP-BIC', regime_location_bien='Commercial 3-6-9')

        resp = app_test.post('/locataire/loc_w12h/bail/renouveler', data={
            'motif_renouvellement': 'Tacite',
            'date_debut': '2026-08-01',
            'date_fin': '2029-07-31',
            'loyer_hc_bail': '700.00',
            'charges_bail': '0.00',
            'depot_garantie_bail': '0.00',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' in page

    def test_renouvellement_regime_vide_ui_reel_avertit_par_repli_bien(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12i', id_bien='bien_w12i', id_loc='loc_w12i',
            regime_fiscal_2026='LMNP-BIC', regime_location_bien='Commercial 3-6-9')

        resp = app_test.post('/locataire/loc_w12i/bail/renouveler', data={
            'motif_renouvellement': 'Tacite',
            'date_debut': '2026-08-01',
            'date_fin': '2029-07-31',
            'loyer_hc_bail': '700.00',
            'charges_bail': '0.00',
            'depot_garantie_bail': '0.00',
            'regime_location': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' in page
        assert 'commercial' in page.lower()

    def test_renouvellement_regime_vide_priorise_regime_du_bail_precedent(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12j', id_bien='bien_w12j', id_loc='loc_w12j',
            regime_fiscal='IR', regime_fiscal_2026='', regime_location_bien='Vide')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO baux (id_locataire, version, type_bail, statut,
                                  date_debut, date_fin, regime_location)
               VALUES ('loc_w12j', 1, 'Nouveau', 'Signé', '2023-08-01',
                       '2026-07-31', 'Meublé')"""
        )
        conn.commit()
        conn.close()

        resp = app_test.post('/locataire/loc_w12j/bail/renouveler', data={
            'motif_renouvellement': 'Tacite',
            'date_debut': '2026-08-01',
            'date_fin': '2029-07-31',
            'loyer_hc_bail': '700.00',
            'charges_bail': '0.00',
            'depot_garantie_bail': '0.00',
            'regime_location': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' in page
        assert 'meublé' in page.lower()

    def test_modification_brouillon_priorise_regime_du_bail_sur_celui_du_bien(
            self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_w12k', id_bien='bien_w12k', id_loc='loc_w12k',
            regime_fiscal='IR', regime_fiscal_2026='', regime_location_bien='Vide')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO baux (id_locataire, version, type_bail, statut,
                                  date_debut, date_fin, regime_location)
               VALUES ('loc_w12k', 1, 'Nouveau', 'Brouillon', '2026-08-01',
                       '2029-07-31', 'Meublé')"""
        )
        conn.commit()
        id_bail = conn.execute(
            "SELECT id_bail FROM baux WHERE id_locataire='loc_w12k'"
        ).fetchone()[0]
        conn.close()

        resp = app_test.post(f'/bail/{id_bail}/modifier', data={
            'date_debut': '2026-08-01', 'date_fin': '2029-07-31', 'notes': '',
        }, follow_redirects=True)

        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert 'Incohérence possible' in page
        assert 'meublé' in page.lower()

class TestR03ReportTropPercuEnChaine:
    """Documentation retirée de la version publique."""

    def _seed_locataire_r03(self, db_path, id_loc='loc_r03', loyer=100000):
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
            "VALUES ('soc_r03', 'SCI R-03 Test', 0)"
        )
        conn.execute(
            """INSERT OR IGNORE INTO biens
                   (id_bien, id_societe, adresse_complete, surface_m2, archive)
               VALUES ('bien_r03', 'soc_r03', '1 rue R-03', 40.0, 0)"""
        )
        conn.execute(
            """INSERT OR IGNORE INTO locataires
                   (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, statut_locataire, loyer_hc_bail, charges_bail)
               VALUES (?, 'Locataire R-03', 'bien_r03', '2024-01-01', 'Actif', ?, 0)""",
            (id_loc, loyer),
        )
        conn.commit()
        conn.close()

    def test_trop_percu_superieur_a_un_mois_est_reporte_en_chaine(
            self, app_test, db_test):
        """Documentation retirée de la version publique."""
        self._seed_locataire_r03(db_test, id_loc='loc_r03a', loyer=100000)

        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement, rapproche)
               VALUES ('FLX-R03A-01', '2026-01', 'loc_r03a', 100000, 0, 100000, 0,
                       'En attente', 0)"""
        )
        conn.execute(
            """INSERT INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement, rapproche)
               VALUES ('FLX-R03A-02', '2026-02', 'loc_r03a', 100000, 0, 100000, 0,
                       'En attente', 0)"""
        )
        conn.commit()
        conn.close()

        resp = app_test.post('/flux/FLX-R03A-01/paiement', data={'soumission_paiement': uuid.uuid4().hex, 
            'montant': '3500.00',
            'date_paiement': '2026-01-15',
            'mode_paiement': 'Virement',
            'reference_paiement': 'REF-R03A',
            'notes': '',
        }, follow_redirects=True)
        assert resp.status_code == 200

        jan = _flux_row(db_test, 'FLX-R03A-01')
        assert jan['total_encaisse_reel'] == 350000
        assert jan['solde_comptable'] == 100000 - 350000
        assert jan['statut_paiement'] == 'Trop-perçu'

        fev = _flux_row(db_test, 'FLX-R03A-02')
        assert fev['total_appele'] == 0

        assert fev['solde_comptable'] == -150000
        assert fev['statut_paiement'] == 'Trop-perçu'

        assert fev['report_mois_precedent'] == -250000

        conn = sqlite3.connect(db_test)
        solde_report = conn.execute(
            "SELECT solde_report FROM locataires WHERE id_locataire='loc_r03a'"
        ).fetchone()[0]
        conn.close()
        assert solde_report == -150000

        nb_crees, nb_existants, nb_bail_expire = generer_flux_mensuels('2026-03')
        assert nb_crees == 1

        mars = _flux_row(db_test, 'Q-2026-03-loc_r03a')
        assert mars is not None

        assert mars['total_appele'] == 0
        assert mars['solde_comptable'] == -50000
        assert mars['report_mois_precedent'] == -150000

        nb_crees, _, _ = generer_flux_mensuels('2026-04')
        assert nb_crees == 1
        avril = _flux_row(db_test, 'Q-2026-04-loc_r03a')
        assert avril is not None
        assert avril['total_appele'] == 50000
        assert avril['solde_comptable'] == 50000
        assert avril['report_mois_precedent'] == -50000

        from db.loyers import ajouter_paiement_detail as _payer_avril
        _payer_avril(avril['id_transaction'], '2026-04-05', 50000, 'Virement', '', '')
        avril_regle = _flux_row(db_test, avril['id_transaction'])
        assert avril_regle['solde_comptable'] == 0
        assert avril_regle['statut_paiement'] == 'Soldé'

        nb_crees, _, _ = generer_flux_mensuels('2026-05')
        assert nb_crees == 1
        mai = _flux_row(db_test, 'Q-2026-05-loc_r03a')
        assert mai is not None
        assert mai['total_appele'] == 100000
        assert mai['solde_comptable'] == 100000
        assert mai['report_mois_precedent'] == 0

        from db.loyers import recaler_chaine_locataire
        _conn_rejeu = sqlite3.connect(db_test)
        _conn_rejeu.row_factory = sqlite3.Row
        try:
            assert recaler_chaine_locataire('loc_r03a', _conn_rejeu, cause='rejeu') == 0
            _conn_rejeu.commit()
        finally:
            _conn_rejeu.close()
        fev_apres_rejeu = _flux_row(db_test, 'FLX-R03A-02')
        assert fev_apres_rejeu['solde_comptable'] == fev['solde_comptable'] == -150000
        assert fev_apres_rejeu['total_appele'] == fev['total_appele'] == 0
        assert fev_apres_rejeu['report_mois_precedent'] == fev['report_mois_precedent'] == -250000

class TestApercuQuittanceTropPercu:

    def test_bouton_apercu_quittance_visible_pour_flux_trop_percu(self, app_test, db_test):
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_apq_a', id_bien='bien_apq_a', id_loc='loc_apq_a')
        _seed_flux(db_test, id_transaction='FLX-APQ-A', id_loc='loc_apq_a',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=90000,
                  statut='Trop-perçu')

        resp = app_test.get('/flux?locataire=loc_apq_a')
        page = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert 'title="Aperçu quittance"' in page

    def test_bouton_apercu_quittance_absent_pour_flux_impaye(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_societe_bien_locataire(
            db_test, id_societe='soc_apq_b', id_bien='bien_apq_b', id_loc='loc_apq_b')
        _seed_flux(db_test, id_transaction='FLX-APQ-B', id_loc='loc_apq_b',
                  mois='2026-06', total_appele=70000, total_encaisse_reel=0,
                  statut='Impayé')

        resp = app_test.get('/flux?locataire=loc_apq_b')
        page = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert 'title="Aperçu quittance"' not in page

@pytest.mark.parametrize("decalage,averti", ((-1, False), (0, False), (1, True)))
def test_avertissement_date_future_au_bord_du_jour(decalage, averti):
    """Documentation retirée de la version publique."""
    from routes.flux import _avertissements_saisie_encaissement
    for _ in range(2):
        jour = date.today()
        saisie = (jour + timedelta(days=decalage)).isoformat()
        avertissements = _avertissements_saisie_encaissement(saisie, None)
        if date.today() == jour:
            break
    futurs = [a for a in avertissements if "postérieure à aujourd" in a]
    assert bool(futurs) is averti, avertissements
