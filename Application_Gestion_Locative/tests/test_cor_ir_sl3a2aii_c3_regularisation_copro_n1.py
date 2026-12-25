"""Documentation retirée de la version publique."""
import html as html_lib
import inspect
import re

import pytest

from db.core import fetchall
from db.fiscal import get_synthese_2044, moteur_ir
from db.fiscal.moteur_ir import calculer_ir
from db.fiscal_preparation import get_preparation_fiscale
from tests.test_cor_ir_sl3a2a_point0_agence_sans_versement import _associe, _bien, _ok, _plancher, _societe

SOC = 'SCI-COPRO'
BIEN = 'B-AGENCE'
ANNEE = 2025
CODE = 'copro_n1_regularisation_non_saisie'
CODE_INCONNUE = 'copro_n1_inconnue'
LIEN = f'/fiscal/2072/{SOC}?annee=2025'

MESSAGE = ("Des provisions de copropriété ont été déduites en 2024 (1 200,00 €) et leur régularisation n'est pas saisie pour 2025 : "
           "saisissez le montant à réintégrer (0,00 € si rien n'est à réintégrer).")

def _plat(texte):
    return ' '.join(html_lib.unescape(texte).replace('\xa0', ' ').split())

def _depense(app, categorie, montant, jour, societe=SOC, bien=BIEN):
    _ok(app.post('/depenses/ajouter', data={
        'date_depense': jour, 'montant': montant, 'categorie': categorie, 'libelle': categorie, 'id_societe': societe,
        'id_bien': bien, 'fournisseur': '', 'reference': '', 'sans_numero': '1', 'notes': '', 'recuperable': '0',
        'id_ligne_bancaire': '', 'part_teom': '0' if categorie == 'Taxe foncière' else ''}))

def _regularisation(app, montant, societe=SOC):
    _ok(app.post(f'/fiscal/2072/{societe}/reintegration', data={'annee': str(ANNEE), 'confirmer': '1', 'montant': montant}))

def _semer(app, db, copro_n1=True, autre_n1=True):
    """Documentation retirée de la version publique."""
    _plancher(db)
    _societe(app, SOC)
    _associe(app, SOC)
    _bien(app, SOC, BIEN, delegue=False)
    if copro_n1:
        _depense(app, 'Charges de copropriété', '1200,00', '2024-06-15')
    if autre_n1:
        _depense(app, 'Taxe foncière', '800,00', '2024-10-15')

def _points(soc=SOC, code=CODE):
    return [a for a in calculer_ir(soc, ANNEE)['temoins']['alertes_provisoires'] if a['code'] == code]

def test_rouge_attendu_provisions_deduites_en_n1_sans_regularisation_donnent_le_point(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test)
    points = _points()
    assert len(points) == 1
    assert dict(points[0], message=_plat(points[0]['message'])) == {
        'code': CODE, 'nombre': 1, 'montant': 120000, 'message': MESSAGE, 'lien': LIEN, 'libelle_lien': 'Saisir la régularisation'}
    assert 'information' not in points[0]

def test_la_preparation_n_est_pas_prete_et_la_2044_de_repli_porte_le_meme_point(app_test, db_test):
    _semer(app_test, db_test)
    assert get_preparation_fiscale(SOC, ANNEE)['statut'] != 'prete'
    assert CODE in [d['code'] for d in get_preparation_fiscale(SOC, ANNEE)['details_manques']]
    assert [a['code'] for a in get_synthese_2044(SOC, ANNEE)['alertes_provisoires'] if a['code'] == CODE] == [CODE]

def test_la_page_2072_porte_le_point_et_son_lien(app_test, db_test):
    _semer(app_test, db_test)
    page = app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True)
    bloc = re.search(r'<div[^>]*data-alerte="' + CODE + r'".*?</div>', page, re.S)
    assert bloc, "le point n'est pas sur la page 2072"
    assert MESSAGE in _plat(bloc.group(0)) and f'href="{LIEN}"' in bloc.group(0)
    assert 'data-testid="fiscal-2072-provisoire"' in page

def test_un_zero_confirme_leve_le_point(app_test, db_test):
    _semer(app_test, db_test)
    assert len(_points()) == 1
    _regularisation(app_test, '0')
    assert fetchall("SELECT montant FROM reintegrations_provisions_copro WHERE id_societe = ?", (SOC,)) == [{'montant': 0}]
    assert _points() == []

def test_une_saisie_non_nulle_leve_le_point(app_test, db_test):
    _semer(app_test, db_test)
    _regularisation(app_test, '300,00')
    assert fetchall("SELECT montant FROM reintegrations_provisions_copro WHERE id_societe = ?", (SOC,)) == [{'montant': 30000}]
    assert _points() == []

def test_n1_sans_provisions_pas_de_point(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, copro_n1=False)
    assert _points() == [] and _points(code=CODE_INCONNUE) == []

def test_des_provisions_d_une_autre_annee_que_n1_ne_comptent_pas(app_test, db_test):
    _semer(app_test, db_test, copro_n1=False)
    _depense(app_test, 'Charges de copropriété', '1200,00', '2025-06-15')
    assert _points() == []

def test_n1_sans_aucune_depense_ne_donne_aucun_point(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, copro_n1=False, autre_n1=False)
    assert _points(code=CODE_INCONNUE) == [] and _points() == []

def test_avant_le_plancher_le_point_existant_est_seul(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test)
    _plancher(db_test, '2025')

    assert app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').status_code == 200
    assert [p['code'] for p in _points(code=CODE_INCONNUE)] == [CODE_INCONNUE] and _points() == []

def test_le_fonds_de_travaux_seul_n_est_pas_une_provision_deduite(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, copro_n1=False)
    _depense(app_test, 'Charges de copropriété', '500,00', '2024-02-10')
    id_dep = fetchall("SELECT id_depense FROM depenses WHERE categorie = 'Charges de copropriété'")[0]['id_depense']
    reponse = app_test.post(f'/fiscal/2072/{SOC}/fonds-travaux', data={
        'annee': '2024', 'id_depense': id_dep, f'part_{id_dep}': '500,00', f'montant_vu_{id_dep}': '50000'})
    assert reponse.status_code in (302, 303)
    assert fetchall("SELECT part_fonds_travaux FROM depenses WHERE id_depense = ?", (id_dep,)) == [{'part_fonds_travaux': 50000}]
    assert _points() == []

def test_un_bien_prete_toute_l_annee_n_a_pas_de_point(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test)
    assert len(_points()) == 1
    _ok(app_test.post(f'/biens/{BIEN}/pret-gratuit', data={'date_debut': '2025-01-01', 'date_fin': '', 'occupant': 'Occupant fictif'}))
    assert _points() == []

def test_provisions_d_un_bien_prete_toute_l_annee_n1_ne_comptent_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test)
    _ok(app_test.post(f'/biens/{BIEN}/pret-gratuit', data={'date_debut': '2024-01-01', 'date_fin': '2024-12-31', 'occupant': 'Occupant fictif'}))
    assert _points() == []

@pytest.mark.parametrize('regime,regime_2026,forme', [('LMNP', 'LMNP-BIC', 'SARL'), ('IS', '2065-IS', 'SAS')])
def test_lmnp_et_is_inchanges(app_test, db_test, monkeypatch, regime, regime_2026, forme):

    monkeypatch.setattr('db.journal_clotures.aujourdhui_defaut', lambda: '2025-03-01')
    soc = 'SOC-AUTRE'
    _plancher(db_test)
    _societe(app_test, soc, regime, regime_2026, forme)
    _bien(app_test, soc, BIEN, delegue=False)
    _depense(app_test, 'Charges de copropriété', '1200,00', '2024-06-15', societe=soc)
    assert _points(soc=soc) == []

def test_le_point_ne_lit_que_par_les_lecteurs_existants():
    fonction = inspect.getsource(moteur_ir.point_copro_n1_regularisation_non_saisie)
    assert 'fetchall' not in fonction and 'SELECT' not in fonction and 'execute' not in fonction
    appel = inspect.getsource(moteur_ir.calculer_ir)
    assert 'lire_229(conn_a2, id_societe, annee_n1)' in appel and 'annee_n1 = int(annee) - 1' in appel and 'reintegration_copro_existe(id_societe, annee)' in appel
    assert 'reintegrations_provisions_copro' not in inspect.getsource(moteur_ir)
    assert moteur_ir.CODE_POINT_COPRO_N1_REGUL == CODE
