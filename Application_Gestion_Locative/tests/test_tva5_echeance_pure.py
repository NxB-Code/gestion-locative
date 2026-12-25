# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import ast
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from db.fiscal import tva_echeance as te
from db.fiscal.tva_echeance import (ContexteTVA, TvaIllisible, confrontation_tva, format_euros, ligne_retiree, lignes_pied_tva,
                                    libelle_taux, tva_du_flux, tva_echeance)

RACINE_APP = Path(__file__).resolve().parent.parent
ADRESSE = 'Adresse BX'

@pytest.fixture
def bail_regularise_sans_impots(monkeypatch):
    """Documentation retirée de la version publique."""
    vrai = te.tva_echeance

    def avec_bail(loyer, charges, remise, contexte, forfait=0, *, regularisees=None, impots=None):
        return vrai(loyer, charges, remise, contexte, forfait, regularisees='oui' if regularisees is None else regularisees,
                    impots=0 if impots is None else impots)
    monkeypatch.setattr(te, 'tva_echeance', avec_bail)
    if 'tva_echeance' in globals():
        monkeypatch.setitem(globals(), 'tva_echeance', avec_bail)
    return avec_bail

pytestmark = pytest.mark.usefixtures('bail_regularise_sans_impots')

def ctx(statut, nature=None, taux_pdm=1000, motif=None, adresse=ADRESSE):
    """Documentation retirée de la version publique."""
    return ContexteTVA(etat='taxe' if statut == 'taxe' else 'hors_champ', motif=motif, nature=nature, taux_pdm=taux_pdm,
                       carte='IS' if statut != 'sans_carte' else None, statut=statut, adresse=adresse)

V_HT = ctx('taxe', 'ht')
V_TTC = ctx('taxe', 'ttc')

def flux(loyer=50000, charges=5000, taux=None, tva=0, **autres):
    d = {'loyer_hc_appele': loyer, 'charges_appelees': charges, 'taux_tva_pdm': taux, 'tva_appelee': tva}
    d.update(autres)
    return d

def test_d2_le_saule_hors_taxe_loyer_500_charges_50_taux_10():
    e = tva_echeance(50000, 5000, 0, V_HT)
    assert (e.statut, e.nature, e.taux_pdm) == ('taxe', 'ht', 1000)
    assert (e.base_ht, e.tva, e.loyer_ttc, e.tva_en_sus, e.total) == (50000, 5000, 55000, 5000, 60000)
    assert (e.charges_dans_base, e.charges_hors_base, e.remise) == (0, 5000, 0)

def test_d3_tva_comprise_loyer_500_charges_50_taux_10():
    e = tva_echeance(50000, 5000, 0, V_TTC)
    assert (e.nature, e.base_ht, e.tva, e.loyer_ttc, e.tva_en_sus, e.total) == ('ttc', 45455, 4545, 50000, 0, 55000)
    assert e.base_ht + e.tva == e.loyer_ttc

def test_d5_oracle_d_arrondi_1000_05_hors_taxe_donne_100_01_pas_100_00():
    assert tva_echeance(100005, 0, 0, V_HT).tva == 10001

@pytest.mark.parametrize('loyer,taux,nature,tva', [
    (100005, 1000, 'ht', 10001),
    (100025, 1000, 'ht', 10003),
    (100300, 550, 'ht', 5517),
    (100100, 850, 'ht', 8509),
    (100011, 2000, 'ttc', 16669),
    (100005, 2000, 'ttc', 16668),
])
def test_arrondi_demi_haut_de_la_carte(loyer, taux, nature, tva):
    assert tva_echeance(loyer, 0, 0, ctx('taxe', nature, taux)).tva == tva

def test_ttc_base_plus_tva_egale_loyer_ttc_au_centime_sur_un_balayage():
    for taux in (550, 850, 1000, 2000):
        for loyer in list(range(0, 400)) + [100005, 100011, 300009, 900028]:
            for nature in ('ht', 'ttc'):
                e = tva_echeance(loyer, 0, 0, ctx('taxe', nature, taux))
                assert e.base_ht + e.tva == e.loyer_ttc, (taux, loyer, nature)

def test_remise_et_valeurs_nulles_ou_reelles():
    e = tva_echeance(50000, 5000, 1000, V_HT)
    assert (e.remise, e.total) == (1000, 59000)
    e = tva_echeance(None, None, None, V_HT)
    assert (e.base_ht, e.tva, e.loyer_ttc, e.total) == (0, 0, 0, 0)
    e = tva_echeance(50000.0, 5000.0, 0.0, V_HT)
    assert all(type(x) is int for x in (e.base_ht, e.tva, e.loyer_ttc, e.tva_en_sus, e.total, e.remise))
    assert (e.tva, e.total) == (5000, 60000)

@pytest.mark.parametrize('statut,motif', [('sans_carte', None), ('non_taxe', None), ('a_renseigner', 'nature'),
                                          ('a_renseigner', 'contradiction'), ('a_renseigner', 'taux')])
def test_d1_les_autres_statuts_ne_montrent_aucune_tva_et_le_total_est_loyer_plus_charges(statut, motif):
    e = tva_echeance(50000, 5000, 0, ctx(statut, motif=motif))
    assert (e.statut, e.motif) == (statut, motif)
    assert (e.tva, e.base_ht, e.loyer_ttc, e.taux_pdm) == (None, None, None, None)
    assert (e.tva_en_sus, e.total) == (0, 55000)

def test_o3_non_taxe_remise_deduite_sans_tva():
    assert tva_echeance(50000, 5000, 2000, ctx('non_taxe')).total == 53000

def test_les_charges_restent_hors_base_pour_le_signal_forfait_et_la_fonction_ne_ferme_pas_la_porte():
    e = tva_echeance(50000, 5000, 0, V_HT)
    assert (e.charges_dans_base, e.charges_hors_base) == (0, 5000)
    assert e.total == e.loyer_ttc + e.charges_hors_base

def test_lecture_taux_null_non_calculee():
    f = tva_du_flux(flux(taux=None))
    assert f.statut == 'non_calculee'
    assert (f.tva, f.base_ht, f.loyer_ttc, f.taux_pdm, f.tva_en_sus, f.total) == (None, None, None, None, 0, 55000)

def test_lecture_taux_0_non_taxe():
    f = tva_du_flux(flux(taux=0))
    assert f.statut == 'non_taxe' and f.tva is None and f.total == 55000

def test_lecture_hors_taxe_tva_en_sus_non_nulle():
    f = tva_du_flux(flux(taux=1000, tva=5000))
    assert (f.statut, f.nature, f.base_ht, f.tva, f.loyer_ttc, f.tva_en_sus, f.total) == ('taxe', 'ht', 50000, 5000, 55000, 5000, 60000)

def test_lecture_tva_comprise_tva_en_sus_nulle_et_tva_ht_non_nulle():
    f = tva_du_flux(flux(taux=1000, tva=0))
    assert (f.statut, f.nature, f.base_ht, f.tva, f.loyer_ttc, f.tva_en_sus, f.total) == ('taxe', 'ttc', 45455, 4545, 50000, 0, 55000)

def test_lecture_indeterminee_sous_le_seuil_du_taux_jamais_convertie():
    f = tva_du_flux(flux(loyer=0, charges=5000, taux=1000, tva=0))
    assert (f.statut, f.nature, f.tva, f.base_ht, f.loyer_ttc, f.total) == ('taxe', 'indeterminee', 0, 0, 0, 5000)
    assert tva_du_flux(flux(loyer=4, charges=0, taux=1000, tva=0)).nature == 'indeterminee'
    assert tva_du_flux(flux(loyer=4, charges=0, taux=550, tva=0)).nature == 'indeterminee'
    assert tva_du_flux(flux(loyer=4, charges=0, taux=850, tva=0)).nature == 'indeterminee'
    f20 = tva_du_flux(flux(loyer=4, charges=0, taux=2000, tva=0))
    assert (f20.nature, f20.tva, f20.base_ht) == ('ttc', 1, 3)
    assert tva_du_flux(flux(loyer=4, charges=0, taux=2000, tva=1)).nature == 'ht'

def test_lecture_flux_sans_composantes_non_calculee_jamais_de_repli_sur_le_total_appele():
    f = tva_du_flux(flux(loyer=None, charges=None, taux=1000, tva=0, total_appele=60000))
    assert f.statut == 'non_calculee' and f.total == 0 and f.tva is None
    f = tva_du_flux(flux(loyer=None, charges=5000, taux=1000, tva=0))
    assert f.statut == 'taxe' and f.total == 5000

def test_lecture_remise_deduite_du_total():
    f = tva_du_flux(flux(taux=1000, tva=5000, remise_base=1000, remise_taxe=500))
    assert (f.remise, f.total) == (1500, 58500)

@pytest.mark.parametrize('absente', ['taux_tva_pdm', 'tva_appelee', 'loyer_hc_appele', 'charges_appelees'])
def test_n5_une_cle_absente_leve_une_erreur_jamais_une_tva_a_zero_en_silence(absente):
    d = flux(taux=1000, tva=5000)
    del d[absente]
    with pytest.raises(KeyError):
        tva_du_flux(d)

def test_n5_cle_du_taux_absente_meme_sans_tva_en_sus_jamais_lue_comme_zero():
    """Documentation retirée de la version publique."""
    d = flux(taux=None, tva=0)
    del d['taux_tva_pdm']
    with pytest.raises(KeyError):
        tva_du_flux(d)

def test_m_diff_seule_la_tva_differe_la_tva_en_sus_est_la_meme():
    """Documentation retirée de la version publique."""
    figee = tva_du_flux(flux(taux=1000, tva=0))
    assert figee.nature == 'ttc' and figee.tva_en_sus == 0
    c = confrontation_tva(figee, ctx('taxe', 'ttc', 2000), 50000, 5000, 0, 'avis')
    assert c.cas == 'F3xV4_diff' and "elle serait de 83,33 € au taux de 20 %" in c.message

def test_n5_un_sqlite_row_sans_la_colonne_leve_index_error():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    complet = conn.execute("SELECT 50000 AS loyer_hc_appele, 5000 AS charges_appelees, 1000 AS taux_tva_pdm, "
                           "5000 AS tva_appelee, NULL AS tva_base_ht, 0 AS remise_base, 0 AS remise_taxe").fetchone()
    assert tva_du_flux(complet).total == 60000
    for sans in ("SELECT 50000 AS loyer_hc_appele, 5000 AS charges_appelees, 5000 AS tva_appelee, 0 AS remise_base, 0 AS remise_taxe",
                 "SELECT 50000 AS loyer_hc_appele, 5000 AS charges_appelees, 1000 AS taux_tva_pdm, 0 AS remise_base, 0 AS remise_taxe"):
        with pytest.raises(IndexError):
            tva_du_flux(conn.execute(sans).fetchone())

def test_n5_une_tva_en_sus_sans_taux_fige_leve_tva_illisible():
    for taux in (None, 0):
        with pytest.raises(TvaIllisible, match='TVA en sus sans taux figé'):
            tva_du_flux(flux(taux=taux, tva=5000))

def test_m1_defait_le_bandeau_cite_le_total_du_fige_d_un_flux_sans_composantes():
    """Documentation retirée de la version publique."""
    d = flux(loyer=None, charges=None, taux=1000, tva=0)
    figee = tva_du_flux(d)
    assert figee.total == 0
    c = confrontation_tva(figee, V_HT, None, None, 0, 'avis')
    assert c.cas == 'F1xV4' and c.bloquant and "Cet avis réclamerait 0,00 €, sans la TVA." in c.message
    ecran = confrontation_tva(figee, V_HT, None, None, 0, 'ecran')
    assert 'Montant appelé : 0,00 €, sans TVA.' in ecran.message

@pytest.mark.parametrize('loyer, taux, tva', [
    (50000, 1000, -5000),
    (50000, 1000, None),
    (50000, -1000, 0),
    (50000, -1000, -5000),
    (-50000, 1000, 5000),
])
def test_m2_un_couple_fige_incoherent_leve_tva_illisible(loyer, taux, tva):
    with pytest.raises(TvaIllisible):
        tva_du_flux(flux(loyer=loyer, taux=taux, tva=tva))

def test_m2_l_avoir_de_signes_concordants_reste_lu():
    f = tva_du_flux(flux(loyer=-50000, charges=0, taux=1000, tva=-5000))
    assert (f.statut, f.nature, f.tva, f.total) == ('taxe', 'ht', -5000, -55000)

def test_m3_un_flux_sans_composantes_qui_porte_une_tva_figee_ne_la_tait_pas():
    """Documentation retirée de la version publique."""
    with pytest.raises(TvaIllisible, match='sans composantes'):
        tva_du_flux(flux(loyer=None, charges=None, taux=1000, tva=5000, total_appele=60000))
    assert tva_du_flux(flux(loyer=None, charges=None, taux=1000, tva=0, total_appele=60000)).statut == 'non_calculee'

def test_lecture_figee_et_calcul_vivant_donnent_les_memes_montants_sur_les_oracles_de_la_spec():

    cas = [
        (50000, 5000, 'ht', 1000, (50000, 5000, 55000, 60000)),
        (50000, 5000, 'ttc', 1000, (45455, 4545, 50000, 55000)),
        (25000, 2500, 'ht', 1000, (25000, 2500, 27500, 30000)),
        (50002, 0, 'ht', 1000, (50002, 5000, 55002, 55002)),
        (300009, 12000, 'ht', 1000, (300009, 30001, 330010, 342010)),
        (900028, 36000, 'ht', 1000, (900028, 90003, 990031, 1026031)),
        (4, 0, 'ht', 1000, (4, 0, 4, 4)),
    ]
    for loyer, charges, nature, taux, attendu in cas:
        v = tva_echeance(loyer, charges, 0, ctx('taxe', nature, taux))
        assert (v.base_ht, v.tva, v.loyer_ttc, v.total) == attendu, (loyer, nature)
        couple_tva = v.tva_en_sus
        f = tva_du_flux(flux(loyer=loyer, charges=charges, taux=taux, tva=couple_tva))
        assert (f.base_ht, f.tva, f.loyer_ttc, f.total) == attendu, (loyer, nature)

def test_o15_cas_trimestriel_fictif_saisi_par_mois_donne_un_centime_de_moins_que_le_trimestre():
    mensuel = tva_echeance(300009, 12000, 0, V_HT)
    assert mensuel.tva == 30001
    assert (3 * mensuel.base_ht, 3 * mensuel.tva, 3 * mensuel.charges_hors_base) == (900027, 90003, 36000)
    assert 3 * mensuel.total == 1026030
    assert tva_echeance(900028, 36000, 0, V_HT).total == 1026031

F1 = flux(taux=None)
F2 = flux(taux=0)
F3 = flux(taux=1000, tva=5000)
FIGES = {'F1': F1, 'F2': F2, 'F3': F3}
VIVANTS = {'V1': ctx('sans_carte'), 'V2': ctx('non_taxe'), 'V3': ctx('a_renseigner', motif='taux'), 'V4': V_HT}

MATRICE = {
    ('F1', 'V1'): (False, True), ('F1', 'V2'): (False, True), ('F1', 'V3'): (True, True), ('F1', 'V4'): (False, True),
    ('F2', 'V1'): (False, True), ('F2', 'V2'): (False, True), ('F2', 'V3'): (True, True), ('F2', 'V4'): (False, True),
    ('F3', 'V1'): (True, False), ('F3', 'V2'): (True, False), ('F3', 'V3'): (True, False), ('F3', 'V4'): (False, True),
}
CASES = [(f, v, d) for f in FIGES for v in VIVANTS for d in te.DOCUMENTS]

@pytest.mark.parametrize('f,v,document', CASES)
def test_matrice_7_4_case_par_case(f, v, document):
    figee = tva_du_flux(FIGES[f])
    c = confrontation_tva(figee, VIVANTS[v], 50000, 5000, 0, document)
    bloquant, corps = MATRICE[(f, v)]
    if (f, v) in (('F1', 'V4'), ('F2', 'V4')):
        bloquant = document == 'avis'
    assert c.bloquant is bloquant
    assert c.corps_rendu is corps
    assert c.cas == f"{f}x{v}"

    if c.bloquant:
        assert c.message
        assert ligne_retiree(c, 'M. X') is not None and 'M. X' in ligne_retiree(c, 'M. X')
    else:
        assert ligne_retiree(c, 'M. X') is None

def test_un_document_inconnu_est_refuse():
    with pytest.raises(ValueError):
        confrontation_tva(tva_du_flux(F1), V_HT, 50000, 5000, 0, 'facture')

@pytest.mark.parametrize('f', ['F1', 'F2'])
def test_f1_f2_x_v4_seul_l_avis_bloque_relance_et_solde_portent_la_phrase_et_le_signal(f):
    figee = tva_du_flux(FIGES[f])
    avis = confrontation_tva(figee, V_HT, 50000, 5000, 0, 'avis')
    assert avis.bloquant and avis.corps_rendu and avis.phrase is None
    assert avis.message == ("Avis bloqué : cette échéance a été créée sans calcul de TVA, alors que le bien Adresse BX est "
                            "soumis à la TVA. Cet avis réclamerait 550,00 €, sans la TVA. Utilisez « Calculer la TVA de "
                            "cette échéance », puis imprimez ou envoyez l'avis.")
    assert ligne_retiree(avis, 'M. Dupont') == "M. Dupont : non envoyé, TVA non calculée sur cette échéance."
    for doc in ('quittance', 'recu', 'relance', 'solde'):
        c = confrontation_tva(figee, V_HT, 50000, 5000, 0, doc)
        assert not c.bloquant
        assert c.phrase == "TVA non calculée sur ce document : les sommes ci-dessus ne comprennent pas la TVA de ce loyer."
        assert c.message == ("TVA non calculée sur cette échéance : elle a été créée sans calcul de TVA. Montant appelé : "
                             "550,00 €, sans TVA. Pour l'ajouter : « Calculer la TVA de cette échéance », sur l'avis du mois.")
    ecran = confrontation_tva(figee, V_HT, 50000, 5000, 0, 'ecran')
    assert not ecran.bloquant and ecran.phrase is None and ecran.message.startswith('TVA non calculée sur cette échéance')

def test_f1_x_v3_texte_du_bandeau_du_5_pour_chaque_motif_et_ligne_retiree():
    figee = tva_du_flux(F1)
    attendus = {
        'taux': "le taux de TVA manque",
        'nature': "il manque la nature du loyer saisi : hors taxe ou TVA comprise",
        'contradiction': "un taux de TVA est saisi alors que le loyer est déclaré non soumis",
    }
    for motif, texte in attendus.items():
        c = confrontation_tva(figee, ctx('a_renseigner', motif=motif), 50000, 5000, 0, 'avis')
        assert c.message == (f"TVA à renseigner : la fiche du bien Adresse BX ne permet pas de calculer la TVA de ce loyer "
                             f"({texte}). Ce document ne peut être ni imprimé ni envoyé. Complétez la fiche du bien, puis "
                             f"utilisez « Calculer la TVA de cette échéance », sur l'avis du mois.")
        assert ligne_retiree(c, 'Mme Y') == "Mme Y : non envoyé, TVA à renseigner sur la fiche du bien."

def test_f3_x_v3_ajoute_que_l_echeance_porte_une_tva_figee_et_ne_rend_pas_le_corps():
    c = confrontation_tva(tva_du_flux(F3), VIVANTS['V3'], 50000, 5000, 0, 'quittance')
    assert c.bloquant and not c.corps_rendu
    assert c.message.startswith("TVA à renseigner : la fiche du bien Adresse BX")
    assert c.message.endswith(" Cette échéance porte une TVA figée.")

def test_m_ns_bien_devenu_non_soumis_cite_l_appele_pas_le_montant_de_la_tva():
    c = confrontation_tva(tva_du_flux(F3), VIVANTS['V2'], 50000, 5000, 0, 'avis')
    assert c.cas == 'F3xV2' and c.bloquant and not c.corps_rendu
    assert c.message == ("Document bloqué : cette échéance a été créée avec de la TVA, mais le bien Adresse BX n'est plus "
                         "soumis à la TVA. Aucun document ne peut montrer cette TVA. Montant appelé aujourd'hui : 600,00 €. "
                         "Si la TVA n'était pas due : « Recalculer la TVA de cette échéance », sur l'avis du mois, la retire. Si elle était due : "
                         "corrigez la fiche.")
    assert ligne_retiree(c, 'X') == "X : non envoyé, TVA figée sur un bien qui n'est plus soumis."
    for interdit in ('50,00', 'TVA 10 %', 'HT'):
        assert interdit not in c.message

def test_m_ns_societe_sans_carte_motif_la_societe_n_a_plus_de_carte():
    c = confrontation_tva(tva_du_flux(F3), VIVANTS['V1'], 50000, 5000, 0, 'avis')
    assert c.cas == 'F3xV1' and "la société n'a plus de carte de TVA." in c.message
    assert 'Montant appelé aujourd\'hui : 600,00 €.' in c.message

def test_m_diff_taux_change_de_10_a_20_le_document_suit_le_fige_signal_non_bloquant():
    c = confrontation_tva(tva_du_flux(F3), ctx('taxe', 'ht', 2000), 50000, 5000, 0, 'avis')
    assert (c.cas, c.bloquant, c.corps_rendu) == ('F3xV4_diff', False, True)
    assert c.message == ("TVA figée à la création de l'échéance : 10 %, 50,00 €. Avec la fiche du bien d'aujourd'hui, elle "
                         "serait de 100,00 € au taux de 20 %. Le document suit la valeur figée. Pour suivre la fiche : "
                         "« Recalculer la TVA de cette échéance », sur l'avis du mois.")

def test_m_diff_nature_changee_de_hors_taxe_a_tva_comprise():
    c = confrontation_tva(tva_du_flux(F3), V_TTC, 50000, 5000, 0, 'quittance')
    assert (c.cas, c.bloquant) == ('F3xV4_diff', False)
    assert "elle serait de 45,45 € au taux de 10 %" in c.message and "10 %, 50,00 €" in c.message

def test_f3_x_v4_montants_egaux_aucun_signal_meme_si_la_nature_differe_par_construction():
    c = confrontation_tva(tva_du_flux(F3), V_HT, 50000, 5000, 0, 'avis')
    assert (c.cas, c.bloquant, c.message) == ('F3xV4', False, None)

    franchise = tva_du_flux(flux(loyer=0, charges=5000, taux=1000, tva=0))
    for fiche in (V_HT, V_TTC):
        assert confrontation_tva(franchise, fiche, 0, 5000, 0, 'avis').cas == 'F3xV4'

    petit = tva_du_flux(flux(loyer=4, charges=0, taux=1000, tva=0))
    for fiche in (V_HT, V_TTC):
        assert confrontation_tva(petit, fiche, 4, 0, 0, 'avis').cas == 'F3xV4'

    assert confrontation_tva(franchise, ctx('taxe', 'ht', 2000), 0, 5000, 0, 'avis').cas == 'F3xV4'

def test_o17_loyer_reecrit_sans_recalcul_est_liste_tva_en_sus_figee_0_fiche_du_jour_50():
    figee = tva_du_flux(flux(loyer=50000, charges=5000, taux=1000, tva=0))
    assert (figee.nature, figee.base_ht, figee.tva, figee.total) == ('ttc', 45455, 4545, 55000)
    c = confrontation_tva(figee, V_HT, 50000, 5000, 0, 'avis')
    assert c.cas == 'F3xV4_diff' and 'figée à la création' in c.message

def test_la_comparaison_se_fait_sur_le_loyer_fige_et_la_remise_du_flux():
    figee = tva_du_flux(flux(taux=1000, tva=5000, remise_base=1000))
    assert confrontation_tva(figee, V_HT, 50000, 5000, 1000, 'avis').cas == 'F3xV4'

def test_le_pied_par_defaut_est_la_ligne_1_seule():
    assert te.PIED_TVA_VARIANTE == 'ligne_1'
    assert lignes_pied_tva() == ["Ce document ne vaut pas facture."]
    assert lignes_pied_tva(nom_societe='SCI Le Saule') == ["Ce document ne vaut pas facture."]

def test_pied_les_trois_variantes():
    assert lignes_pied_tva('ligne_1', 'SCI Le Saule') == ["Ce document ne vaut pas facture."]
    assert lignes_pied_tva('lignes_1_et_2', 'SCI Le Saule') == ["Ce document ne vaut pas facture.",
                                                              "Facture : à émettre par SCI Le Saule."]
    assert lignes_pied_tva('aucune', 'SCI Le Saule') == []
    assert te.VARIANTES_PIED_TVA == ('ligne_1', 'lignes_1_et_2', 'aucune')
    with pytest.raises(ValueError):
        lignes_pied_tva('deux_lignes')

def test_pied_lit_le_reglage_unique_au_moment_de_l_appel(monkeypatch):
    monkeypatch.setattr(te, 'PIED_TVA_VARIANTE', 'aucune')
    assert lignes_pied_tva() == []
    monkeypatch.setattr(te, 'PIED_TVA_VARIANTE', 'lignes_1_et_2')
    assert len(lignes_pied_tva(nom_societe='X')) == 2

def test_pied_la_ligne_2_n_est_jamais_le_defaut():
    assert 'à émettre' not in ' '.join(lignes_pied_tva())

def test_pied_les_docstrings_des_constantes_portent_la_phrase_du_fondement():
    arbre = ast.parse((RACINE_APP / 'db' / 'fiscal' / 'tva_echeance.py').read_text(encoding='utf-8'))
    corps = arbre.body
    trouves = {}
    for i, noeud in enumerate(corps[:-1]):
        if isinstance(noeud, ast.Assign) and getattr(noeud.targets[0], 'id', '') in (
                'PIED_TVA_PAS_FACTURE', 'PIED_TVA_A_EMETTRE', 'PIED_TVA_REFERENCE'):
            suivant = corps[i + 1]
            trouves[noeud.targets[0].id] = (isinstance(suivant, ast.Expr) and isinstance(suivant.value, ast.Constant)
                                            and suivant.value.value)
    assert set(trouves) == {'PIED_TVA_PAS_FACTURE', 'PIED_TVA_A_EMETTRE', 'PIED_TVA_REFERENCE'}
    for nom, doc in trouves.items():
        assert doc and 'R-TVALOY-FONDEMENT-PIED' in doc, nom
    assert te.FONDEMENT_PIED_TVA == ("Fondement : renvoi R-TVALOY-FONDEMENT-PIED. L'effet en droit de la formule « Ce document "
                                     "ne vaut pas facture » est NON TROUVÉ. Le seul texte LU sur la qualification donnée par "
                                     "les parties dit qu'elle ne compte pas (BOI-TVA-DECLA-30-20-10, introduction).")

def test_formats_des_montants_et_des_taux():
    assert format_euros(60000) == '600,00 €' and format_euros(5) == '0,05 €' and format_euros(-1500) == '-15,00 €'
    assert format_euros(1026031) == '10 260,31 €' and format_euros(0) == '0,00 €'
    assert [libelle_taux(t) for t in (1000, 2000, 550, 850, 210, 225)] == ['10 %', '20 %', '5,5 %', '8,5 %', '2,1 %', '2,25 %']

def test_le_module_ne_contient_aucune_formule_de_tva_ni_flottant():
    source = (RACINE_APP / 'db' / 'fiscal' / 'tva_echeance.py').read_text(encoding='utf-8')
    arbre = ast.parse(source)
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Constant) and isinstance(noeud.value, float):
            pytest.fail(f"flottant littéral ligne {noeud.lineno}")
    calculs = {'tva_echeance', 'tva_du_flux', '_echeance_taxee', '_echeance_sans_tva', 'confrontation_tva',
               '_montants_differents'}
    vus = set()
    for fonction in ast.walk(arbre):
        if isinstance(fonction, ast.FunctionDef) and fonction.name in calculs:
            vus.add(fonction.name)
            for noeud in ast.walk(fonction):
                if isinstance(noeud, ast.BinOp) and isinstance(noeud.op, (ast.Mult, ast.Div, ast.FloorDiv, ast.Pow)):
                    pytest.fail(f"{fonction.name} : multiplication ou division ligne {noeud.lineno} : toute TVA vient de `tva_du_loyer`")
                if isinstance(noeud, ast.Name) and noeud.id in ('float', 'round'):
                    pytest.fail(f"{fonction.name} : {noeud.id} ligne {noeud.lineno}")
    assert vus == calculs
    assert 'tva_du_loyer' in source

def test_le_module_est_importable_seul_en_processus_neuf_et_les_deux_modules_du_cycle_aussi(tmp_path):
    """Documentation retirée de la version publique."""
    for module in ('db.fiscal.tva_echeance', 'db.loyers', 'db.ventilation_loyers'):
        script = tmp_path / f"import_{module.replace('.', '_')}.py"
        script.write_text(f'import sys\nsys.path.insert(0, {str(RACINE_APP)!r})\nimport {module}\nprint("ok")\n', encoding='utf-8')
        r = subprocess.run([sys.executable, '-I', str(script)], cwd=str(tmp_path), stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=180)
        assert r.returncode == 0 and 'ok' in r.stdout, (module, r.stderr[-800:])

def test_le_module_n_importe_db_loyers_ni_db_ventilation_loyers_qu_a_l_interieur_des_fonctions():
    arbre = ast.parse((RACINE_APP / 'db' / 'fiscal' / 'tva_echeance.py').read_text(encoding='utf-8'))
    for noeud in arbre.body:
        if isinstance(noeud, (ast.Import, ast.ImportFrom)):
            nom = (noeud.module or '') if isinstance(noeud, ast.ImportFrom) else ' '.join(a.name for a in noeud.names)
            assert 'loyers' not in nom and 'ventilation' not in nom, nom

def test_aucun_module_du_calcul_de_l_ir_n_importe_le_module_neuf():

    for chemin in (RACINE_APP / 'db' / 'fiscal').glob('*.py'):
        if chemin.name in ('tva_echeance.py', 'tva_lmnp.py'):
            continue
        assert 'tva_echeance' not in chemin.read_text(encoding='utf-8', errors='replace'), chemin.name
    arbre = ast.parse((RACINE_APP / 'db' / 'fiscal' / 'tva_lmnp.py').read_text(encoding='utf-8-sig'))
    for noeud in arbre.body:
        if isinstance(noeud, (ast.Import, ast.ImportFrom)):
            nom = (noeud.module or '') if isinstance(noeud, ast.ImportFrom) else ' '.join(a.name for a in noeud.names)
            assert 'tva_echeance' not in nom, f"tva_lmnp.py : import de tête de {nom} (cycle : import local seulement)"
