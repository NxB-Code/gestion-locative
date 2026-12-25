"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from services.refus_metier import RefusMetier
from tests.test_revision_irl_serie import calc, contrat  # noqa: F401

def _motif(base, today):
    with pytest.raises(RefusMetier) as refus:
        calc(base, today=today)
    return str(refus.value)

def _regler(base, premiere, annee, demande, derniere=''):
    with sqlite3.connect(base) as c:
        c.execute("UPDATE contrats_revision_irl SET premiere_echeance=?, premiere_annee_indice=?, date_demande=? "
                  "WHERE id_locataire='LA'", (premiere, annee, demande))
        c.execute("UPDATE locataires SET date_derniere_revision=? WHERE id_locataire='LA'", (derniere,))

def test_demande_avant_la_premiere_echeance(contrat):
    _regler(contrat, '2027-01-01', 2026, '2026-12-15')
    motif = _motif(contrat, today=date(2026, 12, 20))
    assert 'Votre demande du 15/12/2026 précède l’échéance du 01/01/2027.' in motif
    assert 'mettez 01/01/2027 comme « Date de demande »' in motif

def test_demande_avant_l_anniversaire_suivant_d_une_echeance_deja_revisee(contrat):
    _regler(contrat, '2026-03-01', 2025, '2027-02-15', derniere='2026-03-01')
    motif = _motif(contrat, today=date(2027, 2, 20))
    assert 'Votre demande du 15/02/2027 précède l’échéance du 01/03/2027.' in motif
    assert 'mettez 01/03/2027 comme « Date de demande »' in motif

def test_la_demande_deja_appliquee_garde_l_ancien_message(contrat):
    """Documentation retirée de la version publique."""
    _regler(contrat, '2026-03-01', 2025, '2026-03-01', derniere='2026-03-01')
    assert 'déjà été enregistrée pour cette échéance' in _motif(contrat, today=date(2026, 3, 5))
