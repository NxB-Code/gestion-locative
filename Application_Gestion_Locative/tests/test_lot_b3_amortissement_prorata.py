"""Documentation retirée de la version publique."""
from datetime import date

import pytest
from bs4 import BeautifulSoup

import database as db
from db.fiscal import get_synthese_fiscale_v2
from db.fiscal.amortissements import (
    _cumul_reconstitue_avant_annee, _plan_dotations, calculer_amortissements,
    generer_tableau_amortissement,
    initialiser_amortissements_bien, preparer_initialisation_amortissements,
)
from db.fiscal_preparation import _total_amortissements
from tests.test_lot_b2_amortissement_par_travaux import BIEN, _lignes, _semer, _travaux

PAS_EN_SERVICE = 'pas encore en service — sera amorti à son achèvement'

def _ligne(valeur, duree, debut, id_amort='AM-B3', type_amort='Bâti', cumul=0):
    db.execute("INSERT INTO amortissements (id_amort,id_bien,type_amort,libelle,valeur_origine,"
               "duree_annees,date_debut,cumul_amorti,statut) VALUES (?,?,?,?,?,?,?,?,'En cours')",
               (id_amort, BIEN, type_amort, f'Ligne {id_amort}', valeur, duree, debut, cumul))

def _dotations(annees):
    return {a: calculer_amortissements(BIEN, a)['total_dotation'] for a in annees}

def _lignes_travaux():
    return db.fetchall("SELECT * FROM amortissements WHERE id_bien=? AND type_amort='Travaux'", (BIEN,))

def _ligne_apercu(id_travaux='TRV-1'):
    return next(l for l in preparer_initialisation_amortissements(BIEN)['lignes']
                if l.get('id_source') == id_travaux)

@pytest.mark.parametrize('debut, premiere, derniere_annee, reliquat', [
    pytest.param('2025-12-15', 4444, 2035, 95556, id='15_12_seize_jours'),
    pytest.param('2025-01-01', 100000, 2034, 100000, id='01_01_annee_pleine'),
    pytest.param('2025-12-31', 278, 2035, 99722, id='31_12_un_jour'),
])
def test_prorata_premiere_annee_annees_pleines_et_reliquat(db_test, debut, premiere, derniere_annee,
                                                           reliquat):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(1_000_000, 10, debut)
    annee0 = int(debut[:4])
    d = _dotations(range(annee0 - 1, derniere_annee + 3))
    assert d[annee0 - 1] == 0
    assert d[annee0] == premiere
    assert all(d[a] == 100000 for a in range(annee0 + 1, derniere_annee))
    assert d[derniere_annee] == reliquat
    assert d[derniere_annee + 1] == 0 and d[derniere_annee + 2] == 0
    assert sum(d.values()) == 1_000_000

def test_annee_hors_periode_ne_dote_pas_et_plan_acheve_emet_sa_ligne_a_zero(db_test):
    _semer([])
    _ligne(1_000_000, 10, '2025-12-15')
    assert calculer_amortissements(BIEN, 2024)['details'] == []
    apres = calculer_amortissements(BIEN, 2036)
    assert apres['total_dotation'] == 0
    assert [(d['dotation_annuelle'], d['termine']) for d in apres['details']] == [(0, True)]

def test_derniere_annee_est_termine_et_cumul_egal_valeur(db_test):
    _semer([])
    _ligne(1_000_000, 10, '2025-12-15')
    [detail] = calculer_amortissements(BIEN, 2035)['details']
    assert (detail['dotation_annuelle'], detail['cumul_avant'], detail['cumul_apres'],
            detail['termine']) == (95556, 904444, 1_000_000, True)
    [detail] = calculer_amortissements(BIEN, 2034)['details']
    assert (detail['cumul_apres'], detail['reste_a_amortir'], detail['termine']) == (904444, 95556, False)

@pytest.mark.parametrize('valeur, duree, debut', [
    pytest.param(1_000_001, 7, '2024-05-17', id='1000001_sur_7_ans_au_17_05'),
    pytest.param(1_000_001, 7, '2024-01-01', id='1000001_sur_7_ans_annee_pleine'),
    pytest.param(999_999, 3, '2024-12-31', id='999999_sur_3_ans_au_31_12'),
    pytest.param(2000, 3, '2024-01-01', id='2000_sur_3_ans'),
    pytest.param(1, 5, '2024-06-30', id='un_centime'),
    pytest.param(5, 10, '2024-01-01', id='cinq_centimes_sur_10_ans_arrondis_cumules_depassent'),
    pytest.param(12_345_679, 50, '2024-02-29', id='gros_oeuvre_50_ans_bissextile'),
    pytest.param(1_000_000, 10, '2024-12-17', id='1_000_000_au_17_12'),
])
def test_somme_des_dotations_egale_la_valeur_d_origine(db_test, valeur, duree, debut):
    _semer([])
    _ligne(valeur, duree, debut)
    d = _dotations(range(2023, 2024 + duree + 3))
    assert all(isinstance(v, int) and v >= 0 for v in d.values())
    assert sum(d.values()) == valeur

def test_1000001_centimes_sur_7_ans_au_17_05_valeurs_exactes(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(1_000_001, 7, '2024-05-17')
    d = _dotations(range(2023, 2034))
    assert d[2024] == 88889
    assert [d[a] for a in range(2025, 2031)] == [142857] * 6
    assert d[2031] == 53970 and d[2032] == 0

def test_annee_pleine_non_divisible_le_reliquat_absorbe_l_ecart(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(1_000_001, 7, '2024-01-01')
    d = _dotations(range(2024, 2033))
    assert [d[a] for a in range(2024, 2030)] == [142857] * 6
    assert d[2030] == 142859 and d[2031] == 0

def test_plan_partage_jamais_negatif_quand_les_arrondis_cumules_depassent_la_valeur():
    """Documentation retirée de la version publique."""
    assert _plan_dotations(5, 10, date(2024, 1, 1)) == {
        2024: 1, 2025: 1, 2026: 1, 2027: 1, 2028: 1, 2029: 0, 2030: 0, 2031: 0, 2032: 0, 2033: 0}
    plan = _plan_dotations(7, 3, date(2024, 12, 31))
    assert plan == {2024: 0, 2025: 2, 2026: 2, 2027: 3} and sum(plan.values()) == 7

def test_arrondi_au_centime_le_plus_proche_et_non_tronque(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(2000, 3, '2024-01-01', id_amort='AM-A')
    _ligne(1_000_000, 10, '2024-12-17', id_amort='AM-B')
    d_a = {a: sum(x['dotation_annuelle'] for x in calculer_amortissements(BIEN, a)['details']
                  if x['id_amort'] == 'AM-A') for a in (2024, 2025, 2026)}
    d_b = {a: sum(x['dotation_annuelle'] for x in calculer_amortissements(BIEN, a)['details']
                  if x['id_amort'] == 'AM-B') for a in (2024, 2034)}
    assert d_a == {2024: 667, 2025: 667, 2026: 666}
    assert d_b == {2024: 3889, 2034: 96111}

def test_ligne_sans_date_exploitable_n_a_aucune_dotation(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(700000, 7, '', id_amort='AM-VIDE')
    assert calculer_amortissements(BIEN, 2026)['total_dotation'] == 0
    assert _dotations([2014, 2026, 2040]) == {2014: 0, 2026: 0, 2040: 0}

def test_date_reduite_a_l_annee_n_est_plus_lue_comme_le_premier_janvier(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(700000, 7, '2015', id_amort='AM-ANNEE')
    d = _dotations([2014, 2015, 2021, 2022])
    assert d == {2014: 0, 2015: 0, 2021: 0, 2022: 0}

def test_cumul_reconstitue_des_anciennes_lignes_suit_le_prorata():
    """Documentation retirée de la version publique."""
    ligne = {'valeur_origine': 700000, 'duree_annees': 10, 'date_debut': '2025-12-31',
             'cumul_amorti': 0}
    assert _cumul_reconstitue_avant_annee(ligne, 2026) == 194
    assert _cumul_reconstitue_avant_annee(ligne, 2027) == 70194
    assert _cumul_reconstitue_avant_annee(dict(ligne, date_debut='2026-01-15'), 2026) == 0

def test_tableau_previsionnel_reprend_les_dotations_du_calcul_annuel(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(1_000_001, 7, '2024-05-17', id_amort='AM-BATI', type_amort='Bâti')
    _ligne(333_333, 4, '2024-12-15', id_amort='AM-MOB', type_amort='Mobilier')
    _ligne(2_000, 3, '2025-01-01', id_amort='AM-TRV', type_amort='Travaux')
    tableau = generer_tableau_amortissement(BIEN, nb_annees=12)
    assert [l['annee'] for l in tableau['lignes']][:2] == [2024, 2025]
    for l in tableau['lignes']:
        assert l['dotation_totale'] == calculer_amortissements(BIEN, l['annee'])['total_dotation']
        assert l['dotation_totale'] == l['dotation_bati'] + l['dotation_mobilier'] + l['dotation_travaux']
    assert sum(l['dotation_totale'] for l in tableau['lignes']) == 1_000_001 + 333_333 + 2_000
    assert tableau['lignes'][-1]['valeur_nette_comptable'] == 0
    assert tableau['resume']['valeur_amortissable_totale'] == 1_000_001 + 333_333 + 2_000
    par_annee = {l['annee']: l for l in tableau['lignes']}
    assert par_annee[2024]['dotation_bati'] == 88889
    assert par_annee[2024]['dotation_mobilier'] == 3704
    assert par_annee[2025]['dotation_travaux'] == 667

@pytest.mark.parametrize('regime, cle', [
    pytest.param('LMNP', 'amortissements_bic', id='lmnp'),
    pytest.param('IS', 'amortissements_is', id='is'),
])
def test_synthese_v2_et_preparation_fiscale_lisent_le_meme_calcul(db_test, regime, cle):
    _semer([], regime=regime)
    _ligne(1_000_001, 7, '2024-05-17')
    attendu = {2024: 88889, 2025: 142857, 2031: 53970, 2032: 0}
    for annee, dotation in attendu.items():
        assert calculer_amortissements(BIEN, annee)['total_dotation'] == dotation
        assert _total_amortissements([{'id_bien': BIEN}], annee) == dotation
        ligne = get_synthese_fiscale_v2(annee, 'S-B2')['societes'][0]['lignes_formulaire']
        assert ligne[cle] == dotation

def test_ecran_amortissement_affiche_le_prorata_du_plan(app_test, db_test):
    _semer([('TRV-1', 'Rénovation', 1_000_000, '2025-12-15', 10)])
    assert initialiser_amortissements_bien(BIEN)['crees'] == 1
    page = BeautifulSoup(app_test.get(f'/biens/{BIEN}/amortissement').text, 'html.parser')
    lignes = {tr.find('td').get_text(strip=True).rstrip(' ★'): tr.get_text(' ', strip=True)
              for tr in page.select('tbody tr') if tr.find('td')}
    assert '44,44' in lignes['2025']
    assert '955,56' in lignes['2035']
    gabarit = page.get_text(' ', strip=True)
    assert 'au prorata' in gabarit and 'montant HT' in gabarit

@pytest.mark.parametrize('statut, fin, attendu, cree', [
    pytest.param('Planifié', '', PAS_EN_SERVICE, False, id='planifie_sans_date'),
    pytest.param('Planifié', '2025-03-15', PAS_EN_SERVICE, False, id='planifie_avec_date_de_fin'),
    pytest.param('En cours', '', PAS_EN_SERVICE, False, id='en_cours_sans_date'),
    pytest.param('En cours', '2025-03-15', PAS_EN_SERVICE, False, id='en_cours_avec_date_de_fin'),
    pytest.param('Terminé', '', 'à vérifier', False, id='termine_sans_date_de_fin'),
    pytest.param('Terminé', '2025-03-15', 'à créer', True, id='termine_avec_date_de_fin'),
    pytest.param('Annulé', '2025-03-15', 'non amorti — travaux annulé', False, id='annule'),
])
def test_travaux_amorti_seulement_termine_avec_date_de_fin(db_test, statut, fin, attendu, cree):
    """Documentation retirée de la version publique."""
    _semer([], achat=10_000_000)
    _travaux('TRV-1', 'Rénovation', 1_000_000, fin, 10, debut='2025-01-10', statut=statut)
    ligne = _ligne_apercu()
    assert ligne['statut'] == attendu
    assert preparer_initialisation_amortissements(BIEN)['erreurs'] == []
    res = initialiser_amortissements_bien(BIEN)
    assert res['crees'] == 1 + int(cree)
    assert len(_lignes_travaux()) == int(cree)
    if cree:
        assert _lignes_travaux()[0]['date_debut'] == fin
    if statut == 'Terminé' and not fin:
        assert 'date de fin' in ligne['message'] and ligne.get('cause') == 'date_fin'
        assert res['categorie'] == 'warning' and 'date de fin' in res['message']
    if attendu == PAS_EN_SERVICE:
        assert 'pas encore en service' in res['message'] and 'à vérifier' not in res['message']

def test_travaux_planifie_devenu_termine_est_cree_et_amorti_au_prorata(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, '', 10, debut='2025-01-10', statut='Planifié')
    assert initialiser_amortissements_bien(BIEN)['crees'] == 0
    assert _lignes() == []
    db.execute("UPDATE travaux SET statut='Terminé', date_fin='2025-12-15' WHERE id_travaux='TRV-1'")
    assert initialiser_amortissements_bien(BIEN)['crees'] == 1
    d = _dotations(range(2024, 2037))
    assert (d[2024], d[2025], d[2026], d[2035], d[2036]) == (0, 4444, 100000, 95556, 0)
    assert sum(d.values()) == 1_000_000

def _assujettir(flag):
    db.execute("UPDATE societes SET assujetti_tva=? WHERE id_societe='S-B2'", (flag,))

    db.execute("UPDATE biens SET taux_tva=10 WHERE id_bien=?", (BIEN,))

@pytest.mark.parametrize('assujetti, attendu', [
    pytest.param(1, 1_000_000, id='assujettie_base_ht'),
    pytest.param(0, 1_200_000, id='non_assujettie_base_ttc'),
])
def test_base_ht_si_assujettie_ttc_sinon(db_test, assujetti, attendu):
    _semer([])
    _assujettir(assujetti)
    _travaux('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=1_000_000)
    assert _ligne_apercu()['valeur_origine'] == attendu
    assert initialiser_amortissements_bien(BIEN)['crees'] == 1
    assert [l['valeur_origine'] for l in _lignes_travaux()] == [attendu]
    assert calculer_amortissements(BIEN, 2026)['total_dotation'] == attendu // 10

def test_assujettie_sans_montant_ht_est_a_verifier_jamais_un_repli_sur_le_ttc(db_test):
    _semer([], achat=10_000_000)
    _assujettir(1)
    _travaux('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=0)
    ligne = _ligne_apercu()
    assert ligne['statut'] == 'à vérifier' and ligne['cause'] == 'montant_ht'
    assert 'montant HT' in ligne['message']
    assert ligne['valeur_origine'] == 0
    assert preparer_initialisation_amortissements(BIEN)['erreurs'] == []
    res = initialiser_amortissements_bien(BIEN)
    assert (res['crees'], res['a_verifier'], res['categorie']) == (1, 1, 'warning')
    assert 'montant HT' in res['message'] and 'ancienne ligne' not in res['message']
    assert _lignes_travaux() == []

def test_assujettie_travaux_sans_aucun_montant_n_est_pas_signale_a_verifier(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _assujettir(1)
    _travaux('TRV-0', 'Peinture', 0, '2025-03-15', 10, ht=0)
    _travaux('TRV-1', 'Rénovation', 0, '2025-03-15', 10, ht=1_000_000)
    ids = {l.get('id_source'): l['statut'] for l in preparer_initialisation_amortissements(BIEN)['lignes']}
    assert ids == {'TRV-1': 'à créer'}
    res = initialiser_amortissements_bien(BIEN)
    assert (res['crees'], res['a_verifier']) == (1, 0)

def test_non_assujettie_sans_montant_ht_est_creee_sur_le_ttc_temoin(db_test):
    _semer([])
    _assujettir(0)
    _travaux('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=0)
    assert _ligne_apercu()['statut'] == 'à créer'
    assert initialiser_amortissements_bien(BIEN)['crees'] == 1
    assert [l['valeur_origine'] for l in _lignes_travaux()] == [1_200_000]

def test_ligne_creee_en_ttc_puis_societe_assujettie_signale_l_ecart_et_garde_la_ligne(db_test):
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=1_000_000)
    initialiser_amortissements_bien(BIEN)
    _assujettir(1)
    ligne = _ligne_apercu()
    assert ligne['statut'] == 'déjà existant — écart avec la fiche travaux'
    assert ligne['valeur_origine'] == 1_200_000
    assert '(HT)' in ligne['message'] and '10 000,00 €' in ligne['message'].replace(' ', ' ').replace('\xa0', ' ')
    assert initialiser_amortissements_bien(BIEN)['crees'] == 0
    assert [l['valeur_origine'] for l in _lignes_travaux()] == [1_200_000]

def test_ligne_enregistree_d_un_travaux_non_termine_est_conservee_avec_une_note(db_test):
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, '2025-03-15', 10)
    initialiser_amortissements_bien(BIEN)
    db.execute("UPDATE travaux SET statut='En cours' WHERE id_travaux='TRV-1'")
    ligne = _ligne_apercu()

    assert ligne['statut'] == 'déjà existant'
    assert "travaux repassé en cours : vérifiez l'amortissement" in ligne['message']
    assert len(_lignes_travaux()) == 1
