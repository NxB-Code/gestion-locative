"""Documentation retirée de la version publique."""
import sqlite3

import pytest

ANNEE = 2028
ECART_SEME = 5000
SORTIE = f"{ANNEE}-12-31"
RENVOI = ("renvoi R-DOC-SOLDE-REGUL-INTERDITE-EXISTANTE (contre-audit) : défaut ancien, présent sur master")

def _seed(db_path, suffixe, regime, nom, type_charges="Provision", mode_commercial="", annee=ANNEE):
    """Documentation retirée de la version publique."""
    id_loc, id_bien = f"LOC-D1C3-{suffixe}", f"BIEN-D1C3-{suffixe}"
    c = sqlite3.connect(db_path)
    c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, adresse_siege, archive) "
              "VALUES ('SOC-D1C3', 'SCI D1C3', '12 rue du Siège, 75001 Ville-Test', 0)")
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, regime_location, loyer_hc_base, charges_base, "
              "surface_m2, statut_bien, archive) VALUES (?, 'SOC-D1C3', '1 rue D1C3', ?, 70000, 6500, 45.0, 'Loué', 0)",
              (id_bien, regime))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
              "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, "
              "solde_report, charges_actuelles, type_charges, mode_charges_commercial) "
              "VALUES (?, ?, ?, ?, '', 'Actif', 70000, 6500, 70000, 70000, 0, 6500, ?, ?)",
              (id_loc, nom, id_bien, f"{annee}-01-01", type_charges, mode_commercial))
    for mois in range(1, 13):
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
                  "VALUES (?, ?, ?, 70000, 10000, 80000, 80000, 'Soldé')",
                  (f"TX-D1C3-{suffixe}-{mois:02d}", f"{annee}-{mois:02d}", id_loc))
    c.commit()
    c.close()
    return id_loc, id_bien

def _lignes(db_path, id_loc):
    c = sqlite3.connect(db_path)
    n = c.execute("SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?", (id_loc,)).fetchone()[0]
    c.close()
    return n

def _semer_regularisation(db_path, id_loc, ecart=ECART_SEME):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_path)
    c.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
              "ecart, statut) VALUES (?, ?, ?, 120000, ?, ?, 'A régulariser')",
              (f"REG-{ANNEE}-{id_loc}", ANNEE, id_loc, 120000 + ecart, ecart))
    c.commit()
    c.close()

def test_solde_de_tout_compte_reprend_l_ecart_d_une_regularisation_autorisee(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    vide, _ = _seed(db_test, "VID", "Vide", "Locataire VIDE D1C3")
    avant = calculer_solde_tout_compte(vide, SORTIE)
    assert avant["regularisation"]["en_attente"] is True
    _semer_regularisation(db_test, vide)
    apres = calculer_solde_tout_compte(vide, SORTIE)
    assert apres["regularisation"]["en_attente"] is False
    assert apres["regularisation"]["montant_regul"] == ECART_SEME
    assert apres["synthese"]["solde_final"] == avant["synthese"]["solde_final"] - ECART_SEME

@pytest.mark.parametrize("regime,type_charges", [
    pytest.param("Mobilité", "Provision", id="mobilite", marks=pytest.mark.xfail(strict=True, reason=RENVOI)),
    pytest.param("Meublé", "Forfait", id="meuble_au_forfait", marks=pytest.mark.xfail(strict=True, reason=RENVOI)),
])
def test_solde_de_tout_compte_ne_reprend_pas_l_ecart_d_une_regularisation_interdite_deja_presente(
        app_test, db_test, regime, type_charges):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    id_loc, _ = _seed(db_test, "INT", regime, "Locataire INTERDIT D1C3", type_charges)
    avant = calculer_solde_tout_compte(id_loc, SORTIE)
    _semer_regularisation(db_test, id_loc)
    apres = calculer_solde_tout_compte(id_loc, SORTIE)
    assert _lignes(db_test, id_loc) == 1
    assert apres["regularisation"]["montant_regul"] == 0
    assert apres["synthese"]["solde_final"] == avant["synthese"]["solde_final"]
