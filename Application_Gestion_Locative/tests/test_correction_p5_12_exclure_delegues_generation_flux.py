"""Documentation retirée de la version publique."""
import sqlite3

from db.loyers import (
    generer_flux_mensuels,
    get_avis_envoi_mois,
    get_impayes,
    preview_flux_mensuels,
)
from services.comptabilite_alertes import flux_non_rapproches, loyers_non_encaisses

def _seed_societe_bien_locataire(
    db_path,
    *,
    suffixe,
    gestion_deleguee,
    identite,
):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, archive)
        VALUES (?, ?, 0)
        """,
        (f"soc_{suffixe}", f"SCI {suffixe}"),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, statut_bien, archive,
            gestion_deleguee
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"bien_{suffixe}",
            f"soc_{suffixe}",
            f"{suffixe} rue du Test",
            "Appartement",
            "Vide",
            42.0,
            70000,
            5000,
            "Occupe",
            0,
            gestion_deleguee,
        ),
    )
    conn.execute(
        """
        INSERT INTO locataires (
            id_locataire, id_bien_affecte, identite_complete,
            email_contact, date_entree_bail, date_expiration_bail,
            statut_locataire, loyer_hc_bail, charges_bail,
            loyer_hc_indexe, charges_actuelles, consentement_email, archive
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"loc_{suffixe}",
            f"bien_{suffixe}",
            identite,
            f"{suffixe}@example.test",
            "2026-01-01",
            "2028-12-31",
            "Actif",
            70000,
            5000,
            70000,
            5000,
            1,
            0,
        ),
    )
    conn.commit()
    conn.close()
    return {
        "id_societe": f"soc_{suffixe}",
        "id_bien": f"bien_{suffixe}",
        "id_locataire": f"loc_{suffixe}",
    }

def _insert_flux_impaye(db_path, *, id_locataire, mois, total_appele=75000):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire,
            loyer_hc_appele, charges_appelees, total_appele,
            total_encaisse_reel, date_encaissement, solde_comptable,
            statut_paiement, type_document, numero_quittance,
            notes_paiement, rapproche, archive, report_mois_precedent
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"FLUX-{id_locataire}-{mois}",
            mois,
            id_locataire,
            70000,
            5000,
            total_appele,
            0,
            "",
            -total_appele,
            "En attente",
            "Quittance",
            f"Q-{mois}-{id_locataire}",
            "",
            0,
            0,
            0,
        ),
    )
    conn.commit()
    conn.close()

def _insert_flux_encaisse(db_path, *, id_locataire, mois, total_appele=75000):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire,
            loyer_hc_appele, charges_appelees, total_appele,
            total_encaisse_reel, date_encaissement, solde_comptable,
            statut_paiement, type_document, numero_quittance,
            notes_paiement, rapproche, archive, report_mois_precedent
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"FLUX-ENCAISSE-{id_locataire}-{mois}",
            mois,
            id_locataire,
            70000,
            5000,
            total_appele,
            total_appele,
            f"{mois}-05",
            0,
            "Encaissé",
            "Quittance",
            f"Q-ENCAISSE-{mois}-{id_locataire}",
            "",
            0,
            0,
            0,
        ),
    )
    conn.commit()
    conn.close()

def test_generer_flux_exclut_bien_delegue(db_test):
    """Documentation retirée de la version publique."""
    delegue = _seed_societe_bien_locataire(
        db_test,
        suffixe="delegue",
        gestion_deleguee=1,
        identite="Locataire Delegue",
    )

    nb_crees, nb_existants, nb_bail_expire = generer_flux_mensuels("2026-05")

    conn = sqlite3.connect(db_test)
    count_flux = conn.execute(
        "SELECT COUNT(*) FROM flux_financiers WHERE id_locataire = ?",
        (delegue["id_locataire"],),
    ).fetchone()[0]
    conn.close()

    assert nb_crees == 0
    assert nb_existants == 0
    assert nb_bail_expire == 0
    assert count_flux == 0

def test_generer_flux_inclut_bien_direct(db_test):
    """Documentation retirée de la version publique."""
    direct = _seed_societe_bien_locataire(
        db_test,
        suffixe="direct",
        gestion_deleguee=0,
        identite="Locataire Direct",
    )

    nb_crees, nb_existants, nb_bail_expire = generer_flux_mensuels("2026-05")

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        """
        SELECT statut_paiement, total_appele
        FROM flux_financiers
        WHERE id_locataire = ?
        """,
        (direct["id_locataire"],),
    ).fetchone()
    conn.close()

    assert nb_crees == 1
    assert nb_existants == 0
    assert nb_bail_expire == 0
    assert row == ("En attente", 75000)

def test_preview_flux_exclut_bien_delegue(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe_bien_locataire(
        db_test,
        suffixe="delegue_preview",
        gestion_deleguee=1,
        identite="Delegue Preview",
    )
    direct = _seed_societe_bien_locataire(
        db_test,
        suffixe="direct_preview",
        gestion_deleguee=0,
        identite="Direct Preview",
    )

    rows, nb_bail_expire = preview_flux_mensuels("2026-05")
    ids = {row["id_locataire"] for row in rows}

    assert nb_bail_expire == 0
    assert direct["id_locataire"] in ids
    assert "loc_delegue_preview" not in ids

def test_get_impayes_exclut_bien_delegue(db_test):
    """Documentation retirée de la version publique."""
    delegue = _seed_societe_bien_locataire(
        db_test,
        suffixe="delegue_impaye",
        gestion_deleguee=1,
        identite="Delegue Impaye",
    )
    direct = _seed_societe_bien_locataire(
        db_test,
        suffixe="direct_impaye",
        gestion_deleguee=0,
        identite="Direct Impaye",
    )
    _insert_flux_impaye(db_test, id_locataire=delegue["id_locataire"], mois="2026-05")
    _insert_flux_impaye(db_test, id_locataire=direct["id_locataire"], mois="2026-05")

    impayes = get_impayes()
    ids = {row["id_locataire"] for row in impayes}

    assert direct["id_locataire"] in ids
    assert delegue["id_locataire"] not in ids

def test_get_avis_envoi_mois_exclut_bien_delegue(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe_bien_locataire(
        db_test,
        suffixe="delegue_avis",
        gestion_deleguee=1,
        identite="Delegue Avis",
    )
    direct = _seed_societe_bien_locataire(
        db_test,
        suffixe="direct_avis",
        gestion_deleguee=0,
        identite="Direct Avis",
    )

    avis = get_avis_envoi_mois("2026-05")
    ids = {row["id_locataire"] for row in avis}

    assert direct["id_locataire"] in ids
    assert "loc_delegue_avis" not in ids

def test_alertes_comptables_flux_locataire_restent_reservees_aux_biens_directs(db_test):
    """Documentation retirée de la version publique."""
    delegue = _seed_societe_bien_locataire(
        db_test,
        suffixe="delegue_compta",
        gestion_deleguee=1,
        identite="Delegue Comptable",
    )
    direct = _seed_societe_bien_locataire(
        db_test,
        suffixe="direct_compta",
        gestion_deleguee=0,
        identite="Direct Comptable",
    )
    _insert_flux_impaye(db_test, id_locataire=delegue["id_locataire"], mois="2026-01")
    _insert_flux_impaye(db_test, id_locataire=direct["id_locataire"], mois="2026-01")
    _insert_flux_encaisse(db_test, id_locataire=delegue["id_locataire"], mois="2026-02")
    _insert_flux_encaisse(db_test, id_locataire=direct["id_locataire"], mois="2026-02")

    loyers = loyers_non_encaisses(annee=2026, limite_jours=0)
    flux = flux_non_rapproches(annee=2026)
    ids_loyers = {row["id_locataire"] for row in loyers}
    ids_flux = {row["id_locataire"] for row in flux}

    assert direct["id_locataire"] in ids_loyers
    assert delegue["id_locataire"] not in ids_loyers
    assert direct["id_locataire"] in ids_flux
    assert delegue["id_locataire"] not in ids_flux
