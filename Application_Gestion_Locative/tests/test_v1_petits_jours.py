# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date

import pytest

from db.loyer_du_bail import appliquer_renouvellements_echus
from db.loyers import ajouter_paiement_detail, generer_flux_mensuels, get_document_paiement_flux
from tests.test_tvaloy_l2a1_periode import renseigner_bail_regularise

LOYER, CHARGES = 63500, 18700
LOC = "loc_v1p"

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    c.execute("PRAGMA ignore_check_constraints = ON")
    c.execute(requete, params)
    c.commit()
    c.close()

def _semer(db, *, entree="2025-01-01", fin="2029-12-31", taxe=False, loyer=LOYER, charges=CHARGES):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, assujetti_tva, archive) "
             "VALUES ('soc_v1p', 'SCI Fictive V1', 'IS', 'SCI', ?, 0)", (1 if taxe else 0,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location, taux_tva, archive) "
             "VALUES ('bien_v1p', 'soc_v1p', '1 rue Fictive, Ville', 40.0, ?, ?, ?, 0)",
         ("Local commercial" if taxe else "Appartement", "Commercial 3-6-9" if taxe else "Vide", 10 if taxe else 0))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail, "
             "renouvellement_tacite, statut_locataire, loyer_hc_bail, loyer_hc_indexe, charges_bail, solde_ouverture, "
             "type_charges) VALUES (?, 'Preneur Fictif', 'bien_v1p', ?, ?, 0, 'Actif', ?, ?, ?, 0, 'Provision')",
         (LOC, entree, fin, loyer, loyer, charges))
    if taxe:
        _sql(db, "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_nature_loyer:bien_v1p', 'ht', 'soc_v1p')")
        renseigner_bail_regularise(db)

def _payer(db, mois):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    ident, total = c.execute("SELECT id_transaction, total_appele FROM flux_financiers WHERE id_locataire = ? "
                             "AND mois_facturation = ?", (LOC, mois)).fetchone()
    c.close()
    ajouter_paiement_detail(ident, f"{mois}-28", total, "Virement", "REF-V1P", "",
                            autoriser_trop_percu=True, autoriser_date_future=True)
    return ident

def _flux_manuel(db, mois, loyer, charges):
    ident = f"flx_v1p_{mois}"
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
             "total_appele, total_encaisse_reel, date_encaissement, solde_comptable, statut_paiement, type_document, "
             "numero_quittance, archive) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 'Soldé', 'Quittance', ?, 0)",
         (ident, mois, LOC, loyer, charges, loyer + charges, loyer + charges, f"{mois}-28", f"Q-{ident}"))
    return ident

def _jours(ident):
    return get_document_paiement_flux({"id_transaction": ident, "id_locataire": LOC})["jours_periode"]

@pytest.fixture
def pdf_saisi(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "faux")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: prises.append(html) or b"%PDF-1.4 fictif")
    return prises

def _quittance(app_test, prises, ident):
    r = app_test.get(f"/quittances/{ident}/pdf")
    assert r.status_code == 200, r.status_code
    return prises[-1]

def _avis(app_test, mois):
    r = app_test.get(f"/avis/{LOC}?mois={mois}")
    assert r.status_code == 200, r.status_code
    return r.get_data(as_text=True)

def _sous_la_periode(html):
    """Documentation retirée de la version publique."""
    m = re.search(r'<div class="lbl">Période</div>\s*<div class="val">[^<]*</div>(.*?)</td>', html, re.S)
    assert m, html[:2000]
    return m.group(1)

@pytest.mark.parametrize("entree, fin, mois, phrase, montants", [
    ("2026-03-12", "2029-12-31", "2026-03", "du 12 au 31 mars : 20 jours sur 31", (40968, 12065)),
    ("2025-01-01", "2026-06-15", "2026-06", "du 1er au 15 juin : 15 jours sur 30", (31750, 9350)),
    ("2026-04-12", "2026-04-25", "2026-04", "du 12 au 25 avril : 14 jours sur 30", (29633, 8727)),
])
def test_entree_depart_et_les_deux_le_meme_mois(app_test, db_test, pdf_saisi, entree, fin, mois, phrase, montants):
    _semer(db_test, entree=entree, fin=fin)
    generer_flux_mensuels(mois)
    ident = _payer(db_test, mois)
    c = sqlite3.connect(db_test)
    assert c.execute("SELECT loyer_hc_appele, charges_appelees FROM flux_financiers WHERE id_transaction = ?",
                     (ident,)).fetchone() == montants
    c.close()
    assert _jours(ident) == phrase
    assert f'<div class="petit">{phrase}</div>' in _sous_la_periode(_quittance(app_test, pdf_saisi, ident))
    assert f'<div class="petit">{phrase}</div>' in _sous_la_periode(_avis(app_test, mois))

def test_avis_d_un_mois_pas_encore_cree(app_test, db_test):
    _semer(db_test, entree="2026-03-12")
    assert "du 12 au 31 mars : 20 jours sur 31" in _sous_la_periode(_avis(app_test, "2026-03"))

def test_conge_en_meuble_un_mois_de_preavis(app_test, db_test, pdf_saisi):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _sql(db_test, "UPDATE biens SET regime_location = 'Meublé'")
    _sql(db_test, "UPDATE locataires SET date_conge_locataire = '2026-05-15'")
    generer_flux_mensuels("2026-06")
    ident = _payer(db_test, "2026-06")
    assert _jours(ident) == "du 1er au 15 juin : 15 jours sur 30"
    _sql(db_test, "UPDATE biens SET regime_location = 'Vide'")
    assert _jours(ident) == ""

def test_loyer_annule_aucune_phrase(app_test, db_test):
    _semer(db_test, entree="2026-03-12")
    generer_flux_mensuels("2026-03")
    ident = _payer(db_test, "2026-03")
    assert _jours(ident) == "du 12 au 31 mars : 20 jours sur 31"
    _sql(db_test, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (ident,))
    assert _jours(ident) == ""

def test_mois_entier_aucune_phrase_et_case_periode_inchangee(app_test, db_test, pdf_saisi):
    _semer(db_test)
    generer_flux_mensuels("2026-03")
    ident = _payer(db_test, "2026-03")
    assert _jours(ident) == ""
    quittance = _quittance(app_test, pdf_saisi, ident)

    assert '<div class="val">Du 1er au 31 mars 2026</div>\n    </td>' in quittance
    assert "jours sur" not in quittance
    avis = _avis(app_test, "2026-03")
    assert '<div class="val">Du 1er au 31 mars 2026</div>\n' in avis
    assert "jours sur" not in avis

@pytest.mark.parametrize("colonne", ["loyer_hc_appele", "charges_appelees"])
def test_montant_modifie_a_la_main_aucune_phrase(app_test, db_test, pdf_saisi, colonne):
    _semer(db_test, entree="2026-03-12")
    generer_flux_mensuels("2026-03")
    _sql(db_test, f"UPDATE flux_financiers SET {colonne} = {colonne} + 100, total_appele = total_appele + 100")
    ident = _payer(db_test, "2026-03")
    assert _jours(ident) == ""
    assert "jours sur" not in _quittance(app_test, pdf_saisi, ident)
    assert "jours sur" not in _avis(app_test, "2026-03")

def test_local_taxe_la_phrase_est_presente(app_test, db_test, pdf_saisi):
    _semer(db_test, entree="2026-03-12", taxe=True)
    generer_flux_mensuels("2026-03")
    c = sqlite3.connect(db_test)
    tva, = c.execute("SELECT tva_appelee FROM flux_financiers WHERE id_locataire = ?", (LOC,)).fetchone()
    c.close()
    assert tva > 0, "le semis doit porter une TVA, sinon le test ne prouve rien"
    ident = _payer(db_test, "2026-03")
    phrase = "du 12 au 31 mars : 20 jours sur 31"
    assert _jours(ident) == phrase
    assert phrase in _sous_la_periode(_quittance(app_test, pdf_saisi, ident))
    assert phrase in _sous_la_periode(_avis(app_test, "2026-03"))

def test_mois_d_avant_un_renouvellement_deja_ecrit_sur_la_fiche(app_test, db_test, pdf_saisi):
    """Documentation retirée de la version publique."""
    _semer(db_test, entree="2026-03-12", fin="2026-06-30")
    generer_flux_mensuels("2026-03")
    ident = _payer(db_test, "2026-03")
    _sql(db_test, "INSERT INTO baux (id_locataire, version, type_bail, statut, date_generation, date_debut, date_fin, "
                  "loyer_hc_bail, charges_bail) VALUES (?, 2, 'Renouvellement', 'Signé', '2026-05-01', '2026-07-01', "
                  "'2029-06-30', 80000, 20000)", (LOC,))
    c = sqlite3.connect(db_test)
    assert appliquer_renouvellements_echus(c, date(2026, 7, 1))
    c.commit()
    assert c.execute("SELECT loyer_hc_bail FROM locataires WHERE id_locataire = ?", (LOC,)).fetchone() == (80000,)
    c.close()
    assert _jours(ident) == "du 12 au 31 mars : 20 jours sur 31"
    assert "du 12 au 31 mars : 20 jours sur 31" in _sous_la_periode(_avis(app_test, "2026-03"))

def test_mois_d_apres_un_renouvellement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, entree="2023-07-01", fin="2026-06-30")
    _sql(db_test, "INSERT INTO baux (id_locataire, version, type_bail, statut, date_generation, date_debut, date_fin, "
                  "loyer_hc_bail, charges_bail) VALUES (?, 2, 'Renouvellement', 'Signé', '2026-05-01', '2026-07-01', "
                  "'2026-09-15', 80000, 20000)", (LOC,))
    ident = _flux_manuel(db_test, "2026-09", 40000, 10000)
    assert _jours(ident) == "du 1er au 15 septembre : 15 jours sur 30"

def test_bail_illisible_aucune_phrase_aucune_erreur(app_test, db_test):
    _semer(db_test, entree="2026-03-12")
    ident = _flux_manuel(db_test, "2026-03", 40968, 12065)
    assert _jours(ident) == "du 12 au 31 mars : 20 jours sur 31"
    _sql(db_test, "INSERT INTO baux (id_locataire, version, type_bail, statut, date_generation, date_debut, date_fin, "
                  "loyer_hc_bail, charges_bail) VALUES (?, 2, 'Renouvellement', 'Signé', '2026-01-01', '2026-02-01', "
                  "'2029-06-30', 0, 20000)", (LOC,))
    assert _jours(ident) == ""

def test_avis_du_trimestre_inchange(app_test, db_test):
    _semer(db_test, entree="2026-01-12")
    _sql(db_test, "UPDATE locataires SET periodicite_avis = 'trimestriel'")
    for mois in ("2026-01", "2026-02", "2026-03"):
        generer_flux_mensuels(mois)
    r = app_test.get(f"/avis/{LOC}/trimestre?annee=2026&trimestre=1")
    assert r.status_code == 200, r.status_code
    assert _sous_la_periode(r.get_data(as_text=True)).count("jours sur") == 0

@pytest.mark.parametrize("taxe", [False, True])
def test_le_document_avec_la_phrase_tient_sur_une_page(app_test, db_test, taxe):
    import pdf_service
    if not pdf_service.get_pdf_engine():
        pytest.skip("moteur PDF du logiciel absent : nombre de pages non mesurable")
    pypdf = pytest.importorskip("pypdf")
    from io import BytesIO
    _semer(db_test, entree="2026-03-12", taxe=taxe)
    generer_flux_mensuels("2026-03")
    ident = _payer(db_test, "2026-03")
    for url in (f"/quittances/{ident}/pdf", f"/avis/{LOC}/pdf?mois=2026-03"):
        r = app_test.get(url)
        assert r.status_code == 200 and r.mimetype == "application/pdf", (url, r.status_code)
        assert len(pypdf.PdfReader(BytesIO(r.get_data())).pages) == 1, url
