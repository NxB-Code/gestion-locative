"""Documentation retirée de la version publique."""
from datetime import date

import pytest

from services.taches_a_faire import (
    URGENCE_AUJOURDHUI,
    URGENCE_PLUS_TARD,
    URGENCE_SEMAINE,
    _jours_restants,
    _tache_depuis_echeance,
    _urgence_depuis_priorite,
)

AUJ = date(2026, 1, 15)

def _item_flux(date_echeance):
    return {
        "type_echeance": "flux",
        "date_echeance": date_echeance,
        "id_ref": "loc_v5c",
        "libelle": "Loyer en attente",
    }

def test_j1_mois_a_venir_lu_comme_le_1er():
    """Documentation retirée de la version publique."""
    lu = _jours_restants("2026-02", AUJ)
    assert lu == 17, f"_jours_restants('2026-02', 15/01/2026) a rendu {lu!r}, attendu 17"

def test_j2_mois_en_cours_1er_passe():
    """Documentation retirée de la version publique."""
    lu = _jours_restants("2026-01", AUJ)
    assert lu == -14, f"_jours_restants('2026-01', 15/01/2026) a rendu {lu!r}, attendu -14"

def test_j3_temoin_date_iso_complete_inchangee():
    """Documentation retirée de la version publique."""
    lu = _jours_restants("2026-02-10", AUJ)
    assert lu == 26, f"_jours_restants('2026-02-10', 15/01/2026) a rendu {lu!r}, attendu 26"

@pytest.mark.parametrize("valeur", ["2026-13", "2026-2", "abc", "", None])
def test_j4_temoin_valeur_illisible_rend_none(valeur):
    """Documentation retirée de la version publique."""
    lu = _jours_restants(valeur, AUJ)
    assert lu is None, f"_jours_restants({valeur!r}, 15/01/2026) a rendu {lu!r}, attendu None"

def test_u1_loyer_de_mars_genere_en_janvier_plus_tard():
    """Documentation retirée de la version publique."""
    lu = _tache_depuis_echeance(_item_flux("2026-03"), AUJ)["urgence"]
    assert lu == URGENCE_PLUS_TARD, f"urgence lue {lu!r}, attendue {URGENCE_PLUS_TARD!r}"

def test_u2_temoin_mois_en_cours_non_paye_reste_en_retard():
    """Documentation retirée de la version publique."""
    lu = _tache_depuis_echeance(_item_flux("2026-01"), AUJ)["urgence"]
    assert lu == URGENCE_AUJOURDHUI, f"urgence lue {lu!r}, attendue {URGENCE_AUJOURDHUI!r}"

def test_u3_mois_commencant_dans_4_jours_cette_semaine():
    """Documentation retirée de la version publique."""
    lu = _tache_depuis_echeance(_item_flux("2026-01"), date(2025, 12, 28))["urgence"]
    assert lu == URGENCE_SEMAINE, f"urgence lue {lu!r}, attendue {URGENCE_SEMAINE!r}"

def test_i1_impaye_p1_mois_en_cours_en_retard():
    """Documentation retirée de la version publique."""
    lu = _urgence_depuis_priorite("P1", "2026-01", AUJ)
    assert lu == URGENCE_AUJOURDHUI, f"urgence lue {lu!r}, attendue {URGENCE_AUJOURDHUI!r}"

def test_i1b_impaye_p1_mois_echu_en_retard():
    """Documentation retirée de la version publique."""
    lu = _urgence_depuis_priorite("P1", "2025-12", AUJ)
    assert lu == URGENCE_AUJOURDHUI, f"urgence lue {lu!r}, attendue {URGENCE_AUJOURDHUI!r}"

def test_i2_temoin_p0_toujours_en_retard():
    """Documentation retirée de la version publique."""
    lu = _urgence_depuis_priorite("P0", "2026-01", AUJ)
    assert lu == URGENCE_AUJOURDHUI, f"urgence lue {lu!r}, attendue {URGENCE_AUJOURDHUI!r}"
