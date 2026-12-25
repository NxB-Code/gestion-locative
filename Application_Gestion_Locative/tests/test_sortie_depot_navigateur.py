"""Documentation retirée de la version publique."""
from threading import Thread
from types import SimpleNamespace

import pytest
from playwright.sync_api import sync_playwright

from db.loyers import generer_flux_mensuels
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire

@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True)
        yield navigateur
        navigateur.close()

@pytest.fixture
def monde(app_test, db_test, browser):
    """Documentation retirée de la version publique."""
    from werkzeug.serving import make_server
    _locataire(db_test)
    generer_flux_mensuels('2027-03')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=total_appele, date_encaissement='2027-03-05'")
    generer_flux_mensuels('2027-05')
    serveur = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    origine = f'http://127.0.0.1:{serveur.server_port}'
    fil = Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    externes, questions, erreurs = [], [], []

    def servir(route):
        adresse = route.request.url
        if not adresse.startswith(origine + '/'):
            externes.append(adresse)
            route.abort()
        else:
            route.continue_()
    page.context.route('**/*', servir)
    page.on('dialog', lambda d: (questions.append(d.message), d.accept()))
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    try:
        yield SimpleNamespace(page=page, origine=origine, db=db_test, questions=questions)
    finally:
        page.close()
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)
    assert not externes and not erreurs, (externes, erreurs)

def _valeurs(ecran):
    return tuple(ecran.locator(f'form[data-carte-formulaire] [name={n}]').input_value()
                 for n in ('date_sortie', 'date_proposee', 'retenue_proposee', 'dg_loyers'))

def _calculer(ecran, jour):
    ecran.locator('form[data-carte-formulaire] [name=date_sortie]').fill(jour)
    ecran.get_by_role('button', name='Calculer à cette date').click()
    ecran.locator(f'form[data-carte-formulaire] [name=date_proposee][value="{jour}"]').wait_for(state='attached')
    ecran.wait_for_load_state('load')

def _confirmer(ecran):
    ecran.get_by_role('button', name='Confirmer la sortie et archiver').click()
    ecran.get_by_role('button', name='Confirmer', exact=True).click()

def test_ecran_de_sortie_se_recalcule_la_ou_il_est_ouvert(monde):
    """Documentation retirée de la version publique."""
    ecran, haut = monde.page, f'/locataires/{LOC}/sortie'
    ecran.goto(monde.origine + haut)
    adresse = lambda: monde.page.url.split('?')[0].split('#')[0]   # noqa: E731
    _calculer(ecran, '2027-05-12')
    assert _valeurs(ecran) == ('2027-05-12', '2027-05-12', '394.84', '394.84') and adresse() == monde.origine + haut
    _calculer(ecran, '2027-05-10')
    assert _valeurs(ecran) == ('2027-05-10', '2027-05-10', '329.03', '329.03') and adresse() == monde.origine + haut
    _calculer(ecran, '2027-05-12')
    assert monde.questions == []

    assert ecran.locator('[name=date_sortie]').count() == 2
    averti = ecran.locator('#date_non_calculee')
    assert not averti.is_visible()
    ecran.locator('form[data-carte-formulaire] [name=date_sortie]').fill('2027-05-10')
    assert averti.is_visible() and '12/05/2027' in averti.inner_text()

    ecran.locator('[name=dg_autres]').fill('100')
    ecran.locator('[name=notes_edl]').fill('Note fictive')
    ecran.locator('[name=exception_edl_sortie]').check()
    ecran.locator('[name=exception_edl_note]').fill('Essai')
    ecran.locator('[name=remise_cles]').fill('2027-05-10')
    _confirmer(ecran)
    ecran.get_by_text('Retenue sur loyers recalculée au 10/05/2027 : 329,03 € au lieu de 394,84 €').first.wait_for()
    ecran.wait_for_load_state('load')
    assert _valeurs(ecran) == ('2027-05-10', '2027-05-10', '329.03', '329.03') and adresse() == monde.origine + haut
    assert ecran.locator('#montant_restitue').inner_text() == '1370.97 €'
    assert ecran.locator('[name=notes_edl]').input_value() == 'Note fictive'
    assert ecran.get_by_text('Les montants affichés sont ceux du 10/05/2027').filter(visible=True).count() == 0
    assert _lire(monde.db, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Actif'}]

    _confirmer(ecran)
    ecran.get_by_text('Montant à restituer').first.wait_for()
    ecran.get_by_text('Établi le').first.wait_for()
    assert _lire(monde.db, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Sorti'}]
    assert _lire(monde.db, "SELECT retenue_loyers, retenue_autres, montant_restitue FROM restitutions_dg") == [
        {'retenue_loyers': 32903, 'retenue_autres': 10000, 'montant_restitue': 137097}]
