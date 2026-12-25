"""Documentation retirée de la version publique."""
from html import unescape
from urllib.parse import parse_qs, urlsplit
import json
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

class NavigationHTML:
    """Documentation retirée de la version publique."""

    def __init__(self, html):
        bloc = re.search(r'<nav class="un-espaces"[^>]*>(.*?)</nav>', html, re.S)
        self.espaces = re.findall(r'<a [^>]*href="([^"]+)"[^>]*>([^<]+)</a>', bloc.group(1)) if bloc else []
        brut = re.search(r'<script id="navigation-unifiee-data" type="application/json">(.*?)</script>', html, re.S)
        self.groupes = json.loads(brut.group(1)) if brut else []
        liens = [lien for groupe in self.groupes for lien in groupe['liens']]
        self.links = {'arborescence': [lien['url'] for lien in liens]}
        self.ids = {'arborescence': {lien['id']: dict(lien, href=lien['url']) for lien in liens}}

FAVORIS_HISTORIQUES = {
    'societes': 'societes_liste', 'biens': 'biens_liste', 'locataires': 'locataires_liste',
    'documents': 'documents_liste', 'communications': 'communications_liste', 'flux': 'flux_liste',
    'quittances': 'quittances_liste', 'avis': 'avis_liste', 'relances': 'relances_liste',
    'revision': 'revision_liste', 'indices': 'juridique.indices_hub', 'rapprochement': 'rapprochement',
    'depenses': 'depenses_liste', 'regularisation': 'regularisation_liste', 'dg': 'dg_liste',
    'compta_hub': 'comptabilite.hub_comptabilite', 'fiscal': 'fiscal.fiscal_hub',
    'rentabilite': 'rentabilite_liste', 'tresorerie': 'tresorerie', 'rapports': 'locatif.rapports_liste',
    'conges': 'locatif.conges_liste', 'contentieux': 'locatif.contentieux_liste',
    'gestionnaire': 'gestionnaires.gestionnaires_liste', 'syndic': 'syndics.syndics_liste',
    'fournisseur': 'fournisseurs.fournisseurs_liste', 'parametres': 'parametres_hub',
    'export_nav': 'export_page', 'controle_bascule': 'controle_bascule',
    'couverture_reelle': 'couverture_reelle', 'cartographie_patrimoine': 'cartographie_patrimoine',
    'parametres_gemma': 'parametres_gemma', 'ocr': 'ocr_analyser',
    'compta_socle': 'comptabilite.socle_comptes_exercices', 'compta_rappr': 'comptabilite.rapprochements_liste',
    'compta_cat': 'comptabilite.categories_comptables_lecture',
}
def _chemin(url):
    return urlsplit(url).path

def _chemins_historiques(app_test):
    """Documentation retirée de la version publique."""
    resoudre = app_test.application.jinja_env.globals['url_for']
    with app_test.application.test_request_context('/'):
        return {identifiant: _chemin(resoudre(endpoint)) for identifiant, endpoint in FAVORIS_HISTORIQUES.items()}

def test_default_entry_redirects_to_existing_map_and_preserves_company(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.dashboard as dashboard
    monkeypatch.setattr(dashboard, '_construire_carte_patrimoine_aujourdhui',
                        lambda *args, **kwargs: pytest.fail('Historical payload called at entry'))
    response = app_test.get('/?id_societe=SOCIETE%20A&_external=true&next=https://evil.invalid')
    target = urlsplit(response.headers['Location'])
    assert response.status_code == 302
    assert target.path == '/portefeuille'
    assert not target.netloc
    assert parse_qs(target.query) == {'id_societe': ['SOCIETE A']}

def test_complete_application_defaults_to_seven_entries_with_search(app_test):
    """Documentation retirée de la version publique."""
    response = app_test.get('/', follow_redirects=True)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    nav = NavigationHTML(html)
    assert [groupe['id'] for groupe in nav.groupes] == [
        'patrimoine', 'gestion_locative', 'finances', 'documents', 'pilotage', 'reglages']
    assert [texte for _, texte in nav.espaces][:6] == [
        'Patrimoine', 'Gestion locative', 'Finances', 'Documents', 'Pilotage', 'Réglages']
    assert 'layout-unifiee' in re.search(r'<body[^>]*class="([^"]*)"', html).group(1).split()
    assert 'id="searchInput"' in html
    assert 'id="un-favoris-liens"' in html
    assert 'data-testid="niveau-affichage-toggle"' not in html

def test_all_38_historical_destinations_remain_in_new_navigation(app_test):
    """Documentation retirée de la version publique."""
    response = app_test.get('/cartographie-patrimoine')
    assert response.status_code == 200
    nav = NavigationHTML(response.get_data(as_text=True))
    nouveaux = {_chemin(url) for url in nav.links['arborescence']}
    anciens = set(_chemins_historiques(app_test).values()) | {'/aujourdhui', '/a-traiter', '/parametres/saisie-guidee'}
    assert len(anciens) == 38
    assert anciens <= nouveaux, sorted(anciens - nouveaux)

    for path in ('/travaux', '/sinistres', '/artisans', '/backup', '/archives'):
        assert path in nouveaux

def test_catalogue_urls_are_local_existing_get_routes(app_test):
    response = app_test.get('/cartographie-patrimoine')
    assert response.status_code == 200
    nav = NavigationHTML(response.get_data(as_text=True))
    adapter = app_test.application.url_map.bind('localhost')
    for url in nav.links['arborescence']:
        target = urlsplit(url)
        assert not target.netloc and target.path.startswith('/')
        endpoint, _ = adapter.match(target.path, method='GET')
        assert endpoint

def test_all_35_persisted_favourite_ids_are_preserved(app_test):
    """Documentation retirée de la version publique."""
    html = app_test.get('/cartographie-patrimoine').get_data(as_text=True)
    nav = NavigationHTML(html)
    anciens = _chemins_historiques(app_test)
    assert len(anciens) == 35
    assert set(anciens) <= set(nav.ids['arborescence'])
    for identifiant, chemin in anciens.items():
        assert _chemin(nav.ids['arborescence'][identifiant]['href']) == chemin, identifiant

def test_saved_favourites_reappear_in_new_menu_after_dom_ready(app_test):
    """Documentation retirée de la version publique."""
    node = shutil.which('node')
    assert node, 'Node.js is required to execute the existing favourites script'
    html = app_test.get('/cartographie-patrimoine').get_data(as_text=True)
    nav = NavigationHTML(html)
    brut = re.search(r'<script id="navigation-unifiee-data" type="application/json">(.*?)</script>', html, re.S).group(1)
    script = (Path(__file__).resolve().parent.parent / 'static' / 'js' / 'navigation_unifiee.js').read_text(encoding='utf-8')

    base = (Path(__file__).resolve().parent.parent / 'templates' / 'base.html').read_text(encoding='utf-8')
    script = re.search(r'function adresseLocaleSure\(url\) \{.*?\n    \}', base, re.S).group(0) + '\n' + script

    bloc = re.search(r'<template id="navigation-liens-modeles">(.*?)</template>', html, re.S)
    assert bloc, 'modèle de liens absent de la page rendue'
    modeles = []
    for attributs in re.findall(r'<a\b([^>]*)>', bloc.group(1)):
        valeurs = {nom: unescape(valeur) for nom, valeur in re.findall(r'([\w-]+)="([^"]*)"', attributs)}
        if 'data-un-lien' in valeurs:
            modeles.append({'groupe': valeurs['data-un-groupe'], 'lien': valeurs['data-un-lien'], 'href': valeurs['href']})
    saved = list(reversed(list(_chemins_historiques(app_test))))
    program = r"""
const vm = require('node:vm');
const data = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const store = {navFavs: JSON.stringify(data.saved)};
function el() {
  return {children: [], className: '', dataset: {}, classList: {add(){}, remove(){}, toggle(){}, contains(){return false;}},
    appendChild(child) {this.children.push(child);}, replaceChildren() {this.children = [];},
    get childElementCount() {return this.children.length;}, set textContent(v) {this.texte = v;},
    setAttribute() {}, removeAttribute() {}};
}
function modele(m) {
  const e = el(); e.dataset = {unGroupe: m.groupe, unLien: m.lien}; e.href = m.href;
  e.cloneNode = function () { const c = el(); c.href = e.href; return c; };
  return e;
}
const liste = el();
const document = {
  body: {classList: {contains() {return false;}}}, baseURI: 'http://localhost/cartographie-patrimoine',
  getElementById(id) {
    if (id === 'navigation-unifiee-data') return {textContent: data.catalogue};
    if (id === 'navigation-liens-modeles') return {content: {querySelectorAll() {return data.modeles.map(modele);}}};
    if (id === 'un-favoris-liens') return liste;
    return null;
  },
  querySelectorAll() {return [];}, createElement() {return el();}, addEventListener() {}
};
const window = {location: {href: 'http://localhost/cartographie-patrimoine', pathname: '/cartographie-patrimoine'}, addEventListener() {}};
vm.runInNewContext(data.script, {document, window, URL, location: {origin: 'http://localhost'},
  localStorage: {getItem(k) {return store[k] || null;}, setItem(k, v) {store[k] = v;}}});
process.stdout.write(JSON.stringify({affiches: liste.children.map(a => a.href), saved: JSON.parse(store.navFavs)}));
"""
    result = subprocess.run([node, '-e', program], input=json.dumps(dict(script=script, saved=saved, catalogue=brut, modeles=modeles)),
                            text=True, capture_output=True, check=False)
    assert result.returncode == 0, result.stderr
    rendered = json.loads(result.stdout)
    expected = [nav.ids['arborescence'][key]['url'] for key in saved]
    assert rendered['affiches'] == expected
    assert rendered['saved'] == saved

def test_empty_map_has_real_creation_and_parent_guidance(app_test):
    """Documentation retirée de la version publique."""
    html = app_test.get('/portefeuille').get_data(as_text=True)
    assert 'Votre patrimoine commence ici' in html
    lien = re.search(r'<a href="(/societes/ajouter[^"]*)">Créer ma première société</a>', html)
    assert lien
    create = app_test.get(lien.group(1).replace('&amp;', '&'))
    assert create.status_code == 200
    assert 'name="nom_societe"' in create.get_data(as_text=True)
    nav = NavigationHTML(html)
    assert nav.ids['arborescence']['creer_bail']['precision'] == 'Choisissez le locataire, puis Gérer les baux.'

def test_presentation_rejects_get_and_invalid_value(app_test):
    assert app_test.get('/navigation/presentation?presentation=classique').status_code == 405
    assert app_test.post('/navigation/presentation', data={'presentation': 'inconnue'}).status_code == 400
    with app_test.session_transaction() as session:
        assert 'navigation_classique' not in session

def test_presentation_requires_real_csrf_token(app_test, monkeypatch):
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    assert app_test.post('/navigation/presentation', data={'presentation': 'classique'}).status_code == 400

    html = app_test.get('/espace/reglages').get_data(as_text=True)
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match
    response = app_test.post('/navigation/presentation', data={'presentation': 'classique', 'csrf_token': match.group(1)})
    assert response.status_code == 303

def test_new_navigation_keeps_company_on_map_and_operational_links(app_test, db_test):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('filtre_fixture', 'SCI Filtre', 0)")
    html = app_test.get('/cartographie-patrimoine?id_societe=filtre_fixture').get_data(as_text=True)
    nav = NavigationHTML(html)
    liens = {url.split('&nav_retour=')[0].split('?nav_retour=')[0] for url in nav.links['arborescence']}
    assert '/cartographie-patrimoine?id_societe=filtre_fixture' in liens
    assert '/a-traiter?id_societe=filtre_fixture' in liens
    assert '/flux?societe=filtre_fixture' in liens
