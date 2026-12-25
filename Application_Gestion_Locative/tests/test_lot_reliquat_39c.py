"""Documentation retirée de la version publique."""
import sqlite3

from db.core import get_db_context
from db.fiscal import (
    _resultat_avant_amort_bic,
    calculer_stock_39c,
    get_synthese_fiscale_v2,
)

def _inserer_societe(conn, id_societe, regime='LMNP'):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, f"Société {id_societe}", regime),
    )

def _inserer_bien(conn, id_societe, id_bien):

    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, taxe_fonciere,
                assurance_annuelle, interet_emprunt, frais_gestion_pct)
           VALUES (?, ?, ?, 60.0, 0, 0, 0, 0)""",
        (id_bien, id_societe, f"1 rue {id_bien}"),
    )

def _inserer_locataire(conn, id_bien, id_locataire):
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2015-01-01', 'Actif', 0)""",
        (id_locataire, f"Locataire {id_locataire}", id_bien),
    )

def _inserer_flux(conn, id_transaction, id_locataire, mois, loyer_hc, charges, encaisse):
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'Soldé', 0)""",
        (id_transaction, mois, id_locataire, loyer_hc, charges,
         loyer_hc + charges, encaisse),
    )

def _inserer_amortissement(conn, id_amort, id_bien, valeur_origine, duree_annees, date_debut):
    conn.execute(
        """INSERT OR IGNORE INTO amortissements
               (id_amort, id_bien, type_amort, libelle, valeur_origine,
                duree_annees, date_debut, cumul_amorti, statut)
           VALUES (?, ?, 'Bâti', 'Test', ?, ?, ?, 0, 'En cours')""",
        (id_amort, id_bien, valeur_origine, duree_annees, date_debut),
    )

def _inserer_depense(conn, id_depense, id_societe, id_bien, categorie, montant, date_depense):
    conn.execute(
        """INSERT OR IGNORE INTO depenses
               (id_depense, date_depense, categorie, libelle, montant,
                id_societe, id_bien, recuperable, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0)""",
        (id_depense, date_depense, categorie, categorie, montant, id_societe, id_bien),
    )

def _bien_avec_flux(conn, id_societe, suffixe, mois, loyer_hc, charges, encaisse):
    """Documentation retirée de la version publique."""
    id_bien = f"bien-{suffixe}"
    id_locataire = f"loc-{suffixe}"
    _inserer_bien(conn, id_societe, id_bien)
    _inserer_locataire(conn, id_bien, id_locataire)
    _inserer_flux(conn, f"FLX-{suffixe}-{mois}", id_locataire, mois,
                 loyer_hc, charges, encaisse)
    return id_bien

def _save_reliquat_39c(conn, id_societe, annee_reference, montant_centimes, note=''):
    """Documentation retirée de la version publique."""
    conn.execute(
        """INSERT OR REPLACE INTO reliquats_39c_initial
               (id_societe, annee_reference, montant_centimes, note, date_saisie)
           VALUES (?, ?, ?, ?, '2026-07-18')""",
        (id_societe, annee_reference, montant_centimes, note),
    )

def test_gabarit_trois_exercices_identiques(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-T1", "LMNP")
    _bien_avec_flux(conn, "R39C-T1", "t1", "2020-01", 500000, 0, 500000)

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES ('FLX-t1-2021', '2021-01', 'loc-t1', 500000, 0, 500000, 500000, 'Soldé', 0)"""
    )
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES ('FLX-t1-2022', '2022-01', 'loc-t1', 500000, 0, 500000, 500000, 'Soldé', 0)"""
    )
    _inserer_amortissement(conn, "AM-T1", "bien-t1", 8_000_000, 10, "2020-01-01")
    _save_reliquat_39c(conn, "R39C-T1", 2019, 0)
    conn.commit()
    conn.close()

    stock = calculer_stock_39c("R39C-T1", 2023)

    assert len(stock['detail_annees']) == 3
    ex1 = stock['detail_annees'][0]
    assert ex1['annee'] == 2020
    assert ex1['dotation'] == 800000
    assert ex1['plafond'] == 500000
    assert ex1['deduit'] == 500000
    assert ex1['stock_apres'] == 300000

    assert stock['stock_anterieur'] == 900000

def test_annee_beneficiaire_absorbe_stock_et_dotation(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-T2", "LMNP")
    _bien_avec_flux(conn, "R39C-T2", "t2", "2020-01", 500000, 0, 500000)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES ('FLX-t2-2021', '2021-01', 'loc-t2', 500000, 0, 500000, 500000, 'Soldé', 0)"""
    )

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES ('FLX-t2-2022', '2022-01', 'loc-t2', 2000000, 0, 2000000, 2000000, 'Soldé', 0)"""
    )
    _inserer_amortissement(conn, "AM-T2", "bien-t2", 8_000_000, 10, "2020-01-01")
    _save_reliquat_39c(conn, "R39C-T2", 2019, 0)
    conn.commit()
    conn.close()

    stock = calculer_stock_39c("R39C-T2", 2023)

    ex3 = stock['detail_annees'][2]
    assert ex3['annee'] == 2022
    assert ex3['plafond'] == 2000000
    assert ex3['deduit'] == 1400000
    assert ex3['stock_apres'] == 0
    assert stock['stock_anterieur'] == 0

def test_resultat_negatif_plafond_zero(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-T3", "LMNP")
    _bien_avec_flux(conn, "R39C-T3", "t3", "2024-01", 100000, 200000, 100000)

    _inserer_depense(conn, "DEP-T3-ASS", "R39C-T3", "bien-t3", "Assurance", 200000, "2024-06-01")
    _inserer_amortissement(conn, "AM-T3", "bien-t3", 8_000_000, 10, "2024-01-01")
    _save_reliquat_39c(conn, "R39C-T3", 2023, 0)
    conn.commit()
    conn.close()

    stock = calculer_stock_39c("R39C-T3", 2025)

    ex1 = stock['detail_annees'][0]
    assert ex1['dotation'] == 800000
    assert ex1['plafond'] == 0
    assert ex1['deduit'] == 0
    assert ex1['stock_apres'] == 800000
    assert stock['stock_anterieur'] == 800000

def test_parite_plafond_v2(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-T4", "LMNP")
    _bien_avec_flux(conn, "R39C-T4", "t4", "2025-01", 700000, 100000, 750000)
    _inserer_depense(conn, "DEP-T4-HB", "R39C-T4", "", "Assurance", 15000, "2025-06-01")
    conn.commit()
    conn.close()

    with get_db_context() as conn2:
        resultat_miroir = _resultat_avant_amort_bic(conn2, "R39C-T4", 2025)

    s = get_synthese_fiscale_v2(2025, "R39C-T4")
    resultat_v2 = s['societes'][0]['lignes_formulaire']['resultat_avant_amort']

    assert resultat_miroir == resultat_v2

    assert resultat_miroir == 800000 - (100000 + 15000)

def test_stock_initial_saisi_redeploie_dans_v2(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-T5", "LMNP")
    _bien_avec_flux(conn, "R39C-T5", "t5", "2023-01", 300000, 0, 300000)

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES ('FLX-t5-2024', '2024-01', 'loc-t5', 1000000, 0, 1000000, 1000000, 'Soldé', 0)"""
    )
    _inserer_amortissement(conn, "AM-T5", "bien-t5", 5_000_000, 10, "2023-01-01")
    _save_reliquat_39c(conn, "R39C-T5", 2022, 1_200_000)
    conn.commit()
    conn.close()

    stock = calculer_stock_39c("R39C-T5", 2024)
    assert stock['stock_anterieur'] == 1_400_000

    s = get_synthese_fiscale_v2(2024, "R39C-T5")
    lf = s['societes'][0]['lignes_formulaire']
    assert lf['stock_39c_anterieur'] == 1_400_000

    assert lf['amortissements_bic'] == 500_000
    assert lf['resultat_avant_amort'] == 1_000_000
    assert lf['conso_stock_39c'] == 500_000
    assert lf['conso_stock_39c'] > 0
    assert lf['amort_deductible'] == lf['amortissements_bic'] + lf['conso_stock_39c']
    assert lf['amort_deductible'] == 1_000_000
    assert lf['stock_39c_final'] == 900_000
    assert lf['differe_39c_annee'] == 0

    assert lf['resultat_bic'] == lf['resultat_avant_amort'] - lf['amort_deductible']
    assert lf['resultat_bic'] == 0

def test_non_regression_sans_saisie_ni_differe(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-T6", "LMNP")
    _bien_avec_flux(conn, "R39C-T6", "t6", "2026-01", 1000000, 0, 1000000)
    _inserer_amortissement(conn, "AM-T6", "bien-t6", 5_000_000, 10, "2026-01-01")
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2026, "R39C-T6")
    lf = s['societes'][0]['lignes_formulaire']

    assert lf['amort_deductible'] == 500000
    assert lf['stock_39c_anterieur'] == 0
    assert lf['conso_stock_39c'] == 0
    assert lf['differe_39c_annee'] == 0
    assert lf['stock_39c_final'] == 0
    assert not any('Report 39 C' in a for a in s['societes'][0]['alertes'])

def test_ui_enregistrer_prerempli_supprimer_et_bloc_conditionnel(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-T7-LMNP", "LMNP")
    _inserer_societe(conn, "R39C-T7-IR", "IR")
    conn.commit()
    conn.close()

    resp = app_test.post(
        "/societes/R39C-T7-LMNP/reliquat_39c/enregistrer",
        data={
            "reliquat_39c_montant": "1234.56",
            "reliquat_39c_annee_reference": "2024",
            "reliquat_39c_note": "Note de test",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT annee_reference, montant_centimes, note FROM reliquats_39c_initial "
        "WHERE id_societe=?", ("R39C-T7-LMNP",),
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 2024
    assert row[1] == 123456
    assert row[2] == "Note de test"

    resp = app_test.get("/societes/R39C-T7-LMNP/modifier")
    html = resp.data.decode("utf-8")
    assert "Amortissements différés (art. 39 C)" in html
    assert "1234.56" in html
    assert "2024" in html
    assert "Note de test" in html

    resp = app_test.post(
        "/societes/R39C-T7-LMNP/reliquat_39c/enregistrer",
        data={"reliquat_39c_montant": "", "reliquat_39c_annee_reference": ""},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT * FROM reliquats_39c_initial WHERE id_societe=?", ("R39C-T7-LMNP",),
    ).fetchone()
    conn.close()
    assert row is None

    resp = app_test.get("/societes/R39C-T7-IR/modifier")
    html = resp.data.decode("utf-8")
    assert "Amortissements différés (art. 39 C)" not in html

def test_migration_table_presente_et_idempotente(db_test):
    import database

    database.init_db()

    conn = sqlite3.connect(db_test)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(reliquats_39c_initial)").fetchall()]
    conn.close()

    for attendu in ('id_societe', 'annee_reference', 'montant_centimes', 'note', 'date_saisie'):
        assert attendu in cols

def test_alerte_visible_art_39c_et_quatre_montants(db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-T9", "LMNP")
    _bien_avec_flux(conn, "R39C-T9", "t9", "2025-01", 100000, 0, 100000)
    _inserer_amortissement(conn, "AM-T9", "bien-t9", 2_000_000, 10, "2025-01-01")
    _save_reliquat_39c(conn, "R39C-T9", 2024, 300000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2025, "R39C-T9")
    ligne = s['societes'][0]
    lf = ligne['lignes_formulaire']

    assert lf['stock_39c_anterieur'] == 300000
    assert lf['conso_stock_39c'] == 0
    assert lf['differe_39c_annee'] == 100000
    assert lf['stock_39c_final'] == 400000

    alertes_39c = [a for a in ligne['alertes'] if 'Report 39 C' in a]
    assert len(alertes_39c) == 1
    texte = alertes_39c[0]
    assert 'art. 39 C' in texte
    assert '3000€' in texte
    assert '0€' in texte
    assert '1000€' in texte
    assert '4000€' in texte

def test_edition_retroactive_flux_passe_recalcule_le_stock(db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-T10", "LMNP")
    _bien_avec_flux(conn, "R39C-T10", "t10", "2024-01", 500000, 0, 500000)
    _inserer_amortissement(conn, "AM-T10", "bien-t10", 8_000_000, 10, "2024-01-01")
    _save_reliquat_39c(conn, "R39C-T10", 2023, 0)
    conn.commit()
    conn.close()

    stock_avant = calculer_stock_39c("R39C-T10", 2025)
    assert stock_avant['stock_anterieur'] == 300000

    conn = sqlite3.connect(db_test)
    conn.execute(
        "UPDATE flux_financiers SET loyer_hc_appele=?, total_appele=? WHERE id_transaction=?",
        (2000000, 2000000, "FLX-t10-2024-01"),
    )
    conn.commit()
    conn.close()

    stock_apres = calculer_stock_39c("R39C-T10", 2025)
    assert stock_apres['stock_anterieur'] == 0
    assert stock_apres['stock_anterieur'] != stock_avant['stock_anterieur']

def test_h1_saisie_anachronique_ignoree_et_alerte(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-H1", "LMNP")
    _bien_avec_flux(conn, "R39C-H1", "h1", "2024-01", 500000, 0, 500000)
    _inserer_amortissement(conn, "AM-H1", "bien-h1", 5_000_000, 10, "2024-01-01")
    _save_reliquat_39c(conn, "R39C-H1", 2024, 1_200_000)
    conn.commit()
    conn.close()

    stock_egal = calculer_stock_39c("R39C-H1", 2024)
    assert stock_egal['saisie_posterieure'] is True
    assert stock_egal['annee_reference'] == 2024
    assert stock_egal['stock_anterieur'] == 0

    stock_avant = calculer_stock_39c("R39C-H1", 2023)
    assert stock_avant['saisie_posterieure'] is True
    assert stock_avant['annee_reference'] == 2024
    assert stock_avant['stock_anterieur'] == 0

    s = get_synthese_fiscale_v2(2024, "R39C-H1")
    lf = s['societes'][0]['lignes_formulaire']
    assert lf['stock_39c_anterieur'] == 0

    alertes_h1 = [a for a in s['societes'][0]['alertes'] if 'état au 31/12/2024' in a]
    assert len(alertes_h1) == 1
    assert "ne s'applique pas à cet exercice antérieur" in alertes_h1[0]

def test_h3_montant_non_numerique_rejete_sans_ecriture(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-H3", "LMNP")
    conn.commit()
    conn.close()

    resp = app_test.post(
        "/societes/R39C-H3/reliquat_39c/enregistrer",
        data={
            "reliquat_39c_montant": "12000.00",
            "reliquat_39c_annee_reference": "2024",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200

    resp = app_test.post(
        "/societes/R39C-H3/reliquat_39c/enregistrer",
        data={
            "reliquat_39c_montant": "abc",
            "reliquat_39c_annee_reference": "2024",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Montant invalide" in html

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT montant_centimes FROM reliquats_39c_initial WHERE id_societe=?",
        ("R39C-H3",),
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 1_200_000

def test_h5a_route_refuse_saisie_hors_lmnp_lmp(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-H5A", "IR")
    conn.commit()
    conn.close()

    resp = app_test.post(
        "/societes/R39C-H5A/reliquat_39c/enregistrer",
        data={
            "reliquat_39c_montant": "5000.00",
            "reliquat_39c_annee_reference": "2024",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "LMNP ou LMP" in html

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT * FROM reliquats_39c_initial WHERE id_societe=?",
        ("R39C-H5A",),
    ).fetchone()
    conn.close()
    assert row is None

def test_h5b_lmp_saisie_sans_effet_mais_alerte(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, "R39C-H5B", "LMP")
    _bien_avec_flux(conn, "R39C-H5B", "h5b", "2025-01", 1000000, 0, 1000000)
    _inserer_amortissement(conn, "AM-H5B", "bien-h5b", 5_000_000, 10, "2025-01-01")
    _save_reliquat_39c(conn, "R39C-H5B", 2024, 500000)
    conn.commit()
    conn.close()

    s = get_synthese_fiscale_v2(2025, "R39C-H5B")
    ligne = s['societes'][0]
    lf = ligne['lignes_formulaire']

    assert lf['amort_deductible'] == lf['amortissements_bic']
    assert lf['stock_39c_anterieur'] == 0
    assert lf['conso_stock_39c'] == 0
    assert lf['differe_39c_annee'] == 0
    assert lf['stock_39c_final'] == 0

    alertes_lmp = [a for a in ligne['alertes'] if 'sans effet en LMP' in a]
    assert len(alertes_lmp) == 1
    assert 'art. 39 C II' in alertes_lmp[0]
