"""Documentation retirée de la version publique."""
from datetime import date

import pytest
from bs4 import BeautifulSoup

import db.frais_avances as frais
import pdf_service
from db.loyers import get_locataire_pour_avis
from routes.locatif.avis import _calculer_montants_avis
from tests.test_chasse2_sortie import LOC, _lire
from tests.test_frais_avances import DEP, _demander, _frais, _semer
from tests.test_paye_par_locataire import _noter_le_paiement
from tests.test_v11_regul_payee import _lisse

CASES = {'solde_anterieur': 0, 'periode': 65800, 'total': 65800, 'regle': 0, 'net': 65800}

@pytest.fixture(autouse=True)
def _jour_fige(monkeypatch):
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2026, 10, 15))

def _un_frais(mois='2026-10', paye=''):
    return {'nature': 'Bip de garage', 'mois': mois, 'date_paiement': paye, 'montant': 4530}

@pytest.mark.parametrize('ligne, mois, attendu', [
    (_un_frais(), '2026-10', (0, 70330, 70330, 0, 70330)),
    (_un_frais(paye='2026-10-05'), '2026-10', (0, 70330, 70330, 4530, 65800)),
    (_un_frais('2026-09'), '2026-10', (4530, 65800, 70330, 0, 70330)),
    (_un_frais('2026-09', paye='2026-10-01'), '2026-10', (4530, 65800, 70330, 4530, 65800)),
    (_un_frais('2026-09', paye='2026-09-30'), '2026-10', (0, 65800, 65800, 0, 65800)),
    (_un_frais('2026-11'), '2026-10', (0, 65800, 65800, 0, 65800)),
])
def test_les_cases_avec_les_frais(app_test, ligne, mois, attendu):
    cases = frais.cases_avec_frais(dict(CASES), frais.frais_du_mois([ligne], mois))
    assert tuple(cases[c] for c in ('solde_anterieur', 'periode', 'total', 'regle', 'net')) == attendu

def _page(client, adresse):
    reponse = client.get(adresse)
    assert reponse.status_code == 200
    soupe = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    return soupe, _lisse(soupe.get_text(' '))

def test_l_avis_porte_la_rubrique_et_le_meme_total_partout(app_test, db_test):
    _semer(db_test)
    avis = f'/avis/{LOC}?mois=2026-10'
    sans, _ = _page(app_test, avis)
    assert sans.find(class_='frais-avance') is None
    _demander(app_test)

    soupe, texte = _page(app_test, avis)
    ligne = _lisse(soupe.find(class_='frais-avance').get_text(' '))
    assert 'Bip de garage' in ligne and '45,30' in ligne
    assert frais.RUBRIQUE_DOCUMENT in texte and '703,30' in texte
    montants = _calculer_montants_avis(get_locataire_pour_avis(LOC), '2026-10')
    assert (montants['loyer'], montants['charges'], montants['total']) == (61100, 4700, 70330)

@pytest.mark.parametrize('adresse', ['/avis?mois=2026-10', '/avis/envoyer-mois?mois=2026-10'])
def test_les_deux_listes_portent_le_meme_total_et_le_disent(app_test, db_test, adresse):
    _semer(db_test)
    soupe, _ = _page(app_test, adresse)
    assert soupe.find(attrs={'data-testid': 'dont-frais-avances'}) is None
    _demander(app_test)
    soupe, texte = _page(app_test, adresse)
    assert '703,30' in texte
    assert _lisse(soupe.find(attrs={'data-testid': 'dont-frais-avances'}).get_text(' ')) == _lisse('dont frais avancés : 45,30 €')

def test_le_frais_du_mois_d_avant_passe_dans_le_solde_anterieur(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    _noter_le_paiement(app_test, flux['id_transaction'], montant='658.00', date_paiement='2026-10-05',
                       mode_paiement='Virement')
    montants = _calculer_montants_avis(get_locataire_pour_avis(LOC), '2026-11')
    assert (montants['report'], montants['total_brut'], montants['total']) == (0, 65800, 70330)
    soupe, texte = _page(app_test, f'/avis/{LOC}?mois=2026-11')
    assert soupe.find(class_='frais-avance') is None
    assert '45,30' in texte and '703,30' in texte

def _page_remise(client, adresse, monkeypatch):
    """Documentation retirée de la version publique."""
    rendus = []
    with monkeypatch.context() as m:
        m.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
        m.setattr(pdf_service, 'get_pdf_engine', lambda: 'fictif')
        assert client.get(adresse + '/pdf').status_code == 200
    soupe = BeautifulSoup(rendus[-1], 'html.parser')
    return soupe, _lisse(soupe.get_text(' '))

def test_loyer_paye_frais_du_la_quittance_reste_une_quittance(app_test, db_test, monkeypatch):
    _semer(db_test)
    _demander(app_test)
    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    _noter_le_paiement(app_test, flux['id_transaction'], montant='658.00', date_paiement='2026-10-05',
                       mode_paiement='Virement')
    adresse = f"/quittances/{flux['id_transaction']}"
    for soupe, texte in (_page(app_test, adresse), _page_remise(app_test, adresse, monkeypatch)):
        assert 'quittance de loyer' in texte.lower() and 'reçu de paiement' not in texte.lower()
        assert _lisse(soupe.find(attrs={'data-testid': 'frais-restant-dus'}).get_text(' ')) == _lisse(
            'Frais avancés restant dus : 45,30 €, hors loyer et charges.')

    (ligne,) = _frais(db_test)
    app_test.post(f"/depenses/{DEP}/frais/{ligne['id']}/paiement",
                  data={'date_paiement': '2026-10-06', 'moyen': 'Virement'})
    for soupe, texte in (_page(app_test, adresse), _page_remise(app_test, adresse, monkeypatch)):
        assert soupe.find(attrs={'data-testid': 'frais-restant-dus'}) is None
        assert 'Bip de garage' in soupe.find(class_='frais-avance').get_text(' ')
    assert '703,30' in texte
