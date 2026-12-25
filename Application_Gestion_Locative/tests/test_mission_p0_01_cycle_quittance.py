import sqlite3
from io import BytesIO

import pytest
from pypdf import PdfReader

from db.loyers import (
    calculer_solde_comptable,
    get_quittance_trimestrielle,
    get_quittances_envoi_mois,
    get_quittances_liste,
    get_quittances_unifiees,
    get_quittance_annuelle,
    ajouter_paiement_detail,
    RefusSoumissionPaiement,
    qualifier_document_paiement,
)

@pytest.fixture
def cycle_quittance_db(db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("""
        INSERT OR IGNORE INTO societes (id_societe, nom_societe)
        VALUES ('soc_p0_01', 'SCI P0.01')
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2,
             loyer_hc_base, charges_base)
        VALUES ('bien_p0_01', 'soc_p0_01', '1 rue Test', 42.0,
                70000, 10000)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2,
             loyer_hc_base, charges_base)
        VALUES ('bien_p0_01_b', 'soc_p0_01', '2 rue Test', 42.0,
                70000, 10000)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, id_bien_affecte, identite_complete, email_contact,
             consentement_email, periodicite_quittance, statut_locataire,
             date_entree_bail, date_expiration_bail, loyer_hc_bail,
             charges_bail, depot_garantie, loyer_hc_indexe)
        VALUES ('loc_p0_01_t', 'bien_p0_01', 'locataire T.',
                'locataire.t@example.test', 1, 'Trimestrielle', 'Actif',
                '2026-01-01', '2026-12-31', 70000,
                10000, 70000, 70000)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, id_bien_affecte, identite_complete, email_contact,
             consentement_email, periodicite_quittance, statut_locataire,
             date_entree_bail, date_expiration_bail, loyer_hc_bail,
             charges_bail, depot_garantie, loyer_hc_indexe)
        VALUES ('loc_p0_01_autre', 'bien_p0_01_b', 'locataire test',
                'autre@example.test', 1, 'Mensuelle', 'Actif',
                '2026-01-01', '2026-12-31', 70000,
                10000, 70000, 70000)
    """)
    conn.commit()
    conn.close()
    return db_test

def insert_flux(
    db_path,
    id_transaction,
    mois,
    total_appele,
    total_encaisse,
    statut,
    ignore_check_constraints=True,
    id_locataire="loc_p0_01_t",
):
    conn = sqlite3.connect(db_path)
    if ignore_check_constraints:
        conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("""
        INSERT INTO flux_financiers
            (id_transaction, mois_facturation, id_locataire,
             loyer_hc_appele, charges_appelees, total_appele,
             total_encaisse_reel, date_encaissement, solde_comptable,
             statut_paiement, type_document, numero_quittance, archive)
        VALUES (?, ?, ?, 70000, 10000, ?,
                ?, '2026-01-05', ?, ?, 'Quittance', ?, 0)
    """, (
        id_transaction,
        mois,
        id_locataire,
        total_appele,
        total_encaisse,
        calculer_solde_comptable(total_appele, total_encaisse),
        statut,
        f"Q-{mois}-P0-01",
    ))
    conn.commit()
    conn.close()

@pytest.mark.parametrize(
    ("total_appele", "total_encaisse", "solde_attendu"),
    [
        (80000, 50000, 30000),
        (80000, 80000, 0),
        (80000, 85000, -5000),
    ],
)
def test_calculer_solde_comptable_suit_la_convention_appel_moins_encaisse(
    total_appele,
    total_encaisse,
    solde_attendu,
):
    assert calculer_solde_comptable(total_appele, total_encaisse) == solde_attendu

@pytest.mark.parametrize(
    ("total_appele", "total_encaisse", "code_attendu"),
    [
        (80000, 80000, "quittance"),
        (80000, 85000, "quittance"),
        (80000, 50000, "recu_partiel"),
        (80000, 0, "aucun"),
    ],
)
def test_qualifier_document_paiement_distingue_quittance_recu_et_absence(
    total_appele,
    total_encaisse,
    code_attendu,
):
    document = qualifier_document_paiement(total_appele, total_encaisse)

    assert document["code"] == code_attendu
    assert document["est_quittance"] is (code_attendu == "quittance")
    assert document["est_recu_partiel"] is (code_attendu == "recu_partiel")

def test_schema_flux_financiers_accepte_le_statut_trop_percu(cycle_quittance_db):
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_schema_trop_percu",
        "2026-01",
        80000,
        85000,
        "Trop-perçu",
        ignore_check_constraints=False,
    )

def test_get_quittances_liste_inclut_les_flux_en_trop_percu(cycle_quittance_db):
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_trop_percu_liste",
        "2026-01",
        80000,
        85000,
        "Trop-perçu",
    )

    ids = {row["id_transaction"] for row in get_quittances_liste()}

    assert "flux_p0_01_trop_percu_liste" in ids

def test_get_quittances_envoi_mois_inclut_trop_percu_et_partiel(
    cycle_quittance_db,
):
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_trop_percu_envoi",
        "2026-02",
        80000,
        85000,
        "Trop-perçu",
    )
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_partiel_envoi",
        "2026-02",
        80000,
        50000,
        "Partiel",
        id_locataire="loc_p0_01_autre",
    )

    lignes = get_quittances_envoi_mois("2026-02")
    par_id = {row["id_transaction"]: row for row in lignes}

    assert "flux_p0_01_trop_percu_envoi" in par_id
    assert "flux_p0_01_partiel_envoi" in par_id

    assert par_id["flux_p0_01_trop_percu_envoi"]["document_paiement"]["code"] == "quittance"
    assert par_id["flux_p0_01_partiel_envoi"]["document_paiement"]["code"] == "recu_partiel"

def test_trimestre_avec_un_mois_partiel_reste_un_recu_partiel(
    cycle_quittance_db,
):
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_trim_trop_percu",
        "2026-01",
        80000,
        85000,
        "Trop-perçu",
    )
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_trim_solde",
        "2026-02",
        80000,
        80000,
        "Soldé",
    )
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_trim_partiel",
        "2026-03",
        80000,
        50000,
        "Partiel",
    )

    _locataire, trimestre = get_quittance_trimestrielle("loc_p0_01_t", 2026, 1)

    assert trimestre["total"]["statut"] == "Partiel"
    assert trimestre["total"]["document_paiement"]["code"] == "recu_partiel"
    assert trimestre["total"]["encaisse"] == 215000

    assert trimestre["total"]["document_paiement"]["solde_compte"] == 25000

    assert trimestre["total"]["document_paiement"]["libelle"] == "Reçu de paiements partiels"
    assert trimestre["total"]["document_paiement"]["titre"] == "REÇU DE PAIEMENTS PARTIELS"

def _borner(db_path, id_locataire, fin):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE locataires SET date_expiration_bail=?, renouvellement_tacite=0 WHERE id_locataire=?",
                 (fin, id_locataire))
    conn.commit()
    conn.close()

def test_smoke_http_quittances_mensuelle_et_trimestrielle(
    cycle_quittance_db,
    app_test,
):
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_http_trop_percu",
        "2026-01",
        80000,
        85000,
        "Trop-perçu",
    )
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_http_partiel",
        "2026-02",
        80000,
        50000,
        "Partiel",
    )

    _borner(cycle_quittance_db, "loc_p0_01_t", "2026-02-28")
    liste = app_test.get("/quittances")
    mensuelle = app_test.get("/quittances/flux_p0_01_http_trop_percu")
    mensuelle_partielle = app_test.get("/quittances/flux_p0_01_http_partiel")
    envoyer = app_test.get("/quittances/flux_p0_01_http_partiel/envoyer")
    envoyer_mois = app_test.get("/quittances/envoyer-mois?mois=2026-02")
    trimestrielle = app_test.get("/quittances/trimestrielle/loc_p0_01_t?annee=2026&trimestre=1")

    assert liste.status_code == 200
    assert mensuelle.status_code == 200
    assert mensuelle_partielle.status_code == 200
    assert envoyer.status_code == 200
    assert envoyer_mois.status_code == 200
    assert trimestrielle.status_code == 200

    entrees = {q["id_ref"]: q for q in get_quittances_unifiees(id_societe="soc_p0_01")}
    assert entrees["flux_p0_01_http_trop_percu"]["statut_affiche"] == "Soldé"
    assert entrees["flux_p0_01_http_partiel"]["statut_affiche"] == "Partiel"
    assert b"Trop-per" not in liste.data
    assert b"QUITTANCE" in mensuelle.data
    assert "REÇU DE PAIEMENT PARTIEL".encode() in mensuelle_partielle.data
    assert b"La quittance est" not in mensuelle_partielle.data
    assert b"/quittances/flux_p0_01_http_partiel/pdf" in mensuelle_partielle.data
    assert "reçu de paiement partiel".encode() in envoyer.data.lower()

    assert "Reçu de paiement partiel".encode() in trimestrielle.data
    assert b"Quittance trimestrielle" not in trimestrielle.data

def test_generation_pdf_mensuelle_journalise_trace_applicative(
    cycle_quittance_db,
    app_test,
    monkeypatch,
):
    insert_flux(
        cycle_quittance_db,
        "flux_p0_01_pdf_partiel",
        "2026-02",
        80000,
        50000,
        "Partiel",
    )

    import pdf_service

    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "generer_qr_autonome", lambda *args, **kwargs: None)
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: b"%PDF-1.4\n% P0.01")

    response = app_test.get("/quittances/flux_p0_01_pdf_partiel/pdf")

    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert "Recu_" in response.headers.get("Content-Disposition", "")

    conn = sqlite3.connect(cycle_quittance_db)
    conn.row_factory = sqlite3.Row
    trace = conn.execute(
        """
        SELECT * FROM journal_audit
        WHERE type_action = 'generation_pdf'
          AND entite_type = 'flux'
          AND entite_id = ?
        ORDER BY id_action DESC
        LIMIT 1
        """,
        ("flux_p0_01_pdf_partiel",),
    ).fetchone()
    conn.close()

    assert trace is not None
    assert "source=flux" in trace["description"]
    assert "type_document=recu_partiel" in trace["description"]

def test_centimes_statut_listes_groupements_pdf_et_rejeu(cycle_quittance_db, app_test):
    """Documentation retirée de la version publique."""
    scenarios = (
        ("2026-01", 79999, "Partiel", "recu_partiel", 1),
        ("2026-02", 79998, "Partiel", "recu_partiel", 2),
        ("2026-03", 80000, "Soldé", "quittance", 0),
        ("2026-04", 80001, "Trop-perçu", "quittance", -1),
    )
    conn = sqlite3.connect(cycle_quittance_db)
    for mois, *_ in scenarios:
        conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2) "
                     "VALUES (?, 'soc_p0_01', '3 rue Test', 42.0)", (f"bien_centime_{mois}",))
        conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) VALUES (?, ?, ?)",
                     (f"loc_centime_{mois}", f"bien_centime_{mois}", f"Locataire centime {mois}"))
    conn.commit()
    conn.close()
    for mois, encaisse, statut, document, solde in scenarios:
        identifiant = f"flux_centime_{mois}"
        insert_flux(cycle_quittance_db, identifiant, mois, 80000, 0, "En attente",
                    id_locataire=f"loc_centime_{mois}")
        jeton = f"jeton-centime-{mois}"
        resultat = ajouter_paiement_detail(
            identifiant, "2026-01-05", encaisse,
            autoriser_trop_percu=True, soumission=jeton,
        )
        assert resultat == statut
        assert ajouter_paiement_detail(
            identifiant, "2026-01-05", encaisse,
            autoriser_trop_percu=True, soumission=jeton,
        ) == statut
        with pytest.raises(RefusSoumissionPaiement):
            ajouter_paiement_detail(
                identifiant, "2026-01-05", encaisse + 1,
                autoriser_trop_percu=True, soumission=jeton,
            )

        conn = sqlite3.connect(cycle_quittance_db)
        conn.row_factory = sqlite3.Row
        ligne = conn.execute(
            "SELECT statut_paiement, solde_comptable, total_encaisse_reel "
            "FROM flux_financiers WHERE id_transaction=?", (identifiant,),
        ).fetchone()
        nb_details = conn.execute(
            "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction=?",
            (identifiant,),
        ).fetchone()[0]
        conn.close()
        assert (ligne["statut_paiement"], ligne["solde_comptable"],
                ligne["total_encaisse_reel"], nb_details) == (statut, solde, encaisse, 1)
        assert qualifier_document_paiement(80000, encaisse)["code"] == document

        liste = get_quittances_unifiees(id_societe="soc_p0_01")
        entree = next(q for q in liste if q["id_ref"] == identifiant)
        assert (entree["statut_affiche"], entree["type_document_paiement"]) == (statut, document)
        envoi = get_quittances_envoi_mois(mois)
        assert any(q["id_transaction"] == identifiant for q in envoi)

        pdf = app_test.get(f"/quittances/{identifiant}/pdf")
        assert pdf.status_code == 200
        assert pdf.data.startswith(b"%PDF")

        titre = {"2026-01": "Reçu de paiement partiel de janvier 2026", "2026-02": "Reçu de paiement partiel de février 2026",
                 "2026-03": "Quittance de loyer de mars 2026", "2026-04": "Quittance de loyer d'avril 2026"}[mois]
        assert titre.startswith("Reçu") == (solde > 0)
        contenu = " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf.data)).pages)
        assert titre in contenu
        assert ("Recu_" if solde > 0 else "Quittance_") in pdf.headers["Content-Disposition"]

    _borner(cycle_quittance_db, "loc_centime_2026-01", "2026-01-31")
    _, trimestre = get_quittance_trimestrielle("loc_centime_2026-01", 2026, 1)
    _, annee = get_quittance_annuelle("loc_centime_2026-01", 2026)
    assert trimestre["total"]["document_paiement"]["code"] == "recu_partiel"
    assert annee["total"]["document_paiement"]["code"] == "recu_partiel"
    for chemin in (
        "/quittances/trimestrielle/loc_centime_2026-01/pdf?annee=2026&trimestre=1",
        "/quittances/annuelle/loc_centime_2026-01/pdf?annee=2026",
    ):
        pdf = app_test.get(chemin)
        assert pdf.status_code == 200
        contenu = " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf.data)).pages)
        if "/trimestrielle/" in chemin:

            assert "Reçu de paiement partiel du 1T26" in contenu
            assert "Quittance de loyer" not in contenu
        else:
            assert "REÇU DE PAIEMENTS PARTIELS" in contenu
        assert "QUITTANCE DE LOYER" not in contenu

def test_centimes_liste_respecte_societe_et_bien(cycle_quittance_db):
    conn = sqlite3.connect(cycle_quittance_db)
    conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('soc_centime_b', 'SCI B')")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2) "
                 "VALUES ('bien_centime_b', 'soc_centime_b', '2 rue B', 40)")
    conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete) "
                 "VALUES ('loc_centime_b', 'bien_centime_b', 'Locataire B')")
    conn.commit()
    conn.close()
    insert_flux(cycle_quittance_db, "flux_centime_b", "2026-05", 80000, 79999,
                "Partiel", id_locataire="loc_centime_b")
    assert "flux_centime_b" not in {
        q["id_ref"] for q in get_quittances_unifiees(id_societe="soc_p0_01")
    }
    assert "flux_centime_b" in {
        q["id_ref"] for q in get_quittances_unifiees(id_societe="soc_centime_b")
    }

@pytest.mark.parametrize("encaisse, solde", ((79999, 1), (79998, 2), (50000, 30000)))
def test_ancienne_ligne_soldee_reste_historique_mais_affiche_recu_partiel(
    cycle_quittance_db, app_test, encaisse, solde,
):
    identifiant = f"flux_ancien_solde_{solde}"
    insert_flux(cycle_quittance_db, identifiant, "2026-01", 80000, encaisse, "Soldé")
    _borner(cycle_quittance_db, "loc_p0_01_t", "2026-01-31")

    entree = next(q for q in get_quittances_unifiees(id_societe="soc_p0_01")
                  if q["id_ref"] == identifiant)
    assert entree["statut_affiche"] == "Partiel"
    assert entree["type_document_paiement"] == "recu_partiel"

    liste = app_test.get("/quittances")
    apercu = app_test.get(f"/quittances/{identifiant}")
    pdf = app_test.get(f"/quittances/{identifiant}/pdf")
    assert liste.status_code == apercu.status_code == pdf.status_code == 200
    assert "Reçu de paiement partiel".encode() in liste.data
    assert "REÇU DE PAIEMENT PARTIEL".encode() in apercu.data
    assert "Partiel" in apercu.get_data(as_text=True).split("Statut :", 1)[1][:200]
    contenu_pdf = " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf.data)).pages)
    assert "Reçu de paiement partiel de janvier 2026" in contenu_pdf
    assert "Statut" not in contenu_pdf
    assert "Quittance de loyer" not in contenu_pdf
    assert "Recu_" in pdf.headers["Content-Disposition"]

    _, trimestre = get_quittance_trimestrielle("loc_p0_01_t", 2026, 1)
    _, annee = get_quittance_annuelle("loc_p0_01_t", 2026)
    for groupe in (trimestre, annee):
        assert groupe["total"]["statut"] == "Partiel"
        assert groupe["total"]["document_paiement"]["code"] == "recu_partiel"
        assert groupe["total"]["document_paiement"]["solde_compte"] == solde
    for chemin in (
        "/quittances/trimestrielle/loc_p0_01_t?annee=2026&trimestre=1",
        "/quittances/annuelle/loc_p0_01_t?annee=2026",
    ):
        groupe_apercu = app_test.get(chemin)
        groupe_pdf = app_test.get(chemin.replace("?", "/pdf?"))
        assert groupe_apercu.status_code == groupe_pdf.status_code == 200
        texte = " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(groupe_pdf.data)).pages)
        if "/trimestrielle/" in chemin:

            assert "Reçu de paiement partiel du 1T26".encode() in groupe_apercu.data
            assert "Reçu de paiement partiel du 1T26" in texte
            assert "Quittance de loyer" not in texte
        else:
            assert "REÇU DE PAIEMENTS PARTIELS".encode() in groupe_apercu.data
            assert "REÇU DE PAIEMENTS PARTIELS" in texte
            assert "Statut : Partiel" in texte
        assert "QUITTANCE DE LOYER" not in texte

    conn = sqlite3.connect(cycle_quittance_db)
    ligne = conn.execute(
        "SELECT statut_paiement, solde_comptable, total_encaisse_reel "
        "FROM flux_financiers WHERE id_transaction=?", (identifiant,),
    ).fetchone()
    conn.close()
    assert ligne == ("Soldé", solde, encaisse)
