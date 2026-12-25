import sqlite3


def _row(db_path, query, params):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(query, params).fetchone()
    finally:
        conn.close()


def _dernier_audit_modification(db_path, entite_type, entite_id):
    return _row(
        db_path,
        """
        SELECT id_action, detail_avant, detail_apres
        FROM journal_audit
        WHERE type_action='modification' AND entite_type=? AND entite_id=?
        ORDER BY id_action DESC
        LIMIT 1
        """,
        (entite_type, entite_id),
    )


def _dernier_audit(db_path, entite_type, entite_id):
    return _row(
        db_path,
        """
        SELECT id_action, type_action, detail_avant, detail_apres
        FROM journal_audit
        WHERE entite_type=? AND entite_id=?
        ORDER BY id_action DESC
        LIMIT 1
        """,
        (entite_type, entite_id),
    )


def _seed_societe(db_path, id_societe="SOC-SUIVI", mode_suivi_defaut="suivi_locatif_limite"):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut)
            VALUES (?, ?, ?)
            """,
            (id_societe, "SCI Suivi", mode_suivi_defaut),
        )
        conn.commit()
    finally:
        conn.close()


def _seed_bien(db_path, id_bien="BIEN-SUIVI", id_societe="SOC-SUIVI", mode_suivi_override=""):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO biens (
                id_bien, id_societe, adresse_complete, adresse_numero_rue,
                type_lot, regime_location, surface_m2, loyer_hc_base,
                charges_base, archive, gestion_deleguee, mode_suivi_override
            ) VALUES (?, ?, ?, ?, 'Appartement', 'Vide', 30, 0, 0, 0, 0, ?)
            """,
            (id_bien, id_societe, "10 rue du Suivi", "10 rue du Suivi", mode_suivi_override),
        )
        conn.commit()
    finally:
        conn.close()


def test_societe_formulaire_persiste_mode_suivi_defaut(app_test, db_test):
    response = app_test.post(
        "/societes/ajouter",
        data={
            "id_societe": "SOC-FORM-SUIVI",
            "nom_societe": "SCI Form Suivi",
            "regime_fiscal": "IR",
            "mode_suivi_defaut": "suivi_bancaire",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    societe = _row(
        db_test,
        "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
        ("SOC-FORM-SUIVI",),
    )
    assert societe["mode_suivi_defaut"] == "suivi_bancaire"

    page = app_test.get("/societes/SOC-FORM-SUIVI/modifier").get_data(as_text=True)
    assert 'name="mode_suivi_defaut"' in page
    assert "Suivi par défaut de l'entité" in page
    assert "Suivi bancaire" in page
    assert "La gestion directe ou déléguée reste réglée dans chaque bien" in page

    response_modif = app_test.post(
        "/societes/SOC-FORM-SUIVI/modifier",
        data={
            "nom_societe": "SCI Form Suivi",
            "mode_suivi_defaut": "suivi_patrimonial_veille",
        },
        follow_redirects=False,
    )

    assert response_modif.status_code == 302
    societe_modifiee = _row(
        db_test,
        "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
        ("SOC-FORM-SUIVI",),
    )
    assert societe_modifiee["mode_suivi_defaut"] == "suivi_patrimonial_veille"


def test_societe_formulaire_preview_mode_suivi_et_compteurs_biens(app_test, db_test):
    _seed_societe(db_test, id_societe="SOC-PREVIEW", mode_suivi_defaut="suivi_complet")
    _seed_bien(db_test, id_bien="BIEN-HERITE-1", id_societe="SOC-PREVIEW")
    _seed_bien(db_test, id_bien="BIEN-HERITE-2", id_societe="SOC-PREVIEW")
    _seed_bien(
        db_test,
        id_bien="BIEN-SURCHARGE",
        id_societe="SOC-PREVIEW",
        mode_suivi_override="suivi_bancaire",
    )

    page = app_test.get("/societes/SOC-PREVIEW/modifier").get_data(as_text=True)

    assert "mode-suivi-preview-societe" in page
    assert 'data-testid="societe-fiche-mode-suivi-badge"' in page
    assert "Aperçu avant enregistrement" in page
    assert "Ce qui restera suivi" in page
    assert "Ce qui sera masqué ou allégé" in page
    assert "suivi_complet" in page
    assert "suivi_locatif_limite" in page
    assert "suivi_bancaire" in page
    assert "suivi_patrimonial_veille" in page
    assert "Avis, quittances" in page
    assert "locatives" in page
    assert "Cockpit bancaire actif et prioritaire" in page
    assert '"herites": 2' in page
    assert '"surcharges": 1' in page


def test_societe_modifier_mode_suivi_flash_et_audit_detaille(app_test, db_test):
    _seed_societe(db_test, id_societe="SOC-SUIVI-CHG", mode_suivi_defaut="suivi_locatif_limite")
    _seed_bien(db_test, id_bien="BIEN-SOC-HERITE-1", id_societe="SOC-SUIVI-CHG")
    _seed_bien(db_test, id_bien="BIEN-SOC-HERITE-2", id_societe="SOC-SUIVI-CHG")
    _seed_bien(
        db_test,
        id_bien="BIEN-SOC-SURCHARGE",
        id_societe="SOC-SUIVI-CHG",
        mode_suivi_override="suivi_bancaire",
    )

    response = app_test.post(
        "/societes/SOC-SUIVI-CHG/modifier",
        data={
            "nom_societe": "SCI Suivi",
            "mode_suivi_defaut": "suivi_bancaire",
        },
        follow_redirects=True,
    )

    page = response.get_data(as_text=True)
    assert "Mode changé de Suivi locatif allégé vers Suivi bancaire." in page
    assert "2 biens héritent désormais de ce choix." in page
    assert "1 bien garde une surcharge propre." in page

    audit = _dernier_audit_modification(db_test, "societe", "SOC-SUIVI-CHG")
    assert audit is not None
    assert "mode_suivi_defaut=suivi_locatif_limite" in (audit["detail_avant"] or "")
    assert "mode_suivi_defaut=suivi_bancaire" in (audit["detail_apres"] or "")
    assert "2 biens héritent désormais" in (audit["detail_apres"] or "")


def test_societe_retour_arriere_mode_suivi_depuis_audit(app_test, db_test):
    _seed_societe(db_test, id_societe="SOC-UNDO", mode_suivi_defaut="suivi_locatif_limite")

    response = app_test.post(
        "/societes/SOC-UNDO/modifier",
        data={
            "nom_societe": "SCI Suivi",
            "mode_suivi_defaut": "suivi_bancaire",
        },
        follow_redirects=True,
    )

    page = response.get_data(as_text=True)
    assert "Revenir a l'ancien reglage" in page
    audit = _dernier_audit_modification(db_test, "societe", "SOC-UNDO")
    assert audit is not None

    journal = app_test.get("/journal?entite_type=societe&type_action=modification").get_data(as_text=True)
    assert f"/journal/mode-suivi/{audit['id_action']}/retour" in journal
    assert 'name="confirmation_retour_mode_suivi"' in journal

    retour = app_test.post(
        f"/journal/mode-suivi/{audit['id_action']}/retour",
        data={
            "confirmation_retour_mode_suivi": "1",
            "next": "/societes",
        },
        follow_redirects=True,
    )

    assert retour.status_code == 200
    assert "Ancien reglage restaure" in retour.get_data(as_text=True)
    societe = _row(
        db_test,
        "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
        ("SOC-UNDO",),
    )
    assert societe["mode_suivi_defaut"] == "suivi_locatif_limite"

    audit_retour = _dernier_audit(db_test, "societe", "SOC-UNDO")
    assert audit_retour["type_action"] == "retour_arriere"
    assert f"audit_source={audit['id_action']}" in (audit_retour["detail_avant"] or "")
    assert "mode_suivi_defaut=suivi_locatif_limite" in (audit_retour["detail_apres"] or "")

    journal_apres = app_test.get("/journal?entite_type=societe&type_action=modification").get_data(as_text=True)
    assert f"/journal/mode-suivi/{audit['id_action']}/retour" not in journal_apres


def test_societe_retour_arriere_refuse_si_valeur_obsolete(app_test, db_test):
    _seed_societe(db_test, id_societe="SOC-UNDO-OBS", mode_suivi_defaut="suivi_locatif_limite")

    app_test.post(
        "/societes/SOC-UNDO-OBS/modifier",
        data={
            "nom_societe": "SCI Suivi",
            "mode_suivi_defaut": "suivi_bancaire",
        },
        follow_redirects=False,
    )
    audit = _dernier_audit_modification(db_test, "societe", "SOC-UNDO-OBS")

    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            "UPDATE societes SET mode_suivi_defaut=? WHERE id_societe=?",
            ("suivi_patrimonial_veille", "SOC-UNDO-OBS"),
        )
        conn.commit()
    finally:
        conn.close()

    retour = app_test.post(
        f"/journal/mode-suivi/{audit['id_action']}/retour",
        data={
            "confirmation_retour_mode_suivi": "1",
            "next": "/societes",
        },
        follow_redirects=True,
    )

    page = retour.get_data(as_text=True)
    assert "Retour impossible" in page
    societe = _row(
        db_test,
        "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
        ("SOC-UNDO-OBS",),
    )
    assert societe["mode_suivi_defaut"] == "suivi_patrimonial_veille"
    assert _dernier_audit(db_test, "societe", "SOC-UNDO-OBS")["type_action"] == "modification"


def test_societe_modifier_sans_changement_mode_pas_de_flash_ni_detail_audit(app_test, db_test):
    _seed_societe(db_test, id_societe="SOC-SUIVI-SAME", mode_suivi_defaut="suivi_complet")

    response = app_test.post(
        "/societes/SOC-SUIVI-SAME/modifier",
        data={
            "nom_societe": "SCI Suivi",
            "mode_suivi_defaut": "suivi_complet",
        },
        follow_redirects=True,
    )

    page = response.get_data(as_text=True)
    assert "Mode changé de" not in page

    audit = _dernier_audit_modification(db_test, "societe", "SOC-SUIVI-SAME")
    assert audit is not None
    assert (audit["detail_avant"] or "") == ""
    assert (audit["detail_apres"] or "") == ""


def test_bien_formulaire_affiche_heritage_et_persiste_surcharge(app_test, db_test):
    _seed_societe(db_test)
    _seed_bien(db_test)

    page_heritee = app_test.get("/biens/BIEN-SUIVI/modifier").get_data(as_text=True)
    assert "Hérité de l’entité" in page_heritee
    assert "Mode appliqué : Suivi locatif allégé" in page_heritee

    response = app_test.post(
        "/biens/BIEN-SUIVI/modifier",
        data={
            "id_societe": "SOC-SUIVI",
            "adresse_numero_rue": "10 rue du Suivi",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
            "indice_revision": "IRL",
            "gestion_deleguee": "1",
            "gestionnaire_nom": "Gestionnaire Test",
            "mode_suivi_override": "suivi_patrimonial_veille",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    bien = _row(
        db_test,
        "SELECT mode_suivi_override, gestion_deleguee FROM biens WHERE id_bien=?",
        ("BIEN-SUIVI",),
    )
    assert bien["mode_suivi_override"] == "suivi_patrimonial_veille"
    assert bien["gestion_deleguee"] == 1

    page_surcharge = app_test.get("/biens/BIEN-SUIVI/modifier").get_data(as_text=True)
    assert "Surcharge propre au bien" in page_surcharge
    assert "Mode appliqué : Suivi patrimonial / veille" in page_surcharge


def test_bien_modifier_changement_override_flash_et_audit_detaille(app_test, db_test):
    _seed_societe(db_test, id_societe="SOC-BIEN-CHG", mode_suivi_defaut="suivi_locatif_limite")
    _seed_bien(db_test, id_bien="BIEN-CHG", id_societe="SOC-BIEN-CHG", mode_suivi_override="")

    response = app_test.post(
        "/biens/BIEN-CHG/modifier",
        data={
            "id_societe": "SOC-BIEN-CHG",
            "adresse_numero_rue": "10 rue du Suivi",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
            "indice_revision": "IRL",
            "gestion_deleguee": "1",
            "gestionnaire_nom": "Gestionnaire Test",
            "mode_suivi_override": "suivi_patrimonial_veille",
        },
        follow_redirects=True,
    )

    page = response.get_data(as_text=True)
    assert "Ce bien passe de mode hérité à surcharge Suivi patrimonial / veille." in page

    audit = _dernier_audit_modification(db_test, "bien", "BIEN-CHG")
    assert audit is not None
    assert "mode_suivi_override=heritage" in (audit["detail_avant"] or "")
    assert "mode_suivi_override=suivi_patrimonial_veille" in (audit["detail_apres"] or "")
    assert "mode_effectif=suivi_patrimonial_veille" in (audit["detail_apres"] or "")
    assert "Ce bien passe de mode hérité à surcharge Suivi patrimonial / veille." in (
        audit["detail_apres"] or ""
    )


def test_bien_retour_arriere_mode_suivi_depuis_audit(app_test, db_test):
    _seed_societe(db_test, id_societe="SOC-BIEN-UNDO", mode_suivi_defaut="suivi_locatif_limite")
    _seed_bien(db_test, id_bien="BIEN-UNDO", id_societe="SOC-BIEN-UNDO", mode_suivi_override="")

    app_test.post(
        "/biens/BIEN-UNDO/modifier",
        data={
            "id_societe": "SOC-BIEN-UNDO",
            "adresse_numero_rue": "10 rue du Suivi",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
            "indice_revision": "IRL",
            "gestion_deleguee": "1",
            "gestionnaire_nom": "Gestionnaire Test",
            "mode_suivi_override": "suivi_patrimonial_veille",
        },
        follow_redirects=False,
    )
    audit = _dernier_audit_modification(db_test, "bien", "BIEN-UNDO")
    assert audit is not None

    retour = app_test.post(
        f"/journal/mode-suivi/{audit['id_action']}/retour",
        data={
            "confirmation_retour_mode_suivi": "1",
            "next": "/biens",
        },
        follow_redirects=True,
    )

    assert retour.status_code == 200
    bien = _row(
        db_test,
        "SELECT mode_suivi_override FROM biens WHERE id_bien=?",
        ("BIEN-UNDO",),
    )
    assert bien["mode_suivi_override"] == ""
    audit_retour = _dernier_audit(db_test, "bien", "BIEN-UNDO")
    assert audit_retour["type_action"] == "retour_arriere"
    assert f"audit_source={audit['id_action']}" in (audit_retour["detail_avant"] or "")
    assert "mode_suivi_override=heritage" in (audit_retour["detail_apres"] or "")


def test_bien_modifier_sans_changement_override_pas_de_flash_ni_detail_audit(app_test, db_test):
    _seed_societe(db_test, id_societe="SOC-BIEN-SAME", mode_suivi_defaut="suivi_bancaire")
    _seed_bien(db_test, id_bien="BIEN-SAME", id_societe="SOC-BIEN-SAME", mode_suivi_override="")

    response = app_test.post(
        "/biens/BIEN-SAME/modifier",
        data={
            "id_societe": "SOC-BIEN-SAME",
            "adresse_numero_rue": "10 rue du Suivi",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
            "indice_revision": "IRL",
            "gestion_deleguee": "1",
            "gestionnaire_nom": "Gestionnaire Test",
            "mode_suivi_override": "",
        },
        follow_redirects=True,
    )

    page = response.get_data(as_text=True)
    assert "Ce bien passe de" not in page

    audit = _dernier_audit_modification(db_test, "bien", "BIEN-SAME")
    assert audit is not None
    assert (audit["detail_avant"] or "") == ""
    assert (audit["detail_apres"] or "") == ""


def test_bien_formulaire_preview_mode_suivi_heritage_et_surcharge(app_test, db_test):
    _seed_societe(db_test, id_societe="SOC-BIEN-PREVIEW", mode_suivi_defaut="suivi_bancaire")
    _seed_bien(db_test, id_bien="BIEN-PREVIEW", id_societe="SOC-BIEN-PREVIEW")

    page = app_test.get("/biens/BIEN-PREVIEW/modifier").get_data(as_text=True)

    assert "mode-suivi-preview-bien" in page
    assert 'data-testid="bien-fiche-mode-suivi-badge"' in page
    assert "data-mode-suivi=\"suivi_bancaire\"" in page
    assert "data-mode-suivi-label=\"Suivi bancaire\"" in page
    assert "Hérite de l" in page
    assert "entité" in page
    assert "Surcharge propre au bien" in page
    assert "Avis, quittances" in page
    assert "locatives" in page
    assert "Cockpit bancaire actif et prioritaire" in page
    assert "selectOverride.addEventListener('change', actualiserPreviewModeBien)" in page
    assert "selectSociete.addEventListener('change', actualiserPreviewModeBien)" in page
