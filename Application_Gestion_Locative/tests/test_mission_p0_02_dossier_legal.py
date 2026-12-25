"""Documentation retirée de la version publique."""
from __future__ import annotations

from datetime import date
import sqlite3

def _insert_base(conn, *, id_locataire="LOC-T", id_bien="BIEN-T",
                 loyer_bien=0, loyer_bail=100000, zone_tendue=1,
                 loyer_reference=80000, loyer_reference_majore=90000):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-T', 'SCI Test', 0)"
    )
    conn.execute(
        """INSERT OR REPLACE INTO biens
           (id_bien, id_societe, adresse_complete, usage_bien, regime_location,
            surface_m2, loyer_hc_base, zone_tendue, loyer_reference,
            loyer_reference_majore, complement_loyer, assurance_annuelle, archive)
           VALUES (?, 'SOC-T', '1 rue Test', 'habitation_nu', 'Vide',
                   42.5, ?, ?, ?, ?, 0, 12000, 0)""",
        (id_bien, loyer_bien, zone_tendue, loyer_reference, loyer_reference_majore),
    )
    conn.execute(
        """INSERT OR REPLACE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire,
            date_entree_bail, loyer_hc_bail, loyer_hc_indexe,
            assurance_nom, assurance_numero_contrat, assurance_date_fin,
            assurance_attestation_ok, date_attestation_assurance, archive)
           VALUES (?, ?, 'locataire T.', 'Actif', '2025-01-01', ?, 0,
                   '', '', '', 0, '', 0)""",
        (id_locataire, id_bien, loyer_bail),
    )

def _doc(conn, *, id_doc, type_document, type_entite="", id_entite="",
         nom="doc.pdf", notes="", date_expiration=""):
    conn.execute(
        """INSERT OR REPLACE INTO documents
           (id_document, type_entite, id_entite, type_document, nom_fichier,
            nom_affiche, notes, date_emission, date_expiration, statut, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, '2026-01-01', ?, 'Valide', 0)""",
        (id_doc, type_entite, id_entite, type_document, nom, nom, notes, date_expiration),
    )

def _item(dossier, code):
    return next(i for i in dossier["items"] if i["code"] == code)

def test_service_agrege_bail_direct_dpe_legacy_et_diagnostics_ambigus(db_test):
    from services.dossier_legal import construire_dossier_legal_minimum

    conn = sqlite3.connect(db_test)
    _insert_base(conn)
    conn.execute(
        """INSERT INTO baux
           (id_locataire, version, statut, date_signature, date_debut, chemin_fichier)
           VALUES ('LOC-T', 1, 'Signe', '2025-01-01', '2025-01-01', 'baux/locataire-t.pdf')"""
    )
    _doc(conn, id_doc="DOC-DPE-LEG", type_document="diagnostic_dpe",
         type_entite="bien", id_entite="BIEN-T", nom="dpe individuel.pdf")
    _doc(conn, id_doc="DOC-DPE-COPRO", type_document="dpe_copropriete",
         type_entite="bien", id_entite="BIEN-T", nom="dpe copropriete.pdf")
    _doc(conn, id_doc="DOC-GEN", type_document="Document technique",
         type_entite="bien", id_entite="BIEN-T", nom="diagnostics generiques.pdf")
    _doc(conn, id_doc="DOC-PNO", type_document="Contrat assurance PNO",
         type_entite="assurance", id_entite="BIEN-T", nom="pno.pdf")
    conn.commit()
    conn.close()

    dossier = construire_dossier_legal_minimum("LOC-T", aujourd_hui=date(2026, 4, 30))

    assert _item(dossier, "bail_signe")["statut"] == "present"
    assert _item(dossier, "edl_entree")["statut"] == "manquant"
    assert _item(dossier, "dpe_individuel")["statut"] == "deductible"
    assert _item(dossier, "dpe_individuel")["statut_preuve"] == "incertain"
    assert _item(dossier, "dpe_copropriete")["statut"] == "a_verifier"
    assert _item(dossier, "ddt_diagnostics")["statut"] == "a_verifier"
    assert _item(dossier, "assurance_pno")["statut"] == "a_verifier"

def test_service_reconnait_documents_directs_locataire_et_echeance_assurance(db_test):
    from services.dossier_legal import construire_dossier_legal_minimum

    conn = sqlite3.connect(db_test)
    _insert_base(conn)
    conn.execute(
        """UPDATE locataires
              SET assurance_nom='Assureur test',
                  assurance_numero_contrat='MRH-1',
                  assurance_date_fin='2026-04-30',
                  assurance_attestation_ok=1,
                  date_attestation_assurance='2026-04-30'
            WHERE id_locataire='LOC-T'"""
    )
    _doc(conn, id_doc="DOC-EDL", type_document="Etat des lieux entree", nom="edl entree.pdf")
    _doc(conn, id_doc="DOC-MRH", type_document="Attestation assurance MRH", nom="mrh.pdf")
    conn.execute("INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-EDL', 'LOC-T')")
    conn.execute("INSERT INTO document_locataires (id_document, id_locataire) VALUES ('DOC-MRH', 'LOC-T')")
    conn.commit()
    conn.close()

    dossier = construire_dossier_legal_minimum("LOC-T", aujourd_hui=date(2026, 4, 30))

    assert _item(dossier, "edl_entree")["statut"] == "present"
    assurance = _item(dossier, "assurance_locataire")
    assert assurance["statut"] == "a_demander_plus_tard"
    assert assurance["details"]["date_fin"] == "2026-04-30"

def test_assurance_mrh_valide_future_passe_presente_sans_checkbox_fiche(db_test):
    from services.dossier_legal import construire_dossier_legal_minimum

    conn = sqlite3.connect(db_test)
    _insert_base(conn)
    _doc(
        conn,
        id_doc="DOC-MRH-FUTUR",
        type_document="Attestation assurance MRH",
        type_entite="locataire",
        id_entite="LOC-T",
        nom="attestation mrh future.pdf",
        date_expiration="2027-04-01",
    )
    conn.commit()
    conn.close()

    dossier = construire_dossier_legal_minimum("LOC-T", aujourd_hui=date(2026, 5, 8))

    assurance = _item(dossier, "assurance_locataire")
    assert assurance["statut"] == "present"
    assert assurance["details"]["date_fin"] == "2027-04-01"

def test_service_reconnait_documents_locataire_legacy_et_absents_sans_crash(db_test):
    from services.dossier_legal import construire_dossier_legal_minimum

    conn = sqlite3.connect(db_test)
    _insert_base(conn, id_bien="")
    conn.execute(
        """INSERT INTO documents_locataire
           (id_locataire, categorie, nom_fichier, chemin_fichier, date_ajout, archive)
           VALUES ('LOC-T', 'bail', 'bail legacy.pdf', 'legacy/bail.pdf', '2026-01-01', 0)"""
    )
    conn.commit()
    conn.close()

    dossier = construire_dossier_legal_minimum("LOC-T", aujourd_hui=date(2026, 4, 30))

    assert dossier["bien"] is None
    assert _item(dossier, "bail_signe")["statut"] == "deductible"
    assert _item(dossier, "zone_tendue")["statut"] == "a_verifier"
    assert _item(dossier, "zone_tendue")["statut_preuve"] == "non_evaluable"
    assert _item(dossier, "encadrement_loyer")["statut"] == "a_verifier"
    assert _item(dossier, "encadrement_loyer")["statut_preuve"] == "non_evaluable"
    assert dossier["score"]["total"] == 10

def test_encadrement_utilise_loyer_bail_si_loyer_bien_vide(db_test):
    from services.dossier_legal import construire_dossier_legal_minimum

    conn = sqlite3.connect(db_test)
    _insert_base(conn, loyer_bien=0, loyer_bail=100000,
                 loyer_reference=80000, loyer_reference_majore=90000)
    conn.commit()
    conn.close()

    dossier = construire_dossier_legal_minimum("LOC-T", aujourd_hui=date(2026, 4, 30))
    encadrement = _item(dossier, "encadrement_loyer")

    assert encadrement["statut"] == "a_verifier"
    assert encadrement["details"]["loyer_compare"] == 100000
    assert encadrement["details"]["loyer_max_legal"] == 90000
    assert encadrement["details"]["depassement"] == 10000

def test_dossier_legal_trie_par_utilite_et_ajoute_actions(db_test):
    from services.dossier_legal import construire_dossier_legal_minimum

    conn = sqlite3.connect(db_test)
    _insert_base(conn)
    _doc(conn, id_doc="DOC-DPE-LEG", type_document="diagnostic_dpe",
         type_entite="bien", id_entite="BIEN-T", nom="dpe individuel.pdf")
    conn.commit()
    conn.close()

    dossier = construire_dossier_legal_minimum("LOC-T", aujourd_hui=date(2026, 4, 30))
    ordre = {"manquant": 0, "a_verifier": 1, "a_demander_plus_tard": 2,
             "present": 3, "deductible": 3}
    statuts = [item["statut"] for item in dossier["items"]]

    assert statuts == sorted(statuts, key=lambda s: ordre[s])
    assert any(
        action["label"] == "Ajouter le document"
        for item in dossier["items"] if item["statut"] == "manquant"
        for action in item["actions"]
    )
    assert any(
        action["label"] == "Corriger la fiche"
        for item in dossier["items"] if item["statut"] == "a_verifier"
        for action in item["actions"]
    )
    assert any(
        action["label"] == "Associer un document existant"
        for item in dossier["items"] if item["statut"] == "deductible"
        for action in item["actions"]
    )

def test_smoke_http_route_dossier_legal(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _insert_base(conn)
    _doc(conn, id_doc="DOC-DPE-LEG", type_document="diagnostic_dpe",
         type_entite="bien", id_entite="BIEN-T", nom="dpe individuel.pdf")
    conn.commit()
    conn.close()

    response = app_test.get("/locataires/LOC-T/dossier-legal")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Dossier legal minimum" in html
    assert "Present" in html
    assert "Incertain" in html
    assert "Non evaluable" in html
    assert "Manquant" in html
    assert "Actions" in html
