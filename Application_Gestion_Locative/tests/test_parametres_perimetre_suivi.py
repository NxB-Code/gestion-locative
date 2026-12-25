import sqlite3


def _seed_perimetre_suivi(db_path):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive)
            VALUES (?, ?, ?, 0)
            """,
            ("SOC-PERIM-A", "SCI Périmètre A", "suivi_bancaire"),
        )
        conn.execute(
            """
            INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive)
            VALUES (?, ?, ?, 0)
            """,
            ("SOC-PERIM-B", "SCI Périmètre B", "suivi_locatif_limite"),
        )
        conn.execute(
            """
            INSERT INTO biens (
                id_bien, id_societe, adresse_complete, surface_m2,
                mode_suivi_override, archive
            ) VALUES (?, ?, ?, 40, '', 0)
            """,
            ("B-PERIM-HERITE", "SOC-PERIM-A", "1 rue Héritée"),
        )
        conn.execute(
            """
            INSERT INTO biens (
                id_bien, id_societe, adresse_complete, surface_m2,
                mode_suivi_override, archive
            ) VALUES (?, ?, ?, 55, ?, 0)
            """,
            (
                "B-PERIM-SURCHARGE",
                "SOC-PERIM-B",
                "2 rue Choix propre",
                "suivi_patrimonial_veille",
            ),
        )
        conn.commit()
    finally:
        conn.close()


def test_hub_parametres_expose_perimetre_suivi(app_test):
    page = app_test.get("/parametres/hub")

    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "Périmètre de suivi" in html
    assert "/parametres/perimetre-suivi" in html


def test_page_perimetre_suivi_affiche_modes_heritage_surcharge_et_liens(app_test, db_test):
    _seed_perimetre_suivi(db_test)

    page = app_test.get("/parametres/perimetre-suivi")

    assert page.status_code == 200
    html = page.get_data(as_text=True)
    for mode in (
        "suivi_complet",
        "suivi_locatif_limite",
        "suivi_bancaire",
        "suivi_patrimonial_veille",
    ):
        assert mode in html

    assert "Ce choix règle la portée du suivi" in html
    assert "gestion directe ou déléguée" in html
    assert 'data-societe="SOC-PERIM-A"' in html
    assert 'data-bien="B-PERIM-HERITE"' in html
    assert 'data-bien="B-PERIM-SURCHARGE"' in html
    assert "Biens avec choix propre" in html
    assert "Suit la société" in html
    assert "Choix propre au bien" in html
    assert "Suit le choix de la société" in html
    assert "Suivi bancaire" in html
    assert "Suivi patrimonial / veille" in html
    assert "/societes/SOC-PERIM-A/modifier" in html
    assert "/societes/SOC-PERIM-B/modifier" in html
    assert "/biens/B-PERIM-HERITE/modifier" in html
    assert "/biens/B-PERIM-SURCHARGE/modifier" in html


def test_page_perimetre_suivi_reste_lecture_seule(app_test):
    response = app_test.post("/parametres/perimetre-suivi")

    assert response.status_code == 405
