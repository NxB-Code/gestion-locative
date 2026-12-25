"""Documentation retirée de la version publique."""
import io
import re
import threading
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from PIL import Image, ImageOps

import services.photos_miniatures as copies
from tests.test_photo_presentation import BIEN, _page, _sql, bien  # noqa: F401  (fixture : bien fictif, dossier jetable)

ADRESSE = re.compile(r'^/biens/photo/\d+/miniature$')

def _octets(taille=(1600, 1200), format_='JPEG', mode='RGB', couleur=(200, 0, 0), **options):
    tampon = io.BytesIO()
    Image.new(mode, taille, couleur).save(tampon, format_, **options)
    return tampon.getvalue()

def _racine(tmp_path):
    return tmp_path / 'photos'

def _poser(db, tmp_path, octets, nom='photo.jpg', categorie='Général'):
    """Documentation retirée de la version publique."""
    chemin = _racine(tmp_path) / BIEN / nom
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(octets)
    ident = _sql(db, "INSERT INTO photos_bien(id_bien,nom_fichier,chemin_fichier,categorie,archive) VALUES(?,?,?,?,0)",
                 (BIEN, nom, str(chemin), categorie))
    return ident, chemin

def _copie(chemin):
    return chemin.parent / '.miniatures' / (chemin.name + '.jpg')

def _ajouter(client, octets, nom):
    r = client.post(f'/biens/{BIEN}/photos/upload', content_type='multipart/form-data',
                    data={'categorie': 'Général', 'photos': (io.BytesIO(octets), nom)})
    assert r.status_code == 302

def test_apres_l_ajout_la_copie_demandee_est_petite_droite_et_sans_les_donnees_de_l_appareil(bien, db_test, tmp_path):
    source = Image.new('RGB', (1600, 1200), (0, 0, 200))
    source.paste((200, 0, 0), (0, 0, 800, 1200))
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x010F] = 'Appareil fictif'
    exif[0x8825] = {1: 'N', 2: (45.0, 0.0, 0.0)}
    tampon = io.BytesIO()
    source.save(tampon, 'JPEG', exif=exif.tobytes())
    _ajouter(bien, tampon.getvalue(), 'telephone.jpg')
    ident, chemin = _sql(db_test, "SELECT id_photo, chemin_fichier FROM photos_bien")[0]
    chemin = Path(chemin)
    assert not _copie(chemin).exists()
    assert bien.get(f'/biens/photo/{ident}/miniature').status_code == 200
    with Image.open(_copie(chemin)) as copie:
        assert copie.format == 'JPEG' and copie.size == (720, 960)
        assert dict(copie.getexif()) == {} and 'exif' not in copie.info
        haut, bas = copie.getpixel((360, 30)), copie.getpixel((360, 930))
        assert haut[0] > 150 > haut[2] and bas[2] > 150 > bas[0]
    assert chemin.read_bytes() == tampon.getvalue()

def test_sans_passer_par_la_galerie_la_carte_fabrique_la_copie(bien, db_test, tmp_path):
    _ajouter(bien, _octets(), 'recente.jpg')
    chemin = Path(_sql(db_test, "SELECT chemin_fichier FROM photos_bien")[0][0])
    adresse = _sources(bien, '/portefeuille', f'article[data-bien="{BIEN}"] .pat-photo img')[0]
    assert ADRESSE.match(urlsplit(adresse).path) and not _copie(chemin).exists()
    reponse = bien.get(adresse)
    assert reponse.status_code == 200 and Image.open(io.BytesIO(reponse.data)).size == (960, 720)
    assert _copie(chemin).is_file()

@pytest.mark.parametrize('nom,octets,taille,pixel', [
    ('clair.png', _octets((1500, 1000), 'PNG', 'RGBA', (0, 0, 0, 0)), (960, 640), (255, 255, 255)),
    ('petite.jpg', _octets((100, 80)), (100, 80), None),
    ('anime.gif', None, (960, 960), (200, 0, 0)),
    ('image.bmp', _octets((1400, 1400), 'BMP'), (960, 960), None),
    ('image.webp', _octets((1920, 960), 'WEBP'), (960, 480), None),
], ids=['transparence', 'jamais_agrandie', 'premiere_image_du_gif', 'bmp', 'webp'])
def test_formes_de_la_copie(bien, db_test, tmp_path, nom, octets, taille, pixel):
    if octets is None:
        tampon = io.BytesIO()
        Image.new('RGB', (1400, 1400), (200, 0, 0)).save(tampon, 'GIF', save_all=True,
                                                       append_images=[Image.new('RGB', (1400, 1400), (0, 0, 200))])
        octets = tampon.getvalue()
    _, chemin = _poser(db_test, tmp_path, octets, nom)
    resultat = copies.miniature(str(chemin), str(_racine(tmp_path)))
    with Image.open(resultat) as copie:
        assert copie.format == 'JPEG' and copie.size == taille
        if pixel:
            assert all(abs(a - b) < 12 for a, b in zip(copie.getpixel((5, 5)), pixel))

def test_fabriquee_a_la_premiere_demande_puis_gardee_et_refaite(bien, db_test, tmp_path):
    ident, chemin = _poser(db_test, tmp_path, _octets())
    assert not _copie(chemin).exists()
    with bien.get(f'/biens/photo/{ident}/miniature') as r:
        assert r.status_code == 200 and r.mimetype == 'image/jpeg'
        assert Image.open(io.BytesIO(r.data)).size == (960, 720)
    premiere = _copie(chemin).read_bytes()
    avant = _copie(chemin).stat().st_mtime_ns
    with bien.get(f'/biens/photo/{ident}/miniature') as r:
        assert r.data == premiere
    assert _copie(chemin).stat().st_mtime_ns == avant and _copie(chemin).read_bytes() == premiere
    _copie(chemin).unlink()
    assert bien.get(f'/biens/photo/{ident}/miniature').data == premiere
    chemin.write_bytes(_octets((1400, 1400), couleur=(0, 200, 0)))
    assert Image.open(io.BytesIO(bien.get(f'/biens/photo/{ident}/miniature').data)).size == (960, 960)

@pytest.mark.parametrize('taille,decodee,obtenue', [
    ((4032, 3024), (1008, 756), (960, 720)),
    ((3024, 4032), (756, 1008), (720, 960)),
    ((8000, 6), (2000, 2), (960, 1)),
], ids=['couchee', 'debout', 'tres_allongee'])
def test_une_grande_photo_est_decodee_deja_reduite(bien, db_test, tmp_path, monkeypatch, taille, decodee, obtenue):
    vues = []
    monkeypatch.setattr(copies, 'ImageOps', SimpleNamespace(
        exif_transpose=lambda image: vues.append(image.size) or ImageOps.exif_transpose(image)))
    _, chemin = _poser(db_test, tmp_path, _octets(taille))
    resultat = copies.miniature(str(chemin), str(_racine(tmp_path)))
    assert vues == [decodee]
    with Image.open(resultat) as copie:
        assert copie.size == obtenue

@pytest.mark.parametrize('cas', ['abime', 'tronque', 'tiff_nomme_jpg', 'trop_grand'])
def test_copie_impossible_l_original_est_servi_et_l_ajout_reussit(bien, db_test, tmp_path, monkeypatch, cas):
    if cas == 'trop_grand':
        monkeypatch.setattr(copies, 'PIXELS_MAX', 1000)
    octets = {'abime': b'\xff\xd8\xff abime', 'tronque': _octets()[:len(_octets()) // 2],
              'tiff_nomme_jpg': _octets((900, 900), 'TIFF'),
              'trop_grand': _octets()}[cas]
    with bien.session_transaction() as session:
        session.pop('_flashes', None)
    _ajouter(bien, octets, 'x.jpg')
    with bien.session_transaction() as session:
        assert [tuple(m) for m in session.get('_flashes', [])] == [('success', '1 photo ajoutée.')]
    ident, chemin = _sql(db_test, "SELECT id_photo, chemin_fichier FROM photos_bien")[0]
    r = bien.get(f'/biens/photo/{ident}/miniature')
    assert r.status_code == 200 and r.data == octets
    assert not _copie(Path(chemin)).exists()
    assert list(Path(chemin).parent.rglob('*.tmp')) == []

def test_deux_demandes_en_meme_temps_sans_degat(bien, db_test, tmp_path):
    _, chemin = _poser(db_test, tmp_path, _octets((3000, 2000)))
    resultats = []
    fils = [threading.Thread(target=lambda: resultats.append(copies.miniature(str(chemin), str(_racine(tmp_path)))))
            for _ in range(8)]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join()
    assert len(resultats) == 8 and _copie(chemin).is_file()
    assert Image.open(_copie(chemin)).size == (960, 640)
    assert list(_copie(chemin).parent.glob('*.tmp')) == []

def test_la_copie_reste_sous_le_dossier_des_photos(bien, db_test, tmp_path):
    dehors = tmp_path / 'ailleurs.jpg'
    dehors.write_bytes(_octets())
    ident = _sql(db_test, "INSERT INTO photos_bien(id_bien,nom_fichier,chemin_fichier,archive) VALUES(?,?,?,0)",
                 (BIEN, dehors.name, str(dehors)))
    assert bien.get(f'/biens/photo/{ident}/miniature').status_code == 404
    assert copies.miniature(str(dehors), str(_racine(tmp_path))) is None
    assert not (tmp_path / '.miniatures').exists()

def _sources(client, url, selecteur):
    return [i['src'] for i in _page(client, url).select(selecteur)]

def test_les_quatre_ecrans_demandent_la_copie_et_la_galerie_ouvre_l_original(bien, db_test, tmp_path):
    ident, chemin = _poser(db_test, tmp_path, _octets(), categorie='Photo de présentation')
    ecrans = [('/portefeuille', f'article[data-bien="{BIEN}"] .pat-photo img'),
              (f'/portefeuille/biens/{BIEN}', 'header.pat-banner .pat-photo img'),
              ('/biens', 'img.biens-vignette'),
              (f'/biens/{BIEN}/photos', 'img.card-img-top')]
    adresses = set()
    for url, selecteur in ecrans:
        sources = _sources(bien, url, selecteur)
        assert len(sources) == 1, url
        assert ADRESSE.match(urlsplit(sources[0]).path) and urlsplit(sources[0]).query.startswith('v='), url
        adresses.add(sources[0])
    assert len(adresses) == 1
    lien = _page(bien, f'/biens/{BIEN}/photos').select_one('img.card-img-top').parent
    assert urlsplit(lien['href']).path == f'/biens/photo/{ident}'
    assert bien.get(f'/biens/photo/{ident}').data == chemin.read_bytes()

    reponse = bien.get(adresses.pop())
    cache = reponse.headers['Cache-Control']
    assert 'private' in cache and 'max-age=31536000' in cache and 'immutable' in cache
    assert 'public' not in cache and 'no-cache' not in cache
    assert 'Cookie' not in reponse.headers.get('Vary', '') and 'Set-Cookie' not in reponse.headers
    autre = bien.get(f'/biens/photo/{ident}/miniature?v=perimee')
    assert autre.status_code == 200 and 'max-age=31536000' not in autre.headers.get('Cache-Control', '')

def test_aucun_ecran_n_affiche_la_photo_entiere():
    """Documentation retirée de la version publique."""
    gabarits = Path(__file__).resolve().parents[1] / 'templates'
    fautes = [(f.name, ligne.strip()) for f in gabarits.rglob('*.html')
              for ligne in f.read_text(encoding='utf-8').splitlines()
              if 'bien_photo_afficher' in ligne and not (f.name == 'bien_photos.html' and '<a href=' in ligne)]
    assert fautes == []

def test_une_photo_changee_change_d_adresse_et_une_photo_archivee_disparait(bien, db_test, tmp_path):
    ident, chemin = _poser(db_test, tmp_path, _octets())
    carte = ('/portefeuille', f'article[data-bien="{BIEN}"] .pat-photo img')
    avant = _sources(bien, *carte)[0]
    chemin.write_bytes(_octets((900, 900)))
    apres = _sources(bien, *carte)[0]
    assert avant != apres
    bien.get(apres).close()
    assert _copie(chemin).is_file()
    assert bien.post(f'/biens/photo/{ident}/supprimer').status_code == 302
    assert not _copie(chemin).exists() and chemin.is_file()
    assert '/static/img/biens/' in _sources(bien, *carte)[0]
    bien.get(f'/biens/photo/{ident}/miniature')
    assert not _copie(chemin).exists()

def test_la_sauvegarde_complete_ne_prend_pas_les_petites_copies(tmp_path):
    from db.recovery_bundle import _resources
    photo = tmp_path / 'uploads' / 'photos_biens' / 'B' / 'p.jpg'
    (photo.parent / '.miniatures').mkdir(parents=True)
    photo.write_bytes(b'original')
    (photo.parent / '.miniatures' / 'p.jpg.jpg').write_bytes(b'copie')
    assert list(_resources(tmp_path)) == [str(photo.resolve())]
