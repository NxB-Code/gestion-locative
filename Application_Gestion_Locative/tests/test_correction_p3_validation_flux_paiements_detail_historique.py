"""Documentation retirée de la version publique."""
import sqlite3
from pathlib import Path

import database
from db import core as db_core
from db.loyers import calculer_total_encaisse_effectif_flux

def _inserer_flux_legacy(id_transaction="flux_legacy", total_appele=10000, total_encaisse_reel=4000):
    """Documentation retirée de la version publique."""
    database.execute("""
        INSERT INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire,
            loyer_hc_appele, charges_appelees, total_appele,
            total_encaisse_reel, date_encaissement, solde_comptable,
            statut_paiement, type_document, numero_quittance, notes_paiement
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        id_transaction, "2026-04", "loc_test_plein",
        10000, 0, total_appele,
        total_encaisse_reel, "2026-04-01", total_appele - total_encaisse_reel,
        "Partiel", "Quittance", f"Q-{id_transaction}", ""
    ))

def _setup_db_locale(monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    db_path = str(tmp_path / "flux_legacy.db")

    monkeypatch.setattr(db_core, "DB_PATH", db_path)
    monkeypatch.setattr(database, "DB_PATH", db_path)
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE locataires (
            id_locataire TEXT PRIMARY KEY,
            solde_report INTEGER DEFAULT 0,
            solde_ouverture INTEGER DEFAULT 0,
            mois_reprise TEXT DEFAULT NULL,   -- CA-1-3c : la colonne du point de reprise (lue par la ventilation et la garde de paiement)
            id_bien_affecte TEXT DEFAULT NULL   -- EC-1c SL4 : la colonne du bien du locataire (lue par la garde des déclarations déjà faites)
        );

        CREATE TABLE flux_financiers (
            id_transaction TEXT PRIMARY KEY,
            mois_facturation TEXT,
            id_locataire TEXT,
            loyer_hc_appele INTEGER DEFAULT 0,
            charges_appelees INTEGER DEFAULT 0,
            total_appele INTEGER DEFAULT 0,
            total_encaisse_reel INTEGER DEFAULT 0,
            date_encaissement TEXT DEFAULT '',
            solde_comptable INTEGER DEFAULT 0,
            statut_paiement TEXT DEFAULT 'En attente',
            type_document TEXT DEFAULT 'Quittance',
            numero_quittance TEXT DEFAULT '',
            notes_paiement TEXT DEFAULT '',
            archive INTEGER DEFAULT 0,
            report_mois_precedent INTEGER DEFAULT 0,
            remise_base INTEGER NOT NULL DEFAULT 0 CHECK (typeof(remise_base) = 'integer' AND remise_base >= 0),
            remise_taxe INTEGER NOT NULL DEFAULT 0 CHECK (typeof(remise_taxe) = 'integer' AND remise_taxe >= 0),
            date_remise TEXT DEFAULT NULL CHECK (date_remise IS NULL OR date(date_remise) IS date_remise),
            -- TVA-LOY L5 : la porte TTC lit les colonnes figées du flux (schéma réel : db/schema.py, migrations de la TVA)
            taux_tva_pdm INTEGER DEFAULT NULL,
            tva_appelee INTEGER NOT NULL DEFAULT 0,
            tva_base_ht INTEGER DEFAULT NULL
        );

        CREATE TABLE flux_paiements_details (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_transaction TEXT NOT NULL,
            date_paiement TEXT NOT NULL,
            montant_paye INTEGER NOT NULL,
            mode_paiement TEXT DEFAULT '',
            reference_paiement TEXT DEFAULT '',
            notes TEXT DEFAULT ''
        );

        -- Lot H3-1 : la reprise d'un encaisse legacy a sa date laisse une ligne de journal.
        CREATE TABLE journal_audit (
            id_action INTEGER PRIMARY KEY AUTOINCREMENT,
            date_action TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            type_action TEXT NOT NULL DEFAULT '',
            entite_type TEXT NOT NULL DEFAULT '',
            entite_id TEXT DEFAULT '',
            description TEXT DEFAULT '',
            detail_avant TEXT DEFAULT '',
            detail_apres TEXT DEFAULT '',
            ip_source TEXT DEFAULT ''
        );
    """)
    conn.execute(
        "INSERT INTO locataires (id_locataire, solde_report) VALUES (?, ?)",
        ("loc_test_plein", 0),
    )
    conn.commit()
    conn.close()

    return Path(db_path)

def test_calcul_total_encaisse_effectif_prend_le_max():
    """Documentation retirée de la version publique."""
    flux = {"total_encaisse_reel": 4000}
    assert calculer_total_encaisse_effectif_flux(flux, 0) == 4000
    assert calculer_total_encaisse_effectif_flux(flux, 3000) == 4000
    assert calculer_total_encaisse_effectif_flux(flux, 7000) == 7000

def test_ajouter_paiement_detail_refuse_depassement_sur_flux_legacy(monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    db_path = _setup_db_locale(monkeypatch, tmp_path)
    try:
        _inserer_flux_legacy()

        try:
            database.ajouter_paiement_detail("flux_legacy", "2026-04-10", 7000, "Virement", "REF", "")
        except ValueError as exc:
            message = str(exc)
        else:
            raise AssertionError("Le paiement detaille legacy aurait du etre refuse.")

        flux = database.fetchone(
            "SELECT total_encaisse_reel, solde_comptable FROM flux_financiers WHERE id_transaction = ?",
            ("flux_legacy",)
        )
        details = database.fetchall(
            "SELECT * FROM flux_paiements_details WHERE id_transaction = ?",
            ("flux_legacy",)
        )

        assert "Reste autorisé : 60,00" in message
        assert flux["total_encaisse_reel"] == 4000
        assert flux["solde_comptable"] == 6000
        assert details == []
    finally:
        db_path.unlink(missing_ok=True)

def test_ajouter_paiement_detail_preserve_encaisse_legacy_et_complete_flux(monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    db_path = _setup_db_locale(monkeypatch, tmp_path)
    try:
        _inserer_flux_legacy(id_transaction="flux_legacy_ok")

        statut = database.ajouter_paiement_detail(
            "flux_legacy_ok",
            "2026-04-10",
            6000,
            "Virement",
            "REF-OK",
            "Paiement complementaire",
        )

        flux = database.fetchone(
            "SELECT total_encaisse_reel, solde_comptable, statut_paiement FROM flux_financiers WHERE id_transaction = ?",
            ("flux_legacy_ok",)
        )
        details = database.fetchall(
            "SELECT date_paiement, montant_paye FROM flux_paiements_details "
            "WHERE id_transaction = ? ORDER BY id",
            ("flux_legacy_ok",)
        )

        assert statut == "Soldé"
        assert flux["total_encaisse_reel"] == 10000
        assert flux["solde_comptable"] == 0
        assert flux["statut_paiement"] == "Soldé"

        assert [(d["date_paiement"], d["montant_paye"]) for d in details] == [
            ("2026-04-01", 4000), ("2026-04-10", 6000)]
    finally:
        db_path.unlink(missing_ok=True)
