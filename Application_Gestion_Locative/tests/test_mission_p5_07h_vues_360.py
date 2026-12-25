"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.gestionnaires import (
    get_locataires_par_gestionnaire,
    get_baux_actifs_par_gestionnaire,
    get_regularisations_par_gestionnaire,
    get_regularisations_par_bien,
)
from db.syndics import (
    get_locataires_par_syndic,
    get_regularisations_par_syndic,
)

@pytest.fixture
def contexte_360(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(database, 'DB_PATH', db_test)

    conn = sqlite3.connect(db_test)
    conn.execute("PRAGMA foreign_keys = OFF")

    conn.execute("""
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive)
        VALUES ('soc_360', 'SCI TEST 360', 'SCI IR', 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive)
        VALUES ('bien_360', 'soc_360', '1 rue du Test, 75001 Paris',
                'Appartement', 'Vide', 50.0, 90000, 8000, 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO gestionnaires
            (id_gestionnaire, nom, statut, date_creation)
        VALUES ('GES-TEST001', 'Agence Test 360', 'Actif', '2026-01-01T10:00:00')
    """)

    conn.execute("""
        INSERT OR IGNORE INTO bien_gestionnaires
            (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat, type_mandat)
        VALUES ('bien_360', 'GES-TEST001', '2026-01-01', '', 'gestion_locative')
    """)

    conn.execute("""
        INSERT OR IGNORE INTO syndics
            (id_syndic, nom, statut, date_creation)
        VALUES ('SYN-TEST001', 'Syndic Test 360', 'Actif', '2026-01-01T10:00:00')
    """)

    conn.execute("""
        INSERT OR IGNORE INTO bien_syndics
            (id_bien, id_syndic, date_debut, date_fin)
        VALUES ('bien_360', 'SYN-TEST001', '2026-01-01', '')
    """)

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, id_bien_affecte, identite_complete, statut_locataire,
             date_entree_bail, loyer_hc_bail, charges_bail, archive)
        VALUES ('LOC-TEST001', 'bien_360', 'Dupont Jean', 'Actif',
                '2026-02-01', 90000, 8000, 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO baux
            (id_locataire, version, type_bail, statut, date_debut)
        VALUES ('LOC-TEST001', 1, 'Nouveau', 'Actif', '2026-02-01')
    """)

    conn.execute("""
        INSERT OR IGNORE INTO regularisations_charges
            (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart,
             statut, archive)
        VALUES ('REG-TEST001', 2026, 'LOC-TEST001', 96000, 104000, -8000,
                'A regulariser', 0)
    """)

    conn.commit()
    conn.close()

    return {
        'id_gestionnaire': 'GES-TEST001',
        'id_syndic':       'SYN-TEST001',
        'id_bien':         'bien_360',
        'id_locataire':    'LOC-TEST001',
        'id_reg':          'REG-TEST001',
    }

class TestGetLocatairesParGestionnaire:
    """Documentation retirée de la version publique."""

    def test_retourne_locataire_du_bien_mandate(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_locataires_par_gestionnaire(contexte_360['id_gestionnaire'])
        assert len(rows) >= 1
        noms = [r['locataire_nom'] for r in rows]
        assert 'Dupont Jean' in noms

    def test_retourne_liste_vide_si_aucun_mandat(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_locataires_par_gestionnaire('GES-INEXISTANT')
        assert rows == []

    def test_champs_presents(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_locataires_par_gestionnaire(contexte_360['id_gestionnaire'])
        assert len(rows) >= 1
        r = rows[0]
        assert 'id_locataire' in r
        assert 'locataire_nom' in r
        assert 'bien_libelle' in r
        assert 'id_bien' in r
        assert 'statut_locataire' in r

class TestGetBauxActifsParGestionnaire:
    """Documentation retirée de la version publique."""

    def test_retourne_bail_actif(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_baux_actifs_par_gestionnaire(contexte_360['id_gestionnaire'])
        assert len(rows) >= 1
        noms = [r['locataire_nom'] for r in rows]
        assert 'Dupont Jean' in noms

    def test_retourne_liste_vide_si_aucun_mandat(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_baux_actifs_par_gestionnaire('GES-INEXISTANT')
        assert rows == []

    def test_champs_presents(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_baux_actifs_par_gestionnaire(contexte_360['id_gestionnaire'])
        assert len(rows) >= 1
        r = rows[0]
        assert 'id_bail' in r
        assert 'statut' in r
        assert 'locataire_nom' in r
        assert r['statut'] == 'Actif'

class TestGetRegularisationsParGestionnaire:
    """Documentation retirée de la version publique."""

    def test_retourne_regularisation(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_regularisations_par_gestionnaire(contexte_360['id_gestionnaire'])
        assert len(rows) >= 1
        ids = [r['id_reg'] for r in rows]
        assert 'REG-TEST001' in ids

    def test_retourne_liste_vide_si_aucun_mandat(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_regularisations_par_gestionnaire('GES-INEXISTANT')
        assert rows == []

    def test_champs_financiers_presents(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_regularisations_par_gestionnaire(contexte_360['id_gestionnaire'])
        r = next(r for r in rows if r['id_reg'] == 'REG-TEST001')
        assert r['annee'] == 2026
        assert r['charges_appelees'] == 96000
        assert r['charges_reelles'] == 104000
        assert r['ecart'] == -8000

class TestGetLocatairesParSyndic:
    """Documentation retirée de la version publique."""

    def test_retourne_locataire_du_bien_syndic(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_locataires_par_syndic(contexte_360['id_syndic'])
        assert len(rows) >= 1
        noms = [r['locataire_nom'] for r in rows]
        assert 'Dupont Jean' in noms

    def test_retourne_liste_vide_si_aucun_bien(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_locataires_par_syndic('SYN-INEXISTANT')
        assert rows == []

    def test_champs_presents(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_locataires_par_syndic(contexte_360['id_syndic'])
        assert len(rows) >= 1
        r = rows[0]
        assert 'id_locataire' in r
        assert 'locataire_nom' in r
        assert 'bien_libelle' in r
        assert 'statut_locataire' in r

class TestGetRegularisationsParSyndic:
    """Documentation retirée de la version publique."""

    def test_retourne_regularisation(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_regularisations_par_syndic(contexte_360['id_syndic'])
        assert len(rows) >= 1
        ids = [r['id_reg'] for r in rows]
        assert 'REG-TEST001' in ids

    def test_retourne_liste_vide_si_inexistant(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_regularisations_par_syndic('SYN-INEXISTANT')
        assert rows == []

class TestGetRegularisationsParBien:
    """Documentation retirée de la version publique."""

    def test_retourne_regularisation_pour_bien(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_regularisations_par_bien(contexte_360['id_bien'])
        assert len(rows) >= 1
        ids = [r['id_reg'] for r in rows]
        assert 'REG-TEST001' in ids

    def test_retourne_liste_vide_si_bien_inconnu(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_regularisations_par_bien('bien_inconnu')
        assert rows == []

    def test_champs_financiers_presents(self, contexte_360):
        """Documentation retirée de la version publique."""
        rows = get_regularisations_par_bien(contexte_360['id_bien'])
        r = next(r for r in rows if r['id_reg'] == 'REG-TEST001')
        assert r['annee'] == 2026
        assert r['locataire_nom'] == 'Dupont Jean'
        assert r['charges_appelees'] == 96000

class TestHTTPGestionnaireDetail:
    """Documentation retirée de la version publique."""

    def test_http_200_gestionnaire_avec_biens(self, app_test, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import db.core as db_core
        import database
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        monkeypatch.setattr(database, 'DB_PATH', db_test)

        conn = sqlite3.connect(db_test)
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("""
            INSERT OR IGNORE INTO gestionnaires
                (id_gestionnaire, nom, statut, date_creation)
            VALUES ('GES-HTTP01', 'Agence HTTP', 'Actif', '2026-01-01T10:00:00')
        """)
        conn.commit()
        conn.close()

        resp = app_test.get('/gestionnaires/GES-HTTP01')
        assert resp.status_code == 200

    def test_http_404_gestionnaire_inexistant(self, app_test):
        """Documentation retirée de la version publique."""
        resp = app_test.get('/gestionnaires/GES-INEXISTANT-999')
        assert resp.status_code == 404

    def test_html_contient_blocs_360(self, app_test, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import db.core as db_core
        import database
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        monkeypatch.setattr(database, 'DB_PATH', db_test)

        conn = sqlite3.connect(db_test)
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("""
            INSERT OR IGNORE INTO gestionnaires
                (id_gestionnaire, nom, statut, date_creation)
            VALUES ('GES-HTTP02', 'Agence HTML 360', 'Actif', '2026-01-01T10:00:00')
        """)
        conn.commit()
        conn.close()

        resp = app_test.get('/gestionnaires/GES-HTTP02')
        assert resp.status_code == 200
        html = resp.data.decode('utf-8', errors='replace')
        assert 'Locataires li' in html
        assert 'Baux actifs sur biens' in html
        assert 'gularisations de charges li' in html

class TestHTTPSyndicDetail:
    """Documentation retirée de la version publique."""

    def test_http_200_syndic_avec_biens(self, app_test, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import db.core as db_core
        import database
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        monkeypatch.setattr(database, 'DB_PATH', db_test)

        conn = sqlite3.connect(db_test)
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("""
            INSERT OR IGNORE INTO syndics
                (id_syndic, nom, statut, date_creation)
            VALUES ('SYN-HTTP01', 'Syndic HTTP', 'Actif', '2026-01-01T10:00:00')
        """)
        conn.commit()
        conn.close()

        resp = app_test.get('/syndics/SYN-HTTP01')
        assert resp.status_code == 200

    def test_http_404_syndic_inexistant(self, app_test):
        """Documentation retirée de la version publique."""
        resp = app_test.get('/syndics/SYN-INEXISTANT-999')
        assert resp.status_code == 404

    def test_html_contient_blocs_360(self, app_test, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import db.core as db_core
        import database
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        monkeypatch.setattr(database, 'DB_PATH', db_test)

        conn = sqlite3.connect(db_test)
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("""
            INSERT OR IGNORE INTO syndics
                (id_syndic, nom, statut, date_creation)
            VALUES ('SYN-HTTP02', 'Syndic HTML 360', 'Actif', '2026-01-01T10:00:00')
        """)
        conn.commit()
        conn.close()

        resp = app_test.get('/syndics/SYN-HTTP02')
        assert resp.status_code == 200
        html = resp.data.decode('utf-8', errors='replace')
        assert 'Locataires li' in html
        assert 'gularisations de charges li' in html

class TestHTTPBiensModifierVolet10:
    """Documentation retirée de la version publique."""

    def test_http_200_biens_modifier_avec_volet10(self, app_test, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import db.core as db_core
        import database
        monkeypatch.setattr(db_core, 'DB_PATH', db_test)
        monkeypatch.setattr(database, 'DB_PATH', db_test)

        conn = sqlite3.connect(db_test)
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("""
            INSERT OR IGNORE INTO societes
                (id_societe, nom_societe, forme_juridique, archive)
            VALUES ('soc_bien_v10', 'SCI V10', 'SCI IR', 0)
        """)
        conn.execute("""
            INSERT OR IGNORE INTO biens
                (id_bien, id_societe, adresse_complete, type_lot, regime_location,
                 surface_m2, loyer_hc_base, charges_base, archive)
            VALUES ('bien_v10', 'soc_bien_v10', '10 rue Volet 10',
                    'Appartement', 'Vide', 45.0, 80000, 6000, 0)
        """)
        conn.commit()
        conn.close()

        resp = app_test.get('/biens/bien_v10/modifier')
        assert resp.status_code == 200
        html = resp.data.decode('utf-8', errors='replace')
        assert 'accordion-regularisations' in html
        assert 'gularisations de charges' in html
