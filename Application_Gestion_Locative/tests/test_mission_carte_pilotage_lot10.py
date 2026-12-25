"""Documentation retirée de la version publique."""

from __future__ import annotations

import json
import os
import re
import sqlite3

import services.taches_a_faire  # noqa: E402,F401

from database import set_parametre

CHEMIN_JS = os.path.join(os.path.dirname(__file__), "..", "static", "js", "cartographie_patrimoine.js")
CHEMIN_COMPOSANT = os.path.join(os.path.dirname(__file__), "..", "templates", "_carte_patrimoine.html")

def _code_js() -> str:
    with open(CHEMIN_JS, encoding="utf-8") as f:
        return f.read()

def _code_composant() -> str:
    with open(CHEMIN_COMPOSANT, encoding="utf-8") as f:
        return f.read()

def _isoler_corps(code: str, motif_debut: str) -> str:
    """Documentation retirée de la version publique."""
    debut = code.index(motif_debut)
    ouverture = code.index("{", debut)
    profondeur = 0
    i = ouverture
    while i < len(code):
        if code[i] == "{":
            profondeur += 1
        elif code[i] == "}":
            profondeur -= 1
            if profondeur == 0:
                return code[ouverture + 1 : i]
        i += 1
    raise AssertionError(f"accolade fermante introuvable pour {motif_debut!r}")

def _monkeypatch_db(db_test, monkeypatch) -> None:
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)

def _extraire_vue_detenteur(body: str) -> str:
    """Documentation retirée de la version publique."""
    debut = body.index('data-testid="vue-ensemble-unifiee"')
    fin = body.index('<script id="vue-ensemble-liens"', debut)

    return re.sub(r"nav_retour=[^\"&]+", "nav_retour=X", body[debut:fin])

def _seed_detenteurs(db_path: str, suffixe: str = "l10") -> dict:
    """Documentation retirée de la version publique."""
    soc_a, soc_b, soc_c, soc_d = (f"soc_{suffixe}_{x}" for x in ("a", "b", "c", "d"))
    bien_a1, bien_a2, bien_b1, bien_c1, bien_d1 = (
        f"bien_{suffixe}_{x}" for x in ("a1", "a2", "b1", "c1", "d1")
    )

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    for id_soc, nom, regime in (
        (soc_a, f"SCI Alpha {suffixe} Detenteur", "IS"),
        (soc_b, f"SCI Beta {suffixe} Detenteur", "IS"),
        (soc_c, f"SCI Gamma {suffixe} Detenteur", "IR"),
        (soc_d, f"SCI Delta {suffixe} Detenteur", "IR"),
    ):
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal_2026, archive) "
            "VALUES (?, ?, ?, 0)",
            (id_soc, nom, regime),
        )
    for id_bien, id_soc, adresse in (
        (bien_a1, soc_a, f"1 rue Alpha {suffixe}"),
        (bien_a2, soc_a, f"2 rue Alpha {suffixe}"),
        (bien_b1, soc_b, f"1 rue Beta {suffixe}"),
        (bien_c1, soc_c, f"1 rue Gamma {suffixe}"),
        (bien_d1, soc_d, f"1 rue Delta {suffixe}"),
    ):
        conn.execute(
            """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
               VALUES (?, ?, ?, 'Appartement', 30.0, 'Disponible', 0)""",
            (id_bien, id_soc, adresse),
        )
    for id_associe, id_soc, nom_complet, qualite, nb_parts, pct, statut in (
        (f"asso_{suffixe}_a_francois", soc_a, "François Petit", "Gérant", 60, 60.0, "Actif"),
        (f"asso_{suffixe}_a_paul", soc_a, "Paul Martin", "Associé", 40, 40.0, "Actif"),
        (f"asso_{suffixe}_b_francois", soc_b, "FRANCOIS PETIT", "Associé", 90, 90.0, "Actif"),
        (f"asso_{suffixe}_c_sorti", soc_c, "Jacques Sorti L10", "Associé", 100, 100.0, "Sorti"),
    ):
        conn.execute(
            """INSERT OR IGNORE INTO associes
               (id_associe, id_societe, nom_complet, qualite, nb_parts, pourcentage, statut)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (id_associe, id_soc, nom_complet, qualite, nb_parts, pct, statut),
        )
    conn.commit()
    conn.close()
    return {
        "soc_a": soc_a, "soc_b": soc_b, "soc_c": soc_c, "soc_d": soc_d,
        "nom_societe_a": f"SCI Alpha {suffixe} Detenteur",
        "nom_societe_b": f"SCI Beta {suffixe} Detenteur",
        "nom_societe_c": f"SCI Gamma {suffixe} Detenteur",
        "nom_societe_d": f"SCI Delta {suffixe} Detenteur",
        "nom_sorti": "Jacques Sorti L10",
    }

def test_service_detenteurs_structure_unification_tris(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    donnees = _seed_detenteurs(db_test, suffixe="svc")

    from services.cartographie_patrimoine import construire_cartographie_patrimoine

    graph = construire_cartographie_patrimoine()
    assert "detenteurs" in graph
    detenteurs = graph["detenteurs"]
    assert set(detenteurs.keys()) == {"personnes", "sans_detenteur"}
    assert set(detenteurs["sans_detenteur"].keys()) == {"entites"}

    personnes = detenteurs["personnes"]
    noms = [p["nom"] for p in personnes]

    assert noms == ["François Petit", "Paul Martin"]

    francois = personnes[0]

    assert francois["nom"] == "François Petit"
    assert francois["nb_societes"] == 2
    assert francois["nb_biens"] == 3

    pourcentages = [s["pourcentage"] for s in francois["societes"]]
    assert pourcentages == [90.0, 60.0]
    noms_societes = [s["nom_societe"] for s in francois["societes"]]
    assert noms_societes == [donnees["nom_societe_b"], donnees["nom_societe_a"]]

    paul = personnes[1]
    assert paul["nom"] == "Paul Martin"
    assert paul["nb_societes"] == 1
    assert paul["nb_biens"] == 2

    entites = detenteurs["sans_detenteur"]["entites"]
    ids_entites = [e["id_societe"] for e in entites]
    assert ids_entites == [donnees["soc_d"], donnees["soc_c"]]
    assert donnees["soc_a"] not in ids_entites
    assert donnees["soc_b"] not in ids_entites

    texte_detenteurs = json.dumps(detenteurs, ensure_ascii=False)
    assert donnees["nom_sorti"] not in texte_detenteurs

def test_service_cle_toujours_posee_meme_sans_aucun_associe(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_vide_l10', 'SCI Vide L10', 0)"
    )
    conn.commit()
    conn.close()

    from services.cartographie_patrimoine import construire_cartographie_patrimoine

    graph = construire_cartographie_patrimoine(id_societe="soc_vide_l10")
    assert graph["detenteurs"]["personnes"] == []
    ids_sans_detenteur = [e["id_societe"] for e in graph["detenteurs"]["sans_detenteur"]["entites"]]
    assert "soc_vide_l10" in ids_sans_detenteur

def test_standalone_3e_bouton_et_vue_detenteur_presents(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    _seed_detenteurs(db_test, suffixe="std")

    body_defaut = app_test.get("/cartographie-patrimoine").get_data(as_text=True)

    assert "lecture=detenteur" in body_defaut and "Par détenteur" in body_defaut

    resp = app_test.get("/cartographie-patrimoine?lecture=detenteur")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    vue = _extraire_vue_detenteur(body)

    assert vue.count("<h2>François Petit</h2>") == 1
    assert "<h2>Paul Martin</h2>" in vue

    assert "90.0 % · Associé" in vue
    assert "60.0 % · Gérant" in vue
    assert "40.0 % · Associé" in vue

    assert vue.count("Détention à renseigner") == 2
    assert "Détention en nom propre" not in vue

def test_js_formatage_pourcentage_contient_nbsp_avant_pourcent():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    corps = _isoler_corps(code_js, "function formatPourcentageFr(")
    assert " %" in corps
    assert " %" not in corps.replace(" %", "")

def test_accueil_aucune_fuite_detenteur(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    _seed_detenteurs(db_test, suffixe="acc")

    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "carto-toggle-detenteur" not in body
    assert "carto-view-detenteur" not in body
    assert "François Petit" not in body
    assert "Paul Martin" not in body

    vue = app_test.get("/cartographie-patrimoine?lecture=detenteur").get_data(as_text=True)
    assert "François Petit" in vue and "Paul Martin" in vue

def test_js_mecanismes_detenteur_presents():
    code_js = _code_js()
    assert 'activerVue("detenteur")' in code_js
    assert "function renderDetenteur(" in code_js
    assert "detenteur: renderDetenteur," in code_js
    corps_restauration = _isoler_corps(code_js, "function appliquerEtatUrl(")
    assert 'type === "detenteur"' in corps_restauration
    assert "detenteurById.has(id)" in corps_restauration
    assert "viewDetenteur" in corps_restauration

    assert code_js.count("viewDetenteur && !viewDetenteur.hidden") >= 4

def test_enrichissement_url_fiche_personnes_et_sans_detenteur(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    donnees = _seed_detenteurs(db_test, suffixe="enr")

    body = app_test.get("/cartographie-patrimoine?lecture=detenteur").get_data(as_text=True)
    vue = _extraire_vue_detenteur(body)

    for cle in ("soc_a", "soc_b"):
        assert f'<a href="/portefeuille?id_societe={donnees[cle]}&amp;' in vue, cle

    for cle in ("soc_c", "soc_d"):
        assert f'<a href="/portefeuille?id_societe={donnees[cle]}&amp;' in vue, cle
        assert f'/portefeuille/biens/bien_enr_{cle[-1]}1?id_societe={donnees[cle]}' in vue, cle
    assert vue.count('class="btn btn-outline-secondary">Consulter</a>') == 2

def test_contrat_l9_vue_detenteur_identique_essentiel_complet(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    _seed_detenteurs(db_test, suffixe="l9")

    fragments = {}
    for niveau in ("essentiel", "complet"):
        set_parametre("niveau_affichage", niveau)
        resp = app_test.get("/cartographie-patrimoine?lecture=detenteur")
        assert resp.status_code == 200
        fragments[niveau] = _extraire_vue_detenteur(resp.get_data(as_text=True))

    assert fragments["essentiel"] == fragments["complet"]
    assert "un-vue-groupe" in fragments["essentiel"]
    assert "90.0 %" in fragments["essentiel"]
