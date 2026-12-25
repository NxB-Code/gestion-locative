# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from pathlib import Path

import pytest

from db import balance_importee as bi  # noqa: F401  (utilisé par `_cloturer`)
from db.biens_prets_gratuits import enregistrer_pret
from db.fiscal import d2072_balance as ad
from db.fiscal import get_synthese_2072, moteur_ir, points_provisoires_2072
from db.fiscal.liasse import charger_table
from db.fiscal.liasse import declaration_2072 as d2
from tests.ec1a_outils import bien as semer_bien
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import lecture, sql
from tests.ec1a_outils import societe as semer_societe

SOC = 'SCI-S1D'
BIEN = 'BIEN-S1D'
ANNEE = 2027
DOSSIER_TABLES = Path(__file__).resolve().parent.parent / 'db' / 'fiscal' / 'liasse' / 'tables'

def _semer(db, debut_pret='2015-01-01', fin_pret='', saisie=80000):
    """Documentation retirée de la version publique."""
    semer_societe(db, SOC, regime='IR', regime_2026='2072-IR', cloture='31/12')
    semer_exercice(db, f'{ANNEE}-01-01', f'{ANNEE}-12-31', statut='ouvert', id_societe=SOC)
    semer_bien(db, BIEN, SOC)
    conn = lecture(db)
    try:
        enregistrer_pret(conn, BIEN, debut_pret, fin_pret, 'X.')
        conn.commit()
    finally:
        conn.close()
    if saisie is not None:
        sql(db, "INSERT INTO reintegrations_provisions_copro (id_societe, annee, montant, archive) VALUES (?, ?, ?, 0)",
            (SOC, ANNEE, saisie))

def test_tous_les_biens_prets_toute_l_annee_la_regularisation_confirmee_reste_due(db_test):
    _semer(db_test)
    calcul = moteur_ir.resultat_ir(SOC, ANNEE)
    lignes = calcul['lignes']
    assert lignes['230'] == 80000
    assert lignes['240'] == -80000 and lignes['261'] == 80000
    synthese = get_synthese_2072(SOC, ANNEE)
    assert synthese['lignes']['2h']['montant'] == 80000
    assert synthese['lignes']['2']['montant'] == -80000 and synthese['lignes']['4']['montant'] == 80000

def test_le_temoin_des_charges_retirees_ne_porte_plus_de_230_ni_de_total_negatif(db_test):
    _semer(db_test)
    temoins = moteur_ir.resultat_ir(SOC, ANNEE)['temoins']['biens_pretes_gratuitement']
    assert temoins, 'le bien prêté est au témoin'
    for t in temoins:
        assert '230' not in t['cases'], t
        assert t['total'] >= 0, t

def test_defaut_croise_1_meme_traitement_en_pret_partiel_et_en_pret_entier(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, debut_pret=f'{ANNEE}-01-01', fin_pret=f'{ANNEE}-12-31')
    entier = moteur_ir.resultat_ir(SOC, ANNEE)['lignes']['230']
    sql(db_test, "UPDATE biens_prets_gratuits SET date_debut = ? WHERE id_bien = ?", (f'{ANNEE}-01-02', BIEN))
    partiel = moteur_ir.resultat_ir(SOC, ANNEE)['lignes']['230']
    assert (entier, partiel) == (80000, 80000)

@pytest.fixture(scope='module')
def tables_2027():
    def charge(nom):
        return charger_table(DOSSIER_TABLES / f'{nom}_2026.csv')
    jeu = {'A1': charge('2072-A1'), 'A1-PRETE': charge('2072-A1-PRETE'), 'SD': charge('2072-SD')}
    return {2027: jeu, ANNEE + 1: jeu}

def _entrees(complements=None):
    return d2.Entrees2072(
        annee=2026, exercice_debut='2026-01-01', exercice_fin='2026-12-31',
        balance=(('614000', None, 50000, 0), ('512000', None, 0, 50000)),
        immeubles=(d2.Immeuble(code='MAISON', libelle='MAISON', axes=(), prete_toute_annee=True),),
        associes=(d2.Associe(id='A', initiales='A.A.', parts=55), d2.Associe(id='B', initiales='B.B.', parts=45)),
        complements=complements or {})

def test_immeuble_prete_sans_regularisation_transmise_la_case_14_est_a_servir_jamais_un_zero_force(tables_2027):
    r = d2.calculer_2072(_entrees(), tables_2027)
    cases = r.a1['MAISON']
    assert cases['14'].etat == 'a_servir' and cases['14'].valeur_euros is None
    assert cases['16'].etat == 'a_servir' and cases['18'].etat == 'a_servir' and cases['23'].etat == 'a_servir'

def test_immeuble_prete_la_regularisation_transmise_sert_la_case_14_et_majore_le_revenu(tables_2027):
    r = d2.calculer_2072(_entrees({'MAISON': {'14': 80000}}), tables_2027)
    cases = r.a1['MAISON']
    assert (cases['14'].valeur_euros, cases['16'].valeur_euros, cases['18'].valeur_euros, cases['23'].valeur_euros) == (
        800, -800, 800, 800)
    assert cases['1'].valeur_euros == 0 and cases['5'].valeur_euros == 0

def _cloturer(db):
    conn = lecture(db)
    try:
        bi.importer_saisie(conn, SOC, f'EX-{SOC}-{ANNEE}-01-01', 'cloture',
                           [('614000', 'x', '500,00', ''), ('512000', 'x', '', '500,00')])
        conn.commit()
    finally:
        conn.close()

def test_l_adaptateur_ne_transmet_aucun_complement_et_laisse_les_cases_14_et_18_a_servir(db_test, tables_2027):
    _semer(db_test)
    _cloturer(db_test)
    calcul = ad.calculer_depuis_la_balance(SOC, ANNEE, tables=tables_2027)
    assert isinstance(calcul, ad.Calcul2072), calcul
    assert dict(calcul.entrees.complements) == {}

    codes = [p['code'] for p in points_provisoires_2072(SOC, ANNEE)]
    assert codes.count('regularisation_copro_contradiction') == 1
    case14, case18 = calcul.resultat.a1[BIEN]['14'], calcul.resultat.a1[BIEN]['18']
    assert (case14.etat, case14.valeur_euros) == ('a_servir', None)
    assert (case18.etat, case18.valeur_euros) == ('a_servir', None)

def test_l_adaptateur_sans_saisie_la_case_14_vaut_0_de_droit(db_test, tables_2027):
    """Documentation retirée de la version publique."""
    _semer(db_test, saisie=None)
    _cloturer(db_test)
    calcul = ad.calculer_depuis_la_balance(SOC, ANNEE, tables=tables_2027)
    assert isinstance(calcul, ad.Calcul2072), calcul
    case = calcul.resultat.a1[BIEN]['14']
    assert (case.etat, case.valeur_euros) == ('zero', 0)

AUTRE = 'BIEN-S1D-B'

def _semer_deux(db, autre_prete, saisie):
    """Documentation retirée de la version publique."""
    _semer(db, saisie=saisie)
    semer_bien(db, AUTRE, SOC)
    if autre_prete:
        conn = lecture(db)
        try:
            enregistrer_pret(conn, AUTRE, '2015-01-01', '', 'X.')
            conn.commit()
        finally:
            conn.close()

def _a1_apres_cloture(db, tables_2027):
    _cloturer(db)
    calcul = ad.calculer_depuis_la_balance(SOC, ANNEE, tables=tables_2027)
    assert isinstance(calcul, ad.Calcul2072), calcul
    return calcul

def test_zero_confirme_un_immeuble_loue_et_un_prete_le_0_est_transmis_a_l_immeuble_prete_seulement(db_test, tables_2027):
    """Documentation retirée de la version publique."""
    _semer_deux(db_test, autre_prete=False, saisie=0)
    calcul = _a1_apres_cloture(db_test, tables_2027)
    assert len(calcul.entrees.immeubles) == 2
    assert dict(calcul.entrees.complements) == {BIEN: {'14': 0}, AUTRE: {'14': 0}}

def test_zero_confirme_deux_immeubles_pretes_la_case_14_vaut_0_certain_sur_chacun(db_test, tables_2027):
    _semer_deux(db_test, autre_prete=True, saisie=0)
    calcul = _a1_apres_cloture(db_test, tables_2027)
    for code in (BIEN, AUTRE):
        case = calcul.resultat.a1[code]['14']
        assert case.etat != 'a_servir' and case.valeur_euros == 0, code

def test_montant_non_nul_confirme_avec_plusieurs_immeubles_la_case_14_reste_a_servir(db_test, tables_2027):
    _semer_deux(db_test, autre_prete=True, saisie=80000)
    calcul = _a1_apres_cloture(db_test, tables_2027)
    assert dict(calcul.entrees.complements) == {}
    assert calcul.resultat.a1[BIEN]['14'].etat == 'a_servir' and calcul.resultat.a1[AUTRE]['14'].etat == 'a_servir'

def test_montant_non_nul_confirme_un_immeuble_loue_et_un_prete_0_au_prete_et_le_montant_au_loue(db_test, tables_2027):
    """Documentation retirée de la version publique."""
    _semer_deux(db_test, autre_prete=False, saisie=80000)
    calcul = _a1_apres_cloture(db_test, tables_2027)
    assert len(calcul.entrees.immeubles) == 2
    assert dict(calcul.entrees.complements) == {BIEN: {'14': 0}, AUTRE: {'14': 80000}}

def test_un_seul_immeuble_loue_la_regularisation_confirmee_est_transmise_la_case_14_est_servie(db_test, tables_2027):
    """Documentation retirée de la version publique."""
    _semer(db_test, debut_pret='2015-01-01', fin_pret='2020-12-31', saisie=80000)
    calcul = _a1_apres_cloture(db_test, tables_2027)
    assert len(calcul.entrees.immeubles) == 1 and not calcul.entrees.immeubles[0].prete_toute_annee
    assert dict(calcul.entrees.complements) == {BIEN: {'14': 80000}}
    case = calcul.resultat.a1[BIEN]['14']
    assert (case.etat, case.valeur_euros) == ('servi', 800)

def test_zero_confirme_un_seul_immeuble_prete_la_case_14_vaut_0_certain(db_test, tables_2027):
    _semer(db_test, saisie=0)
    case = _a1_apres_cloture(db_test, tables_2027).resultat.a1[BIEN]['14']
    assert case.etat != 'a_servir' and case.valeur_euros == 0

def test_les_formules_des_cases_16_18_21_23_sont_les_memes_dans_la_table_pretee_et_la_table_louee():
    """Documentation retirée de la version publique."""
    louee = charger_table(DOSSIER_TABLES / '2072-A1_2026.csv')
    prete = charger_table(DOSSIER_TABLES / '2072-A1-PRETE_2026.csv')

    for case in ('16', '18', '21', '23'):
        assert (case, 'N') in louee and (case, 'N') in prete, case
        formule = louee.ligne(case, 'N').formule
        assert formule, f'la case {case} de la table louée a une formule'
        assert prete.ligne(case, 'N').formule == formule, case

def _montant_dit_par_la_page(app, ident=SOC):
    html = app.get(f'/fiscal/2072/{ident}?annee={ANNEE}').get_data(as_text=True)
    debut = html.index('data-testid="fiscal-2072-reintegration-active"')
    fin = html.index('</strong>', debut)
    return html[debut:fin].split('>', 1)[1].strip()

def test_la_page_dit_le_montant_retenu_quand_tous_les_biens_sont_prets(db_test, app_test):
    _semer(db_test)
    assert _montant_dit_par_la_page(app_test).startswith('800,00')

def test_la_page_ne_dit_pas_800_quand_la_2h_vaut_0(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    monkeypatch.setattr(moteur_ir, 'get_reintegration_copro', lambda id_societe, annee: 0)
    assert get_synthese_2072(SOC, ANNEE)['lignes']['2h']['montant'] == 0
    assert _montant_dit_par_la_page(app_test).startswith('0,00')
