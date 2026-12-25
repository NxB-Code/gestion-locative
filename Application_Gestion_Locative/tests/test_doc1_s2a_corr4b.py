"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from pathlib import Path

import pytest

from services import mention_decompte as M

ROOT = Path(__file__).resolve().parents[1]

@pytest.fixture
def liste(db_test, app_test):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_test)
    c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, adresse_siege, archive) "
              "VALUES ('soc_d1c4b', 'SCI D1C4B', '12 rue de Test, 75001 Ville-Test', 0)")
    for suffixe, regime, charges in (("mob", "Mobilité", "Provision"), ("vid", "Vide", "Provision"),
                                     ("meu", "Meublé", "Forfait")):
        c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, "
                  "archive) VALUES (?, 'soc_d1c4b', ?, 'Appartement', ?, 30.0, 0)",
                  (f"bien_d1c4b_{suffixe}", f"{suffixe} rue D1C4B", regime))
        c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, type_charges, "
                  "statut_locataire, archive) VALUES (?, ?, ?, ?, 'Actif', 0)",
                  (f"loc_d1c4b_{suffixe}", f"Locataire D1C4B {suffixe}", f"bien_d1c4b_{suffixe}", charges))
    c.commit()
    c.close()

    def lignes():
        r = app_test.get("/regularisation")
        assert r.status_code == 200
        brut = r.get_data(as_text=True)
        assert "Locataires sans régularisation" in brut
        return {m.group(1): m.group(2) for m in re.finditer(
            r'<tr class="[^"]*" data-locataire="([^"]+)">(.*?)</tr>', brut, re.S)}
    return lignes

def _infobulle(ligne):
    trouve = re.findall(r'data-testid="reg-refusee" title="([^"]*)"', ligne)
    assert len(trouve) == 1
    return html_lib.unescape(trouve[0])

def test_ligne_mobilite_sans_bouton_et_ligne_vide_avec_bouton(liste):
    lignes = liste()
    assert set(lignes) >= {"loc_d1c4b_mob", "loc_d1c4b_vid", "loc_d1c4b_meu"}
    mobilite, vide, meuble = lignes["loc_d1c4b_mob"], lignes["loc_d1c4b_vid"], lignes["loc_d1c4b_meu"]

    assert "Régulariser" in vide
    assert 'data-testid="reg-refusee"' not in vide
    assert "Non applicable" not in vide

    assert "Provision" in mobilite
    assert "Régulariser" not in mobilite
    assert 'data-testid="reg-refusee"' in mobilite
    assert "Non applicable" in mobilite
    assert _infobulle(mobilite) == M.PHRASE_MOBILITE
    assert "(meublé)" not in mobilite

    assert "Régulariser" not in meuble
    assert _infobulle(meuble) == M.PHRASE_MEUBLE_FORFAIT

def test_decision_par_ligne_calculee_dans_le_service_pas_dans_la_route_ni_le_gabarit():
    route = (ROOT / "routes" / "locatif" / "regularisations.py").read_text(encoding="utf-8")
    route_statut = (ROOT / "routes" / "locatif" / "regularisations_statut.py").read_text(encoding="utf-8")
    gabarit = (ROOT / "templates" / "regularisation_liste.html").read_text(encoding="utf-8")
    assert "avec_decision_regularisation(" in route
    assert "regularisation_possible_du_locataire" not in route
    assert "regularisation_possible_du_locataire" not in route_statut
    assert "l['regularisation_possible']" in gabarit
    assert "est_forfait" not in gabarit
    assert "type_charges','Provision') == 'Forfait' or" not in gabarit
    assert len(route.splitlines()) <= 3500

def test_service_ajoute_la_decision_sans_modifier_les_autres_cles(liste, db_test):
    from db.entites import get_locataires
    lignes = M.avec_decision_regularisation([l for l in get_locataires("Actif") if l["id_locataire"].startswith("loc_d1c4b_")])
    par_id = {l["id_locataire"]: l for l in lignes}
    assert par_id["loc_d1c4b_vid"]["regularisation_possible"] is True and par_id["loc_d1c4b_vid"]["regularisation_raison"] == ""
    assert par_id["loc_d1c4b_mob"]["regularisation_possible"] is False
    assert par_id["loc_d1c4b_mob"]["regularisation_raison"] == M.PHRASE_MOBILITE
    assert par_id["loc_d1c4b_mob"]["identite_complete"] == "Locataire D1C4B mob"
