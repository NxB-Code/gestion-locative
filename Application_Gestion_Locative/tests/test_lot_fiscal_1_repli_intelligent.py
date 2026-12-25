"""Documentation retirée de la version publique."""
import sqlite3

from flask import Flask

from routes import fiscal

def _inserer_societe(conn, id_societe, regime):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, f"Société {id_societe}", regime),
    )

def _inserer_bien_locataire_flux(conn, id_societe, suffixe, encaisse=500000,
                                 loyer_hc=450000, charges=50000,
                                 taxe_fixe=0, assurance_fixe=0, interet_fixe=0):
    """Documentation retirée de la version publique."""
    id_bien = f"bien-{suffixe}"
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base,
                surface_m2, archive, taxe_fonciere, assurance_annuelle, interet_emprunt)
           VALUES (?, ?, ?, 450000, 50000, 60.0, 0, ?, ?, ?)""",
        (id_bien, id_societe, f"1 rue {suffixe}", taxe_fixe, assurance_fixe, interet_fixe),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2025-01-01', 'Actif', 450000)""",
        (f"loc-{suffixe}", f"Locataire {suffixe}", id_bien),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES (?, '2026-01', ?, ?, ?, ?, ?, 'Soldé', 0)""",
        (f"FLX-{suffixe}", f"loc-{suffixe}", loyer_hc, charges,
         loyer_hc + charges, encaisse),
    )
    return id_bien

def _inserer_depense(conn, id_depense, id_societe, id_bien, categorie, montant,
                     recuperable=0):
    conn.execute(
        """INSERT OR IGNORE INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES (?, '2026-03-01', ?, ?, ?, ?, ?, ?, 0)""",
        (id_depense, categorie, categorie, montant, id_societe, id_bien,
         recuperable),
    )

def _societe_v2(id_societe, annee=2026):
    from db.fiscal import get_synthese_fiscale_v2
    return get_synthese_fiscale_v2(annee, id_societe)["societes"][0]

def test_depenses_reelles_priment_champ_fixe_ignore_et_ecart_averti(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF1-PRIM", "LMNP")
    _inserer_bien_locataire_flux(conn, "LF1-PRIM", "prim", taxe_fixe=100000)
    _inserer_depense(conn, "DEP-PRIM-TF", "LF1-PRIM", "bien-prim",
                     "Taxe foncière", 30000)
    conn.commit()
    conn.close()

    s = _societe_v2("LF1-PRIM")
    ligne = s["lignes"][0]

    assert ligne["taxe_fonciere"] == 30000

    assert s["totaux"]["charges_deductibles"] == 30000 + 50000
    assert s["totaux"]["revenu_net"] == 500000 - 80000

    ecarts = [a for a in s["alertes"] if "Taxe foncière" in a and "ignoré" in a]
    assert len(ecarts) == 1
    assert "1000.00" in ecarts[0]
    assert "300.00" in ecarts[0]

    assert s["estimations"] == []

def test_aucune_depense_champ_fixe_estimation_marquee(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF1-EST", "LMNP")
    _inserer_bien_locataire_flux(conn, "LF1-EST", "est",
                                 taxe_fixe=100000, assurance_fixe=40000)
    conn.commit()
    conn.close()

    s = _societe_v2("LF1-EST")
    ligne = s["lignes"][0]

    assert ligne["taxe_fonciere"] == 100000
    assert ligne["assurance"] == 40000
    assert s["totaux"]["charges_deductibles"] == 100000 + 40000 + 50000

    estimations = {e["champ"]: e for e in s["estimations"]}
    assert set(estimations) == {"taxe_fonciere", "assurance_annuelle"}
    assert estimations["taxe_fonciere"]["montant"] == 100000
    assert estimations["taxe_fonciere"]["id_bien"] == "bien-est"
    assert estimations["assurance_annuelle"]["montant"] == 40000

    assert not any("ignoré" in a for a in s["alertes"])

def test_mixte_assurance_reelle_taxe_fonciere_estimee(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF1-MIX", "LMNP")
    _inserer_bien_locataire_flux(conn, "LF1-MIX", "mix",
                                 taxe_fixe=100000, assurance_fixe=40000)
    _inserer_depense(conn, "DEP-MIX-ASS", "LF1-MIX", "bien-mix",
                     "Assurance", 25000)
    conn.commit()
    conn.close()

    s = _societe_v2("LF1-MIX")
    ligne = s["lignes"][0]

    assert ligne["assurance"] == 25000
    assert ligne["taxe_fonciere"] == 100000
    assert s["totaux"]["charges_deductibles"] == 100000 + 25000 + 50000

    assert [e["champ"] for e in s["estimations"]] == ["taxe_fonciere"]

    ecarts = [a for a in s["alertes"] if "ignoré" in a]
    assert len(ecarts) == 1
    assert "Assurance" in ecarts[0]
    assert "400.00" in ecarts[0] and "250.00" in ecarts[0]

def test_categorie_sans_champ_fixe_copro_integree_et_depense_sans_bien(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF1-COP", "LMNP")
    _inserer_bien_locataire_flux(conn, "LF1-COP", "cop")
    _inserer_depense(conn, "DEP-COP-SYN", "LF1-COP", "bien-cop",
                     "Charges de copropriété", 40000)

    _inserer_depense(conn, "DEP-COP-BAN", "LF1-COP", "",
                     "Frais bancaires", 10000)
    conn.commit()
    conn.close()

    s = _societe_v2("LF1-COP")
    ligne = s["lignes"][0]

    assert ligne["copro"] == 40000

    assert s["totaux"]["charges_deductibles"] == 40000 + 10000 + 50000
    assert s["totaux"]["revenu_net"] == 500000 - 100000

    sans_bien = [a for a in s["alertes"] if "sans bien rattaché" in a]
    assert len(sans_bien) == 1
    assert "100.00" in sans_bien[0]

def test_travaux_double_source_cumules_et_avertis(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF1-TRV", "LMNP")
    _inserer_bien_locataire_flux(conn, "LF1-TRV", "trv")
    _inserer_depense(conn, "DEP-TRV", "LF1-TRV", "bien-trv",
                     "Travaux / Entretien", 15000)
    conn.execute(
        """INSERT OR IGNORE INTO travaux
               (id_travaux, id_bien, date_debut, date_fin, description,
                montant_ttc, statut, deductible)
           VALUES ('TRV-LF1', 'bien-trv', '2026-03-01', '2026-03-15',
                   'Peinture', 20000, 'Terminé', 1)"""
    )
    conn.commit()
    conn.close()

    s = _societe_v2("LF1-TRV")
    ligne = s["lignes"][0]

    assert ligne["travaux"] == 20000 + 15000
    assert s["totaux"]["charges_deductibles"] == 35000 + 50000

    avert = [a for a in s["alertes"] if "un seul module" in a]
    assert len(avert) == 1
    assert "200.00" in avert[0] and "150.00" in avert[0]

def test_temoin_2044_ir_inchangee_par_le_lot_1(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF1-IR", "IR")
    _inserer_bien_locataire_flux(conn, "LF1-IR", "ir", taxe_fixe=500000,
                                 assurance_fixe=300000, interet_fixe=700000)
    _inserer_depense(conn, "DEP-IR-TF", "LF1-IR", "bien-ir", "Taxe foncière", 90000)
    conn.commit()
    conn.close()

    s = get_synthese_2044("LF1-IR", 2026)
    lignes = s["lignes"]

    assert lignes["211"]["montant"] == 450000
    assert lignes["227"]["montant"] == 90000
    assert lignes["223"]["montant"] == 0
    assert lignes["250"]["montant"] == 0

    assert lignes["240"]["montant"] == 92000
    assert s["revenu_net"] == 358000
    assert s["categories_non_mappees"] == []

def _seed_consolidee(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "LF1-IR", "IR")
    _inserer_bien_locataire_flux(conn, "LF1-IR", "ir", taxe_fixe=500000,
                                 assurance_fixe=300000, interet_fixe=700000)
    _inserer_depense(conn, "DEP-IR-TF", "LF1-IR", "bien-ir", "Taxe foncière", 90000)

    _inserer_societe(conn, "LF1-PRIM", "LMNP")
    _inserer_bien_locataire_flux(conn, "LF1-PRIM", "prim", encaisse=300000,
                                 taxe_fixe=100000)
    _inserer_depense(conn, "DEP-PRIM-TF", "LF1-PRIM", "bien-prim",
                     "Taxe foncière", 30000)

    _inserer_societe(conn, "LF1-EST", "LMNP")
    _inserer_bien_locataire_flux(conn, "LF1-EST", "est", encaisse=200000,
                                 taxe_fixe=100000, assurance_fixe=40000)
    conn.commit()
    conn.close()

def test_consolidee_coherente_avec_le_repli_intelligent(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed_consolidee(db_test)

    app = Flask(__name__)
    app.secret_key = "cle-test-lf1"
    app.register_blueprint(fiscal.bp)
    captured = {}

    def fake_render_template(template_name, **kwargs):
        captured["template"] = template_name
        captured["kwargs"] = kwargs
        return ""

    monkeypatch.setattr(fiscal, "render_template", fake_render_template)
    with app.test_request_context("/fiscal/consolidee?annee=2026"):
        fiscal.fiscal_consolidee()
    assert captured["template"] == "fiscal_consolidee.html"
    synthese = captured["kwargs"]["synthese"]

    ligne_prim = next(s for s in synthese["societes"] if s["id_societe"] == "LF1-PRIM")
    v2_prim = _societe_v2("LF1-PRIM")
    assert ligne_prim["totaux"] == v2_prim["totaux"]
    assert ligne_prim["totaux"]["charges_deductibles"] == 30000 + 50000

    ligne_est = next(s for s in synthese["societes"] if s["id_societe"] == "LF1-EST")
    assert {e["champ"] for e in ligne_est["estimations"]} == {
        "taxe_fonciere", "assurance_annuelle",
    }

    for cle in ("loyers_bruts", "charges_deductibles", "amortissements",
                "revenu_net", "revenu_imposable", "impot_estime"):
        somme = sum(s["totaux"][cle] for s in synthese["societes"])
        assert synthese["total_global"][cle] == somme, (
            f"total_global[{cle}]={synthese['total_global'][cle]} != {somme}"
        )

def test_routes_http_affichent_estimations_sans_crash(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_consolidee(db_test)

    resp = app_test.get("/fiscal?societe=LF1-EST&annee=2026")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Montants estimés" in html
    assert "Taxe foncière" in html

    resp = app_test.get("/fiscal/consolidee?annee=2026")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "estimé(s) depuis la fiche du bien" in html

    assert "ignoré" in html
