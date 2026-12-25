"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from db.loyers import ajouter_paiement_detail, generer_flux_mensuels

SOC = "soc_7c1"
LOC_QUITTANCE = "loc_7c1q"
LOC_RECU = "loc_7c1r"
LOYER, CHARGES = 60000, 4631
TOTAL = LOYER + CHARGES

TEXTE_SCAN = "Scannez pour consulter les informations de ce document."

DOCUMENTS = [
    ("quittance_mensuelle_apercu", f"/quittances/Q-2026-01-{LOC_QUITTANCE}", False),
    ("quittance_mensuelle_pdf", f"/quittances/Q-2026-01-{LOC_QUITTANCE}/pdf", True),
    ("recu_mensuel_apercu", f"/quittances/Q-2026-04-{LOC_RECU}", False),
    ("recu_mensuel_pdf", f"/quittances/Q-2026-04-{LOC_RECU}/pdf", True),
    ("quittance_trimestrielle_apercu", f"/quittances/trimestrielle/{LOC_QUITTANCE}?annee=2026&trimestre=1", False),
    ("quittance_trimestrielle_pdf", f"/quittances/trimestrielle/{LOC_QUITTANCE}/pdf?annee=2026&trimestre=1", True),
    ("recu_trimestriel_apercu", f"/quittances/trimestrielle/{LOC_RECU}?annee=2026&trimestre=2", False),
    ("recu_trimestriel_pdf", f"/quittances/trimestrielle/{LOC_RECU}/pdf?annee=2026&trimestre=2", True),
]

def _texte(html):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    return html_lib.unescape(texte).strip().replace("\xa0", " ")

@pytest.fixture
def moteur_pdf(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    reel = pdf_service.html_vers_pdf
    moteur = pdf_service.get_pdf_engine()

    def espion(html):
        prises.append(html)
        return reel(html) if moteur else b"%PDF-1.4\n% 7C1"
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: moteur or "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", espion)
    return prises

@pytest.fixture
def espion_qr(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    recus = []
    reel = pdf_service.generer_qr_authenticite

    def espion(donnees, cle, base_url):
        recus.append(dict(donnees))
        return reel(donnees, cle, base_url)
    monkeypatch.setattr(pdf_service, "generer_qr_authenticite", espion)
    return recus

@pytest.fixture
def societe_neuve(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI Exemple', 0)", (SOC,))
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('bien_7c1q', ?, '1 rue Exemple', 40.0, 0)", (SOC,))
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('bien_7c1r', ?, '2 rue Exemple', 40.0, 0)", (SOC,))
    for id_loc, bien, nom in ((LOC_QUITTANCE, 'bien_7c1q', 'Locataire Exemple Q'), (LOC_RECU, 'bien_7c1r', 'Locataire Exemple R')):
        conn.execute(
            "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
            "statut_locataire, loyer_hc_bail, charges_bail, solde_ouverture, email_contact, consentement_email) "
            "VALUES (?, ?, ?, '2024-01-01', 'Actif', ?, ?, 0, 'exemple@example.test', 1)",
            (id_loc, nom, bien, LOYER, CHARGES))
    conn.commit()
    conn.close()
    for mois in ("2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"):
        generer_flux_mensuels(mois)
    for mois in ("2026-01", "2026-02", "2026-03"):

        for id_loc, ref in ((LOC_QUITTANCE, "REF-7C1Q"), (LOC_RECU, "REF-7C1R")):
            ajouter_paiement_detail(f"Q-{mois}-{id_loc}", f"{mois}-15", TOTAL, "Virement", ref, "",
                                    autoriser_trop_percu=True, autoriser_date_future=True)

    ajouter_paiement_detail(f"Q-2026-04-{LOC_RECU}", "2026-04-15", TOTAL // 2, "Virement", "REF-7C1R", "",
                            autoriser_trop_percu=True, autoriser_date_future=True)
    return db_test

def _page(client, moteur_pdf, url, pdf):
    """Documentation retirée de la version publique."""
    if pdf:
        avant = len(moteur_pdf)
        r = client.get(url)
        assert r.status_code == 200 and r.mimetype == "application/pdf", (url, r.status_code)
        assert len(moteur_pdf) == avant + 1
        return moteur_pdf[-1]
    r = client.get(url)
    assert r.status_code == 200, (url, r.status_code)
    return r.get_data(as_text=True)

def _cocher(valeur):
    from database import set_parametre
    set_parametre('quittance_qr', valeur, SOC)

@pytest.mark.parametrize("nom,url,pdf", DOCUMENTS, ids=[d[0] for d in DOCUMENTS])
def test_societe_neuve_aucun_qr_aucun_code_aucune_generation(app_test, moteur_pdf, espion_qr, societe_neuve, nom, url, pdf):

    page = _page(app_test, moteur_pdf, url, pdf)
    assert "data:image/png;base64," not in page, nom
    assert "Code de vérification" not in _texte(page), nom
    assert TEXTE_SCAN not in _texte(page), nom
    assert espion_qr == [], nom

@pytest.mark.parametrize("nom,url,pdf", DOCUMENTS, ids=[d[0] for d in DOCUMENTS])
def test_case_cochee_image_textes_code_et_phrase_du_pied(app_test, moteur_pdf, espion_qr, societe_neuve, nom, url, pdf):
    import pdf_service
    avant = _page(app_test, moteur_pdf, url, pdf)
    _cocher('1')
    page = _page(app_test, moteur_pdf, url, pdf)
    assert page.count("data:image/png;base64,") == 1, nom
    assert len(espion_qr) == 1, nom
    code = pdf_service.calculer_code_verification(espion_qr[0], app_test.application.secret_key)
    texte = _texte(page)
    assert TEXTE_SCAN in texte, nom
    assert f"Code de vérification : {code}" in texte, nom

    phrases_avant = re.findall(r'<p class="phrase-pied">.*?</p>', avant, re.S)
    phrases = re.findall(r'<p class="phrase-pied">.*?</p>', page, re.S)
    assert phrases == phrases_avant, nom
    if phrases and nom in ('quittance_mensuelle_apercu', 'recu_mensuel_apercu'):

        assert page.index('class="phrase-pied"') > page.index("</table>", page.index(TEXTE_SCAN)), nom
    elif phrases:

        assert page.index("data:image/png;base64,") < page.index('class="phrase-pied"') < page.index(TEXTE_SCAN), nom
    if pdf:
        assert re.search(r'<img src="data:image/png;base64,[^"]+"[^>]*width:1\.6cm; height:1\.6cm', page), nom

@pytest.mark.parametrize("nom,url,pdf", DOCUMENTS, ids=[d[0] for d in DOCUMENTS])
def test_cocher_ne_change_aucun_bloc_du_corps(app_test, moteur_pdf, espion_qr, societe_neuve, nom, url, pdf):
    import pdf_service
    decoche = _texte(_page(app_test, moteur_pdf, url, pdf))
    _cocher('1')
    page = _page(app_test, moteur_pdf, url, pdf)
    code = pdf_service.calculer_code_verification(espion_qr[-1], app_test.application.secret_key)
    coche = _texte(page).replace(TEXTE_SCAN, "").replace(f"Code de vérification : {code}", "")
    assert re.sub(r"\s+", " ", coche).strip() == re.sub(r"\s+", " ", decoche).strip(), nom

TITRES_RENDUS = {
    "quittance_mensuelle_apercu": "QUITTANCE DE LOYER",
    "quittance_mensuelle_pdf": "Quittance de loyer de janvier 2026",
    "recu_mensuel_apercu": "REÇU DE PAIEMENT PARTIEL",
    "recu_mensuel_pdf": "Reçu de paiement partiel d'avril 2026",
    "quittance_trimestrielle_apercu": "Quittance de loyer du 1T26",
    "quittance_trimestrielle_pdf": "Quittance de loyer du 1T26",
    "recu_trimestriel_apercu": "Reçu de paiement partiel du 2T26",
    "recu_trimestriel_pdf": "Reçu de paiement partiel du 2T26",
}

def _titre_rendu(page):
    m = re.search(r'<h1>(.*?)</h1>|<table class="bandeau">\s*<tr>\s*<td>(.*?)</td>', page, re.S)
    assert m, "aucun titre rendu"
    return html_lib.unescape(re.sub(r"\s+", " ", m.group(1) or m.group(2))).strip()

@pytest.mark.parametrize("nom,url,pdf", DOCUMENTS, ids=[d[0] for d in DOCUMENTS])
def test_titre_rendu_quittance_ou_recu(app_test, moteur_pdf, espion_qr, societe_neuve, nom, url, pdf):
    titre = _titre_rendu(_page(app_test, moteur_pdf, url, pdf))
    assert titre == TITRES_RENDUS[nom], (nom, titre)
    assert titre.lower().startswith("quittance") == nom.startswith("quittance"), (nom, titre)
    assert titre.lower().startswith("reçu") == nom.startswith("recu"), (nom, titre)
