import sqlite3

def _row(db_path, query, params):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(query, params).fetchone()
    finally:
        conn.close()

def _dernier_audit(db_path, entite_type, entite_id):
    return _row(
        db_path,
        """
        SELECT id_action, type_action, detail_avant, detail_apres
        FROM journal_audit
        WHERE type_action='modification'
          AND entite_type=?
          AND entite_id=?
        ORDER BY id_action DESC
        LIMIT 1
        """,
        (entite_type, entite_id),
    )

def _seed_couverture_perimetre(db_path):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive)
            VALUES (?, ?, ?, 0)
            """,
            ("SOC-COV-A", "SCI Couverture A", "suivi_locatif_limite"),
        )
        conn.execute(
            """
            INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive)
            VALUES (?, ?, ?, 0)
            """,
            ("SOC-COV-B", "SCI Couverture B", "suivi_complet"),
        )
        conn.execute(
            """
            INSERT INTO biens (
                id_bien, id_societe, adresse_complete, surface_m2,
                mode_suivi_override, archive
            ) VALUES (?, ?, ?, 40, '', 0)
            """,
            ("BIEN-COV-HERITE", "SOC-COV-A", "1 rue Couverture"),
        )
        conn.execute(
            """
            INSERT INTO biens (
                id_bien, id_societe, adresse_complete, surface_m2,
                mode_suivi_override, archive
            ) VALUES (?, ?, ?, 55, ?, 0)
            """,
            (
                "BIEN-COV-CHOIX",
                "SOC-COV-A",
                "2 rue Choix propre",
                "suivi_bancaire",
            ),
        )
        conn.execute(
            """
            INSERT INTO biens (
                id_bien, id_societe, adresse_complete, surface_m2,
                mode_suivi_override, archive
            ) VALUES (?, ?, ?, 30, '', 0)
            """,
            ("BIEN-COV-SUIT", "SOC-COV-B", "3 rue Societe"),
        )
        conn.commit()
    finally:
        conn.close()

def test_couverture_reelle_affiche_selection_operationnelle_et_diagnostic(app_test, db_test):
    _seed_couverture_perimetre(db_test)

    response = app_test.get("/parametres/couverture-reelle?annee=2026")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'data-testid="couverture-perimetre-principal"' in html
    assert "Soci" in html and "Biens" in html
    assert "Les 4 modes" in html
    for mode in (
        "suivi_complet",
        "suivi_locatif_limite",
        "suivi_bancaire",
        "suivi_patrimonial_veille",
    ):
        assert mode in html
    assert "Ce qui restera suivi" in html
    assert "Ce qui sera masque ou allege" in html
    assert "Biens avec choix propre" in html
    assert "Tous suivent la société" in html
    assert "Suivre le choix de la société" in html
    assert "Choix propre au bien" in html
    assert "Suit la société" in html
    for option in (
        "Choix propre au bien : Suivi complet bailleur",
        "Choix propre au bien : Suivi locatif allégé",
        "Choix propre au bien : Suivi bancaire",
        "Choix propre au bien : Suivi patrimonial / veille",
    ):
        assert option in html
    assert "Heritage societe" not in html
    assert ("Sur" + "charge") not in html
    assert "Diagnostic technique - Details du suivi du perimetre" in html
    assert "Surface de confiance" not in html
    assert "Limites documentees" in html

def test_couverture_reelle_refuse_post_sans_confirmation(app_test, db_test):
    _seed_couverture_perimetre(db_test)

    response = app_test.post(
        "/parametres/couverture-reelle",
        data={
            "annee": "2026",
            "mode_societe_SOC-COV-A": "suivi_bancaire",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Enregistrement refuse" in html
    societe = _row(
        db_test,
        "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
        ("SOC-COV-A",),
    )
    assert societe["mode_suivi_defaut"] == "suivi_locatif_limite"
    assert _dernier_audit(db_test, "societe", "SOC-COV-A") is None

def test_couverture_reelle_enregistre_modes_audit_et_retour_arriere(app_test, db_test):
    _seed_couverture_perimetre(db_test)

    response = app_test.post(
        "/parametres/couverture-reelle",
        data={
            "annee": "2026",
            "confirmation_perimetre_suivi": "1",
            "mode_societe_SOC-COV-A": "suivi_bancaire",
            "mode_bien_BIEN-COV-HERITE": "suivi_patrimonial_veille",
            "mode_bien_BIEN-COV-CHOIX": "",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Perimetre de suivi enregistre : 1 societe(s) et 2 bien(s) modifies." in html
    assert "journal d'audit" in html

    societe = _row(
        db_test,
        "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
        ("SOC-COV-A",),
    )
    bien_herite = _row(
        db_test,
        "SELECT mode_suivi_override FROM biens WHERE id_bien=?",
        ("BIEN-COV-HERITE",),
    )
    bien_choix_propre = _row(
        db_test,
        "SELECT mode_suivi_override FROM biens WHERE id_bien=?",
        ("BIEN-COV-CHOIX",),
    )
    assert societe["mode_suivi_defaut"] == "suivi_bancaire"
    assert bien_herite["mode_suivi_override"] == "suivi_patrimonial_veille"
    assert bien_choix_propre["mode_suivi_override"] == ""

    audit_societe = _dernier_audit(db_test, "societe", "SOC-COV-A")
    audit_bien = _dernier_audit(db_test, "bien", "BIEN-COV-HERITE")
    assert "mode_suivi_defaut=suivi_locatif_limite" in audit_societe["detail_avant"]
    assert "mode_suivi_defaut=suivi_bancaire" in audit_societe["detail_apres"]
    assert "mode_suivi_override=heritage" in audit_bien["detail_avant"]
    assert "mode_suivi_override=suivi_patrimonial_veille" in audit_bien["detail_apres"]

    journal = app_test.get("/journal?entite_type=societe&type_action=modification").get_data(as_text=True)
    assert f"/journal/mode-suivi/{audit_societe['id_action']}/retour" in journal

    retour = app_test.post(
        f"/journal/mode-suivi/{audit_societe['id_action']}/retour",
        data={
            "confirmation_retour_mode_suivi": "1",
            "next": "/parametres/couverture-reelle",
        },
        follow_redirects=True,
    )

    assert retour.status_code == 200
    societe_apres_retour = _row(
        db_test,
        "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
        ("SOC-COV-A",),
    )
    assert societe_apres_retour["mode_suivi_defaut"] == "suivi_locatif_limite"
