"""Documentation retirée de la version publique."""

from __future__ import annotations

from tests._verrous_navigation_carte import verifier_verrous_navigation_carte

import json
import os
import sqlite3
from datetime import date, timedelta

import services.taches_a_faire  # noqa: E402,F401

from db.fournisseurs import (
    FAMILLES_FOURNISSEUR,
    STATUTS_CONTRAT,
    add_fournisseur,
    add_contrat,
    archive_contrat,
    archive_fournisseur,
    evaluer_alerte_contrat,
    get_contrat,
    get_contrats,
    get_contrats_actifs_pour_carte,
    get_fournisseur,
    get_fournisseurs,
    update_contrat,
    update_fournisseur,
)

CHEMIN_JS = os.path.join(os.path.dirname(__file__), "..", "static", "js", "cartographie_patrimoine.js")
CHEMIN_COMPOSANT = os.path.join(os.path.dirname(__file__), "..", "templates", "_carte_patrimoine.html")

def _code_js() -> str:
    with open(CHEMIN_JS, encoding="utf-8") as f:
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

def _seed_societe_bien(db_path: str, suffixe: str = "frn") -> dict:
    """Documentation retirée de la version publique."""
    id_soc = f"soc_{suffixe}"
    id_bien = f"bien_{suffixe}"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (id_soc, f"SCI Test {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 'Appartement', 30.0, 'Disponible', 0)""",
        (id_bien, id_soc, f"1 rue Test {suffixe}"),
    )
    conn.commit()
    conn.close()
    return {"id_societe": id_soc, "id_bien": id_bien}

def test_crud_fournisseur(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)

    id_frn = add_fournisseur({"nom": "AXA Assurances", "famille": "Assurance", "email": "exemple04@example.invalid"})
    assert id_frn.startswith("FRN-")

    f = get_fournisseur(id_frn)
    assert f["nom"] == "AXA Assurances"
    assert f["famille"] == "Assurance"
    assert f["archive"] == 0

    update_fournisseur(id_frn, {"nom": "AXA Assurances IARD", "famille": "Assurance"})
    assert get_fournisseur(id_frn)["nom"] == "AXA Assurances IARD"

    archive_fournisseur(id_frn)
    apres = get_fournisseur(id_frn)
    assert apres is not None
    assert apres["archive"] == 1
    assert id_frn not in [x["id_fournisseur"] for x in get_fournisseurs(archives=False)]
    assert id_frn in [x["id_fournisseur"] for x in get_fournisseurs(archives=True)]

def test_add_fournisseur_nom_vide_refuse():
    import pytest as _pytest

    with _pytest.raises(ValueError):
        add_fournisseur({"nom": "", "famille": "Autre"})

def test_add_fournisseur_famille_invalide_refuse():
    import pytest as _pytest

    with _pytest.raises(ValueError):
        add_fournisseur({"nom": "Test", "famille": "PasUneFamille"})

def test_crud_contrat_et_garde_rattachement(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    ctx = _seed_societe_bien(db_test, suffixe="crud")
    id_frn = add_fournisseur({"nom": "Veolia Eau", "famille": "Eau"})

    import pytest as _pytest

    with _pytest.raises(ValueError):
        add_contrat({
            "id_fournisseur": id_frn, "id_bien": "", "id_societe": "",
            "objet": "Contrat orphelin",
        })

    id_ctr = add_contrat({
        "id_fournisseur": id_frn, "id_bien": ctx["id_bien"], "id_societe": "",
        "objet": "Eau immeuble", "date_debut": "2026-01-01",
        "date_echeance": "2027-01-01", "preavis_jours": 30,
        "statut": "Actif",
    })
    assert id_ctr.startswith("CTR-")
    c = get_contrat(id_ctr)
    assert c["objet"] == "Eau immeuble"
    assert c["fournisseur_nom"] == "Veolia Eau"
    assert c["bien_nom"] == "1 rue Test crud"
    assert c["archive"] == 0

    update_contrat(id_ctr, {
        "id_bien": ctx["id_bien"], "id_societe": "", "objet": "Eau immeuble révisé",
        "date_echeance": "2027-06-01", "preavis_jours": 60, "statut": "Actif",
    })
    assert get_contrat(id_ctr)["objet"] == "Eau immeuble révisé"

    with _pytest.raises(ValueError):
        add_contrat({
            "id_fournisseur": "FRN-INEXISTANT", "id_bien": ctx["id_bien"],
            "objet": "X",
        })

    archive_contrat(id_ctr)
    apres = get_contrat(id_ctr)
    assert apres is not None
    assert apres["archive"] == 1
    assert id_ctr not in [x["id_contrat"] for x in get_contrats(archives=False)]

def test_contrat_rattache_societe_seule_accepte(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    ctx = _seed_societe_bien(db_test, suffixe="soc")
    id_frn = add_fournisseur({"nom": "Orange Pro", "famille": "Télécom"})

    id_ctr = add_contrat({
        "id_fournisseur": id_frn, "id_bien": "", "id_societe": ctx["id_societe"],
        "objet": "Ligne fixe siège", "statut": "Actif",
    })
    c = get_contrat(id_ctr)
    assert c["id_bien"] == ""
    assert c["societe_nom"] == f"SCI Test soc"

def test_evaluer_alerte_contrat_regles_pures():
    aujourdhui = date(2026, 7, 23)

    echeance_proche = (aujourdhui + timedelta(days=10)).isoformat()
    info = evaluer_alerte_contrat(echeance_proche, 0, aujourdhui=aujourdhui)
    assert info == {"severite": "avertissement", "date_limite": echeance_proche}

    echeance = (aujourdhui + timedelta(days=40)).isoformat()
    info = evaluer_alerte_contrat(echeance, 30, aujourdhui=aujourdhui)
    date_limite_attendue = (aujourdhui + timedelta(days=10)).isoformat()
    assert info == {"severite": "avertissement", "date_limite": date_limite_attendue}

    echeance2 = (aujourdhui + timedelta(days=20)).isoformat()
    info2 = evaluer_alerte_contrat(echeance2, 30, aujourdhui=aujourdhui)
    date_limite2 = (aujourdhui - timedelta(days=10)).isoformat()
    assert info2 == {"severite": "critique", "date_limite": date_limite2}

    echeance_passee = (aujourdhui - timedelta(days=1)).isoformat()
    assert evaluer_alerte_contrat(echeance_passee, 30, aujourdhui=aujourdhui) is None

    echeance_lointaine = (aujourdhui + timedelta(days=200)).isoformat()
    assert evaluer_alerte_contrat(echeance_lointaine, 30, aujourdhui=aujourdhui) is None

    assert evaluer_alerte_contrat("", 30, aujourdhui=aujourdhui) is None
    assert evaluer_alerte_contrat(None, 30, aujourdhui=aujourdhui) is None

def _seed_alertes_contrats(db_path: str, suffixe: str = "alrt") -> dict:
    """Documentation retirée de la version publique."""
    ctx = _seed_societe_bien(db_path, suffixe=suffixe)
    id_frn = add_fournisseur({"nom": f"Fournisseur {suffixe}", "famille": "Entretien"})

    today = date.today()
    id_c1 = add_contrat({
        "id_fournisseur": id_frn, "id_bien": ctx["id_bien"], "id_societe": "",
        "objet": "Entretien chaudière",
        "date_echeance": (today + timedelta(days=40)).isoformat(),
        "preavis_jours": 30, "statut": "Actif",
    })
    id_c2 = add_contrat({
        "id_fournisseur": id_frn, "id_bien": "", "id_societe": ctx["id_societe"],
        "objet": "Contrat dépassé",
        "date_echeance": (today + timedelta(days=20)).isoformat(),
        "preavis_jours": 30, "statut": "Actif",
    })
    id_c3 = add_contrat({
        "id_fournisseur": id_frn, "id_bien": ctx["id_bien"], "id_societe": "",
        "objet": "Contrat tacite sans échéance",
        "date_echeance": "", "reconduction_tacite": "1", "statut": "Actif",
    })
    id_c4 = add_contrat({
        "id_fournisseur": id_frn, "id_bien": ctx["id_bien"], "id_societe": "",
        "objet": "Contrat résilié",
        "date_echeance": (today + timedelta(days=40)).isoformat(),
        "preavis_jours": 30, "statut": "Résilié",
    })
    return {
        "id_frn": id_frn, "id_c1": id_c1, "id_c2": id_c2,
        "id_c3": id_c3, "id_c4": id_c4, **ctx,
    }

def test_get_toutes_alertes_categorie_contrats_fournisseurs(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    donnees = _seed_alertes_contrats(db_test, suffixe="cat")

    from db.alertes import CATEGORIES_ALERTES, get_toutes_alertes, vider_cache_alertes

    assert "contrats_fournisseurs" in CATEGORIES_ALERTES

    vider_cache_alertes()
    alertes = get_toutes_alertes(categorie="contrats_fournisseurs")
    par_titre = {a["message"]: a for a in alertes}

    msgs_c1 = [m for m in par_titre if "Entretien chaudière" in m]
    assert len(msgs_c1) == 1
    assert par_titre[msgs_c1[0]]["severite"] == "avertissement"
    assert par_titre[msgs_c1[0]]["categorie"] == "contrats_fournisseurs"

    msgs_c2 = [m for m in par_titre if "Contrat dépassé" in m]
    assert len(msgs_c2) == 1
    assert par_titre[msgs_c2[0]]["severite"] == "critique"

    texte_complet = json.dumps(alertes, ensure_ascii=False)
    assert "Contrat tacite sans échéance" not in texte_complet
    assert "Contrat résilié" not in texte_complet

    assert len(alertes) == 2
    vider_cache_alertes()

def test_action_contrat_fournisseur_arrive_dans_a_traiter(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    _seed_alertes_contrats(db_test, suffixe="atr")

    from db.alertes import vider_cache_alertes
    from services.a_traiter import construire_actions_a_traiter

    vider_cache_alertes()
    actions = construire_actions_a_traiter(id_societe=None, annee=None)
    modules = {a.get("module") for a in actions}
    assert "contrats_fournisseurs" in modules
    titres = [a["titre"] for a in actions if a.get("module") == "contrats_fournisseurs"]
    assert any("Entretien chaudière" in t for t in titres)
    vider_cache_alertes()

def test_ecran_fournisseurs_liste_200_badges_formulaires_filtres(app_test, db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    ctx = _seed_societe_bien(db_test, suffixe="ecr")

    resp = app_test.get("/fournisseurs")
    assert resp.status_code == 200

    resp = app_test.post("/fournisseurs/ajouter", data={
        "nom": "Engie Pro", "famille": "Énergie",
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert b"Engie Pro" in resp.data

    assert b"\xc3\x89nergie" in resp.data or "Énergie".encode("utf-8") in resp.data

    from db.fournisseurs import get_fournisseurs
    id_frn = next(f["id_fournisseur"] for f in get_fournisseurs() if f["nom"] == "Engie Pro")

    resp = app_test.post("/fournisseurs/contrats/ajouter", data={
        "id_fournisseur": id_frn, "id_bien": ctx["id_bien"], "id_societe": "",
        "objet": "Gaz immeuble", "date_debut": "2026-01-01",
        "date_echeance": "2027-01-01", "preavis_jours": "30",
        "montant_annuel_cents": "1200.00", "statut": "Actif",
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert "Gaz immeuble".encode("utf-8") in resp.data

    resp = app_test.post(f"/fournisseurs/{id_frn}/modifier", data={
        "nom": "Engie Professionnels", "famille": "Énergie",
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert "Engie Professionnels".encode("utf-8") in resp.data

    resp = app_test.get("/fournisseurs", query_string={"famille": "Énergie"})
    assert resp.status_code == 200
    assert "Gaz immeuble".encode("utf-8") in resp.data
    resp = app_test.get("/fournisseurs", query_string={"famille": "Eau"})
    assert resp.status_code == 200
    assert "Gaz immeuble".encode("utf-8") not in resp.data
    resp = app_test.get("/fournisseurs", query_string={"statut": "Résilié"})
    assert resp.status_code == 200
    assert "Gaz immeuble".encode("utf-8") not in resp.data

def test_archivage_fournisseur_et_contrat_jamais_suppression(app_test, db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    ctx = _seed_societe_bien(db_test, suffixe="arch")
    id_frn = add_fournisseur({"nom": "Suez Propreté", "famille": "Entretien"})
    id_ctr = add_contrat({
        "id_fournisseur": id_frn, "id_bien": ctx["id_bien"], "id_societe": "",
        "objet": "Ménage parties communes", "statut": "Actif",
    })

    resp = app_test.post(f"/fournisseurs/contrats/{id_ctr}/archiver", follow_redirects=True)
    assert resp.status_code == 200
    assert get_contrat(id_ctr)["archive"] == 1

    assert "Ménage parties communes".encode("utf-8") not in resp.data

    resp = app_test.post(f"/fournisseurs/{id_frn}/archiver", follow_redirects=True)
    assert resp.status_code == 200
    assert get_fournisseur(id_frn)["archive"] == 1

def _seed_carte_fournisseur(db_path: str, suffixe: str = "carte") -> dict:
    ctx = _seed_societe_bien(db_path, suffixe=suffixe)
    id_frn = add_fournisseur({"nom": f"Prestataire {suffixe}", "famille": "Entretien"})
    id_ctr_actif = add_contrat({
        "id_fournisseur": id_frn, "id_bien": ctx["id_bien"], "id_societe": "",
        "objet": "Contrat actif carte", "date_echeance": "2027-01-01",
        "preavis_jours": 30, "statut": "Actif",
    })

    add_contrat({
        "id_fournisseur": id_frn, "id_bien": ctx["id_bien"], "id_societe": "",
        "objet": "Contrat résilié carte", "date_echeance": "2027-01-01",
        "preavis_jours": 30, "statut": "Résilié",
    })
    return {"id_frn": id_frn, "id_ctr_actif": id_ctr_actif, **ctx}

def test_service_groupe_fournisseurs_contrat_actif_seul(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    donnees = _seed_carte_fournisseur(db_test, suffixe="svc")

    from services.cartographie_patrimoine import construire_cartographie_patrimoine

    graph = construire_cartographie_patrimoine()
    fournisseurs = graph["intermediaires"]["fournisseurs"]
    assert len(fournisseurs) == 1
    groupe = fournisseurs[0]
    assert groupe["id_fournisseur"] == donnees["id_frn"]
    assert groupe["famille"] == "Entretien"

    assert len(groupe["rattachements"]) == 1
    assert groupe["rattachements"][0]["objet"] == "Contrat actif carte"
    assert groupe["rattachements"][0]["type"] == "bien"

def test_carte_standalone_groupe_fournisseur_apres_syndics(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    donnees = _seed_carte_fournisseur(db_test, suffixe="html")

    resp = app_test.get("/cartographie-patrimoine?lecture=intermediaire")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "<h2>Prestataire html</h2>" in body
    assert "Fournisseur · Entretien" in body

    debut = body.index("<h2>Prestataire html</h2>")
    groupe = body[debut:body.index("</section>", debut)]
    assert "Contrat actif carte" in groupe
    assert "Contrat résilié carte" not in groupe
    assert "/fournisseurs/%s" % donnees["id_frn"] in body

    assert "<h2>Gestion directe</h2>" not in body or (
        body.index("<h2>Prestataire html</h2>") < body.index("<h2>Gestion directe</h2>")
    )

    from services.cartographie_patrimoine import construire_cartographie_patrimoine

    graph = construire_cartographie_patrimoine()
    assert len(graph["intermediaires"]["fournisseurs"]) == 1

def test_js_deep_link_fournisseur_branche_presente():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    assert "fournisseurById" in code_js
    assert "function renderFournisseur(" in code_js
    assert "fournisseur: renderFournisseur," in code_js

    corps_restauration = _isoler_corps(code_js, "function appliquerEtatUrl(")
    assert 'else if (type === "fournisseur") {' in corps_restauration
    assert "fournisseurById.has(id)" in corps_restauration
    assert 'activerVue("intermediaire");' in corps_restauration

def test_js_verrous_lot8_inchanges():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    verifier_verrous_navigation_carte(code_js)
    _verifier_remplacements_etat_autorises(code_js)
    assert code_js.count("scrollIntoView(") == 1

def test_js_gardes_altitude_et_plancher_detenteur_inchanges():
    """Documentation retirée de la version publique."""
    code_js = _code_js()
    assert code_js.count("if (altitudeCourante !== 2) {") >= 5
    assert code_js.count("viewDetenteur && !viewDetenteur.hidden") >= 4

def test_accueil_forme_vide_etendue_zero_nom_fournisseur(monkeypatch, db_test):
    _monkeypatch_db(db_test, monkeypatch)
    _seed_carte_fournisseur(db_test, suffixe="acc")

    from routes.dashboard import _construire_carte_patrimoine_aujourdhui, _CARTE_PATRIMOINE_VIDE

    assert _CARTE_PATRIMOINE_VIDE["intermediaires"]["fournisseurs"] == []

    carte = _construire_carte_patrimoine_aujourdhui(None, {"erreur": False, "actions": []})
    assert carte["intermediaires"] == {
        "gestionnaires": [],
        "syndics": [],
        "fournisseurs": [],
        "gestion_directe": {"nb_biens": 0, "biens": []},
    }
    texte = json.dumps(carte, ensure_ascii=False)
    assert "Prestataire acc" not in texte

def test_accueil_route_zero_nom_fournisseur_html(app_test, db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    _seed_carte_fournisseur(db_test, suffixe="rte")

    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Prestataire rte" not in body
    assert "carto-box-fournisseur" not in body

def test_fiche_bien_section_contrats_fournisseurs(app_test, db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    ctx = _seed_societe_bien(db_test, suffixe="fiche")
    id_frn = add_fournisseur({"nom": "Groupama Assurances", "famille": "Assurance"})
    add_contrat({
        "id_fournisseur": id_frn, "id_bien": ctx["id_bien"], "id_societe": "",
        "objet": "Assurance PNO", "date_echeance": "2027-03-15",
        "preavis_jours": 60, "statut": "Actif",
    })

    resp = app_test.get(f"/biens/{ctx['id_bien']}/modifier")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "accordion-contrats-fournisseurs" in body
    assert "Assurance PNO" in body
    assert "Groupama Assurances" in body

def test_verrous_transverses_recapitulatif():
    code_js = _code_js()
    verifier_verrous_navigation_carte(code_js)
    _verifier_remplacements_etat_autorises(code_js)
    assert code_js.count("scrollIntoView(") == 1
    assert code_js.count("if (altitudeCourante !== 2) {") >= 5
    assert code_js.count("viewDetenteur && !viewDetenteur.hidden") >= 4

def _verifier_remplacements_etat_autorises(code_js):
    """Documentation retirée de la version publique."""
    fiche = _isoler_corps(code_js, "function recevoirNavigationFiche(")
    assert fiche.count("ecrireHistorique(") == 1
    assert 'ecrireHistorique({ carteFiche: url.href }, location.href, false);' in fiche
    actualisation = _isoler_corps(code_js, "function rafraichirCarte(")
    assert actualisation.count("ecrireHistorique(") == 2
    assert 'if (ajouterHistorique) ecrireHistorique(etat, url.href, true);' in actualisation
    assert 'else ecrireHistorique(etat, url.href, false);' in actualisation
    assert 'event.origin !== location.origin' in fiche
    assert 'event.source !== ficheInterne.contentWindow' in fiche
    nettoyage = _isoler_corps(code_js, "function nettoyerHash(")
    retour = _isoler_corps(code_js, "function transmettreEtatCarte(")
    assert nettoyage.count("ecrireHistorique(") == 1
    assert retour.count("ecrireHistorique(") == 1
    assert 'ecrireHistorique(null, location.pathname + location.search, false);' in nettoyage
    assert 'ecrireHistorique(history.state, location.pathname + location.search + hash, false);' in retour
    assert 'url.origin !== location.origin' in retour
    assert 'url.searchParams.get("origine") !== "carte"' in retour
