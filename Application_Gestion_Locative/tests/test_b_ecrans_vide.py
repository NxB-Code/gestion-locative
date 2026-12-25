"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

from tests.test_espace_documents import bibliotheque  # noqa: F401  (fixture importée nommément)

SANS_SOCIETE = 'Aucune pièce dans ce périmètre.'

def _vides(client, adresse):
    reponse = client.get(adresse)
    assert reponse.status_code == 200
    soupe = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    return [' '.join(p.get_text(' ').split()) for p in soupe.select('.eo-liste .eo-vide')]

@pytest.mark.parametrize('adresse, societe', [
    ('/espace/documents?id_societe=DOC-S3', 'SCI Vide'),
    ('/espace/documents?id_societe=DOC-S1&q=introuvable', 'SCI Documents 1'),
])
def test_avec_une_societe_le_message_la_nomme(bibliotheque, adresse, societe):
    client, _ = bibliotheque
    assert _vides(client, adresse) == [f'Aucune pièce dans ce périmètre : société {societe}. '
                                       'Choisissez « Toutes les sociétés » pour chercher partout.']

def test_sans_societe_le_message_est_inchange(bibliotheque):
    client, _ = bibliotheque
    assert _vides(client, '/espace/documents?q=introuvable') == [SANS_SOCIETE]

def test_des_pieces_trouvees_ne_disent_rien(bibliotheque):
    client, _ = bibliotheque
    assert _vides(client, '/espace/documents?id_societe=DOC-S1') == []
