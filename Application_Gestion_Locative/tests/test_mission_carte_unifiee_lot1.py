"""Documentation retirée de la version publique."""

from __future__ import annotations

import sqlite3
from datetime import datetime

import services.taches_a_faire  # noqa: E402,F401

ANNEE_TESTS = datetime.now().year

def _action(id_, titre, priorite, id_societe="", id_bien="", lien=""):
    """Documentation retirée de la version publique."""
    return {
        "id": id_,
        "titre": titre,
        "priorite": priorite,
        "priorite_label": priorite,
        "module": "comptabilite",
        "module_label": "Test",
        "entite_label": "",
        "detail": "",
        "lien": lien,
        "endpoint": "",
        "params": {},
        "mode_gestion_label": "",
        "mode_gestion_detail": "",
        "mode_action_label": "",
        "date_echeance": "",
        "annee": ANNEE_TESTS,
        "id_societe": id_societe,
        "id_bien": id_bien,
    }

def _seed_carte_unifiee(db_path: str) -> None:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_cu', 'SCI Carte Unifiee', 0)"
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES ('bien_cu', 'soc_cu', '9 rue de la Carte', 'Appartement', 45.0, 'Loué', 0)"""
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES ('loc_cu', 'bien_cu', 'Durand Alice', 'Actif', 0,
                   '2026-01-01', '2029-12-31', 60000, 4000, 120000)"""
    )
    conn.commit()
    conn.close()

def _monkeypatch_db(db_test, monkeypatch) -> None:
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)

def test_panneau_fixe_absent_du_standalone(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    _seed_carte_unifiee(db_test)

    resp = app_test.get("/cartographie-patrimoine")
    body = resp.get_data(as_text=True)

    assert 'id="carto-detail-panel"' not in body
    assert "col-xl-4" not in body

def test_payload_tojson_ascii_inchange_apres_extraction(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    _seed_carte_unifiee(db_test)

    resp = app_test.get("/cartographie-patrimoine")
    body = resp.get_data(as_text=True)

    balise = '<script id="vue-ensemble-liens" type="application/json">'
    debut = body.index(balise) + len(balise)
    fin = body.index("</script>", debut)
    payload_brut = body[debut:fin]

    assert payload_brut.strip(), "Le JSON des liens embarque est vide."
    assert all(ord(ch) < 128 for ch in payload_brut), "Le JSON des liens n'est pas pur ASCII (piege tojson)."

    assert "societe:soc_cu" in payload_brut
    assert "SCI Carte Unifiee" in body

def test_invariant_carte_egale_file_coherente_entre_accueil_et_standalone(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    _seed_carte_unifiee(db_test)

    actions = [
        _action("a1", "Loyer non encaissé", "P0", id_societe="soc_cu", id_bien="bien_cu"),
        _action("a2", "Pièce manquante", "P1", id_societe="soc_cu", id_bien="bien_cu"),
    ]
    monkeypatch.setattr(
        "services.a_traiter.construire_actions_a_traiter",
        lambda id_societe=None, annee=None: actions,
    )

    resp_standalone = app_test.get("/cartographie-patrimoine")
    body_standalone = resp_standalone.get_data(as_text=True)

    assert "2 actions à traiter" in body_standalone

    def _fake_construire_vue_a_traiter(*, id_societe="", annee=None, **_kwargs):
        from services.a_traiter import regrouper_actions

        filtrees = [a for a in actions if not id_societe or a["id_societe"] == id_societe]
        return {"actions": filtrees, "regroupements": regrouper_actions(filtrees)}

    monkeypatch.setattr("services.a_traiter.construire_vue_a_traiter", _fake_construire_vue_a_traiter)
    resp_accueil = app_test.get("/aujourdhui")
    html_accueil = resp_accueil.get_data(as_text=True)
    assert "Voir toute la file (2)" in html_accueil
