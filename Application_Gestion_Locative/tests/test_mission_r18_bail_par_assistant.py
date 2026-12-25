"""Documentation retirée de la version publique."""
import io
from html import escape

import pytest
from flask import Flask, Blueprint, get_flashed_messages, url_for

from routes import baux
from routes import biens as biens_routes
from routes import locataires as locataires_module
from tests._aides_app_test import installer_nav_url

pytestmark = pytest.mark.usefixtures('horloge_dpe')

@pytest.fixture(autouse=True)
def _sans_acces_base_bail_actif(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(baux, "get_bail_actif", lambda _id: None)
    monkeypatch.setattr(baux, "get_dernier_bail_conclu", lambda _id: None)

import os
TEMPLATES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates"
)

def _build_app_rendu():
    """Documentation retirée de la version publique."""
    app = Flask(__name__, template_folder=TEMPLATES_DIR)
    app.secret_key = "cle-r18"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False

    import helpers
    app.jinja_env.globals["csrf_token"] = lambda: ""
    installer_nav_url(app)
    app.jinja_env.filters["montant_fr"] = helpers.montant_fr
    app.jinja_env.filters["cents_to_euros"] = lambda v: (v or 0) / 100
    from database import get_historique_baux as _get_hist, get_documents as _get_docs
    app.jinja_env.globals["get_historique_baux"] = _get_hist
    app.jinja_env.globals["get_documents"] = _get_docs

    app.register_blueprint(biens_routes.bp)
    app.register_blueprint(locataires_module.bp)
    app.register_blueprint(baux.bp)

    import re

    endpoints_base = set()
    for nom_gabarit in ("base.html", "_navigation_unifiee.html"):
        with open(os.path.join(TEMPLATES_DIR, nom_gabarit), encoding="utf-8") as fh:
            endpoints_base |= set(re.findall(r"(?:url_for|nav_url)\('([^']+)'", fh.read()))

    fournis_par_blueprints = {"baux.", "biens.", "locataires."}
    for endpoint in sorted(endpoints_base):
        if endpoint in app.view_functions or any(endpoint.startswith(pref) for pref in fournis_par_blueprints):
            continue
        if "." in endpoint:
            bp_name, endpoint_name = endpoint.split(".", 1)
            bp = next((b for b in app.blueprints.values() if b.name == bp_name), None)
            if bp is None:
                bp = Blueprint(bp_name, __name__)
                app.register_blueprint(bp)
            app.add_url_rule(
                f"/stub/{bp_name}/{endpoint_name}",
                endpoint=endpoint,
                view_func=lambda e=endpoint: escape(e),
            )
        else:
            app.add_url_rule(
                f"/stub/{endpoint}", endpoint=endpoint,
                view_func=lambda e=endpoint: escape(e),
            )

    return app

@pytest.fixture
def contexte_r18(db_test):

    import sqlite3
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO societes(id_societe,nom_societe) VALUES ('soc_r18','Société R18 fictive')")
        conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2,type_lot,regime_location) VALUES ('bien_test','soc_r18','12 rue des Tests, 75020 Paris',45,'Appartement','Vide')")
    return db_test

def _loc(**s):
    loc = {
        "id_locataire": "R18-1",
        "identite_complete": "Alice Martin",
        "id_bien_affecte": "bien_test",
        "adresse_complete": "12 rue des Tests, 75020 Paris",
        "type_lot": "Appartement",
        "regime_location": "Vide",
        "zone_tendue": 0,
        "date_entree_bail": "2025-01-01",
        "date_signature": "2025-01-01",
        "date_expiration_bail": "2026-12-31",
        "loyer_hc_bail": 85000,
        "charges_bail": 5000,
        "depot_garantie": 85000,
        "garant_nom": "",
        "trimestre_irl_ref": "",
    }
    loc.update(s)
    return loc

def test_diagnostic_locataire_sans_bien(monkeypatch):
    """Documentation retirée de la version publique."""
    app = _build_app_rendu()
    loc = _loc(id_bien_affecte="")
    with app.test_request_context("/"):
        blocages = baux._diagnostic_generation_bail("R18-1", loc=loc, date_acte='2026-09-27')
    assert len(blocages) == 1
    assert "n'a pas de bien affecté" in blocages[0]["message"]
    assert "Associer un bien" == blocages[0]["lien_libelle"]
    assert "/locataires/R18-1/modifier" in blocages[0]["url"]

def test_diagnostic_dpe_manquant_avec_lien(monkeypatch):
    """Documentation retirée de la version publique."""
    app = _build_app_rendu()
    loc = _loc()

    def fake_fetchone(query, params):
        if "FROM biens" in query:
            return {"id_bien": params[0], "dpe_classe": "D"}
        if "FROM documents" in query:
            return None
        return None

    monkeypatch.setattr(baux, "fetchone", fake_fetchone)
    monkeypatch.setattr(baux, "_documents_lies_au_bien", lambda _id: [])
    with app.test_request_context("/"):
        blocages = baux._diagnostic_generation_bail("R18-1", loc=loc, date_acte='2026-09-27')
    assert len(blocages) == 1
    assert "DPE manquant" in blocages[0]["message"]
    assert "/biens/bien_test/modifier" in blocages[0]["url"]

def test_diagnostic_ok_aucun_blocage(monkeypatch):
    """Documentation retirée de la version publique."""
    app = _build_app_rendu()
    loc = _loc()

    def fake_fetchone(query, params):
        if "FROM biens" in query:
            return {"id_bien": params[0], "dpe_classe": "D"}
        if "FROM documents" in query:
            return {"type_document": "DPE", "date_emission": "2024-01-01"}
        return None

    monkeypatch.setattr(baux, "fetchone", fake_fetchone)
    monkeypatch.setattr(baux, "_documents_lies_au_bien", lambda _id: [
        {"id_document": "DPE-R18", "type_document": "DPE", "date_emission": "2024-01-01"}])
    with app.test_request_context("/"):
        blocages = baux._diagnostic_generation_bail("R18-1", loc=loc, date_acte='2026-09-27')
    assert blocages == []

def test_flash_dpe_porte_un_lien_cliquable(monkeypatch, db_test):
    """Documentation retirée de la version publique."""
    app = _build_app_rendu()

    monkeypatch.setattr(baux, "get_locataire_pour_avis",
                        lambda _id: _loc(id_locataire=_id, date_signature="2026-09-27"))

    def fake_fetchone(query, params):
        if "FROM biens" in query:
            return {"id_bien": params[0], "dpe_classe": "D"}
        if "FROM documents" in query:
            return None
        return None

    monkeypatch.setattr(baux, "fetchone", fake_fetchone)
    monkeypatch.setattr(baux, "_documents_lies_au_bien", lambda _id: [])
    with app.test_request_context("/bail/R18-1/telecharger?date_conclusion=2026-09-27"):
        resp = baux._bail_telecharger_inner("R18-1")
        flashes = get_flashed_messages(with_categories=True)
    assert resp.status_code == 302
    assert len(flashes) == 1
    cat, msg = flashes[0]
    assert cat == "danger"
    assert "DPE manquant" in msg
    assert 'href="/biens/bien_test/modifier"' in msg

def test_aucun_message_generique_flashe():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "routes", "baux.py",
    )
    lignes_code = []
    with open(chemin, encoding="utf-8") as fh:
        for ligne in fh:

            code = ligne.split("#", 1)[0]
            lignes_code.append(code)
    code_seul = "\n".join(lignes_code)
    assert "Veuillez réessayer ou contacter l'administrateur" not in code_seul

def test_badge_provenance_calcul_vs_manuel():
    assert baux._badge_provenance_bail("calcul_indexation")["libelle"] == "Calcul / indexation"
    assert baux._badge_provenance_bail("manuel_ui")["libelle"] == "Saisie manuelle"
    assert baux._badge_provenance_bail(None)["libelle"] == "Reprise non prouvée"

def test_regime_coherent_pas_de_question():
    """Documentation retirée de la version publique."""
    diag = baux._assistant_diagnostic_regime(_loc())
    assert diag["type_lot_absent"] is False
    assert diag["regime_absent"] is False
    assert diag["incoherences"] == []

def test_regime_parking_meuble_incoherent():
    """Documentation retirée de la version publique."""
    diag = baux._assistant_diagnostic_regime(_loc(type_lot="Parking", regime_location="Meublé"))
    assert diag["incoherences"], "une incohérence parking/meublé devrait être détectée"

def test_assistant_page_rend_et_supprime_jargon(monkeypatch, contexte_r18):
    """Documentation retirée de la version publique."""
    app = _build_app_rendu()
    monkeypatch.setattr(baux, "get_locataire_pour_avis", lambda _id: _loc(id_locataire=_id))
    monkeypatch.setattr(baux, "get_bail_actif", lambda _id: None)
    monkeypatch.setattr(baux, "get_dernier_bail_conclu", lambda _id: None)

    def fake_fetchone(query, params):
        if "FROM biens" in query:
            return {"id_bien": params[0], "dpe_classe": "D"}
        if "FROM documents" in query:
            return {"type_document": "DPE", "date_expiration": "2099-01-01"}
        return None

    monkeypatch.setattr(baux, "fetchone", fake_fetchone)
    client = app.test_client()
    resp = client.get("/locataire/R18-1/bail/assistant")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Créer un bail" in html
    assert "trace en base" not in html
    assert "éphémère" not in html.lower()

def test_assistant_etape_sortie_reference_les_3_routes(monkeypatch, contexte_r18):
    """Documentation retirée de la version publique."""
    app = _build_app_rendu()
    monkeypatch.setattr(baux, "get_locataire_pour_avis", lambda _id: _loc(id_locataire=_id))
    monkeypatch.setattr(baux, "get_bail_actif", lambda _id: None)
    monkeypatch.setattr(baux, "get_dernier_bail_conclu", lambda _id: None)

    def fake_fetchone(query, params):
        if "FROM biens" in query:
            return {"id_bien": params[0], "dpe_classe": "D"}
        if "FROM documents" in query:
            return {"type_document": "DPE", "date_expiration": "2099-01-01"}
        return None

    monkeypatch.setattr(baux, "fetchone", fake_fetchone)
    client = app.test_client()
    resp = client.get("/locataire/R18-1/bail/assistant?etape=sortie")
    html = resp.data.decode("utf-8")
    assert "/baux/apercu-ephemere" in html
    assert "/baux/telecharger-ephemere" in html
    assert "/baux/enregistrer-brouillon" in html

def test_echeance_page_explique_les_deux_options(monkeypatch, contexte_r18):
    """Documentation retirée de la version publique."""
    app = _build_app_rendu()
    monkeypatch.setattr(baux, "get_locataire_pour_avis", lambda _id: _loc(id_locataire=_id))
    monkeypatch.setattr(baux, "get_bail_en_cours", lambda _id: {
        "id_bail": 1, "version": 1, "date_debut": "2023-01-01",
        "date_fin": "2026-01-01", "loyer_hc_bail": 85000, "charges_bail": 5000,
        "regime_location": "Vide", "statut": "Signé",
    })
    client = app.test_client()
    resp = client.get("/locataire/R18-1/bail/echeance")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Courrier d'information" in html
    assert "Renouvellement structuré" in html
    assert "Suggestion" in html

    assert "/bail/renouveler" in html

def test_echeance_recommande_renouvellement_si_revision(monkeypatch, contexte_r18):
    """Documentation retirée de la version publique."""
    app = _build_app_rendu()
    monkeypatch.setattr(baux, "get_locataire_pour_avis", lambda _id: _loc(id_locataire=_id))
    monkeypatch.setattr(baux, "get_bail_en_cours", lambda _id: {
        "id_bail": 1, "version": 1, "date_debut": "2023-01-01",
        "date_fin": "2026-01-01", "loyer_hc_bail": 85000, "charges_bail": 5000,
        "regime_location": "Vide", "statut": "Signé",
    })
    monkeypatch.setattr(baux, "_calculer_irl_pre_remplissage",
                        lambda loc, bail: {"loyer_indexe_suggere_cents": 87000})
    with app.test_request_context("/"):
        pass
    client = app.test_client()
    resp = client.get("/locataire/R18-1/bail/echeance")
    html = resp.data.decode("utf-8")

    assert "Renouveler le bail (structuré)" in html
    assert "recommandé" in html

def test_upload_document_message_metier_stable():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "routes", "locataires.py",
    )
    with open(chemin, encoding="utf-8") as fh:
        contenu = fh.read()

    assert 'Erreur enregistrement document {original_name} : {e}' not in contenu

    assert "résultat à vérifier" in contenu
    assert "Erreur technique pendant l'enregistrement ; vérifiez la présence de la pièce et ses liens." in contenu
