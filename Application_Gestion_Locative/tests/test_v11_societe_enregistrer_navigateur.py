"""Documentation retirée de la version publique."""
import pytest

pytest.importorskip('playwright.sync_api')

from db.fiscal.deficits_is import lire_deficits_is_initial  # noqa: E402
from db.tva_periodicite import periodicite_tva  # noqa: E402
from tests.test_ir4b_navigateur import page_2072  # noqa: E402,F401  (serveur local et page)
from tests.test_v11_societe_enregistrer import FICHE, SOC, _societe  # noqa: E402
from tests.test_vc01_concurrence import browser  # noqa: E402,F401

PERTE = 'Un autre bloc de cette page porte des réponses non enregistrées : elles seront perdues.'
QUESTION = PERTE + ' Continuer quand même ?'
SUPPRIMER = 'Supprimer les déficits reportables enregistrés pour cette société ?'
DEFICITS, SUPPRESSION = 'text=Enregistrer les déficits', '[data-testid=deficits-is-supprimer]'
CARTE = pytest.mark.parametrize('suffixe', ['', '?carte_interne=1'], ids=['page', 'carte'])

def _ouvrir(page, origine, suffixe=''):
    """Documentation retirée de la version publique."""
    natives = []
    page.on('dialog', lambda dialogue: natives.append(dialogue.type))
    page.goto(origine + FICHE + suffixe, wait_until='networkidle')
    page.evaluate("document.querySelectorAll('details.fiche-section').forEach(d => { d.open = true; })")
    return natives

def _question(page):
    """Documentation retirée de la version publique."""
    page.wait_for_selector('#confirmation-page-modale.show', state='visible')
    page.wait_for_function("document.activeElement && document.activeElement.hasAttribute('data-confirmation-annuler')")
    return page.text_content('[data-confirmation-message]')

def _annuler(page):
    page.click('[data-confirmation-annuler]')
    page.wait_for_selector('#confirmation-page-modale', state='hidden')

def _confirmer(page, lu):
    """Documentation retirée de la version publique."""
    page.click('[data-confirmation-ok]')
    for _ in range(100):
        if lu():
            return
        page.wait_for_timeout(100)
    raise AssertionError("rien n'a été enregistré après « Confirmer »")

@CARTE
def test_refuser_garde_les_reponses_de_tva_a_l_ecran(app_test, db_test, page_2072, suffixe):  # noqa: F811
    page, origine = page_2072
    _societe(db_test)
    natives = _ouvrir(page, origine, suffixe)
    page.check('#periodicite_tva_mensuelle')
    page.fill('#deficits_is_montant', '10')
    page.click(DEFICITS)
    assert _question(page) == QUESTION
    _annuler(page)
    assert page.is_checked('#periodicite_tva_mensuelle') and page.input_value('#deficits_is_montant') == '10'
    assert lire_deficits_is_initial(SOC) is None and periodicite_tva(SOC) == 'trimestrielle' and natives == []

@CARTE
def test_confirmer_enregistre_les_deficits_seuls_sans_seconde_question(app_test, db_test, page_2072, suffixe):  # noqa: F811
    page, origine = page_2072
    _societe(db_test)
    natives = _ouvrir(page, origine, suffixe)
    page.check('#periodicite_tva_mensuelle')
    page.fill('#deficits_is_montant', '10')
    page.click(DEFICITS)
    assert _question(page) == QUESTION
    _confirmer(page, lambda: lire_deficits_is_initial(SOC))
    page.wait_for_selector('#confirmation-page-modale', state='hidden')
    assert lire_deficits_is_initial(SOC)['montant_centimes'] == 1000 and periodicite_tva(SOC) == 'trimestrielle' and natives == []

def test_rien_d_autre_en_cours_aucune_question(app_test, db_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _societe(db_test)
    natives = _ouvrir(page, origine)
    page.fill('#deficits_is_montant', '10')
    with page.expect_navigation():
        page.click(DEFICITS)
    assert natives == [] and lire_deficits_is_initial(SOC)['montant_centimes'] == 1000

def test_enregistrer_la_societe_demande_aussi_pour_un_montant_en_cours(app_test, db_test, page_2072):  # noqa: F811
    page, origine = page_2072
    _societe(db_test)
    natives = _ouvrir(page, origine)
    page.fill('#deficits_is_montant', '10')
    page.check('#periodicite_tva_mensuelle')
    page.click('text=Enregistrer la société')
    assert 'ne sont pas enregistrées' in _question(page)
    _annuler(page)
    assert periodicite_tva(SOC) == 'trimestrielle' and page.input_value('#deficits_is_montant') == '10' and natives == []

@CARTE
def test_supprimer_annonce_aussi_la_perte_d_une_autre_saisie(app_test, db_test, page_2072, suffixe):  # noqa: F811
    """Documentation retirée de la version publique."""
    page, origine = page_2072
    _societe(db_test)
    app_test.post(f'/societes/{SOC}/deficits_is/enregistrer', data={'deficits_is_montant': '10,00', 'deficits_is_exercice': '2024'})
    natives = _ouvrir(page, origine, suffixe)
    page.click(SUPPRESSION)
    assert _question(page) == SUPPRIMER
    _annuler(page)
    page.check('#periodicite_tva_mensuelle')
    page.click(SUPPRESSION)
    assert _question(page) == PERTE + '\n' + SUPPRIMER
    _annuler(page)
    assert page.is_checked('#periodicite_tva_mensuelle') and lire_deficits_is_initial(SOC)['montant_centimes'] == 1000
    page.click(SUPPRESSION)
    _question(page)
    _confirmer(page, lambda: lire_deficits_is_initial(SOC) is None)
    assert periodicite_tva(SOC) == 'trimestrielle' and natives == []
