"""Documentation retirée de la version publique."""
import os
import sqlite3
import pytest
from datetime import date

import database
from db import core as db_core
from validators import valider_duree_bail

def test_insert_flux_financiers_reussit(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    db_path = db_test

    conn = sqlite3.connect(db_path)
    existing_cols = [r[1] for r in conn.execute("PRAGMA table_info(flux_financiers)").fetchall()]

    for col, defn in [
        ("archive",                "INTEGER DEFAULT 0"),
        ("id_bail",                "TEXT DEFAULT ''"),
        ("report_mois_precedent",  "INTEGER DEFAULT 0"),
    ]:
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE flux_financiers ADD COLUMN {col} {defn}")
    conn.commit()

    conn.execute(
        "INSERT OR IGNORE INTO locataires (id_locataire, statut_locataire) VALUES (?, ?)",
        ("loc_p511", "Actif")
    )
    conn.commit()
    conn.close()

    mois_courant = date.today().strftime("%Y-%m")
    database.execute("""
        INSERT INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire,
            loyer_hc_appele, charges_appelees, total_appele,
            total_encaisse_reel, date_encaissement, solde_comptable,
            statut_paiement, type_document, numero_quittance, notes_paiement
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        "TEST-P511-001", mois_courant, "loc_p511",
        70000, 6000, 76000,
        76000, str(date.today()), 0,
        "Soldé", "Quittance", f"Q-{mois_courant}-loc_p51", ""
    ))

    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT id_transaction, loyer_hc_appele, total_appele "
        "FROM flux_financiers WHERE id_transaction = ?",
        ("TEST-P511-001",)
    ).fetchone()
    conn.close()

    assert row is not None, "La ligne flux_financiers doit exister en base."
    assert row[1] == 70000, f"loyer_hc_appele attendu 70000, obtenu {row[1]}."
    assert row[2] == 76000, f"total_appele attendu 76000, obtenu {row[2]}."

def test_insert_positionnel_echoue_avec_17_colonnes(db_test):
    """Documentation retirée de la version publique."""
    db_path = db_test

    conn = sqlite3.connect(db_path)
    existing_cols = [r[1] for r in conn.execute("PRAGMA table_info(flux_financiers)").fetchall()]

    for col, defn in [
        ("archive",                "INTEGER DEFAULT 0"),
        ("id_bail",                "TEXT DEFAULT ''"),
        ("report_mois_precedent",  "INTEGER DEFAULT 0"),
    ]:
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE flux_financiers ADD COLUMN {col} {defn}")
    conn.commit()
    nb_colonnes_total = len(
        conn.execute("PRAGMA table_info(flux_financiers)").fetchall()
    )
    conn.close()

    pattern_attendu = f"{nb_colonnes_total} columns but 13 values"
    with pytest.raises(sqlite3.OperationalError, match=pattern_attendu):
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO flux_financiers VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("BAD-001", "2026-04", None, 0, 0, 0, 0, "", 0, "En attente", "Quittance", "", "")
        )
        conn.commit()
        conn.close()

def test_bail_3_ans_exact_accepte():
    """Documentation retirée de la version publique."""
    erreurs = valider_duree_bail("2026-01-15", "2029-01-14", "Vide")

    erreurs_duree = [
        e for e in erreurs
        if "durée" in e.lower() or "3 ans" in e.lower() or "minimale" in e.lower()
    ]
    assert erreurs_duree == [], (
        f"Le bail 3 ans exact ne doit pas être rejeté. Erreurs : {erreurs_duree}"
    )

def test_bail_moins_3_ans_refuse():
    """Documentation retirée de la version publique."""
    erreurs = valider_duree_bail("2026-01-01", "2027-12-31", "Vide")
    assert any(
        "3 ans" in e or "minimale" in e or "durée" in e.lower()
        for e in erreurs
    ), "Un bail vide inférieur à 3 ans doit toujours être refusé."

def test_bail_meuble_1_an_accepte():
    """Documentation retirée de la version publique."""
    erreurs = valider_duree_bail("2026-01-01", "2026-12-31", "Meublé")
    erreurs_duree = [
        e for e in erreurs
        if "minimale" in e.lower() or "durée" in e.lower()
    ]
    assert erreurs_duree == [], (
        f"Bail meublé 12 mois exact ne doit pas être rejeté. Erreurs : {erreurs_duree}"
    )
