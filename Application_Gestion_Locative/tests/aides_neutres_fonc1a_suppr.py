"""Documentation retirée de la version publique."""
from bs4 import BeautifulSoup

def _alertes(reponse):
    """Documentation retirée de la version publique."""
    soup = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    return [(' '.join(a.get_text(' ').split()), [l['href'] for l in a.select('a.alert-link')])
            for a in soup.select('div.alert[role=alert]') if a.get('data-testid') != 'banque-a-verifier']
