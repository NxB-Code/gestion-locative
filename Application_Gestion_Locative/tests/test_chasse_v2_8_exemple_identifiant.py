"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

from validators import ValidationError, identifiant_valide, valider_bien, valider_locataire

REGLE = 'ne doit contenir que lettres sans accent, chiffres, tirets et traits bas, sans espace ni « / ». Exemple : '

def test_l_exemple_affiche_passe_la_validation(db_test, app_test):
    page = BeautifulSoup(app_test.get('/biens/ajouter').get_data(as_text=True), 'html.parser')
    exemple = page.select_one('#id_bien')['placeholder'].partition(':')[2].strip()
    assert exemple and identifiant_valide(exemple), exemple

@pytest.mark.parametrize('valider, champs, debut', [
    (valider_bien, {'id_bien': 'A-Aquila'}, "L'identifiant du bien "),
    (valider_locataire, {'id_locataire': 'LOC MARTIN'}, "L'identifiant "),
], ids=['bien', 'locataire'])
def test_le_refus_dit_la_regle_et_un_exemple_accepte(valider, champs, debut):
    with pytest.raises(ValidationError) as refus:
        valider(champs, mode='creation')
    message = next(m for m in refus.value.erreurs if m.startswith(debut))
    assert message.startswith(debut + REGLE), message
    assert identifiant_valide(message.rpartition('Exemple : ')[2].rstrip('.')), message
