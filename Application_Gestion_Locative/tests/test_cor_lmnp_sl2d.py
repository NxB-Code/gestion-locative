"""Documentation retirée de la version publique."""
import re

import pytest

from db.core import get_db_context
from db.fiscal import amortissements as amortissements_mod
from db.fiscal import calculer_stock_39c
from db.fiscal import par_regime as par_regime_mod
from db.fiscal.amortissements import resultats_par_exercice
from db.fiscal.d2065_balance import _stock_rederoule
from db.fiscal.deficits_is import calculer_stock_deficits_is, enregistrer_deficits_is_initial
from tests.test_cor_lmnp_sl2a import SOC, _codes, _entite, _export, _point, _synthese, _travail_c3, _travaux_exportes
from tests.test_cor_lmnp_sl2b import TEXTE_DOTATION, _faire_lever, _ligne_amort_2025

CODE_STOCK = 'stock_travaux_ht_manquant'
TEXTE_STOCK_2026 = ("Déficits et amortissements reportés provisoires : saisissez le montant hors taxe des travaux "
                    "de l'exercice clos en 2026.")
TEXTE_STOCK_2025_2026 = ("Déficits et amortissements reportés provisoires : saisissez le montant hors taxe des travaux "
                         "des exercices clos en 2025 et 2026.")
TEXTE_STOCK_2024_2025_2026 = ("Déficits et amortissements reportés provisoires : saisissez le montant hors taxe des travaux "
                              "des exercices clos en 2024, 2025 et 2026.")

def _is_ht_manquant_2026(db_test, ht=0):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'IS', assujettie=1, taux=10.0)
    enregistrer_deficits_is_initial(SOC, 2025, 0)
    _travail_c3(db_test, 'S1-T', 1100000, ht=ht, date_debut='2026-03-01', date_fin='2026-06-15')

def test_m1_is_le_ht_manquant_de_2026_marque_la_synthese_2027_et_pas_2026_deux_fois(db_test):
    _is_ht_manquant_2026(db_test)
    s26, s27 = _synthese(2026), _synthese(2027)
    assert 'travaux_montant_ht_manquant' in _codes(s26) and CODE_STOCK not in _codes(s26)
    assert CODE_STOCK in _codes(s27)
    point = _point(s27, CODE_STOCK)
    assert point['message'] == TEXTE_STOCK_2026 and point['rend_provisoire'] is True
    assert point['lien'] == '/travaux' and point['libelle_lien'] == 'Ouvrir les travaux'
    assert TEXTE_STOCK_2026 in s27['alertes']
    assert 'travaux_montant_ht_manquant' not in _codes(s27)

def test_m1_is_le_re_deroule_porte_l_exercice_en_cause_et_jamais_l_exercice_affiche(db_test):
    _is_ht_manquant_2026(db_test)
    with get_db_context() as conn:
        assert calculer_stock_deficits_is(conn, SOC, 2027)['exercices_ht_manquant'] == [2026]
        assert 'exercices_ht_manquant' not in calculer_stock_deficits_is(conn, SOC, 2026)
        ligne = resultats_par_exercice(conn, SOC, 2026, 2026)[0]
    assert ligne['travaux_ht_manquant'] == ['S1-T']

def test_m1_is_temoin_ht_saisi_aucune_marque_et_le_deficit_de_10000_euros_est_la(db_test):
    _is_ht_manquant_2026(db_test, ht=1000000)
    s27 = _synthese(2027)
    assert CODE_STOCK not in _codes(s27)
    assert s27['lignes_formulaire']['deficits_anterieurs_disponibles'] == 1000000
    with get_db_context() as conn:
        assert 'exercices_ht_manquant' not in calculer_stock_deficits_is(conn, SOC, 2027)
        assert set(resultats_par_exercice(conn, SOC, 2026, 2026)[0]) == {'exercice', 'resultat_avant_amort', 'dotation'}

def test_m1_lmnp_le_ht_manquant_de_2026_marque_le_stock_39c_de_2027(db_test):
    _entite(db_test, 'LMNP', assujettie=1, taux=10.0)
    _ligne_amort_2025()
    _travail_c3(db_test, 'S1-T', 1100000, ht=0, date_debut='2026-03-01', date_fin='2026-06-15')
    assert calculer_stock_39c(SOC, 2027)['exercices_ht_manquant'] == [2026]
    s26, s27 = _synthese(2026), _synthese(2027)
    assert CODE_STOCK not in _codes(s26) and 'travaux_montant_ht_manquant' in _codes(s26)
    assert CODE_STOCK in _codes(s27) and _point(s27, CODE_STOCK)['message'] == TEXTE_STOCK_2026
    assert _point(s27, CODE_STOCK)['rend_provisoire'] is True

def test_m1_lmnp_temoin_ht_saisi_aucune_cle_neuve(db_test):
    _entite(db_test, 'LMNP', assujettie=1, taux=10.0)
    _ligne_amort_2025()
    _travail_c3(db_test, 'S1-T', 1100000, ht=1000000, date_debut='2026-03-01', date_fin='2026-06-15')
    assert 'exercices_ht_manquant' not in calculer_stock_39c(SOC, 2027)
    assert CODE_STOCK not in _codes(_synthese(2027))

def test_m1_deux_exercices_en_cause_une_seule_phrase_les_deux_annees(db_test):
    _entite(db_test, 'IS', assujettie=1, taux=10.0)
    enregistrer_deficits_is_initial(SOC, 2024, 0)
    _travail_c3(db_test, 'S1-A', 1100000, ht=0, date_debut='2025-03-01', date_fin='2025-06-15')
    _travail_c3(db_test, 'S1-B', 550000, ht=0, date_debut='2026-03-01', date_fin='2026-06-15')
    s27 = _synthese(2027)
    assert [p['code'] for p in s27['alertes_provisoires']].count(CODE_STOCK) == 1
    assert _point(s27, CODE_STOCK)['message'] == TEXTE_STOCK_2025_2026
    with get_db_context() as conn:
        assert calculer_stock_deficits_is(conn, SOC, 2027)['exercices_ht_manquant'] == [2025, 2026]

def test_m1_trois_exercices_en_cause_virgules_puis_et_avant_le_dernier(db_test):
    _entite(db_test, 'IS', assujettie=1, taux=10.0)
    enregistrer_deficits_is_initial(SOC, 2023, 0)
    _travail_c3(db_test, 'S1-Z', 330000, ht=0, date_debut='2024-03-01', date_fin='2024-06-15')
    _travail_c3(db_test, 'S1-A', 1100000, ht=0, date_debut='2025-03-01', date_fin='2025-06-15')
    _travail_c3(db_test, 'S1-B', 550000, ht=0, date_debut='2026-03-01', date_fin='2026-06-15')
    s27 = _synthese(2027)
    assert _point(s27, CODE_STOCK)['message'] == TEXTE_STOCK_2024_2025_2026
    with get_db_context() as conn:
        assert calculer_stock_deficits_is(conn, SOC, 2027)['exercices_ht_manquant'] == [2024, 2025, 2026]

def test_m1_un_travail_a_ht_manquant_apres_l_exercice_affiche_ne_marque_pas_l_exercice_affiche(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'IS', assujettie=1, taux=10.0)
    enregistrer_deficits_is_initial(SOC, 2024, 0)
    _travail_c3(db_test, 'S1-T', 1100000, ht=0, date_debut='2027-03-01', date_fin='2027-06-15')
    assert CODE_STOCK not in _codes(_synthese(2026))

def test_m1_liasse_2065_le_stock_re_deroule_relaie_la_dotation_en_echec(db_test, monkeypatch):
    _entite(db_test, 'IS')
    _ligne_amort_2025()
    _faire_lever(monkeypatch, amortissements_mod)
    with get_db_context() as conn:
        _stock, notes = _stock_rederoule(conn, SOC, 2027)
    assert "stock de déficits re-déroulé : " + TEXTE_DOTATION in notes

def test_m1_liasse_2065_le_stock_re_deroule_relaie_le_ht_manquant(db_test):
    _is_ht_manquant_2026(db_test)
    with get_db_context() as conn:
        _stock, notes = _stock_rederoule(conn, SOC, 2027)
    assert [n for n in notes if 'hors taxe' in n] == [
        "stock de déficits re-déroulé : exercice(s) 2026 avec un montant hors taxe de travaux manquant, déficit à corriger"]

def test_m1_liasse_2065_temoin_sans_cause_aucune_note_neuve(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'IS')
    _ligne_amort_2025()
    with get_db_context() as conn:
        notes = _stock_rederoule(conn, SOC, 2027)[1]
    assert not [n for n in notes if 'hors taxe' in n or 'Dotation aux amortissements' in n]

def _cellule(html, testid):
    """Documentation retirée de la version publique."""
    m = re.search(r'data-testid="' + re.escape(testid) + r'"[^>]*>(.*?)</', html, re.S)
    return None if m is None else re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', m.group(1))).strip()

TESTIDS_A_SERVIR_BIC = ('fiscal-bic-amortissements-carte', 'fiscal-bic-dotation-total', 'fiscal-bic-amort-deductible',
                        'fiscal-amortissements-bien', 'fiscal-amortissements-total')

def test_m2_lmnp_la_dotation_en_echec_s_affiche_a_renseigner_partout(app_test, db_test, monkeypatch):
    _entite(db_test, 'LMNP')
    _faire_lever(monkeypatch, par_regime_mod)
    html = app_test.get(f'/fiscal?societe={SOC}&annee=2026').get_data(as_text=True)
    for testid in TESTIDS_A_SERVIR_BIC:
        assert _cellule(html, testid) == 'à renseigner', testid
        assert re.search(r'data-testid="' + testid + r'"[^>]*data-etat="a_servir"|data-etat="a_servir"[^>]*data-testid="'
                         + testid + '"', html), testid

def test_m2_lmnp_temoin_sans_echec_les_montants_restent_chiffres(app_test, db_test):
    _entite(db_test, 'LMNP')
    _ligne_amort_2025()
    html = app_test.get(f'/fiscal?societe={SOC}&annee=2026').get_data(as_text=True)
    assert 'data-etat="a_servir"' not in html
    for testid in ('fiscal-bic-amortissements-carte', 'fiscal-bic-dotation-total'):
        assert 'à servir' not in (_cellule(html, testid) or '') and 'à renseigner' not in (_cellule(html, testid) or '')
        assert '€' in (_cellule(html, testid) or '')

def test_m2_is_la_dotation_en_echec_s_affiche_a_renseigner_carte_et_ligne(app_test, db_test, monkeypatch):
    _entite(db_test, 'IS')
    _faire_lever(monkeypatch, par_regime_mod)
    html = app_test.get(f'/fiscal?societe={SOC}&annee=2026').get_data(as_text=True)
    for testid in ('fiscal-is-amortissements-carte', 'fiscal-is-dotation-ligne', 'fiscal-amortissements-bien',
                   'fiscal-amortissements-total'):
        assert _cellule(html, testid) == 'à renseigner', testid

def test_m2_is_temoin_sans_echec_aucune_marque(app_test, db_test):
    _entite(db_test, 'IS')
    _ligne_amort_2025()
    html = app_test.get(f'/fiscal?societe={SOC}&annee=2026').get_data(as_text=True)
    assert 'data-etat="a_servir"' not in html

def test_m3_le_travail_sans_fin_commence_avant_figure_dans_la_liste_de_l_exercice_du_point(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'LMNP', cloture='30/06')
    _travail_c3(db_test, 'S2-T', 300000, date_debut='2025-03-01', date_fin='')
    s26 = _synthese(2026)
    assert 'travaux_date_fin_manquante' in _codes(s26) and _point(s26, 'travaux_date_fin_manquante')['nombre'] == 1
    ex26, ex25 = _travaux_exportes(_export(2026)), _travaux_exportes(_export(2025))
    assert set(ex26) == {'S2-T'} and set(ex25) == {'S2-T'}
    assert ex26['S2-T']['motif'] == "date de fin des travaux manquante : non déduit"
    assert ex26['S2-T']['deductible_centimes'] == 0

def test_m3_temoin_un_travail_en_cours_sans_fin_n_entre_pas_dans_la_liste_d_un_exercice_sans_point(db_test):
    _entite(db_test, 'LMNP', cloture='30/06')
    _travail_c3(db_test, 'S2-T', 300000, date_debut='2025-03-01', date_fin='', statut='En cours')
    assert 'travaux_date_fin_manquante' not in _codes(_synthese(2026))
    assert 'S2-T' not in _travaux_exportes(_export(2026))
