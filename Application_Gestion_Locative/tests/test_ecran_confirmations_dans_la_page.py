"""Documentation retirée de la version publique."""
import re
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parents[1]
JS = (APP / 'static/js/confirmation_page.js').read_text(encoding='utf-8')
BOOTSTRAP_JS = (APP / 'static/vendor/bootstrap/5.3.2/js/bootstrap.bundle.min.js').read_text(encoding='utf-8')
BOOTSTRAP_CSS = (APP / 'static/vendor/bootstrap/5.3.2/css/bootstrap.min.css').read_text(encoding='utf-8')
BASE = (APP / 'templates/base.html').read_text(encoding='utf-8')
MODALE = re.search(r'<div class="modal fade" id="confirmation-page-modale".*?</div></div></div></div>', BASE, re.S).group(0)

PAGE = r'''<!doctype html><html><head><style>%s</style></head><body>
<form id="F1" method="post" action="/envoi1" onsubmit="return confirm('A\nB')">
  <input type="hidden" name="csrf_token" value="X"><button name="choix" value="x">Choisir</button></form>
<form id="F2" method="post" action="/envoi2"
  onsubmit='if (!confirm("C")) { return false; } this.querySelector("[name=confirmation_metier]").value = "1"; return true;'>
  <input type="hidden" name="confirmation_metier" value=""><button name="choix" value="y">Metier</button></form>
<a id="L" href="/lien" onclick="return confirm('D')">Lien</a>
%s
<script>%s</script><script>%s</script></body></html>''' % (BOOTSTRAP_CSS, MODALE, BOOTSTRAP_JS, JS)

@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()

@pytest.fixture
def ctx(browser):
    page = browser.new_page()
    recus = []
    natives = []

    def route(r):
        req = r.request
        path = req.url.split('.test', 1)[1]
        if path == '/page':
            r.fulfill(content_type='text/html', body=PAGE)
        else:
            recus.append((req.method, path, parse_qs(req.post_data or '', keep_blank_values=True)))
            r.fulfill(content_type='text/html', body='<body>Recu</body>')

    page.route('http://confirm.test/**', route)
    page.on('dialog', lambda d: (natives.append(d.message), d.dismiss()))
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.goto('http://confirm.test/page')
    yield page, recus, natives
    page.close()
    assert not erreurs, erreurs

def fenetre_visible(page):
    page.wait_for_selector('#confirmation-page-modale.show', state='visible')

    page.wait_for_function("document.activeElement && document.activeElement.hasAttribute('data-confirmation-annuler')")

def recharger(page):
    page.goto('http://confirm.test/page')

def test_formulaire_annuler_puis_confirmer_un_seul_envoi(ctx):
    page, recus, natives = ctx
    page.click('#F1 button')
    fenetre_visible(page)
    assert page.inner_text('[data-confirmation-message]') == 'A\nB'
    assert page.evaluate("getComputedStyle(document.querySelector('#confirmation-page-modale .modal-content')).backgroundColor") != ''
    page.click('[data-confirmation-annuler]')
    page.wait_for_selector('#confirmation-page-modale', state='hidden')
    page.wait_for_timeout(200)
    assert recus == [] and natives == []
    page.click('#F1 button')
    fenetre_visible(page)
    with page.expect_navigation():
        page.click('[data-confirmation-ok]')
    assert len(recus) == 1
    methode, chemin, corps = recus[0]
    assert (methode, chemin) == ('POST', '/envoi1')
    assert corps['choix'] == ['x'] and corps['csrf_token'] == ['X']
    assert natives == []

def test_gestionnaire_metier_rejoue_avec_confirmation_metier(ctx):
    page, recus, natives = ctx
    page.click('#F2 button')
    fenetre_visible(page)
    assert page.inner_text('[data-confirmation-message]') == 'C'
    with page.expect_navigation():
        page.click('[data-confirmation-ok]')
    assert len(recus) == 1
    assert recus[0][1] == '/envoi2'
    assert recus[0][2]['confirmation_metier'] == ['1'] and recus[0][2]['choix'] == ['y']

def test_lien_confirme(ctx):
    page, recus, natives = ctx
    page.click('#L')
    fenetre_visible(page)
    assert page.inner_text('[data-confirmation-message]') == 'D'
    page.click('[data-confirmation-annuler]')
    page.wait_for_timeout(300)
    assert recus == []
    page.click('#L')
    fenetre_visible(page)
    with page.expect_navigation():
        page.click('[data-confirmation-ok]')
    assert [r[1] for r in recus] == ['/lien']

def test_autorisation_refermee_la_deuxieme_tentative_rouvre_la_fenetre(ctx):
    page, recus, natives = ctx

    page.evaluate("document.querySelectorAll('form').forEach(f => f.addEventListener('submit', e => { if (window.__passe) e.preventDefault(); window.__envois = (window.__envois||0)+1; }))")
    page.evaluate("window.__passe = true")
    page.click('#F1 button')
    fenetre_visible(page)
    page.click('[data-confirmation-ok]')
    page.wait_for_selector('#confirmation-page-modale', state='hidden')
    assert page.evaluate('window.__envois') == 2
    page.click('#F1 button')
    fenetre_visible(page)
    assert page.evaluate('window.__envois') == 3
    assert recus == [] and natives == []

def test_hors_clic_et_envoi_boite_native(ctx):
    page, recus, natives = ctx
    page.evaluate("setTimeout(() => { window.__r = confirm('Z'); }, 0)")
    page.wait_for_function('window.__r !== undefined')
    assert page.evaluate('window.__r') is False
    assert natives == ['Z']
    assert not page.is_visible('#confirmation-page-modale')
