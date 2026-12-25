"""Documentation retirée de la version publique."""
import sqlite3

from db.loyers import ajouter_paiement_detail, generer_flux_mensuels
from db.quittances_presentation import (mois_du_trimestre, solde_anterieur, solde_anterieur_locataire,
                                        solde_apres_periode)
from db.ventilation_loyers import ventiler_paiements

LOYER, CHARGES = 60000, 4631
P = 64631
LOC = 'loc_a2b2'

def _f(mois, enc=0):
    return {'id_transaction': f'Q-{mois}-L', 'mois_facturation': mois,
            'loyer_hc_appele': LOYER, 'charges_appelees': CHARGES, 'total_encaisse_reel': enc,
            'taux_tva_pdm': None, 'tva_appelee': 0}

def _ventile(encaisses_par_mois, ouverture=0, mois_reprise=None):
    return ventiler_paiements([_f(m, e) for m, e in encaisses_par_mois], ouverture, mois_reprise=mois_reprise)

def test_a_solde_anterieur_non_nul_et_mois_sans_flux_ignore():
    """Documentation retirée de la version publique."""
    v = _ventile([('2026-01', 50000), ('2026-03', 20000), ('2026-04', 0)])
    assert solde_anterieur(v, '2026-04') == 59262
    assert solde_anterieur(v, '2026-03') == 14631
    assert solde_anterieur(v, '2026-02') == 14631

def test_a_aucune_ventilation_solde_anterieur_rend_none():
    assert solde_anterieur(None, '2026-01') is None
    assert solde_apres_periode(None, '2026-03') is None

def test_b_premier_mois_rend_le_solde_d_ouverture():
    """Documentation retirée de la version publique."""
    v = _ventile([('2026-01', 5000), ('2026-02', 0)], ouverture=15000)
    assert solde_anterieur(v, '2026-01') == 15000

    assert solde_anterieur(v, '2026-02') == 74631

def test_b_ouverture_en_credit_est_negative():
    v = _ventile([('2026-01', 0)], ouverture=-4000)
    assert solde_anterieur(v, '2026-01') == -4000

def test_b_avant_la_reprise_rend_none_et_a_la_reprise_l_ouverture():
    """Documentation retirée de la version publique."""
    v = _ventile([('2026-03', 50000), ('2026-04', 0)], ouverture=12345, mois_reprise='2026-03')
    assert solde_anterieur(v, '2026-02') is None
    assert solde_anterieur(v, '2026-01') is None
    assert solde_anterieur(v, '2026-03') == 12345
    assert solde_apres_periode(v, '2026-02') is None
    assert solde_apres_periode(v, '2026-03') == 26976
    assert solde_anterieur(v, '2026-04') == 26976

def test_c_mois_du_trimestre():
    assert mois_du_trimestre(2026, 1) == ('2026-01', '2026-02', '2026-03')
    assert mois_du_trimestre(2026, 2) == ('2026-04', '2026-05', '2026-06')
    assert mois_du_trimestre(2026, 3) == ('2026-07', '2026-08', '2026-09')
    assert mois_du_trimestre(2026, 4) == ('2026-10', '2026-11', '2026-12')

def _t1_t2():

    return _ventile([('2026-01', 50000), ('2026-02', 60000), ('2026-03', 80000), ('2026-04', 0)], ouverture=10000)

def test_c_trimestre_solde_avant_le_premier_mois():
    """Documentation retirée de la version publique."""
    v = _t1_t2()
    assert solde_anterieur(v, mois_du_trimestre(2026, 1)[0]) == 10000
    assert solde_anterieur(v, mois_du_trimestre(2026, 2)[0]) == 13893

def test_d_net_a_payer_du_trimestre_et_du_mois():
    """Documentation retirée de la version publique."""
    v = _t1_t2()
    assert solde_apres_periode(v, mois_du_trimestre(2026, 1)[2]) == 13893
    assert solde_apres_periode(v, '2026-04') == 78524
    assert solde_apres_periode(v, '2026-01') == 24631

def test_d_net_a_payer_periode_avant_tout_flux_est_l_ouverture():
    v = _ventile([('2026-05', 0)], ouverture=7000)
    assert solde_apres_periode(v, '2026-03') == 7000

def test_e_trop_percu_solde_negatif():
    """Documentation retirée de la version publique."""
    v = _ventile([('2026-01', 150000), ('2026-02', 0)])
    assert solde_anterieur(v, '2026-02') == -85369
    assert solde_apres_periode(v, '2026-01') == -85369

def _seed(db_path, ouverture):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_a2b2', 'SCI A2B2', 0)")
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('bien_a2b2', 'soc_a2b2', '1 rue A2B2', 40.0, 0)")
    conn.execute(
        "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        "statut_locataire, loyer_hc_bail, charges_bail, solde_ouverture, email_contact, consentement_email) "
        "VALUES (?, 'Locataire A2B2', 'bien_a2b2', '2024-01-01', 'Actif', ?, ?, ?, 'a2b2@example.test', 1)",
        (LOC, LOYER, CHARGES, ouverture))
    conn.commit()
    conn.close()

def test_chargeur_depuis_la_base(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed(db_test, 10000)
    for mois in ('2026-01', '2026-02', '2026-03'):
        generer_flux_mensuels(mois)
    ajouter_paiement_detail(f'Q-2026-01-{LOC}', '2026-01-15', P, 'Virement', 'REF-A2B2', '',
                            autoriser_trop_percu=True, autoriser_date_future=True)
    assert solde_anterieur_locataire(LOC, '2026-01') == 10000
    assert solde_anterieur_locataire(LOC, '2026-03') == 74631
    assert solde_anterieur_locataire('loc_inconnu', '2026-03') is None
