import sqlite3

import pytest

import routes.comptabilite as comptabilite_routes
from services.comptes_exercices import (
    detecter_chevauchements_exercice,
    initialiser_socle_2026_entite,
    lister_comptes_bancaires,
    lister_exercices_comptables,
    lire_socle_entite,
    modifier_exercice_comptable,
    valider_exercice_comptable,
)

PROFILS_P6_01 = [
    ("P6ERP_SCI_IR", "P6 Sandbox SCI IR 2072", "SCI", "IR", "2072-IR"),
    ("P6ERP_SCI_IS_TVA", "P6 Sandbox SCI IS TVA", "SCI", "IS", "2065-IS+TVA"),
    ("P6ERP_NP_2044", "P6 Sandbox Nom propre 2044", "Nom propre", "Revenus fonciers", "2044"),
    ("P6ERP_LMNP_BIC", "P6 Sandbox LMNP BIC", "Nom propre", "LMNP", "LMNP-BIC"),
    ("P6ERP_GEST_DELEGUEE", "P6 Sandbox Gestion deleguee", "SCI", "IR", "2072-IR"),
]

def _insert_societe(conn, id_societe, nom, forme="SCI", regime="IR"):
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
        VALUES (?, ?, ?, ?, 0)
        """,
        (id_societe, nom, forme, regime),
    )

def _insert_societe_2026(conn, id_societe, nom, forme="SCI", regime="IR", regime_2026="2072-IR"):
    conn.execute(
        """
        INSERT INTO societes (
            id_societe, nom_societe, forme_juridique, regime_fiscal,
            regime_fiscal_2026, archive
        )
        VALUES (?, ?, ?, ?, ?, 0)
        """,
        (id_societe, nom, forme, regime, regime_2026),
    )

def _insert_compte(conn, id_compte, id_societe, compte_comptable="512100", journal="BQ", actif=1):
    conn.execute(
        """
        INSERT INTO comptes_bancaires
            (id_compte, id_societe, libelle, banque, iban_masque,
             reference_interne, compte_comptable, journal, actif, archive)
        VALUES (?, ?, ?, 'Banque Sandbox', 'FR76 **** **** 0000',
                ?, ?, ?, ?, 0)
        """,
        (id_compte, id_societe, f"Compte {id_societe}", f"REF-{id_compte}", compte_comptable, journal, actif),
    )

def _insert_exercice(conn, id_exercice, id_societe, debut, fin, regime, statut="ouvert"):
    conn.execute(
        """
        INSERT INTO exercices_comptables
            (id_exercice, id_societe, date_debut, date_fin, libelle,
             statut, regime_fiscal, archive)
        VALUES (?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (id_exercice, id_societe, debut, fin, f"Exercice {id_societe}", statut, regime),
    )

def test_tables_persistent_apres_init_db(db_test):
    conn = sqlite3.connect(db_test)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert "comptes_bancaires" in tables
        assert "exercices_comptables" in tables

        fk_comptes = conn.execute("PRAGMA foreign_key_list(comptes_bancaires)").fetchall()
        fk_exercices = conn.execute("PRAGMA foreign_key_list(exercices_comptables)").fetchall()
        assert any(row[2] == "societes" and row[3] == "id_societe" for row in fk_comptes)
        assert any(row[2] == "societes" and row[3] == "id_societe" for row in fk_exercices)
    finally:
        conn.close()

def test_socle_creable_pour_5_profils_p6_01(db_test):
    conn = sqlite3.connect(db_test)
    try:
        for index, (id_societe, nom, forme, regime, regime_exercice) in enumerate(PROFILS_P6_01, start=1):
            _insert_societe(conn, id_societe, nom, forme, regime)
            _insert_compte(conn, f"{id_societe}_512", id_societe, f"512{index}00", f"BQ{index}")
            _insert_exercice(
                conn,
                f"{id_societe}_EX_2026",
                id_societe,
                "2026-01-01",
                "2026-12-31",
                regime_exercice,
            )
        conn.commit()

        for id_societe, *_ in PROFILS_P6_01:
            assert len(lister_comptes_bancaires(id_societe)) == 1
            assert len(lister_exercices_comptables(id_societe)) == 1
    finally:
        conn.close()

def test_exercice_decale_sci_is_tva_supporte(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "P6ERP_SCI_IS_TVA", "P6 Sandbox SCI IS TVA", "SCI", "IS")
        _insert_exercice(
            conn,
            "P6ERP_EX_IS_2026",
            "P6ERP_SCI_IS_TVA",
            "2025-07-01",
            "2026-06-30",
            "2065-IS+TVA",
        )
        conn.commit()
        exercices = lister_exercices_comptables("P6ERP_SCI_IS_TVA")
        assert exercices[0]["date_debut"] == "2025-07-01"
        assert exercices[0]["date_fin"] == "2026-06-30"
    finally:
        conn.close()

def test_exercice_refuse_dates_non_iso_en_insertion_et_update_directs(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "P6ERP_SCI_IR", "P6 Sandbox SCI IR 2072")
        _insert_exercice(conn, "EX_VALID", "P6ERP_SCI_IR", "2026-01-01", "2026-12-31", "2072-IR")
        conn.commit()

        with pytest.raises(sqlite3.IntegrityError):
            _insert_exercice(conn, "EX_BAD_FORMAT", "P6ERP_SCI_IR", "2027/01/01", "2027-12-31", "2072-IR")
        conn.rollback()

        with pytest.raises(sqlite3.IntegrityError):
            _insert_exercice(conn, "EX_BAD_DAY", "P6ERP_SCI_IR", "2027-02-31", "2027-12-31", "2072-IR")
        conn.rollback()

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "UPDATE exercices_comptables SET date_fin = ? WHERE id_exercice = ?",
                ("2026-12-32", "EX_VALID"),
            )
        conn.rollback()

        row = conn.execute(
            "SELECT date_debut, date_fin FROM exercices_comptables WHERE id_exercice = ?",
            ("EX_VALID",),
        ).fetchone()
        assert row == ("2026-01-01", "2026-12-31")
    finally:
        conn.close()

def test_chevauchement_exercice_actif_detecte_et_empeche(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "P6ERP_SCI_IR", "P6 Sandbox SCI IR 2072")
        _insert_exercice(conn, "EX_2026", "P6ERP_SCI_IR", "2026-01-01", "2026-12-31", "2072-IR")
        conn.commit()

        with pytest.raises(ValueError):
            valider_exercice_comptable("P6ERP_SCI_IR", "2026-07-01", "2027-06-30", "ouvert")
        assert detecter_chevauchements_exercice("P6ERP_SCI_IR", "2026-07-01", "2027-06-30")

        with pytest.raises(sqlite3.IntegrityError):
            _insert_exercice(conn, "EX_OVERLAP", "P6ERP_SCI_IR", "2026-07-01", "2027-06-30", "2072-IR")

        _insert_exercice(
            conn,
            "EX_OVERLAP_A_VERIFIER",
            "P6ERP_SCI_IR",
            "2026-07-01",
            "2027-06-30",
            "2072-IR",
            statut="a_verifier",
        )
        conn.commit()
    finally:
        conn.close()

def test_lecture_par_entite_ne_melange_pas_les_societes(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A", "Societe A")
        _insert_societe(conn, "SOC_B", "Societe B")
        _insert_compte(conn, "BANK_A", "SOC_A")
        _insert_compte(conn, "BANK_B", "SOC_B")
        _insert_exercice(conn, "EX_A", "SOC_A", "2026-01-01", "2026-12-31", "IR")
        _insert_exercice(conn, "EX_B", "SOC_B", "2026-01-01", "2026-12-31", "IS")
        conn.commit()

        socle_a = lire_socle_entite("SOC_A")
        assert [c["id_compte"] for c in socle_a["comptes"]] == ["BANK_A"]
        assert [e["id_exercice"] for e in socle_a["exercices"]] == ["EX_A"]
    finally:
        conn.close()

def test_route_controle_socle_comptabilite(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "P6ERP_SCI_IR", "P6 Sandbox SCI IR 2072")
        _insert_compte(conn, "P6ERP_BANK_SCI_IR_512", "P6ERP_SCI_IR")
        _insert_exercice(conn, "P6ERP_EX_IR_2026", "P6ERP_SCI_IR", "2026-01-01", "2026-12-31", "2072-IR")
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/comptabilite/socle?id_societe=P6ERP_SCI_IR")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "P6 Sandbox SCI IR 2072" in body
    assert "P6ERP_BANK_SCI_IR_512" in body
    assert "P6ERP_EX_IR_2026" in body

def test_route_controle_socle_affiche_erreur_lecture(app_test, db_test, monkeypatch):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "P6ERP_SCI_IR", "P6 Sandbox SCI IR 2072")
        conn.commit()
    finally:
        conn.close()

    def _lecture_en_erreur(_id_societe):
        raise RuntimeError("panne lecture test")

    monkeypatch.setattr(comptabilite_routes, "lire_socle_entite", _lecture_en_erreur)

    response = app_test.get("/comptabilite/socle?id_societe=P6ERP_SCI_IR")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Les comptes et exercices n&#39;ont pas pu être lus." in body
    assert "Aucune société sélectionnée" not in body

def test_initialisation_socle_2026_nom_propre_idempotente(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe_2026(
            conn,
            "P6ERP_NP_2044",
            "P6 Sandbox Nom propre 2044",
            forme="Nom propre",
            regime="Revenus fonciers",
            regime_2026="2044",
        )
        conn.commit()
    finally:
        conn.close()

    resultat_1 = initialiser_socle_2026_entite("P6ERP_NP_2044")
    resultat_2 = initialiser_socle_2026_entite("P6ERP_NP_2044")
    socle = lire_socle_entite("P6ERP_NP_2044")

    assert resultat_1["compte_cree"] is True
    assert resultat_1["exercice_cree"] is True
    assert resultat_2["compte_cree"] is False
    assert resultat_2["exercice_cree"] is False
    assert socle["societe"]["forme_juridique"] == "Nom propre"
    assert len(socle["comptes"]) == 1
    assert len(socle["exercices"]) == 1
    assert socle["comptes"][0]["compte_comptable"] == "512"
    assert socle["comptes"][0]["journal"] == "BQ"
    assert socle["exercices"][0]["date_debut"] == "2026-01-01"
    assert socle["exercices"][0]["date_fin"] == "2026-12-31"
    assert socle["exercices"][0]["statut"] == "a_verifier"
    assert socle["exercices"][0]["regime_fiscal"] == "2044"

def test_route_post_initialisation_socle_2026_etat_vide(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe_2026(
            conn,
            "P6ERP_LMNP_BIC",
            "P6 Sandbox LMNP BIC",
            forme="Nom propre",
            regime="LMNP",
            regime_2026="LMNP-BIC",
        )
        conn.commit()
    finally:
        conn.close()

    avant = app_test.get("/comptabilite/socle?id_societe=P6ERP_LMNP_BIC")
    assert avant.status_code == 200
    body_avant = avant.get_data(as_text=True)
    assert "Nom propre" in body_avant
    assert 'data-testid="socle-bouton-creer-exercice"' in body_avant
    assert "Créer l&#39;exercice 2026" in body_avant
    assert 'action="/comptabilite/socle/P6ERP_LMNP_BIC/initialiser-2026"' in body_avant
    assert 'name="csrf_token"' in body_avant
    assert 'name="confirmation_metier" value="1"' in body_avant
    assert "Aucun mouvement bancaire n'y est rattaché automatiquement." in body_avant

    refus = app_test.post(
        "/comptabilite/socle/P6ERP_LMNP_BIC/initialiser-2026",
        follow_redirects=True,
    )
    assert refus.status_code == 200
    body_refus = refus.get_data(as_text=True)
    assert "Création non effectuée : confirmez d&#39;abord la création de l&#39;exercice." in body_refus
    assert "Compte bancaire provisoire à vérifier" not in body_refus

    response = app_test.post(
        "/comptabilite/socle/P6ERP_LMNP_BIC/initialiser-2026",
        data={"confirmation_metier": "1", "annee": "2026"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Compte bancaire provisoire à vérifier" in body
    assert "Exercice 2026 à vérifier - P6 Sandbox LMNP BIC" in body
    assert "LMNP-BIC" in body

def test_route_socle_compte_inactif_exercice_2026_propose_initialisation(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe_2026(conn, "SOC_INACTIF", "Socle compte inactif")
        _insert_compte(conn, "BANK_INACTIVE", "SOC_INACTIF", actif=0)
        _insert_exercice(conn, "EX_INACTIF_2026", "SOC_INACTIF", "2026-01-01", "2026-12-31", "2072-IR")
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/comptabilite/socle?id_societe=SOC_INACTIF")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Créer l&#39;exercice 2027" in body
    assert "ainsi qu'un compte bancaire provisoire, à compléter" in body
    assert 'action="/comptabilite/socle/SOC_INACTIF/initialiser-2026"' in body
    assert 'name="csrf_token"' in body

def test_route_socle_compte_actif_exercice_2025_seul_propose_initialisation(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe_2026(conn, "SOC_EX_2025", "Socle exercice 2025")
        _insert_compte(conn, "BANK_2025", "SOC_EX_2025")
        _insert_exercice(conn, "EX_2025_ONLY", "SOC_EX_2025", "2025-01-01", "2025-12-31", "2072-IR")
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/comptabilite/socle?id_societe=SOC_EX_2025")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Créer l&#39;exercice 2026" in body
    assert 'action="/comptabilite/socle/SOC_EX_2025/initialiser-2026"' in body
    assert 'name="csrf_token"' in body

def test_route_socle_affiche_formulaire_modification_exercice(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe_2026(conn, "SOC_EDIT_FORM", "Socle edition formulaire")
        _insert_exercice(conn, "EX_EDIT_FORM", "SOC_EDIT_FORM", "2026-01-01", "2026-12-31", "2072-IR")
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/comptabilite/socle?id_societe=SOC_EDIT_FORM")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert '/comptabilite/socle/SOC_EDIT_FORM/exercice/EX_EDIT_FORM/modifier' in body
    assert 'name="date_debut"' in body
    assert 'name="date_fin"' in body
    assert 'name="statut"' in body
    assert 'name="regime_fiscal"' in body

def test_route_post_socle_modifie_exercice_sandbox(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe_2026(conn, "SOC_EDIT_POST", "Socle edition post")
        _insert_exercice(conn, "EX_EDIT_POST", "SOC_EDIT_POST", "2026-01-01", "2026-12-31", "2072-IR")
        conn.commit()
    finally:
        conn.close()

    response = app_test.post(
        "/comptabilite/socle/SOC_EDIT_POST/exercice/EX_EDIT_POST/modifier",
        data={
            "date_debut": "2026-02-01",
            "date_fin": "2026-11-30",
            "statut": "a_verifier",
            "regime_fiscal": "2044",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Exercice EX_EDIT_POST mis a jour" in body

    conn = sqlite3.connect(db_test)
    try:
        row = conn.execute(
            """
            SELECT date_debut, date_fin, statut, regime_fiscal
            FROM exercices_comptables
            WHERE id_exercice = 'EX_EDIT_POST'
            """
        ).fetchone()
        assert row == ("2026-02-01", "2026-11-30", "a_verifier", "2044")
    finally:
        conn.close()

def test_service_modifier_exercice_refuse_chevauchement_ouvert(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe_2026(conn, "SOC_EDIT_OVER", "Socle edition overlap")
        _insert_exercice(conn, "EX_EDIT_A", "SOC_EDIT_OVER", "2026-01-01", "2026-06-30", "2072-IR", statut="ouvert")
        _insert_exercice(conn, "EX_EDIT_B", "SOC_EDIT_OVER", "2026-07-01", "2026-12-31", "2072-IR", statut="ouvert")
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(ValueError):
        modifier_exercice_comptable(
            id_societe="SOC_EDIT_OVER",
            id_exercice="EX_EDIT_B",
            date_debut="2026-06-15",
            date_fin="2026-12-31",
            statut="ouvert",
            regime_fiscal="2072-IR",
        )

def test_cockpit_nom_propre_sans_socle_remplace_selects_vides(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe_2026(
            conn,
            "P6ERP_NP_EMPTY",
            "P6 Nom propre sans socle",
            forme="Nom propre",
            regime="Revenus fonciers",
            regime_2026="2044",
        )
        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens,
                 id_compte, id_exercice, statut)
            VALUES ('RB_NP_EMPTY', 'P6ERP_NP_EMPTY', '2026-05-10',
                    'Encaissement sans socle', 120000, 'credit', '', '',
                    'Non rapproche')
            """
        )
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/comptabilite/cockpit/P6ERP_NP_EMPTY?annee=2026")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Le rattachement bancaire est en attente" in body
    assert "Ouvrir Comptes et exercices" in body
    assert 'name="id_compte"' not in body
    assert 'name="id_exercice_rattachement"' not in body
    assert "a_verifier" not in body
    assert "À vérifier" in body
