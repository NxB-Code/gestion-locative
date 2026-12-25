"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import urlsplit, parse_qs, urlencode

from tests.test_portefeuille_visuel import portefeuille, page


def test_fiches_exactes_et_bail_absent_sans_materialisation(portefeuille):
    client, db, _ = portefeuille
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE locataires SET date_expiration_bail='2032-01-01' WHERE id_locataire='PV-CAM'")
        avant = conn.execute('SELECT COUNT(*) FROM baux').fetchone()[0]
    fiche = page(client, '/portefeuille/locataires/PV-CAM?id_societe=PV-H')
    assert fiche.select_one('.pat-banner h1').get_text() == 'Camille Fictive'
    assert 'Aucun bail enregistré' in fiche.get_text()
    with sqlite3.connect(db) as conn:
        assert conn.execute('SELECT COUNT(*) FROM baux').fetchone()[0] == avant
    assert client.get('/portefeuille/locataires/PV-CAM?id_societe=PV-R').status_code == 404
    assert client.get('/portefeuille/biens/PV-A?id_societe=PV-R').status_code == 404
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE locataires SET archive=1 WHERE id_locataire='PV-CAM'")
    assert client.get('/portefeuille/locataires/PV-CAM').status_code == 404


def test_vacant_inactif_multiple_et_bail_reel(portefeuille):
    client, db, _ = portefeuille
    vacant = page(client, '/portefeuille/biens/PV-C?rubrique=locataire')
    assert 'Aucun locataire actif' in vacant.get_text()
    ancien = page(client, '/portefeuille/locataires/PV-SORTI')
    assert 'Sorti' in ancien.get_text()
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,archive) VALUES('PV-2','PV-A','Second Fictif','Actif',0)")
        conn.execute("INSERT INTO baux(id_locataire,version,type_bail,statut,date_debut,date_fin) VALUES('PV-CAM',1,'Nouveau','En cours','2026-02-01','2032-01-31')")
    plusieurs = page(client, '/portefeuille/biens/PV-A?rubrique=locataire')
    assert 'Camille Fictive' in plusieurs.get_text() and 'Second Fictif' in plusieurs.get_text()
    personne = page(client, '/portefeuille/locataires/PV-CAM')
    assert 'En cours' in personne.get_text() and '01/02/2026' in personne.get_text()


def test_solde_ouverture_et_flux_ne_sont_pas_loyer_contractuel(portefeuille):
    client, db, _ = portefeuille
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE locataires SET solde_ouverture=12345 WHERE id_locataire='PV-CAM'")
    fiche = page(client, '/portefeuille/locataires/PV-CAM?rubrique=loyers')
    assert '123,45' in fiche.get_text()
    assert 'Aucun flux dans cette période' in fiche.get_text()
    assert '910,00' not in fiche.select_one('.pat-ledger').get_text()


def test_documents_directs_nn_dl_et_absence_fuite(portefeuille):
    client, db, _ = portefeuille
    with sqlite3.connect(db) as conn:
        conn.executemany('INSERT INTO documents(id_document,type_entite,id_entite,type_document,nom_fichier,archive) VALUES(?,?,?,?,?,?)',[
            ('PV-D-B','bien','PV-A','PNO','Bien exclusif',None),
            ('PV-D-L','locataire','PV-CAM','Bail','Personne exclusive',0),
            ('PV-D-A','bien','PV-C','DPE','Autre société',0)])
        conn.execute("INSERT INTO document_biens(id_document,id_bien,type_lien) VALUES('PV-D-B','PV-A','direct')")
        conn.execute("INSERT INTO document_locataires(id_document,id_locataire) VALUES('PV-D-L','PV-CAM')")
        conn.execute("INSERT INTO documents_locataire(id_locataire,categorie,nom_fichier,chemin_fichier,archive) VALUES('PV-CAM','Assurance habitation','Legacy personnel','personne.pdf',0)")
    bien = page(client, '/portefeuille/biens/PV-A?rubrique=documents')
    assert bien.get_text().count('Bien exclusif') == 1
    assert 'Personne exclusive' not in bien.get_text() and 'Autre société' not in bien.get_text()
    personne = page(client, '/portefeuille/locataires/PV-CAM?rubrique=documents')
    assert personne.get_text().count('Personne exclusive') == 1
    assert 'Legacy personnel' in personne.get_text() and 'Bien exclusif' not in personne.get_text()
    assert any('selection_document=DL-' in a.get('href','') for a in personne.select('a'))


def test_retour_edition_garde_rubrique_periode_tri_page_locale(portefeuille):
    client, _, _ = portefeuille
    params = {'origine':'portefeuille','portefeuille_type':'locataire','portefeuille_id':'PV-CAM',
              'portefeuille_societe':'PV-H','portefeuille_rubrique':'loyers',
              'portefeuille_mois_debut':'2026-01','portefeuille_mois_fin':'2026-09',
              'portefeuille_tri':'total_appele','portefeuille_ordre':'ASC','portefeuille_page':'2'}
    fiche = page(client, '/locataires/PV-CAM/modifier?' + urlencode(params))
    retour=fiche.select_one('[data-testid="retour-portefeuille"]')['href']
    assert urlsplit(retour).path == '/portefeuille/locataires/PV-CAM'
    args=parse_qs(urlsplit(retour).query)
    assert {k:args[k][0] for k in ('mois_debut','mois_fin','tri','ordre','page')} == {'mois_debut':'2026-01','mois_fin':'2026-09','tri':'total_appele','ordre':'ASC','page':'2'}
