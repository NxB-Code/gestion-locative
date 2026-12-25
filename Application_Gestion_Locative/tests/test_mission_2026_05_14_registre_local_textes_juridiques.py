import sqlite3

import legifrance_api


def _get_conn(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def test_textes_juridiques_liste_reste_locale_sans_reseau(app_test, monkeypatch):
    monkeypatch.setattr(legifrance_api, "api_configuree", lambda: True)
    monkeypatch.setattr(
        legifrance_api,
        "connexion_active",
        lambda: (_ for _ in ()).throw(AssertionError("connexion_active ne doit pas etre appelee sur GET /textes_juridiques")),
    )
    monkeypatch.setattr(
        legifrance_api,
        "verifier_tous_les_textes",
        lambda: (_ for _ in ()).throw(AssertionError("verifier_tous_les_textes ne doit pas etre appelee sur GET /textes_juridiques")),
    )
    monkeypatch.setattr(
        legifrance_api,
        "recuperer_article",
        lambda _lid: (_ for _ in ()).throw(AssertionError("recuperer_article ne doit pas etre appelee sur GET /textes_juridiques")),
    )

    response = app_test.get("/textes_juridiques")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Registre local prioritaire" in body
    assert "Controle API legacy" in body
    assert "legifrance.gouv.fr" in body
    assert 'name="confirmation_metier" value=""' in body
    assert "Consequence metier" in body


def test_detail_locale_fonctionne_sans_api_configuree(app_test, db_test, monkeypatch):
    monkeypatch.setattr(
        legifrance_api,
        "recuperer_article",
        lambda _lid: (_ for _ in ()).throw(AssertionError("Aucun appel API attendu sur la fiche locale")),
    )

    with _get_conn(db_test) as conn:
        row = conn.execute(
            "SELECT id_texte FROM textes_juridiques WHERE legifrance_id != '' ORDER BY id_texte LIMIT 1"
        ).fetchone()

    response = app_test.get(f"/textes_juridiques/{row['id_texte']}")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Resume local" in body
    assert "Marquer verifie ce mois-ci" in body
    assert "Legifrance" in body
    assert 'name="confirmation_metier" value=""' in body


def test_marquer_verifie_mensuel_met_a_jour_la_date_et_acquitte_l_alerte(app_test, db_test):
    with _get_conn(db_test) as conn:
        row = conn.execute(
            "SELECT id_texte FROM textes_juridiques WHERE legifrance_id != '' ORDER BY id_texte LIMIT 1"
        ).fetchone()
        conn.execute(
            """
            UPDATE textes_juridiques
            SET date_derniere_verification='',
                alerte_modification=1
            WHERE id_texte=?
            """,
            (row["id_texte"],),
        )
        conn.commit()

    refus = app_test.post(
        f"/textes_juridiques/{row['id_texte']}/marquer_verifie_mensuel",
        follow_redirects=False,
    )

    assert refus.status_code == 302
    with _get_conn(db_test) as conn:
        refuse = conn.execute(
            """
            SELECT date_derniere_verification, alerte_modification
            FROM textes_juridiques
            WHERE id_texte=?
            """,
            (row["id_texte"],),
        ).fetchone()

    assert refuse["date_derniere_verification"] == ""
    assert refuse["alerte_modification"] == 1

    response = app_test.post(
        f"/textes_juridiques/{row['id_texte']}/marquer_verifie_mensuel",
        data={"confirmation_metier": "1"},
        follow_redirects=False,
    )

    assert response.status_code == 302

    with _get_conn(db_test) as conn:
        updated = conn.execute(
            """
            SELECT date_derniere_verification, alerte_modification
            FROM textes_juridiques
            WHERE id_texte=?
            """,
            (row["id_texte"],),
        ).fetchone()

    assert updated["date_derniere_verification"], "La date de verification mensuelle doit etre renseignee."
    assert updated["alerte_modification"] == 0


def test_marquer_traite_exige_confirmation_puis_acquitte_l_alerte(app_test, db_test):
    with _get_conn(db_test) as conn:
        row = conn.execute(
            "SELECT id_texte FROM textes_juridiques WHERE legifrance_id != '' ORDER BY id_texte LIMIT 1"
        ).fetchone()
        conn.execute(
            """
            UPDATE textes_juridiques
            SET date_derniere_verification='',
                alerte_modification=1
            WHERE id_texte=?
            """,
            (row["id_texte"],),
        )
        conn.commit()

    refus = app_test.post(
        f"/textes_juridiques/{row['id_texte']}/marquer_traite",
        follow_redirects=False,
    )

    assert refus.status_code == 302
    with _get_conn(db_test) as conn:
        refuse = conn.execute(
            """
            SELECT date_derniere_verification, alerte_modification
            FROM textes_juridiques
            WHERE id_texte=?
            """,
            (row["id_texte"],),
        ).fetchone()

    assert refuse["date_derniere_verification"] == ""
    assert refuse["alerte_modification"] == 1

    response = app_test.post(
        f"/textes_juridiques/{row['id_texte']}/marquer_traite",
        data={"confirmation_metier": "1"},
        follow_redirects=False,
    )

    assert response.status_code == 302
    with _get_conn(db_test) as conn:
        updated = conn.execute(
            """
            SELECT date_derniere_verification, alerte_modification
            FROM textes_juridiques
            WHERE id_texte=?
            """,
            (row["id_texte"],),
        ).fetchone()

    assert updated["date_derniere_verification"], "La date de verification doit etre renseignee apres traitement."
    assert updated["alerte_modification"] == 0


def test_parametres_api_legifrance_get_ne_teste_pas_le_reseau(app_test, monkeypatch):
    monkeypatch.setattr(legifrance_api, "api_configuree", lambda: True)
    monkeypatch.setattr(
        legifrance_api,
        "connexion_active",
        lambda: (_ for _ in ()).throw(AssertionError("connexion_active ne doit pas etre appelee au chargement de la page legacy")),
    )

    response = app_test.get("/parametres/api-legifrance")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "fonctionne sans cette API" in body
    assert "Tester la connexion" in body


def test_parametres_api_legifrance_post_enregistre_sans_test_reseau(app_test, monkeypatch):
    monkeypatch.setattr(
        legifrance_api,
        "connexion_active",
        lambda: (_ for _ in ()).throw(AssertionError("connexion_active ne doit pas etre appelee sur POST de sauvegarde")),
    )

    response = app_test.post(
        "/parametres/api-legifrance",
        data={
            "piste_client_id": "client-test",
            "piste_client_secret": "secret-test",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "registre local fonctionne aussi sans cette option" in body
