# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html
import inspect
import json
import re
import sqlite3

import pytest

from db import ca3_deposees as tva
from db import schema
from services import controle_tva as ct
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import formulaires_rendus, lecture, sql
from tests.ec1a_outils import societe as semer_societe

SOC = 'SOC-S6'
NBSP = ' '
EX_CIVIL_2025 = {'date_debut': '2025-01-01', 'date_fin': '2025-12-31'}
T1, T2, T3, T4 = (('2025-01-01', '2025-03-31'), ('2025-04-01', '2025-06-30'), ('2025-07-01', '2025-09-30'),
                  ('2025-10-01', '2025-12-31'))
ANNEE_2025 = ('2025-01-01', '2025-12-31')
SEPT = ('l25', 'l26', 'laa', 'l15', 'l5b', 'l21', 'l2c')
MESSAGE_PAGE_PERIMEE = ("Une ou plusieurs lignes n'ont pas été envoyées : relisez la pièce, complétez ci-dessous la ou les lignes "
                        "restées vides, puis enregistrez.")

def ca3(ident, periode, l16, l23, l22, l25, l26, laa, l27, l28, l15=0, l5b=0, l21=0, l2c=0, annule_id=None):
    """Documentation retirée de la version publique."""
    return {'id': ident, 'id_societe': SOC, 'periode_debut': periode[0], 'periode_fin': periode[1], 'annule_id': annule_id,
            'tva_collectee_euros': l16, 'tva_deductible_euros': l23, 'credit_impute_euros': l22, 'credit_a_reporter_euros': l27,
            'net_a_payer_euros': l28, 'l25_euros': l25, 'l26_euros': l26, 'laa_euros': laa, 'l15_euros': l15, 'l5b_euros': l5b,
            'l21_euros': l21, 'l2c_euros': l2c}

def compta(ident, periode, centimes):
    """Documentation retirée de la version publique."""
    return {'id': ident, 'id_societe': SOC, 'periode_debut': periode[0], 'periode_fin': periode[1], 'annule_id': None,
            'collectee_centimes': max(centimes, 0), 'deductible_centimes': max(-centimes, 0)}

def prelevement(ident, periode, montant):
    return {'id': ident, 'id_societe': SOC, 'periode_debut': periode[0], 'periode_fin': periode[1],
            'montant_centimes': montant, 'annule_id': None}

def semis_s_a1():
    return [ca3(1, T1, 500, 200, 0, 0, 0, 0, 0, 300), ca3(2, T2, 100, 450, 0, 350, 200, 0, 150, 0),
            ca3(3, T3, 400, 250, 150, 0, 0, 0, 0, 150, l15=40), ca3(4, T4, 100, 380, 0, 280, 0, 80, 200, 0)]

COMPTA_S_A1 = (30000, -35000, 26000, -28000)
PRELEVE_S_A1 = (31200, None, 15000, None)

def controle_s_a1(compta_centimes=COMPTA_S_A1, lignes=None):
    lignes = lignes or semis_s_a1()
    comptas = [compta(i + 1, p, c) for i, (p, c) in enumerate(zip((T1, T2, T3, T4), compta_centimes))]
    prelevs = [prelevement(i + 1, p, m) for i, (p, m) in enumerate(zip((T1, T2, T3, T4), PRELEVE_S_A1)) if m]
    return ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', comptas, lignes, prelevs)

def controle_annuel(ligne, compta_centimes):
    """Documentation retirée de la version publique."""
    return ct.controle_exercice(EX_CIVIL_2025, 'annuelle', [compta(1, ANNEE_2025, compta_centimes)], [ligne], [])

def test_s6_formule_s_a1_chaque_trimestre_et_cumul_sans_les_formules_voisines():
    lignes = semis_s_a1()
    assert [ct.tva_deposee_centimes(c) for c in lignes] == [30000, -35000, 30000, -28000]
    cumul = controle_s_a1().cumul
    assert cumul.deposee.valeur == -3000
    assert cumul.net_a_payer.valeur == 45000
    assert [ct.net_a_payer_centimes(c) for c in lignes] == [30000, 0, 15000, 0]
    assert cumul.credit_impute_entrant == 0 and cumul.credit_a_reporter_sortant == 20000

def test_s6_formule_s_a1_c_moins_d_par_periode_et_cumul():
    controle = controle_s_a1()
    assert [p.deposee for p in controle.periodes] == [30000, -35000, 30000, -28000]
    assert [p.ecarts.comptabilisee_deposee for p in controle.periodes] == [0, 0, -4000, 0]
    assert controle.cumul.comptabilisee.valeur == -7000
    assert controle.cumul.ecarts.comptabilisee_deposee == -4000

def test_s6_formule_s_a2_faute_de_frappe_sur_la_ligne_25():
    """Documentation retirée de la version publique."""
    faute = ca3(2, T2, 100, 450, 0, 349, 200, 0, 150, 0)
    assert ct.tva_deposee_centimes(faute) == -34900
    controle = ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [compta(1, T2, -35000)], [faute], [])
    ligne = next(p for p in controle.periodes if p.debut == T2[0])
    assert ligne.ecarts.comptabilisee_deposee == -100
    assert ligne.ecart_arrondi is False and ligne.ecart_explique is False
    assert controle.ecart_rouge is True

def test_s6_formule_chaque_terme_compte_une_fois():
    """Documentation retirée de la version publique."""
    base = dict(net_a_payer_euros=100, l25_euros=30, credit_impute_euros=7, credit_a_reporter_euros=999, l26_euros=500, laa_euros=600)
    assert ct.tva_deposee_centimes(base) == (100 - 30 + 7) * 100
    assert ct.tva_deposee_centimes(dict(base, net_a_payer_euros=101)) == (101 - 30 + 7) * 100
    assert ct.tva_deposee_centimes(dict(base, l25_euros=31)) == (100 - 31 + 7) * 100
    assert ct.tva_deposee_centimes(dict(base, credit_impute_euros=8)) == (100 - 30 + 8) * 100
    assert ct.tva_deposee_centimes(dict(base, l26_euros=1, laa_euros=2, credit_a_reporter_euros=3)) == 7700
    assert ct.net_a_payer_centimes(base) == 10000

def pure_sans_l25(**autres):
    """Documentation retirée de la version publique."""
    ligne = {'id': 1, 'id_societe': SOC, 'periode_debut': T1[0], 'periode_fin': T1[1], 'annule_id': None,
             'tva_collectee_euros': 150, 'tva_deductible_euros': 80, 'credit_impute_euros': 4, 'credit_a_reporter_euros': 30,
             'net_a_payer_euros': 100}
    ligne.update(autres)
    return ligne

@pytest.mark.parametrize('sept', [{}, {c + '_euros': None for c in SEPT}])
def test_s6_repli_sans_ligne_25_utilise_la_ligne_27_et_le_dit(sept):
    ligne = pure_sans_l25(**sept)
    assert ct.repli_ligne_27(ligne) is True
    assert ct.tva_deposee_centimes(ligne) == (100 - 30 + 4) * 100
    controle = ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [compta(1, T1, 7400)], [ligne], [])
    assert controle.periodes[0].repli_ligne_27 is True and controle.periodes[0].repli_non_fiable is False
    assert controle.cumul.nombre_repli_ligne_27 == 1 and controle.cumul.nombre_repli_non_fiable == 0
    assert controle.cumul.motifs_repli == ['dont 1 déclaration de TVA sans ligne 25 : rectifiez-la pour saisir les lignes 25, 26 et AA']

def test_s6_repli_le_motif_s_accorde_au_nombre_de_ca3():
    """Documentation retirée de la version publique."""
    un = ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [compta(1, T1, 7400)], [pure_sans_l25()], [])
    assert un.cumul.motifs_repli == ['dont 1 déclaration de TVA sans ligne 25 : rectifiez-la pour saisir les lignes 25, 26 et AA']
    deux_lignes = [pure_sans_l25(), pure_sans_l25(id=2, periode_debut=T2[0], periode_fin=T2[1])]
    deux = ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [compta(1, T1, 7400), compta(2, T2, 7400)], deux_lignes, [])
    assert deux.cumul.nombre_repli_ligne_27 == 2
    assert deux.cumul.motifs_repli == ['dont 2 déclarations de TVA sans ligne 25 : rectifiez-les pour saisir les lignes 25, 26 et AA']

    mixte = ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [compta(1, T1, 7400), compta(2, T2, 7400)],
                                 [pure_sans_l25(), pure_sans_l25(id=2, periode_debut=T2[0], periode_fin=T2[1], l25_euros=30,
                                                                 l26_euros=0, laa_euros=0, l15_euros=0, l5b_euros=0, l21_euros=0,
                                                                 l2c_euros=0)], [])
    assert mixte.cumul.motifs_repli == ['dont 1 déclaration de TVA sans ligne 25 : rectifiez-la pour saisir les lignes 25, 26 et AA']

def test_s6_repli_temoin_la_meme_piece_rectifiee_donne_le_meme_montant_sans_repli():
    ligne = pure_sans_l25(l25_euros=30, l26_euros=0, laa_euros=0, l15_euros=0, l5b_euros=0, l21_euros=0, l2c_euros=0)
    assert ct.repli_ligne_27(ligne) is False
    assert ct.tva_deposee_centimes(ligne) == 7400
    controle = ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [compta(1, T1, 7400)], [ligne], [])
    assert controle.periodes[0].repli_ligne_27 is False and controle.cumul.nombre_repli_ligne_27 == 0
    assert controle.cumul.motifs_repli == []
    avec_remboursement = dict(ligne, l25_euros=50, l26_euros=20)
    assert ct.tva_deposee_centimes(avec_remboursement) == 7400 - 2000

def test_s6_repli_non_fiable_quand_l_identite_16_23_28_27_est_fausse():
    faux = pure_sans_l25(tva_deductible_euros=84)
    assert ct.repli_non_fiable(faux) is True
    juste = pure_sans_l25()
    assert ct.repli_non_fiable(juste) is False
    assert ct.repli_non_fiable(pure_sans_l25(l25_euros=30)) is False
    t2 = semis_s_a1()[1]
    assert t2['tva_collectee_euros'] - t2['tva_deductible_euros'] != t2['net_a_payer_euros'] - t2['credit_a_reporter_euros']
    assert ct.repli_non_fiable(t2) is False
    sans_16 = {k: v for k, v in pure_sans_l25().items() if k not in ('tva_collectee_euros', 'tva_deductible_euros')}
    assert ct.repli_non_fiable(sans_16) is False
    controle = ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [compta(1, T1, 7400)], [faux], [])
    assert controle.periodes[0].repli_non_fiable is True and controle.cumul.nombre_repli_non_fiable == 1
    assert controle.cumul.motifs_repli[-1] == 'dont 1 déclaration de TVA sans ligne 25 non fiable : rectifiez la pièce'
    ok = ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [compta(1, T1, 7400)], [juste], [])
    assert ok.cumul.nombre_repli_non_fiable == 0 and len(ok.cumul.motifs_repli) == 1

def test_s6_explique_s_a1_t3_la_ligne_15_explique_l_ecart_de_la_periode():
    controle = controle_s_a1()
    assert [p.ecart_explique for p in controle.periodes] == [False, False, True, False]
    assert [p.hors_periode for p in controle.periodes] == [0, 0, 4000, 0]
    assert controle.periodes[2].detail_hors_periode == [('15', 4000)]
    assert controle.cumul.ecart_explique is True and controle.cumul.hors_periode == 4000
    assert controle.cumul.ecart_arrondi is False
    assert controle.ecart_rouge is False

def test_s6_explique_s_a3_somme_seulement_pas_un_sous_ensemble():
    """Documentation retirée de la version publique."""
    ligne = ca3(1, ANNEE_2025, 440, 125, 0, 0, 0, 0, 0, 315, l15=40, l21=25)
    assert ct.tva_deposee_centimes(ligne) == 31500 and ct.ecart_hors_periode_centimes(ligne) == 1500
    controle = controle_annuel(ligne, 27500)
    periode = controle.periodes[0]
    assert periode.ecarts.comptabilisee_deposee == -4000
    assert periode.ecart_explique is False and periode.ecart_arrondi is False
    assert periode.detail_hors_periode == [('15', 4000), ('21', 2500)]
    assert controle.ecart_rouge is True

@pytest.mark.parametrize('compta_centimes, attendu', [
    (25960, True),
    (25890, False),
    (25900, False),
    (25901, True),
])
def test_s6_explique_s_a4_et_bord_du_seuil(compta_centimes, attendu):
    ligne = ca3(1, ANNEE_2025, 400, 250, 150, 0, 0, 0, 0, 150, l15=40)
    controle = controle_annuel(ligne, compta_centimes)
    assert controle.periodes[0].ecart_explique is attendu
    assert controle.cumul.ecart_explique is attendu
    assert controle.ecart_rouge is (not attendu)

@pytest.mark.parametrize('compta_centimes, attendu', [(26000, True), (23000, False), (30000, False)])
def test_s6_explique_s_a5_5b_et_2c_de_signes_opposes(compta_centimes, attendu):
    """Documentation retirée de la version publique."""
    ligne = ca3(1, ANNEE_2025, 400, 250, 150, 0, 0, 0, 0, 150, l5b=70, l2c=30)
    assert ct.ecart_hors_periode_centimes(ligne) == 4000
    controle = controle_annuel(ligne, compta_centimes)
    assert controle.periodes[0].ecart_explique is attendu

def test_s6_explique_jamais_pour_un_ecart_nul_meme_si_les_lignes_hors_periode_sont_non_nulles():
    """Documentation retirée de la version publique."""
    ligne = ca3(1, ANNEE_2025, 400, 250, 150, 0, 0, 0, 0, 150, l15=40)
    controle = controle_annuel(ligne, 30000)
    assert controle.periodes[0].ecarts.comptabilisee_deposee == 0
    assert controle.periodes[0].ecart_explique is False and controle.cumul.ecart_explique is False
    assert controle.ecart_rouge is False

def test_s6_explique_jamais_en_f2_pour_un_cumul_nul_avec_quatre_ca3_et_e_de_un_euro():
    """Documentation retirée de la version publique."""
    lignes = semis_s_a1()
    lignes[2] = ca3(3, T3, 400, 250, 150, 0, 0, 0, 0, 150, l15=1)
    controle = controle_s_a1((30000, -35000, 30000, -28000), lignes)
    assert controle.cumul.ecarts.comptabilisee_deposee == 0 and controle.cumul.hors_periode == 100
    assert controle.cumul.ecart_explique is False and all(p.ecart_explique is False for p in controle.periodes)

def test_s6_detail_des_lignes_hors_periode_une_ligne_par_ligne_non_nulle():
    ligne = ca3(1, ANNEE_2025, 400, 250, 150, 0, 0, 0, 0, 150, l15=1, l5b=70, l21=3, l2c=30)
    assert ct.detail_hors_periode([ligne]) == [('15', 100), ('5B', 7000), ('21', 300), ('2C', 3000)]
    assert ct.detail_hors_periode([ligne, dict(ligne, l15_euros=2, l21_euros=0)]) == [('15', 300), ('5B', 14000), ('21', 300),
                                                                                    ('2C', 6000)]
    assert ct.detail_hors_periode([ca3(1, T1, 1, 1, 0, 0, 0, 0, 0, 0)]) == []

def test_s6_explique_sans_les_quatre_lignes_saisies_rien_n_est_suppose():
    """Documentation retirée de la version publique."""
    ligne = ca3(1, ANNEE_2025, 400, 250, 150, 0, 0, 0, 0, 150, l15=40)
    ligne['l2c_euros'] = None
    assert ct.ecart_hors_periode_centimes(ligne) is None
    controle = controle_annuel(ligne, 26000)
    assert controle.periodes[0].ecart_explique is False and controle.cumul.ecart_explique is False
    assert controle.cumul.hors_periode is None

def test_s6_f2_jamais_explique_si_une_periode_est_rouge_et_une_periode_expliquee_ne_rend_pas_f2_rouge():

    controle = controle_s_a1((30500, -35000, 25500, -28000))
    assert [p.ecarts.comptabilisee_deposee for p in controle.periodes] == [500, 0, -4500, 0]
    assert controle.cumul.ecarts.comptabilisee_deposee == -4000
    assert controle.cumul.ecart_explique is False and controle.cumul.ecart_arrondi is False
    assert controle.ecart_rouge is True
    temoin = controle_s_a1()
    assert temoin.cumul.ecart_explique is True and temoin.ecart_rouge is False

def test_s6_f2_m3_l_explication_passe_avant_l_arrondi_quand_une_periode_est_expliquee():
    """Documentation retirée de la version publique."""
    lignes = semis_s_a1()
    lignes[2] = ca3(3, T3, 400, 250, 150, 0, 0, 0, 0, 150, l15=1)
    controle = controle_s_a1((30000, -35000, 29900, -28000), lignes)
    assert controle.periodes[2].ecarts.comptabilisee_deposee == -100 and controle.periodes[2].ecart_explique is True
    assert controle.cumul.ecarts.comptabilisee_deposee == -100
    assert controle.cumul.ecart_explique is True and controle.cumul.ecart_arrondi is False

def test_s6_f2_m3_bis_sans_periode_expliquee_l_arrondi_passe_avant_l_explication():
    """Documentation retirée de la version publique."""
    lignes = semis_s_a1()
    lignes[2] = ca3(3, T3, 400, 250, 150, 0, 0, 0, 0, 150, l15=1)
    controle = controle_s_a1((30000, -35000, 29950, -28000), lignes)
    assert controle.periodes[2].ecarts.comptabilisee_deposee == -50
    assert controle.periodes[2].ecart_arrondi is True and controle.periodes[2].ecart_explique is False
    assert controle.cumul.ecart_arrondi is True and controle.cumul.ecart_explique is False

def test_s6_f2_seuil_de_l_explication_est_un_euro_par_ca3_et_non_un_euro_en_tout():
    """Documentation retirée de la version publique."""
    controle = controle_s_a1((30050, -35000, 26000, -27950))
    assert [p.ecarts.comptabilisee_deposee for p in controle.periodes] == [50, 0, -4000, 50]
    assert [p.ecart_arrondi for p in controle.periodes] == [True, False, False, True]
    assert [p.ecart_explique for p in controle.periodes] == [False, False, True, False]
    assert controle.cumul.ecarts.comptabilisee_deposee == -3900 and controle.cumul.hors_periode == 4000
    assert controle.cumul.nombre_ca3 == 4
    assert controle.cumul.ecart_explique is True and controle.cumul.ecart_arrondi is False
    assert controle.ecart_rouge is False

    assert ct.ecart_est_explique(-3900, 4000, 4) is True and ct.ecart_est_explique(-3900, 4000, 1) is False
    assert ct.ecart_est_explique(-3701, 4000, 3) is True and ct.ecart_est_explique(-3700, 4000, 3) is False

def test_s6_page_f2_seuil_de_l_explication_est_un_euro_par_ca3(base, app_test):
    semer_s_a1(base, (30050, -35000, 26000, -27950))
    page = ecran(app_test)
    assert [etat(page, 'p%d-ecart-comptabilisee-deposee' % k)[0] for k in (1, 2, 3, 4)] == ['arrondi', 'egal', 'explique', 'arrondi']
    assert etat(page, 'ecart-comptabilisee-deposee')[0] == 'explique'
    assert 'data-testid="tva-seuil-arrondi"' not in page

RESERVE_EXPLIQUE = 'explication non vérifiable par période : contrôlez chaque déclaration de TVA'

def controle_s_a1_compta_annuelle(compta_annuelle=-7000):
    """Documentation retirée de la version publique."""
    return ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [compta(1, ANNEE_2025, compta_annuelle)], semis_s_a1(), [])

def test_s6_f2_explique_non_verifiable_par_periode_garde_son_etat_et_porte_la_reserve():
    """Documentation retirée de la version publique."""
    controle = controle_s_a1_compta_annuelle()
    assert [p.ecarts.comptabilisee_deposee for p in controle.periodes] == [None] * 4
    assert controle.cumul.ecarts.comptabilisee_deposee == -4000 and controle.cumul.hors_periode == 4000
    assert controle.cumul.ecart_explique is True and controle.cumul.explique_non_verifiable is True
    assert controle.cumul.arrondi_non_verifiable is False and controle.ecart_rouge is False
    verifie = controle_s_a1()
    assert verifie.cumul.ecart_explique is True and verifie.cumul.explique_non_verifiable is False

def test_s6_f2_la_reserve_n_existe_que_pour_un_explique():
    """Documentation retirée de la version publique."""
    rouge = controle_s_a1_compta_annuelle(-7500)
    assert rouge.cumul.ecart_explique is False and rouge.cumul.explique_non_verifiable is False and rouge.ecart_rouge is True
    egal = controle_s_a1_compta_annuelle(-3000)
    assert egal.cumul.ecarts.comptabilisee_deposee == 0 and egal.cumul.explique_non_verifiable is False
    arrondi = controle_s_a1_compta_annuelle(-3050)
    assert arrondi.cumul.ecart_arrondi is True and arrondi.cumul.explique_non_verifiable is False
    assert arrondi.cumul.arrondi_non_verifiable is True

def semer_ca3_s_a1_sql(db):
    for c in semis_s_a1():
        semer_ca3_sql(db, (c['periode_debut'], c['periode_fin']), c['tva_collectee_euros'], c['tva_deductible_euros'],
                      c['credit_impute_euros'], c['l25_euros'], c['l26_euros'], c['laa_euros'], c['credit_a_reporter_euros'],
                      c['net_a_payer_euros'], c['l15_euros'], c['l5b_euros'], c['l21_euros'], c['l2c_euros'])

def test_s6_page_f2_explique_non_verifiable_dit_la_reserve_et_garde_data_etat_explique(base, app_test):
    semer_ca3_s_a1_sql(base)
    semer_compta_sql(base, ANNEE_2025, -7000)
    page = ecran(app_test)
    statut, texte = etat(page, 'ecart-comptabilisee-deposee')
    assert statut == 'explique' and 'lignes hors période de la déclaration de TVA' in texte and '40,00' in texte
    assert texte.count(RESERVE_EXPLIQUE) == 1
    assert page.count(RESERVE_EXPLIQUE) == 1

def test_s6_page_f2_explique_verifie_par_periode_sans_la_reserve(base, app_test):
    semer_s_a1(base)
    page = ecran(app_test)
    statut, texte = etat(page, 'ecart-comptabilisee-deposee')
    assert statut == 'explique' and 'R-095' in texte
    assert 'non vérifiable par période' not in page

def test_s6_f2_lignes_hors_periode_qui_se_compensent_e_nul_l_arrondi_reste_un_arrondi():
    """Documentation retirée de la version publique."""
    lignes = semis_s_a1()
    lignes[0] = ca3(1, T1, 500, 201, 0, 0, 0, 0, 0, 300, l21=1)
    lignes[2] = ca3(3, T3, 400, 250, 150, 0, 0, 0, 0, 150, l15=1)
    controle = controle_s_a1((30050, -35000, 29900, -28000), lignes)
    assert [p.ecarts.comptabilisee_deposee for p in controle.periodes] == [50, 0, -100, 0]
    assert [p.ecart_explique for p in controle.periodes] == [False, False, True, False]
    assert controle.periodes[0].ecart_arrondi is True
    assert controle.cumul.hors_periode == 0 and controle.cumul.ecarts.comptabilisee_deposee == -50
    assert controle.cumul.ecart_arrondi is True and controle.cumul.ecart_explique is False

def test_s6_incoherences_s_a1_aucune_sur_les_quatre_pieces_alors_que_l_identite_livree_est_fausse_sur_deux():
    lignes = semis_s_a1()
    assert [tva.incoherences_ca3(c) for c in lignes] == [[], [], [], []]
    assert [c['tva_collectee_euros'] - c['tva_deductible_euros'] == c['net_a_payer_euros'] - c['credit_a_reporter_euros']
            for c in lignes] == [True, False, True, False]

def test_s6_incoherences_s_a2_deux_messages_distincts():
    messages = tva.incoherences_ca3(ca3(2, T2, 100, 450, 0, 349, 200, 0, 150, 0))
    assert messages == [tva.MESSAGE_INCOHERENCE_L25, tva.MESSAGE_INCOHERENCE_L27]
    assert 'vérifiez les lignes 16, 23, 25 et 28' in messages[0]
    assert messages[1] == "La ligne 27 ne correspond pas aux lignes 25, 26 et AA saisies : vérifiez la pièce."
    assert '=' not in messages[1] and '-' not in messages[1]

def test_s6_incoherences_i1_la_ligne_25_et_la_ligne_28_ne_sont_pas_toutes_deux_non_nulles():
    ligne = ca3(1, T1, 100, 100, 0, 10, 0, 0, 10, 10)
    assert tva.incoherences_ca3(ligne) == [tva.MESSAGE_INCOHERENCE_L25]
    assert tva.incoherences_ca3(dict(ligne, l25_euros=0, net_a_payer_euros=10, tva_collectee_euros=110,
                                     credit_a_reporter_euros=0)) == []

def test_s6_incoherences_i1_sensible_a_chacune_des_quatre_lignes():
    juste = ca3(1, T1, 500, 200, 0, 0, 0, 0, 0, 300)
    assert tva.incoherences_ca3(juste) == []
    for cle in ('tva_collectee_euros', 'tva_deductible_euros', 'net_a_payer_euros'):
        assert tva.incoherences_ca3(dict(juste, **{cle: juste[cle] + 1}))[0] == tva.MESSAGE_INCOHERENCE_L25, cle
    credit = ca3(1, T1, 100, 450, 0, 350, 0, 0, 350, 0)
    assert tva.incoherences_ca3(credit) == []
    assert tva.incoherences_ca3(dict(credit, l25_euros=351))[0] == tva.MESSAGE_INCOHERENCE_L25

def test_s6_incoherences_i2_seulement_si_les_lignes_26_et_aa_sont_saisies():
    credit = ca3(1, T1, 100, 450, 0, 350, 200, 0, 999, 0)
    assert tva.incoherences_ca3(credit) == [tva.MESSAGE_INCOHERENCE_L27]
    assert tva.incoherences_ca3(dict(credit, l26_euros=None)) == []
    assert tva.incoherences_ca3(dict(credit, laa_euros=None)) == []
    assert tva.incoherences_ca3(dict(credit, credit_a_reporter_euros=150)) == []
    assert tva.incoherences_ca3(dict(credit, l26_euros=0, laa_euros=80, credit_a_reporter_euros=270)) == []

def test_s6_incoherences_sans_ligne_25_l_identite_livree_et_la_phrase_qui_demande_de_rectifier():
    ligne = pure_sans_l25(tva_deductible_euros=84)
    assert tva.incoherences_ca3(ligne) == [tva.MESSAGE_INCOHERENCE_CA3 + tva.SUITE_INCOHERENCE_SANS_L25]
    assert tva.SUITE_INCOHERENCE_SANS_L25.strip().startswith('Si un remboursement (ligne 26) ou un transfert (AA)')
    assert tva.incoherences_ca3(pure_sans_l25()) == []
    assert tva.ca3_incoherente(ligne) is True and tva.ca3_incoherente(pure_sans_l25()) is False

@pytest.fixture
def base(db_test):
    semer_societe(db_test, SOC, regime_2026='2065-IS')
    sql(db_test, "UPDATE societes SET assujetti_tva = 1 WHERE id_societe = ?", (SOC,))
    semer_exercice(db_test, '2025-01-01', '2025-12-31', statut='ouvert', id_societe=SOC)
    semer_exercice(db_test, '2026-01-01', '2026-12-31', statut='ouvert', id_societe=SOC)
    sql(db_test, "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_periodicite', 'trimestrielle', ?)", (SOC,))
    return db_test

EX_2025 = 'EX-%s-2025-01-01' % SOC

def champs(debut='2026-01-01', fin='2026-03-31', **autres):
    """Documentation retirée de la version publique."""
    valeurs = dict(periode_debut=debut, periode_fin=fin, tva_collectee='300', tva_deductible='52', credit_impute='0',
                   net_a_payer='248', credit_a_reporter='0', date_depot='2026-04-20', reference='REF-S6',
                   **{cle: '0' for cle in SEPT})
    valeurs.update(autres)
    return valeurs

DISTINCTES = dict(l25='11', l26='22', laa='33', l15='44', l5b='55', l21='66', l2c='77')

def ecrire(db, fonction, *args, **kwargs):
    conn = lecture(db)
    try:
        resultat = fonction(conn, *args, **kwargs)
        conn.commit()
        return resultat
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def sept_colonnes(db, ident):
    return sql(db, "SELECT l25_euros, l26_euros, laa_euros, l15_euros, l5b_euros, l21_euros, l2c_euros FROM ca3_deposees "
                   "WHERE id = ?", (ident,))[0]

def corps(reponse):
    return reponse.get_data(as_text=True)

def semer_ca3_sql(db, periode, l16, l23, l22, l25, l26, laa, l27, l28, l15=0, l5b=0, l21=0, l2c=0):
    """Documentation retirée de la version publique."""
    sql(db, "INSERT INTO ca3_deposees (id_societe, periode_debut, periode_fin, tva_collectee_euros, tva_deductible_euros, "
            "credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, date_depot, reference, l25_euros, l26_euros, "
            "laa_euros, l15_euros, l5b_euros, l21_euros, l2c_euros) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'semis', ?, ?, ?, ?, ?, ?, ?)",
        (SOC, periode[0], periode[1], l16, l23, l22, l28, l27, periode[1], l25, l26, laa, l15, l5b, l21, l2c))

def semer_compta_sql(db, periode, centimes):
    sql(db, "INSERT INTO tva_comptabilisee (id_societe, periode_debut, periode_fin, collectee_centimes, deductible_centimes, "
            "origine) VALUES (?, ?, ?, ?, ?, 'semis')", (SOC, periode[0], periode[1], max(centimes, 0), max(-centimes, 0)))

def semer_prelevement_sql(db, periode, montant):
    sql(db, "INSERT INTO tva_prelevements (id_societe, date_prelevement, montant_centimes, periode_debut, periode_fin) "
            "VALUES (?, ?, ?, ?, ?)", (SOC, periode[1], montant, periode[0], periode[1]))

def semer_s_a1(db, compta_centimes=COMPTA_S_A1):
    for c in semis_s_a1():
        semer_ca3_sql(db, (c['periode_debut'], c['periode_fin']), c['tva_collectee_euros'], c['tva_deductible_euros'],
                      c['credit_impute_euros'], c['l25_euros'], c['l26_euros'], c['laa_euros'], c['credit_a_reporter_euros'],
                      c['net_a_payer_euros'], c['l15_euros'], c['l5b_euros'], c['l21_euros'], c['l2c_euros'])
    for p, m in zip((T1, T2, T3, T4), compta_centimes):
        semer_compta_sql(db, p, m)
    for p, m in zip((T1, T2, T3, T4), PRELEVE_S_A1):
        if m:
            semer_prelevement_sql(db, p, m)

def ecran(client, exercice=EX_2025):
    return corps(client.get('/tva/controle?societe=%s&exercice=%s' % (SOC, exercice)))

def etat(page, testid):
    """Documentation retirée de la version publique."""
    trouve = re.search(r'<span[^>]*data-testid="%s"[^>]*>(.*?)</span>' % re.escape(testid), page, re.S)
    assert trouve, testid
    genre = re.search(r'data-etat="([a-z_]+)"', trouve.group(0))
    assert genre, testid
    return genre.group(1), re.sub(r'\s+', ' ', trouve.group(1)).strip()

def test_s6_page_s_a1_etats_de_c_moins_d_deposee_et_net_sur_la_page_rendue(base, app_test):
    semer_s_a1(base)
    page = ecran(app_test)
    assert [etat(page, 'p%d-ecart-comptabilisee-deposee' % k)[0] for k in (1, 2, 3, 4)] == ['egal', 'egal', 'explique', 'egal']
    assert etat(page, 'ecart-comptabilisee-deposee')[0] == 'explique'
    texte = etat(page, 'ecart-comptabilisee-deposee')[1]
    assert 'lignes hors période de la déclaration de TVA' in texte and 'R-095' in texte and '40,00' in texte
    assert 'qui garde son écart en rouge' in texte
    assert [etat(page, 'p%d-deposee' % k)[1] for k in (1, 2, 3, 4)] == ['300,00' + NBSP + '€', '-350,00' + NBSP + '€',
                                                                       '300,00' + NBSP + '€', '-280,00' + NBSP + '€']
    assert etat(page, 'cumul-deposee')[1] == '-30,00' + NBSP + '€'
    assert [etat(page, 'p%d-net-a-payer' % k)[1] for k in (1, 2, 3, 4)] == ['300,00' + NBSP + '€', '0,00' + NBSP + '€',
                                                                           '150,00' + NBSP + '€', '0,00' + NBSP + '€']
    assert etat(page, 'cumul-net-a-payer')[1] == '450,00' + NBSP + '€'
    assert 'data-testid="motif-repli-ligne-27"' not in page and 'tva-seuil-arrondi' not in page

    assert etat(page, 'p1-ecart-net-prelevee') == ('ecart', '-12,00' + NBSP + '€')
    assert [etat(page, 'p%d-ecart-net-prelevee' % k)[0] for k in (2, 3, 4)] == ['egal', 'egal', 'egal']
    assert 'taxes assimilées' not in page and 'ligne 29' not in page

def test_s6_page_une_periode_rouge_garde_la_mention_des_lignes_hors_periode(base, app_test):
    semer_ca3_sql(base, ANNEE_2025, 440, 125, 0, 0, 0, 0, 0, 315, l15=40, l21=25)
    semer_compta_sql(base, ANNEE_2025, 27500)
    sql(base, "UPDATE parametres SET valeur = 'annuelle' WHERE cle = 'tva_periodicite'")
    page = ecran(app_test)
    assert etat(page, 'p1-ecart-comptabilisee-deposee') == ('ecart', '-40,00' + NBSP + '€')
    trouve = re.search(r'data-testid="p1-ecart-comptabilisee-deposee-hors-periode">(.*?)</small>', page, re.S)
    assert trouve, 'mention des lignes hors période absente'
    mention = trouve.group(1)
    assert 'la déclaration de TVA porte des lignes hors période' in mention and '15 : 40,00' in mention and '21 : 25,00' in mention
    assert 'vérifiez' in mention
    assert etat(page, 'ecart-comptabilisee-deposee')[0] == 'ecart'
    assert 'data-testid="tva-seuil-arrondi"' in page

def test_s6_page_repli_motif_dans_la_cellule_de_la_deposee_et_non_fiable(base, app_test):
    semer_ca3_sql(base, T1, 150, 84, 4, None, None, None, 30, 100, None, None, None, None)
    semer_compta_sql(base, T1, 7400)
    page = ecran(app_test)
    assert 'dont 1 déclaration de TVA sans ligne 25 : rectifiez-la pour saisir les lignes 25, 26 et AA' in page
    assert 'rectifiez-les' not in page
    assert 'dont 1 déclaration de TVA sans ligne 25 non fiable : rectifiez la pièce' in page
    trouve = re.search(r'data-testid="p1-repli-ligne-27">(.*?)</div>', page, re.S)
    assert trouve, 'cellule du repli absente'
    cellule = trouve.group(1)
    assert 'ligne 25 non saisie : calculée avec la ligne 27' in cellule and 'non fiable : rectifiez la pièce' in cellule
    assert etat(page, 'p1-deposee')[1] == '74,00' + NBSP + '€'

def lien_liste_ca3(page):
    """Documentation retirée de la version publique."""
    return [(h, re.sub(r'\s+', ' ', t).strip()) for h, t in re.findall(
        r'<a[^>]*href="([^"]*)"[^>]*data-testid="lien-ca3-repli"[^>]*>(.*?)</a>', page, re.S)]

def test_s6_page_repli_deux_ca3_pluriel_et_lien_vers_la_liste_des_ca3_de_la_societe(base, app_test):
    """Documentation retirée de la version publique."""
    semer_ca3_sql(base, T1, 150, 80, 4, None, None, None, 30, 100, None, None, None, None)
    semer_ca3_sql(base, T2, 150, 80, 4, None, None, None, 30, 100, None, None, None, None)
    semer_compta_sql(base, T1, 7400)
    semer_compta_sql(base, T2, 7400)
    page = ecran(app_test)
    assert 'dont 2 déclarations de TVA sans ligne 25 : rectifiez-les pour saisir les lignes 25, 26 et AA' in page
    assert 'rectifiez-la ' not in page
    liens = lien_liste_ca3(page)

    from urllib.parse import parse_qs, urlsplit
    assert [t for _h, t in liens] == ['Voir les déclarations de TVA de la société'] and len(liens) == 1
    adresse = urlsplit(html.unescape(liens[0][0]))

    assert (adresse.scheme, adresse.netloc, adresse.fragment) == ('', '', '')
    assert adresse.path == '/tva/ca3' and parse_qs(adresse.query, keep_blank_values=True) == {'societe': [SOC], 'exercice': [EX_2025]}
    liens = [(html.unescape(liens[0][0]), liens[0][1])]
    liste = corps(app_test.get(liens[0][0]))
    assert liste.count('data-testid="ligne-ca3"') == 2 and liste.count('>Rectifier</a>') == 2

def test_s6_page_sans_repli_aucun_lien_vers_la_liste_des_ca3(base, app_test):
    semer_s_a1(base)
    assert 'lien-ca3-repli' not in ecran(app_test)

def test_s6_page_repli_fiable_ne_dit_pas_non_fiable(base, app_test):
    semer_ca3_sql(base, T1, 150, 80, 4, None, None, None, 30, 100, None, None, None, None)
    semer_compta_sql(base, T1, 7400)
    page = ecran(app_test)
    assert 'data-testid="p1-repli-ligne-27"' in page and 'non fiable' not in page

def test_s6_arrondi_texte_gris_complet_et_pas_de_paragraphe_sans_rouge(base, app_test):
    semer_ca3_sql(base, T1, 500, 200, 0, 0, 0, 0, 0, 300)
    semer_compta_sql(base, T1, 30050)
    page = ecran(app_test)
    assert etat(page, 'p1-ecart-comptabilisee-deposee')[0] == 'arrondi'
    assert "écart d'arrondi (658/758, R-008) — moins de 1 € par déclaration de TVA : seuil du logiciel (R-096)" in etat(
        page, 'p1-ecart-comptabilisee-deposee')[1]
    assert 'data-testid="tva-seuil-arrondi"' not in page
    assert page.count('R-008') == page.count('(658/758, R-008)')

def test_s6_arrondi_paragraphe_du_seuil_present_pour_un_rouge_de_f1_et_pour_un_rouge_de_f2_seul(base, app_test):
    semer_ca3_sql(base, T1, 500, 200, 0, 0, 0, 0, 0, 300)
    semer_compta_sql(base, T1, 30200)
    page = ecran(app_test)
    assert etat(page, 'p1-ecart-comptabilisee-deposee')[0] == 'ecart'
    trouve = re.search(r'data-testid="tva-seuil-arrondi">(.*?)</p>', page, re.S)
    assert trouve, 'paragraphe du seuil absent'
    texte = trouve.group(1)
    assert texte == ("Au-delà de 1 € par déclaration de TVA (seuil du logiciel, R-096), l'écart est affiché comme une erreur. Une déclaration de TVA à plusieurs "
                     "taux ou plusieurs lignes de déduction peut le dépasser par ses seuls arrondis (0,50 € au plus par ligne) : "
                     "vérifiez les arrondis avant de chercher une erreur.")

def test_s6_arrondi_paragraphe_present_quand_seul_le_cumul_est_rouge(base, app_test):
    """Documentation retirée de la version publique."""
    for periode in (T1, T2, T3, T4):
        semer_ca3_sql(base, periode, 500, 200, 0, 0, 0, 0, 0, 300)
    semer_compta_sql(base, ANNEE_2025, 100000)
    page = ecran(app_test)
    assert etat(page, 'ecart-comptabilisee-deposee')[0] == 'ecart'

    assert 'data-testid="tva-periodes"' not in page and 'p1-ecart-comptabilisee-deposee' not in page
    assert page.count('data-etat="ecart"') == 1
    assert 'data-testid="tva-seuil-arrondi"' in page

def test_s6_saisie_chaque_colonne_recoit_sa_propre_ligne(base):
    ident = ecrire(base, tva.saisir_ca3, SOC, champs(**DISTINCTES))
    assert sept_colonnes(base, ident) == (11, 22, 33, 44, 55, 66, 77)

@pytest.mark.parametrize('cle, nom', tva.LIGNES_CA3)
@pytest.mark.parametrize('mauvaise', ['1,5', '-3', 'abc', '', '  ', '1.5', '−3'])
def test_s6_saisie_refus_nomme_la_ligne(base, cle, nom, mauvaise):
    with pytest.raises(tva.TvaSaisieInvalide, match=re.escape(nom) + ' : montant en euros entiers attendu'):
        ecrire(base, tva.saisir_ca3, SOC, champs(**{cle: mauvaise}))
    assert sql(base, "SELECT COUNT(*) FROM ca3_deposees") == [(0,)]

@pytest.mark.parametrize('cle', SEPT)
def test_s6_saisie_cle_absente_ecrit_null_et_les_autres_gardent_leur_valeur(base, cle):
    donnees = champs(**DISTINCTES)
    del donnees[cle]
    ident = ecrire(base, tva.saisir_ca3, SOC, donnees)
    attendu = [int(DISTINCTES[c]) if c != cle else None for c in SEPT]
    assert list(sept_colonnes(base, ident)) == attendu

def test_s6_saisie_les_valeurs_limites_et_les_espaces(base):
    ident = ecrire(base, tva.saisir_ca3, SOC, champs(l25=' 1 234 €', l26='0', laa='999999999'))
    assert sept_colonnes(base, ident)[:3] == (1234, 0, 999999999)
    with pytest.raises(tva.TvaSaisieInvalide):
        ecrire(base, tva.saisir_ca3, SOC, champs(debut='2026-04-01', fin='2026-06-30', l25='1000000000'))

def test_s6_saisie_journal_apres_contient_les_sept_lignes(base):
    ident = ecrire(base, tva.saisir_ca3, SOC, champs(**DISTINCTES))
    apres = json.loads(sql(base, "SELECT detail_apres FROM journal_audit WHERE entite_type = 'ca3_deposees' AND entite_id = ?",
                           (str(ident),))[0][0])
    assert [apres[c + '_euros'] for c in SEPT] == [11, 22, 33, 44, 55, 66, 77]

def test_s6_annulation_copie_les_sept_colonnes_et_le_journal_les_contient(base):
    ident = ecrire(base, tva.saisir_ca3, SOC, champs(**DISTINCTES))
    annulation = ecrire(base, tva.annuler_ca3, SOC, ident, 'mauvaise période')
    assert sept_colonnes(base, annulation) == (11, 22, 33, 44, 55, 66, 77)
    apres = json.loads(sql(base, "SELECT detail_apres FROM journal_audit WHERE entite_type = 'ca3_deposees' AND entite_id = ?",
                           (str(annulation),))[0][0])
    assert [apres[c + '_euros'] for c in SEPT] == [11, 22, 33, 44, 55, 66, 77] and apres['annule_id'] == ident

def test_s6_annulation_d_une_ca3_d_avant_le_lot_copie_les_null(base):
    semer_ca3_sql(base, ('2026-01-01', '2026-03-31'), 300, 52, 0, None, None, None, 0, 248, None, None, None, None)
    ident = sql(base, "SELECT id FROM ca3_deposees")[0][0]
    annulation = ecrire(base, tva.annuler_ca3, SOC, ident, 'erreur')
    assert sept_colonnes(base, annulation) == (None,) * 7

def formulaire_ca3(client, **modifs):
    page = corps(client.get('/tva/ca3?societe=%s' % SOC))
    action, rendus = next(f for f in formulaires_rendus(page) if f[0] == '/tva/ca3' and 'tva_collectee' in dict(f[1]))
    donnees = dict(rendus)
    donnees.update(modifs)
    return action, donnees, page

def test_s6_saisie_les_sept_champs_sont_dans_le_formulaire_rendu_prerempli_a_zero(base, app_test):
    action, donnees, page = formulaire_ca3(app_test)
    assert {c: donnees[c] for c in SEPT} == {c: '0' for c in SEPT}
    for cle, nom in tva.LIGNES_CA3:
        assert re.search(r'<label[^>]*for="ca3-%s">%s \(€\)</label>' % (cle, re.escape(nom)), page), cle
    assert 'TVA nette due (ligne 28) (€)' in page and 'Net à payer (ligne 28)' not in page
    assert 'data-testid="ca3-groupe-credit"' in page and 'data-testid="ca3-groupe-hors-periode"' in page

def test_s6_saisie_le_formulaire_rendu_poste_ecrit_les_sept_valeurs(base, app_test):
    action, donnees, _page = formulaire_ca3(app_test, **champs(**DISTINCTES))
    reponse = app_test.post(action, data=donnees)
    assert reponse.status_code == 302
    ident = sql(base, "SELECT id FROM ca3_deposees")[0][0]
    assert sept_colonnes(base, ident) == (11, 22, 33, 44, 55, 66, 77)

def test_s6_saisie_csrf_actif_une_fois_le_formulaire_rendu_porte_le_jeton_et_ecrit(base, app_test):
    app = app_test.application
    ancien = app.config.get('WTF_CSRF_ENABLED')
    app.config['WTF_CSRF_ENABLED'] = True
    try:
        page = corps(app_test.get('/tva/ca3?societe=%s' % SOC))
        action, rendus = next(f for f in formulaires_rendus(page) if f[0] == '/tva/ca3' and 'tva_collectee' in dict(f[1]))
        donnees = dict(rendus)
        assert donnees.get('csrf_token')
        donnees.update(champs(**DISTINCTES))
        sans_jeton = {k: v for k, v in donnees.items() if k != 'csrf_token'}
        assert app_test.post(action, data=sans_jeton).status_code == 400
        assert sql(base, "SELECT COUNT(*) FROM ca3_deposees") == [(0,)]
        assert app_test.post(action, data=donnees).status_code == 302
        ident = sql(base, "SELECT id FROM ca3_deposees")[0][0]
        assert sept_colonnes(base, ident) == (11, 22, 33, 44, 55, 66, 77)
    finally:
        app.config['WTF_CSRF_ENABLED'] = ancien

@pytest.mark.parametrize('cle, nom', tva.LIGNES_CA3)
@pytest.mark.parametrize('mauvaise', ['1,5', '-3', 'abc', ''])
def test_s6_saisie_page_refuse_la_ligne_mauvaise_et_reaffiche_les_six_autres(base, app_test, cle, nom, mauvaise):
    action, donnees, _p = formulaire_ca3(app_test, **champs(**DISTINCTES))
    donnees[cle] = mauvaise
    reponse = app_test.post(action, data=donnees)
    page = corps(reponse)
    assert reponse.status_code == 422 and nom in page and 'montant en euros entiers attendu' in page
    for autre in SEPT:
        if autre != cle:
            assert re.search(r'name="%s" value="%s"' % (autre, DISTINCTES[autre]), page), autre
    assert sql(base, "SELECT COUNT(*) FROM ca3_deposees") == [(0,)]

@pytest.mark.parametrize('cle, nom', tva.LIGNES_CA3)
def test_s6_saisie_page_perimee_une_cle_absente_est_refusee_avec_son_issue(base, app_test, cle, nom):
    """Documentation retirée de la version publique."""
    action, donnees, _p = formulaire_ca3(app_test, **champs(**DISTINCTES))
    del donnees[cle]
    reponse = app_test.post(action, data=donnees)
    page = corps(reponse)
    texte = html.unescape(page)
    assert reponse.status_code == 422
    assert MESSAGE_PAGE_PERIMEE in texte
    assert 'rechargez' not in texte and 'périmée' not in texte
    assert sql(base, "SELECT COUNT(*) FROM ca3_deposees") == [(0,)]
    for autre in SEPT:
        if autre != cle:
            assert re.search(r'name="%s" value="%s"' % (autre, DISTINCTES[autre]), page), autre
    assert re.search(r'<input[^>]*name="%s" value=""[^>]*required>' % cle, page)

    action2, rendus2 = next(f for f in formulaires_rendus(page) if f[0] == '/tva/ca3' and 'tva_collectee' in dict(f[1]))
    donnees2 = dict(rendus2)
    assert donnees2[cle] == '' and all(donnees2[autre] == DISTINCTES[autre] for autre in SEPT if autre != cle)
    donnees2[cle] = DISTINCTES[cle]
    suite = app_test.post(action2, data=donnees2)
    assert suite.status_code == 302
    ident = sql(base, "SELECT id FROM ca3_deposees")[0][0]
    assert sept_colonnes(base, ident) == (11, 22, 33, 44, 55, 66, 77)

def test_s6_saisie_avertissements_de_la_pieces_dans_le_bandeau_apres_l_enregistrement(base, app_test):
    action, donnees, _p = formulaire_ca3(app_test, **champs(debut='2026-04-01', fin='2026-06-30', tva_collectee='100',
                                                            tva_deductible='450', net_a_payer='0', credit_a_reporter='150',
                                                            credit_impute='0', l25='349', l26='200', laa='0',
                                                            date_depot='2026-07-20'))
    reponse = app_test.post(action, data=donnees, follow_redirects=True)
    page = corps(reponse)
    assert 'CA3 enregistrée' in page

    assert page.count('vérifiez les lignes 16, 23, 25 et 28') == 2
    assert page.count("La ligne 27 ne correspond pas aux lignes 25, 26 et AA saisies") == 2
    assert page.count('data-testid="ca3-incoherente"') == 2

def test_s6_saisie_une_piece_juste_n_a_aucun_avertissement(base, app_test):
    action, donnees, _p = formulaire_ca3(app_test, **champs(debut='2026-04-01', fin='2026-06-30', tva_collectee='100',
                                                            tva_deductible='450', net_a_payer='0', credit_a_reporter='150',
                                                            credit_impute='0', l25='350', l26='200', laa='0',
                                                            date_depot='2026-07-20'))
    page = corps(app_test.post(action, data=donnees, follow_redirects=True))
    assert 'CA3 enregistrée' in page and 'ca3-incoherente' not in page and 'n&#39;est pas cohérente' not in page

def test_s6_saisie_rectifier_une_ca3_d_avant_le_lot_rend_les_champs_vides_et_la_liste_dit_non_saisies(base, app_test):
    semer_ca3_sql(base, ('2026-01-01', '2026-03-31'), 300, 52, 0, None, None, None, 0, 248, None, None, None, None)
    ident = sql(base, "SELECT id FROM ca3_deposees")[0][0]
    liste = corps(app_test.get('/tva/ca3?societe=%s' % SOC))
    assert re.search(r'data-testid="ca3-autres-lignes">\s*<span[^>]*>non saisies</span>', liste)
    page = corps(app_test.get('/tva/ca3?societe=%s&rectifie=%d' % (SOC, ident)))
    for cle in SEPT:
        assert re.search(r'name="%s" value=""' % cle, page), cle

    action, rendus = next(f for f in formulaires_rendus(page) if f[0] == '/tva/ca3' and 'tva_collectee' in dict(f[1]))
    donnees = dict(rendus)
    donnees.update({c: DISTINCTES[c] for c in SEPT})
    assert app_test.post(action, data=donnees).status_code == 302
    derniere = sql(base, "SELECT id FROM ca3_deposees ORDER BY id DESC LIMIT 1")[0][0]
    assert derniere != ident and sept_colonnes(base, derniere) == (11, 22, 33, 44, 55, 66, 77)
    assert sept_colonnes(base, ident) == (None,) * 7

def test_s6_saisie_rectifier_une_ca3_avec_ses_lignes_les_rend_telles_quelles(base, app_test):
    ident = ecrire(base, tva.saisir_ca3, SOC, champs(**DISTINCTES))
    page = corps(app_test.get('/tva/ca3?societe=%s&rectifie=%d' % (SOC, ident)))
    for cle in SEPT:
        assert re.search(r'name="%s" value="%s"' % (cle, DISTINCTES[cle]), page), cle
    liste = corps(app_test.get('/tva/ca3?societe=%s' % SOC))
    trouve = re.search(r'data-testid="ca3-autres-lignes">(.*?)</td>', liste, re.S)
    assert trouve
    autres = re.sub(r'\s+', ' ', trouve.group(1)).strip()

    assert autres == 'l. 25 : 11 € · l. 26 : 22 € · l. AA : 33 € · l. 15 : 44 € · l. 5B : 55 € · l. 21 : 66 € · l. 2C : 77 €'
    assert not re.search(r'\bL(25|26|AA|15|5B|21|2C)\b', autres)

def test_s6_saisie_la_liste_dit_un_tiret_pour_une_ligne_non_saisie_et_garde_les_numeros_de_la_piece(base, app_test):
    semer_ca3_sql(base, ('2026-01-01', '2026-03-31'), 300, 52, 0, 7, None, 3, 0, 248, 0, None, 0, 0)
    liste = corps(app_test.get('/tva/ca3?societe=%s' % SOC))
    trouve = re.search(r'data-testid="ca3-autres-lignes">(.*?)</td>', liste, re.S)
    assert trouve
    assert re.sub(r'\s+', ' ', trouve.group(1)).strip() == 'l. 25 : 7 € · l. 26 : — · l. AA : 3 € · l. 15 : 0 € · l. 5B : — · l. 21 : 0 € · l. 2C : 0 €'

def test_s6_saisie_la_liste_marque_une_ca3_sans_ligne_25_avec_l_identite_d_origine_et_la_phrase(base, app_test):
    semer_ca3_sql(base, ('2026-01-01', '2026-03-31'), 300, 52, 0, None, None, None, 0, 247, None, None, None, None)
    semer_ca3_sql(base, ('2026-04-01', '2026-06-30'), 300, 52, 0, None, None, None, 0, 248, None, None, None, None)
    page = corps(app_test.get('/tva/ca3?societe=%s' % SOC))
    assert page.count('data-testid="ca3-incoherente"') == 1
    trouve = re.search(r'data-testid="ca3-incoherente">(.*?)</div>', page, re.S)
    assert trouve, 'avertissement de la CA3 absent'
    message = trouve.group(1)
    assert 'vérifiez les lignes 16, 23, 27 et 28' in message and 'lignes 25, 26 et AA' in message
    assert 'lignes 16, 23, 25 et 28' not in page

def test_s6_saisie_l_annulation_par_l_ecran_garde_un_formulaire_neuf_a_sept_champs(base, app_test):
    ident = ecrire(base, tva.saisir_ca3, SOC, champs(**DISTINCTES))
    page = corps(app_test.get('/tva/ca3?societe=%s' % SOC))
    action, rendus = next(f for f in formulaires_rendus(page) if dict(f[1]).get('geste') == 'annuler')
    refus = app_test.post(action, data=dict(dict(rendus), motif=''))
    assert refus.status_code == 422
    neuf = dict(next(c for a, c in formulaires_rendus(corps(refus)) if 'tva_collectee' in dict(c)))
    assert {c: neuf[c] for c in SEPT} == {c: '0' for c in SEPT}
    ok = app_test.post(action, data=dict(dict(rendus), motif='erreur'))
    assert ok.status_code == 302
    assert sept_colonnes(base, sql(base, "SELECT MAX(id) FROM ca3_deposees")[0][0]) == (11, 22, 33, 44, 55, 66, 77)
    assert ident

def _base_avant_s6():
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(':memory:')
    c.row_factory = sqlite3.Row
    c.executescript(schema.SCHEMA)
    c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (id TEXT PRIMARY KEY, "
              "applique_le TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))")
    for mig_id, _f, _t in schema.MIGRATIONS_VERSIONNEES:
        if mig_id not in (tva.ID_MIGRATION_LIGNES, tva.ID_MIGRATION):
            c.execute("INSERT INTO schema_migrations (id) VALUES (?)", (mig_id,))
    c.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'SCI Test')")
    c.execute("INSERT INTO schema_migrations (id) VALUES (?)", (tva.ID_MIGRATION,))
    tva.migrer_tva1a_ca3(c)
    insertion = ("INSERT INTO ca3_deposees (id_societe, periode_debut, periode_fin, tva_collectee_euros, tva_deductible_euros, "
                 "credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, date_depot, reference, rectifie_id, annule_id, "
                 "motif_annulation) VALUES ('S1', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")
    c.execute(insertion, ('2026-01-01', '2026-03-31', 300, 52, 0, 248, 0, '2026-04-20', 'A', None, None, ''))
    c.execute(insertion, ('2026-04-01', '2026-06-30', 100, 450, 10, 0, 150, '2026-07-20', 'B', None, None, ''))
    c.execute(insertion, ('2026-04-01', '2026-06-30', 100, 450, 10, 0, 150, '2026-07-20', 'B', 2, 2, 'erreur'))
    c.commit()
    assert 'l25_euros' not in {r[1] for r in c.execute("PRAGMA table_info(ca3_deposees)")}
    return c

def _donnees(c):
    return [tuple(r) for r in c.execute("SELECT id, id_societe, periode_debut, periode_fin, tva_collectee_euros, "
                                        "tva_deductible_euros, credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, "
                                        "date_depot, reference, rectifie_id, annule_id, motif_annulation, saisi_le "
                                        "FROM ca3_deposees ORDER BY id")]

def test_s6_migration_sept_colonnes_deux_demarrages_lignes_inchangees_une_seule_ligne_ecrite():
    c = _base_avant_s6()
    avant = _donnees(c)
    triggers_avant = [tuple(r) for r in c.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY name")]
    changements = c.total_changes
    schema._appliquer_migrations_versionnees(c)
    c.commit()
    assert c.total_changes - changements == 1
    colonnes = [r[1] for r in c.execute("PRAGMA table_info(ca3_deposees)")]
    assert colonnes[-7:] == ['l25_euros', 'l26_euros', 'laa_euros', 'l15_euros', 'l5b_euros', 'l21_euros', 'l2c_euros']
    assert _donnees(c) == avant and len(avant) == 3
    assert c.execute("SELECT COUNT(*) FROM ca3_deposees WHERE l25_euros IS NOT NULL OR l26_euros IS NOT NULL OR laa_euros IS NOT NULL "
                     "OR l15_euros IS NOT NULL OR l5b_euros IS NOT NULL OR l21_euros IS NOT NULL OR l2c_euros IS NOT NULL"
                     ).fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (tva.ID_MIGRATION_LIGNES,)).fetchone()[0] == 1
    assert [tuple(r) for r in c.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY name")] == triggers_avant

    etat = [tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name")]
    schema._appliquer_migrations_versionnees(c)
    tva.migrer_suites_s6_ca3_lignes(c)
    tva.migrer_suites_s6_ca3_lignes(c)
    c.commit()
    assert [tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name")] == etat
    assert _donnees(c) == avant
    assert [r[1] for r in c.execute("PRAGMA table_info(ca3_deposees)")] == colonnes

def test_s6_migration_base_vierge_a_les_sept_colonnes_et_aucune_ligne(db_test):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_test)
    c.row_factory = sqlite3.Row
    schema._appliquer_migrations_versionnees(c)
    schema._appliquer_migrations_versionnees(c)
    colonnes = [r[1] for r in c.execute("PRAGMA table_info(ca3_deposees)")]
    assert colonnes[-7:] == list(tva.COLONNES_LIGNES) == [cle + '_euros' for cle in SEPT]
    assert c.execute("SELECT COUNT(*) FROM ca3_deposees").fetchone()[0] == 0
    assert len(tva.DECLENCHEURS) == 18 and c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'trigger' "
                                                     "AND name LIKE 'trg_ca3_deposees_%'").fetchone()[0] == 7

def test_s6_migration_dans_l_ordre_du_registre_tva1a_cree_la_table_puis_s6_ajoute_les_colonnes_et_rien_d_autre():
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(':memory:')
    c.executescript(schema.SCHEMA)
    with pytest.raises(sqlite3.OperationalError, match='no such table'):
        tva.migrer_suites_s6_ca3_lignes(c)
    assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name LIKE '%ca3_deposees%'").fetchone()[0] == 0
    tva.migrer_tva1a_ca3(c)
    assert not {r[1] for r in c.execute("PRAGMA table_info(ca3_deposees)")} & set(tva.COLONNES_LIGNES)
    avant = {(r[0], r[1]): r[2] for r in c.execute("SELECT type, name, sql FROM sqlite_master")}
    tva.migrer_suites_s6_ca3_lignes(c)
    apres = {(r[0], r[1]): r[2] for r in c.execute("SELECT type, name, sql FROM sqlite_master")}
    assert {r[1] for r in c.execute("PRAGMA table_info(ca3_deposees)")} >= set(tva.COLONNES_LIGNES)
    assert set(avant) == set(apres)
    assert [k for k in avant if avant[k] != apres[k]] == [('table', 'ca3_deposees')]

def test_s6_migration_position_relative_dans_le_registre_apres_tva1a_et_cpt4a(db_test):
    registre = schema.MIGRATIONS_VERSIONNEES
    ids = [m[0] for m in registre]
    assert ids.count(tva.ID_MIGRATION_LIGNES) == 1 and tva.ID_MIGRATION_LIGNES == '20261110_suites_s6_ca3_lignes'
    position = ids.index(tva.ID_MIGRATION_LIGNES)
    assert position > ids.index(tva.ID_MIGRATION) and position > ids.index(schema.ID_MIGRATION_CPT4A_FAITS)
    assert registre[position] == (tva.ID_MIGRATION_LIGNES, tva.migrer_suites_s6_ca3_lignes, False)
    assert sql(db_test, "SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (tva.ID_MIGRATION_LIGNES,)) == [(1,)]

def test_s6_migration_aucun_drop_dans_la_fonction_ni_dans_ses_alter():
    source = inspect.getsource(tva.migrer_suites_s6_ca3_lignes)
    assert 'DROP' not in source.upper() and 'PRAGMA table_info(ca3_deposees)' in source and 'ADD COLUMN' in source
    assert 'UPDATE' not in source.upper() and 'INSERT' not in source.upper() and 'DELETE' not in source.upper()

DEJA_POSEES = ('l25_euros', 'l21_euros', 'laa_euros')
ORDRE_APRES_COMPLETION = DEJA_POSEES + ('l26_euros', 'l15_euros', 'l5b_euros', 'l2c_euros')

def test_s6_migration_etat_partiel_trois_colonnes_deja_la_sans_trace_ajoute_les_quatre_manquantes_et_n_ecrit_aucune_ligne():
    c = _base_avant_s6()
    for colonne in DEJA_POSEES:
        c.execute(f"ALTER TABLE ca3_deposees ADD COLUMN {colonne} INTEGER "
                  f"CHECK ({colonne} IS NULL OR (typeof({colonne}) = 'integer' AND {colonne} >= 0))")
    c.commit()
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (tva.ID_MIGRATION_LIGNES,)).fetchone()[0] == 0
    avant = _donnees(c)
    triggers_avant = [tuple(r) for r in c.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY name")]
    objets_avant = {(r[0], r[1]) for r in c.execute("SELECT type, name FROM sqlite_master")}
    changements = c.total_changes
    schema._appliquer_migrations_versionnees(c)
    c.commit()
    colonnes = [r[1] for r in c.execute("PRAGMA table_info(ca3_deposees)")]
    assert colonnes[-7:] == list(ORDRE_APRES_COMPLETION), colonnes
    assert len(colonnes) == len(set(colonnes)) and set(colonnes[-7:]) == set(tva.COLONNES_LIGNES)
    assert c.total_changes - changements == 1
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (tva.ID_MIGRATION_LIGNES,)).fetchone()[0] == 1
    assert _donnees(c) == avant and len(avant) == 3
    assert c.execute("SELECT COUNT(*) FROM ca3_deposees WHERE " + " OR ".join(f"{k} IS NOT NULL" for k in tva.COLONNES_LIGNES)
                     ).fetchone()[0] == 0
    assert [tuple(r) for r in c.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY name")] == triggers_avant
    assert {(r[0], r[1]) for r in c.execute("SELECT type, name FROM sqlite_master")} == objets_avant
    for colonne in tva.COLONNES_LIGNES:
        with pytest.raises(sqlite3.IntegrityError, match='CHECK constraint failed'):
            c.execute(f"INSERT INTO ca3_deposees (id_societe, periode_debut, periode_fin, tva_collectee_euros, tva_deductible_euros, "
                      f"credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, date_depot, {colonne}) "
                      f"VALUES ('S1', '2027-01-01', '2027-03-31', 0, 0, 0, 0, 0, '2027-03-31', -1)")

    etat = [tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name")]
    schema._appliquer_migrations_versionnees(c)
    tva.migrer_suites_s6_ca3_lignes(c)
    c.commit()
    assert [tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name")] == etat
    assert _donnees(c) == avant

def _ligne_brute(c, valeur, periode=('2027-01-01', '2027-03-31')):
    c.execute("INSERT INTO ca3_deposees (id_societe, periode_debut, periode_fin, tva_collectee_euros, tva_deductible_euros, "
              "credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, date_depot, l25_euros) "
              "VALUES ('S1', ?, ?, 0, 0, 0, 0, 0, ?, ?)", (periode[0], periode[1], periode[1], valeur))

@pytest.mark.parametrize('colonne', tva.COLONNES_LIGNES)
@pytest.mark.parametrize('valeur, stocke', [(3, 3), ('3', 3), ('3.0', 3), (2.0, 2), (0, 0), (None, None)])
def test_s6_migration_check_en_sql_brut_accepte_les_entiers_et_ce_que_l_affinite_convertit(colonne, valeur, stocke):
    c = _base_avant_s6()
    schema._appliquer_migrations_versionnees(c)
    c.execute(f"INSERT INTO ca3_deposees (id_societe, periode_debut, periode_fin, tva_collectee_euros, tva_deductible_euros, "
              f"credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, date_depot, {colonne}) "
              f"VALUES ('S1', '2027-01-01', '2027-03-31', 0, 0, 0, 0, 0, '2027-03-31', ?)", (valeur,))
    assert c.execute(f"SELECT {colonne}, typeof({colonne}) FROM ca3_deposees WHERE periode_debut = '2027-01-01'").fetchone()[:] \
        == (stocke, 'integer' if stocke is not None else 'null')

@pytest.mark.parametrize('colonne', tva.COLONNES_LIGNES)
@pytest.mark.parametrize('valeur', [1.5, '1.5', 'abc', -1, b'3', '', '3 euros'])
def test_s6_migration_check_en_sql_brut_refuse_decimaux_texte_et_negatifs(colonne, valeur):
    c = _base_avant_s6()
    schema._appliquer_migrations_versionnees(c)
    with pytest.raises(sqlite3.IntegrityError, match='CHECK constraint failed'):
        c.execute(f"INSERT INTO ca3_deposees (id_societe, periode_debut, periode_fin, tva_collectee_euros, tva_deductible_euros, "
                  f"credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, date_depot, {colonne}) "
                  f"VALUES ('S1', '2027-01-01', '2027-03-31', 0, 0, 0, 0, 0, '2027-03-31', ?)", (valeur,))

@pytest.mark.parametrize('colonne', tva.COLONNES_LIGNES)
def test_s6_migration_les_declencheurs_d_immuabilite_refusent_une_colonne_neuve(colonne):
    c = _base_avant_s6()
    schema._appliquer_migrations_versionnees(c)
    with pytest.raises(sqlite3.IntegrityError, match='ne se modifie pas'):
        c.execute(f"UPDATE ca3_deposees SET {colonne} = 5 WHERE id = 1")
    with pytest.raises(sqlite3.IntegrityError, match='ne se supprime pas'):
        c.execute("DELETE FROM ca3_deposees WHERE id = 1")
    assert c.execute(f"SELECT {colonne} FROM ca3_deposees WHERE id = 1").fetchone()[0] is None

MESSAGE_NUL = "le texte contient un caractère de code zéro (invisible), retirez-le et recommencez."
NULS = ['Ref\x00 1', '\x00 mauvaise période', 'fin\x00', '\x00']

def champs_compta(**autres):
    valeurs = dict(periode_debut='2026-01-01', periode_fin='2026-03-31', collectee='100,00', deductible='20,00', origine='grand livre')
    valeurs.update(autres)
    return valeurs

@pytest.mark.parametrize('texte', NULS)
def test_s6_nul_fonction_la_reference_de_la_ca3_est_refusee_avec_son_nom(base, texte):
    with pytest.raises(tva.TvaSaisieInvalide, match='^Référence : ' + re.escape(MESSAGE_NUL) + '$'):
        ecrire(base, tva.saisir_ca3, SOC, champs(reference=texte))
    assert sql(base, "SELECT COUNT(*) FROM ca3_deposees") == [(0,)]
    assert sql(base, "SELECT COUNT(*) FROM journal_audit WHERE entite_type = 'ca3_deposees'") == [(0,)]

@pytest.mark.parametrize('texte', NULS)
def test_s6_nul_fonction_l_origine_de_la_comptabilisee_est_refusee_avec_son_nom(base, texte):
    with pytest.raises(tva.TvaSaisieInvalide, match='^Origine : ' + re.escape(MESSAGE_NUL) + '$'):
        ecrire(base, tva.saisir_comptabilisee, SOC, champs_compta(origine=texte))
    assert sql(base, "SELECT COUNT(*) FROM tva_comptabilisee") == [(0,)]

@pytest.mark.parametrize('texte', NULS)
def test_s6_nul_fonction_le_motif_d_annulation_d_une_ca3_est_refuse_pas_une_erreur_de_base(base, texte):
    ident = ecrire(base, tva.saisir_ca3, SOC, champs())
    with pytest.raises(tva.TvaSaisieInvalide, match="^Motif de l'annulation : " + re.escape(MESSAGE_NUL) + '$'):
        ecrire(base, tva.annuler_ca3, SOC, ident, texte)
    assert sql(base, "SELECT COUNT(*) FROM ca3_deposees") == [(1,)]

@pytest.mark.parametrize('texte', NULS)
def test_s6_nul_fonction_le_motif_d_annulation_d_une_comptabilisee_est_refuse(base, texte):
    ident = ecrire(base, tva.saisir_comptabilisee, SOC, champs_compta())
    with pytest.raises(tva.TvaSaisieInvalide, match="^Motif de l'annulation : " + re.escape(MESSAGE_NUL) + '$'):
        ecrire(base, tva.annuler_comptabilisee, SOC, ident, texte)
    assert sql(base, "SELECT COUNT(*) FROM tva_comptabilisee") == [(1,)]

@pytest.mark.parametrize('texte', NULS)
def test_s6_nul_fonction_le_motif_de_recherche_des_prelevements_est_refuse(base, texte):
    with pytest.raises(tva.TvaSaisieInvalide, match='^Motif : ' + re.escape(MESSAGE_NUL) + '$'):
        ecrire(base, tva.enregistrer_motif, SOC, texte)
    assert sql(base, "SELECT COUNT(*) FROM parametres WHERE cle = ?", (tva.CLE_MOTIF,)) == [(0,)]

def test_s6_nul_fonction_lire_texte_temoins_un_texte_normal_passe_et_le_plafond_garde_son_message():
    assert tva.lire_texte('  Réf. n° 12 é € ', 'Référence') == 'Réf. n° 12 é €'
    assert tva.lire_texte(None, 'Référence') == ''
    with pytest.raises(tva.TvaSaisieInvalide, match='caractères au plus'):
        tva.lire_texte('x' * (tva.LONGUEUR_MAX_TEXTE + 1), 'Référence')
    with pytest.raises(tva.TvaSaisieInvalide, match='code zéro'):
        tva.lire_texte('x' * (tva.LONGUEUR_MAX_TEXTE - 1) + '\x00', 'Référence')

def _formulaire(client, url, **cherche):
    """Documentation retirée de la version publique."""
    page = corps(client.get(url))
    for action, rendus in formulaires_rendus(page):
        champs_rendus = dict(rendus)
        if all(champs_rendus.get(k) == v if v is not None else k in champs_rendus for k, v in cherche.items()):
            return action, champs_rendus
    raise AssertionError('formulaire introuvable : %r' % (cherche,))

def _refus_nul(reponse, nom):
    assert reponse.status_code == 422
    assert '%s : %s' % (nom, MESSAGE_NUL) in html.unescape(corps(reponse))

def test_s6_nul_ecran_la_reference_de_la_ca3_est_refusee_et_la_saisie_corrigee_passe(base, app_test):
    action, donnees, _p = formulaire_ca3(app_test, **champs(reference='Ref\x00 1'))
    reponse = app_test.post(action, data=donnees)
    _refus_nul(reponse, 'Référence')
    assert sql(base, "SELECT COUNT(*) FROM ca3_deposees") == [(0,)]
    action2, rendus2 = next(f for f in formulaires_rendus(corps(reponse)) if f[0] == '/tva/ca3' and 'tva_collectee' in dict(f[1]))
    donnees2 = dict(rendus2)
    assert donnees2['tva_collectee'] == '300' and donnees2['net_a_payer'] == '248'
    donnees2['reference'] = 'Ref 1'
    assert app_test.post(action2, data=donnees2).status_code == 302
    assert sql(base, "SELECT reference FROM ca3_deposees") == [('Ref 1',)]

def test_s6_nul_ecran_le_motif_d_annulation_d_une_ca3_est_refuse(base, app_test):
    ident = ecrire(base, tva.saisir_ca3, SOC, champs())
    action, rendus = _formulaire(app_test, '/tva/ca3?societe=%s' % SOC, geste='annuler')
    reponse = app_test.post(action, data=dict(rendus, motif='\x00 erreur'))
    _refus_nul(reponse, "Motif de l'annulation")
    assert sql(base, "SELECT COUNT(*) FROM ca3_deposees") == [(1,)]
    assert app_test.post(action, data=dict(rendus, motif='erreur')).status_code == 302
    assert sql(base, "SELECT COUNT(*) FROM ca3_deposees WHERE annule_id = ?", (ident,)) == [(1,)]

def test_s6_nul_ecran_l_origine_de_la_comptabilisee_est_refusee(base, app_test):
    action, rendus = _formulaire(app_test, '/tva/comptabilisee?societe=%s' % SOC, collectee=None)
    reponse = app_test.post(action, data=dict(rendus, **champs_compta(origine='grand\x00 livre')))
    _refus_nul(reponse, 'Origine')
    assert sql(base, "SELECT COUNT(*) FROM tva_comptabilisee") == [(0,)]
    assert app_test.post(action, data=dict(rendus, **champs_compta())).status_code == 302
    assert sql(base, "SELECT origine FROM tva_comptabilisee") == [('grand livre',)]

def test_s6_nul_ecran_le_motif_d_annulation_d_une_comptabilisee_est_refuse(base, app_test):
    ecrire(base, tva.saisir_comptabilisee, SOC, champs_compta())
    action, rendus = _formulaire(app_test, '/tva/comptabilisee?societe=%s' % SOC, geste='annuler')
    reponse = app_test.post(action, data=dict(rendus, motif='erreur\x00'))
    _refus_nul(reponse, "Motif de l'annulation")
    assert sql(base, "SELECT COUNT(*) FROM tva_comptabilisee") == [(1,)]
    assert app_test.post(action, data=dict(rendus, motif='erreur')).status_code == 302
    assert sql(base, "SELECT COUNT(*) FROM tva_comptabilisee") == [(2,)]

def test_s6_nul_ecran_le_motif_de_recherche_des_prelevements_est_refuse(base, app_test):
    action, rendus = _formulaire(app_test, '/tva/prelevements?societe=%s' % SOC, geste='motif')
    reponse = app_test.post(action, data=dict(rendus, motif='DGF\x00IP'))
    _refus_nul(reponse, 'Motif')
    assert sql(base, "SELECT COUNT(*) FROM parametres WHERE cle = ?", (tva.CLE_MOTIF,)) == [(0,)]
    assert app_test.post(action, data=dict(rendus, motif='DGFIP')).status_code == 302
    assert sql(base, "SELECT valeur FROM parametres WHERE cle = ?", (tva.CLE_MOTIF,)) == [('DGFIP',)]
