import sqlite3

from services.couverture_navigation import (
    DOMAINE_ADMIN_REFERENCE,
    DOMAINE_BANCAIRE,
    DOMAINE_LOCATIF,
    DOMAINE_PATRIMONIAL,
    STATUT_COUVERT,
    STATUT_HORS_PERIMETRE,
    STATUT_PARTIEL,
    construire_couverture_navigation,
    ids_biens_couverts_domaine,
)

def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def _seed_societe(conn, id_societe, mode):
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive)
        VALUES (?, ?, ?, 0)
        """,
        (id_societe, f"SCI {id_societe}", mode),
    )

def _seed_bien(conn, id_bien, id_societe, mode_override="", adresse=None):
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, surface_m2,
            mode_suivi_override, archive
        ) VALUES (?, ?, ?, 30, ?, 0)
        """,
        (id_bien, id_societe, adresse or f"{id_bien} rue Test", mode_override),
    )

def _ids(items):
    return {item["id_bien"] for item in items}

def test_societe_hors_locatif_bien_override_locatif_donne_locatif_partiel(db_test):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "SOC-BANK-PART", "suivi_bancaire")
        _seed_bien(conn, "B-BANK-HERITE", "SOC-BANK-PART")
        _seed_bien(
            conn,
            "B-LOC-OVERRIDE",
            "SOC-BANK-PART",
            mode_override="suivi_locatif_limite",
        )
        conn.commit()

        couverture = construire_couverture_navigation(
            conn,
            ids_societes=["SOC-BANK-PART"],
        )
    finally:
        conn.close()

    locatif = couverture["domaines"][DOMAINE_LOCATIF]
    assert locatif["statut"] == STATUT_PARTIEL
    assert _ids(locatif["biens_couverts"]) == {"B-LOC-OVERRIDE"}
    assert _ids(locatif["biens_non_couverts"]) == {"B-BANK-HERITE"}
    assert locatif["ids_biens_couverts"] == ["B-LOC-OVERRIDE"]
    assert ids_biens_couverts_domaine(couverture, DOMAINE_LOCATIF) == ["B-LOC-OVERRIDE"]
    assert "Seul ce bien porte ce suivi" in locatif["message"]

def test_page_echeances_selection_partielle_explique_bien_isole(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "SOC-BANK-PAGE", "suivi_bancaire")
        _seed_bien(conn, "B-BANK-PAGE", "SOC-BANK-PAGE")
        _seed_bien(
            conn,
            "B-LOC-PAGE",
            "SOC-BANK-PAGE",
            mode_override="suivi_locatif_limite",
        )
        conn.commit()
    finally:
        conn.close()

    page = app_test.get("/echeances?id_societe=SOC-BANK-PAGE", follow_redirects=True)
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'data-testid="a-faire-couverture-locatif-message"' in html
    assert "Selection partielle" in html
    assert "Seul ce bien porte ce suivi" in html
    assert 'data-testid="nav-couverture-locatif"' in html
    assert 'data-nav-statut="partiel"' in html

def test_societe_bancaire_donne_bancaire_couvert(db_test):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "SOC-BANK", "suivi_bancaire")
        _seed_bien(conn, "B-BANK", "SOC-BANK")
        conn.commit()

        couverture = construire_couverture_navigation(conn, ids_societes=["SOC-BANK"])
    finally:
        conn.close()

    assert couverture["domaines"][DOMAINE_BANCAIRE]["statut"] == STATUT_COUVERT
    assert couverture["domaines"][DOMAINE_LOCATIF]["statut"] == STATUT_HORS_PERIMETRE

def test_societe_patrimoniale_donne_locatif_hors_et_patrimonial_couvert(db_test):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "SOC-PATR", "suivi_patrimonial_veille")
        _seed_bien(conn, "B-PATR", "SOC-PATR")
        conn.commit()

        couverture = construire_couverture_navigation(conn, ids_societes=["SOC-PATR"])
    finally:
        conn.close()

    assert couverture["domaines"][DOMAINE_LOCATIF]["statut"] == STATUT_HORS_PERIMETRE
    assert couverture["domaines"][DOMAINE_PATRIMONIAL]["statut"] == STATUT_COUVERT

def test_multi_societes_mixte_donne_badge_partiel_navigation(app_test, db_test):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "SOC-COMPLETE", "suivi_complet")
        _seed_bien(conn, "B-COMPLETE", "SOC-COMPLETE")
        _seed_societe(conn, "SOC-PATR-MIX", "suivi_patrimonial_veille")
        _seed_bien(conn, "B-PATR-MIX", "SOC-PATR-MIX")
        conn.commit()
    finally:
        conn.close()

    page = app_test.get("/parametres/hub")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'data-testid="nav-couverture-locatif"' in html
    assert 'data-nav-domain="locatif"' in html
    assert 'data-nav-statut="partiel"' in html

def test_admin_documents_referentiels_recherche_couverture_restent_accessibles(app_test, db_test):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "SOC-PATR-ACCESS", "suivi_patrimonial_veille")
        _seed_bien(conn, "B-PATR-ACCESS", "SOC-PATR-ACCESS")
        conn.commit()
    finally:
        conn.close()

    couverture = construire_couverture_navigation(ids_societes=["SOC-PATR-ACCESS"])
    assert couverture["domaines"][DOMAINE_ADMIN_REFERENCE]["statut"] == STATUT_COUVERT

    paths = [
        "/parametres/hub?id_societe=SOC-PATR-ACCESS",
        "/documents?id_societe=SOC-PATR-ACCESS",
        "/biens?id_societe=SOC-PATR-ACCESS",
        "/societes?id_societe=SOC-PATR-ACCESS",
        "/recherche?q=SOC-PATR-ACCESS",
        "/parametres/perimetre-suivi?id_societe=SOC-PATR-ACCESS",
        "/parametres/couverture-reelle?id_societe=SOC-PATR-ACCESS",
    ]
    for path in paths:
        response = app_test.get(path)
        assert response.status_code == 200, path
