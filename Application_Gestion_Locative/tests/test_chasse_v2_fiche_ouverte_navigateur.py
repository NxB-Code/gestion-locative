"""Documentation retirée de la version publique."""
import sqlite3

import pytest

pytest.importorskip('playwright.sync_api')

from tests.test_ir4b_navigateur import page_2072  # noqa: E402,F401  (serveur local et page)
from tests.test_mission_r04_garde_fous_actes_engageants import (  # noqa: E402
    _seed_bien, _seed_locataire, _seed_societe)
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

def _dossier(db_test, depot=70000, statut='Actif'):
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_v2o')
    _seed_bien(conn, 'bien_v2o', 'soc_v2o')
    _seed_locataire(conn, 'loc_v2o', 'bien_v2o', statut=statut, depot_garantie=depot)
    conn.commit()
    conn.close()

def _quitter_par_un_lien(page):
    """Documentation retirée de la version publique."""
    recus = []
    page.on('dialog', lambda dialogue: recus.append(dialogue.type))
    with page.expect_navigation():
        page.locator('a[href^="/"]:visible:not([target]):not([download])').first.click()
    return recus

@pytest.mark.parametrize('depot, texte', [(0, '0'), (70000, '700'), (70050, '700.5'), (None, '')])
@pytest.mark.parametrize('statut', ['Actif', 'Sorti'])
def test_le_depot_est_rendu_tel_que_le_script_le_reecrit(app_test, db_test, page_2072,  # noqa: F811
                                                         depot, texte, statut):
    page, origine = page_2072
    _dossier(db_test, depot=depot, statut=statut)
    page.goto(origine + '/locataires/loc_v2o/modifier', wait_until='networkidle')
    champ = "[document.querySelector('#dg').getAttribute('value'), document.querySelector('#dg').value]"
    assert page.evaluate(champ) == [texte, texte]

@pytest.mark.parametrize('depot', [0, 70000, 70050])
def test_une_fiche_seulement_ouverte_se_quitte_sans_question(app_test, db_test, page_2072, depot):  # noqa: F811
    page, origine = page_2072
    _dossier(db_test, depot=depot)
    page.goto(origine + '/locataires/loc_v2o/modifier', wait_until='networkidle')
    assert _quitter_par_un_lien(page) == []

@pytest.mark.parametrize('suite', ['', '?id_bien=bien_v2o'])
def test_une_creation_seulement_ouverte_se_quitte_sans_question(app_test, db_test, page_2072, suite):  # noqa: F811
    page, origine = page_2072
    _dossier(db_test)
    page.goto(origine + '/locataires/ajouter' + suite, wait_until='networkidle')
    assert _quitter_par_un_lien(page) == []

def test_le_bien_choisi_a_la_creation_propose_toujours_la_revision_annuelle(app_test, db_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _dossier(db_test)
    page.goto(origine + '/locataires/ajouter', wait_until='networkidle')
    assert page.input_value('#periodicite_revision') == ''
    page.evaluate("document.querySelectorAll('.accordion-collapse, .collapse').forEach(e => e.classList.add('show'))")
    page.select_option('#select_bien', 'bien_v2o')
    assert page.input_value('#periodicite_revision') == 'Annuelle'
