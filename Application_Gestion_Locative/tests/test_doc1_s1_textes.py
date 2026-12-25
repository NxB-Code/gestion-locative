"""Documentation retirée de la version publique."""
import html as html_lib
import io
import re
import sqlite3
from pathlib import Path

import pytest

from db.loyers import ajouter_paiement_detail, generer_flux_mensuels

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"

GABARITS_QR = [
    "avis_apercu.html",
    "dg_lettre_restitution.html",
    "dg_restitution_apercu.html",
    "locataire_sortie_bilan_pdf.html",
    "quittance_annuelle.html",
    "quittance_apercu.html",
    "quittance_pdf.html",
    "quittance_trimestrielle.html",
    "rapport_mensuel_pdf.html",
    "regularisation_decompte_locataire_pdf.html",
    "relance_pdf.html",
    "revision_lettre.html",
    "_export_dossier_synthese_pdf.html",
]

FORBIDDEN_FRAGMENTS = [
    "Code de verification",
    "Code recalcule",
    "QR authenticite",
    "QR d'authenticite",
    "l'authenticite",
    "pour verifier",
    "Document authentifie ",
    "Document authentifie<",
    "cette synthese",
]

LOYER, CHARGES = 60000, 4631
P = LOYER + CHARGES
LOC = "loc_doc1s1"
MOIS = ["2026-01", "2026-02", "2026-03"]

def _texte(html):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    return html_lib.unescape(texte).strip().replace("\xa0", " ").replace(" ", " ")

@pytest.mark.parametrize("nom", GABARITS_QR)
def test_gabarit_porte_code_de_verification_accentue(nom):
    source = (TEMPLATES_DIR / nom).read_text(encoding="utf-8")
    assert "Code de vérification" in source, nom
    for fragment in FORBIDDEN_FRAGMENTS:
        assert fragment not in source, (nom, fragment)

def test_pied_de_page_qr_commun_accentue():
    source = (TEMPLATES_DIR / "_qr_footer.html").read_text(encoding="utf-8")
    assert "Code de vérification" in source
    for fragment in FORBIDDEN_FRAGMENTS:
        assert fragment not in source, fragment

def test_route_verifier_rendu_accentue(app_test, monkeypatch):
    def faux_resultat(_token, _secret):
        return {
            "valide": True,
            "message": "Signature valide",
            "code_verification": "ABCD-1234-EF56-7890",
            "code_calcule": "ABCD-1234-EF56-7890",
            "emetteur": "Gestion Locative",
            "algorithme": "HMAC-SHA256-16",
            "correspondance_code": True,
            "donnees": {"type": "quittance"},
        }

    monkeypatch.setattr("pdf_service.verifier_authenticite", faux_resultat)
    r = app_test.get("/verifier/token-test")
    assert r.status_code == 200
    page = _texte(r.get_data(as_text=True))
    assert "Code de vérification" in page
    assert "Code recalculé" in page
    assert "Code de verification" not in page
    assert "Code recalcule" not in page
    assert "code de vérification affiché ici doit correspondre au code imprimé" in page
    assert "code de verification affiche" not in page
    assert "ABCD-1234-EF56-7890" in page

def test_accents_des_blocs_touches_en_source():
    synthese = (TEMPLATES_DIR / "_export_dossier_synthese_pdf.html").read_text(encoding="utf-8")
    assert "vérifier que cette synthèse vient du logiciel" in synthese
    assert "cette synthese" not in synthese
    verifier = (TEMPLATES_DIR / "verifier_document.html").read_text(encoding="utf-8")
    assert "code de vérification affiché ici doit correspondre au code imprimé" in verifier
    assert "code de verification affiche" not in verifier

def test_trace_docx_accentuee():
    from docx import Document
    from services.generation_bail import ajouter_trace_authenticite_docx

    doc = Document()
    code = ajouter_trace_authenticite_docx(
        doc, {"type": "bail", "id": "DOC1S1"}, base_url="http://localhost", secret_key="cle-test")
    assert code
    texte = "\n".join(p.text for p in doc.paragraphs)
    assert "Code de vérification : " + code in texte
    assert "Document authentifié par Gestion Locative." in texte
    assert "pour vérifier que ce document vient du logiciel." in texte
    assert "Code de verification" not in texte
    assert "authentifie " not in texte

@pytest.fixture
def moteur_pdf(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    reel = pdf_service.html_vers_pdf
    moteur = pdf_service.get_pdf_engine()

    def espion(html):
        prises.append(html)
        return reel(html) if moteur else b"%PDF-1.4\n% DOC1S1"
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: moteur or "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", espion)
    return prises

@pytest.fixture
def bien_zone_tendue(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
                 "VALUES ('soc_d1s1', 'SCI D1S1', 0)")
    conn.execute(
        "INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, zone_tendue, "
        "loyer_reference, loyer_reference_majore, archive) "
        "VALUES ('bien_d1s1', 'soc_d1s1', '1 rue D1S1', 40.0, 1, 2000, 2400, 0)")
    conn.execute(
        "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        "statut_locataire, loyer_hc_bail, charges_bail, solde_ouverture, email_contact, consentement_email) "
        "VALUES (?, 'Locataire D1S1', 'bien_d1s1', '2024-01-01', 'Actif', ?, ?, 0, 'd1s1@example.test', 1)",
        (LOC, LOYER, CHARGES))
    conn.commit()
    conn.close()
    for mois in MOIS:
        generer_flux_mensuels(mois)
    for mois in MOIS:
        ajouter_paiement_detail(f"Q-{mois}-{LOC}", f"{mois}-15", P, "Virement", "REF-D1S1", "",
                                autoriser_trop_percu=True, autoriser_date_future=True)
    return db_test

def _lire(client, moteur_pdf, url, pdf):
    if pdf:
        avant = len(moteur_pdf)
        r = client.get(url)
        assert r.status_code == 200 and r.mimetype == "application/pdf", (url, r.status_code)
        assert len(moteur_pdf) == avant + 1
        return _texte(moteur_pdf[-1])
    r = client.get(url)
    assert r.status_code == 200, (url, r.status_code)
    return _texte(r.get_data(as_text=True))

URLS_QUITTANCES = [
    (f"/quittances/Q-2026-01-{LOC}", False),
    (f"/quittances/Q-2026-01-{LOC}/pdf", True),
    (f"/quittances/trimestrielle/{LOC}?annee=2026&trimestre=1", False),
    (f"/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1", True),
]

@pytest.mark.parametrize("url,pdf", URLS_QUITTANCES)
def test_quittance_sans_loyer_de_reference(app_test, moteur_pdf, bien_zone_tendue, url, pdf):
    page = _lire(app_test, moteur_pdf, url, pdf)
    trimestrielle = url.startswith('/quittances/trimestrielle/')
    if (url.startswith('/quittances/Q-') and url.endswith('/pdf')) or trimestrielle:

        assert "Zone tendue" not in page, url
    else:
        assert "Zone tendue : oui" in page, url
    assert "Loyer de référence" not in page, url
    assert "Loyer de reference" not in page, url

    assert "Code de vérification" not in page, url
    assert "Code de verification" not in page, url
    assert "Code de verification" not in page, url

@pytest.mark.parametrize("nom", ["quittance_pdf.html", "quittance_apercu.html",
                                 "quittance_annuelle.html", "quittance_trimestrielle.html"])
def test_gabarit_quittance_sans_loyer_de_reference_et_garde_zone_tendue(nom):
    source = (TEMPLATES_DIR / nom).read_text(encoding="utf-8")
    assert "loyer_reference" not in source, nom
    assert "Loyer de référence" not in source, nom
    if nom in ("quittance_pdf.html", "quittance_trimestrielle.html"):

        assert "Zone tendue" not in source, nom
    else:
        assert "Zone tendue : oui" in source, nom
