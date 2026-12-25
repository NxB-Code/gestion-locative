"""Documentation retirée de la version publique."""
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from bs4 import BeautifulSoup

from db.choix_formulaire import TYPES_LOT_CHOIX, image_type_lot

ATTENDU = {'Appartement': 'appartement.jpg', 'Local commercial': 'local_commercial.jpg', 'Parking': 'parking.jpg',
           'Maison': 'maison.jpg', 'Studio': 'studio.jpg', 'Bureaux': 'bureaux.jpg', 'Cave': 'cave.jpg', 'Terrain': 'terrain.jpg'}
TYPES = [valeur for valeur, _ in TYPES_LOT_CHOIX]
DOSSIER = Path(__file__).resolve().parents[1] / 'static' / 'img' / 'biens'

def _ident(type_lot):
    return 'IMG-' + type_lot.replace(' ', '-')

@pytest.fixture
def parc(db_test, app_test):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO societes(id_societe,nom_societe,archive) VALUES('S-IMG','SCI Fictive',0)")
        for ident, type_lot in [(_ident(t), t) for t in TYPES] + [('IMG-VIDE', ''), ('IMG-AUTRE', 'Hangar')]:
            conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,type_lot,surface_m2,archive) "
                         "VALUES(?,'S-IMG',?,?,30,0)", (ident, ident + ' rue Fictive', type_lot))
        conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,archive) "
                     "VALUES('L-IMG',?,'Preneur Fictif','Actif',0)", (_ident('Studio'),))
    return app_test

def _page(client, url):
    reponse = client.get(url)
    assert reponse.status_code == 200, url
    soupe = BeautifulSoup(reponse.data, 'html.parser')
    for image in soupe.select('img[src]'):
        src = image['src']
        assert src.startswith('data:') or (src.startswith('/') and not src.startswith('//')), src
    return soupe

def _carte(client, ident):
    return _page(client, '/portefeuille').select_one(f'article[data-bien="{ident}"] .pat-photo')

def _bandeau(client, url):
    return _page(client, url).select_one('header.pat-banner .pat-photo')

def _cellule_type(soupe, ident):
    ligne = next(tr for tr in soupe.select('table tbody tr') if tr.select_one('code') and tr.select_one('code').get_text() == ident)
    return ligne.find_all('td')[3]

def _est_illustration(bloc, type_lot):
    images = bloc.select('img')
    assert len(images) == 1
    assert urlsplit(images[0]['src']).path == '/static/img/biens/' + ATTENDU[type_lot]
    assert images[0]['alt'] == 'Illustration : ' + type_lot.lower()
    assert bloc.select_one('.pat-illustration').get_text(strip=True) == 'Illustration'
    assert 'Aucune photo disponible' not in bloc.get_text()

def test_chaque_type_propose_a_son_fichier_present_servi_et_different(app_test):
    fichiers = [image_type_lot(t) for t in TYPES]
    assert all(fichiers) and len(set(fichiers)) == len(TYPES)
    for fichier in fichiers:
        assert (DOSSIER / fichier).is_file(), fichier
        reponse = app_test.get('/static/img/biens/' + fichier)
        assert reponse.status_code == 200 and reponse.mimetype == 'image/jpeg', fichier

def test_type_vide_ou_inconnu_n_a_pas_d_image():
    assert [image_type_lot(v) for v in (None, '', '   ', 'Hangar')] == ['', '', '', '']

@pytest.mark.parametrize('type_lot', TYPES)
def test_la_carte_et_le_dossier_portent_la_bonne_image(parc, type_lot):
    ident = _ident(type_lot)
    carte = _carte(parc, ident)
    _est_illustration(carte, type_lot)
    assert carte.select_one('img')['loading'] == 'lazy'
    lien = carte.select_one('a.pat-photo-lien')
    assert lien.get_text(strip=True) == 'Choisir la photo' and ident in lien['href']
    _est_illustration(_bandeau(parc, f'/portefeuille/biens/{ident}'), type_lot)

def test_le_dossier_d_un_locataire_porte_l_image_du_type_de_son_bien(parc):
    _est_illustration(_bandeau(parc, '/portefeuille/locataires/L-IMG'), 'Studio')

def test_la_vraie_photo_passe_devant(parc, db_test, tmp_path):
    photo = tmp_path / 'vraie.jpg'
    photo.write_bytes(b'photo-fictive-locale')
    ident = _ident('Maison')
    with sqlite3.connect(db_test) as conn:
        conn.execute('INSERT INTO photos_bien(id_bien,nom_fichier,chemin_fichier,archive) VALUES(?,?,?,0)',
                     (ident, photo.name, str(photo)))
    for bloc in (_carte(parc, ident), _bandeau(parc, f'/portefeuille/biens/{ident}')):
        images = bloc.select('img')
        assert len(images) == 1 and '/static/img/biens/' not in images[0]['src']
        assert images[0]['alt'].startswith('Photo du bien ')
        assert bloc.select_one('.pat-illustration') is None
    assert _carte(parc, ident).select_one('.pat-photo-lien').get_text(strip=True) == 'Changer la photo'
    assert _bandeau(parc, f'/portefeuille/biens/{ident}').select_one('.pat-photo-lien') is None

@pytest.mark.parametrize('ident', ['IMG-VIDE', 'IMG-AUTRE'])
def test_sans_type_connu_l_ecran_reste_celui_d_avant(parc, ident):
    carte = _carte(parc, ident)
    assert carte.select('img') == [] and carte.select_one('.pat-illustration') is None
    assert carte.select_one('.pat-photo-absente span').get_text() == 'Aucune photo disponible'
    assert carte.select_one('.pat-photo-absente a').get_text() == 'Voir les photos du bien'
    bandeau = _bandeau(parc, f'/portefeuille/biens/{ident}')
    assert bandeau.select('img') == [] and bandeau.get_text(strip=True) == 'Aucune photo disponible'
    assert _cellule_type(_page(parc, '/biens'), ident).find('img') is None

def test_la_liste_porte_une_vignette_decorative_a_cote_du_type(parc):
    soupe = _page(parc, '/biens')
    for type_lot in TYPES:
        cellule = _cellule_type(soupe, _ident(type_lot))
        image = cellule.find('img')
        assert urlsplit(image['src']).path == '/static/img/biens/' + ATTENDU[type_lot], type_lot
        assert (image['alt'], image['width'], image['height'], image['loading']) == ('', '44', '33', 'lazy')
        assert image.parent.get('class') == ['biens-type'] and image.parent.get_text(strip=True) == type_lot
        assert cellule.get_text(strip=True) == type_lot
