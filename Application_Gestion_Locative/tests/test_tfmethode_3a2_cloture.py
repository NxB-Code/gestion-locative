# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from services import cloture as cl

DEBUT, CLOTURE = '2024-07-01', '2025-06-30'

T14_CONCERNEE = "le calcul est celui de l'écran « Taxe foncière » : aucun montant ici"
T14_ILLISIBLE = "sans date de clôture lisible, on ne sait pas si la taxe se répartit entre deux exercices : aucune taxe n'est supposée"

TF_CONCERNEE = {'concernee': True, 'base': 'à renseigner', 'compte': '63512'}
TF_ILLISIBLE = {'concernee': False, 'etat': 'cloture_a_renseigner', 'base': 'Date de clôture à renseigner'}
TF_NON_SUIVIE = {'concernee': False}

def donnees(**plus):
    base = {'exercice_utilisable': True, 'balance': None, 'emprunts': [], 'tf': {'concernee': False}, 'faits': [],
            'copro': {}, 'tva_active': False}
    base.update(plus)
    return base

def liste(famille='IS', arrete=None, debut=DEBUT, cloture=CLOTURE, **plus):
    return cl.liste_cloture(famille, debut, cloture, arrete, donnees(**plus))

def lignes_tf(lignes):
    return [l for l in lignes if l.poste.startswith('Taxe foncière')]

def test_tf_concernee_libelle_exact_et_remarque_t14():
    lignes = liste(tf=TF_CONCERNEE)
    exactes = [l for l in lignes if l.poste == 'Taxe foncière']
    assert len(exactes) == 1
    assert exactes[0].remarque == T14_CONCERNEE

def test_tf_cloture_illisible_libelle_exact_et_remarque_t14():
    lignes = liste(tf=TF_ILLISIBLE)
    exactes = [l for l in lignes if l.poste == 'Taxe foncière']
    assert len(exactes) == 1
    assert exactes[0].remarque == T14_ILLISIBLE

def test_aucun_six_six_dans_les_trois_cas():
    for tf in (TF_CONCERNEE, TF_ILLISIBLE, TF_NON_SUIVIE):
        lignes = liste(tf=tf)
        assert lignes_tf(lignes), tf
        for l in lignes:
            assert '6 + 6' not in l.poste, (tf, l.poste)
            assert '6 + 6' not in (l.remarque or ''), (tf, l.poste)
        assert any(l.poste == 'Taxe foncière' for l in lignes), tf
