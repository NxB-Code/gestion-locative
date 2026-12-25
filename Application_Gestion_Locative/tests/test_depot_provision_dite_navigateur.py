"""Documentation retirée de la version publique."""
from playwright.sync_api import expect

from db.depot_virements import CASE_MAL_NOTEE
from tests.test_chasse2_sortie import _executer
from tests.test_depot_provision_dite import NATUREL, PROVISION, REQUETE, _dite, _payer
from tests.test_v11_reste_depot import DEPOT, _par_le_depot
from tests.test_v11_reste_depot_navigateur import browser, page  # noqa: F401

AUTRE_CASE = (' Un impayé noté payé avec la somme gardée ? Passez-le de « Loyers et charges dus » à « Autres retenues »,'
              ' et écrivez le mois dans le motif.')

def _ouvrir(page, app_test, db_test, motif):  # noqa: F811
    _executer(db_test, 'DELETE FROM regularisations_charges')
    _payer(db_test, 70000)
    _par_le_depot(app_test, retenue_loyers='200.00', statut='En cours', motif_deductions=motif, **{CASE_MAL_NOTEE: '1'})
    page.goto(page.url.split('/locataires/')[0] + DEPOT)
    return page.locator('#retenue_loyers'), page.locator('#motif_deductions'), page.get_by_test_id('provision-dite')

def test_la_provision_suit_la_case_et_le_motif(page, app_test, db_test):  # noqa: F811
    case, motif, zone = _ouvrir(page, app_test, db_test, '')
    expect(zone).to_have_text('')

    case.fill('360')
    expect(zone).to_have_text('')
    motif.fill(PROVISION)
    expect(zone).to_have_text('Dont provision sur charges : 160,00 €.' + AUTRE_CASE)
    motif.fill('Approvisionnement, provisionné')
    expect(zone).to_have_text('')
    motif.fill('PROVISIONS')
    case.fill('360.01')
    expect(zone).to_have_text('Dont provision sur charges : 160,00 €. Au plus 20 % du dépôt : ce qui dépasse est à rendre.' + AUTRE_CASE)

def test_un_loyer_paye_ne_se_montre_pas_en_provision_tant_que_rien_ne_change(page, app_test, db_test):  # noqa: F811
    _case, motif, zone = _ouvrir(page, app_test, db_test, NATUREL)
    _payer(db_test, 80000)
    page.reload()
    expect(zone).to_have_text('Dont provision sur charges : 0,00 €. Pour en garder une, changez la case ou le motif.')

    motif.fill(PROVISION)
    expect(zone).to_have_text('Dont provision sur charges : 100,00 €.' + AUTRE_CASE)
    page.locator('#btnEnregistrerDG').click()
    page.wait_for_url('**/dg')
    assert _dite(db_test) == 10000

def test_la_provision_deja_dite_reste_la_meme_et_le_forfait_la_refuse(page, app_test, db_test):  # noqa: F811
    """Documentation retirée de la version publique."""
    _case, motif, zone = _ouvrir(page, app_test, db_test, '')
    _par_le_depot(app_test, retenue_loyers='360.00', statut='En cours', motif_deductions=PROVISION)
    _payer(db_test, 80000)
    page.reload()
    motif.fill(f'{PROVISION}.')
    expect(zone).to_have_text('Dont provision sur charges : 160,00 €.' + AUTRE_CASE)
    _payer(db_test, 60000)
    page.reload()
    expect(zone).to_have_text('Dont provision sur charges : 60,00 €.' + AUTRE_CASE)

    _executer(db_test, REQUETE['forfait'])
    page.reload()
    expect(zone).to_contain_text('pas permise pour ce bail')
