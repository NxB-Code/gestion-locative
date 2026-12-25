# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from services import regularisation_tva as rt
from tests.tva2_outils import JOUR, L25, L26, contexte, exo, mois, saisie

def refus_de(d):
    assert d.refus is not None, d
    return d.refus[0]

def test_c2_r2_1_annuelle_d8b_passe_avant_d11():

    s = saisie(mois(2026, 2), 100, decouverte='2026-11-01', reponse='a_payer')
    d = rt.decider(s, contexte(exercices=[L25, L26], periodicite='annuelle'), JOUR)
    assert refus_de(d) == 'D8' and d.refus[1] == rt.MESSAGE_PAS_ENCORE_DECLAREE

def test_c2_r2_1_annuelle_d11_reste_dit_quand_d8b_ne_s_applique_pas():

    s = saisie(mois(2025, 2), 100, decouverte='2026-11-01', reponse='a_payer')
    assert refus_de(rt.decider(s, contexte(exercices=[L25, L26], periodicite='annuelle'), JOUR)) == 'D11'

    s2 = saisie(('2025-02-05', '2025-02-20'), 100, decouverte='2026-11-01', reponse='a_payer')
    assert refus_de(rt.decider(s2, contexte(exercices=[L25], periodicite='annuelle'), JOUR)) == 'D11'

    chevauchent = [L25, L26, exo('X', '2026-10-01', '2027-09-30')]
    s3 = saisie(mois(2025, 2), 100, decouverte='2026-11-01', reponse='a_payer')
    assert refus_de(rt.decider(s3, contexte(exercices=chevauchent, periodicite='annuelle'), JOUR)) == 'D11'

def test_c2_r2_1_l_ordre_mensuel_et_trimestriel_n_a_pas_bouge():
    mensuel = saisie(('2026-11-05', '2026-11-08'), 100, decouverte='2026-11-10', reponse='a_payer')
    assert refus_de(rt.decider(mensuel, contexte(exercices=[L25, L26], periodicite='mensuelle'), JOUR)) == 'D8'
    trimestriel = saisie(('2026-10-05', '2026-10-08'), 100, decouverte='2026-11-10', reponse='a_payer')
    assert refus_de(rt.decider(trimestriel, contexte(exercices=[L25, L26], periodicite='trimestrielle'), JOUR)) == 'D8'

    assert refus_de(rt.decider(mensuel, contexte(exercices=[L25], periodicite='mensuelle'), JOUR)) == 'C4'
    hors = saisie(('2025-02-05', '2025-02-20'), 100, decouverte='2026-11-01', reponse='a_payer')
    assert refus_de(rt.decider(hors, contexte(exercices=[L25], periodicite='mensuelle'), JOUR)) == 'D11'
