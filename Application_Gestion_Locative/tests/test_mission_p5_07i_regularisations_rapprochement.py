"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
import tempfile
import shutil
import pytest
from datetime import date

_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

_LIGNE_ANCIENNE = {'loyer_hc_appele': None, 'charges_appelees': None}

def _creer_db_test(path: str) -> sqlite3.Connection:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE syndics (
            id_syndic TEXT PRIMARY KEY,
            nom TEXT DEFAULT '',
            statut TEXT DEFAULT 'Actif'
        );
        CREATE TABLE gestionnaires (
            id_gestionnaire TEXT PRIMARY KEY,
            nom TEXT DEFAULT '',
            statut TEXT DEFAULT 'Actif'
        );
        CREATE TABLE biens (
            id_bien TEXT PRIMARY KEY,
            adresse_complete TEXT DEFAULT '',
            statut_bien TEXT DEFAULT 'Loue'
        );
        CREATE TABLE locataires (
            id_locataire TEXT PRIMARY KEY,
            identite_complete TEXT DEFAULT '',
            statut_locataire TEXT DEFAULT 'Actif',
            id_bien_affecte TEXT DEFAULT ''
        );
        CREATE TABLE bien_syndics (
            id_bien TEXT,
            id_syndic TEXT,
            date_debut TEXT DEFAULT '',
            date_fin TEXT DEFAULT ''
        );
        CREATE TABLE bien_gestionnaires (
            id_bien TEXT,
            id_gestionnaire TEXT,
            date_debut_mandat TEXT DEFAULT '',
            date_fin_mandat TEXT DEFAULT ''
        );
        CREATE TABLE regularisations_charges (
            id_reg TEXT PRIMARY KEY NOT NULL,
            annee INTEGER DEFAULT 0,
            id_locataire TEXT,
            charges_appelees INTEGER DEFAULT 0,
            charges_reelles INTEGER DEFAULT 0,
            ecart INTEGER DEFAULT 0,
            statut TEXT DEFAULT 'A regulariser',
            date_reg TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            date_envoi_decompte TEXT DEFAULT '',
            total_decompte_syndic INTEGER DEFAULT 0,
            chemin_decompte_syndic TEXT DEFAULT '',
            archive INTEGER DEFAULT 0,
            date_archive TEXT DEFAULT '',
            id_syndic TEXT NULL,
            id_gestionnaire TEXT NULL,
            statut_rapprochement TEXT DEFAULT 'non_rapproche'
        );
        CREATE TABLE rapprochements (
            id_rapprochement INTEGER PRIMARY KEY AUTOINCREMENT,
            id_origine TEXT NOT NULL,
            type_flux TEXT NOT NULL,
            id_flux TEXT NOT NULL,
            montant_centimes INTEGER NOT NULL DEFAULT 0,
            statut TEXT NOT NULL DEFAULT 'rapprochement_propose',
            methode TEXT NOT NULL DEFAULT 'manuel',
            score_confiance INTEGER DEFAULT 0,
            notes TEXT DEFAULT '',
            date_rapprochement TEXT DEFAULT '',
            UNIQUE (id_origine, type_flux, id_flux)
        );
        CREATE TABLE flux_financiers (
            id_transaction TEXT PRIMARY KEY,
            mois_facturation TEXT DEFAULT '',
            id_locataire TEXT DEFAULT '',
            total_appele INTEGER DEFAULT 0,
            notes_paiement TEXT DEFAULT '',
            numero_quittance TEXT DEFAULT '',
            archive INTEGER DEFAULT 0
        );
        CREATE TABLE depenses (
            id_depense TEXT PRIMARY KEY,
            date_depense TEXT DEFAULT '',
            libelle TEXT DEFAULT '',
            montant INTEGER DEFAULT 0,
            fournisseur TEXT DEFAULT '',
            reference TEXT DEFAULT '',
            id_bien TEXT DEFAULT '',
            archive INTEGER DEFAULT 0
        );
        CREATE TABLE releve_bancaire (
            id_ligne TEXT PRIMARY KEY,
            date_operation TEXT DEFAULT '',
            libelle TEXT DEFAULT '',
            montant INTEGER DEFAULT 0,
            reference_banque TEXT DEFAULT ''
        );
        CREATE TABLE versements_gestionnaire (
            id_versement TEXT PRIMARY KEY,
            date_versement TEXT DEFAULT '',
            montant_net_recu INTEGER DEFAULT 0,
            gestionnaire_nom TEXT DEFAULT '',
            id_bien TEXT DEFAULT ''
        );
        CREATE TABLE quittances_importees (
            id_quittance_importee TEXT PRIMARY KEY,
            mois_couvert TEXT DEFAULT '',
            montant_total INTEGER DEFAULT 0,
            emetteur TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            numero_externe TEXT DEFAULT '',
            id_bien TEXT DEFAULT ''
        );
    """)
    conn.commit()
    return conn

@pytest.fixture
def db_test(tmp_path):
    """Documentation retirée de la version publique."""
    db_path = str(tmp_path / 'test_p5_07i.db')
    conn = _creer_db_test(db_path)
    yield conn, db_path
    conn.close()

def _insert_fixtures_base(conn):
    """Documentation retirée de la version publique."""
    conn.executescript("""
        INSERT INTO syndics VALUES ('SYN-00000001', 'Syndic Tamarix', 'Actif');
        INSERT INTO gestionnaires VALUES ('GES-00000001', 'Gestionnaire Dupont', 'Actif');
        INSERT INTO biens VALUES ('BIEN-001', '1 rue de la Paix', 'Loue');
        INSERT INTO locataires VALUES ('LOC-001', 'Martin Jean', 'Actif', 'BIEN-001');
        INSERT INTO bien_syndics VALUES ('BIEN-001', 'SYN-00000001', '2026-01-01', '');
        INSERT INTO bien_gestionnaires VALUES ('BIEN-001', 'GES-00000001', '2026-01-01', '');
        INSERT INTO regularisations_charges (id_reg, annee, id_locataire, total_decompte_syndic,
            charges_appelees, charges_reelles, ecart, statut_rapprochement)
            VALUES ('REG-2026-LOC-001', 2026, 'LOC-001', 120000, 100000, 120000, 20000, 'non_rapproche');
    """)
    conn.commit()

class TestInsertRegulSyndicGestionnaire:
    """Documentation retirée de la version publique."""

    def test_insert_avec_syndic(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        conn.execute("""
            INSERT INTO regularisations_charges
                (id_reg, annee, id_locataire, total_decompte_syndic, id_syndic, statut_rapprochement)
            VALUES ('REG-T1', 2026, 'LOC-001', 50000, 'SYN-00000001', 'non_rapproche')
        """)
        conn.commit()
        row = conn.execute("SELECT id_syndic FROM regularisations_charges WHERE id_reg = 'REG-T1'").fetchone()
        assert row is not None
        assert row['id_syndic'] == 'SYN-00000001'

    def test_insert_avec_gestionnaire(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        conn.execute("""
            INSERT INTO regularisations_charges
                (id_reg, annee, id_locataire, total_decompte_syndic, id_gestionnaire, statut_rapprochement)
            VALUES ('REG-T2', 2026, 'LOC-001', 50000, 'GES-00000001', 'non_rapproche')
        """)
        conn.commit()
        row = conn.execute("SELECT id_gestionnaire FROM regularisations_charges WHERE id_reg = 'REG-T2'").fetchone()
        assert row is not None
        assert row['id_gestionnaire'] == 'GES-00000001'

class TestGetRegulParSyndic:
    """Documentation retirée de la version publique."""

    def test_retourne_reguls_du_syndic(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test

        conn.execute("""
            INSERT INTO regularisations_charges
                (id_reg, annee, id_locataire, total_decompte_syndic, id_syndic, statut_rapprochement)
            VALUES ('REG-S1', 2026, 'LOC-001', 50000, 'SYN-00000001', 'non_rapproche')
        """)

        conn.execute("""
            INSERT INTO regularisations_charges
                (id_reg, annee, id_locataire, total_decompte_syndic, id_syndic, statut_rapprochement)
            VALUES ('REG-S2', 2026, 'LOC-001', 50000, 'SYN-99999999', 'non_rapproche')
        """)
        conn.commit()
        rows = conn.execute(
            "SELECT id_reg FROM regularisations_charges WHERE id_syndic = ?",
            ('SYN-00000001',)
        ).fetchall()
        ids = [r['id_reg'] for r in rows]
        assert 'REG-S1' in ids
        assert 'REG-S2' not in ids

class TestInsertRapprochement:
    """Documentation retirée de la version publique."""

    def test_insert_ok(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        _insert_fixtures_base(conn)
        conn.execute("""
            INSERT INTO rapprochements
                (id_origine, type_flux, id_flux, montant_centimes, statut, methode)
            VALUES ('REG-2026-LOC-001', 'flux_financier', 'TRX-001', 120000, 'rapprochement_propose', 'manuel')
        """)
        conn.commit()
        row = conn.execute(
            "SELECT * FROM rapprochements WHERE id_origine = 'REG-2026-LOC-001'"
        ).fetchone()
        assert row is not None
        assert row['montant_centimes'] == 120000

    def test_unique_constraint_violation(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        _insert_fixtures_base(conn)
        conn.execute("""
            INSERT INTO rapprochements
                (id_origine, type_flux, id_flux, montant_centimes, statut, methode)
            VALUES ('REG-2026-LOC-001', 'flux_financier', 'TRX-DUPE', 100, 'rapprochement_propose', 'manuel')
        """)
        conn.commit()
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO rapprochements
                    (id_origine, type_flux, id_flux, montant_centimes, statut, methode)
                VALUES ('REG-2026-LOC-001', 'flux_financier', 'TRX-DUPE', 200, 'rapprochement_propose', 'manuel')
            """)

class TestCalculerStatutConsolideTotalTest:
    """Documentation retirée de la version publique."""

    def test_rapproche_total_dans_tolerance(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        _insert_fixtures_base(conn)

        conn.execute("""
            INSERT INTO rapprochements
                (id_origine, type_flux, id_flux, montant_centimes, statut, methode)
            VALUES ('REG-2026-LOC-001', 'depense', 'DEP-001', 120000, 'rapproche_total', 'manuel')
        """)
        conn.commit()

        lignes = conn.execute(
            "SELECT statut, montant_centimes FROM rapprochements WHERE id_origine = 'REG-2026-LOC-001'"
        ).fetchall()
        regul = conn.execute(
            "SELECT total_decompte_syndic FROM regularisations_charges WHERE id_reg = 'REG-2026-LOC-001'"
        ).fetchone()

        lignes_validees = [l for l in lignes if l['statut'] not in ('rapprochement_propose', 'ignore')]
        total = regul['total_decompte_syndic']
        somme = sum(l['montant_centimes'] for l in lignes_validees)
        ecart_relatif = abs(total - somme) / max(total, 1)

        assert ecart_relatif <= 0.02, f"Ecart relatif {ecart_relatif} devrait etre <= 0.02"

        assert somme == 120000
        assert ecart_relatif == 0.0

class TestCalculerStatutConsolidePartiel:
    """Documentation retirée de la version publique."""

    def test_rapproche_partiel_si_somme_inferieure(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        _insert_fixtures_base(conn)

        conn.execute("""
            INSERT INTO rapprochements
                (id_origine, type_flux, id_flux, montant_centimes, statut, methode)
            VALUES ('REG-2026-LOC-001', 'depense', 'DEP-002', 60000, 'rapproche_partiel', 'manuel')
        """)
        conn.commit()

        lignes = conn.execute(
            "SELECT statut, montant_centimes FROM rapprochements WHERE id_origine = 'REG-2026-LOC-001'"
        ).fetchall()
        regul = conn.execute(
            "SELECT total_decompte_syndic FROM regularisations_charges WHERE id_reg = 'REG-2026-LOC-001'"
        ).fetchone()

        lignes_validees = [l for l in lignes if l['statut'] not in ('rapprochement_propose', 'ignore')]
        total = regul['total_decompte_syndic']
        somme = sum(l['montant_centimes'] for l in lignes_validees)
        ecart_relatif = abs(total - somme) / max(total, 1)

        assert somme < total
        assert ecart_relatif > 0.02

class TestCalculerStatutConsolideEcart:
    """Documentation retirée de la version publique."""

    def test_ecart_a_verifier_si_somme_superieure(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        _insert_fixtures_base(conn)

        conn.execute("""
            INSERT INTO rapprochements
                (id_origine, type_flux, id_flux, montant_centimes, statut, methode)
            VALUES ('REG-2026-LOC-001', 'flux_financier', 'TRX-BIG', 200000, 'rapproche_total', 'manuel')
        """)
        conn.commit()

        regul = conn.execute(
            "SELECT total_decompte_syndic FROM regularisations_charges WHERE id_reg = 'REG-2026-LOC-001'"
        ).fetchone()
        lignes_validees = conn.execute(
            "SELECT montant_centimes FROM rapprochements "
            "WHERE id_origine = 'REG-2026-LOC-001' AND statut NOT IN ('rapprochement_propose', 'ignore')"
        ).fetchall()

        total = regul['total_decompte_syndic']
        somme = sum(l['montant_centimes'] for l in lignes_validees)
        assert somme > total

class TestProposerRapprochementsAutoMatch:
    """Documentation retirée de la version publique."""

    def test_scoring_montant_match(self, db_test):
        """Documentation retirée de la version publique."""
        from db.rapprochement_regularisation import calculer_score, _extraire_montant_centimes

        regul = {
            'id_reg': 'REG-TEST',
            'total_decompte_syndic': 120000,
            'date_envoi_decompte': '2026-03-15',
            'id_locataire': 'LOC-001',
            'id_syndic': None,
            'id_gestionnaire': None,
        }

        flux = {
            **_LIGNE_ANCIENNE,
            'id_transaction': 'TRX-MATCH',
            'mois_facturation': '2026-03',
            'total_appele': 120000,
            'notes_paiement': '',
            'numero_quittance': '',
        }
        score = calculer_score(regul, flux, 'flux_financier')

        assert score >= 40, f"Score montant attendu >= 40, obtenu {score}"

    def test_scoring_montant_ecart_2pct_accepte(self, db_test):
        """Documentation retirée de la version publique."""
        from db.rapprochement_regularisation import calculer_score

        regul = {
            'id_reg': 'REG-TEST2',
            'total_decompte_syndic': 100000,
            'date_envoi_decompte': '',
            'id_locataire': 'LOC-001',
            'id_syndic': None,
            'id_gestionnaire': None,
        }

        flux = {
            **_LIGNE_ANCIENNE,
            'id_transaction': 'TRX-TOL',
            'mois_facturation': '2026-01',
            'total_appele': 101000,
            'notes_paiement': '',
            'numero_quittance': '',
        }
        score = calculer_score(regul, flux, 'flux_financier')
        assert score >= 40, f"Score attendu >= 40 (dans la tolerance 2%), obtenu {score}"

class TestProposerRapprochementsAutoSansMatch:
    """Documentation retirée de la version publique."""

    def test_scoring_montant_tres_different(self, db_test):
        """Documentation retirée de la version publique."""
        from db.rapprochement_regularisation import calculer_score

        regul = {
            'id_reg': 'REG-NOMATCH',
            'total_decompte_syndic': 100000,
            'date_envoi_decompte': '2026-01-01',
            'id_locataire': 'LOC-001',
            'id_syndic': None,
            'id_gestionnaire': None,
        }

        flux = {
            **_LIGNE_ANCIENNE,
            'id_transaction': 'TRX-FAR',
            'mois_facturation': '2026-01',
            'total_appele': 500000,
            'notes_paiement': '',
            'numero_quittance': '',
        }
        score = calculer_score(regul, flux, 'flux_financier')
        assert score == 0 or score < 40, f"Score attendu < 40 (hors tolerance), obtenu {score}"

class TestSupprimerRapprochement:
    """Documentation retirée de la version publique."""

    def test_suppression_ne_modifie_pas_flux(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        _insert_fixtures_base(conn)

        conn.execute("""
            INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, total_appele)
            VALUES ('TRX-INTACT', '2026-03', 'LOC-001', 120000)
        """)

        conn.execute("""
            INSERT INTO rapprochements
                (id_origine, type_flux, id_flux, montant_centimes, statut, methode)
            VALUES ('REG-2026-LOC-001', 'flux_financier', 'TRX-INTACT', 120000, 'rapproche_total', 'manuel')
        """)
        conn.commit()

        id_rappr = conn.execute(
            "SELECT id_rapprochement FROM rapprochements WHERE id_flux = 'TRX-INTACT'"
        ).fetchone()['id_rapprochement']

        conn.execute(
            "DELETE FROM rapprochements WHERE id_rapprochement = ?",
            (id_rappr,)
        )
        conn.commit()

        flux = conn.execute(
            "SELECT * FROM flux_financiers WHERE id_transaction = 'TRX-INTACT'"
        ).fetchone()
        assert flux is not None
        assert flux['total_appele'] == 120000

        rappr = conn.execute(
            "SELECT * FROM rapprochements WHERE id_rapprochement = ?",
            (id_rappr,)
        ).fetchone()
        assert rappr is None

class TestSchemaMigration:
    """Documentation retirée de la version publique."""

    def test_colonnes_fk_presentes(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        cols = [r[1] for r in conn.execute("PRAGMA table_info(regularisations_charges)").fetchall()]
        assert 'id_syndic' in cols, "Colonne id_syndic manquante"
        assert 'id_gestionnaire' in cols, "Colonne id_gestionnaire manquante"
        assert 'statut_rapprochement' in cols, "Colonne statut_rapprochement manquante"

    def test_table_rapprochement_existe(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()]
        assert 'rapprochements' in tables

    def test_colonnes_rapprochement_ok(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        cols = [r[1] for r in conn.execute(
            "PRAGMA table_info(rapprochements)"
        ).fetchall()]
        for col in ['id_rapprochement', 'id_origine', 'type_flux', 'id_flux',
                    'montant_centimes', 'statut', 'methode', 'score_confiance',
                    'notes', 'date_rapprochement']:
            assert col in cols, f"Colonne {col} manquante dans rapprochements"

class TestStatutNonRapproche:
    """Documentation retirée de la version publique."""

    def test_non_rapproche_sans_ligne(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        _insert_fixtures_base(conn)
        nb = conn.execute(
            "SELECT COUNT(*) FROM rapprochements WHERE id_origine = 'REG-2026-LOC-001'"
        ).fetchone()[0]
        assert nb == 0

        statut = conn.execute(
            "SELECT statut_rapprochement FROM regularisations_charges WHERE id_reg = 'REG-2026-LOC-001'"
        ).fetchone()['statut_rapprochement']
        assert statut == 'non_rapproche'

class TestAutoFillTiers:
    """Documentation retirée de la version publique."""

    def test_auto_fill_retourne_syndic_du_bien(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        _insert_fixtures_base(conn)

        syndic = conn.execute(
            "SELECT id_syndic FROM bien_syndics WHERE id_bien = 'BIEN-001' AND date_fin = ''",
        ).fetchone()
        assert syndic is not None
        assert syndic['id_syndic'] == 'SYN-00000001'

    def test_auto_fill_retourne_gestionnaire_du_bien(self, db_test):
        """Documentation retirée de la version publique."""
        conn, _ = db_test
        _insert_fixtures_base(conn)
        gestionnaire = conn.execute(
            "SELECT id_gestionnaire FROM bien_gestionnaires WHERE id_bien = 'BIEN-001' AND date_fin_mandat = ''",
        ).fetchone()
        assert gestionnaire is not None
        assert gestionnaire['id_gestionnaire'] == 'GES-00000001'

class TestGetAutoFillTiersPourBien:
    """Documentation retirée de la version publique."""

    @pytest.fixture
    def db_isole(self, tmp_path, monkeypatch):
        """Documentation retirée de la version publique."""
        from db import core as db_core

        db_path = str(tmp_path / 'test_auto_fill.db')
        _creer_db_test(db_path)
        monkeypatch.setattr(db_core, 'DB_PATH', db_path)
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        yield conn, db_path
        conn.close()

    def test_bien_avec_syndic_et_gestionnaire_actifs(self, db_isole):
        """Documentation retirée de la version publique."""
        from db.rapprochement_regularisation import get_auto_fill_tiers_pour_bien

        conn, _ = db_isole
        _insert_fixtures_base(conn)

        result = get_auto_fill_tiers_pour_bien('BIEN-001')

        assert result['id_syndic'] == 'SYN-00000001'
        assert result['id_gestionnaire'] == 'GES-00000001'

    def test_bien_sans_syndic_ni_gestionnaire(self, db_isole):
        """Documentation retirée de la version publique."""
        from db.rapprochement_regularisation import get_auto_fill_tiers_pour_bien

        conn, _ = db_isole

        conn.execute("INSERT INTO biens VALUES ('BIEN-ORPHELIN', '0 rue Vide', 'Loue')")
        conn.commit()

        result = get_auto_fill_tiers_pour_bien('BIEN-ORPHELIN')

        assert result == {'id_syndic': '', 'id_gestionnaire': ''}

    def test_bien_avec_mandat_ferme_plus_mandat_ouvert(self, db_isole):
        """Documentation retirée de la version publique."""
        from db.rapprochement_regularisation import get_auto_fill_tiers_pour_bien

        conn, _ = db_isole
        conn.executescript("""
            INSERT INTO syndics VALUES ('SYN-X', 'Syndic X', 'Actif');
            INSERT INTO gestionnaires VALUES ('GES-FERME', 'Gestionnaire Ferme', 'Actif');
            INSERT INTO gestionnaires VALUES ('GES-OUVERT', 'Gestionnaire Ouvert', 'Actif');
            INSERT INTO biens VALUES ('BIEN-MULTI', '2 rue Multi', 'Loue');
            INSERT INTO bien_syndics VALUES ('BIEN-MULTI', 'SYN-X', '2026-01-01', '');
            INSERT INTO bien_gestionnaires VALUES ('BIEN-MULTI', 'GES-FERME', '2026-01-01', '2026-03-31');
            INSERT INTO bien_gestionnaires VALUES ('BIEN-MULTI', 'GES-OUVERT', '2026-04-01', '');
        """)
        conn.commit()

        result = get_auto_fill_tiers_pour_bien('BIEN-MULTI')

        assert result['id_gestionnaire'] == 'GES-OUVERT'
        assert result['id_syndic'] == 'SYN-X'

class TestScoringDate:
    """Documentation retirée de la version publique."""

    def test_date_dans_30j_ajoute_25pts(self, db_test):
        """Documentation retirée de la version publique."""
        from db.rapprochement_regularisation import calculer_score

        regul = {
            'id_reg': 'REG-DATE',
            'total_decompte_syndic': 0,
            'date_envoi_decompte': '2026-03-01',
            'id_locataire': 'LOC-001',
            'id_syndic': None,
            'id_gestionnaire': None,
        }
        flux = {
            **_LIGNE_ANCIENNE,
            'id_transaction': 'TRX-DATE',
            'mois_facturation': '2026-03',
            'total_appele': 0,
            'notes_paiement': '',
            'numero_quittance': '',
        }
        score = calculer_score(regul, flux, 'flux_financier')
        assert score >= 25, f"Score attendu >= 25 (date dans 30j), obtenu {score}"

    def test_date_hors_90j_ajoute_0pt(self, db_test):
        """Documentation retirée de la version publique."""
        from db.rapprochement_regularisation import calculer_score

        regul = {
            'id_reg': 'REG-DATE2',
            'total_decompte_syndic': 0,
            'date_envoi_decompte': '2026-01-01',
            'id_locataire': 'LOC-001',
            'id_syndic': None,
            'id_gestionnaire': None,
        }
        flux = {
            **_LIGNE_ANCIENNE,
            'id_transaction': 'TRX-DATE2',
            'mois_facturation': '2026-06',
            'total_appele': 0,
            'notes_paiement': '',
            'numero_quittance': '',
        }
        score = calculer_score(regul, flux, 'flux_financier')

        assert score == 0, f"Score attendu 0 (hors 90j, pas de montant), obtenu {score}"

if __name__ == '__main__':
    pytest.main([__file__, '-v'])
