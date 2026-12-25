"""Documentation retirée de la version publique."""
import sqlite3

import pytest

def _inserer_societe(conn, id_societe, regime):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, f"Société {id_societe}", regime),
    )

def _ajouter_associe_unique(db, id_societe):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute("INSERT OR IGNORE INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
                 "VALUES (?, ?, 'Associé Unique', 100.0, 'Actif', '1111111111111')", ('ASSO-' + id_societe, id_societe))
    conn.commit()
    conn.close()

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

def _seed_ir_divergent(db_test, id_societe="RG01-IR", suffixe="rg01ir"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, id_societe, "IR")
    _inserer_bien_locataire_flux(
        conn, id_societe, suffixe, encaisse=500000,

        taxe_fixe=500000, assurance_fixe=300000, interet_fixe=700000,
    )
    _inserer_depense(conn, f"DEP-{suffixe}-TF", id_societe, f"bien-{suffixe}",
                     "Taxe foncière", 90000)
    conn.commit()
    conn.close()

def test_rg01_export_ir_egale_moteur_2044_et_pas_v2(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import (generer_export_fiscal, get_synthese_2044,
                           get_synthese_fiscale_v2)

    _seed_ir_divergent(db_test)
    export = generer_export_fiscal(2026, "RG01-IR")
    s2044 = get_synthese_2044("RG01-IR", 2026)
    v2 = get_synthese_fiscale_v2(2026, "RG01-IR")["societes"][0]

    assert v2["totaux"]["revenu_net"] == s2044["revenu_net"]

    assert export["formulaire"] == "2044 + 2042"
    assert export["regime"] == "IR"

    for case_id, ligne in s2044["lignes"].items():
        assert export["cases"][case_id]["valeur"] == ligne["montant"], case_id
        assert export["cases"][case_id]["label"] == ligne["label"], case_id

    assert "110" not in export["cases"]
    assert "260" not in export["cases"]
    assert "420" not in export["cases"]

def test_rg01_export_ir_interne_coherent(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    _seed_ir_divergent(db_test)
    export = generer_export_fiscal(2026, "RG01-IR")
    val = {c: info["valeur"] for c, info in export["cases"].items()}

    assert val["240"] == (val["221"] + val["222"] + val["223"] + val["224"]
                          + val["225"] + val["227"] + val["229"])
    assert val["261"] == val["211"] - val["240"] - val["250"]

def test_rg01_export_ir_benefice_4ba_report_261(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    _seed_ir_divergent(db_test)
    _ajouter_associe_unique(db_test, "RG01-IR")
    export = generer_export_fiscal(2026, "RG01-IR")
    val = {c: info["valeur"] for c, info in export["cases"].items()}

    assert val["261"] > 0
    assert val["4BA"] == val["261"]
    assert "261" in export["cases"]["4BA"]["commentaire"]
    assert "4BB" not in export["cases"]
    assert "4BC" not in export["cases"]

def test_rg01_export_ir_deficit_interets_non_imputables_global(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG01-DEF", "IR")
    _inserer_bien_locataire_flux(conn, "RG01-DEF", "rg01def", encaisse=100000)

    _inserer_depense(conn, "DEP-rg01def-INT", "RG01-DEF", "bien-rg01def",
                     "Intérêts d'emprunt", 2000000)
    conn.commit()
    conn.close()
    _ajouter_associe_unique(db_test, "RG01-DEF")

    export = generer_export_fiscal(2026, "RG01-DEF")
    val = {c: info["valeur"] for c, info in export["cases"].items()}

    assert val["261"] < 0
    deficit = -val["261"]
    assert "4BA" not in export["cases"]

    assert val["211"] == 90000 and val["215"] == 90000 and val["250"] == 2000000
    assert deficit == 1912000
    assert val["4BC"] == 2000
    assert val["4BB"] == 1910000

    assert val["4BB"] + val["4BC"] == deficit

def test_rg01_export_ir_deficit_hors_interets_plafond_10700(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG01-DEF2", "IR")
    _inserer_bien_locataire_flux(conn, "RG01-DEF2", "rg01def2", encaisse=100000)

    _inserer_depense(conn, "DEP-rg01def2-TRV", "RG01-DEF2", "bien-rg01def2",
                     "Travaux / Entretien", 2000000)
    conn.commit()
    conn.close()
    _ajouter_associe_unique(db_test, "RG01-DEF2")

    export = generer_export_fiscal(2026, "RG01-DEF2")
    val = {c: info["valeur"] for c, info in export["cases"].items()}

    assert val["261"] < 0
    assert val["250"] == 0
    deficit = -val["261"]
    assert deficit > 1070000
    assert val["4BC"] == 1070000
    assert val["4BB"] == deficit - 1070000

def test_rg01_export_ir_alertes_non_mappees_et_travaux(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG01-AL", "IR")
    _inserer_bien_locataire_flux(conn, "RG01-AL", "rg01al")

    _inserer_depense(conn, "DEP-rg01al-AU", "RG01-AL", "bien-rg01al",
                     "Autre", 12300)

    _inserer_depense(conn, "DEP-rg01al-TR", "RG01-AL", "bien-rg01al",
                     "Travaux / Entretien", 20000)
    conn.execute(
        """INSERT OR IGNORE INTO travaux
               (id_travaux, id_bien, date_debut, date_fin, description,
                montant_ttc, statut, deductible, date_paiement)
           VALUES ('TRV-RG01', 'bien-rg01al', '2026-03-01', '2026-03-15',
                   'Peinture', 20000, 'Terminé', 1, '2026-03-15')"""
    )
    conn.commit()
    conn.close()

    export = generer_export_fiscal(2026, "RG01-AL")

    assert any("hors calcul 2044" in a and "Autre" in a for a in export["alertes"])

    assert any("paie-t-elle un travail déjà saisi" in a and "art. 31 CGI" in a for a in export["alertes"])

def test_rg01_export_regime_vide_reste_v2_avec_avertissement(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG01-VIDE", "")
    _inserer_bien_locataire_flux(conn, "RG01-VIDE", "rg01vide", encaisse=200000)
    conn.commit()
    conn.close()

    export = generer_export_fiscal(2026, "RG01-VIDE")

    assert "110" in export["cases"]
    assert "260" in export["cases"]
    assert "211" not in export["cases"]
    assert export["formulaire"] == "2044 + 2042"
    assert any("Régime fiscal non renseigné" in a for a in export["alertes"])

    assert export["regime"] == "Non renseigné"

def test_rg01_export_lmnp_inchange(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG01-LMNP", "LMNP")
    _inserer_bien_locataire_flux(conn, "RG01-LMNP", "rg01lmnp", encaisse=300000)
    conn.commit()
    conn.close()

    export = generer_export_fiscal(2026, "RG01-LMNP")

    assert export["regime"] == "LMNP"
    assert "recettes_bic" in export["cases"]
    assert "resultat_bic" in export["cases"]
    assert "211" not in export["cases"]

def test_rg01_export_micro_foncier_part_loyer(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG01-MICRO", "Micro-foncier")
    _inserer_bien_locataire_flux(conn, "RG01-MICRO", "rg01micro",
                                 encaisse=300000)
    conn.commit()
    conn.close()

    export = generer_export_fiscal(2026, "RG01-MICRO")

    assert export["regime"] == "Micro-foncier"
    assert export["formulaire"] == "2042 (case 4BE)"
    assert export["cases"]["4BE"]["valeur"] == 270000
    assert "211" not in export["cases"]

def test_rg01_export_societe_inconnue_none(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    assert generer_export_fiscal(2026, "RG01-INEXISTANTE") is None

def test_rg01_route_http_export_ir_xlsx(app_test, db_test):
    """Documentation retirée de la version publique."""
    openpyxl = pytest.importorskip("openpyxl")
    import io

    from db.fiscal import get_synthese_2044

    _seed_ir_divergent(db_test, id_societe="RG01-HTTP", suffixe="rg01http")

    resp = app_test.get("/fiscal/export/RG01-HTTP?annee=2026")
    assert resp.status_code == 200

    s2044 = get_synthese_2044("RG01-HTTP", 2026)
    wb = openpyxl.load_workbook(io.BytesIO(resp.data))
    ws = wb.active
    lignes_xlsx = {
        str(ws.cell(row=r, column=1).value): ws.cell(row=r, column=3).value
        for r in range(3, ws.max_row + 1)
    }
    assert lignes_xlsx["211"] == round(s2044["lignes"]["211"]["montant"] / 100, 2)
    assert lignes_xlsx["240"] == round(s2044["lignes"]["240"]["montant"] / 100, 2)
    assert lignes_xlsx["261"] == round(s2044["lignes"]["261"]["montant"] / 100, 2)

def test_rg02_depense_sans_bien_ventilee_dans_sa_case(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_fiscale_v2

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG02-IR", "IR")

    _inserer_bien_locataire_flux(conn, "RG02-IR", "rg02ir", charges=0)
    _inserer_depense(conn, "DEP-rg02-TF", "RG02-IR", "bien-rg02ir",
                     "Taxe foncière", 90000)

    _inserer_depense(conn, "DEP-rg02-HB", "RG02-IR", "",
                     "Taxe foncière", 50000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "RG02-IR")["societes"][0]
    lf = s["lignes_formulaire"]

    assert lf["227"] == 90000 + 50000

    assert lf["222"] == 2000
    assert lf["260"] == 90000 + 50000 + 2000

    assert any("sans bien rattaché" in a and "500.00" in a for a in s["alertes"])

def test_rg02_depense_sans_bien_categorie_interets(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_fiscale_v2

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG02-INT", "IR")
    _inserer_bien_locataire_flux(conn, "RG02-INT", "rg02int", charges=0)
    _inserer_depense(conn, "DEP-rg02int-HB", "RG02-INT", "",
                     "Intérêts d'emprunt", 30000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "RG02-INT")["societes"][0]
    lf = s["lignes_formulaire"]

    assert lf["250"] == 30000
    assert lf["227"] == 0
    assert lf["260"] == 30000 + 2000

def test_rg02_copro_hors_bien_comptee_une_fois_dans_la_case_229(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_fiscale_v2

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG02-COPRO", "IR")
    _inserer_bien_locataire_flux(conn, "RG02-COPRO", "rg02copro", charges=0)
    _inserer_depense(conn, "DEP-rg02copro-HB", "RG02-COPRO", "",
                     "Charges de copropriété", 40000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "RG02-COPRO")["societes"][0]
    lf = s["lignes_formulaire"]

    assert lf["260"] == 40000 + 2000
    assert lf["229"] == 40000
    somme_detail = lf["221"] + lf["223"] + lf["224"] + lf["227"] + lf["250"]
    assert somme_detail == 0
    assert any("sans bien rattaché" in a and "400.00" in a for a in s["alertes"])

def test_rg02_export_regime_vide_porte_le_hors_bien_en_case(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import generer_export_fiscal

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "RG02-VIDE", "")
    _inserer_bien_locataire_flux(conn, "RG02-VIDE", "rg02vide", charges=0)
    _inserer_depense(conn, "DEP-rg02vide-HB", "RG02-VIDE", "",
                     "Taxe foncière", 50000)
    conn.commit()
    conn.close()

    export = generer_export_fiscal(2026, "RG02-VIDE")

    assert export["cases"]["227"]["valeur"] == 50000
    assert export["cases"]["260"]["valeur"] == 50000 + 2000
