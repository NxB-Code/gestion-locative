"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database
from db import core as db_core
from db.core import _migrer_adresses_structurees
from db.alertes import get_toutes_alertes

@pytest.fixture
def db_doublon_alerte(tmp_path, monkeypatch):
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
             date_attestation_assurance, assurance_attestation_ok,
             assurance_nom, assurance_date_fin)
        VALUES ('loc_doublon_test', 'MARTIN Alain', 'Actif', '', 0, '', '')
    """)

    conn.commit()
    conn.close()
    return db_path

@pytest.fixture
def db_adresses(tmp_path, monkeypatch):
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
        INSERT OR IGNORE INTO biens
            (id_bien, adresse_complete,
             adresse_numero_rue, adresse_code_postal, adresse_ville,
             surface_m2)
        VALUES ('bien_adresse_test',
                '12 rue des Lilas, 75020 Paris', '', '', '', 30.0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, adresse_complete,
             adresse_numero_rue, adresse_code_postal, adresse_ville,
             surface_m2)
        VALUES ('bien_deja_migre',
                '5 Rue Des Exemples, 99100 Villefictive',
                '5 Rue Des Exemples', '99100', 'Villefictive', 45.0)
    """)

    conn.commit()
    conn.close()
    return db_path

class TestPasDeDoublonAlerteAssurance:
    """Documentation retirée de la version publique."""

    def test_pas_de_doublon_alerte_assurance(self, db_doublon_alerte):
        """Documentation retirée de la version publique."""
        toutes = get_toutes_alertes()
        lien_attendu = '/locataires/loc_doublon_test/modifier'

        alertes_assurance = [
            a for a in toutes
            if a.get('lien') == lien_attendu
            and (
                str(a.get('message', '')).startswith('Assurance habitation')
                or str(a.get('message', '')).startswith('Assurance locataire')
            )
        ]

        assert len(alertes_assurance) >= 1, (
            "Aucune alerte assurance/attestation trouvée pour loc_doublon_test — "
            "get_alertes_attestation_assurance() devrait en générer une"
        )
        assert len(alertes_assurance) == 1, (
            f"Doublon détecté : {len(alertes_assurance)} alertes assurance trouvées pour "
            f"loc_doublon_test, attendu exactement 1. "
            f"Alertes : {[a.get('message') for a in alertes_assurance]}"
        )

class TestMigrationAdressesStructurees:
    """Documentation retirée de la version publique."""

    def test_migration_adresses_structurees(self, db_adresses):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_adresses)
        conn.row_factory = sqlite3.Row

        _migrer_adresses_structurees(conn)
        conn.commit()

        row = conn.execute(
            "SELECT adresse_numero_rue, adresse_code_postal, adresse_ville "
            "FROM biens WHERE id_bien = 'bien_adresse_test'"
        ).fetchone()
        conn.close()

        assert row is not None, "Le bien 'bien_adresse_test' n'a pas été trouvé"
        assert row['adresse_numero_rue'] == '12 rue des Lilas', (
            f"adresse_numero_rue incorrect : {row['adresse_numero_rue']!r}"
        )
        assert row['adresse_code_postal'] == '75020', (
            f"adresse_code_postal incorrect : {row['adresse_code_postal']!r}"
        )
        assert row['adresse_ville'] == 'Paris', (
            f"adresse_ville incorrect : {row['adresse_ville']!r}"
        )

    def test_migration_idempotente_ne_modifie_pas_bien_deja_migre(self, db_adresses):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_adresses)
        conn.row_factory = sqlite3.Row

        _migrer_adresses_structurees(conn)
        conn.commit()

        row = conn.execute(
            "SELECT adresse_numero_rue, adresse_code_postal, adresse_ville "
            "FROM biens WHERE id_bien = 'bien_deja_migre'"
        ).fetchone()
        conn.close()

        assert row['adresse_numero_rue'] == '5 Rue Des Exemples', (
            "Le bien déjà migré ne devrait pas avoir été modifié"
        )
        assert row['adresse_code_postal'] == '99100'
        assert row['adresse_ville'] == 'Villefictive'

    def test_migration_adresse_complete_inchangee(self, db_adresses):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_adresses)
        conn.row_factory = sqlite3.Row

        adr_avant = conn.execute(
            "SELECT adresse_complete FROM biens WHERE id_bien = 'bien_adresse_test'"
        ).fetchone()['adresse_complete']

        _migrer_adresses_structurees(conn)
        conn.commit()

        adr_apres = conn.execute(
            "SELECT adresse_complete FROM biens WHERE id_bien = 'bien_adresse_test'"
        ).fetchone()['adresse_complete']
        conn.close()

        assert adr_avant == adr_apres, (
            f"adresse_complete a été modifiée : {adr_avant!r} → {adr_apres!r}"
        )
