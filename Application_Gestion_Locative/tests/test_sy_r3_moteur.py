# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from db import copro_controle as cc
from db.copro_controle import (A_VERIFIER, ARRONDI, BASE_MANQUANTE, CONFORME, ECART, compte_coproprietaire, controler_lot,
                               controler_regularisation)
from tests.test_sy1_moteur import (EXIGIBILITES, LOT, _dossier_minimal, appel, budget, cle, ctrl, exercice, ligne)

T, TOT = 100, 1000
CLES, TANT = {1: cle(1, TOT)}, {1: T}

def codes(r):
    return {a['code'] for a in r['alertes']}

def _n2():
    """Documentation retirée de la version publique."""
    e23 = exercice(1, '2023-01-01', '2023-12-31', bud=budget(k1=(1_000_000, 1_100_000, 0)), comptes=1)
    e25 = exercice(3, '2025-01-01', '2025-12-31', bud=budget(k1=1_000_000))
    dates = {1: '2023-01-01', 2: '2023-04-01', 3: '2023-07-01', 4: '2023-10-01'}
    appels = [appel(10 + r, r, dates[r], [ligne('budget', 25_000, 1)], id_exercice=1) for r in range(1, 5)]
    appels.append(appel(30, 1, '2025-01-01', [ligne('budget', 25_000, 1), ligne('regularisation', -4_000, None, 'Régul. 2024')],
                        id_exercice=3))
    return [e23, e25], appels

def test_r21_exercice_non_contigu_rien_n_est_impute_la_ligne_est_base_manquante_jamais_un_ecart():
    exos, appels = _n2()

    avant = [e for e in exos if e['date_fin'] < '2025-01-01']
    assert max(avant, key=lambda e: e['date_fin'])['id_exercice'] == 1
    assert cc.exercice_imputation_regularisation({}, '2025-01-01', exos, 1, 3) is None
    res = controler_lot(_dossier_minimal(exercices=exos, cles=CLES, tantiemes=TANT, appels=appels))
    reg23 = [r for r in res['regularisations'] if r['id_exercice'] == 1][0]
    assert reg23['statut'] == BASE_MANQUANTE and reg23['ecart_centimes'] is None
    assert res['synthese']['a_justifier_centimes'] == 0 and 'ecart_regularisation' not in codes(res)
    a25 = [r for r in res['appels'] if r['id_appel'] == 30][0]
    ligne_reg = [l for l in a25['lignes'] if l['kind'] == 'regularisation_reprise'][0]
    assert ligne_reg['statut'] == BASE_MANQUANTE and ligne_reg['raison'] == 'exercice régularisé non saisi'
    assert a25['statut'] == CONFORME
    assert 'exercice_regularise_non_saisi' in codes(a25)
    assert a25['attendu_total_centimes'] == 25_000 - 4_000

def test_r21_avec_l_exercice_contigu_saisi_la_ligne_lui_est_imputee():
    exos, appels = _n2()
    e24 = exercice(2, '2024-01-01', '2024-12-31', bud=budget(k1=(1_000_000, 960_000, 0)), comptes=1)
    exos = [exos[0], e24, exos[1]]
    assert cc.exercice_imputation_regularisation({}, '2025-01-01', exos, 1, 3) == 2
    appels += [appel(20 + r, r, d, [ligne('budget', 25_000, 1)], id_exercice=2)
               for r, d in ((1, '2024-01-01'), (2, '2024-04-01'), (3, '2024-07-01'), (4, '2024-10-01'))]
    r24 = [r for r in controler_lot(_dossier_minimal(exercices=exos, cles=CLES, tantiemes=TANT, appels=appels))['regularisations']
           if r['id_exercice'] == 2][0]
    assert r24['statut'] == CONFORME and r24['recu_centimes'] == r24['attendu_centimes'] == -4_000

def test_r21_la_designation_d_un_exercice_sur_la_ligne_l_emporte_meme_non_contigu():
    exos, appels = _n2()
    appels[-1]['lignes'][1]['id_exercice_regularise'] = 1
    assert cc.exercice_imputation_regularisation(appels[-1]['lignes'][1], '2025-01-01', exos, 1, 3) == 1
    a25 = controler_lot(_dossier_minimal(exercices=exos, cles=CLES, tantiemes=TANT, appels=appels))['appels'][-1]
    assert [l['statut'] for l in a25['lignes'] if l['kind'] == 'regularisation_reprise'] == [A_VERIFIER]

def test_r21_un_appel_hors_budget_se_rattache_a_l_exercice_qui_contient_sa_date():
    e1 = exercice(1)
    e2 = exercice(2, '2026-01-01', '2026-12-31')
    assert cc.exercice_imputation_regularisation({}, '2026-06-15', [e1, e2], 1, None) == 1
    assert cc.exercice_imputation_regularisation({}, '2027-06-15', [e1, e2], 1, None) is None

def _ft_avant_vote(recu, ft_prec=1_200_000, nb_prec=4, rang=1, ag='2025-05-15', precedent=True, fin_prec='2024-12-31'):
    e0 = exercice(1, '2024-01-01', fin_prec, nb=nb_prec, bud=budget(k1=2_000_000), ft=ft_prec)
    e1 = exercice(2, ag=ag, autorisation=1, bud=budget(k1=2_000_000), ft=1_200_000)
    a = appel(1, rang, EXIGIBILITES[rang], [ligne('budget', 50_000, 1), ligne('fonds_travaux', recu)], id_exercice=2)
    return ctrl(a, [e0, e1] if precedent else [e1], CLES, TANT, [a])

def _ligne_ft(r):
    return [l for l in r['lignes'] if l['kind'] == 'fonds_travaux'][0]

def test_r22_montant_egal_au_quart_du_fonds_precedent_est_a_verifier_reprise():
    r = _ft_avant_vote(30_000)
    assert _ligne_ft(r)['statut'] == A_VERIFIER and _ligne_ft(r)['mention'] == cc.MENTION_FT_REPRISE
    assert r['statut'] == A_VERIFIER and r['ecart_definitif_centimes'] == 0

def test_r22_montant_different_est_un_ecart_definitif_sans_base_votee_retrouvee():
    r = _ft_avant_vote(1_000_000)

    assert r['statut'] == ECART and r['nature_ecart'] == 'definitif' and r['libelle'] == cc.LIBELLE_FT_SANS_BASE
    assert _ligne_ft(r)['attendu_centimes'] == 30_000 and _ligne_ft(r)['ecart_centimes'] == 970_000
    assert r['ecart_definitif_centimes'] == 970_000 and 'à faire justifier' in [a for a in r['alertes'] if a['code'] == 'ecart_appel'][0]['message']
    assert cc.LIBELLE_FT_SANS_BASE in [a for a in r['alertes'] if a['code'] == 'ecart_appel'][0]['message']

def test_r22_la_repartition_suit_le_nombre_d_appels_de_l_exercice_precedent_methode_cumulative():

    assert cc.provision_attendue(1_200_000, T, TOT, 2, 1, 'cumulative') == 60_000 != cc.provision_attendue(1_200_000, T, TOT, 4, 1, 'cumulative')
    assert _ligne_ft(_ft_avant_vote(60_000, nb_prec=2))['statut'] == A_VERIFIER
    r = _ft_avant_vote(30_000, nb_prec=2)
    assert r['statut'] == ECART and _ligne_ft(r)['attendu_centimes'] == 60_000 and _ligne_ft(r)['ecart_centimes'] == -30_000

def test_r22_sans_exercice_precedent_ou_sans_fonds_de_travaux_precedent_base_manquante():
    r = _ft_avant_vote(30_000, precedent=False)
    assert _ligne_ft(r)['statut'] == BASE_MANQUANTE and r['statut'] == BASE_MANQUANTE
    assert 'exercice précédent non saisi' in _ligne_ft(r)['raison']
    r = _ft_avant_vote(30_000, ft_prec=None)
    assert _ligne_ft(r)['statut'] == BASE_MANQUANTE and 'non saisi' in _ligne_ft(r)['raison']
    r = _ft_avant_vote(30_000, fin_prec='2024-12-30')
    assert _ligne_ft(r)['statut'] == BASE_MANQUANTE and 'non contigu' in _ligne_ft(r)['raison']

def test_r22_l_ecart_annuel_du_fonds_de_travaux_entre_dans_a_faire_justifier_sans_double_compte():
    e0 = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=2_000_000), ft=1_200_000)
    e1 = exercice(2, ag='2025-05-15', autorisation=1, bud=budget(k1=2_000_000), ft=1_200_000)
    ft = {1: 1_000_000, 2: 30_000, 3: 30_000, 4: 30_000}
    appels = [appel(r, r, EXIGIBILITES[r], [ligne('budget', 50_000, 1), ligne('fonds_travaux', ft[r])], id_exercice=2)
              for r in range(1, 5)]
    res = controler_lot(_dossier_minimal(exercices=[e0, e1], cles=CLES, tantiemes=TANT, appels=appels))

    assert [r['statut'] for r in res['appels']] == [ECART, A_VERIFIER, CONFORME, CONFORME]
    assert res['synthese']['a_justifier_centimes'] == 970_000
    assert res['ecarts_annuels_ft'] == {}

def test_r22_un_ecart_annuel_non_explique_par_un_appel_est_ajoute_en_valeur_absolue():

    ligne_ft = {'kind': 'fonds_travaux', 'annuel_ecart_centimes': 500, 'ecart_centimes': 0}
    res_appels = [{'id_exercice': 2, 'statut': CONFORME, 'lignes': [ligne_ft], 'periode_propriete': 'pleine'}]
    exo = exercice(2)
    assert cc.ecarts_annuels_ft(res_appels, {2: exo}) == {2: 500}
    assert cc.montants_a_justifier(res_appels, [], 0, [500]) == (500, 0)
    assert cc.montants_a_justifier(res_appels, [], 0, [-500, 500]) == (500, 500)
    ligne_ft['annuel_ecart_centimes'] = 4
    assert cc.ecarts_annuels_ft(res_appels, {2: exo}) == {}
    ligne_ft['annuel_ecart_centimes'] = 500
    res_appels[0]['periode_propriete'] = 'mutation'
    assert cc.ecarts_annuels_ft(res_appels, {2: exo}) == {}

def _n6(autorisation, rangs=(2, 3, 4), avec_rang_1=False):
    e0 = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=2_000_000))
    e1 = exercice(2, ag='2025-03-15', autorisation=autorisation, bud=budget(k1=3_000_000))
    appels = [appel(r, r, EXIGIBILITES[r], [ligne('budget', 100_000, 1)], id_exercice=2) for r in rangs]
    if avec_rang_1:
        appels.insert(0, appel(9, 1, EXIGIBILITES[1], [ligne('budget', 75_000, 1)], id_exercice=2))
    return [e0, e1], appels

def test_r23_sans_autorisation_aucune_provision_n_a_pu_preceder_le_vote_le_budget_vote_se_repartit_sur_les_appels_emis():
    exos, appels = _n6(0)
    res = [ctrl(a, exos, CLES, TANT, appels) for a in appels]

    assert [r['statut'] for r in res] == [CONFORME] * 3
    assert [r['attendu_centimes'] for r in res] == [100_000] * 3
    assert 'sans autorisation art. 43' in _ligne_budget(res[0])['mention']

def _ligne_budget(r):
    return [l for l in r['lignes'] if l['kind'] == 'budget'][0]

def test_r23_avec_autorisation_le_controle_des_rangs_manquants_s_applique_toujours():
    exos, appels = _n6(1)
    r = ctrl(appels[0], exos, CLES, TANT, appels)
    assert r['statut'] == BASE_MANQUANTE and 'rang 1 manquant' in r['raisons_base_manquante'][0]
    assert 'renumérotez' in r['raisons_base_manquante'][0]

def test_r23_l_appel_d_avant_le_vote_reste_base_manquante_et_ne_bloque_pas_les_autres():
    exos, appels = _n6(0, avec_rang_1=True)
    res = {a['rang']: ctrl(a, exos, CLES, TANT, appels) for a in appels}
    assert res[1]['statut'] == BASE_MANQUANTE and 'autorisation art. 43 non saisie' in res[1]['raisons_base_manquante'][0]
    assert [res[r]['statut'] for r in (2, 3, 4)] == [CONFORME] * 3

def test_r23_la_repartition_suit_les_appels_restant_a_emettre_et_non_les_appels_saisis():

    exos, appels = _n6(0, rangs=(2, 3))
    r2 = ctrl(appels[0], exos, CLES, TANT, appels)
    assert r2['attendu_centimes'] == 100_000 and r2['statut'] == CONFORME

@pytest.mark.parametrize('iso,valide', [('1990-01-01', True), ('2100-12-31', True), ('1989-12-31', False), ('2101-01-01', False),
                                        ('9999-12-31', False), ('0001-01-01', False), ('2025-02-30', False), ('2025-1-1', False),
                                        ('２０２５-01-01', False), (None, False)])
def test_r24_date_valide_bornes_1990_2100(iso, valide):
    assert cc.date_valide(iso) is valide

def test_r24_les_fonctions_de_lecture_ne_levent_jamais_d_exception_sur_une_date_hors_bornes():

    for iso in ('9999-12-31', '0001-01-01', 'pas une date', None):
        assert cc._jour_precedent(iso) is None or isinstance(cc._jour_precedent(iso), str)
        cc._jour_suivant(iso), cc._ajouter_mois(iso, 6)
    assert cc._jour_suivant('9999-12-31') is None and cc._jour_precedent('0001-01-01') is None
    e9 = exercice(1, '9999-01-01', '9999-12-31', bud=budget(k1=1_000_000), ag='9999-06-01')
    e0 = exercice(2, '0001-01-01', '0001-12-31', bud=budget(k1=1_000_000), ag='0001-06-01')
    a9 = appel(1, 1, '9999-06-01', [ligne('budget', 25_000, 1)], id_exercice=1)
    a0 = appel(2, 1, '0001-02-01', [ligne('budget', 25_000, 1)], id_exercice=2)
    res = controler_lot(_dossier_minimal(exercices=[e9, e0], cles=CLES, tantiemes=TANT, appels=[a9, a0],
                                         releves=[{'id_releve': 1, 'date_arrete': '9999-12-31', 'solde_annonce_centimes': 0}]),
                        date_ref='2026-10-27')
    assert [r['statut'] for r in res['appels']] == [BASE_MANQUANTE, BASE_MANQUANTE]
    assert all('date invalide' in r['raisons_base_manquante'][0] for r in res['appels'])
    assert 'date_invalide' in codes(res)
    assert all(r['statut'] == BASE_MANQUANTE and 'date invalide' in r['raison'] for r in res['regularisations'])
    assert cc.alertes_exercice(e9, [e9], '2026-10-27')[0]['code'] == 'date_invalide'

def test_r24_une_date_valide_ne_change_rien():
    e = exercice(1, bud=budget(k1=1_000_000))
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_000, 1)])
    r = ctrl(a, [e], CLES, TANT, [a])
    assert r['statut'] == CONFORME and 'date_invalide' not in codes(r)

def _compte(solde_decembre):
    appels = [{'id_appel': 1, 'date_exigibilite': '2026-01-01', 'date_emission': '2025-12-10', 'total_annonce_centimes': 25_000,
               'attendu_total_centimes': 25_000, 'statut': CONFORME}]
    releves = [{'id_releve': 1, 'date_arrete': '2025-11-30', 'solde_annonce_centimes': 0},
               {'id_releve': 2, 'date_arrete': '2025-12-31', 'solde_annonce_centimes': solde_decembre}]
    return compte_coproprietaire(appels, [], releves)

def test_r25_seule_la_lecture_exigibilite_concorde():
    c = _compte(0)
    assert c['alertes'] == [] and c['releves'][1]['lecture'] == 'exigibilite' and c['releves'][1]['solde_recu_centimes'] == 0

def test_r25_seule_la_lecture_emission_concorde():
    c = _compte(25_000)
    assert c['alertes'] == [] and c['releves'][1]['lecture'] == 'emission' and c['releves'][1]['solde_recu_centimes'] == 25_000

def test_r25_aucune_ne_concorde_on_retient_l_ecart_le_plus_petit_et_la_lecture_qui_le_donne():

    c = _compte(100)
    assert c['alertes'][0]['ecart_centimes'] == 100 and c['releves'][1]['lecture'] == 'exigibilite'
    c = _compte(24_900)
    assert c['alertes'][0]['ecart_centimes'] == -100 and c['releves'][1]['lecture'] == 'emission'
    c = _compte(12_500)
    assert abs(c['alertes'][0]['ecart_centimes']) == 12_500 and c['releves'][1]['lecture'] == 'exigibilite'

def test_r29_exercice_precedent_saisi_mais_non_contigu_dit_la_date_attendue():
    e24 = exercice(1, '2024-01-01', '2024-12-30', bud=budget(k1=2_000_000))
    e25 = exercice(2, statut='non_vote', autorisation=1)
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 50_000, 1)], id_exercice=2)
    r = ctrl(a, [e24, e25], CLES, TANT, [a])
    assert r['statut'] == BASE_MANQUANTE
    assert 'exercice précédent saisi, mais non contigu : sa fin doit être le 31/12/2024' in r['raisons_base_manquante'][0]
    assert cc._motif_voisin_absent(e25, [e25], -1) == 'exercice précédent non saisi'
    e26 = exercice(3, '2026-01-02', '2026-12-31')
    assert cc._motif_voisin_absent(e25, [e25, e26], +1) == 'exercice suivant saisi, mais non contigu : son début doit être le 01/01/2026'

def test_r29_un_exercice_qui_ne_sert_que_de_base_ne_reclame_que_le_pv_du_budget_pas_de_constat_de_comptes():
    e23 = exercice(3, '2023-01-01', '2023-12-31', bud=budget(k1=2_000_000), comptes=None)
    e24 = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=2_000_000), comptes=1)
    e25 = exercice(2, statut='non_vote', autorisation=1, comptes=1)
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 50_000, 1)], id_exercice=2)
    d = _dossier_minimal(exercices=[e23, e24, e25], cles=CLES, tantiemes=TANT, appels=[a])
    roles = lambda i: {p['role'] for p in cc.pieces_manquantes(d) if p['objet'] == 'exercice' and p['id_objet'] == i}
    assert roles(1) == {'pv_budget'}
    assert roles(2) == {'pv_budget', 'comptes', 'etat_individuel'}
    res = controler_lot(d, date_ref='2026-10-27')
    constats = [(a_['objet'], a_['id_objet']) for a_ in res['alertes'] if a_['code'] == 'comptes_non_approuves']
    assert ('exercice', 3) not in constats
    assert 'comptes_non_approuves' in {x['code'] for x in cc.alertes_exercice(e23, [e23, e24, e25], '2026-10-27')}

def test_r210_rang_non_emis_le_message_suggere_de_reduire_le_nombre_d_appels():
    e1 = exercice(1, bud=budget(k1=(1_000_000, 1_000_000, 0)), comptes=1)
    appels = [appel(10 + r, r, EXIGIBILITES[r], [ligne('budget', 33_333, 1)]) for r in (1, 2, 3)]
    r = controler_regularisation(e1, [e1], CLES, TANT, LOT, appels)
    assert r['rangs_manquants'] == [4]
    assert "si le syndic n'a émis que 3 appel(s), indiquez 3 appel(s) sur l'exercice" in r['raison']

    e3 = dict(e1, nb_appels=3)
    assert cc.rangs_manquants(appels, 1, e3['nb_appels']) == []

def test_r213_un_doublon_de_un_centime_n_est_jamais_un_arrondi():
    exo = exercice(bud=budget(k1=1_000_000), ft=120_000)
    premier = appel(1, 1, '2025-01-01', [ligne('budget', 25_000, 1), ligne('fonds_travaux', 3_000)])
    second = appel(2, 1, '2025-01-15', [ligne('fonds_travaux', 1)])
    r = ctrl(second, [exo], CLES, TANT, [premier, second])

    assert r['nb_lignes_recalculees'] == 1 and abs(r['ecart_centimes']) == 1 <= r['nb_lignes_recalculees']
    assert r['doublon'] and r['statut'] == ECART
    sans_doublon = ctrl(appel(3, 2, '2025-04-01', [ligne('budget', 25_000, 1), ligne('fonds_travaux', 3_001)]), [exo], CLES, TANT, [])
    assert sans_doublon['statut'] == ARRONDI

def test_r213_un_appel_exigible_le_jour_de_l_ag_est_apres_le_vote_pour_la_regle_des_rangs():
    e0 = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=2_000_000))
    e1 = exercice(2, ag=EXIGIBILITES[3], autorisation=1, bud=budget(k1=3_000_000))
    appels = [appel(1, 1, EXIGIBILITES[1], [ligne('budget', 50_000, 1)], id_exercice=2),
              appel(3, 3, EXIGIBILITES[3], [ligne('budget', 100_000, 1)], id_exercice=2)]
    assert cc._rangs_manquants_avant_vote(e1, appels) == [2]
    r3 = ctrl(appels[1], [e0, e1], CLES, TANT, appels)
    assert r3['statut'] == BASE_MANQUANTE and 'rang 2 manquant' in r3['raisons_base_manquante'][0]
