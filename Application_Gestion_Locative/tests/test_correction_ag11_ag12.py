"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date
from io import BytesIO

import pytest
from pypdf import PdfReader

from pdf_service import html_vers_pdf
from services.delais_regularisation import date_minimale_regularisation

def _texte_pdf(data):
    return " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages)

def _socle(db_path, depot=80000):
    conn = sqlite3.connect(db_path)
    for suffixe in ("A", "B"):
        conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                     (f"soc_ag_{suffixe}", f"SCI Fictive {suffixe}"))
        conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2) "
                     "VALUES (?, ?, ?, 40)",
                     (f"bien_ag_{suffixe}", f"soc_ag_{suffixe}", f"1 rue Fictive {suffixe}"))
        conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, "
                     "identite_complete, statut_locataire, date_entree_bail, "
                     "date_expiration_bail, loyer_hc_bail, depot_garantie) "
                     "VALUES (?, ?, ?, 'Sorti', '2024-01-01', '2026-01-01', 80000, ?)",
                     (f"loc_ag_{suffixe}", f"bien_ag_{suffixe}", f"Locataire Fictif {suffixe}",
                      depot if suffixe == "A" else 80000))
    conn.commit()
    conn.close()

def _restitution(db_path, depot, deductions=0, date_restitution="2026-04-10",
                 statut="Restitué", retenue_loyers=0):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, "
                 "date_restitution, date_remise_cles, depot_initial, montant_dg, "
                 "deductions, retenue_loyers, montant_restitue, statut) "
                 "VALUES ('rest_ag_A', 'loc_ag_A', ?, '2026-01-10', ?, ?, ?, ?, ?, ?)",
                 (date_restitution, depot, depot, deductions, retenue_loyers,
                  max(0, depot - max(deductions, retenue_loyers)), statut))
    if statut != "Restitué":

        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, archive) "
                     "VALUES ('annule_ag_A', '2026-01', 'loc_ag_A', 1)")
    conn.commit()
    conn.close()

@pytest.mark.parametrize("cas", ("depot_nul", "retenue_anterieure", "retenue_globale_non_ventilee", "retard_reel", "retenue_incertaine"))
def test_dg_assiette_et_documents_sans_mutation(db_test, app_test, cas):
    depot = 0 if cas == "depot_nul" else 80000
    _socle(db_test, depot)
    if cas in ("retenue_anterieure", "retenue_globale_non_ventilee"):
        conn = sqlite3.connect(db_test)
        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, "
                     "id_locataire, loyer_hc_appele, charges_appelees, total_appele, "
                     "total_encaisse_reel, statut_paiement, archive) "
                     "VALUES ('flux_ag_a', '2025-12', 'loc_ag_A', 80000, 0, 80000, 0, 'Impayé', 0)")
        conn.commit()
        conn.close()
    deductions = depot if cas in ("retenue_globale_non_ventilee", "retenue_incertaine") else 0
    retenue_loyers = depot if cas == "retenue_anterieure" else 0
    _restitution(db_test, depot, deductions, retenue_loyers=retenue_loyers,
                 statut="En cours" if cas == "retenue_anterieure" else "Restitué")
    conn = sqlite3.connect(db_test)
    avant = conn.execute("SELECT montant_dg, deductions, montant_restitue, statut "
                         "FROM restitutions_dg WHERE id_restitution='rest_ag_A'").fetchone()
    beta_avant = conn.execute("SELECT depot_garantie FROM locataires "
                              "WHERE id_locataire='loc_ag_B'").fetchone()
    conn.close()

    liste = app_test.get('/dg')
    apercu = app_test.get('/dg/loc_ag_A/apercu')
    lettre = app_test.get('/dg/loc_ag_A/lettre')
    pdf = app_test.get('/dg/loc_ag_A/lettre/pdf')
    assert (liste.status_code, apercu.status_code, lettre.status_code, pdf.status_code) == (200, 200, 200, 200)
    html = lettre.get_data(as_text=True)
    texte = _texte_pdf(pdf.data)
    if cas == "retard_reel":
        assert "160,00" in html and "160,00" in texte
    elif cas in ("retenue_incertaine", "retenue_globale_non_ventilee"):

        assert "à vérifier" not in html and "à vérifier" not in texte

        assert "160,00" not in html and "160,00" not in texte
    else:
        assert "majoration de 10" not in html.lower()
        assert "160,00" not in html and "160,00" not in texte
        assert "Pénalité : 160,00" not in liste.get_data(as_text=True)

    conn = sqlite3.connect(db_test)
    apres = conn.execute("SELECT montant_dg, deductions, montant_restitue, statut "
                         "FROM restitutions_dg WHERE id_restitution='rest_ag_A'").fetchone()
    beta_apres = conn.execute("SELECT depot_garantie FROM locataires "
                              "WHERE id_locataire='loc_ag_B'").fetchone()
    conn.close()
    assert apres == avant
    assert beta_apres == beta_avant

def test_dg_retenue_ulterieure_ne_reecrit_pas_la_dette_a_echeance(db_test, app_test):
    _socle(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, "
                 "date_restitution, date_remise_cles, depot_initial, montant_dg, "
                 "deductions, montant_restitue, statut) VALUES "
                 "('rest_ag_prepa', 'loc_ag_A', '2026-02-05', '2026-01-10', "
                 "80000, 80000, 0, 80000, 'En cours')")
    conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, "
                 "date_restitution, date_remise_cles, depot_initial, montant_dg, "
                 "deductions, montant_restitue, statut) VALUES "
                 "('rest_ag_final', 'loc_ag_A', '2026-04-10', '2026-01-10', "
                 "80000, 80000, 80000, 0, 'Restitué')")
    conn.commit()
    conn.close()
    lettre = app_test.get('/dg/loc_ag_A/lettre')
    assert lettre.status_code == 200
    texte = lettre.get_data(as_text=True)
    assert "à vérifier" not in texte
    assert "160,00" not in texte

@pytest.mark.parametrize("statut", ("En cours", "Litige"))
def test_dg_date_prevue_ne_prouve_pas_retenue_justifiee(db_test, app_test, statut):
    _socle(db_test)
    _restitution(db_test, 80000, 80000, date_restitution="2026-02-05", statut=statut)
    liste = app_test.get('/dg')
    lettre = app_test.get('/dg/loc_ag_A/lettre')
    pdf = app_test.get('/dg/loc_ag_A/lettre/pdf')
    assert (liste.status_code, lettre.status_code, pdf.status_code) == (200, 200, 200)
    assert "Majoration à vérifier" in liste.get_data(as_text=True)
    assert "à vérifier" not in lettre.get_data(as_text=True)
    assert "à vérifier" not in _texte_pdf(pdf.data)
    conn = sqlite3.connect(db_test)
    assert conn.execute("SELECT deductions, montant_restitue, statut FROM restitutions_dg "
                        "WHERE id_restitution='rest_ag_A'").fetchone() == (80000, 0, statut)
    conn.close()

def test_dg_credit_ouverture_compense_impaye_anterieur(db_test, app_test):
    _socle(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE locataires SET solde_ouverture=-80000 WHERE id_locataire='loc_ag_A'")
    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, "
                 "id_locataire, loyer_hc_appele, charges_appelees, total_appele, "
                 "total_encaisse_reel, statut_paiement, archive) VALUES "
                 "('flux_ag_credit', '2025-12', 'loc_ag_A', 80000, 0, 80000, 0, 'Impayé', 0)")
    conn.commit()
    conn.close()
    _restitution(db_test, 80000, 80000, statut="En cours", retenue_loyers=80000)
    liste = app_test.get('/dg')

    assert app_test.get('/dg/loc_ag_A/lettre').status_code == app_test.get('/dg/loc_ag_A/lettre/pdf').status_code == 302
    lettre = app_test.get('/dg/loc_ag_A/lettre?retenue_choisie=1')
    pdf = app_test.get('/dg/loc_ag_A/lettre/pdf?retenue_choisie=1')
    assert (liste.status_code, lettre.status_code, pdf.status_code) == (200, 200, 200)
    assert "Pénalité : 160,00" not in liste.get_data(as_text=True)
    assert "Majoration à vérifier" in liste.get_data(as_text=True)
    assert "à vérifier" not in lettre.get_data(as_text=True)
    assert "à vérifier" not in _texte_pdf(pdf.data)
    conn = sqlite3.connect(db_test)
    assert conn.execute("SELECT solde_ouverture FROM locataires "
                        "WHERE id_locataire='loc_ag_A'").fetchone()[0] == -80000
    assert conn.execute("SELECT deductions, retenue_loyers FROM restitutions_dg "
                        "WHERE id_restitution='rest_ag_A'").fetchone() == (80000, 80000)
    conn.close()

@pytest.mark.parametrize("envoi,date_reg,attendu", (
    ("2026-10-01", "2026-10-15", "01/11/2026"),
    ("2026-01-31", "2026-02-15", "28/02/2026"),
    ("2028-01-31", "2028-02-15", "29/02/2028"),
    ("", "2026-10-15", None),
))
def test_notice_un_mois_calendaire_et_preparation(db_test, app_test, envoi, date_reg, attendu):
    _socle(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, "
                 "charges_appelees, charges_reelles, ecart, statut, date_reg, "
                 "date_envoi_decompte) VALUES ('reg_ag_a', 2026, 'loc_ag_A', "
                 "18000, 20000, 2000, 'A régulariser', ?, ?)", (date_reg, envoi))

    conn.execute("INSERT INTO regularisation_lignes (id_reg, ordre, poste, recuperable, montant_total_syndic, "
                 "quote_part_locataire) VALUES ('reg_ag_a', 0, 'eau_froide', 1, 20000, 20000)")
    conn.commit()
    avant = conn.execute("SELECT charges_appelees, charges_reelles, ecart, date_reg, "
                         "date_envoi_decompte FROM regularisations_charges "
                         "WHERE id_reg='reg_ag_a'").fetchone()
    conn.close()

    jour_avant = date.today().strftime('%d/%m/%Y')
    response = app_test.get('/regularisation/reg_ag_a/notice')
    jour_apres = date.today().strftime('%d/%m/%Y')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    pdf_texte = _texte_pdf(html_vers_pdf(html))
    assert "30 jours" not in html
    assert "six mois" in html
    if attendu:
        minimum = date_minimale_regularisation(envoi)
        attendu_effectif = max(minimum, date.fromisoformat(date_reg)).strftime('%d/%m/%Y')
        assert attendu_effectif == attendu
        assert attendu in html and attendu in pdf_texte
        assert "au plus tôt" in html
    else:
        assert "aucune échéance de paiement" in " ".join(html.split())

        emission = re.findall(r"Émis le (\d{2}/\d{2}/\d{4})", html)
        assert len(emission) == 1 and emission[0] in {jour_avant, jour_apres}
        assert "au plus tôt" not in html

        assert "du 01/01/2026 au 01/01/2026, soit 1 jour sur 365." in html
        assert re.findall(r"\d{2}/\d{2}/\d{4}", html) == ["01/01/2026", "01/01/2026"] + emission
        assert html.count("Modalités de règlement") == 1 and html.count("<h2>Signatures</h2>") == 1
        modalites = html.split("Modalités de règlement", 1)[1].split("<h2>Signatures</h2>", 1)[0]
        assert re.search(r"\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2}", modalites) is None
    conn = sqlite3.connect(db_test)
    apres = conn.execute("SELECT charges_appelees, charges_reelles, ecart, date_reg, "
                         "date_envoi_decompte FROM regularisations_charges "
                         "WHERE id_reg='reg_ag_a'").fetchone()
    conn.close()
    assert apres == avant
