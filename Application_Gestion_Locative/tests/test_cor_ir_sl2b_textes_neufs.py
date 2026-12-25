"""Documentation retirée de la version publique."""
import pytest

from tests.ec1a_outils import sql as sql_db

from db.fiscal import generer_export_fiscal, get_synthese_2044  # noqa: E402
from db.fiscal.export_fiscal import TEXTE_2072_PROVISOIRE_EXPORT  # noqa: E402
from tests.test_ft3b_meuble_hors_2044 import ANNEE as ANNEE_FT3  # noqa: E402
from tests.test_ft3b_meuble_hors_2044 import _bien, _depense, _loyers, _societe  # noqa: E402

def _semer_c8(db):
    """Documentation retirée de la version publique."""
    _societe(db, 'C8', 'SCI')
    sql_db(db, "UPDATE societes SET nb_parts_total = 2 WHERE id_societe = 'C8'")
    for i, nom in enumerate(('Alpha Un', 'Bravo Deux'), 1):
        sql_db(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, nb_parts, statut, date_entree) "
                   "VALUES (?, 'C8', ?, 50.0, 1, 'Actif', '2010-01-01')", (f'C8-{i}', nom))
    _bien(db, 'C8-B1', 'C8', 'Vide')
    _loyers(db, 'C8-B1', range(1, 13), 50000)
    _depense(db, 'D-TF', 'Taxe foncière', 90000, 'C8', 'C8-B1', part_teom=None)
    for i in (1, 2):
        _depense(db, f'D-INT{i}', "Intérêts d'emprunt", 20000, 'C8', 'C8-B1')

@pytest.mark.parametrize('reglage', ['', '2072-IR'])
def test_c8_l_export_relaie_points_provisoires_et_alertes_emprunt(db_test, reglage):
    _semer_c8(db_test)
    sql_db(db_test, "UPDATE societes SET regime_fiscal_2026 = ? WHERE id_societe = 'C8'", (reglage,))
    s = get_synthese_2044('C8', ANNEE_FT3)
    points = [p for p in s['alertes_provisoires'] if not p.get('information')]
    assert points and s['alertes_emprunt']
    alertes = generer_export_fiscal(ANNEE_FT3, 'C8')['alertes']
    assert TEXTE_2072_PROVISOIRE_EXPORT in alertes
    debut = alertes.index(TEXTE_2072_PROVISOIRE_EXPORT)
    for message in [p['message'] for p in points] + [a['message'] for a in s['alertes_emprunt']]:
        assert message in alertes[debut + 1:], message
    assert alertes[debut + 1:].count(points[0]['message']) == 1

def test_c8_sans_point_provisoire_pas_de_ligne_2072_provisoire(db_test):
    _societe(db_test, 'C8N', 'SCI')
    sql_db(db_test, "UPDATE societes SET nb_parts_total = 1 WHERE id_societe = 'C8N'")
    sql_db(db_test, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, nb_parts, statut, date_entree) "
                    "VALUES ('C8N-1', 'C8N', 'Alpha Un', 100.0, 1, 'Actif', '2010-01-01')")
    _bien(db_test, 'C8N-B1', 'C8N', 'Vide')
    _loyers(db_test, 'C8N-B1', range(1, 13), 50000)
    s = get_synthese_2044('C8N', ANNEE_FT3)
    a_relayer = [p for p in s['alertes_provisoires'] if not p.get('information')] + list(s['alertes_emprunt'])

    assert (TEXTE_2072_PROVISOIRE_EXPORT in generer_export_fiscal(ANNEE_FT3, 'C8N')['alertes']) == bool(a_relayer)

from db.fiscal.refs_2072 import get_synthese_2072  # noqa: E402

def _sci_parts(db, ident, parts, total=100, entree='2010-01-01'):
    _societe(db, ident, 'SCI')
    sql_db(db, "UPDATE societes SET nb_parts_total = ? WHERE id_societe = ?", (total, ident))
    for i, nb in enumerate(parts, 1):
        sql_db(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, nb_parts, statut, date_entree, "
                   "numero_fiscal) VALUES (?, ?, ?, ?, ?, 'Actif', ?, ?)",
               (f'{ident}-{i}', ident, f'Associé {i} {ident}', float(nb), nb, entree, f'333333333333{i}'))
    _bien(db, f'{ident}-B1', ident, 'Vide')
    _loyers(db, f'{ident}-B1', range(1, 13), 50000)

def _cases_2042(export):
    return [k for k in export['cases'] if k.startswith('4B')]

@pytest.mark.parametrize('ident, parts, entree, attendu', [
    ('P120', (60, 60), '2010-01-01', "2072 PROVISOIRE : parts des associés à corriger (total 120,00 %)"),
    ('P80', (40, 40), '2010-01-01', "2072 PROVISOIRE : parts des associés à corriger (total 80,00 %)"),

    ('PAUC', (60, 40), f'{ANNEE_FT3 + 1}-01-01', "2072 PROVISOIRE : parts des associés non renseignées"),
    ('PZERO', (0, 0), '2010-01-01', "2072 PROVISOIRE : parts des associés non renseignées"),
])
def test_c2_elargi_parts_incoherentes_provisoire_et_export_sans_case_2042(db_test, ident, parts, entree, attendu):
    _sci_parts(db_test, ident, parts, entree=entree)
    points = [p for p in get_synthese_2072(ident, ANNEE_FT3)['alertes_provisoires'] if p['code'] == 'parts_associes_incoherentes']
    assert points and not any(p.get('information') for p in points)
    export = generer_export_fiscal(ANNEE_FT3, ident)
    assert _cases_2042(export) == []
    assert export['alertes'][0] == attendu
    assert not any('total 0,00' in a for a in export['alertes'])
    assert not any('PERSONNELLES' in a for a in export['alertes'])

def _sci_parts_sur(db, ident, parts, total):
    """Documentation retirée de la version publique."""
    _societe(db, ident, 'SCI')
    sql_db(db, "UPDATE societes SET nb_parts_total = ? WHERE id_societe = ?", (total, ident))
    for i, nb in enumerate(parts, 1):
        sql_db(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, nb_parts, statut, date_entree, "
                   "numero_fiscal) VALUES (?, ?, ?, ?, ?, 'Actif', '2010-01-01', ?)",
               (f'{ident}-{i}', ident, f'Associé {i} {ident}', round(nb * 100 / total, 4), nb, f'333333333333{i}'))
    _bien(db, f'{ident}-B1', ident, 'Vide')
    _loyers(db, f'{ident}-B1', range(1, 13), 50000)

def _verifier_pas_a_corriger(db, ident, nb_cases):
    assert not [p for p in get_synthese_2072(ident, ANNEE_FT3)['alertes_provisoires'] if p['code'] == 'parts_associes_incoherentes']
    export = generer_export_fiscal(ANNEE_FT3, ident)
    assert not any('parts des associés' in a for a in export['alertes'])
    assert len(_cases_2042(export)) == nb_cases

def test_trois_associes_a_parts_egales_ne_sont_pas_a_corriger(db_test):
    _sci_parts_sur(db_test, 'P333', (1, 1, 1), 3)
    _verifier_pas_a_corriger(db_test, 'P333', 3)

def test_repartition_37_29_21_13_n_est_pas_a_corriger(db_test):
    _sci_parts_sur(db_test, 'P3729', (37, 29, 21, 13), 100)
    _verifier_pas_a_corriger(db_test, 'P3729', 4)

def test_c2_elargi_temoin_parts_a_100_pour_cent_inchange(db_test):
    _sci_parts(db_test, 'P100', (60, 40))
    assert not [p for p in get_synthese_2072('P100', ANNEE_FT3)['alertes_provisoires'] if p['code'] == 'parts_associes_incoherentes']
    export = generer_export_fiscal(ANNEE_FT3, 'P100')
    assert len(_cases_2042(export)) == 2 and not any('parts des associés à corriger' in a for a in export['alertes'])
