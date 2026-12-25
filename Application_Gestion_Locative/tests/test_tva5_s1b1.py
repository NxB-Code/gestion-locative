# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.fiscal.tva_echeance import ContexteTVA, sql_tva_en_sus, sql_tva_figee, tva_a_figer, tva_figee_pour_loyer
from db.ventilation_loyers import parts_tva_encaissees

def flux(loyer=50000, charges=5000, taux=1000, tva=5000):
    return {'loyer_hc_appele': loyer, 'charges_appelees': charges, 'taux_tva_pdm': taux, 'tva_appelee': tva}

D2 = flux()

def ctx(statut, nature=None, taux_pdm=1000):
    return ContexteTVA(etat='taxe' if statut == 'taxe' else 'hors_champ', motif=None, nature=nature, taux_pdm=taux_pdm,
                       carte='IS' if statut != 'sans_carte' else None, statut=statut, adresse='Adresse BX')

FICHE_HT, FICHE_TTC = ctx('taxe', 'ht'), ctx('taxe', 'ttc')

def test_tva5_parts_tva_deux_niveaux_deux_paiements_de_6_centimes():

    parts = parts_tva_encaissees(D2, {'2026-03-05': 6, '2026-03-20': 6})
    assert parts == {'2026-03-05': 0, '2026-03-20': 1}
    assert sum(parts.values()) == 1

@pytest.mark.parametrize('paiements, attendu', [
    ({'2026-03-05': 60000}, {'2026-03-05': 5000}),
    ({'2026-03-05': 30000}, {'2026-03-05': 2500}),
    ({'2026-03-05': 4986}, {'2026-03-05': 416}),
    ({'2026-03-05': 65000}, {'2026-03-05': 5417}),
    ({'2026-03-05': 4986, '2026-04-05': 55014}, {'2026-03-05': 416, '2026-04-05': 4585}),
])
def test_tva5_parts_tva_calculs_ecrits(paiements, attendu):
    assert parts_tva_encaissees(D2, paiements) == attendu

def test_tva5_parts_tva_o11bis_somme_50_01():
    parts = parts_tva_encaissees(D2, {'2026-03-05': 4986, '2026-04-05': 55014})
    assert sum(parts.values()) == 5001

def test_tva5_parts_tva_reliquat_a_la_derniere_date_du_mois_i1():

    par_date = {'2026-05-02': 10001, '2026-05-09': 20003, '2026-05-30': 5}
    parts = parts_tva_encaissees(D2, par_date)
    total = sum(par_date.values())

    assert sum(parts.values()) == 2501
    assert parts['2026-05-02'] == 10001 * 2501 // total and parts['2026-05-09'] == 20003 * 2501 // total
    assert parts['2026-05-30'] == 2501 - parts['2026-05-02'] - parts['2026-05-09']

def test_tva5_parts_tva_i2_annee_somme_des_mois_jamais_un_second_calcul():

    parts = parts_tva_encaissees(D2, {'2026-03-05': 4986, '2026-04-05': 4986})
    assert sum(parts.values()) == 832

def test_tva5_parts_tva_mois_a_somme_nulle_donne_0_par_date():

    assert parts_tva_encaissees(D2, {'2026-03-05': 6000, '2026-03-20': -6000}) == {'2026-03-05': 0, '2026-03-20': 0}

def test_tva5_n5_dict_sans_taux_leve_keyerror():
    sans_taux = {'loyer_hc_appele': 50000, 'charges_appelees': 5000, 'tva_appelee': 5000}
    with pytest.raises(KeyError):
        parts_tva_encaissees(sans_taux, {'2026-03-05': 60000})

def test_tva5_n5_dict_sans_taux_leve_keyerror_meme_a_tva_nulle():
    sans_taux = {'loyer_hc_appele': 50000, 'charges_appelees': 5000, 'tva_appelee': 0}
    with pytest.raises(KeyError):
        parts_tva_encaissees(sans_taux, {'2026-03-05': 60000})

def test_tva5_n5_dict_sans_tva_leve_keyerror():
    with pytest.raises(KeyError):
        parts_tva_encaissees({'loyer_hc_appele': 50000, 'charges_appelees': 5000, 'taux_tva_pdm': 1000}, {'2026-03-05': 60000})

def test_tva5_n5_row_sans_taux_leve_indexerror():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    ligne = conn.execute("SELECT 50000 AS loyer_hc_appele, 5000 AS charges_appelees, 5000 AS tva_appelee").fetchone()
    with pytest.raises(IndexError):
        parts_tva_encaissees(ligne, {'2026-03-05': 60000})

def test_tva5_n5_tva_non_nulle_sans_taux_leve_tva_illisible():

    from db.fiscal.tva_echeance import TvaIllisible
    for taux in (None, 0):
        with pytest.raises(TvaIllisible, match='TVA en sus sans taux figé'):
            parts_tva_encaissees(flux(taux=taux, tva=5000), {'2026-03-05': 60000})

def test_tva5_n5_tva_nulle_donne_part_0_partout():
    paiements = {'2026-03-05': 60000, '2026-04-05': 100}
    zeros = {'2026-03-05': 0, '2026-04-05': 0}
    assert parts_tva_encaissees(flux(taux=None, tva=0), paiements) == zeros
    assert parts_tva_encaissees(flux(taux=0, tva=0), paiements) == zeros
    assert parts_tva_encaissees(flux(taux=1000, tva=0), paiements) == zeros
    assert parts_tva_encaissees(flux(loyer=0, charges=0, taux=1000, tva=0), paiements) == zeros
    assert parts_tva_encaissees(D2, {}) == {}

def test_tva5_n5_dict_sans_loyer_donne_part_0():
    assert parts_tva_encaissees({'total_appele': 1}, {'2026-03-05': 60000}) == {'2026-03-05': 0}

def test_tva5_sql_tva_figee_sans_alias_texte_exact():
    assert sql_tva_figee(None) == "taux_tva_pdm AS taux_tva_pdm, COALESCE(tva_appelee, 0) AS tva_appelee, tva_base_ht AS tva_base_ht"
    assert sql_tva_en_sus(None) == "COALESCE(tva_appelee, 0) AS tva_appelee"

def test_tva5_sql_tva_figee_avec_alias():
    assert sql_tva_figee('f') == ("f.taux_tva_pdm AS taux_tva_pdm, COALESCE(f.tva_appelee, 0) AS tva_appelee, "
                                  "f.tva_base_ht AS tva_base_ht")
    assert sql_tva_figee() == sql_tva_figee('f')
    assert sql_tva_en_sus('f2') == "COALESCE(f2.tva_appelee, 0) AS tva_appelee"

def test_tva5_sql_tva_figee_executable_et_taux_null_garde_son_sens():
    conn = sqlite3.connect(':memory:')
    conn.execute("CREATE TABLE flux_financiers (taux_tva_pdm INTEGER, tva_appelee INTEGER, tva_base_ht INTEGER)")
    conn.execute("INSERT INTO flux_financiers VALUES (NULL, NULL, NULL)")
    assert conn.execute(f"SELECT {sql_tva_figee(None)} FROM flux_financiers").fetchone() == (None, 0, None)
    assert conn.execute(f"SELECT {sql_tva_figee('f')} FROM flux_financiers f").fetchone() == (None, 0, None)

def test_tva5_a_figer_regle_1_nature_ht_figee():

    assert tva_a_figer(D2, 60000, FICHE_TTC) == (1000, 6000, 60000)
    assert tva_a_figer(D2, 60000, ctx('non_taxe')) == (1000, 6000, 60000)

def test_tva5_a_figer_regle_2_nature_ttc_figee():
    ttc = flux(loyer=55000, charges=0, taux=1000, tva=0)
    assert tva_a_figer(ttc, 60000, FICHE_HT) == (1000, 0, None)

def test_tva5_a_figer_regle_3_indeterminee_prend_la_nature_de_la_fiche():
    franchise = flux(loyer=0, charges=0, taux=1000, tva=0)
    assert tva_a_figer(franchise, 50000, FICHE_HT) == (1000, 5000, 50000)
    assert tva_a_figer(franchise, 50000, FICHE_TTC) == (1000, 0, None)
    assert tva_a_figer(franchise, 50000, ctx('non_taxe')) == (1000, 0, None)
    assert tva_a_figer(franchise, 50000, ctx('a_renseigner')) == (1000, 0, None)

def test_tva5_a_figer_regle_4_taux_null_ou_0_couple_inchange():

    assert tva_a_figer(flux(taux=None, tva=0), 60000, FICHE_HT) == (None, 0, None)
    assert tva_a_figer(flux(taux=0, tva=0), 60000, FICHE_HT) == (0, 0, None)

def test_tva5_a_figer_regle_5_forcer_calcul_vivant_selon_les_quatre_statuts():

    ancien = flux(taux=None, tva=0)
    assert tva_a_figer(ancien, 50000, FICHE_HT, forcer=True) == (1000, 5000, 50000)
    assert tva_a_figer(ancien, 50000, FICHE_TTC, forcer=True) == (1000, 0, None)
    assert tva_a_figer(D2, 50000, ctx('non_taxe'), forcer=True) == (0, 0, None)
    assert tva_a_figer(D2, 50000, ctx('sans_carte'), forcer=True) == (None, 0, None)
    assert tva_a_figer(D2, 50000, ctx('a_renseigner'), forcer=True) == (None, 0, None)
    assert tva_a_figer(D2, 50000, ContexteTVA('taxe', None, 'ht', 2000, 'IS', 'taxe', 'x'), forcer=True) == (2000, 10000, 50000)

def test_tva5_a_figer_o16_ordre_lecture_avant_ecriture():

    avant = flux(loyer=0, charges=0, taux=1000, tva=0)
    assert tva_a_figer(avant, 50000, FICHE_HT) == (1000, 5000, 50000)

    apres = flux(loyer=50000, charges=0, taux=1000, tva=0)
    assert tva_a_figer(apres, 50000, FICHE_HT) == (1000, 0, None)

def test_tva5_figee_pour_loyer_prorata_sur_la_nature_figee():
    assert tva_figee_pour_loyer(D2, 25000) == 2500
    plein = flux(loyer=100005, charges=5000, taux=1000, tva=10001)
    assert tva_figee_pour_loyer(plein, 50002) == 5000

def test_tva5_figee_pour_loyer_ttc_et_sans_taux_valent_0():
    assert tva_figee_pour_loyer(flux(loyer=55000, taux=1000, tva=0), 27500) == 0
    assert tva_figee_pour_loyer(flux(loyer=0, charges=0, taux=1000, tva=0), 27500) == 0
    assert tva_figee_pour_loyer(flux(taux=None, tva=0), 25000) == 0
    assert tva_figee_pour_loyer(flux(taux=0, tva=0), 25000) == 0

def test_tva5_figee_pour_loyer_acces_strict_au_taux():
    with pytest.raises(KeyError):
        tva_figee_pour_loyer({'loyer_hc_appele': 50000, 'charges_appelees': 5000, 'tva_appelee': 5000}, 25000)
