"""Documentation retirée de la version publique."""
import logging
import sqlite3
import time

import pytest
from bs4 import BeautifulSoup
from itsdangerous import TimestampSigner, URLSafeTimedSerializer

MESSAGE = ("Cette page n'est plus valable : elle est restée ouverte trop longtemps. Rien n'a été enregistré. Ouvrez-la dans un "
           "nouvel onglet, puis recopiez votre saisie.")
SAISIE = 'SCI Fictive Jeton'
NAV = {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'r-8', 'X-Nav-Formulaire': 'f-8'}

@pytest.fixture
def client(app_test, monkeypatch):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    return app_test

def _jeton(client, age, monkeypatch):
    """Documentation retirée de la version publique."""
    assert client.get('/societes/ajouter').status_code == 200
    with client.session_transaction() as sess:
        brut = sess['csrf_token']
    instant = int(time.time()) - age
    with monkeypatch.context() as m:
        m.setattr(TimestampSigner, 'get_timestamp', lambda self: instant)
        return URLSafeTimedSerializer(client.application.secret_key, salt='wtf-csrf-token').dumps(brut)

def _donnees(jeton):
    donnees = {'id_societe': 'SCI-JETON', 'nom_societe': SAISIE, 'regime_fiscal': 'IR', 'forme_juridique': 'SCI',
               'mode_suivi_defaut': 'suivi_complet', 'date_cloture_exercice': '31/12'}
    if jeton is not None:
        donnees['csrf_token'] = jeton
    return donnees

def _nb(db):
    c = sqlite3.connect(db)
    try:
        return c.execute("SELECT COUNT(*) FROM societes WHERE id_societe = 'SCI-JETON'").fetchone()[0]
    finally:
        c.close()

def _refuse_sur_les_deux_chemins(client, db, jeton, caplog):
    with caplog.at_level(logging.DEBUG):
        ecran = client.post('/societes/ajouter', data=_donnees(jeton))
        sans_recharger = client.post('/societes/ajouter', data=_donnees(jeton), headers=NAV)
    assert ecran.status_code == 400 and ecran.mimetype == 'text/html'
    page = BeautifulSoup(ecran.get_data(as_text=True), 'html.parser')
    assert page.select_one('[data-testid="page-perimee"]').get_text(strip=True) == MESSAGE
    assert page.select_one('input') is None and page.select_one('form') is None
    assert 'csrf' not in ecran.get_data(as_text=True).lower()
    assert sans_recharger.status_code == 422 and sans_recharger.get_json() == {
        'navigation_unifiee': 1, 'etat': 'refus', 'formulaire': 'f-8', 'requete': 'r-8', 'action': '/societes/ajouter',
        'methode': 'POST', 'destination': None, 'messages': [MESSAGE], 'formulaire_html': None}
    assert _nb(db) == 0
    journal = caplog.text
    assert SAISIE not in journal and (not jeton or jeton not in journal)

def test_la_duree_est_celle_de_la_session(app_test):
    config = app_test.application.config
    assert config['WTF_CSRF_TIME_LIMIT'] == config['PERMANENT_SESSION_LIFETIME'] == 8 * 3600

def test_jeton_de_61_minutes_accepte(db_test, client, monkeypatch):
    jeton = _jeton(client, 61 * 60, monkeypatch)
    assert client.post('/societes/ajouter', data=_donnees(jeton)).status_code in (200, 302)
    assert _nb(db_test) == 1

def test_jeton_de_plus_de_8_heures_refuse(db_test, client, monkeypatch, caplog):
    _refuse_sur_les_deux_chemins(client, db_test, _jeton(client, 8 * 3600 + 60, monkeypatch), caplog)

@pytest.mark.parametrize('cas', ['absent', 'faux', 'autre_session'])
def test_jeton_absent_faux_ou_d_une_autre_session_refuse(db_test, client, monkeypatch, caplog, cas):
    jeton = None if cas == 'absent' else 'jeton-fabrique'
    if cas == 'autre_session':
        with client.application.test_client() as autre:
            jeton = _jeton(autre, 0, monkeypatch)
    le_sien = _jeton(client, 0, monkeypatch)
    assert jeton is None or jeton.rsplit('.', 2)[0] != le_sien.rsplit('.', 2)[0]
    _refuse_sur_les_deux_chemins(client, db_test, jeton, caplog)

def test_page_ouverte_sept_heures_apres_la_signature_de_la_session(db_test, client, monkeypatch):
    """Documentation retirée de la version publique."""
    horloge = [int(time.time()) - 9 * 3600]
    monkeypatch.setattr(TimestampSigner, 'get_timestamp', lambda self: horloge[0])
    assert client.get('/societes/ajouter').status_code == 200
    horloge[0] += 7 * 3600
    rendu = client.get('/societes/ajouter')
    assert 'Expires' not in rendu.headers['Set-Cookie']
    jeton = BeautifulSoup(rendu.get_data(as_text=True), 'html.parser').select_one('input[name=csrf_token]')['value']
    horloge[0] += 2 * 3600
    assert client.post('/societes/ajouter', data=_donnees(jeton)).status_code == 302
    assert _nb(db_test) == 1
