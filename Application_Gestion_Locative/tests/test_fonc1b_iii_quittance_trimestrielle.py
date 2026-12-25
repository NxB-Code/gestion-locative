"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

from db.loyers import get_quittance_trimestrielle

LOYER = 63500
CHARGES = 18700

def _locataire(db_path, id_loc, *, date_entree='2024-01-01', date_expiration='2030-12-31', tacite=1):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_a2', 'SCI A2')")
    conn.execute(
        """INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base)
           VALUES (?, 'soc_a2', '1 rue A2', 42.0, ?, ?)""", (f"bien_{id_loc}", LOYER, CHARGES))
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact, consentement_email,
                periodicite_quittance, statut_locataire, date_entree_bail, date_expiration_bail,
                renouvellement_tacite, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES (?, ?, ?, 'a2@example.test', 1, 'Trimestrielle', 'Actif', ?, ?, ?, ?, ?, ?, ?)""",
        (id_loc, f"bien_{id_loc}", f"Locataire {id_loc}", date_entree, date_expiration, tacite,
         LOYER, CHARGES, LOYER, LOYER))
    conn.commit()
    conn.close()

def _flux(db_path, id_loc, mois, loyer, charges, encaisse=None):
    total = loyer + charges
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable, statut_paiement, type_document,
                numero_quittance, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 'Soldé', 'Quittance', ?, 0)""",
        (f"flx_{id_loc}_{mois}", mois, id_loc, loyer, charges, total, total if encaisse is None else encaisse,
         f"{mois}-05", f"Q-{mois}-{id_loc}"))
    conn.commit()
    conn.close()

def _texte(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()

def _page(client, id_loc, annee=2025, trimestre=1):
    r = client.get(f"/quittances/trimestrielle/{id_loc}?annee={annee}&trimestre={trimestre}")
    assert r.status_code == 200
    return r.get_data(as_text=True)

def _nom_pdf(client, monkeypatch, id_loc, annee=2025, trimestre=1):
    import pdf_service
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: b"%PDF-1.4\n% A2")
    r = client.get(f"/quittances/trimestrielle/{id_loc}/pdf?annee={annee}&trimestre={trimestre}")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    return re.search(r'filename="?([^";]+)"?', r.headers["Content-Disposition"]).group(1)

def _semer_trimestre_plein(db_path, id_loc, mois):
    for m in mois:
        _flux(db_path, id_loc, m, LOYER, CHARGES)

@pytest.mark.parametrize("annee, trimestre, attendu", [
    (2025, 1, "1T25 (janvier à mars 2025)"),
    (2025, 2, "2T25 (avril à juin 2025)"),
    (2025, 3, "3T25 (juillet à septembre 2025)"),
    (2025, 4, "4T25 (octobre à décembre 2025)"),
])
def test_libelle_du_trimestre(db_test, annee, trimestre, attendu):
    _locataire(db_test, "a2_lib")
    _semer_trimestre_plein(db_test, "a2_lib", [f"{annee}-{m:02d}" for m in range(3 * trimestre - 2, 3 * trimestre + 1)])
    _, data = get_quittance_trimestrielle("a2_lib", annee, trimestre)
    assert data["label"] == attendu

def test_titre_de_la_page_porte_le_libelle(db_test, app_test):
    _locataire(db_test, "a2_tit")
    _semer_trimestre_plein(db_test, "a2_tit", ["2025-01", "2025-02", "2025-03"])
    texte = _texte(_page(app_test, "a2_tit"))

    assert "Quittance de loyer du 1T25" in texte
    assert "Du 1er janvier au 31 mars 2025" in texte
    assert "0,00 € 2 466,00 € 2 466,00 € 2 466,00 € 0,00 €" in texte

def test_nom_du_pdf_quittance(db_test, app_test, monkeypatch):
    _locataire(db_test, "a2_pdf")
    _semer_trimestre_plein(db_test, "a2_pdf", ["2025-01", "2025-02", "2025-03"])
    assert _nom_pdf(app_test, monkeypatch, "a2_pdf") == "Quittance_1T25_a2_pdf.pdf"

def test_nom_du_pdf_recu(db_test, app_test, monkeypatch):
    _locataire(db_test, "a2_rec")
    _flux(db_test, "a2_rec", "2025-01", LOYER, CHARGES)
    _flux(db_test, "a2_rec", "2025-02", LOYER, CHARGES)
    _flux(db_test, "a2_rec", "2025-03", LOYER, CHARGES, encaisse=50000)
    assert _nom_pdf(app_test, monkeypatch, "a2_rec") == "Recu_1T25_a2_rec.pdf"

def test_entree_le_15_fevrier_mention_mois_barre_et_jours(db_test, app_test):
    _locataire(db_test, "a2_e15", date_entree="2025-02-15")
    _flux(db_test, "a2_e15", "2025-02", 31750, 9350)
    _flux(db_test, "a2_e15", "2025-03", LOYER, CHARGES)
    _, data = get_quittance_trimestrielle("a2_e15", 2025, 1)
    assert data["mention_debut_bail"] == "Bail commencé le 15/02/2025."
    assert data["mention_fin_bail"] == ""
    assert [m["mois"] for m in data["lignes_trimestre"] if m["hors_bail"]] == ["2025-01"]
    assert [m["jours"] for m in data["lignes_trimestre"]] == ["", "du 15 au 28 février : 14 jours sur 28", ""]
    assert data["total"]["appele"] == 123300 and data["total"]["nb_mois"] == 2
    assert data["mois_sans_loyer"] == []
    html = _page(app_test, "a2_e15")
    texte = _texte(html)
    assert "Bail commencé le 15/02/2025." in texte
    assert "du 15 au 28 février : 14 jours sur 28" in texte

    assert '<tr class="hors-bail"><td><em>Mois de janvier</em></td><td class="montant"><em>hors bail</em></td></tr>' in html
    assert "Ce document ne porte pas sur" not in texte

def test_mois_hors_bail_grise_barre_sans_montant(db_test, app_test):
    _locataire(db_test, "a2_ghb", date_entree="2025-02-15")
    _flux(db_test, "a2_ghb", "2025-02", 31750, 9350)
    _flux(db_test, "a2_ghb", "2025-03", LOYER, CHARGES)
    html = _page(app_test, "a2_ghb")
    ligne = re.search(r'<tr class="hors-bail"[^>]*>(.*?)</tr>', html, re.S)
    assert ligne, "ligne du mois hors bail absente"

    assert "line-through" not in ligne.group(0) and "<em>Mois de janvier</em>" in ligne.group(1)
    assert "€" not in ligne.group(1) and "hors bail" in _texte(ligne.group(1))

def test_entree_le_premier_jour_du_trimestre_sans_mention_ni_mois_barre(db_test, app_test):
    _locataire(db_test, "a2_e01", date_entree="2025-01-01")
    _semer_trimestre_plein(db_test, "a2_e01", ["2025-01", "2025-02", "2025-03"])
    _, data = get_quittance_trimestrielle("a2_e01", 2025, 1)
    assert data["mention_debut_bail"] == "" and data["mention_fin_bail"] == ""
    assert not any(m["hors_bail"] for m in data["lignes_trimestre"])
    assert all(m["jours"] == "" for m in data["lignes_trimestre"])
    html = _page(app_test, "a2_e01")
    assert "Bail commencé" not in html and "hors bail" not in html and "hors-bail" not in html

def test_appel_modifie_a_la_main_date_et_montant_sans_phrase_des_jours(db_test, app_test):
    _locataire(db_test, "a2_mod", date_entree="2025-02-15")
    _flux(db_test, "a2_mod", "2025-02", 40000, 9350)
    _flux(db_test, "a2_mod", "2025-03", LOYER, CHARGES)
    _, data = get_quittance_trimestrielle("a2_mod", 2025, 1)
    assert data["mention_debut_bail"] == "Bail commencé le 15/02/2025."
    assert [m["jours"] for m in data["lignes_trimestre"]] == ["", "", ""]
    assert [m["ligne"].appele_propre for m in data["lignes_trimestre"] if m["ligne"]] == [49350, 82200]
    html = _page(app_test, "a2_mod")
    texte = _texte(html)
    assert "Bail commencé le 15/02/2025." in texte and "14 jours sur 28" not in texte

    assert '<td>Mois de février</td><td class="montant">400,00 €</td>' in html
    assert "0,00 € 1 315,50 € 1 315,50 € 1 315,50 € 0,00 €" in texte

def test_sortie_le_10_mars_mention_et_jours(db_test, app_test):
    _locataire(db_test, "a2_s10", date_expiration="2025-03-10", tacite=0)
    _flux(db_test, "a2_s10", "2025-01", LOYER, CHARGES)
    _flux(db_test, "a2_s10", "2025-02", LOYER, CHARGES)
    _flux(db_test, "a2_s10", "2025-03", 20484, 6032)
    _, data = get_quittance_trimestrielle("a2_s10", 2025, 1)
    assert data["mention_fin_bail"] == "Bail terminé le 10/03/2025." and data["mention_debut_bail"] == ""
    assert [m["jours"] for m in data["lignes_trimestre"]] == ["", "", "du 1er au 10 mars : 10 jours sur 31"]
    assert data["total"]["appele"] == 82200 + 82200 + 26516
    texte = _texte(_page(app_test, "a2_s10"))
    assert "Bail terminé le 10/03/2025." in texte and "du 1er au 10 mars : 10 jours sur 31" in texte

def test_mois_apres_la_sortie_barres_hors_ne_porte_pas_sur_et_hors_total(db_test, app_test):
    _locataire(db_test, "a2_s02", date_expiration="2025-02-10", tacite=0)
    _flux(db_test, "a2_s02", "2025-01", LOYER, CHARGES)
    _flux(db_test, "a2_s02", "2025-02", 22678, 6679)
    _, data = get_quittance_trimestrielle("a2_s02", 2025, 1)
    assert data["mention_fin_bail"] == "Bail terminé le 10/02/2025."
    assert [m["mois"] for m in data["lignes_trimestre"] if m["hors_bail"]] == ["2025-03"]
    assert data["mois_sans_loyer"] == []
    assert data["total"]["appele"] == 82200 + 29357 and data["total"]["nb_mois"] == 2
    html = _page(app_test, "a2_s02")

    assert '<tr class="hors-bail"><td><em>Mois de mars</em></td><td class="montant"><em>hors bail</em></td></tr>' in html
    assert "Ce document ne porte pas sur" not in _texte(html)

def test_mois_sans_flux_pendant_le_bail_reste_cite_dans_ne_porte_pas_sur(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, "a2_tem", date_expiration="2025-12-31", tacite=0)
    _flux(db_test, "a2_tem", "2025-01", LOYER, CHARGES)
    _flux(db_test, "a2_tem", "2025-03", LOYER, CHARGES)
    _, data = get_quittance_trimestrielle("a2_tem", 2025, 1)
    assert data["mois_sans_loyer"] == ["Février 2025"]
    assert not any(m["hors_bail"] for m in data["lignes_trimestre"])
    assert data["mention_fin_bail"] == ""
    r = app_test.get("/quittances/trimestrielle/a2_tem?annee=2025&trimestre=1", follow_redirects=True)
    assert r.status_code == 200 and len(r.history) == 1
    assert "Aucun document pour ce trimestre : aucun loyer pour février 2025." in _texte(r.get_data(as_text=True))

def test_sortie_le_dernier_jour_du_trimestre_sans_mention(db_test):
    _locataire(db_test, "a2_sfin", date_expiration="2025-03-31", tacite=0)
    _semer_trimestre_plein(db_test, "a2_sfin", ["2025-01", "2025-02", "2025-03"])
    _, data = get_quittance_trimestrielle("a2_sfin", 2025, 1)
    assert data["mention_fin_bail"] == "" and not any(m["hors_bail"] for m in data["lignes_trimestre"])

def test_fevrier_bissextile_29_jours(db_test, app_test):
    _locataire(db_test, "a2_bis", date_entree="2024-02-15")
    _flux(db_test, "a2_bis", "2024-02", 32845, 9672)
    _flux(db_test, "a2_bis", "2024-03", LOYER, CHARGES)
    _, data = get_quittance_trimestrielle("a2_bis", 2024, 1)
    assert data["label"] == "1T24 (janvier à mars 2024)"
    assert [m["jours"] for m in data["lignes_trimestre"]] == ["", "du 15 au 29 février : 15 jours sur 29", ""]
    assert data["total"]["appele"] == 42517 + 82200
    assert "Bail commencé le 15/02/2024." in _texte(_page(app_test, "a2_bis", annee=2024))
