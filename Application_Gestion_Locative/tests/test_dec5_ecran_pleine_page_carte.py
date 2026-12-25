"""Documentation retirée de la version publique."""
import re
import sqlite3
from threading import Thread
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import sync_playwright

from tests.test_dec5_2072_base import _empreinte, louee  # noqa: F401
from tests.test_dec5_ecran_saisie import url

PHRASE_GET = "Cet écran s'utilise en pleine page."
LIEN = "Ouvrir en pleine page"
PHRASE_POST = "Rien n'a été enregistré : cet écran s'utilise en pleine page. Refaites votre saisie ici."
GENERIQUE = 'refusée par le serveur'
CADRE = '#cadre'

@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True)
        yield navigateur
        navigateur.close()

@pytest.fixture
def monde(louee, app_test, browser, monkeypatch):
    """Documentation retirée de la version publique."""
    from werkzeug.serving import make_server
    monkeypatch.setattr('routes.comptabilite._aujourdhui_declarations', lambda: '2026-11-02')
    db, ident = louee
    app_test.get(url(ident))
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    origine = 'http://127.0.0.1:' + str(serveur.server_port)
    thread = Thread(target=serveur.serve_forever, daemon=True)
    thread.start()
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    externes = []
    page.context.route('**/*', lambda r: (externes.append(r.request.url), r.abort()) if not r.request.url.startswith(origine + '/')
                       else r.continue_())
    reponses = []
    page.on('response', lambda r: reponses.append((r.request.method, r.url, r.status)))
    try:
        yield SimpleNamespace(page=page, origine=origine, db=db, ident=ident, reponses=reponses)
    finally:
        page.close()
        serveur.shutdown()
        serveur.server_close()
        thread.join(timeout=5)
    assert not externes, externes

def compter(db):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    try:
        return tuple(c.execute(q).fetchone()[0] for q in ("SELECT COUNT(*) FROM releves_liasse", "SELECT COUNT(*) FROM releves_liasse_cases",
                                                         "SELECT COALESCE(MAX(rowid), 0) FROM journal_audit"))
    finally:
        c.close()

def etat(db):
    """Documentation retirée de la version publique."""
    return compter(db), _empreinte(db)

def ouvrir_cadre(monde, adresse):
    """Documentation retirée de la version publique."""
    corps = (f'<html><body><h1>Page du haut</h1><iframe id="cadre" src="{monde.origine}{adresse}" '
             f'style="width:1200px;height:800px"></iframe></body></html>')

    monde.page.route(monde.origine + '/haut-de-test', lambda r: r.fulfill(status=200, content_type='text/html; charset=utf-8', body=corps))
    monde.page.goto(monde.origine + '/haut-de-test')
    return monde.page.frame_locator(CADRE)

def lire_dans_le_cadre(monde, cadre, phrase):
    cadre.get_by_text(phrase, exact=False).first.wait_for(state='visible', timeout=20000)
    lien = cadre.get_by_role('link', name=LIEN)
    lien.wait_for(state='visible', timeout=5000)
    texte = cadre.locator('body').inner_text()
    assert GENERIQUE not in texte and lien.get_attribute('target') == '_top'
    return lien, texte

def sortir_du_cadre(monde, lien, chemin_attendu):
    """Documentation retirée de la version publique."""
    lien.click()
    monde.page.wait_for_url(re.compile(re.escape(chemin_attendu)), timeout=20000)
    haut = urlsplit(monde.page.url)
    assert haut.path == chemin_attendu and 'carte_interne' not in haut.query
    monde.page.wait_for_selector('[data-testid="controle-liasse"]', timeout=20000)
    assert monde.page.locator(CADRE).count() == 0 and 'Page du haut' not in monde.page.locator('body').inner_text()

def test_get_dans_un_cadre_la_phrase_et_le_lien_sont_lus_et_le_lien_change_la_page_du_haut(monde):
    chemin = url(monde.ident)
    avant = etat(monde.db)
    cadre = ouvrir_cadre(monde, chemin + '?carte_interne=1')
    lien, texte = lire_dans_le_cadre(monde, cadre, PHRASE_GET)
    assert texte.count(PHRASE_GET) == 1
    assert 'carte_interne' not in lien.get_attribute('href')
    gets = [r for r in monde.reponses if r[0] == 'GET' and 'carte_interne=1' in r[1]]
    assert gets and all(r[2] == 200 for r in gets), gets
    assert etat(monde.db) == avant
    sortir_du_cadre(monde, lien, chemin)
    assert etat(monde.db) == avant

def test_post_dans_un_cadre_la_phrase_et_le_lien_sont_lus_sans_ecriture_et_le_lien_change_la_page_du_haut(monde):
    chemin = url(monde.ident)
    cadre = ouvrir_cadre(monde, chemin)
    cadre.get_by_role('button', name='Commencer la saisie').wait_for(state='visible', timeout=20000)
    avant = etat(monde.db)
    cadre.locator('form[data-testid="controle-liasse-creer"]').evaluate('''(formulaire) => {
        const champ = document.createElement('input');
        champ.type = 'hidden'; champ.name = 'carte_interne'; champ.value = '1';
        formulaire.appendChild(champ);
    }''')
    cadre.get_by_role('button', name='Commencer la saisie').click()
    lien, texte = lire_dans_le_cadre(monde, cadre, PHRASE_POST)
    assert texte.count(PHRASE_POST) == 1
    posts = [r for r in monde.reponses if r[0] == 'POST']
    assert posts and all(r[2] == 200 for r in posts), posts
    assert 'Relevé commencé' not in texte
    assert etat(monde.db) == avant
    sortir_du_cadre(monde, lien, chemin)
    assert etat(monde.db) == avant
