"""Documentation retirée de la version publique."""
import os
import re
import sqlite3

from flask import Flask
from tests._aides_app_test import installer_nav_url
from bs4 import BeautifulSoup
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

from helpers import cents_to_euros
from routes import biens as mod_biens

TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")

def _build_biens_test_app():
    """Documentation retirée de la version publique."""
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
                "{% for category, message in messages %}"
                "<div class='flash {{ category }}'>{{ message }}</div>"
                "{% endfor %}{% endif %}{% endwith %}"
                "{% block content %}{% endblock %}"
            ),
            "_documents_widget.html": "",
        }),
        FileSystemLoader(TEMPLATES_DIR),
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
        return {"zones_tendues_cp_list": ["75020"]}

    app.register_blueprint(mod_biens.bp)
    return app

def _seed_societe(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, regime_fiscal) VALUES (?, ?, ?)",
        ("SOC-TEST", "SCI Test", "IR"),
    )
    conn.commit()
    conn.close()

def _seed_bien_minimal(db_path, id_bien, type_lot="Appartement", regime_location="Vide"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, adresse_numero_rue,
            adresse_code_postal, adresse_ville, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, archive, zone_tendue
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 20.0, 0, 0, 0, 0)
        """,
        (
            id_bien, "SOC-TEST",
            "12 rue du Test, 75020 Paris", "12 rue du Test",
            "75020", "Paris", type_lot, regime_location,
        ),
    )
    conn.commit()
    conn.close()

def test_bien_accordion_7_volets_presents(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-P503-VOLETS")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-P503-VOLETS/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200

    assert 'id="collapse-identification"' in html
    assert 'id="collapse-caracteristiques"' in html
    assert 'id="collapse-encadrement"' in html
    assert 'id="collapse-financier"' in html
    assert 'id="collapse-gli"' in html
    assert 'id="collapse-gestion-deleguee"' in html
    assert 'id="collapse-tva"' in html

    assert 'id="accordionBien"' in html

def test_bien_volet_identification_ouvert_par_defaut(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-P503-OPEN")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-P503-OPEN/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert 'id="collapse-identification" class="collapse show"' in html

    assert 'id="collapse-financier" class="collapse show"' not in html
    assert 'id="collapse-gli" class="collapse show"' not in html

def test_bien_badges_progression_presents(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-P503-BADGES")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-P503-BADGES/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert 'id="badge-identification"' in html
    assert 'id="badge-caracteristiques"' in html
    assert 'id="badge-encadrement"' in html
    assert 'id="badge-financier"' in html
    assert 'id="badge-gli"' in html
    assert 'id="badge-gestion-deleguee"' in html
    assert 'id="badge-tva"' in html

def test_bien_ids_filtrage_p1_12_preserves(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-P503-IDS")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-P503-IDS/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200

    assert 'id="bloc-nb-pieces"' in html
    assert 'id="bloc-annee-construction"' in html
    assert 'id="bloc-dpe"' in html
    assert 'id="section-encadrement"' in html
    assert 'id="bloc-gli"' in html
    assert 'id="bloc-gestion-deleguee"' in html

def test_bien_volet_gestion_deleguee_visible_appartement(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-P503-GESTION", type_lot="Appartement")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-P503-GESTION/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert 'id="bloc-gestion-deleguee"' in html
    assert 'id="gestion_deleguee"' in html

def test_bien_toggle_gestion_deleguee_est_dans_le_header(db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, "BIEN-P503-TOGGLE", type_lot="Appartement")
    app = _build_biens_test_app()
    client = app.test_client()

    response = client.get("/biens/BIEN-P503-TOGGLE/modifier")
    html = response.data.decode("utf-8")

    assert response.status_code == 200
    assert 'form-check form-switch mb-0" onclick="event.stopPropagation()"' in html
    assert 'class="form-check-label text-white small" for="gestion_deleguee"' in html
    assert 'Ce bien est en gestion déléguée (un tiers gère pour le compte du bailleur)' not in html

def _lire_template(template_name):
    """Documentation retirée de la version publique."""
    path = os.path.join(TEMPLATES_DIR, template_name)
    with open(path, encoding="utf-8") as f:
        return f.read()

def test_tous_les_labels_bien_sont_en_gras():
    """Documentation retirée de la version publique."""
    contenu = _lire_template("biens_form.html")
    labels_non_gras = re.findall(r'<label[^>]*class="form-label"[^>]*>', contenu)
    assert not labels_non_gras, (
        f"DEC-019 violée : {len(labels_non_gras)} labels Bien sans fw-semibold trouvés."
    )

def test_tous_les_labels_locataire_sont_en_gras():
    """Documentation retirée de la version publique."""
    contenu = _lire_template("locataires_form.html")
    labels_non_gras = re.findall(r'<label[^>]*class="form-label"[^>]*>', contenu)
    assert not labels_non_gras, (
        f"DEC-019 violée : {len(labels_non_gras)} labels Locataire sans fw-semibold trouvés."
    )

def test_locataire_labels_obligatoires_ont_span_text_danger(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    _seed_bien_minimal(db_test, 'BIEN-P503-LABEL')
    with sqlite3.connect(db_test) as conn:
        conn.execute("""INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire)
                        VALUES ('LOC-P503-LABEL','Locataire fictif labels','BIEN-P503-LABEL','Actif')""")
    for url in ('/locataires/ajouter', '/locataires/LOC-P503-LABEL/modifier?carte_interne=1'):
        response = app_test.get(url)
        assert response.status_code == 200
        rendu = BeautifulSoup(response.text, 'html.parser')
        for identifiant, nom, texte in (
            ('id_locataire', 'id_locataire', 'ID Locataire'),
            ('identite_complete', 'identite_complete', 'Identité complète'),
            ('select_bien', 'id_bien_affecte', 'Bien affecté'),
        ):
            labels = rendu.select(f'label[for="{identifiant}"]')
            controles = rendu.select(f'[id="{identifiant}"]')
            assert len(labels) == len(controles) == 1
            label, controle = labels[0], controles[0]
            assert controle['name'] == nom
            assert label.find_parent('form') is controle.find_parent('form')
            assert 'fw-semibold' in label.get('class', [])
            etoiles = label.select('span.text-danger')
            assert len(etoiles) == 1 and etoiles[0].get_text(strip=True) == '*'
            etoiles[0].extract()
            assert label.get_text(' ', strip=True) == texte
            if identifiant != 'select_bien':
                assert controle.has_attr('required')
            else:

                assert controle.name == 'select' and not controle.has_attr('disabled')
                assert 'obligatoire avant import' in controle.select_one('option[value=""]').text
        if 'carte_interne=1' in url:
            assert rendu.select_one('#select_bien').find_parent('details') is not None

def test_tous_les_champs_du_formulaire_bien_existent_en_base(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        colonnes_biens = {
            row[1] for row in conn.execute("PRAGMA table_info(biens)")
        }
    finally:
        conn.close()

    template_path = os.path.join(TEMPLATES_DIR, "biens_form.html")
    with open(template_path, encoding="utf-8") as f:
        contenu = f.read()

    champs_form = set(
        re.findall(r'<(?:input|select|textarea)[^>]*\bname="([^"]+)"', contenu)
    )

    tolerances = {
        "csrf_token",
        "id_gestionnaire",
        "date_debut_mandat",
        "type_mandat",
        "id_syndic",
        "date_debut",
        "notes_mandat",

        "date_fin", "occupant", "id_associe", "vue_fiche",
        "tva_nature_loyer",

        "id_bien_logement", "dates_a_confirmer", "geste", "etat",
        "lien", "id_occupant",
    }
    champs_inconnus = (champs_form - colonnes_biens) - tolerances

    assert not champs_inconnus, (
        "Champs du formulaire Bien absents du schéma et non tolérés : "
        f"{sorted(champs_inconnus)}"
    )
