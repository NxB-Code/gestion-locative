"""Documentation retirée de la version publique."""
import hashlib
import json
import sqlite3
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.test_arborescence_actions_lot_a import _fichiers_isoles
from tests.test_arborescence_modifications_g import form, contexte, refs, messages, etat_url

URL = '/locataires/ui_loc_complete/modifier'
CONTACTS = {'email_contact', 'telephone', 'notes', 'co_titulaire_nom',
            'co_titulaire_email', 'co_titulaire_telephone'}

@pytest.fixture
def sorti(app_test, db_test, refs, monkeypatch):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='ui_loc_complete'")

def _donnees(html):
    formulaire = form(html, 'notes')
    return {cle: valeur for cle, valeur in formulaire['data'].items()
            if 'disabled' not in formulaire['champs'][cle]}

def _etat(db):
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        return {row['id_locataire']: dict(row) for row in conn.execute('SELECT * FROM locataires')}

def _autres_tables(db):
    with sqlite3.connect(db) as conn:
        noms = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                if row[0] not in ('locataires', 'journal_audit', 'sqlite_sequence')]
        return {nom: hashlib.sha256(repr(sorted(conn.execute(
            'SELECT * FROM "' + nom.replace('"', '""') + '"').fetchall(), key=repr)).encode()).hexdigest()
                for nom in noms}

def _traces(db):
    with sqlite3.connect(db) as conn:
        return (conn.execute("""SELECT rowid,type_action,entite_type,entite_id,est_automatique
                              FROM journal_audit ORDER BY rowid""").fetchall(),
                dict(conn.execute('SELECT name,seq FROM sqlite_sequence')))

@pytest.mark.parametrize('interne', [False, True], ids=['classique', 'dans-arbre'])
@pytest.mark.parametrize('indicateurs', [0, 1], ids=['indicateurs-faux', 'indicateurs-vrais'])
def test_note_autorisee_sorti_preserve_toutes_les_colonnes_metier(app_test, db_test, sorti, interne, indicateurs):
    with sqlite3.connect(db_test) as conn:
        conn.execute("""UPDATE locataires SET consentement_email=?,desactiver_alerte_email=?,
            assurance_attestation_ok=?,quote_part_charges=0.375,solde_ouverture=12345,
            solde_report=34567,charges_actuelles=7890 WHERE id_locataire='ui_loc_complete'""",
                     (indicateurs, indicateurs, indicateurs))
    args = {**contexte(), 'carte_interne': '1', 'carte_actualiser': '1'} if interne else {}
    page = app_test.get(URL, query_string=args)
    assert page.status_code == 200
    data = _donnees(page.get_data(as_text=True))
    assert 'id_bien_affecte' not in data and 'loyer_hc_bail' not in data
    assert not {'charges_actuelles', 'solde_ouverture', 'solde_report',
                'consentement_email', 'desactiver_alerte_email', 'assurance_attestation_ok'}.intersection(data)
    assert data['confirmation_bail_signe'] == '0'
    assert data['csrf_token']
    data['notes'] = 'Note contact Sorti conservée'
    avant = _etat(db_test)
    autres = _autres_tables(db_test)
    response = app_test.post(URL, data=data)
    assert response.status_code == 302, " | ".join(m for m in messages(response) if 'Champs bloqués' in m)
    apres = _etat(db_test)
    assert apres['ui_loc_complete']['notes'] == 'Note contact Sorti conservée'
    for identifiant, row in avant.items():
        for cle, valeur in row.items():
            if identifiant != 'ui_loc_complete' or cle not in CONTACTS:
                assert apres[identifiant][cle] == valeur, (identifiant, cle)
    assert _autres_tables(db_test) == autres

@pytest.mark.parametrize('interne', [False, True], ids=['classique', 'dans-arbre'])
@pytest.mark.parametrize('champ,valeur', [('loyer_hc_bail', '9999'), ('carte_invente', '1'),
                                        ('carte_invente', ''), ('confirmation_bail_signe', '1'),
                                        ('carte_retour_fragment', 'noeud=bien:autre')])
def test_vrai_champ_interdit_et_faux_contexte_sorti_restent_bloques(app_test, db_test, sorti, interne, champ, valeur):
    args = {**contexte(), 'carte_interne': '1', 'carte_actualiser': '1'} if interne else {}
    data = _donnees(app_test.get(URL, query_string=args).get_data(as_text=True))
    data.update(notes='Note qui ne doit pas passer', **{champ: valeur})
    avant = _etat(db_test)
    response = app_test.post(URL, data=data)
    assert response.status_code == 200
    alertes = ' '.join(messages(response))
    assert 'Champs bloqués' in alertes and champ in alertes
    if interne:
        assert 'carte_interne' not in alertes and 'carte_actualiser' not in alertes
    assert _etat(db_test) == avant

@pytest.mark.parametrize('interne', [False, True], ids=['classique', 'dans-arbre'])
def test_six_contacts_nettoyages_existants_et_email_refuse_sans_perte(app_test, db_test, sorti, interne):
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE locataires SET quote_part_charges=0.375 WHERE id_locataire='ui_loc_complete'")
    args = {**contexte(), 'carte_interne': '1', 'carte_actualiser': '1'} if interne else {}
    data = _donnees(app_test.get(URL, query_string=args).get_data(as_text=True))
    data.update(email_contact='email-invalide', telephone=' 0600000000 ', notes='Note non perdue',
                co_titulaire_nom=' Co titulaire QA ', co_titulaire_email=' co@example.invalid ',
                co_titulaire_telephone=' 0700000000 ')
    avant = _etat(db_test)
    autres = _autres_tables(db_test)
    traces_avant, sequences_avant = _traces(db_test)
    for email in ('email-invalide', 'encore-invalide'):
        data['email_contact'] = email
        refus = app_test.post(URL, data=data)
        assert refus.status_code == 200
        assert 'email invalide' in ' '.join(messages(refus))
        html = refus.get_data(as_text=True)
        rendu = _donnees(html)
        for champ in CONTACTS:
            assert rendu[champ] == data[champ]
        assert form(html, 'notes')['champs']['quote_part_charges']['value'] == '37.5'
        assert 'quote_part_charges' not in rendu
        assert _etat(db_test) == avant and _autres_tables(db_test) == autres
        assert _traces(db_test) == (traces_avant, sequences_avant)
        data = rendu
    data['email_contact'] = ' contact@example.invalid '
    succes = app_test.post(URL, data=data)
    assert succes.status_code == 302
    if interne:
        assert urlsplit(succes.location).path == '/cartographie-patrimoine'
        assert etat_url(succes.location) == json.loads(data['carte_etat'])
        assert parse_qs(urlsplit(succes.location).query)['carte_retour_fragment'] == [urlsplit(succes.location).fragment]
    else:
        assert succes.location == '/locataires'
    attendu = {'email_contact': 'contact@example.invalid', 'telephone': ' 0600000000 ',
               'notes': 'Note non perdue', 'co_titulaire_nom': 'Co titulaire QA',
               'co_titulaire_email': 'co@example.invalid', 'co_titulaire_telephone': '0700000000'}
    apres = _etat(db_test)
    assert {champ: apres['ui_loc_complete'][champ] for champ in CONTACTS} == attendu
    for identifiant, row in avant.items():
        for cle, valeur in row.items():
            if identifiant != 'ui_loc_complete' or cle not in CONTACTS:
                assert apres[identifiant][cle] == valeur
    assert _autres_tables(db_test) == autres
    traces_apres, sequences_apres = _traces(db_test)
    assert traces_apres[:-1] == traces_avant
    assert traces_apres[-1][1:] == ('modification', 'locataire', 'ui_loc_complete', 0)
    assert sequences_apres.pop('journal_audit') == sequences_avant.pop('journal_audit', 0) + 1
    assert sequences_apres == sequences_avant

def test_contact_absent_reste_identique_et_csrf_requis(app_test, db_test, sorti):
    with sqlite3.connect(db_test) as conn:
        conn.execute("""UPDATE locataires SET email_contact=NULL,co_titulaire_nom=' Nom existant ',
                     co_titulaire_email=NULL WHERE id_locataire='ui_loc_complete'""")
    page = app_test.get(URL, query_string={**contexte(), 'carte_interne': '1'})
    token = _donnees(page.get_data(as_text=True))['csrf_token']
    avant = _etat(db_test)
    sans_csrf = app_test.post(URL, data={**contexte(), 'carte_interne': '1', 'notes': 'Note'})
    assert sans_csrf.status_code == 400
    assert _etat(db_test) == avant
    succes = app_test.post(URL, data={**contexte(), 'carte_interne': '1', 'csrf_token': token, 'notes': 'Note'})
    assert succes.status_code == 302
    apres = _etat(db_test)
    for cle, valeur in avant['ui_loc_complete'].items():
        assert apres['ui_loc_complete'][cle] == ('Note' if cle == 'notes' else valeur)

@pytest.mark.parametrize('interne', [False, True], ids=['classique', 'dans-arbre'])
def test_vider_explicitement_les_six_contacts_sorti(app_test, db_test, sorti, interne):
    with sqlite3.connect(db_test) as conn:
        conn.execute("""UPDATE locataires SET email_contact='avant@example.invalid',telephone='0600000000',
            notes='Note avant',co_titulaire_nom='Autre personne',co_titulaire_email='co@example.invalid',
            co_titulaire_telephone='0700000000' WHERE id_locataire='ui_loc_complete'""")
    args = {**contexte(), 'carte_interne': '1'} if interne else {}
    data = _donnees(app_test.get(URL, query_string=args).get_data(as_text=True))
    avant = _etat(db_test)
    autres = _autres_tables(db_test)
    data.update({champ: '' for champ in CONTACTS})
    response = app_test.post(URL, data=data)
    assert response.status_code == 302
    apres = _etat(db_test)
    for identifiant, row in avant.items():
        for cle, valeur in row.items():
            attendu = '' if identifiant == 'ui_loc_complete' and cle in CONTACTS else valeur
            assert apres[identifiant][cle] == attendu
    assert _autres_tables(db_test) == autres

@pytest.mark.parametrize('interne', [False, True], ids=['classique', 'dans-arbre'])
def test_temoin_actif_garde_les_champs_metier_actifs(app_test, db_test, refs, interne):

    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('envoi_courriels_actif', '1', '')")
    args = {**contexte(), 'carte_interne': '1'} if interne else {}
    champs = form(app_test.get(URL, query_string=args).get_data(as_text=True), 'notes')['champs']
    for nom in ('id_bien_affecte', 'loyer_hc_bail', 'charges_actuelles', 'solde_report', 'solde_ouverture',
                'consentement_email', 'desactiver_alerte_email', 'assurance_attestation_ok'):
        assert 'disabled' not in champs[nom], nom
