"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sys

_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

class TestServiceSyntheseBien:
    """Documentation retirée de la version publique."""

    def _seed_minimum(self, id_societe='SOC_O1', id_bien='BIEN_O1'):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive) "
                "VALUES (?, 'SCI Test O', 'SCI IR', 0)", (id_societe,))
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES (?, ?, '12 rue Test', 35.0, 0)", (id_bien, id_societe))
        return id_societe, id_bien

    def test_k1_retour_dict_avec_7_sections(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import synthese_bien
        _, id_bien = self._seed_minimum()
        data = synthese_bien(id_bien, 2026)

        for cle in ('bien', 'societe', 'locataire', 'annee',
                    'A_revenus', 'B_charges', 'C_regularisations',
                    'D_documents', 'E_flux', 'F_solde'):
            assert cle in data, f"Cle manquante : {cle}"

        for cle in ('loyers_attendus', 'loyers_encaisses', 'ecart_loyer',
                    'provisions_attendues', 'provisions_encaissees',
                    'ecart_provisions', 'flux_lignes'):
            assert cle in data['A_revenus'], f"A_revenus.{cle} manquant"

        for cle in ('total_entrant_centimes', 'total_sortant_centimes', 'solde_centimes'):
            assert cle in data['F_solde'], f"F_solde.{cle} manquant"

    def test_k2_plancher_dec018_applique(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import synthese_bien
        _, id_bien = self._seed_minimum()
        data = synthese_bien(id_bien, 2020)

        assert data['annee'] == 2026

    def test_k3_safe_int_resilient_montants_none(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import synthese_bien
        _, id_bien = self._seed_minimum()
        data = synthese_bien(id_bien, 2026)

        assert isinstance(data['F_solde']['total_entrant_centimes'], int)
        assert isinstance(data['F_solde']['total_sortant_centimes'], int)
        assert isinstance(data['F_solde']['solde_centimes'], int)
        assert isinstance(data['A_revenus']['loyers_attendus'], int)

    def test_k4_bien_sans_locataire_pas_d_erreur(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import synthese_bien
        _, id_bien = self._seed_minimum(id_societe='SOC_O4', id_bien='BIEN_O4')
        data = synthese_bien(id_bien, 2026)
        assert data['bien'] is not None
        assert data['locataire'] is None

        assert data['A_revenus']['flux_lignes'] == []
        assert data['B_charges'] == []
        assert data['C_regularisations'] == []
        assert data['D_documents'] == []
        assert data['E_flux']['rapproches'] == []
        assert data['E_flux']['non_rapproches'] == []

        assert data['F_solde']['solde_centimes'] == 0

    def test_k4_bien_inexistant_retour_degrade(self, app_test):
        """Documentation retirée de la version publique."""
        from services.comptabilite_controle import synthese_bien
        data = synthese_bien('BIEN_INEXISTANT_XYZ', 2026)
        assert data['bien'] is None
        assert data['F_solde']['solde_centimes'] == 0

class TestRouteVueBien:
    """Documentation retirée de la version publique."""

    def test_k5_route_vue_bien_http_200(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_K5', 'SCI K5', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_K5', 'SOC_K5', '5 rue K5', 35.0, 0)")
        rv = app_test.get('/comptabilite/bien/BIEN_K5?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')

        assert 'BIEN_K5' in contenu
        assert '5 rue K5' in contenu

        assert 'Encaissé sur les loyers facturés de 2026' in contenu
        assert 'Total sortant' in contenu
        assert "Solde du bien sur l'année" in contenu

    def test_k6_route_hub_http_200(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/bien/')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert '<select name="id_bien"' in contenu
        assert 'Synthèse par bien' in contenu

    def test_k6_hub_redirige_vers_vue_si_id_bien(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_K6', 'SCI K6', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_K6', 'SOC_K6', '6 rue K6', 35.0, 0)")
        rv = app_test.get('/comptabilite/bien/?id_bien=BIEN_K6&annee=2026', follow_redirects=False)
        assert rv.status_code == 302
        assert 'BIEN_K6' in rv.location

    def test_k6_hub_affiche_id_bien_en_priorite(self, app_test):
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_K6P', 'SCI K6P', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_K6P', 'SOC_K6P', '6 bis rue K6', 35.0, 0)")
        rv = app_test.get('/comptabilite/bien/?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert 'BIEN_K6P - 6 bis rue K6' in contenu
        assert '<span class="d-block fw-semibold"><i class="bi bi-house-door me-1"></i>BIEN_K6P</span>' in contenu

class TestTemplateAccordion:
    """Documentation retirée de la version publique."""

    def test_k8_section_b_charges_accordion(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_K8', 'SCI K8', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_K8', 'SOC_K8', '8 rue K8', 35.0, 0)")
        execute("INSERT INTO depenses (id_societe, id_bien, date_depense, categorie, libelle, montant, archive) "
                "VALUES ('SOC_K8', 'BIEN_K8', '2026-03-15', 'Charges de copropriete', 'AF T1', 50000, 0)")
        rv = app_test.get('/comptabilite/bien/BIEN_K8?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')

        assert 'data-bs-toggle="collapse"' in contenu
        assert 'sectionB_collapse_' in contenu

    def test_k9_liens_systematiques_vers_fiches(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_K9', 'SCI K9', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_K9', 'SOC_K9', '9 rue K9', 35.0, 0)")
        execute("INSERT OR IGNORE INTO locataires "
                "(id_locataire, identite_complete, id_bien_affecte, "
                " date_entree_bail, date_expiration_bail, statut_locataire, archive) "
                "VALUES ('LOC_K9', 'TestK9', 'BIEN_K9', '2026-01-01', '2027-12-31', 'Actif', 0)")
        rv = app_test.get('/comptabilite/bien/BIEN_K9?annee=2026')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')

        assert '/biens/BIEN_K9/modifier' in contenu

        assert '/locataires/LOC_K9/modifier' in contenu

class TestSidebarEntreeBien:
    """Documentation retirée de la version publique."""

    def test_k10_hub_comptabilite_dans_sidebar(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite/')
        assert rv.status_code == 200

        from tests.test_arborescence_navigation_e4 import NavigationHTML
        ids = NavigationHTML(rv.data.decode('utf-8')).ids['arborescence']
        assert 'compta_hub' in ids, (
            "Entree unique du hub comptabilite absente du catalogue de navigation"
        )

    def test_k10_onglet_par_bien_accessible_depuis_le_hub(self, app_test):
        """Documentation retirée de la version publique."""
        rv = app_test.get('/comptabilite?onglet=par-bien')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')
        assert 'Par bien' in contenu

class TestLienDepuisFicheBien:
    """Documentation retirée de la version publique."""

    def test_k11_bouton_voir_comptabilite_present(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute
        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_K11', 'SCI K11', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_K11', 'SOC_K11', '11 rue K11', 35.0, 0)")
        rv = app_test.get('/biens/BIEN_K11/modifier')
        assert rv.status_code == 200
        contenu = rv.data.decode('utf-8')

        assert '/comptabilite/bien/BIEN_K11' in contenu
        assert 'Voir comptabilité de ce bien' in contenu

class TestNonRegression:
    """Documentation retirée de la version publique."""

    def test_k15_aucun_insert_update_delete_implicite(self, app_test):
        """Documentation retirée de la version publique."""
        from db.core import execute, fetchone

        execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                "VALUES ('SOC_K15', 'SCI K15', 0)")
        execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                "VALUES ('BIEN_K15', 'SOC_K15', '15 rue K15', 35.0, 0)")

        tables = ('biens', 'societes', 'locataires', 'flux_financiers',
                  'depenses', 'regularisations_charges', 'documents',
                  'rapprochements')

        def _counts():
            res = {}
            for t in tables:
                try:
                    row = fetchone(f"SELECT COUNT(*) AS n FROM {t}")
                    res[t] = dict(row).get('n', 0) if row else 0
                except Exception:
                    res[t] = 0
            return res

        avant = _counts()

        app_test.get('/comptabilite/bien/')
        app_test.get('/comptabilite/bien/BIEN_K15?annee=2026')
        app_test.get('/comptabilite/bien/?id_bien=BIEN_K15&annee=2026', follow_redirects=False)
        apres = _counts()
        assert avant == apres, (
            f"Mutation detectee sur tables sources : avant={avant}, apres={apres}. "
            f"Mission P5.07o doit etre 100% lecture seule."
        )
