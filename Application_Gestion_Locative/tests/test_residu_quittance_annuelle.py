"""Documentation retirée de la version publique."""
import sqlite3
from pathlib import Path

from db.loyers import calculer_solde_comptable, get_quittance_annuelle

def _seed_locataire_annuelle(
    db_path,
    id_locataire="loc_ann_01",
    id_bien="bien_ann_01",
    id_societe="soc_ann_01",
):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        (id_societe, "SCI Annuelle"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2,
                loyer_hc_base, charges_base)
           VALUES (?, ?, '1 rue Annuelle', 42.0, 70000, 10000)""",
        (id_bien, id_societe),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact,
                consentement_email, periodicite_quittance, statut_locataire,
                date_entree_bail, date_expiration_bail, loyer_hc_bail,
                charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES (?, ?, 'Locataire Annuel', 'annuel@example.test',
                   1, 'Annuelle', 'Actif',
                   '2024-01-01', '2030-12-31', 70000,
                   10000, 70000, 70000)""",
        (id_locataire, id_bien),
    )
    conn.commit()
    conn.close()

def _insert_flux(db_path, id_transaction, id_locataire, mois, loyer, charges,
                 total_encaisse, statut, report=0):
    total_appele = loyer + charges + report
    solde = calculer_solde_comptable(total_appele, total_encaisse)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                report_mois_precedent, statut_paiement, type_document,
                numero_quittance, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Quittance', ?, 0)""",
        (id_transaction, mois, id_locataire, loyer, charges, total_appele,
         total_encaisse, f"{mois}-05", solde, report, statut,
         f"Q-{mois}-{id_transaction}"),
    )
    conn.commit()
    conn.close()

def _compter_journal_audit(db_path):
    conn = sqlite3.connect(db_path)
    n = conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0]
    conn.close()
    return n

def test_apercu_annuelle_3_mois_soldes_200(app_test, db_test):
    _seed_locataire_annuelle(db_test)
    for mois in ("2026-01", "2026-02", "2026-03"):
        _insert_flux(db_test, f"flx_ann01_{mois}", "loc_ann_01", mois,
                     70000, 10000, 80000, "Soldé")

    r = app_test.get("/quittances/annuelle/loc_ann_01?annee=2026")

    assert r.status_code == 200
    assert "Année 2026".encode("utf-8") in r.data
    assert b"QUITTANCE DE LOYER" in r.data

def test_apercu_annuelle_mois_partiel_recu_partiels(app_test, db_test):
    _seed_locataire_annuelle(
        db_test, id_locataire="loc_ann_02", id_bien="bien_ann_02", id_societe="soc_ann_02",
    )
    _insert_flux(db_test, "flx_ann02_01", "loc_ann_02", "2026-01", 70000, 10000, 80000, "Soldé")
    _insert_flux(db_test, "flx_ann02_02", "loc_ann_02", "2026-02", 70000, 10000, 50000, "Partiel")

    r = app_test.get("/quittances/annuelle/loc_ann_02?annee=2026")

    assert r.status_code == 200
    assert "REÇU DE PAIEMENTS PARTIELS".encode() in r.data

    assert "Reçu de paiements partiels".encode("utf-8") in r.data

def test_apercu_annuelle_locataire_inconnu_404(app_test, db_test):
    r = app_test.get("/quittances/annuelle/LOC-ANN-INEXISTANT?annee=2026")
    assert r.status_code == 404

def test_apercu_annuelle_sans_flux_redirige_sans_casser(app_test, db_test):
    _seed_locataire_annuelle(
        db_test, id_locataire="loc_ann_04", id_bien="bien_ann_04", id_societe="soc_ann_04",
    )

    r = app_test.get("/quittances/annuelle/loc_ann_04?annee=2026")
    assert r.status_code == 302

    r_suivi = app_test.get(
        "/quittances/annuelle/loc_ann_04?annee=2026", follow_redirects=True,
    )
    assert r_suivi.status_code == 200

def test_pdf_annuelle_nominal_200_et_nom_fichier(app_test, db_test, monkeypatch):
    _seed_locataire_annuelle(
        db_test, id_locataire="loc_ann_05", id_bien="bien_ann_05", id_societe="soc_ann_05",
    )
    _insert_flux(db_test, "flx_ann05_01", "loc_ann_05", "2026-01", 70000, 10000, 80000, "Soldé")

    import pdf_service
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: b"%PDF-1.4\n% Annuelle")

    r = app_test.get("/quittances/annuelle/loc_ann_05/pdf?annee=2026")

    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    assert "Quittance_Annuelle_loc_ann_05_2026.pdf" in r.headers.get("Content-Disposition", "")

def test_pdf_annuelle_journalise_source_et_type_document(app_test, db_test, monkeypatch):
    _seed_locataire_annuelle(
        db_test, id_locataire="loc_ann_06", id_bien="bien_ann_06", id_societe="soc_ann_06",
    )
    _insert_flux(db_test, "flx_ann06_01", "loc_ann_06", "2026-01", 70000, 10000, 80000, "Soldé")

    import pdf_service
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: b"%PDF-1.4\n% Annuelle")

    avant = _compter_journal_audit(db_test)
    r = app_test.get("/quittances/annuelle/loc_ann_06/pdf?annee=2026")
    apres = _compter_journal_audit(db_test)

    assert r.status_code == 200
    assert apres == avant + 1, "un document reellement produit doit ecrire exactement 1 ligne d'audit"

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    trace = conn.execute(
        """SELECT * FROM journal_audit
           WHERE type_action = 'generation_pdf' AND entite_id = ?
           ORDER BY id_action DESC LIMIT 1""",
        ("loc_ann_06",),
    ).fetchone()
    conn.close()

    assert trace is not None
    assert "source=quittance_annuelle" in trace["description"]
    assert "type_document=" in trace["description"]

def test_template_annuel_ne_reference_jamais_data_trimestre():
    template = Path(__file__).resolve().parent.parent / "templates" / "quittance_annuelle.html"
    contenu = template.read_text(encoding="utf-8")

    assert "data['trimestre']" not in contenu
    assert 'data["trimestre"]' not in contenu
    assert "data.trimestre" not in contenu
    assert "data.get('trimestre'" not in contenu
    assert 'data.get("trimestre"' not in contenu

def test_agregats_annuels_au_centime(db_test):
    _seed_locataire_annuelle(
        db_test, id_locataire="loc_ann_08", id_bien="bien_ann_08", id_societe="soc_ann_08",
    )
    _insert_flux(db_test, "flx_ann08_01", "loc_ann_08", "2026-01", 70000, 10000, 80000, "Soldé")
    _insert_flux(db_test, "flx_ann08_02", "loc_ann_08", "2026-02", 70000, 10000, 80000, "Soldé")
    _insert_flux(db_test, "flx_ann08_03", "loc_ann_08", "2026-03", 70000, 10000, 50000, "Partiel")

    loc, data = get_quittance_annuelle("loc_ann_08", 2026)

    assert loc is not None and data is not None
    assert data["total"]["loyer_hc"] == 210000
    assert data["total"]["charges"] == 30000
    assert data["total"]["appele"] == 240000
    assert data["total"]["encaisse"] == 210000
    assert data["total"]["document_paiement"]["solde_compte"] == 30000
