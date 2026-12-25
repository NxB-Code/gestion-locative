"""Documentation retirée de la version publique."""

from __future__ import annotations

from tests._verrous_navigation_carte import verifier_verrous_navigation_carte

import json
import os
import sqlite3
from datetime import datetime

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

def _payload(body: str) -> dict:
    marqueur = '<script id="cartographiePatrimoineData" type="application/json">'
    debut = body.index(marqueur) + len(marqueur)
    fin = body.index("</script>", debut)
    return json.loads(body[debut:fin])

def _seed_portefeuille(db_path: str, suffixe: str = "l11") -> dict:
    """Documentation retirée de la version publique."""
    soc_a, soc_b = f"soc_{suffixe}_a", f"soc_{suffixe}_b"
    bien_a1, bien_a2, bien_b1 = (f"bien_{suffixe}_{x}" for x in ("a1", "a2", "b1"))
    loc_a1, loc_b1 = f"loc_{suffixe}_a1", f"loc_{suffixe}_b1"
    annee = datetime.now().year

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (soc_a, f"SCI Alpha {suffixe}"),
    )
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (soc_b, f"SCI Beta {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive, gestion_deleguee)
           VALUES (?, ?, ?, 'Appartement', 40.0, 'Loué', 0, 0)""",
        (bien_a1, soc_a, f"1 rue Alpha {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive, gestion_deleguee)
           VALUES (?, ?, ?, 'Appartement', 35.0, 'Disponible', 0, 0)""",
        (bien_a2, soc_a, f"2 rue Alpha {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive, gestion_deleguee)
           VALUES (?, ?, ?, 'Appartement', 50.0, 'Loué', 0, 0)""",
        (bien_b1, soc_b, f"1 rue Beta {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES (?, ?, ?, 'Actif', 0, '2026-01-01', '2028-06-30', 70000, 5000, 140000)""",
        (loc_a1, bien_a1, f"Locataire Alpha {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES (?, ?, ?, 'Actif', 0, '2026-01-01', '2027-03-15', 60000, 4000, 120000)""",
        (loc_b1, bien_b1, f"Locataire Beta {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
           (id_transaction, id_locataire, mois_facturation, loyer_hc_appele, total_appele, total_encaisse_reel, statut_paiement)
           VALUES (?, ?, ?, 120000, 120000, 120000, 'Soldé')""",
        (f"flux_{suffixe}_a1", loc_a1, f"{annee}-05"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
           (id_transaction, id_locataire, mois_facturation, loyer_hc_appele, total_appele, total_encaisse_reel, statut_paiement)
           VALUES (?, ?, ?, 90000, 90000, 0, 'Impayé')""",
        (f"flux_{suffixe}_b1", loc_b1, f"{annee}-05"),
    )
    conn.commit()
    conn.close()
    return {
        "soc_a": soc_a,
        "soc_b": soc_b,
        "nom_soc_a": f"SCI Alpha {suffixe}",
        "nom_soc_b": f"SCI Beta {suffixe}",
        "encaisse_a": 120000,
        "encaisse_b": 0,
        "impayes_a": 0,
        "impayes_b": 1,
        "total_encaisse": 120000,
        "total_impayes": 1,
        "echeance_a": "2028-06-30",
        "echeance_b": "2027-03-15",
    }

def test_service_synthese_total_encaisse_et_nb_impayes_exacts(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    donnees = _seed_portefeuille(db_test, suffixe="svc")

    from services.cartographie_patrimoine import construire_cartographie_patrimoine

    graph = construire_cartographie_patrimoine()
    synthese = graph["synthese"]

    assert synthese["nb_societes"] == 2
    assert synthese["nb_biens"] == 3
    assert synthese["nb_occupes"] == 2
    assert synthese["nb_vacants"] == 1
    assert synthese["nb_anomalies"] == 0

    assert synthese["total_encaisse_cents"] == donnees["total_encaisse"]
    assert synthese["nb_impayes"] == donnees["total_impayes"]

    assert synthese["nb_famille"] == 0

    assert set(synthese.keys()) == {
        "nb_societes", "nb_biens", "nb_occupes", "nb_vacants", "nb_famille", "nb_anomalies",
        "total_encaisse_cents", "nb_impayes",
    }

def test_js_cle_alt_dans_lire_etat_url():
    code_js = _code_js()
    corps = _isoler_corps(code_js, "function lireEtatUrl(")
    assert 'if (cle === "alt") {' in corps
    assert 'return valeur === "1" ? { alt: "1" } : null;' in corps

def test_js_activer_altitude_present_et_masque_les_bons_blocs():
    code_js = _code_js()
    assert "function activerAltitude(n) {" in code_js
    corps = _isoler_corps(code_js, "function activerAltitude(n) {")
    assert "fermerDetailInline();" in corps
    assert 'document.querySelector(".carto-toggle-bar")' in code_js
    assert 'document.querySelector(".carto-recherche")' in code_js

    assert 'querySelector(".carto-niveau-signal")' not in corps
    assert "getElementById(\"carto-niveau-signal\")" not in corps

def test_js_gardes_sortie_a1_aux_3_points_de_restauration():
    """Documentation retirée de la version publique."""
    code_js = _code_js()

    assert code_js.count("if (altitudeCourante !== 2) {") >= 5

    corps = _isoler_corps(code_js, "function appliquerEtatUrl(")

    assert "if (etat.alt !== undefined) {" in corps
    idx_alt = corps.index("if (etat.alt !== undefined) {")
    idx_deploy_apres_alt = corps.find("deployerSociete(", idx_alt, idx_alt + 120)
    assert idx_deploy_apres_alt == -1, "aucun déploiement ne doit suivre immédiatement l'activation de A1"

def test_js_verrous_lot8_lot10_inchanges():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    verifier_verrous_navigation_carte(code_js)
    assert code_js.count("viewDetenteur && !viewDetenteur.hidden") >= 4

def test_js_fil_ariane_monte_vers_a1_jamais_vers_a2():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    assert "function monterEnA1() {" in code_js
    assert "function redescendreEnA2() {" in code_js
    assert 'filPortefeuilleBtn.addEventListener("click", monterEnA1);' in code_js
    assert 'btnAlt1.addEventListener("click", monterEnA1);' in code_js
    assert 'btnAlt2.addEventListener("click", redescendreEnA2);' in code_js

def test_js_drill_carte_societe_deploie_et_ecrit_hash():
    code_js = _code_js()
    corps = _isoler_corps(code_js, "altPortefeuille.addEventListener(")
    assert "data-carto-alt-societe" in corps
    idx_altitude = corps.index("activerAltitude(2)")
    idx_deploie = corps.index("deployerSociete(idSociete)")
    idx_hash = corps.index("ecrireHashProgramme(hashPourSociete(idSociete))")
    assert idx_altitude < idx_deploie < idx_hash

def test_css_masquage_scope_carto_alt_ind_present():
    code = _code_composant()
    assert 'html[data-niveau-affichage="essentiel"] .carto-alt-ind { display:none; }' in code

    assert 'html[data-densite-carte="compact"] .carto-alt-carte { padding:.4rem .55rem; }' in code
    assert 'html[data-densite-carte="compact"] .carto-alt-ind { font-size:.625rem; margin-top:.15rem; }' in code

def test_verrou_lot6_scroll_into_view_toujours_unique():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    assert code_js.count("scrollIntoView(") == 1
    corps = _isoler_corps(code_js, "function appliquerEtatUrl(")
    idx_if_vide = corps.index("if (!etat) {")
    idx_if_initial = corps.index("if (initial) {", idx_if_vide)
    idx_return_initial = corps.index("return;", idx_if_initial)
    idx_deploiement_defaut = corps.index(
        "deployerSociete(idParDefaut && societeById.has(idParDefaut) ? idParDefaut : premiereSociete);",
        idx_return_initial,
    )
    assert idx_if_vide < idx_if_initial < idx_return_initial < idx_deploiement_defaut
