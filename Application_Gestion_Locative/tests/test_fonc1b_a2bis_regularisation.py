"""Documentation retirée de la version publique."""
import sqlite3

from db.quittances_presentation import regularisations_a_imprimer

LOC = 'LOC_A2B3'
AUTRE = 'LOC_A2B3_AUTRE'
STATUT_OK = 'Régularisé'

def _socle(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC_A2B3', 'SCI Fictive', 0)")
    conn.execute("""INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
                    VALUES ('BIEN_A2B3', 'SOC_A2B3', '1 rue Fictive', 40.0, 0)""")
    for loc in (LOC, AUTRE):
        conn.execute("""INSERT OR IGNORE INTO locataires
                            (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire,
                             loyer_hc_bail, charges_bail, quote_part_charges)
                        VALUES (?, 'Locataire Fictif', 'BIEN_A2B3', '2024-01-01', 'Actif', 90000, 10000, 1.0)""", (loc,))
    conn.commit()
    conn.close()

def _reg(db_path, id_reg, annee, date_reg, ecart=12345, statut=STATUT_OK, archive=0, loc=LOC):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("""INSERT INTO regularisations_charges
                        (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut, date_reg, archive)
                    VALUES (?, ?, ?, 90000, 100000, ?, ?, ?, ?)""",
                 (id_reg, annee, loc, ecart, statut, date_reg, archive))
    conn.commit()
    conn.close()

T2 = ('2026-04', '2026-06')

def test_a_trimestre_avec_regularisation_rend_annee_et_ecart_lu_en_centimes(db_test):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    _reg(db_test, 'REG-2025-A', 2025, '2026-05-15')
    assert regularisations_a_imprimer(LOC, *T2) == [{'annee': 2025, 'ecart': 12345}]

def test_b_trimestre_sans_regularisation_dans_la_periode_rend_liste_vide(db_test):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    _reg(db_test, 'REG-2024-B', 2024, '2026-03-31', ecart=555)
    _reg(db_test, 'REG-2025-B', 2025, '2026-07-01', ecart=666)
    assert regularisations_a_imprimer(LOC, *T2) == []

def test_i_ligne_sans_montant_n_est_pas_rendue_jamais_comme_zero(db_test):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    _reg(db_test, 'REG-2024-I', 2024, '2026-05-10')
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET ecart = NULL WHERE id_reg = 'REG-2024-I'")
    conn.commit()
    conn.close()
    _reg(db_test, 'REG-2025-I', 2025, '2026-05-20', ecart=8765)
    assert regularisations_a_imprimer(LOC, *T2) == [{'annee': 2025, 'ecart': 8765}]

def test_c_mensuelle_du_mois_de_date_reg(db_test):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    _reg(db_test, 'REG-2025-C', 2025, '2026-05-20', ecart=-4321)
    assert regularisations_a_imprimer(LOC, '2026-05', '2026-05') == [{'annee': 2025, 'ecart': -4321}]
    assert regularisations_a_imprimer(LOC, '2026-04', '2026-04') == []
    assert regularisations_a_imprimer(LOC, '2026-06', '2026-06') == []

def test_d_statut_a_regulariser_absente(db_test):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    _reg(db_test, 'REG-2025-D', 2025, '2026-05-15', statut='A régulariser')
    assert regularisations_a_imprimer(LOC, *T2) == []

def test_e_archivee_absente(db_test):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    _reg(db_test, 'REG-2025-E', 2025, '2026-05-15', archive=1)
    assert regularisations_a_imprimer(LOC, *T2) == []

def test_f_date_reg_hors_periode_absente_bornes_incluses(db_test):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    _reg(db_test, 'REG-2022-F', 2022, '2026-03-31', ecart=111)
    _reg(db_test, 'REG-2023-F', 2023, '2026-04-01', ecart=222)
    _reg(db_test, 'REG-2024-F', 2024, '2026-06-30', ecart=333)
    _reg(db_test, 'REG-2025-F', 2025, '2026-07-01', ecart=444)
    assert regularisations_a_imprimer(LOC, *T2) == [{'annee': 2023, 'ecart': 222}, {'annee': 2024, 'ecart': 333}]

def test_g_ligne_d_un_autre_locataire_absente(db_test):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    _reg(db_test, 'REG-2025-G', 2025, '2026-05-15', ecart=777, loc=AUTRE)
    assert regularisations_a_imprimer(LOC, *T2) == []
    assert regularisations_a_imprimer(AUTRE, *T2) == [{'annee': 2025, 'ecart': 777}]

def test_h_les_deux_constantes_de_statut_sont_egales_a_regularise():
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import STATUT_REGULARISE
    from routes.locatif.regularisations_statut import STATUTS_REGULARISATION
    assert STATUT_REGULARISE == STATUTS_REGULARISATION[1] == 'Régularisé'
