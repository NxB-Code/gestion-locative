# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from db import copro_controle as cc
from db.copro_controle import CONFORME, ECART, A_VERIFIER, controler_lot
from tests.test_sy1_moteur import EXIGIBILITES, _dossier_minimal, appel, budget, cle, ctrl, exercice, ligne
from tests.test_sy_r3_moteur import _n6

T, TOT = 100, 1000
CLES, TANT = {1: cle(1, TOT)}, {1: T}

def _ligne_ft(r):
    return [l for l in r['lignes'] if l['kind'] == 'fonds_travaux'][0]

def _e2(ft=(30_000, 30_000, 30_000, 110_000)):
    """Documentation retirée de la version publique."""
    e0 = exercice(1, '2024-01-01', '2024-12-31', ft=1_200_000)
    e1 = exercice(2, ag='2025-09-15', autorisation=1, ft=2_000_000)
    appels = [appel(r, r, EXIGIBILITES[r], [ligne('fonds_travaux', ft[r - 1])], id_exercice=2) for r in range(1, 5)]
    return [e0, e1], appels

def test_r32_trois_cotisations_avant_le_vote_puis_le_solde_exact_rang_4_conforme_et_rien_a_faire_justifier():
    exos, appels = _e2()

    assert cc.provision_apres_art43(2_000_000, 1_200_000, T, TOT, 4, 2, 4, 'cumulative') == 70_000 != 110_000
    assert (0 - 40_000) != 0
    res = controler_lot(_dossier_minimal(exercices=exos, cles=CLES, tantiemes=TANT, appels=appels))
    ft = [_ligne_ft(r) for r in res['appels']]
    assert [l['statut'] for l in ft] == [A_VERIFIER, A_VERIFIER, A_VERIFIER, CONFORME]
    assert ft[3]['attendu_centimes'] == 110_000 == ft[3]['recu_centimes']
    assert res['appels'][3]['statut'] == CONFORME
    assert res['synthese']['a_justifier_centimes'] == 0 and res['ecarts_annuels_ft'] == {}

def test_r32_un_ecart_reel_au_rang_4_reste_porte_par_l_appel_sans_reflet_annuel():
    exos, appels = _e2((30_000, 30_000, 30_000, 120_000))
    res = controler_lot(_dossier_minimal(exercices=exos, cles=CLES, tantiemes=TANT, appels=appels))
    assert res['appels'][3]['statut'] == ECART and _ligne_ft(res['appels'][3])['ecart_centimes'] == 10_000

    assert res['synthese']['a_justifier_centimes'] == 10_000 and res['ecarts_annuels_ft'] == {}

def test_r32_la_part_de_l_ecart_annuel_non_portee_par_un_appel_continue_a_compter():
    ligne_ft = {'kind': 'fonds_travaux', 'annuel_ecart_centimes': 500, 'ecart_centimes': 0}
    appel_ecart = {'id_exercice': 2, 'statut': ECART, 'periode_propriete': 'pleine',
                   'lignes': [{'kind': 'fonds_travaux', 'annuel_ecart_centimes': 500, 'ecart_centimes': 300}]}
    exo = exercice(2)

    def extras(annuel, explique):
        l1 = {'kind': 'fonds_travaux', 'annuel_ecart_centimes': annuel, 'ecart_centimes': explique}
        res = [{'id_exercice': 2, 'statut': ECART, 'periode_propriete': 'pleine', 'lignes': [l1]}]
        return cc.ecarts_annuels_ft(res, {2: exo}).get(2, 0)

    assert extras(500, 300) == 200
    assert extras(500, 0) == 500
    assert extras(500, -300) == 500
    assert extras(-500, -300) == -200 and extras(-500, 300) == -500
    assert extras(0, 400) == 0 and extras(0, -400) == 0
    assert extras(300, 300) == 0 and extras(4, 0) == 0
    assert cc.montants_a_justifier([], [], 0, [extras(500, 300)]) == (200, 0)
    assert appel_ecart and ligne_ft

def test_r32_le_fonds_de_travaux_de_l_annee_sans_cotisation_avant_le_vote_se_repartit_comme_avant():
    e0 = exercice(1, '2024-01-01', '2024-12-31', ft=1_200_000)
    e1 = exercice(2, ag='2025-09-15', autorisation=1, ft=2_000_000)
    avant = [appel(r, r, EXIGIBILITES[r], [ligne('frais', 100, None, 'Frais')], id_exercice=2) for r in (1, 2, 3)]
    a = appel(4, 4, EXIGIBILITES[4], [ligne('fonds_travaux', 50_000)], id_exercice=2)
    r = ctrl(a, [e0, e1], CLES, TANT, avant + [a])
    assert _ligne_ft(r)['attendu_centimes'] == 50_000 and r['statut'] == CONFORME

def test_r31_vote_le_15_mars_sans_autorisation_le_seul_appel_du_2e_trimestre_est_conforme():
    exos, appels = _n6(0, rangs=(2,))

    assert (3_000_000 * T // TOT) // 100 == 3_000 and 300_000 // 3 == 100_000 != 300_000 // 1
    r = ctrl(appels[0], exos, CLES, TANT, appels)
    assert r['statut'] == CONFORME and r['attendu_centimes'] == 100_000 and r['ecart_centimes'] == 0

def test_r31_l_attendu_d_un_appel_deja_controle_ne_change_pas_quand_on_en_saisit_d_autres():
    for rangs in ((2,), (2, 3), (2, 3, 4)):
        exos, appels = _n6(0, rangs=rangs)
        assert [ctrl(a, exos, CLES, TANT, appels)['attendu_centimes'] for a in appels] == [100_000] * len(rangs)

@pytest.mark.parametrize('rangs,attendu', [((4,), 300_000), ((3, 4), 150_000), ((3,), 150_000)],
                         ids=['dernier_rang_seul', 'rangs_3_4', 'rang_3_seul'])
def test_r31_k_part_du_premier_rang_saisi_apres_le_vote(rangs, attendu):
    exos, appels = _n6(0, rangs=rangs)
    r = ctrl(appels[0], exos, CLES, TANT, appels)
    assert r['attendu_centimes'] == attendu

def test_r31_le_rang_de_l_appel_compte_pas_son_ordre_de_saisie_budget_non_divisible():
    """Documentation retirée de la version publique."""
    e0 = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=2_000_000))
    e1 = exercice(2, ag='2025-03-15', autorisation=0, bud=budget(k1=3_000_100))
    appels = [appel(2, 2, EXIGIBILITES[2], [ligne('budget', 100_003, 1)], id_exercice=2),
              appel(4, 4, EXIGIBILITES[4], [ligne('budget', 100_003, 1)], id_exercice=2)]
    assert [cc.provision_apres_art43(3_000_100, 0, T, TOT, 3, 0, j, 'cumulative') for j in (1, 2, 3)] == [100_003, 100_004, 100_003]
    res = [ctrl(a, [e0, e1], CLES, TANT, appels) for a in appels]
    assert [r['attendu_centimes'] for r in res] == [100_003, 100_003]
    assert [r['statut'] for r in res] == [CONFORME, CONFORME]

def test_r31_ordinal_j_d_un_appel_est_son_rang_moins_le_premier_rang_plus_un_meme_si_un_rang_n_est_pas_saisi():
    """Documentation retirée de la version publique."""
    e0 = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=2_000_000))
    e1 = exercice(2, ag='2025-01-05', autorisation=0, bud=budget(k1=1_000_020))
    assert [cc.provision_apres_art43(1_000_020, 0, T, TOT, 4, 0, j, 'cumulative') for j in (1, 2, 3, 4)] == [25_001, 25_000, 25_001, 25_000]
    appels = [appel(1, 1, '2025-01-10', [ligne('budget', 25_001, 1)], id_exercice=2),
              appel(3, 3, EXIGIBILITES[3], [ligne('budget', 25_001, 1)], id_exercice=2),
              appel(4, 4, EXIGIBILITES[4], [ligne('budget', 25_000, 1)], id_exercice=2)]
    res = [ctrl(a, [e0, e1], CLES, TANT, appels) for a in appels]
    assert [r['statut'] for r in res] == [CONFORME, CONFORME, CONFORME]
    assert res[2]['attendu_centimes'] == 25_000

def test_r32_un_appel_exigible_apres_le_vote_dont_le_rang_est_deja_couvert_par_une_cotisation_d_avant_le_vote_est_base_manquante():
    e0 = exercice(1, '2024-01-01', '2024-12-31', ft=1_200_000)
    e1 = exercice(2, ag='2025-05-15', autorisation=1, ft=2_000_000)
    appels = [appel(1, 1, '2025-01-01', [ligne('fonds_travaux', 30_000)], id_exercice=2),
              appel(3, 3, '2025-05-01', [ligne('fonds_travaux', 30_000)], id_exercice=2),
              appel(2, 2, '2025-06-01', [ligne('fonds_travaux', 30_000)], id_exercice=2)]
    r = ctrl(appels[2], [e0, e1], CLES, TANT, appels)
    assert _ligne_ft(r)['statut'] == cc.BASE_MANQUANTE and "cotisation(s) l'ont précédé" in _ligne_ft(r)['raison']
