"""Documentation retirée de la version publique."""
import io
import sqlite3

import pytest

from db.operations import (
    tenter_rapprochement_auto,
    annuler_rapprochement_approx,
    enregistrer_rapport_import,
    get_rapport_import,
)

def _insert_societe(conn, id_societe="SOC_A"):
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
        VALUES (?, 'Societe Test', 'SCI', 'IR', 0)
        """,
        (id_societe,),
    )

def _insert_bien_locataire_flux(conn, id_societe="SOC_A", id_locataire="LOC_A",
                                 nom="Alice Durand", mois="2026-03", total_appele=50000):
    conn.execute(
        """
        INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
        VALUES (?, ?, '1 rue Test', 40, 0)
        """,
        (f"BIEN_{id_locataire}", id_societe),
    )
    conn.execute(
        """
        INSERT INTO locataires
            (id_locataire, identite_complete, id_bien_affecte, statut_locataire, archive)
        VALUES (?, ?, ?, 'Actif', 0)
        """,
        (id_locataire, nom, f"BIEN_{id_locataire}"),
    )

    id_transaction = f"FLUX_{id_locataire}_{mois}"
    conn.execute(
        """
        INSERT INTO flux_financiers
            (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, total_appele,
             total_encaisse_reel, statut_paiement, rapproche)
        VALUES (?, ?, ?, ?, ?, ?, 'En attente', 0)
        """,
        (id_transaction, mois, id_locataire, total_appele, total_appele, total_appele),
    )
    return id_transaction

def test_tenter_rapprochement_auto_retourne_le_detail_par_ligne(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        _insert_bien_locataire_flux(conn, total_appele=50000)
        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
            VALUES ('RB_1', 'SOC_A', '2026-03-05', 'Virement loyer', 50000, 'credit', 'Non rapproché')
            """
        )
        conn.commit()

        result = tenter_rapprochement_auto(conn, id_societe="SOC_A")

        assert result["exact"] == 1
        assert result["total"] == 1
        assert "details" in result
        assert len(result["details"]) == 1
        detail = result["details"][0]
        assert detail["id_ligne"] == "RB_1"
        assert detail["passe"] == "exact"
        assert detail["statut"] == "Rapproché"
        assert detail["score"] == 100
        assert detail["montant_centimes"] == 50000
        assert detail["cible_libelle"] == "Alice Durand"
    finally:
        conn.close()

def test_tenter_rapprochement_auto_montant_approche_propose_sans_relier(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        _insert_bien_locataire_flux(conn, total_appele=50000)

        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
            VALUES ('RB_2', 'SOC_A', '2026-03-05', 'Vir loyer approx', 49850, 'credit', 'Non rapproché')
            """
        )
        conn.commit()

        result = tenter_rapprochement_auto(conn, id_societe="SOC_A")

        assert result["tolerant_montant"] == 0 and result["total"] == 0 and result["details"] == []
        (proposition,) = result["lignes_propositions"]
        assert proposition["id_ligne"] == "RB_2"
        assert "498,50" in proposition["remarque"] and "500,00" in proposition["remarque"]

        row = conn.execute(
            "SELECT statut, score_confiance FROM releve_bancaire WHERE id_ligne='RB_2'"
        ).fetchone()
        assert row["statut"] == "Non rapproché"
        assert row["score_confiance"] is None
    finally:
        conn.close()

def test_upload_redirige_vers_ecran_recapitulatif(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        _insert_bien_locataire_flux(conn, total_appele=1234)
        conn.commit()
    finally:
        conn.close()

    csv_body = "Date;Libelle;Montant\n01/03/2026;Virement Alice Durand;12,34\n"
    response = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_A",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve.csv"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    assert "/rapprochement/import/" in response.headers["Location"]

def test_ecran_recapitulatif_affiche_les_trois_blocs(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        _insert_bien_locataire_flux(conn, id_locataire="LOC_A", nom="Alice Durand",
                                     mois="2026-03", total_appele=1234)
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date;Libelle;Montant\n"
        "01/03/2026;Virement Alice Durand;12,34\n"
        "02/03/2026;Operation totalement inconnue;999,99\n"
    )
    upload = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_A",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve.csv"),
        },
        content_type="multipart/form-data",
    )
    location = upload.headers["Location"]

    recap = app_test.get(location)
    assert recap.status_code == 200
    html = recap.data.decode("utf-8")

    assert "rapproché" in html.lower()
    assert "suggestion" in html.lower()
    assert "sans correspondance" in html.lower()

    assert "Operation totalement inconnue" in html

def test_compte_rendu_import_conserve_tous_les_rejets_au_dela_de_trois(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        conn.commit()
    finally:
        conn.close()

    lignes_invalides = "\n".join(
        f";Ligne invalide {i};10,00" for i in range(1, 6)
    )
    csv_body = f"Date;Libelle;Montant\n{lignes_invalides}\n01/03/2026;Ligne valide;10,00\n"

    upload = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_A",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve.csv"),
        },
        content_type="multipart/form-data",
    )
    location = upload.headers["Location"]
    id_import = location.rstrip("/").rsplit("/", 1)[-1]

    rapport = get_rapport_import(id_import)
    assert rapport is not None
    assert rapport["nb_rejets"] == 5
    assert len(rapport["rejets"]) == 5

    recap = app_test.get(location)
    assert recap.status_code == 200
    html = recap.data.decode("utf-8")
    for i in range(1, 6):
        assert f"Ligne {i + 1}" in html

def test_annuler_rapprochement_approx_retire_le_paiement_et_remet_non_rapproche(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        _insert_bien_locataire_flux(conn, total_appele=50000)
        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens, statut,
                 id_transaction, id_transaction_matched, score_confiance)
            VALUES ('RB_3', 'SOC_A', '2026-03-05', 'Vir loyer approx', 49850, 'credit',
                    'Rapproché (approx)', 'FLUX_LOC_A_2026-03', 'FLUX_LOC_A_2026-03', 70)
            """
        )
        conn.execute("UPDATE flux_financiers SET rapproche=1 WHERE id_transaction='FLUX_LOC_A_2026-03'")
        conn.execute(
            """
            INSERT INTO flux_paiements_details
                (id_transaction, date_paiement, montant_paye, mode_paiement, reference_paiement)
            VALUES ('FLUX_LOC_A_2026-03', '2026-03-05', 49850, 'Virement bancaire',
                    'Rapprochement auto #RB_3')
            """
        )
        conn.commit()

        paiement_avant = conn.execute(
            "SELECT COUNT(*) AS n FROM flux_paiements_details WHERE id_transaction='FLUX_LOC_A_2026-03'"
        ).fetchone()
        assert paiement_avant["n"] == 1
    finally:
        conn.close()

    resultat = annuler_rapprochement_approx("RB_3")
    assert resultat["ok"] is True

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        apres = conn.execute(
            "SELECT statut, id_transaction FROM releve_bancaire WHERE id_ligne='RB_3'"
        ).fetchone()
        assert apres["statut"] == "Non rapproché"
        assert not apres["id_transaction"]

        flux = conn.execute(
            "SELECT rapproche FROM flux_financiers WHERE id_transaction='FLUX_LOC_A_2026-03'"
        ).fetchone()
        assert flux["rapproche"] == 0

        paiement_apres = conn.execute(
            "SELECT COUNT(*) AS n FROM flux_paiements_details WHERE id_transaction='FLUX_LOC_A_2026-03'"
        ).fetchone()
        assert paiement_apres["n"] == 0
    finally:
        conn.close()

def test_annuler_rapprochement_approx_refuse_les_autres_passes(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        _insert_bien_locataire_flux(conn, total_appele=50000)
        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
            VALUES ('RB_4', 'SOC_A', '2026-03-05', 'Vir loyer exact', 50000, 'credit', 'Non rapproché')
            """
        )
        conn.commit()
        tenter_rapprochement_auto(conn, id_societe="SOC_A")
        conn.commit()
    finally:
        conn.close()

    resultat = annuler_rapprochement_approx("RB_4")
    assert resultat["ok"] is False

    conn = sqlite3.connect(db_test)
    try:
        row = conn.execute(
            "SELECT statut FROM releve_bancaire WHERE id_ligne='RB_4'"
        ).fetchone()
        assert row[0] == "Rapproché"
    finally:
        conn.close()

def test_route_annuler_approx_fonctionne_de_bout_en_bout(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        _insert_bien_locataire_flux(conn, total_appele=50000)
        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
            VALUES ('RB_5', 'SOC_A', '2026-03-05', 'Vir loyer approx', 49850, 'credit', 'Non rapproché')
            """
        )
        conn.commit()
        tenter_rapprochement_auto(conn, id_societe="SOC_A")
        conn.commit()
    finally:
        conn.close()

    response = app_test.post("/rapprochement/RB_5/annuler", data={})
    assert response.status_code == 302

    conn = sqlite3.connect(db_test)
    try:
        row = conn.execute(
            "SELECT statut FROM releve_bancaire WHERE id_ligne='RB_5'"
        ).fetchone()
        assert row[0] == "Non rapproché"
    finally:
        conn.close()

def test_garde_fou_societes_differentes_toujours_actif(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        _insert_societe(conn, "SOC_B")
        id_transaction = _insert_bien_locataire_flux(
            conn, id_societe="SOC_B", id_locataire="LOC_B", total_appele=10000
        )
        conn.execute(
            """
            INSERT INTO releve_bancaire
                (id_ligne, id_societe, date_operation, libelle, montant, sens, statut)
            VALUES ('RB_SOC', 'SOC_A', '2026-03-05', 'Vir', 10000, 'credit', 'Non rapproché')
            """
        )
        conn.commit()
    finally:
        conn.close()

    response = app_test.post(
        "/rapprochement/RB_SOC/matcher",
        data={"id_transaction": id_transaction},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "sociétés différentes" in response.data.decode("utf-8").lower()

def test_deduplication_hash_toujours_active_apres_mission_r06(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        conn.commit()
    finally:
        conn.close()

    csv_body = "Date;Libelle;Montant\n04/03/2026;Operation unique;10,00\n"
    app_test.post(
        "/rapprochement/upload",
        data={"id_societe": "SOC_A", "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve1.csv")},
        content_type="multipart/form-data",
    )
    app_test.post(
        "/rapprochement/upload",
        data={"id_societe": "SOC_A", "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve2.csv")},
        content_type="multipart/form-data",
    )

    conn = sqlite3.connect(db_test)
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE id_societe='SOC_A'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert count == 1
