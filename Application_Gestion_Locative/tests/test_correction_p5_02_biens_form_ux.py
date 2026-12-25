"""Documentation retirée de la version publique."""
import os
import sqlite3

from flask import Flask
from tests._aides_app_test import installer_nav_url
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

from helpers import cents_to_euros
from routes import biens as mod_biens

def _build_biens_test_app():
    """Documentation retirée de la version publique."""
    template_dir = os.path.join(os.path.dirname(__file__), "..", "templates")
    app = Flask(__name__)
    installer_nav_url(app)
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    app.jinja_loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% block breadcrumb_items %}{% endblock %}"
                "{% with messages = get_flashed_messages(with_categories=true) %}"
                "{% if messages %}"
                "{% for category, message in messages %}<div class='flash {{ category }}'>{{ message }}</div>{% endfor %}"
                "{% endif %}"
                "{% endwith %}"
                "{% block content %}{% endblock %}"
            )
        }),
        FileSystemLoader(template_dir),
    ])
    app.jinja_env.filters["cents_to_euros"] = cents_to_euros
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr
    app.jinja_env.globals["csrf_token"] = lambda: "TEST-CSRF"

    app.jinja_env.globals.update(
        plancher_annee=lambda: 2026, plancher_date=lambda: '2026-01-01',
        plancher_mois=lambda: '2026-01', plancher_libelle=lambda: '01/01/2026')
    app.jinja_env.globals["get_documents"] = lambda *_args, **_kwargs: []
    app.jinja_env.globals["url_for"] = (
        lambda endpoint, **_kwargs: "/biens"
        if endpoint in {"biens_liste", "biens.biens_liste"}
        else f"/{endpoint.replace('.', '/')}"
    )

    @app.context_processor
    def inject_zones_tendues():
        return {"zones_tendues_cp_list": ["75020"]}

    app.register_blueprint(mod_biens.bp)
    return app

def _seed_societe(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, regime_fiscal)
        VALUES (?, ?, ?)
        """,
        ("SOC-TEST", "SCI Test", "IR"),
    )
    conn.commit()
    conn.close()

def _seed_bien_minimal(db_path, id_bien, cp="75020", ville="Paris"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, adresse_numero_rue,
            adresse_code_postal, adresse_ville, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, archive, zone_tendue
        ) VALUES (?, ?, ?, ?, ?, ?, 'Appartement', 'Vide', 20.0, 0, 0, 0, 0)
        """,
        (id_bien, "SOC-TEST", f"12 rue du Test, {cp} {ville}", "12 rue du Test", cp, ville),
    )
    conn.commit()
    conn.close()

def _get_zone_tendue(db_path, id_bien):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT zone_tendue FROM biens WHERE id_bien = ?", (id_bien,)).fetchone()
    conn.close()
    return row[0] if row else None

def test_post_sans_checkbox_zone_tendue_cp_paris_active_flag(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-ZT-ON",
            "type_lot": "Appartement", "regime_location": "Vide", "statut_bien": "Loué",
            "id_societe": "SOC-TEST",
            "adresse_numero_rue": "12 rue du Test",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert _get_zone_tendue(db_test, "BIEN-ZT-ON") == 1
    assert "Zone tendue détectée automatiquement" in html

def test_post_sans_checkbox_zone_tendue_cp_nancy_desactive_flag(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.post(
        "/biens/ajouter",
        data={
                "id_bien": "BIEN-ZT-OFF",
                "type_lot": "Appartement", "regime_location": "Vide", "statut_bien": "Loué",
                "id_societe": "SOC-TEST",
                "adresse_numero_rue": "15 rue du Test",
                "adresse_code_postal": "88000",
                "adresse_ville": "Epinal",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert _get_zone_tendue(db_test, "BIEN-ZT-OFF") == 0
    assert "Zone tendue détectée automatiquement" not in html

def test_update_existant_avec_cp_paris_active_flag_meme_si_form_ne_contient_pas_zone_tendue(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-UPDATE-ZT", cp="54000", ville="Nancy")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.post(
        "/biens/BIEN-UPDATE-ZT/modifier",
        data={
            "id_bien": "BIEN-UPDATE-ZT",
            "id_societe": "SOC-TEST",
            "adresse_numero_rue": "12 rue du Test",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "indice_revision": "IRL",
            "statut_bien": "Loué",
        },
        follow_redirects=True,
    )
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert _get_zone_tendue(db_test, "BIEN-UPDATE-ZT") == 1
    assert "Zone tendue détectée automatiquement" in html

def test_formulaire_ne_contient_plus_checkbox_zone_tendue(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-SMOKE-ZT")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-SMOKE-ZT/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert 'name="zone_tendue"' not in html

def test_formulaire_js_zone_tendue_protege_has_si_set_absent(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-JS-GARDE-ZT")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-JS-GARDE-ZT/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert "typeof ZONES_TENDUES_CP_SET !== 'undefined'" in html
    assert "typeof ZONES_TENDUES_CP_SET.has === 'function'" in html
    assert "cpZoneTendueSet && cpZoneTendueSet.has(cp)" in html
    assert "window.verifierZoneTendueCP = verifierZoneTendueCP" in html
    assert "var estHabitation =" in html
    assert "cpInitial.addEventListener('input'" in html

def test_formulaire_bien_expose_synthese_progression_et_zone_tendue(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-SYNTHESE-ZT")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-SYNTHESE-ZT/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert 'id="bien-form-progress-summary"' in html
    assert 'id="bien-first-incomplete-link"' in html
    assert 'id="bien-zone-tendue-state"' in html
    assert "window.actualiserSyntheseBien" in html
    assert "Zone tendue active" in html
    assert "Premiere section a completer" in html

def test_formulaire_contient_accordion_7_volets(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-ACCORDION")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-ACCORDION/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200

    assert 'id="collapse-identification"' in html
    assert 'id="collapse-caracteristiques"' in html
    assert 'id="collapse-encadrement"' in html
    assert 'id="collapse-financier"' in html
    assert 'id="collapse-gli"' in html
    assert 'id="collapse-gestion-deleguee"' in html
    assert 'id="collapse-tva"' in html

    assert 'id="collapse-identification" class="collapse show"' in html

    assert 'id="collapse-caracteristiques" class="collapse show"' not in html
    assert 'id="collapse-financier" class="collapse show"' not in html
    assert 'id="collapse-gli" class="collapse show"' not in html
    assert 'id="collapse-gestion-deleguee" class="collapse show"' not in html

    assert 'id="accordionBien"' in html

def test_formulaire_ne_contient_plus_mention_au_moins_un_element(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-ADDR-CLEAN")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-ADDR-CLEAN/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert "(au moins un element)" not in html
    assert "L'adresse est obligatoire a l'enregistrement." not in html
