"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.core import get_db_context
from db.operations import liens_ligne_releve
from tests.test_fonc1a_c2_derapprocher import LIGNE, _semis

class _ConnexionEnPanneSurLaTva:
    def __init__(self, connexion, message):
        self._connexion = connexion
        self._message = message
        self.requetes_tva = 0

    def execute(self, requete, parametres=()):
        if 'tva_prelevements' in requete:
            self.requetes_tva += 1
            raise sqlite3.OperationalError(self._message)
        return self._connexion.execute(requete, parametres)

def test_m12_une_base_sans_le_suivi_de_la_tva_ne_designe_aucun_prelevement(db_test):
    _semis(db_test)
    with get_db_context() as conn:
        enveloppe = _ConnexionEnPanneSurLaTva(conn, 'no such table: tva_prelevements')
        assert liens_ligne_releve(LIGNE, enveloppe) == []
    assert enveloppe.requetes_tva == 1

@pytest.mark.parametrize('message', ['database is locked', 'database table is locked', 'disk I/O error'])
def test_m12_une_base_verrouillee_ou_en_panne_n_est_pas_lue_comme_aucun_prelevement(db_test, message):
    _semis(db_test)
    with get_db_context() as conn:
        enveloppe = _ConnexionEnPanneSurLaTva(conn, message)
        with pytest.raises(sqlite3.OperationalError, match=message):
            liens_ligne_releve(LIGNE, enveloppe)
    assert enveloppe.requetes_tva == 1
