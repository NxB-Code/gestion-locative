# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from services import regularisation_tva as rt
from tests.tva2_outils import (AOU_D, AOU_L, AOU_N, AOU_R, EX24, EX25, EX26, FEV_AV, JOUR, J_DEBIT, J_INCOH, J_LIBRE, J_RESTE,
                               JUIN, L25, L26, MAR_0, NOV_D, OCT_300, OCT_600, OCT_D, OCT_D2, OCT_L, OCT_R, SEP_AV, SEP_L,
                               SEP_R, annulation, ca3, contexte, decider_cible, exo, faite, mois, om, saisie, trimestre)

NBSP = ' '
NOV25, FEV26, MAI26, JUIN26, SEP26, OCT26, AOU26, MAR26 = (mois(2025, 11), mois(2026, 2), mois(2026, 5), mois(2026, 6),
                                                          mois(2026, 9), mois(2026, 10), mois(2026, 8), mois(2026, 3))
NOV26 = mois(2026, 11)

def attendu(d, **valeurs):
    for cle, valeur in valeurs.items():
        assert getattr(d, cle) == valeur, (cle, getattr(d, cle), valeur)

def test_s1_exercice_en_cours_voie_simple_avec_precision_interet_du():
    d = decider_cible([om(1, mois(2026, 9), 500000)], 1)
    attendu(d, branche='B1', voie='simple_precision', raison='en_cours', p_d=NOV26, en_cours=True, interet='reste_du',
            nature='debitrice', source_nature='reponse', mention=None, cumul_centimes=500000, depot_p_d='non')

def test_s2_cumul_sous_le_plafond_au_centime():
    lignes = [om(1, NOV25, 250000), om(2, FEV26, 149999)]
    d = decider_cible(lignes, 2)
    attendu(d, branche='B2', voie='simple_precision', raison='cumul_sous_plafond', cumul_centimes=399999, en_cours=False,
            interet='reste_du', voie_changee=False)

def test_s3_cumul_egal_au_plafond_reste_simple():
    d = decider_cible([om(1, NOV25, 250000), om(2, FEV26, 150000)], 2)
    attendu(d, branche='B2', cumul_centimes=400000)

def test_s4_cumul_au_dela_rectificative_pour_les_deux_omissions_et_la_premiere_a_change():
    lignes = [om(1, NOV25, 250000), om(2, FEV26, 150001)]
    premiere, seconde = decider_cible(lignes, 1), decider_cible(lignes, 2)
    attendu(premiere, branche='B3', voie='rectificative', raison='cumul_au_dela', cumul_centimes=400001, voie_changee=True,
            cause_voie_changee='cumul', interet='reste_du')
    attendu(seconde, branche='B3', cumul_centimes=400001, voie_changee=False)

def test_s5_deux_exercices_ne_se_cumulent_jamais():
    mars25 = mois(2025, 3)
    d = decider_cible([om(1, mars25, 250000), om(2, mois(2025, 9), 250000)], 2)
    attendu(d, branche='B2', cumul_centimes=250000)
    temoin = decider_cible([om(1, mois(2025, 9), 250000), om(2, mois(2025, 10), 250000)], 2)
    attendu(temoin, branche='B3', cumul_centimes=500000)

def test_s6_une_annulee_ne_compte_pas():
    lignes = [om(1, NOV25, 300000), annulation(2, 1), om(3, FEV26, 150000)]
    attendu(decider_cible(lignes, 3), branche='B2', cumul_centimes=150000)

def test_s7_une_faite_en_voie_simple_compte_dans_le_cumul_alerte_et_n_est_pas_recalculee():
    lignes = [om(1, NOV25, 250000), faite(2, 1, 'simple'), om(3, FEV26, 150001)]
    cible = decider_cible(lignes, 3)
    attendu(cible, branche='B3', cumul_centimes=400001)
    assert cible.avertissements.count('faites_simple_au_dela') == 1
    deja = decider_cible(lignes, 1)
    assert deja.fait is True and deja.branche == '' and deja.faite['voie_suivie'] == 'simple'

def test_s7b_une_faite_en_voie_rectificative_ne_declenche_pas_l_alerte():
    lignes = [om(1, NOV25, 250000), faite(2, 1, 'rectificative'), om(3, FEV26, 150001)]
    d = decider_cible(lignes, 3)
    attendu(d, branche='B3')
    assert 'faites_simple_au_dela' not in d.avertissements

def test_s8_creditrice_sans_remboursement_credit_reste_suffisant_b6():
    d = decider_cible([om(1, JUIN26, 500000, '2026-08-20', None)], 1, [JUIN(), J_LIBRE()], jour='2026-08-20')
    attendu(d, branche='B6', voie='simple_sans_precision', raison='credit_libre', r='non', k='non', nature='creditrice',
            source_nature='registre', en_cours=False, p_d=mois(2026, 8), interet='peut_etre_du', mention=None)

def test_s9_credit_consomme_traite_en_debitrice_cumul_au_dela():
    lignes = [om(1, NOV25, 250000), om(2, JUIN26, 150001, '2026-08-20', None)]
    d = decider_cible(lignes, 2, [JUIN(), J_DEBIT()], jour='2026-08-20')
    attendu(d, branche='B3', mention='credit_consomme', k='oui', periode_consommation=mois(2026, 7), cumul_centimes=400001,
            s_centimes=150001, interet='peut_etre_du')
    assert rt.texte_tva(d).startswith('Lecture prudente du logiciel')

def test_s9b_meme_semis_au_plafond_exact():
    lignes = [om(1, NOV25, 250000), om(2, JUIN26, 150000, '2026-08-20', None)]
    d = decider_cible(lignes, 2, [JUIN(), J_DEBIT()], jour='2026-08-20')
    attendu(d, branche='B2', mention='credit_consomme', cumul_centimes=400000)

def test_s9c_credit_restant_sous_la_tva_omise_est_consomme():
    d = decider_cible([om(1, JUIN26, 300001, '2026-08-20', None)], 1, [JUIN(), J_RESTE()], jour='2026-08-20')
    attendu(d, branche='B2', mention='credit_consomme', k='oui', periode_consommation=mois(2026, 7))

def test_s9d_credit_restant_egal_a_la_tva_omise_n_est_pas_consomme():
    d = decider_cible([om(1, JUIN26, 300000, '2026-08-20', None)], 1, [JUIN(), J_RESTE()], jour='2026-08-20')
    attendu(d, branche='B6', k='non', mention=None)

def test_s9e_ca3_incoherente_la_clause_ligne_28_la_consomme():
    d = decider_cible([om(1, JUIN26, 100000, '2026-08-20', None)], 1, [JUIN(), J_INCOH()], jour='2026-08-20')
    attendu(d, branche='B2', mention='credit_consomme', k='oui')

def test_s10_remboursement_demande_b4_source_prudence():
    d = decider_cible([om(1, SEP26, 100, JOUR, None)], 1, [SEP_R(), OCT_D()])
    attendu(d, branche='B4', voie='rectificative', raison='remboursement', r='oui', periode_remboursement=SEP26)
    texte = rt.texte_tva(d)
    assert 'prudence ; § 250' in texte and 'DJC' not in texte and 'peut être dû' in texte and 'reste dû' not in texte

def test_s10b_remboursement_sur_une_periode_suivante():
    d = decider_cible([om(1, SEP26, 100, JOUR, None)], 1, [SEP_L(), OCT_R()])
    attendu(d, branche='B4', periode_remboursement=OCT26)

def test_s10c_remboursement_avant_l_origine_ne_compte_pas():
    d = decider_cible([om(1, SEP26, 100, JOUR, None)], 1, [AOU_R(), SEP_L(), OCT_L()])
    attendu(d, branche='B6', r='non', k='non')

def test_s10d_une_periode_manquante_dans_la_fenetre_donne_b5_avec_l_issue():
    d = decider_cible([om(1, JUIN26, 100000, '2026-09-20', None)], 1, [JUIN(), J_LIBRE()], jour='2026-09-20')
    attendu(d, branche='B5', voie='rectificative', raison='remboursement_inconnu', r='inconnu', periode_obstacle=mois(2026, 8))
    assert d.issue == {'type': 'saisir_ca3', 'debut': '2026-08-01', 'fin': '2026-08-31'}

def test_s10e_temoin_la_periode_manquante_saisie_donne_b6():
    d = decider_cible([om(1, JUIN26, 100000, '2026-09-20', None)], 1, [JUIN(), J_LIBRE(), AOU_L()], jour='2026-09-20')
    attendu(d, branche='B6')

def test_s10f_la_ligne_26_de_p_d_elle_meme_n_entre_pas_dans_la_fenetre_b9():
    d = decider_cible([om(1, SEP26, 100, '2026-10-15', None)], 1, [SEP_L(), OCT_R()], jour='2026-10-15')
    attendu(d, branche='B9', raison='periode_decouverte_deposee', r='non', k='non', depot_p_d='registre', p_d=OCT26)

def test_s11_ligne_26_non_saisie_n_est_pas_lue_zero():
    d = decider_cible([om(1, SEP26, 10000, JOUR, None)], 1, [SEP_AV(), OCT_L()])
    attendu(d, branche='B5', r='inconnu', nature='creditrice')

def test_s11b_ligne_26_non_saisie_loin_de_l_origine_suffit():
    d = decider_cible([om(1, JUIN26, 100000, '2026-09-20', None)], 1, [JUIN(), J_LIBRE(), AOU_N()], jour='2026-09-20')
    attendu(d, branche='B5', periode_obstacle=mois(2026, 8))

def test_s12_credit_insuffisant_traite_en_debitrice_interet_peut_etre_du():
    d = decider_cible([om(1, OCT26, 50000, JOUR, None)], 1, [OCT_300()])
    attendu(d, branche='B1', mention='credit_insuffisant', interet='peut_etre_du', s_centimes=50000, credit_centimes=30000)
    texte = rt.texte_tva(d)
    assert texte.startswith('Lecture prudente du logiciel') and 'peut être dû' in texte and 'reste dû' not in texte

def test_s12b_fenetre_de_consommation_vide_b6():
    d = decider_cible([om(1, OCT26, 10000, JOUR, None)], 1, [OCT_600()])
    attendu(d, branche='B6', k='non')

def test_s12d_plusieurs_omissions_sur_le_meme_credit_sont_additionnees():
    lignes = [om(1, OCT26, 40000, JOUR, None), om(2, OCT26, 30000, JOUR, None)]
    premiere, seconde = decider_cible(lignes, 1, [OCT_600()]), decider_cible(lignes, 2, [OCT_600()])
    attendu(premiere, branche='B1', mention='credit_insuffisant', s_centimes=70000, voie_changee=True,
            cause_voie_changee='credit')
    attendu(seconde, branche='B1', mention='credit_insuffisant', s_centimes=70000, voie_changee=False)

def test_s12e_temoin_la_premiere_annulee_la_seconde_reste_libre():
    lignes = [om(1, OCT26, 40000, JOUR, None), om(2, OCT26, 30000, JOUR, None), annulation(3, 1)]
    attendu(decider_cible(lignes, 2, [OCT_600()]), branche='B6', s_centimes=30000)

def test_s13_periode_de_decouverte_deja_deposee_b9():
    d = decider_cible([om(1, AOU26, 100000, '2026-10-05')], 1, [AOU_D(), OCT_D2()])
    attendu(d, branche='B9', voie='rectificative', raison='periode_decouverte_deposee', p_d=OCT26, depot_p_d='registre',
            en_cours=True)
    assert 'marquez « Fait »' in rt.texte_tva(d)

def test_s13t_temoin_sans_la_ca3_de_p_d_la_periode_precedente_n_est_pas_presumee():
    d = decider_cible([om(1, AOU26, 100000, '2026-10-05')], 1, [AOU_D()])
    attendu(d, branche='B1', p_d=OCT26, depot_p_d='non')

def test_s14_ca3_nulle_suit_les_debitrices_sans_mention():
    d = decider_cible([om(1, MAR26, 400001, JOUR, None)], 1, [MAR_0()])
    attendu(d, branche='B3', mention=None, nature='nulle', interet='peut_etre_du')

def test_s15_nature_inconnue_b8():
    d = decider_cible([om(1, SEP26, 10000, JOUR, 'ne_sait_pas')], 1)
    attendu(d, branche='B8', voie='rectificative', raison='nature_inconnue', nature='inconnue')
    assert d.issue == {'type': 'saisir_ca3', 'debut': '2026-09-01', 'fin': '2026-09-30'}

def test_s15b_le_registre_prime_sur_la_reponse_pour_la_fenetre_de_consommation():
    d = decider_cible([om(1, SEP26, 10000, JOUR, 'credit_libre')], 1, [OCT_D()])
    attendu(d, branche='B1', mention='credit_consomme', k='oui', periode_consommation=OCT26, source_nature='reponse')

def test_s15t_temoin_sans_la_ca3_d_octobre_la_reponse_libre_donne_b6():
    d = decider_cible([om(1, SEP26, 10000, JOUR, 'credit_libre')], 1)
    attendu(d, branche='B6', k='non')

def test_s16_le_registre_prime_sur_la_reponse_pour_la_ca3_d_origine():
    d = decider_cible([om(1, NOV25, 400001, JOUR, 'credit_libre')], 1, [NOV_D()])
    attendu(d, branche='B3', nature='debitrice', source_nature='registre', interet='reste_du')

def test_s17_repli_ligne_27_ca3_d_avant_le_lot_s6_b5():
    d = decider_cible([om(1, FEV26, 20000, JOUR, None)], 1, [FEV_AV()])
    attendu(d, branche='B5', nature='creditrice')

def test_s18_lmnp_trimestriel():
    lignes = [om(1, trimestre(2025, 2), 250000), om(2, trimestre(2025, 4), 150001)]
    d = decider_cible(lignes, 2, exercices=[L25, L26], periodicite='trimestrielle')
    attendu(d, branche='B3', p_d=trimestre(2026, 4), cumul_centimes=400001)

def test_s19_exercice_en_cours_jugé_sur_la_découverte_p_d_presumee_deposee():
    d = decider_cible([om(1, MAI26, 500000, '2026-06-20')], 1)
    attendu(d, branche='B9', raison='periode_decouverte_presumee', depot_p_d='presumee', en_cours=True, p_d=JUIN26)
    assert 'tient pour déposée' in rt.texte_tva(d)

def test_s19b_p_d_est_la_periode_precedente_du_jour_donc_non_presumee():
    d = decider_cible([om(1, MAI26, 500000, '2026-06-20')], 1, jour='2026-07-15')
    attendu(d, branche='B1', depot_p_d='non', p_d=JUIN26)

def test_s19c_deux_periodes_avant_le_jour_sont_presumees():
    d = decider_cible([om(1, MAI26, 500000, '2026-06-20')], 1, jour='2026-08-01')
    attendu(d, branche='B9', depot_p_d='presumee')

def test_s20_exercice_commencant_en_aout_exercice_lu_sur_la_fin_de_p_o():
    exercices = [exo('E24', '2024-08-01', '2025-07-31'), exo('E25', '2025-08-01', '2026-07-31'),
                 exo('E26', '2026-08-01', '2027-07-31')]
    lignes = [om(1, trimestre(2025, 3), 150001), om(2, trimestre(2025, 4), 250000)]
    d = decider_cible(lignes, 2, exercices=exercices, periodicite='trimestrielle')
    attendu(d, branche='B3', cumul_centimes=400001)
    assert (d.e_o['date_debut'], d.e_o['date_fin']) == ('2025-08-01', '2026-07-31')

    premiere = decider_cible(lignes, 1, exercices=exercices, periodicite='trimestrielle')
    assert (premiere.e_o['date_debut'], premiere.e_o['date_fin']) == ('2025-08-01', '2026-07-31')

def test_s22_contribuable_jamais_la_voie_simple():
    ctx = contexte()
    d = rt.decider(saisie(SEP26, 500000, sens='contribuable'), ctx, JOUR)
    attendu(d, branche='B0', voie='contribuable', interet='peut_etre_du')
    texte = rt.texte_tva(d)
    assert 'TVA déclarée en trop' in texte and 'ligne' not in texte.lower().replace('lignes', '')

@pytest.mark.parametrize('cumule, branche', [(399999, 'B2'), (400000, 'B2'), (400001, 'B3')])
def test_seuil_deux_omissions_du_meme_exercice_anterieur(cumule, branche):
    lignes = [om(1, NOV25, 250000), om(2, FEV26, cumule - 250000)]
    attendu(decider_cible(lignes, 2), branche=branche, cumul_centimes=cumule)

@pytest.mark.parametrize('cumule, branche', [(399999, 'B2'), (400000, 'B2'), (400001, 'B3')])
def test_seuil_une_seule_omission(cumule, branche):
    attendu(decider_cible([om(1, NOV25, cumule)], 1), branche=branche)

def test_exercice_en_cours_aucun_plafond():
    attendu(decider_cible([om(1, mois(2026, 9), 1_000_000_000)], 1), branche='B1')

@pytest.mark.parametrize('s, branche', [(60000, 'B6'), (60001, 'B1')])
def test_bord_du_credit_insuffisant(s, branche):
    attendu(decider_cible([om(1, OCT26, s, JOUR, None)], 1, [OCT_600()]), branche=branche)

def refus_de(d):
    assert d.refus is not None, d
    return d.refus[0]

def test_ordre_d6_avant_c3_montant_illisible_et_periodicite_vide():
    s = {'refus_lecture': ('D6', 'Base hors taxe : montant illisible')}
    assert refus_de(rt.decider(s, contexte(periodicite=None), JOUR)) == 'D6'
    assert refus_de(rt.decider(saisie(SEP26, 100, decouverte='2026-12-01'), contexte(periodicite=None, concernee=False), JOUR)) == 'D4'

def test_ordre_d8_avant_c4_periode_d_origine_non_declaree_et_aucun_exercice():
    s = saisie(mois(2031, 1), 100, decouverte='2031-01-15')
    d = rt.decider(s, contexte(), '2031-02-01')
    assert refus_de(d) == 'D8'

def test_ordre_d9_avant_c5_exercice_d_origine_archive():
    archive = exo('EX-ARCH', '2020-01-01', '2020-12-31')
    d = rt.decider(saisie(mois(2020, 5), 100, decouverte='2020-12-31'), contexte(exercices=[], archives=[archive]), JOUR)
    assert refus_de(d) == 'D9'
    assert d.refus[1] == rt.MODELE_EXERCICE_ARCHIVE % '31/05/2020'

def test_d10_exercice_de_decouverte_archive():
    archive = exo('EX-ARCH', '2026-07-01', '2027-06-30')
    d = rt.decider(saisie(mois(2026, 5), 100, decouverte='2026-08-01'), contexte(exercices=[EX25], archives=[archive]), JOUR)
    assert refus_de(d) == 'D10'

def test_d8b_p_o_finit_dans_p_d():
    d2 = rt.decider(saisie(('2026-10-01', '2026-11-14'), 100, decouverte='2026-11-15'), contexte(), '2026-11-15')
    assert refus_de(d2) == 'D8'

def test_d11_periode_qui_n_est_pas_une_periode_de_la_periodicite():
    d = rt.decider(saisie(('2026-09-05', '2026-09-20'), 100), contexte(), JOUR)
    assert refus_de(d) == 'D11'
    bornes_libres = ca3(9, ('2026-09-05', '2026-09-20'), 500, 1500, 0, 0, 1000, 0, 1000)
    assert rt.decider(saisie(('2026-09-05', '2026-09-20'), 100), contexte(ca3_lignes=[bornes_libres]), JOUR).refus is None

@pytest.mark.parametrize('kw, code', [
    (dict(archivee=True), 'C1'), (dict(concernee=False), 'C2'), (dict(periodicite=None), 'C3'),
    (dict(exercices=[EX24]), 'C4'), (dict(exercices=[EX25]), 'C5'),
    (dict(exercices=[EX25, EX26, exo('CHEV', '2026-05-01', '2026-12-31')]), 'C6')])
def test_les_conseils(kw, code):
    d = rt.decider(saisie(mois(2026, 5), 100, decouverte='2026-08-01'), contexte(**kw), JOUR)
    assert refus_de(d) == code
    issues = {'C1': 'societe_archivee', 'C2': 'fiche_assujetti', 'C3': 'fiche_periodicite', 'C4': 'exercice', 'C5': 'exercice',
              'C6': 'exercice'}
    assert d.refus[2]['type'] == issues[code]

def test_c4_sur_p_o_et_c5_sur_la_decouverte_temoin():
    ok = rt.decider(saisie(mois(2026, 5), 100, decouverte='2026-08-01', reponse='a_payer'), contexte(), JOUR)
    assert ok.refus is None and ok.branche

def test_d4_futur_temoin_aujourdhui_accepte():
    assert refus_de(rt.decider(saisie(SEP26, 100, decouverte='2026-11-13'), contexte(), JOUR)) == 'D4'
    assert rt.decider(saisie(SEP26, 100, decouverte=JOUR, reponse='a_payer'), contexte(), JOUR).refus is None

def test_question_q_a_puis_temoin_avec_reponse():
    q = rt.decider(saisie(SEP26, 100), contexte(), JOUR)
    assert q.question[0] == 'Q-a' and q.question[1] == 'Comment était la CA3 de septembre 2026 ?' and q.branche == ''
    assert q.question[2] == {'type': 'saisir_ca3', 'debut': '2026-09-01', 'fin': '2026-09-30'}
    assert rt.decider(saisie(SEP26, 100, reponse='a_payer'), contexte(), JOUR).branche == 'B1'
    assert rt.decider(saisie(SEP26, 100), contexte(ca3_lignes=[SEP_L()]), JOUR).question is None

def test_t_a24_les_gestes_de_contribuable_n_ont_besoin_ni_de_periodicite_ni_d_exercice_de_decouverte():
    d = rt.decider(saisie(SEP26, 100, sens='contribuable'), contexte(periodicite=None, exercices=[]), JOUR)
    assert d.branche == 'B0'
    assert refus_de(rt.decider(saisie(SEP26, 100, sens='contribuable'), contexte(concernee=False), JOUR)) == 'C2'

def test_doublon_et_ecart_de_tva():
    lignes = [om(1, SEP26, 10000, JOUR, 'a_payer')]
    nouveau = rt.decider(dict(saisie(SEP26, 10000, reponse='a_payer'), base_centimes=50000), contexte(lignes), JOUR)
    assert nouveau.doublon_id == 1
    autre = rt.decider(dict(saisie(SEP26, 10002, reponse='a_payer'), base_centimes=50000), contexte(lignes), JOUR)
    assert autre.doublon_id is None
    assert 'tva_ecart' in autre.avertissements and 'tva_ecart' not in nouveau.avertissements     

def test_t_a23_periode_contenant():
    pc = rt.periode_contenant
    assert pc('2026-11-15', 'mensuelle', None) == ('2026-11-01', '2026-11-30')
    assert pc('2026-11-12', 'trimestrielle', None) == ('2026-10-01', '2026-12-31')
    assert pc('2026-11-12', 'annuelle', EX26) == ('2026-07-01', '2027-06-30')
    assert pc('2026-10-01', 'trimestrielle', None) == ('2026-10-01', '2026-12-31')
    assert pc('2026-12-31', 'trimestrielle', None) == ('2026-10-01', '2026-12-31')
    assert pc('2027-01-01', 'trimestrielle', None) == ('2027-01-01', '2027-03-31')
    assert pc('2027-01-01', 'mensuelle', None) == ('2027-01-01', '2027-01-31')
    assert pc('2028-02-29', 'mensuelle', None) == ('2028-02-01', '2028-02-29')
    assert pc('2026-11-12', None, None) is None
    assert pc('2026-11-12', 'annuelle', None) is None

def test_t_a25_nature_origine_chaque_forme():
    n = rt.nature_origine
    assert n(ca3(1, SEP26, 0, 0, 0, 10, 0, 0, 0), None) == ('debitrice', 'registre')
    assert n(ca3(1, SEP26, 0, 0, 0, 0, 10, 0, 10), 'a_payer') == ('creditrice', 'registre')
    assert n(ca3(1, SEP26, 0, 0, 0, 0, None, None, 7), None) == ('creditrice', 'registre')
    assert n(ca3(1, SEP26, 0, 0, 0, 0, 0, 0, 0), 'credit_libre') == ('nulle', 'registre')
    assert n(None, 'a_payer') == ('debitrice', 'reponse')
    for reponse in ('credit_libre', 'credit_consomme', 'credit_rembourse'):
        assert n(None, reponse) == ('creditrice', 'reponse')
    assert n(None, 'ne_sait_pas') == ('inconnue', 'reponse') and n(None, None) == ('inconnue', 'reponse')

def test_t_a25_la_derniere_ligne_de_la_chaine_fait_foi_et_une_ca3_annulee_sort_du_registre():
    ancienne = ca3(1, SEP26, 0, 0, 0, 0, 10, 0, 10)
    rectifiee = ca3(2, SEP26, 0, 0, 0, 10, 0, 0, 0)
    assert [c['id'] for c in rt.ct.ca3_en_vigueur([ancienne, rectifiee])] == [2]
    annulee = ca3(3, SEP26, 0, 0, 0, 10, 0, 0, 0, annule_id=2)
    assert rt.ct.ca3_en_vigueur([ancienne, rectifiee, annulee]) == []
    d = decider_cible([om(1, SEP26, 100, JOUR, 'a_payer')], 1, [ancienne, rectifiee, annulee])
    assert d.source_nature == 'reponse' and d.nature == 'debitrice'

def test_t_a26_cumul_exercice():
    lignes = [om(1, NOV25, 100), om(2, NOV25, 200), annulation(3, 1), om(4, mois(2026, 9), 400), om(5, FEV26, 800),
              faite(6, 5), annulation(7, 6)]
    avec = rt.omissions_avec_statut(lignes)
    assert [(o['id'], o['statut']) for o in avec] == [(1, 'annulee'), (2, 'a_faire'), (4, 'a_faire'), (5, 'a_faire')]
    assert rt.cumul_exercice(avec, EX25, None) == 1000
    assert rt.cumul_exercice(avec, EX26, None) == 400
    assert rt.cumul_exercice(avec, EX25, {'id': None, 'periode_fin': NOV25[1], 'tva_centimes': 5}) == 1005
    assert rt.cumul_exercice(avec, EX25, {'id': 2, 'periode_fin': NOV25[1], 'tva_centimes': 200}) == 1000

def test_t_a27_euros_sans_centimes():
    e = rt.euros_sans_centimes
    assert e(123449) == '1' + NBSP + '234' + NBSP + '€' and e(123450) == '1' + NBSP + '235' + NBSP + '€'
    assert e(29) == '0' + NBSP + '€' and e(57) == '1' + NBSP + '€' and e(50) == '1' + NBSP + '€' and e(49) == '0' + NBSP + '€'
    assert e(-123450) == '-1' + NBSP + '235' + NBSP + '€' and e(0) == '0' + NBSP + '€'

def test_t_a28_fenetre_couverte_et_premiere_lacune():
    c = lambda i, p: ca3(i, p, 0, 0, 0, 0, 0, 0, 0)
    sep, oct_, nov = mois(2026, 9), mois(2026, 10), mois(2026, 11)
    assert rt.fenetre_couverte([], '2026-09-01', '2026-09-01') is True
    assert rt.fenetre_couverte([c(1, sep), c(2, oct_)], '2026-09-01', '2026-11-01') is True
    assert rt.premiere_lacune([c(1, sep), c(2, oct_)], '2026-09-01', '2026-11-01') is None
    assert rt.fenetre_couverte([c(1, sep), c(3, nov)], '2026-09-01', '2026-12-01') is False
    assert rt.premiere_lacune([c(1, sep), c(3, nov)], '2026-09-01', '2026-12-01') == oct_
    assert rt.fenetre_couverte([c(1, ('2026-09-01', '2026-10-15')), c(2, oct_)], '2026-09-01', '2026-11-01') is False
    assert rt.fenetre_couverte([c(1, ('2026-08-15', '2026-09-30'))], '2026-09-01', '2026-10-01') is False
    assert rt.fenetre_couverte([c(1, ('2026-09-01', '2026-10-15'))], '2026-09-01', '2026-10-01') is False
    assert rt.fenetre_couverte([c(1, ('2026-09-01', '2026-10-31'))], '2026-09-01', '2026-11-01') is True
    assert rt.premiere_lacune([], '2026-09-01', '2026-10-01') == sep
    annulee = c(3, nov)
    annulee['annule_id'] = 3
    assert rt.fenetre_couverte(rt.ct.ca3_en_vigueur([c(1, sep), c(2, oct_), annulee]), '2026-09-01', '2026-12-01') is False

def test_t_a29_credit_consomme_seul():
    p_o, p_d = SEP26, NOV26
    s = 100000
    k = lambda lignes, source='registre', rep=None, p_d=p_d, s=s: rt.credit_consomme(lignes, p_o, p_d, s, source, rep)
    assert k([]) == ('inconnu', OCT26)
    assert k([ca3(1, OCT26, 0, 0, 0, 5, 0, 0, 0)]) == ('oui', OCT26)
    assert k([ca3(1, OCT26, 0, 0, 0, 0, 999, 0, 999)])[0] == 'oui'
    assert k([ca3(1, OCT26, 0, 0, 0, 0, 1000, 0, 1000)]) == ('non', None)
    assert k([ca3(1, OCT26, 0, 0, 999999, 0, 1000, 0, 1000)]) == ('non', None)
    assert k([], 'reponse', 'credit_consomme') == ('oui', None) and k([], 'reponse', 'credit_libre') == ('non', None)
    assert k([ca3(1, OCT26, 0, 0, 0, 5, 0, 0, 0)], 'reponse', 'credit_libre')[0] == 'oui'
    assert k([], p_d=OCT26) == ('non', None)

def test_t_a30_depot_p_d():
    dp = rt.depot_p_d
    ex = [EX25, EX26]
    assert dp([], mois(2026, 11), '2026-11-12', 'mensuelle', ex) == 'non'
    assert dp([], mois(2026, 10), '2026-11-12', 'mensuelle', ex) == 'non'
    assert dp([], mois(2026, 9), '2026-11-12', 'mensuelle', ex) == 'presumee'
    assert dp([], trimestre(2026, 4), '2026-11-12', 'trimestrielle', [L26]) == 'non'
    assert dp([], trimestre(2026, 3), '2026-11-12', 'trimestrielle', [L26]) == 'non'
    assert dp([], trimestre(2026, 2), '2026-11-12', 'trimestrielle', [L26]) == 'presumee'
    assert dp([], trimestre(2026, 4), '2027-01-15', 'trimestrielle', [L26, exo('L27', '2027-01-01', '2027-12-31')]) == 'non'
    assert dp([], (EX26['date_debut'], EX26['date_fin']), '2026-11-12', 'annuelle', ex) == 'non'
    assert dp([], (EX25['date_debut'], EX25['date_fin']), '2026-11-12', 'annuelle', ex) == 'non'
    assert dp([], (EX24['date_debut'], EX24['date_fin']), '2026-11-12', 'annuelle', [EX24, EX25, EX26]) == 'presumee'
    assert dp([], (EX25['date_debut'], EX25['date_fin']), '2026-11-12', 'annuelle', [EX26]) == 'presumee'
    assert dp([ca3(1, mois(2026, 5), 0, 0, 0, 0, 0, 0, 0)], mois(2026, 5), '2026-11-12', 'mensuelle', ex) == 'registre'

def test_t_a31_tva_sur_le_meme_credit():
    avec = rt.omissions_avec_statut([om(1, OCT26, 100), om(2, OCT26, 200), om(3, SEP26, 400), om(4, OCT26, 800), annulation(5, 4),
                                     om(6, OCT26, 1600), faite(7, 6)])
    assert rt.tva_sur_le_meme_credit(avec, OCT26, None) == 300
    assert rt.tva_sur_le_meme_credit(avec, OCT26, {'id': None, 'periode_debut': OCT26[0], 'periode_fin': OCT26[1],
                                                   'tva_centimes': 5}) == 305
    assert rt.tva_sur_le_meme_credit(avec, OCT26, {'id': 2, 'periode_debut': OCT26[0], 'periode_fin': OCT26[1],
                                                   'tva_centimes': 200}) == 300

def test_t_a32_textes():
    s1 = decider_cible([om(1, mois(2026, 9), 500000)], 1)
    t1 = rt.texte_tva(s1)
    assert "reste dû" in t1 and 'Source : BOI-TVA-DECLA-20-20-20-10 § 240 et 245' in t1
    assert 'Au cadre « correspondance »' in t1 and 'recettes à 20 %' in t1
    s8 = decider_cible([om(1, JUIN26, 500000, '2026-08-20', None)], 1, [JUIN(), J_LIBRE()], jour='2026-08-20')
    t8 = rt.texte_tva(s8)
    assert 'reste prudent' in t8 and 'peut être dû' in t8 and 'reste dû' not in t8 and 'BOI-DJC-OA-20-10-30 § 55' in t8
    s9 = decider_cible([om(1, NOV25, 250000), om(2, JUIN26, 150001, '2026-08-20', None)], 2, [JUIN(), J_DEBIT()], jour='2026-08-20')
    t9 = rt.texte_tva(s9)
    assert t9.startswith('Lecture prudente du logiciel') and 'peut être dû' in t9 and 'reste dû' not in t9
    assert 'CA3 rectificative de juin 2026' in t9
    s2 = decider_cible([om(1, NOV25, 250000), om(2, FEV26, 149999)], 2)
    assert '3' + NBSP + '999,99' + NBSP + '€' in rt.texte_tva(s2)
    assert '4' + NBSP + '000,00' + NBSP + '€' in rt.texte_tva(s2)
    s14 = decider_cible([om(1, MAR26, 400001, JOUR, None)], 1, [MAR_0()])
    assert 'peut être dû' in rt.texte_tva(s14) and 'reste dû' not in rt.texte_tva(s14)
    assert rt.texte_tva(rt.decider({'refus_lecture': ('D6', 'x')}, contexte(), JOUR)) == ''

def test_texte_comptable_selon_l_etat_de_l_exercice_d_origine():
    clos = dict(EX25, etat='verrouille')
    d = decider_cible([om(1, FEV26, 100)], 1, exercices=[EX24, clos, EX26], textes={'EX-25': 'CORRECTION CPT-4b'})
    assert d.texte_comptable == rt.TEXTE_EXERCICE_CLOS + ' CORRECTION CPT-4b'
    assert 'en cours' not in d.texte_comptable and 'pas verrouillé' not in d.texte_comptable
    assert d.branche == 'B2'
    ouvert = decider_cible([om(1, FEV26, 100)], 1)
    assert ouvert.texte_comptable == rt.TEXTE_COMPTABLE_NON_VERROUILLE and ouvert.branche == 'B2'
    en_cours = decider_cible([om(1, mois(2026, 9), 100)], 1)
    assert en_cours.texte_comptable == rt.TEXTE_COMPTABLE_EN_COURS
    for etat in ('arrete', 'herite'):
        assert decider_cible([om(1, FEV26, 100)], 1, exercices=[EX24, dict(EX25, etat=etat), EX26],
                             textes={'EX-25': 'T'}).texte_comptable.startswith(rt.TEXTE_EXERCICE_CLOS)

def test_vue_liste_total_sans_centimes_et_blocs():
    ctx = contexte([om(1, NOV25, 123450), om(2, mois(2026, 9), 100), om(3, FEV26, 5), annulation(4, 3)])
    vue = rt.vue_liste(ctx, JOUR)
    assert vue['a_faire_centimes'] == 123550
    assert [b['exercice']['id_exercice'] for b in vue['blocs']] == ['EX-26', 'EX-25']
    assert vue['blocs'][0]['en_cours'] is True and vue['blocs'][1]['plafond_centimes'] == 400000
    assert vue['blocs'][1]['annulees'] == 1 and len(vue['blocs'][1]['lignes']) == 1
