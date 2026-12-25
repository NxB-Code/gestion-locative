"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.operations import tenter_rapprochement_auto

def _insert_societe(conn, id_societe="SOC_R02C"):
    conn.execute(
        """INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
           VALUES (?, 'Societe R02C Test', 'SCI', 'IR', 0)""",
        (id_societe,),
    )

def _insert_bien_locataire_flux(conn, id_societe="SOC_R02C", id_locataire="LOC_R02C",
                                 nom="Marc Petit", mois="2026-04", total_encaisse_reel=60000,
                                 total_appele=None):
    """Documentation retirée de la version publique."""
    if total_appele is None:
        total_appele = total_encaisse_reel
    conn.execute(
        """INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, '2 rue Test R02C', 35, 0)""",
        (f"BIEN_{id_locataire}", id_societe),
    )
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, identite_complete, id_bien_affecte, statut_locataire, archive)
           VALUES (?, ?, ?, 'Actif', 0)""",
        (id_locataire, nom, f"BIEN_{id_locataire}"),
    )
    id_transaction = f"FLUX_{id_locataire}_{mois}"
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, total_appele,
                total_encaisse_reel, statut_paiement, rapproche)
           VALUES (?, ?, ?, ?, ?, 'En attente', 0)""",
        (id_transaction, mois, id_locataire, total_appele, total_encaisse_reel),
    )
    return id_transaction

def test_echec_paiement_detaille_expose_dans_details_et_compteur(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)

        id_transaction = _insert_bien_locataire_flux(conn, total_encaisse_reel=30000,
                                                     total_appele=90000)
        conn.execute(
            """INSERT INTO releve_bancaire
                   (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
               VALUES ('RB_R02C_1', 'SOC_R02C', '2026-04-05', 'Virement loyer', 30000, 'credit', 'Non rapproché')"""
        )
        conn.commit()

        def _casse(*_args, **_kwargs):
            raise sqlite3.OperationalError("database is locked (simulation test)")

        monkeypatch.setattr("db.loyers.ajouter_paiement_detail", _casse)

        result = tenter_rapprochement_auto(conn, id_societe="SOC_R02C")

        assert result["exact"] == 0
        assert result["total"] == 0
        assert result["paiements_auto_echecs"] == 1
        assert result["details"] == []

        (note,) = result["lignes_paiement_echoue"]
        assert note["id_ligne"] == "RB_R02C_1"
        assert "NON rapprochée" in note["remarque"] and "Détail paiements" in note["remarque"]

        ligne = conn.execute(
            "SELECT statut, id_transaction FROM releve_bancaire WHERE id_ligne='RB_R02C_1'"
        ).fetchone()
        assert ligne["statut"] == "Non rapproché"
        assert not ligne["id_transaction"]
        flux = conn.execute(
            "SELECT rapproche FROM flux_financiers WHERE id_transaction=?",
            (id_transaction,),
        ).fetchone()
        assert flux["rapproche"] == 0
        assert id_transaction
    finally:
        conn.close()

def test_cas_nominal_paiement_auto_ok_vrai_et_compteur_zero(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)

        id_transaction = _insert_bien_locataire_flux(conn, total_encaisse_reel=45000,
                                                     total_appele=100000)
        conn.execute(
            """INSERT INTO releve_bancaire
                   (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
               VALUES ('RB_R02C_2', 'SOC_R02C', '2026-04-05', 'Virement loyer', 45000, 'credit', 'Non rapproché')"""
        )
        conn.commit()

        def _reussit(*_args, **_kwargs):
            return 'Soldé'

        monkeypatch.setattr("db.loyers.ajouter_paiement_detail", _reussit)

        result = tenter_rapprochement_auto(conn, id_societe="SOC_R02C")

        assert result["total"] == 1
        assert result["paiements_auto_echecs"] == 0
        assert result["details"][0]["paiement_auto_ok"] is True
        assert result["details"][0]["id_transaction"] == id_transaction
    finally:
        conn.close()
