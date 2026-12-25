"""Documentation retirée de la version publique."""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.rapprochement_propositions import (
    compter_depenses_sans_bien,
    proposer_rattachement_bien_depense,
)

def _insert_societe(conn, id_societe, nom):
    conn.execute(
        """
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
        VALUES (?, ?, 0)
        """,
        (id_societe, nom),
    )

def _insert_bien(conn, id_bien, id_societe, adresse):
    conn.execute(
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2, archive)
        VALUES (?, ?, ?, 30.0, 0)
        """,
        (id_bien, id_societe, adresse),
    )

def _insert_depense(conn, id_depense, id_societe, montant=12345, id_bien=""):
    conn.execute(
        """
        INSERT OR IGNORE INTO depenses
            (id_depense, date_depense, categorie, libelle, fournisseur,
             reference, montant, id_societe, id_bien, archive)
        VALUES (?, '2026-04-12', 'Assurance', 'Assurance test',
                'Fournisseur Test', 'REF-SP08', ?, ?, ?, 0)
        """,
        (id_depense, montant, id_societe, id_bien),
    )

def test_sp08_suggere_bien_unique_meme_societe(db_test):
    conn = sqlite3.connect(db_test)
    _insert_societe(conn, "SOC-SP08-A", "SCI Test Alpha")
    _insert_bien(conn, "BIEN-SP08-A1", "SOC-SP08-A", "1 rue Test Alpha")
    _insert_depense(conn, "DEP-SP08-A1", "SOC-SP08-A")
    conn.commit()
    conn.close()

    proposition = proposer_rattachement_bien_depense("DEP-SP08-A1")

    assert proposition["statut"] == "pret"
    assert proposition["candidat"]["id_bien"] == "BIEN-SP08-A1"
    assert proposition["meilleur_candidat"]["id_bien"] == "BIEN-SP08-A1"
    assert proposition["score"] >= 70
    assert "seul bien actif" in proposition["raison"]
    assert any("seul bien actif" in preuve for preuve in proposition["preuves"])
    assert "validation humaine obligatoire" in proposition["action_humaine"]
    assert compter_depenses_sans_bien("SOC-SP08-A") == 1

def test_sp08_ambigu_reste_a_verifier_avec_deux_biens(db_test):
    conn = sqlite3.connect(db_test)
    _insert_societe(conn, "SOC-SP08-B", "SCI Test Beta")
    _insert_bien(conn, "BIEN-SP08-B1", "SOC-SP08-B", "1 rue Test Beta")
    _insert_bien(conn, "BIEN-SP08-B2", "SOC-SP08-B", "2 rue Test Beta")
    _insert_depense(conn, "DEP-SP08-B1", "SOC-SP08-B")
    conn.commit()
    conn.close()

    proposition = proposer_rattachement_bien_depense("DEP-SP08-B1")

    assert proposition["statut"] == "a_verifier"
    assert proposition["candidat"] is None
    assert proposition["meilleur_candidat"]["id_bien"] in {"BIEN-SP08-B1", "BIEN-SP08-B2"}
    assert proposition["score"] is not None
    assert proposition["ambiguite"]
    assert "verification manuelle" in proposition["action_humaine"]
    assert "preuves insuffisantes" in proposition["raison"] or "plusieurs biens" in proposition["raison"]

def test_sp08_validation_route_update_unitaire_sans_modifier_montant(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _insert_societe(conn, "SOC-SP08-C", "SCI Test Gamma")
    _insert_bien(conn, "BIEN-SP08-C1", "SOC-SP08-C", "3 rue Test Gamma")
    _insert_depense(conn, "DEP-SP08-C1", "SOC-SP08-C", montant=98765)
    _insert_depense(conn, "DEP-SP08-C2", "SOC-SP08-C", montant=11111)
    conn.commit()
    conn.close()

    resp = app_test.post(
        "/depenses/DEP-SP08-C1/rattacher-bien",
        data={
            "id_bien": "BIEN-SP08-C1",
            "validation_humaine": "1",
            "retour_id_societe": "SOC-SP08-C",
        },
        follow_redirects=False,
    )

    assert resp.status_code in (302, 303)
    conn = sqlite3.connect(db_test)
    rows = {
        row[0]: (row[1], row[2])
        for row in conn.execute(
            "SELECT id_depense, id_bien, montant FROM depenses "
            "WHERE id_depense IN ('DEP-SP08-C1', 'DEP-SP08-C2')"
        ).fetchall()
    }
    conn.close()
    assert rows["DEP-SP08-C1"] == ("BIEN-SP08-C1", 98765)
    assert rows["DEP-SP08-C2"] == ("", 11111)

def test_sp08_liste_sans_bien_rend_file_assistee(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _insert_societe(conn, "SOC-SP08-L", "SCI Test Liste")
    _insert_bien(conn, "BIEN-SP08-L1", "SOC-SP08-L", "7 rue Test Liste")
    _insert_depense(conn, "DEP-SP08-L1", "SOC-SP08-L", montant=44444)
    conn.commit()
    conn.close()

    resp = app_test.get("/depenses?sans_bien=1&id_societe=SOC-SP08-L")

    assert resp.status_code == 200
    html = resp.data.decode("utf-8", errors="replace")
    assert "File de rattachement biens" in html
    assert "Propose" in html
    assert "Score" in html
    assert "Raison:" in html
    assert "Ambiguite:" in html
    assert "Preuve:" in html
    assert "Provenance rattachement:" in html
    assert "Action: validation humaine obligatoire" in html
    assert "Valider manuellement" in html
    assert "validation_humaine" in html
    assert 'name="sans_bien" value="1"' in html
    assert 'name="id_societe" value="SOC-SP08-L"' in html

def test_sp08_liste_ambiguite_affiche_preuve_sans_bouton_validation(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _insert_societe(conn, "SOC-SP08-L2", "SCI Test Liste Ambigue")
    _insert_bien(conn, "BIEN-SP08-L2A", "SOC-SP08-L2", "8 rue Test Liste")
    _insert_bien(conn, "BIEN-SP08-L2B", "SOC-SP08-L2", "9 rue Test Liste")
    _insert_depense(conn, "DEP-SP08-L2", "SOC-SP08-L2", montant=55555)
    conn.commit()
    conn.close()

    resp = app_test.get("/depenses?sans_bien=1&id_societe=SOC-SP08-L2")

    assert resp.status_code == 200
    html = resp.data.decode("utf-8", errors="replace")
    assert "A verifier" in html
    assert "Ambiguite:" in html
    assert "Preuve:" in html
    assert "Action: verification manuelle requise" in html
    assert "Candidats proches:" in html
    assert "Valider manuellement" not in html

def test_sp08_validation_refusee_sans_validation_humaine(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _insert_societe(conn, "SOC-SP08-D", "SCI Test Delta")
    _insert_bien(conn, "BIEN-SP08-D1", "SOC-SP08-D", "4 rue Test Delta")
    _insert_depense(conn, "DEP-SP08-D1", "SOC-SP08-D", montant=22222)
    conn.commit()
    conn.close()

    resp = app_test.post(
        "/depenses/DEP-SP08-D1/rattacher-bien",
        data={"id_bien": "BIEN-SP08-D1"},
        follow_redirects=False,
    )

    assert resp.status_code in (302, 303)
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT id_bien, montant FROM depenses WHERE id_depense='DEP-SP08-D1'"
    ).fetchone()
    conn.close()
    assert row == ("", 22222)

def test_sp08_validation_refuse_bien_autre_societe(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _insert_societe(conn, "SOC-SP08-E1", "SCI Test Epsilon 1")
    _insert_societe(conn, "SOC-SP08-E2", "SCI Test Epsilon 2")
    _insert_bien(conn, "BIEN-SP08-E1", "SOC-SP08-E1", "5 rue Test Epsilon")
    _insert_bien(conn, "BIEN-SP08-E2", "SOC-SP08-E2", "6 rue Test Epsilon")
    _insert_depense(conn, "DEP-SP08-E1", "SOC-SP08-E1", montant=33333)
    conn.commit()
    conn.close()

    resp = app_test.post(
        "/depenses/DEP-SP08-E1/rattacher-bien",
        data={
            "id_bien": "BIEN-SP08-E2",
            "validation_humaine": "1",
        },
        follow_redirects=False,
    )

    assert resp.status_code in (302, 303)
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT id_bien, montant FROM depenses WHERE id_depense='DEP-SP08-E1'"
    ).fetchone()
    conn.close()
    assert row == ("", 33333)
