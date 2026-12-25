"""Documentation retirée de la version publique."""
import random

import pytest

from db.ventilation_loyers import (dernier_mois_echu_defaut, sommes_dues, ventiler_paiements)

LOYER, CHARGES = 60000, 4631
P = LOYER + CHARGES
M1, M2, M3, M4 = '2026-01', '2026-02', '2026-03', '2026-04'

def _f(mois, enc=0, loyer=LOYER, charges=CHARGES, id_transaction=None):
    return {'id_transaction': id_transaction or f'Q-{mois}-L', 'mois_facturation': mois,
            'loyer_hc_appele': loyer, 'charges_appelees': charges, 'total_encaisse_reel': enc, 'taux_tva_pdm': None, 'tva_appelee': 0}

def _vent(encs, ouverture=0, mois=(M1, M2, M3, M4)):
    return ventiler_paiements([_f(m, e) for m, e in zip(mois, encs)], ouverture)

def test_q1_nombre_de_mois_par_imputation_pas_par_brut():
    """Documentation retirée de la version publique."""
    s = sommes_dues(_vent([30000, 0, 150000], mois=(M1, M2, M3)), M3)
    assert s['nb_mois'] == 1
    assert [m.mois for m in s['mois_loyer']] == [M3]
    assert [m.reste_loyer for m in s['mois_loyer']] == [13893]
    assert s['plus_ancien'] == M3
    assert s['loyers_charges'] == s['total_du'] == 3 * P - 180000 == 13893
    assert s['solde_compte'] == 13893 and s['credit'] == 0

    brut = [m for m in _vent([30000, 0, 150000], mois=(M1, M2, M3)).mois if m.encaisse_rattache < m.appele_propre]
    assert [m.mois for m in brut] == [M1, M2]

def test_q1_ordre_d_ecriture_sans_effet():
    """Documentation retirée de la version publique."""
    flux = [_f(M1, 30000), _f(M2, 0), _f(M3, 150000)]
    a = sommes_dues(ventiler_paiements(flux, 0), M3)
    b = sommes_dues(ventiler_paiements(list(reversed(flux)), 0), M3)
    assert (a['nb_mois'], a['total_du'], [m.mois for m in a['mois_loyer']]) == \
           (b['nb_mois'], b['total_du'], [m.mois for m in b['mois_loyer']]) == (1, 13893, [M3])

def test_q2_la_borne_est_un_filtre_pas_une_coupure_de_la_ventilation():
    """Documentation retirée de la version publique."""
    flux = [_f(M1, 0), _f(M2, P)]
    a = sommes_dues(ventiler_paiements(flux, 0), M1)
    assert (a['nb_mois'], a['total_du'], a['mois_loyer']) == (0, 0, ())
    b = sommes_dues(ventiler_paiements(flux, 0, jusqu_au_mois=M1), M1)
    assert (b['nb_mois'], b['total_du']) == (1, P)

def test_q3_ouverture_seule_est_listee_sans_mois():
    s = sommes_dues(ventiler_paiements([], 30000), M4)
    assert s['nb_mois'] == 0 and s['mois_loyer'] == ()
    assert s['plus_ancien'] == 'ouverture'
    assert s['arriere_ouverture'] == s['loyers_charges'] == s['total_du'] == 30000
    assert s['restitutions'] == () and s['total_restitution'] == 0

def test_q3_ouverture_payee_par_le_premier_versement_puis_mois_impayes():
    """Documentation retirée de la version publique."""
    s = sommes_dues(ventiler_paiements([_f(M1, 20000)], 30000), M1)
    assert s['arriere_ouverture'] == 10000
    assert [m.reste_loyer for m in s['mois_loyer']] == [P]
    assert s['plus_ancien'] == M1
    assert s['loyers_charges'] == 10000 + P == s['total_du']

def _vent_restitution(rembourse=30000):
    """Documentation retirée de la version publique."""
    return ventiler_paiements([_f(M1, P + 10000), _f(M2, -rembourse, loyer=0, charges=0)], 0)

def test_q4_restitution_ligne_separee_jamais_dans_le_loyer():
    """Documentation retirée de la version publique."""
    s = sommes_dues(_vent_restitution(), M4)
    assert s['nb_mois'] == 0 and s['mois_loyer'] == ()
    assert s['plus_ancien'] is None
    assert s['loyers_charges'] == 0
    assert s['total_restitution'] == 20000 == s['total_du']
    assert [(m.mois, m.reste_remboursement) for m in s['restitutions']] == [(M2, 20000)]
    assert s['restitutions_detail'] == [{'montant': 20000, 'mois': M2, 'date': '02/2026'}]

    v = _vent_restitution()
    assert v.nb_mois_a_reste == 1 and v.mois[1].reste == 20000 and v.mois[1].reste_loyer == 0

def test_q4_la_restitution_est_exigible_meme_sur_un_mois_non_echu():
    """Documentation retirée de la version publique."""
    s = sommes_dues(_vent_restitution(), M1)
    assert s['total_restitution'] == 20000 and s['total_du'] == 20000

@pytest.mark.parametrize('encaisse, nb, reste, credit', [
    (P - 1, 1, 1, 0),
    (P, 0, 0, 0),
    (P + 1, 0, 0, 1),
], ids=['reste_1_centime', 'solde_exact', 'credit_1_centime'])
def test_seuil_reste_loyer_strictement_positif(encaisse, nb, reste, credit):
    """Documentation retirée de la version publique."""
    s = sommes_dues(ventiler_paiements([_f(M1, encaisse)], 0), M1)
    assert s['nb_mois'] == nb
    assert s['loyers_charges'] == s['total_du'] == reste
    assert s['credit'] == credit
    assert (s['plus_ancien'] == M1) == bool(nb)

@pytest.mark.parametrize('ouverture, plus_ancien, arriere', [
    (1, 'ouverture', 1), (0, None, 0), (-1, None, 0),
], ids=['ouverture_1_centime', 'ouverture_nulle', 'credit_d_ouverture_1_centime'])
def test_seuil_reste_ouverture_strictement_positif(ouverture, plus_ancien, arriere):
    """Documentation retirée de la version publique."""
    s = sommes_dues(ventiler_paiements([], ouverture), M4)
    assert s['plus_ancien'] == plus_ancien
    assert s['arriere_ouverture'] == s['total_du'] == arriere

@pytest.mark.parametrize('rembourse, restitution', [
    (10001, 1),
    (10000, 0),
    (9999, 0),
], ids=['restitution_1_centime', 'exactement_le_credit', 'credit_restant_1_centime'])
def test_seuil_reste_remboursement_strictement_positif(rembourse, restitution):
    """Documentation retirée de la version publique."""
    s = sommes_dues(_vent_restitution(rembourse), M4)
    assert s['total_restitution'] == s['total_du'] == restitution
    assert len(s['restitutions']) == (1 if restitution else 0)

@pytest.mark.parametrize('dernier, attendus', [
    ('2025-12', []),
    (M1, [M1]),
    (M2, [M1, M2]),
    (M3, [M1, M2, M3]),
    (M4, [M1, M2, M3, M4]),
    ('2026-05', [M1, M2, M3, M4]),
], ids=['avant_m1', 'egale_m1', 'egale_m2', 'egale_m3', 'egale_m4', 'apres_m4'])
def test_seuil_mois_echu_inclusif(dernier, attendus):
    """Documentation retirée de la version publique."""
    s = sommes_dues(_vent([0, 0, 0, 0]), dernier)
    assert [m.mois for m in s['mois_loyer']] == attendus
    assert s['nb_mois'] == len(attendus)
    assert s['total_du'] == P * len(attendus)

def test_seuil_mois_echu_avec_la_vraie_date_du_jour():
    """Documentation retirée de la version publique."""
    from datetime import date
    assert dernier_mois_echu_defaut(date(2026, 10, 29)) == '2026-09'
    assert dernier_mois_echu_defaut(date(2026, 1, 1)) == '2025-12'
    assert dernier_mois_echu_defaut(date(2026, 3, 31)) == '2026-02'
    assert dernier_mois_echu_defaut(date(2026, 12, 1)) == '2026-11'

def test_invariants_sur_2000_tirages():
    """Documentation retirée de la version publique."""
    hasard = random.Random(20261029)
    mois = ['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06']
    for _ in range(2000):
        ouverture = hasard.randint(-100000, 100000)
        n = hasard.randint(0, 6)
        flux = [_f(mois[i], hasard.randint(-50000, 150000), loyer=hasard.randint(-5000, 90000),
                   charges=hasard.randint(0, 10000), id_transaction=f'T{i}') for i in range(n)]
        v = ventiler_paiements(flux, ouverture)
        precedent = None
        for dernier in ['2025-12'] + mois:
            s = sommes_dues(v, dernier)
            assert s['total_du'] == s['loyers_charges'] + s['total_restitution']
            assert s['loyers_charges'] == v.reste_ouverture + sum(m.reste_loyer for m in s['mois_loyer'])
            assert s['nb_mois'] <= len({m.mois for m in v.mois if m.mois <= dernier})
            assert s['solde_compte'] == v.solde_net and s['credit'] == v.credit
            if precedent is not None:
                assert s['loyers_charges'] >= precedent['loyers_charges']
                assert s['nb_mois'] >= precedent['nb_mois']
                assert s['total_du'] >= precedent['total_du']
            precedent = s
        assert precedent['total_du'] == max(0, v.solde_net)
