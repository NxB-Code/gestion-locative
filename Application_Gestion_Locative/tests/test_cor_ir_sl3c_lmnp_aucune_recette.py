"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db import journal_clotures
from db.fiscal_preparation import get_preparation_fiscale

CODE = "lmnp_aucune_recette"
JOUR = "2026-12-15"

@pytest.fixture(autouse=True)
def _jour_fixe(monkeypatch):
    monkeypatch.setattr(journal_clotures, "aujourdhui_defaut", lambda: JOUR)

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _societe(db, cle, regime_2026, regime_hist="", forme="Nom propre", cloture="", plancher="2015"):
    _sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', ?, '')", (plancher,))
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, regime_fiscal_2026, forme_juridique, "
             "date_cloture_exercice, archive) VALUES (?, ?, ?, ?, ?, ?, 0)",
         (f"S-{cle}", f"Entité {cle}", regime_hist, regime_2026, forme, cloture))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) VALUES (?, ?, ?, 40, 0)",
         (f"B-{cle}", f"S-{cle}", f"Adresse {cle}"))
    _sql(db, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire, date_entree_bail, "
             "date_expiration_bail, loyer_hc_bail, loyer_hc_indexe, charges_bail, charges_actuelles, solde_ouverture, archive) "
             "VALUES (?, ?, ?, 'Actif', '2015-01-01', '2040-12-31', 50000, 50000, 5000, 5000, 0, 0)",
         (f"L-{cle}", f"B-{cle}", f"Locataire {cle}"))

def _flux(db, cle, mois, loyer=50000, charges=5000, statut="Impayé", remise=0):
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
             "total_appele, report_mois_precedent, total_encaisse_reel, solde_comptable, statut_paiement, type_document, "
             "numero_quittance, archive, rapproche, remise_base, remise_taxe, date_remise) "
             "VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?, ?, 'Quittance', ?, 0, 0, ?, 0, ?)",
         (f"FX-{cle}-{mois}", mois, f"L-{cle}", loyer, charges, loyer + charges, loyer + charges, statut,
          f"Q-{cle}-{mois}", remise, f"{mois}-20" if remise else None))

def _point(cle, annee):
    prep = get_preparation_fiscale(f"S-{cle}", annee)
    point = next((d for d in prep["details_manques"] if d["code"] == CODE), None)
    return point, prep

def test_appel_non_paye_aucun_point(db_test):
    _societe(db_test, "A", "LMNP-BIC", "LMNP")
    _flux(db_test, "A", "2026-03")
    point, prep = _point("A", 2026)
    assert point is None
    assert not any("Aucune recette" in a for a in prep["alertes"])

def test_sans_appel_point_present_avec_texte_et_lien(db_test):
    _societe(db_test, "B", "LMNP-BIC", "LMNP")
    point, prep = _point("B", 2026)
    assert point is not None
    assert point["message"] == "Aucune recette n'est comptée pour l'exercice 2026 : vérifiez les loyers appelés."
    assert point["lien"] == "/flux/generer?mois=2026-01"
    assert point["libelle_lien"] == "Générer les loyers"
    assert point["message"] in prep["alertes"]

def test_appel_annule_seul_point_present(db_test):
    _societe(db_test, "C", "LMNP-BIC", "LMNP")
    _flux(db_test, "C", "2026-03", statut="Annulé")
    point, _ = _point("C", 2026)
    assert point is not None

def test_remise_totale_aucun_point(db_test):
    _societe(db_test, "D", "LMNP-BIC", "LMNP")
    _flux(db_test, "D", "2026-03", remise=50000)
    point, _ = _point("D", 2026)
    assert point is None

@pytest.mark.parametrize("regime", ["LMNP", "LMP"])
def test_regime_historique_lmnp_ou_lmp_point_present(db_test, regime):
    _societe(db_test, "E", "", regime)
    point, _ = _point("E", 2026)
    assert point is not None

def test_lmp_regime_effectif_point_present_en_plus_du_regime_non_standard(db_test):
    _societe(db_test, "F", "LMP", "LMNP")
    point, prep = _point("F", 2026)
    assert point is not None
    assert "regime_non_standard" in {d["code"] for d in prep["details_manques"]}

def test_temoin_is_sans_flux_aucun_point(db_test):
    _societe(db_test, "G", "2065-IS", "IS", forme="SCI")
    point, prep = _point("G", 2026)
    assert point is None
    assert not any("Aucune recette" in a for a in prep["alertes"])

def test_temoin_2072_sans_flux_aucun_point(db_test):
    _societe(db_test, "H", "2072-IR", "IR", forme="SCI")
    point, prep = _point("H", 2026)
    assert point is None
    assert not any("Aucune recette" in a for a in prep["alertes"])

def test_exercice_decale_appel_dans_l_exercice_aucun_point(db_test):
    _societe(db_test, "I", "LMNP-BIC", "LMNP", cloture="30/06")
    _flux(db_test, "I", "2025-09")
    point, _ = _point("I", 2026)
    assert point is None

def test_exercice_decale_appel_hors_exercice_point_avec_libelle_decale(db_test):
    _societe(db_test, "J", "LMNP-BIC", "LMNP", cloture="30/06")
    _flux(db_test, "J", "2026-09")
    point, _ = _point("J", 2026)
    assert point is not None
    assert point["message"] == ("Aucune recette n'est comptée pour l'exercice du 01/07/2025 au 30/06/2026 : "
                                "vérifiez les loyers appelés.")
    assert point["lien"] == "/flux/generer?mois=2025-07"

def test_cloture_en_cours_de_mois_loyer_du_mois_a_cheval_hors_exercice(db_test):
    _societe(db_test, "K", "LMNP-BIC", "LMNP", cloture="15/06")
    _flux(db_test, "K", "2025-06")
    point, _ = _point("K", 2026)
    assert point is not None
    assert point["lien"] == "/flux/generer?mois=2025-07"
