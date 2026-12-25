"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from db import revision_irl
from db.fiscal.d2072_balance import valeurs_flux
from db.fiscal.moteur_ir import calculer_ir
from db.fiscal.refs_2072 import get_synthese_2072
from db.fiscal.synthese_2044 import get_synthese_2044
from services.export_depenses_comptable import lire_lignes_fiscales
from services.preparation_fiscale_gestes import geste_donnee_base, phrase_donnee_base
from services.preparation_fiscale_gestes import montant_fr as montant_fr_gestes
from tests.ir1_outils import BIEN_A, BIEN_B, SOC, annee_n, annee_n1, depense, semer_s_ir1, sql

@pytest.fixture(autouse=True)
def _horloge_figee_avant_l_echeance(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(revision_irl, 'aujourdhui', lambda: date(annee_n(), 3, 1))

def _k2(db, annee):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return lire_lignes_fiscales(conn, SOC, annee)
    finally:
        conn.close()

def test_la_229_est_la_meme_dans_toutes_les_vues_annee_n(db_test):
    semer_s_ir1(db_test)
    n = annee_n()
    c = calculer_ir(SOC, n)
    assert c['lignes']['229'] == 98555
    assert sum(e['229'] for e in c['par_bien'].values()) == 98555
    assert get_synthese_2072(SOC, n)['lignes']['2g']['montant'] == 98555
    assert get_synthese_2044(SOC, n)['lignes']['229']['montant'] == 98555
    k2 = _k2(db_test, n)
    assert k2['total_deductible'] == 98555
    parts_k2 = {d['id_depense']: (d['deductible'], d['part_fonds_retenue']) for d in k2['depenses']}
    assert parts_k2 == {'D-IR1-11': (39448, 5001), 'D-IR1-12': (56108, 7103), 'D-IR1-13': (2999, 0)}
    flux = valeurs_flux(SOC, n)
    assert flux['A1'][BIEN_A]['13'] == 591 and flux['A1'][BIEN_B]['13'] == 394

def _feuille_depenses(filtres):
    """Documentation retirée de la version publique."""
    import io
    import openpyxl
    from services.export_excel_service import generer_export_excel_global
    tampon, _nom = generer_export_excel_global(filtres)
    feuille = openpyxl.load_workbook(io.BytesIO(tampon.getvalue()))['Dépenses']
    lignes = list(feuille.iter_rows(values_only=True))
    return {l['ID']: l for l in (dict(zip(lignes[0], r)) for r in lignes[1:]) if l.get('ID')}

def test_excel_global_la_229_de_la_feuille_depenses_est_celle_du_moteur(db_test):
    """Documentation retirée de la version publique."""
    semer_s_ir1(db_test, avec_n1=False)
    feuille = _feuille_depenses({'id_societe': SOC, 'date_debut': f'{annee_n()}-01-01', 'date_fin': f'{annee_n()}-12-31'})
    deductibles = {i: round(l['Montant déductible (EUR)'] * 100) for i, l in feuille.items() if i.startswith('D-IR1-')}
    assert deductibles == {'D-IR1-11': 39448, 'D-IR1-12': 56108, 'D-IR1-13': 2999}
    assert sum(deductibles.values()) == 98555 == calculer_ir(SOC, annee_n())['lignes']['229']
    assert sorted(round(l['Montant (EUR)'] * 100) for l in feuille.values()) == [2999, 44449, 63211]

def test_excel_global_sans_part_et_pont_inchanges(db_test):
    semer_s_ir1(db_test, sans_parts=True)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 2000 WHERE id_depense = 'D-IR1-05'")
    feuille = _feuille_depenses({'id_societe': SOC})
    assert round(sum(l['Montant déductible (EUR)'] for l in feuille.values()) * 100) == 110659 + 208001
    assert round(feuille['D-IR1-05']['Montant déductible (EUR)'] * 100) == 3001

def test_k2_sans_part_inchange_annee_n_et_n1(db_test):
    semer_s_ir1(db_test, sans_parts=True)
    assert _k2(db_test, annee_n())['total_deductible'] == 110659
    assert _k2(db_test, annee_n1())['total_deductible'] == 208001

def test_k2_pont_fonds_nul_meme_avec_une_part_semee(db_test):
    semer_s_ir1(db_test)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 2000 WHERE id_depense = 'D-IR1-05'")
    k2 = _k2(db_test, annee_n1())
    assert k2['total_deductible'] == 194001
    assert calculer_ir(SOC, annee_n1())['lignes']['229'] == 194001
    pont = [d for d in k2['depenses'] if d['id_depense'] == 'D-IR1-05'][0]
    assert pont['deductible'] == 3001 and 'part_fonds_retenue' not in pont

def test_k2_bien_prete_toute_l_annee_ne_porte_aucun_fonds(db_test):
    from tests.ir1_outils import semer_pret_toute_l_annee
    semer_pret_toute_l_annee(db_test)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 5000 WHERE id_depense = 'D-IR1-21'")
    k2 = _k2(db_test, annee_n())
    assert k2['total_deductible'] == calculer_ir(SOC, annee_n())['lignes']['229'] == 20001
    assert [d for d in k2['depenses'] if d['id_depense'] == 'D-IR1-21'][0]['deductible'] == 0

def test_double_calcul_l_ecart_de_la_case_13_disparait_quand_les_parts_sont_renseignees(db_test):
    semer_s_ir1(db_test, sans_parts=True)
    sans = valeurs_flux(SOC, annee_n())['A1']
    assert (sans[BIEN_A]['13'], sans[BIEN_B]['13']) == (662, 444)
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 5001 WHERE id_depense = 'D-IR1-11'")
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 7103 WHERE id_depense = 'D-IR1-12'")
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = 0 WHERE id_depense = 'D-IR1-13'")
    avec = valeurs_flux(SOC, annee_n())['A1']
    assert (avec[BIEN_A]['13'], avec[BIEN_B]['13']) == (591, 394)

def test_geste_et_phrase_du_point_part_fonds_travaux_non_saisie(db_test):
    semer_s_ir1(db_test)
    (point,) = [a for a in calculer_ir(SOC, annee_n1())['temoins']['alertes_provisoires']
                if a['code'] == 'part_fonds_travaux_non_saisie']
    geste = geste_donnee_base(point, SOC, annee_n1())
    assert geste['bouton'] == 'Renseigner le fonds de travaux'
    assert geste['url'] == f'/fiscal/2072/{SOC}?annee={annee_n1()}&a_faire=part_fonds_travaux#fonds-travaux'
    phrase = phrase_donnee_base(point, annee_n1())
    assert phrase == ('2 appels de copropriété sans part « fonds de travaux » renseignée (' + montant_fr_gestes(85000)
                      + '), fonds de travaux compris dans la ligne des provisions pour charges de copropriété')
    assert 'ligne 14' not in phrase and 'ligne 13' not in phrase
