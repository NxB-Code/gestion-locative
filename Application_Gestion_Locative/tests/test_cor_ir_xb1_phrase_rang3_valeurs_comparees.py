# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from db import fonds_travaux_copro as ftc
from db import plancher
from db.fiscal import refs_2072
from db.fiscal._commun import euros_fr

SOC = 'SCI-XB1'
N1 = 2026

@pytest.fixture
def rang3(monkeypatch):
    """Documentation retirée de la version publique."""
    depot = {'code': 'depose', 'nature': 'SCI', 'signature': 'S1', 'rectificatives': 0,
             'dernier': {'date_depot': f'{N1 + 1}-05-10'}}
    monkeypatch.setattr(plancher, 'annee_plancher', lambda *a, **k: 2000)
    monkeypatch.setattr(ftc, 'etat_depot_fonds', lambda *a, **k: depot)
    monkeypatch.setattr(ftc, 'reponse_valide', lambda *a, **k: True)
    monkeypatch.setattr(ftc, 'non_deposee_possible', lambda *a, **k: False)
    monkeypatch.setattr(refs_2072, '_depose_une_2072', lambda *a, **k: True)

    def jouer(brut, partiel_brut, partiel_fonds, x):
        reponse = {'reponse': 'exclu', 'fonds_exclu': x, 'fonds_vu': x, 'depot_vu': 'S1',
                   'date_saisie': f'{N1 + 1}-06-01T10:00:00'}
        retraits = {'montant_brut': 0, 'montant_fonds': 0, 'biens': [], 'partiel_brut': partiel_brut,
                    'partiel_fonds': partiel_fonds}
        base = {'brut': brut, 'fonds': x, 'renseignees': 1, 'retraits': retraits,
                'sans_part': {'nombre': 0, 'montant': 0, 'depenses': []}, 'calcul_n1': None}
        monkeypatch.setattr(ftc, 'reponse_fonds_229_deposee', lambda *a, **k: reponse)
        monkeypatch.setattr(refs_2072, 'base_p229_n1', lambda *a, **k: base)
        return refs_2072._fonds_travaux_n1(None, SOC, N1, 0)
    return jouer

def test_a_bande_fausse_la_phrase_affiche_x_effectif_et_b_net(rang3):
    r = rang3(brut=260003, partiel_brut=27727, partiel_fonds=0, x=240000)
    assert r['exclu_au_dela_de_b'] is True
    assert r['texte_etat'] == (
        f"Votre réponse : la ligne des provisions déposée pour {N1} excluait {euros_fr(240000)} de cotisation au fonds de travaux, "
        f"plus que les dépenses de copropriété de {N1} rangées en ligne des provisions, nettes de la part du bien prêté "
        f"({euros_fr(232276)}) : à vérifier (corrigez la réponse ou les dépenses).")

def test_c_fonds_deja_ote_la_phrase_ajoute_la_clause_soit(rang3):
    r = rang3(brut=260003, partiel_brut=27727, partiel_fonds=15000, x=250000)
    assert r['exclu_au_dela_de_b'] is True
    assert r['texte_etat'] == (
        f"Votre réponse : la ligne des provisions déposée pour {N1} excluait {euros_fr(250000)} de cotisation au fonds de travaux, "
        f"soit {euros_fr(235000)} une fois ôtée la part du bien prêté, "
        f"plus que les dépenses de copropriété de {N1} rangées en ligne des provisions, nettes de la part du bien prêté "
        f"({euros_fr(232276)}) : à vérifier (corrigez la réponse ou les dépenses).")

def test_b_sans_pret_la_phrase_d_avant_est_inchangee(rang3):
    r = rang3(brut=260003, partiel_brut=0, partiel_fonds=0, x=300000)
    assert r['exclu_au_dela_de_b'] is True
    assert r['texte_etat'] == (
        f"Votre réponse : la ligne des provisions déposée pour {N1} excluait {euros_fr(300000)} de cotisation au fonds de travaux, "
        f"plus que les dépenses de copropriété de {N1} rangées en ligne des provisions ({euros_fr(260003)}) : "
        "à vérifier (corrigez la réponse ou les dépenses).")
