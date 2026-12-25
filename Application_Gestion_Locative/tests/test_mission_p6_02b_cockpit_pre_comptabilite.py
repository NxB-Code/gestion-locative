import sqlite3

from services.cockpit_pre_comptabilite import construire_cockpit_entite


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


def _insert_exercice(conn, id_exercice, id_societe, statut="ouvert"):
    conn.execute(
        """
        INSERT INTO exercices_comptables
            (id_exercice, id_societe, date_debut, date_fin, libelle,
             statut, regime_fiscal, archive)
        VALUES (?, ?, '2026-01-01', '2026-12-31', ?, ?, '2072-IR', 0)
        """,
        (id_exercice, id_societe, f"Exercice {id_societe}", statut),
    )


def _insert_bien_locataire(conn, id_societe, id_bien, id_locataire):
    conn.execute(
        """
        INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
        VALUES (?, ?, ?, 45, 0)
        """,
        (id_bien, id_societe, f"Adresse {id_bien}"),
    )
    conn.execute(
        """
        INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, archive)
        VALUES (?, ?, ?, 0)
        """,
        (id_locataire, f"Locataire {id_locataire}", id_bien),
    )


def _insert_flux(conn, id_transaction, id_locataire, mois, encaisse):
    conn.execute(
        """
        INSERT INTO flux_financiers
            (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
             charges_appelees, total_appele, total_encaisse_reel,
             statut_paiement, archive)
        VALUES (?, ?, ?, 70000, 10000, 80000, ?, 'Partiel', 0)
        """,
        (id_transaction, mois, id_locataire, encaisse),
    )


def _seed_cockpit_multi_entite(db_path):
    conn = sqlite3.connect(db_path)
    try:
        _insert_societe(conn, "SOC_A", "Societe A")
        _insert_societe(conn, "SOC_B", "Societe B")
        _insert_compte(conn, "BANK_A", "SOC_A")
        _insert_compte(conn, "BANK_B", "SOC_B")
        _insert_exercice(conn, "EX_A_2026", "SOC_A")
        _insert_exercice(conn, "EX_B_2026", "SOC_B")
        _insert_bien_locataire(conn, "SOC_A", "BIEN_A", "LOC_A")
        _insert_bien_locataire(conn, "SOC_B", "BIEN_B", "LOC_B")
        _insert_flux(conn, "FLX_A_OK", "LOC_A", "2026-01", 80000)
        _insert_flux(conn, "FLX_A_TODO", "LOC_A", "2026-02", 80000)
        _insert_flux(conn, "FLX_B_TODO", "LOC_B", "2026-01", 90000)
        conn.execute(
            """
            INSERT INTO rapprochements
                (id_origine, type_origine, type_flux, id_flux, montant_centimes, statut, methode)
            VALUES ('REG_DUMMY', 'regularisation', 'flux_loyer', 'FLX_A_OK', 80000, 'rapproche_total', 'manuel')
            """
        )
        conn.execute(
            """
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier,
                 date_emission, annee_document, montant_cents, archive)
            VALUES ('DOC_A', 'bien', 'BIEN_A', 'appel_de_fonds', 'doc_a.pdf',
                    '2026-02-10', 2026, 12000, 0)
            """
        )
        conn.execute(
            """
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier,
                 date_emission, annee_document, montant_cents, archive)
            VALUES ('DOC_B', 'bien', 'BIEN_B', 'appel_de_fonds', 'doc_b.pdf',
                    '2026-02-10', 2026, 34000, 0)
            """
        )
        conn.commit()
    finally:
        conn.close()


def test_cockpit_synthese_et_isolation_multi_entite(db_test):
    _seed_cockpit_multi_entite(db_test)

    cockpit = construire_cockpit_entite("SOC_A", 2026)

    assert cockpit["socle"]["societe"]["nom_societe"] == "Societe A"
    assert cockpit["exercice"]["id_exercice"] == "EX_A_2026"
    assert cockpit["compteurs"]["flux"]["total"] == 2
    assert cockpit["compteurs"]["flux"]["rapproches"] == 1
    assert cockpit["compteurs"]["flux"]["non_rapproches"] == 1
    assert cockpit["compteurs"]["documents"]["total"] == 1
    assert cockpit["compteurs"]["documents"]["avec_montant"] == 1
    assert [m["id_transaction"] for m in cockpit["mouvements_prioritaires"]] == ["FLX_A_TODO"]
    assert [d["id_document"] for d in cockpit["documents_sans_mouvement"]] == ["DOC_A"]
    assert "FLX_B_TODO" not in str(cockpit)
    assert "DOC_B" not in str(cockpit)


def test_cockpit_inclut_documents_lies_uniquement_par_document_biens(db_test):
    _seed_cockpit_multi_entite(db_test)
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            """
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier,
                 date_emission, annee_document, montant_cents, archive)
            VALUES ('DOC_NN_A', 'document', '', 'appel_de_fonds', 'doc_nn_a.pdf',
                    '2026-03-01', 2026, 56000, 0)
            """
        )
        conn.execute(
            """
            INSERT INTO document_biens (id_document, id_bien, type_lien)
            VALUES ('DOC_NN_A', 'BIEN_A', 'multi-biens')
            """
        )
        conn.execute(
            """
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier,
                 date_emission, annee_document, montant_cents, archive)
            VALUES ('DOC_NN_B', 'document', '', 'appel_de_fonds', 'doc_nn_b.pdf',
                    '2026-03-01', 2026, 78000, 0)
            """
        )
        conn.execute(
            """
            INSERT INTO document_biens (id_document, id_bien, type_lien)
            VALUES ('DOC_NN_B', 'BIEN_B', 'multi-biens')
            """
        )
        conn.commit()
    finally:
        conn.close()

    cockpit = construire_cockpit_entite("SOC_A", 2026)

    assert cockpit["compteurs"]["documents"]["total"] == 2
    assert cockpit["compteurs"]["documents"]["avec_montant"] == 2
    ids_sans_mouvement = [d["id_document"] for d in cockpit["documents_sans_mouvement"]]
    assert ids_sans_mouvement == ["DOC_NN_A", "DOC_A"]
    assert "DOC_NN_B" not in str(cockpit)


def test_cockpit_statut_manquant_si_socle_incomplet(db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_EMPTY", "Societe sans socle")
        conn.commit()
    finally:
        conn.close()

    cockpit = construire_cockpit_entite("SOC_EMPTY", 2026)

    assert cockpit["statut_global"] == "manquant"
    titres = [a["titre"] for a in cockpit["actions"]]
    assert "Compte bancaire manquant" in titres
    assert "Exercice comptable manquant" in titres


def test_route_cockpit_rendu_et_liens_existants(app_test, db_test):
    _seed_cockpit_multi_entite(db_test)

    response = app_test.get("/comptabilite/cockpit/SOC_A?annee=2026")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Points à vérifier avant clôture" in body
    assert "Societe A" in body
    assert "BANK_A" in body
    assert "EX_A_2026" in body
    assert "/comptabilite/socle?id_societe=SOC_A" in body
    assert "/comptabilite/rapprochements" in body
    assert "BANK_B" not in body
    assert "FLX_B_TODO" not in body
    assert "DOC_B" not in body

    action_response = app_test.get("/rapprochement/flux_loyer_attendu/FLX_A_TODO")
    assert action_response.status_code == 200


def test_route_cockpit_libelles_socle_et_sections_empilees(app_test, db_test):
    _seed_cockpit_multi_entite(db_test)

    response = app_test.get("/comptabilite/cockpit/SOC_A?annee=2026")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "<strong>Comptes et exercices</strong>" in body
    assert "Socle P6.02a" not in body
    assert '<strong>Paiements à vérifier</strong>' in body
    assert '<strong>Alimentation bancaire</strong>' in body
    assert body.count('class="col-12"') >= 2


def test_route_cockpit_hub_redirige_vers_entite(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_HUB", "Societe Hub")
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/comptabilite/cockpit?id_societe=SOC_HUB&annee=2026")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/comptabilite/cockpit/SOC_HUB?annee=2026")
