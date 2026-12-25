"""Documentation retirée de la version publique."""
import logging

import pytest

import database as db
from db.core import get_db_context
from db.fiscal import calculer_stock_39c, get_synthese_fiscale_v2
from db.fiscal import amortissements as amortissements_mod
from db.fiscal import par_regime as par_regime_mod
from db.fiscal.amortissements import (
    initialiser_amortissements_bien, preparer_initialisation_amortissements, resultats_par_exercice,
    travaux_en_charge_a_corriger,
)
from db.fiscal.deficits_is import calculer_stock_deficits_is
from db.fiscal.exercice import bornes_exercice
from tests.test_cor_lmnp_sl2a import (
    BIEN, SOC, TEXTE_FIN_MANQUANTE, TEXTE_SANS_TVA, _codes, _engage, _entite, _export, _synthese, _travail_c3,
    _travaux_exportes,
)
from tests.test_k2_dossier_comptable import _sql
from tests.test_lot_b2_amortissement_par_travaux import BIEN as BIEN_B2, _semer as _semer_b2, _travaux as _travaux_b2

TEXTE_DOTATION = "Dotation aux amortissements non calculée pour le bien Adresse C3-B : vérifiez sa fiche d'amortissement."

def _bati(valeur_achat, bati=None, terrain=None):
    _semer_b2([], achat=valeur_achat)
    if bati is not None:
        db.execute("UPDATE biens SET valeur_bati = ? WHERE id_bien = ?", (bati, BIEN_B2))
    if terrain is not None:
        db.execute("UPDATE biens SET valeur_terrain = ? WHERE id_bien = ?", (terrain, BIEN_B2))
    return preparer_initialisation_amortissements(BIEN_B2)

def _ligne_bati(apercu):
    return next((l for l in apercu['lignes'] if l['type_amort'] == 'Bâti'), None)

def test_c8_terrain_saisi_le_bati_est_le_prix_moins_le_terrain(db_test):
    """Documentation retirée de la version publique."""
    apercu = _bati(10_000_000, terrain=2_500_000)
    assert _ligne_bati(apercu)['valeur_origine'] == 7_500_000
    assert apercu['bati_estime'] is False
    assert apercu['bati_origine'] == 'achat_moins_terrain' and apercu['valeur_terrain'] == 2_500_000

def test_c8_valeur_bati_saisie_prime_sur_achat_moins_terrain(db_test):
    apercu = _bati(10_000_000, bati=6_000_000, terrain=2_500_000)
    assert _ligne_bati(apercu)['valeur_origine'] == 6_000_000
    assert apercu['bati_estime'] is False and apercu['bati_origine'] == 'saisi'

def test_c8_ni_bati_ni_terrain_garde_l_estimation_a_85_pour_cent(db_test):
    """Documentation retirée de la version publique."""
    apercu = _bati(10_000_000)
    assert _ligne_bati(apercu)['valeur_origine'] == 8_500_000
    assert apercu['bati_estime'] is True and apercu['bati_origine'] == 'estime_85'

def test_c8_terrain_a_zero_n_est_pas_un_terrain_saisi(db_test):
    """Documentation retirée de la version publique."""
    apercu = _bati(10_000_000, terrain=0)
    assert _ligne_bati(apercu)['valeur_origine'] == 8_500_000 and apercu['bati_estime'] is True

def test_c8_terrain_egal_ou_superieur_au_prix_ne_devine_rien(db_test):
    """Documentation retirée de la version publique."""
    apercu = _bati(10_000_000, terrain=10_000_000)
    assert _ligne_bati(apercu) is None
    assert apercu['bati_estime'] is False
    assert any('terrain' in e.lower() and 'prix' in e.lower() for e in apercu['erreurs'])

def test_c8_l_initialisation_cree_la_ligne_batie_du_terrain_saisi(db_test):
    _bati(10_000_000, terrain=2_500_000)
    assert initialiser_amortissements_bien(BIEN_B2)['crees'] == 1
    ligne = db.fetchone("SELECT valeur_origine FROM amortissements WHERE id_bien=? AND type_amort='Bâti'", (BIEN_B2,))
    assert ligne['valeur_origine'] == 7_500_000

def test_c8_un_travail_amortissable_archive_n_est_jamais_propose(db_test):
    """Documentation retirée de la version publique."""
    _semer_b2([])
    _travaux_b2('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10)
    _travaux_b2('TRV-2', 'Toiture', 600_000, '2025-04-15', 10)
    db.execute("UPDATE travaux SET archive = 1 WHERE id_travaux = 'TRV-2'")
    apercu = preparer_initialisation_amortissements(BIEN_B2)
    sources = {l.get('id_source'): l for l in apercu['lignes'] if l.get('id_source')}
    assert set(sources) == {'TRV-1'} and sources['TRV-1']['statut'] == 'à créer'
    assert not [l for l in apercu['lignes'] if l['statut'] == 'à vérifier']
    assert initialiser_amortissements_bien(BIEN_B2)['crees'] == 1

def test_c8_texte_de_l_ecran_terrain_a_15_pour_cent_seulement_si_estime(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_b2([], achat=12_000_000)
    page_estimee = app_test.get(f"/biens/{BIEN_B2}/amortissement").text
    assert "85 %" in page_estimee and "terrain à 15 %" in page_estimee
    db.execute("UPDATE biens SET valeur_terrain = 3000000 WHERE id_bien = ?", (BIEN_B2,))
    page_saisie = app_test.get(f"/biens/{BIEN_B2}/amortissement").text
    assert "terrain à 15 %" not in page_saisie and "85 %" not in page_saisie
    assert "moins le terrain saisi" in page_saisie and "30 000,00" in page_saisie.replace(' ', ' ').replace('\xa0', ' ')

def _faire_lever(monkeypatch, *modules):
    def _echec(*args, **kwargs):
        raise RuntimeError("dotation illisible")
    for module in modules:
        monkeypatch.setattr(module, 'calculer_amortissements', _echec)

def _ligne_amort_2025():
    """Documentation retirée de la version publique."""
    _sql_amort = ("INSERT INTO amortissements (id_amort, id_bien, type_amort, libelle, valeur_origine, duree_annees, "
                  "date_debut, cumul_amorti, statut) VALUES ('AM-SL2B', ?, 'Bâti', 'Bâtiment', 3000000, 10, "
                  "'2025-01-01', 0, 'En cours')")
    db.execute(_sql_amort, (BIEN,))

def test_c12_synthese_lmnp_dotation_en_echec_alerte_et_total_a_servir(db_test, monkeypatch, caplog):
    _entite(db_test, 'LMNP')
    _faire_lever(monkeypatch, par_regime_mod)
    with caplog.at_level(logging.WARNING):
        soc = _synthese(2026)
    assert TEXTE_DOTATION in soc['alertes']
    assert 'dotation_non_calculee' in _codes(soc)
    point = next(p for p in soc['alertes_provisoires'] if p['code'] == 'dotation_non_calculee')
    assert point['rend_provisoire'] is True and point['message'] == TEXTE_DOTATION and point['nombre'] == 1
    assert soc['totaux']['amortissements_a_servir'] is True
    assert soc['lignes'][0]['amortissements_a_servir'] is True
    assert any('C3-B' in r.getMessage() and r.exc_info for r in caplog.records)

def test_c12_texte_exact_de_la_dotation_non_calculee_dans_les_trois_sorties(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    exact = ("Dotation aux amortissements non calculée pour le bien Adresse C3-B : "
             "vérifiez sa fiche d'amortissement.")
    _entite(db_test, 'LMNP')
    _ligne_amort_2025()
    _faire_lever(monkeypatch, amortissements_mod, par_regime_mod)
    with get_db_context() as conn:
        lignes = resultats_par_exercice(conn, SOC, 2025, 2026)
    assert [l['alertes_dotation'] for l in lignes] == [[exact]] * 2
    soc = _synthese(2026)
    assert [a for a in soc['alertes'] if 'non calculée' in a] == [exact]
    point = next(p for p in soc['alertes_provisoires'] if p['code'] == 'dotation_non_calculee')
    assert point['message'] == exact
    assert 'à vérifier' not in point['message']

def test_c12_temoin_sans_exception_aucune_cle_neuve(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'LMNP')
    _ligne_amort_2025()
    soc = _synthese(2027)
    assert 'dotation_non_calculee' not in _codes(soc)
    assert not [a for a in soc['alertes'] if 'non calculée' in a]
    assert 'amortissements_a_servir' not in soc['totaux'] and 'amortissements_a_servir' not in soc['lignes'][0]
    with get_db_context() as conn:
        lignes = resultats_par_exercice(conn, SOC, 2025, 2026)
    assert [set(l) for l in lignes] == [{'exercice', 'resultat_avant_amort', 'dotation'}] * 2
    detail = calculer_stock_39c(SOC, 2027)
    assert 'alertes_dotation' not in detail
    assert [set(d) for d in detail['detail_annees']] == [{'annee', 'plafond', 'dotation', 'deduit', 'stock_apres'}] * 2
    assert lignes[0]['dotation'] == detail['detail_annees'][0]['dotation'] > 0

def test_c12_boucle_commune_signale_le_bien_et_marque_l_exercice(db_test, monkeypatch):
    _entite(db_test, 'LMNP')
    _ligne_amort_2025()
    _faire_lever(monkeypatch, amortissements_mod)
    with get_db_context() as conn:
        lignes = resultats_par_exercice(conn, SOC, 2025, 2026)
    assert [l['dotation_a_servir'] for l in lignes] == [True, True]
    assert [l['alertes_dotation'] for l in lignes] == [[TEXTE_DOTATION]] * 2
    assert [l['dotation'] for l in lignes] == [0, 0]

def test_c12_le_stock_39c_garde_sa_sortie_et_remonte_l_alerte(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'LMNP')
    _ligne_amort_2025()
    _faire_lever(monkeypatch, amortissements_mod)
    stock = calculer_stock_39c(SOC, 2027)
    assert stock['alertes_dotation'] == [TEXTE_DOTATION]
    assert all(d['a_servir'] is True for d in stock['detail_annees'])
    assert [d['annee'] for d in stock['detail_annees']] == [2025, 2026]
    soc = _synthese(2027)
    assert TEXTE_DOTATION in soc['alertes'] and 'dotation_non_calculee' in _codes(soc)

def test_c12_le_report_des_deficits_is_garde_sa_sortie_et_remonte_l_alerte(db_test, monkeypatch):
    _entite(db_test, 'IS')
    _ligne_amort_2025()
    _faire_lever(monkeypatch, amortissements_mod)
    with get_db_context() as conn:
        report = calculer_stock_deficits_is(conn, SOC, 2027)
    assert report['alertes_dotation'] == [TEXTE_DOTATION]
    assert [d['exercice'] for d in report['detail']] == [2025, 2026, 2027]
    soc = _synthese(2027)
    assert TEXTE_DOTATION in soc['alertes'] and 'dotation_non_calculee' in _codes(soc)

def test_c12_is_temoin_sans_exception_pas_de_cle_neuve(db_test):
    _entite(db_test, 'IS')
    _ligne_amort_2025()
    with get_db_context() as conn:
        report = calculer_stock_deficits_is(conn, SOC, 2027)
    assert 'alertes_dotation' not in report
    assert 'dotation_non_calculee' not in _codes(_synthese(2027))

def test_k_chantier_commence_en_2026_sans_fin_aucun_point_en_2024_point_en_2026(db_test):
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-03-01', date_fin='')
    assert 'travaux_date_fin_manquante' not in _codes(_synthese(2024))
    assert 'travaux_date_fin_manquante' not in _codes(_synthese(2025))
    assert 'travaux_date_fin_manquante' in _codes(_synthese(2026))
    assert TEXTE_FIN_MANQUANTE in _synthese(2026)['alertes']
    assert TEXTE_FIN_MANQUANTE not in _synthese(2024)['alertes']

def test_k_le_point_reste_pour_les_exercices_suivants_le_debut(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-03-01', date_fin='')
    assert 'travaux_date_fin_manquante' in _codes(_synthese(2027))

def test_k_sans_date_de_debut_le_point_porte_sur_tout_exercice(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='', date_fin='')
    for annee in (2024, 2026):
        assert 'travaux_date_fin_manquante' in _codes(_synthese(annee))

def test_k_le_lecteur_et_l_export_suivent_la_meme_borne(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-03-01', date_fin='')
    with get_db_context() as conn:
        ex24, ex26 = bornes_exercice(conn, SOC, 2024), bornes_exercice(conn, SOC, 2026)
        assert travaux_en_charge_a_corriger(conn, SOC, ex24['debut'], ex24['fin']) == []
        assert [a['cause'] for a in travaux_en_charge_a_corriger(conn, SOC, ex26['debut'], ex26['fin'])] == ['date_fin']
    assert 'fin' in _travaux_exportes(_export(2026))['C3-T1']['motif'].lower()

def test_k_debut_en_aaaa_mm_dans_l_exercice_garde_le_point(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-12', date_fin='')
    assert 'travaux_date_fin_manquante' in _codes(_synthese(2026))
    assert 'travaux_date_fin_manquante' not in _codes(_synthese(2025))

def _provisoires(societe):
    return sorted(p['code'] for p in societe.get('alertes_provisoires', []) if p.get('rend_provisoire'))

def test_j_l_information_sans_tva_ne_rend_rien_provisoire_ni_a_servir(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=0)
    _travail_c3(db_test, 'C3-T1', 120000, ht=100000, date_fin='2026-03-01')
    avec = _synthese(2026)
    export_avec = _export(2026)
    assert any(TEXTE_SANS_TVA in a for a in avec['alertes'])
    assert any(i['code'] == 'travaux_bien_sans_tva' for i in avec['informations'])

    _sql(db_test, "UPDATE societes SET assujetti_tva = 0 WHERE id_societe = ?", (SOC,))
    sans = _synthese(2026)
    assert not any(TEXTE_SANS_TVA in a for a in sans['alertes'])
    assert _provisoires(avec) == _provisoires(sans)
    assert 'travaux_bien_sans_tva' not in _codes(avec)
    assert avec['totaux'] == sans['totaux'] and avec['lignes_formulaire'] == sans['lignes_formulaire']
    assert not any('a_servir' in cle for cle in avec['totaux'])
    assert avec.get('exercice_incomplet') == sans.get('exercice_incomplet')
    t = _travaux_exportes(export_avec)['C3-T1']
    assert t['deductible_centimes'] == 120000 and t['motif'] == ''
    assert export_avec['total_deductible'] == _export(2026)['total_deductible'] == sum(_engage(2026).values())
    assert not any(TEXTE_SANS_TVA in str(l) for l in export_avec['travaux'])
