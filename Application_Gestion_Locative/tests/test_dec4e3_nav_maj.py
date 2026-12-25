"""Documentation retirée de la version publique."""
import json
import re
from threading import Thread

import pytest
from playwright.sync_api import sync_playwright

from db import balance_importee as bi
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import lecture, sql
from tests.ec1a_outils import societe as semer_societe

IDENT = 'SOC-IS'
ANNEE = 2026
BENEFICE = {'101300': -150000, '706100': -1000000, '512000': 1150000}
CHAMP = 'c__2058-B__K4'
BASE = f'/fiscal/2065/{IDENT}?annee={ANNEE}&formulaire=2058-B'
BOUTON = '[data-testid="liasse-is-complements-enregistrer"]'
LIGNE = 'tr[data-testid="liasse-is-ligne"][data-form="2058-B"][data-case="K4"] [data-testid="liasse-is-valeur"]'

def _saisie(soldes):
    montant = lambda c: f"{c // 100},{c % 100:02d}"
    return [(c, 'x', montant(v) if v > 0 else '', montant(-v) if v < 0 else '') for c, v in sorted(soldes.items()) if v]

def _importer(db, ident, id_exercice, soldes):
    conn = lecture(db)
    try:
        bi.importer_saisie(conn, ident, id_exercice, 'cloture', _saisie(soldes))
        conn.commit()
    finally:
        conn.close()

def semer(db, ident=IDENT, debut='2025-07-01', fin='2026-06-30'):
    sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2023', '')")
    semer_societe(db, ident, regime_2026='IS', regime='IS', forme='SCI', cloture='30/06')
    semer_exercice(db, debut, fin, statut='ouvert', id_societe=ident)
    ex = f'EX-{ident}-{debut}'
    _importer(db, ident, ex, BENEFICE)
    an = int(debut[:4])
    semer_exercice(db, f'{an - 1}{debut[4:]}', f'{debut[:4]}-06-30', statut='ouvert', id_societe=ident)
    _importer(db, ident, f'EX-{ident}-{an - 1}{debut[4:]}', {'101300': -150000, '512000': 150000})
    return ex

def en_base(db):
    lignes = sql(db, "SELECT valeur FROM parametres WHERE cle LIKE 'liasse_is_complements:%'")
    return json.loads(lignes[0][0]) if lignes else None

def nb_audit(db):
    return sql(db, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'complements_liasse_is_enregistres'")[0][0]

@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()

@pytest.fixture
def monde(db_test, app_test):
    semer(db_test)
    app_test.get('/fiscal/hub')
    from werkzeug.serving import make_server
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    origine = 'http://127.0.0.1:' + str(serveur.server_port)
    t = Thread(target=serveur.serve_forever, daemon=True)
    t.start()
    yield origine, db_test
    serveur.shutdown()
    serveur.server_close()
    t.join(timeout=5)

def ouvrir(browser, origine):
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    externes, erreurs = [], []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('dialog', lambda d: d.dismiss())

    def servir(route):
        if not route.request.url.startswith(origine + '/'):
            externes.append(route.request.url)
            route.abort()
        else:
            route.continue_()

    page.context.route('**/*', servir)
    return page, externes, erreurs

def enregistrer(page, valeur):
    """Documentation retirée de la version publique."""
    avant = page.url
    page.evaluate("window.__marqueur = 'avant-envoi'")
    page.fill('#' + CHAMP, valeur)
    with page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/complements'), timeout=60000):
        page.click(BOUTON)
    page.wait_for_url(lambda adresse: adresse != avant, wait_until='load', timeout=60000)
    return lecture_ecran(page)

def lecture_ecran(page):
    lignes = page.locator(LIGNE)
    return {
        'url': page.url,
        'document_neuf': page.evaluate('window.__marqueur === undefined'),
        'message': len(re.findall(r'Compléments enregistrés', page.inner_text('body'))),
        'champ': page.input_value('#' + CHAMP),
        'ligne': lignes.first.inner_text() if lignes.count() else None,
    }

def verifier_recharge(etat, champ, ligne_contient):
    assert etat['document_neuf'], etat
    assert etat['message'] == 1, etat
    assert etat['champ'] == champ, etat
    assert ligne_contient in etat['ligne'] and 'servir' not in etat['ligne'], etat

@pytest.mark.parametrize('depart', [BASE, BASE + '#autre', BASE + '#complements'], ids=['sans_ancre', 'autre_ancre', 'ancre_complements'])
def test_un_enregistrement_recharge_la_page_depuis_trois_adresses(browser, monde, depart):
    origine, db = monde
    page, externes, erreurs = ouvrir(browser, origine)
    try:
        page.goto(origine + depart, wait_until='networkidle')
        assert page.input_value('#' + CHAMP) == ''
        etat = enregistrer(page, '5')
        verifier_recharge(etat, '5,00', '5')
        assert en_base(db) == {'2058-B': {'K4': 500}}
        assert etat['url'].endswith('#complements') and 'maj=' in etat['url'], etat
    finally:
        page.close()
    assert not externes and not erreurs, (externes, erreurs)

def test_apres_un_premier_enregistrement_un_second_depuis_l_adresse_a_ancre_recharge_aussi(browser, monde):
    origine, db = monde
    page, externes, erreurs = ouvrir(browser, origine)
    try:
        page.goto(origine + BASE, wait_until='networkidle')
        verifier_recharge(enregistrer(page, '5'), '5,00', '5')
        page.goto(origine + BASE + '#complements', wait_until='networkidle')
        assert page.input_value('#' + CHAMP) == '5,00'
        etat = enregistrer(page, '7')
        verifier_recharge(etat, '7,00', '7')
        assert en_base(db) == {'2058-B': {'K4': 700}}
    finally:
        page.close()
    assert not externes and not erreurs, (externes, erreurs)

def test_une_reecriture_identique_recharge_aussi_et_le_rechargement_ne_refait_rien(browser, monde):
    origine, db = monde
    page, externes, erreurs = ouvrir(browser, origine)
    try:
        page.goto(origine + BASE, wait_until='networkidle')
        premier = enregistrer(page, '5')
        verifier_recharge(premier, '5,00', '5')
        audit, contenu = nb_audit(db), en_base(db)
        second = enregistrer(page, '5,00')
        verifier_recharge(second, '5,00', '5')
        assert second['url'] != premier['url'], (premier['url'], second['url'])
        assert nb_audit(db) == audit and en_base(db) == contenu
        page.evaluate("window.__marqueur = 'avant-rechargement'")
        page.reload(wait_until='networkidle')
        apres = lecture_ecran(page)
        assert apres['document_neuf'] and apres['message'] == 0, apres
        assert nb_audit(db) == audit and en_base(db) == contenu
    finally:
        page.close()
    assert not externes and not erreurs, (externes, erreurs)
