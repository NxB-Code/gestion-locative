import sqlite3

MODES = {
    "complete": "suivi_complet",
    "limite": "suivi_locatif_limite",
    "bank": "suivi_bancaire",
    "patrimoine": "suivi_patrimonial_veille",
}

def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def _seed_mode(conn, suffix, mode_suivi):
    id_societe = f"ui_soc_{suffix}"
    id_bien = f"ui_bien_{suffix}"
    id_locataire = f"ui_loc_{suffix}"
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive)
        VALUES (?, ?, ?, 0)
        """,
        (id_societe, f"SCI UI {suffix}", mode_suivi),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, usage_bien,
            statut_bien, surface_m2, loyer_hc_base, charges_base,
            archive, gestion_deleguee
        ) VALUES (?, ?, ?, 'habitation_nu', 'Occupe', 35, 70000, 10000, 0, 0)
        """,
        (id_bien, id_societe, f"{suffix} rue UI"),
    )
    conn.execute(
        """
        INSERT INTO locataires (
            id_locataire, id_bien_affecte, identite_complete, email_contact,
            date_entree_bail, date_expiration_bail, statut_locataire,
            loyer_hc_bail, charges_bail, loyer_hc_indexe, charges_actuelles,
            archive
        ) VALUES (?, ?, ?, ?, '2026-01-01', '2026-06-30', 'Actif',
                  70000, 10000, 70000, 10000, 0)
        """,
        (id_locataire, id_bien, f"Locataire UI {suffix}", f"{suffix}@example.test"),
    )
    conn.execute(
        """
        INSERT INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire,
            loyer_hc_appele, charges_appelees, total_appele,
            total_encaisse_reel, date_encaissement, solde_comptable,
            statut_paiement, type_document, numero_quittance, archive,
            rapproche
        ) VALUES (?, '2026-03', ?, 70000, 10000, 80000, 80000,
                  '2026-03-05', 0, 'Partiel', 'Quittance', ?, 0, 0)
        """,
        (f"ui_flux_paid_{suffix}", id_locataire, f"QUI-{suffix}"),
    )
    conn.execute(
        """
        INSERT INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire,
            loyer_hc_appele, charges_appelees, total_appele,
            total_encaisse_reel, date_encaissement, solde_comptable,
            statut_paiement, type_document, numero_quittance, archive,
            rapproche
        ) VALUES (?, '2026-04', ?, 70000, 10000, 80000, 0,
                  '', 80000, 'En attente', 'Quittance', ?, 0, 0)
        """,
        (f"ui_flux_due_{suffix}", id_locataire, f"QUI-DUE-{suffix}"),
    )
    conn.execute(
        """
        INSERT INTO documents (
            id_document, type_entite, id_entite, type_document, nom_fichier,
            date_emission, date_expiration, statut, archive
        ) VALUES (?, 'bien', ?, 'dpe', ?, '2026-01-01', '2026-05-20', 'Valide', 0)
        """,
        (f"ui_doc_{suffix}", id_bien, f"ui_doc_{suffix}.pdf"),
    )
    conn.execute(
        """
        INSERT INTO travaux (
            id_travaux, id_bien, date_debut, date_fin, description,
            montant_ttc, statut
        ) VALUES (?, ?, '2026-05-01', '2026-05-20', ?, 120000, 'En cours')
        """,
        (f"ui_trav_{suffix}", id_bien, f"Travaux UI {suffix}"),
    )
    return {"societe": id_societe, "bien": id_bien, "locataire": id_locataire}

def _seed_modes(db_path):
    conn = _connect(db_path)
    try:
        refs = {
            suffix: _seed_mode(conn, suffix, mode)
            for suffix, mode in MODES.items()
        }
        conn.commit()
        return refs
    finally:
        conn.close()

def _seed_societe_mixte_partielle(conn):
    id_societe = "ui_soc_partiel_mixte"
    bien_bancaire = "ui_bien_partiel_bancaire"
    bien_locatif = "ui_bien_partiel_locatif"
    loc_bancaire = "ui_loc_partiel_bancaire"
    loc_locatif = "ui_loc_partiel_locatif"

    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive)
        VALUES (?, 'SCI UI partiel mixte', 'suivi_bancaire', 0)
        """,
        (id_societe,),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, usage_bien,
            statut_bien, surface_m2, loyer_hc_base, charges_base,
            archive, gestion_deleguee
        ) VALUES (?, ?, 'Rue bancaire hors locatif', 'habitation_nu',
                  'Occupe', 35, 70000, 10000, 0, 0)
        """,
        (bien_bancaire, id_societe),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, usage_bien,
            statut_bien, surface_m2, loyer_hc_base, charges_base,
            mode_suivi_override, archive, gestion_deleguee
        ) VALUES (?, ?, 'Rue locative couverte', 'habitation_nu',
                  'Occupe', 36, 71000, 10000, 'suivi_locatif_limite', 0, 0)
        """,
        (bien_locatif, id_societe),
    )
    for id_locataire, id_bien, identite, suffix in (
        (loc_bancaire, bien_bancaire, "Locataire partiel bancaire", "bank"),
        (loc_locatif, bien_locatif, "Locataire partiel locatif", "loc"),
    ):
        conn.execute(
            """
            INSERT INTO locataires (
                id_locataire, id_bien_affecte, identite_complete, email_contact,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, loyer_hc_indexe, charges_actuelles,
                archive
            ) VALUES (?, ?, ?, ?, '2026-01-01', '2026-06-30', 'Actif',
                      70000, 10000, 70000, 10000, 0)
            """,
            (id_locataire, id_bien, identite, f"partiel-{suffix}@example.test"),
        )
        conn.execute(
            """
            INSERT INTO flux_financiers (
                id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                statut_paiement, type_document, numero_quittance, archive,
                rapproche
            ) VALUES (?, '2026-04', ?, 70000, 10000, 80000, 0,
                      '', 80000, 'En attente', 'Quittance', ?, 0, 0)
            """,
            (f"ui_flux_partiel_{suffix}", id_locataire, f"QUI-PARTIEL-{suffix}"),
        )

    return {
        "societe": id_societe,
        "bien_bancaire": bien_bancaire,
        "bien_locatif": bien_locatif,
        "loc_bancaire": loc_bancaire,
        "loc_locatif": loc_locatif,
    }

def _html(response):
    assert response.status_code == 200
    return response.data.decode("utf-8")

def test_smoke_mode_suivi_ui_surfaces_par_mode(app_test, db_test):
    refs = _seed_modes(db_test)

    for suffix, refs_mode in refs.items():
        mode = MODES[suffix]
        response = app_test.get(f"/aujourdhui?id_societe={refs_mode['societe']}")
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert 'data-testid="accueil-mode-suivi-badge"' in html
        assert f'data-mode-suivi="{mode}"' in html

        response = app_test.get(
            f"/echeances?id_societe={refs_mode['societe']}", follow_redirects=True
        )
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert 'data-testid="a-faire-mode-suivi-badge"' in html
        assert f'data-mode-suivi="{mode}"' in html
        if suffix in ("complete", "limite"):
            assert "Les tâches locatives sont affichées pour le périmètre sélectionné" in html
            assert "Les taches locatives sont masquees hors modes locatifs" not in html

        response = app_test.get(f"/comptabilite/cockpit/{refs_mode['societe']}?annee=2026")
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert 'data-testid="cockpit-mode-suivi-badge"' in html
        assert f'data-mode-suivi="{mode}"' in html

    societes = _html(app_test.get("/societes"))
    assert 'data-testid="societe-mode-suivi-badge"' in societes
    for mode in MODES.values():
        assert f'data-mode-suivi="{mode}"' in societes

    biens = _html(app_test.get("/biens"))
    assert 'data-testid="bien-mode-suivi-badge"' in biens
    for mode in MODES.values():
        assert f'data-mode-suivi="{mode}"' in biens

    avis = _html(app_test.get("/avis"))
    quittances = _html(app_test.get("/quittances"))
    assert 'data-testid="avis-modes-locatifs-badge"' in avis
    assert 'data-testid="quittances-modes-locatifs-badge"' in quittances
    assert "Suivi complet bailleur" in avis
    assert "Suivi locatif" in quittances

def test_liste_biens_distingue_mode_herite_et_surcharge(app_test, db_test):
    refs = _seed_modes(db_test)
    conn = _connect(db_test)
    try:
        conn.execute(
            "UPDATE biens SET mode_suivi_override=? WHERE id_bien=?",
            ("suivi_patrimonial_veille", refs["limite"]["bien"]),
        )
        conn.commit()
    finally:
        conn.close()

    html = _html(app_test.get(f"/biens?id_societe={refs['limite']['societe']}"))

    assert 'data-testid="bien-mode-suivi-badge"' in html
    assert 'data-mode-suivi="suivi_patrimonial_veille"' in html
    assert "Surcharge bien" in html

    html_heritage = _html(app_test.get(f"/biens?id_societe={refs['complete']['societe']}"))
    assert 'data-mode-suivi="suivi_complet"' in html_heritage
    assert "Héritage société" in html_heritage

def test_suivi_bancaire_et_patrimonial_masquent_bruit_locatif_ui(app_test, db_test):
    refs = _seed_modes(db_test)

    for suffix in ("bank", "patrimoine"):
        home = _html(app_test.get(f"/aujourdhui?id_societe={refs[suffix]['societe']}"))
        assert "Locataires actifs" not in home
        assert "Appel" not in home
        assert "Solde impay" not in home
        assert "Dern" not in home or "transactions" not in home
        assert "Loyer HC" not in home
        assert f"Locataire UI {suffix}" not in home

        echeances = _html(
            app_test.get(f"/echeances?id_societe={refs[suffix]['societe']}", follow_redirects=True)
        )
        assert "Loyers impay" not in echeances
        assert "Baux expirants" not in echeances
        assert "Bail" not in echeances
        assert f"Locataire UI {suffix}" not in echeances

    cockpit_bank = _html(app_test.get(f"/comptabilite/cockpit/{refs['bank']['societe']}?annee=2026"))
    assert "Flux locatifs" not in cockpit_bank
    assert "<th>Locataire</th>" not in cockpit_bank
    assert "Encaissements bancaires" in cockpit_bank

    cockpit_patrimoine = _html(app_test.get(f"/comptabilite/cockpit/{refs['patrimoine']['societe']}?annee=2026"))
    assert "Flux locatifs" not in cockpit_patrimoine
    assert "<th>Locataire</th>" not in cockpit_patrimoine
    assert "Locataire UI patrimoine" not in cockpit_patrimoine

def test_societe_bancaire_mixte_filtre_locatif_partiel_dashboard_et_echeances(app_test, db_test):
    conn = _connect(db_test)
    try:
        refs = _seed_societe_mixte_partielle(conn)
        conn.commit()
    finally:
        conn.close()

    home = _html(app_test.get(f"/aujourdhui?id_societe={refs['societe']}"))
    assert 'data-testid="accueil-couverture-locatif-message"' in home
    assert 'data-testid="accueil-couverture-locatif-limite-message"' in home
    assert 'data-nav-statut="partiel"' in home
    assert "Selection partielle" in home
    assert "Locataire partiel locatif" in home
    assert "Rue locative couverte" in home

    assert "SCI UI partiel mixte \\u2014 Rue locative couverte" in home
    assert "Locataire partiel bancaire" not in home
    assert "Rue bancaire hors locatif" not in home
    assert "SCI UI partiel mixte \\u2014 Rue bancaire hors locatif" not in home

    echeances = _html(
        app_test.get(f"/echeances?id_societe={refs['societe']}", follow_redirects=True)
    )
    assert 'data-testid="a-faire-couverture-locatif-message"' in echeances
    assert 'data-nav-statut="partiel"' in echeances
    assert "Selection partielle" in echeances
    assert "Les taches locatives sont limitees aux biens couverts" in echeances
    assert "Locataire partiel locatif" in echeances
    assert "Rue locative couverte" in echeances
    assert "Locataire partiel bancaire" not in echeances

    import re as _re
    fuite_locative = _re.search(
        r'data-categorie="(?:loyers|baux|dg)"[^>]*data-id-bien="'
        + _re.escape(refs["bien_bancaire"]) + '"',
        echeances,
    )
    assert not fuite_locative, (
        "une ligne de tache locative reference le bien herite bancaire : "
        f"{fuite_locative.group(0) if fuite_locative else ''}"
    )
    ligne_couverte = _re.search(
        r'data-categorie="(?:loyers|baux|dg)"[^>]*data-id-bien="'
        + _re.escape(refs["bien_locatif"]) + '"',
        echeances,
    )
    assert ligne_couverte, (
        "la tache locative du bien couvert (override locatif limite) doit "
        "rester visible dans la vue unifiee"
    )

def test_smart_url_for_resout_alias_couverture_reelle_dans_jinja(app_test):
    """Documentation retirée de la version publique."""
    import flask
    import pytest
    from werkzeug.routing import BuildError

    application = app_test.application
    url_for_jinja = application.jinja_env.globals["url_for"]

    with application.test_request_context():

        assert url_for_jinja("couverture_reelle") == "/parametres/couverture-reelle"

        assert (
            url_for_jinja("parametres.couverture_reelle")
            == "/parametres/couverture-reelle"
        )

        with pytest.raises(BuildError):
            flask.url_for("couverture_reelle")

        assert flask.url_for("parametres.couverture_reelle") == "/parametres/couverture-reelle"

def test_avis_quittances_excluent_modes_non_locatifs(app_test, db_test):
    _seed_modes(db_test)

    avis = _html(app_test.get("/avis"))
    quittances = _html(app_test.get("/quittances"))

    assert "Locataire UI complete" in avis
    assert "Locataire UI limite" in avis
    assert "Locataire UI bank" not in avis
    assert "Locataire UI patrimoine" not in avis

    assert "Locataire UI complete" in quittances
    assert "Locataire UI limite" in quittances
    assert "Locataire UI bank" not in quittances
    assert "Locataire UI patrimoine" not in quittances
