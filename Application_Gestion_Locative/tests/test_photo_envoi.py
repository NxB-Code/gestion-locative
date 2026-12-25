"""Documentation retirée de la version publique."""
import html
import io

import pytest
from flask import request

from tests.test_photo_presentation import BIEN, _page, _sql, bien  # noqa: F401  (fixture : bien fictif, dossier jetable)

MO = 1024 * 1024
ENVOI = f'/biens/{BIEN}/photos/upload'
REFUS = "Vos photos dépassent 2 Mo en tout. Rien n'a été enregistré. Envoyez-les en plusieurs fois."
NAVIGATION = {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'R-1', 'X-Nav-Formulaire': 'F-1'}

@pytest.fixture
def jeton(bien, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setitem(bien.application.config, 'WTF_CSRF_ENABLED', True)
    return _page(bien, f'/biens/{BIEN}/photos').select_one('input[name="csrf_token"]')['value']

def _envoyer(client, url, taille, champ='photos', entetes=None, longueur=None, **champs):
    return client.post(url, content_type='multipart/form-data', headers=entetes,
                       environ_overrides={'CONTENT_LENGTH': str(longueur)} if longueur else {},
                       data={champ: (io.BytesIO(b'0' * taille), 'p.jpg'), **champs})

def _rien_d_ecrit(db, tmp_path):
    assert _sql(db, "SELECT COUNT(*) FROM photos_bien")[0][0] == 0
    assert list((tmp_path / 'photos').rglob('*.jpg')) == []

def test_vingt_mo_de_photos_sont_acceptes(bien, db_test, tmp_path, jeton):
    assert _envoyer(bien, ENVOI, 20 * MO, csrf_token=jeton).status_code == 302
    assert _sql(db_test, "SELECT COUNT(*) FROM photos_bien")[0][0] == 1
    assert [f.stat().st_size for f in (tmp_path / 'photos').rglob('*.jpg')] == [20 * MO]

def test_dix_sept_mo_restent_refuses_sur_une_autre_adresse_d_envoi(bien, db_test, jeton):
    reponse = _envoyer(bien, '/documents/ajouter', 17 * MO, champ='fichier', csrf_token=jeton)
    assert reponse.status_code == 413
    assert 'Vos photos' not in reponse.get_data(as_text=True)

@pytest.mark.parametrize('entetes', [None, NAVIGATION], ids=['page', 'sans_rechargement'])
def test_au_dela_de_la_borne_le_refus_est_dit_et_rien_n_est_ecrit(bien, db_test, tmp_path, monkeypatch, jeton, entetes):
    monkeypatch.setitem(bien.application.config, 'MAX_ENVOI_PHOTOS', 2 * MO)
    reponse = _envoyer(bien, ENVOI, 3 * MO, entetes=entetes, csrf_token=jeton)
    if entetes:
        assert reponse.status_code == 422 and reponse.get_json()['messages'] == [REFUS]
    else:
        assert reponse.status_code == 413 and REFUS in html.unescape(reponse.get_data(as_text=True))
    _rien_d_ecrit(db_test, tmp_path)
    assert '2 Mo en tout' in _page(bien, f'/biens/{BIEN}/photos').get_text(' ', strip=True)

def test_plus_de_64_mo_sont_refuses_avec_la_phrase_claire(bien, db_test, tmp_path, jeton):
    """Documentation retirée de la version publique."""
    reponse = _envoyer(bien, ENVOI, 1, csrf_token=jeton, longueur=64 * MO + 1)
    assert reponse.status_code == 413
    assert REFUS.replace('2 Mo', '64 Mo') in html.unescape(reponse.get_data(as_text=True))
    _rien_d_ecrit(db_test, tmp_path)

@pytest.mark.parametrize('methode,adresse,borne', [
    ('POST', ENVOI, 64 * MO), ('OPTIONS', ENVOI, 16 * MO), ('POST', '/documents/ajouter', 16 * MO)])
def test_la_borne_des_photos_ne_vaut_que_pour_un_post_a_cette_adresse(bien, methode, adresse, borne):
    application = bien.application
    poser = next(f for f in application.before_request_funcs[None] if f.__name__ == '_borne_d_envoi_des_photos')
    noms = [f.__name__ for f in application.before_request_funcs[None]]
    assert noms.index(poser.__name__) < noms.index('csrf_protect')
    with application.test_request_context(adresse, method=methode):
        poser()
        assert request.max_content_length == borne

def test_un_envoi_sans_jeton_reste_refuse(bien, db_test, tmp_path, jeton):
    assert _envoyer(bien, ENVOI, 20 * MO).status_code == 400
    _rien_d_ecrit(db_test, tmp_path)

def test_la_borne_et_l_aide_du_champ_disent_64_mo(bien):
    assert bien.application.config['MAX_ENVOI_PHOTOS'] == 64 * MO
    assert bien.application.config['MAX_CONTENT_LENGTH'] == 16 * MO
    page = _page(bien, f'/biens/{BIEN}/photos').get_text(' ', strip=True)
    assert 'Plusieurs photos à la fois, 64 Mo en tout' in page and 'Upload multiple possible' not in page
