# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import random
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction

import pytest

from db.repartition import (
    RepartitionRefusee, pourcentage_vers_dix_mille, poids_depuis_saisie, repartir_au_centime, repartir_detail,
    texte_poids, valider_parts,
)

def _b1(total, poids):
    somme = sum(Fraction(p) for p in poids)
    return [round(Fraction(total) * Fraction(p) / somme) for p in poids]

def _b2(total, poids):
    somme = sum(Fraction(p) for p in poids)
    exactes = [Fraction(total) * Fraction(p) / somme for p in poids]
    parts = [int((Decimal(e.numerator) / Decimal(e.denominator)).quantize(Decimal('1'), ROUND_HALF_UP))
             for e in exactes[:-1]]
    return parts + [total - sum(parts)]

def _parts(montants, societes=None, biens=None):
    """Documentation retirée de la version publique."""
    return [{'id_societe': (societes or [f'SOC-{i}' for i in range(len(montants))])[i],
             'id_bien': (biens or [f'B-{i}' for i in range(len(montants))])[i], 'montant': m}
            for i, m in enumerate(montants)]

def test_s1_temoin_exact_ne_separe_rien():
    poids = [6000, 4000]
    assert repartir_au_centime(120000, poids) == [72000, 48000]
    assert _b1(120000, poids) == [72000, 48000] == _b2(120000, poids)

def test_s3_temoin_la_division_tombe_juste():
    assert repartir_au_centime(99999, [1, 1, 1]) == [33333, 33333, 33333]
    assert _b1(99999, [1, 1, 1]) == _b2(99999, [1, 1, 1]) == [33333, 33333, 33333]

def test_s2_trois_parts_egales_le_centime_va_au_premier_rang():
    assert repartir_au_centime(100000, [1, 1, 1]) == [33334, 33333, 33333]
    b1 = _b1(100000, [1, 1, 1])
    assert b1 == [33333, 33333, 33333] and sum(b1) == 99999
    assert valider_parts(100000, _parts(b1), 'SOC-0') is not None
    assert _b2(100000, [1, 1, 1]) == [33333, 33333, 33334]
    assert valider_parts(100000, _parts([33334, 33333, 33333]), 'SOC-0') is None

def test_s4_a_egalite_de_reste_le_centime_va_au_plus_petit_rang():
    """Documentation retirée de la version publique."""
    assert repartir_au_centime(101, [1000, 4500, 4500]) == [10, 46, 45]
    assert _b1(101, [1000, 4500, 4500]) == [10, 45, 45]
    assert _b2(101, [1000, 4500, 4500]) == [10, 45, 46]
    assert valider_parts(101, _parts([10, 45, 45]), 'SOC-0') is not None

def test_s5_deux_centimes_en_quatre_parts_b2_produit_une_part_negative():
    assert repartir_au_centime(2, [1, 1, 1, 1]) == [1, 1, 0, 0]
    assert _b1(2, [1, 1, 1, 1]) == [0, 0, 0, 0]
    assert _b2(2, [1, 1, 1, 1]) == [1, 1, 1, -1]

    a = _parts(repartir_au_centime(2, [1, 1, 1, 1]))
    assert valider_parts(2, a, 'SOC-AUTRE') is not None and 'zéro' in valider_parts(2, a, 'SOC-AUTRE')
    assert 'négatif' in valider_parts(2, _parts(_b2(2, [1, 1, 1, 1])), 'SOC-0')

def test_s6_a_egalite_de_restes_le_montant_d_un_couple_depend_du_rang():
    """Documentation retirée de la version publique."""
    pq = repartir_au_centime(6, [1, 3])
    qp = repartir_au_centime(6, [3, 1])
    assert pq == [2, 4] and qp == [5, 1]
    assert {'P': pq[0], 'Q': pq[1]} != {'P': qp[1], 'Q': qp[0]}
    assert sorted(pq) != sorted(qp)

def test_s7_sans_egalite_de_reste_le_montant_de_chaque_couple_ne_depend_pas_de_l_ordre():
    pq = repartir_au_centime(100, [1, 2])
    qp = repartir_au_centime(100, [2, 1])
    assert pq == [33, 67] and qp == [67, 33]
    assert (pq[0], pq[1]) == (qp[1], qp[0])

def test_valider_parts_chaque_clause_et_le_cas_valide():
    assert valider_parts(100, _parts([60, 40]), 'SOC-0') is None
    assert 'somme' in valider_parts(100, _parts([60, 39]), 'SOC-0')
    assert 'négatif' in valider_parts(100, _parts([-10, 110]), 'SOC-0')
    assert 'au moins deux' in valider_parts(100, _parts([100]), 'SOC-0')
    double = [{'id_societe': 'A', 'id_bien': 'b', 'montant': 50}, {'id_societe': 'A', 'id_bien': 'b', 'montant': 50}]
    assert 'même société et le même bien' in valider_parts(100, double, 'A')
    nulle = [{'id_societe': 'A', 'id_bien': 'b1', 'montant': 100}, {'id_societe': 'B', 'id_bien': 'b2', 'montant': 0}]
    assert 'Seule la société qui paie' in valider_parts(100, nulle, 'A')
    assert 'Payeur hors logiciel' in valider_parts(100, nulle, None)

    assert valider_parts(100, [{'id_societe': 'A', 'id_bien': '', 'montant': 0},
                               {'id_societe': 'B', 'id_bien': 'b2', 'montant': 100}], 'A') is None

def test_s_m_une_part_sur_un_bien_prete_est_acceptee_et_jamais_absorbee():
    """Documentation retirée de la version publique."""
    parts = [{'id_societe': 'SOC-ORM', 'id_bien': 'B-M1', 'montant': 10000},
             {'id_societe': 'SOC-TAM', 'id_bien': 'B-C1', 'montant': 40000}]
    assert valider_parts(50000, parts, 'SOC-TAM') is None
    assert repartir_au_centime(50000, poids_depuis_saisie('pourcentages', [2000, 8000])) == [10000, 40000]

@pytest.mark.parametrize('poids', [[None, 1], [0, 1], [-1, 1], [1, Fraction(0)], [1, None, 1], ['x', 1]])
def test_v_b5_un_poids_absent_nul_ou_negatif_est_refuse_jamais_pris_a_zero(poids):
    with pytest.raises(RepartitionRefusee):
        repartir_au_centime(100, poids)
    assert repartir_au_centime(100, [1, 1]) == [50, 50]

def test_v_b5_poids_depuis_saisie_refuse_un_poids_absent_et_une_somme_de_pourcentages_fausse():
    for cle, valeurs in (('tantiemes', [600, None]), ('tantiemes', [600, 0]), ('tantiemes', [600, -1]),
                         ('surfaces', [45.5, None]), ('surfaces', [45.5, 0]), ('surfaces', [45.5, -2]),
                         ('surfaces', [45.5, 0.004])):
        with pytest.raises(RepartitionRefusee):
            poids_depuis_saisie(cle, valeurs)
    with pytest.raises(RepartitionRefusee) as exc:
        poids_depuis_saisie('pourcentages', [5000, 4999])
    assert str(exc.value) == "La somme des pourcentages fait 99,99 % : elle doit faire 100 %."
    with pytest.raises(RepartitionRefusee):
        poids_depuis_saisie('pourcentages', [5000, 5001])
    with pytest.raises(RepartitionRefusee):
        poids_depuis_saisie('loyers', [1, 1])
    assert poids_depuis_saisie('pourcentages', [6000, 4000]) == [6000, 4000]
    assert poids_depuis_saisie('parts_egales', ['a', 'b', 'c']) == [1, 1, 1]
    assert poids_depuis_saisie('montants', [72000, 48000]) == [72000, 48000]
    assert poids_depuis_saisie('tantiemes', [600, 400]) == [600, 400]

def test_pourcentage_vers_dix_mille_et_texte_poids():
    assert [pourcentage_vers_dix_mille(t) for t in ('60', '60,5', '33.33', ' 12 % ', '0')] == [6000, 6050, 3333, 1200, 0]
    for mauvais in ('abc', '-5', '33,333', ''):
        with pytest.raises(RepartitionRefusee):
            pourcentage_vers_dix_mille(mauvais)
    assert texte_poids(Fraction(6000)) == '6000'
    assert texte_poids(Fraction(4550, 100)) == '45.50'
    assert texte_poids(Fraction(1)) == '1'

def test_une_seule_ligne_n_est_permise_que_pour_la_cle_montants():
    """Documentation retirée de la version publique."""
    assert poids_depuis_saisie('montants', [100000]) == [100000]
    for cle, valeurs in (('pourcentages', [10000]), ('parts_egales', [1]), ('tantiemes', [600]), ('surfaces', [45.5])):
        with pytest.raises(RepartitionRefusee):
            poids_depuis_saisie(cle, valeurs)
    with pytest.raises(RepartitionRefusee):
        poids_depuis_saisie('montants', [])

def test_repartir_detail_donne_l_ecart_d_arrondi_par_rang():
    parts, ecarts = repartir_detail(100000, [1, 1, 1])
    assert parts == [33334, 33333, 33333] and ecarts == {1: 1}
    parts, ecarts = repartir_detail(101, [1000, 4500, 4500])
    assert parts == [10, 46, 45] and ecarts == {2: 1}
    assert repartir_detail(120000, [6000, 4000])[1] == {}

def _restes(total, poids):
    somme = sum(poids)
    return [Fraction(total * p, somme) - (total * p) // somme for p in poids]

def test_v_b6_proprietes_sur_200_tirages_graine_fixe():
    rng = random.Random(20261027)
    avec_ecart = ex_aequo = 0
    for _ in range(200):
        total = rng.randint(1, 10 ** 7)
        n = rng.randint(2, 8)
        poids = [rng.randint(1, 1000) for _ in range(n)]
        parts = repartir_au_centime(total, poids)
        somme = sum(poids)
        assert sum(parts) == total
        assert all(p >= 0 for p in parts)
        for p, w in zip(parts, poids):
            assert abs(Fraction(p) - Fraction(total * w, somme)) < 1
        if total - sum(total * w // somme for w in poids) > 0:
            avec_ecart += 1

        ordre = list(range(n))
        rng.shuffle(ordre)
        parts_p = repartir_au_centime(total, [poids[i] for i in ordre])
        restes = _restes(total, poids)
        if len(set(restes)) == len(restes):
            assert [parts_p[k] for k in range(n)] == [parts[i] for i in ordre]
        else:
            ex_aequo += 1
            assert all(abs(parts_p[k] - parts[i]) <= 1 for k, i in enumerate(ordre))
    assert avec_ecart >= 50, avec_ecart
    print(f"V-b6 : {avec_ecart} tirages avec D > 0 ; {ex_aequo} tirages avec égalité de restes")

def _tirages_fautifs(fonction):
    """Documentation retirée de la version publique."""
    rng = random.Random(20261027)
    fautifs = 0
    for _ in range(200):
        total = rng.randint(1, 10 ** 7)
        poids = [rng.randint(1, 1000) for _ in range(rng.randint(2, 8))]
        parts = fonction(total, poids)
        somme = sum(poids)
        if (sum(parts) != total or min(parts) < 0
                or any(abs(Fraction(p) - Fraction(total * w, somme)) >= 1 for p, w in zip(parts, poids))):
            fautifs += 1
    return fautifs

def test_v_b6_les_proprietes_separent_les_formulations_b():
    """Documentation retirée de la version publique."""
    assert _tirages_fautifs(repartir_au_centime) == 0
    f1, f2 = _tirages_fautifs(_b1), _tirages_fautifs(_b2)
    print(f"V-b6 : B1 fautive sur {f1} tirages, B2 fautive sur {f2} tirages")
    assert f1 > 0 and f2 > 0

def test_v_b7_les_surfaces_ne_passent_jamais_par_un_float():
    poids = poids_depuis_saisie('surfaces', [45.5, 54.5])
    assert poids == [Fraction(91, 2), Fraction(109, 2)]
    assert repartir_au_centime(99999, poids) == repartir_au_centime(99999, [Fraction(91, 2), Fraction(109, 2)]) \
        == [45500, 54499]

    assert repartir_au_centime(99999, [46, 54]) != [45500, 54499]

    assert poids_depuis_saisie('surfaces', [45.555, 54.445]) == [Fraction(4556, 100), Fraction(5445, 100)]
    assert texte_poids(poids_depuis_saisie('surfaces', [45.5, 54.5])[0]) == '45.50'
