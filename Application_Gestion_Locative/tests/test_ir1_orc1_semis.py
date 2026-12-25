"""Documentation retirée de la version publique."""
from datetime import date

from db import echeances
from db.fiscal.refs_2072 import calculer_proposition_reintegration_copro
from tests.ir1_transition_outils import dossier_vide
from tests.test_oracles_officiels_foncier import SOC
from tests.test_orc1_ligne230 import ANNEE_DECL, FONDS, LIGNES_BASE_2B, _regul, _societe_p229

def test_semis_or_c1_avant_et_apres_l_echeance_de_n_moins_1(db_test, tmp_path, monkeypatch):
    monkeypatch.setattr(echeances, 'REPERTOIRE_TABLES', dossier_vide(tmp_path))
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-S2', LIGNES_BASE_2B + [FONDS])
    avant = calculer_proposition_reintegration_copro(SOC, ANNEE_DECL, aujourdhui=date(ANNEE_DECL, 3, 1))
    assert avant['fonds_travaux_n1']['etat'] == 'compris' and avant['proposition_tranchee'] is True
    assert (avant['p229'], avant['rnr'], avant['proposition']) == (120000, 80000, 40000)
    assert (avant['composante_non_deductibles'], avant['composante_dont_fonds_travaux'], avant['composante_recuperables'],
            avant['composante_solde']) == (15000, 15000, 18000, 7000)
    apres = calculer_proposition_reintegration_copro(SOC, ANNEE_DECL, aujourdhui=date(ANNEE_DECL, 6, 1))
    assert apres['fonds_travaux_n1']['etat'] == 'a_confirmer' and apres['proposition_tranchee'] is False
    assert apres['variantes'] == {'si_compris': 40000, 'si_exclu': None}
    assert (apres['p229'], apres['rnr'], apres['proposition']) == (120000, 80000, 40000)
    assert (apres['composante_non_deductibles'], apres['composante_dont_fonds_travaux'], apres['composante_recuperables'],
            apres['composante_solde']) == (0, 0, 18000, 22000)
    assert (apres['composition_affichable'], apres['composition_motif']) == (False, 'fonds_travaux_a_renseigner')
    assert apres['fonds_travaux_n1']['point'] is not None
