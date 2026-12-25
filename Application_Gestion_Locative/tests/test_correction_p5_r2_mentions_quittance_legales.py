"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db.core as db_core
from db.entites import get_transaction
from db.loyers import get_quittance_trimestrielle

@pytest.fixture
def donnees_r2(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    conn = sqlite3.connect(db_test)

    conn.execute("""
        INSERT OR IGNORE INTO societes
            (id_societe, nom_societe, forme_juridique, representant_legal,
             adresse_siege, capital_social, siret, archive)
        VALUES ('soc_r2', 'SCI Legale', 'SCI IR', 'Marc Dupont',
                '10 rue du Droit, Brumeville', 500000, '12345678900012', 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive,
             dpe_classe, zone_tendue, loyer_reference, loyer_reference_majore)
        VALUES ('bien_r2', 'soc_r2', '5 rue Légale, Brumeville',
                'Appartement', 'Vide', 45.5, 75000, 5000, 0,
                'D', 1, 1650, 1980)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, id_bien_affecte, identite_complete,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, archive)
        VALUES ('loc_r2', 'bien_r2', 'Alice Martin',
                '2026-01-01', '2027-12-31', 'Actif',
                75000, 5000, 75000, 77000, 0, 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO flux_financiers
            (id_transaction, id_locataire, mois_facturation,
             loyer_hc_appele, charges_appelees, total_appele,
             total_encaisse_reel, solde_comptable, statut_paiement,
             archive, numero_quittance)
        VALUES ('txn_r2_01', 'loc_r2', '2026-01',
                75000, 5000, 80000, 80000, 0, 'Soldé', 0, 'Q-2026-01-001')
    """)

    conn.execute("""
        INSERT OR IGNORE INTO historique_revisions
            (id_locataire, date_revision, ancien_loyer, nouveau_loyer,
             variation_pct, indice, trimestre_ref, irl_ref,
             trimestre_nouveau, irl_nouveau, plafonne)
        VALUES ('loc_r2', '2026-03-15', 75000, 77000,
                2.67, 'IRL', 'T1 2025', '144.35',
                'T1 2026', '147.43', 0)
    """)

    conn.commit()
    conn.close()
    return 'txn_r2_01'

@pytest.fixture
def donnees_r2_hors_zone(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    conn = sqlite3.connect(db_test)

    conn.execute("""
        INSERT OR IGNORE INTO societes
            (id_societe, nom_societe, forme_juridique, archive)
        VALUES ('soc_hz', 'SCI Hors Zone', 'SCI IR', 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive,
             dpe_classe, zone_tendue, loyer_reference, loyer_reference_majore)
        VALUES ('bien_hz', 'soc_hz', '12 rue Imaginaire, Millac',
                'Appartement', 'Vide', 60.0, 55000, 4000, 0,
                'C', 0, 0, 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, id_bien_affecte, identite_complete,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, archive)
        VALUES ('loc_hz', 'bien_hz', 'Bernard Leroy',
                '2026-01-01', '2027-12-31', 'Actif',
                55000, 4000, 55000, 55000, 0, 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO flux_financiers
            (id_transaction, id_locataire, mois_facturation,
             loyer_hc_appele, charges_appelees, total_appele,
             total_encaisse_reel, solde_comptable, statut_paiement,
             archive, numero_quittance)
        VALUES ('txn_hz_01', 'loc_hz', '2026-02',
                55000, 4000, 59000, 59000, 0, 'Soldé', 0, 'Q-2026-02-001')
    """)

    conn.commit()
    conn.close()
    return 'txn_hz_01'

@pytest.fixture
def donnees_r2_sans_dpe(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    conn = sqlite3.connect(db_test)

    conn.execute("""
        INSERT OR IGNORE INTO societes
            (id_societe, nom_societe, forme_juridique, archive)
        VALUES ('soc_sd', 'SCI Sans DPE', 'SCI IS', 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive,
             dpe_classe, zone_tendue)
        VALUES ('bien_sd', 'soc_sd', '3 impasse Vide, Fictiville',
                'Appartement', 'Vide', 38.0, 65000, 4500, 0,
                '', 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, id_bien_affecte, identite_complete,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, archive)
        VALUES ('loc_sd', 'bien_sd', 'Céline Roussel',
                '2026-01-01', '2027-12-31', 'Actif',
                65000, 4500, 65000, 65000, 0, 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO flux_financiers
            (id_transaction, id_locataire, mois_facturation,
             loyer_hc_appele, charges_appelees, total_appele,
             total_encaisse_reel, solde_comptable, statut_paiement,
             archive, numero_quittance)
        VALUES ('txn_sd_01', 'loc_sd', '2026-03',
                65000, 4500, 69500, 69500, 0, 'Soldé', 0, 'Q-2026-03-001')
    """)

    conn.commit()
    conn.close()
    return 'txn_sd_01'

class TestGetTransactionMentionsR2:
    """Documentation retirée de la version publique."""

    def test_cas1_toutes_mentions_presentes(self, donnees_r2, monkeypatch):
        """Documentation retirée de la version publique."""
        t = get_transaction(donnees_r2)
        assert t is not None, "get_transaction doit retourner un résultat"

        assert t['surface_m2'] == 45.5, f"surface_m2 attendu 45.5, obtenu {t['surface_m2']}"

        assert t['dpe_classe'] == 'D', f"dpe_classe attendu 'D', obtenu {t['dpe_classe']}"

        assert t['zone_tendue'] == 1, f"zone_tendue attendu 1, obtenu {t['zone_tendue']}"

        assert t['loyer_reference'] == 1650, f"loyer_reference attendu 1650 cts, obtenu {t['loyer_reference']}"
        assert t['loyer_reference_majore'] == 1980, f"loyer_reference_majore attendu 1980 cts, obtenu {t['loyer_reference_majore']}"

        assert t['irl_date_revision'] == '2026-03-15', f"irl_date_revision attendu '2026-03-15', obtenu {t['irl_date_revision']}"
        assert t['irl_valeur'] == '147.43', f"irl_valeur attendu '147.43', obtenu {t['irl_valeur']}"
        assert t['irl_trimestre'] == 'T1 2026', f"irl_trimestre attendu 'T1 2026', obtenu {t['irl_trimestre']}"

    def test_cas2_dpe_vide(self, donnees_r2_sans_dpe, monkeypatch):
        """Documentation retirée de la version publique."""
        t = get_transaction(donnees_r2_sans_dpe)
        assert t is not None

        assert 'dpe_classe' in t.keys(), "dpe_classe doit faire partie des colonnes retournées"

        assert t['surface_m2'] == 38.0

        assert t['irl_date_revision'] is None

    def test_cas3_hors_zone_tendue(self, donnees_r2_hors_zone, monkeypatch):
        """Documentation retirée de la version publique."""
        t = get_transaction(donnees_r2_hors_zone)
        assert t is not None
        assert t['zone_tendue'] == 0 or not t['zone_tendue'], \
            f"zone_tendue attendu 0, obtenu {t['zone_tendue']}"

        assert not t['loyer_reference'], \
            f"loyer_reference hors zone doit être 0 ou nul, obtenu {t['loyer_reference']}"

    def test_cas4_sans_revision_irl(self, donnees_r2_sans_dpe, monkeypatch):
        """Documentation retirée de la version publique."""
        t = get_transaction(donnees_r2_sans_dpe)
        assert t is not None
        assert t['irl_date_revision'] is None, \
            f"irl_date_revision attendu None sans révision, obtenu {t['irl_date_revision']}"

    def test_cas5_surface_renseignee(self, donnees_r2, monkeypatch):
        """Documentation retirée de la version publique."""
        t = get_transaction(donnees_r2)
        assert t is not None
        assert t['surface_m2'] is not None
        assert float(t['surface_m2']) > 0, \
            f"surface_m2 doit être > 0 si renseignée, obtenu {t['surface_m2']}"

class TestGetQuittanceTrimestrielleR2:
    """Documentation retirée de la version publique."""

    def test_loc_contient_dpe_et_zone(self, donnees_r2, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        loc, data = get_quittance_trimestrielle('loc_r2', '2026', 1)
        assert loc is not None
        assert loc['dpe_classe'] == 'D'
        assert loc['zone_tendue'] == 1
        assert loc['surface_m2'] == 45.5

    def test_loc_contient_loyers_reference(self, donnees_r2, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        loc, data = get_quittance_trimestrielle('loc_r2', '2026', 1)
        assert loc is not None
        assert loc['loyer_reference'] == 1650
        assert loc['loyer_reference_majore'] == 1980

    def test_loc_contient_irl(self, donnees_r2, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        loc, data = get_quittance_trimestrielle('loc_r2', '2026', 1)
        assert loc is not None
        assert loc['irl_date_revision'] == '2026-03-15'
        assert loc['irl_valeur'] == '147.43'

    def test_loc_irl_absent_si_pas_revision(self, donnees_r2_hors_zone, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        loc, data = get_quittance_trimestrielle('loc_hz', '2026', 1)
        assert loc is not None
        assert loc['irl_date_revision'] is None
