"""Documentation retirée de la version publique."""
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup

AUTRES = ['Tous', 'Locataires', 'Biens', 'Artisans', 'Regularisation']

def _boutons(client, adresse):
    reponse = client.get(adresse)
    assert reponse.status_code == 200, adresse
    soupe = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    return soupe.select('[aria-label="Scope documentaire"] a')

@pytest.mark.parametrize('adresse', ('/documents', '/documents?type=assurance', '/documents?type=bien'))
def test_le_bouton_assurance_a_disparu_les_autres_restent(app_test, adresse):
    boutons = _boutons(app_test, adresse)
    assert [b.get_text(strip=True) for b in boutons] == AUTRES
    assert all(parse_qs(urlsplit(b['href']).query).get('type') != ['assurance'] for b in boutons)
