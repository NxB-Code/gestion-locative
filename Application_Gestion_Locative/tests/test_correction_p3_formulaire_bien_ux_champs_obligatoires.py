"""Documentation retirée de la version publique."""
import html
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
        """Documentation retirée de la version publique."""
        return {"zones_tendues_cp_list": []}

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

def _charger_bien(db_path, id_bien):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        """
        SELECT id_bien, id_societe, adresse_complete, adresse_numero_rue,
               surface_m2, loyer_hc_base, nb_pieces, annee_construction
        FROM biens
        WHERE id_bien = ?
        """,
        (id_bien,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None

def _seed_bien_minimal(db_path, id_bien, type_lot="Appartement", regime_location="Vide"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, adresse_numero_rue,
            type_lot, regime_location, surface_m2, loyer_hc_base, charges_base, archive
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, 0)
        """,
        (id_bien, "SOC-TEST", "12 rue du Test", "12 rue du Test", type_lot, regime_location, 12.0),
    )
    conn.commit()
    conn.close()

def test_post_avec_id_societe_et_adresse_partielle_reussit(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-ADDR-PART",
            "type_lot": "Appartement", "regime_location": "Vide", "statut_bien": "Loué",
            "id_societe": "SOC-TEST",
            "adresse_numero_rue": "12 rue des Lilas",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302

    assert response.headers["Location"].endswith("/biens/BIEN-ADDR-PART/modifier")

    bien = _charger_bien(db_test, "BIEN-ADDR-PART")
    assert bien is not None
    assert bien["id_societe"] == "SOC-TEST"
    assert bien["adresse_numero_rue"] == "12 rue des Lilas"
    assert bien["adresse_complete"] == "12 rue des Lilas"

def test_post_avec_champs_numeriques_vides_reussit(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-NUM-VIDES",
            "type_lot": "Appartement", "regime_location": "Vide", "statut_bien": "Loué",
            "id_societe": "SOC-TEST",
            "adresse_numero_rue": "5 avenue du Test",
            "surface_m2": "",
            "loyer_hc_base": "",
            "nb_pieces": "",
            "annee_construction": "",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    bien = _charger_bien(db_test, "BIEN-NUM-VIDES")
    assert bien is not None
    assert bien["surface_m2"] is None
    assert bien["loyer_hc_base"] == 0

    assert bien["nb_pieces"] is None
    assert bien["annee_construction"] is None

def test_post_sans_adresse_echoue_avec_message_metier(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-SANS-ADRESSE",
            "type_lot": "Appartement", "regime_location": "Vide", "statut_bien": "Loué",
            "id_societe": "SOC-TEST",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "L'adresse est obligatoire." in html.unescape(response.data.decode("utf-8"))
    assert _charger_bien(db_test, "BIEN-SANS-ADRESSE") is None

def test_post_sans_societe_echoue(db_test):
    """Documentation retirée de la version publique."""
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-SANS-SOCIETE",
            "type_lot": "Appartement", "regime_location": "Vide", "statut_bien": "Loué",
            "adresse_numero_rue": "9 rue du Test",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"La soci" in response.data
    assert _charger_bien(db_test, "BIEN-SANS-SOCIETE") is None

def test_template_affiche_note_globale_et_marquage_adresse(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/ajouter")
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert "Les champs marques d'un" in html
    assert "ID Bien <span class=\"text-danger\">*</span>" in html
    assert 'class="form-label fw-semibold">Soci' in html
    assert '<span class="text-danger">*</span>' in html
    assert '<span class="text-danger">*</span>' in html
    assert "Numero et rue <span class=\"text-danger\">*</span>" in html
    assert "(optionnel)" not in html
    assert "L'adresse est obligatoire a l'enregistrement." not in html

def test_page_modifier_bien_nu_contient_bloc_gestion_deleguee(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-GESTION-NU", type_lot="Appartement", regime_location="Vide")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-GESTION-NU/modifier")
    page = response.data.decode("utf-8")

    assert response.status_code == 200
    assert 'id="bloc-gestion-deleguee"' in page
    assert 'id="gestion_deleguee"' in page
