"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from pathlib import Path

import pytest

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
GABARIT = "locataire_sortie_bilan_pdf.html"

LOC = "loc_d1s2b"
DEPOT = 80000
DEDUCTION = 15000
MOTIF = "Remise en état de la cuisine"

SANS_ACCENT = [
    "Document etabli", "Bien loue", "Entree bail", "Trop-percu", "Total appele", "Total encaisse",
    "Credit en faveur", "Arriere d'ouverture", "Aucun flux financier enregistre", "Regularisation de charges",
    "Aucune regularisation", "Charges appelees", "Charges reelles", "Ecart brut", "Montant regul",
    "Depot de garantie", "Retenue loyers impayes", "Retenue degradations", "Montant a restituer",
    "Notes etat des lieux", "Montant estime a restituer", "Aucune restitution enregistree", "Synthese - Solde",
    "Majoration de retard a calculer", "periodes mensuelles", "synthese finale", "avant imputation du depot",
    "excedant le credit", "pas pu etre calcule", "en l'etat", "Compte solde<", "Le detail par mois",
]

def _texte(html):
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    return html_lib.unescape(texte).strip().replace("\xa0", " ").replace(" ", " ")

@pytest.fixture
def moteur_pdf(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    reel = pdf_service.html_vers_pdf
    moteur = pdf_service.get_pdf_engine()

    def espion(html):
        prises.append(html)
        return reel(html) if moteur else b"%PDF-1.4\n% DOC1S2B"
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: moteur or "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", espion)
    return prises

@pytest.fixture
def sortie(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_d1s2b', 'SCI D1S2B', 0)")
    conn.execute(
        "INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
        "VALUES ('bien_d1s2b', 'soc_d1s2b', '2 rue D1S2B', 40.0, 0)")
    conn.execute(
        "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, solde_ouverture) "
        "VALUES (?, 'Locataire D1S2B', 'bien_d1s2b', '2025-01-01', '2026-03-31', 'Sorti', 60000, 9871, ?, 0)",
        (LOC, DEPOT))

    conn.execute("INSERT OR IGNORE INTO flux_financiers (id_transaction, mois_facturation, id_locataire, archive) "
                 "VALUES ('ANNULE-d1s2b', '2026-03', ?, 1)", (LOC,))
    conn.commit()
    conn.close()
    return db_test

def _poster_depot(client, deduction=DEDUCTION, motif=MOTIF, statut="Restitué"):
    r = client.post(f"/dg/{LOC}", data={
        "montant_dg": f"{DEPOT / 100:.2f}", "deductions": f"{deduction / 100:.2f}", "motif_deductions": motif,
        "statut": statut, "date_remise_cles": "2026-03-31", "date_restitution": "2026-04-20",
        "jeton_restitution": "jeton-d1s2b",
    })
    assert r.status_code in (302, 303), r.status_code

def _ligne_en_base(db_test):
    conn = sqlite3.connect(db_test)
    try:
        return conn.execute("SELECT deductions, motif_deductions, montant_restitue FROM restitutions_dg "
                            "WHERE id_locataire = ?", (LOC,)).fetchall()
    finally:
        conn.close()

def _bilan_pdf(client, moteur_pdf):
    avant = len(moteur_pdf)
    r = client.get(f"/locataires/{LOC}/sortie/bilan/pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf", r.status_code
    assert len(moteur_pdf) == avant + 1
    return _texte(moteur_pdf[-1])

def test_deduction_saisie_a_l_ecran_du_depot_est_au_bilan(sortie, app_test, moteur_pdf):
    _poster_depot(app_test)
    assert _ligne_en_base(sortie) == [(DEDUCTION, MOTIF, DEPOT - DEDUCTION)]
    page = _bilan_pdf(app_test, moteur_pdf)

    assert "Dépôt de garantie" in page and "Montant DG initial" in page and "Montant à restituer" in page

    assert f"Déductions ({MOTIF}) - 150,00 €" in page
    assert page.index("Montant DG initial") < page.index("Déductions (") < page.index("Montant à restituer")

    assert "Montant à restituer 650,00 €" in page

def test_cle_deductions_de_retenues_dg_est_lue_en_base(sortie, app_test):
    from db.operations import calculer_solde_tout_compte
    _poster_depot(app_test)
    retenues = calculer_solde_tout_compte(LOC, "2026-03-31")["retenues_dg"]
    assert retenues["deductions"] == DEDUCTION == _ligne_en_base(sortie)[0][0]
    assert retenues["motif_deductions"] == MOTIF

def test_deduction_a_zero_pas_de_ligne(sortie, app_test, moteur_pdf):
    _poster_depot(app_test, deduction=0, motif="")
    page = _bilan_pdf(app_test, moteur_pdf)
    assert "Montant DG initial" in page and "Montant à restituer" in page
    assert "Déductions" not in page

def test_sans_restitution_enregistree_pas_de_ligne(sortie, app_test, moteur_pdf):
    page = _bilan_pdf(app_test, moteur_pdf)
    assert "Dépôt de garantie" in page and "Montant DG initial" in page
    assert "Montant estimé à restituer" in page
    assert "Déductions" not in page

def test_deduction_deja_ventilee_en_retenues_pas_de_doublon(sortie, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(sortie)
    conn.execute(
        "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, depot_initial, montant_restitue, montant_dg, "
        "deductions, motif_deductions, statut, retenue_degradations) VALUES ('r_d1s2b', ?, '2026-04-20', ?, ?, ?, ?, ?, 'Restitué', ?)",
        (LOC, DEPOT, DEPOT - DEDUCTION, DEPOT, DEDUCTION, MOTIF, DEDUCTION))
    conn.commit()
    conn.close()
    page = _bilan_pdf(app_test, moteur_pdf)
    assert "Retenue dégradations - 150,00 €" in page
    assert "Déductions" not in page

def test_deduction_non_ventilee_et_retenues_differentes_ligne_gardee_et_diagnostic(sortie, app_test, moteur_pdf):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(sortie)
    conn.execute(
        "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, depot_initial, montant_restitue, montant_dg, "
        "deductions, motif_deductions, statut, retenue_degradations) VALUES ('r_d1s2b', ?, '2026-04-20', ?, ?, ?, ?, ?, 'Restitué', ?)",
        (LOC, DEPOT, DEPOT - DEDUCTION, DEPOT, DEDUCTION, MOTIF, 5000))
    conn.commit()
    conn.close()
    page = _bilan_pdf(app_test, moteur_pdf)
    assert "Bilan à vérifier" in page

    assert "Retenue dégradations - 50,00 €" in page
    assert f"Autres déductions ({MOTIF}) - 100,00 €" in page

def test_rendu_avec_restitution_accentue(sortie, app_test, moteur_pdf):
    _poster_depot(app_test)
    brut = None
    page = _bilan_pdf(app_test, moteur_pdf)
    brut = moteur_pdf[-1]

    for attendu in ["Document établi le", "Bien loué", "Entrée bail", "Total appelé", "Total encaissé",
                    "Dépôt de garantie", "Montant à restituer", "Synthèse - Solde de tout compte"]:
        assert attendu in page, attendu
    for fragment in SANS_ACCENT:
        assert fragment not in brut, fragment

def test_rendu_sans_restitution_accentue(sortie, app_test, moteur_pdf):
    page = _bilan_pdf(app_test, moteur_pdf)
    brut = moteur_pdf[-1]
    for attendu in ["Document établi le", "Dépôt de garantie", "Montant estimé à restituer", "Synthèse - Solde de tout compte"]:
        assert attendu in page, attendu
    for fragment in SANS_ACCENT:
        assert fragment not in brut, fragment

def test_source_du_gabarit_sans_libelle_sans_accent():
    source = (TEMPLATES_DIR / GABARIT).read_text(encoding="utf-8")

    assert "Solde de tout compte" in source and "Code de vérification" in source
    hors_commentaires = re.sub(r"\{#.*?#\}", "", source, flags=re.S)
    for fragment in SANS_ACCENT:
        assert fragment not in hors_commentaires, fragment
    for fragment in ("Appele<", "Encaisse<", "Impute<", "a rembourser", "a restituer", "enregistree", "etabli"):
        assert fragment not in hors_commentaires, fragment

def test_fins_de_ligne_du_gabarit_preservees():
    octets = (TEMPLATES_DIR / GABARIT).read_bytes()
    assert b"\r" not in octets
