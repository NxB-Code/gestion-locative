"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.fiscal.moteur_ir import calculer_ir
from db.fonds_travaux_copro import NOMS_DECLENCHEURS_BORNE
from tests.ir1_outils import BIEN_A, SOC, annee_n, depense, semer_s_ir1, semer_societe, sql

CODE_POINT = 'part_fonds_travaux_non_saisie'

def ecrire_refuse(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        with pytest.raises(sqlite3.IntegrityError, match='hors de'):
            conn.execute(requete, params)
    finally:
        conn.close()

def test_b_la_base_refuse_en_sql_brut_une_part_negative_ou_superieure_au_montant(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    assert {n for (n,) in sql(db_test, "SELECT name FROM sqlite_master WHERE type = 'trigger'")} >= set(NOMS_DECLENCHEURS_BORNE)
    for part in (-1, 63212):
        ecrire_refuse(db_test, "UPDATE depenses SET part_fonds_travaux = ? WHERE id_depense = 'D-IR1-12'", (part,))
    semer_societe(db_test, id_soc=SOC)
    for part in (-1, 100001):
        ecrire_refuse(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                               "recuperable, archive, part_fonds_travaux) VALUES ('D-NEUVE', ?, 'Charges de copropriété', 'x', "
                               "100000, ?, ?, 0, 0, ?)", (f'{annee_n()}-02-02', SOC, BIEN_A, part))
    assert sql(db_test, "SELECT part_fonds_travaux FROM depenses WHERE id_depense = 'D-IR1-12'") == [(7103,)]
    assert sql(db_test, "SELECT count(*) FROM depenses WHERE id_depense = 'D-NEUVE'") == [(0,)]

def test_b_les_bornes_elles_memes_et_null_sont_acceptees(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 63211 WHERE id_depense = 'D-IR1-12'")
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 0 WHERE id_depense = 'D-IR1-12'")
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = NULL WHERE id_depense = 'D-IR1-12'")
    assert sql(db_test, "SELECT part_fonds_travaux FROM depenses WHERE id_depense = 'D-IR1-12'") == [(None,)]

def test_b_corriger_le_montant_n_est_jamais_bloque_par_la_borne(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    sql(db_test, "UPDATE depenses SET montant = 5000 WHERE id_depense = 'D-IR1-12'")
    assert sql(db_test, "SELECT montant, part_fonds_travaux FROM depenses WHERE id_depense = 'D-IR1-12'") == [(5000, 7103)]

def test_a_part_devenue_superieure_au_montant_montree_a_verifier_jamais_ramenee(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    sql(db_test, "UPDATE depenses SET montant = 5000 WHERE id_depense = 'D-IR1-12'")
    c = calculer_ir(SOC, annee_n())
    (p,) = [a for a in c['temoins']['alertes_provisoires'] if a['code'] == CODE_POINT]
    assert (p['nombre'], p['montant'], p['id_depense']) == (1, 5000, 'D-IR1-12')
    assert 'à vérifier' in p['message'] and 'supérieure' in p['message'] and 'est pas retenue' in p['message']
    t = c['temoins']['fonds_travaux_229']
    assert [(d['id_depense'], d['part_incoherente']) for d in t['sans_part']] == [('D-IR1-12', True)]
    assert t['fonds'] == 5001
    assert c['par_bien'][BIEN_A]['229'] == 5000 + 2999

def test_a_part_negative_semee_hors_ecran_montree_a_verifier_jamais_ramenee_a_zero(db_test):
    semer_s_ir1(db_test, avec_n1=False)
    for nom in NOMS_DECLENCHEURS_BORNE:
        sql(db_test, f"DROP TRIGGER {nom}")
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = -5 WHERE id_depense = 'D-IR1-12'")
    c = calculer_ir(SOC, annee_n())
    (p,) = [a for a in c['temoins']['alertes_provisoires'] if a['code'] == CODE_POINT]
    assert (p['nombre'], p['montant'], p['id_depense']) == (1, 63211, 'D-IR1-12')
    assert 'à vérifier' in p['message'] and 'négative' in p['message']
    assert [(d['id_depense'], d['part_incoherente']) for d in c['temoins']['fonds_travaux_229']['sans_part']] == [('D-IR1-12', True)]
    assert c['par_bien'][BIEN_A]['229'] == 63211 + 2999
