"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3
from datetime import date

def _insert_societe(conn, id_societe="SOC-SP12"):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (id_societe, f"Societe {id_societe}"),
    )
    conn.execute(
        """
        INSERT OR REPLACE INTO comptes_bancaires
            (id_compte, id_societe, libelle, banque, iban_masque, actif, archive)
        VALUES (?, ?, ?, 'Banque test', 'FR76 **** 1234', 1, 0)
        """,
        (f"CB-{id_societe}", id_societe, f"Compte {id_societe}"),
    )

def _insert_bien(
    conn,
    id_bien,
    *,
    id_societe="SOC-SP12",
    delegue=False,
    statut="Loue",
    gestionnaire_nom="Cabinet Test",
    gestionnaire_date_fin="2026-05-31",
):
    conn.execute(
        """
        INSERT OR REPLACE INTO biens (
            id_bien, id_societe, adresse_complete, usage_bien,
            annee_construction, regime_location, surface_m2, statut_bien,
            loyer_hc_base, charges_base, gestion_deleguee,
            gestionnaire_nom, gestionnaire_date_debut, gestionnaire_date_fin,
            archive
        ) VALUES (?, ?, ?, 'habitation_nu', 2010, 'Vide', 45.0, ?,
                  80000, 9000, ?, ?, '2026-01-01', ?, 0)
        """,
        (
            id_bien,
            id_societe,
            f"12 rue Test {id_bien}",
            statut,
            1 if delegue else 0,
            gestionnaire_nom,
            gestionnaire_date_fin,
        ),
    )

def _insert_locataire_bail(conn, id_bien, id_locataire):
    conn.execute(
        """
        INSERT OR REPLACE INTO locataires (
            id_locataire, id_bien_affecte, identite_complete, statut_locataire,
            date_entree_bail, date_expiration_bail, loyer_hc_bail,
            charges_bail, depot_garantie, archive
        ) VALUES (?, ?, ?, 'Actif', '2026-01-01', '2029-01-01',
                  80000, 9000, 80000, 0)
        """,
        (id_locataire, id_bien, f"Locataire {id_bien}"),
    )
    conn.execute(
        """
        INSERT INTO baux (
            id_locataire, statut, date_debut, date_fin,
            loyer_hc_bail, charges_bail, depot_garantie_bail, regime_location
        ) VALUES (?, 'En cours', '2026-01-01', '2029-01-01',
                  80000, 9000, 80000, 'Vide')
        """,
        (id_locataire,),
    )

def _insert_documents_obligatoires(conn, id_bien):
    rows = conn.execute(
        """
        SELECT type_document
        FROM documents_obligatoires_par_usage
        WHERE usage_bien = 'habitation_nu' AND COALESCE(obligatoire, 0) = 1
        """
    ).fetchall()
    for index, row in enumerate(rows):
        type_document = row[0]
        id_document = f"DOC-{id_bien}-{index}"
        conn.execute(
            """
            INSERT OR REPLACE INTO documents (
                id_document, type_entite, id_entite, type_document,
                date_emission, date_expiration, nom_affiche, statut, archive
            ) VALUES (?, 'bien', ?, ?, '2026-01-01', '2036-01-01', ?, 'Valide', 0)
            """,
            (id_document, id_bien, type_document, f"{type_document} {id_bien}"),
        )
        conn.execute(
            "INSERT OR REPLACE INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, 'direct')",
            (id_document, id_bien),
        )
    conn.execute(
        """
        INSERT OR REPLACE INTO documents (
            id_document, type_entite, id_entite, type_document,
            date_emission, nom_affiche, statut, archive
        ) VALUES (?, 'bien', ?, 'mandat_gestion', '2026-01-01', 'Mandat de gestion', 'Valide', 0)
        """,
        (f"DOC-MANDAT-{id_bien}", id_bien),
    )

def _insert_mandat_canonique_termine(conn, id_bien):
    conn.execute(
        "INSERT OR REPLACE INTO gestionnaires (id_gestionnaire, nom, statut) VALUES ('GES-SP12', 'Cabinet Test', 'Actif')"
    )
    conn.execute(
        """
        INSERT OR REPLACE INTO bien_gestionnaires
            (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat, type_mandat)
        VALUES (?, 'GES-SP12', '2026-01-01', '2026-05-31', 'gestion_locative')
        """,
        (id_bien,),
    )

def _insert_crg(conn, id_bien, *, avec_pdf=True):
    conn.execute(
        """
        INSERT OR REPLACE INTO versements_gestionnaire (
            id_versement, id_bien, date_versement, periode_debut, periode_fin,
            loyer_brut_encaisse, honoraires_gestionnaire, montant_net_recu,
            gestionnaire_nom, pdf_cr_chemin, date_import
        ) VALUES (?, ?, '2026-05-05', '2026-04-01', '2026-04-30',
                  80000, 4000, 76000, 'Cabinet Test', ?, '2026-05-06T10:00:00')
        """,
        (f"VERS-{id_bien}", id_bien, "uploads/crg.pdf" if avec_pdf else ""),
    )
    conn.execute(
        """
        INSERT OR REPLACE INTO quittances_importees (
            id_quittance_importee, id_bien, mois_couvert, emetteur,
            montant_total, fichier_pdf_chemin, date_import
        ) VALUES (?, ?, '2026-04', 'Cabinet Test', 89000,
                  'uploads/quittance.pdf', '2026-05-06T10:00:00')
        """,
        (f"QIMP-{id_bien}", id_bien),
    )

def _insert_flux_direct(conn, id_locataire):
    conn.execute(
        """
        INSERT OR REPLACE INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
            charges_appelees, total_appele, total_encaisse_reel,
            statut_paiement, type_document, archive
        ) VALUES ('FLUX-SP12', '2026-06', ?, 80000, 9000, 89000, 89000,
                  'En attente', 'Quittance', 0)
        """,
        (id_locataire,),
    )

def _bien_delegue_complet(conn, id_bien="B-SP12-DEL"):
    _insert_societe(conn)
    _insert_bien(conn, id_bien, delegue=True)
    _insert_locataire_bail(conn, id_bien, "LOC-SP12-DEL")
    _insert_documents_obligatoires(conn, id_bien)
    _insert_mandat_canonique_termine(conn, id_bien)
    _insert_crg(conn, id_bien, avec_pdf=True)

def test_statut_reprise_direct_exploitable_exige_validation_explicite():
    from services.controle_bascule import (
        STATUT_REPRISE_DOUBLE_SUIVI,
        STATUT_REPRISE_EXPLOITABLE,
        determiner_statut_reprise_direct,
    )

    assert determiner_statut_reprise_direct(
        mode_direct=True,
        nb_points_a_preparer=0,
        nb_points_a_verifier=0,
    ) == STATUT_REPRISE_DOUBLE_SUIVI

    assert determiner_statut_reprise_direct(
        mode_direct=True,
        nb_points_a_preparer=0,
        nb_points_a_verifier=0,
        validation_bailleur=True,
        premier_cycle_direct_valide=True,
    ) == STATUT_REPRISE_EXPLOITABLE

def test_resume_preuves_deleguees_reste_distinct_des_flux_directs(db_test):
    from services.gestion_deleguee_synthese import resumer_preuves_gestion_deleguee_bien

    conn = sqlite3.connect(db_test)
    _bien_delegue_complet(conn, "B-SP12-PREUVES")
    conn.commit()
    conn.close()

    resume = resumer_preuves_gestion_deleguee_bien(
        "B-SP12-PREUVES",
        annee=2026,
        today=date(2026, 6, 1),
    )

    assert resume["nb_versements"] == 1
    assert resume["nb_quittances_importees"] == 1
    assert resume["nb_versements_sans_document"] == 0
    assert resume["statut_crg"]["date_dernier"] == "2026-05-05"

def test_checklist_delegue_complet_reste_pret_pour_saisie_manuelle(db_test):
    from services.checklist_documents import construire_checklist_reprise_direct_bien
    from services.controle_bascule import STATUT_REPRISE_PRET_SAISIE

    conn = sqlite3.connect(db_test)
    _bien_delegue_complet(conn)
    conn.commit()
    conn.close()

    checklist = construire_checklist_reprise_direct_bien(
        "B-SP12-DEL",
        aujourd_hui=date(2026, 6, 1),
    )

    assert checklist["statut"] == STATUT_REPRISE_PRET_SAISIE
    assert checklist["mode_direct"] is False
    assert "direct logiciel exploitable" in [s["code"] for s in checklist["statuts_possibles"]]
    assert checklist["compteurs"]["a_preparer"] == 0

def test_checklist_delegue_incomplet_reste_a_preparer(db_test):
    from services.checklist_documents import construire_checklist_reprise_direct_bien
    from services.controle_bascule import STATUT_REPRISE_A_PREPARER

    conn = sqlite3.connect(db_test)
    _insert_societe(conn)
    _insert_bien(
        conn,
        "B-SP12-INCOMPLET",
        delegue=True,
        gestionnaire_nom="",
        gestionnaire_date_fin="",
    )
    conn.commit()
    conn.close()

    checklist = construire_checklist_reprise_direct_bien(
        "B-SP12-INCOMPLET",
        aujourd_hui=date(2026, 6, 1),
    )

    assert checklist["statut"] == STATUT_REPRISE_A_PREPARER
    assert checklist["compteurs"]["a_preparer"] >= 1

def test_checklist_bien_direct_a_qualifier_sans_validation(db_test):
    from services.checklist_documents import construire_checklist_reprise_direct_bien
    from services.controle_bascule import STATUT_REPRISE_DOUBLE_SUIVI

    conn = sqlite3.connect(db_test)
    _insert_societe(conn)
    _insert_bien(conn, "B-SP12-DIRECT", delegue=False, gestionnaire_nom="", gestionnaire_date_fin="2026-05-31")
    _insert_locataire_bail(conn, "B-SP12-DIRECT", "LOC-SP12-DIRECT")
    _insert_documents_obligatoires(conn, "B-SP12-DIRECT")
    _insert_crg(conn, "B-SP12-DIRECT", avec_pdf=True)
    _insert_flux_direct(conn, "LOC-SP12-DIRECT")
    conn.commit()
    conn.close()

    checklist = construire_checklist_reprise_direct_bien(
        "B-SP12-DIRECT",
        aujourd_hui=date(2026, 6, 1),
    )

    assert checklist["statut"] == STATUT_REPRISE_DOUBLE_SUIVI
    assert checklist["mode_direct"] is True

def test_checklist_bien_patrimonial_non_loue_n_exige_pas_locataire(db_test):
    from services.checklist_documents import construire_checklist_reprise_direct_bien

    conn = sqlite3.connect(db_test)
    _insert_societe(conn)
    _insert_bien(conn, "B-SP12-PATRIMOINE", delegue=False, statut="Disponible", gestionnaire_nom="")
    _insert_documents_obligatoires(conn, "B-SP12-PATRIMOINE")
    conn.commit()
    conn.close()

    checklist = construire_checklist_reprise_direct_bien(
        "B-SP12-PATRIMOINE",
        aujourd_hui=date(2026, 6, 1),
    )
    locataire_item = next(
        item
        for section in checklist["sections"]
        if section["code"] == "locatif"
        for item in section["items"]
        if item["code"] == "locataire_actif"
    )

    assert locataire_item["etat"] == "non_applicable"

def test_route_reprise_direct_est_lecture_seule(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _bien_delegue_complet(conn, "B-SP12-ROUTE")
    conn.commit()
    avant = conn.execute(
        "SELECT gestion_deleguee FROM biens WHERE id_bien = 'B-SP12-ROUTE'"
    ).fetchone()[0]
    nb_locataires_avant = conn.execute("SELECT COUNT(*) FROM locataires").fetchone()[0]
    nb_baux_avant = conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0]
    nb_flux_avant = conn.execute("SELECT COUNT(*) FROM flux_financiers").fetchone()[0]
    conn.close()

    response = app_test.get("/biens/B-SP12-ROUTE/reprise-direct")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Checklist de reprise en direct" in html
    assert "Cette page ne cree ni locataire, ni bail, ni flux, ni quittance, ni compte bancaire" in html
    assert "/gestion-deleguee" in html
    assert "/quittances/a-la-demande" in html

    conn = sqlite3.connect(db_test)
    apres = conn.execute(
        "SELECT gestion_deleguee FROM biens WHERE id_bien = 'B-SP12-ROUTE'"
    ).fetchone()[0]
    assert apres == avant == 1
    assert conn.execute("SELECT COUNT(*) FROM locataires").fetchone()[0] == nb_locataires_avant
    assert conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0] == nb_baux_avant
    assert conn.execute("SELECT COUNT(*) FROM flux_financiers").fetchone()[0] == nb_flux_avant
    conn.close()
