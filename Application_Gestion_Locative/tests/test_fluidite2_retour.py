"""Documentation retirée de la version publique."""
from urllib.parse import parse_qs, urlsplit

import pytest

from services import navigation_unifiee

_CIBLE = 'parametres.portefeuille_visuel'

@pytest.fixture
def signatures(monkeypatch):
    appels = []
    originale = navigation_unifiee.signer_retour

    def compter(destination):
        appels.append(destination)
        return originale(destination)

    monkeypatch.setattr(navigation_unifiee, 'signer_retour', compter)
    return appels

def _jeton(lien):
    return parse_qs(urlsplit(lien).query)['nav_retour'][0]

def test_une_page_de_cinquante_liens_signe_une_fois(app_test, signatures):
    with app_test.application.test_request_context('/aujourdhui?page=1'):
        liens = [navigation_unifiee.nav_url(_CIBLE, rang=rang) for rang in range(50)]
        retours = {navigation_unifiee.lire_retour(_jeton(lien)) for lien in liens}
    assert len(signatures) == 1
    assert retours == {'/aujourdhui?page=1'}

def test_deux_requetes_d_un_meme_contexte_d_application_ont_chacune_leur_jeton(app_test, signatures):
    application = app_test.application
    lus = []
    with application.app_context():
        for adresse in ('/aujourdhui?page=1', '/aujourdhui?page=2'):
            with application.test_request_context(adresse):
                lien = navigation_unifiee.nav_url(_CIBLE)
                navigation_unifiee.nav_url(_CIBLE)
                lus.append(navigation_unifiee.lire_retour(_jeton(lien)))
    assert lus == ['/aujourdhui?page=1', '/aujourdhui?page=2']
    assert len(signatures) == 2

def test_une_adresse_refusee_ne_donne_aucun_retour_et_n_est_jugee_qu_une_fois(app_test, signatures):
    with app_test.application.test_request_context('/aujourdhui?export=csv'):
        liens = [navigation_unifiee.nav_url(_CIBLE) for _ in range(3)]
    assert not any('nav_retour' in lien for lien in liens)
    assert len(signatures) == 1
