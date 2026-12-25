"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import urlsplit, parse_qs

import pytest
from bs4 import BeautifulSoup

@pytest.fixture
def portefeuille(db_test, app_test, tmp_path):
    with sqlite3.connect(db_test) as conn:
        conn.executemany('INSERT INTO societes(id_societe,nom_societe,archive) VALUES(?,?,0)',
                         [('PV-H','SCI Horizon'),('PV-R','SCI des Rives')])
        conn.executemany('INSERT INTO biens(id_bien,id_societe,adresse_complete,type_lot,surface_m2,statut_bien,archive) VALUES(?,?,?,?,?,?,0)',
                         [('PV-A','PV-H','Rue A fictive','Appartement',48,'Loué'),
                          ('PV-B','PV-H','Rue B fictive','Appartement',67,'Loué'),
                          ('PV-C','PV-R','Rue C fictive','Appartement',42,'Vacant')])
        conn.executemany('INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,archive,date_entree_bail,loyer_hc_bail,charges_bail) VALUES(?,?,?,?,0,?,?,?)',
                         [('PV-CAM','PV-A','Camille Fictive','Actif','2026-01-01',82000,9000),
                          ('PV-ALEX','PV-B','Alex Fictif','Actif','2026-01-01',98000,10000),
                          ('PV-SORTI','PV-C','Ancien Occupant','Sorti','2025-01-01',50000,0)])
    return app_test, db_test, tmp_path

def page(client, url='/portefeuille'):
    response=client.get(url)
    assert response.status_code == 200
    return BeautifulSoup(response.data, 'html.parser')

def test_societes_et_vacant_sans_ancien_locataire(portefeuille):
    client, _, _=portefeuille
    tous=page(client)
    assert len(tous.select('article[data-bien]')) == 3
    horizon=page(client,'/portefeuille?id_societe=PV-H')
    assert [a['data-bien'] for a in horizon.select('article[data-bien]')] == ['PV-A','PV-B']
    rives=page(client,'/portefeuille?id_societe=PV-R')
    assert [a['data-bien'] for a in rives.select('article[data-bien]')] == ['PV-C']
    assert 'Aucun locataire actif' in rives.get_text()
    assert 'Ancien Occupant' not in rives.get_text()
    assert 'Camille Fictive' not in rives.get_text()
    assert client.get('/portefeuille?id_societe=INCONNUE').status_code == 404

def test_liens_natifs_et_retour_societe(portefeuille):
    client, _, _=portefeuille
    soup=page(client,'/portefeuille?id_societe=PV-H')
    carte=soup.select_one('article[data-bien="PV-A"]')
    assert '910,00' in carte.get_text()
    for selector, chemin in [('.pat-ouvrir','/portefeuille/biens/PV-A'),('.pat-tenant-link','/portefeuille/locataires/PV-CAM')]:
        lien=carte.select_one(selector)['href']
        assert urlsplit(lien).path == chemin
        assert parse_qs(urlsplit(lien).query)['id_societe'] == ['PV-H']
        fiche=page(client,lien)
        retour=fiche.select_one('[data-testid="retour-portefeuille"]')['href']
        assert parse_qs(urlsplit(retour).query)['id_societe'] == ['PV-H']
        assert len(page(client,retour).select('article[data-bien]')) == 2

@pytest.mark.parametrize('extension',['jpg','bmp'])
def test_photo_existante_absente_archivee_ou_fichier_disparu(portefeuille, extension, monkeypatch):
    client, db, tmp=portefeuille
    import routes.biens as routes_biens
    monkeypatch.setattr(routes_biens, 'UPLOAD_DIR_PHOTOS', str(tmp))
    image=tmp/('photo.'+extension)

    image.write_bytes(b'photo-fictive-locale')
    with sqlite3.connect(db) as conn:
        conn.execute('INSERT INTO photos_bien(id_bien,nom_fichier,chemin_fichier,archive,date_prise) VALUES(?,?,?,0,?)',('PV-A',image.name,str(image),'2026-01-01'))
        conn.execute('INSERT INTO photos_bien(id_bien,nom_fichier,chemin_fichier,archive,date_prise) VALUES(?,?,?,0,?)',('PV-A','perdue.jpg',str(tmp/'perdue.jpg'),'2026-09-01'))
        conn.execute('INSERT INTO photos_bien(id_bien,nom_fichier,chemin_fichier,archive) VALUES(?,?,?,1)',('PV-C',image.name,str(image)))
        conn.execute('INSERT INTO photos_bien(id_bien,nom_fichier,chemin_fichier,archive) VALUES(?,?,?,0)',('PV-B','perdue.jpg',str(tmp/'perdue.jpg')))
        conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,type_lot,surface_m2,statut_bien,archive) VALUES('PV-D','PV-R','Rue D fictive','',20,'Vacant',0)")
    soup=page(client)
    photo=soup.select_one('article[data-bien="PV-A"] img')
    assert photo is not None
    assert client.get(photo['src']).data == image.read_bytes()
    for ident in ('PV-B','PV-C'):
        assert [urlsplit(i['src']).path for i in soup.select(f'article[data-bien="{ident}"] img')] == ['/static/img/biens/appartement.jpg']
    assert soup.select_one('article[data-bien="PV-D"] img') is None
    assert 'Aucune photo disponible' in soup.select_one('article[data-bien="PV-D"]').get_text()

def test_dossiers_multiples_ne_sont_pas_sommes(portefeuille):
    client, db, _=portefeuille
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,archive,loyer_hc_bail,charges_bail) VALUES('PV-AUTRE','PV-A','Autre Fictif','Actif',0,20000,5000)")
    carte=page(client,'/portefeuille?id_societe=PV-H').select_one('article[data-bien="PV-A"]')
    assert len(carte.select('.pat-tenant-link')) == 2
    assert carte.select_one('.pat-money') is None
    assert '2 dossiers actifs' in carte.get_text()
