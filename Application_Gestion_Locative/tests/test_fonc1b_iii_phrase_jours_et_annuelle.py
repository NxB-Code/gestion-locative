"""Documentation retirée de la version publique."""
import re
import sqlite3

from db.loyers import generer_flux_mensuels, get_quittance_annuelle, get_quittance_trimestrielle

LOYER = 63500
CHARGES = 18700

def _locataire(db_path, id_loc, *, date_entree, date_expiration):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_a2c', 'SCI A2C')")
    conn.execute(
        """INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base)
           VALUES (?, 'soc_a2c', '1 rue A2C', 42.0, ?, ?)""", (f"bien_{id_loc}", LOYER, CHARGES))
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact, consentement_email,
                periodicite_quittance, statut_locataire, date_entree_bail, date_expiration_bail,
                renouvellement_tacite, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES (?, ?, ?, 'a2c@example.test', 1, 'Trimestrielle', 'Actif', ?, ?, 0, ?, ?, ?, ?)""",
        (id_loc, f"bien_{id_loc}", f"Locataire {id_loc}", date_entree, date_expiration,
         LOYER, CHARGES, LOYER, LOYER))
    conn.commit()
    conn.close()

def _flux(db_path, id_loc, mois, loyer, charges):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable, statut_paiement, type_document,
                numero_quittance, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 'Soldé', 'Quittance', ?, 0)""",
        (f"flx_{id_loc}_{mois}", mois, id_loc, loyer, charges, loyer + charges, loyer + charges,
         f"{mois}-05", f"Q-{mois}-{id_loc}"))
    conn.commit()
    conn.close()

def _texte(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()

def test_appel_genere_au_prorata_de_sortie_porte_la_phrase_des_jours(db_test, app_test):
    _locataire(db_test, "a2c_gen", date_entree="2026-01-01", date_expiration="2026-02-10")
    generer_flux_mensuels("2026-01")
    generer_flux_mensuels("2026-02")
    _, data = get_quittance_trimestrielle("a2c_gen", 2026, 1)
    fevrier = [m for m in data["lignes_trimestre"] if m["mois"] == "2026-02"][0]
    assert (fevrier["ligne"].loyer_hc, fevrier["ligne"].charges) == (22679, 6679)
    assert fevrier["jours"] == "du 1er au 10 février : 10 jours sur 28"
    texte = _texte(app_test.get("/quittances/trimestrielle/a2c_gen?annee=2026&trimestre=1").get_data(as_text=True))
    assert "du 1er au 10 février : 10 jours sur 28" in texte

def test_appel_egal_a_l_arrondi_de_la_somme_sans_phrase_des_jours(db_test):
    _locataire(db_test, "a2c_som", date_entree="2026-01-01", date_expiration="2026-02-10")
    _flux(db_test, "a2c_som", "2026-01", LOYER, CHARGES)
    _flux(db_test, "a2c_som", "2026-02", 22678, 6679)
    _, data = get_quittance_trimestrielle("a2c_som", 2026, 1)
    assert [m["jours"] for m in data["lignes_trimestre"]] == ["", "", ""]
    assert data["mention_fin_bail"] == "Bail terminé le 10/02/2026."

def test_annuelle_mois_apres_la_sortie_hors_ne_porte_pas_sur(db_test, app_test):
    _locataire(db_test, "a2c_ann", date_entree="2024-01-01", date_expiration="2025-05-10")
    for mois in ("2025-01", "2025-02", "2025-03", "2025-04"):
        _flux(db_test, "a2c_ann", mois, LOYER, CHARGES)
    _flux(db_test, "a2c_ann", "2025-05", 20484, 6032)
    _, data = get_quittance_annuelle("a2c_ann", 2025)
    assert data["total"]["appele"] == 4 * 82200 + 26516 and data["total"]["nb_mois"] == 5
    assert data["mois_sans_loyer"] == []
    texte = _texte(app_test.get("/quittances/annuelle/a2c_ann?annee=2025").get_data(as_text=True))
    assert "Ce document ne porte pas sur" not in texte

def test_annuelle_mois_de_sortie_sans_flux_reste_cite(db_test, app_test):
    _locataire(db_test, "a2c_bor", date_entree="2024-01-01", date_expiration="2025-05-10")
    for mois in ("2025-01", "2025-02", "2025-03", "2025-04"):
        _flux(db_test, "a2c_bor", mois, LOYER, CHARGES)
    _, data = get_quittance_annuelle("a2c_bor", 2025)
    assert data["mois_sans_loyer"] == ["Mai 2025"]
    texte = _texte(app_test.get("/quittances/annuelle/a2c_bor?annee=2025").get_data(as_text=True))
    assert "Ce document ne porte pas sur : mai 2025." in texte
