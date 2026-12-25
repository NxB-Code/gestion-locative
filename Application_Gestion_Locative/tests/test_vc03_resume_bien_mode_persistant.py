"""Documentation retirée de la version publique."""
import sqlite3
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import refs, form, contexte

@pytest.fixture(autouse=True)
def csrf_et_provenance(app_test, monkeypatch):
    import routes.biens
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    assert Path(routes.biens.__file__).resolve() == Path(__file__).resolve().parents[1] / 'routes' / 'biens.py'

def page(client, path, interne=True):
    params = {**contexte(), 'carte_interne': '1'} if interne else {}
    response = client.get(path, query_string=params)
    assert response.status_code == 200
    return BeautifulSoup(response.get_data(as_text=True), 'html.parser')

def dump(db_path):
    with sqlite3.connect(db_path) as db:
        return '\n'.join(db.iterdump())

def test_resume_bien_mode_persistant_apres_surcharge_refusee(app_test, db_test, refs):
    url = '/biens/ui_bien_complete/modifier'
    doc = page(app_test, url)
    resume = doc.select_one('.fiche-resume').get_text(' ', strip=True)
    data = form(str(doc), 'surface_m2')['data']
    data.update(surface_m2='-1', mode_suivi_override='suivi_bancaire')
    before = dump(db_test)
    response = app_test.post(url, data=data)
    assert response.status_code == 200
    final = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    actuel = final.select_one('.fiche-resume').get_text(' ', strip=True)
    print('RESUME_BIEN_AVANT:', resume)
    print('RESUME_BIEN_REFUS:', actuel)
    assert dump(db_test) == before
    assert actuel == resume

@pytest.mark.parametrize('override_persistant,societe_proposee,mode_resume,source_resume,mode_edition', [
    ('suivi_patrimonial_veille', 'ui_soc_complete', 'Suivi patrimonial / veille', 'Surcharge propre au bien', 'Suivi complet bailleur'),
    (None, 'ui_soc_bank', 'Suivi complet bailleur', 'Hérité de l’entité', 'Suivi bancaire'),
])
def test_refus_garde_mode_et_rattachement_persistants_sans_ecraser_edition(
        app_test, db_test, refs, tmp_path, override_persistant, societe_proposee,
        mode_resume, source_resume, mode_edition):
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE biens SET mode_suivi_override=? WHERE id_bien='ui_bien_complete'", (override_persistant,))
    url = '/biens/ui_bien_complete/modifier'
    doc = page(app_test, url)
    resume = doc.select_one('.fiche-resume').get_text(' ', strip=True)
    data = form(str(doc), 'surface_m2')['data']
    data.update(surface_m2='-1', mode_suivi_override='', id_societe=societe_proposee)
    avant = dump(db_test)
    response = app_test.post(url, data=data)
    assert response.status_code == 200
    final = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    assert final.select_one('.fiche-resume').get_text(' ', strip=True) == resume
    assert mode_resume in resume and source_resume in resume
    assert 'ui_soc_complete' in resume
    edition = final.select_one('#formBienEdit')
    assert edition['data-carte-etat-saisie'] == 'refus'
    assert edition.select_one('[name="surface_m2"]')['value'] == '-1'
    assert edition.select_one('[name="mode_suivi_override"] option[selected]')['value'] == ''
    assert edition.select_one('[name="id_societe"] option[selected]')['value'] == societe_proposee
    assert 'Mode appliqué : ' + mode_edition in edition.get_text(' ', strip=True)
    assert 'Hérité de l’entité' in edition.get_text(' ', strip=True)
    apres = dump(db_test)
    (tmp_path / 'avant.sql').write_text(avant, encoding='utf-8')
    (tmp_path / 'apres.sql').write_text(apres, encoding='utf-8')
    assert apres == avant

def test_consultation_surcharge_persistante_et_creation_sans_resume(app_test, db_test, refs):
    with sqlite3.connect(db_test) as db:
        db.execute("UPDATE biens SET mode_suivi_override='suivi_bancaire' WHERE id_bien='ui_bien_complete'")
    doc = page(app_test, '/biens/ui_bien_complete/modifier')
    resume = doc.select_one('.fiche-resume').get_text(' ', strip=True)
    assert 'Suivi bancaire' in resume and 'Surcharge propre au bien' in resume
    assert doc.select_one('[name="mode_suivi_override"] option[selected]')['value'] == 'suivi_bancaire'
    assert not page(app_test, '/biens/ajouter').select_one('.fiche-resume')
