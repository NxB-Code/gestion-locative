# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from db import fonds_travaux_copro as ftc
from db import plancher
from db.fiscal import refs_2072

SOC = 'SCI-S1E'
N1 = 2026
FONDS_EXCLU = 5000

def _retraits(partiel_brut, partiel_fonds):
    return {'montant_brut': 0, 'montant_fonds': 0, 'biens': [], 'partiel_brut': partiel_brut, 'partiel_fonds': partiel_fonds}

@pytest.fixture
def rang3(monkeypatch):
    """Documentation retirée de la version publique."""
    depot = {'code': 'depose', 'nature': 'SCI', 'signature': 'S1', 'rectificatives': 0,
             'dernier': {'date_depot': f'{N1 + 1}-05-10'}}
    reponse = {'reponse': 'exclu', 'fonds_exclu': FONDS_EXCLU, 'fonds_vu': FONDS_EXCLU, 'depot_vu': 'S1',
               'date_saisie': f'{N1 + 1}-06-01T10:00:00'}
    monkeypatch.setattr(plancher, 'annee_plancher', lambda *a, **k: 2000)
    monkeypatch.setattr(ftc, 'etat_depot_fonds', lambda *a, **k: depot)
    monkeypatch.setattr(ftc, 'reponse_fonds_229_deposee', lambda *a, **k: reponse)
    monkeypatch.setattr(ftc, 'reponse_valide', lambda *a, **k: True)
    monkeypatch.setattr(ftc, 'non_deposee_possible', lambda *a, **k: False)
    monkeypatch.setattr(refs_2072, '_depose_une_2072', lambda *a, **k: True)

    def jouer(partiel_brut, partiel_fonds):
        base = {'brut': 10000, 'fonds': FONDS_EXCLU, 'renseignees': 1, 'retraits': _retraits(partiel_brut, partiel_fonds),
                'sans_part': {'nombre': 0, 'montant': 0, 'depenses': []}, 'calcul_n1': None}
        monkeypatch.setattr(refs_2072, 'base_p229_n1', lambda *a, **k: base)
        return refs_2072._fonds_travaux_n1(None, SOC, N1, 0)
    return jouer

def test_semis_a_x_au_dela_du_brut_proratise_le_texte_dit_a_verifier(rang3):
    r = rang3(partiel_brut=6000, partiel_fonds=0)
    assert r['etat'] == 'depose_exclu'
    assert r['exclu_au_dela_de_b'] is True and r['composition_masquee'] is True
    assert 'à vérifier' in r['texte_etat'] and 'ne comprenait pas' not in r['texte_etat']
    assert r['point']['code'] == 'fonds_travaux_n1_a_renseigner'
    assert r['fonds_inclus'] == 0

def test_temoin_b_x_moins_le_fonds_du_pret_partiel_tient_dans_le_brut_proratise(rang3):
    r = rang3(partiel_brut=6000, partiel_fonds=1000)
    assert r['etat'] == 'depose_exclu'
    assert r['exclu_au_dela_de_b'] is False and r['point'] is None
    assert 'à vérifier' not in r['texte_etat'] and 'ne comprenait pas la cotisation' in r['texte_etat']

def test_temoin_c_sans_pret_partiel_x_tient_dans_le_brut(rang3):
    r = rang3(partiel_brut=0, partiel_fonds=0)
    assert r['exclu_au_dela_de_b'] is False and r['point'] is None
    assert 'à vérifier' not in r['texte_etat'] and 'ne comprenait pas la cotisation' in r['texte_etat']

def test_semis_d_calcul_garde_sur_b_net_du_pret_partiel_meme_parts_incompletes_x_different_du_fonds_vu():

    base = {'brut': 10000, 'fonds': 2000, 'retraits': {'partiel_brut': 6000, 'partiel_fonds': 0}}
    reponse = {'reponse': 'exclu', 'fonds_exclu': 5000, 'fonds_vu': 6000}
    assert refs_2072._fonds_inclus_n1('depose_exclu', base, False, 8000, reponse) == 0
