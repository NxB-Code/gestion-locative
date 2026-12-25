"""Documentation retirée de la version publique."""

from __future__ import annotations

from tests._verrous_navigation_carte import verifier_verrous_navigation_carte

import os
import re
import sqlite3

import pytest
from datetime import datetime

from database import get_parametre, set_parametre

CHEMIN_JS = os.path.join(os.path.dirname(__file__), "..", "static", "js", "cartographie_patrimoine.js")
CHEMIN_COMPOSANT = os.path.join(os.path.dirname(__file__), "..", "templates", "_carte_patrimoine.html")
CHEMIN_PARAMETRES_SMTP = os.path.join(os.path.dirname(__file__), "..", "templates", "parametres_smtp.html")

def _code_js() -> str:
    with open(CHEMIN_JS, encoding="utf-8") as f:
        return f.read()

def _code_composant() -> str:
    with open(CHEMIN_COMPOSANT, encoding="utf-8") as f:
        return f.read()

def _code_parametres_smtp() -> str:
    with open(CHEMIN_PARAMETRES_SMTP, encoding="utf-8") as f:
        return f.read()

def _monkeypatch_db(db_test, monkeypatch) -> None:
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)

def _niveau_selectionne(body: str) -> str:
    """Documentation retirée de la version publique."""
    debut = body.index('<select name="niveau_affichage">')
    bloc = body[debut:body.index("</select>", debut)]
    return re.search(r'<option value="(\w+)" selected>', bloc).group(1)

def _seed_indicateurs(db_path: str, suffixe: str = "l9") -> dict:
    """Documentation retirée de la version publique."""
    id_societe = f"soc_{suffixe}"
    id_bien_1 = f"bien_{suffixe}_a"
    id_bien_2 = f"bien_{suffixe}_b"
    id_loc_1 = f"loc_{suffixe}_a"
    id_loc_2 = f"loc_{suffixe}_b"
    annee = datetime.now().year

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (id_societe, f"SCI Lot9 {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 'Appartement', 40.0, 'Loué', 0)""",
        (id_bien_1, id_societe, f"1 rue du Lot 9 {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 'Appartement', 45.0, 'Loué', 0)""",
        (id_bien_2, id_societe, f"2 rue du Lot 9 {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES (?, ?, ?, 'Actif', 0, '2026-01-01', '2028-06-30', 70000, 5000, 140000)""",
        (id_loc_1, id_bien_1, f"Petit Robert {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
            date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
           VALUES (?, ?, ?, 'Actif', 0, '2026-01-01', '2027-03-15', 60000, 4000, 120000)""",
        (id_loc_2, id_bien_2, f"Grande Simone {suffixe}"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
           (id_transaction, id_locataire, mois_facturation, total_appele, total_encaisse_reel, statut_paiement)
           VALUES (?, ?, ?, 75000, 80000, 'Soldé')""",
        (f"flux_{suffixe}_a", id_loc_1, f"{annee}-05"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
           (id_transaction, id_locataire, mois_facturation, total_appele, total_encaisse_reel, statut_paiement)
           VALUES (?, ?, ?, 64000, 0, 'Impayé')""",
        (f"flux_{suffixe}_b", id_loc_2, f"{annee}-05"),
    )
    conn.commit()
    conn.close()
    return {
        "id_societe": id_societe,
        "id_bien_1": id_bien_1,
        "id_bien_2": id_bien_2,
        "loyer_cc_1": 75000,
        "loyer_cc_2": 64000,
        "encaisse_societe": 80000,
        "echeance_1": "2028-06-30",
        "echeance_2": "2027-03-15",
    }

def test_defauts_niveau_et_densite_sans_parametre(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    from routes.parametres import niveau_affichage_effectif, densite_carte_effective

    assert niveau_affichage_effectif() == "complet"
    assert densite_carte_effective() == "confort"

def test_set_get_roundtrip(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    from routes.parametres import niveau_affichage_effectif, densite_carte_effective

    set_parametre("niveau_affichage", "essentiel")
    assert niveau_affichage_effectif() == "essentiel"
    set_parametre("densite_carte", "compact")
    assert densite_carte_effective() == "compact"

    set_parametre("niveau_affichage", "complet")
    assert niveau_affichage_effectif() == "complet"

def test_valeur_inconnue_retombe_sur_defaut(db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    from routes.parametres import niveau_affichage_effectif, densite_carte_effective

    set_parametre("niveau_affichage", "n_importe_quoi")
    assert niveau_affichage_effectif() == "complet"
    set_parametre("densite_carte", "XXL")
    assert densite_carte_effective() == "confort"

def test_post_bascule_niveau_persistance_et_redirect(app_test, db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    from routes.parametres import niveau_affichage_effectif

    resp = app_test.post(
        "/affichage/basculer-niveau",
        headers={"Referer": "http://localhost/cartographie-patrimoine"},
    )
    assert resp.status_code == 302

    assert resp.headers["Location"] == "/cartographie-patrimoine"
    assert niveau_affichage_effectif() == "essentiel"

    resp2 = app_test.post("/affichage/basculer-niveau")
    assert resp2.status_code == 302
    assert resp2.headers["Location"] == "/"
    assert niveau_affichage_effectif() == "complet"

def test_post_bascule_densite_persistance_et_redirect(app_test, db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    from routes.parametres import densite_carte_effective

    resp = app_test.post(
        "/affichage/basculer-densite",
        headers={"Referer": "http://localhost/"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"
    assert densite_carte_effective() == "compact"

@pytest.mark.parametrize("url", ["/affichage/basculer-niveau", "/affichage/basculer-densite"])
def test_post_bascule_referent_d_un_autre_hote_donne_exactement_l_accueil(app_test, db_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    _monkeypatch_db(db_test, monkeypatch)
    resp = app_test.post(url, headers={"Referer": "http://exemple.org/journal"})
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"
    assert "exemple.org" not in resp.headers["Location"]

def test_rendu_attribut_racine_niveau_sur_les_2_surfaces(app_test, db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    for niveau in ("essentiel", "complet"):
        set_parametre("niveau_affichage", niveau)
        for url in ("/aujourdhui", "/cartographie-patrimoine"):
            resp = app_test.get(url)
            assert resp.status_code == 200
            body = resp.get_data(as_text=True)
            assert f'data-niveau-affichage="{niveau}"' in body
            assert 'data-densite-carte="confort"' in body

def test_indicateur_bandeau_present_libelle_complet_et_essentiel(app_test, db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)

    set_parametre("niveau_affichage", "complet")
    resp = app_test.get("/espace/reglages")
    assert resp.status_code == 200
    assert _niveau_selectionne(resp.get_data(as_text=True)) == "complet"

    set_parametre("niveau_affichage", "essentiel")
    resp = app_test.get("/espace/reglages")
    assert _niveau_selectionne(resp.get_data(as_text=True)) == "essentiel"

def test_section_affichage_dans_parametres(app_test, db_test, monkeypatch):
    _monkeypatch_db(db_test, monkeypatch)
    resp = app_test.get("/parametres")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert 'data-testid="parametres-affichage"' in body
    assert 'name="niveau_affichage"' in body
    assert 'name="densite_carte"' in body
    assert 'value="essentiel"' in body
    assert 'value="compact"' in body

def test_service_prochaine_echeance_bail_min_et_toujours_posee(db_test, monkeypatch):
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    donnees = _seed_indicateurs(db_test, suffixe="svc")

    from services.cartographie_patrimoine import construire_cartographie_patrimoine

    graph = construire_cartographie_patrimoine(id_societe=donnees["id_societe"])
    societe = next(s for s in graph["societes"] if s["id_societe"] == donnees["id_societe"])
    assert societe["prochaine_echeance_bail"] == donnees["echeance_2"], "le MIN des 2 échéances doit être retenu"

    conn = sqlite3.connect(db_test)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_svc_vide', 'SCI Vide Svc', 0)"
    )
    conn.execute(
        """INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES ('bien_svc_vide', 'soc_svc_vide', '9 rue Vide', 'Appartement', 30.0, 'Disponible', 0)"""
    )
    conn.commit()
    conn.close()

    graph2 = construire_cartographie_patrimoine(id_societe="soc_svc_vide")
    societe_vide = next(s for s in graph2["societes"] if s["id_societe"] == "soc_svc_vide")
    assert "prochaine_echeance_bail" in societe_vide, "la clé doit être posée même sans aucun bail"
    assert societe_vide["prochaine_echeance_bail"] == ""

def test_css_scope_niveau_essentiel_masque_carto_ind():
    code = _code_composant()
    assert 'html[data-niveau-affichage="essentiel"] .carto-ind { display:none; }' in code

def test_signal_essentiel_present_et_gate():
    code = _code_composant()
    assert 'class="carto-niveau-signal" data-testid="carto-niveau-signal"' in code
    assert "Niveau Essentiel : les indicateurs sont masqués" in code
    assert "passer en Complet" in code
    assert 'html[data-niveau-affichage="essentiel"] .carto-niveau-signal { display:block; }' in code

    debut = code.index(".carto-niveau-signal {")
    fin = code.index("}", debut)
    regle_defaut = code[debut : fin + 1]
    assert "display:none" in regle_defaut

def test_panne_get_parametre_rendu_200_avec_defauts(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""

    def _casse(*_args, **_kwargs):
        raise RuntimeError("simulation panne table parametres")

    monkeypatch.setattr("routes.parametres.get_parametre", _casse)

    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert 'data-niveau-affichage="complet"' in body
    assert 'data-densite-carte="confort"' in body

    resp = app_test.get("/espace/reglages")
    assert resp.status_code == 200
    assert _niveau_selectionne(resp.get_data(as_text=True)) == "complet"

def test_verrou_hash_pushstate_replacestate_inchange():
    code_js = _code_js()
    verifier_verrous_navigation_carte(code_js)

def test_verrou_aucun_nouveau_script_composant():
    code = _code_composant()
    assert code.count("<script") == 2

    assert len(re.findall(r'<script\b[^>]*\bsrc="[^"]*cartographie_patrimoine\.js', code)) == 1
    assert re.sub(r'\{#.*?#\}', '', code, flags=re.S).count("cartographie_patrimoine.js") == 1

def test_verrou_sobriete_aucun_canvas_svg_nouveau():
    code = _code_composant()
    assert "<canvas" not in code
    assert "<svg" not in code

def test_verrou_carto_ind_ligne_unique_petite_texte_muted():
    """Documentation retirée de la version publique."""
    code = _code_composant()

    assert code.count("\n  .carto-ind {") == 1
    debut = code.index("\n  .carto-ind {") + 1
    fin = code.index("}", debut)
    regle = code[debut : fin + 1]
    assert "font-size:.72rem" in regle
    assert "var(--gl-text-muted)" in regle
