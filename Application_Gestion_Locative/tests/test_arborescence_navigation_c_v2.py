"""Documentation retirée de la version publique."""
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

from tests.test_arborescence_navigation_e4 import NavigationHTML
from tests.test_mode_suivi_ui_surfaces import _seed_modes

class FormulaireAccueil(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.dans_formulaire = False
        self.action = None
        self.methode = None
        self.nom_select = None
        self.selection = None
        self.effacer = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form' and a.get('data-testid') == 'filtre-accueil-historique':
            self.dans_formulaire = True
            self.action, self.methode = a.get('action'), a.get('method')
        if self.dans_formulaire and tag == 'select':
            self.nom_select = a.get('name')
        if self.dans_formulaire and tag == 'option' and 'selected' in a:
            self.selection = a.get('value')
        if a.get('data-testid') == 'effacer-filtre-accueil':
            self.effacer = a.get('href')

    def handle_endtag(self, tag):
        if tag == 'form':
            self.dans_formulaire = False

def test_analyses_selecteur_et_effacement_restent_sur_ancien_accueil(app_test, db_test):
    """Documentation retirée de la version publique."""
    refs = _seed_modes(db_test)
    html = app_test.get('/cartographie-patrimoine').get_data(as_text=True)
    nav = NavigationHTML(html)
    cible = nav.ids['arborescence']['aujourdhui']['href']
    assert urlsplit(cible).path == '/aujourdhui'
    page = app_test.get(cible)
    form = FormulaireAccueil(page.get_data(as_text=True))
    assert form.methode.lower() == 'get'
    assert form.action == '/aujourdhui'
    assert form.nom_select == 'id_societe'
    selection = refs['complete']['societe']
    filtree = app_test.get(form.action, query_string={form.nom_select: selection})
    assert filtree.status_code == 200 and filtree.request.path == '/aujourdhui'
    form = FormulaireAccueil(filtree.get_data(as_text=True))
    assert form.selection == selection

    assert urlsplit(form.effacer).path == '/aujourdhui'
    assert 'id_societe' not in urlsplit(form.effacer).query
    toutes = app_test.get(form.effacer)
    assert toutes.status_code == 200 and toutes.request.path == '/aujourdhui'
    assert FormulaireAccueil(toutes.get_data(as_text=True)).selection is None

def test_breadcrumb_annonce_la_destination_de_la_presentation(app_test):
    """Documentation retirée de la version publique."""
    html = app_test.get('/biens').get_data(as_text=True)
    breadcrumb = re.search(r'<nav[^>]*class="global-breadcrumb[^>]*>(.*?)</nav>', html, re.S)
    assert breadcrumb
    texte = re.sub(r'<[^>]+>', '', breadcrumb.group(1)).strip()
    assert texte.startswith('Patrimoine')
    home = re.search(r'href="([^"]+)"', breadcrumb.group(1)).group(1)
    assert home == '/portefeuille'
    assert app_test.get(home).status_code == 200

def test_preselection_carte_ne_se_presente_pas_comme_filtre_de_donnees(app_test, db_test):
    """Documentation retirée de la version publique."""
    refs = _seed_modes(db_test)
    page = app_test.get('/cartographie-patrimoine', query_string={'id_societe': refs['complete']['societe']})
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    bloc = re.search(r'<nav class="un-creations" aria-label="Société de la vue d’ensemble">(.*?)</nav>', html, re.S).group(1)
    liens = re.findall(r'<a href="([^"]+)"( aria-current="page")?>([^<]+)</a>', bloc)
    noms = [nom for _, _, nom in liens]
    assert 'Toutes les sociétés' in noms
    assert {'SCI UI complete', 'SCI UI limite'} <= set(noms)
    assert [nom for _, courant, nom in liens if courant] == ['SCI UI complete']
    toutes = next(href for href, _, nom in liens if nom == 'Toutes les sociétés')
    assert 'id_societe' not in toutes
    assert 'Patrimoine filtré' not in html and 'Afficher tout le patrimoine' not in html
