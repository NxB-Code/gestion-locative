"""Documentation retirée de la version publique."""
import os
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest

from db.loyers import generer_flux_mensuels
from tests.test_bilan_retrouvable import (BILAN, CONFIRMER, CONGE, CORRIGER, DEPOT, FICHE, LIBELLE, REFUS, RENDU, RIEN_A_CONFIRMER, SORTIE,
                                          _depots, _sortir, _toute_la_base)
from tests.test_chasse2_sortie import _executer, _locataire
from tests.test_sortie_depot_navigateur import _confirmer, browser  # noqa: F401
from tests.test_v11_solde_depot_rendu import _partir

PROVISION = 'Provision sur charges, en attendant les comptes de la copropriété'
IMAGES = os.environ.get('BILAN_IMAGES')

@pytest.fixture
def serveur(app_test, db_test, browser):  # noqa: F811
    """Documentation retirée de la version publique."""
    from werkzeug.serving import make_server
    http = make_server('127.0.0.1', 0, app_test.application, threaded=True)
    origine = f'http://127.0.0.1:{http.server_port}'
    fil = Thread(target=http.serve_forever, daemon=True)
    fil.start()
    contexte = browser.new_context(viewport={'width': 1440, 'height': 1000})
    contexte.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origine + '/') else r.abort())
    erreurs = []

    def onglet():
        page = contexte.new_page()
        page.set_default_timeout(20000)
        page.on('pageerror', lambda e: erreurs.append(str(e)))
        return page
    try:
        yield SimpleNamespace(page=onglet(), onglet=onglet, origine=origine, app=app_test, db=db_test)
    finally:
        contexte.close()
        http.shutdown()
        http.server_close()
        fil.join(timeout=5)
    assert not erreurs, erreurs

def _parti(monde, **champs):
    """Documentation retirée de la version publique."""
    _locataire(monde.db)
    for mois in ('2026-04', '2026-05'):
        generer_flux_mensuels(mois)
    _executer(monde.db, "UPDATE flux_financiers SET total_encaisse_reel=102000, date_encaissement=mois_facturation || '-05'")
    _sortir(monde.app, monde.db, **champs)

def _chemin(page):
    return '/' + page.url.split('/', 3)[3].split('?')[0].split('#')[0]

def _au_bilan(ecran):
    ecran.wait_for_url(f'**{BILAN}*')
    ecran.get_by_text('Établi le').first.wait_for()

CHEMINS = {'fiche': FICHE, 'fiche lue': f'{FICHE}?vue_fiche=lecture', 'liste': '/locataires', 'traiter': '/dg', 'sortie': SORTIE, 'congé': CONGE}

@pytest.mark.parametrize('depart', CHEMINS)
def test_le_bilan_et_son_pdf_en_deux_clics(serveur, depart):
    _parti(serveur)
    ecran = serveur.page
    ecran.goto(serveur.origine + CHEMINS[depart])
    if depart == 'liste':
        ecran.locator('tbody').get_by_role('button', name='Autres actions').first.click()
    if depart == 'traiter':
        ecran.locator(f'a[href^="{DEPOT}"]', has_text='Traiter').first.click()
        ecran.wait_for_url(f'**{DEPOT}*')
    avant = _chemin(ecran)
    lien = ecran.get_by_role('link', name=LIBELLE)
    assert lien.count() == 1 and lien.is_visible()
    lien.click()
    _au_bilan(ecran)
    pdf = ecran.locator(f'a[href*="{BILAN}/pdf"]').first
    assert pdf.is_visible()
    reponse = ecran.request.get(serveur.origine + pdf.get_attribute('href'))
    assert reponse.status == 200 and reponse.body()[:5] == b'%PDF-'

    ecran.go_back()
    ecran.wait_for_url(f'**{avant}*')
    assert _chemin(ecran) == avant
    if depart == 'liste':
        ecran.locator('tbody').get_by_role('button', name='Autres actions').first.click()
    ecran.get_by_role('link', name=LIBELLE).click()
    _au_bilan(ecran)

def _remplir(ecran):
    formulaire = ecran.locator('form[data-carte-formulaire]:has([name=statut_dg])')
    for nom, valeur in (('date_sortie', '2026-05-10'), ('dg_loyers', '0'), ('remise_cles', '2026-05-10'),
                        ('exception_edl_note', 'Essai')):
        formulaire.locator(f'[name={nom}]').fill(valeur)
    formulaire.locator('[name=exception_edl_sortie]').check()
    formulaire.locator('[name=statut_dg]').select_option('Restitué')
    formulaire.locator('[name=date_restitution]').fill('2026-05-25')

def test_deux_onglets_la_seconde_sortie_est_refusee(serveur):
    _locataire(serveur.db)
    premier, second = serveur.page, serveur.onglet()
    for ecran in (premier, second):
        ecran.goto(serveur.origine + SORTIE)
        _remplir(ecran)
    _confirmer(premier)
    _au_bilan(premier)
    avant = _toute_la_base(serveur.db)
    _confirmer(second)
    second.get_by_text(REFUS).first.wait_for()
    assert second.get_by_text(RIEN_A_CONFIRMER).is_visible()
    assert second.get_by_role('button', name=CONFIRMER).count() == 0
    assert _toute_la_base(serveur.db) == avant and _depots(serveur.db) == [('Restitué', '2026-05-25', 0)]

    premier.go_back()
    premier.wait_for_url(f'**{SORTIE}*')
    if premier.get_by_role('button', name=CONFIRMER).count():
        _remplir(premier)
        _confirmer(premier)
        premier.wait_for_load_state('load')
    assert _depots(serveur.db) == [('Restitué', '2026-05-25', 0)]
    second.get_by_role('link', name=LIBELLE).first.click()
    _au_bilan(second)

def test_une_erreur_se_corrige_sur_la_page_du_depot_jusqu_au_solde(serveur):
    """Documentation retirée de la version publique."""
    _partir(serveur.app, serveur.db, 0, 100000, '300.00', 'Restitué')
    ecran = serveur.page

    def solde():
        ecran.goto(serveur.origine + BILAN)
        return ' '.join(ecran.locator('body').inner_text().split()).split('Synthèse — Solde de tout compte')[-1]
    assert '1 200,00 €' in solde()
    ecran.goto(serveur.origine + SORTIE)
    ecran.get_by_role('link', name=CORRIGER).click()
    ecran.wait_for_url(f'**{DEPOT}*')
    ecran.locator('#retenue_loyers').fill('500')
    assert ecran.locator('#statutRestitution').input_value() == 'Restitué'
    ecran.locator('#somme_mal_notee').check()
    ecran.locator('#btnEnregistrerDG').click()
    ecran.locator('#btnConfirmerRestitutionDG').click()
    ecran.get_by_text('Restitution enregistrée : 500.00').first.wait_for()
    texte = solde()
    assert '1 000,00 €' in texte and '1 200,00 €' not in texte

def test_provision_detaillee_depuis_le_bilan_la_lettre_rend_492(serveur):
    """Documentation retirée de la version publique."""
    _partir(serveur.app, serveur.db, 150000, 61200, '0', 'En cours')
    ecran = serveur.page
    ecran.goto(serveur.origine + DEPOT)
    ecran.locator('#deductions').fill('120')
    ecran.locator('[name=motif_deductions]').fill(PROVISION)
    ecran.locator('#btnEnregistrerDG').click()
    ecran.get_by_text('Restitution enregistrée : 492.00').first.wait_for()

    ecran.goto(serveur.origine + BILAN)
    assert ecran.get_by_role('link', name="Ouvrir l'écran de sortie du locataire").count() == 0
    ecran.get_by_role('link', name=CORRIGER).click()
    ecran.wait_for_url(f'**{DEPOT}*')
    assert ecran.locator('#deductions').input_value() == '120.00'
    assert ecran.locator('#statutRestitution').input_value() == 'En cours'
    assert ecran.locator('[name=motif_deductions]').input_value() == PROVISION
    ecran.locator('#retenue_autres').fill('120')
    ecran.locator('#btnEnregistrerDG').click()
    ecran.get_by_text('Restitution enregistrée : 492.00').first.wait_for()

    def lu(adresse):
        ecran.goto(serveur.origine + adresse)
        return ' '.join(ecran.locator('body').inner_text().split())
    solde = lu(BILAN).split('Synthèse — Solde de tout compte')[-1]
    assert 'Bilan à vérifier' not in solde and 'Le bailleur doit au locataire 492,00 €' in solde, solde[:200]
    lettre = lu(f'{DEPOT}/lettre')
    assert 'Montant net à vous restituer 492,00 €' in lettre and '612,00 €' in lettre
    assert '- 120,00 €' in lettre and PROVISION in lettre and 'Loyers et charges impayés' not in lettre

@pytest.mark.parametrize('theme', ['light', 'dark'])
@pytest.mark.parametrize('largeur', [1440, 375])
def test_les_liens_tiennent_dans_l_ecran(serveur, theme, largeur):
    """Documentation retirée de la version publique."""
    _parti(serveur, **RENDU)
    ecran = serveur.page
    ecran.set_viewport_size({'width': largeur, 'height': 900})
    ecran.goto(serveur.origine + FICHE)
    ecran.evaluate("theme => localStorage.setItem('gestionLocativeTheme', theme)", theme)

    def image(nom):
        if IMAGES:
            Path(IMAGES).mkdir(parents=True, exist_ok=True)
            ecran.screenshot(path=str(Path(IMAGES) / f'{nom}_{theme}_{largeur}.png'))

    def tient(lien, nom):
        lien.scroll_into_view_if_needed()
        cadre = lien.bounding_box()
        assert lien.is_visible() and cadre['x'] >= 0 and cadre['x'] + cadre['width'] <= largeur, (nom, cadre)
    for nom, adresse in (('fiche', FICHE), ('fiche_lue', f'{FICHE}?vue_fiche=lecture'), ('depot', DEPOT), ('sortie', SORTIE),
                         ('liste', '/locataires')):
        ecran.goto(serveur.origine + adresse)
        assert ecran.locator('html').get_attribute('data-theme') == theme
        if nom == 'liste':
            bouton = ecran.locator('tbody').get_by_role('button', name='Autres actions').first
            bouton.scroll_into_view_if_needed()
            bouton.click()
        liens = ecran.get_by_role('link', name=LIBELLE)
        assert liens.count() == (2 if nom == 'sortie' else 1), nom
        tient(liens.first, nom)
        image(nom)
        if nom == 'sortie':
            tient(ecran.get_by_role('link', name=CORRIGER), nom)
            image('sortie_bas')
