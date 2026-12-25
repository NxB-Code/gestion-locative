"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import urlencode

import pytest
from bs4 import BeautifulSoup
from tests.test_vc02_operations_contextuelles import operations, form_data


HEADERS = {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'operations-test'}


def source(client, origine):
    from services.navigation_unifiee import signer_retour
    with client.application.test_request_context(origine):
        return signer_retour(origine)


def formulaire(client, url, origine):
    token = source(client, origine)
    response = client.get(url + '?' + urlencode({'nav_retour': token}))
    assert response.status_code == 200
    soup = BeautifulSoup(response.text, 'html.parser')
    form = soup.select_one('form[data-nav-formulaire]')
    assert form is not None
    data = form_data(str(form))
    assert data['nav_retour'] == token
    data['nav_formulaire'] = form['data-nav-formulaire']
    return data


def test_depense_refus_natif_conserve_saisie_et_retour(operations):
    client, _ = operations
    origine = '/depenses?id_societe=VC-S1&annee=2026&q=travaux&page=2'
    data = formulaire(client, '/depenses/VC-D1/modifier', origine)
    data.update(montant='-12.34', libelle='Brouillon conservé', date_depense='2026-08-04')
    response = client.post('/depenses/VC-D1/modifier', data=data)
    assert response.status_code == 200
    soup = BeautifulSoup(response.text, 'html.parser')
    assert soup.select_one('[name=montant]')['value'] == '-12.34'
    assert soup.select_one('[name=libelle]')['value'] == 'Brouillon conservé'
    assert soup.select_one('[name=nav_retour]')['value'] == data['nav_retour']
    assert any(a.get('href') == origine for a in soup.select('a'))


def test_paiement_refus_succes_origine_liste(operations):
    client, path = operations
    origine = '/flux?locataire=VC-L1&mois_debut=2026-08&tri=total_appele&ordre=ASC&page=2'
    data = formulaire(client, '/flux/VC-F1/paiement', origine)
    data.update(montant='-10', date_paiement='2026-08-10')
    refuse = client.post('/flux/VC-F1/paiement', data=data, headers=HEADERS)
    assert refuse.status_code == 422 and refuse.json['etat'] == 'refus'
    data['montant'] = '10'
    success = client.post('/flux/VC-F1/paiement', data=data, headers=HEADERS)
    assert success.status_code == 200 and success.json['etat'] == 'succes'
    assert success.json['destination'] == origine
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction='VC-F1'").fetchone()[0] == 1


def test_paiement_rapproche_refuse_sans_effet(operations):
    client, path = operations
    data = formulaire(client, '/flux/VC-F1/paiement', '/flux')
    data.update(montant='10', date_paiement='2026-08-10')
    with sqlite3.connect(path) as db:
        db.execute("UPDATE flux_financiers SET rapproche=1 WHERE id_transaction='VC-F1'")
    response = client.post('/flux/VC-F1/paiement', data=data, headers=HEADERS)
    assert response.status_code == 422 and response.json['etat'] == 'refus'
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction='VC-F1'").fetchone()[0] == 0


def test_paiement_apres_effet_possible_ne_rejoue_pas(operations, monkeypatch):
    client, path = operations
    data = formulaire(client, '/flux/VC-F1/paiement', '/flux')
    data.update(montant='10', date_paiement='2026-08-10')
    import routes.flux as module
    def echec(*args, **kwargs):
        raise RuntimeError('journal indisponible après paiement')
    monkeypatch.setattr(module, 'log_action', echec)
    response = client.post('/flux/VC-F1/paiement', data=data, headers=HEADERS)
    assert response.status_code == 500 and response.json['etat'] == 'a_verifier'
    assert '#historique-paiements' in response.json['destination']
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction='VC-F1'").fetchone()[0] == 1


def banque(path, statut='Non rapproché'):
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO releve_bancaire(id_ligne,id_societe,date_operation,libelle,montant,statut) VALUES ('NAV-BK','VC-S1','2026-08-10','Dépense fictive',-1200,?)", (statut,))


def donnee_depense(client):
    origine = '/rapprochement?id_societe=VC-S1&statut=Non+rapproch%C3%A9&q=fictive&page=2'
    data = formulaire(client, '/depenses/ajouter', origine)
    data.update(id_ligne_bancaire='NAV-BK', id_societe='VC-S1', id_bien='', montant='12', date_depense='2026-08-10', categorie='Travaux / Entretien', libelle='Dépense fictive', recuperable='0')
    return data, origine


def test_depense_banque_unique_retour_filtre(operations):
    client, path = operations
    banque(path)
    data, origine = donnee_depense(client)
    first = client.post('/depenses/ajouter', data=data, headers=HEADERS)
    assert first.status_code == 200 and first.json['destination'] == origine
    second = client.post('/depenses/ajouter', data=data, headers=HEADERS)
    assert second.status_code == 422 and second.json['etat'] == 'refus'
    with sqlite3.connect(path) as db:
        rows = db.execute("SELECT id_depense,montant FROM depenses WHERE id_ligne_bancaire='NAV-BK'").fetchall()
        assert len(rows) == 1 and rows[0][1] == 1200
        assert db.execute("SELECT id_transaction FROM releve_bancaire WHERE id_ligne='NAV-BK'").fetchone()[0] == rows[0][0]


@pytest.mark.parametrize('statut,societe', [('Non rapproché','VC-S2'), ('Rapproché (nom)','VC-S1'), ('Rapproché (approx)','VC-S1')])
def test_depense_banque_refus_coherence(operations, statut, societe):
    client, path = operations
    banque(path, statut)
    data, _ = donnee_depense(client)
    data['id_societe'] = societe
    response = client.post('/depenses/ajouter', data=data, headers=HEADERS)
    assert response.status_code == 422 and response.json['etat'] == 'refus'
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM depenses WHERE id_ligne_bancaire='NAV-BK'").fetchone()[0] == 0


def test_depense_banque_update_echoue_rollback(operations):
    client, path = operations
    banque(path)
    with sqlite3.connect(path) as db:
        db.execute("CREATE TRIGGER nav_echec_update BEFORE UPDATE ON releve_bancaire BEGIN SELECT RAISE(ABORT, 'échec injecté'); END")
    data, _ = donnee_depense(client)
    response = client.post('/depenses/ajouter', data=data, headers=HEADERS)
    assert response.status_code == 500 and response.json['etat'] == 'a_verifier'
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM depenses WHERE id_ligne_bancaire='NAV-BK'").fetchone()[0] == 0
        assert db.execute("SELECT statut FROM releve_bancaire WHERE id_ligne='NAV-BK'").fetchone()[0] == 'Non rapproché'


def test_import_bancaire_refus_explicite(operations):
    client, _ = operations
    data = {'id_societe':'VC-S1','nav_formulaire':'import'}
    response = client.post('/rapprochement/upload', data=data, headers=HEADERS)
    assert response.status_code == 422 and response.json['etat'] == 'refus'


def test_quittances_dossier_natif_explicite(operations):
    from tests.test_vc02_operations_contextuelles import rendu
    client, _ = operations
    with rendu(client) as captures:
        response = client.get('/quittances?vue_dossier=1&id_locataire=VC-L1')
    assert response.status_code == 200
    assert [q['id_ref'] for q in captures[-1][1]['quittances']] == ['VC-F1']
    assert client.get('/quittances?vue_dossier=1&id_locataire=absent').status_code == 404


def test_paiement_csrf_et_retour_externe_refuses(operations):
    client, path = operations
    client.application.config['WTF_CSRF_ENABLED'] = True
    data = formulaire(client, '/flux/VC-F1/paiement', '/flux?locataire=VC-L1')
    data.update(montant='10', date_paiement='2026-08-10')
    sans_csrf = dict(data)
    sans_csrf.pop('csrf_token')
    refus = client.post('/flux/VC-F1/paiement', data=sans_csrf, headers=HEADERS)
    assert refus.status_code == 422 and refus.json['etat'] == 'refus'
    data['nav_retour'] = 'https://example.invalid/'
    response = client.post('/flux/VC-F1/paiement', data=data, headers=HEADERS)
    assert response.status_code == 200
    assert response.json['destination'] == '/flux/VC-F1/paiement'


def test_banque_suppression_conserve_sa_liste(operations):
    client, path = operations
    banque(path)
    origine = '/rapprochement?id_societe=VC-S1&statut=Non+rapproch%C3%A9&q=fictive&page=2'
    response = client.post('/rapprochement/NAV-BK/supprimer', data={
        'retour_liste':origine, 'nav_formulaire':'bank-delete'}, headers=HEADERS)
    assert response.status_code == 200 and response.json['etat'] == 'succes'
    from urllib.parse import parse_qs, urlsplit
    query = parse_qs(urlsplit(response.json['destination']).query)
    assert query['id_societe'] == ['VC-S1'] and query['page'] == ['2']
    assert query['q'] == ['fictive']
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM releve_bancaire WHERE id_ligne='NAV-BK'").fetchone()[0] == 0


def test_depense_banque_apres_commit_resultat_a_verifier(operations, monkeypatch):
    client, path = operations
    banque(path)
    data, _ = donnee_depense(client)
    import routes.depenses as module
    def panne_apres_commit(*args, **kwargs):
        raise RuntimeError('échec après commit, avant confirmation')
    monkeypatch.setattr(module, '_retour_navigation', panne_apres_commit)
    response = client.post('/depenses/ajouter', data=data, headers=HEADERS)
    assert response.status_code == 500 and response.json['etat'] == 'a_verifier'
    with sqlite3.connect(path) as db:
        rows = db.execute("SELECT id_depense,montant FROM depenses WHERE id_ligne_bancaire='NAV-BK'").fetchall()
        assert len(rows) == 1 and rows[0][1] == 1200
        assert db.execute("SELECT id_transaction FROM releve_bancaire WHERE id_ligne='NAV-BK'").fetchone()[0] == rows[0][0]
        assert db.execute("SELECT montant FROM depenses WHERE id_depense='VC-D2'").fetchone()[0] == 24690


@pytest.mark.parametrize('url', [
    '/flux/ajouter', '/flux/VC-F1/modifier', '/flux/generer?mois=2026-09',
    '/quittances/importer', '/gestion-deleguee', '/gestion-deleguee/versement/nouveau',
    '/quittances/VC-F1/envoyer', '/quittances/envoyer-mois?mois=2026-08', '/rapprochement',
])
def test_pages_operations_shell_natif(operations, url):
    client, _ = operations
    response = client.get(url)
    assert response.status_code == 200
    soup = BeautifulSoup(response.text, 'html.parser')
    assert 'layout-unifiee' in soup.body.get('class', [])
    assert soup.select_one('iframe') is None

def test_paiement_get_identite_humaine_sans_ecriture(operations):
    client, path = operations
    with sqlite3.connect(path) as db:
        db.execute("UPDATE locataires SET identite_complete='Camille Martin' WHERE id_locataire='VC-L1'")
        avant = tuple(db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0] for table in ('baux','flux_financiers','flux_paiements_details'))
    response = client.get('/flux/VC-F1/paiement')
    assert response.status_code == 200
    soup = BeautifulSoup(response.text, 'html.parser')
    assert 'Paiement — Camille Martin' in soup.select_one('h1').get_text()
    identite = soup.select_one('[data-testid=paiement-identite-locataire]')
    assert identite.select_one('.fw-semibold').get_text() == 'Camille Martin'
    assert 'VC-L1' in identite.select_one('small').get_text()
    assert identite.select_one('a')['href'].startswith('/portefeuille/locataires/VC-L1?')
    assert 'VC-F1' in soup.select_one('.card-header').get_text()
    with sqlite3.connect(path) as db:
        apres = tuple(db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0] for table in ('baux','flux_financiers','flux_paiements_details'))
    assert apres == avant
