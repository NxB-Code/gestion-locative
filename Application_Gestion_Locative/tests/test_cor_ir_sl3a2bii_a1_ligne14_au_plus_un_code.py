"""Documentation retirée de la version publique."""
import pytest

from tests.test_cor_ir_sl3a2aii_c3_regularisation_copro_n1 import _depense, _regularisation, _semer
from tests.test_cor_ir_sl3a2bii_a1_ligne14_points import (  # noqa: F401 (la fixture `_jour_fige` est autouse DANS ce module)
    INCONNUE, REGUL, _avant_plancher, _jour_fige, _lecteurs)

def _scenario_avant_plancher(app, db):
    _semer(app, db)
    _avant_plancher(app, db)

def _scenario_avant_plancher_sans_depense(app, db):
    _semer(app, db, copro_n1=False, autre_n1=False)
    _avant_plancher(app, db)

def _scenario_provisions_sans_regularisation(app, db):
    _semer(app, db)

def _scenario_sans_depense(app, db):
    _semer(app, db, copro_n1=False, autre_n1=False)

def _scenario_sans_provision(app, db):
    _semer(app, db, copro_n1=False)

def _scenario_regularisation_saisie(app, db):
    _semer(app, db)
    _regularisation(app, '0')

def _scenario_regularisation_non_nulle_saisie(app, db):
    _semer(app, db)
    _regularisation(app, '300,00')

def _scenario_provisions_et_depenses_de_n(app, db):
    _semer(app, db)
    _depense(app, 'Charges de copropriété', '700,00', '2025-02-10')

SCENARIOS = [
    (_scenario_avant_plancher, [INCONNUE]),
    (_scenario_avant_plancher_sans_depense, [INCONNUE]),
    (_scenario_provisions_sans_regularisation, [REGUL]),
    (_scenario_provisions_et_depenses_de_n, [REGUL]),
    (_scenario_sans_depense, []),
    (_scenario_sans_provision, []),
    (_scenario_regularisation_saisie, []),
    (_scenario_regularisation_non_nulle_saisie, []),
]

@pytest.mark.parametrize('scenario, attendu', SCENARIOS, ids=[s.__name__[len('_scenario_'):] for s, _ in SCENARIOS])
def test_d2_au_plus_un_des_deux_codes_par_lecteur(app_test, db_test, scenario, attendu):
    scenario(app_test, db_test)
    lus = _lecteurs(app_test)
    assert lus == {lecteur: attendu for lecteur in ('calcul', '2044', '2072', 'preparation', 'page')}
    for codes in lus.values():
        assert len(codes) <= 1
