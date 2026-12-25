"""Documentation retirée de la version publique."""

from __future__ import annotations

from tests._verrous_navigation_carte import verifier_verrous_navigation_carte

import os
import sqlite3
from datetime import datetime

from dateutil.relativedelta import relativedelta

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

def _mois_decalage(n: int) -> str:
    """Documentation retirée de la version publique."""
    return (datetime.now() - relativedelta(months=n)).strftime("%Y-%m")

def _seed_fiche_bien(db_path: str, suffixe: str = "l12") -> dict:
    """Documentation retirée de la version publique."""
    soc = f"soc_{suffixe}"
    bien_direct, bien_deleg = f"bien_{suffixe}_direct", f"bien_{suffixe}_deleg"
    loc_direct, loc_deleg = f"loc_{suffixe}_direct", f"loc_{suffixe}_deleg"

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (soc, f"SCI Alpha {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive, gestion_deleguee)
           VALUES (?, ?, ?, 'Appartement', 42.0, 'Loué', 0, 0)""",
        (bien_direct, soc, f"1 rue Directe {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive, gestion_deleguee, gestionnaire_nom)
           VALUES (?, ?, ?, 'Appartement', 30.0, 'Loué', 0, 1, ?)""",
        (bien_deleg, soc, f"2 rue Deleguee {suffixe}", f"Gestionnaire {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES (?, ?, ?, 'Actif', 0, '2026-01-01', '2028-06-30', 70000, 5000, 140000)""",
        (loc_direct, bien_direct, f"Locataire Direct {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES (?, ?, ?, 'Actif', 0, '2026-01-01', '2027-12-31', 60000, 0, 120000)""",
        (loc_deleg, bien_deleg, f"Locataire Delegue {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
           (id_transaction, id_locataire, mois_facturation, total_appele, total_encaisse_reel, statut_paiement,
            loyer_hc_appele)
           VALUES (?, ?, ?, 50000, 50000, 'Soldé', 50000)""",
        (f"flux_{suffixe}_a", loc_direct, _mois_decalage(0)),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
           (id_transaction, id_locataire, mois_facturation, total_appele, total_encaisse_reel, statut_paiement,
            loyer_hc_appele)
           VALUES (?, ?, ?, 30000, 30000, 'Encaissé', 30000)""",
        (f"flux_{suffixe}_b", loc_direct, _mois_decalage(5)),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive)
           VALUES (?, ?, 'Locataire en retard', 'Sorti', 0)""",
        (f"{loc_direct}_partiel", bien_direct),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
           (id_transaction, id_locataire, mois_facturation, total_appele, total_encaisse_reel, statut_paiement,
            loyer_hc_appele)
           VALUES (?, ?, ?, 99999, 40000, 'Soldé', 99999)""",
        (f"flux_{suffixe}_c", f"{loc_direct}_partiel", _mois_decalage(3)),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
           (id_transaction, id_locataire, mois_facturation, total_appele, total_encaisse_reel, statut_paiement,
            loyer_hc_appele)
           VALUES (?, ?, ?, 77777, 77777, 'Soldé', 77777)""",
        (f"flux_{suffixe}_d", loc_deleg, _mois_decalage(0)),
    )
    conn.commit()
    conn.close()
    return {
        "soc": soc,
        "bien_direct": bien_direct,
        "bien_deleg": bien_deleg,
        "loc_direct": loc_direct,
        "somme_attendue": 80000,
        "mois_0": _mois_decalage(0),
    }

def test_service_series_a3_sommes_exactes_et_cles_inchangees(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    donnees = _seed_fiche_bien(db_test, suffixe="svc")

    from services.cartographie_patrimoine import construire_cartographie_patrimoine

    graph = construire_cartographie_patrimoine()
    series_a3 = graph["series_a3"]

    assert set(series_a3.keys()) == {"encaissements_par_bien", "mois"}
    assert len(series_a3["mois"]) == 12
    assert series_a3["mois"][-1] == donnees["mois_0"]

    serie = series_a3["encaissements_par_bien"][donnees["bien_direct"]]
    assert len(serie) == 12
    assert serie[11] == 50000
    assert serie[6] == 30000
    assert serie[8] == 0
    assert sum(serie) == donnees["somme_attendue"]

    assert donnees["bien_deleg"] not in series_a3["encaissements_par_bien"]

    assert set(graph["synthese"].keys()) == {
        "nb_societes", "nb_biens", "nb_occupes", "nb_vacants", "nb_famille", "nb_anomalies",
        "total_encaisse_cents", "nb_impayes",
    }
    assert graph["synthese"]["nb_famille"] == 0
    assert set(graph["detenteurs"].keys()) == {"personnes", "sans_detenteur"}

def test_js_ouvrir_fiche_a3_et_interceptions_presentes():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    assert "function ouvrirBienDansCarte(" in code_js
    assert "function ficheA3Html(" in code_js
    assert "function sparklineSvg(" in code_js

    corps_click = _isoler_corps(code_js, "function onDetailClick(")
    assert "ouvrirFicheA3" not in corps_click
    idx_inline = corps_click.index("ouvrirDetailInline(target, type, id, url)")
    idx_toggle_repli = corps_click.index("if (selectedEl === target) {")
    assert idx_toggle_repli < idx_inline

    corps_restauration = _isoler_corps(code_js, "function appliquerEtatUrl(")
    assert "ouvrirFicheA3" not in corps_restauration
    idx_deploie = corps_restauration.index("deployerSociete(societePorteuse);")
    idx_inline = corps_restauration.index("ouvrirDetailInline(cible, type, id", idx_deploie)
    assert idx_deploie < idx_inline

    assert code_js.count("if (altitudeCourante !== 2) {") >= 5
    assert code_js.count("if (altitudeCourante === 1) {") == 0

def test_js_verrous_lot8_inchanges():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    verifier_verrous_navigation_carte(code_js)
    assert code_js.count("scrollIntoView(") == 1

def test_js_carto_alt_ind_utilise_par_renderer_fiche():
    code_js = _code_js()
    corps = _isoler_corps(code_js, "function ficheA3Html(")

    assert corps.count("carto-alt-ind") >= 2
    assert "sparklineBlocHtml(b)" in corps
    corps_sparkline = _isoler_corps(code_js, "function sparklineBlocHtml(")
    assert "carto-alt-ind" in corps_sparkline
