"""Documentation retirée de la version publique."""
import pytest

from services.depot_garantie import calculer_depot

LOYER = 33333
MEUBLE = "Meublé"
MOBILITE = "Mobilité"
NON_MEUBLE = "Non meublé"

TABLE = [
    ("Vide", 1), ("Nu", 1), (NON_MEUBLE, 1),
    (MEUBLE, 2), ("meuble", 2),
    (MOBILITE, 0),
]
IDS = ["vide", "nu", "non_meuble", "meuble", "meuble_sans_accent", "mobilite"]

@pytest.mark.parametrize("regime, plafond", TABLE, ids=IDS)
def test_plafond_pile_accepte(regime, plafond):
    mois, montant = calculer_depot(str(plafond), LOYER, regime)
    assert mois == float(plafond)
    assert montant == LOYER * plafond

@pytest.mark.parametrize("regime, plafond", TABLE, ids=IDS)
def test_plafond_plus_un_centieme_refuse(regime, plafond):
    with pytest.raises(ValueError) as exc:
        calculer_depot(f"{plafond}.01", LOYER, regime)
    assert f"maximum {plafond} mois" in str(exc.value)
    assert "zone tendue ne modifie pas ce plafond" in str(exc.value)

@pytest.mark.parametrize("regime, plafond", [t for t in TABLE if t[1] > 0],
                         ids=[i for i, t in zip(IDS, TABLE) if t[1] > 0])
def test_sous_le_plafond_accepte_avec_virgule_francaise(regime, plafond):
    mois, montant = calculer_depot(f"{plafond - 1},99", LOYER, regime)
    assert mois == pytest.approx(plafond - 0.01)
    assert montant == round(LOYER * (plafond - 0.01))

@pytest.mark.parametrize("regime", ["Commercial", "Emplacement", "Parking", "", None],
                         ids=["commercial", "emplacement", "parking", "vide_chaine", "none"])
def test_regime_absent_de_la_table_sans_plafond(regime):
    mois, montant = calculer_depot("3", LOYER, regime)
    assert mois == 3.0 and montant == LOYER * 3

@pytest.mark.parametrize("regime", ["  VIDE  ", "MEUBLÉ"], ids=["vide_espaces", "meuble_majuscules"])
def test_regime_normalise_espaces_et_casse(regime):
    """Documentation retirée de la version publique."""
    if regime.strip().lower() == "vide":
        with pytest.raises(ValueError):
            calculer_depot("2", LOYER, regime)
    else:
        assert calculer_depot("2", LOYER, regime)[1] == LOYER * 2

def test_aucun_depot_est_toujours_accepte_et_vaut_zero():
    for regime, _ in TABLE:
        assert calculer_depot("0", LOYER, regime) == (0.0, 0)
