"""Documentation retirée de la version publique."""
import logging
import sqlite3

from db.loyers import calculer_solde_comptable

def _seed_quittance_reelle(
    db_path,
    id_transaction="flx_qaf6a_01",
    mois="2026-01",
    total_appele=80000,
    total_encaisse=80000,
    statut="Soldé",
    id_locataire="loc_qaf6a",
    id_bien="bien_qaf6a",
    id_societe="soc_qaf6a",
):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        (id_societe, "SCI QA-F6a"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2,
                loyer_hc_base, charges_base)
           VALUES (?, ?, '1 rue QA-F6a', 42.0, 70000, 10000)""",
        (id_bien, id_societe),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact,
                consentement_email, periodicite_quittance, statut_locataire,
                date_entree_bail, date_expiration_bail, loyer_hc_bail,
                charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES (?, ?, 'Locataire QA-F6a', 'qaf6a@example.test',
                   1, 'Mensuelle', 'Actif',
                   '2026-01-01', '2026-12-31', 70000,
                   10000, 70000, 70000)""",
        (id_locataire, id_bien),
    )
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                statut_paiement, type_document, numero_quittance, archive)
           VALUES (?, ?, ?, 70000, 10000, ?,
                   ?, '2026-01-05', ?,
                   ?, 'Quittance', ?, 0)""",
        (
            id_transaction, mois, id_locataire, total_appele, total_encaisse,
            calculer_solde_comptable(total_appele, total_encaisse),
            statut, f"Q-{mois}-QAF6A",
        ),
    )
    conn.commit()
    conn.close()

def _compter_journal_audit(db_path):
    conn = sqlite3.connect(db_path)
    n = conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0]
    conn.close()
    return n

def test_quittance_pdf_sans_moteur_pdf_zero_audit_et_non_500(
    app_test, db_test, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import pdf_service
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: None)
    _seed_quittance_reelle(db_test)

    avant = _compter_journal_audit(db_test)
    r = app_test.get("/quittances/flx_qaf6a_01/pdf")
    apres = _compter_journal_audit(db_test)

    assert apres == avant, "aucun document genere -> aucune entree d'audit"
    assert r.status_code != 500
    assert r.status_code in (302, 303)

def test_quittance_pdf_transaction_inexistante_zero_audit_et_404(app_test, db_test):
    """Documentation retirée de la version publique."""
    avant = _compter_journal_audit(db_test)
    r = app_test.get("/quittances/QAF6A-INEXISTANT-999/pdf")
    apres = _compter_journal_audit(db_test)

    assert apres == avant
    assert r.status_code == 404
    assert r.status_code != 500

def test_quittance_trimestrielle_pdf_sans_moteur_pdf_zero_audit_et_non_500(
    app_test, db_test, monkeypatch,
):
    import pdf_service
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: None)
    _seed_quittance_reelle(db_test)

    avant = _compter_journal_audit(db_test)
    r = app_test.get("/quittances/trimestrielle/loc_qaf6a/pdf?annee=2026&trimestre=1")
    apres = _compter_journal_audit(db_test)

    assert apres == avant
    assert r.status_code != 500
    assert r.status_code in (302, 303)

def test_quittance_trimestrielle_pdf_locataire_inexistant_zero_audit_et_404(
    app_test, db_test,
):
    avant = _compter_journal_audit(db_test)
    r = app_test.get(
        "/quittances/trimestrielle/LOC-QAF6A-INEXISTANT/pdf?annee=2026&trimestre=1"
    )
    apres = _compter_journal_audit(db_test)

    assert apres == avant
    assert r.status_code == 404
    assert r.status_code != 500

def test_quittance_pdf_nominal_genere_document_et_1_ligne_audit(
    app_test, db_test, monkeypatch,
):
    _seed_quittance_reelle(db_test)
    import pdf_service
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: b"%PDF-1.4\n% QA-F6a")

    avant = _compter_journal_audit(db_test)
    r = app_test.get("/quittances/flx_qaf6a_01/pdf")
    apres = _compter_journal_audit(db_test)

    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    assert apres == avant + 1, "un document reellement produit doit ecrire exactement 1 ligne d'audit"

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    trace = conn.execute(
        """SELECT * FROM journal_audit
           WHERE type_action = 'generation_pdf' AND entite_id = ?
           ORDER BY id_action DESC LIMIT 1""",
        ("flx_qaf6a_01",),
    ).fetchone()
    conn.close()
    assert trace is not None
    assert "genere" in trace["description"].lower()

def _borner_a_janvier(db, id_locataire):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute("UPDATE locataires SET date_expiration_bail='2026-01-31', renouvellement_tacite=0 WHERE id_locataire=?",
                 (id_locataire,))
    conn.commit()
    conn.close()

def test_quittance_trimestrielle_pdf_nominal_genere_document_et_1_ligne_audit(
    app_test, db_test, monkeypatch,
):
    _seed_quittance_reelle(db_test)
    _borner_a_janvier(db_test, 'loc_qaf6a')
    import pdf_service
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(
        pdf_service, "html_vers_pdf", lambda html: b"%PDF-1.4\n% QA-F6a Trim",
    )

    avant = _compter_journal_audit(db_test)
    r = app_test.get("/quittances/trimestrielle/loc_qaf6a/pdf?annee=2026&trimestre=1")
    apres = _compter_journal_audit(db_test)

    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    assert apres == avant + 1, "un document reellement produit doit ecrire exactement 1 ligne d'audit"

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    trace = conn.execute(
        """SELECT * FROM journal_audit
           WHERE type_action = 'generation_pdf' AND entite_id = ?
           ORDER BY id_action DESC LIMIT 1""",
        ("loc_qaf6a",),
    ).fetchone()
    conn.close()
    assert trace is not None
    assert "genere" in trace["description"].lower()

def test_quittance_trimestrielle_pdf_echec_generation_302_zero_audit(
    app_test, db_test, monkeypatch,
):
    """Documentation retirée de la version publique."""
    _seed_quittance_reelle(
        db_test,
        id_transaction="flx_qaf6a_trim_ko",
        id_locataire="loc_qaf6a_trimko",
        id_bien="bien_qaf6a_trimko",
        id_societe="soc_qaf6a_trimko",
    )
    import pdf_service
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")

    def _boom(_html):
        raise RuntimeError("echec de generation simule")

    monkeypatch.setattr(pdf_service, "html_vers_pdf", _boom)
    _borner_a_janvier(db_test, "loc_qaf6a_trimko")

    avant = _compter_journal_audit(db_test)
    r = app_test.get(
        "/quittances/trimestrielle/loc_qaf6a_trimko/pdf?annee=2026&trimestre=1"
    )
    apres = _compter_journal_audit(db_test)

    assert r.status_code == 302
    assert apres == avant, "echec de generation -> aucune ligne d'audit"

    with app_test.session_transaction() as session:
        messages = [str(texte) for _, texte in session.get('_flashes', [])]
    assert [m for m in messages if 'génération du PDF' in m], messages

def test_bail_telecharger_locataire_inexistant_404_sans_500_ni_critical(
    app_test, caplog,
):
    """Documentation retirée de la version publique."""
    with caplog.at_level(logging.CRITICAL):
        r = app_test.get("/bail/QA-F6A-LOCATAIRE-INEXISTANT/telecharger")

    assert r.status_code == 404
    assert r.status_code != 500
    assert not any(
        rec.levelno == logging.CRITICAL for rec in caplog.records
    ), "aucune entree CRITICAL attendue pour un 404 legitime"
