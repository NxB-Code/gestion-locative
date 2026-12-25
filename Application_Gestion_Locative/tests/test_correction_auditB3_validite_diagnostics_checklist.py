"""Documentation retirée de la version publique."""
from datetime import date

from dateutil.relativedelta import relativedelta

from services.checklist_documents import _duree_validite_pour_type, _evaluer_statut

AUJOURD_HUI = date(2026, 6, 11)

DUREES = {
    'diagnostic_dpe': 120,
    'diagnostic_erp': 6,
    'diagnostic_electricite': 72,
    'diagnostic_amiante': None,
}

def _doc(type_document, emission=None, expiration=''):
    return {
        'id_document': 'doc_test',
        'type_document': type_document,
        'date_emission': emission or '',
        'date_expiration': expiration,
        'nom_fichier': 'doc_test.pdf',
    }

def test_dpe_emis_il_y_a_11_ans_est_deduit_expire():
    emission = (AUJOURD_HUI - relativedelta(years=11)).isoformat()
    statut = _evaluer_statut([_doc('diagnostic_dpe', emission)],
                             aujourd_hui=AUJOURD_HUI, durees_validite=DUREES)
    assert statut['code_statut'] == 'expire'
    assert '2023-01-01' in statut['raison_statut']

def test_dpe_emis_il_y_a_1_an_est_deduit_valide():
    emission = (AUJOURD_HUI - relativedelta(years=1)).isoformat()
    statut = _evaluer_statut([_doc('diagnostic_dpe', emission)],
                             aujourd_hui=AUJOURD_HUI, durees_validite=DUREES)
    assert statut['code_statut'] == 'present_valide'
    assert statut['jours_restants'] > 90

def test_erp_emis_il_y_a_5_mois_est_deduit_bientot_expire():
    emission = (AUJOURD_HUI - relativedelta(months=5)).isoformat()
    statut = _evaluer_statut([_doc('diagnostic_erp', emission)],
                             aujourd_hui=AUJOURD_HUI, durees_validite=DUREES)
    assert statut['code_statut'] == 'bientot_expire'
    assert 0 < statut['jours_restants'] <= 90

def test_amiante_sans_duree_legale_reste_a_verifier():
    emission = (AUJOURD_HUI - relativedelta(years=3)).isoformat()
    statut = _evaluer_statut([_doc('diagnostic_amiante', emission)],
                             aujourd_hui=AUJOURD_HUI, durees_validite=DUREES)
    assert statut['code_statut'] == 'a_verifier'

def test_date_expiration_explicite_ne_prolonge_pas_dpe_ancien():
    """Documentation retirée de la version publique."""
    emission = (AUJOURD_HUI - relativedelta(years=11)).isoformat()
    expiration = (AUJOURD_HUI + relativedelta(years=1)).isoformat()
    statut = _evaluer_statut([_doc('diagnostic_dpe', emission, expiration)],
                             aujourd_hui=AUJOURD_HUI, durees_validite=DUREES)
    assert statut['code_statut'] == 'expire'
    assert '2023-01-01' in statut['raison_statut']

def test_libelle_legacy_francais_resolu_vers_type_technique():
    """Documentation retirée de la version publique."""
    assert _duree_validite_pour_type(
        'DPE (Diagnostic de Performance Énergétique)', DUREES) == 120

    emission = (AUJOURD_HUI - relativedelta(years=11)).isoformat()
    statut = _evaluer_statut(
        [_doc('DPE (Diagnostic de Performance Énergétique)', emission)],
        aujourd_hui=AUJOURD_HUI, durees_validite=DUREES)
    assert statut['code_statut'] == 'expire'

def test_fallback_referentiel_depuis_la_base(db_test):
    """Documentation retirée de la version publique."""
    emission = (AUJOURD_HUI - relativedelta(years=11)).isoformat()
    statut = _evaluer_statut([_doc('diagnostic_dpe', emission)],
                             aujourd_hui=AUJOURD_HUI)
    assert statut['code_statut'] == 'expire'
