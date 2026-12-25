import os
import sys
import sqlite3
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def _seed_societe_bien(db_path):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-PROV', 'SCI Provenance', 0)"
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO biens
                (id_bien, id_societe, adresse_complete, regime_location, zone_tendue, surface_m2,
                 loyer_hc_base, charges_base, archive)
            VALUES ('BIEN-PROV', 'SOC-PROV', '1 rue Provenance, 75001 Paris', 'Vide', 0, 45.0,
                    80000, 7000, 0)
            """
        )
        conn.commit()
    finally:
        conn.close()

def test_migration_table_provenance_champs_et_index(db_test):
    conn = sqlite3.connect(db_test)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "provenance_champs" in tables
        idx = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name='idx_provenance_entite'"
        ).fetchone()
        assert idx is not None
    finally:
        conn.close()

def test_creation_locataire_pose_provenance_manuel_ui(app_test, db_test):
    _seed_societe_bien(db_test)
    response = app_test.post(
        "/locataires/ajouter",
        data={
            "id_locataire": "LOC-PROV-ADD",
            "id_bien_affecte": "BIEN-PROV",
            "identite_complete": "Locataire Test",
            "date_entree_bail": "2026-01-01",
            "date_expiration_bail": "2029-01-01",
            "loyer_hc_bail": "800",
            "charges_bail": "75",
            "depot_garantie": "800",
            "nb_mois_dg": "1",
            "loyer_hc_actuel": "810",
            "charges_actuelles": "80",
            "date_derniere_revision": "2026-03-01",
            "type_charges": "Provision",
            "periodicite_revision": "Annuelle",
            "statut_locataire": "Actif",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302

    conn = sqlite3.connect(db_test)
    try:
        rows = conn.execute(
            """
            SELECT nom_champ, source_type
            FROM provenance_champs
            WHERE entite_type='locataire' AND entite_id='LOC-PROV-ADD'
            """
        ).fetchall()
        data = {nom: src for nom, src in rows}
        for champ in (
            "date_entree_bail",
            "date_expiration_bail",
            "loyer_hc_bail",
            "charges_bail",
            "depot_garantie",
            "loyer_hc_indexe",
            "charges_actuelles",
            "date_derniere_revision",
        ):
            assert data.get(champ) == "manuel_ui"
    finally:
        conn.close()

def test_modification_locataire_met_a_jour_uniquement_champs_changes(app_test, db_test):
    _seed_societe_bien(db_test)
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            """
            INSERT INTO locataires
                (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, date_expiration_bail,
                 loyer_hc_bail, charges_bail, depot_garantie, nb_mois_dg, loyer_hc_indexe, charges_actuelles,
                 date_derniere_revision, statut_locataire)
            VALUES
                ('LOC-PROV-MOD', 'BIEN-PROV', 'Locataire Modif', '2026-01-01', '2029-01-01',
                 80000, 7000, 80000, 1, 80000, 7000, '2026-02-01', 'Actif')
            """
        )
        conn.execute(
            """
            INSERT INTO provenance_champs (entite_type, entite_id, nom_champ, source_type)
            VALUES ('locataire', 'LOC-PROV-MOD', 'date_entree_bail', 'document_juridique')
            """
        )
        conn.commit()
    finally:
        conn.close()

    payload = {
        "id_bien_affecte": "BIEN-PROV",
        "identite_complete": "Locataire Modif",
        "date_entree_bail": "2026-01-01",
        "date_expiration_bail": "2029-01-01",
        "loyer_hc_bail": "900",
        "charges_bail": "70",
        "depot_garantie": "900",
        "nb_mois_dg": "1",
        "modifier_depot_garantie": "1",
        "loyer_hc_actuel": "800",
        "charges_actuelles": "70",
        "date_derniere_revision": "2026-02-01",
        "type_charges": "Provision",
        "periodicite_revision": "Annuelle",
        "statut_locataire": "Actif",
    }
    response = app_test.post(
        "/locataires/LOC-PROV-MOD/modifier",
        data=payload,
        follow_redirects=False,
    )

    assert response.status_code == 200
    confirmation = BeautifulSoup(response.get_data(as_text=True), "html.parser").select_one("[data-confirmation-dg]")
    assert confirmation is not None and confirmation["data-dg-apres"] == "90000"
    jeton = confirmation.select_one('input[name="confirmation_dg_jeton"]')["value"]
    assert jeton
    response = app_test.post(
        "/locataires/LOC-PROV-MOD/modifier",
        data={**payload, "confirmer_changement_dg": "1", "confirmation_dg_jeton": jeton},
        follow_redirects=False,
    )
    assert response.status_code == 302

    conn = sqlite3.connect(db_test)
    try:
        source_date_entree = conn.execute(
            """
            SELECT source_type FROM provenance_champs
            WHERE entite_type='locataire' AND entite_id='LOC-PROV-MOD' AND nom_champ='date_entree_bail'
            """
        ).fetchone()
        source_loyer = conn.execute(
            """
            SELECT source_type FROM provenance_champs
            WHERE entite_type='locataire' AND entite_id='LOC-PROV-MOD' AND nom_champ='loyer_hc_bail'
            """
        ).fetchone()
        assert source_date_entree[0] == "document_juridique"
        assert source_loyer[0] == "manuel_ui"
    finally:
        conn.close()

def test_rendu_modifier_affiche_fallback_reprise_non_prouvee(app_test, db_test):
    _seed_societe_bien(db_test)
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            """
            INSERT INTO locataires
                (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire)
            VALUES ('LOC-PROV-UI', 'BIEN-PROV', 'Locataire UI', '2026-01-01', 'Actif')
            """
        )
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/locataires/LOC-PROV-UI/modifier")
    assert response.status_code == 200
    contenu = response.get_data(as_text=True)
    assert contenu.count("Reprise non prouvée") >= 8
