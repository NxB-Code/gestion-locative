import sqlite3
import pytest

from services.cloture_mensuelle_directe import (
    construire_cloture_mensuelle_locatif_direct,
)


def _seed_cp10(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        ("soc_cp10", "SCI CP10",),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, statut_bien, archive,
            gestion_deleguee
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (
            "bien_cp10_direct",
            "soc_cp10",
            "10 rue Direct",
            "Appartement",
            "Vide",
            42.0,
            70000,
            10000,
            "Occupe",
            0,
        ),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, statut_bien, archive,
            gestion_deleguee
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (
            "bien_cp10_absent",
            "soc_cp10",
            "11 rue Sans Flux",
            "Appartement",
            "Vide",
            42.0,
            70000,
            10000,
            "Occupe",
            0,
        ),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, statut_bien, archive,
            gestion_deleguee
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (
            "bien_cp10_delegue",
            "soc_cp10",
            "12 rue Deleguee",
            "Appartement",
            "Meuble",
            42.0,
            70000,
            10000,
            "Occupe",
            1,
        ),
    )
    locataires = [
        ("loc_cp10_direct", "bien_cp10_direct", "Loc Direct"),
        ("loc_cp10_absent", "bien_cp10_absent", "Loc Sans Flux"),
        ("loc_cp10_delegue", "bien_cp10_delegue", "Loc Delegue"),
    ]
    for id_locataire, id_bien, nom in locataires:
        conn.execute(
            """
            INSERT INTO locataires (
                id_locataire, id_bien_affecte, identite_complete,
                email_contact, date_entree_bail, date_expiration_bail,
                statut_locataire, loyer_hc_bail, charges_bail,
                loyer_hc_indexe, charges_actuelles, archive
            ) VALUES (?, ?, ?, ?, ?, ?, 'Actif', 70000, 10000, 70000, 10000, 0)
            """,
            (
                id_locataire,
                id_bien,
                nom,
                f"{id_locataire}@example.test",
                "2026-01-01",
                "2026-12-31",
            ),
        )
    flux_rows = [
        ("flux_cp10_direct", "loc_cp10_direct", 80000, 80000, "Soldé", 1),
        ("flux_cp10_delegue", "loc_cp10_delegue", 80000, 0, "Impayé", 0),
    ]
    for id_flux, id_locataire, total_appele, total_encaisse, statut, rapproche in flux_rows:
        conn.execute(
            """
            INSERT INTO flux_financiers (
                id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                statut_paiement, type_document, numero_quittance, archive,
                rapproche
            ) VALUES (?, '2026-03', ?, 70000, 10000, ?, ?, '2026-03-05',
                      ?, ?, 'Quittance', ?, 0, ?)
            """,
            (
                id_flux,
                id_locataire,
                total_appele,
                total_encaisse,
                total_appele - total_encaisse,
                statut,
                f"Q-{id_flux}",
                rapproche,
            ),
        )
    conn.execute(
        """
        INSERT INTO documents_flux (id_transaction, nom_fichier, chemin_fichier, date_ajout, archive)
        VALUES ('flux_cp10_direct', 'preuve.pdf', 'preuve.pdf', '2026-03-05', 0)
        """
    )
    conn.execute(
        """
        INSERT INTO flux_paiements_details (
            id_transaction, date_paiement, montant_paye, mode_paiement, reference_paiement
        ) VALUES ('flux_cp10_direct', '2026-03-05', 80000, 'Virement', 'REF-CP10')
        """
    )
    conn.commit()
    conn.close()


def _count_tables(db_path):
    tables = [
        "societes",
        "biens",
        "locataires",
        "flux_financiers",
        "documents_flux",
        "flux_paiements_details",
        "communications",
        "quittances_importees",
    ]
    conn = sqlite3.connect(db_path)
    try:
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    finally:
        conn.close()


@pytest.mark.parametrize("ecart", (1, 2))
def test_cp10_signale_dette_minimale(db_test, ecart):
    _seed_cp10(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE flux_financiers SET total_encaisse_reel=?, solde_comptable=?, "
                 "statut_paiement='Partiel' WHERE id_transaction='flux_cp10_direct'",
                 (80000 - ecart, ecart))
    conn.execute("UPDATE flux_paiements_details SET montant_paye=? "
                 "WHERE id_transaction='flux_cp10_direct'", (80000 - ecart,))
    conn.commit()
    conn.close()
    vue = construire_cloture_mensuelle_locatif_direct("2026-03", id_societe="soc_cp10")
    ligne = next(ligne for ligne in vue["lignes"] if ligne["id_locataire"] == "loc_cp10_direct")
    assert ligne["solde"] == ecart
    assert ligne["statut_cloture"] == "a_verifier"
    assert ligne["document_paiement"]["code"] == "recu_partiel"


def test_cp10_service_exclut_delegue_et_remonte_preuves(db_test):
    _seed_cp10(db_test)

    vue = construire_cloture_mensuelle_locatif_direct("2026-03", id_societe="soc_cp10")
    lignes = {ligne["id_locataire"]: ligne for ligne in vue["lignes"]}

    assert set(lignes) == {"loc_cp10_direct", "loc_cp10_absent"}
    assert vue["resume"]["total_locataires"] == 2
    assert vue["resume"]["total_appele"] == 80000
    assert vue["resume"]["total_encaisse"] == 80000

    direct = lignes["loc_cp10_direct"]
    assert direct["statut_cloture"] == "pret"
    assert direct["document_paiement"]["code"] == "quittance"
    assert direct["preuve_paiement"]["ok"] is True
    assert direct["nb_documents"] == 1
    assert direct["nb_paiements"] == 1
    assert direct["lien_quittance"].startswith("/quittances/a-la-demande")

    absent = lignes["loc_cp10_absent"]
    assert absent["statut_cloture"] == "a_preparer"
    assert "Flux du mois absent" in absent["alertes"]


def test_cp10_route_get_200_et_ne_modifie_pas_tables(app_test, db_test):
    _seed_cp10(db_test)
    app_test.get("/rapports")
    avant = _count_tables(db_test)

    response = app_test.get("/rapports/cloture-mensuelle?mois=2026-03&societe=soc_cp10")
    html = response.get_data(as_text=True)
    apres = _count_tables(db_test)

    assert response.status_code == 200
    assert "Clôture mensuelle directe" in html
    assert "Loc Direct" in html
    assert "Loc Sans Flux" in html
    assert "Loc Delegue" not in html
    assert "Prêt à clôturer" in html
    assert "Flux du mois absent" in html
    assert avant == apres
