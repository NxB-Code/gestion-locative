"""Documentation retirée de la version publique."""
import threading
import time

from db import gestion
from tests.test_ca3abis3a_lecture_sans_ecriture import bd, LOC_A, _sql  # noqa: F401

def test_c_double_clic_simultane_un_seul_bail(bd, monkeypatch):
    origine = gestion.bail_legacy_depuis_fiche

    def lente(conn, id_locataire):
        resultat = origine(conn, id_locataire)
        time.sleep(0.4)
        return resultat

    monkeypatch.setattr(gestion, 'bail_legacy_depuis_fiche', lente)
    resultats, erreurs = [], []

    def clic():
        try:
            resultats.append(gestion.materialiser_bail_legacy(LOC_A))
        except Exception as exc:              # noqa: BLE001
            erreurs.append(repr(exc))

    fils = [threading.Thread(target=clic) for _ in range(2)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    baux = _sql(bd, "SELECT id_bail, version FROM baux WHERE id_locataire = ?", (LOC_A,))
    journal = _sql(bd, "SELECT id_action FROM journal_audit WHERE entite_type = 'bail'")
    print('\nresultats', resultats, 'erreurs', erreurs, 'baux', baux, 'journal', len(journal))
    assert len(baux) == 1, baux
