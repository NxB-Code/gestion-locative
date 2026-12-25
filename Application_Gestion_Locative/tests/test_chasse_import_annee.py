"""Documentation retirée de la version publique."""
import os

import pytest

from tests.test_chasse_import_type import (  # noqa: F401  (fixtures et gestes partagés)
    analyser, client_app, db_import, imports, lignes, sauvegarder,
)

@pytest.mark.parametrize(('saisie', 'date', 'attendue'), [
    ('', '2029-01-15', 2029),
    ('2028', '2029-01-15', 2028),
    ('2028', '', 2028),
    ('', '', None),
    ('', '²²²²-01-01', None),
])
def test_l_annee_d_un_document_importe(imports, saisie, date, attendue):  # noqa: F811
    adresse = analyser(imports, bien='bien_imp_A')
    reponse = sauvegarder(imports, adresse, type_document='Autre', id_bien='bien_imp_A', annee_document=saisie,
                          date_document=date)
    assert reponse.status_code == 302
    [document] = lignes(imports, "SELECT annee_document, chemin_fichier_absolu FROM documents")
    assert document['annee_document'] == attendue
    if attendue:
        assert os.path.basename(os.path.dirname(document['chemin_fichier_absolu'])) == str(attendue)
