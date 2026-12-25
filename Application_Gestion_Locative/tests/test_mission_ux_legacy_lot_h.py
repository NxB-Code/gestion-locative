import sqlite3
from pathlib import Path


def _seed_societes_biens_locataires(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        ("SOC-UX-A", "SCI UX A"),
    )
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        ("SOC-UX-B", "SCI UX B"),
    )
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, adresse_complete, id_societe, loyer_hc_base, charges_base, surface_m2, archive)
        VALUES
            ('BIEN-UX-A', '10 rue UX A', 'SOC-UX-A', 70000, 6000, 50.0, 0),
            ('BIEN-UX-B', '20 rue UX B', 'SOC-UX-B', 70000, 6000, 50.0, 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('LOC-UX-A', 'Locataire UX A', 'BIEN-UX-A',
                '2026-01-01', '2027-01-01', 'Actif',
                70000, 6000, 70000, 70000, 0, 6000)
    """)
    conn.commit()
    conn.close()


def _insert_many_travaux(db_path):
    _seed_societes_biens_locataires(db_path)
    conn = sqlite3.connect(db_path)
    for i in range(31):
        conn.execute("""
            INSERT OR IGNORE INTO travaux
                (id_travaux, id_bien, description, prestataire, montant_ttc, type_travaux, statut)
            VALUES (?, 'BIEN-UX-A', ?, 'Artisan UX', 12000, 'Entretien', 'En cours')
        """, (f"TRV-UX-{i:02d}", f"Recherche travaux UX {i:02d}"))
    conn.commit()
    conn.close()


def _insert_many_sinistres(db_path):
    _seed_societes_biens_locataires(db_path)
    conn = sqlite3.connect(db_path)
    for i in range(31):
        conn.execute("""
            INSERT OR IGNORE INTO sinistres
                (id_sinistre, id_bien, date_sinistre, nature, description, assureur, statut)
            VALUES (?, 'BIEN-UX-A', '2026-05-03', 'Degat des eaux', ?, 'Assureur UX', 'Declare')
        """, (f"SIN-UX-{i:02d}", f"Recherche sinistre UX {i:02d}"))
    conn.commit()
    conn.close()


def _insert_many_artisans(db_path):
    conn = sqlite3.connect(db_path)
    for i in range(31):
        conn.execute("""
            INSERT OR IGNORE INTO artisans
                (id_artisan, nom, metier, telephone, email, adresse, note_perso, nb_interventions)
            VALUES (?, ?, 'Plomberie', '', '', '', 3, 0)
        """, (f"ART-UX-{i:02d}", f"Recherche artisan UX {i:02d}"))
    conn.commit()
    conn.close()


def _insert_many_communications(db_path):
    _seed_societes_biens_locataires(db_path)
    conn = sqlite3.connect(db_path)
    for i in range(35):
        conn.execute("""
            INSERT INTO communications
                (id_locataire, date_communication, type_communication, objet, contenu, destinataire, statut)
            VALUES ('LOC-UX-A', '2026-05-03', 'Note', ?, 'Contenu UX', 'Locataire UX A', 'Envoye')
        """, (f"Recherche communication UX {i:02d}",))
    conn.commit()
    conn.close()


def test_pages_legacy_lot_h_repondent_et_orientent_vers_documents(app_test, db_test):
    _seed_societes_biens_locataires(db_test)

    attentes = [
        ("/travaux", b"Module legacy", b"/documents?type=bien"),
        ("/sinistres", b"Module legacy", b"/documents?type=assurance"),
        ("/artisans", b"Referentiel simple", b"/documents?type=artisan"),
        ("/communications", b"Historique lie aux locataires", b"Aucune communication trouvee"),
    ]
    for url, texte, lien in attentes:
        resp = app_test.get(url)
        assert resp.status_code == 200
        assert texte in resp.data
        assert lien in resp.data


def test_travaux_recherche_et_pagination_conservent_bien_et_societe(app_test, db_test):
    _insert_many_travaux(db_test)

    resp = app_test.get("/travaux?q=Recherche+travaux&bien=BIEN-UX-A&societe=SOC-UX-A")

    assert resp.status_code == 200
    assert b"page=2" in resp.data
    assert b"q=Recherche+travaux" in resp.data
    assert b"bien=BIEN-UX-A" in resp.data
    assert b"societe=SOC-UX-A" in resp.data


def test_sinistres_recherche_et_pagination_conservent_filtres(app_test, db_test):
    _insert_many_sinistres(db_test)

    resp = app_test.get("/sinistres?q=Recherche+sinistre&bien=BIEN-UX-A&societe=SOC-UX-A&statut=Declare")

    assert resp.status_code == 200
    assert b"page=2" in resp.data
    assert b"q=Recherche+sinistre" in resp.data
    assert b"bien=BIEN-UX-A" in resp.data
    assert b"societe=SOC-UX-A" in resp.data
    assert b"statut=Declare" in resp.data


def test_artisans_recherche_et_pagination_conservent_metier(app_test, db_test):
    _insert_many_artisans(db_test)

    resp = app_test.get("/artisans?q=Recherche+artisan&metier=Plomberie")

    assert resp.status_code == 200
    assert b"page=2" in resp.data
    assert b"q=Recherche+artisan" in resp.data
    assert b"metier=Plomberie" in resp.data


def test_communications_recherche_et_pagination_conservent_contexte(app_test, db_test):
    _insert_many_communications(db_test)

    resp = app_test.get("/communications?q=Recherche+communication&locataire=LOC-UX-A&societe=SOC-UX-A")

    assert resp.status_code == 200
    assert b"page=2" in resp.data
    assert b"q=Recherche+communication" in resp.data
    assert b"locataire=LOC-UX-A" in resp.data
    assert b"societe=SOC-UX-A" in resp.data
