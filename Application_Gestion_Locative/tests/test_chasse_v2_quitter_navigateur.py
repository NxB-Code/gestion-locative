"""Documentation retirée de la version publique."""
import sqlite3

import pytest

pytest.importorskip('playwright.sync_api')

from tests.test_ir4b_navigateur import page_2072  # noqa: E402,F401  (serveur local et page)
from tests.test_mission_r04_garde_fous_actes_engageants import (  # noqa: E402
    _seed_bien, _seed_locataire_avec_bail, _seed_societe)
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

@pytest.fixture(autouse=True)
def _pieces_jetables(tmp_path, monkeypatch):
    import helpers
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(tmp_path / 'pieces'))

def _bail_signe(db_test):
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_v2q')
    _seed_bien(conn, 'bien_v2q', 'soc_v2q')
    _seed_locataire_avec_bail(conn, 'loc_v2q', 'bien_v2q', 'Signé', 70000, 6000)
    conn.commit()
    conn.close()

def _lire(db_test, sql, params=()):
    conn = sqlite3.connect(db_test)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()

def _dialogues(page):
    recus = []
    page.on('dialog', lambda dialogue: recus.append(dialogue.type))
    return recus

def _ouvrir_fiche(page, origine):
    page.goto(origine + '/locataires/loc_v2q/modifier', wait_until='networkidle')
    page.click('[data-bs-target="#section-finances"]')
    page.wait_for_selector('#section-finances.collapse.show')

def _enregistrer(page):
    page.locator('#formLocataireEdit button[type="submit"]').first.click()
    page.wait_for_selector('#modalConfirmerBailSigne.show')

def test_un_bail_signe_confirme_est_enregistre_sans_question_du_navigateur(app_test, db_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _bail_signe(db_test)
    recus = _dialogues(page)
    _ouvrir_fiche(page, origine)
    page.fill('#charges_bail_input', '65')
    _enregistrer(page)
    with page.expect_navigation():
        page.click('#btnConfirmerBailSigne')
    assert recus == []
    assert _lire(db_test, "SELECT charges_bail FROM locataires WHERE id_locataire='loc_v2q'") == [(6500,)]

    assert _lire(db_test, "SELECT COUNT(*) FROM journal_audit WHERE entite_type='bail'"
                          " AND description LIKE '%confirmé par le bailleur%'") == [(1,)]

def test_une_correction_apres_la_reponse_du_serveur_redemande_la_confirmation(app_test, db_test, page_2072):  # noqa: F811
    """Documentation retirée de la version publique."""
    page, origine = page_2072
    _bail_signe(db_test)
    recus = _dialogues(page)
    _ouvrir_fiche(page, origine)
    page.check('#modifier-dg')
    page.fill('#nbmois', '1')
    page.fill('#loyer', '800')
    _enregistrer(page)
    page.click('#btnConfirmerBailSigne')
    page.wait_for_selector('[data-confirmation-dg]')
    assert page.input_value('#confirmationBailSigne') == '0'
    page.fill('#loyer', '810')
    _enregistrer(page)
    assert recus == []
    assert _lire(db_test, "SELECT loyer_hc_bail FROM locataires WHERE id_locataire='loc_v2q'") == [(70000,)]

def test_un_fichier_choisi_dans_la_liste_des_baux_est_joint_sans_question_du_navigateur(app_test, db_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _bail_signe(db_test)
    recus = _dialogues(page)
    page.goto(origine + '/locataire/loc_v2q/baux', wait_until='networkidle')

    with page.expect_file_chooser() as choix:
        page.click('input[name="fichier_bail"]')
    with page.expect_navigation():
        choix.value.set_files([{'name': 'bail.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4 fictif'}])
    assert recus == []
    chemins = _lire(db_test, "SELECT chemin_fichier FROM baux WHERE id_locataire='loc_v2q'")
    assert len(chemins) == 1 and chemins[0][0]
