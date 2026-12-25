"""Documentation retirée de la version publique."""
import os
import sys
import sqlite3
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database
from db import core as db_core
import db.alertes as alertes_module
from db.alertes import get_toutes_alertes

def test_helpers_accessibles_au_niveau_module():
    """Documentation retirée de la version publique."""

    assert callable(getattr(alertes_module, '_lien_fiche_locataire', None)), (
        "_lien_fiche_locataire n'est pas accessible au niveau module"
    )
    assert callable(getattr(alertes_module, '_lien_fiche_bien', None)), (
        "_lien_fiche_bien n'est pas accessible au niveau module"
    )
    assert callable(getattr(alertes_module, '_lien_fiche_societe', None)), (
        "_lien_fiche_societe n'est pas accessible au niveau module"
    )
    assert callable(getattr(alertes_module, '_normaliser_id', None)), (
        "_normaliser_id n'est pas accessible au niveau module"
    )

    lien_loc = alertes_module._lien_fiche_locataire('loc_test')
    assert lien_loc == '/locataires/loc_test/modifier', (
        f"Lien locataire incorrect : {lien_loc}"
    )

    lien_bien = alertes_module._lien_fiche_bien('bien_test')
    assert lien_bien == '/biens/bien_test/modifier', (
        f"Lien bien incorrect : {lien_bien}"
    )

    lien_soc = alertes_module._lien_fiche_societe('soc_test')
    assert lien_soc == '/societes/soc_test/modifier', (
        f"Lien société incorrect : {lien_soc}"
    )

def test_get_toutes_alertes_ne_leve_pas_exception(db_test):
    """Documentation retirée de la version publique."""
    result = get_toutes_alertes()
    assert isinstance(result, list), (
        f"get_toutes_alertes() doit retourner une liste, reçu : {type(result)}"
    )

@pytest.fixture
def db_locataire_sans_assurance(tmp_path, monkeypatch):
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
        INSERT OR IGNORE INTO societes
            (id_societe, nom_societe, archive)
        VALUES ('soc_test_p508', 'SCI Test P508', 0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, adresse_complete, id_societe,
             loyer_hc_base, charges_base, surface_m2)
        VALUES ('bien_test_p508', '1 rue Test P508', 'soc_test_p508',
                60000, 5000, 40.0)
    """)

    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, statut_locataire,
             id_bien_affecte,
             date_attestation_assurance)
        VALUES ('loc_p508_sans_assur', 'Martin Test', 'Actif',
                'bien_test_p508',
                '')
    """)

    conn.commit()
    conn.close()
    return db_path

def test_get_toutes_alertes_alerte_assurance_manquante(db_locataire_sans_assurance):
    """Documentation retirée de la version publique."""
    alertes = get_toutes_alertes()
    alertes_assurance = [
        a for a in alertes
        if 'assurance' in a.get('message', '').lower()
        or 'attestation' in a.get('message', '').lower()
    ]
    assert len(alertes_assurance) >= 1, (
        "Aucune alerte 'assurance' retournée par get_toutes_alertes() "
        "alors qu'un locataire actif n'a pas de date_attestation_assurance. "
        f"Toutes les alertes retournées : {alertes}"
    )
