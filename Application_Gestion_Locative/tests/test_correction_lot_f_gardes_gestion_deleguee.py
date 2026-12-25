import io
import sqlite3

import pytest

def _exec(db_path: str, sql: str, params: tuple = ()) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()

def _fetchone(db_path: str, sql: str, params: tuple = ()) -> tuple | None:
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.execute(sql, params)
        return cur.fetchone()
    finally:
        conn.close()

@pytest.fixture
def lot_f_setup(db_test, monkeypatch):
    import routes.flux as flux_module
    import routes.locatif.regularisations as reg_module

    monkeypatch.setattr(flux_module, "save_uploaded_file", lambda *args, **kwargs: (None, None))
    monkeypatch.setattr(reg_module, "save_uploaded_file", lambda *args, **kwargs: (None, None))

    _exec(
        db_test,
        """
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
        VALUES ('SOC_A', 'SCI A', 0), ('SOC_B', 'SCI B', 0)
        """,
    )
    _exec(
        db_test,
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2, archive, gestion_deleguee)
        VALUES
            ('BIEN_DELEG_A', 'SOC_A', '1 rue A', 50.0, 0, 1),
            ('BIEN_NON_DELEG_A', 'SOC_A', '2 rue A', 45.0, 0, 0),
            ('BIEN_DELEG_B', 'SOC_B', '3 rue B', 60.0, 0, 1)
        """,
    )
    _exec(
        db_test,
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte, type_charges, statut_locataire,
             date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail,
             loyer_hc_indexe, depot_garantie, solde_report, archive)
        VALUES
            ('LOC_A', 'Locataire A', 'BIEN_DELEG_A', 'Provision', 'Actif',
             '2026-01-01', '2028-12-31', 90000, 10000, 90000, 90000, 0, 0)
        """,
    )
    _exec(
        db_test,
        """
        INSERT OR IGNORE INTO gestionnaires (id_gestionnaire, nom, statut, date_creation)
        VALUES
            ('GES_A_OK', 'Gestionnaire A OK', 'Actif', '2026-01-01T10:00:00'),
            ('GES_NON_RATT', 'Gestionnaire Non Rattache', 'Actif', '2026-01-01T10:00:00'),
            ('GES_B', 'Gestionnaire B', 'Actif', '2026-01-01T10:00:00')
        """,
    )
    _exec(
        db_test,
        """
        INSERT OR IGNORE INTO syndics (id_syndic, nom, statut, date_creation)
        VALUES
            ('SYN_A_OK', 'Syndic A OK', 'Actif', '2026-01-01T10:00:00'),
            ('SYN_NON_RATT', 'Syndic Non Rattache', 'Actif', '2026-01-01T10:00:00'),
            ('SYN_B', 'Syndic B', 'Actif', '2026-01-01T10:00:00')
        """,
    )
    _exec(
        db_test,
        """
        INSERT OR IGNORE INTO bien_gestionnaires
            (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat, type_mandat, notes)
        VALUES
            ('BIEN_DELEG_A', 'GES_A_OK', '2026-01-01', '', 'gestion_locative', ''),
            ('BIEN_DELEG_B', 'GES_B', '2026-01-01', '', 'gestion_locative', '')
        """,
    )
    _exec(
        db_test,
        """
        INSERT OR IGNORE INTO bien_syndics
            (id_bien, id_syndic, date_debut, date_fin, notes)
        VALUES
            ('BIEN_DELEG_A', 'SYN_A_OK', '2026-01-01', '', ''),
            ('BIEN_DELEG_B', 'SYN_B', '2026-01-01', '', '')
        """,
    )
    return db_test

def _set_societe_session(client, id_societe: str) -> None:
    with client.session_transaction() as sess:
        sess["id_societe"] = id_societe

def test_f01_refuse_versement_sans_id_gestionnaire(app_test, lot_f_setup):
    _set_societe_session(app_test, "SOC_A")
    avant = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM versements_gestionnaire")[0]

    resp = app_test.post(
        "/gestion-deleguee/versement/nouveau",
        data={
            "id_bien": "BIEN_DELEG_A",
            "id_locataire": "LOC_A",
            "date_versement": "2026-02-10",
            "montant_net_recu": "950.00",
        },
        follow_redirects=True,
    )
    apres = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM versements_gestionnaire")[0]

    assert resp.status_code == 200
    assert avant == apres

def test_f02_refuse_versement_bien_non_delegue_ou_hors_scope(app_test, lot_f_setup):
    _set_societe_session(app_test, "SOC_A")
    avant = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM versements_gestionnaire")[0]

    app_test.post(
        "/gestion-deleguee/versement/nouveau",
        data={
            "id_bien": "BIEN_NON_DELEG_A",
            "id_locataire": "LOC_A",
            "id_gestionnaire": "GES_A_OK",
            "date_versement": "2026-02-10",
            "montant_net_recu": "950.00",
        },
        follow_redirects=True,
    )

    app_test.post(
        "/gestion-deleguee/versement/nouveau",
        data={
            "id_bien": "BIEN_DELEG_B",
            "id_gestionnaire": "GES_B",
            "date_versement": "2026-02-10",
            "montant_net_recu": "950.00",
        },
        follow_redirects=True,
    )
    apres = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM versements_gestionnaire")[0]

    assert avant == apres

def test_f03_refuse_quittance_non_deleguee_emetteur_incoherent(app_test, lot_f_setup):
    _set_societe_session(app_test, "SOC_A")
    avant = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM quittances_importees")[0]

    resp = app_test.post(
        "/quittances/importer",
        data={
            "id_bien": "BIEN_NON_DELEG_A",
            "id_locataire": "LOC_A",
            "type_emetteur": "gestionnaire",
            "id_emetteur_gestionnaire": "GES_NON_RATT",
            "mois_couvert": "2026-02",
            "montant_total": "950.00",
            "fichier_pdf": (io.BytesIO(b"%PDF-1.4 test"), "qimp.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    apres = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM quittances_importees")[0]

    assert resp.status_code == 200
    assert avant == apres

def test_f04_regularisation_refuse_syndic_et_gestionnaire_simultanes(app_test, lot_f_setup):
    avant = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM regularisations_charges")[0]

    app_test.post(
        "/regularisation/ajouter",
        data={
            "id_locataire": "LOC_A",
            "annee": "2026",
            "charges_appelees": "100.00",
            "charges_reelles": "90.00",
            "id_syndic": "SYN_A_OK",
            "id_gestionnaire": "GES_A_OK",
            "statut": "A regulariser",
        },
        follow_redirects=True,
    )
    apres = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM regularisations_charges")[0]

    assert avant == apres

def test_f05_regularisation_refuse_tiers_non_rattache(app_test, lot_f_setup):
    avant = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM regularisations_charges")[0]

    app_test.post(
        "/regularisation/ajouter",
        data={
            "id_locataire": "LOC_A",
            "annee": "2026",
            "charges_appelees": "100.00",
            "charges_reelles": "90.00",
            "id_syndic": "SYN_NON_RATT",
            "statut": "A regulariser",
        },
        follow_redirects=True,
    )
    apres = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM regularisations_charges")[0]

    assert avant == apres

def test_regularisation_annee_2025_est_acceptee_avec_avertissement_actionnable(
        app_test, lot_f_setup):
    """Documentation retirée de la version publique."""
    avant = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM regularisations_charges")[0]

    resp = app_test.post(
        "/regularisation/ajouter",
        data={
            "id_locataire": "LOC_A",
            "annee": "2025",
            "charges_appelees": "100.00",
            "charges_reelles": "90.00",
            "id_syndic": "SYN_A_OK",

            "statut": "A régulariser",
        },
        follow_redirects=True,
    )
    apres = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM regularisations_charges")[0]

    assert apres == avant + 1, (
        "une régularisation 2025, saisie normalement (syndic rattaché, "
        "montants sains), doit désormais être ENREGISTRÉE."
    )
    corps = resp.get_data(as_text=True)
    assert "DEC-018" not in corps, (
        "une référence de décision interne ne doit jamais apparaître dans un "
        "message destiné au bailleur."
    )
    assert "01/01/2026" in corps and "charges appelées" in corps, (
        "l'avertissement doit porter le fait actionnable mesuré (le calcul "
        "automatique ne trouve rien avant 2026), pas une confirmation vide."
    )

def test_parcours_valide_versement_gestionnaire(app_test, lot_f_setup):
    _set_societe_session(app_test, "SOC_A")
    avant = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM versements_gestionnaire")[0]

    resp = app_test.post(
        "/gestion-deleguee/versement/nouveau",
        data={
            "id_bien": "BIEN_DELEG_A",
            "id_locataire": "LOC_A",
            "id_gestionnaire": "GES_A_OK",
            "date_versement": "2026-03-05",
            "montant_net_recu": "980.00",
            "loyer_brut_encaisse": "1000.00",
            "honoraires_gestionnaire": "20.00",
        },
        follow_redirects=True,
    )
    apres = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM versements_gestionnaire")[0]
    row = _fetchone(
        lot_f_setup,
        """
        SELECT id_gestionnaire, id_bien
        FROM versements_gestionnaire
        WHERE id_bien = 'BIEN_DELEG_A'
        ORDER BY date_import DESC
        LIMIT 1
        """,
    )

    assert resp.status_code == 200
    assert apres == avant + 1
    assert row == ("GES_A_OK", "BIEN_DELEG_A")

def test_parcours_valide_quittance_importee(app_test, lot_f_setup):
    _set_societe_session(app_test, "SOC_A")
    avant = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM quittances_importees")[0]

    resp = app_test.post(
        "/quittances/importer",
        data={
            "id_bien": "BIEN_DELEG_A",
            "id_locataire": "LOC_A",
            "type_emetteur": "syndic",
            "id_emetteur_syndic": "SYN_A_OK",
            "mois_couvert": "2026-03",
            "montant_total": "240.00",
            "fichier_pdf": (io.BytesIO(b"%PDF-1.4 test valide"), "quittance_valide.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    apres = _fetchone(lot_f_setup, "SELECT COUNT(*) FROM quittances_importees")[0]
    row = _fetchone(
        lot_f_setup,
        """
        SELECT id_emetteur_syndic, id_bien
        FROM quittances_importees
        WHERE id_bien = 'BIEN_DELEG_A'
        ORDER BY date_import DESC
        LIMIT 1
        """,
    )

    assert resp.status_code == 200
    assert apres == avant + 1
    assert row == ("SYN_A_OK", "BIEN_DELEG_A")
