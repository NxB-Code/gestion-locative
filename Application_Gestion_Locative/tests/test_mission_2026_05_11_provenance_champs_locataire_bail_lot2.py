import os
import sys
import sqlite3
from html import unescape
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def _seed_societe_bien(db_path):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-PROV-L2', 'SCI Provenance L2', 0)"
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO biens
                (id_bien, id_societe, adresse_complete, regime_location, zone_tendue, surface_m2,
                 loyer_hc_base, charges_base, archive)
            VALUES ('BIEN-PROV-L2', 'SOC-PROV-L2', '2 rue Provenance, 75002 Paris', 'Vide', 0, 52.0,
                    90000, 8000, 0)
            """
        )
        conn.commit()
    finally:
        conn.close()

def _seed_locataire(db_path, id_locataire):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO locataires
                (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, date_expiration_bail,
                 loyer_hc_bail, charges_bail, depot_garantie, nb_mois_dg, loyer_hc_indexe, charges_actuelles,
                 date_derniere_revision, statut_locataire, type_charges, periodicite_revision)
            VALUES
                (?, 'BIEN-PROV-L2', 'Locataire Provenance L2', '2026-01-01', '2029-01-01',
                 90000, 8000, 90000, 1, 90000, 8000, '2026-03-01', 'Actif', 'Provision', 'Annuelle')
            """,
            (id_locataire,),
        )
        conn.commit()
    finally:
        conn.close()

def _seed_document_rattache(db_path, id_locataire, id_document):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier,
                 nom_affiche, date_emission, statut, archive)
            VALUES
                (?, 'locataire', ?, 'bail', 'bail_signee.pdf',
                 'Bail signe', '2026-01-10', 'Valide', 0)
            """,
            (id_document, id_locataire),
        )
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES (?, ?)",
            (id_document, id_locataire),
        )
        conn.commit()
    finally:
        conn.close()

def _seed_document_non_rattache(db_path, id_document):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier,
                 nom_affiche, date_emission, statut, archive)
            VALUES
                (?, 'locataire', 'AUTRE-LOC', 'bail', 'bail_autre.pdf',
                 'Bail autre locataire', '2026-02-10', 'Valide', 0)
            """,
            (id_document,),
        )
        conn.commit()
    finally:
        conn.close()

def test_liaison_champ_document_stocke_provenance_et_badge(app_test, db_test):
    _seed_societe_bien(db_test)
    _seed_locataire(db_test, "LOC-PROV-L2-OK")
    _seed_document_rattache(db_test, "LOC-PROV-L2-OK", "DOC-PROV-L2-OK")

    response = app_test.post(
        "/locataires/LOC-PROV-L2-OK/provenance/document",
        data={
            "nom_champ": "loyer_hc_bail",
            "id_document": "DOC-PROV-L2-OK",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    contenu = response.get_data(as_text=True)
    assert "Doc. juridique" in contenu

    conn = sqlite3.connect(db_test)
    try:
        row = conn.execute(
            """
            SELECT source_type, source_reference, source_details
            FROM provenance_champs
            WHERE entite_type='locataire' AND entite_id='LOC-PROV-L2-OK' AND nom_champ='loyer_hc_bail'
            """
        ).fetchone()
        assert row is not None
        assert row[0] == "document_juridique"
        assert row[1] == "DOC-PROV-L2-OK"
        assert "Bail signe" in (row[2] or "")
    finally:
        conn.close()

def test_liaison_refuse_document_non_rattache(app_test, db_test):
    _seed_societe_bien(db_test)
    _seed_locataire(db_test, "LOC-PROV-L2-KO")
    _seed_document_non_rattache(db_test, "DOC-PROV-L2-KO")

    response = app_test.post(
        "/locataires/LOC-PROV-L2-KO/provenance/document",
        data={
            "nom_champ": "charges_bail",
            "id_document": "DOC-PROV-L2-KO",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    body = response.get_data(as_text=True)

    assert "Le document selectionne n&#39;est pas rattache a ce locataire." in body
    assert "n'est pas rattach" in unescape(body)

    conn = sqlite3.connect(db_test)
    try:
        row = conn.execute(
            """
            SELECT source_type
            FROM provenance_champs
            WHERE entite_type='locataire' AND entite_id='LOC-PROV-L2-KO' AND nom_champ='charges_bail'
            """
        ).fetchone()
        assert row is None
    finally:
        conn.close()

def test_template_modifier_affiche_panneau_provenance_etat_vide(app_test, db_test):
    _seed_societe_bien(db_test)
    _seed_locataire(db_test, "LOC-PROV-L2-VIDE")

    response = app_test.get("/locataires/LOC-PROV-L2-VIDE/modifier")
    assert response.status_code == 200
    contenu = response.get_data(as_text=True)
    assert "Provenance des champs" in contenu
    assert "Aucun document juridique rattache a ce locataire pour le moment." in contenu

def test_modification_champ_apres_liaison_redevient_manuel_ui(app_test, db_test):
    _seed_societe_bien(db_test)
    _seed_locataire(db_test, "LOC-PROV-L2-RESET")
    _seed_document_rattache(db_test, "LOC-PROV-L2-RESET", "DOC-PROV-L2-RESET")

    response_liaison = app_test.post(
        "/locataires/LOC-PROV-L2-RESET/provenance/document",
        data={
            "nom_champ": "loyer_hc_bail",
            "id_document": "DOC-PROV-L2-RESET",
        },
        follow_redirects=False,
    )
    assert response_liaison.status_code == 302

    payload = {
        "id_bien_affecte": "BIEN-PROV-L2",
        "identite_complete": "Locataire Provenance L2",
        "date_entree_bail": "2026-01-01",
        "date_expiration_bail": "2029-01-01",
        "loyer_hc_bail": "950",
        "charges_bail": "80",
        "depot_garantie": "950",
        "nb_mois_dg": "1",
        "modifier_depot_garantie": "1",
        "loyer_hc_actuel": "900",
        "charges_actuelles": "80",
        "date_derniere_revision": "2026-03-01",
        "type_charges": "Provision",
        "periodicite_revision": "Annuelle",
        "statut_locataire": "Actif",
    }
    response_modification = app_test.post(
        "/locataires/LOC-PROV-L2-RESET/modifier",
        data=payload,
        follow_redirects=False,
    )

    assert response_modification.status_code == 200
    confirmation = BeautifulSoup(response_modification.get_data(as_text=True), "html.parser").select_one("[data-confirmation-dg]")
    assert confirmation is not None and confirmation["data-dg-apres"] == "95000"
    jeton = confirmation.select_one('input[name="confirmation_dg_jeton"]')["value"]
    assert jeton
    response_modification = app_test.post(
        "/locataires/LOC-PROV-L2-RESET/modifier",
        data={**payload, "confirmer_changement_dg": "1", "confirmation_dg_jeton": jeton},
        follow_redirects=False,
    )
    assert response_modification.status_code == 302

    conn = sqlite3.connect(db_test)
    try:
        row = conn.execute(
            """
            SELECT source_type
            FROM provenance_champs
            WHERE entite_type='locataire' AND entite_id='LOC-PROV-L2-RESET' AND nom_champ='loyer_hc_bail'
            """
        ).fetchone()
        assert row is not None
        assert row[0] == "manuel_ui"
    finally:
        conn.close()
