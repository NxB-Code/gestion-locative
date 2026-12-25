"""Documentation retirée de la version publique."""
from jinja2 import Environment, FileSystemLoader
import pytest

from .test_vc01_concurrence import APP, browser, page, parent, repondre, resultat

@pytest.mark.parametrize('retour,visible', [
    ('/cartographie-patrimoine?origine=carte#carte=exemple', False),
    ('/flux?annee=2026&page=2#periode', True),
    (None, False),
])
def test_retour_carte_redondant_retire_retour_liste_conserve(retour, visible):
    environnement = Environment(loader=FileSystemLoader(APP / 'templates'))
    html = environnement.get_template('_fiche_contexte.html').render(
        carte_interne=True, fiche_contexte={'titre': 'Contexte fictif', 'chemin': ['Bien fictif'],
                                         'retour_url': retour, 'retour_libelle': 'Retour utile'},
        url_for=lambda endpoint: '/cartographie-patrimoine')
    assert ('class="fiche-retour"' in html) is visible
    if visible:
        assert retour in html
    if retour and not visible:
        assert 'data-fiche-retour-carte="1"' in html
    assert 'Contexte fictif' in html
