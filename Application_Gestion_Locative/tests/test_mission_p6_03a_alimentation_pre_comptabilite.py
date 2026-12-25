import sqlite3

import database
from services.alimentation_pre_comptabilite import (
    controler_rattachement_releve_candidat,
    diagnostiquer_alimentation_bancaire,
    diagnostiquer_releves_bancaires,
)


def _insert_societe(conn, id_societe, nom):
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
        VALUES (?, ?, 'SCI', 'IR', 0)
        """,
        (id_societe, nom),
    )


def _insert_compte(conn, id_compte, id_societe):
    conn.execute(
        """
        INSERT INTO comptes_bancaires
            (id_compte, id_societe, libelle, banque, iban_masque,
             reference_interne, compte_comptable, journal, actif, archive)
        VALUES (?, ?, ?, 'Banque Test', 'FR76 **** 0000', ?, '512100', 'BQ', 1, 0)
        """,
        (id_compte, id_societe, f"Compte {id_societe}", f"REF-{id_compte}"),
    )


def _insert_exercice(conn, id_exercice, id_societe, debut, fin, statut="ouvert"):
    conn.execute(
        """
        INSERT INTO exercices_comptables
            (id_exercice, id_societe, date_debut, date_fin, libelle,
             statut, regime_fiscal, archive)
        VALUES (?, ?, ?, ?, ?, ?, '2072-IR', 0)
        """,
        (id_exercice, id_societe, debut, fin, f"Exercice {id_societe}", statut),
    )


def _insert_releve(
    conn,
    id_ligne,
    id_societe,
    date_operation,
    montant,
    id_compte="",
    id_exercice="",
):
    conn.execute(
        """
        INSERT INTO releve_bancaire
            (id_ligne, id_societe, date_operation, libelle, montant, sens,
             id_compte, id_exercice, statut)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Non rapproche')
        """,
        (
            id_ligne,
            id_societe,
            date_operation,
            f"Ligne {id_ligne}",
            montant,
            "credit" if montant >= 0 else "debit",
            id_compte,
            id_exercice,
        ),
    )


def _seed_multi_entite(conn):
    _insert_societe(conn, "SOC_A", "Societe A")
    _insert_societe(conn, "SOC_B", "Societe B")
    _insert_compte(conn, "BANK_A", "SOC_A")
    _insert_compte(conn, "BANK_B", "SOC_B")
    _insert_exercice(conn, "EX_A_2026", "SOC_A", "2026-01-01", "2026-12-31")
    _insert_exercice(conn, "EX_B_2026", "SOC_B", "2026-01-01", "2026-12-31")


def test_colonnes_et_index_releve_apres_init_db(db_test):
    database.init_db()
    conn = sqlite3.connect(db_test)
    try:
        colonnes = {
            row[1]: row[4]
            for row in conn.execute("PRAGMA table_info(releve_bancaire)").fetchall()
        }
        assert colonnes["id_compte"] == "''"
        assert colonnes["id_exercice"] == "''"

        indexes = {
            row[1]
            for row in conn.execute("PRAGMA index_list(releve_bancaire)").fetchall()
        }
        assert "idx_releve_compte" in indexes
        assert "idx_releve_exercice" in indexes
        assert "idx_releve_soc_compte" in indexes
        assert "idx_releve_soc_exercice" in indexes
    finally:
        conn.close()


def test_diagnostic_compte_rattaches_sans_compte_sans_exercice(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _seed_multi_entite(conn)
        _insert_releve(conn, "RB_OK", "SOC_A", "2026-02-01", 120000, "BANK_A", "EX_A_2026")
        _insert_releve(conn, "RB_NO_COMPTE", "SOC_A", "2026-02-02", -4500, "", "EX_A_2026")
        _insert_releve(conn, "RB_NO_EX", "SOC_A", "2026-02-03", 80000, "BANK_A", "")
        _insert_releve(conn, "RB_2025", "SOC_A", "2025-12-31", 9900, "", "")
        conn.commit()
    finally:
        conn.close()

    diagnostic = diagnostiquer_releves_bancaires("SOC_A", 2026)

    assert diagnostic["compteurs"]["total"] == 3
    assert diagnostic["compteurs"]["total_mouvements"] == 3
    assert diagnostic["compteurs"]["rattaches"] == 1
    assert diagnostic["compteurs"]["rattaches_compte_exercice"] == 1
    assert diagnostic["compteurs"]["rattaches_compte"] == 2
    assert diagnostic["compteurs"]["rattaches_exercice"] == 2
    assert diagnostic["compteurs"]["sans_compte"] == 1
    assert diagnostic["compteurs"]["sans_exercice"] == 1
    assert diagnostic["compteurs"]["incoherences"] == 0
    assert diagnostic["montant_total_centimes"] == 195500
    assert [r["id_ligne"] for r in diagnostic["lignes_a_controler"]] == ["RB_NO_COMPTE", "RB_NO_EX"]
    assert diagnostic["mouvements_a_verifier"] == diagnostic["lignes_a_controler"]
    assert diagnostic["lignes_a_controler"][0]["montant_centimes"] == -4500


def test_diagnostic_signale_les_rattachements_incoherents(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _seed_multi_entite(conn)
        _insert_releve(conn, "RB_BAD_COMPTE", "SOC_A", "2026-04-01", 1200, "BANK_B", "EX_A_2026")
        _insert_releve(conn, "RB_BAD_EX", "SOC_A", "2026-04-02", 1300, "BANK_A", "EX_B_2026")
        conn.commit()
    finally:
        conn.close()

    diagnostic = diagnostiquer_alimentation_bancaire("SOC_A", 2026)

    assert diagnostic["compteurs"]["total"] == 2
    assert diagnostic["compteurs"]["rattaches_compte"] == 2
    assert diagnostic["compteurs"]["rattaches_exercice"] == 2
    assert diagnostic["compteurs"]["rattaches_compte_exercice"] == 0
    assert diagnostic["compteurs"]["incoherences"] == 2
    motifs_par_ligne = {
        row["id_ligne"]: row["motifs"]
        for row in diagnostic["mouvements_a_verifier"]
    }
    assert "compte_hors_entite" in motifs_par_ligne["RB_BAD_COMPTE"]
    assert "exercice_hors_entite" in motifs_par_ligne["RB_BAD_EX"]


def test_diagnostic_isole_les_entites(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _seed_multi_entite(conn)
        _insert_releve(conn, "RB_A", "SOC_A", "2026-04-01", 10000, "BANK_A", "EX_A_2026")
        _insert_releve(conn, "RB_B", "SOC_B", "2026-04-01", 20000, "", "")
        conn.commit()
    finally:
        conn.close()

    diagnostic = diagnostiquer_releves_bancaires("SOC_A", 2026)

    assert diagnostic["compteurs"]["total"] == 1
    assert diagnostic["compteurs"]["rattaches"] == 1
    assert "RB_B" not in str(diagnostic)


def test_diagnostic_filtre_sur_periode_exercice(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _seed_multi_entite(conn)
        _insert_exercice(conn, "EX_A_DECALE", "SOC_A", "2025-07-01", "2026-06-30", "a_verifier")
        _insert_releve(conn, "RB_IN_EX", "SOC_A", "2026-06-30", 5000, "BANK_A", "EX_A_DECALE")
        _insert_releve(conn, "RB_OUT_EX", "SOC_A", "2026-07-01", 7000, "BANK_A", "EX_A_2026")
        conn.commit()
    finally:
        conn.close()

    diagnostic = diagnostiquer_releves_bancaires("SOC_A", 2026, "EX_A_DECALE")

    assert diagnostic["periode"]["debut"] == "2025-07-01"
    assert diagnostic["periode"]["fin"] == "2026-06-30"
    assert diagnostic["compteurs"]["total"] == 1
    assert "RB_OUT_EX" not in str(diagnostic)


def test_controle_accepte_rattachement_coherent(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _seed_multi_entite(conn)
        _insert_releve(conn, "RB_CANDIDAT", "SOC_A", "2026-05-10", 12345)
        conn.commit()
    finally:
        conn.close()

    resultat = controler_rattachement_releve_candidat(
        "SOC_A",
        "RB_CANDIDAT",
        "BANK_A",
        "EX_A_2026",
    )

    assert resultat["ok"] is True
    assert resultat["erreurs"] == []
    assert resultat["montant_centimes"] == 12345


def test_controle_refuse_compte_et_exercice_autre_entite(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _seed_multi_entite(conn)
        _insert_releve(conn, "RB_CANDIDAT", "SOC_A", "2026-05-10", 12345)
        conn.commit()
    finally:
        conn.close()

    resultat = controler_rattachement_releve_candidat(
        "SOC_A",
        "RB_CANDIDAT",
        "BANK_B",
        "EX_B_2026",
    )

    assert resultat["ok"] is False
    assert "compte bancaire d'une autre société" in resultat["erreurs"]
    assert "exercice comptable d'une autre société" in resultat["erreurs"]


def test_controle_refuse_date_hors_exercice(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _seed_multi_entite(conn)
        _insert_releve(conn, "RB_HORS_EX", "SOC_A", "2027-01-01", 12345)
        conn.commit()
    finally:
        conn.close()

    resultat = controler_rattachement_releve_candidat(
        "SOC_A",
        "RB_HORS_EX",
        "BANK_A",
        "EX_A_2026",
    )

    assert resultat["ok"] is False
    assert "date de l'opération hors de l'exercice choisi" in resultat["erreurs"]
