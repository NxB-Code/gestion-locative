"""Documentation retirée de la version publique."""
import re
from datetime import date

import pytest

from db.fiscal import get_synthese_2044, get_synthese_2072
from db.fiscal.moteur_ir import calculer_ir
from db.fiscal_preparation import get_preparation_fiscale
from tests.test_cor_ir_sl3a2a_point0_agence_sans_versement import _plancher
from tests.test_cor_ir_sl3a2aii_c3_regularisation_copro_n1 import ANNEE, SOC, _semer

INCONNUE = 'copro_n1_inconnue'
REGUL = 'copro_n1_regularisation_non_saisie'
LES_DEUX = (INCONNUE, REGUL)

@pytest.fixture(autouse=True)
def _jour_fige(monkeypatch):
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date(2027, 1, 1))

def _filtrer(codes):
    return [c for c in codes if c in LES_DEUX]

def _lecteurs(app):
    """Documentation retirée de la version publique."""
    page = app.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True)
    return {
        'calcul': _filtrer(a['code'] for a in calculer_ir(SOC, ANNEE)['temoins']['alertes_provisoires']),
        '2044': _filtrer(a['code'] for a in get_synthese_2044(SOC, ANNEE)['alertes_provisoires']),
        '2072': _filtrer(a['code'] for a in get_synthese_2072(SOC, ANNEE)['alertes_provisoires']),
        'preparation': _filtrer(d['code'] for d in get_preparation_fiscale(SOC, ANNEE)['details_manques']),
        'page': _filtrer(re.findall(r'data-alerte="([a-z0-9_]+)"', page)),
    }

def _avant_plancher(app, db):
    """Documentation retirée de la version publique."""
    _plancher(db, '2025')
    assert app.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').status_code == 200

def test_d1_n1_saisissable_sans_aucune_depense_et_sans_saisie_aucun_point(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, copro_n1=False, autre_n1=False)
    calcul = calculer_ir(SOC, ANNEE)
    assert [a['code'] for a in calcul['temoins']['alertes_provisoires'] if a['code'] in LES_DEUX] == []
    assert calcul['lignes']['230'] == 0
    assert _lecteurs(app_test) == {'calcul': [], '2044': [], '2072': [], 'preparation': [], 'page': []}

def test_d1_temoin_avant_le_plancher_le_point_reste_avec_sa_cause(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, copro_n1=False, autre_n1=False)
    _avant_plancher(app_test, db_test)
    points = [a for a in calculer_ir(SOC, ANNEE)['temoins']['alertes_provisoires'] if a['code'] == INCONNUE]
    assert len(points) == 1
    assert points[0]['cause'] == 'avant_plancher'
    assert points[0]['libelle_lien'] == 'Saisir la régularisation'
    assert points[0]['lien'] == f'/fiscal/2072/{SOC}?annee=2025'

def test_d1_une_depense_de_n1_ne_change_rien_au_resultat_sans_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, copro_n1=False, autre_n1=True)
    assert _lecteurs(app_test) == {'calcul': [], '2044': [], '2072': [], 'preparation': [], 'page': []}

