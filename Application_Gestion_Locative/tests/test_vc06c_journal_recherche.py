"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup
from tests.test_vc02_operations_contextuelles import form_data, rendu

@pytest.fixture
def journal(app_test, db_test):
    app_test.application.config['WTF_CSRF_ENABLED'] = True
    with sqlite3.connect(db_test) as db:
        for n in (1, 2):
            db.execute('INSERT INTO societes(id_societe,nom_societe,archive) VALUES (?,?,?)',
                       (f'JC-S{n}', 'Société homonyme', int(n == 1)))
            db.execute('INSERT INTO biens(id_bien,id_societe,adresse_complete,archive,surface_m2) VALUES (?,?,?,?,45)',
                       (f'JC-B{n}', f'JC-S{n}', 'Adresse homonyme', int(n == 1)))
            db.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire,archive) VALUES (?,?,?,'Sorti',?)",
                       (f'JC-L{n}', f'JC-B{n}', 'Dossier homonyme', int(n == 1)))
            db.execute("INSERT INTO communications(id_locataire,date_communication,type_communication,objet,contenu,statut) VALUES (?,'2026-09-01','Note',?,?,'Reçu')",
                       (f'JC-L{n}', f'Échange fictif {n}', f'Contenu intégral {n}'))
    return app_test, db_test

def _soup(response):
    assert response.status_code == 200, response.text[:400]
    return BeautifulSoup(response.text, 'html.parser')

def _rows(path):
    with sqlite3.connect(path) as db:
        return db.execute('SELECT * FROM communications ORDER BY id_communication').fetchall()

def _submit(client, url, values=None, selector='form[data-carte-formulaire]'):
    response = client.get(url)
    form = _soup(response).select_one(selector)
    data = form_data(response.text, selector)
    data.update(values or {})
    return client.post(form['action'], data=data), form

def test_historique_archive_perimetre_unique_et_statistiques_dans_contenu(journal):
    client, _ = journal
    with rendu(client) as captures:
        response = client.get('/communications?carte_interne=1&locataire=JC-L1&societe=JC-S1')
    soup = _soup(response)
    ctx = captures[-1][1]
    assert [c['id_locataire'] for c in ctx['communications']] == ['JC-L1']
    assert len(soup.select('[data-fiche-contexte]')) == 1
    assert 'JC-L1' in soup.select_one('[data-fiche-contexte]').text
    assert 'JC-S1' in soup.select_one('[data-fiche-contexte]').text
    assert soup.select_one('select[name=locataire] option[selected]')['value'] == 'JC-L1'
    assert soup.select_one('select[name=societe] option[selected]')['value'] == 'JC-S1'
    assert 'Contenu intégral 1' in soup.select_one('table details').text
    stats = soup.select_one('#communications-statistiques')
    assert stats and not stats.has_attr('open')
    assert response.text.index('<table') < response.text.index('id="communications-statistiques"')
    global_ = _soup(client.get('/communications?carte_interne=1&carte_noeud=locataire:JC-L1'))
    assert 'journal global' in global_.select_one('[data-fiche-contexte]').text
    assert len(global_.select('form[data-carte-formulaire]')) == 2

@pytest.mark.parametrize('query', ['locataire=inconnu', 'societe=inconnue', 'locataire=JC-L1&societe=JC-S2'])
def test_filtres_inconnus_ou_incompatibles_404(journal, query):
    client, path = journal
    before = _rows(path)
    for route in ('/communications', '/communications/ajouter'):
        assert client.get(route + '?carte_interne=1&' + query).status_code == 404
    assert _rows(path) == before

def test_historique_societe_au_dela_des_200_derniers(journal):
    client, path = journal
    with sqlite3.connect(path) as db:
        db.executemany("INSERT INTO communications(id_locataire,date_communication,type_communication,objet) VALUES ('JC-L2','2026-09-02','Note',?)",
                       [(f'Autre journal {n}',) for n in range(205)])
    with rendu(client) as captures:
        response = client.get('/communications?carte_interne=1&societe=JC-S1')
    _soup(response)
    assert [c['id_locataire'] for c in captures[-1][1]['communications']] == ['JC-L1']

def test_ajout_refus_conserve_champs_cle_action_et_succes_cible(journal):
    client, path = journal
    url = '/communications/ajouter?carte_interne=1&locataire=JC-L1&societe=JC-S1&q=Échange&page=2'
    page = client.get(url)
    soup = _soup(page)
    form = soup.select_one('form[data-carte-formulaire]')
    assert form['data-carte-formulaire'] == 'communication:ajouter:JC-L1'
    assert 'aucun message' in soup.text
    assert soup.select_one('select[name=id_locataire] option[selected]')['value'] == 'JC-L1'
    assert 'JC-L1' in soup.select_one('[data-fiche-contexte]').text
    retour = parse_qs(urlsplit(soup.select_one('.fiche-retour')['href']).query)
    assert retour['societe'] == ['JC-S1'] and retour['page'] == ['2']
    before = _rows(path)
    assert client.post(form['action'], data={'objet': 'sans CSRF'}).status_code == 400
    values = dict(id_locataire='absent', objet='Objet conservé', contenu='Note\ncomplète <sans HTML>',
                  date_communication='2026-08-12', type_communication='Appel',
                  destinataire='contact fictif', envoye_par='auteur fictif',
                  statut='En attente', id_flux='référence libre non-FK')
    response, submitted = _submit(client, url, values)
    refused = _soup(response).select_one('form[data-carte-formulaire]')
    assert refused['data-carte-etat-saisie'] == 'refus'
    assert refused['data-carte-formulaire'] == submitted['data-carte-formulaire']
    assert urlsplit(refused['action']).path == urlsplit(submitted['action']).path
    for key in ('locataire', 'societe', 'q', 'page'):
        assert parse_qs(urlsplit(refused['action']).query).get(key) == parse_qs(urlsplit(submitted['action']).query).get(key)
    saved = form_data(response.text)
    assert all(saved[k] == v for k, v in values.items())
    assert _rows(path) == before
    saved['id_locataire'] = 'JC-L1'
    assert client.post(refused['action'], data=saved).status_code == 302
    with sqlite3.connect(path) as db:
        row = db.execute('SELECT id_locataire,objet,contenu,id_flux,statut FROM communications ORDER BY id_communication DESC LIMIT 1').fetchone()
    assert row == ('JC-L1', values['objet'], values['contenu'], values['id_flux'], values['statut'])
    assert len(_rows(path)) == len(before) + 1

@pytest.mark.parametrize('operation', ['ajouter', 'supprimer'])
def test_exception_apres_effet_dto_concordant_sans_refus(journal, monkeypatch, operation):
    from routes import communications
    client, path = journal
    original = getattr(communications, operation + '_communication')
    def after(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError('panne simulée après commit fictif')
    monkeypatch.setattr(communications, operation + '_communication', after)
    before = len(_rows(path))
    if operation == 'ajouter':
        response, form = _submit(client, '/communications/ajouter?carte_interne=1&locataire=JC-L1',
                                 {'objet': 'À vérifier', 'id_locataire': 'JC-L1'})
        assert len(_rows(path)) == before + 1
    else:
        response, form = _submit(client, '/communications?carte_interne=1&societe=JC-S1&q=Échange')
        assert len(_rows(path)) == before - 1
    assert response.status_code == 500
    dto = response.json['carte_verification']
    assert dto['formulaire'] == form['data-carte-formulaire']
    assert urlsplit(dto['action']).path == urlsplit(form['action']).path
    expected = parse_qs(urlsplit(form['action']).query)
    actual = parse_qs(urlsplit(dto['action']).query)
    for key in ('locataire', 'societe', 'q'):
        assert actual.get(key) == expected.get(key)
    assert urlsplit(dto['verification']['url']).path == '/communications'
    assert 'carte_refus' not in response.json

def test_suppression_seule_cible_et_retour_filtres_sans_referent(journal):
    client, path = journal
    response, form = _submit(client, '/communications?carte_interne=1&locataire=JC-L1&societe=JC-S1&q=Échange&page=1')
    assert response.status_code == 302
    params = parse_qs(urlsplit(response.location).query)
    assert params['locataire'] == ['JC-L1'] and params['societe'] == ['JC-S1']
    assert params['q'] == ['Échange'] and params['page'] == ['1']
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT id_locataire FROM communications').fetchall() == [('JC-L2',)]
    assert client.post(form['action'], data=form_data(client.get('/communications?carte_interne=1').text)).status_code == 404

def test_recherche_bien_archive_filtres_retour_et_pagination(journal, monkeypatch):
    from routes import recherche
    client, _ = journal
    calls = []
    def search(**kwargs):
        calls.append(kwargs)
        return dict(requete_saisie=kwargs['requete'], requete_fts='fictif', resultats=[],
                    total=21, page=kwargs['page'], pages_total=2, par_page=20)
    monkeypatch.setattr(recherche, 'rechercher_documents', search)
    url = '/recherche/documents?carte_interne=1&id_bien=JC-B1&q=terme&type_document=Bail&annee=2025&archives=1'
    soup = _soup(client.get(url))
    assert len(soup.select('[data-fiche-contexte]')) == 1
    assert 'JC-B1' in soup.select_one('[data-fiche-contexte]').text
    assert soup.select_one('select[name=id_bien] option[selected]')['value'] == 'JC-B1'
    assert soup.select_one('select[name=type_document] option[selected]')['value'] == 'Bail'
    assert soup.select_one('select[name=annee] option[selected]')['value'] == '2025'
    assert not soup.select('form[data-carte-formulaire]')
    assert soup.select_one('form input[name=archives]')['value'] == '1'
    assert calls[-1]['id_bien'] == 'JC-B1' and calls[-1]['inclure_archives'] is True
    assert calls[-1]['annee_document'] == 2025 and calls[-1]['type_document'] == 'Bail'
    for link in soup.select('.pagination a[href]'):
        if link['href'] == '#':
            continue
        params = parse_qs(urlsplit(link['href']).query)
        assert params['archives'] == ['1'] and params['id_bien'] == ['JC-B1']
    retour = parse_qs(urlsplit(soup.select_one('.fiche-retour')['href']).query)
    assert retour['type'] == ['bien'] and retour['entite'] == ['JC-B1']
    assert client.get('/recherche/documents?id_bien=absent&carte_interne=1').status_code == 404
    assert 'tous les biens' in _soup(client.get('/recherche/documents?carte_interne=1&carte_noeud=bien:JC-B1')).text
    assert client.get('/recherche/documents?id_bien=JC-B1').status_code == 200
