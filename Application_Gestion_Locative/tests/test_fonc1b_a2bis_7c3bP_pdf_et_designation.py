"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from db.loyers import ajouter_paiement_detail, generer_flux_mensuels

SOC = "soc_7c3bP"
LOYER, CHARGES = 60000, 4631
TOTAL = LOYER + CHARGES
LONG = "Bâtiment B, escalier 3, deuxième étage, porte gauche, lot 214"

CAS_DESIGNATION = [
    ("court", "Appartement", "12", "Appartement n° 12"),
    ("long", "Local commercial", LONG, f"Local commercial — {LONG}"),
    ("court_espace", "Appartement", "A 12", "Appartement — A 12"),
    ("onze", "Appartement", "ABCDEFGHIJK", "Appartement — ABCDEFGHIJK"),
    ("dix", "Appartement", "ABCDEFGHIJ", "Appartement n° ABCDEFGHIJ"),
]

def _texte(html):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    return html_lib.unescape(texte).strip().replace("\xa0", " ")

@pytest.fixture
def semis(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI Exemple Patrimoine', 0)", (SOC,))
    conn.execute("UPDATE societes SET forme_juridique='SCI', capital_social=150000, adresse_siege='12 avenue de l''Exemple, "
                 "99100 Ville-Exemple', representant_legal='Prénom Nom Exemple' WHERE id_societe=?", (SOC,))
    cles = [("base", "Appartement", "12")] + [(c, t, n) for c, t, n, _ in CAS_DESIGNATION]
    for cle, type_lot, numero in cles:
        loc = f"loc_7c3bP_{cle}"
        conn.execute(
            "INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, numero_lot, archive) "
            "VALUES (?, ?, '21 rue de l''Exemple, 99100 Ville-E', 40.0, ?, ?, 0)", (f"bien_{loc}", SOC, type_lot, numero))
        conn.execute(
            "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
            "loyer_hc_bail, charges_bail, solde_ouverture) VALUES (?, 'Locataire Exemple', ?, '2024-01-01', 'Actif', ?, ?, 0)",
            (loc, f"bien_{loc}", LOYER, CHARGES))
    conn.commit()
    conn.close()
    for mois in ("2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"):
        generer_flux_mensuels(mois)
    for cle, _, _ in cles:
        ajouter_paiement_detail(f"Q-2026-01-loc_7c3bP_{cle}", "2026-01-15", TOTAL, "Virement", "REF-7C3BP", "",
                                autoriser_trop_percu=True, autoriser_date_future=True)
    return db_test

@pytest.fixture
def moteur_faux(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []

    def faux(html):
        prises.append(html)
        return b"%PDF-1.4 faux"
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "faux")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", faux)
    return prises

def test_apercu_mensuel_aucun_sans_lien_pdf(app_test, moteur_faux, semis):

    loc = "loc_7c3bP_base"
    id_flux = f"Q-2026-03-{loc}"
    r = app_test.get(f"/quittances/{id_flux}")
    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert 'id="aucun-document"' in page, "l'aperçu du mois « aucun » n'est pas la page attendue"
    assert "Imprimer" not in page, "aucun document à émettre : pas de bouton « Imprimer » (REPET-2 TVA)"
    assert app_test.get(f"/quittances/{id_flux}/pdf").status_code == 404, "le mois n'est pas « aucun »"
    assert f"/quittances/{id_flux}/pdf" not in page, "lien vers la route PDF d'un document « aucun »"
    assert "Telecharger PDF" not in page

def test_apercu_mensuel_quittance_garde_son_lien_pdf(app_test, moteur_faux, semis):
    loc = "loc_7c3bP_base"
    id_flux = f"Q-2026-01-{loc}"
    page = app_test.get(f"/quittances/{id_flux}").get_data(as_text=True)
    assert f"/quittances/{id_flux}/pdf" in page
    r = app_test.get(f"/quittances/{id_flux}/pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf"

def test_apercu_trimestriel_aucun_sans_lien_pdf(app_test, moteur_faux, semis):
    loc = "loc_7c3bP_base"
    r = app_test.get(f"/quittances/trimestrielle/{loc}?annee=2026&trimestre=2")
    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert "Imprimer" in page
    assert app_test.get(f"/quittances/trimestrielle/{loc}/pdf?annee=2026&trimestre=2").status_code == 302, "le trimestre n'est pas « aucun »"
    assert f"/quittances/trimestrielle/{loc}/pdf" not in page, "lien vers la route PDF d'un trimestre « aucun »"

def test_apercu_trimestriel_quittance_garde_son_lien_pdf(app_test, moteur_faux, semis):
    loc = "loc_7c3bP_base"
    page = app_test.get(f"/quittances/trimestrielle/{loc}?annee=2026&trimestre=1").get_data(as_text=True)
    assert f"/quittances/trimestrielle/{loc}/pdf" in page
    r = app_test.get(f"/quittances/trimestrielle/{loc}/pdf?annee=2026&trimestre=1")
    assert r.status_code == 200 and r.mimetype == "application/pdf"

@pytest.mark.parametrize("cle,type_lot,numero,attendu", CAS_DESIGNATION, ids=[c[0] for c in CAS_DESIGNATION])
@pytest.mark.parametrize("doc", ["mensuel", "trimestriel"])
def test_designation_du_bien(app_test, moteur_faux, semis, doc, cle, type_lot, numero, attendu):

    loc = f"loc_7c3bP_{cle}"
    url = (f"/quittances/Q-2026-01-{loc}/pdf" if doc == "mensuel"
           else f"/quittances/trimestrielle/{loc}/pdf?annee=2026&trimestre=1")
    avant = len(moteur_faux)
    r = app_test.get(url)
    assert r.status_code == 200, (url, r.status_code)
    assert len(moteur_faux) == avant + 1
    texte = _texte(moteur_faux[-1])
    assert attendu in texte, f"{doc}/{cle} : « {attendu} » absent"
    if "—" in attendu:
        assert "n° " + numero not in texte and f"{type_lot} n°" not in texte, f"{doc}/{cle} : « n° » imprimé avec la forme au tiret"
