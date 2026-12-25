# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from fractions import Fraction
from itertools import product

import pytest

from db.fiscal.tva_echeance import tva_figee_pour_loyer
from db.fiscal.tva_lmnp import part_ttc_du_paiement, tva_de_la_part
from db.ventilation_loyers import parts_tva_encaissees

def flux(loyer=50000, charges=5000, taux=1000, tva=5500, **autres):
    ligne = {'loyer_hc_appele': loyer, 'charges_appelees': charges, 'taux_tva_pdm': taux, 'tva_appelee': tva}
    ligne.update(autres)
    return ligne

F1 = flux()

F2 = flux(loyer=50005, tva=5501)

def test_of1_paiement_integral_tva_figee_avec_forfait():

    assert parts_tva_encaissees(F1, {'2026-03-05': 60500}) == {'2026-03-05': 5500}

def test_of2_forfait_modifie_apres_figement_ne_change_rien():

    modifie = flux(forfait=8000, forfait_charges=8000, charges_forfait=8000)
    assert parts_tva_encaissees(modifie, {'2026-03-05': 60500}) == {'2026-03-05': 5500}
    assert parts_tva_encaissees(modifie, {'2026-03-05': 60500}) == parts_tva_encaissees(F1, {'2026-03-05': 60500})

    assert parts_tva_encaissees(modifie, {'2026-03-05': 30250}) == {'2026-03-05': 2750}

def test_of3_deux_paiements_meme_mois_somme_au_centime():

    parts = parts_tva_encaissees(F1, {'2026-03-05': 30000, '2026-03-20': 30500})
    assert parts == {'2026-03-05': 2727, '2026-03-20': 2773}
    assert sum(parts.values()) == 5500

def test_of3_deux_paiements_meme_mois_flux_a_centimes_somme_au_centime():

    parts = parts_tva_encaissees(F2, {'2026-03-05': 30253, '2026-03-20': 30253})
    assert parts == {'2026-03-05': 2750, '2026-03-20': 2751}
    assert sum(parts.values()) == 5501

def test_of3bis_deux_mois_qui_soldent_exact_sur_f1():

    parts = parts_tva_encaissees(F1, {'2026-03-05': 30000, '2026-04-05': 30500})
    assert parts == {'2026-03-05': 2727, '2026-04-05': 2773}
    assert sum(parts.values()) == 5500

def test_of3bis_deux_mois_qui_soldent_un_centime_d_ecart_sur_f2():

    parts = parts_tva_encaissees(F2, {'2026-03-05': 30253, '2026-04-05': 30253})
    assert parts == {'2026-03-05': 2751, '2026-04-05': 2751}
    assert sum(parts.values()) == 5502
    assert abs(sum(parts.values()) - 5501) <= 1

def _formule_d_avant(paye, loyer, provisions, taux):
    """Documentation retirée de la version publique."""
    L, C, p = int(loyer or 0), int(provisions or 0), int(taux)
    dessous = L * (10000 + p) + C * 10000
    if L + C <= 0 or dessous <= 0:
        return Fraction(int(paye))
    return Fraction(int(paye) * L * (10000 + p), dessous)

def test_of4_forfait_nul_identique_a_la_formule_d_avant_balayage():
    cas = 0
    for paye, L, C, p in product((0, 1, 4986, -11101, 60010, 143000), (0, 50000, 100005, 33333),
                                 (0, 5000, 11000, -100, 33000), (550, 1000, 2000)):
        attendu = _formule_d_avant(paye, L, C, p)
        assert part_ttc_du_paiement(paye, L, C, p) == attendu
        assert part_ttc_du_paiement(paye, L, C, p, forfait=0) == attendu
        assert part_ttc_du_paiement(paye, L, C, p, 0) == attendu
        cas += 1
    assert cas >= 50

def test_of5_forfait_entier_605_paye():

    part = part_ttc_du_paiement(60500, 50000, 5000, 1000, forfait=5000)
    assert part == Fraction(60500)
    assert tva_de_la_part(part, 1000) == 5500

def test_of5_forfait_partiel_provisions_8000_dont_5000():

    part = part_ttc_du_paiement(63500, 50000, 8000, 1000, forfait=5000)
    assert part == Fraction(60500)
    assert tva_de_la_part(part, 1000) == 5500

def test_of6_flux_non_fige_part_zero():
    paiements = {'2026-03-05': 60500, '2026-04-05': 100}
    zeros = {'2026-03-05': 0, '2026-04-05': 0}
    assert parts_tva_encaissees(flux(taux=None, tva=0), paiements) == zeros
    assert parts_tva_encaissees(flux(taux=0, tva=0), paiements) == zeros
    assert parts_tva_encaissees(flux(taux=1000, tva=0), paiements) == zeros

def test_of6_du_nul_ou_negatif_part_zero():

    assert parts_tva_encaissees(flux(remise_base=70000), {'2026-03-05': 60500}) == {'2026-03-05': 0}

def test_of6_remise_lue_dans_le_du():

    assert parts_tva_encaissees(flux(remise_base=5500), {'2026-03-05': 55000}) == {'2026-03-05': 5500}

@pytest.mark.parametrize('forfait', [-1, 5001, 99999])
def test_forfait_hors_de_zero_provisions_leve_valueerror(forfait):
    with pytest.raises(ValueError):
        part_ttc_du_paiement(60500, 50000, 5000, 1000, forfait=forfait)

def test_forfait_aux_bornes_accepte():
    assert part_ttc_du_paiement(60500, 50000, 5000, 1000, forfait=0) == Fraction(60500 * 50000 * 11000, 50000 * 11000 + 5000 * 10000)
    assert part_ttc_du_paiement(60500, 50000, 5000, 1000, forfait=5000) == Fraction(60500)

def test_m5_tva_figee_pour_loyer_prorata_qui_separe_le_prorata_de_la_tva_pleine():
    """Documentation retirée de la version publique."""
    plein = {'loyer_hc_appele': 100005, 'charges_appelees': 5000, 'taux_tva_pdm': 1000, 'tva_appelee': 10001}
    assert tva_figee_pour_loyer(plein, 50004) == 5000
