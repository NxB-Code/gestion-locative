# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import ast
import html
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from db import ca3_deposees as tva
from services import controle_tva as ct
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import formulaires_rendus, lecture, sql
from tests.ec1a_outils import societe as semer_societe

SOC = 'SOC-S5'
ZZ = 'SOC-ZZ'
EX25 = 'EX-%s-2025-01-01' % SOC
EX26 = 'EX-%s-2026-01-01' % SOC
EX_ZZ = 'EX-%s-2025-01-01' % ZZ
T1 = ('2025-01-01', '2025-03-31')
T2 = ('2025-04-01', '2025-06-30')
T3 = ('2025-07-01', '2025-09-30')
T4 = ('2025-10-01', '2025-12-31')
RACINE = Path(__file__).resolve().parent.parent

def ligne_ca3(ident, periode, net, soc=SOC):
    """Documentation retirée de la version publique."""
    return {'id': ident, 'id_societe': soc, 'periode_debut': periode[0], 'periode_fin': periode[1], 'annule_id': None,
            'tva_collectee_euros': net, 'tva_deductible_euros': 0, 'credit_impute_euros': 0, 'credit_a_reporter_euros': 0,
            'net_a_payer_euros': net, 'l25_euros': 0, 'l26_euros': 0, 'laa_euros': 0, 'l15_euros': 0, 'l5b_euros': 0,
            'l21_euros': 0, 'l2c_euros': 0}

def ligne_compta(ident, periode, centimes, soc=SOC):
    return {'id': ident, 'id_societe': soc, 'periode_debut': periode[0], 'periode_fin': periode[1], 'annule_id': None,
            'collectee_centimes': centimes, 'deductible_centimes': 0}

def ligne_prelevement(ident, periode, montant, soc=SOC):
    return {'id': ident, 'id_societe': soc, 'periode_debut': periode[0], 'periode_fin': periode[1],
            'montant_centimes': montant, 'annule_id': None}

def corps(reponse):
    return reponse.get_data(as_text=True)

def page(app_test, url, statut=200):
    reponse = app_test.get(url)
    assert reponse.status_code == statut, (url, reponse.status_code)
    return corps(reponse)

def liens(html_page):
    """Documentation retirée de la version publique."""
    html_page = re.sub(r'<template\b.*?</template>', '', html_page, flags=re.S)
    return [(html.unescape(h), re.sub(r'<[^>]+>', '', t).strip())
            for h, t in re.findall(r'<a\b[^>]*\bhref="([^"]*)"[^>]*>(.*?)</a>', html_page, re.S)]

def parametres(href):
    return parse_qs(urlsplit(href).query)

def sans_choix_de_societe(html_page):
    """Documentation retirée de la version publique."""
    return re.sub(r'<div[^>]*data-testid="tva-choix-(societe|exercice)">.*?</div>', '', html_page, flags=re.S)

def formulaire(html_page, *champs):
    """Documentation retirée de la version publique."""
    for action, rendus in formulaires_rendus(html_page):
        if all(c in dict(rendus) for c in champs):
            return action, dict(rendus)
    raise AssertionError('formulaire absent : %s' % (champs,))

def societe_retenue(html_page):
    """Documentation retirée de la version publique."""
    choix = re.search(r'data-testid="tva-choix-societe">(.*?)</div>', html_page, re.S).group(1)
    return [parse_qs(urlsplit(html.unescape(h)).query).get('societe', [''])[0]
            for h in re.findall(r'<a\b[^>]*href="([^"]*)"[^>]*aria-current="page"', choix)]

def formulaires_tva(html_page):
    return [(a, dict(r)) for a, r in formulaires_rendus(html_page) if (a or '').startswith('/tva/')]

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

def semer_ca3(db, periode, net, soc=SOC):
    sql(db, "INSERT INTO ca3_deposees (id_societe, periode_debut, periode_fin, tva_collectee_euros, tva_deductible_euros, "
            "credit_impute_euros, net_a_payer_euros, credit_a_reporter_euros, date_depot, reference) "
            "VALUES (?, ?, ?, 0, 0, 0, ?, 0, ?, 'semis')", (soc, periode[0], periode[1], net, periode[1]))

def semer_compta(db, periode, centimes, soc=SOC):
    sql(db, "INSERT INTO tva_comptabilisee (id_societe, periode_debut, periode_fin, collectee_centimes, deductible_centimes, "
            "origine) VALUES (?, ?, ?, ?, 0, 'semis')", (soc, periode[0], periode[1], centimes))

def semer_prelevement(db, periode, montant, soc=SOC):
    sql(db, "INSERT INTO tva_prelevements (id_societe, date_prelevement, montant_centimes, periode_debut, periode_fin) "
            "VALUES (?, ?, ?, ?, ?)", (soc, periode[1], montant, periode[0], periode[1]))

def semer_releve(db, ident, jour, libelle, montant, societe=SOC):
    sql(db, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe) VALUES (?, ?, ?, ?, 'debit', ?)",
        (ident, jour, libelle, montant, societe))

def compter(db, table):
    return sql(db, 'SELECT COUNT(*) FROM %s' % table)[0][0]

@pytest.fixture
def base(db_test):
    """Documentation retirée de la version publique."""
    semer_societe(db_test, SOC, regime_2026='2065-IS')
    semer_societe(db_test, ZZ, regime_2026='2065-IS')
    sql(db_test, "UPDATE societes SET assujetti_tva = 1 WHERE id_societe IN (?, ?)", (SOC, ZZ))
    semer_exercice(db_test, '2025-01-01', '2025-12-31', statut='ouvert', id_societe=SOC)
    semer_exercice(db_test, '2026-01-01', '2026-12-31', statut='ouvert', id_societe=SOC)
    semer_exercice(db_test, '2025-01-01', '2025-12-31', statut='ouvert', id_societe=ZZ)
    sql(db_test, "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_periodicite', 'trimestrielle', ?)", (SOC,))
    sql(db_test, "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    return db_test

EX_DECALE = {'date_debut': '2025-06-01', 'date_fin': '2026-05-31'}
T2_25, T3_25, T4_25, T1_26 = T2, T3, T4, ('2026-01-01', '2026-03-31')
JUIN_25 = ('2025-06-01', '2025-06-30')
AVR_MAI_26 = ('2026-04-01', '2026-05-31')

def decale_pur(prelevements=()):
    """Documentation retirée de la version publique."""
    ca3 = [ligne_ca3(1, T2_25, 300), ligne_ca3(2, T3_25, 250), ligne_ca3(3, T4_25, 300), ligne_ca3(4, T1_26, 250)]
    compta = [ligne_compta(1, JUIN_25, 10000), ligne_compta(2, T3_25, 25000), ligne_compta(3, T4_25, 30000),
              ligne_compta(4, T1_26, 25000), ligne_compta(5, AVR_MAI_26, 50000)]
    return ct.controle_exercice(EX_DECALE, 'trimestrielle', compta, ca3, list(prelevements))

def test_s5_b1_pur_exercice_decale_l_ecart_de_f2_est_a_servir_avec_le_motif_et_f1_reste_juste():
    controle = decale_pur([ligne_prelevement(1, T2_25, 31000), ligne_prelevement(2, T3_25, 25000),
                           ligne_prelevement(3, T4_25, 30000), ligne_prelevement(4, T1_26, 25000)])
    cumul = controle.cumul
    assert (cumul.comptabilisee.valeur, cumul.deposee.valeur) == (140000, 110000)
    assert cumul.ecarts.comptabilisee_deposee is None
    assert (cumul.ecart_arrondi, cumul.ecart_explique, controle.ecart_rouge) == (False, False, False)
    assert cumul.motif_decalage == ("exercice décalé sur les périodes de TVA : la déposée couvre du 01/04/2025 au 31/03/2026, "
                                    "la comptabilisée du 01/06/2025 au 31/05/2026 ; comparez période par période")
    assert cumul.ecarts.net_prelevee == 110000 - 111000
    f1 = {p.etiquette: p for p in controle.periodes}
    assert [f1[e].ecarts.comptabilisee_deposee for e in ('T3 2025', 'T4 2025', 'T1 2026')] == [0, 0, 0]
    assert controle.f1_calculable is True

def test_s5_b1_temoin_exercice_civil_l_ecart_est_servi():
    ca3 = [ligne_ca3(i + 1, t, n) for i, (t, n) in enumerate(((T1, 300), (T2, 250), (T3, 300), (T4, 250)))]
    compta = [ligne_compta(i + 1, t, c) for i, (t, c) in enumerate(((T1, 30000), (T2, 25000), (T3, 30000), (T4, 28000)))]
    cumul = ct.controle_exercice({'date_debut': '2025-01-01', 'date_fin': '2025-12-31'}, 'trimestrielle', compta, ca3, []).cumul
    assert cumul.ecarts.comptabilisee_deposee == 3000 and cumul.motif_decalage == ''

def test_s5_b1_temoins_mensuelle_et_annuelle_sur_le_meme_exercice_decale_sont_servies():
    mois = [('2025-%02d-01' % m, '2025-%02d-%02d' % (m, 30 if m in (6, 9, 11) else 31)) for m in range(6, 13)]
    mois += [('2026-01-01', '2026-01-31'), ('2026-02-01', '2026-02-28'), ('2026-03-01', '2026-03-31'), ('2026-04-01', '2026-04-30'),
             ('2026-05-01', '2026-05-31')]
    ca3 = [ligne_ca3(i + 1, m, 10) for i, m in enumerate(mois)]
    compta = [ligne_compta(i + 1, m, 1000) for i, m in enumerate(mois)]
    cumul = ct.controle_exercice(EX_DECALE, 'mensuelle', compta, ca3, []).cumul
    assert cumul.ecarts.comptabilisee_deposee == 0 and cumul.motif_decalage == ''
    annuelle = ct.controle_exercice(EX_DECALE, 'annuelle', [ligne_compta(1, ('2025-06-01', '2026-05-31'), 40000)],
                                    [ligne_ca3(1, ('2025-06-01', '2026-05-31'), 300)], []).cumul
    assert annuelle.ecarts.comptabilisee_deposee == 10000 and annuelle.motif_decalage == ''

def test_s5_b1_bord_la_derniere_periode_seule_decalee_suffit():
    """Documentation retirée de la version publique."""
    exercice = {'date_debut': '2025-01-01', 'date_fin': '2026-02-28'}
    ca3 = [ligne_ca3(i + 1, t, 100) for i, t in enumerate((T1, T2, T3, T4))]
    compta = [ligne_compta(1, ('2025-01-01', '2026-02-28'), 50000)]
    cumul = ct.controle_exercice(exercice, 'trimestrielle', compta, ca3, []).cumul
    assert cumul.ecarts.comptabilisee_deposee is None and 'du 01/01/2025 au 31/12/2025' in cumul.motif_decalage

def test_s5_b1_bord_la_premiere_periode_seule_decalee_suffit():
    """Documentation retirée de la version publique."""
    exercice = {'date_debut': '2025-02-01', 'date_fin': '2025-12-31'}
    ca3 = [ligne_ca3(i + 1, t, 100) for i, t in enumerate((T1, T2, T3, T4))]
    compta = [ligne_compta(1, ('2025-02-01', '2025-12-31'), 50000)]
    cumul = ct.controle_exercice(exercice, 'trimestrielle', compta, ca3, []).cumul
    assert cumul.ecarts.comptabilisee_deposee is None and 'du 01/01/2025 au 31/12/2025' in cumul.motif_decalage
    assert 'la comptabilisée du 01/02/2025 au 31/12/2025' in cumul.motif_decalage

def test_s5_b1_sans_ca3_ou_sans_comptabilisee_pas_de_motif_superflu():
    """Documentation retirée de la version publique."""
    compta = [ligne_compta(1, ('2025-06-01', '2026-05-31'), 140000)]
    sans_ca3 = ct.controle_exercice(EX_DECALE, 'trimestrielle', compta, [], []).cumul
    assert sans_ca3.ecarts.comptabilisee_deposee is None and sans_ca3.motif_decalage == ''
    ca3 = [ligne_ca3(1, T2_25, 300)]
    sans_compta = ct.controle_exercice(EX_DECALE, 'trimestrielle', [], ca3, []).cumul
    assert sans_compta.ecarts.comptabilisee_deposee is None and sans_compta.motif_decalage == ''

@pytest.fixture
def base_decale(db_test):
    """Documentation retirée de la version publique."""
    semer_societe(db_test, SOC, regime_2026='2065-IS')
    sql(db_test, "UPDATE societes SET assujetti_tva = 1 WHERE id_societe = ?", (SOC,))
    semer_exercice(db_test, '2025-06-01', '2026-05-31', statut='ouvert', id_societe=SOC)
    sql(db_test, "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_periodicite', 'trimestrielle', ?)", (SOC,))
    for periode, net in ((T2_25, 300), (T3_25, 250), (T4_25, 300), (T1_26, 250)):
        semer_ca3(db_test, periode, net)
    for periode, centimes in ((JUIN_25, 10000), (T3_25, 25000), (T4_25, 30000), (T1_26, 25000), (AVR_MAI_26, 50000)):
        semer_compta(db_test, periode, centimes)
    return db_test

def etat(page_html, testid):
    trouve = re.search(r'<span[^>]*data-testid="%s"[^>]*>' % re.escape(testid), page_html)
    assert trouve, testid
    return re.search(r'data-etat="([a-z_]+)"', trouve.group(0)).group(1)

def test_s5_b1_page_exercice_decale_ecart_a_servir_et_motif_visible(base_decale, app_test):
    html_page = page(app_test, '/tva/controle?societe=%s' % SOC)
    assert etat(html_page, 'ecart-comptabilisee-deposee') == 'a_servir'
    motif = re.search(r'data-testid="motif-exercice-decale"[^>]*>(.*?)</', html_page, re.S)
    assert motif and 'exercice décalé sur les périodes de TVA' in motif.group(1)
    assert 'du 01/04/2025 au 31/03/2026' in motif.group(1) and 'du 01/06/2025 au 31/05/2026' in motif.group(1)
    assert 'data-testid="tva-seuil-arrondi"' not in html_page
    assert 'data-etat="ecart"' not in html_page.split('data-testid="tva-periodes"')[0]

def test_s5_b1_page_temoin_exercice_civil_sert_la_valeur_sans_motif(base, app_test):
    for periode, net, centimes in ((T1, 300, 30000), (T2, 250, 25000), (T3, 300, 30000), (T4, 250, 28000)):
        semer_ca3(base, periode, net)
        semer_compta(base, periode, centimes)
    html_page = page(app_test, '/tva/controle?societe=%s&exercice=%s' % (SOC, EX25))
    assert etat(html_page, 'ecart-comptabilisee-deposee') == 'ecart'
    assert 'motif-exercice-decale' not in html_page

EX_CIVIL_2025 = {'date_debut': '2025-01-01', 'date_fin': '2025-12-31'}
JAN_FEV = ('2025-01-01', '2025-02-28')

def civil_pur(prelevements, periodicite='trimestrielle', avec_compta=True):
    compta = [ligne_compta(i + 1, t, 10000) for i, t in enumerate((T1, T2, T3, T4))] if avec_compta else []
    ca3 = [ligne_ca3(i + 1, t, 100) for i, t in enumerate((T1, T2, T3, T4))]
    return ct.controle_exercice(EX_CIVIL_2025, periodicite, compta, ca3, prelevements)

def test_s5_b2_pur_le_prelevement_hors_periodicite_a_sa_ligne_f1_et_la_somme_des_lignes_vaut_le_cumul():
    controle = civil_pur([ligne_prelevement(1, T1, 30000), ligne_prelevement(2, T3, 25000), ligne_prelevement(3, JAN_FEV, 40000)])
    assert controle.cumul.prelevee.valeur == 95000
    assert sum(p.prelevee or 0 for p in controle.periodes) == 95000
    hors = [p for p in controle.periodes if p.hors_periodicite]
    assert [(p.debut, p.fin, p.prelevee) for p in hors] == [('2025-01-01', '2025-02-28', 40000)]
    assert [(p.etiquette, p.comptabilisee, p.ecarts.net_prelevee) for p in hors] == [('du 01/01/2025 au 28/02/2025', None, None)]
    assert [(p.debut, p.prelevee) for p in controle.periodes if not p.hors_periodicite and p.prelevee is not None] == [
        ('2025-01-01', 30000), ('2025-07-01', 25000)]

def test_s5_b2_pur_le_bloc_liste_chaque_prelevement_hors_periodicite_avec_son_id():
    controle = civil_pur([ligne_prelevement(7, JAN_FEV, 40000), ligne_prelevement(9, ('2025-05-05', '2025-05-31'), 1500),
                          ligne_prelevement(8, T2, 20000)])
    assert [(h[0], h[1], h[3]) for h in controle.cumul.prelevements_hors_periodicite] == [
        ('2025-01-01', '2025-02-28', 7), ('2025-05-05', '2025-05-31', 9)]
    assert controle.cumul.prelevements_hors_periodicite[0][2] == 'du 01/01/2025 au 28/02/2025'

def test_s5_b2_pur_sans_comptabilisee_le_bloc_est_la_et_f1_n_est_pas_calculable():
    controle = civil_pur([ligne_prelevement(1, JAN_FEV, 40000)], avec_compta=False)
    assert controle.f1_calculable is False
    assert [h[3] for h in controle.cumul.prelevements_hors_periodicite] == [1]

def test_s5_b2_pur_periodicite_a_renseigner_les_bornes_du_prelevement_entrent_dans_l_union():
    controle = ct.controle_exercice(EX_CIVIL_2025, None, [ligne_compta(1, T1, 10000)], [ligne_ca3(1, T3, 100)],
                                    [ligne_prelevement(1, JAN_FEV, 40000)])
    assert [(p.debut, p.fin) for p in controle.periodes] == [('2025-01-01', '2025-02-28'), T1, T3]
    assert controle.cumul.prelevee.valeur == 40000
    assert sum(p.prelevee or 0 for p in controle.periodes) == 40000

def test_s5_b2_pur_temoin_prelevements_aux_bornes_attendues_aucun_bloc_aucune_ligne_en_plus():
    controle = civil_pur([ligne_prelevement(1, T1, 30000), ligne_prelevement(2, T4, 25000)])
    assert controle.cumul.prelevements_hors_periodicite == []
    assert [p.hors_periodicite for p in controle.periodes] == [False] * 4

def test_s5_b2_pur_une_ca3_et_un_prelevement_de_memes_bornes_hors_periodicite_font_une_seule_ligne():
    ca3 = [ligne_ca3(1, JAN_FEV, 100)]
    controle = ct.controle_exercice(EX_CIVIL_2025, 'trimestrielle', [], ca3, [ligne_prelevement(1, JAN_FEV, 40000)])
    lignes = [p for p in controle.periodes if (p.debut, p.fin) == JAN_FEV]
    assert len(lignes) == 1 and lignes[0].hors_periodicite and lignes[0].prelevee == 40000 and lignes[0].net_a_payer == 10000

@pytest.fixture
def base_b2(base):
    for periode in (T1, T2, T3, T4):
        semer_ca3(base, periode, 100)
    semer_prelevement(base, JAN_FEV, 40000)
    return base

def test_s5_b2_page_le_bloc_est_visible_meme_si_f1_n_est_pas_calculable_avec_son_lien(base_b2, app_test):
    html_page = page(app_test, '/tva/controle?societe=%s&exercice=%s' % (SOC, EX25))
    assert 'data-testid="tva-periodes"' not in html_page
    bloc = re.search(r'<div[^>]*data-testid="prelevement-hors-periodicite"[^>]*>(.*?)</div>', html_page, re.S)
    assert bloc, 'bloc absent'
    assert 'du 01/01/2025 au 28/02/2025' in bloc.group(1)
    lien = [h for h, _t in liens(bloc.group(0)) if h.startswith('/tva/prelevements')]
    identifiant = sql(base_b2, "SELECT id FROM tva_prelevements")[0][0]
    assert len(lien) == 1 and lien[0].endswith('#prelevement-%d' % identifiant)
    assert parametres(lien[0]).get('societe') == [SOC] and parametres(lien[0]).get('exercice') == [EX25]

def test_s5c1_o3_le_lien_d_un_prelevement_hors_periodicite_dit_le_rattacher_ou_le_ressaisir(base_b2, app_test):
    """Documentation retirée de la version publique."""
    html_page = page(app_test, '/tva/controle?societe=%s&exercice=%s' % (SOC, EX25))
    bloc = re.search(r'<div[^>]*data-testid="prelevement-hors-periodicite"[^>]*>(.*?)</div>', html_page, re.S).group(1)
    textes = [t for h, t in liens(bloc) if h.startswith('/tva/prelevements')]
    assert textes == ['le voir (annuler le rattachement, puis le rattacher ou le ressaisir)']
    assert 'de nouveau' not in bloc

def test_s5_b2_page_avec_f1_calculable_la_ligne_et_le_bloc_sont_la(base_b2, app_test):
    for periode in (T1, T2, T3, T4):
        semer_compta(base_b2, periode, 10000)
    html_page = page(app_test, '/tva/controle?societe=%s&exercice=%s' % (SOC, EX25))
    assert 'data-testid="prelevement-hors-periodicite"' in html_page
    assert re.search(r'data-testid="tva-periode" data-debut="2025-01-01" data-fin="2025-02-28" data-hors-periodicite="1"', html_page)

def test_s5_b2_page_temoin_prelevement_aux_bornes_attendues_aucun_bloc(base, app_test):
    semer_ca3(base, T1, 100)
    semer_prelevement(base, T1, 10000)
    html_page = page(app_test, '/tva/controle?societe=%s&exercice=%s' % (SOC, EX25))
    assert 'prelevement-hors-periodicite' not in html_page

ECRANS = ('controle', 'ca3', 'comptabilisee', 'prelevements', 'omissions', 'tiers')
LIBELLES_SAISIE = ('Saisir la TVA comptabilisée', 'Saisir une déclaration de TVA', 'Rattacher les prélèvements', 'la saisir')

@pytest.fixture
def base_b3(base):
    """Documentation retirée de la version publique."""
    semer_ca3(base, T1, 100)
    semer_compta(base, T1, 10000)
    semer_prelevement(base, T1, 10000)
    semer_releve(base, 'R-1', '2025-04-20', 'PRLV DGFIP', -12345)
    sql(base, "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_motif_prelevement', 'DGFIP', ?)", (SOC,))
    return base

def test_s5_b3_chaque_onglet_et_chaque_lien_de_saisie_du_controle_portent_l_exercice_choisi(base, app_test):
    html_page = page(app_test, '/tva/controle?societe=%s&exercice=%s' % (SOC, EX25))
    onglets = re.search(r'data-testid="tva-onglets">(.*?)</ul>', html_page, re.S).group(1)
    hrefs = [h for h, _t in liens(onglets)]
    assert [urlsplit(h).path for h in hrefs] == ['/tva/controle', '/tva/ca3', '/tva/comptabilisee', '/tva/prelevements', '/tva/omissions', '/tva/tiers']
    for href in hrefs:
        assert parametres(href).get('exercice') == [EX25], href
        assert parametres(href).get('societe') == [SOC], href
    saisie = [(h, t) for h, t in liens(html_page) if t in LIBELLES_SAISIE]
    assert sorted(t for _h, t in saisie) == sorted(['Saisir la TVA comptabilisée', 'Saisir une déclaration de TVA', 'Saisir une déclaration de TVA',
                                                    'Rattacher les prélèvements'] + ['la saisir'] * 4)
    for href, texte in saisie:
        assert parametres(href).get('exercice') == [EX25], (texte, href)

@pytest.mark.parametrize('ecran', ECRANS)
def test_s5_b3_tous_les_liens_tva_de_l_ecran_portent_l_exercice_sauf_ceux_de_societe(base_b3, app_test, ecran):
    html_page = page(app_test, '/tva/%s?societe=%s&exercice=%s' % (ecran, SOC, EX25))
    internes = [(h, t) for h, t in liens(sans_choix_de_societe(html_page)) if h.startswith('/tva/')]
    assert len(internes) >= 4
    for href, texte in internes:
        assert parametres(href).get('exercice') == [EX25], (ecran, texte, href)

def test_s5_b3_les_liens_de_societe_ne_portent_pas_l_exercice(base, app_test):
    html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
    choix = re.search(r'data-testid="tva-choix-societe">(.*?)</div>', html_page, re.S).group(1)
    hrefs = [h for h, _t in liens(choix)]
    assert len(hrefs) == 2 and all('exercice' not in parametres(h) for h in hrefs)

@pytest.mark.parametrize('ecran', ('ca3', 'comptabilisee', 'prelevements'))
def test_s5_b3_chaque_formulaire_de_saisie_porte_le_champ_cache_exercice(base_b3, app_test, ecran):
    html_page = page(app_test, '/tva/%s?societe=%s&exercice=%s' % (ecran, SOC, EX25))
    formulaires = formulaires_tva(html_page)
    assert len(formulaires) >= 2
    for action, champs in formulaires:
        assert champs.get('exercice') == EX25, (ecran, action, sorted(champs))

def test_s5_b3_l_onglet_ca3_propose_la_periode_de_l_exercice_choisi(base, app_test):
    depart = page(app_test, '/tva/controle?societe=%s&exercice=%s' % (SOC, EX25))
    onglet = next(h for h, t in liens(depart) if t == 'CA3 déposées')
    suite = page(app_test, onglet)
    assert formulaire(suite, 'periode_debut')[1]['periode_debut'] == '2025-01-01'
    assert formulaire(suite, 'periode_debut')[1]['periode_fin'] == '2025-03-31'
    temoin = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX26))
    assert formulaire(temoin, 'periode_debut')[1]['periode_debut'] == '2026-01-01'

def location(reponse):
    assert reponse.status_code == 302, (reponse.status_code, corps(reponse)[:400])
    return reponse.headers['Location']

def poster_ca3(app_test, html_page, exercice=None, **modifs):
    action, champs = formulaire(html_page, 'periode_debut', 'tva_collectee')
    champs.update(periode_debut='2025-01-01', periode_fin='2025-03-31', date_depot='2025-04-20', tva_collectee='300',
                  tva_deductible='52', credit_impute='0', net_a_payer='248', credit_a_reporter='0', reference='R')
    if exercice is not None:
        champs['exercice'] = exercice
    champs.update(modifs)
    return app_test.post(action, data=champs)

def test_s5_b3_apres_la_saisie_d_une_ca3_la_redirection_porte_l_exercice_et_propose_la_periode_suivante(base, app_test):
    html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
    redirection = location(poster_ca3(app_test, html_page))
    assert parametres(redirection).get('exercice') == [EX25] and parametres(redirection).get('societe') == [SOC]
    suite = page(app_test, redirection)
    assert formulaire(suite, 'periode_debut')[1]['periode_debut'] == '2025-04-01'
    assert sql(base, "SELECT COUNT(*) FROM ca3_deposees")[0][0] == 1

def test_s5_b3_apres_la_saisie_d_une_comptabilisee_la_redirection_porte_l_exercice(base, app_test):
    html_page = page(app_test, '/tva/comptabilisee?societe=%s&exercice=%s' % (SOC, EX25))
    action, champs = formulaire(html_page, 'collectee', 'deductible')
    champs.update(periode_debut='2025-01-01', periode_fin='2025-03-31', collectee='300,00', deductible='52,00', origine='GL')
    redirection = location(app_test.post(action, data=champs))
    assert parametres(redirection).get('exercice') == [EX25]

def test_s5_b3_apres_une_saisie_manuelle_de_prelevement_la_redirection_porte_l_exercice(base, app_test):
    html_page = page(app_test, '/tva/prelevements?societe=%s&exercice=%s' % (SOC, EX25))
    action, champs = formulaire(html_page, 'date_prelevement', 'montant')
    champs.update(date_prelevement='2025-04-20', montant='123,45', periode_debut='2025-01-01', periode_fin='2025-03-31')
    redirection = location(app_test.post(action, data=champs))
    assert parametres(redirection).get('exercice') == [EX25]
    assert compter(base, 'tva_prelevements') == 1

def test_s5_b3_apres_un_rattachement_et_apres_un_motif_la_redirection_porte_l_exercice(base_b3, app_test):
    html_page = page(app_test, '/tva/prelevements?societe=%s&exercice=%s' % (SOC, EX25))
    action, champs = formulaire(html_page, 'id_ligne', 'periode_debut')
    champs.update(periode_debut='2025-01-01', periode_fin='2025-03-31')
    assert parametres(location(app_test.post(action, data=champs))).get('exercice') == [EX25]
    action, champs = formulaire(html_page, 'motif')
    champs['motif'] = 'DGFIP TVA'
    assert parametres(location(app_test.post(action, data=champs))).get('exercice') == [EX25]

def test_s5_b3_apres_une_annulation_de_ca3_et_de_comptabilisee_et_de_prelevement_la_redirection_porte_l_exercice(base_b3, app_test):
    html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
    action, champs = formulaire(html_page, 'id_ligne', 'motif')
    champs['motif'] = 'erreur de période'
    assert parametres(location(app_test.post(action, data=champs))).get('exercice') == [EX25]
    html_page = page(app_test, '/tva/comptabilisee?societe=%s&exercice=%s' % (SOC, EX25))
    action, champs = formulaire(html_page, 'id_ligne', 'motif')
    champs['motif'] = 'erreur de période'
    assert parametres(location(app_test.post(action, data=champs))).get('exercice') == [EX25]
    html_page = page(app_test, '/tva/prelevements?societe=%s&exercice=%s' % (SOC, EX25))
    action, champs = formulaire(html_page, 'id_prelevement')
    assert parametres(location(app_test.post(action, data=champs))).get('exercice') == [EX25]

def test_s5_b3_un_exercice_d_une_autre_societe_ou_inconnu_est_ignore_sur_les_cinq_redirections(base_b3, app_test):
    for etranger, periode in ((EX_ZZ, T2), ('EX-INCONNU', T3), ('', T4)):
        html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
        suite = location(poster_ca3(app_test, html_page, exercice=etranger, periode_debut=periode[0], periode_fin=periode[1],
                                    date_depot=periode[1]))
        assert 'exercice' not in parametres(suite), (etranger, suite)
        html_page = page(app_test, '/tva/comptabilisee?societe=%s&exercice=%s' % (SOC, EX25))
        action, champs = formulaire(html_page, 'collectee')
        champs.update(exercice=etranger, periode_debut=periode[0], periode_fin=periode[1], collectee='1,00', deductible='0,00')
        assert 'exercice' not in parametres(location(app_test.post(action, data=champs))), etranger
        html_page = page(app_test, '/tva/prelevements?societe=%s&exercice=%s' % (SOC, EX25))
        action, champs = formulaire(html_page, 'date_prelevement')
        champs.update(exercice=etranger, date_prelevement=periode[1], montant='1,00', periode_debut=periode[0],
                      periode_fin=periode[1])
        assert 'exercice' not in parametres(location(app_test.post(action, data=champs))), etranger
        action, champs = formulaire(html_page, 'motif')
        champs['exercice'] = etranger
        assert 'exercice' not in parametres(location(app_test.post(action, data=champs))), etranger

    html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
    action, champs = formulaire(html_page, 'id_ligne', 'motif')
    champs.update(motif='erreur', exercice=EX_ZZ)
    assert parametres(location(app_test.post(action, data=champs))).get('exercice') == [EX25]
    html_page = page(app_test, '/tva/prelevements?societe=%s&exercice=%s' % (SOC, EX25))
    action, champs = formulaire(html_page, 'id_prelevement')
    champs['exercice'] = EX_ZZ
    assert 'exercice' not in parametres(location(app_test.post(action, data=champs)))

def test_s5_b3_un_refus_reaffiche_l_exercice_dans_tous_les_formulaires_et_ne_change_pas_de_societe(base, app_test):
    html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
    reponse = poster_ca3(app_test, html_page, net_a_payer='abc')
    assert reponse.status_code == 422
    refuse = corps(reponse)
    assert 'montant en euros entiers attendu' in refuse
    for action, champs in formulaires_tva(refuse):
        assert champs.get('exercice') == EX25 and champs.get('societe') == SOC, (action, sorted(champs))

def test_s5_b3_csrf_actif_une_fois_le_formulaire_rendu_poste_redirige_vers_l_exercice(base, app_test):
    app = app_test.application
    ancien = app.config.get('WTF_CSRF_ENABLED')
    app.config['WTF_CSRF_ENABLED'] = True
    try:
        html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
        _action, champs = formulaire(html_page, 'periode_debut', 'tva_collectee')
        assert champs.get('csrf_token') and champs.get('exercice') == EX25
        reponse = poster_ca3(app_test, html_page)
        assert parametres(location(reponse)).get('exercice') == [EX25]
        sans_jeton = poster_ca3(app_test, html_page, csrf_token='', periode_debut='2025-04-01', periode_fin='2025-06-30',
                                date_depot='2025-07-20')
        assert sans_jeton.status_code == 400 and compter(base, 'ca3_deposees') == 1
    finally:
        app.config['WTF_CSRF_ENABLED'] = ancien

MESSAGE_ARCHIVE = ("L'exercice qui contient le 31/12/2025 est archivé : la saisie y est fermée "
                   "(aucun écran ne le désarchive encore)")

@pytest.fixture
def base_archive(base):
    """Documentation retirée de la version publique."""
    sql(base, "UPDATE exercices_comptables SET archive = 1 WHERE id_exercice = ?", (EX25,))
    return base

def champs_ca3(**autres):
    champs = dict(periode_debut=T4[0], periode_fin=T4[1], tva_collectee='300', tva_deductible='52', credit_impute='0',
                  net_a_payer='248', credit_a_reporter='0', date_depot='2026-01-20', reference='R')
    champs.update({cle: '0' for cle in ('l25', 'l26', 'laa', 'l15', 'l5b', 'l21', 'l2c')})
    champs.update(autres)
    return champs

def refus(db, fonction, *args):
    with pytest.raises(tva.TvaSaisieInvalide) as exc:
        ecrire(db, fonction, *args)
    return exc.value

def test_s5_b4_ca3_d_un_exercice_archive_dit_archive_sans_lien(base_archive):
    r = refus(base_archive, tva.saisir_ca3, SOC, champs_ca3())
    assert str(r) == MESSAGE_ARCHIVE and r.statut == 422 and r.issue == {'type': 'exercice_archive'}
    assert compter(base_archive, 'ca3_deposees') == 0

def test_s5_b4_comptabilisee_d_un_exercice_archive_dit_archive(base_archive):
    r = refus(base_archive, tva.saisir_comptabilisee, SOC, dict(periode_debut=T4[0], periode_fin=T4[1], collectee='1,00',
                                                                 deductible='0,00', origine='GL'))
    assert str(r) == MESSAGE_ARCHIVE and r.issue == {'type': 'exercice_archive'}
    assert compter(base_archive, 'tva_comptabilisee') == 0

def test_s5_b4_rattachement_d_un_prelevement_a_un_exercice_archive_dit_archive(base_archive):
    semer_releve(base_archive, 'R-1', '2026-01-20', 'PRLV DGFIP', -5000)
    r = refus(base_archive, tva.rattacher_prelevement, SOC, 'R-1', T4[0], T4[1])
    assert str(r) == MESSAGE_ARCHIVE and r.issue == {'type': 'exercice_archive'}
    assert compter(base_archive, 'tva_prelevements') == 0

def test_s5_b4_saisie_manuelle_d_un_prelevement_a_un_exercice_archive_dit_archive(base_archive):
    r = refus(base_archive, tva.saisir_prelevement_manuel, SOC, dict(date_prelevement='2026-01-20', montant='1,00',
                                                                      periode_debut=T4[0], periode_fin=T4[1]))
    assert str(r) == MESSAGE_ARCHIVE and r.issue == {'type': 'exercice_archive'}
    assert compter(base_archive, 'tva_prelevements') == 0

def test_s5_b4_temoin_aucun_exercice_dit_creez_l_exercice_sur_les_quatre_sites(base):
    """Documentation retirée de la version publique."""
    semer_releve(base, 'R-1', '2027-01-20', 'PRLV DGFIP', -5000)
    sites = ((tva.saisir_ca3, (SOC, champs_ca3(periode_debut='2027-10-01', periode_fin='2027-12-31', date_depot='2028-01-20'))),
             (tva.saisir_comptabilisee, (SOC, dict(periode_debut='2027-10-01', periode_fin='2027-12-31', collectee='1,00',
                                                  deductible='0,00', origine='GL'))),
             (tva.rattacher_prelevement, (SOC, 'R-1', '2027-10-01', '2027-12-31')),
             (tva.saisir_prelevement_manuel, (SOC, dict(date_prelevement='2028-01-20', montant='1,00', periode_debut='2027-10-01',
                                                        periode_fin='2027-12-31'))))
    for fonction, args in sites:
        r = refus(base, fonction, *args)
        assert str(r).startswith("Aucun exercice de cette société ne contient le 31/12/2027 : créez l'exercice"), fonction.__name__
        assert r.issue == {'type': 'exercice'}

def test_s5_b4_temoin_un_exercice_archive_qui_ne_contient_pas_la_date_reste_absent(base_archive):
    r = refus(base_archive, tva.saisir_ca3, SOC, champs_ca3(periode_debut='2027-10-01', periode_fin='2027-12-31', date_depot='2028-01-20'))
    assert r.issue == {'type': 'exercice'} and 'créez l\'exercice' in str(r)

def test_s5_b4_un_exercice_archive_d_une_autre_societe_ne_compte_pas(base):
    semer_exercice(base, '2027-01-01', '2027-12-31', statut='ouvert', id_societe=ZZ, archive=1)
    r = refus(base, tva.saisir_ca3, SOC, champs_ca3(periode_debut='2027-10-01', periode_fin='2027-12-31', date_depot='2028-01-20'))
    assert r.issue == {'type': 'exercice'} and str(r).startswith('Aucun exercice')

@pytest.mark.parametrize('jour, archive', [('2027-02-28', False), ('2027-03-01', True), ('2027-06-30', True), ('2027-07-01', False)])
def test_s5_b4_bords_de_l_exercice_archive_a_l_egalite_et_au_jour_pres(base, jour, archive):
    """Documentation retirée de la version publique."""
    semer_exercice(base, '2027-03-01', '2027-06-30', statut='ouvert', id_societe=SOC, archive=1)
    r = refus(base, tva.saisir_ca3, SOC, champs_ca3(periode_debut=jour, periode_fin=jour, date_depot='2027-12-31'))
    assert (r.issue == {'type': 'exercice_archive'}) is archive, (jour, str(r))
    assert str(r).startswith('L\'exercice qui contient le' if archive else 'Aucun exercice')

T4_2024 = ('2024-10-01', '2024-12-31')

def test_s5_b3_annulation_d_une_ca3_et_d_une_comptabilisee_hors_de_tout_exercice_garde_l_exercice_choisi(base, app_test):
    """Documentation retirée de la version publique."""
    semer_ca3(base, T4_2024, 248)
    semer_compta(base, T4_2024, 24800)
    html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX26))
    action, champs = formulaire(html_page, 'id_ligne', 'motif')
    champs['motif'] = 'erreur'
    redirection = location(app_test.post(action, data=champs))
    assert parametres(redirection).get('exercice') == [EX26] and parametres(redirection).get('periode_debut') == [T4_2024[0]]
    html_page = page(app_test, '/tva/comptabilisee?societe=%s&exercice=%s' % (SOC, EX26))
    action, champs = formulaire(html_page, 'id_ligne', 'motif')
    champs['motif'] = 'erreur'
    redirection = location(app_test.post(action, data=champs))
    assert parametres(redirection).get('exercice') == [EX26] and parametres(redirection).get('periode_fin') == [T4_2024[1]]

def test_s5c1_cv1_l_exercice_de_la_periode_liberee_l_emporte_sur_l_exercice_choisi_ca3_et_comptabilisee(base, app_test):
    """Documentation retirée de la version publique."""
    semer_ca3(base, T4, 248)
    semer_compta(base, T4, 24800)
    html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX26))
    action, champs = formulaire(html_page, 'id_ligne', 'motif')
    assert champs['exercice'] == EX26
    champs['motif'] = 'erreur de période'
    redirection = location(app_test.post(action, data=champs))
    assert parametres(redirection).get('exercice') == [EX25]
    assert parametres(redirection).get('periode_debut') == [T4[0]] and parametres(redirection).get('periode_fin') == [T4[1]]
    html_page = page(app_test, '/tva/comptabilisee?societe=%s&exercice=%s' % (SOC, EX26))
    action, champs = formulaire(html_page, 'id_ligne', 'motif')
    assert champs['exercice'] == EX26
    champs['motif'] = 'erreur de période'
    redirection = location(app_test.post(action, data=champs))
    assert parametres(redirection).get('exercice') == [EX25]
    assert parametres(redirection).get('periode_debut') == [T4[0]] and parametres(redirection).get('periode_fin') == [T4[1]]

def test_s5_b4_temoin_un_exercice_ouvert_et_un_archive_qui_se_chevauchent_laissent_passer(base):
    sql(base, "UPDATE exercices_comptables SET archive = 1 WHERE id_exercice = ?", (EX25,))
    semer_exercice(base, '2025-07-01', '2025-12-31', statut='ouvert', id_societe=SOC)
    assert ecrire(base, tva.saisir_ca3, SOC, champs_ca3())

def test_s5_b4_plancher_l_emporte_quand_la_date_est_avant_le_plancher(base_archive):
    sql(base_archive, "DELETE FROM parametres WHERE cle = 'annee_plancher_saisie'")
    r = refus(base_archive, tva.saisir_ca3, SOC, champs_ca3())
    assert r.issue == {'type': 'plancher'}

def test_s5_b4_page_ca3_archive_422_message_sans_lien_et_rien_d_ecrit(base_archive, app_test):
    html_page = page(app_test, '/tva/ca3?societe=%s' % SOC)
    action, champs = formulaire(html_page, 'periode_debut', 'tva_collectee')
    champs.update(champs_ca3())
    reponse = app_test.post(action, data=champs)
    assert reponse.status_code == 422
    refuse = corps(reponse)
    alerte = re.search(r'data-testid="tva-erreur">(.*?)</div>', refuse, re.S)
    assert alerte and MESSAGE_ARCHIVE in html.unescape(alerte.group(1))
    assert 'tva-issue' not in alerte.group(0) and '<a ' not in alerte.group(1) and 'Comptes et exercices' not in alerte.group(1)
    assert compter(base_archive, 'ca3_deposees') == 0

def test_s5_b4_page_temoin_aucun_exercice_422_message_et_lien(base, app_test):
    html_page = page(app_test, '/tva/ca3?societe=%s' % SOC)
    action, champs = formulaire(html_page, 'periode_debut', 'tva_collectee')
    champs.update(champs_ca3(periode_debut='2027-10-01', periode_fin='2027-12-31', date_depot='2028-01-20'))
    reponse = app_test.post(action, data=champs)
    refuse = corps(reponse)
    alerte = re.search(r'data-testid="tva-erreur">(.*?)</div>', refuse, re.S)
    assert reponse.status_code == 422 and alerte and "créez l'exercice" in html.unescape(alerte.group(1))
    assert 'data-testid="tva-issue"' in alerte.group(1) and 'Ouvrir « Comptes et exercices »' in html.unescape(alerte.group(1))

TABLES_ANNULATION = {'ca3': 'ca3_deposees', 'comptabilisee': 'tva_comptabilisee', 'prelevement': 'tva_prelevements'}

def semer_a_annuler(db, site, periode):
    """Documentation retirée de la version publique."""
    {'ca3': lambda: semer_ca3(db, periode, 248), 'comptabilisee': lambda: semer_compta(db, periode, 24800),
     'prelevement': lambda: semer_prelevement(db, periode, 5000)}[site]()
    return sql(db, 'SELECT MAX(id) FROM %s' % TABLES_ANNULATION[site])[0][0]

def annuler_en_base(db, site, identifiant):
    """Documentation retirée de la version publique."""
    if site == 'ca3':
        return ecrire(db, tva.annuler_ca3, SOC, str(identifiant), 'erreur de montant')
    if site == 'comptabilisee':
        return ecrire(db, tva.annuler_comptabilisee, SOC, str(identifiant), 'erreur de montant')
    return ecrire(db, tva.annuler_prelevement, SOC, str(identifiant))

def etat_registre(db, site):
    """Documentation retirée de la version publique."""
    return compter(db, TABLES_ANNULATION[site]), compter(db, 'journal_audit')

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
def test_s5c1_o1_annuler_une_ligne_d_un_exercice_archive_est_refuse_avant_ecriture_un_test_par_site(base_archive, site):
    identifiant = semer_a_annuler(base_archive, site, T4)
    avant = etat_registre(base_archive, site)
    with pytest.raises(tva.TvaSaisieInvalide) as exc:
        annuler_en_base(base_archive, site, identifiant)
    r = exc.value

    assert str(r) == MESSAGE_ARCHIVE + ". Rien n'a été annulé : cette ligne reste en vigueur."
    assert r.statut == 422 and r.issue == {'type': 'exercice_archive'}
    assert etat_registre(base_archive, site) == avant

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
def test_s5c1_o1_temoin_la_meme_annulation_dans_un_exercice_ouvert_reste_permise_et_ecrit_une_ligne(base_archive, site):
    """Documentation retirée de la version publique."""
    identifiant = semer_a_annuler(base_archive, site, T1_26)
    avant = etat_registre(base_archive, site)
    assert annuler_en_base(base_archive, site, identifiant)
    assert etat_registre(base_archive, site) == (avant[0] + 1, avant[1] + 1)

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
@pytest.mark.parametrize('periode, refusee', [(('2025-01-01', '2025-01-01'), True), (('2025-12-31', '2025-12-31'), True),
                                              (('2025-12-01', '2026-01-31'), False), (('2024-12-01', '2025-01-01'), True),
                                              (('2024-12-01', '2024-12-31'), False)])
def test_s5c1_o1_bords_c_est_la_fin_de_la_periode_qui_decide_a_l_egalite_et_au_jour_pres(base_archive, site, periode, refusee):
    """Documentation retirée de la version publique."""
    identifiant = semer_a_annuler(base_archive, site, periode)
    avant = etat_registre(base_archive, site)
    if refusee:
        with pytest.raises(tva.TvaSaisieInvalide) as exc:
            annuler_en_base(base_archive, site, identifiant)
        assert exc.value.issue == {'type': 'exercice_archive'}
        assert etat_registre(base_archive, site) == avant
    else:
        assert annuler_en_base(base_archive, site, identifiant)
        assert etat_registre(base_archive, site) == (avant[0] + 1, avant[1] + 1)

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
def test_s5c1_o1_temoin_un_exercice_ouvert_qui_chevauche_l_archive_laisse_passer_comme_la_saisie(base_archive, site):
    """Documentation retirée de la version publique."""
    semer_exercice(base_archive, '2025-07-01', '2025-12-31', statut='ouvert', id_societe=SOC)
    identifiant = semer_a_annuler(base_archive, site, T4)
    avant = etat_registre(base_archive, site)
    assert annuler_en_base(base_archive, site, identifiant)
    assert etat_registre(base_archive, site) == (avant[0] + 1, avant[1] + 1)

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
def test_s5c1_o1_un_exercice_archive_d_une_autre_societe_ne_compte_pas(base, site):
    semer_exercice(base, '2024-01-01', '2024-12-31', statut='ouvert', id_societe=ZZ, archive=1)
    identifiant = semer_a_annuler(base, site, T4_2024)
    avant = etat_registre(base, site)
    assert annuler_en_base(base, site, identifiant)
    assert etat_registre(base, site) == (avant[0] + 1, avant[1] + 1)

@pytest.fixture
def csrf_actif(app_test):
    app = app_test.application
    ancien = app.config.get('WTF_CSRF_ENABLED')
    app.config['WTF_CSRF_ENABLED'] = True
    yield
    app.config['WTF_CSRF_ENABLED'] = ancien

ECRANS_ANNULATION = {'ca3': ('ca3', ('id_ligne', 'motif')), 'comptabilisee': ('comptabilisee', ('id_ligne', 'motif')),
                     'prelevement': ('prelevements', ('id_prelevement',))}

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
def test_s5c1_o1_page_annuler_depuis_l_ecran_rendu_ligne_d_un_exercice_archive_422_message_sans_lien_rien_ecrit(
        base_archive, app_test, csrf_actif, site):
    """Documentation retirée de la version publique."""
    semer_a_annuler(base_archive, site, T4)
    ecran, champs_requis = ECRANS_ANNULATION[site]
    html_page = page(app_test, '/tva/%s?societe=%s&exercice=%s' % (ecran, SOC, EX26))
    avant = etat_registre(base_archive, site)
    action, champs = formulaire(html_page, *champs_requis)
    assert champs.get('csrf_token') and champs.get('exercice') == EX26
    if 'motif' in champs:
        champs['motif'] = 'erreur de montant'
    reponse = app_test.post(action, data=champs)
    assert reponse.status_code == 422, (site, reponse.status_code)
    alerte = re.search(r'data-testid="tva-erreur">(.*?)</div>', corps(reponse), re.S)

    assert alerte and html.unescape(re.sub(r'<[^>]+>', '', alerte.group(1))).strip() == (
        MESSAGE_ARCHIVE + ". Rien n'a été annulé : cette ligne reste en vigueur.")
    assert 'tva-issue' not in alerte.group(0) and '<a ' not in alerte.group(1) and "créez l'exercice" not in html.unescape(alerte.group(1))
    assert etat_registre(base_archive, site) == avant

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
def test_s5c1_o1_page_temoin_annuler_depuis_l_ecran_rendu_ligne_d_un_exercice_ouvert_redirige_et_ecrit(
        base_archive, app_test, csrf_actif, site):
    semer_a_annuler(base_archive, site, T1_26)
    ecran, champs_requis = ECRANS_ANNULATION[site]
    html_page = page(app_test, '/tva/%s?societe=%s&exercice=%s' % (ecran, SOC, EX26))
    avant = etat_registre(base_archive, site)
    action, champs = formulaire(html_page, *champs_requis)
    if 'motif' in champs:
        champs['motif'] = 'erreur de montant'
    assert parametres(location(app_test.post(action, data=champs))).get('exercice') == [EX26]
    assert etat_registre(base_archive, site) == (avant[0] + 1, avant[1] + 1)

MESSAGE_REFUSEE = "Cette société est archivée ou introuvable : choisissez une société de la liste"

@pytest.fixture
def base_b5(base):
    semer_societe(base, 'SOC-ARCH', regime_2026='2065-IS')
    sql(base, "UPDATE societes SET assujetti_tva = 1, archive = 1 WHERE id_societe = 'SOC-ARCH'")
    return base

@pytest.mark.parametrize('demandee', ['SOC-ARCH', 'SOC-INCONNUE'])
@pytest.mark.parametrize('ecran', ECRANS)
def test_s5_b5_une_societe_archivee_ou_inconnue_en_get_ne_retient_aucune_societe(base_b5, app_test, ecran, demandee):
    html_page = page(app_test, '/tva/%s?societe=%s' % (ecran, demandee))
    message = re.search(r'data-testid="tva-societe-refusee"[^>]*>(.*?)</div>', html_page, re.S)
    assert message and MESSAGE_REFUSEE in message.group(1)
    assert formulaires_tva(html_page) == []
    assert 'name="societe"' not in html_page
    choix = re.search(r'data-testid="tva-choix-societe">(.*?)</div>', html_page, re.S).group(1)
    assert 'btn-primary' not in choix and 'aria-current' not in choix
    assert len(liens(choix)) == 2
    assert "Aucune société n'est enregistrée" not in html.unescape(html_page)
    assert 'tva-non-assujettie' not in html_page
    assert 'data-testid="tva-cumul"' not in html_page and 'data-testid="tva-periodicite"' not in html_page

@pytest.mark.parametrize('ecran', ECRANS)
def test_s5_b5_temoin_sans_parametre_societe_le_repli_est_inchange(base_b5, app_test, ecran):
    for url in ('/tva/%s' % ecran, '/tva/%s?societe=' % ecran, '/tva/%s?societe=%%20' % ecran):
        html_page = page(app_test, url)
        assert 'tva-societe-refusee' not in html_page, url
        if ecran != 'tiers':
            if ecran != 'controle':
                assert formulaires_tva(html_page), url
                assert any(c.get('societe') == SOC for _a, c in formulaires_tva(html_page)), url
        else:
            assert societe_retenue(html_page) == [SOC], url
            assert 'data-testid="tva-tiers-vide"' in html_page and 'data-testid="tva-tiers-regle"' in html_page, url

@pytest.mark.parametrize('ecran', ECRANS)
def test_s5_b5_temoin_une_societe_valide_garde_son_ecran_sans_message(base_b5, app_test, ecran):
    html_page = page(app_test, '/tva/%s?societe=%s' % (ecran, ZZ))
    assert 'tva-societe-refusee' not in html_page
    if ecran == 'tiers':
        assert societe_retenue(html_page) == [ZZ] and 'data-testid="tva-tiers-vide"' in html_page
    elif ecran != 'controle':
        assert all(c.get('societe') == ZZ for _a, c in formulaires_tva(html_page)) and formulaires_tva(html_page)

def test_s5_b5_temoin_un_refus_de_post_garde_son_comportement_sans_message_en_double(base_b5, app_test):
    html_page = page(app_test, '/tva/ca3?societe=%s' % SOC)
    action, champs = formulaire(html_page, 'periode_debut', 'tva_collectee')
    champs.update(champs_ca3(), societe='SOC-ARCH')
    reponse = app_test.post(action, data=champs)
    refuse = corps(reponse)
    assert reponse.status_code == 422 and 'est archivée' in refuse and 'tva-societe-refusee' not in refuse
    assert formulaires_tva(refuse) == [] and compter(base_b5, 'ca3_deposees') == 0

MODES = ('suivi_complet', 'suivi_locatif_limite', 'suivi_bancaire', 'suivi_patrimonial_veille')

PAIRES_A_SIGNAL_RECALCULE = {
    ('documents', 'document_societe'), ('documents', 'assurance_locataire'), ('documents', 'gli'),
    ('conformite', 'dpe'), ('conformite', 'regularisation_charges'), ('contrats_fournisseurs', 'contrat_fournisseur'),
}

def paires_du_source():
    """Documentation retirée de la version publique."""
    import db.alertes as alertes
    arbre = ast.parse((RACINE / 'db' / 'alertes.py').read_text(encoding='utf-8'))
    affectations = {}
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Assign) and len(noeud.targets) == 1 and isinstance(noeud.targets[0], ast.Name):
            affectations.setdefault(noeud.targets[0].id, noeud.value)

    def valeurs(expr):
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            return {expr.value}
        if isinstance(expr, ast.IfExp):
            return valeurs(expr.body) | valeurs(expr.orelse)
        if isinstance(expr, ast.Name):
            if expr.id in affectations:
                return valeurs(affectations[expr.id])
            return {getattr(alertes, expr.id)}
        raise AssertionError('signal non résolu : %s' % ast.dump(expr))

    paires = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Name) and noeud.func.id == '_add':
            categorie = noeud.args[1]
            assert isinstance(categorie, ast.Constant), 'catégorie non constante'
            for mot in noeud.keywords:
                if mot.arg == 'type_signal':
                    paires |= {(categorie.value, s) for s in valeurs(mot.value)}
    return paires

def test_s5_b6_l_enumeration_des_paires_du_source_est_complete_et_contient_les_six_alertes():
    paires = paires_du_source()
    assert PAIRES_A_SIGNAL_RECALCULE <= paires
    assert len(paires) >= 20 and len({c for c, _s in paires}) >= 8
    assert ('operations', 'quittance_importee') in paires and ('fiscal', 'fiscalite_profonde') in paires

@pytest.mark.parametrize('titre', ['Alerte sans mot clé', 'Échéance fiscale TVA de la quittance du bail à la banque rapprochée'])
@pytest.mark.parametrize('mode', MODES)
def test_s5_b6_parite_ecran_source_sur_toutes_les_paires_categorie_signal(mode, titre):
    from services.controle_bascule import action_pertinente_pour_mode_suivi, alerte_pertinente_pour_mode_suivi
    differences = []
    for categorie, signal in sorted(paires_du_source()):
        source = alerte_pertinente_pour_mode_suivi(mode, categorie, signal)
        ecran = action_pertinente_pour_mode_suivi(mode, source='alertes', module=categorie, titre=titre, detail='',
                                                  type_signal_declare=signal, categorie_declaree=categorie)
        if source != ecran:
            differences.append((categorie, signal, 'source', source, 'écran', ecran))
    assert differences == []

def test_s5_b6_un_contrat_fournisseur_est_visible_en_suivi_patrimonial_et_masque_ailleurs_dans_la_regle_pure():
    from services.controle_bascule import action_pertinente_pour_mode_suivi as pertinente
    for mode, attendu in (('suivi_patrimonial_veille', True), ('suivi_bancaire', False), ('suivi_complet', True),
                          ('suivi_locatif_limite', True)):
        assert pertinente(mode, source='alertes', module='contrats_fournisseurs', titre='Préavis à donner avant le 01/01/2027',
                          type_signal_declare='contrat_fournisseur', categorie_declaree='contrats_fournisseurs') is attendu, mode

def test_s5_b6_une_categorie_declaree_absente_retombe_sur_celle_du_module():
    """Documentation retirée de la version publique."""
    from services.controle_bascule import action_pertinente_pour_mode_suivi as pertinente
    assert pertinente('suivi_patrimonial_veille', source='alertes', module='documents', titre='Pièce à classer',
                      type_signal_declare='document_societe') is True
    assert pertinente('suivi_patrimonial_veille', source='alertes', module='loyers', titre='Pièce à classer',
                      type_signal_declare='document_societe') is False

def test_s5_b6_sans_signal_declare_le_recalcul_reste_juge():
    from services.controle_bascule import action_pertinente_pour_mode_suivi as pertinente
    assert pertinente('suivi_bancaire', source='alertes', module='fiscal', titre='Échéance TVA à vérifier') is False
    assert pertinente('suivi_locatif_limite', source='alertes', module='fiscal', titre='Échéance TVA à vérifier') is False
    assert pertinente('suivi_complet', source='alertes', module='fiscal', titre='Échéance TVA à vérifier') is True
    assert pertinente('suivi_bancaire', source='alertes', module='fiscal', titre='Échéance TVA à vérifier',
                      categorie_declaree='fiscal') is False

    assert pertinente('suivi_patrimonial_veille', source='alertes', module='documents', titre='Bail à renouveler',
                      categorie_declaree='documents') is False
    assert pertinente('suivi_patrimonial_veille', source='alertes', module='documents', titre='Pièce à classer') is True

def test_s5_b6_une_action_porte_la_categorie_declaree_de_son_alerte(db_test):
    from datetime import date, timedelta
    from db.alertes import vider_cache_alertes
    from db.fournisseurs import add_contrat, add_fournisseur
    from services.a_traiter import construire_actions_a_traiter
    semer_societe(db_test, 'PATRI')
    sql(db_test, "UPDATE societes SET mode_suivi_defaut = 'suivi_patrimonial_veille' WHERE id_societe = 'PATRI'")
    ident = add_fournisseur({'nom': 'Assurance S5', 'famille': 'Assurance'})
    add_contrat({'id_fournisseur': ident, 'id_bien': '', 'id_societe': 'PATRI', 'objet': 'Contrat S5 patrimonial',
                 'date_echeance': (date.today() + timedelta(days=20)).isoformat(), 'preavis_jours': 0, 'statut': 'Actif'})
    vider_cache_alertes()
    actions = [a for a in construire_actions_a_traiter(id_societe='PATRI', annee=date.today().year)
               if 'Contrat S5 patrimonial' in (a.get('titre') or '')]
    assert len(actions) == 1
    assert (actions[0].get('type_signal_declare'), actions[0].get('categorie_declaree')) == ('contrat_fournisseur',
                                                                                              'contrats_fournisseurs')
    vider_cache_alertes()

@pytest.mark.parametrize('mode, visible', [('suivi_patrimonial_veille', True), ('suivi_bancaire', False),
                                           ('suivi_complet', True), ('suivi_locatif_limite', True)])
def test_s5_b6_page_a_traiter_le_contrat_fournisseur_a_echeance_selon_le_mode(db_test, app_test, mode, visible):
    from datetime import date, timedelta
    from db.alertes import vider_cache_alertes
    from db.fournisseurs import add_contrat, add_fournisseur
    semer_societe(db_test, 'PAGE')
    sql(db_test, "UPDATE societes SET mode_suivi_defaut = ? WHERE id_societe = 'PAGE'", (mode,))
    ident = add_fournisseur({'nom': 'Assurance S5 page', 'famille': 'Assurance'})
    add_contrat({'id_fournisseur': ident, 'id_bien': '', 'id_societe': 'PAGE', 'objet': 'Contrat S5 sur la page',
                 'date_echeance': (date.today() + timedelta(days=20)).isoformat(), 'preavis_jours': 0, 'statut': 'Actif'})
    vider_cache_alertes()
    reponse = app_test.get('/a-traiter?id_societe=PAGE', follow_redirects=True)
    assert reponse.status_code == 200
    assert ('Contrat S5 sur la page' in corps(reponse)) is visible, mode
    vider_cache_alertes()

MESSAGE_ANNULATION_ARCHIVE = MESSAGE_ARCHIVE + ". Rien n'a été annulé : cette ligne reste en vigueur."
BORD = ('2025-12-01', '2025-12-15')

@pytest.fixture
def base_bord(base_archive):
    """Documentation retirée de la version publique."""
    semer_exercice(base_archive, '2025-12-15', '2025-12-31', statut='ouvert', id_societe=SOC)
    return base_archive

def test_s5c2_cv1_saisie_un_exercice_ouvert_qui_commence_le_jour_de_la_fin_de_periode_laisse_passer(base_bord):
    assert ecrire(base_bord, tva.saisir_ca3, SOC, champs_ca3(periode_debut=BORD[0], periode_fin=BORD[1], date_depot='2026-01-20'))

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
def test_s5c2_cv1_annulation_un_exercice_ouvert_qui_commence_le_jour_de_la_fin_de_periode_laisse_passer(base_bord, site):
    """Documentation retirée de la version publique."""
    identifiant = semer_a_annuler(base_bord, site, BORD)
    avant = etat_registre(base_bord, site)
    assert annuler_en_base(base_bord, site, identifiant)
    assert etat_registre(base_bord, site) == (avant[0] + 1, avant[1] + 1)

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
def test_s5c2_cv1_temoin_un_exercice_ouvert_qui_commence_le_lendemain_ne_contient_pas_la_fin_de_periode(base_archive, site):
    """Documentation retirée de la version publique."""
    semer_exercice(base_archive, '2025-12-16', '2025-12-31', statut='ouvert', id_societe=SOC)
    identifiant = semer_a_annuler(base_archive, site, BORD)
    with pytest.raises(tva.TvaSaisieInvalide) as exc:
        annuler_en_base(base_archive, site, identifiant)
    assert exc.value.issue == {'type': 'exercice_archive'}

@pytest.mark.parametrize('jour, archive', [('2025-01-01', True), ('2025-06-30', True), ('2025-12-14', True), ('2025-12-15', False),
                                           ('2025-12-31', False), ('2026-01-01', False)])
def test_s5c2_cv1_parite_saisie_annulation_sur_une_grille_de_fins_de_periode(base_bord, jour, archive):
    """Documentation retirée de la version publique."""
    try:
        identifiant = ecrire(base_bord, tva.saisir_ca3, SOC, champs_ca3(periode_debut=jour, periode_fin=jour, date_depot='2026-02-10'))
        saisie_refusee = False
    except tva.TvaSaisieInvalide as exc:
        saisie_refusee = exc.issue == {'type': 'exercice_archive'}
        identifiant = semer_a_annuler(base_bord, 'ca3', (jour, jour))
    try:
        annuler_en_base(base_bord, 'ca3', identifiant)
        annule_refuse = False
    except tva.TvaSaisieInvalide as exc:
        annule_refuse = exc.issue == {'type': 'exercice_archive'}
    assert (saisie_refusee, annule_refuse) == (archive, archive), jour

def test_s5c2_cv1_une_seule_requete_de_l_exercice_ouvert_pour_la_saisie_et_l_annulation():
    """Documentation retirée de la version publique."""
    source = (RACINE / 'db' / 'ca3_deposees.py').read_text(encoding='utf-8')
    assert source.count('COALESCE(archive, 0) = 0 AND date_debut <= ? AND date_fin >= ?') == 1
    assert source.count('_exercices_ouverts_contenant(conn, id_societe, periode_fin)') == 2

@pytest.mark.parametrize('site', sorted(TABLES_ANNULATION))
def test_s5c2_o1_le_refus_d_annulation_dit_que_rien_n_a_ete_annule_et_la_ligne_reste_en_vigueur(base_archive, site):
    identifiant = semer_a_annuler(base_archive, site, T4)
    with pytest.raises(tva.TvaSaisieInvalide) as exc:
        annuler_en_base(base_archive, site, identifiant)
    assert str(exc.value) == ("L'exercice qui contient le 31/12/2025 est archivé : la saisie y est fermée (aucun écran ne le désarchive "
                              "encore). Rien n'a été annulé : cette ligne reste en vigueur.")
    assert exc.value.statut == 422 and exc.value.issue == {'type': 'exercice_archive'}

def test_s5c2_o1_le_refus_de_saisie_ne_change_pas_et_ne_parle_pas_d_annulation(base_archive):
    r = refus(base_archive, tva.saisir_ca3, SOC, champs_ca3())
    assert str(r) == MESSAGE_ARCHIVE and "annulé" not in str(r)

def _chaine_perimee(db, site):
    """Documentation retirée de la version publique."""
    premiere = semer_a_annuler(db, site, T4)
    if site == 'ca3':
        ecrire(db, tva.saisir_ca3, SOC, champs_ca3(), premiere)
    else:
        ecrire(db, tva.saisir_comptabilisee, SOC, dict(periode_debut=T4[0], periode_fin=T4[1], collectee='1,00', deductible='0,00',
                                                       origine='GL'), premiere)
    return premiere

@pytest.mark.parametrize('site', ['ca3', 'comptabilisee'])
def test_s5c2_cv4_page_perimee_d_une_periode_archivee_dit_archive_et_non_annulez_la_derniere(base, site):
    """Documentation retirée de la version publique."""
    premiere = _chaine_perimee(base, site)
    sql(base, "UPDATE exercices_comptables SET archive = 1 WHERE id_exercice = ?", (EX25,))
    avant = etat_registre(base, site)
    with pytest.raises(tva.TvaSaisieInvalide) as exc:
        annuler_en_base(base, site, premiere)
    assert str(exc.value) == MESSAGE_ANNULATION_ARCHIVE and exc.value.issue == {'type': 'exercice_archive'}
    assert etat_registre(base, site) == avant

@pytest.mark.parametrize('site', ['ca3', 'comptabilisee'])
def test_s5c2_cv4_temoin_page_perimee_dans_un_exercice_ouvert_garde_l_issue_annulez_la_derniere(base, site):
    """Documentation retirée de la version publique."""
    premiere = _chaine_perimee(base, site)
    derniere = sql(base, 'SELECT MAX(id) FROM %s' % TABLES_ANNULATION[site])[0][0]
    with pytest.raises(tva.TvaSaisieInvalide) as exc:
        annuler_en_base(base, site, premiere)
    genre = {'ca3': 'annuler_ca3', 'comptabilisee': 'remplacer_comptabilisee'}[site]
    assert exc.value.issue == {'type': genre, 'id': derniere} and 'annulez la dernière' in str(exc.value)

def poster_compta(app_test, html_page, exercice, **modifs):
    action, champs = formulaire(html_page, 'periode_debut', 'collectee')
    champs.update(periode_debut=T1[0], periode_fin=T1[1], collectee='1,00', deductible='0,00', origine='GL', exercice=exercice)
    champs.update(modifs)
    return app_test.post(action, data=champs)

def lien_du_refus(reponse):
    """Documentation retirée de la version publique."""
    assert reponse.status_code == 422, (reponse.status_code, corps(reponse)[:300])
    lien = re.search(r'<a class="alert-link ms-2" href="([^"]+)" data-testid="tva-issue">([^<]+)</a>', corps(reponse))
    assert lien, 'aucun lien d\'issue'
    return html.unescape(lien.group(1)), html.unescape(lien.group(2))

def champs_compta(**autres):
    return dict(periode_debut=T1[0], periode_fin=T1[1], collectee='1,00', deductible='0,00', origine='GL', **autres)

def refus_rectifier_ca3(base, app_test):
    ecrire(base, tva.saisir_ca3, SOC, champs_ca3(periode_debut=T1[0], periode_fin=T1[1], date_depot='2025-04-20'))
    return poster_ca3(app_test, page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25)), exercice=EX25), 'Rectifier cette CA3'

def refus_remplacer_comptabilisee(base, app_test):
    ecrire(base, tva.saisir_comptabilisee, SOC, champs_compta())
    html_page = page(app_test, '/tva/comptabilisee?societe=%s&exercice=%s' % (SOC, EX25))
    return poster_compta(app_test, html_page, EX25), 'Remplacer cette ligne'

def refus_annuler_ca3(base, app_test):
    ecrire(base, tva.saisir_ca3, SOC, champs_ca3(periode_debut=T1[0], periode_fin=T1[1], date_depot='2025-04-20'))
    html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
    return poster_ca3(app_test, html_page, exercice=EX25, periode_debut='2025-02-01', periode_fin='2025-04-30',
                      date_depot='2025-05-20'), 'Annuler cette CA3'

def refus_ressaisir_ca3(base, app_test):
    premiere = ecrire(base, tva.saisir_ca3, SOC, champs_ca3(periode_debut=T1[0], periode_fin=T1[1], date_depot='2025-04-20'))
    ecrire(base, tva.annuler_ca3, SOC, str(premiere), 'erreur de période')
    html_page = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
    return poster_ca3(app_test, html_page, exercice=EX25, rectifie_id=str(premiere)), 'Saisir de nouveau cette période'

def refus_ressaisir_comptabilisee(base, app_test):
    premiere = ecrire(base, tva.saisir_comptabilisee, SOC, champs_compta())
    ecrire(base, tva.annuler_comptabilisee, SOC, str(premiere), 'erreur de période')
    html_page = page(app_test, '/tva/comptabilisee?societe=%s&exercice=%s' % (SOC, EX25))
    return poster_compta(app_test, html_page, EX25, remplace_id=str(premiere)), 'Saisir de nouveau cette période'

def refus_voir_ce_prelevement(base, app_test):
    ecrire(base, tva.saisir_prelevement_manuel, SOC, dict(date_prelevement='2025-02-20', montant='50,00',
                                                          periode_debut=T1[0], periode_fin=T1[1]))
    semer_releve(base, 'R-1', '2025-02-20', 'PRLV DGFIP', -5000)
    html_page = page(app_test, '/tva/prelevements?societe=%s&exercice=%s' % (SOC, EX25))
    action, champs = formulaire(html_page, 'date_prelevement', 'montant')
    champs.update(geste='rattacher', id_ligne='R-1', periode_debut=T1[0], periode_fin=T1[1], exercice=EX25)
    return app_test.post(action, data=champs), 'Voir ce prélèvement'

REFUS_AVEC_LIEN = {'rectifier_ca3': refus_rectifier_ca3, 'remplacer_comptabilisee': refus_remplacer_comptabilisee,
                   'annuler_ca3': refus_annuler_ca3, 'ressaisir_ca3': refus_ressaisir_ca3,
                   'ressaisir_comptabilisee': refus_ressaisir_comptabilisee, 'annuler_prelevement': refus_voir_ce_prelevement}

def _premier_id(base, table):
    return sql(base, 'SELECT MIN(id) FROM %s' % table)[0][0]

def attendu_du_lien(base, genre):
    """Documentation retirée de la version publique."""
    societe_exercice = {'societe': [SOC], 'exercice': [EX25]}
    periode = {'periode_debut': [T1[0]], 'periode_fin': [T1[1]]}
    if genre == 'rectifier_ca3':
        return '/tva/ca3', dict(societe_exercice, rectifie=[str(_premier_id(base, 'ca3_deposees'))]), ''
    if genre == 'remplacer_comptabilisee':
        return '/tva/comptabilisee', dict(societe_exercice, remplace=[str(_premier_id(base, 'tva_comptabilisee'))]), ''
    if genre == 'annuler_ca3':
        return '/tva/ca3', dict(societe_exercice), 'ligne-ca3-%d' % _premier_id(base, 'ca3_deposees')
    if genre == 'ressaisir_ca3':
        return '/tva/ca3', dict(societe_exercice, **periode), ''
    if genre == 'ressaisir_comptabilisee':
        return '/tva/comptabilisee', dict(societe_exercice, **periode), ''
    assert genre == 'annuler_prelevement', genre
    return '/tva/prelevements', dict(societe_exercice), 'prelevement-%d' % _premier_id(base, 'tva_prelevements')

@pytest.mark.parametrize('genre', sorted(REFUS_AVEC_LIEN))
def test_s5c2_o3_le_lien_d_issue_de_chaque_refus_porte_l_exercice_choisi_un_test_par_genre(base, app_test, genre):
    """Documentation retirée de la version publique."""
    reponse, libelle_attendu = REFUS_AVEC_LIEN[genre](base, app_test)
    href, libelle = lien_du_refus(reponse)
    assert libelle == libelle_attendu

    ecran, parametres_attendus, ancre = attendu_du_lien(base, genre)
    adresse = urlsplit(href)
    assert (adresse.scheme, adresse.netloc, adresse.path, adresse.fragment) == ('', '', ecran, ancre), href
    assert parse_qs(adresse.query, keep_blank_values=True) == parametres_attendus, href

def test_s5c2_o3_les_liens_d_issue_hors_tva_ne_portent_pas_d_exercice(base_archive, app_test):
    """Documentation retirée de la version publique."""
    from routes.tva_controle import _lien_issue
    with app_test.application.test_request_context():
        for issue in ({'type': 'societe_archivee', 'id': SOC}, {'type': 'exercice'}):
            href, _libelle = _lien_issue(issue, SOC, EX25)
            assert 'exercice=' not in href, href

def test_s5c2_o3_parcours_du_bailleur_exercice_2025_doublon_ca3_rectifier_reste_sur_2025(base, app_test, csrf_actif):
    """Documentation retirée de la version publique."""
    ecrire(base, tva.saisir_ca3, SOC, champs_ca3(periode_debut=T1[0], periode_fin=T1[1], date_depot='2025-04-20'))
    depart = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX25))
    refuse = poster_ca3(app_test, depart, exercice=EX25)
    assert refuse.status_code == 422
    href, libelle = lien_du_refus(refuse)
    assert libelle == 'Rectifier cette CA3'
    rectification = page(app_test, href)
    action, champs = formulaire(rectification, 'periode_debut', 'rectifie_id')
    assert champs['exercice'] == EX25 and champs['rectifie_id'] != '' and champs['csrf_token']
    champs.update(tva_collectee='320', net_a_payer='268')
    redirection = location(app_test.post(action, data=champs))
    assert parametres(redirection).get('exercice') == [EX25] and urlsplit(redirection).path == '/tva/ca3'
    assert compter(base, 'ca3_deposees') == 2

def test_s5c2_o3_parcours_du_bailleur_exercice_2025_doublon_comptabilisee_remplacer_reste_sur_2025(base, app_test, csrf_actif):
    ecrire(base, tva.saisir_comptabilisee, SOC, champs_compta())
    depart = page(app_test, '/tva/comptabilisee?societe=%s&exercice=%s' % (SOC, EX25))
    refuse = poster_compta(app_test, depart, EX25)
    href, libelle = lien_du_refus(refuse)
    assert libelle == 'Remplacer cette ligne'
    remplacement = page(app_test, href)
    action, champs = formulaire(remplacement, 'periode_debut', 'remplace_id')
    assert champs['exercice'] == EX25 and champs['remplace_id'] != ''
    champs.update(collectee='2,00')
    redirection = location(app_test.post(action, data=champs))
    assert parametres(redirection).get('exercice') == [EX25] and urlsplit(redirection).path == '/tva/comptabilisee'
    assert compter(base, 'tva_comptabilisee') == 2

ABSENT = object()

def refus_doublon_de_t1_2025(base, app_test, ecran, poste, depart=EX25):
    """Documentation retirée de la version publique."""
    if ecran == 'ca3':
        ligne = ecrire(base, tva.saisir_ca3, SOC, champs_ca3(periode_debut=T1[0], periode_fin=T1[1], date_depot='2025-04-20'))
        action, champs = formulaire(page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, depart)), 'periode_debut', 'tva_collectee')
        champs.update(periode_debut=T1[0], periode_fin=T1[1], date_depot='2025-04-20', tva_collectee='300', tva_deductible='52',
                      credit_impute='0', net_a_payer='248', credit_a_reporter='0', reference='R')
        fabrique = lambda ex: '/tva/ca3?societe=%s&rectifie=%d&exercice=%s' % (SOC, ligne, ex)             # noqa: E731
    elif ecran == 'comptabilisee':
        ligne = ecrire(base, tva.saisir_comptabilisee, SOC, champs_compta())
        action, champs = formulaire(page(app_test, '/tva/comptabilisee?societe=%s&exercice=%s' % (SOC, depart)), 'periode_debut',
                                    'collectee')
        champs.update(champs_compta())
        fabrique = lambda ex: '/tva/comptabilisee?societe=%s&remplace=%d&exercice=%s' % (SOC, ligne, ex)    # noqa: E731
    else:
        ecrire(base, tva.saisir_prelevement_manuel, SOC, dict(date_prelevement='2025-02-20', montant='50,00',
                                                              periode_debut=T1[0], periode_fin=T1[1]))
        semer_releve(base, 'R-1', '2025-02-20', 'PRLV DGFIP', -5000)
        ligne = _premier_id(base, 'tva_prelevements')
        action, champs = formulaire(page(app_test, '/tva/prelevements?societe=%s&exercice=%s' % (SOC, depart)), 'date_prelevement',
                                    'montant')
        champs.update(geste='rattacher', id_ligne='R-1', periode_debut=T1[0], periode_fin=T1[1])
        fabrique = lambda ex: '/tva/prelevements?societe=%s&exercice=%s#prelevement-%d' % (SOC, ex, ligne)  # noqa: E731
    if poste is ABSENT:
        champs.pop('exercice', None)
    else:
        champs['exercice'] = poste
    return app_test.post(action, data=champs), fabrique

LIBELLE_DU_LIEN = {'ca3': 'Rectifier cette CA3', 'comptabilisee': 'Remplacer cette ligne', 'prelevement': 'Voir ce prélèvement'}
ECRANS = sorted(LIBELLE_DU_LIEN)

@pytest.mark.parametrize('ecran', ECRANS)
def test_s5c3_r3_1_page_2026_choisie_ligne_visee_de_2025_le_lien_d_issue_reste_sur_2026(base, app_test, ecran):
    """Documentation retirée de la version publique."""
    reponse, lien = refus_doublon_de_t1_2025(base, app_test, ecran, EX26, depart=EX26)
    href, libelle = lien_du_refus(reponse)
    assert libelle == LIBELLE_DU_LIEN[ecran]
    assert href == lien(EX26), href
    assert cache_exercice(corps(reponse)) == [EX26]

@pytest.mark.parametrize('poste', [pytest.param(ABSENT, id='absent'), pytest.param('', id='vide')])
@pytest.mark.parametrize('ecran', ECRANS)
def test_s5c3_r3_1_sans_exercice_poste_le_lien_d_issue_porte_le_plus_recent_non_archive(base, app_test, ecran, poste):
    """Documentation retirée de la version publique."""
    reponse, lien = refus_doublon_de_t1_2025(base, app_test, ecran, poste, depart=EX25)
    href, libelle = lien_du_refus(reponse)
    assert libelle == LIBELLE_DU_LIEN[ecran]
    assert href == lien(EX26), href
    assert cache_exercice(corps(reponse)) == [EX26]

def test_s5c3_r3_1_le_lien_d_annulation_d_un_chevauchement_croise_reste_sur_2026_et_son_ancre_existe_sur_cette_page(base, app_test):
    """Documentation retirée de la version publique."""
    ligne = ecrire(base, tva.saisir_ca3, SOC, champs_ca3(periode_debut=T1[0], periode_fin=T1[1], date_depot='2025-04-20'))
    depart = page(app_test, '/tva/ca3?societe=%s&exercice=%s' % (SOC, EX26))
    reponse = poster_ca3(app_test, depart, exercice=EX26, periode_debut='2025-02-01', periode_fin='2025-04-30', date_depot='2025-05-20')
    href, libelle = lien_du_refus(reponse)
    assert libelle == 'Annuler cette CA3'
    assert href == '/tva/ca3?societe=%s&exercice=%s#ligne-ca3-%d' % (SOC, EX26, ligne), href
    assert 'id="ligne-ca3-%d"' % ligne in page(app_test, href.split('#')[0])

@pytest.mark.parametrize('etranger', [EX_ZZ, 'EX-INCONNU', 'x" onmouseover="1', '   '])
@pytest.mark.parametrize('ecran', ECRANS)
def test_s5c3_r3_3_un_exercice_d_une_autre_societe_ou_inconnu_n_est_jamais_reporte_dans_le_lien_d_issue(base, app_test, ecran, etranger):
    """Documentation retirée de la version publique."""
    reponse, lien = refus_doublon_de_t1_2025(base, app_test, ecran, etranger, depart=EX25)
    href, libelle = lien_du_refus(reponse)
    assert libelle == LIBELLE_DU_LIEN[ecran]
    assert href == lien(EX26), href
    assert cache_exercice(corps(reponse)) == [EX26]

def cache_exercice(html_page):
    """Documentation retirée de la version publique."""
    return sorted(set(re.findall(r'name="exercice" value="([^"]*)"', html_page)))
