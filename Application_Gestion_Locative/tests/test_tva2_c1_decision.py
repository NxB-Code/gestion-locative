# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from services import regularisation_tva as rt
from tests.tva2_outils import (AOU_D, EX24, EX25, J_DEBIT, J_LIBRE, J_RESTE, JOUR, JUIN, OCT_600, contexte, decider_cible, exo,
                               faite, mois, om, saisie)

NOV25, JUIN26, SEP26, OCT26 = mois(2025, 11), mois(2026, 6), mois(2026, 9), mois(2026, 10)

def attendu(d, **valeurs):
    for cle, valeur in valeurs.items():
        assert getattr(d, cle) == valeur, (cle, getattr(d, cle), valeur)

def refus_de(d):
    assert d.refus is not None, d
    return d.refus[0]

def test_c1_r1_b6_sur_une_reponse_dit_selon_votre_reponse_et_pas_quand_le_registre_parle():
    d = decider_cible([om(1, SEP26, 10000, JOUR, 'credit_libre')], 1)
    attendu(d, branche='B6', source_nature='reponse')
    assert 'était en crédit (selon votre réponse), sans remboursement' in rt.texte_tva(d)
    lu = decider_cible([om(1, JUIN26, 500000, '2026-08-20', None)], 1, [JUIN(), J_LIBRE()], jour='2026-08-20')
    attendu(lu, branche='B6', source_nature='registre')
    assert 'selon votre réponse' not in rt.texte_tva(lu)

def test_c1_r3_d11_passe_avant_c5_quand_l_exercice_de_decouverte_manque():
    s = saisie(('2026-02-05', '2026-02-20'), 100, decouverte='2026-11-01', reponse='a_payer')
    assert refus_de(rt.decider(s, contexte(exercices=[EX24, EX25]), JOUR)) == 'D11'
    assert refus_de(rt.decider(s, contexte(exercices=[EX25], periodicite='annuelle'), JOUR)) == 'D11'
    temoin = saisie(mois(2026, 2), 100, decouverte='2026-11-01', reponse='a_payer')
    assert refus_de(rt.decider(temoin, contexte(exercices=[EX24, EX25]), JOUR)) == 'C5'

def test_c1_r3_d11_passe_avant_c6_de_la_decouverte():
    chevauchent = [EX24, EX25, exo('X1', '2026-07-01', '2026-12-31'), exo('X2', '2026-10-01', '2027-06-30')]
    s = saisie(('2026-02-05', '2026-02-20'), 100, decouverte='2026-11-01', reponse='a_payer')
    assert refus_de(rt.decider(s, contexte(exercices=chevauchent), JOUR)) == 'D11'
    temoin = saisie(mois(2026, 2), 100, decouverte='2026-11-01', reponse='a_payer')
    assert refus_de(rt.decider(temoin, contexte(exercices=chevauchent), JOUR)) == 'C6'

def test_c1_r3_d11_reste_apres_c4_et_apres_c6_de_l_exercice_d_origine():
    s = saisie(('2026-02-05', '2026-02-20'), 100, decouverte='2026-11-01', reponse='a_payer')
    assert refus_de(rt.decider(s, contexte(exercices=[EX24]), JOUR)) == 'C4'
    assert refus_de(rt.decider(s, contexte(exercices=[EX25, exo('CHEV', '2026-01-01', '2026-12-31')]), JOUR)) == 'C6'

def test_c1_r3_d8b_passe_avant_c5_quand_la_periode_de_decouverte_ne_depend_pas_de_l_exercice():
    court = exo('X', '2025-07-01', '2026-06-15')
    s = saisie(('2026-06-01', '2026-06-10'), 100, decouverte='2026-06-20', reponse='a_payer')
    d = rt.decider(s, contexte(exercices=[court]), JOUR)
    assert refus_de(d) == 'D8' and d.refus[1] == rt.MESSAGE_PAS_ENCORE_DECLAREE
    avec = rt.decider(s, contexte(exercices=[court, exo('Y', '2026-06-16', '2027-06-15')]), JOUR)
    assert refus_de(avec) == 'D8'

def test_c1_r5_la_cause_d_une_voie_changee_par_le_credit_restant_est_dite():
    lignes = [om(1, JUIN26, 100000, '2026-08-20', None), om(2, JUIN26, 250000, '2026-08-20', None)]
    premiere = decider_cible(lignes, 1, [JUIN(), J_RESTE()], jour='2026-08-20')
    attendu(premiere, branche='B2', mention='credit_consomme', voie_changee=True, cause_voie_changee='credit_restant')
    texte = rt.texte_voie_changee(premiere)
    assert 'crédit restant' in texte and 'dépassent le crédit déclaré' not in texte
    seconde = decider_cible(lignes, 2, [JUIN(), J_RESTE()], jour='2026-08-20')
    attendu(seconde, voie_changee=False, cause_voie_changee='')
    insuffisant = decider_cible([om(1, OCT26, 40000, JOUR, None), om(2, OCT26, 30000, JOUR, None)], 1, [OCT_600()])
    attendu(insuffisant, cause_voie_changee='credit')
    assert 'dépassent le crédit déclaré' in rt.texte_voie_changee(insuffisant)

def test_c1_r6_l_alerte_des_faites_en_voie_simple_ne_depend_que_du_cumul_de_l_exercice_anterieur():
    lignes = [om(1, NOV25, 250000), faite(2, 1, 'simple'), om(3, JUIN26, 150001, '2026-08-20', None)]
    d = decider_cible(lignes, 3, [JUIN(), J_LIBRE()], jour='2026-08-20')
    attendu(d, branche='B6', cumul_centimes=400001)
    assert d.avertissements.count('faites_simple_au_dela') == 1 and 'signalez-le au cabinet' in rt.texte_tva(d)
    rectificative = [om(1, NOV25, 250000), faite(2, 1, 'rectificative'), om(3, JUIN26, 150001, '2026-08-20', None)]
    assert 'faites_simple_au_dela' not in decider_cible(rectificative, 3, [JUIN(), J_LIBRE()], jour='2026-08-20').avertissements
    au_plafond = [om(1, NOV25, 250000), faite(2, 1, 'simple'), om(3, JUIN26, 150000, '2026-08-20', None)]
    assert 'faites_simple_au_dela' not in decider_cible(au_plafond, 3, [JUIN(), J_LIBRE()], jour='2026-08-20').avertissements

def test_c1_r7_b9_precedee_d_une_mention_b7_cite_prudence_et_garde_la_mention():
    d = decider_cible([om(1, JUIN26, 100000, '2026-08-20', None)], 1, [JUIN(), J_DEBIT(), AOU_D()], jour='2026-08-20')
    attendu(d, branche='B9', mention='credit_consomme', depot_p_d='registre')
    assert rt.source_tva(d) == 'prudence ; § 250'
    texte = rt.texte_tva(d)
    assert texte.startswith('Lecture prudente du logiciel') and texte.endswith('Source : prudence ; § 250.')
    b2 = decider_cible([om(1, JUIN26, 100000, '2026-08-20', None)], 1, [JUIN(), J_DEBIT()], jour='2026-08-20')
    attendu(b2, branche='B2', mention='credit_consomme')
    assert rt.source_tva(b2) == 'Lecture prudente du logiciel ; § 250'
