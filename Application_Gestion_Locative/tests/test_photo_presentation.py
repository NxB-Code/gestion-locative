"""Documentation retirée de la version publique."""
import io
import sqlite3
import uuid
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup

PRESENTATION = 'Photo de présentation'
BIEN = 'B-PH'
REFUS = ' Formats acceptés : JPG, PNG, GIF, WebP, BMP.'

@pytest.fixture
def bien(db_test, app_test, tmp_path, monkeypatch):
    import routes.biens
    monkeypatch.setattr(routes.biens, 'UPLOAD_DIR_PHOTOS', str(tmp_path / 'photos'))
    _sql(db_test, "INSERT INTO societes(id_societe,nom_societe,archive) VALUES('S-PH','SCI Fictive',0)")
    _sql(db_test, "INSERT INTO biens(id_bien,id_societe,adresse_complete,type_lot,surface_m2,archive) "
                  "VALUES(?,'S-PH','1 rue Fictive','Appartement',30,0)", (BIEN,))
    return app_test

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        curseur = conn.execute(requete, params)
        resultat = curseur.fetchall() if curseur.description else curseur.lastrowid
        conn.commit()
        return resultat
    finally:
        conn.close()

def _photo(db, dossier, categorie, date_prise='', suffixe='.jpg'):
    chemin = dossier / (uuid.uuid4().hex + suffixe)
    chemin.write_bytes(b'photo-fictive')
    return _sql(db, "INSERT INTO photos_bien(id_bien,nom_fichier,chemin_fichier,categorie,date_prise,archive) "
                    "VALUES(?,?,?,?,?,0)", (BIEN, chemin.name, str(chemin), categorie, date_prise))

def _page(client, url):
    reponse = client.get(url)
    assert reponse.status_code == 200, url
    return BeautifulSoup(reponse.data, 'html.parser')

def _image(bloc):
    """Documentation retirée de la version publique."""
    image = bloc.select_one('img')
    if image is None:
        return None
    chemin = urlsplit(image['src']).path
    return 'illustration' if '/static/img/biens/' in chemin else int(chemin.split('/')[3])

def _montree(client):
    """Documentation retirée de la version publique."""
    carte = _image(_page(client, '/portefeuille').select_one(f'article[data-bien="{BIEN}"] .pat-photo'))
    dossier = _image(_page(client, f'/portefeuille/biens/{BIEN}').select_one('header.pat-banner .pat-photo'))
    assert carte == dossier
    return carte

def test_la_photo_de_presentation_passe_devant_une_generale_plus_recente(bien, db_test, tmp_path):
    choisie = _photo(db_test, tmp_path, PRESENTATION, '2025-01-01')
    _photo(db_test, tmp_path, 'Général', '2026-09-01')
    assert _montree(bien) == choisie

def test_de_deux_presentations_la_derniere_ajoutee_gagne(bien, db_test, tmp_path):
    _photo(db_test, tmp_path, PRESENTATION, '2026-09-01')
    derniere = _photo(db_test, tmp_path, PRESENTATION, '2025-01-01')
    assert _montree(bien) == derniere

@pytest.mark.parametrize('recente,ancienne', [('Extérieur', 'Général'), ('Général', 'Extérieur'), ('', 'Extérieur')])
def test_sans_presentation_la_plus_recente_generale_ou_exterieure(bien, db_test, tmp_path, recente, ancienne):
    voulue = _photo(db_test, tmp_path, recente, '2026-05-01')
    _photo(db_test, tmp_path, ancienne, '2026-04-01')
    assert _montree(bien) == voulue

@pytest.mark.parametrize('categorie', ['Sinistre', 'État des lieux entrée', 'État des lieux sortie', 'Travaux — Avant',
                                       'Travaux — Après', 'Parties communes', 'Catégorie inconnue'])
def test_les_autres_categories_ne_deviennent_jamais_l_image_du_bien(bien, db_test, tmp_path, categorie):
    _photo(db_test, tmp_path, categorie, '2026-09-01')
    assert _montree(bien) == 'illustration'
    generale = _photo(db_test, tmp_path, 'Général', '2025-01-01')
    assert _montree(bien) == generale

@pytest.mark.parametrize('retrait', ['archivee', 'disparue'])
def test_une_photo_retiree_laisse_la_place_a_la_suivante(bien, db_test, tmp_path, retrait):
    generale = _photo(db_test, tmp_path, 'Général', '2026-09-01')
    premiere = _photo(db_test, tmp_path, PRESENTATION)
    seconde = _photo(db_test, tmp_path, PRESENTATION)

    def retirer(ident):
        if retrait == 'archivee':
            _sql(db_test, "UPDATE photos_bien SET archive=1 WHERE id_photo=?", (ident,))
        else:
            chemin = _sql(db_test, "SELECT chemin_fichier FROM photos_bien WHERE id_photo=?", (ident,))[0][0]
            (tmp_path / chemin).unlink()

    for retiree, attendue in ((seconde, premiere), (premiere, generale), (generale, 'illustration')):
        retirer(retiree)
        assert _montree(bien) == attendue

def test_un_format_non_affichable_est_saute(bien, db_test, tmp_path):
    generale = _photo(db_test, tmp_path, 'Général')
    _photo(db_test, tmp_path, PRESENTATION, suffixe='.heic')
    assert _montree(bien) == generale

def test_changer_la_categorie_dans_la_galerie_change_l_image(bien, db_test, tmp_path):
    ident = _photo(db_test, tmp_path, 'Sinistre')
    for categorie, attendue in ((PRESENTATION, ident), ('Sinistre', 'illustration')):
        r = bien.post(f'/biens/photo/{ident}/modifier', data={'legende': '', 'categorie': categorie, 'date_prise': ''})
        assert r.status_code == 302
        assert _montree(bien) == attendue

def _lien(client):
    carte = _page(client, '/portefeuille').select_one(f'article[data-bien="{BIEN}"]')
    return carte.select_one('.pat-photo a.pat-photo-lien')

def _choix_d_ajout(soupe):
    liste = soupe.select_one('form[action$="/photos/upload"] select[name=categorie]')
    return [o['value'] for o in liste.select('option[selected]')], liste.select_one('option')['value']

@pytest.mark.parametrize('avec_photo,texte', [(False, 'Choisir la photo'), (True, 'Changer la photo')])
def test_le_lien_ouvre_la_galerie_sur_la_photo_de_presentation_sans_filtrer(bien, db_test, tmp_path, avec_photo, texte):
    if avec_photo:
        _photo(db_test, tmp_path, 'Général')
    _photo(db_test, tmp_path, 'Sinistre')
    lien = _lien(bien)
    assert lien.get_text(strip=True) == texte
    cible = urlsplit(lien['href'])
    assert cible.path == f'/biens/{BIEN}/photos' and parse_qs(cible.query)['categorie_ajout'] == [PRESENTATION]
    galerie = _page(bien, lien['href'])
    assert _choix_d_ajout(galerie)[0] == [PRESENTATION]
    assert len(galerie.select('img.card-img-top')) == (2 if avec_photo else 1)
    assert ("Photo de présentation : celle qui s'affiche sur la carte et dans le dossier du bien ; s'il y en a plusieurs, "
            "la dernière ajoutée.") in ' '.join(galerie.get_text(' ').split())

@pytest.mark.parametrize('suite', ['', '?categorie_ajout=Bidon'])
def test_sans_parametre_connu_general_reste_choisi(bien, suite):
    assert _choix_d_ajout(_page(bien, f'/biens/{BIEN}/photos' + suite)) == ([], 'Général')

def _ajouter(client, *noms):
    with client.session_transaction() as session:
        session.pop('_flashes', None)
    r = client.post(f'/biens/{BIEN}/photos/upload', content_type='multipart/form-data',
                    data={'categorie': 'Général', 'photos': [(io.BytesIO(b'photo-fictive'), n) for n in noms]})
    assert r.status_code == 302
    with client.session_transaction() as session:
        return [tuple(m) for m in session.get('_flashes', [])]

@pytest.mark.parametrize('noms,messages,lignes', [
    (['IMG_1.heic'], [('warning', 'Photo non ajoutée : IMG_1.heic.' + REFUS)], 0),
    (['IMG_1.heic', 'IMG_2.jpg'], [('success', '1 photo ajoutée.'), ('warning', 'Photo non ajoutée : IMG_1.heic.' + REFUS)], 1),
    ([''], [('warning', "Choisissez d'abord une photo.")], 0),
    (['a.heic', 'b.tif', 'c.pdf', 'd.txt'],
     [('warning', 'Photos non ajoutées : a.heic, b.tif, c.pdf et 1 autre(s).' + REFUS)], 0),
    (['a.jpg', 'b.png', 'c.webp'], [('success', '3 photos ajoutées.')], 3),
], ids=['heic_seul', 'heic_et_jpg', 'aucun_fichier', 'quatre_refuses', 'trois_acceptees'])
def test_l_ajout_dit_ce_qu_il_a_fait(bien, db_test, noms, messages, lignes):
    assert _ajouter(bien, *noms) == messages
    assert _sql(db_test, "SELECT COUNT(*) FROM photos_bien")[0][0] == lignes

@pytest.mark.parametrize('nom,gardee', [('IMG_1.heic', True), ('', True), ('IMG_2.jpg', False)],
                         ids=['refusee', 'aucune', 'ajoutee'])
def test_un_ajout_a_refaire_garde_la_categorie_choisie(bien, nom, gardee):
    r = bien.post(f'/biens/{BIEN}/photos/upload', content_type='multipart/form-data',
                  data={'categorie': PRESENTATION, 'photos': (io.BytesIO(b'photo-fictive'), nom)})
    assert r.status_code == 302
    assert _choix_d_ajout(_page(bien, r.headers['Location']))[0] == ([PRESENTATION] if gardee else [])

def _vignette(client):
    ligne = next(tr for tr in _page(client, '/biens').select('table tbody tr')
                 if tr.select_one('code') and tr.select_one('code').get_text() == BIEN)
    return ligne.find_all('td')[3]

def test_la_liste_montre_la_meme_image_que_la_carte(bien, db_test, tmp_path):
    _photo(db_test, tmp_path, 'Sinistre', '2026-09-01')
    assert _image(_vignette(bien)) == 'illustration'
    choisie = _photo(db_test, tmp_path, 'Général', '2025-01-01')
    cellule = _vignette(bien)
    assert _image(cellule) == choisie == _montree(bien)
    image = cellule.find('img')
    assert (image['alt'], image['width'], image['height'], image['loading']) == ('', '44', '33', 'lazy')
    assert cellule.get_text(strip=True) == 'Appartement'

def test_un_bien_sans_type_montre_sa_vraie_photo_dans_la_liste(bien, db_test, tmp_path):
    _sql(db_test, "UPDATE biens SET type_lot='' WHERE id_bien=?", (BIEN,))
    assert _vignette(bien).find('img') is None
    ident = _photo(db_test, tmp_path, PRESENTATION)
    assert _image(_vignette(bien)) == ident

def test_la_liste_lit_les_photos_en_une_fois_pour_sa_page_seulement(bien, db_test, monkeypatch):
    import services.portefeuille_visuel as service
    for rang in range(30):
        _sql(db_test, "INSERT INTO biens(id_bien,id_societe,adresse_complete,type_lot,surface_m2,archive) "
                      "VALUES(?,'S-PH','Rue fictive','Cave',5,0)", (f'C-{rang:02d}',))
    appels, vraie = [], service.photos_de_presentation
    monkeypatch.setattr(service, 'photos_de_presentation', lambda ids=None: appels.append(ids) or vraie(ids))
    _page(bien, '/biens')
    assert len(appels) == 1 and len(appels[0]) == 25
