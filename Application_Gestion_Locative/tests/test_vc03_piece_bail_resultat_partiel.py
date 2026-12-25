"""Documentation retirée de la version publique."""
import base64
import hashlib
import io
import json
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from bs4 import BeautifulSoup

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import refs, form

PIECE = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/ZCkAAAAASUVORK5CYII=')
URL = '/locataires/ui_loc_complete/modifier'

@pytest.fixture(autouse=True)
def isolation_csrf(app_test, db_test, _fichiers_isoles, tmp_path, monkeypatch):
    import routes.locataires as route
    import helpers
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    monkeypatch.setattr(route, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    assert Path(route.__file__).resolve() == Path(__file__).resolve().parents[1] / 'routes' / 'locataires.py'

def donnees(client, interne=True, url=URL):
    response = client.get(url, query_string={'carte_interne': '1'} if interne else {})
    assert response.status_code == 200
    data = form(response.get_data(as_text=True), 'email_contact')['data']
    data['email_contact'] = 'piece-corrigee@example.invalid'
    return data

def photo(nom):
    return io.BytesIO(PIECE), nom

def etat(path):
    with sqlite3.connect(path) as db:
        return {table: db.execute('SELECT * FROM "' + table.replace('"', '""') + '"').fetchall()
                for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()}

def dump(path):
    with sqlite3.connect(path) as db:
        return '\n'.join(db.iterdump())

def bail_existant(tmp_path):
    from db.documents import ajouter_document_enrichi
    fichier = tmp_path / 'uploads' / 'BAIL_EXISTANT.png'
    fichier.write_bytes(PIECE)
    ajouter_document_enrichi(
        'VC03-BAIL-EXISTANT', type_document='bail', nom_fichier=fichier.name,
        nom_affiche=fichier.name, chemin_fichier=fichier.name, chemin_fichier_absolu=str(fichier),
        statut='Valide', biens_lies=[('ui_bien_complete', 'direct')], locataires_lies=['ui_loc_complete'])
    return fichier

def controle_partiel(response, interne, nom_piece, id_locataire='ui_loc_complete', creation=False):
    assert response.status_code == 500, [a.get_text(' ', strip=True) for a in BeautifulSoup(response.get_data(as_text=True), 'html.parser').select('.alert')]
    assert not response.headers.get('Location')
    if interne:
        payload = response.get_json()
        assert 'carte_refus' not in payload
        contrat = payload['carte_verification']
        assert contrat['etat'] == 'a_verifier'
        assert contrat['formulaire'] == ('locataires_form:1::dossier' if creation else f'locataires_form:1:{id_locataire}:dossier')
        assert contrat['action'] == ('/locataires/ajouter' if creation else f'/locataires/{id_locataire}/modifier')
        message, lien = contrat['message'], contrat['verification']['url']
    else:
        body = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
        message = body.get_text(' ', strip=True)
        lien = body.select_one('a.btn-outline-primary')['href']
        assert not body.select('[data-carte-etat-saisie="refus"]')
    assert nom_piece in message and 'Un bail valide existe deja' in message
    assert 'La fiche locataire' in message and 'est enregistrée' in message
    assert 'Ne renvoyez pas' in message
    assert 'Vérifiez le format' not in message and 'Locataire mis à jour.' not in message
    assert urlsplit(lien).path == f'/locataires/{id_locataire}/modifier'
    assert urlsplit(lien).fragment == 'accordion-documents-niveau3'
    return message, lien

@pytest.mark.parametrize('interne', [True, False])
def test_second_bail_refuse_fiche_enregistree_sans_faux_succes(app_test, db_test, refs, tmp_path, interne):
    existant = bail_existant(tmp_path)
    data = donnees(app_test, interne)
    data['doc_bail'] = photo('SECOND_BAIL_FICTIF.png')

    from db.loyers import recaler_chaine_locataire
    with sqlite3.connect(db_test) as db:
        db.row_factory = sqlite3.Row
        recaler_chaine_locataire('ui_loc_complete', db, cause='mise en état du semis')
    avant, dump_avant = etat(db_test), dump(db_test)
    response = app_test.post(URL, data=data)
    message, lien = controle_partiel(response, interne, 'SECOND_BAIL_FICTIF.png')
    apres = etat(db_test)

    changements = {table for table in avant if avant[table] != apres[table]}
    assert changements == {'locataires', 'journal_audit'}, changements
    for table in ('documents', 'document_biens', 'document_locataires', 'baux'):
        assert apres[table] == avant[table]
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT email_contact FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone()[0] == data['email_contact']
        assert db.execute("SELECT depot_garantie,nb_mois_dg FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone() == (70000, 1)
        cols = [d[1] for d in db.execute('PRAGMA table_info(locataires)')]
    pos = cols.index('id_locataire')
    assert [r for r in apres['locataires'] if r[pos] != 'ui_loc_complete'] == [r for r in avant['locataires'] if r[pos] != 'ui_loc_complete']
    assert existant.read_bytes() == PIECE
    assert sorted(p.name for p in (tmp_path / 'uploads').rglob('*') if p.is_file()) == ['BAIL_EXISTANT.png']
    consultation = app_test.get(lien)
    assert consultation.status_code == 200
    assert 'BAIL_EXISTANT.png' in consultation.get_data(as_text=True)
    assert etat(db_test) == apres
    with app_test.session_transaction() as session:
        assert not any(category == 'success' and 'Locataire' in texte for category, texte in session.get('_flashes', []))
    (tmp_path / 'avant.sql').write_text(dump_avant, encoding='utf-8')
    (tmp_path / 'apres.sql').write_text(dump(db_test), encoding='utf-8')
    (tmp_path / 'contrat.json').write_text(json.dumps(response.get_json() if interne else {'message': message, 'lien': lien}, ensure_ascii=False, indent=2), encoding='utf-8')
    (tmp_path / 'octets.json').write_text(json.dumps({'piece_soumise': len(PIECE), 'sha256': hashlib.sha256(PIECE).hexdigest(), 'second_fichier_ecrit': False}), encoding='utf-8')

@pytest.mark.parametrize('interne', [True, False])
@pytest.mark.parametrize('avec_piece', [True, False])
def test_enregistrement_nominal_avec_ou_sans_piece(app_test, db_test, refs, tmp_path, interne, avec_piece):
    data = donnees(app_test, interne)
    if avec_piece:
        data['doc_bail'] = photo('BAIL_AUTORISE.png')
    avant = etat(db_test)
    response = app_test.post(URL, data=data)
    assert response.status_code == 302
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT email_contact FROM locataires WHERE id_locataire='ui_loc_complete'").fetchone()[0] == data['email_contact']
        docs = db.execute("SELECT id_document,chemin_fichier_absolu FROM documents WHERE nom_fichier='BAIL_AUTORISE.png'").fetchall()
        assert len(docs) == int(avec_piece)
        if avec_piece:
            assert Path(docs[0][1]).read_bytes() == PIECE
            assert db.execute('SELECT id_locataire FROM document_locataires WHERE id_document=?', (docs[0][0],)).fetchall() == [('ui_loc_complete',)]
    assert etat(db_test)['baux'] == avant['baux']

def test_plusieurs_pieces_bilan_explicite_sans_second_bail(app_test, db_test, refs, tmp_path):
    data = donnees(app_test)
    data['doc_bail'] = [photo('PREMIER_BAIL.png'), photo('SECOND_BAIL.png')]
    response = app_test.post(URL, data=data)
    message, _ = controle_partiel(response, True, 'SECOND_BAIL.png')
    assert 'Pièces enregistrées : PREMIER_BAIL.png.' in message
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT nom_fichier FROM documents WHERE type_document='bail'").fetchall() == [('PREMIER_BAIL.png',)]
    assert sorted(p.name for p in (tmp_path / 'uploads').rglob('*') if p.is_file()) == ['PREMIER_BAIL.png']

def test_creation_avec_bilan_partiel_cible_nouvelle_fiche(app_test, db_test, refs, tmp_path):
    data = donnees(app_test, url='/locataires/ajouter')
    data.update(id_locataire='VC03-NOUVEAU-PIECE', identite_complete='Fictif Piece Creation',
                id_bien_affecte='ui_bien_complete', statut_locataire='Sorti', type_charges='Provision',
                date_entree_bail='2017-01-01', date_expiration_bail='2020-01-01',
                loyer_hc_bail='700', charges_bail='80', nb_mois_dg='1',
                doc_bail=[photo('CREATION_PREMIER.png'), photo('CREATION_SECOND.png')])
    response = app_test.post('/locataires/ajouter', data=data)
    controle_partiel(response, True, 'CREATION_SECOND.png', 'VC03-NOUVEAU-PIECE', creation=True)
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT COUNT(*) FROM locataires WHERE id_locataire='VC03-NOUVEAU-PIECE'").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM document_locataires WHERE id_locataire='VC03-NOUVEAU-PIECE'").fetchone()[0] == 1

def test_erreur_apres_document_committe_reste_a_verifier(app_test, db_test, refs, tmp_path, monkeypatch):
    import routes.locataires as route
    ajouter = route.ajouter_document_enrichi
    def panne_apres(*args, **kwargs):
        ajouter(*args, **kwargs)
        raise sqlite3.OperationalError('Erreur fictive après commit du document')
    monkeypatch.setattr(route, 'ajouter_document_enrichi', panne_apres)
    data = donnees(app_test)
    data['doc_bail'] = photo('DOCUMENT_COMMITTE.png')
    response = app_test.post(URL, data=data)
    assert response.status_code == 500 and not response.headers.get('Location')
    contrat = response.get_json()['carte_verification']
    assert contrat['etat'] == 'a_verifier'
    assert 'DOCUMENT_COMMITTE.png' in contrat['message']
    assert 'résultat à vérifier' in contrat['message'] and 'non enregistrée' not in contrat['message']
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT COUNT(*) FROM documents WHERE nom_fichier='DOCUMENT_COMMITTE.png'").fetchone()[0] == 1

def test_validation_avant_ecriture_garde_refus_certain(app_test, db_test, refs, tmp_path):
    data = donnees(app_test)
    data.update(email_contact='invalide', doc_bail=photo('AVANT_ECRITURE.png'))
    avant = dump(db_test)
    response = app_test.post(URL, data=data)
    assert response.status_code == 200
    assert BeautifulSoup(response.get_data(as_text=True), 'html.parser').select_one('#formLocataireEdit')['data-carte-etat-saisie'] == 'refus'
    assert dump(db_test) == avant
    assert not list((tmp_path / 'uploads').rglob('*.*'))
