"""Documentation retirée de la version publique."""
from datetime import date

from db import echeances
from db.gestion import TYPES_ENTRETIEN
from services.decence_energetique import CALENDRIER_DECENCE, classe_interdite, date_effet_interdiction

def test_le_controle_electrique_est_marque_obligatoire():
    ligne = [t for t in TYPES_ENTRETIEN if t['type'] == 'Contrôle électrique']
    assert [t['obligatoire'] for t in ligne] == [True]

def test_outre_mer_aucune_date_pour_la_classe_e():
    assert 'E' not in CALENDRIER_DECENCE['outre_mer']

def test_outre_mer_la_classe_e_n_est_jamais_interdite():
    assert classe_interdite('E', date(2099, 1, 1), 'article73') == (False, None)

def test_metropole_la_classe_e_reste_interdite_des_2034():
    assert date_effet_interdiction('E', 'continental') == date(2034, 1, 1)

def _ligne_2027(identifiant):
    return [c for c in echeances.charger_table(2027) if c['id'] == identifiant]

def test_e_037_tamarix_declaration_des_loyers_au_30_juin_2027():
    (c,) = _ligne_2027('E-037')
    assert (c['entite'], c['date_ref'], c['regle_date'], c['mois'], c['jour'], c['degre_date'], c['degre']) == (
        'TAMARIX', 'D-019', 'jour_fixe', '6', '30', 'certain', 'certain')

def test_e_038_pph_declaration_conditionnelle_au_30_juin_2027():
    (c,) = _ligne_2027('E-038')
    assert (c['entite'], c['date_ref'], c['regle_date'], c['mois'], c['jour'], c['degre_date'], c['degre']) == (
        'PPH', 'D-019', 'jour_fixe', '6', '30', 'certain', 'probable')

def test_les_lignes_de_l_art_1496_ter_ne_sont_pas_dans_les_tables_de_2025_et_2026():
    absents = [m for m in (2025, 2026) for c in echeances.charger_table(m) if c['id'] in ('E-037', 'E-038')]
    assert absents == []
