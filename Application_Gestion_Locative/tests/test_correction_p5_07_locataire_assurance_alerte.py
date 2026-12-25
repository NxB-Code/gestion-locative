"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database
from db import core as db_core
from db.alertes import get_alertes_attestation_assurance

@pytest.fixture
def db_assurance(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    donnees_dir = tmp_path / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")

    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)

    database.init_db()

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, statut_locataire,
             date_attestation_assurance)
        VALUES ('loc_sans_attest', 'Dupont Jean', 'Actif', '')
    """)

    date_expiree = (date.today() - timedelta(days=400)).isoformat()
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, statut_locataire,
             date_attestation_assurance)
        VALUES ('loc_attest_expiree', 'Martin Pierre', 'Actif', ?)
    """, (date_expiree,))

    date_valide = (date.today() - timedelta(days=30)).isoformat()
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, statut_locataire,
             date_attestation_assurance)
        VALUES ('loc_attest_valide', 'Durand Marie', 'Actif', ?)
    """, (date_valide,))

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, statut_locataire,
             date_attestation_assurance)
        VALUES ('loc_sorti', 'Bernard Paul', 'Sorti', '')
    """)

    conn.commit()
    conn.close()
    return db_path

class TestMigrationDateAttestationAssurance:
    """Documentation retirée de la version publique."""

    def test_migration_date_attestation_assurance(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        cols = [row[1] for row in conn.execute("PRAGMA table_info(locataires)").fetchall()]
        conn.close()
        assert 'date_attestation_assurance' in cols, (
            "La colonne date_attestation_assurance est absente de la table locataires"
        )

class TestAlerteAssuranceManquante:
    """Documentation retirée de la version publique."""

    def test_alerte_assurance_manquante(self, db_assurance):
        """Documentation retirée de la version publique."""
        alertes = get_alertes_attestation_assurance()
        id_cibles = {a['id_locataire'] for a in alertes if a['severite'] == 'critique'}
        assert 'loc_sans_attest' in id_cibles, (
            "Aucune alerte critique pour le locataire sans attestation d'assurance"
        )

    def test_alerte_manquante_lien_correct(self, db_assurance):
        """Documentation retirée de la version publique."""
        alertes = get_alertes_attestation_assurance()
        for a in alertes:
            if a['id_locataire'] == 'loc_sans_attest':
                assert a['lien'] == '/locataires/loc_sans_attest/modifier', (
                    f"Lien incorrect : {a['lien']}"
                )
                return
        pytest.fail("Alerte pour loc_sans_attest non trouvée")

    def test_locataire_sorti_pas_dalerte(self, db_assurance):
        """Documentation retirée de la version publique."""
        alertes = get_alertes_attestation_assurance()
        id_avec_alerte = {a['id_locataire'] for a in alertes}
        assert 'loc_sorti' not in id_avec_alerte, (
            "Alerte incorrecte générée pour un locataire sorti"
        )

class TestAlerteAssuranceExpiree:
    """Documentation retirée de la version publique."""

    def test_alerte_assurance_expiree(self, db_assurance):
        """Documentation retirée de la version publique."""
        alertes = get_alertes_attestation_assurance()
        id_cibles = {a['id_locataire'] for a in alertes if a['severite'] == 'avertissement'}
        assert 'loc_attest_expiree' in id_cibles, (
            "Aucun avertissement pour le locataire avec attestation expirée (> 12 mois)"
        )

    def test_alerte_expiree_message_contient_date(self, db_assurance):
        """Documentation retirée de la version publique."""
        alertes = get_alertes_attestation_assurance()
        for a in alertes:
            if a['id_locataire'] == 'loc_attest_expiree':
                assert 'dernière attestation' in a['message'], (
                    f"Le message ne mentionne pas la date : {a['message']}"
                )
                return
        pytest.fail("Alerte pour loc_attest_expiree non trouvée")

class TestAlerteAssuranceValide:
    """Documentation retirée de la version publique."""

    def test_alerte_assurance_valide(self, db_assurance):
        """Documentation retirée de la version publique."""
        alertes = get_alertes_attestation_assurance()
        id_avec_alerte = {a['id_locataire'] for a in alertes}
        assert 'loc_attest_valide' not in id_avec_alerte, (
            "Alerte incorrecte pour un locataire avec attestation valide (< 12 mois)"
        )
