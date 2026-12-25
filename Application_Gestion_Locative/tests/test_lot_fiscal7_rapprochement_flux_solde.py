"""Documentation retirée de la version publique."""
import logging
import sqlite3

import pytest

from db.operations import tenter_rapprochement_auto

def _insert_societe(conn, id_societe="SOC_LF7"):
    conn.execute(
        """INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
           VALUES (?, 'Societe Lot Fiscal 7', 'SCI', 'IR', 0)""",
        (id_societe,),
    )

def _insert_bien_locataire_flux(conn, id_societe="SOC_LF7", id_locataire="LOC_LF7",
                                 nom="Jean Dupont", mois="2026-04",
                                 total_appele=50000, total_encaisse_reel=50000,
                                 id_transaction=None):
    """Documentation retirée de la version publique."""
    conn.execute(
        """INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES (?, ?, '3 rue Lot Fiscal 7', 42, 0)""",
        (f"BIEN_{id_locataire}", id_societe),
    )
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, identite_complete, id_bien_affecte, statut_locataire, archive)
           VALUES (?, ?, ?, 'Actif', 0)""",
        (id_locataire, nom, f"BIEN_{id_locataire}"),
    )
    if id_transaction is None:
        id_transaction = f"FLUX_{id_locataire}_{mois}"

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, total_appele,
                total_encaisse_reel, statut_paiement, rapproche)
           VALUES (?, ?, ?, ?, ?, ?, 'En attente', 0)""",
        (id_transaction, mois, id_locataire, total_appele, total_appele, total_encaisse_reel),
    )
    return id_transaction

def _insert_ligne_bancaire(conn, id_ligne, id_societe, montant, date_operation="2026-04-05",
                           libelle="Virement loyer"):
    conn.execute(
        """INSERT INTO releve_bancaire
               (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
           VALUES (?, ?, ?, ?, ?, 'credit', 'Non rapproché')""",
        (id_ligne, id_societe, date_operation, libelle, montant),
    )

def test_flux_deja_solde_aucune_tentative_aucun_warning_succes(db_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        id_transaction = _insert_bien_locataire_flux(
            conn, total_appele=50000, total_encaisse_reel=50000
        )
        _insert_ligne_bancaire(conn, "RB_LF7_1", "SOC_LF7", 50000)
        conn.commit()

        appels = []

        def _ne_devrait_jamais_etre_appelee(*args, **kwargs):
            appels.append((args, kwargs))
            raise AssertionError(
                "ajouter_paiement_detail n'aurait jamais dû être appelée : "
                "flux déjà soldé (cas normal, lot fiscal 7)"
            )

        monkeypatch.setattr(
            "db.loyers.ajouter_paiement_detail", _ne_devrait_jamais_etre_appelee
        )

        with caplog.at_level(logging.WARNING):
            result = tenter_rapprochement_auto(conn, id_societe="SOC_LF7")

        assert appels == []

        assert result["exact"] == 1
        assert result["total"] == 1
        assert result["paiements_auto_echecs"] == 0

        detail = result["details"][0]
        assert detail["id_transaction"] == id_transaction
        assert detail["paiement_auto_ok"] is True

        warnings_rapprochement = [
            rec for rec in caplog.records
            if rec.levelno >= logging.WARNING
            and "Paiement auto rapprochement" in rec.getMessage()
        ]
        assert warnings_rapprochement == []

        ligne = conn.execute(
            "SELECT statut, id_transaction FROM releve_bancaire WHERE id_ligne='RB_LF7_1'"
        ).fetchone()
        assert ligne["statut"] == "Rapproché"
        assert ligne["id_transaction"] == id_transaction
        flux = conn.execute(
            "SELECT rapproche FROM flux_financiers WHERE id_transaction=?",
            (id_transaction,),
        ).fetchone()
        assert flux["rapproche"] == 1
    finally:
        conn.close()

def test_flux_deja_solde_encaisse_superieur_a_appele_aussi_neutralise(db_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        id_transaction = _insert_bien_locataire_flux(
            conn, id_locataire="LOC_LF7_TP", total_appele=50000, total_encaisse_reel=50500
        )
        _insert_ligne_bancaire(conn, "RB_LF7_TP", "SOC_LF7", 50500)
        conn.commit()

        appels = []

        def _ne_devrait_jamais_etre_appelee(*args, **kwargs):
            appels.append((args, kwargs))
            raise AssertionError(
                "ajouter_paiement_detail n'aurait jamais dû être appelée : "
                "flux déjà soldé, trop-perçu inclus (lot fiscal 7)"
            )

        monkeypatch.setattr(
            "db.loyers.ajouter_paiement_detail", _ne_devrait_jamais_etre_appelee
        )

        with caplog.at_level(logging.WARNING):
            result = tenter_rapprochement_auto(conn, id_societe="SOC_LF7")

        assert appels == []
        assert result["paiements_auto_echecs"] == 0
        assert result["details"][0]["paiement_auto_ok"] is True
        warnings_rapprochement = [
            rec for rec in caplog.records
            if rec.levelno >= logging.WARNING
            and "Paiement auto rapprochement" in rec.getMessage()
        ]
        assert warnings_rapprochement == []
    finally:
        conn.close()

def test_flux_partiellement_encaisse_creation_tentee_comme_avant(db_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        id_transaction = _insert_bien_locataire_flux(
            conn, total_appele=50000, total_encaisse_reel=20000
        )

        _insert_ligne_bancaire(conn, "RB_LF7_2", "SOC_LF7", 20000)
        conn.commit()

        appels = []

        def _stub_reussit(id_transaction_arg, date_paiement, montant, mode='', reference='', **_kw):

            appels.append({
                "id_transaction": id_transaction_arg,
                "montant": montant,
                "mode": mode,
                "reference": reference,
            })
            return "Partiel"

        monkeypatch.setattr("db.loyers.ajouter_paiement_detail", _stub_reussit)

        with caplog.at_level(logging.WARNING):
            result = tenter_rapprochement_auto(conn, id_societe="SOC_LF7")

        assert len(appels) == 1
        assert appels[0]["id_transaction"] == id_transaction
        assert appels[0]["montant"] == 20000

        assert result["paiements_auto_echecs"] == 0
        assert result["details"][0]["paiement_auto_ok"] is True

        warnings_rapprochement = [
            rec for rec in caplog.records
            if rec.levelno >= logging.WARNING
            and "Paiement auto rapprochement" in rec.getMessage()
        ]
        assert warnings_rapprochement == []
    finally:
        conn.close()

def test_vrai_echec_creation_sur_flux_non_solde_warning_et_false(db_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)

        id_transaction = _insert_bien_locataire_flux(
            conn, total_appele=50000, total_encaisse_reel=20000
        )
        _insert_ligne_bancaire(conn, "RB_LF7_3", "SOC_LF7", 20000)
        conn.commit()

        def _casse(*_args, **_kwargs):
            raise sqlite3.OperationalError("database is locked (simulation test)")

        monkeypatch.setattr("db.loyers.ajouter_paiement_detail", _casse)

        with caplog.at_level(logging.WARNING):
            result = tenter_rapprochement_auto(conn, id_societe="SOC_LF7")

        assert result["exact"] == 0
        assert result["total"] == 0
        assert result["paiements_auto_echecs"] == 1
        assert result["details"] == []
        (note,) = result["lignes_paiement_echoue"]
        assert note["id_ligne"] == "RB_LF7_3" and "NON rapprochée" in note["remarque"]

        warnings_rapprochement = [
            rec for rec in caplog.records
            if rec.levelno >= logging.WARNING
            and "Paiement auto rapprochement" in rec.getMessage()
        ]
        assert len(warnings_rapprochement) == 1

        ligne = conn.execute(
            "SELECT statut, id_transaction FROM releve_bancaire WHERE id_ligne='RB_LF7_3'"
        ).fetchone()
        assert ligne["statut"] == "Non rapproché"
        assert not ligne["id_transaction"]
        flux = conn.execute(
            "SELECT rapproche, total_encaisse_reel FROM flux_financiers WHERE id_transaction=?",
            (id_transaction,),
        ).fetchone()
        assert flux["rapproche"] == 0 and flux["total_encaisse_reel"] == 20000
    finally:
        conn.close()

if __name__ == '__main__':
    pytest.main([__file__, '-v'])

def test_l7m1_flux_appel_nul_pas_traite_comme_solde(db_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)

        _insert_bien_locataire_flux(
            conn, total_appele=0, total_encaisse_reel=100
        )

        _insert_ligne_bancaire(conn, "RB_LF7_M1", "SOC_LF7", 100)
        conn.commit()

        def _casse(*_args, **_kwargs):
            raise sqlite3.OperationalError("database is locked (simulation test)")

        monkeypatch.setattr("db.loyers.ajouter_paiement_detail", _casse)

        with caplog.at_level(logging.WARNING):
            result = tenter_rapprochement_auto(conn, id_societe="SOC_LF7")

        assert result["total"] == 0 and result["details"] == []
        assert result["paiements_auto_echecs"] == 1
        assert len(result["lignes_paiement_echoue"]) == 1
        assert conn.execute("SELECT statut FROM releve_bancaire WHERE id_ligne='RB_LF7_M1'").fetchone()[0] \
            == "Non rapproché"
    finally:
        conn.close()

def test_l7m2_partiel_deja_saisi_saute_sans_bruit(db_test, caplog):
    """Documentation retirée de la version publique."""
    from database import get_paiements_detail

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        id_transaction = _insert_bien_locataire_flux(
            conn, total_appele=50000, total_encaisse_reel=30000
        )

        _insert_ligne_bancaire(conn, "RB_LF7_M2", "SOC_LF7", 30000)
        conn.commit()

        with caplog.at_level(logging.WARNING):
            result = tenter_rapprochement_auto(conn, id_societe="SOC_LF7")

        assert result["total"] == 1
        assert result["paiements_auto_echecs"] == 0
        assert result["details"][0]["paiement_auto_ok"] is True

        assert get_paiements_detail(id_transaction) == []
        assert not [r for r in caplog.records
                    if "Paiement auto rapprochement" in r.getMessage()]

        encaisse = conn.execute(
            "SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction=?",
            (id_transaction,),
        ).fetchone()[0]
        assert encaisse == 30000
    finally:
        conn.close()
