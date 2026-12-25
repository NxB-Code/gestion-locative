"""Documentation retirée de la version publique."""
import ast
from datetime import date
from pathlib import Path

import pytest

from db.faits_declares import natures_de, periode_annuelle, periode_pour_date
from db.garde_exercice_clos import (
    date_limite_depot, est_jour_ouvre, fin_reclamation, fin_reprise, jour_ouvre_apres, jour_ouvre_suivant, jours_feries,
    paques,
)
from tests.ec1a_outils import SOC, bien, flux, lecture, locataire, semis_simple, societe, sql

APP = Path(__file__).resolve().parent.parent

@pytest.mark.parametrize('annee, mois, jour', [
    (2024, 3, 31), (2025, 4, 20), (2026, 4, 5), (2027, 3, 28), (2028, 4, 16), (2029, 4, 1), (2030, 4, 21)])
def test_paques(annee, mois, jour):
    assert paques(annee) == date(annee, mois, jour)

def test_les_onze_jours_feries_legaux_de_2026():
    """Documentation retirée de la version publique."""
    attendus = {date(2026, 1, 1), date(2026, 4, 6), date(2026, 5, 1), date(2026, 5, 8), date(2026, 5, 14),
                date(2026, 5, 25), date(2026, 7, 14), date(2026, 8, 15), date(2026, 11, 1), date(2026, 11, 11),
                date(2026, 12, 25)}
    assert jours_feries(2026) == attendus

@pytest.mark.parametrize('jour, attendu', [
    (date(2026, 5, 4), True),
    (date(2026, 5, 1), False),
    (date(2026, 5, 2), False),
    (date(2026, 5, 3), False),
    (date(2026, 5, 8), False),
    (date(2026, 5, 14), False),
    (date(2026, 5, 25), False),
    (date(2026, 4, 3), True),
    (date(2029, 4, 2), False),
    (date(2029, 4, 3), True),
])
def test_jour_ouvre(jour, attendu):
    assert est_jour_ouvre(jour) is attendu

def test_jour_ouvre_apres_compte_strictement_apres_la_date():

    assert jour_ouvre_apres(date(2026, 4, 1), 1) == date(2026, 4, 2)
    assert jour_ouvre_apres(date(2026, 4, 1), 2) == date(2026, 4, 3)

    assert jour_ouvre_apres(date(2026, 5, 1), 2) == date(2026, 5, 5)

def test_jour_ouvre_suivant_glisse_un_jour_non_ouvre_et_garde_un_jour_ouvre():
    assert jour_ouvre_suivant(date(2027, 1, 31)) == date(2027, 2, 1)
    assert jour_ouvre_suivant(date(2026, 9, 30)) == date(2026, 9, 30)

@pytest.mark.parametrize('nature, debut, fin, attendu', [
    ('2072', '2025-01-01', '2025-12-31', '2026-05-05'),
    ('2044', '2025-01-01', '2025-12-31', '2026-04-03'),
    ('2072', '2026-01-01', '2026-12-31', '2027-05-04'),
    ('2044', '2028-01-01', '2028-12-31', '2029-04-04'),
    ('2042', '2025-01-01', '2025-12-31', '2026-04-03'),
    ('2042-C-PRO', '2025-01-01', '2025-12-31', '2026-04-03'),
    ('2031', '2025-01-01', '2025-12-31', '2026-05-05'),
    ('2031', '2025-07-01', '2026-06-30', '2027-05-04'),
    ('2065', '2025-01-01', '2025-12-31', '2026-05-05'),
    ('2065', '2025-07-01', '2026-06-30', '2026-09-30'),
    ('2065', '2025-01-01', '2025-09-30', '2025-12-30'),
    ('2065', '2026-01-01', '2026-10-31', '2027-02-01'),
])
def test_date_limite_de_depot(nature, debut, fin, attendu):
    assert date_limite_depot(nature, debut, fin) == attendu

@pytest.mark.parametrize('nature', ['CA3', 'CA12', 'inconnue'])
def test_une_nature_sans_date_en_ec1a_est_refusee_jamais_devinee(nature):
    with pytest.raises(ValueError):
        date_limite_depot(nature, '2025-01-01', '2025-12-31')

@pytest.mark.parametrize('nature, debut, fin, reprise, reclamation', [
    ('2072', '2022-01-01', '2022-12-31', '2025-12-31', '2025-12-31'),
    ('2044', '2025-01-01', '2025-12-31', '2028-12-31', '2028-12-31'),
    ('2042', '2025-01-01', '2025-12-31', '2028-12-31', '2028-12-31'),
    ('2031', '2025-07-01', '2026-06-30', '2029-12-31', '2029-12-31'),
    ('2065', '2025-07-01', '2026-06-30', '2029-12-31', None),
    ('2065', '2021-07-01', '2022-06-30', '2025-12-31', None),
])
def test_fin_de_reprise_et_de_reclamation(nature, debut, fin, reprise, reclamation):
    assert fin_reprise(nature, debut, fin) == reprise
    assert fin_reclamation(nature, debut, fin) == reclamation

@pytest.mark.parametrize('rel', ['db/garde_exercice_clos.py', 'db/faits_declares.py', 'db/declarations_deposees.py'])
def test_aucun_litteral_d_annee_dans_les_modules_du_lot(rel):
    """Documentation retirée de la version publique."""
    arbre = ast.parse((APP / rel).read_text(encoding='utf-8'))
    entiers = [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, int)
               and not isinstance(n.value, bool) and 1900 <= n.value <= 2200]
    assert entiers == [], entiers
    chaines = [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, str)
               and len(n.value) < 40 and any(a in n.value for a in ('2025', '2026', '2027', '2024'))]

    assert [c for c in chaines if c not in ('regime_fiscal_2026', '20261102_ec1a_declarations_deposees')] == [], chaines

def _natures(db, **societe_kw):
    societe(db, **societe_kw)
    conn = lecture(db)
    try:
        return sorted(n['nature'] for n in natures_de(conn, SOC, '2025-06-10', None))
    finally:
        conn.close()

@pytest.mark.parametrize('regime_2026, regime, forme, attendu', [
    ('2072-IR', '', 'SCI', ['2072']),
    ('2072-IR', '', 'Nom propre', ['2044', '2072']),
    ('2072-IR', '', 'Indivision', ['2044', '2072']),
    ('2072-IR', '', 'SCI', ['2072']),
    ('', 'IR', 'SCI', ['2072']),
    ('', 'IR', 'S.C.I.', ['2072']),
    ('', 'IR', 'Société civile immobilière', ['2072']),
    ('', 'IR', 'Nom propre', ['2044']),
    ('', 'IR', 'Personne physique', ['2044']),
    ('', 'IR', '', ['2044', '2072']),
    ('', 'IR', 'SARL', ['2044', '2072']),
    ('', 'IR', 'Indivision', ['2044']),
    ('', 'Micro-foncier', 'SCI', ['2042']),
    ('2065-IS', '', 'SCI', ['2065']),
    ('', 'IS', 'SARL', ['2065']),
    ('LMNP-BIC', '', 'Nom propre', ['2031']),
    ('', 'LMNP', 'Nom propre', ['2031']),
    ('', 'LMP', 'Nom propre', ['2031']),
    ('mixte-BIC-2044', '', 'Nom propre', ['2031', '2044']),
    ('', '', 'SCI', ['2031', '2044', '2065', '2072']),
    ('', 'Autre régime', 'SCI', ['2031', '2044', '2065', '2072']),
    ('  2072-ir ', '', 'SCI', ['2072']),
])
def test_natures_de_valeur_par_valeur(db_test, regime_2026, regime, forme, attendu):
    assert _natures(db_test, regime_2026=regime_2026, regime=regime, forme=forme) == attendu

@pytest.mark.parametrize('regime_2026, regime, forme, attendu', [

    ('2072-IR', 'IS', 'SCI', ['2065', '2072']),
    ('2065-IS', 'IR', 'SCI', ['2065', '2072']),
    ('2072-IR', 'IR', 'Nom propre', ['2044', '2072']),
    ('LMNP-BIC', 'IR', 'SCI', ['2031', '2072']),
    ('2072-IR', 'Micro-foncier', 'SCI', ['2042', '2072']),
    ('2072-IR', 'Autre régime', 'SCI', ['2031', '2044', '2065', '2072']),

    ('2072-IR', 'IR', 'SCI', ['2072']),
    ('IR', 'IR', 'SCI', ['2072']),
    ('2065-IS', 'IS', 'SCI', ['2065']),
    ('LMNP-BIC', 'LMNP', 'Nom propre', ['2031']),
    ('2072-IR', '', 'SCI', ['2072']),
    ('', 'IS', 'SCI', ['2065']),
])
def test_deux_colonnes_de_regime_renseignees_donnent_l_union_des_natures_s9(db_test, regime_2026, regime, forme, attendu):
    assert _natures(db_test, regime_2026=regime_2026, regime=regime, forme=forme) == attendu

@pytest.mark.parametrize('regime_location, attendu', [('Meuble', ['2031']), ('Meublé', ['2031']), ('Vide', ['2044'])])
def test_mixte_choisit_la_declaration_selon_le_bien(db_test, regime_location, attendu):
    societe(db_test, regime_2026='mixte-BIC-2044', forme='Nom propre')
    bien(db_test, 'B-MIXTE', regime_location=regime_location)
    conn = lecture(db_test)
    try:
        natures = natures_de(conn, SOC, '2025-06-10', {'id_bien_flux': 'B-MIXTE'})
    finally:
        conn.close()
    assert [n['nature'] for n in natures] == attendu

def test_aucune_nature_de_tva(db_test):
    toutes = set()
    for regime in ('2072-IR', '2065-IS', 'LMNP-BIC', 'mixte-BIC-2044', '', 'Micro-foncier'):
        sql(db_test, "DELETE FROM societes WHERE id_societe = ?", (SOC,))
        toutes |= set(_natures(db_test, regime_2026=regime))
    assert not toutes & {'CA3', 'CA12'}

def test_la_periode_d_une_declaration_ir_est_l_annee_civile_et_celle_de_l_is_l_exercice(db_test):
    societe(db_test, regime_2026='2065-IS', cloture='30/06')
    conn = lecture(db_test)
    try:
        assert periode_annuelle(conn, SOC, '2072', 2025) == ('2025-01-01', '2025-12-31')
        assert periode_annuelle(conn, SOC, '2065', 2025) == ('2024-07-01', '2025-06-30')
        assert periode_pour_date(conn, SOC, '2065', '2025-06-01') == ('2024-07-01', '2025-06-30')
        assert periode_pour_date(conn, SOC, '2065', '2025-07-01') == ('2025-07-01', '2026-06-30')
        assert periode_pour_date(conn, SOC, '2065', '2025-07') == ('2025-07-01', '2026-06-30')
        assert periode_pour_date(conn, SOC, '2072', '2025-07-01') == ('2025-01-01', '2025-12-31')
    finally:
        conn.close()
