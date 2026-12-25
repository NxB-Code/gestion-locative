"""Documentation retirée de la version publique."""
import html as html_lib
from datetime import date

import pytest

from db.core import fetchall
from db.fiscal import get_synthese_2072
from db.fiscal_preparation import get_preparation_fiscale
from tests.test_cor_ir_sl3a2a_point0_agence_sans_versement import (
    ANNEE, BIEN, SOC, _associe, _bien, _gestionnaire, _mandat, _ok, _plancher, _reintegration, _societe, _taxe_fonciere,
)
from tests.test_cor_ir_sl3a2aii_c3_regularisation_copro_n1 import _depense

LIEN_DEPENSES = f'/depenses?id_societe={SOC}&annee=2025'
LIEN_2072 = f'/fiscal/2072/{SOC}?annee=2025'

@pytest.fixture(autouse=True)
def _jour_fige(monkeypatch):
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date(2027, 1, 1))

def _plat(texte):
    return ' '.join(html_lib.unescape(texte).replace('\xa0', ' ').split())

def _semer(app, db):
    """Documentation retirée de la version publique."""
    _plancher(db)
    _societe(app)
    _associe(app)
    _bien(app)
    id_gest = _gestionnaire(app)
    _mandat(app, id_gest, '2025-01-01', 'gestion_locative')
    _taxe_fonciere(app)
    _reintegration(app)
    _versement(app, id_gest, '800.00', '80.00', '0.00', '720.00', '2025-03-01', '2025-03-31', '2025-04-05')
    return id_gest

def _versement(app, id_gest, brut, honoraires, retenue, net, debut, fin, jour):
    avant = len(fetchall("SELECT id_versement FROM versements_gestionnaire"))
    _ok(app.post('/gestion-deleguee/versement/nouveau', data={
        'id_bien': BIEN, 'id_gestionnaire': id_gest, 'date_versement': jour, 'periode_debut': debut, 'periode_fin': fin,
        'loyer_brut_encaisse': brut, 'honoraires_gestionnaire': honoraires, 'autres_retenues': retenue,
        'montant_net_recu': net, 'motif_ecart': ''}))
    assert len(fetchall("SELECT id_versement FROM versements_gestionnaire")) == avant + 1

def _retenue_une(app, id_gest):
    """Documentation retirée de la version publique."""
    _versement(app, id_gest, '900.00', '90.00', '37.50', '772.50', '2025-04-01', '2025-04-30', '2025-05-05')

def _retenue_deux(app, id_gest):
    """Documentation retirée de la version publique."""
    _retenue_une(app, id_gest)
    _versement(app, id_gest, '950.00', '95.00', '62.25', '792.75', '2025-05-01', '2025-05-31', '2025-06-05')

def _points(codes=('depenses_a_classer', 'retenues_a_classer')):
    prep = get_preparation_fiscale(SOC, ANNEE)
    points = [dict(d, message=_plat(d['message'])) for d in prep['details_manques'] if d['code'] in codes]
    return prep, {p['code']: p for p in points}

def test_temoin_le_dossier_de_depart_est_prete(app_test, db_test):
    _semer(app_test, db_test)
    prep, points = _points()
    assert points == {}
    assert prep['statut'] == 'prete'

def test_depenses_seules_un_point_depenses_et_aucun_point_retenues(app_test, db_test):
    _semer(app_test, db_test)
    _depense(app_test, 'Autre', '250,00', '2025-03-10', bien=BIEN, societe=SOC)
    prep, points = _points()
    assert set(points) == {'depenses_a_classer'}
    point = points['depenses_a_classer']
    assert (point['nombre'], point['montant']) == (1, 25000)
    assert point['message'] == ("1 dépense à classer (250,00 €) ne figure sur aucune ligne : "
                                "ouvrez Dépenses et choisissez sa catégorie.")
    assert (point['lien'], point['libelle_lien']) == (LIEN_DEPENSES, 'Classer les dépenses')
    assert prep['statut'] != 'prete'

def test_retenues_seules_un_seul_versement_texte_singulier_et_aucun_point_depenses(app_test, db_test):
    id_gest = _semer(app_test, db_test)
    _retenue_une(app_test, id_gest)
    prep, points = _points()
    assert set(points) == {'retenues_a_classer'}
    point = points['retenues_a_classer']
    assert (point['nombre'], point['montant']) == (1, 3750)
    assert point['message'] == ("1 versement avec retenue à classer (37,50 €) ne figure sur aucune ligne : "
                                "ouvrez la 2072 et classez sa retenue.")
    assert (point['lien'], point['libelle_lien']) == (LIEN_2072, 'Voir la 2072')
    assert set(point) >= {'code', 'nombre', 'montant', 'message', 'lien', 'libelle_lien'}
    assert prep['statut'] != 'prete'

def test_retenues_seules_plusieurs_versements_texte_pluriel(app_test, db_test):
    id_gest = _semer(app_test, db_test)
    _retenue_deux(app_test, id_gest)
    prep, points = _points()
    assert set(points) == {'retenues_a_classer'}
    point = points['retenues_a_classer']
    assert (point['nombre'], point['montant']) == (2, 9975)
    assert point['message'] == ("2 versements avec retenue à classer (99,75 €) ne figurent sur aucune ligne : "
                                "ouvrez la 2072 et classez leurs retenues.")
    assert (point['lien'], point['libelle_lien']) == (LIEN_2072, 'Voir la 2072')
    assert prep['statut'] != 'prete'

def test_les_deux_donnent_deux_points_aux_montants_separes(app_test, db_test):
    id_gest = _semer(app_test, db_test)
    _depense(app_test, 'Autre', '250,00', '2025-03-10', bien=BIEN, societe=SOC)
    _depense(app_test, 'Autre', '150,00', '2025-04-10', bien=BIEN, societe=SOC)
    _retenue_deux(app_test, id_gest)
    prep, points = _points()
    assert set(points) == {'depenses_a_classer', 'retenues_a_classer'}
    assert (points['depenses_a_classer']['nombre'], points['depenses_a_classer']['montant']) == (2, 40000)
    assert points['depenses_a_classer']['message'] == ("2 dépenses à classer (400,00 €) ne figurent sur aucune ligne : "
                                                       "ouvrez Dépenses et choisissez leur catégorie.")
    assert (points['retenues_a_classer']['nombre'], points['retenues_a_classer']['montant']) == (2, 9975)
    assert points['retenues_a_classer']['message'] == ("2 versements avec retenue à classer (99,75 €) ne figurent sur aucune ligne : "
                                                       "ouvrez la 2072 et classez leurs retenues.")
    assert prep['statut'] != 'prete'

def test_chaque_montant_egale_la_ligne_de_la_page_2072_et_la_somme_l_ancien_total(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_gest = _semer(app_test, db_test)
    _depense(app_test, 'Autre', '250,00', '2025-03-10', bien=BIEN, societe=SOC)
    _depense(app_test, 'Autre', '150,00', '2025-04-10', bien=BIEN, societe=SOC)
    _retenue_deux(app_test, id_gest)
    a_classer = get_synthese_2072(SOC, ANNEE)['depenses_a_classer']
    montant_depenses = sum(c['montant'] for c in a_classer['categories'] if not c.get('versements'))
    montant_retenues = sum(c['montant'] for c in a_classer['categories'] if c.get('versements'))
    assert (montant_depenses, montant_retenues) == (40000, 9975)
    _, points = _points()
    assert points['depenses_a_classer']['montant'] == montant_depenses
    assert points['retenues_a_classer']['montant'] == montant_retenues
    assert points['depenses_a_classer']['nombre'] == a_classer['nb_depenses']
    assert points['retenues_a_classer']['nombre'] == a_classer['nb_retenues']
    assert montant_depenses + montant_retenues == a_classer['montant'] == 49975

@pytest.mark.parametrize('cas', ['depenses', 'retenues', 'les_deux'])
def test_la_preparation_n_est_jamais_prete_quand_l_un_des_deux_points_existe(app_test, db_test, cas):
    id_gest = _semer(app_test, db_test)
    if cas in ('depenses', 'les_deux'):
        _depense(app_test, 'Autre', '250,00', '2025-03-10', bien=BIEN, societe=SOC)
    if cas in ('retenues', 'les_deux'):
        _retenue_une(app_test, id_gest)
    prep, points = _points()
    assert points
    assert prep['statut'] == 'a_verifier'
