# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from fractions import Fraction

import pytest

from db import copro_controle as cc
from db.copro_controle import (A_VERIFIER, ARRONDI, BASE_MANQUANTE, CONFORME, ECART, compte_coproprietaire, controler_appel,
                               controler_lot, controler_regularisation)
from tests.test_sy1_moteur import (B_A, EXIGIBILITES, LOT, T_A, TOT_A, _dossier_minimal, _travaux, appel, appels_deux_cles, budget,
                             cle, contexte_deux_cles, ctrl, cumul_ref, exercice, ligne)

T, TOT = 100, 1000
FT = 120_000
CLES, TANT = {1: cle(1, TOT)}, {1: T}

def codes(r):
    return {a['code'] for a in r['alertes']}

def _pieces_rang1():
    return [ligne('budget', 25_000, 1), ligne('fonds_travaux', 3_000)]

def _rang1_deux_fois(date2='2025-01-15'):
    return [appel(1, 1, '2025-01-01', _pieces_rang1()), appel(2, 1, date2, _pieces_rang1())]

def test_b1_semis_un_appel_saisi_deux_fois_budget_et_fonds_de_travaux():
    exo = exercice(bud=budget(k1=1_000_000), ft=FT)
    appels = _rang1_deux_fois()

    assert [ctrl(a, [exo], CLES, TANT, [a])['statut'] for a in appels] == [CONFORME, CONFORME]

    r1, r2 = [ctrl(a, [exo], CLES, TANT, appels) for a in appels]
    assert r1['statut'] == CONFORME and not r1['doublon']
    assert r2['statut'] == ECART and r2['doublon'] and 'appel_en_double' in codes(r2)
    assert r2['attendu_centimes'] == 0 and r2['recu_centimes'] == 28_000 and r2['ecart_centimes'] == 28_000

    assert r2['ecart_provisionnel_centimes'] == 25_000 and r2['ecart_definitif_centimes'] == 3_000
    assert r2['nature_ecart'] == 'definitif'
    assert all(l['doublon'] and l['attendu_centimes'] == 0 for l in r2['lignes'])
    s = controler_lot(_dossier_minimal(exercices=[exo], cles=CLES, tantiemes=TANT, appels=appels))
    assert s['synthese']['nb_ecarts'] == 1 and s['synthese']['a_justifier_centimes'] == 3_000

    assert s['compte']['solde_recu_centimes'] == 56_000 and s['compte']['solde_recalcule_centimes'] == 28_000
    assert s['compte']['effet_erreurs_centimes'] == 28_000

def test_b1_le_premier_saisi_est_celui_dont_la_date_d_exigibilite_est_la_plus_ancienne_puis_l_identifiant():
    exo = exercice(bud=budget(k1=1_000_000), ft=FT)
    inverse = [appel(1, 1, '2025-01-15', _pieces_rang1()), appel(2, 1, '2025-01-01', _pieces_rang1())]
    r = {a['id_appel']: ctrl(a, [exo], CLES, TANT, inverse)['statut'] for a in inverse}
    assert r == {1: ECART, 2: CONFORME}
    meme_date = _rang1_deux_fois(date2='2025-01-01')
    r = {a['id_appel']: ctrl(a, [exo], CLES, TANT, meme_date)['statut'] for a in meme_date}
    assert r == {1: CONFORME, 2: ECART}

def test_b1_deux_rangs_differents_ne_sont_pas_un_doublon():
    exo = exercice(bud=budget(k1=1_000_000), ft=FT)
    appels = [appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_000, 1), ligne('fonds_travaux', 3_000)]),
              appel(2, 2, EXIGIBILITES[2], [ligne('budget', 25_000, 1), ligne('fonds_travaux', 3_000)])]
    assert [ctrl(a, [exo], CLES, TANT, appels)['statut'] for a in appels] == [CONFORME, CONFORME]

def test_b1_un_rang_saisi_en_deux_morceaux_sans_ligne_commune_n_est_pas_un_doublon_de_ligne():
    """Documentation retirée de la version publique."""
    exo = exercice(bud=budget(k1=1_000_000), ft=FT)
    appels = [appel(1, 1, '2025-01-01', [ligne('budget', 25_000, 1)]), appel(2, 1, '2025-01-15', [ligne('fonds_travaux', 3_000)])]
    r2 = ctrl(appels[1], [exo], CLES, TANT, appels)
    budget_l = [l for l in r2['lignes'] if l['kind'] == 'budget']
    assert not budget_l or budget_l[0]['attendu_centimes'] == 0
    assert r2['statut'] == CONFORME and not r2['doublon']

def test_b1_echeance_de_travaux_appelee_deux_fois():
    exo = exercice(bud={})
    ligne_t = lambda: [ligne('travaux', 33_334, None, 'Ravalement', 7, 2)]
    appels = [appel(1, None, '2025-02-01', ligne_t(), id_exercice=1), appel(2, None, '2025-02-15', ligne_t(), id_exercice=1)]
    kw = dict(travaux=_travaux())
    assert ctrl(appels[1], [exo], {1: cle(1, TOT)}, TANT, [appels[1]], **kw)['statut'] == CONFORME
    r1, r2 = [ctrl(a, [exo], {1: cle(1, TOT)}, TANT, appels, **kw) for a in appels]
    assert r1['statut'] == CONFORME
    assert r2['statut'] == ECART and r2['doublon'] and r2['ecart_centimes'] == 33_334 and r2['nature_ecart'] == 'definitif'

def test_b1_echeance_rattachee_par_la_date_est_aussi_detectee_en_double():
    """Documentation retirée de la version publique."""
    exo = exercice(bud={})
    ligne_t = lambda: [ligne('travaux', 33_334, None, 'Ravalement', 7, None)]
    appels = [appel(1, None, '2025-02-01', ligne_t(), id_exercice=1), appel(2, None, '2025-02-01', ligne_t(), id_exercice=1)]
    r1, r2 = [ctrl(a, [exo], {1: cle(1, TOT)}, TANT, appels, travaux=_travaux()) for a in appels]
    assert (r1['statut'], r2['statut']) == (CONFORME, ECART)

def test_b1_controle_annuel_toujours_fait_meme_quand_la_ligne_en_cause_est_exacte():
    """Documentation retirée de la version publique."""
    exo, cles, tant = contexte_deux_cles()
    appels = appels_deux_cles([1, 0, 0, 0], [0, 3, 3, 3])
    a1 = appels[0]
    total_a = sum(l['montant_centimes'] for a in appels for l in a['lignes'] if l['id_cle'] == 1) - sum(cc.provisions_attendues(B_A, T_A, TOT_A, 4)['cumulative'])
    total_b = sum(l['montant_centimes'] for a in appels for l in a['lignes'] if l['id_cle'] == 2) - 4 * cumul_ref(40_000, T_A, TOT_A, 4, 1)
    assert (total_a, total_b) == (1, 9) and total_a <= 4 < total_b
    r = ctrl(a1, [exo], cles, tant, appels)
    assert r['nb_lignes_recalculees'] == 2 and abs(r['ecart_centimes']) == 1 <= r['nb_lignes_recalculees']
    assert r['statut'] == ECART
    res = controler_lot(_dossier_minimal(exercices=[exo], cles=cles, tantiemes=tant, appels=appels))
    annuelles = [a for a in res['alertes'] if a['code'] == 'ecart_annuel']
    assert len(annuelles) == 1 and 'Clé 2' in annuelles[0]['message']

def _ctx_b2(rangs_2025):
    e1 = exercice(1, bud=budget(k1=(1_000_000, 1_100_000, 0)), comptes=1)
    e2 = exercice(2, '2026-01-01', '2026-12-31', bud=budget(k1=1_000_000))
    appels = [appel(10 + i, i, EXIGIBILITES[i], [ligne('budget', 25_000, 1)]) for i in rangs_2025]

    appels += [appel(20, 1, '2026-01-01', [ligne('budget', 25_000, 1), ligne('regularisation', 10_000)], id_exercice=2)]
    appels += [appel(20 + i, i, f'2026-0{3 * i - 2}-01' if i < 4 else '2026-10-01', [ligne('budget', 25_000, 1)], id_exercice=2)
               for i in (2, 3, 4)]
    return e1, [e1, e2], appels

def test_b2_un_appel_manquant_donne_base_manquante_et_non_un_ecart_definitif_faux():
    e1, exos, appels = _ctx_b2((1, 2, 3))

    part = cc.arrondi(Fraction(1_100_000 * T, TOT))
    assert part - 3 * 25_000 == 35_000 != part - 4 * 25_000 == 10_000
    r = controler_regularisation(e1, exos, CLES, TANT, LOT, appels)
    assert r['statut'] == BASE_MANQUANTE and r['ecart_centimes'] is None
    assert 'appels manquants' in r['raison'] and 'rang 4' in r['raison'] and r['rangs_manquants'] == [4]
    res = controler_lot(_dossier_minimal(exercices=exos, cles=CLES, tantiemes=TANT, appels=appels))
    assert res['synthese']['a_justifier_centimes'] == 0 and 'ecart_regularisation' not in codes(res)

def test_b2_le_meme_semis_complete_du_rang_4_est_conforme():
    e1, exos, appels = _ctx_b2((1, 2, 3, 4))
    r = controler_regularisation(e1, exos, CLES, TANT, LOT, appels)
    assert r['statut'] == CONFORME and r['attendu_centimes'] == r['recu_centimes'] == 10_000 and r['rangs_manquants'] == []

def test_b2_plusieurs_rangs_manquants_sont_tous_nommes():
    e1, exos, appels = _ctx_b2((1, 4))
    r = controler_regularisation(e1, exos, CLES, TANT, LOT, appels)
    assert r['rangs_manquants'] == [2, 3] and 'rangs 2, 3' in r['raison']

def _ft(recus):
    """Documentation retirée de la version publique."""
    return [appel(i + 1, i + 1, EXIGIBILITES[i + 1], [ligne('budget', 25_000, 1), ligne('fonds_travaux', f)])
            for i, f in enumerate(recus)]

def test_b3_semis_plus_100_moins_30_moins_30_ne_se_compensent_pas():
    exo = exercice(bud=budget(k1=1_000_000), ft=FT)
    signes = [13_000 - 3_000, 0 - 3_000, 0 - 3_000]
    assert sum(signes) == 4_000 and sum(abs(x) for x in signes) == 16_000
    s = controler_lot(_dossier_minimal(exercices=[exo], cles=CLES, tantiemes=TANT, appels=_ft([13_000, 0, 0])))['synthese']
    assert s['nb_ecarts'] == 3 and s['ecart_definitif_centimes'] == 4_000
    assert s['a_justifier_centimes'] == 16_000
    assert (s['a_justifier_defaveur_centimes'], s['a_justifier_faveur_centimes']) == (10_000, 6_000)

def test_b3_plus_et_moins_le_meme_montant_ne_donnent_pas_zero():
    exo = exercice(bud=budget(k1=1_000_000), ft=FT)
    s = controler_lot(_dossier_minimal(exercices=[exo], cles=CLES, tantiemes=TANT, appels=_ft([6_000, 0])))['synthese']
    assert s['ecart_definitif_centimes'] == 0 and s['nb_ecarts'] == 2
    assert s['a_justifier_centimes'] == 6_000 and s['a_justifier_defaveur_centimes'] == s['a_justifier_faveur_centimes'] == 3_000

def test_b3_dans_un_meme_appel_les_lignes_definitives_de_sens_contraire_ne_se_compensent_pas():
    exo = exercice(bud=budget(k1=1_000_000), ft=FT)
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_000, 1), ligne('fonds_travaux', 6_000),
                                      ligne('travaux', 33_334 - 3_000, None, 'Ravalement', 7, 2)])
    r = ctrl(a, [exo], CLES, TANT, [a], travaux=_travaux())
    assert r['ecart_definitif_centimes'] == 0
    assert (r['ecart_definitif_defaveur_centimes'], r['ecart_definitif_faveur_centimes']) == (3_000, 3_000)
    d = _dossier_minimal(exercices=[exo], cles=CLES, tantiemes=TANT, appels=[a], travaux=_travaux())
    assert controler_lot(d)['synthese']['a_justifier_centimes'] == 6_000

def test_b3_regularisation_et_releve_entrent_en_valeur_absolue_et_la_fonction_est_unique():
    appels = [{'statut': ECART, 'ecart_definitif_defaveur_centimes': 100, 'ecart_definitif_faveur_centimes': 40}]
    regs = [{'statut': ECART, 'ecart_centimes': -250}, {'statut': CONFORME, 'ecart_centimes': 0}]
    assert cc.montants_a_justifier(appels, regs, -7) == (100, 40 + 250 + 7)
    assert cc.montants_a_justifier(appels, regs, 7) == (107, 290)
    assert cc.montants_a_justifier([], [], 0) == (0, 0)

@pytest.mark.parametrize('annonce', [10_007, 9_993], ids=['relevé_plus_7', 'relevé_moins_7'])
def test_v3_l_ecart_du_dernier_releve_entre_dans_le_montant_a_faire_justifier(annonce):
    """Documentation retirée de la version publique."""
    exo = exercice(bud=budget(k1=400_000))
    appels = [appel(i, i, EXIGIBILITES[i], [ligne('budget', 10_000, 1)]) for i in range(1, 5)]
    paiements = [{'id_paiement': i, 'date_paiement': EXIGIBILITES[i], 'montant_centimes': 10_000} for i in (1, 2, 3)]
    d = _dossier_minimal(exercices=[exo], cles=CLES, tantiemes=TANT, appels=appels, paiements=paiements,
                         releves=[{'id_releve': 1, 'date_arrete': '2025-12-31', 'solde_annonce_centimes': annonce}])
    res = controler_lot(d)
    assert res['compte']['solde_recu_centimes'] == 10_000 and res['synthese']['nb_ecarts'] == 0
    assert res['synthese']['a_justifier_centimes'] == 7

def test_v2_tolerance_de_la_regularisation_un_centime_par_cle():
    """Documentation retirée de la version publique."""
    cles, tant = {1: cle(1, TOT), 2: cle(2, TOT)}, {1: T, 2: T}
    e1 = exercice(1, bud=budget(k1=(1_000_000, 1_000_000, 0), k2=(1_000_000, 1_000_000, 0)), comptes=1)
    e2 = exercice(2, '2026-01-01', '2026-12-31', bud=budget(k1=1_000_000, k2=1_000_000))
    base = [appel(10 + i, i, EXIGIBILITES[i], [ligne('budget', 25_000, 1), ligne('budget', 25_000, 2)]) for i in range(1, 5)]

    def statut(recu):
        appels = base + [appel(20, 1, '2026-01-01', [ligne('regularisation', recu)], id_exercice=2)]
        return controler_regularisation(e1, [e1, e2], cles, tant, LOT, appels)

    assert statut(0)['statut'] == CONFORME and statut(0)['attendu_centimes'] == 0
    assert (statut(2)['statut'], statut(-2)['statut']) == (ARRONDI, ARRONDI)
    assert (statut(3)['statut'], statut(-3)['statut']) == (ECART, ECART)

def _ctx_i1(ligne_reg_kw=None, date_hors='2026-06-15'):
    e1 = exercice(1, bud=budget(k1=(1_000_000, 1_100_000, 0)), comptes=1)
    e2 = exercice(2, '2026-01-01', '2026-12-31', bud=budget(k1=1_000_000))
    appels = [appel(10 + i, i, EXIGIBILITES[i], [ligne('budget', 25_000, 1)]) for i in range(1, 5)]
    appels += [appel(20 + i, i, f'2026-0{3 * i - 2}-01' if i < 4 else '2026-10-01', [ligne('budget', 25_000, 1)], id_exercice=2)
               for i in range(1, 5)]
    reg = dict(ligne('regularisation', 10_000, None, 'Régul. 2025'), **(ligne_reg_kw or {}))
    appels.append(appel(30, None, date_hors, [reg], id_exercice=None))
    return e1, [e1, e2], appels

def test_i1_regularisation_sur_un_appel_sans_exercice_est_imputee_au_dernier_exercice_clos():
    e1, exos, appels = _ctx_i1()

    seules_suivant = [l for a in appels if a['id_exercice'] == 2 for l in a['lignes'] if l['nature'] == 'regularisation']
    assert sum(l['montant_centimes'] for l in seules_suivant) == 0
    r = controler_regularisation(e1, exos, CLES, TANT, LOT, appels)
    assert r['statut'] == CONFORME and r['recu_centimes'] == 10_000 and r['ecart_centimes'] == 0
    res = controler_lot(_dossier_minimal(exercices=exos, cles=CLES, tantiemes=TANT, appels=appels))
    assert res['synthese']['a_justifier_centimes'] == 0

def test_i1_une_ligne_peut_designer_son_exercice_regularise():
    e1, exos, appels = _ctx_i1({'id_exercice_regularise': 1}, date_hors='2027-03-01')
    assert controler_regularisation(e1, exos, CLES, TANT, LOT, appels)['statut'] == CONFORME
    e1, exos, appels = _ctx_i1({'id_exercice_regularise': 2}, date_hors='2027-03-01')
    r = controler_regularisation(e1, exos, CLES, TANT, LOT, appels)
    assert r['statut'] == ECART and r['recu_centimes'] == 0

def test_i1_imputation_par_defaut_dernier_exercice_dont_la_fin_precede_l_exigibilite():
    e1 = exercice(1)
    e2 = exercice(2, '2026-01-01', '2026-12-31')
    exos = [e1, e2]
    f = lambda ligne_, jour: cc.exercice_imputation_regularisation(ligne_, jour, exos, 1)

    assert f({}, '2026-06-15') == 1 and f({}, '2027-02-01') is None and f({}, '2025-06-01') is None
    assert f({'id_exercice_regularise': 2}, '2026-06-15') == 2
    assert f({}, '2026-01-01') == 1

def _compte_i2(solde_decembre, avec_emission=True):
    appels = [{'id_appel': 1, 'date_exigibilite': '2026-01-01', 'date_emission': '2025-12-10' if avec_emission else None,
               'total_annonce_centimes': 25_000, 'attendu_total_centimes': 25_000, 'statut': CONFORME}]
    releves = [{'id_releve': 1, 'date_arrete': '2025-11-30', 'solde_annonce_centimes': 0},
               {'id_releve': 2, 'date_arrete': '2025-12-31', 'solde_annonce_centimes': solde_decembre}]
    return compte_coproprietaire(appels, [], releves)

def test_i2_le_syndic_qui_compte_l_appel_emis_n_est_pas_divergent():
    c = _compte_i2(25_000)

    assert c['releves'][1]['solde_recu_centimes'] == 25_000 and c['releves'][1]['lecture'] == 'emission'
    assert c['alertes'] == [] and c['ecart_dernier_releve_centimes'] == 0
    sans_emission = _compte_i2(25_000, avec_emission=False)
    assert sans_emission['releves'][1]['ecart_releve_centimes'] == 25_000 and sans_emission['alertes']

def test_i2_l_autre_lecture_reste_admise_et_un_solde_qui_ne_correspond_a_aucune_est_divergent():
    c = _compte_i2(0)
    assert c['alertes'] == [] and c['releves'][1]['lecture'] == 'exigibilite'
    c = _compte_i2(25_001)
    assert len(c['alertes']) == 1 and abs(c['alertes'][0]['ecart_centimes']) == 1
    assert c['ecart_dernier_releve_centimes'] == 1

def _ctx_i3(avec_rang_2):
    prec = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=2_000_000))
    exo = exercice(2, ag='2025-05-15', autorisation=1, bud=budget(k1=3_000_000))
    appels = [appel(1, 1, EXIGIBILITES[1], [ligne('budget', 50_000, 1)], id_exercice=2)]
    if avec_rang_2:
        appels.append(appel(2, 2, EXIGIBILITES[2], [ligne('budget', 50_000, 1)], id_exercice=2))
    appels.append(appel(3, 3, EXIGIBILITES[3], [ligne('budget', 100_000, 1)], id_exercice=2))
    return [prec, exo], appels

def test_i3_rang_2_non_saisi_le_rang_3_est_base_manquante_et_non_un_ecart_faux():
    exos, appels = _ctx_i3(False)

    assert cc.provision_apres_art43(3_000_000, 2_000_000, T, TOT, 4, 1, 3, 'cumulative') == 83_334 != 100_000
    r3 = ctrl(appels[1], exos, CLES, TANT, appels)
    assert r3['statut'] == BASE_MANQUANTE and 'rang 2' in ' '.join(r3['raisons_base_manquante'])
    assert 'écart' not in ' '.join(a['message'] for a in r3['alertes'] if a['code'] == 'ecart_appel')
    assert ctrl(appels[0], exos, CLES, TANT, appels)['statut'] == CONFORME

def test_i3_une_fois_le_rang_2_saisi_tout_est_conforme():
    exos, appels = _ctx_i3(True)
    assert [ctrl(a, exos, CLES, TANT, appels)['statut'] for a in appels] == [CONFORME] * 3

def _non_vote_2025(exercices_avant):
    exo = exercice(3, '2025-01-01', '2025-12-31', statut='non_vote', autorisation=1)
    appels = [appel(1, 1, EXIGIBILITES[1], [ligne('budget', 75_000, 1)], id_exercice=3)]
    return exercices_avant + [exo], appels

def test_i4_exercice_precedent_non_contigu_donne_base_manquante():
    e2023 = exercice(1, '2023-01-01', '2023-12-31', bud=budget(k1=2_000_000))
    exos, appels = _non_vote_2025([e2023])
    r = ctrl(appels[0], exos, CLES, TANT, appels)

    assert cumul_ref(2_000_000, T, TOT, 4, 1) == 50_000 != 75_000
    assert r['statut'] == BASE_MANQUANTE and 'exercice précédent' in ' '.join(r['raisons_base_manquante'])

def test_v1_deux_exercices_anterieurs_c_est_le_budget_de_l_exercice_contigu_qui_sert():
    e2023 = exercice(1, '2023-01-01', '2023-12-31', bud=budget(k1=2_000_000))
    e2024 = exercice(2, '2024-01-01', '2024-12-31', bud=budget(k1=3_000_000))
    exos, appels = _non_vote_2025([e2023, e2024])
    assert cumul_ref(2_000_000, T, TOT, 4, 1) != cumul_ref(3_000_000, T, TOT, 4, 1) == 75_000
    r = ctrl(appels[0], exos, CLES, TANT, appels)
    assert r['statut'] == CONFORME and r['attendu_centimes'] == 75_000
    assert cc._exercice_precedent(exos[-1], exos) is e2024

def test_i4_exercice_suivant_non_contigu_la_regularisation_n_est_pas_comparee_a_un_exercice_lointain():
    e1 = exercice(1, bud=budget(k1=(1_000_000, 1_100_000, 0)), comptes=1)
    e3 = exercice(3, '2027-01-01', '2027-12-31', bud=budget(k1=1_000_000))
    appels = [appel(10 + i, i, EXIGIBILITES[i], [ligne('budget', 25_000, 1)]) for i in range(1, 5)]
    appels += [appel(30 + i, i, f'2027-0{3 * i - 2}-01' if i < 4 else '2027-10-01', [ligne('budget', 25_000, 1)], id_exercice=3)
               for i in range(1, 5)]
    r = controler_regularisation(e1, [e1, e3], CLES, TANT, LOT, appels)
    assert r['statut'] == BASE_MANQUANTE and 'non contigu' in r['raison'] and '01/01/2026' in r['raison']
    assert cc._exercice_suivant(e1, [e1, e3]) is None

def test_i4_la_limite_de_l_ag_tardive_se_mesure_a_la_fin_de_l_exercice_contigu():
    e2023 = exercice(1, '2023-01-01', '2023-12-31')
    exo = exercice(3, '2025-01-01', '2025-12-31', ag='2025-05-01')

    assert not [a for a in cc.alertes_exercice(exo, [e2023, exo]) if a['code'] == 'ag_budget_tardive']

def _ctx_i5(rangs_saisis):
    e0 = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=2_000_000), ft=1_200_000)
    e1 = exercice(2, ag='2025-05-15', autorisation=1, bud=budget(k1=2_000_000), ft=2_000_000)
    montants = {1: (50_000, 30_000), 2: (50_000, 30_000), 3: (50_000, 70_000), 4: (50_000, 70_000)}
    appels = [appel(r, r, EXIGIBILITES[r], [ligne('budget', montants[r][0], 1), ligne('fonds_travaux', montants[r][1])],
                    id_exercice=2) for r in rangs_saisis]
    return [e0, e1], appels

def test_i5_cotisation_fonds_de_travaux_appelee_avant_le_vote_est_a_verifier_sans_ecart():
    exos, appels = _ctx_i5((1,))
    r = ctrl(appels[0], exos, CLES, TANT, appels)

    assert cc.provisions_attendues(2_000_000, T, TOT, 4)['cumulative'][0] == 50_000 != 30_000
    assert r['statut'] == A_VERIFIER and r['ecart_definitif_centimes'] == 0
    ft = [l for l in r['lignes'] if l['kind'] == 'fonds_travaux'][0]
    assert ft['statut'] == A_VERIFIER and ft['attendu_centimes'] == ft['recu_centimes'] == 30_000
    assert ft['mention'] == cc.MENTION_FT_REPRISE and 'fonds_travaux_avant_vote' in codes(r)
    assert controler_lot(_dossier_minimal(exercices=exos, cles=CLES, tantiemes=TANT,
                                          appels=appels))['synthese']['a_justifier_centimes'] == 0

def test_i5_apres_le_vote_on_applique_le_reste_du_fonds_de_travaux_voté():
    exos, appels = _ctx_i5((1, 2, 3, 4))

    assert (200_000 - 60_000) // 2 == 70_000 != 50_000
    res = [ctrl(a, exos, CLES, TANT, appels) for a in appels]
    assert [r['statut'] for r in res] == [A_VERIFIER, A_VERIFIER, CONFORME, CONFORME]
    ft3 = [l for l in res[2]['lignes'] if l['kind'] == 'fonds_travaux'][0]
    assert ft3['attendu_centimes'] == 70_000 and ft3['mention'].startswith('reste du fonds de travaux')

def test_i5_apres_le_vote_avec_un_rang_manquant_le_fonds_de_travaux_est_base_manquante():
    exos, appels = _ctx_i5((1, 3))
    r3 = ctrl(appels[1], exos, CLES, TANT, appels)
    ft = [l for l in r3['lignes'] if l['kind'] == 'fonds_travaux'][0]
    assert ft['statut'] == BASE_MANQUANTE and 'rang 2' in ft['raison'] and r3['statut'] == BASE_MANQUANTE

def test_i6_hors_periode_de_propriete_tout_l_ecart_est_definitif_et_a_faire_justifier():
    lot = dict(LOT, date_fin_propriete='2024-12-31')
    exo = exercice(bud=budget(k1=1_000_000))
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_000, 1)])
    r = ctrl(a, [exo], CLES, TANT, [a], lot=lot)
    assert r['periode_propriete'] == 'hors' and r['statut'] == ECART and r['nature_ecart'] == 'definitif'
    assert r['ecart_definitif_centimes'] == 25_000 and r['ecart_provisionnel_centimes'] == 0
    msg = [x['message'] for x in r['alertes'] if x['code'] == 'ecart_appel'][0]
    assert 'rattrapé' not in msg and 'à faire justifier' in msg
    s = controler_lot(_dossier_minimal(lot=lot, exercices=[exo], cles=CLES, tantiemes=TANT, appels=[a]))['synthese']
    assert s['a_justifier_centimes'] == 25_000

def test_i6_en_periode_de_propriete_le_meme_ecart_reste_provisionnel():
    exo = exercice(bud=budget(k1=1_000_000))
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 26_000, 1)])
    r = ctrl(a, [exo], CLES, TANT, [a])
    assert r['nature_ecart'] == 'provisionnel' and r['ecart_definitif_centimes'] == 0

def _appel_arrondi_avec_frais(ft_delta, avec_frais=True):
    exo = exercice(bud=budget(k1=1_234_567), ft=123_457)
    cles, tant = {1: cle(1, TOT_A)}, {1: T_A}
    att_b = cc.provision_attendue(1_234_567, T_A, TOT_A, 4, 1, 'cumulative')
    att_f = cc.provision_attendue(123_457, T_A, TOT_A, 4, 1, 'cumulative')
    lignes = [ligne('budget', att_b, 1), ligne('fonds_travaux', att_f + ft_delta)]
    if avec_frais:
        lignes.append(ligne('frais', 1_500, None, 'Frais'))
    a = appel(1, 1, EXIGIBILITES[1], lignes)
    return ctrl(a, [exo], cles, tant, [a])

def test_i10_un_centime_d_arrondi_dans_un_appel_a_verifier_n_est_pas_un_ecart():
    r = _appel_arrondi_avec_frais(1)
    assert r['statut'] == A_VERIFIER and r['decision'] == ARRONDI
    ft = [l for l in r['lignes'] if l['kind'] == 'fonds_travaux'][0]
    assert ft['ecart_centimes'] == 1 and ft['statut'] == ARRONDI
    assert _appel_arrondi_avec_frais(1, avec_frais=False)['statut'] == ARRONDI
    assert [l['statut'] for l in r['lignes'] if l['kind'] == 'budget'] == [CONFORME]

def test_i10_un_vrai_ecart_reste_un_ecart_malgre_la_ligne_non_recalculable():
    r = _appel_arrondi_avec_frais(100)
    assert r['statut'] == ECART and r['decision'] == ECART
    assert [l['statut'] for l in r['lignes'] if l['kind'] == 'fonds_travaux'] == [ECART]

@pytest.mark.parametrize('jour,alerte', [('2019-01-01', True), ('2026-01-01', True), ('2024-12-31', True),
                                         ('2025-01-01', False), ('2025-12-31', False)],
                         ids=['2019', 'lendemain_de_la_fin', 'veille_du_debut', 'premier_jour', 'dernier_jour'])
def test_m2_appel_exigible_hors_des_dates_de_son_exercice(jour, alerte):
    exo = exercice(bud=budget(k1=1_000_000))
    a = appel(1, 1, jour, [ligne('budget', 25_000, 1)])
    r = ctrl(a, [exo], CLES, TANT, [a])
    assert ('exigibilite_hors_exercice' in codes(r)) == alerte

def test_v4_travaux_rattaches_a_l_echeance_par_la_date_quand_le_rang_n_est_pas_saisi():
    exo = exercice(bud={})
    a = appel(1, None, '2025-02-01', [ligne('travaux', 33_334, None, 'Ravalement', 7, None)], id_exercice=1)
    r = ctrl(a, [exo], {1: cle(1, TOT)}, TANT, [a], travaux=_travaux())
    assert r['statut'] == CONFORME and r['attendu_centimes'] == 33_334
    a_hors = appel(1, None, '2025-02-10', [ligne('travaux', 33_334, None, 'Ravalement', 7, None)], id_exercice=1)
    assert ctrl(a_hors, [exo], {1: cle(1, TOT)}, TANT, [a_hors], travaux=_travaux())['statut'] == BASE_MANQUANTE

def test_v4_ligne_d_un_appel_arrondi_est_affichee_arrondi_et_non_ecart():
    exo, cles, tant = contexte_deux_cles()
    a = appels_deux_cles([1, 0, 0, 0])[0]
    r = ctrl(a, [exo], cles, tant, [a])
    assert r['statut'] == ARRONDI
    assert [l['statut'] for l in r['lignes']] == [ARRONDI, CONFORME]

def test_v4_pieces_d_exercice_pas_reclamees_hors_periode_de_propriete():
    exo = exercice(bud=budget(k1=B_A), comptes=1)
    d = _dossier_minimal(exercices=[exo], appels=[], lot=dict(LOT, date_fin_propriete='2024-12-31'))
    roles = {(p['objet'], p['role']) for p in cc.pieces_manquantes(d)}
    assert not [r for r in roles if r[0] == 'exercice']
    d_dans = _dossier_minimal(exercices=[exo], appels=[])
    assert ('exercice', 'pv_budget') in {(p['objet'], p['role']) for p in cc.pieces_manquantes(d_dans)}
