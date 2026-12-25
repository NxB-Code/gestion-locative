"""Documentation retirée de la version publique."""
import io
import re
import sqlite3

import pytest

from services.generation_bail import (
    construire_contexte_bail,
    generer_docx_bail,
    valider_reglementaire_bail,
)

EMPLACEMENTS = ["Parking", "Garage", "Box", "Cave", "Cellier"]
IDS_EMPLACEMENT = [t.lower() for t in EMPLACEMENTS]
MEUBLE = "Meublé"
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

def _loc(**surcharges):
    loc = {
        "id_locataire": "A-C2-EMP", "identite_complete": "Martin Test",
        "id_bien_affecte": "bien_test", "type_lot": "Appartement", "regime_location": "Vide",
        "date_entree_bail": "2023-11-06", "date_signature": "2023-11-06",
        "date_expiration_bail": "2026-11-05", "loyer_hc_bail": 85000, "charges_bail": 5000,
        "depot_garantie": 85000, "type_charges": "Provision",
        "adresse_complete": "12 rue des Tests, 75000 Paris", "surface_m2": 42, "nb_pieces": 2,
        "annee_construction": 1998, "dpe_classe": "D", "zone_tendue": 1,
        "charges_actuelles": 5000, "solde_report": 0, "garant_nom": "",
        "nom_societe": "SCI Test", "forme_juridique": "SCI", "representant_legal": "Gérant Test",
    }
    loc.update(surcharges)
    return loc

def _texte(loc):
    from docx import Document
    buf, _ = generer_docx_bail(loc, {}, "A-C2-EMP", base_url="", secret_key="cle-test")
    return "\n".join(p.text for p in Document(io.BytesIO(buf.getvalue())).paragraphs)

@pytest.mark.parametrize("type_lot", EMPLACEMENTS, ids=IDS_EMPLACEMENT)
@pytest.mark.parametrize("regime", ["Vide", MEUBLE], ids=["vide", "meuble"])
def test_emplacement_autonome_est_un_emplacement_quel_que_soit_le_regime(type_lot, regime):
    ctx = construire_contexte_bail(_loc(type_lot=type_lot, regime_location=regime,
                                        contexte_stationnement="autonome"))
    assert ctx["is_parking"] is True
    assert ctx["meuble"] is False
    assert ctx["zone_tendue"] is False
    assert ctx["is_commercial"] is False

def test_emplacement_autonome_meuble_genere_un_bail_de_stationnement_pas_un_meuble():
    texte = _texte(_loc(type_lot="Parking", regime_location=MEUBLE,
                        contexte_stationnement="autonome"))
    assert "STATIONNEMENT" in texte
    assert "MEUBL" not in texte.split("\n")[0].upper()
    assert "CONTRAT DE LOCATION MEUBL" not in texte.upper()
    assert "loi n°89-462" not in texte

def test_temoin_appartement_meuble_garde_le_regime_meuble():
    """Documentation retirée de la version publique."""
    ctx = construire_contexte_bail(_loc(type_lot="Appartement", regime_location=MEUBLE,
                                        contexte_stationnement="autonome"))
    assert ctx["is_parking"] is False
    assert ctx["meuble"] is True
    assert "MEUBL" in _texte(_loc(type_lot="Appartement", regime_location=MEUBLE)).upper()

@pytest.mark.parametrize("type_lot", EMPLACEMENTS, ids=IDS_EMPLACEMENT)
@pytest.mark.parametrize("contexte", [None, "autonome", "annexe_habitation"],
                         ids=["sans_contexte", "autonome", "annexe"])
def test_alerte_emplacement_meuble_quel_que_soit_le_contexte(type_lot, contexte):
    from routes import baux
    loc = _loc(type_lot=type_lot, regime_location=MEUBLE)
    if contexte:
        loc["contexte_stationnement"] = contexte
    assert baux._assistant_diagnostic_regime(loc)["incoherences"], (
        f"{type_lot} + Meublé ({contexte}) doit être signalé")

@pytest.mark.parametrize("type_lot", EMPLACEMENTS, ids=IDS_EMPLACEMENT)
def test_pas_d_alerte_pour_un_emplacement_non_meuble(type_lot):
    from routes import baux
    for contexte in (None, "autonome", "annexe_habitation"):
        loc = _loc(type_lot=type_lot, regime_location="Vide", zone_tendue=0)
        if contexte:
            loc["contexte_stationnement"] = contexte
        assert baux._assistant_diagnostic_regime(loc)["incoherences"] == []

def test_temoin_pas_d_alerte_pour_un_appartement_meuble():
    from routes import baux
    diag = baux._assistant_diagnostic_regime(_loc(type_lot="Appartement", regime_location=MEUBLE,
                                                  zone_tendue=0))
    assert diag["incoherences"] == []
    assert diag["contexte"]["meuble"] is True

@pytest.mark.parametrize("type_lot", ["Cave", "Cellier"], ids=["cave", "cellier"])
def test_cave_ou_cellier_autonome_aucun_dpe_exige(type_lot):
    loc = _loc(type_lot=type_lot, contexte_stationnement="autonome")

    assert valider_reglementaire_bail("bien_test", {}, None, loc) is None

    assert valider_reglementaire_bail("bien_test", {"dpe_classe": "G"}, None, loc) is None
    texte = _texte(loc)
    assert "STATIONNEMENT" in texte and f"({type_lot})" in texte
    for marque_habitation in ("DPE", "Carrez", "loi n°89-462", "Dossier de Diagnostic Technique"):
        assert marque_habitation not in texte

def test_temoin_parking_autonome_sans_case_chauffage_exige_encore_un_dpe():
    """Documentation retirée de la version publique."""
    loc = _loc(type_lot="Parking", contexte_stationnement="autonome")
    assert "DPE manquant" in valider_reglementaire_bail("bien_test", {}, None, loc)
    loc["parking_sans_chauffage_refroidissement"] = True
    assert valider_reglementaire_bail("bien_test", {}, None, loc) is None

@pytest.mark.parametrize("type_lot", ["Cave", "Cellier"], ids=["cave", "cellier"])
@pytest.mark.parametrize("contexte", [None, "annexe_habitation"], ids=["sans_contexte", "annexe"])
def test_cave_ou_cellier_non_autonome_reste_un_accessoire_du_logement(type_lot, contexte):
    loc = _loc(type_lot=type_lot)
    if contexte:
        loc["contexte_stationnement"] = contexte
    ctx = construire_contexte_bail(loc)
    assert ctx["is_parking"] is False
    assert ctx["zone_tendue"] is True
    assert "DPE manquant" in valider_reglementaire_bail("bien_test", {}, None, loc)
    assert "STATIONNEMENT" not in _texte(loc)

URL = "/locataire/LOC-A-C2-EMP/baux/telecharger-ephemere"

def _semer_cave(db_path, type_lot):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique,"
            " adresse_siege, representant_legal, siret) VALUES"
            " ('SCI-EMP', 'SCI Emp', 'IR', 'SCI', '1 rue des Tests', 'Mme Test', '12345678901234')")
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location,"
            " surface_m2, loyer_hc_base, charges_base, statut_bien, archive, zone_tendue)"
            " VALUES ('BIEN-EMP', 'SCI-EMP', '1 rue des Tests', ?, 'Vide', 6, 3000, 0,"
            " 'Occupé', 0, 0)", (type_lot,))
        conn.execute(
            "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete,"
            " date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail,"
            " depot_garantie, nb_mois_dg, loyer_hc_indexe, type_charges, statut_locataire)"
            " VALUES ('LOC-A-C2-EMP', 'BIEN-EMP', 'Alice Martin', '2026-01-01', '2027-01-01',"
            " 3000, 0, 3000, 1, 3000, 'Provision', 'Actif')")
        conn.commit()
    finally:
        conn.close()

def _formulaire(html):
    for bloc in re.findall(r"<form\b.*?</form>", html, flags=re.S):
        if 'name="contexte_stationnement"' in bloc:
            caches = dict(re.findall(
                r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', bloc))
            options = re.findall(r'<option value="([^"]*)"', bloc)
            return caches, options, bloc
    raise AssertionError("la page de qualification ne propose pas le contexte du stationnement")

@pytest.mark.parametrize("type_lot", ["Cave", "Cellier"], ids=["cave", "cellier"])
def test_parcours_cave_autonome_jusqu_au_document(db_test, app_test, monkeypatch, type_lot):
    from routes import baux
    _semer_cave(db_test, type_lot)

    monkeypatch.setattr(baux, "_dpe_du_bien", lambda _id, _date: None)

    r1 = app_test.post(URL, data={"date_debut": "2026-01-01", "date_fin": "2027-01-01"})
    assert r1.status_code == 200 and "html" in r1.mimetype
    caches, options, bloc = _formulaire(r1.get_data(as_text=True))
    assert "autonome" in options
    assert 'name="sans_chauffage_refroidissement"' not in bloc
    assert caches["date_debut"] == "2026-01-01"

    r2 = app_test.post(URL, data={**caches, "contexte_stationnement": "autonome"})
    assert r2.status_code == 200
    assert r2.mimetype == MIME_DOCX
    from docx import Document
    texte = "\n".join(p.text for p in Document(io.BytesIO(r2.get_data())).paragraphs)
    assert "STATIONNEMENT" in texte and f"({type_lot})" in texte
    conn = sqlite3.connect(db_test)
    try:
        assert conn.execute("SELECT COUNT(*) FROM baux").fetchone()[0] == 0
    finally:
        conn.close()

def test_parcours_cave_annexe_sans_dpe_est_refusee_comme_un_logement(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from routes import baux
    _semer_cave(db_test, "Cave")
    monkeypatch.setattr(baux, "_dpe_du_bien", lambda _id, _date: None)
    r = app_test.post(URL, data={"date_debut": "2026-01-01", "date_fin": "2027-01-01",
                                 "contexte_stationnement": "annexe_habitation",
                                 "date_conclusion": "2025-12-15"})
    assert r.mimetype != MIME_DOCX
    assert r.status_code == 302
