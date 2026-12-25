"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3

def _insert_base(conn):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-T', 'SCI Test', 0)"
    )
    conn.execute(
        """INSERT OR REPLACE INTO biens
           (id_bien, id_societe, adresse_complete, regime_location,
            surface_m2, loyer_hc_base, archive)
           VALUES ('BIEN-T', 'SOC-T', '1 rue Test', 'Vide', 42.0, 70000, 0)"""
    )
    conn.execute(
        """INSERT OR REPLACE INTO biens
           (id_bien, id_societe, adresse_complete, regime_location,
            surface_m2, loyer_hc_base, archive)
           VALUES ('BIEN-AUTRE', 'SOC-T', '2 rue Test', 'Vide', 35.0, 65000, 0)"""
    )
    conn.execute(
        """INSERT OR REPLACE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive)
           VALUES ('LOC-T', 'BIEN-T', 'locataire T.', 'Actif', 0)"""
    )
    conn.execute(
        """INSERT OR REPLACE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive)
           VALUES ('LOC-AUTRE', 'BIEN-AUTRE', 'locataire test autre', 'Actif', 0)"""
    )

def _doc(conn, id_doc, type_document, *, type_entite="", id_entite="",
         nom=None, chemin="", chemin_abs="", hash_md5=None):
    nom = nom or f"{id_doc}.pdf"
    conn.execute(
        """INSERT OR REPLACE INTO documents
           (id_document, type_entite, id_entite, type_document, nom_fichier,
            nom_affiche, chemin_fichier, chemin_fichier_absolu, hash_md5,
            date_emission, statut, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '2026-01-01', 'Valide', 0)""",
        (id_doc, type_entite, id_entite, type_document, nom, nom, chemin, chemin_abs, hash_md5),
    )

def _ids(groupe):
    return {d["id_document"] for d in groupe["items"]}

def _groupe(controle, code):
    return next(g for g in controle["groupes"] if g["code"] == code)

def _seed_relationnel_complet(db_path):
    conn = sqlite3.connect(db_path)
    try:

        conn.execute("DROP INDEX IF EXISTS idx_docs_md5_unique")
        _insert_base(conn)

        _doc(conn, "DOC-DIRECT-LOC", "attestation_assurance", chemin="loc.pdf")
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-DIRECT-LOC', 'LOC-T')"
        )

        _doc(conn, "DOC-DIRECT-BIEN", "diagnostic_dpe", chemin="bien.pdf")
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES ('DOC-DIRECT-BIEN', 'BIEN-T', 'direct')"
        )

        _doc(conn, "DOC-BIEN-ORPHELIN", "bail", chemin="bail-orphelin.pdf")
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES ('DOC-BIEN-ORPHELIN', 'BIEN-T', 'direct')"
        )

        _doc(conn, "DOC-LOC-ORPHELIN", "caution", chemin="caution.pdf")
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-LOC-ORPHELIN', 'LOC-T')"
        )

        _doc(conn, "DOC-LEG-LOC", "quittance_loyer", type_entite="locataire", id_entite="LOC-T", chemin="legacy-loc.pdf")
        _doc(conn, "DOC-LEG-BIEN", "diagnostic", type_entite="bien", id_entite="BIEN-T", chemin="legacy-bien.pdf")
        conn.execute(
            """INSERT INTO documents_locataire
               (id_locataire, categorie, nom_fichier, chemin_fichier, date_ajout, archive)
               VALUES ('LOC-T', 'bail', 'legacy-dl-bail.pdf', 'legacy/dl.pdf', '2026-01-01', 0)"""
        )

        _doc(conn, "DOC-INCOH-LOC", "bail", chemin="incoh.pdf")
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-INCOH-LOC', 'LOC-T')"
        )
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES ('DOC-INCOH-LOC', 'BIEN-AUTRE', 'direct')"
        )

        _doc(conn, "DOC-INCOH-BIEN", "bail", chemin="incoh-bien.pdf")
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES ('DOC-INCOH-BIEN', 'BIEN-T', 'direct')"
        )
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-INCOH-BIEN', 'LOC-AUTRE')"
        )

        conn.execute(
            """INSERT INTO baux
               (id_locataire, version, statut, date_debut, chemin_fichier)
               VALUES ('LOC-T', 1, 'Signe', '2026-01-01', 'baux/bail-signe.pdf')"""
        )
        _doc(conn, "DOC-BAIL", "bail", nom="bail-signe.pdf", chemin="uploads/bail-signe.pdf")
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-BAIL', 'LOC-T')"
        )
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES ('DOC-BAIL', 'BIEN-T', 'direct')"
        )

        _doc(conn, "DOC-DOUBLON-A", "bail", nom="doublon.pdf", chemin="doublon-a.pdf", hash_md5="hash-p1")
        _doc(conn, "DOC-DOUBLON-B", "bail", nom="doublon.pdf", chemin="doublon-b.pdf", hash_md5="hash-p1")
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-DOUBLON-A', 'LOC-T')"
        )
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-DOUBLON-B', 'LOC-T')"
        )

        conn.commit()
    finally:
        conn.close()

def test_service_classe_direct_indirect_legacy_et_orphelins(db_test):
    from services.controle_relationnel_documents import construire_controle_relationnel_locataire

    _seed_relationnel_complet(db_test)

    controle = construire_controle_relationnel_locataire("LOC-T")

    assert "DOC-DIRECT-LOC" in _ids(_groupe(controle, "direct_locataire"))
    assert "DOC-DIRECT-BIEN" in _ids(_groupe(controle, "direct_bien"))
    assert "DOC-BIEN-ORPHELIN" in _ids(_groupe(controle, "indirect_locataire_par_bien"))
    assert "DOC-LOC-ORPHELIN" in _ids(_groupe(controle, "indirect_bien_par_locataire"))

    legacy_ids = _ids(_groupe(controle, "legacy"))
    assert {"DOC-LEG-LOC", "DOC-LEG-BIEN", "DL-1"}.issubset(legacy_ids)

    orphelins_ids = _ids(_groupe(controle, "orphelins_utiles"))
    assert "DOC-BIEN-ORPHELIN" in orphelins_ids
    assert "DOC-LOC-ORPHELIN" in orphelins_ids
    assert any("deductible" in (d["tags_relation"] or []) for d in _groupe(controle, "orphelins_utiles")["items"])

def test_service_detecte_incoherences_et_doublons(db_test):
    from services.controle_relationnel_documents import construire_controle_relationnel_locataire

    _seed_relationnel_complet(db_test)

    controle = construire_controle_relationnel_locataire("LOC-T")
    codes = {i["code"] for i in controle["incoherences"]}

    assert "locataire_autre_bien" in codes
    assert "bien_autre_locataire" in codes
    assert "doublon_hash" in codes
    assert "doublon_nom" in codes

def test_service_rapproche_bail_metier_et_document_bail(db_test):
    from services.controle_relationnel_documents import construire_controle_relationnel_locataire

    _seed_relationnel_complet(db_test)

    controle = construire_controle_relationnel_locataire("LOC-T")

    assert controle["bail_metier"]["baux"]
    assert any(d["id_document"] == "DOC-BAIL" for d in controle["bail_metier"]["documents_bail"])
    assert any(c["id_document"] == "DOC-BAIL" for c in controle["bail_metier"]["correspondances"])
    assert "bail_fichier_sans_document_correspondant" not in {i["code"] for i in controle["incoherences"]}

def test_service_signale_bail_metier_fichier_sans_document_bail(db_test):
    from services.controle_relationnel_documents import construire_controle_relationnel_locataire

    conn = sqlite3.connect(db_test)
    try:
        _insert_base(conn)
        conn.execute(
            """INSERT INTO baux
               (id_locataire, version, statut, date_debut, chemin_fichier)
               VALUES ('LOC-T', 1, 'Signe', '2026-01-01', 'baux/bail-signe.pdf')"""
        )
        conn.commit()
    finally:
        conn.close()

    controle = construire_controle_relationnel_locataire("LOC-T")

    assert "bail_fichier_sans_document_correspondant" in {i["code"] for i in controle["incoherences"]}

def test_service_signale_bail_metier_document_bail_non_correspondant(db_test):
    from services.controle_relationnel_documents import construire_controle_relationnel_locataire

    conn = sqlite3.connect(db_test)
    try:
        _insert_base(conn)
        conn.execute(
            """INSERT INTO baux
               (id_locataire, version, statut, date_debut, chemin_fichier)
               VALUES ('LOC-T', 1, 'Signe', '2026-01-01', 'baux/bail-signe.pdf')"""
        )
        _doc(conn, "DOC-BAIL-AUTRE", "bail", nom="autre-bail.pdf", chemin="uploads/autre-bail.pdf")
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-BAIL-AUTRE', 'LOC-T')"
        )
        conn.commit()
    finally:
        conn.close()

    controle = construire_controle_relationnel_locataire("LOC-T")
    codes = {i["code"] for i in controle["incoherences"]}

    assert "bail_fichier_sans_document_correspondant" in codes
    assert "document_bail_non_rapproche" in codes

def test_service_verifie_chemins_relatifs_documents_et_baux(db_test, tmp_path, monkeypatch):
    import services.controle_relationnel_documents as controle_service

    app_dir = tmp_path / "Application_Gestion_Locative"
    upload_dir = app_dir / "uploads"
    (upload_dir / "docs").mkdir(parents=True)
    (upload_dir / "baux").mkdir()
    (upload_dir / "docs" / "existant.pdf").write_bytes(b"%PDF-1.4\n")
    (upload_dir / "baux" / "existant.pdf").write_bytes(b"%PDF-1.4\n")
    monkeypatch.setattr(controle_service, "BASE_DIR", str(app_dir))
    monkeypatch.setattr(controle_service, "UPLOAD_DIR", str(upload_dir))

    conn = sqlite3.connect(db_test)
    try:
        _insert_base(conn)
        _doc(conn, "DOC-REL-OK", "bail", chemin="docs/existant.pdf")
        _doc(conn, "DOC-REL-KO", "bail", chemin="docs/manquant.pdf")
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-REL-OK', 'LOC-T')"
        )
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-REL-KO', 'LOC-T')"
        )
        conn.execute(
            """INSERT INTO baux
               (id_locataire, version, statut, date_debut, chemin_fichier)
               VALUES ('LOC-T', 1, 'Signe', '2026-01-01', 'baux/existant.pdf')"""
        )
        id_bail_ok = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            """INSERT INTO baux
               (id_locataire, version, statut, date_debut, chemin_fichier)
               VALUES ('LOC-T', 2, 'Signe', '2027-01-01', 'baux/manquant.pdf')"""
        )
        id_bail_ko = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.commit()
    finally:
        conn.close()

    controle = controle_service.construire_controle_relationnel_locataire("LOC-T")

    docs_absents = {
        i["id_document"] for i in controle["incoherences"]
        if i["code"] == "fichier_document_absent"
    }
    baux_absents = {
        i["id_bail"] for i in controle["incoherences"]
        if i["code"] == "fichier_bail_absent"
    }
    assert "DOC-REL-OK" not in docs_absents
    assert "DOC-REL-KO" in docs_absents
    assert id_bail_ok not in baux_absents
    assert id_bail_ko in baux_absents

def test_detection_bien_autre_locataire_preserve_les_couples_locataire_bien(db_test, tmp_path, monkeypatch):
    import services.controle_relationnel_documents as controle_service

    fichier = tmp_path / "doc.pdf"
    fichier.write_bytes(b"%PDF-1.4\n")

    conn = sqlite3.connect(db_test)
    try:
        _insert_base(conn)
        conn.execute(
            """INSERT OR REPLACE INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive)
               VALUES ('LOC-MEME-BIEN', 'BIEN-T', 'locataire meme bien', 'Sorti', 0)"""
        )
        _doc(conn, "DOC-AMBIGU", "bail", chemin_abs=str(fichier))
        conn.execute(
            "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES ('DOC-AMBIGU', 'BIEN-T', 'direct')"
        )
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-AMBIGU', 'LOC-MEME-BIEN')"
        )
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-AMBIGU', 'LOC-AUTRE')"
        )
        conn.commit()
    finally:
        conn.close()

    doc = {
        "id_document": "DOC-AMBIGU",
        "groupe": "direct_bien",
        "type_document": "bail",
        "nom_fichier": "doc.pdf",
        "nom_affiche": "doc.pdf",
        "chemin_fichier_absolu": str(fichier),
        "locataires_lies": "LOC-MEME-BIEN,LOC-AUTRE",
        "biens_des_locataires_lies": "BIEN-AUTRE,BIEN-T",
    }

    incoherences = controle_service._detecter_incoherences(
        "LOC-T",
        "BIEN-T",
        [doc],
        [],
        {"documents_bail": [], "correspondances": []},
    )
    bien_autre_locataire = [i for i in incoherences if i["code"] == "bien_autre_locataire"]

    assert len(bien_autre_locataire) == 1
    assert "LOC-AUTRE" in bien_autre_locataire[0]["detail"]
    assert "LOC-MEME-BIEN" not in bien_autre_locataire[0]["detail"]

def test_service_signale_document_bail_sans_ligne_baux(db_test):
    from services.controle_relationnel_documents import construire_controle_relationnel_locataire

    conn = sqlite3.connect(db_test)
    try:
        _insert_base(conn)
        _doc(conn, "DOC-BAIL-SEUL", "bail", nom="bail-seul.pdf", chemin="bail-seul.pdf")
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-BAIL-SEUL', 'LOC-T')"
        )
        conn.commit()
    finally:
        conn.close()

    controle = construire_controle_relationnel_locataire("LOC-T")

    assert "document_bail_sans_ligne_baux" in {i["code"] for i in controle["incoherences"]}

def test_smoke_http_fiche_locataire_affiche_controle_relationnel(app_test, db_test):
    _seed_relationnel_complet(db_test)

    response = app_test.get("/locataires/LOC-T/modifier")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Controle relationnel documents" in html
    assert "Lies directement au locataire" in html
    assert "Indirects via le bien" in html
    assert "Legacy" in html
    assert "Orphelins utiles" in html
    assert "Bail metier" in html
