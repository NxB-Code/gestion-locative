"""Documentation retirée de la version publique."""
import html

import pytest
from bs4 import BeautifulSoup

from db.depot_garantie import PHRASE_LOYER_GARDE
from db.fiscal.encaissements import encaisse_societe
from db.fiscal.synthese_2044 import get_synthese_2044
from db.loyers import generer_flux_mensuels, get_impayes
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire, _texte
from tests.test_paye_par_locataire import _noter_le_paiement
from tests.test_sortie_depot_navigateur import browser, monde  # noqa: F401  (fixtures)
from tests.test_v11_retenue_depot import PHRASE, _regulariser

SOC = 'soc_s'
DEPART = '2026-10-31'
SORTIE = f'/locataires/{LOC}/sortie'
MOTIF = ' Écrivez le mois dans le motif.'

def _semer(db, *, mois=('2026-10',), depot=65800):
    _locataire(db, entree=f'{mois[0]}-01', loyer=61100, charges=4700, depot=depot)
    for m in mois:
        generer_flux_mensuels(m)

def _aide(client, adresse):
    """Documentation retirée de la version publique."""
    reponse = client.get(adresse)
    assert reponse.status_code == 200
    bloc = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').find(attrs={'data-testid': 'loyer-garde'})
    return bloc and (' '.join(html.unescape(bloc.find(class_='alert').get_text()).split()), bloc.has_attr('open'))

def _partir(client, loyers, autres, depot='658.00'):
    client.post(SORTIE, data=_envoi_du_10_mai(date_sortie=DEPART, date_proposee=DEPART, remise_cles=DEPART, dg_montant=depot,
                                              dg_loyers=loyers, retenue_proposee=loyers, dg_autres=autres))
    (ligne,) = _lire(client.base, 'SELECT retenue_loyers, retenue_autres, montant_restitue FROM restitutions_dg')
    return ligne['retenue_loyers'], ligne['retenue_autres'], ligne['montant_restitue']

@pytest.fixture
def client(app_test, db_test):
    app_test.base = db_test
    return app_test

@pytest.mark.parametrize('depot, rendu, bilan', [(65800, 0, 'Compte soldé'), (90000, 24200, '242,00')])
def test_les_deux_gestes_du_depart_a_la_2044(client, db_test, depot, rendu, bilan):
    _semer(db_test, depot=depot)
    assert _aide(client, SORTIE) == (PHRASE_LOYER_GARDE, True)
    assert _aide(client, f'/dg/{LOC}') == (PHRASE_LOYER_GARDE + MOTIF, True)

    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    _noter_le_paiement(client, flux['id_transaction'], montant='658.00', date_paiement=DEPART, mode_paiement='Virement')
    assert _aide(client, SORTIE) == (PHRASE_LOYER_GARDE, False)
    assert _partir(client, '0', '658.00', f'{depot / 100:.2f}') == (0, 65800, rendu)

    assert encaisse_societe(SOC, 2026)['ttc'] == 65800
    assert get_synthese_2044(SOC, 2026)['lignes']['211']['montant'] == 61100
    assert get_impayes() == []
    texte = _texte(client.get(SORTIE + '/bilan'))
    assert bilan in texte and 'gardés en trop' not in texte
    assert client.get(f'/dg/{LOC}/lettre').status_code == 200

def test_sans_les_deux_gestes_le_loyer_garde_ne_compte_pas(client, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    assert _partir(client, '658.00', '0') == (65800, 0, 0)
    assert encaisse_societe(SOC, 2026)['ttc'] == 0

def test_dette_plus_grande_que_le_depot(client, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, mois=('2026-09', '2026-10'))
    (flux,) = _lire(db_test, "SELECT id_transaction FROM flux_financiers WHERE mois_facturation = '2026-09'")
    _noter_le_paiement(client, flux['id_transaction'], montant='658.00', date_paiement=DEPART, mode_paiement='Virement')
    assert _aide(client, SORTIE) == (PHRASE_LOYER_GARDE, True)

    assert _partir(client, '0', '658.00') == (0, 65800, 0)

    assert encaisse_societe(SOC, 2026)['ttc'] == 65800
    assert [ligne['montant_du'] for ligne in get_impayes()] == [65800]

def _page_du_depot(client, loyers, autres, coche=False, motif='Loyer d’octobre 2026'):
    """Documentation retirée de la version publique."""
    page = client.post(f'/dg/{LOC}', data={
        'montant_dg': '900.00', 'retenue_loyers': loyers, 'retenue_degradations': '0', 'retenue_nettoyage': '0',
        'retenue_autres': autres, 'motif_deductions': motif, 'statut': 'En cours', 'date_remise_cles': DEPART,
        'date_restitution': '2026-11-20', **({'autre_somme': '1'} if coche else {})}, follow_redirects=True)
    ligne = _lire(client.base, 'SELECT retenue_loyers, retenue_autres, montant_restitue FROM restitutions_dg '
                               'ORDER BY rowid DESC LIMIT 1')[0]
    return _texte(page), tuple(ligne.values())

def test_loyer_garde_avec_un_complement_de_charges_et_une_provision(client, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, depot=90000)
    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    _noter_le_paiement(client, flux['id_transaction'], montant='658.00', date_paiement=DEPART, mode_paiement='Virement')
    assert _partir(client, '0', '658.00', '900.00') == (0, 65800, 24200)
    _regulariser(db_test, 4737, 'A régulariser')
    lettre, bilan = f'/dg/{LOC}/lettre', SORTIE + '/bilan'

    page, ligne = _page_du_depot(client, '0', '658.00')
    assert 'la régularisation des charges de 2026 (47,37' in page.replace('\xa0', ' ') and ligne == (0, 65800, 24200)

    page, ligne = _page_du_depot(client, '47.37', '658.00')
    assert ligne == (4737, 65800, 19463)
    assert client.get(lettre).status_code == 200 and '194,63' in _texte(client.get(lettre))
    assert 'gardés en trop' not in _texte(client.get(bilan)) and 'Le logiciel compte déjà' not in _texte(client.get(bilan))

    page, ligne = _page_du_depot(client, '97.37', '658.00')
    assert ligne == (9737, 65800, 14463) and client.get(lettre).status_code == 302
    assert "C'est la provision sur charges ? Dites-le dans le motif" in _texte(client.get(bilan))

    page, ligne = _page_du_depot(client, '97.37', '658.00', motif='Loyer d’octobre 2026 — ' + PHRASE)
    assert ligne == (9737, 65800, 14463) and client.get(lettre).status_code == 200

    page, ligne = _page_du_depot(client, '705.37', '0')
    assert ligne == (70537, 0, 19463)
    assert client.get(lettre).status_code == 302 and 'gardés en trop' in _texte(client.get(bilan))

    assert encaisse_societe(SOC, 2026)['ttc'] == 65800

@pytest.mark.parametrize('sql', [
    "UPDATE societes SET regime_fiscal = 'IS'",
    "UPDATE societes SET regime_fiscal = 'LMNP'",
    "UPDATE biens SET regime_location = 'Meublé'",
    "UPDATE biens SET gestion_deleguee = 1",
    "DELETE FROM flux_financiers",
])
def test_l_aide_se_tait_quand_elle_serait_fausse(client, db_test, sql):
    _semer(db_test)
    _executer(db_test, sql)
    assert _aide(client, SORTIE) is None and _aide(client, f'/dg/{LOC}') is None

def test_au_clavier_et_sur_un_telephone(monde):  # noqa: F811
    ecran = monde.page
    for adresse, case in ((SORTIE, 'dg_loyers'), (f'/dg/{LOC}', 'retenue_loyers')):
        ecran.set_viewport_size({'width': 1440, 'height': 1000})
        ecran.goto(monde.origine + adresse, wait_until='load')
        aide = ecran.locator('[data-testid=loyer-garde]')
        texte, resume = aide.locator('.alert'), aide.locator('summary')
        assert texte.is_visible() and PHRASE_LOYER_GARDE in ' '.join(texte.inner_text().split())
        resume.focus()
        ecran.keyboard.press('Enter')
        assert not texte.is_visible() and 'Vous gardez un loyer impayé ?' in resume.inner_text()
        ecran.keyboard.press('Enter')
        assert texte.is_visible()
        ecran.keyboard.press('Tab')
        assert ecran.evaluate('document.activeElement.id') == case
        ecran.set_viewport_size({'width': 390, 'height': 844})
        assert aide.evaluate('e => e.scrollWidth <= e.clientWidth')
