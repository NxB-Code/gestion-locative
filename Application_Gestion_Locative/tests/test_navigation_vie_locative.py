"""Documentation retirée de la version publique."""
import io
import sqlite3
from urllib.parse import urlsplit, parse_qs

import pytest
from bs4 import BeautifulSoup
from tests.test_vc06b_maintenance import maintenance
from tests.test_vc02_operations_contextuelles import form_data

def _saisie(client, path, values, selector='form[data-nav-formulaire]'):
    page = client.get(path)
    assert page.status_code == 200
    form = BeautifulSoup(page.text, 'html.parser').select_one(selector)
    assert form is not None
    data = form_data(page.text, selector)
    data.update(values)
    data['nav_formulaire'] = form['data-nav-formulaire']
    return client.post(form.get('action') or path, data=data, headers={
        'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'qa-vie-1'})

@pytest.mark.parametrize('family,values', [
    ('travaux', {'id_bien': 'M-B1', 'description': 'Fictif', 'montant_ttc': 'abc'}),
    ('sinistres', {'id_bien': 'M-B1', 'nature': 'Dégât des eaux', 'montant_estime': 'abc'}),
    ('artisans', {'nom': ''}),
])
def test_refus_explicite_sans_ecriture(maintenance, family, values):
    client, db, _ = maintenance
    with sqlite3.connect(db) as conn:
        avant = conn.execute(f'SELECT COUNT(*) FROM {family}').fetchone()[0]
    response = _saisie(client, f'/{family}/ajouter', values)
    assert response.status_code == 422
    assert response.json['etat'] == 'refus'
    assert response.json['requete'] == 'qa-vie-1'
    with sqlite3.connect(db) as conn:
        assert conn.execute(f'SELECT COUNT(*) FROM {family}').fetchone()[0] == avant

def test_travaux_succes_conserve_origine_signee_sans_changer_cible(maintenance):
    client, db, _ = maintenance
    from services.navigation_unifiee import signer_retour
    with client.application.test_request_context('/travaux'):
        token = signer_retour('/travaux?bien=M-B2&statut=En+cours&page=2')
    response = _saisie(client, '/travaux/ajouter?nav_retour=' + token,
                       {'id_bien': 'M-B1', 'description': 'Cible explicite', 'montant_ttc': '120'})
    assert response.status_code == 200
    assert response.json['etat'] == 'succes'
    assert response.json['destination'] == '/travaux?bien=M-B2&statut=En+cours&page=2'
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT id_bien FROM travaux WHERE description='Cible explicite'").fetchone()[0] == 'M-B1'

def test_travaux_effet_possible_ne_devient_pas_succes(maintenance, monkeypatch):
    client, _, _ = maintenance
    from routes import travaux
    def indisponible(*args, **kwargs):
        raise sqlite3.OperationalError('Échec fictif')
    monkeypatch.setattr(travaux, 'execute', indisponible)
    response = _saisie(client, '/travaux/ajouter',
                       {'id_bien': 'M-B1', 'description': 'Fictif', 'montant_ttc': '120'})
    assert response.status_code == 500
    assert response.json['etat'] == 'a_verifier'
    assert response.json['destination'] == '/travaux'

def test_edl_piece_et_dossier_refuses_avant_effet(maintenance):
    client, db, _ = maintenance
    with sqlite3.connect(db) as conn:
        avant = conn.execute('SELECT COUNT(*) FROM etats_lieux').fetchone()[0]
    response = _saisie(client, '/bien/M-B1/edl/nouveau',
                       {'id_locataire': 'M-L2', 'type_edl': 'Entree', 'date_edl': '2026-09-09',
                        'fichier_edl': (io.BytesIO(b'%PDF-fictif'), 'piece.pdf')})
    assert response.status_code == 422
    assert response.json['etat'] == 'refus'
    with sqlite3.connect(db) as conn:
        assert conn.execute('SELECT COUNT(*) FROM etats_lieux').fetchone()[0] == avant

def test_edl_confirmation_reste_une_etape_explicite(maintenance):
    client, _, edl_id = maintenance
    page = client.get(f'/edl/{edl_id}')
    soup = BeautifulSoup(page.text, 'html.parser')
    sauvegarde = soup.select_one('form[data-nav-formulaire]')
    confirmation = soup.select_one('#formValiderEdl')
    assert sauvegarde and confirmation
    assert not confirmation.has_attr('data-nav-formulaire')
    response = client.post(confirmation['action'], data=form_data(page.text, '#formValiderEdl'))
    assert response.status_code == 200
    assert 'force' in response.text and 'non renseigné' in response.text.lower()

def test_bail_brouillon_refus_et_succes_sur_versions(maintenance):
    client, db, _ = maintenance
    with sqlite3.connect(db) as conn:
        cursor = conn.execute("INSERT INTO baux(id_locataire,version,statut,date_debut) VALUES ('M-L3',1,'Brouillon','2026-09-01')")
        bail = cursor.lastrowid
    url = f'/bail/{bail}/modifier'
    refusal = _saisie(client, url, {'date_debut': '2026-09-10', 'date_fin': '2026-09-01'})
    assert refusal.status_code == 422 and refusal.json['etat'] == 'refus'
    success = _saisie(client, url, {'date_debut': '2026-09-10', 'date_fin': '2027-09-10'})
    assert success.status_code == 200 and success.json['etat'] == 'succes'
    assert success.json['destination'] == '/locataire/M-L3/baux'

def test_import_bail_piece_puis_refus_metier_est_incertain(maintenance, monkeypatch):
    client, _, _ = maintenance
    from routes import baux
    monkeypatch.setattr(baux, 'save_uploaded_file', lambda *a, **kw: ('piece.pdf', 'fictif/piece.pdf'))
    def refuser(*args, **kwargs):
        raise ValueError('Refus fictif après dépôt')
    monkeypatch.setattr(baux, 'importer_bail_ancien', refuser)
    response = _saisie(client, '/locataire/M-L3/baux/importer',
                       {'date_debut': '2026-09-01', 'fichier_bail': (io.BytesIO(b'%PDF-fictif'), 'piece.pdf')})
    assert response.status_code == 500
    assert response.json['etat'] == 'a_verifier'
    assert response.json['destination'] == '/locataire/M-L3/baux'

def test_navigation_ne_contourne_pas_csrf(maintenance):
    from app import MESSAGE_PAGE_PERIMEE
    client, _, _ = maintenance
    response = client.post('/travaux/ajouter', data={'description': 'Fictif'},
                           headers={'X-Navigation-Unifiee': '1'})

    assert response.status_code == 422 and response.json['etat'] == 'refus'
    assert response.json['messages'] == [MESSAGE_PAGE_PERIMEE]

@pytest.mark.parametrize('family', ['gestionnaires', 'syndics', 'fournisseurs'])
def test_intervenants_refus_puis_creation_confirmee(maintenance, family):
    client, db, _ = maintenance
    refusal = _saisie(client, f'/{family}/ajouter', {'nom': ''})
    assert refusal.status_code == 422 and refusal.json['etat'] == 'refus'
    success = _saisie(client, f'/{family}/ajouter', {'nom': 'Intervenant fictif A'})
    assert success.status_code == 200 and success.json['etat'] == 'succes'
    assert success.json['destination'] == '/' + family
    with sqlite3.connect(db) as conn:
        assert conn.execute(f"SELECT COUNT(*) FROM {family} WHERE nom='Intervenant fictif A'").fetchone()[0] == 1

def test_revision_manuelle_refuse_sans_dossier(maintenance):
    client, _, _ = maintenance
    response = _saisie(client, '/revision/manuelle', {'id_locataire': ''}, '#formManuel')
    assert response.status_code == 422 and response.json['etat'] == 'refus'

@pytest.mark.parametrize('doublon', [False, True])
def test_regularisation_reponse_pre_effet_transporte_confirmation_et_saisie(
        app_test, db_test, monkeypatch, doublon):
    from tests.test_regularisation_ajouter_rouvrir import (
        _seed_base, _seed_regularisation_complete, ID_LOCATAIRE, ANNEE,
    )
    from routes.locatif import regularisations
    _seed_base(db_test)
    if doublon:
        _seed_regularisation_complete(db_test)
    def aucun_depot(*args, **kwargs):
        raise AssertionError('Une confirmation/refus préalable ne doit pas déposer la pièce')
    monkeypatch.setattr(regularisations, 'save_uploaded_file', aucun_depot)
    with sqlite3.connect(db_test) as conn:
        avant = conn.execute('SELECT * FROM regularisations_charges').fetchall()
    response = app_test.post('/regularisation/ajouter', data={
        'id_locataire': ID_LOCATAIRE, 'annee': str(ANNEE) if doublon else '1800',
        'statut': 'A régulariser', 'charges_appelees': '999', 'charges_reelles': '888',
        'decompte_syndic_fichier': (io.BytesIO(b'%PDF-pre-effet-fictif'), 'preuve-unique.pdf'),
        'nav_formulaire': 'regularisation-charges',
    }, headers={'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'qa-reg-1'})
    assert response.status_code == (200 if doublon else 422)
    assert response.json['etat'] == ('confirmation' if doublon else 'refus')
    assert response.json['formulaire'] == 'regularisation-charges'
    soup = BeautifulSoup(response.json['formulaire_html'], 'html.parser')
    form = soup.select_one('form[data-nav-formulaire="regularisation-charges"]')
    assert form is not None and form.select_one('input[type=file]')
    if doublon:
        assert form.select_one('[data-carte-confirmation] [name=confirmer_ecrasement]')
        lien = form.select_one('[data-carte-confirmation] a[href]')
        assert lien['href'] == f'/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}'
        assert lien['target'] == '_blank' and 'noopener' in lien['rel']
        message = next(m for m in response.json['messages'] if 'existe déjà pour ce locataire' in m)
        assert '<' not in message and 'href=' not in message
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT * FROM regularisations_charges').fetchall() == avant

def test_regularisation_succes_retrouve_rapprochement_et_annee(app_test, db_test):
    from tests.test_regularisation_ajouter_rouvrir import _seed_base, ID_LOCATAIRE, ANNEE
    from services.navigation_unifiee import signer_retour, lire_retour
    _seed_base(db_test)
    with app_test.application.test_request_context('/regularisation'):
        token = signer_retour(f'/regularisation?annee={ANNEE}&page=2')
    response = app_test.post('/regularisation/ajouter', data={
        'id_locataire': ID_LOCATAIRE, 'annee': str(ANNEE),
        'statut': 'A régulariser', 'charges_appelees': '1200', 'charges_reelles': '888',
        'nav_formulaire': 'regularisation-charges', 'nav_retour': token,
    }, headers={'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'qa-reg-succes'})
    assert response.status_code == 200 and response.json['etat'] == 'succes'
    destination = urlsplit(response.json['destination'])
    assert destination.path == f'/regularisation/REG-{ANNEE}-{ID_LOCATAIRE}/rapprochement'
    with app_test.application.test_request_context('/regularisation'):
        assert lire_retour(parse_qs(destination.query)['nav_retour'][0]) == f'/regularisation?annee={ANNEE}&page=2'
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT annee, id_locataire FROM regularisations_charges').fetchall() == [(ANNEE, ID_LOCATAIRE)]

@pytest.mark.parametrize('notes,attendu', [
    ('identiques', 'le texte restera identique'),
    ('', 'le texte existant sera effacé'),
    ('Texte nouvellement saisi', 'le texte saisi dans le formulaire remplacera le texte existant'),
])
def test_regularisation_confirmation_annonce_effet_reel_des_notes(app_test, db_test, notes, attendu):
    from tests.test_regularisation_ajouter_rouvrir import (
        _seed_base, _seed_regularisation_complete, ID_LOCATAIRE, ANNEE, NOTES, DATE_REG,
    )
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)
    response = app_test.post('/regularisation/ajouter', data={
        'id_locataire': ID_LOCATAIRE, 'annee': str(ANNEE),
        'charges_appelees': '1200', 'charges_reelles': '888',
        'notes': NOTES if notes == 'identiques' else notes,
        'date_reg': DATE_REG,
        'nav_formulaire': 'regularisation-charges',
    }, headers={'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'qa-reg-notes'})
    assert response.status_code == 200 and response.json['etat'] == 'confirmation'
    message = next(m for m in response.json['messages'] if 'existe déjà pour ce locataire' in m)
    assert attendu in message and '<' not in message
    with sqlite3.connect(db_test) as conn:
        assert conn.execute('SELECT notes FROM regularisations_charges').fetchone()[0] == NOTES
