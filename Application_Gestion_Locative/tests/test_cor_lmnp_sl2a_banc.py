"""Documentation retirée de la version publique."""
import pytest

from db.core import get_db_context
from db.fiscal.amortissements import (
    _lire_travaux_de_l_exercice, base_des_travaux, base_des_travaux_du_bien,
)
from db.fiscal.exercice import bornes_exercice
from services.export_depenses_comptable import MOTIF_HT_MANQUANT, lire_lignes_export
from tests.test_cor_lmnp_sl2a import (
    BIEN, SOC, TEXTE_SANS_TVA, _codes, _engage, _entite, _export, _lecteur, _point, _synthese, _travail_c3,
    _travaux_exportes,
)
from tests.test_k2_dossier_comptable import _sql

def test_p_taux_illisible_ou_vide_reste_en_ttc():
    """Documentation retirée de la version publique."""
    assert base_des_travaux(True, 'abc') == 'TTC'
    assert base_des_travaux(True, None) == 'TTC'
    assert base_des_travaux(True, '') == 'TTC'
    assert base_des_travaux(True, '5,5 %') == 'TTC'
    assert base_des_travaux(True, 5.5) == 'HT' and base_des_travaux(True, '10') == 'HT'

def test_p_bien_introuvable_reste_en_ttc(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=10)
    with get_db_context() as conn:
        assert base_des_travaux_du_bien(conn, SOC, 'BIEN-INCONNU') == 'TTC'
        assert base_des_travaux_du_bien(conn, SOC, BIEN) == 'HT'

def test_p_date_de_fin_faite_d_espaces_est_une_date_de_fin_manquante(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-03-01', date_fin='   ')
    assert _engage(2026) == {}
    assert 'travaux_date_fin_manquante' in _codes(_synthese(2026))
    assert 'C3-T1' in _travaux_exportes(_export(2026))

def test_p_travail_a_zero_euro_n_est_pas_un_hors_taxe_manquant(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=10)
    _travail_c3(db_test, 'C3-T1', 0, ht=0, date_fin='2026-03-01')
    assert 'travaux_montant_ht_manquant' not in _codes(_synthese(2026))
    lu = _lecteur(2026)
    assert len(lu) == 1 and lu[0]['montant_retenu'] == 0

def test_p_point_date_de_fin_un_seul_travail_puis_deux(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=10)
    _travail_c3(db_test, 'C3-T1', 55000, ht=50000, date_debut='2026-03-01', date_fin='')
    point = _point(_synthese(2026), 'travaux_date_fin_manquante')
    assert point['nombre'] == 1 and point['montant'] == 50000
    assert point['lien'] == '/travaux/C3-T1/modifier' and point['libelle_lien'] == 'Ouvrir le travail'
    _travail_c3(db_test, 'C3-T2', 33000, ht=30000, date_debut='2026-04-01', date_fin='')
    point = _point(_synthese(2026), 'travaux_date_fin_manquante')
    assert point['nombre'] == 2 and point['montant'] == 80000
    assert point['lien'] == '/travaux' and point['libelle_lien'] == 'Ouvrir les travaux'

def test_p_point_date_de_fin_sans_hors_taxe_retombe_sur_le_ttc(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=10)
    _travail_c3(db_test, 'C3-T1', 55000, ht=0, date_debut='2026-03-01', date_fin='')
    assert _point(_synthese(2026), 'travaux_date_fin_manquante')['montant'] == 55000

def test_p_lecteur_de_l_export_sans_periode_suit_le_moteur(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=10)
    _travail_c3(db_test, 'C3-T1', 55000, ht=50000, date_debut='2025-12-20', date_fin='2026-01-10')
    _travail_c3(db_test, 'C3-T2', 33000, ht=0, date_debut='2026-02-01', date_fin='2026-02-20')
    with get_db_context() as conn:
        lignes = {t['id_travaux']: t for t in lire_lignes_export(conn, SOC)['travaux']}
    assert lignes['C3-T1']['rattachement'] == '2026-01-10'
    assert lignes['C3-T1']['deductible_centimes'] == 50000
    assert lignes['C3-T2']['deductible_centimes'] == 0 and lignes['C3-T2']['motif'] == MOTIF_HT_MANQUANT

def test_p_exercice_non_civil_points_et_information_sur_l_exercice(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'IS', assujettie=1, taux=10, cloture='30/06')
    _travail_c3(db_test, 'C3-T1', 110000, ht=0, date_debut='2025-09-01', date_fin='2025-09-10')
    assert 'travaux_montant_ht_manquant' in _codes(_synthese(2026))
    _sql(db_test, "UPDATE biens SET taux_tva = 0 WHERE id_bien = ?", (BIEN,))
    infos = [i['code'] for i in _synthese(2026).get('informations', [])]
    assert 'travaux_bien_sans_tva' in infos

def test_p_information_sans_tva_est_aussi_une_alerte_de_la_synthese(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=0)
    _travail_c3(db_test, 'C3-T1', 120000, ht=100000, date_fin='2026-03-01')
    alertes = _synthese(2026)['alertes']
    assert any(a.endswith(TEXTE_SANS_TVA) and a != TEXTE_SANS_TVA for a in alertes)

def test_p_lecteur_interne_un_hors_taxe_manquant_n_a_ni_zero_ni_ttc(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=10)
    _travail_c3(db_test, 'C3-T1', 110000, ht=0, date_fin='2026-03-01')
    with get_db_context() as conn:
        ex = bornes_exercice(conn, SOC, 2026)
        lus = _lire_travaux_de_l_exercice(conn, SOC, ex['debut'], ex['fin'])
    assert len(lus) == 1 and lus[0]['ht_manquant'] is True and lus[0]['montant_retenu'] is None
