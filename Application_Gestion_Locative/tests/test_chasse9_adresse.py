"""Documentation retirée de la version publique."""
import json
import sqlite3
from urllib.parse import quote, unquote, urlsplit

import pytest

pytest.importorskip('playwright.sync_api')

from tests.test_ir4b_navigateur import page_2072  # noqa: E402,F401  (serveur local et page, sans rien de propre à la 2072)
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

SOCIETE = 'SCI ALPHA É'
FORME = 'form[data-nav-formulaire]:has(#date_cloture_exercice)'
REFUS = ("La clôture d'exercice « 99/99 » n'est pas une date valide (jour ou mois hors limites). "
         "Format attendu : JJ/MM (ex : 31/12).")

def _nom(db):
    c = sqlite3.connect(db)
    try:
        return c.execute("SELECT nom_societe FROM societes WHERE id_societe = ?", (SOCIETE,)).fetchone()[0]
    finally:
        c.close()

def _ouvrir(db, page, origine):
    c = sqlite3.connect(db)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, archive) "
              "VALUES (?, 'SCI Alpha fictive', 'IR', 'SCI', 0)", (SOCIETE,))
    c.commit()
    c.close()
    page.goto(f'{origine}/societes/{quote(SOCIETE)}/modifier', wait_until='networkidle')
    page.evaluate("() => document.querySelectorAll('details').forEach(d => { d.open = true; })")

def _envoyer(page, **champs):
    for nom, valeur in champs.items():
        page.fill(f'{FORME} [name={nom}]', valeur)
    with page.expect_response(lambda r: r.request.method == 'POST' and '/societes/' in r.url, timeout=60000) as attendue:
        page.click(f'{FORME} button[type=submit]')
    return attendue.value.status

def _bloc(page):
    page.wait_for_selector(f'{FORME} [data-nav-message]', state='visible', timeout=15000)
    return page.inner_text(f'{FORME} [data-nav-message]')

def test_navigateur_succes_suivi(db_test, app_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _ouvrir(db_test, page, origine)
    assert _envoyer(page, nom_societe='SCI Alpha renommée') == 200
    page.wait_for_url(lambda adresse: not unquote(urlsplit(adresse).path).endswith('/modifier'), timeout=15000)
    assert _nom(db_test) == 'SCI Alpha renommée'

def test_navigateur_refus_avec_son_texte_exact(db_test, app_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _ouvrir(db_test, page, origine)
    assert _envoyer(page, date_cloture_exercice='99/99') == 422
    texte = _bloc(page)
    assert 'Enregistrement refusé' in texte and REFUS in texte and 'Résultat à vérifier' not in texte, texte
    assert _nom(db_test) == 'SCI Alpha fictive'

def test_navigateur_reponse_d_une_autre_societe_reste_refusee(db_test, app_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _ouvrir(db_test, page, origine)
    assert _envoyer(page, date_cloture_exercice='99/99') == 422
    assert REFUS in _bloc(page)

    def autre_adresse(route):
        if route.request.method != 'POST':
            route.fallback()
            return
        reponse = route.fetch()
        corps = reponse.json()
        corps['action'] = '/societes/SCI ALPHA/modifier'
        route.fulfill(status=reponse.status, content_type='application/json', body=json.dumps(corps))

    page.route('**/societes/**', autre_adresse)
    _envoyer(page, date_cloture_exercice='31/12', nom_societe='SCI Alpha autre')
    page.wait_for_selector(f'{FORME} [data-nav-message]:has-text("Résultat à vérifier")', timeout=15000)
    assert unquote(urlsplit(page.url).path) == f'/societes/{SOCIETE}/modifier'
