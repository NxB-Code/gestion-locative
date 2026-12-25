"""Documentation retirée de la version publique."""
import html as _html_lib
import re
import sqlite3
from pathlib import Path

import pytest

LOYER_HC = 60000
CHARGES = 18000
TOTAL = LOYER_HC + CHARGES

PIED_COMMERCIAL = "Bail commercial — Quittance délivrée gratuitement."
PIED_HABITATION = "Quittance délivrée gratuitement (article 21 de la loi n° 89-462 du 6 juillet 1989)."

def _texte(html):
    return _html_lib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))).strip()

def _seed(db_path, id_loc, type_lot=None, mode_bien='', mode_societe=None):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_7c2', 'SCI Sept C Deux')")
    if mode_societe:
        conn.execute("UPDATE societes SET mode_suivi_defaut = ? WHERE id_societe = 'soc_7c2'", (mode_societe,))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base, type_lot, mode_suivi_override)
           VALUES (?, 'soc_7c2', '1 rue Sept C', 42.0, ?, ?, ?, ?)""",
        (f"bien_{id_loc}", LOYER_HC, CHARGES, type_lot, mode_bien))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact,
                consentement_email, periodicite_quittance, statut_locataire,
                date_entree_bail, date_expiration_bail, loyer_hc_bail,
                charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES (?, ?, ?, 'c2@example.test', 1, 'Trimestrielle', 'Actif',
                   '2026-01-01', '2026-12-31', ?, ?, ?, ?)""",
        (id_loc, f"bien_{id_loc}", f"Locataire {id_loc}", LOYER_HC, CHARGES, LOYER_HC, LOYER_HC))
    conn.commit()
    conn.close()

def _flux(db_path, id_loc, mois, encaisse, statut):
    from db.loyers import calculer_solde_comptable
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                statut_paiement, type_document, numero_quittance, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, '2026-04-05', ?, ?, 'Quittance', ?, 0)""",
        (f"flx_{id_loc}_{mois}", mois, id_loc, LOYER_HC, CHARGES, TOTAL, encaisse,
         calculer_solde_comptable(TOTAL, encaisse), statut, f"Q-{mois}-{id_loc}"))
    conn.commit()
    conn.close()

@pytest.fixture
def semis(db_test):

    for loc, type_lot in (("c2_hab", "Appartement"), ("c2_com", "Local commercial")):
        _seed(db_test, loc, type_lot=type_lot)
        for mois in ("2026-04", "2026-05", "2026-06"):
            _flux(db_test, loc, mois, TOTAL, "Soldé")

    _seed(db_test, "c2_trou", type_lot="Appartement")
    _flux(db_test, "c2_trou", "2026-04", TOTAL, "Soldé")
    _flux(db_test, "c2_trou", "2026-06", TOTAL, "Soldé")

    _seed(db_test, "c2_recu", type_lot="Appartement")
    _flux(db_test, "c2_recu", "2026-04", 46800, "Partiel")
    _flux(db_test, "c2_recu", "2026-06", TOTAL, "Soldé")
    return db_test

def _page(client, id_loc):
    r = client.get(f"/quittances/trimestrielle/{id_loc}?annee=2026&trimestre=2")
    assert r.status_code == 200
    return r.get_data(as_text=True)

def _html_du_pdf(client, monkeypatch, id_loc):
    import pdf_service
    prises = []
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: prises.append(html) or b"%PDF-1.4\n% 7c2")
    r = client.get(f"/quittances/trimestrielle/{id_loc}/pdf?annee=2026&trimestre=2")
    assert r.status_code == 200 and len(prises) == 1
    return prises[0]

@pytest.mark.parametrize("id_loc", ["c2_trou", "c2_recu"], ids=["quittance", "recu"])
@pytest.mark.parametrize("suite", ["", "/pdf"], ids=["apercu", "pdf"])
def test_mois_sans_loyer_en_minuscule_dans_le_refus_du_trimestre(semis, app_test, id_loc, suite):
    """Documentation retirée de la version publique."""
    r = app_test.get(f"/quittances/trimestrielle/{id_loc}{suite}?annee=2026&trimestre=2", follow_redirects=True)
    texte = _texte(r.get_data(as_text=True))
    assert r.status_code == 200 and "aucun loyer pour mai 2026." in texte and "aucun loyer pour Mai 2026" not in texte

def test_annuelle_minuscule_a_l_impression_majuscule_dans_la_donnee(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_annuelle
    _seed(db_test, "c2_ann", type_lot="Appartement")
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE locataires SET date_entree_bail = '2024-01-01', date_expiration_bail = '2025-05-10', "
                 "renouvellement_tacite = 0 "
                 "WHERE id_locataire = 'c2_ann'")
    conn.commit()
    conn.close()
    for mois in ("2025-01", "2025-02", "2025-03", "2025-04"):
        _flux(db_test, "c2_ann", mois, TOTAL, "Soldé")
    _, data = get_quittance_annuelle("c2_ann", 2025)
    assert data["mois_sans_loyer"] == ["Mai 2025"]
    r = app_test.get("/quittances/annuelle/c2_ann?annee=2025")
    assert r.status_code == 200
    texte = _texte(r.get_data(as_text=True))
    assert "Ce document ne porte pas sur : mai 2025." in texte
    assert "Ce document ne porte pas sur : Mai 2025" not in texte

def test_pied_commercial_trimestrielle_apercu_et_pdf(semis, app_test, monkeypatch):
    for html in (_page(app_test, "c2_com"), _html_du_pdf(app_test, monkeypatch, "c2_com")):
        texte = _texte(html)
        assert PIED_COMMERCIAL in texte
        assert "89-462" not in texte

def test_pied_habitation_trimestrielle_inchange(semis, app_test, monkeypatch):
    for html in (_page(app_test, "c2_hab"), _html_du_pdf(app_test, monkeypatch, "c2_hab")):
        texte = _texte(html)
        assert PIED_HABITATION in texte
        assert "Code de commerce" not in texte

def test_infobulle_cloture_quittance_ou_recu_du_mois():
    from db.quittances_periodicite import INFOBULLE_DOCUMENT
    assert INFOBULLE_DOCUMENT == "Quittance ou reçu du mois"
    gabarit = (Path(__file__).resolve().parent.parent / "templates" / "cloture_mensuelle_directe.html").read_text(encoding="utf-8")
    assert "Document de paiement" not in gabarit
    assert gabarit.count("default('Quittance ou reçu du mois')") == 2

def _suivre(client, id_loc):
    r = client.get(f"/quittances/a-la-demande?id_locataire={id_loc}&type_periode=trimestrielle&format_doc=pdf",
                   follow_redirects=True)
    assert r.status_code == 200 and r.mimetype == "text/html"
    return r.get_data(as_text=True)

def test_refus_locataire_introuvable(semis, app_test):
    page = _suivre(app_test, "c2_inconnu")
    assert "Locataire introuvable." in page
    assert "Document de paiement" not in page

def test_refus_mode_de_suivi_du_bien(semis, app_test):
    _seed(semis, "c2_banque", type_lot="Appartement", mode_bien="suivi_bancaire")
    page = _suivre(app_test, "c2_banque")
    assert "Pas de quittance pour ce locataire : son bien est en « Suivi bancaire » (réglage du bien ou de sa société)." in page
    assert "Locataire introuvable." not in page

def test_refus_mode_de_suivi_defaut_de_la_societe(semis, app_test):
    conn = sqlite3.connect(semis)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, mode_suivi_defaut) VALUES ('soc_7c2v', 'SCI Veille', 'suivi_patrimonial_veille')")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base) VALUES ('bien_c2_veille', 'soc_7c2v', '2 rue Veille', 30.0, ?, ?)", (LOYER_HC, CHARGES))
    conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire, date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail) VALUES ('c2_veille', 'bien_c2_veille', 'Locataire c2_veille', 'Actif', '2026-01-01', '2026-12-31', ?, ?)", (LOYER_HC, CHARGES))
    conn.commit()
    conn.close()
    page = _suivre(app_test, "c2_veille")
    assert "Pas de quittance pour ce locataire : son bien est en « Suivi patrimonial / veille » (réglage du bien ou de sa société)." in page

def test_mode_locatif_n_est_pas_refuse(semis):
    from db.loyers import refus_quittance_a_la_demande
    assert refus_quittance_a_la_demande("c2_hab") is None

PIED_RECU_HABITATION = "Reçu délivré pour un paiement partiel (article 21 de la loi n° 89-462 du 6 juillet 1989)."
PIED_RECU_COMMERCIAL = "Reçu délivré pour un paiement partiel."

PIEDS = {
    ("hab", False): PIED_HABITATION,
    ("hab", True): PIED_RECU_HABITATION,
    ("com", False): PIED_COMMERCIAL,
    ("com", True): PIED_RECU_COMMERCIAL,
}

@pytest.fixture
def semis_pieds(db_test):
    """Documentation retirée de la version publique."""
    for type_lot, nom in (("Appartement", "hab"), ("Local commercial", "com")):
        for est_recu in (False, True):
            loc = f"c2b_{nom}_{'r' if est_recu else 'q'}"
            _seed(db_test, loc, type_lot=type_lot)
            _flux(db_test, loc, "2026-04", 46800 if est_recu else TOTAL, "Partiel" if est_recu else "Soldé")
            for mois in ("2026-05", "2026-06"):
                _flux(db_test, loc, mois, 0 if est_recu else TOTAL, "En attente" if est_recu else "Soldé")
    return db_test

def _html_du_pdf_mensuel(client, monkeypatch, id_transaction):
    import pdf_service
    prises = []
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: prises.append(html) or b"%PDF-1.4\n% 7c2b")
    r = client.get(f"/quittances/{id_transaction}/pdf")
    assert r.status_code == 200 and len(prises) == 1
    return prises[0]

def _verifier_pieds(texte, nom, est_recu):
    attendu = PIEDS[(nom, est_recu)]
    assert attendu in texte
    for autre, phrase in PIEDS.items():
        if autre != (nom, est_recu):
            assert phrase not in texte, f"pied de {autre} présent dans le document de {(nom, est_recu)}"
    if nom == "com" and est_recu:
        assert "89-462" not in texte

@pytest.mark.parametrize("nom", ["hab", "com"])
@pytest.mark.parametrize("est_recu", [False, True])
def test_pieds_trimestrielle_apercu_et_pdf(semis_pieds, app_test, monkeypatch, nom, est_recu):
    loc = f"c2b_{nom}_{'r' if est_recu else 'q'}"
    for html in (_page(app_test, loc), _html_du_pdf(app_test, monkeypatch, loc)):
        _verifier_pieds(_texte(html), nom, est_recu)

@pytest.mark.parametrize("nom", ["hab", "com"])
@pytest.mark.parametrize("est_recu", [False, True])
def test_pieds_mensuelle_pdf(semis_pieds, app_test, monkeypatch, nom, est_recu):
    loc = f"c2b_{nom}_{'r' if est_recu else 'q'}"
    html = _html_du_pdf_mensuel(app_test, monkeypatch, f"flx_{loc}_2026-04")
    _verifier_pieds(_texte(html), nom, est_recu)
