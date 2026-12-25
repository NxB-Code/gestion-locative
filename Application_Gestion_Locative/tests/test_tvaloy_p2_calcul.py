# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import importlib
import importlib.util
import inspect
import sqlite3

import pytest

from db.fiscal import tva_echeance as te
from db.fiscal.tva_echeance import ContexteTVA, TvaIllisible, tva_du_flux, tva_echeance
from db.schema import ID_MIGRATION_FONC1B_BIENS_BAUX, MIGRATIONS_VERSIONNEES

MODULE_MIGRATION = 'db.migration_tvaloy_p2_bail'
COLONNES = (('locataires', 'provisions_regularisees', 'TEXT'), ('locataires', 'impots_refactures', 'INTEGER'),
            ('flux_financiers', 'tva_base_ht', 'INTEGER'))

def ctx(statut, nature=None, taux_pdm=1000):
    """Documentation retirée de la version publique."""
    return ContexteTVA(etat='taxe' if statut == 'taxe' else 'hors_champ', motif=None, nature=nature, taux_pdm=taux_pdm,
                       carte='IS' if statut != 'sans_carte' else None, statut=statut, adresse='1 rue Fictive')

HT = ctx('taxe', 'ht')
TTC = ctx('taxe', 'ttc')
NT = ctx('non_taxe', taux_pdm=0)
SC = ctx('sans_carte', taux_pdm=0)

def _exige_parametres():
    params = inspect.signature(tva_echeance).parameters
    assert 'regularisees' in params and 'impots' in params, \
        f"tva_echeance sans les paramètres neufs regularisees et impots : paramètres lus {list(params)}"

def _ech(loyer=100000, charges=15000, remise=0, contexte=HT, forfait=0, **neufs):
    """Documentation retirée de la version publique."""
    _exige_parametres()
    return tva_echeance(loyer, charges, remise, contexte, forfait, **neufs)

def _verifie(e, cas, **attendu):
    lu = {k: getattr(e, k) for k in attendu}
    assert lu == attendu, f"{cas} : lu {lu}, attendu {attendu}"

def _sans_tva(e, cas, statut, total, **autres):
    """Documentation retirée de la version publique."""
    _verifie(e, cas, statut=statut, taux_pdm=None, base_ht=None, tva=None, loyer_ttc=None, tva_en_sus=0,
             charges_dans_base=0, total=total, **autres)

def _exige_figement():
    assert hasattr(te, 'figement_tva'), "C'est la fonction neuve figement_tva qui manque dans db.fiscal.tva_echeance"
    return te.figement_tva

def _exige_migration():
    assert importlib.util.find_spec(MODULE_MIGRATION) is not None, f"module {MODULE_MIGRATION} absent"
    return importlib.import_module(MODULE_MIGRATION)

def _flux(**autres):
    d = {'loyer_hc_appele': 100000, 'charges_appelees': 15000, 'taux_tva_pdm': 1000, 'tva_appelee': 11500}
    d.update(autres)
    return d

def test_c0_signature_parametres_neufs_nommes_seulement():
    params = inspect.signature(tva_echeance).parameters
    lu = {n: (params[n].kind.name, params[n].default) for n in ('regularisees', 'impots') if n in params}
    assert lu == {'regularisees': ('KEYWORD_ONLY', None), 'impots': ('KEYWORD_ONLY', None)}, f"C0 : lu {lu}"

def test_c1_regularisees_oui_impots_0_base_loyer_seul():
    e = _ech(regularisees='oui', impots=0)
    _verifie(e, 'C1', statut='taxe', base_ht=100000, tva=10000, loyer_ttc=110000, charges_dans_base=0,
             charges_hors_base=15000, total=125000)

def test_c2_regularisees_non_charges_dans_la_base():
    e = _ech(regularisees='non', impots=0)
    _verifie(e, 'C2', statut='taxe', base_ht=115000, tva=11500, charges_dans_base=15000, charges_hors_base=0, total=126500)

def test_c3_regularisees_oui_impots_dans_la_base():
    e = _ech(regularisees='oui', impots=5000)
    _verifie(e, 'C3', statut='taxe', base_ht=105000, tva=10500, charges_dans_base=5000, charges_hors_base=10000,
             total=125500)

def test_c4_regularisation_vide_none_a_renseigner():
    e = _ech(regularisees=None, impots=0)
    _sans_tva(e, 'C4', 'a_renseigner_bail', 115000, motif='regularisation')
    lu = getattr(te, 'A_RENSEIGNER_BAIL', None)
    assert lu == 'a_renseigner_bail', f"C4 : constante A_RENSEIGNER_BAIL lue {lu!r}"

def test_c4b_regularisation_vide_chaine_a_renseigner():
    e = _ech(regularisees='', impots=0)
    _sans_tva(e, 'C4b', 'a_renseigner_bail', 115000, motif='regularisation')

def test_c5_impots_vides_a_renseigner():
    e = _ech(regularisees='oui', impots=None)
    _sans_tva(e, 'C5', 'a_renseigner_bail', 115000, motif='impots')

def test_c5b_regularisation_avant_impots():
    e = _ech(regularisees=None, impots=None)
    _sans_tva(e, 'C5b', 'a_renseigner_bail', 115000, motif='regularisation')

def test_c5c_d_p2_8_non_et_impots_vides_impots_lus_0():
    e = _ech(regularisees='non', impots=None)
    _verifie(e, 'C5c', statut='taxe', base_ht=115000, tva=11500)

def test_c6_impots_au_dela_des_provisions_incoherents():
    e = _ech(regularisees='oui', impots=20000)
    _sans_tva(e, 'C6', 'impots_incoherents', 115000)
    lu = getattr(te, 'IMPOTS_INCOHERENTS', None)
    assert lu == 'impots_incoherents', f"C6 : constante IMPOTS_INCOHERENTS lue {lu!r}"

def test_c6b_impots_negatifs_incoherents():
    e = _ech(regularisees='oui', impots=-1)
    _verifie(e, 'C6b', statut='impots_incoherents', tva=None)

def test_c7_borne_impots_egaux_aux_provisions():
    e = _ech(regularisees='oui', impots=15000)
    _verifie(e, 'C7', statut='taxe', base_ht=115000, tva=11500)

def test_c8_forfait_et_impots_regularisees_oui():
    e = _ech(forfait=5000, regularisees='oui', impots=3000)
    _verifie(e, 'C8', statut='taxe', base_ht=108000, tva=10800, charges_dans_base=8000, charges_hors_base=7000)

def test_c9_forfait_compte_une_fois_regularisees_non():
    e = _ech(forfait=5000, regularisees='non', impots=3000)
    _verifie(e, 'C9', statut='taxe', base_ht=115000, tva=11500)

def test_c10_forfait_impots_au_dela_des_provisions():
    e = _ech(forfait=5000, regularisees='oui', impots=12000)
    _verifie(e, 'C10', statut='impots_incoherents', tva=None)

def test_c11_tva_comprise_avec_impots_bloque():
    e = _ech(loyer=110000, contexte=TTC, regularisees='oui', impots=3000)
    _sans_tva(e, 'C11', 'bloque_ttc_charges', 125000)
    lu = getattr(te, 'BLOQUE_TTC_CHARGES', None)
    assert lu == 'bloque_ttc_charges', f"C11 : constante BLOQUE_TTC_CHARGES lue {lu!r}"

def test_c12_tva_comprise_non_regularisees_bloque():
    e = _ech(loyer=110000, contexte=TTC, regularisees='non', impots=0)
    _verifie(e, 'C12', statut='bloque_ttc_charges', tva=None)

def test_c13_tva_comprise_oui_impots_0_comme_aujourd_hui():
    e = _ech(loyer=110000, contexte=TTC, regularisees='oui', impots=0)
    _verifie(e, 'C13', statut='taxe', tva=10000, base_ht=100000)

def test_c14_d_p2_6_provisions_nulles_vides_lus_oui_et_0():
    e = _ech(charges=5000, forfait=5000, regularisees=None, impots=None)
    _verifie(e, 'C14', statut='taxe', base_ht=105000, tva=10500)

def test_c14b_d_p2_6_tva_comprise_forfait_d2_garde():
    e = _ech(loyer=110000, charges=5000, contexte=TTC, forfait=5000, regularisees=None, impots=None)
    _verifie(e, 'C14b', statut='bloque_forfait_ttc', tva=None)

def test_c14c_provisions_nulles_impots_positifs_d3_sans_refus():

    e = _ech(charges=5000, forfait=5000, regularisees='oui', impots=3000)
    _verifie(e, 'C14c', statut='taxe', base_ht=105000, tva=10500)

def test_c15_temoin_non_taxe_sans_parametres_neufs():
    e = tva_echeance(100000, 15000, 0, NT)
    _verifie(e, 'C15', statut='non_taxe', tva=None)

def test_c16_non_taxe_parametres_vides_aucun_refus():
    e = _ech(contexte=NT, regularisees=None, impots=None)
    _verifie(e, 'C16', statut='non_taxe', tva=None)

def test_c17_valeur_libre_refusee():
    _exige_parametres()
    with pytest.raises(ValueError):
        tva_echeance(100000, 15000, 0, HT, 0, regularisees='Oui', impots=0)

def test_c18_remise_deduite_du_total():
    e = _ech(remise=5000, regularisees='oui', impots=0)
    _verifie(e, 'C18', statut='taxe', tva=10000, total=120000)

def test_c19_d_p2_6_impots_zero_provisions_nulles():
    e = _ech(charges=5000, forfait=5000, regularisees=None, impots=0)
    _verifie(e, 'C19', statut='taxe', base_ht=105000, tva=10500)

def test_c20_incoherents_avant_d2():
    e = _ech(loyer=110000, contexte=TTC, forfait=5000, regularisees='oui', impots=20000)
    _verifie(e, 'C20', statut='impots_incoherents', tva=None)

@pytest.mark.parametrize('valeur', [0, False, 'oui ', 'NON'])
def test_c21_regularisees_seulement_vide_oui_non(valeur):
    _exige_parametres()
    with pytest.raises(ValueError):
        tva_echeance(100000, 15000, 0, HT, 0, regularisees=valeur, impots=0)

def test_f1_base_figee_lue():
    e = tva_du_flux(_flux(tva_base_ht=115000))
    _verifie(e, 'F1', statut='taxe', base_ht=115000, tva=11500, charges_dans_base=15000, charges_hors_base=0, total=126500)

def test_f2_temoin_flux_sans_la_cle_base_loyer():
    e = tva_du_flux(_flux(tva_appelee=10000))
    _verifie(e, 'F2', statut='taxe', base_ht=100000, tva=10000, total=125000)

def test_f3_temoin_base_figee_nulle_base_loyer():
    e = tva_du_flux(_flux(tva_appelee=10000, tva_base_ht=None))
    _verifie(e, 'F3', statut='taxe', base_ht=100000, tva=10000, total=125000)

def test_f4_base_figee_sous_le_loyer_illisible():
    with pytest.raises(TvaIllisible):
        tva_du_flux(_flux(tva_base_ht=90000))

def test_f5_base_figee_au_dela_loyer_et_charges_illisible():
    with pytest.raises(TvaIllisible):
        tva_du_flux(_flux(tva_base_ht=120000))

def test_f6_row_sans_la_colonne_strict():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    try:
        ligne = conn.execute("SELECT 100000 AS loyer_hc_appele, 15000 AS charges_appelees, 1000 AS taux_tva_pdm, "
                             "10000 AS tva_appelee, 0 AS remise_base, 0 AS remise_taxe").fetchone()
        with pytest.raises(IndexError):
            tva_du_flux(ligne)
    finally:
        conn.close()

def test_f7_borne_basse_base_figee_egale_au_loyer():

    e = tva_du_flux(_flux(tva_appelee=10000, tva_base_ht=100000))
    _verifie(e, 'F7', statut='taxe', base_ht=100000, tva=10000, charges_dans_base=0, total=125000)

def test_f8_row_sans_la_colonne_strict_meme_sans_taux():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    try:
        ligne = conn.execute("SELECT 100000 AS loyer_hc_appele, 15000 AS charges_appelees, NULL AS taux_tva_pdm, "
                             "0 AS tva_appelee, 0 AS remise_base, 0 AS remise_taxe").fetchone()
        with pytest.raises(IndexError):
            tva_du_flux(ligne)
    finally:
        conn.close()

def test_f9_d_p2_12_base_figee_sur_tva_comprise_illisible():
    with pytest.raises(TvaIllisible):
        tva_du_flux(_flux(loyer_hc_appele=110000, tva_appelee=0, tva_base_ht=100000))

def test_g1_figement_non_regularisees():
    lu = _exige_figement()(100000, 15000, HT, regularisees='non', impots=0)
    assert lu == (1000, 11500, 115000), f"G1 : lu {lu}"

def test_g2_figement_regularisation_vide():
    lu = _exige_figement()(100000, 15000, HT, regularisees=None, impots=0)
    assert lu == (None, 0, None), f"G2 : lu {lu}"

def test_g3_figement_non_taxe():
    lu = _exige_figement()(100000, 15000, NT)
    assert lu == (0, 0, None), f"G3 : lu {lu}"

def test_g3b_figement_sans_carte():
    lu = _exige_figement()(100000, 15000, SC)
    assert lu == (None, 0, None), f"G3b : lu {lu}"

def test_g4_figement_tva_comprise_base_non_figee():
    """Documentation retirée de la version publique."""
    lu = _exige_figement()(110000, 15000, TTC, regularisees='oui', impots=0)
    assert lu == (1000, 0, None), f"G4 : lu {lu}"

def test_g4b_temoin_relecture_tva_comprise():
    e = tva_du_flux(_flux(loyer_hc_appele=110000, tva_appelee=0, tva_base_ht=None))
    _verifie(e, 'G4b', nature='ttc', tva=10000, base_ht=100000, total=125000)

def test_g5_figement_forfait_dans_la_base():
    lu = _exige_figement()(100000, 15000, HT, forfait=5000, regularisees='oui', impots=0)
    assert lu == (1000, 10500, 105000), f"G5 : lu {lu}"

def _infos(conn, table):
    return [(l[1], l[2], l[4]) for l in conn.execute(f"PRAGMA table_info({table})").fetchall()]

def _noms(conn, table):
    return [n for n, _t, _d in _infos(conn, table)]

@pytest.fixture
def base_ancienne(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    for table, nom, _type in COLONNES:
        if nom in _noms(conn, table):
            conn.execute(f"ALTER TABLE {table} DROP COLUMN {nom}")
    conn.execute("INSERT INTO locataires (id_locataire, identite_complete) VALUES ('L-FIC-P2', 'Locataire fictif')")
    conn.execute("INSERT INTO flux_financiers (id_transaction, id_locataire) VALUES ('T-FIC-P2', 'L-FIC-P2')")
    conn.commit()
    yield conn
    conn.close()

def test_m1_module_de_migration_present():
    mig = _exige_migration()
    lu = (hasattr(mig, 'migrer_bail_tva_charges'), getattr(mig, 'ID_MIGRATION', None))
    assert lu == (True, '20261208_tvaloy_p2_bail_tva_charges'), f"M1 : lu {lu}"

def test_m2_base_ancienne_trois_colonnes_nulles(base_ancienne):
    mig = _exige_migration()
    lu = mig.migrer_bail_tva_charges(base_ancienne)
    assert lu == 3, f"M2 : colonnes ajoutées lues {lu}"
    for table, nom, type_ in COLONNES:
        assert (nom, type_, None) in _infos(base_ancienne, table), f"M2 : {table}.{nom} lue {_infos(base_ancienne, table)}"
    lu = base_ancienne.execute("SELECT provisions_regularisees, impots_refactures FROM locataires "
                               "WHERE id_locataire = 'L-FIC-P2'").fetchone()
    assert lu == (None, None), f"M2 : locataire existant lu {lu}"
    lu = base_ancienne.execute("SELECT tva_base_ht FROM flux_financiers WHERE id_transaction = 'T-FIC-P2'").fetchone()
    assert lu == (None,), f"M2 : flux existant lu {lu}"

def test_m3_migration_rejouee_sans_effet(base_ancienne):
    mig = _exige_migration()
    assert mig.migrer_bail_tva_charges(base_ancienne) == 3, "M3 : première passe"
    base_ancienne.commit()
    lu = mig.migrer_bail_tva_charges(base_ancienne)
    assert lu == 0, f"M3 : deuxième passe lue {lu}"

def test_m4_registre_apres_fonc1b_biens_baux():
    mig = _exige_migration()
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]
    assert ids.count(mig.ID_MIGRATION) == 1, f"M4 : occurrences lues {ids.count(mig.ID_MIGRATION)}"
    rang = ids.index(mig.ID_MIGRATION)
    assert rang > ids.index(ID_MIGRATION_FONC1B_BIENS_BAUX), \
        f"M4 : rang lu {rang}, FONC-1b au rang {ids.index(ID_MIGRATION_FONC1B_BIENS_BAUX)}"
    entree = MIGRATIONS_VERSIONNEES[rang]
    assert entree[1] is mig.migrer_bail_tva_charges and entree[2] is False, f"M4 : entrée lue {entree}"

def test_m5_base_vierge_porte_les_trois_colonnes(db_test):
    conn = sqlite3.connect(db_test)
    try:
        for table, nom, type_ in COLONNES:
            assert (nom, type_, None) in _infos(conn, table), f"M5 : {table}.{nom} absente ou défaut non NULL"
    finally:
        conn.close()

def test_m6_tables_absentes_rien_a_faire():
    mig = _exige_migration()
    conn = sqlite3.connect(':memory:')
    try:
        assert mig.migrer_bail_tva_charges(conn) == 0, "M6 : base sans tables"
    finally:
        conn.close()
