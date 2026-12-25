"""Documentation retirée de la version publique."""
import sqlite3

from db.fiscal import (
    _arrondi_demi_haut,
    calculer_amortissements,
    get_crl_societe,
    get_tva_collectee_lmnp,
)
from db.tva_nature_loyer import ecrire_nature_loyer_tva
from services.comptabilite_controle import _ventiler_encaissement

ANNEE = 2026

def _seed_societe(conn, id_societe, regime):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, f"Société {id_societe}", regime),
    )

def _assujettir(conn, id_societe, id_bien, nature='ttc'):
    """Documentation retirée de la version publique."""
    conn.execute("UPDATE societes SET assujetti_tva = 1 WHERE id_societe = ?", (id_societe,))
    ecrire_nature_loyer_tva(id_bien, id_societe, nature, conn)

def _seed_bien_crl(conn, id_bien, id_societe, annee_construction, taux_tva=0):
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2,
                annee_construction, taux_tva, archive)
           VALUES (?, ?, ?, 50.0, ?, ?, 0)""",
        (id_bien, id_societe, f"1 rue {id_bien}", annee_construction, taux_tva),
    )

def _seed_bien_tva(conn, id_bien, id_societe, taux_tva, type_activite='Para-hôtelier'):
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2,
                taux_tva, type_activite_lmnp, archive)
           VALUES (?, ?, ?, 25.0, ?, ?, 0)""",
        (id_bien, id_societe, f"1 rue {id_bien}", taux_tva, type_activite),
    )

def _seed_locataire(conn, id_locataire, id_bien):
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire)
           VALUES (?, ?, ?, '2020-01-01', 'Actif')""",
        (id_locataire, f"Locataire {id_locataire}", id_bien),
    )

    conn.execute("UPDATE locataires SET provisions_regularisees = 'oui', impots_refactures = 0 WHERE id_locataire = ?",
                 (id_locataire,))

def _seed_flux(conn, id_transaction, id_locataire, mois_facturation,
               loyer_hc_appele, charges_appelees, total_encaisse_reel):
    total_appele = loyer_hc_appele + charges_appelees
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, statut_paiement, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'Soldé', 0)""",
        (id_transaction, mois_facturation, id_locataire,
         loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel),
    )

def _seed_amortissement(conn, id_amort, id_bien, valeur_origine, duree_annees,
                         date_debut, libelle='Plan', type_amort='Mobilier'):
    conn.execute(
        """INSERT INTO amortissements
               (id_amort, id_bien, type_amort, libelle, valeur_origine,
                duree_annees, date_debut, cumul_amorti, statut)
           VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'En cours')""",
        (id_amort, id_bien, type_amort, libelle, valeur_origine, duree_annees,
         date_debut),
    )

def test_1_crl_demi_centime_identique_ancienne_formule(db_test):
    """Documentation retirée de la version publique."""
    for assiette in (620, 44, 183060, 1, 999, 40000, 0):
        ancienne = (assiette * 25 + 500) // 1000
        nouvelle = _arrondi_demi_haut(assiette * 25, 1000)
        assert nouvelle == ancienne
    assert _arrondi_demi_haut(620 * 25, 1000) == 16

    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD1', 'IS')
    _seed_bien_crl(conn, 'BIEN_MD1', 'SOC_MD1', annee_construction=2000)
    _seed_locataire(conn, 'LOC_MD1', 'BIEN_MD1')
    for mois in range(1, 13):
        _seed_flux(conn, f'FLX_MD1_{mois:02d}', 'LOC_MD1', f'2026-{mois:02d}',
                   15255, 0, 15255)
    conn.commit()
    conn.close()

    res = get_crl_societe('SOC_MD1', 2026)
    ligne = next(l for l in res['lignes'] if l['id_bien'] == 'BIEN_MD1')
    assert ligne['assiette'] == 183060
    assert ligne['crl'] == 4577

def test_2_tva_demi_centime_exact_annuel_et_periode(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD2', 'LMNP')
    _seed_bien_tva(conn, 'BIEN_MD2', 'SOC_MD2', taux_tva=10)
    _seed_locataire(conn, 'LOC_MD2', 'BIEN_MD2')

    _seed_flux(conn, 'FLX_MD2_01', 'LOC_MD2', '2026-03', 12345, 0, 12345)
    _assujettir(conn, 'SOC_MD2', 'BIEN_MD2')
    conn.commit()
    conn.close()

    assert round(12345 * 10 / 100) == 1234

    res_annee = get_tva_collectee_lmnp(2026, 'SOC_MD2')
    assert res_annee['detail'][0]['loyers_ttc'] == 12345
    assert res_annee['tva_collectee'] == 1122

    res_mois = get_tva_collectee_lmnp(2026, 'SOC_MD2', granularite='mois')
    periodes = {p['periode']: p for p in res_mois['periodes']}
    assert periodes['2026-03']['tva'] == 1122
    assert res_mois['tva_collectee'] == 1122

def test_3_tva_taux_5_5_pourcent_valeur_calculee_a_la_main(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD3', 'LMNP')
    _seed_bien_tva(conn, 'BIEN_MD3', 'SOC_MD3', taux_tva=5.5)
    _seed_locataire(conn, 'LOC_MD3', 'BIEN_MD3')
    _seed_flux(conn, 'FLX_MD3_01', 'LOC_MD3', '2026-05', 13333, 0, 13333)
    _assujettir(conn, 'SOC_MD3', 'BIEN_MD3')
    conn.commit()
    conn.close()

    res = get_tva_collectee_lmnp(2026, 'SOC_MD3')
    assert res['tva_collectee'] == 695

def test_4_tva_negatif_non_multiple_parite_plancher(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD4', 'LMNP')
    _seed_bien_tva(conn, 'BIEN_MD4', 'SOC_MD4', taux_tva=10)
    _seed_locataire(conn, 'LOC_MD4', 'BIEN_MD4')
    loyer_hc, charges, encaisse = 10000, 3000, -2500
    assert (encaisse * loyer_hc) % (loyer_hc + charges) != 0
    _seed_flux(conn, 'FLX_MD4_01', 'LOC_MD4', '2026-06', loyer_hc, charges, encaisse)
    _assujettir(conn, 'SOC_MD4', 'BIEN_MD4')
    conn.commit()
    conn.close()

    part_loyer_attendue, _ = _ventiler_encaissement(loyer_hc, charges, encaisse)
    res = get_tva_collectee_lmnp(2026, 'SOC_MD4')
    assert part_loyer_attendue == -1924
    assert res['detail'][0]['loyers_ttc'] == part_loyer_attendue
    assert res['detail'][0]['tva'] == -175
    assert res['tva_collectee'] == -175

def test_5_mois_mixte_positif_et_negatif_somme_des_ventilations(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD5', 'LMNP')
    _seed_bien_tva(conn, 'BIEN_MD5', 'SOC_MD5', taux_tva=10)
    _seed_locataire(conn, 'LOC_MD5', 'BIEN_MD5')
    ligne_positive = (10000, 0, 10000)
    ligne_negative = (10000, 3000, -2500)
    _seed_flux(conn, 'FLX_MD5_01', 'LOC_MD5', '2026-01', *ligne_positive)
    _seed_flux(conn, 'FLX_MD5_02', 'LOC_MD5', '2026-02', *ligne_negative)
    _assujettir(conn, 'SOC_MD5', 'BIEN_MD5')
    conn.commit()
    conn.close()

    attendu = sum(
        _ventiler_encaissement(l[0], l[1], l[2])[0]
        for l in (ligne_positive, ligne_negative)
    )
    res = get_tva_collectee_lmnp(2026, 'SOC_MD5')
    assert attendu == 8076
    assert res['detail'][0]['loyers_ttc'] == attendu
    assert res['detail'][0]['tva'] == 734
    assert res['tva_collectee'] == 734

def test_6_repli_appels_nuls_encaisse_negatif_tout_au_loyer(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD6', 'LMNP')
    _seed_bien_tva(conn, 'BIEN_MD6', 'SOC_MD6', taux_tva=10)
    _seed_locataire(conn, 'LOC_MD6', 'BIEN_MD6')
    _seed_flux(conn, 'FLX_MD6_01', 'LOC_MD6', '2026-04', 0, 0, -1500)
    _assujettir(conn, 'SOC_MD6', 'BIEN_MD6')
    conn.commit()
    conn.close()

    part_loyer_attendue, part_charges_attendue = _ventiler_encaissement(0, 0, -1500)
    assert part_loyer_attendue == -1500
    assert part_charges_attendue == 0
    res = get_tva_collectee_lmnp(2026, 'SOC_MD6')
    assert res['detail'][0]['loyers_ttc'] == part_loyer_attendue
    assert res['detail'][0]['tva'] == -136
    assert res['tva_collectee'] == -136

def test_7_amortissement_acheve_emet_sa_ligne_et_le_cumul_l_inclut(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD7', 'LMNP')
    _seed_bien_crl(conn, 'BIEN_MD7', 'SOC_MD7', annee_construction=2000)

    _seed_amortissement(conn, 'AM_MD7_ACHEVE', 'BIEN_MD7', 700000, 7,
                         '2015-01-01', libelle='Mobilier soldé')

    _seed_amortissement(conn, 'AM_MD7_ACTIF', 'BIEN_MD7', 300000, 10,
                         '2020-01-01', libelle='Travaux en cours')
    conn.commit()
    conn.close()

    res = calculer_amortissements('BIEN_MD7', 2026)
    assert len(res['details']) == 2

    par_id = {d['id_amort']: d for d in res['details']}
    acheve = par_id['AM_MD7_ACHEVE']
    assert acheve['dotation_annuelle'] == 0
    assert acheve['reste_a_amortir'] == 0
    assert acheve['termine'] is True
    assert acheve['cumul_avant'] == 700000
    assert acheve['cumul_apres'] == 700000

    actif = par_id['AM_MD7_ACTIF']
    assert actif['dotation_annuelle'] == 30000
    assert actif['termine'] is False

    assert res['total_dotation'] == 30000

    assert res['total_cumul'] == 910000

def test_8_ecran_badge_amorti_pour_composant_acheve(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD8', 'LMNP')
    _seed_bien_crl(conn, 'BIEN_MD8', 'SOC_MD8', annee_construction=2000)

    _seed_amortissement(conn, 'AM_MD8_ACHEVE', 'BIEN_MD8', 500000, 5,
                         '2000-01-01', libelle='Plan soldé de longue date')
    conn.commit()
    conn.close()

    resp = app_test.get('/biens/BIEN_MD8/amortissement')
    assert resp.status_code == 200
    html = resp.data.decode('utf-8')
    assert html.count('badge-success">Amorti</span>') >= 2

def test_9_annee_terminale_comportement_inchange(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD9', 'LMNP')
    _seed_bien_crl(conn, 'BIEN_MD9', 'SOC_MD9', annee_construction=2000)

    _seed_amortissement(conn, 'AM_MD9', 'BIEN_MD9', 700000, 7, '2015-01-01')
    conn.commit()
    conn.close()

    res = calculer_amortissements('BIEN_MD9', 2021)
    assert len(res['details']) == 1
    d = res['details'][0]
    assert d['dotation_annuelle'] == 100000
    assert d['reste_a_amortir'] == 0
    assert d['termine'] is True
    assert res['total_dotation'] == 100000

def test_10_tva_taux_8_75_pourcent_pour_dix_mille(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD10', 'LMNP')
    _seed_bien_tva(conn, 'BIEN_MD10', 'SOC_MD10', taux_tva=8.75)
    _seed_locataire(conn, 'LOC_MD10', 'BIEN_MD10')
    _seed_flux(conn, 'FLX_MD10_01', 'LOC_MD10', '2026-07', 10000, 0, 10000)
    _assujettir(conn, 'SOC_MD10', 'BIEN_MD10')
    conn.commit()
    conn.close()

    assert int(round(8.75 * 10)) == 88
    assert _arrondi_demi_haut(10000 * 88, 1000) == 880
    assert _arrondi_demi_haut(10000 * 88, 1000 + 88) == 809

    res = get_tva_collectee_lmnp(2026, 'SOC_MD10')
    assert res['detail'][0]['loyers_ttc'] == 10000
    assert res['tva_collectee'] == 805

def test_11_tva_parite_plancher_negatif_multiple_exact_denominateur(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD11', 'LMNP')
    _seed_bien_tva(conn, 'BIEN_MD11', 'SOC_MD11', taux_tva=10)
    _seed_locataire(conn, 'LOC_MD11', 'BIEN_MD11')
    loyer_hc, charges, encaisse = 8000, 2000, -5000
    assert (encaisse * loyer_hc) % (loyer_hc + charges) == 0
    _seed_flux(conn, 'FLX_MD11_01', 'LOC_MD11', '2026-08', loyer_hc, charges, encaisse)
    _assujettir(conn, 'SOC_MD11', 'BIEN_MD11')
    conn.commit()
    conn.close()

    part_loyer_attendue, _ = _ventiler_encaissement(loyer_hc, charges, encaisse)
    res = get_tva_collectee_lmnp(2026, 'SOC_MD11')
    assert part_loyer_attendue == -4000
    assert res['detail'][0]['loyers_ttc'] == part_loyer_attendue
    assert res['detail'][0]['tva'] == -364
    assert res['tva_collectee'] == -364

def test_12_tva_charges_appelees_null_legacy_ventilation_loyer_seul(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'SOC_MD12', 'LMNP')
    _seed_bien_tva(conn, 'BIEN_MD12', 'SOC_MD12', taux_tva=10)
    _seed_locataire(conn, 'LOC_MD12', 'BIEN_MD12')
    loyer_hc, encaisse = 7000, -1500

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, statut_paiement, archive)
           VALUES (?, ?, ?, ?, NULL, ?, ?, 'Soldé', 0)""",
        ('FLX_MD12_01', '2026-09', 'LOC_MD12', loyer_hc, loyer_hc, encaisse),
    )
    _assujettir(conn, 'SOC_MD12', 'BIEN_MD12')
    conn.commit()
    conn.close()

    part_loyer_attendue, _ = _ventiler_encaissement(loyer_hc, 0, encaisse)
    res = get_tva_collectee_lmnp(2026, 'SOC_MD12')
    assert res['detail'][0]['loyers_ttc'] == part_loyer_attendue
    assert res['detail'][0]['loyers_ttc'] == -1500
    assert res['detail'][0]['loyers_ttc'] != 0
    assert res['detail'][0]['tva'] == -136
