"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sys
import sqlite3
import hashlib
import pytest

_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

class TestSidebarBaseHTML:
    """Documentation retirée de la version publique."""

    def test_k1_rubrique_comptabilite_presente(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/')
        assert rv.status_code == 200

        from tests.test_arborescence_navigation_e4 import NavigationHTML
        nav = NavigationHTML(rv.data.decode('utf-8'))
        finances = next(g for g in nav.groupes if g['id'] == 'finances')
        assert finances['titre'] == 'Finances'
        entree = next(l for l in finances['liens'] if l['id'] == 'compta_hub')
        assert entree['libelle'] == 'Vue d’ensemble'

    def test_k2_hub_unique_remplace_les_cinq_entrees(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/')
        assert rv.status_code == 200

        from tests.test_arborescence_navigation_e4 import NavigationHTML
        ids = NavigationHTML(rv.data.decode('utf-8')).ids['arborescence']
        assert 'compta_hub' in ids, "Entree unique du hub comptabilite absente"

        for navid_disparu in ('compta_dashboard', 'compta_entite', 'compta_alertes'):
            assert navid_disparu not in ids, (
                f"Ancien identifiant {navid_disparu} ne devrait plus exister (fusionne dans le hub)"
            )

        assert 'compta_rappr' in ids
        assert 'compta_cat' in ids
        assert 'compta_socle' in ids

class TestRouteDashboard:
    """Documentation retirée de la version publique."""

    def test_k3_route_http_200(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/')
        assert rv.status_code == 200

        assert '<title>Vue d’ensemble'.encode('utf-8') in rv.data
        assert 'Vue globale comptable.'.encode('utf-8') in rv.data

    def test_k3_sections_globales_presentes(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')

        for testid in ('compta-montant-revenus', 'compta-montant-depenses', 'compta-montant-solde'):
            assert contenu.count('data-testid="%s"' % testid) == 1, testid

        marque = 'data-testid="compta-compteurs"'
        assert contenu.count(marque) == 1
        carte = contenu.split(marque, 1)[1].split('</div>', 1)[0]
        assert 'Paiements à vérifier' in carte
        assert 'Alertes' in carte
        assert 'Régularisations à vérifier' in carte

    def test_k4_dashboard_global_renvoie_structure(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import dashboard_global

        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_DASH1', 'SCI Dashboard 1', 0)")
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_DASH2', 'SCI Dashboard 2', 0)")

        data = dashboard_global(2026)
        assert data['annee'] == 2026
        assert isinstance(data['entites'], list)
        assert len(data['entites']) >= 2

        e = data['entites'][0]
        for cle in ('id_societe', 'nom', 'forme', 'total_revenus_centimes',
                    'total_depenses_centimes', 'solde_centimes', 'nb_biens', 'nb_baux_actifs'):
            assert cle in e, f"Cle manquante dans entite : {cle}"

        assert 'total_revenus_centimes' in data['totaux']
        assert 'total_depenses_centimes' in data['totaux']
        assert 'solde_centimes' in data['totaux']

        assert 'nb_regul_a_rapprocher' in data['indicateurs_globaux']
        assert 'nb_flux_non_rapproches' in data['indicateurs_globaux']
        assert 'nb_alertes_total' in data['indicateurs_globaux']

class TestRouteVueEntiteHub:
    """Documentation retirée de la version publique."""

    def test_k5_route_hub_http_200(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/entite/')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')

        assert '<select name="id_societe"' in contenu

class TestRouteVueEntiteEtRedirection:
    """Documentation retirée de la version publique."""

    def test_k6_nouvelle_url_vue_entite_http_200(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_K6', 'SCI K6', 0)")
        rv = app_test.get('/comptabilite/entite/SOC_K6?annee=2026')
        assert rv.status_code == 200
        assert b'Comptabilit' in rv.data

    def test_k7_ancienne_url_reste_fonctionnelle(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite-controle')
        assert rv.status_code == 200

class TestRouteAlertes:
    """Documentation retirée de la version publique."""

    def test_k8_route_http_200(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/alertes')
        assert rv.status_code == 200

    def test_k8_cinq_sections_presentes(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/alertes')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')

        assert '1. Loyers non encaissés' in contenu
        assert '2. Paiements à vérifier' in contenu
        assert '3. Régularisations sans décompte' in contenu
        assert '4. Paiements aux tiers sans document' in contenu
        assert '5. Écarts de montant' in contenu

    def test_k8_filtre_societe_accepte(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_ALRT', 'SCI Alertes', 0)")
        rv = app_test.get('/comptabilite/alertes?id_societe=SOC_ALRT&annee=2026')
        assert rv.status_code == 200

class TestServiceAlertes:
    """Documentation retirée de la version publique."""

    def test_k9_loyers_non_encaisses_retourne_liste(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_alertes import loyers_non_encaisses
        result = loyers_non_encaisses(id_societe=None, annee=2026)
        assert isinstance(result, list)

    def test_k9_flux_non_rapproches_retourne_liste(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_alertes import flux_non_rapproches
        result = flux_non_rapproches(id_societe=None, annee=2026)
        assert isinstance(result, list)

    def test_k9_regul_sans_justificatif_retourne_liste(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_alertes import regul_sans_justificatif
        result = regul_sans_justificatif(id_societe=None, annee=2026)
        assert isinstance(result, list)

    def test_k9_paiements_tiers_sans_document_retourne_liste(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_alertes import paiements_tiers_sans_document
        result = paiements_tiers_sans_document(id_societe=None, annee=2026)
        assert isinstance(result, list)

    def test_k9_ecarts_de_montant_retourne_liste(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_alertes import ecarts_de_montant
        result = ecarts_de_montant(id_societe=None, annee=2026, tolerance_pct=0.05)
        assert isinstance(result, list)

    def test_k9_loyers_non_encaisses_detecte_un_impaye(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_alertes import loyers_non_encaisses
        from db.core import execute

        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_LNE', 'SCI LNE', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_LNE', 'SOC_LNE', '1 rue LNE', 30, 0)")
        execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte) "
                "VALUES ('LOC_LNE', 'Locataire LNE', 'BIEN_LNE')")

        execute(
            "INSERT OR IGNORE INTO flux_financiers "
            "(id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
            " charges_appelees, total_appele, "
            " total_encaisse_reel, statut_paiement, archive) "
            "VALUES ('FLX_LNE_2026_01', '2026-01', 'LOC_LNE', 100000, 0, 100000, 0, 'En attente', 0)"
        )
        result = loyers_non_encaisses(id_societe='SOC_LNE', annee=2026, limite_jours=30)
        assert any(r['id_flux'] == 'FLX_LNE_2026_01' for r in result), (
            f"Le flux impaye n'a pas ete detecte. Result : {result}"
        )

    def test_k9_loyers_non_encaisses_ignore_paye_complet(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_alertes import loyers_non_encaisses
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_LNE2', 'SCI LNE2', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_LNE2', 'SOC_LNE2', '2 rue LNE', 30, 0)")
        execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte) "
                "VALUES ('LOC_LNE2', 'Locataire LNE2', 'BIEN_LNE2')")
        execute(
            "INSERT OR IGNORE INTO flux_financiers "
            "(id_transaction, mois_facturation, id_locataire, total_appele, "
            " total_encaisse_reel, statut_paiement, archive) "
            "VALUES ('FLX_LNE2_2026_01', '2026-01', 'LOC_LNE2', 100000, 100000, 'Paye', 0)"
        )
        result = loyers_non_encaisses(id_societe='SOC_LNE2', annee=2026, limite_jours=30)
        assert not any(r['id_flux'] == 'FLX_LNE2_2026_01' for r in result), (
            "Un flux entièrement encaisse a été remonté à tort."
        )

    def test_k9_flux_non_rapproches_ignore_rapprochement_generique(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_alertes import flux_non_rapproches
        from db.core import execute

        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_FLX_RG', 'SCI Flux Rapproche', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_FLX_RG', 'SOC_FLX_RG', '1 rue Flux', 30, 0)")
        execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte) "
                "VALUES ('LOC_FLX_RG', 'Locataire Flux', 'BIEN_FLX_RG')")
        execute(
            "INSERT OR IGNORE INTO flux_financiers "
            "(id_transaction, mois_facturation, id_locataire, total_appele, "
            " total_encaisse_reel, statut_paiement, archive) "
            "VALUES ('FLX_RG_2026_01', '2026-01', 'LOC_FLX_RG', 100000, 100000, 'Partiel', 0)"
        )
        execute(
            "CREATE TABLE IF NOT EXISTS rapprochements ("
            " id_rapprochement INTEGER PRIMARY KEY AUTOINCREMENT,"
            " id_origine TEXT, type_origine TEXT, type_flux TEXT, id_flux TEXT,"
            " montant_centimes INTEGER DEFAULT 0, statut TEXT DEFAULT '', methode TEXT DEFAULT ''"
            ")"
        )
        execute(
            "INSERT INTO rapprochements "
            "(id_origine, type_origine, type_flux, id_flux, montant_centimes, statut, methode) "
            "VALUES ('FLX_RG_2026_01', 'flux_loyer_attendu', 'releve_bancaire', 'RB_ANY', 100000, 'rapproche_total', 'manuel')"
        )

        result = flux_non_rapproches(id_societe='SOC_FLX_RG', annee=2026)
        assert not any(r['id_flux'] == 'FLX_RG_2026_01' for r in result), result

class TestRouteRapprochementsListe:
    """Documentation retirée de la version publique."""

    def test_k10_route_http_200(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/rapprochements')
        assert rv.status_code == 200

    def test_k10_filtre_type_origine(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/rapprochements?type_origine=regularisation')
        assert rv.status_code == 200

    def test_k10_filtre_statut(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/rapprochements?statut=non_rapproche')
        assert rv.status_code == 200

    def test_k10_pagination_query_param(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/rapprochements?page=1')
        assert rv.status_code == 200

    def test_k10_rapprochements_affiche_flux_a_traiter_meme_si_liste_vide(self, app_test):
        from db.core import execute

        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_RAPPR_FLUX', 'SCI Rappro Flux', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_RAPPR_FLUX', 'SOC_RAPPR_FLUX', '2 rue Flux', 30, 0)")
        execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte) "
                "VALUES ('LOC_RAPPR_FLUX', 'Locataire Rappro', 'BIEN_RAPPR_FLUX')")
        execute(
            "INSERT OR IGNORE INTO flux_financiers "
            "(id_transaction, mois_facturation, id_locataire, total_appele, "
            " total_encaisse_reel, statut_paiement, archive) "
            "VALUES ('FLX_RAPPR_2026_01', '2026-01', 'LOC_RAPPR_FLUX', 110000, 110000, 'Partiel', 0)"
        )
        execute(
            "CREATE TABLE IF NOT EXISTS rapprochements ("
            " id_rapprochement INTEGER PRIMARY KEY AUTOINCREMENT,"
            " id_origine TEXT, type_origine TEXT, type_flux TEXT, id_flux TEXT,"
            " montant_centimes INTEGER DEFAULT 0, statut TEXT DEFAULT '', methode TEXT DEFAULT ''"
            ")"
        )

        rv = app_test.get('/comptabilite/rapprochements?id_societe=SOC_RAPPR_FLUX&annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert 'Flux a rapprocher' in contenu
        assert 'FLX_RAPPR_2026_01' in contenu
        assert '/rapprochement/flux_loyer_attendu/FLX_RAPPR_2026_01' in contenu
        assert 'Aucun rapprochement pour ce filtre.' in contenu

class TestDensificationLiens:
    """Documentation retirée de la version publique."""

    def test_k11_fil_ariane_present(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_K11', 'SCI K11', 0)")
        rv = app_test.get('/comptabilite/entite/SOC_K11?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert 'comptabilite/entite' in contenu
        assert 'Vue par entité' in contenu

class TestCorrectionDensificationLiens:
    """Documentation retirée de la version publique."""

    def _setup_societe_bien_locataire(self, id_societe, id_bien, id_locataire):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES (?, ?, 0)", (id_societe, f'SCI {id_societe}'))
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, "
                "surface_m2, archive) VALUES (?, ?, ?, 30, 0)",
                (id_bien, id_societe, f'1 rue {id_bien}'))
        execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, "
                "id_bien_affecte) VALUES (?, ?, ?)",
                (id_locataire, f'Locataire {id_locataire}', id_bien))

    def test_lien_locataire_section_a_present(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        self._setup_societe_bien_locataire('SOC_LIEN_LOC', 'BIEN_LIEN_LOC', 'LOC_LIEN_LOC')
        execute(
            "INSERT INTO regularisations_charges "
            "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
            " ecart, statut, statut_rapprochement, total_decompte_syndic) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('REG_LIEN_LOC', 2026, 'LOC_LIEN_LOC',
             100000, 120000, 20000, 'A régulariser', 'non_rapproche', 120000)
        )
        rv = app_test.get('/comptabilite/entite/SOC_LIEN_LOC?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert '/locataires/LOC_LIEN_LOC/modifier' in contenu, (
            "Lien vers la fiche locataire absent de la section A"
        )

    def test_lien_syndic_section_a_present(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        self._setup_societe_bien_locataire('SOC_LIEN_SYN', 'BIEN_LIEN_SYN', 'LOC_LIEN_SYN')
        execute("INSERT OR IGNORE INTO syndics (id_syndic, nom) VALUES (?, ?)",
                ('SYN_LIEN_A', 'Syndic Alpha'))
        execute(
            "INSERT INTO regularisations_charges "
            "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
            " ecart, statut, statut_rapprochement, total_decompte_syndic, id_syndic) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('REG_LIEN_SYN', 2026, 'LOC_LIEN_SYN',
             100000, 120000, 20000, 'A régulariser', 'non_rapproche', 120000, 'SYN_LIEN_A')
        )
        rv = app_test.get('/comptabilite/entite/SOC_LIEN_SYN?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert '/syndics/SYN_LIEN_A' in contenu, (
            "Lien vers la fiche syndic absent de la section A"
        )

    def test_lien_gestionnaire_section_a_present(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        self._setup_societe_bien_locataire('SOC_LIEN_GES', 'BIEN_LIEN_GES', 'LOC_LIEN_GES')
        execute("INSERT OR IGNORE INTO gestionnaires (id_gestionnaire, nom) VALUES (?, ?)",
                ('GES_LIEN_A', 'Gestionnaire Alpha'))
        execute(
            "INSERT INTO regularisations_charges "
            "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
            " ecart, statut, statut_rapprochement, total_decompte_syndic, id_gestionnaire) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('REG_LIEN_GES', 2026, 'LOC_LIEN_GES',
             100000, 120000, 20000, 'A régulariser', 'non_rapproche', 120000, 'GES_LIEN_A')
        )
        rv = app_test.get('/comptabilite/entite/SOC_LIEN_GES?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert '/gestionnaires/GES_LIEN_A' in contenu, (
            "Lien vers la fiche gestionnaire absent de la section A"
        )

    def test_lien_tiers_section_d_present(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute

        self._setup_societe_bien_locataire('SOC_LIEN_D', 'BIEN_LIEN_D', 'LOC_LIEN_D')

        execute("INSERT OR IGNORE INTO gestionnaires (id_gestionnaire, nom) VALUES (?, ?)",
                ('GES_LIEN_D', 'Gestionnaire D'))
        execute("INSERT OR IGNORE INTO syndics (id_syndic, nom) VALUES (?, ?)",
                ('SYN_LIEN_D', 'Syndic D'))
        execute("INSERT OR IGNORE INTO bien_gestionnaires "
                "(id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat) "
                "VALUES (?, ?, ?, ?)",
                ('BIEN_LIEN_D', 'GES_LIEN_D', '2026-01-01', ''))
        execute("INSERT OR IGNORE INTO bien_syndics "
                "(id_bien, id_syndic, date_debut, date_fin) "
                "VALUES (?, ?, ?, ?)",
                ('BIEN_LIEN_D', 'SYN_LIEN_D', '2026-01-01', ''))
        rv = app_test.get('/comptabilite/entite/SOC_LIEN_D?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert '/gestionnaires/GES_LIEN_D' in contenu, (
            "Lien vers la fiche gestionnaire absent de la section D"
        )
        assert '/syndics/SYN_LIEN_D' in contenu, (
            "Lien vers la fiche syndic absent de la section D"
        )

class TestNonRegressionMD5:
    """Documentation retirée de la version publique."""

    def test_k15_md5_inchange_apres_routes_p5_07n(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        def _md5(path):
            with open(path, 'rb') as f:
                return hashlib.md5(f.read()).hexdigest()

        rv0 = app_test.get('/comptabilite/')
        assert rv0.status_code == 200
        md5_avant = _md5(db_test)

        for url in ('/comptabilite/entite/',
                    '/comptabilite/alertes',
                    '/comptabilite/alertes?annee=2026',
                    '/comptabilite/rapprochements',
                    '/comptabilite/rapprochements?type_origine=regularisation',
                    '/comptabilite-controle'):
            rv = app_test.get(url)
            assert rv.status_code in (200, 302), (
                f"Route {url} renvoie {rv.status_code}, attendu 200 ou 302"
            )

        md5_apres = _md5(db_test)
        assert md5_avant == md5_apres, (
            f"K15 viole : la base a ete modifiee par les routes P5.07n.\n"
            f"  Avant : {md5_avant}\n"
            f"  Apres : {md5_apres}"
        )

class TestCorrectionP5_07n_2_DetailInline:
    """Documentation retirée de la version publique."""

    def _setup_societe_bien(self, id_societe, id_bien):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES (?, ?, 0)", (id_societe, f'SCI {id_societe}'))
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, "
                "surface_m2, archive) VALUES (?, ?, ?, 30, 0)",
                (id_bien, id_societe, f'1 rue {id_bien}'))

    def test_section_c_lignes_presentes_dans_synthese(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import _section_c_depenses_par_categorie
        from db.core import execute
        self._setup_societe_bien('SOC_C2_LIG', 'BIEN_C2_LIG')
        execute(
            "INSERT INTO depenses "
            "(id_depense, id_societe, id_bien, date_depense, categorie, "
            " libelle, montant, recuperable, archive) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            ('DEP_C2_1', 'SOC_C2_LIG', 'BIEN_C2_LIG', '2026-03-15',
             'Charges de copropriété', 'AF T1 2026', 50000, 0)
        )
        section_c = _section_c_depenses_par_categorie('SOC_C2_LIG', 2026)
        assert len(section_c) >= 1
        cat_af = next((c for c in section_c if c['code_categorie'] == 'AF_SYNDIC'), None)
        assert cat_af is not None, "Catégorie AF_SYNDIC manquante"
        assert 'lignes' in cat_af
        assert len(cat_af['lignes']) >= 1, "Detail `lignes` doit être non vide"
        ligne = cat_af['lignes'][0]

        for cle in ('id_depense', 'date_depense', 'libelle', 'fournisseur',
                    'id_bien', 'libelle_bien', 'recuperable', 'montant_centimes'):
            assert cle in ligne, f"Cle manquante dans ligne detail : {cle}"
        assert ligne['montant_centimes'] == 50000

    def test_section_c_libelles_legacy_corrects(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import _section_c_depenses_par_categorie
        from db.core import execute
        self._setup_societe_bien('SOC_C2_LEG', 'BIEN_C2_LEG')
        execute(
            "INSERT INTO depenses "
            "(id_depense, id_societe, id_bien, date_depense, categorie, "
            " libelle, montant, recuperable, archive) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            ('DEP_C2_LEG', 'SOC_C2_LEG', 'BIEN_C2_LEG', '2026-04-10',
             'Charges de copropriété', 'AF T2', 30000, 0)
        )
        section_c = _section_c_depenses_par_categorie('SOC_C2_LEG', 2026)
        cat_af = next((c for c in section_c if c['code_categorie'] == 'AF_SYNDIC'), None)
        assert cat_af is not None
        assert 'libelles_legacy' in cat_af
        assert 'Charges de copropriété' in cat_af['libelles_legacy'], (
            f"Libelle legacy 'Charges de copropriété' attendu, "
            f"trouvé : {cat_af['libelles_legacy']}"
        )

    def test_section_c_accordion_html_present(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        self._setup_societe_bien('SOC_C2_HTM', 'BIEN_C2_HTM')
        execute(
            "INSERT INTO depenses "
            "(id_depense, id_societe, id_bien, date_depense, categorie, "
            " libelle, montant, recuperable, archive) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            ('DEP_C2_HTM', 'SOC_C2_HTM', 'BIEN_C2_HTM', '2026-02-05',
             'Charges de copropriété', 'AF janvier', 25000, 0)
        )
        rv = app_test.get('/comptabilite/entite/SOC_C2_HTM?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')

        assert 'data-bs-toggle="collapse"' in contenu, (
            "Template Section C : l'accordion Bootstrap doit utiliser data-bs-toggle=\"collapse\""
        )
        assert 'sectionC_collapse_' in contenu, (
            "Template Section C : prefixe d'id d'accordion attendu"
        )

    def test_section_c_lien_voir_depenses_correct(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        from urllib.parse import quote
        self._setup_societe_bien('SOC_C2_LK', 'BIEN_C2_LK')
        execute(
            "INSERT INTO depenses "
            "(id_depense, id_societe, id_bien, date_depense, categorie, "
            " libelle, montant, recuperable, archive) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            ('DEP_C2_LK', 'SOC_C2_LK', 'BIEN_C2_LK', '2026-03-01',
             'Charges de copropriété', 'AF Q1', 40000, 0)
        )
        rv = app_test.get('/comptabilite/entite/SOC_C2_LK?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')

        legacy_encoded = quote('Charges de copropriété')
        assert f'categorie={legacy_encoded}' in contenu, (
            "Le bouton 'Voir dans Dépenses' doit passer le libelle legacy "
            "'Charges de copropriété' (urlencode), pas le libelle comptable AF_SYNDIC"
        )

        bad_encoded = quote('Appel de fonds syndic')
        assert f'categorie={bad_encoded}' not in contenu, (
            "Le bouton ne doit PAS passer le libelle comptable 'Appel de fonds syndic'"
        )

    def test_section_d_lignes_versements_gestionnaires(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import _section_d_paiements_tiers
        from db.core import execute
        self._setup_societe_bien('SOC_D2_VER', 'BIEN_D2_VER')
        execute("INSERT OR IGNORE INTO gestionnaires (id_gestionnaire, nom) VALUES (?, ?)",
                ('GES_D2_A', 'Gestionnaire Alpha'))
        execute("INSERT OR IGNORE INTO bien_gestionnaires "
                "(id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat) "
                "VALUES (?, ?, ?, ?)",
                ('BIEN_D2_VER', 'GES_D2_A', '2026-01-01', ''))
        execute(
            "INSERT INTO versements_gestionnaire "
            "(id_versement, id_bien, date_versement, periode_debut, periode_fin, "
            " honoraires_gestionnaire, montant_net_recu, gestionnaire_nom) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ('VER_D2_1', 'BIEN_D2_VER', '2026-02-15', '2026-01-01', '2026-01-31',
             5000, 95000, 'Gestionnaire Alpha')
        )
        section_d = _section_d_paiements_tiers('SOC_D2_VER', 2026)
        gests = section_d.get('gestionnaires', [])
        assert len(gests) >= 1
        ges = gests[0]
        assert 'lignes_versements' in ges
        assert len(ges['lignes_versements']) >= 1, (
            "Detail `lignes_versements` doit etre non vide pour un gestionnaire actif"
        )
        v = ges['lignes_versements'][0]
        for cle in ('id_versement', 'date_versement', 'id_bien',
                    'libelle_bien', 'honoraires_centimes', 'montant_net_recu_centimes'):
            assert cle in v, f"Cle manquante dans ligne versement : {cle}"
        assert v['honoraires_centimes'] == 5000
        assert v['montant_net_recu_centimes'] == 95000

    def test_section_d_accordion_paiements_syndics(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        self._setup_societe_bien('SOC_D2_SYN', 'BIEN_D2_SYN')
        execute("INSERT OR IGNORE INTO syndics (id_syndic, nom) VALUES (?, ?)",
                ('SYN_D2_A', 'Syndic Bravo'))
        execute("INSERT OR IGNORE INTO bien_syndics "
                "(id_bien, id_syndic, date_debut, date_fin) VALUES (?, ?, ?, ?)",
                ('BIEN_D2_SYN', 'SYN_D2_A', '2026-01-01', ''))
        execute(
            "INSERT INTO depenses "
            "(id_depense, id_societe, id_bien, date_depense, categorie, "
            " libelle, montant, recuperable, archive) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            ('DEP_D2_AF', 'SOC_D2_SYN', 'BIEN_D2_SYN', '2026-03-20',
             'Charges de copropriété', 'AF T1', 70000, 0)
        )
        rv = app_test.get('/comptabilite/entite/SOC_D2_SYN?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert 'sectionD_syn_collapse_' in contenu, (
            "Template Section D : prefixe d'id d'accordion syndic attendu"
        )
        assert 'data-bs-toggle="collapse"' in contenu
