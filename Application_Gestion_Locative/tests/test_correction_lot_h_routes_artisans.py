import sqlite3


def _seed_locataire(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        ("SOC-H-ROUTES", "SCI H Routes"),
    )
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, adresse_complete, id_societe, loyer_hc_base, charges_base, surface_m2, archive)
        VALUES ('BIEN-H-ROUTES', '1 rue H Routes', 'SOC-H-ROUTES', 70000, 6000, 50.0, 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('LOC-H-ROUTES', 'Locataire H Routes', 'BIEN-H-ROUTES',
                '2026-01-01', '2027-01-01', 'Actif',
                70000, 6000, 70000, 70000, 0, 6000)
    """)
    conn.commit()
    conn.close()


def _count(db_path, table, where="1=1", params=()):
    conn = sqlite3.connect(db_path)
    count = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}", params).fetchone()[0]
    conn.close()
    return count


def _fetch_one(db_path, query, params=()):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(query, params).fetchone()
    conn.close()
    return dict(row) if row else None


def test_post_communication_locataire_inexistant_refuse_sans_insertion(app_test, db_test):
    _seed_locataire(db_test)
    avant = _count(db_test, "communications")

    resp = app_test.post(
        "/communications/ajouter",
        data={
            "id_locataire": "LOC-INEXISTANT-H",
            "type_communication": "Note",
            "objet": "Test locataire forge",
            "contenu": "Ne doit pas etre insere",
            "date_communication": "2026-05-02",
            "statut": "Envoye",
        },
        follow_redirects=False,
    )

    assert resp.status_code == 200
    assert _count(db_test, "communications") == avant


def test_post_communication_valide_conserve_creation(app_test, db_test):
    _seed_locataire(db_test)
    avant = _count(db_test, "communications")

    resp = app_test.post(
        "/communications/ajouter",
        data={
            "id_locataire": "LOC-H-ROUTES",
            "type_communication": "Note",
            "objet": "Communication valide",
            "contenu": "Parcours valide conserve",
            "date_communication": "2026-05-02",
            "statut": "Envoye",
        },
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert "/communications?locataire=LOC-H-ROUTES" in resp.headers["Location"]
    assert _count(db_test, "communications") == avant + 1


def test_post_artisan_nom_vide_refuse_sans_insertion(app_test, db_test):
    avant = _count(db_test, "artisans")

    resp = app_test.post(
        "/artisans/ajouter",
        data={"nom": "   ", "metier": "Plomberie", "note_perso": "3"},
        follow_redirects=False,
    )

    assert resp.status_code == 200
    assert _count(db_test, "artisans") == avant


def test_post_artisan_nom_valide_conserve_creation(app_test, db_test):
    avant = _count(db_test, "artisans")

    resp = app_test.post(
        "/artisans/ajouter",
        data={"nom": "Plomberie H", "metier": "Plombier", "note_perso": "4"},
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/artisans")
    assert _count(db_test, "artisans") == avant + 1


def test_post_artisan_modifier_nom_vide_refuse_sans_modifier(app_test, db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("""
        INSERT INTO artisans
            (id_artisan, nom, metier, telephone, email, adresse, note_perso, nb_interventions, derniere_intervention, notes)
        VALUES ('ART-H-ROUTES', 'Nom initial', 'Plomberie', '', '', '', 3, 0, '', '')
    """)
    conn.commit()
    conn.close()

    resp = app_test.post(
        "/artisans/ART-H-ROUTES/modifier",
        data={"nom": "   ", "metier": "Electricite", "note_perso": "5"},
        follow_redirects=False,
    )

    artisan = _fetch_one(db_test, "SELECT nom, metier, note_perso FROM artisans WHERE id_artisan=?", ("ART-H-ROUTES",))
    assert resp.status_code == 200
    assert artisan == {"nom": "Nom initial", "metier": "Plomberie", "note_perso": 3}


def test_post_contentieux_locataire_inexistant_refuse_sans_insertion(app_test, db_test):
    _seed_locataire(db_test)
    avant = _count(db_test, "contentieux")

    resp = app_test.post(
        "/contentieux/LOC-INEXISTANT-H/ouvrir",
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/contentieux")
    assert _count(db_test, "contentieux") == avant


def test_post_contentieux_locataire_valide_conserve_creation(app_test, db_test):
    _seed_locataire(db_test)
    avant_contentieux = _count(db_test, "contentieux")
    avant_actions = _count(db_test, "actions_contentieux")

    resp = app_test.post(
        "/contentieux/LOC-H-ROUTES/ouvrir",
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/contentieux/LOC-H-ROUTES")
    assert _count(db_test, "contentieux") == avant_contentieux + 1
    assert _count(db_test, "actions_contentieux") == avant_actions + 1
