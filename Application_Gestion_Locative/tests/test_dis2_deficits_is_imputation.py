"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.core import get_db_context
from db.fiscal import calculer_amortissements, get_synthese_fiscale_v2
from db.fiscal.amortissements import resultats_par_exercice
from db.fiscal.deficits_is import calculer_stock_deficits_is, imputer, limite_imputation
from db.fiscal.export_fiscal import generer_export_fiscal
from tests.test_bic_a_recettes_dues import _donnees_anciennes, _flux, _sql
from tests.aides_neutres_bic_c import SOC, BM1, _amortissement, _codes, _depense, _un_bien, _v2

POINT = 'deficits_is_a_confirmer'

def _saisie(db, montant, ref, id_soc=SOC):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT OR REPLACE INTO deficits_is_initial (id_societe, exercice_reference, montant_centimes, note, "
             "date_saisie) VALUES (?, ?, ?, 'test', '2026-10-27')", (id_soc, ref, montant))

def _lf(annee, id_soc=SOC):
    return _v2(annee, id_soc)['lignes_formulaire']

def _s1(db):
    """Documentation retirée de la version publique."""
    _un_bien(db, regime='IS')
    _donnees_anciennes(db)
    _flux(db, 'LA', '2025-03', loyer=1000000, charges=0)
    _depense(db, 'D1', '2025-06-30', 6000000)
    _flux(db, 'LA', '2025-09', loyer=6000000, charges=0)
    _flux(db, 'LA', '2026-05', loyer=4000000, charges=0)

def _tables(db):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    try:
        noms = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {n: conn.execute(f'SELECT * FROM "{n}"').fetchall() for n in noms}
    finally:
        conn.close()

@pytest.mark.parametrize('resultat, limite', [
    (0, 0), (-5, 0),
    (99999999, 100000000),
    (100000000, 100000000),
    (100000001, 100000000),
    (100000002, 100000001),
    (100000003, 100000001),
    (200000000, 150000000),
])
def test_limite_d_imputation_de_part_et_d_autre_du_seuil(resultat, limite):
    """Documentation retirée de la version publique."""
    assert limite_imputation(resultat) == limite

def test_imputer_borne_par_le_stock_le_benefice_et_la_limite():
    """Documentation retirée de la version publique."""
    assert imputer(50, 80) == (50, 0)
    assert imputer(300, 80) == (80, 220)
    assert imputer(400000000, 200000000) == (150000000, 250000000)
    assert imputer(1000000, -500000) == (0, 1500000)
    assert imputer(7, 0) == (0, 7)

def test_s1_le_deficit_de_l_audit_est_impute_avant_l_impot(db_test):
    """Documentation retirée de la version publique."""
    _s1(db_test)
    lf = _lf(2026)
    assert lf['resultat_is_avant_imputation'] == 10000000
    assert (lf['deficits_anterieurs_disponibles'], lf['deficits_anterieurs_imputes']) == (5000000, 5000000)
    assert lf['resultat_fiscal_is'] == 5000000 and lf['deficits_restant_a_reporter'] == 0
    assert (lf['is_tranche_reduite'], lf['is_tranche_normale'], lf['is_total']) == (637500, 187500, 825000)
    assert _v2(2026)['totaux']['impot_estime'] == 825000
    assert _v2(2026)['totaux']['revenu_imposable'] == 5000000
    lf25 = _lf(2025)
    assert lf25['resultat_is_avant_imputation'] == -5000000 and lf25['resultat_fiscal_is'] == -5000000
    assert (lf25['deficits_anterieurs_imputes'], lf25['deficits_restant_a_reporter'], lf25['is_total']) == (0, 5000000, 0)
    assert POINT in _codes(_v2(2026))
    point = [p for p in _v2(2026)['alertes_provisoires'] if p['code'] == POINT][0]
    assert point['message'] == ("Déficits antérieurs à confirmer (2058-B) : saisissez-les sur la fiche de la société "
                                "(0,00 € si aucun).")
    assert (point['lien'], point['libelle_lien']) == (f'/societes/{SOC}/modifier', 'Saisir les déficits')
    assert point['message'] in _v2(2026)['alertes']

def test_s1_bis_le_re_deroule_suit_l_exercice_de_la_societe_et_non_l_annee_civile(db_test):
    """Documentation retirée de la version publique."""
    _s1(db_test)
    _sql(db_test, "UPDATE depenses SET date_depense = '2025-07-01' WHERE id_depense = 'D1'")
    assert _lf(2025)['resultat_is_avant_imputation'] == 1000000 and _lf(2025)['is_total'] == 150000
    lf = _lf(2026)
    assert lf['resultat_is_avant_imputation'] == 4000000
    assert (lf['deficits_anterieurs_disponibles'], lf['is_total'], lf['deficits_restant_a_reporter']) == (0, 600000, 0)
    assert _v2(2026)['libelle_exercice'] == 'Exercice du 01/07/2025 au 30/06/2026'

def test_s2_la_limite_se_calcule_sur_l_excedent_et_non_sur_le_benefice_entier(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _flux(db_test, 'LA', '2025-09', loyer=200000000, charges=0)
    _saisie(db_test, 500000000, 2025)
    lf = _lf(2026)
    assert lf['deficits_anterieurs_disponibles'] == 500000000
    assert lf['deficits_anterieurs_imputes'] == 150000000
    assert (lf['resultat_fiscal_is'], lf['is_total'], lf['deficits_restant_a_reporter']) == (50000000, 12075000, 350000000)
    assert POINT not in _codes(_v2(2026))

def test_s3_a_le_stock_d_un_centime_de_plus_que_le_benefice_laisse_un_centime(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _flux(db_test, 'LA', '2025-09', loyer=100000000, charges=0)
    _saisie(db_test, 100000001, 2025)
    lf = _lf(2026)
    assert (lf['deficits_anterieurs_imputes'], lf['resultat_fiscal_is'], lf['is_total'],
            lf['deficits_restant_a_reporter']) == (100000000, 0, 0, 1)

def test_s3_b_la_limite_est_arrondie_au_centime_inferieur(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _flux(db_test, 'LA', '2025-09', loyer=100000003, charges=0)
    _saisie(db_test, 200000000, 2025)
    lf = _lf(2026)
    assert lf['resultat_fiscal_is'] == 2
    assert (lf['deficits_anterieurs_imputes'], lf['is_total'], lf['deficits_restant_a_reporter']) == (
        100000001, 0, 99999999)

def test_s4_un_exercice_deficitaire_n_impute_rien_et_s_ajoute_au_stock(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _depense(db_test, 'D4', '2025-09-01', 500000)
    _saisie(db_test, 1000000, 2025)
    lf = _lf(2026)
    assert lf['resultat_is_avant_imputation'] == -500000 and lf['is_total'] == 0
    assert (lf['deficits_anterieurs_disponibles'], lf['deficits_anterieurs_imputes']) == (1000000, 0)
    assert lf['deficits_restant_a_reporter'] == 1500000
    assert lf['resultat_fiscal_is'] == -500000

def test_s5_le_stock_se_consomme_d_un_exercice_a_l_autre(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _flux(db_test, 'LA', '2024-09', loyer=2000000, charges=0)
    _flux(db_test, 'LA', '2025-09', loyer=10000000, charges=0)
    _saisie(db_test, 3000000, 2024)
    lf25, lf26 = _lf(2025), _lf(2026)
    assert (lf25['deficits_anterieurs_imputes'], lf25['is_total'], lf25['deficits_restant_a_reporter']) == (
        2000000, 0, 1000000)
    assert lf25['resultat_fiscal_is'] == 0
    assert (lf26['deficits_anterieurs_disponibles'], lf26['deficits_anterieurs_imputes']) == (1000000, 1000000)
    assert (lf26['resultat_fiscal_is'], lf26['is_total']) == (9000000, 1825000)
    with get_db_context() as conn:
        detail = calculer_stock_deficits_is(conn, SOC, 2026)['detail']
    assert [d['exercice'] for d in detail] == [2025, 2026]

def test_s6_une_saisie_posterieure_a_l_exercice_affiche_est_ignoree(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _flux(db_test, 'LA', '2025-09', loyer=1000000, charges=0)
    _saisie(db_test, 0, 2026)
    s26 = _v2(2026)
    assert POINT in _codes(s26)
    assert [a for a in s26['alertes'] if 'Saisie des déficits postérieure à cet exercice : ignorée ici.' in a]
    assert s26['lignes_formulaire']['resultat_is_avant_imputation'] == 1000000
    s27 = _v2(2027)
    assert POINT not in _codes(s27)
    assert not [a for a in s27['alertes'] if 'postérieure' in a]

def test_s7_une_dotation_cree_un_deficit_a_l_is_sans_plafond_39_c(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, cloture='31/12', regime='IS')
    _amortissement(db_test, 'AM1', 12000000, 4, '2025-01-01')
    _flux(db_test, 'LA', '2025-06', loyer=1000000, charges=0)
    _flux(db_test, 'LA', '2026-06', loyer=8000000, charges=0)
    _saisie(db_test, 0, 2024)
    assert [calculer_amortissements(BM1, a)['total_dotation'] for a in (2025, 2026)] == [3000000, 3000000]
    lf25, lf26 = _lf(2025), _lf(2026)
    assert lf25['resultat_is_avant_imputation'] == -2000000
    assert (lf25['deficits_restant_a_reporter'], lf25['is_total']) == (2000000, 0)
    assert lf26['resultat_is_avant_imputation'] == 5000000
    assert (lf26['deficits_anterieurs_disponibles'], lf26['deficits_anterieurs_imputes']) == (2000000, 2000000)
    assert (lf26['resultat_fiscal_is'], lf26['is_total']) == (3000000, 450000)

def test_s8_la_dotation_d_un_exercice_non_civil_suit_les_bornes_de_l_exercice(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _amortissement(db_test, 'AM1', 12000000, 4, '2025-01-01')
    _flux(db_test, 'LA', '2025-03', loyer=1000000, charges=0)
    _flux(db_test, 'LA', '2025-09', loyer=5000000, charges=0)
    _saisie(db_test, 0, 2024)
    assert calculer_amortissements(BM1, 2025, bornes=('2024-07-01', '2025-06-30'))['total_dotation'] == 1500000
    lf25, lf26 = _lf(2025), _lf(2026)
    assert (lf25['amortissements_is'], lf25['resultat_is_avant_imputation'], lf25['deficits_restant_a_reporter']) == (
        1500000, -500000, 500000)
    assert (lf26['amortissements_is'], lf26['resultat_is_avant_imputation']) == (3000000, 2000000)
    assert (lf26['deficits_anterieurs_imputes'], lf26['resultat_fiscal_is'], lf26['is_total']) == (500000, 1500000, 225000)

def test_v8_la_boucle_commune_est_celle_de_la_vue(db_test):
    """Documentation retirée de la version publique."""
    _s1(db_test)
    vus = []
    for e in (2025, 2026):
        lf = _lf(e)
        with get_db_context() as conn:
            r = resultats_par_exercice(conn, SOC, e, e)
        assert [(x['exercice'], x['resultat_avant_amort'], x['dotation']) for x in r] == [
            (e, lf['resultat_avant_amort_is'], lf['amortissements_is'])]
        vus.append(lf['resultat_avant_amort_is'])
    assert vus == [-5000000, 10000000]

def test_v8_parite_avec_dotation_s7(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, cloture='31/12', regime='IS')
    _amortissement(db_test, 'AM1', 12000000, 4, '2025-01-01')
    _flux(db_test, 'LA', '2025-06', loyer=1000000, charges=0)
    _flux(db_test, 'LA', '2026-06', loyer=8000000, charges=0)
    for e, avant, dotation in ((2025, 1000000, 3000000), (2026, 8000000, 3000000)):
        lf = _lf(e)
        with get_db_context() as conn:
            r = resultats_par_exercice(conn, SOC, e, e)[0]
        assert (r['resultat_avant_amort'], r['dotation']) == (lf['resultat_avant_amort_is'], lf['amortissements_is'])
        assert (r['resultat_avant_amort'], r['dotation']) == (avant, dotation)

def test_v9_le_point_ne_depend_pas_de_la_decouverte_d_un_deficit(db_test):
    """Documentation retirée de la version publique."""
    _s1(db_test)
    assert POINT in _codes(_v2(2026)) and _lf(2026)['is_total'] == 825000
    _saisie(db_test, 0, 2024)
    assert POINT not in _codes(_v2(2026))
    assert _lf(2026)['is_total'] == 825000

def test_v10_afficher_et_exporter_n_ecrit_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _flux(db_test, 'LA', '2024-09', loyer=2000000, charges=0)
    _flux(db_test, 'LA', '2025-09', loyer=10000000, charges=0)
    _saisie(db_test, 3000000, 2024)
    avant = _tables(db_test)
    page = app_test.get(f'/fiscal?societe={SOC}&annee=2026')
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    export = generer_export_fiscal(2026, SOC)
    assert _tables(db_test) == avant
    assert '18 250,00' in html or '18 250,00' in html or '18\xa0250,00' in html
    assert export['cases']['is_total']['valeur'] == 1825000

def test_v13_la_consolidee_et_l_export_lisent_la_base_apres_imputation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _s1(db_test)
    societes = get_synthese_fiscale_v2(2026)['societes']
    assert [s['totaux']['revenu_imposable'] for s in societes if s['id_societe'] == SOC] == [5000000]
    page = app_test.get('/fiscal/consolidee?annee=2026').get_data(as_text=True)
    assert any(f in page for f in ('50 000,00', '50 000,00', '50\xa0000,00'))
    cases = generer_export_fiscal(2026, SOC)['cases']
    assert cases['deficits_anterieurs_imputes'] == {
        'label': 'Déficits antérieurs imputés', 'valeur': 5000000, 'commentaire': ''}
    assert cases['is_total']['label'] == 'Is total' and cases['is_total']['valeur'] == 825000
    assert cases['deficits_anterieurs_disponibles']['label'] == 'Déficits antérieurs disponibles'
    assert cases['deficits_restant_a_reporter']['label'] == 'Déficits restant à reporter'
    assert cases['resultat_is_avant_imputation']['valeur'] == 10000000

def test_v14_report_en_arriere_signale_jamais_applique(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _flux(db_test, 'LA', '2024-09', loyer=1000000, charges=0)
    _depense(db_test, 'D14', '2025-09-01', 3000000)
    _saisie(db_test, 0, 2024)
    s = _v2(2026)
    assert [a for a in s['alertes'] if 'Report en arrière possible sur option (art. 220 quinquies CGI)' in a]
    assert (s['lignes_formulaire']['is_total'], s['lignes_formulaire']['deficits_restant_a_reporter']) == (0, 3000000)
    assert POINT not in _codes(s)

    _sql(db_test, "DELETE FROM flux_financiers")
    _sql(db_test, "DELETE FROM deficits_is_initial")
    _saisie(db_test, 1000000, 2025)
    assert not [a for a in _v2(2026)['alertes'] if 'Report en arrière' in a]

def test_v14_bis_pas_d_information_si_le_benefice_precedent_a_ete_absorbe_par_les_deficits(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='IS')
    _flux(db_test, 'LA', '2024-09', loyer=1000000, charges=0)
    _depense(db_test, 'D14', '2025-09-01', 3000000)
    _saisie(db_test, 5000000, 2024)
    s = _v2(2026)
    assert _lf(2025)['resultat_is_avant_imputation'] == 1000000 and _lf(2025)['resultat_fiscal_is'] == 0
    assert not [a for a in s['alertes'] if 'Report en arrière' in a]
    _saisie(db_test, 0, 2024)
    assert [a for a in _v2(2026)['alertes'] if 'Report en arrière' in a]

def test_v14_ter_l_information_se_juge_apres_amortissement(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, cloture='31/12', regime='IS')
    _donnees_anciennes(db_test)
    _amortissement(db_test, 'AM1', 12000000, 4, '2026-01-01')
    _flux(db_test, 'LA', '2025-06', loyer=5000000, charges=0)
    _flux(db_test, 'LA', '2026-06', loyer=1000000, charges=0)
    _saisie(db_test, 0, 2024)
    lf = _lf(2026)
    assert (lf['resultat_avant_amort_is'], lf['amortissements_is'], lf['resultat_is_avant_imputation']) == (
        1000000, 3000000, -2000000)
    assert _lf(2025)['resultat_fiscal_is'] == 5000000
    assert [a for a in _v2(2026)['alertes'] if 'Report en arrière possible sur option (art. 220 quinquies CGI)' in a]

def test_regimes_hors_is_ne_changent_pas(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime='LMNP')
    _flux(db_test, 'LA', '2025-09', loyer=6000000, charges=0)
    s = _v2(2026)
    assert not [k for k in s['lignes_formulaire'] if k.startswith('deficits_')]
    assert POINT not in _codes(s)
    assert 'recettes_bic' in s['lignes_formulaire']

def test_v7_l_ecran_porte_le_badge_et_la_seule_action(app_test, db_test):
    """Documentation retirée de la version publique."""
    _s1(db_test)
    html = app_test.get(f'/fiscal?societe={SOC}&annee=2026').get_data(as_text=True)
    assert 'data-testid="fiscal-is-provisoire"' in html
    assert f'href="/societes/{SOC}/modifier" class="btn btn-sm btn-outline-primary ms-2 no-print" data-testid="fiscal-is-saisir-deficits"' in html
    for libelle in ('Déficits antérieurs disponibles', 'Déficits imputés', 'Résultat fiscal après imputation'):
        assert libelle in html
    _saisie(db_test, 0, 2024)
    html = app_test.get(f'/fiscal?societe={SOC}&annee=2026').get_data(as_text=True)
    assert 'data-testid="fiscal-is-provisoire"' not in html and 'fiscal-is-saisir-deficits' not in html
    assert 'Résultat fiscal après imputation' in html

def test_v11_le_plafond_39_c_reste_dans_le_39_c_et_la_boucle_commune_n_en_a_pas(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import calculer_stock_39c
    _un_bien(db_test, cloture='31/12', regime='LMNP')
    _amortissement(db_test, 'AM1', 12000000, 4, '2025-01-01')
    _flux(db_test, 'LA', '2025-06', loyer=1000000, charges=0)
    with get_db_context() as conn:
        commune = resultats_par_exercice(conn, SOC, 2025, 2025)
    assert commune == [{'exercice': 2025, 'resultat_avant_amort': 1000000, 'dotation': 3000000}]
    detail = calculer_stock_39c(SOC, 2026)['detail_annees']
    assert detail == [{'annee': 2025, 'plafond': 1000000, 'dotation': 3000000, 'deduit': 1000000,
                       'stock_apres': 2000000}]
