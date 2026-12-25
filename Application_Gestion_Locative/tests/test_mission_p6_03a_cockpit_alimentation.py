import sqlite3

from services import cockpit_pre_comptabilite as cockpit_service
from services.cockpit_pre_comptabilite import construire_cockpit_entite
from tests.test_mission_p6_02b_cockpit_pre_comptabilite import (
    _insert_compte,
    _insert_exercice,
    _insert_societe,
    _seed_cockpit_multi_entite,
)


def _fake_diagnostic(id_societe, annee, id_exercice=None):
    assert annee == 2026
    if id_societe == "SOC_A":
        return {
            "compteurs": {
                "total_mouvements": 3,
                "rattaches_compte_exercice": 1,
                "rattaches_compte": 2,
                "rattaches_exercice": 2,
                "sans_compte": 1,
                "sans_exercice": 1,
                "incoherences": 1,
            },
            "mouvements_a_verifier": [
                {
                    "id_ligne": "RB_A_SANS_COMPTE",
                    "date_operation": "2026-02-12",
                    "libelle": "Encaissement a qualifier",
                    "montant_centimes": 120000,
                    "id_exercice": "EX_A_2026",
                    "statut": "a_verifier",
                    "motifs": ["sans_compte"],
                }
            ],
        }
    return {
        "total_mouvements": 1,
        "rattaches_compte_exercice": 0,
        "sans_compte": 1,
        "sans_exercice": 1,
        "incoherences": 0,
        "mouvements_a_verifier": [
            {"id_ligne": "RB_B_SANS_COMPTE", "statut": "a_verifier"},
        ],
    }


def test_cockpit_consomme_diagnostic_alimentation_et_isole_entite(db_test, monkeypatch):
    _seed_cockpit_multi_entite(db_test)
    monkeypatch.setattr(cockpit_service, "_diagnostiquer_alimentation_bancaire", _fake_diagnostic)

    cockpit = construire_cockpit_entite("SOC_A", 2026)

    alimentation = cockpit["compteurs"]["alimentation_bancaire"]
    assert alimentation["total_mouvements"] == 3
    assert alimentation["rattaches_compte_exercice"] == 1
    assert alimentation["sans_compte"] == 1
    assert alimentation["sans_exercice"] == 1
    assert alimentation["incoherences"] == 1
    assert alimentation["a_verifier"] == 3
    assert cockpit["mouvements_alimentation_a_verifier"][0]["id_ligne"] == "RB_A_SANS_COMPTE"
    assert cockpit["mouvements_alimentation_a_verifier"][0]["statut"] == "a_verifier"
    assert "Mouvements bancaires à rattacher" in [a["titre"] for a in cockpit["actions"]]
    assert "RB_B_SANS_COMPTE" not in str(cockpit)


def test_route_cockpit_affiche_diagnostic_alimentation_sans_ecriture(app_test, db_test, monkeypatch):
    _seed_cockpit_multi_entite(db_test)
    monkeypatch.setattr(cockpit_service, "_diagnostiquer_alimentation_bancaire", _fake_diagnostic)

    response = app_test.get("/comptabilite/cockpit/SOC_A?annee=2026")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Alimentation bancaire" in body
    assert "3 mouvements, 1 rattaché" in body
    assert "1 sans compte" in body
    assert "1 sans exercice" in body
    assert "1 incohérence" in body
    assert "RB_A_SANS_COMPTE" in body
    assert "À vérifier" in body
    assert "RB_B_SANS_COMPTE" not in body


def _ensure_releve_rattachement_columns(conn):
    cols = {r[1] for r in conn.execute("PRAGMA table_info(releve_bancaire)").fetchall()}
    if "id_compte" not in cols:
        conn.execute("ALTER TABLE releve_bancaire ADD COLUMN id_compte TEXT DEFAULT ''")
    if "id_exercice" not in cols:
        conn.execute("ALTER TABLE releve_bancaire ADD COLUMN id_exercice TEXT DEFAULT ''")


def _insert_releve(conn, id_ligne, id_societe, date_operation, id_compte, id_exercice):
    conn.execute(
        """
        INSERT INTO releve_bancaire
            (id_ligne, date_operation, libelle, montant, sens, statut,
             id_societe, id_compte, id_exercice)
        VALUES (?, ?, ?, 10000, 'credit', 'Non rapproche', ?, ?, ?)
        """,
        (id_ligne, date_operation, f"Mouvement {id_ligne}", id_societe, id_compte, id_exercice),
    )


def test_cockpit_fallback_lecture_seule_compte_sans_compte_sans_exercice_incoherences(db_test, monkeypatch):
    conn = sqlite3.connect(db_test)
    try:
        _ensure_releve_rattachement_columns(conn)
        _insert_societe(conn, "SOC_A", "Societe A")
        _insert_societe(conn, "SOC_B", "Societe B")
        _insert_compte(conn, "BANK_A", "SOC_A")
        _insert_compte(conn, "BANK_B", "SOC_B")
        _insert_exercice(conn, "EX_A_2026", "SOC_A")
        _insert_exercice(conn, "EX_B_2026", "SOC_B")
        _insert_releve(conn, "RB_A_OK", "SOC_A", "2026-01-05", "BANK_A", "EX_A_2026")
        _insert_releve(conn, "RB_A_SANS_COMPTE", "SOC_A", "2026-02-05", "", "EX_A_2026")
        _insert_releve(conn, "RB_A_SANS_EXERCICE", "SOC_A", "2026-03-05", "BANK_A", "")
        _insert_releve(conn, "RB_A_COMPTE_HORS_ENTITE", "SOC_A", "2026-04-05", "BANK_B", "EX_A_2026")
        _insert_releve(conn, "RB_B_SANS_COMPTE", "SOC_B", "2026-02-05", "", "EX_B_2026")
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setattr(cockpit_service, "_diagnostiquer_alimentation_bancaire", None)

    cockpit = construire_cockpit_entite("SOC_A", 2026)

    alimentation = cockpit["compteurs"]["alimentation_bancaire"]
    assert alimentation["total_mouvements"] == 4
    assert alimentation["rattaches_compte_exercice"] == 1
    assert alimentation["rattaches_compte"] == 3
    assert alimentation["rattaches_exercice"] == 3
    assert alimentation["sans_compte"] == 1
    assert alimentation["sans_exercice"] == 1
    assert alimentation["incoherences"] == 1
    ids = [m["id_ligne"] for m in cockpit["mouvements_alimentation_a_verifier"]]
    assert ids == ["RB_A_SANS_COMPTE", "RB_A_SANS_EXERCICE", "RB_A_COMPTE_HORS_ENTITE"]
    assert "RB_B_SANS_COMPTE" not in str(cockpit)


def test_cockpit_transmet_exercice_selectionne_au_diagnostic_alimentation(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _ensure_releve_rattachement_columns(conn)
        _insert_societe(conn, "SOC_A", "Societe A")
        _insert_compte(conn, "BANK_A", "SOC_A")
        conn.execute(
            """
            INSERT INTO exercices_comptables
                (id_exercice, id_societe, date_debut, date_fin, libelle,
                 statut, regime_fiscal, archive)
            VALUES
                ('EX_A_H1', 'SOC_A', '2026-01-01', '2026-06-30',
                 'Exercice S1', 'ouvert', '2072-IR', 0),
                ('EX_A_H2', 'SOC_A', '2026-07-01', '2026-12-31',
                 'Exercice S2', 'ouvert', '2072-IR', 0)
            """
        )
        _insert_releve(conn, "RB_IN_EX", "SOC_A", "2026-06-30", "BANK_A", "EX_A_H1")
        _insert_releve(conn, "RB_OUT_EX", "SOC_A", "2026-07-01", "BANK_A", "EX_A_H2")
        conn.commit()
    finally:
        conn.close()

    cockpit = construire_cockpit_entite("SOC_A", 2026, id_exercice="EX_A_H1")

    alimentation = cockpit["compteurs"]["alimentation_bancaire"]
    assert alimentation["total_mouvements"] == 1
    assert alimentation["rattaches_compte_exercice"] == 1
    assert "RB_OUT_EX" not in str(cockpit)
