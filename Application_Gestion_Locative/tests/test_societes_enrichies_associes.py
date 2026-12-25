import sqlite3
import unicodedata


def _creer_societe(db_path, id_societe="soc_enrichie"):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO societes (
            id_societe, nom_societe, forme_juridique, capital_social,
            nb_parts_total, valeur_nominale_part, archive
        )
        VALUES (?, 'SCI Enrichie', 'SCI', 100000, 100, 1000, 0)
        """,
        (id_societe,),
    )
    conn.commit()
    conn.close()


def test_get_modifier_societe_rend_champs_enrichis(app_test, db_test):
    _creer_societe(db_test)

    response = app_test.get("/societes/soc_enrichie/modifier")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for name in [
        'objet_social',
        'date_creation',
        'duree_societe',
        'date_cloture_exercice',
        'greffe',
        'code_ape',
        'nb_parts_total',
        'valeur_nominale_part',
        'assujetti_tva',
        'regime_fiscal_2026',
    ]:
        assert f'name="{name}"' in html
    assert "Associes" in html
    assert "Alertes de coherence" in html


def test_get_modifier_societe_tolere_erreurs_donnees_annexes(app_test, db_test, monkeypatch):
    _creer_societe(db_test, "Le Saule")

    import routes.societes as societes_routes

    def _boom(*args, **kwargs):
        raise RuntimeError("annexe indisponible")

    monkeypatch.setattr(societes_routes, "get_associes", _boom)
    monkeypatch.setattr(societes_routes, "verifier_coherence_societe", _boom)
    monkeypatch.setattr(societes_routes, "get_documents", _boom)

    response = app_test.get("/societes/Le%20Saule/modifier")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'name="nom_societe"' in html
    assert "Associes" in html


def test_get_modifier_societe_rend_associe_existant(app_test, db_test):
    _creer_societe(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """
        INSERT INTO associes (
            id_associe, id_societe, nom_complet, qualite,
            nb_parts, pourcentage, statut
        )
        VALUES ('ASSOC-EXISTANT', 'soc_enrichie', 'Associe Existant',
                'Associe', 100, 100.0, 'Actif')
        """
    )
    conn.commit()
    conn.close()

    response = app_test.get("/societes/soc_enrichie/modifier")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Associe Existant" in html
    assert "/societes/soc_enrichie/associes/enregistrer" in html
    assert "/societes/soc_enrichie/associes/ASSOC-EXISTANT/supprimer" in html


def test_post_societe_persiste_champs_enrichis_et_centimes(app_test, db_test):
    _creer_societe(db_test)

    response = app_test.post(
        "/societes/soc_enrichie/modifier",
        data={
            "nom_societe": "SCI Enrichie MAJ",
            "forme_juridique": "SCI",
            "siren": "123456789",
            "siret": "12345678900011",
            "adresse_siege": "1 rue Test",
            "rcs": "RCS Test",
            "capital_social": "2000.00",
            "num_tva": "FR00123456789",
            "email_gestion": "gestion@example.test",
            "representant_legal": "Mme Test",
            "regime_fiscal": "IR",
            "objet_social": "Gestion de biens immobiliers",
            "date_creation": "2024-01-15",
            "duree_societe": "99",
            "date_cloture_exercice": "31/12",
            "greffe": "Valmoutier",
            "code_ape": "6820A",
            "nb_parts_total": "200",
            "valeur_nominale_part": "10.50",
            "assujetti_tva": "1",
            "regime_fiscal_2026": "IR",
        },
    )

    assert response.status_code == 302
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        """
        SELECT objet_social, date_creation, duree_societe, date_cloture_exercice,
               greffe, code_ape, nb_parts_total, valeur_nominale_part,
               assujetti_tva, regime_fiscal_2026, capital_social
        FROM societes WHERE id_societe=?
        """,
        ("soc_enrichie",),
    ).fetchone()
    conn.close()

    assert row["objet_social"] == "Gestion de biens immobiliers"
    assert row["date_creation"] == "2024-01-15"
    assert row["duree_societe"] == 99
    assert row["date_cloture_exercice"] == "31/12"
    assert row["greffe"] == "Valmoutier"
    assert row["code_ape"] == "6820A"
    assert row["nb_parts_total"] == 200
    assert row["valeur_nominale_part"] == 1050
    assert row["capital_social"] == 200000
    assert row["assujetti_tva"] == 1
    assert row["regime_fiscal_2026"] == "IR"


def test_post_associe_ajoute_et_recalcule_repartition(app_test, db_test):
    _creer_societe(db_test)

    response_1 = app_test.post(
        "/societes/soc_enrichie/associes/enregistrer",
        data={
            "nom_complet": "Associe A",
            "qualite": "Associe",
            "nb_parts": "40",
            "statut": "Actif",
        },
    )
    response_2 = app_test.post(
        "/societes/soc_enrichie/associes/enregistrer",
        data={
            "nom_complet": "Associe B",
            "qualite": "Associe",
            "nb_parts": "60",
            "statut": "Actif",
        },
    )

    assert response_1.status_code == 302
    assert response_2.status_code == 302
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT nom_complet, nb_parts, pourcentage FROM associes ORDER BY nom_complet"
    ).fetchall()
    conn.close()

    assert [r["nom_complet"] for r in rows] == ["Associe A", "Associe B"]
    assert [r["nb_parts"] for r in rows] == [40, 60]
    assert [round(r["pourcentage"], 2) for r in rows] == [40.0, 60.0]


def test_coherence_reconnait_gerant_sans_accents(db_test):
    _creer_societe(db_test, "soc_gerant")
    conn = sqlite3.connect(db_test)
    conn.execute(
        """
        INSERT INTO associes (
            id_associe, id_societe, nom_complet, qualite,
            nb_parts, pourcentage, statut
        )
        VALUES ('ASS-GERANT', 'soc_gerant', 'Gerant Test',
                'Gerant - Associe', 100, 100.0, 'Actif')
        """
    )
    conn.commit()
    conn.close()

    from db.fiscal import verifier_coherence_societe

    alertes = verifier_coherence_societe("soc_gerant")
    alertes_ascii = [
        unicodedata.normalize("NFD", alerte).encode("ascii", "ignore").decode().lower()
        for alerte in alertes
    ]

    assert not any("aucun gerant" in alerte for alerte in alertes_ascii)


def test_liste_societes_affiche_signaux_enrichis(app_test, db_test):
    _creer_societe(db_test)

    app_test.post(
        "/societes/soc_enrichie/associes/enregistrer",
        data={
            "nom_complet": "Associe A",
            "qualite": "Associe",
            "nb_parts": "100",
            "statut": "Actif",
        },
    )
    response = app_test.get("/societes")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Fiscal" in html
    assert "TVA" in html
    assert "Parts" in html
    assert "Associes" in html
    assert "100" in html


def test_template_liste_societes_tolere_nb_associes_absent(app_test):
    with app_test.application.test_request_context("/societes"):
        html = app_test.application.jinja_env.get_template("societes_liste.html").render(
            societes=[
                {
                    "id_societe": "soc_demo",
                    "nom_societe": "SCI Demo",
                    "forme_juridique": "SCI",
                    "siren": "",
                    "regime_fiscal": "IR",
                    "regime_fiscal_2026": "",
                    "assujetti_tva": 0,
                    "nb_parts_total": None,
                }
            ],
            recherche="",
            pg={
                "nb_pages": 1,
                "total": 1,
                "debut": 1,
                "fin": 1,
                "a_prec": False,
                "a_suiv": False,
                "pages": [1],
                "page": 1,
            },
            placeholder="Rechercher une société…",
        )

    assert "soc_demo" in html
    assert "Associes" in html
