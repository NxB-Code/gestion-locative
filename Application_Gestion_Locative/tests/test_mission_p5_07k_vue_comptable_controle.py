"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sys
import sqlite3
import tempfile
import pytest

_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

class TestSchemaCategoriesComptables:
    """Documentation retirée de la version publique."""

    def test_k1_table_categories_existe(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(categories_comptables)").fetchall()]
        conn.close()
        attendues = {'code', 'libelle', 'sens', 'recuperable_default',
                     'ordre_affichage', 'actif', 'notes'}
        assert attendues.issubset(set(cols)), (
            f"Colonnes manquantes : {attendues - set(cols)}"
        )

    def test_k2_seed_11_categories(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        n = conn.execute("SELECT COUNT(*) FROM categories_comptables").fetchone()[0]
        conn.close()
        assert n == 11, f"Attendu 11 categories seedees, trouve {n}"

    def test_k2_seed_idempotent(self, db_test):
        """Documentation retirée de la version publique."""
        from db.core import _seed_categories_comptables
        conn = sqlite3.connect(db_test)

        _seed_categories_comptables(conn)
        _seed_categories_comptables(conn)
        conn.commit()
        n = conn.execute("SELECT COUNT(*) FROM categories_comptables").fetchone()[0]
        conn.close()
        assert n == 11, f"Idempotence cassee : {n} lignes apres re-seed"

    def test_k1_index_actif_present(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name='idx_categories_actif'"
        ).fetchall()
        conn.close()
        assert len(rows) == 1

class TestSchemaFluxCategorie:
    """Documentation retirée de la version publique."""

    def test_k3_colonne_code_categorie_ajoutee(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(flux_financiers)").fetchall()]
        conn.close()
        assert 'code_categorie' in cols, "Colonne code_categorie manquante sur flux_financiers"

    def test_k3_index_flux_categorie_present(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name='idx_flux_categorie'"
        ).fetchall()
        conn.close()
        assert len(rows) == 1

class TestDeduireCategorieFlux:
    """Documentation retirée de la version publique."""

    def test_k4_etiquetage_manuel_prioritaire(self):
        from services.comptabilite_categorisation import deduire_categorie_flux
        flux = {'code_categorie': 'TRAVAUX', 'type_document': 'Quittance'}
        assert deduire_categorie_flux(flux) == 'TRAVAUX'

    def test_k4_quittance_donne_loy_enc(self):
        from services.comptabilite_categorisation import deduire_categorie_flux
        flux = {'code_categorie': '', 'type_document': 'Quittance'}
        assert deduire_categorie_flux(flux) == 'LOY_ENC'

    def test_k4_charges_appelees_donne_prov_charges(self):
        from services.comptabilite_categorisation import deduire_categorie_flux

        flux = {
            'code_categorie': '',
            'type_document':  'Avis',
            'charges_appelees': 5000,
            'statut_paiement':  'Solde',
            'total_encaisse_reel': 5000,
        }
        assert deduire_categorie_flux(flux) == 'PROV_CHARGES'

    def test_k4_fallback_vide(self):
        from services.comptabilite_categorisation import deduire_categorie_flux
        flux = {
            'code_categorie': '',
            'type_document':  'Autre',
            'charges_appelees': 0,
            'total_encaisse_reel': 0,
            'statut_paiement': 'En attente',
        }
        assert deduire_categorie_flux(flux) == ''

class TestDeduireCategorieDepense:
    """Documentation retirée de la version publique."""

    def test_k5_charges_copropriete_donne_af_syndic(self):
        from services.comptabilite_categorisation import deduire_categorie_depense
        d = {'categorie': 'Charges de copropriete'}
        assert deduire_categorie_depense(d) == 'AF_SYNDIC'

    def test_k5_travaux_donne_travaux(self):
        from services.comptabilite_categorisation import deduire_categorie_depense
        d = {'categorie': 'Travaux / Entretien'}
        assert deduire_categorie_depense(d) == 'TRAVAUX'

    def test_k5_fallback_recuperable(self):
        from services.comptabilite_categorisation import deduire_categorie_depense
        d_recup = {'categorie': 'inconnu', 'recuperable': 1}
        d_non   = {'categorie': 'inconnu', 'recuperable': 0}
        assert deduire_categorie_depense(d_recup) == 'AUTRE_RECUP'
        assert deduire_categorie_depense(d_non)   == 'AUTRE_NON_RECUP'

@pytest.fixture
def db_avec_donnees_comptables(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row

    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC_K', 'SCI K Test', 0)"
    )

    for idb, adr in [('B_K1', '1 rue Test K1'), ('B_K2', '2 rue Test K2')]:
        conn.execute(
            "INSERT OR IGNORE INTO biens "
            "(id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
            " surface_m2, archive) "
            "VALUES (?, 'SOC_K', ?, 80000, 5000, 50.0, 0)",
            (idb, adr),
        )

    conn.execute(
        "INSERT OR IGNORE INTO locataires "
        "(id_locataire, identite_complete, id_bien_affecte, "
        " date_entree_bail, date_expiration_bail, statut_locataire, "
        " loyer_hc_bail, charges_bail, depot_garantie, "
        " loyer_hc_indexe, solde_report) "
        "VALUES ('LOC_K1', 'Locataire K1', 'B_K1', "
        "        '2026-01-01', '2027-12-31', 'Actif', "
        "        80000, 5000, 80000, 80000, 0)"
    )

    for mois, idtx, encaisse in [('2026-01', 'TX_K1', 85000),
                                  ('2026-02', 'TX_K2', 85000),
                                  ('2026-03', 'TX_K3', 85000)]:
        conn.execute(
            "INSERT INTO flux_financiers "
            "(id_transaction, mois_facturation, id_locataire, "
            " loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, "
            " statut_paiement, type_document, code_categorie) "
            "VALUES (?, ?, 'LOC_K1', 80000, 5000, 85000, ?, "
            "        'Soldé', 'Quittance', '')",
            (idtx, mois, encaisse),
        )

    conn.execute(
        "INSERT OR IGNORE INTO depenses "
        "(id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable) "
        "VALUES ('DEP_K1', '2026-02-15', 'Charges de copropriété', 'Appel AF T1', 60000, 'SOC_K', 'B_K1', 0)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO depenses "
        "(id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable) "
        "VALUES ('DEP_K2', '2026-03-01', 'Travaux / Entretien', 'Reparation chauffe-eau', 35000, 'SOC_K', 'B_K1', 0)"
    )

    conn.execute(
        "INSERT OR IGNORE INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " statut, date_envoi_decompte, total_decompte_syndic, statut_rapprochement) "
        "VALUES ('REG_K1', 2026, 'LOC_K1', 60000, 65000, 5000, "
        "        'A regulariser', '2026-04-15', 65000, 'non_rapproche')"
    )

    conn.commit()
    conn.close()
    return db_test

class TestSyntheseEntite:
    """Documentation retirée de la version publique."""

    def test_k6_synthese_renvoie_5_sections(self, db_avec_donnees_comptables):
        from services.comptabilite_controle import synthese_entite
        s = synthese_entite('SOC_K', 2026)
        for section in ['filtre', 'A_regularisations', 'B_revenus_locatifs',
                        'C_depenses_par_categorie', 'D_paiements_tiers', 'E_solde']:
            assert section in s, f"Section manquante : {section}"

    def test_k7_section_a_liste_regularisation(self, db_avec_donnees_comptables):
        from services.comptabilite_controle import synthese_entite
        s = synthese_entite('SOC_K', 2026)
        assert len(s['A_regularisations']) == 1
        r = s['A_regularisations'][0]
        assert r['id_reg'] == 'REG_K1'
        assert r['lien_rapprochement'].endswith('/regularisations/REG_K1/rapprochement')

    def test_k6_section_b_loyers_attendus(self, db_avec_donnees_comptables):
        from services.comptabilite_controle import synthese_entite
        s = synthese_entite('SOC_K', 2026)

        assert s['B_revenus_locatifs']['loyers_attendus_centimes'] == 240000

    def test_k6_section_c_agregation_par_categorie(self, db_avec_donnees_comptables):
        from services.comptabilite_controle import synthese_entite
        s = synthese_entite('SOC_K', 2026)
        codes = {c['code_categorie'] for c in s['C_depenses_par_categorie']}
        assert 'AF_SYNDIC' in codes
        assert 'TRAVAUX'   in codes

    def test_k8_solde_entite_egal_entrant_moins_sortant(self, db_avec_donnees_comptables):
        from services.comptabilite_controle import synthese_entite
        s = synthese_entite('SOC_K', 2026)
        e = s['E_solde']['entite']
        assert e['solde_centimes'] == e['total_entrant_centimes'] - e['total_sortant_centimes']

    def test_k9_solde_par_bien_restitue(self, db_avec_donnees_comptables):
        from services.comptabilite_controle import synthese_entite
        s = synthese_entite('SOC_K', 2026)

        ids = {b['id_bien'] for b in s['E_solde']['biens']}
        assert 'B_K1' in ids

class TestRouteComptabiliteControle:
    """Documentation retirée de la version publique."""

    def test_k10_route_http_200(self, app_test):
        rv = app_test.get('/comptabilite-controle')
        assert rv.status_code == 200

        assert b'Comptabilit' in rv.data or b'comptabilit' in rv.data.lower()

    def test_k10_route_referentiel_categories(self, app_test):
        rv = app_test.get('/parametres/categories-comptables')
        assert rv.status_code == 200

        assert b'LOY_ENC' in rv.data

class TestExportCsv:
    """Documentation retirée de la version publique."""

    def test_k11_export_csv_http_200(self, app_test):

        from db.core import execute
        execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
            "VALUES ('SOC_CSV', 'SCI CSV', 0)"
        )
        rv = app_test.get('/comptabilite-controle/export.csv?id_societe=SOC_CSV&annee=2026')
        assert rv.status_code == 200
        assert 'text/csv' in rv.content_type

    def test_k12_export_csv_format_complet(self, app_test):
        from db.core import execute
        execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
            "VALUES ('SOC_CSV2', 'SCI CSV 2', 0)"
        )
        rv = app_test.get('/comptabilite-controle/export.csv?id_societe=SOC_CSV2&annee=2026')
        assert rv.status_code == 200
        contenu = rv.data

        assert contenu.startswith('﻿'.encode('utf-8'))

        ligne_entete = contenu.decode('utf-8').split('\n')[0]
        assert ';' in ligne_entete

        for entete in ['date_iso', 'type_operation', 'categorie_code', 'montant_centimes']:
            assert entete in ligne_entete

    def test_k11_export_csv_id_societe_obligatoire(self, app_test):

        rv = app_test.get('/comptabilite-controle/export.csv?annee=2026')
        assert rv.status_code == 400

class TestNonRegression:
    """Documentation retirée de la version publique."""

    def test_k15_synthese_ne_modifie_pas_flux(self, db_avec_donnees_comptables):
        """Documentation retirée de la version publique."""
        import hashlib
        from services.comptabilite_controle import synthese_entite

        conn = sqlite3.connect(db_avec_donnees_comptables)
        avant = conn.execute(
            "SELECT id_transaction, total_encaisse_reel, code_categorie FROM flux_financiers ORDER BY id_transaction"
        ).fetchall()
        conn.close()
        h_avant = hashlib.md5(repr(avant).encode()).hexdigest()

        synthese_entite('SOC_K', 2026)

        conn = sqlite3.connect(db_avec_donnees_comptables)
        apres = conn.execute(
            "SELECT id_transaction, total_encaisse_reel, code_categorie FROM flux_financiers ORDER BY id_transaction"
        ).fetchall()
        conn.close()
        h_apres = hashlib.md5(repr(apres).encode()).hexdigest()

        assert h_avant == h_apres, "synthese_entite a modifie flux_financiers — violation lecture seule"

    def test_k15_synthese_ne_modifie_pas_depenses(self, db_avec_donnees_comptables):
        import hashlib
        from services.comptabilite_controle import synthese_entite

        conn = sqlite3.connect(db_avec_donnees_comptables)
        avant = conn.execute(
            "SELECT id_depense, montant, categorie FROM depenses ORDER BY id_depense"
        ).fetchall()
        conn.close()
        h_avant = hashlib.md5(repr(avant).encode()).hexdigest()

        synthese_entite('SOC_K', 2026)

        conn = sqlite3.connect(db_avec_donnees_comptables)
        apres = conn.execute(
            "SELECT id_depense, montant, categorie FROM depenses ORDER BY id_depense"
        ).fetchall()
        conn.close()
        h_apres = hashlib.md5(repr(apres).encode()).hexdigest()

        assert h_avant == h_apres, "synthese_entite a modifie depenses — violation lecture seule"

    def test_k4_dec018_filtre_anneeplancher(self, db_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import synthese_entite
        s = synthese_entite('inexistant', 2025)

        assert s['filtre']['annee'] == 2026
