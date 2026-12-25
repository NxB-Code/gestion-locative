"""Documentation retirée de la version publique."""
from datetime import date

import pytest

from db import revision_irl
from db.fiscal._commun import fonds_retenu, lire_229, point_part_fonds_non_saisie
from db.fiscal.moteur_ir import calculer_ir
from tests.ir1_outils import (
    BIEN_A, BIEN_B, BIEN_C, BRUT_229_N, FONDS_N, LIGNE_229_N, LIGNE_229_N1_B_NULL, LIGNE_229_N1_B_VENTILE, PAR_BIEN_N, SOC,
    annee_n, annee_n1, depense, semer_pret_partiel, semer_pret_toute_l_annee, semer_s_ir1, sql,
)

CODE_POINT = 'part_fonds_travaux_non_saisie'

@pytest.fixture(autouse=True)
def _horloge_figee_avant_l_echeance(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(revision_irl, 'aujourdhui', lambda: date(annee_n(), 3, 1))

def lire_229_lignes(db, annee):
    import sqlite3
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return lire_229(conn, SOC, annee)
    finally:
        conn.close()

def points(calcul):
    return [a for a in calcul['temoins']['alertes_provisoires'] if a['code'] == CODE_POINT]

def somme_par_bien(calcul, code='229'):
    return sum(entree[code] for entree in calcul['par_bien'].values())

def test_s_ir1_annee_n_ligne_et_par_bien(db_test):
    semer_s_ir1(db_test)
    c = calculer_ir(SOC, annee_n())
    assert c['lignes']['229'] == 98555 == LIGNE_229_N
    assert c['par_bien'][BIEN_A]['229'] == 59107 == PAR_BIEN_N[BIEN_A]
    assert c['par_bien'][BIEN_B]['229'] == 39448 == PAR_BIEN_N[BIEN_B]
    assert somme_par_bien(c) == 98555
    assert c['par_bien']['']['229'] == 0
    assert c['lignes']['240'] == 98555 + 4000
    assert c['lignes']['261'] == 1680000 - 102555

def test_s_ir1_annee_n_temoin_information_et_aucun_point(db_test):
    semer_s_ir1(db_test)
    c = calculer_ir(SOC, annee_n())
    t = c['temoins']['fonds_travaux_229']
    assert (t['brut'], t['fonds'], t['nombre'], t['fonds_nombre']) == (110659, 12104, 3, 2) == (BRUT_229_N, FONDS_N, 3, 2)
    assert t['sans_part'] == []
    assert points(c) == []
    ligne = [d for d in c['temoins']['depenses_non_deductibles']
             if d['categorie'] == 'Cotisation au fonds de travaux (copropriété), non déductible à son versement']
    assert [(d['nombre'], d['montant']) for d in ligne] == [(2, 12104)]

    assert c['temoins']['charges_par_categorie'] == {'Charges de copropriété': 110659}
    assert c['lignes']['229'] + t['fonds'] == 110659

def test_la_ligne_du_temoin_porte_une_entree_par_depense_dans_l_ordre_des_dates(db_test):
    semer_s_ir1(db_test)
    lignes = calculer_ir(SOC, annee_n())['temoins']['fonds_travaux_229']['lignes']
    assert [(l['id_depense'], l['montant'], l['part'], l['fonds'], l['pont']) for l in lignes] == [
        ('D-IR1-13', 2999, 0, 0, False), ('D-IR1-12', 63211, 7103, 7103, False), ('D-IR1-11', 44449, 5001, 5001, False)]

def test_n_moins_1_b_non_ventile_point_sans_le_pont(db_test):
    semer_s_ir1(db_test)
    c = calculer_ir(SOC, annee_n1())
    assert c['lignes']['229'] == 194001 == LIGNE_229_N1_B_NULL
    (p,) = points(c)
    assert p['nombre'] == 2 and p['montant'] == 85000
    assert sorted(d['id_depense'] for d in c['temoins']['fonds_travaux_229']['sans_part']) == ['D-IR1-02', 'D-IR1-04']
    assert p['id_depense'] == 'D-IR1-04'
    assert p['code'] == CODE_POINT and p['libelle_lien'] == 'Renseigner le fonds de travaux'
    assert p['lien'] == f'/fiscal/2072/{SOC}?annee={annee_n1()}#fonds-travaux'
    assert 'ligne des provisions pour charges de copropriété (229 de la 2044)' in p['message']
    assert 'ligne 14' not in p['message'] and 'ligne 13' not in p['message']

def test_n_moins_1_b_ventile_aucun_point(db_test):
    semer_s_ir1(db_test, annee_n1_parts_b={'D-IR1-02': 4551, 'D-IR1-04': 4549})
    c = calculer_ir(SOC, annee_n1())
    assert c['lignes']['229'] == 184901 == LIGNE_229_N1_B_VENTILE
    assert points(c) == []
    assert c['temoins']['fonds_travaux_229']['fonds'] == 23100

def test_le_pont_ignore_une_part_semee_en_sql(db_test):
    semer_s_ir1(db_test)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 2000 WHERE id_depense = 'D-IR1-05'")
    c = calculer_ir(SOC, annee_n1())
    assert c['lignes']['229'] == 194001
    ligne = [l for l in c['temoins']['fonds_travaux_229']['lignes'] if l['id_depense'] == 'D-IR1-05']
    assert [(l['pont'], l['fonds']) for l in ligne] == [(True, 0)]

def test_fonds_retenu_bords():
    assert fonds_retenu(1000, None) == 0
    assert fonds_retenu(1000, 0) == 0
    assert fonds_retenu(1000, 1000) == 1000
    assert fonds_retenu(1000, 1001) == 0
    assert fonds_retenu(1000, -5) == 0
    assert fonds_retenu(-300, 100) == 0

def test_part_egale_au_montant_et_part_au_dela_semee_en_sql(db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir1(db_test, avec_n1=False)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 63211 WHERE id_depense = 'D-IR1-12'")
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 44449 WHERE id_depense = 'D-IR1-11'")
    sql(db_test, "UPDATE depenses SET montant = 44448 WHERE id_depense = 'D-IR1-11'")
    c = calculer_ir(SOC, annee_n())
    assert c['par_bien'][BIEN_A]['229'] == 2999
    assert c['par_bien'][BIEN_B]['229'] == 44448
    assert c['lignes']['229'] == 2999 + 44448
    (p,) = points(c)
    assert (p['nombre'], p['montant'], p['id_depense']) == (1, 44448, 'D-IR1-11')
    assert 'à vérifier' in p['message'] and 'supérieure' in p['message']
    t = c['temoins']['fonds_travaux_229']
    assert [d['id_depense'] for d in t['sans_part']] == ['D-IR1-11']
    assert (t['fonds'], t['fonds_nombre']) == (63211, 1)
    lignes = lire_229_lignes(db_test, annee_n())
    assert lignes['sans_part']['nombre'] == 1 and lignes['renseignees'] == 2

def test_part_zero_differe_de_null(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = NULL WHERE id_depense = 'D-IR1-13'")
    (p,) = points(calculer_ir(SOC, annee_n()))
    assert (p['nombre'], p['montant']) == (1, 2999)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 0 WHERE id_depense = 'D-IR1-13'")
    assert points(calculer_ir(SOC, annee_n())) == []

def test_part_sur_depense_recuperable_ou_hors_229_ignoree(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    depense(db_test, 'D-IR1-41', f'{annee_n()}-04-04', BIEN_A, 10000, 3000, recuperable=1)
    depense(db_test, 'D-IR1-42', f'{annee_n()}-04-05', BIEN_A, 20000, 4000, categorie='Assurance')
    depense(db_test, 'D-IR1-43', f'{annee_n()}-04-06', BIEN_A, 30000, 5000, archive=1)
    c = calculer_ir(SOC, annee_n())
    assert c['lignes']['229'] == 98555 and c['lignes']['223'] == 20000
    assert c['temoins']['fonds_travaux_229']['fonds'] == 12104
    assert points(c) == []

def test_honoraires_de_syndic_en_221_ne_sont_pas_lus(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    depense(db_test, 'D-IR1-44', f'{annee_n()}-04-07', BIEN_A, 20000, None, categorie='Honoraires syndic')
    c = calculer_ir(SOC, annee_n())
    assert c['lignes']['221'] == 20000
    assert points(c) == [] and c['lignes']['229'] == 98555

def test_depense_sans_bien_et_bien_d_une_autre_societe(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    depense(db_test, 'D-IR1-45', f'{annee_n()}-04-08', None, 5001, 1001)
    c = calculer_ir(SOC, annee_n())
    assert c['lignes']['229'] == 98555 + 4000
    assert c['par_bien']['']['229'] == 4000 and somme_par_bien(c) == c['lignes']['229']

def test_depense_d_un_bien_d_une_autre_societe_part_retiree_dans_la_cle_vide(db_test):
    from tests.ir1_outils import semer_societe
    semer_s_ir1(db_test, avec_n1=False)
    semer_societe(db_test, id_soc='SOC-AUTRE', biens=('BX-IR1',))
    depense(db_test, 'D-IR1-46', f'{annee_n()}-04-09', 'BX-IR1', 6000, 1000)
    c = calculer_ir(SOC, annee_n())
    assert c['lignes']['229'] == 98555 + 5000
    assert c['par_bien']['']['229'] == 5000 and somme_par_bien(c) == c['lignes']['229']

def test_bien_prete_toute_l_annee_229_retiree_une_seule_fois_et_aucun_point(db_test):
    semer_pret_toute_l_annee(db_test)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 5000 WHERE id_depense = 'D-IR1-21'")
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 6000 WHERE id_depense = 'D-IR1-23'")
    c = calculer_ir(SOC, annee_n())
    assert c['lignes']['229'] == 20001 - 6000
    assert c['par_bien'][BIEN_C]['229'] == 0 and c['par_bien'][BIEN_A]['229'] == 14001
    assert points(c) == []
    t = c['temoins']['fonds_travaux_229']
    assert [d['id_depense'] for d in t['sans_part']] == []

def test_bien_prete_toute_l_annee_sans_part_identique_a_master(db_test):
    semer_pret_toute_l_annee(db_test)
    c = calculer_ir(SOC, annee_n())
    assert c['lignes']['229'] == 20001 and c['lignes']['261'] == 1655999
    (p,) = points(c)
    assert (p['nombre'], p['montant']) == (1, 20001)

def test_pret_partiel_prorata_sur_la_nette_et_valeurs_de_master(db_test):
    semer_pret_partiel(db_test)
    c = calculer_ir(SOC, annee_n())
    assert c['lignes']['229'] == 27275 and c['lignes']['261'] == 2486725
    assert c['par_bien'][BIEN_C]['229'] == 27275 and c['par_bien']['']['229'] == 0
    (p,) = points(c)
    assert (p['nombre'], p['montant']) == (2, 55003)

def test_pret_partiel_avec_part_prorata_sur_la_nette(db_test):
    semer_pret_partiel(db_test, part=10003)
    c = calculer_ir(SOC, annee_n())

    assert c['lignes']['229'] == 22315
    assert c['par_bien'][BIEN_C]['229'] == 22315 and c['par_bien']['']['229'] == 0
    (p,) = points(c)
    assert (p['nombre'], p['montant']) == (1, 15000)

def test_tamarix_like_sans_part_identique_a_master(db_test):
    semer_s_ir1(db_test, sans_parts=True)
    n = calculer_ir(SOC, annee_n())
    assert n['lignes']['229'] == 110659 and n['lignes']['240'] == 114659 and n['lignes']['261'] == 1565341
    assert n['par_bien'][BIEN_A]['229'] == 66210 and n['par_bien'][BIEN_B]['229'] == 44449
    n1 = calculer_ir(SOC, annee_n1())
    assert n1['lignes']['229'] == 208001 and n1['lignes']['261'] == 1467999
    assert (n1['par_bien'][BIEN_A]['229'], n1['par_bien'][BIEN_B]['229']) == (123001, 85000)
    assert [d for d in n['temoins']['depenses_non_deductibles'] if 'fonds de travaux' in d['categorie']] == []

def test_une_part_a_zero_partout_ne_change_aucun_montant(db_test):
    semer_s_ir1(db_test, sans_parts=True)
    avant = calculer_ir(SOC, annee_n())
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 0 WHERE part_fonds_travaux IS NULL")
    apres = calculer_ir(SOC, annee_n())
    assert apres['lignes'] == avant['lignes'] and apres['par_bien'] == avant['par_bien']
    assert points(avant) != [] and points(apres) == []

def test_depense_229_a_montant_null_ne_leve_aucun_point(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
                 "archive) VALUES ('D-R1-NUL', ?, 'Charges de copropriété', 'x', NULL, ?, ?, 0, 0)",
        (f'{annee_n()}-05-05', SOC, BIEN_A))
    c = calculer_ir(SOC, annee_n())
    assert points(c) == []
    assert c['lignes']['229'] == 98555
    ligne = [l for l in c['temoins']['fonds_travaux_229']['lignes'] if l['id_depense'] == 'D-R1-NUL']
    assert [(l['montant'], l['fonds']) for l in ligne] == [(0, 0)]

def test_part_nulle_du_payeur_d_une_facture_repartie_classee_en_copropriete_ne_leve_aucun_point(db_test):
    from tests.ir1_outils import semer_societe
    semer_s_ir1(db_test, avec_n1=False)
    semer_societe(db_test, id_soc='SOC-R1-B', biens=('BR1',))
    sql(db_test, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, id_societe_payeuse, cle) "
                 "VALUES ('FR-R1', ?, 'Charges de copropriété', 50000, ?, 'montants')", (f'{annee_n()}-06-06', SOC))
    sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
                 "archive, id_facture_repartie, rang_repartition) VALUES ('D-R1-FR0', ?, 'Charges de copropriété', 'x', 0, ?, "
                 "NULL, 0, 0, 'FR-R1', 0)", (f'{annee_n()}-06-06', SOC))
    c = calculer_ir(SOC, annee_n())
    assert [l['montant'] for l in c['temoins']['fonds_travaux_229']['lignes'] if l['id_depense'] == 'D-R1-FR0'] == [0]
    assert points(c) == [] and c['lignes']['229'] == 98555

def test_bien_meuble_d_une_personne_physique_229_retiree_une_seule_fois_et_aucun_point(db_test):
    from tests.ir1_outils import semer_societe
    semer_societe(db_test, forme='Personne physique')
    sql(db_test, "UPDATE biens SET regime_location = 'Meublé' WHERE id_bien = ?", (BIEN_A,))
    depense(db_test, 'D-IR1-51', f'{annee_n()}-03-03', BIEN_A, 10000, 3000)
    depense(db_test, 'D-IR1-52', f'{annee_n()}-03-04', BIEN_A, 5000, None)
    depense(db_test, 'D-IR1-53', f'{annee_n()}-03-05', BIEN_B, 20000, 4000)
    c = calculer_ir(SOC, annee_n())
    assert c['lignes']['229'] == 16000
    assert c['par_bien'][BIEN_A]['229'] == 0 and c['par_bien'][BIEN_B]['229'] == 16000
    assert points(c) == []
    assert c['temoins']['fonds_travaux_229']['sans_part'] == []
    assert c['temoins']['fonds_travaux_229']['fonds'] == 7000

def test_lire_229_est_le_lecteur_unique(db_test):
    import sqlite3
    semer_s_ir1(db_test)
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        n = lire_229(conn, SOC, annee_n())
        n1 = lire_229(conn, SOC, annee_n1())
        autre = lire_229(conn, 'SOC-INCONNUE', annee_n())
    finally:
        conn.close()
    assert (n['brut'], n['fonds'], n['net'], n['renseignees']) == (110659, 12104, 98555, 3)
    assert (n1['brut'], n1['fonds'], n1['net']) == (208001, 14000, 194001)
    assert n1['sans_part']['nombre'] == 2 and n1['renseignees'] == 2
    assert (autre['brut'], autre['nombre'], autre['sans_part']['nombre']) == (0, 0, 0)

def test_point_part_fonds_non_saisie_vide_et_message():
    assert point_part_fonds_non_saisie([], SOC, 2026) is None
    p = point_part_fonds_non_saisie([{'id_depense': 'X', 'id_bien': '', 'categorie': 'c', 'montant': 12345}], SOC, 2026)
    assert p['nombre'] == 1 and p['montant'] == 12345 and p['id_depense'] == 'X'
    assert 'appel de copropriété sans part' in p['message'] and '(229 de la 2044) de 2026' in p['message']
