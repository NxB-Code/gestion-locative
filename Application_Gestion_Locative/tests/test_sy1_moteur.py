# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import math
import re
from fractions import Fraction

import pytest

from db import copro_controle as cc
from db.copro_controle import (
    A_VERIFIER, ARRONDI, BASE_MANQUANTE, CONFORME, ECART,
    arrondi, compte_coproprietaire, controler_appel, controler_lot, controler_regularisation, echeances_travaux,
    pieces_manquantes, proposer_paiements_depuis, provision_attendue, provisions_attendues, quote_part_annuelle,
)

def arr_ref(x):
    """Documentation retirée de la version publique."""
    x = Fraction(x)
    n = math.floor(abs(x) + Fraction(1, 2))
    return n if x >= 0 else -n

def cumul_ref(B, t, T, n, i):
    return arr_ref(Fraction(B * t * i, T * n)) - arr_ref(Fraction(B * t * (i - 1), T * n))

def reste_ref(B, t, T, n, i):
    qa = arr_ref(Fraction(B * t, T))
    a1 = arr_ref(Fraction(B * t, T * n))
    return a1 if i < n else qa - (n - 1) * a1

B_A, T_A, TOT_A, N = 1_234_567, 137, 10_000, 4
CUMUL_A = [cumul_ref(B_A, T_A, TOT_A, N, i) for i in range(1, N + 1)]
RESTE_A = [reste_ref(B_A, T_A, TOT_A, N, i) for i in range(1, N + 1)]

B_B = 40_000
LIGNE_B = cumul_ref(B_B, T_A, TOT_A, N, 1)

LOT = {'id_lot': 1, 'numero_lot': '12', 'date_debut_propriete': None, 'date_fin_propriete': None}

def cle(id_cle, total=TOT_A, type_='generale'):
    return {'id_cle': id_cle, 'libelle': f'Clé {id_cle}', 'type': type_, 'total_tantiemes': total}

def budget(**par_cle):
    """Documentation retirée de la version publique."""
    sortie = {}
    for nom, v in par_cle.items():
        k = int(nom[1:])
        if isinstance(v, tuple):
            B, C, P = v
        else:
            B, C, P = v, None, 0
        sortie[k] = {'montant_vote_centimes': B, 'charges_reelles_centimes': C, 'produits_centimes': P}
    return sortie

def exercice(id_exercice=1, debut='2025-01-01', fin='2025-12-31', statut='vote', nb=N, bud=None, ft=None, cle_ft=None,
             comptes=None, autorisation=0, ag=None):
    return {'id_exercice': id_exercice, 'id_copro': 1, 'date_debut': debut, 'date_fin': fin, 'statut_budget': statut,
            'date_ag_budget': ag, 'autorisation_art43': autorisation, 'nb_appels': nb,
            'fonds_travaux_annuel_centimes': ft, 'id_cle_fonds_travaux': cle_ft, 'comptes_approuves': comptes,
            'date_ag_comptes': None, 'budget': bud or {}}

def ligne(nature, montant, id_cle=None, libelle='', id_travaux=None, rang_echeance=None):
    return {'id_ligne': None, 'nature': nature, 'id_cle': id_cle, 'id_travaux': id_travaux,
            'rang_echeance': rang_echeance, 'libelle': libelle, 'montant_centimes': montant}

def appel(id_appel, rang, exigibilite, lignes, id_exercice=1, total=None, id_document='D1'):
    return {'id_appel': id_appel, 'id_exercice': id_exercice, 'rang': rang, 'date_exigibilite': exigibilite,
            'date_emission': None, 'id_document': id_document,
            'total_annonce_centimes': sum(l['montant_centimes'] for l in lignes) if total is None else total,
            'lignes': lignes}

EXIGIBILITES = {1: '2025-01-01', 2: '2025-04-01', 3: '2025-07-01', 4: '2025-10-01'}

def ctrl(a, exercices, cles, tantiemes, appels_lot=None, travaux=None, lot=LOT, exo=None):
    """Documentation retirée de la version publique."""
    par_id = {e['id_exercice']: e for e in exercices}
    return controler_appel(a, lot, exo if exo is not None else par_id.get(a.get('id_exercice')), exercices, cles,
                           tantiemes, travaux or {}, appels_lot if appels_lot is not None else [a])

def contexte_deux_cles(**kw):
    exo = exercice(bud=budget(k1=B_A, k2=B_B), **kw)
    return exo, {1: cle(1), 2: cle(2)}, {1: T_A, 2: T_A}

def appels_deux_cles(deltas_a, deltas_b=(0, 0, 0, 0)):
    """Documentation retirée de la version publique."""
    return [appel(i, i, EXIGIBILITES[i],
                  [ligne('budget', CUMUL_A[i - 1] + deltas_a[i - 1], 1), ligne('budget', LIGNE_B + deltas_b[i - 1], 2)])
            for i in range(1, N + 1)]

@pytest.mark.parametrize('num,den,attendu', [
    (5, 2, 3), (-5, 2, -3), (3, 2, 2), (-3, 2, -2), (7, 3, 2), (-7, 3, -2), (1, 2, 1), (-1, 2, -1),
    (1, 3, 0), (-1, 3, 0), (0, 5, 0), (24, 10, 2), (25, 10, 3), (-25, 10, -3),
], ids=['p2_5', 'm2_5', 'p1_5', 'm1_5', 'p7_3', 'm7_3', 'p0_5', 'm0_5', 'p1_3', 'm1_3', 'zero', 'p2_4', 'p2_5b', 'm2_5b'])
def test_arrondi_signe_demi_superieur_en_valeur_absolue(num, den, attendu):
    assert arrondi(Fraction(num, den)) == attendu == arr_ref(Fraction(num, den))

def test_arrondi_signe_moins_2_5_donne_moins_3_et_plus_2_5_donne_3():
    assert arrondi(Fraction(-5, 2)) == -3
    assert arrondi(Fraction(5, 2)) == 3

    naive = (-5 + 2 // 2) // 2
    assert naive == -2 != arrondi(Fraction(-5, 2))

def test_semis_separe_les_deux_methodes_sur_au_moins_deux_rangs():
    assert CUMUL_A != RESTE_A
    assert sum(1 for a, b in zip(CUMUL_A, RESTE_A) if a != b) >= 2
    qa = arr_ref(Fraction(B_A * T_A, TOT_A))
    assert sum(CUMUL_A) == qa == sum(RESTE_A)

    inversee = [arr_ref(Fraction(B_A * T_A * (i - 1), TOT_A * N)) - arr_ref(Fraction(B_A * T_A * i, TOT_A * N))
                for i in range(1, N + 1)]
    assert inversee != CUMUL_A

def test_moteur_rend_les_memes_valeurs_que_la_reference_fraction():
    assert quote_part_annuelle(B_A, T_A, TOT_A) == sum(CUMUL_A)
    att = provisions_attendues(B_A, T_A, TOT_A, N)
    assert att['cumulative'] == CUMUL_A and att['reste_dernier'] == RESTE_A
    for i in range(1, N + 1):
        assert provision_attendue(B_A, T_A, TOT_A, N, i, 'cumulative') == CUMUL_A[i - 1]
        assert provision_attendue(B_A, T_A, TOT_A, N, i, 'reste_dernier') == RESTE_A[i - 1]
    with pytest.raises(ValueError):
        provision_attendue(B_A, T_A, TOT_A, N, 1, 'inconnue')

@pytest.mark.parametrize('rang,valeur,methodes', [
    (2, 4229, ['cumulative']), (2, 4228, ['reste_dernier']),
    (4, 4229, ['cumulative']), (4, 4230, ['reste_dernier']),
    (1, 4228, ['cumulative', 'reste_dernier']), (3, 4228, ['cumulative', 'reste_dernier']),
], ids=['r2_cumul', 'r2_reste', 'r4_cumul', 'r4_reste', 'r1_les_deux', 'r3_les_deux'])
def test_appel_conforme_a_chacune_des_deux_methodes(rang, valeur, methodes):
    exo = exercice(bud=budget(k1=B_A))
    a = appel(rang, rang, EXIGIBILITES[rang], [ligne('budget', valeur, 1)])
    r = ctrl(a, [exo], {1: cle(1)}, {1: T_A})
    assert r['statut'] == CONFORME
    assert r['methodes_conformes'] == methodes
    assert r['methode'] == methodes[0]
    assert r['ecart_centimes'] == 0 and r['attendu_centimes'] == valeur

@pytest.mark.parametrize('dA,dB,statut,ecart_abs', [
    (0, 0, CONFORME, 0), (1, 0, ARRONDI, 1), (1, 1, ARRONDI, 2), (2, 0, ARRONDI, 2), (2, 1, ECART, 3), (1, 2, ECART, 3),
], ids=['exact', 'un', 'deux_egal_nb_lignes', 'deux_sur_une_ligne', 'nb_lignes_plus_un_a', 'nb_lignes_plus_un_b'])
def test_seuil_tolerance_par_ligne(dA, dB, statut, ecart_abs):
    """Documentation retirée de la version publique."""
    exo, cles, tant = contexte_deux_cles()
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', CUMUL_A[0] + dA, 1), ligne('budget', LIGNE_B + dB, 2)])
    r = ctrl(a, [exo], cles, tant)
    assert r['nb_lignes_recalculees'] == 2
    assert r['statut'] == statut
    assert abs(r['ecart_centimes']) == ecart_abs

def test_decalage_d_un_centime_avec_total_annuel_juste_donne_arrondi():
    """Documentation retirée de la version publique."""
    exo, cles, tant = contexte_deux_cles()
    appels = appels_deux_cles([1, 0, -1, 0])
    assert sum(CUMUL_A[i] + [1, 0, -1, 0][i] for i in range(4)) == sum(CUMUL_A)
    res = [ctrl(a, [exo], cles, tant, appels) for a in appels]
    assert [r['statut'] for r in res] == [ARRONDI, CONFORME, ARRONDI, CONFORME]
    assert res[0]['ecart_centimes'] == 1 and res[2]['ecart_centimes'] == -1

def test_tolerance_annuelle_n_et_n_plus_1():
    """Documentation retirée de la version publique."""
    exo, cles, tant = contexte_deux_cles()

    appels_n = appels_deux_cles([1, 1, 1, 1])
    assert sum(l['montant_centimes'] for a in appels_n for l in a['lignes'] if l['id_cle'] == 1) - sum(CUMUL_A) == N
    res_n = [ctrl(a, [exo], cles, tant, appels_n) for a in appels_n]
    assert [r['statut'] for r in res_n] == [ARRONDI, ARRONDI, ARRONDI, CONFORME]
    assert res_n[3]['methode'] == 'reste_dernier'

    appels_n1 = appels_deux_cles([2, 1, 1, 1])
    assert sum(l['montant_centimes'] for a in appels_n1 for l in a['lignes'] if l['id_cle'] == 1) - sum(CUMUL_A) == N + 1
    res_n1 = [ctrl(a, [exo], cles, tant, appels_n1) for a in appels_n1]
    assert [r['statut'] for r in res_n1] == [ECART, ECART, ECART, CONFORME]

    assert all(r['nb_lignes_recalculees'] >= abs(r['ecart_centimes']) for r in res_n1[:3])

def test_sans_tous_les_appels_saisis_on_juge_sur_l_appel_seul():
    exo, cles, tant = contexte_deux_cles()
    appels = appels_deux_cles([2, 1, 1, 1])[:3]
    r = ctrl(appels[0], [exo], cles, tant, appels)
    assert r['statut'] == ARRONDI

def _bm_tantieme_absent():
    exo = exercice(bud=budget(k1=B_A))
    return ctrl(appel(1, 1, EXIGIBILITES[1], [ligne('budget', 4228, 1)]), [exo], {1: cle(1)}, {})

def _bm_budget_non_saisi():
    exo = exercice(bud={})
    return ctrl(appel(1, 1, EXIGIBILITES[1], [ligne('budget', 4228, 1)]), [exo], {1: cle(1)}, {1: T_A})

def _bm_ft_null_avec_ligne_ft():
    exo = exercice(bud=budget(k1=B_A), ft=None)
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 4228, 1), ligne('fonds_travaux', 3000)])
    return ctrl(a, [exo], {1: cle(1)}, {1: T_A})

def _bm_non_vote_sans_autorisation():
    prec = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=B_A))
    exo = exercice(2, statut='non_vote', autorisation=0)
    return ctrl(appel(1, 1, EXIGIBILITES[1], [ligne('budget', 4228, 1)], id_exercice=2), [prec, exo], {1: cle(1)},
                {1: T_A})

def _bm_non_vote_autorise_sans_exercice_precedent():
    exo = exercice(2, statut='non_vote', autorisation=1)
    return ctrl(appel(1, 1, EXIGIBILITES[1], [ligne('budget', 4228, 1)], id_exercice=2), [exo], {1: cle(1)}, {1: T_A})

@pytest.mark.parametrize('cas', [_bm_tantieme_absent, _bm_budget_non_saisi, _bm_ft_null_avec_ligne_ft,
                                 _bm_non_vote_sans_autorisation, _bm_non_vote_autorise_sans_exercice_precedent],
                         ids=['tantieme_absent', 'budget_non_saisi', 'ft_null_avec_ligne', 'non_vote_sans_autorisation',
                              'non_vote_sans_exercice_precedent'])
def test_base_manquante_n_est_jamais_conforme(cas):
    r = cas()
    assert r['statut'] == BASE_MANQUANTE != CONFORME
    assert r['raisons_base_manquante']
    assert r['ecart_centimes'] is None and r['attendu_total_centimes'] is None

def test_appel_sans_aucune_ligne_est_base_manquante():
    exo = exercice(bud=budget(k1=B_A))
    r = ctrl(appel(1, 1, EXIGIBILITES[1], [], total=4228), [exo], {1: cle(1)}, {1: T_A})
    assert r['statut'] == BASE_MANQUANTE

def test_non_vote_sans_autorisation_donne_l_alerte_budget_non_vote():
    r = _bm_non_vote_sans_autorisation()
    assert 'appel_sans_budget_vote' in {a['code'] for a in r['alertes']}

T_43, TOT_43 = 100, 1000
BUDGET_PREC, BUDGET_COURANT = 800_000, 1_000_000

def _ctx_art43(autorisation=1):
    prec = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=BUDGET_PREC))
    exo = exercice(2, statut='non_vote', autorisation=autorisation, bud=budget(k1=BUDGET_COURANT))
    return [prec, exo], {1: cle(1, TOT_43)}, {1: T_43}

def test_art43_semis_budget_precedent_different_du_budget_courant():
    quart_prec = cumul_ref(BUDGET_PREC, T_43, TOT_43, 4, 1)
    quart_courant = cumul_ref(BUDGET_COURANT, T_43, TOT_43, 4, 1)
    assert quart_prec == 20_000 and quart_courant == 25_000 and quart_prec != quart_courant

@pytest.mark.parametrize('rang,recu,statut,attendu', [
    (1, 20_000, CONFORME, 20_000), (2, 20_000, CONFORME, 20_000),
    (1, 25_000, ECART, 20_000), (2, 25_000, ECART, 20_000),
], ids=['r1_precedent', 'r2_precedent', 'r1_courant', 'r2_courant'])
def test_art43_rangs_1_et_2_sur_le_budget_precedent(rang, recu, statut, attendu):
    exos, cles, tant = _ctx_art43()
    a = appel(rang, rang, EXIGIBILITES[rang], [ligne('budget', recu, 1)], id_exercice=2)
    r = ctrl(a, exos, cles, tant)
    assert r['statut'] == statut and r['attendu_centimes'] == attendu

@pytest.mark.parametrize('autorisation', [1, 0], ids=['avec_autorisation', 'sans_autorisation'])
def test_art43_rang_3_est_un_ecart_sans_base_votee_retrouvee(autorisation):
    """Documentation retirée de la version publique."""
    exos, cles, tant = _ctx_art43(autorisation)
    a = appel(3, 3, EXIGIBILITES[3], [ligne('budget', 20_000, 1)], id_exercice=2)
    r = ctrl(a, exos, cles, tant)
    assert r['statut'] == ECART and r['libelle'] == 'sans base votée retrouvée'
    assert 'appel_sans_budget_vote' in {x['code'] for x in r['alertes']}
    assert not re.search(r'illégal', ' '.join(x['message'] for x in r['alertes']), re.I)

M_TR, T_TR, TOT_TR = 1_000_003, 100, 1000

def _travaux(fractions=((1, 3), (1, 3), (1, 3))):
    ech = [{'rang': i + 1, 'date_exigibilite': f'2025-0{i + 1}-01', 'fraction_num': n, 'fraction_den': d}
           for i, (n, d) in enumerate(fractions)]
    return {7: {'id_travaux': 7, 'objet': 'Ravalement', 'montant_vote_centimes': M_TR, 'id_cle': 1, 'echeances': ech}}

def test_travaux_tiers_sur_montant_non_divisible_somme_exacte():
    qa = arr_ref(Fraction(M_TR * T_TR, TOT_TR))
    naive = 3 * arr_ref(Fraction(M_TR * T_TR, 3 * TOT_TR))
    assert qa == 100_000 and naive == 99_999 != qa
    parts, somme = echeances_travaux(M_TR, T_TR, TOT_TR, _travaux()[7]['echeances'])
    assert parts == {1: 33_333, 2: 33_334, 3: 33_333}
    assert sum(parts.values()) == qa and somme == 1
    attendu = {j: arr_ref(Fraction(M_TR * T_TR * j, 3 * TOT_TR)) - arr_ref(Fraction(M_TR * T_TR * (j - 1), 3 * TOT_TR))
               for j in (1, 2, 3)}
    assert parts == attendu

@pytest.mark.parametrize('recu,statut,nature', [(33_334, CONFORME, None), (33_335, ARRONDI, 'definitif'),
                                                (33_400, ECART, 'definitif')], ids=['exact', 'un_centime', 'ecart'])
def test_appel_de_travaux_echeance_2(recu, statut, nature):
    exo = exercice(bud={})
    a = appel(1, None, '2025-02-01', [ligne('travaux', recu, None, 'Ravalement', 7, 2)], id_exercice=1)
    r = ctrl(a, [exo], {1: cle(1, TOT_TR)}, {1: T_TR}, travaux=_travaux())
    assert r['statut'] == statut and r['nature_ecart'] == nature

def test_appel_de_travaux_sans_vote_est_a_verifier_avec_alerte():
    exo = exercice(bud={})
    a = appel(1, None, '2025-02-01', [ligne('travaux', 50_000, None, 'Toiture')], id_exercice=1)
    r = ctrl(a, [exo], {1: cle(1, TOT_TR)}, {1: T_TR}, travaux=_travaux())
    codes = {x['code'] for x in r['alertes']}
    assert r['statut'] == A_VERIFIER and 'appel_travaux_sans_vote' in codes and 'avis_sans_objet' not in codes

def test_avis_de_travaux_sans_libelle_alerte_art_35_2():
    exo = exercice(bud={})
    a = appel(1, None, '2025-02-01', [ligne('travaux', 33_334, None, '', 7, 2)], id_exercice=1)
    r = ctrl(a, [exo], {1: cle(1, TOT_TR)}, {1: T_TR}, travaux=_travaux())
    assert 'avis_sans_objet' in {x['code'] for x in r['alertes']}

def test_echeancier_incomplet_alerte():
    dossier = _dossier_minimal(travaux=_travaux(fractions=((1, 3), (1, 3))))
    res = controler_lot(dossier)
    assert 'echeancier_incomplet' in {a['code'] for a in res['alertes']}
    complet = controler_lot(_dossier_minimal(travaux=_travaux()))
    assert 'echeancier_incomplet' not in {a['code'] for a in complet['alertes']}

FT_ANNUEL = 120_000

def _ctx_ft(cle_ft=None, speciale=False):
    cles = {1: cle(1, TOT_43), 2: cle(2, TOT_43, 'speciale' if speciale else 'generale')}
    if not speciale and cle_ft is None:
        cles = {1: cle(1, TOT_43)}
    exo = exercice(bud=budget(k1=1_000_000), ft=FT_ANNUEL, cle_ft=cle_ft)
    return exo, cles, {1: T_43, 2: T_43}

def test_fonds_de_travaux_sur_cle_generale_par_defaut():
    exo, cles, tant = _ctx_ft()
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_000, 1), ligne('fonds_travaux', 3_000)])
    r = ctrl(a, [exo], cles, tant)
    assert r['statut'] == CONFORME

def test_fonds_de_travaux_ecart_est_definitif_jamais_provisionnel():
    exo, cles, tant = _ctx_ft()
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_000, 1), ligne('fonds_travaux', 3_100)])
    r = ctrl(a, [exo], cles, tant)
    assert r['statut'] == ECART and r['nature_ecart'] == 'definitif'
    assert r['ecart_definitif_centimes'] == 100 and r['ecart_provisionnel_centimes'] == 0

def test_fonds_de_travaux_sur_cle_speciale_est_a_verifier_jamais_ecart():
    exo, cles, tant = _ctx_ft(cle_ft=2, speciale=True)
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_000, 1), ligne('fonds_travaux', 9_999)])
    r = ctrl(a, [exo], cles, tant)
    assert r['statut'] == A_VERIFIER != ECART
    ft = [l for l in r['lignes'] if l['kind'] == 'fonds_travaux'][0]
    assert ft['mention'] == 'parties communes spéciales : à faire confirmer par un professionnel'

def test_fonds_de_travaux_sans_cle_generale_unique_est_base_manquante():
    cles = {1: cle(1, TOT_43), 2: cle(2, TOT_43)}
    exo = exercice(bud=budget(k1=1_000_000), ft=FT_ANNUEL)
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_000, 1), ligne('fonds_travaux', 3_000)])
    r = ctrl(a, [exo], cles, {1: T_43, 2: T_43})
    assert r['statut'] == BASE_MANQUANTE

def test_fonds_de_travaux_vote_nul_n_est_pas_un_non_saisi():
    """Documentation retirée de la version publique."""
    exo = exercice(bud=budget(k1=1_000_000), ft=0)
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_000, 1), ligne('fonds_travaux', 500)])
    r = ctrl(a, [exo], {1: cle(1, TOT_43)}, {1: T_43})
    assert r['statut'] == ECART and r['ecart_definitif_centimes'] == 500

B_R, C_R, P_R = 1_000_001, 1_200_005, 50_005
PROV_RECUE = 25_100

def _ctx_regul(recu_regul, comptes=1, charges=C_R, avec_suivant=True, ligne_regul=True):
    exo = exercice(1, bud=budget(k1=(B_R, charges, P_R)), comptes=comptes)
    suivant = exercice(2, '2026-01-01', '2026-12-31', nb=2, bud=budget(k1=B_R))
    appels = [appel(i, i, EXIGIBILITES[i], [ligne('budget', PROV_RECUE, 1)]) for i in range(1, 5)]
    lignes = [ligne('regularisation', recu_regul)] if ligne_regul else [ligne('budget', 100_000, 1)]
    if avec_suivant:
        appels.append(appel(9, 1, '2026-01-01', lignes, id_exercice=2))
    return exo, [exo, suivant] if avec_suivant else [exo], {1: cle(1, TOT_43)}, {1: T_43}, appels

def test_regularisation_semis_separe_les_quatre_formules():
    qa = arr_ref(Fraction(B_R * T_43, TOT_43))
    recues = 4 * PROV_RECUE
    f_juste = arr_ref(Fraction((C_R - P_R) * T_43, TOT_43)) - recues
    f_recalculees = arr_ref(Fraction((C_R - P_R) * T_43, TOT_43)) - qa
    f_sans_produits = arr_ref(Fraction(C_R * T_43, TOT_43)) - recues
    f_aucune = arr_ref(Fraction(C_R * T_43, TOT_43)) - qa
    assert len({f_juste, f_recalculees, f_sans_produits, f_aucune}) == 4
    assert recues != qa and P_R != 0
    exo, exos, cles, tant, appels = _ctx_regul(f_juste)
    r = controler_regularisation(exo, exos, cles, tant, LOT, appels)
    assert r['attendu_centimes'] == f_juste == 14_600
    assert r['par_cle'][0]['provisions_recues_centimes'] == recues
    assert r['statut'] == CONFORME

@pytest.mark.parametrize('recu,statut,ecart', [(14_600, CONFORME, 0), (15_000, ECART, 400), (14_599, ARRONDI, -1),
                                               (14_000, ECART, -600)], ids=['exact', 'plus_400', 'moins_1', 'moins_600'])
def test_regularisation_statut(recu, statut, ecart):
    exo, exos, cles, tant, appels = _ctx_regul(recu)
    r = controler_regularisation(exo, exos, cles, tant, LOT, appels)
    assert r['statut'] == statut and r['ecart_centimes'] == ecart
    assert r['nature_ecart'] == 'definitif'
    codes = {a['code'] for a in r['alertes']}
    assert ('ecart_regularisation' in codes) == (statut == ECART)

@pytest.mark.parametrize('charges,produits,attendu', [(0, 25, -3), (25, 0, 3)], ids=['negative', 'positive'])
def test_regularisation_arrondi_signe_sur_un_demi_centime(charges, produits, attendu):
    """Documentation retirée de la version publique."""
    exo = exercice(1, bud=budget(k1=(0, charges, produits)), comptes=1, nb=1)
    suivant = exercice(2, '2026-01-01', '2026-12-31', nb=1)

    appels = [appel(1, 1, '2026-01-01', [ligne('regularisation', attendu)], id_exercice=2),
              appel(2, 1, '2025-01-01', [ligne('budget', 0, 1)], id_exercice=1)]
    r = controler_regularisation(exo, [exo, suivant], {1: cle(1, 10)}, {1: 1}, LOT, appels)
    assert r['attendu_centimes'] == attendu and r['statut'] == CONFORME

@pytest.mark.parametrize('kw', [
    dict(recu_regul=0, comptes=0), dict(recu_regul=0, comptes=None), dict(recu_regul=0, charges=None),
    dict(recu_regul=0, avec_suivant=False), dict(recu_regul=0, ligne_regul=False),
], ids=['comptes_non_approuves', 'comptes_inconnus', 'charges_reelles_absentes', 'exercice_suivant_absent',
        'suivant_incomplet_sans_ligne'])
def test_regularisation_base_manquante(kw):
    exo, exos, cles, tant, appels = _ctx_regul(**kw)
    r = controler_regularisation(exo, exos, cles, tant, LOT, appels)
    assert r['statut'] == BASE_MANQUANTE and r['raison']

def _un_appel_conforme_rang_1(lot):
    exo = exercice(bud=budget(k1=B_A))
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', CUMUL_A[0], 1)])
    return ctrl(a, [exo], {1: cle(1)}, {1: T_A}, lot=lot)

@pytest.mark.parametrize('debut,fin,periode,statut', [
    (None, None, 'pleine', CONFORME),
    ('2025-01-01', '2025-12-31', 'pleine', CONFORME),
    (None, '2025-06-30', 'mutation', A_VERIFIER),
    ('2025-03-15', None, 'mutation', A_VERIFIER),
    ('2025-12-31', None, 'mutation', A_VERIFIER),
    ('2026-01-01', None, 'hors', ECART),
    (None, '2024-12-31', 'hors', ECART),
], ids=['aucune_borne', 'bornes_incluses', 'vente_en_juin', 'achat_en_mars', 'achat_le_31_decembre', 'achat_apres',
        'vente_avant'])
def test_mutation_et_periode_de_propriete(debut, fin, periode, statut):
    lot = dict(LOT, date_debut_propriete=debut, date_fin_propriete=fin)
    r = _un_appel_conforme_rang_1(lot)
    assert r['periode_propriete'] == periode and r['statut'] == statut
    assert ('imputation_mutation' in {a['code'] for a in r['alertes']}) == (periode == 'mutation')
    if periode == 'hors':
        assert r['attendu_centimes'] == 0

def test_mutation_passe_aussi_la_regularisation_en_a_verifier():
    exo, exos, cles, tant, appels = _ctx_regul(14_600)
    lot = dict(LOT, date_fin_propriete='2025-06-30')
    r = controler_regularisation(exo, exos, cles, tant, lot, appels)
    assert r['statut'] == A_VERIFIER and 'imputation_mutation' in {a['code'] for a in r['alertes']}

def test_consommation_individualisee_reprise_telle_quelle_a_verifier_avec_piece_attendue():
    exo = exercice(bud=budget(k1=B_A))
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', CUMUL_A[0], 1), ligne('consommation', 7_777, None, 'Eau')])
    r = ctrl(a, [exo], {1: cle(1)}, {1: T_A})
    assert r['statut'] == A_VERIFIER
    assert r['nb_lignes_recalculees'] == 1
    conso = [l for l in r['lignes'] if l['kind'] == 'reprise'][0]
    assert conso['recu_centimes'] == conso['attendu_centimes'] == 7_777 and conso['statut'] == A_VERIFIER
    assert 'ligne_non_recalculable' in {x['code'] for x in r['alertes']}
    assert r['attendu_total_centimes'] == CUMUL_A[0] + 7_777
    dossier = _dossier_minimal(appels=[a], exercices=[exo])
    manques = {(p['objet'], p['role']) for p in pieces_manquantes(dossier)}
    assert ('appel', 'releve_compteur') in manques

@pytest.mark.parametrize('nature', ['frais', 'avance', 'autre'])
def test_lignes_non_recalculables_reprises_et_listees(nature):
    exo = exercice(bud=budget(k1=B_A))
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', CUMUL_A[0], 1), ligne(nature, 1_234, None, 'Divers')])
    r = ctrl(a, [exo], {1: cle(1)}, {1: T_A})
    assert r['statut'] == A_VERIFIER
    alerte = [x for x in r['alertes'] if x['code'] == 'ligne_non_recalculable']
    assert len(alerte) == 1 and alerte[0]['nature_ligne'] == nature

def test_total_imprime_incoherent():
    exo = exercice(bud=budget(k1=B_A))
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', CUMUL_A[0], 1)], total=CUMUL_A[0] + 100)
    r = ctrl(a, [exo], {1: cle(1)}, {1: T_A})
    assert 'total_imprime_incoherent' in {x['code'] for x in r['alertes']}
    assert r['statut'] == CONFORME
    assert r['total_lignes_centimes'] == CUMUL_A[0] and r['total_annonce_centimes'] == CUMUL_A[0] + 100

def test_ecart_provisionnel_n_entre_pas_dans_le_montant_a_faire_justifier():
    exo = exercice(bud=budget(k1=1_000_000), ft=FT_ANNUEL)
    cles, tant = {1: cle(1, TOT_43)}, {1: T_43}
    base = [ligne('budget', 25_000, 1), ligne('fonds_travaux', 3_000)]
    d = _dossier_minimal(exercices=[exo], cles=cles, tantiemes=tant,
                         appels=[appel(1, 1, EXIGIBILITES[1], [ligne('budget', 25_500, 1), base[1]])])
    s = controler_lot(d)['synthese']
    assert s['nb_ecarts'] == 1 and s['ecart_provisionnel_centimes'] == 500
    assert s['ecart_definitif_centimes'] == 0 and s['a_justifier_centimes'] == 0
    d2 = _dossier_minimal(exercices=[exo], cles=cles, tantiemes=tant,
                          appels=[appel(1, 1, EXIGIBILITES[1], [base[0], ligne('fonds_travaux', 3_100)])])
    s2 = controler_lot(d2)['synthese']
    assert s2['ecart_definitif_centimes'] == 100 and s2['a_justifier_centimes'] == 100

def test_ecart_provisionnel_porte_la_mention_rattrape_a_la_regularisation():
    exo = exercice(bud=budget(k1=1_000_000))
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 26_000, 1)])
    r = ctrl(a, [exo], {1: cle(1, TOT_43)}, {1: T_43})
    msg = [x for x in r['alertes'] if x['code'] == 'ecart_appel'][0]
    assert r['nature_ecart'] == 'provisionnel' and 'rattrapé à la régularisation' in msg['message']

def _dossier_minimal(**kw):
    d = {'lot': LOT, 'copro': {'id_copro': 1, 'nom': 'Copro test'}, 'cles': {1: cle(1)}, 'tantiemes': {1: T_A},
         'exercices': [exercice(bud=budget(k1=B_A))], 'travaux': {}, 'appels': [], 'paiements': [], 'releves': [],
         'pieces': {}}
    d.update(kw)
    return d

def _dossier_compte(paiements, releves):
    """Documentation retirée de la version publique."""
    exo = exercice(bud=budget(k1=400_000))
    appels = [appel(1, 1, '2025-01-01', [ligne('budget', 10_000, 1)]),
              appel(2, 2, '2025-04-01', [ligne('budget', 10_500, 1)]),
              appel(3, 3, '2025-07-01', [ligne('budget', 10_000, 1)])]
    return _dossier_minimal(exercices=[exo], cles={1: cle(1, TOT_43)}, tantiemes={1: T_43}, appels=appels,
                            paiements=paiements, releves=releves)

P1 = {'id_paiement': 1, 'date_paiement': '2025-01-10', 'montant_centimes': 10_000}
P2 = {'id_paiement': 2, 'date_paiement': '2025-04-10', 'montant_centimes': 10_000}
P3 = {'id_paiement': 3, 'date_paiement': '2025-07-10', 'montant_centimes': 10_000}

def test_compte_deux_soldes_divergent_appel_faux_et_paiement_manquant():
    res = controler_lot(_dossier_compte([P1, P3], []))
    c = res['compte']
    assert [a['statut'] for a in res['appels']] == [CONFORME, ECART, CONFORME]
    assert c['solde_recu_centimes'] == 30_500 - 20_000 == 10_500
    assert c['solde_recalcule_centimes'] == 30_000 - 20_000 == 10_000
    assert c['effet_erreurs_centimes'] == 500
    assert c['solde_recu_centimes'] != c['solde_recalcule_centimes']

def test_compte_releve_du_syndic_qui_a_vu_le_paiement_manquant_donne_solde_divergent():
    """Documentation retirée de la version publique."""
    res = controler_lot(_dossier_compte([P1, P3], [{'id_releve': 1, 'date_arrete': '2025-08-01',
                                                    'solde_annonce_centimes': 500}]))
    div = [a for a in res['alertes'] if a['code'] == 'solde_divergent']
    assert len(div) == 1 and div[0]['ecart_centimes'] == -10_000

@pytest.mark.parametrize('annonce,alerte', [(500, False), (501, True), (499, True)], ids=['conforme', 'decale_plus_1', 'decale_moins_1'])
def test_compte_releve_conforme_pas_d_alerte_releve_decale_d_un_centime_alerte(annonce, alerte):
    res = controler_lot(_dossier_compte([P1, P2, P3], [{'id_releve': 1, 'date_arrete': '2025-08-01',
                                                        'solde_annonce_centimes': annonce}]))
    assert res['compte']['solde_recu_centimes'] == 500
    div = [a for a in res['alertes'] if a['code'] == 'solde_divergent']
    assert bool(div) == alerte
    if alerte:
        assert abs(div[0]['ecart_centimes']) == 1

def test_compte_solde_recalcule_inexistant_si_un_appel_est_base_manquante():
    d = _dossier_compte([P1, P2, P3], [])
    d['tantiemes'] = {}
    c = controler_lot(d)['compte']
    assert c['incomplet'] and c['solde_recalcule_centimes'] is None and c['effet_erreurs_centimes'] is None
    assert c['solde_recu_centimes'] == 30_500 - 30_000

def test_compte_premier_releve_anterieur_a_tout_appel_sert_de_report_non_verifie():
    d = _dossier_compte([P1, P2, P3], [{'id_releve': 1, 'date_arrete': '2024-12-31', 'solde_annonce_centimes': 7_000}])
    c = controler_lot(d)['compte']
    assert c['report_initial'] == {'id_releve': 1, 'solde_centimes': 7_000, 'verifie': False}
    assert c['releves'][0]['est_report_initial'] and not c['releves'][0]['verifie']
    assert c['solde_recu_centimes'] == 7_000 + 30_500 - 30_000
    assert c['solde_recalcule_centimes'] == 7_000 + 30_000 - 30_000
    assert not [a for a in c['alertes'] if a['code'] == 'solde_divergent']

def test_compte_un_appel_exigible_le_jour_du_releve_est_compte():
    res = compte_coproprietaire(
        [{'id_appel': 1, 'date_exigibilite': '2025-05-01', 'total_annonce_centimes': 100, 'attendu_total_centimes': 100,
          'statut': CONFORME}], [], [{'id_releve': 1, 'date_arrete': '2025-05-01', 'solde_annonce_centimes': 100}])

    assert res['report_initial'] is None and res['solde_recu_centimes'] == 100 and not res['alertes']

@pytest.mark.parametrize('ag,alerte', [('2025-06-30', False), ('2025-07-01', True), ('2024-11-15', False)],
                         ids=['limite_incluse', 'lendemain_limite', 'avant_exercice'])
def test_ag_budget_tardive_fin_exercice_precedent_plus_six_mois(ag, alerte):
    prec = exercice(1, '2024-01-01', '2024-12-31')
    exo = exercice(2, ag=ag)
    al = cc.alertes_exercice(exo, [prec, exo])
    assert ('ag_budget_tardive' in {a['code'] for a in al}) == alerte

@pytest.mark.parametrize('date_ref,alerte', [('2025-06-30', False), ('2025-07-01', True), ('2025-03-01', False),
                                             ('2024-12-31', False)],
                         ids=['six_mois_pile', 'plus_de_six_mois', 'clos_depuis_deux_mois', 'pas_encore_clos'])
def test_comptes_non_approuves_exercice_clos_depuis_plus_de_six_mois_constat_de_date(date_ref, alerte):
    """Documentation retirée de la version publique."""
    clos = exercice(1, '2024-01-01', '2024-12-31', comptes=None)
    al = [x for x in cc.alertes_exercice(clos, [clos], date_ref=date_ref) if x['code'] == 'comptes_non_approuves']
    assert bool(al) == alerte
    if alerte:
        assert 'non approuvés à ce jour' in al[0]['message'] and 'clos le 2024-12-31' in al[0]['message']
        assert not re.search(r'manquement|faute|irrégulier', al[0]['message'], re.I)
    approuve = exercice(1, '2024-01-01', '2024-12-31', comptes=1)
    assert not [x for x in cc.alertes_exercice(approuve, [approuve], date_ref='2026-01-01')
                if x['code'] == 'comptes_non_approuves']
    refuses = exercice(1, '2024-01-01', '2024-12-31', comptes=0)
    assert [x for x in cc.alertes_exercice(refuses, [refuses], date_ref='2026-01-01')
            if x['code'] == 'comptes_non_approuves']

def test_pieces_manquantes_listees_avec_leur_fondement():
    exo = exercice(bud=budget(k1=B_A), comptes=1)
    a = appel(1, 1, EXIGIBILITES[1], [ligne('budget', 4228, 1)], id_document=None)
    d = _dossier_minimal(exercices=[exo], appels=[a], releves=[{'id_releve': 5, 'date_arrete': '2025-02-01',
                                                                'solde_annonce_centimes': 0, 'id_document': None}])
    manques = pieces_manquantes(d)
    cles_m = {(p['objet'], p['role']) for p in manques}
    assert cles_m == {('copro', 'reglement'), ('exercice', 'pv_budget'), ('exercice', 'comptes'),
                      ('exercice', 'etat_individuel'), ('appel', 'avis'), ('releve', 'releve')}
    assert all(p['fondement'] for p in manques)

    d['pieces'] = {('copro', 1, 'reglement'): {'DOC-1'}, ('exercice', 1, 'pv_budget'): {'DOC-2'},
                   ('exercice', 1, 'comptes'): {'DOC-3'}, ('exercice', 1, 'etat_individuel'): {'DOC-4'}}
    d['appels'][0]['id_document'] = 'DOC-5'
    d['releves'][0]['id_document'] = 'DOC-6'
    d['documents_existants'] = {'DOC-1', 'DOC-2', 'DOC-3', 'DOC-4', 'DOC-5', 'DOC-6'}
    assert pieces_manquantes(d) == []
    d['documents_existants'] = {'DOC-1'}
    assert {(p['objet'], p['role']) for p in pieces_manquantes(d)} == {
        ('exercice', 'pv_budget'), ('exercice', 'comptes'), ('exercice', 'etat_individuel'), ('appel', 'avis'),
        ('releve', 'releve')}

def test_pv_du_budget_attendu_si_vote_ou_autorisation_pas_si_non_vote_sans_autorisation():
    vote = _dossier_minimal(exercices=[exercice(statut='vote')])
    nv = _dossier_minimal(exercices=[exercice(statut='non_vote', autorisation=0)])
    nv_aut = _dossier_minimal(exercices=[exercice(statut='non_vote', autorisation=1)])
    roles = lambda d: {(p['objet'], p['role']) for p in pieces_manquantes(d)}
    assert ('exercice', 'pv_budget') in roles(vote) and ('exercice', 'pv_budget') in roles(nv_aut)
    assert ('exercice', 'pv_budget') not in roles(nv)

MOTS_INTERDITS = re.compile(r"\b(erreur du syndic|indu|indus|illégal|illégale|illégaux|mise en demeure)\b", re.I)

def test_vocabulaire_aucun_libelle_ne_dit_erreur_indu_illegal_mise_en_demeure():
    exos, cles, tant = _ctx_art43(1)
    messages = []

    for r in (_bm_non_vote_sans_autorisation(), _un_appel_conforme_rang_1(dict(LOT, date_fin_propriete='2025-06-30'))):
        messages += [a['message'] for a in r['alertes']]
    r3 = ctrl(appel(3, 3, EXIGIBILITES[3], [ligne('budget', 20_000, 1), ligne('frais', 50, None, 'Relance'),
                                           ligne('travaux', 10, None, '')], total=1), exos, cles, tant)
    messages += [a['message'] for a in r3['alertes']]
    res = controler_lot(_dossier_compte([P1], [{'id_releve': 1, 'date_arrete': '2025-08-01', 'solde_annonce_centimes': 1}]))
    messages += [a['message'] for a in res['alertes']]
    exo, exos2, cles2, tant2, appels2 = _ctx_regul(15_000)
    messages += [a['message'] for a in controler_regularisation(exo, exos2, cles2, tant2, LOT, appels2)['alertes']]
    messages += [a['message'] for a in cc.alertes_exercice(exercice(1, '2024-01-01', '2024-12-31', ag='2025-09-01'),
                                                           [exercice(1, '2024-01-01', '2024-12-31', ag='2025-09-01')],
                                                           date_ref='2026-01-01')]
    codes = {a['code'] for a in res['alertes']}
    messages += [cc.LIBELLE_SANS_BASE_VOTEE, cc.MENTION_FT_SPECIALE, cc.MENTION_PROVISIONNEL]
    messages += [f"{p[0]} {p[1]}" for p in cc.FONDEMENTS_PIECES.values()]
    assert len(messages) > 8 and 'solde_divergent' in codes
    assert not [m for m in messages if MOTS_INTERDITS.search(m)]

MVTS = [
    {'id_ligne': 'L1', 'date_operation': '2025-02-03', 'libelle': 'PRLV SYNDICEX SYNDIC', 'montant': -50_000, 'sens': 'credit'},
    {'id_ligne': 'L2', 'date_operation': '2025-02-04', 'libelle': 'VIR LOCATAIRE', 'montant': 70_000, 'sens': 'debit'},
    {'id_ligne': 'L3', 'date_operation': '2025-02-05', 'libelle': 'CB PLOMBIER', 'montant': -12_000, 'sens': 'debit'},
    {'id_ligne': 'L4', 'date_operation': '2025-02-06', 'libelle': 'ZERO', 'montant': 0, 'sens': 'credit'},
    {'id_ligne': 'L5', 'date_operation': '2025-02-07', 'libelle': 'PRLV SYNDICEX SYNDIC', 'montant': -30_000, 'sens': 'debit'},
]

def test_proposer_paiements_debits_seulement_signe_lu_sur_le_montant():
    props = proposer_paiements_depuis(MVTS, [], 'Syndicex')
    ids = [p['id_ligne'] for p in props]
    assert sorted(ids) == ['L1', 'L3', 'L5']
    assert all(p['montant_centimes'] > 0 for p in props)
    assert {p['id_ligne'] for p in props if p['correspond_syndic']} == {'L1', 'L5'}
    assert ids[:2] == ['L1', 'L5']

    assert MVTS[0]['sens'] == 'credit' and MVTS[0]['montant'] < 0

def test_proposer_paiements_exclut_les_mouvements_deja_utilises():
    props = proposer_paiements_depuis(MVTS, ['L1'], None)
    assert sorted(p['id_ligne'] for p in props) == ['L3', 'L5']
    assert not any(p['correspond_syndic'] for p in props)

AG_TARDIVE = '2025-05-01'
B_VOTE_TARD = 1_000_000

def _ctx_vote_tardif(autorisation=1, ag=AG_TARDIVE):
    prec = exercice(1, '2024-01-01', '2024-12-31', bud=budget(k1=BUDGET_PREC))
    exo = exercice(2, ag=ag, autorisation=autorisation, bud=budget(k1=B_VOTE_TARD))
    return [prec, exo], {1: cle(1, TOT_43)}, {1: T_43}

def _appels_vote_tardif(montants):
    return [appel(i, i, EXIGIBILITES[i], [ligne('budget', montants[i - 1], 1)], id_exercice=2) for i in range(1, 5)]

def test_vote_tardif_le_semis_separe_les_deux_lectures():
    quart_prec = cumul_ref(BUDGET_PREC, T_43, TOT_43, 4, 1)
    qa = arr_ref(Fraction(B_VOTE_TARD * T_43, TOT_43))
    reste = qa - 2 * quart_prec
    apres_vote = [cumul_ref(reste, 1, 1, 2, j) for j in (1, 2)]
    lecture_simple = [cumul_ref(B_VOTE_TARD, T_43, TOT_43, 4, i) for i in range(1, 5)]
    assert quart_prec == 20_000 and apres_vote == [30_000, 30_000] and lecture_simple == [25_000] * 4
    assert 2 * quart_prec + sum(apres_vote) == qa
    assert apres_vote[0] != lecture_simple[2] and quart_prec != lecture_simple[0]

@pytest.mark.parametrize('rang,recu,statut,attendu', [
    (1, 20_000, CONFORME, 20_000), (2, 20_000, CONFORME, 20_000),
    (3, 30_000, CONFORME, 30_000), (4, 30_000, CONFORME, 30_000),
    (1, 25_000, ECART, 20_000), (3, 25_000, ECART, 30_000),
], ids=['r1_art43', 'r2_art43', 'r3_reste', 'r4_reste', 'r1_lecture_simple', 'r3_lecture_simple'])
def test_vote_tardif_avant_et_apres_le_vote(rang, recu, statut, attendu):
    exos, cles, tant = _ctx_vote_tardif()
    appels = _appels_vote_tardif([20_000, 20_000, 30_000, 30_000])
    a = appels[rang - 1]
    a['lignes'][0]['montant_centimes'], a['total_annonce_centimes'] = recu, recu
    r = ctrl(a, exos, cles, tant, appels)
    assert r['statut'] == statut and r['attendu_centimes'] == attendu

def test_vote_tardif_l_appel_exigible_le_jour_du_vote_se_juge_sur_le_budget_vote():
    exos, cles, tant = _ctx_vote_tardif(ag='2025-04-01')
    appels = _appels_vote_tardif([20_000, 26_667, 26_667, 26_666])
    assert ctrl(appels[0], exos, cles, tant, appels)['statut'] == CONFORME

    r2 = ctrl(appels[1], exos, cles, tant, appels)
    assert r2['attendu_centimes'] == cumul_ref(80_000, 1, 1, 3, 1) == 26_667 and r2['statut'] == CONFORME

def test_vote_tardif_sans_autorisation_base_manquante_avant_le_vote_budget_voté_entier_après():
    """Documentation retirée de la version publique."""
    exos, cles, tant = _ctx_vote_tardif(0)
    appels = _appels_vote_tardif([20_000, 20_000, 30_000, 30_000])
    res = [ctrl(a, exos, cles, tant, appels) for a in appels]
    assert [r['statut'] for r in res[:2]] == [BASE_MANQUANTE] * 2
    assert 'autorisation art. 43 non saisie' in res[0]['raisons_base_manquante'][0]
    assert [(r['statut'], r['attendu_centimes']) for r in res[2:]] == [(ECART, 50_000), (ECART, 50_000)]
    ok = _appels_vote_tardif([20_000, 20_000, 50_000, 50_000])
    assert [ctrl(a, exos, cles, tant, ok)['statut'] for a in ok] == [BASE_MANQUANTE, BASE_MANQUANTE, CONFORME, CONFORME]

def test_vote_tardif_sans_exercice_precedent_base_manquante():
    exo = exercice(2, ag=AG_TARDIVE, autorisation=1, bud=budget(k1=B_VOTE_TARD))
    appels = _appels_vote_tardif([20_000, 20_000, 30_000, 30_000])
    assert ctrl(appels[0], [exo], {1: cle(1, TOT_43)}, {1: T_43}, appels)['statut'] == BASE_MANQUANTE

def test_vote_sans_appel_avant_le_vote_le_budget_vote_s_applique_partout():
    exos, cles, tant = _ctx_vote_tardif(ag='2024-12-15')
    appels = _appels_vote_tardif([25_000] * 4)
    assert [ctrl(a, exos, cles, tant, appels)['statut'] for a in appels] == [CONFORME] * 4

def test_vote_tardif_troisieme_provision_avant_le_vote_est_un_ecart_sans_base_votee_retrouvee():
    exos, cles, tant = _ctx_vote_tardif(ag='2025-09-01')
    appels = _appels_vote_tardif([20_000, 20_000, 20_000, 30_000])
    r3 = ctrl(appels[2], exos, cles, tant, appels)
    assert r3['statut'] == ECART and r3['libelle'] == 'sans base votée retrouvée'

def test_vote_tardif_somme_exacte_avec_arrondis_pour_les_deux_methodes():
    """Documentation retirée de la version publique."""
    bv, bp, t, tot = 1_234_567, 987_653, 137, 10_000
    qa = arr_ref(Fraction(bv * t, tot))
    for m in cc.METHODES:
        parts = [cc.provision_attendue(bp, t, tot, 4, i, m) for i in (1, 2)] + [
            cc.provision_apres_art43(bv, bp, t, tot, 4, 2, i, m) for i in (3, 4)]
        assert sum(parts) == qa, (m, parts, qa)
