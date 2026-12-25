"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import urlsplit, parse_qs

import pytest
from tests.test_portefeuille_visuel import portefeuille, page


def test_historique_archive_reaffecte_versions_et_lacunes(portefeuille):
    client, db, _ = portefeuille
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,archive) VALUES('CF-PAUL','PV-C','Paul Ancien','Sorti',1)")
        for _ in range(2):
            conn.execute("INSERT INTO historique_occupation(id_bien,id_locataire,date_debut,date_fin) VALUES('PV-A','CF-PAUL','2020-01-01','2023-12-31')")
        conn.execute("INSERT INTO historique_occupation(id_bien,id_locataire,date_debut,date_fin) VALUES('PV-C','PV-SORTI','2024-01-01','2025-12-31')")
        for version in (1,2):
            conn.execute("INSERT INTO baux(id_locataire,version,date_debut,date_fin,statut) VALUES('CF-PAUL',?,'2020-01-01','2023-12-31','Archivé')",(version,))
        avant=list(conn.iterdump())
    soup=page(client,'/portefeuille/biens/PV-A?rubrique=locataire&id_societe=PV-H')
    historique=soup.select_one('[data-testid=historique-occupants]')
    assert historique.get_text().count('Paul Ancien')==1
    assert '01/01/2020' in historique.get_text() and '31/12/2023' in historique.get_text()
    assert 'archivé' in historique.get_text() and 'autre bien' in historique.get_text()
    assert not historique.select('a')
    assert 'Camille Fictive' in soup.get_text()
    assert soup.select_one('.un-espaces [aria-current=page]').get_text(strip=True)=='Patrimoine'
    vacant=page(client,'/portefeuille/biens/PV-C?rubrique=locataire&id_societe=PV-R')
    assert 'Aucun locataire actif' in vacant.get_text()
    assert 'Ancien Occupant' in vacant.select_one('[data-testid=historique-occupants]').get_text()
    assert 'Dossiers liés · dates d’occupation non renseignées' in vacant.get_text()
    assert client.get('/portefeuille/biens/PV-A?rubrique=locataire&id_societe=PV-R').status_code==404
    with sqlite3.connect(db) as conn:
        assert list(conn.iterdump())==avant


@pytest.fixture
def pieces(portefeuille, monkeypatch):
    client, db, tmp=portefeuille
    import routes.documents as routes_documents
    depot=tmp/'uploads'; depot.mkdir()
    monkeypatch.setattr(routes_documents,'UPLOAD_DIR',str(depot))
    monkeypatch.setattr(routes_documents,'_repertoires_autorises_niveau3',lambda:[str(depot.resolve())])
    (depot/'image.dat').write_bytes(b'\x89PNG\r\n\x1a\n'+b'fixture-image')
    (depot/'texte.html').write_text('<script>alert(1)</script>',encoding='utf8')
    (tmp/'hors.pdf').write_bytes(b'%PDF-1.7\nfixture')
    with sqlite3.connect(db) as conn:
        for cle,bien,nom,chemin in [('CF-IMG','PV-A','Titre PDF sans extension','image.dat'),
                                  ('CF-TXT','PV-A','Contrat.pdf','texte.html'),
                                  ('CF-ABS','PV-A','Absent.pdf','absent.pdf'),
                                  ('CF-HORS','PV-A','Hors.pdf','../hors.pdf'),
                                  ('CF-AUTRE','PV-C','Autre société','image.dat')]:
            conn.execute("INSERT INTO documents(id_document,type_entite,id_entite,type_document,nom_fichier,nom_affiche,chemin_fichier,archive) VALUES(?,'bien',?,'Autre',?,?,?,0)",(cle,bien,nom,nom,chemin))
        conn.execute("INSERT INTO document_biens(id_document,id_bien) VALUES('CF-IMG','PV-B')")
        conn.execute("INSERT INTO documents(id_document,type_entite,id_entite,type_document,nom_fichier,archive) VALUES('CF-PERS','locataire','PV-CAM','Bail','Personnel',0)")
        conn.execute("INSERT INTO documents_locataire(id_locataire,categorie,nom_fichier,chemin_fichier,archive) VALUES('PV-CAM','Assurance habitation','Document personnel ancien','image.dat',0)")
    return client,db


def test_documents_apercu_bien_et_onglet_format_fichier_et_retour(pieces):
    client, db=pieces
    with sqlite3.connect(db) as conn:
        avant=list(conn.iterdump())
    for rubrique in ('apercu','documents'):
        soup=page(client,f'/portefeuille/biens/PV-A?id_societe=PV-H&rubrique={rubrique}')
        assert 'Titre PDF sans extension' in soup.select_one('[data-testid=documents-dossier]').get_text()
        assert 'Personnel' not in soup.select_one('[data-testid=documents-dossier]').get_text()
        lien=next(a['href'] for a in soup.select('[data-testid=documents-dossier] a') if 'selection_document=CF-IMG' in a['href'])
        selection=page(client,lien)
        image=selection.select_one('#document-apercu img')
        assert image is not None
        reponse=client.get(image['src'])
        assert reponse.status_code==200 and reponse.mimetype=='image/png'
        assert reponse.headers['X-Content-Type-Options']=='nosniff'
        fermeture=selection.select_one('#document-apercu .pat-top a')['href']
        assert parse_qs(urlsplit(fermeture).query)['id_societe']==['PV-H']
        assert parse_qs(urlsplit(fermeture).query)['rubrique']==[rubrique]

    assert client.get('/portefeuille/biens/PV-B?rubrique=documents&selection_document=CF-IMG').status_code==200
    personne=page(client,'/portefeuille/locataires/PV-CAM?rubrique=documents&id_societe=PV-H')
    lien=next(a['href'] for a in personne.select('[data-testid=documents-dossier] a') if 'selection_document=DL-' in a['href'])
    doc_personne=page(client,lien).select_one('#document-apercu img')
    assert client.get(doc_personne['src']).mimetype=='image/png'
    with sqlite3.connect(db) as conn:
        assert list(conn.iterdump())==avant


def test_documents_absents_actifs_etrangers_et_chemins_bornes(pieces):
    client,_=pieces
    for identifiant in ('CF-ABS','CF-HORS'):
        soup=page(client,'/portefeuille/biens/PV-A?rubrique=documents&selection_document='+identifiant)
        preview=soup.select_one('#document-apercu')
        assert 'Fichier absent ou hors' in preview.get_text()
        assert not preview.select('img,object')
    soup=page(client,'/portefeuille/biens/PV-A?rubrique=documents&selection_document=CF-TXT')
    preview=soup.select_one('#document-apercu')
    assert not preview.select('img,object,script')
    telechargement=next(a['href'] for a in preview.select('a') if 'telecharger=1' in a['href'])
    reponse=client.get(telechargement)
    assert reponse.mimetype=='application/octet-stream'
    assert 'attachment' in reponse.headers['Content-Disposition']
    from services.navigation_unifiee import signer_retour
    with client.application.test_request_context('/'):
        assert signer_retour('/portefeuille/documents/CF-IMG/fichier?id_bien=PV-A') == ''
    for url in ('/portefeuille/biens/PV-A?rubrique=documents&selection_document=CF-AUTRE',
                '/portefeuille/documents/CF-AUTRE/fichier?id_bien=PV-A&id_societe=PV-H',
                '/portefeuille/documents/CF-IMG/fichier?id_bien=PV-A&id_societe=PV-R',
                '/portefeuille/documents/CF-HORS/fichier?id_bien=PV-A',
                '/portefeuille/documents/CF-PERS/fichier?id_bien=PV-A'):
        assert client.get(url).status_code==404
