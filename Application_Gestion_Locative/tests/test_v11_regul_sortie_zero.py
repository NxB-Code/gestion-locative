"""Documentation retirée de la version publique."""
from tests.test_v11_regul_guide import ANNEE, DURAND, _dossier_saisi, _locataire
from tests.test_v11_regul_tva_guide import _depense, _sortir

MESSAGES = ('Régularisation nécessaire', 'Créer la régularisation', 'Aucune régularisation de charges à effectuer',
            'ne sont pas encore connues')

def _sortie_avec_dossier_a_zero(app_test, db_test, **dossier):
    _locataire(db_test, DURAND, 12, 10000)
    _depense(db_test, DURAND)
    _dossier_saisi(db_test, DURAND, 120000, 0, **dossier)
    visible, _soupe = _sortir(app_test, DURAND)
    return visible

def test_z1_dossier_regularise_a_zero_aucun_message_de_charges(app_test, db_test):
    """Documentation retirée de la version publique."""
    visible = _sortie_avec_dossier_a_zero(app_test, db_test, statut='Régularisé', date_reg=f'{ANNEE}-09-01')
    for absent in MESSAGES:
        assert absent not in visible, absent

def test_z2_decompte_envoye_a_zero_aucun_message_de_charges(app_test, db_test):
    """Documentation retirée de la version publique."""
    visible = _sortie_avec_dossier_a_zero(app_test, db_test, date_envoi=f'{ANNEE}-09-01')
    for absent in MESSAGES:
        assert absent not in visible, absent

def test_z3_dossier_seulement_ouvert_a_zero_garde_le_message(app_test, db_test):
    """Documentation retirée de la version publique."""
    visible = _sortie_avec_dossier_a_zero(app_test, db_test)
    assert 'Régularisation nécessaire' in visible and 'Créer la régularisation' in visible
