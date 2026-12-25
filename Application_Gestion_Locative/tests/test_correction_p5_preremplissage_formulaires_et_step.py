"""Documentation retirée de la version publique."""
import os
import re
import sys
import sqlite3

import pytest
from flask import Flask
from tests._aides_app_test import installer_nav_url
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from routes import biens as mod_biens
from routes import flux as mod_flux
from helpers import cents_to_euros

TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")

def _societe_stub():
    return [{"id_societe": "SOC-TEST", "nom_societe": "SCI Test"}]

def _bien_stub_complet():
    """Documentation retirée de la version publique."""
    return {
        "id_bien": "BIEN-TEST",
        "id_societe": "SOC-TEST",
        "adresse_complete": "1 rue Test",
        "type_lot": "Appartement",
        "regime_location": "Vide",
        "surface_m2": 50.0,
        "statut_bien": "Loué",
        "indice_revision": "IRL",
        "loyer_hc_base": 70000,
        "charges_base": 5000,
        "valeur_achat": 15000000,
        "taxe_fonciere": 120000,
        "assurance_annuelle": 35000,
        "interet_emprunt": 400000,
        "gli_prime_annuelle": 50000,
        "frais_gestion_pct": 0,
        "zone_tendue": 0,
        "gli_active": 0,
        "gli_assureur": "",
        "gli_numero_contrat": "",
        "gli_date_echeance": "",
        "gestion_deleguee": 0,
        "gestionnaire_nom": "",
        "adresse_numero_rue": "",
        "adresse_complement": "",
        "adresse_code_postal": "",
        "adresse_ville": "",
        "annee_construction": None,
        "nb_pieces": None,
        "nb_pieces_principales": None,
        "dpe_classe": "",
        "epoque_construction": "",
        "secteur_geographique": "",
        "loyer_reference": None,
        "loyer_reference_majore": None,
        "complement_loyer": None,
        "justif_complement": "",
        "type_activite_lmnp": "",
        "taux_tva": 0,
        "date_acquisition": "",
    }

def _bien_stub_vide_montants():
    """Documentation retirée de la version publique."""
    b = _bien_stub_complet()
    b["valeur_achat"] = None
    b["taxe_fonciere"] = None
    b["assurance_annuelle"] = None
    b["interet_emprunt"] = None
    b["gli_prime_annuelle"] = None
    return b

def _build_biens_test_app():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    installer_nav_url(app)
    app.secret_key = "cle-test"
    app.config["TESTING"] = True

    app.jinja_loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% block breadcrumb_items %}{% endblock %}"
                "{% with messages = get_flashed_messages(with_categories=true) %}"
                "{% if messages %}{% for category, message in messages %}"
                "<div class='flash {{ category }}'>{{ message }}</div>"
                "{% endfor %}{% endif %}{% endwith %}"
                "{% block content %}{% endblock %}"
                "{% block scripts %}{% endblock %}"
            ),
            "_pagination.html": "",
        }),
        FileSystemLoader(TEMPLATES_DIR),
    ])
    app.jinja_env.filters["cents_to_euros"] = cents_to_euros
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr
    app.jinja_env.globals["url_for"] = lambda endpoint, **kw: f"/{endpoint}"
    app.jinja_env.globals["csrf_token"] = lambda: "TEST-CSRF"

    app.jinja_env.globals.update(
        plancher_annee=lambda: 2026, plancher_date=lambda: '2026-01-01',
        plancher_mois=lambda: '2026-01', plancher_libelle=lambda: '01/01/2026')

    app.jinja_env.globals["get_documents"] = lambda *a, **k: []
    app.jinja_env.globals["get_bail_en_cours"] = lambda *a, **k: None
    app.jinja_env.globals["get_solde_locataire"] = lambda *a, **k: 0

    app.jinja_env.globals["options_epoque"] = mod_biens.options_epoque

    @app.context_processor
    def inject_zones_tendues():
        """Documentation retirée de la version publique."""
        return {"zones_tendues_cp_list": []}

    return app

def _build_flux_test_app():
    """Documentation retirée de la version publique."""
    app = Flask(__name__)
    app.secret_key = "cle-test"
    app.config["TESTING"] = True

    app.jinja_loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% block breadcrumb_items %}{% endblock %}"
                "{% with messages = get_flashed_messages(with_categories=true) %}"
                "{% if messages %}{% for category, message in messages %}"
                "<div class='flash {{ category }}'>{{ message }}</div>"
                "{% endfor %}{% endif %}{% endwith %}"
                "{% block content %}{% endblock %}"
                "{% block scripts %}{% endblock %}"
            ),
            "_pagination.html": "",
        }),
        FileSystemLoader(TEMPLATES_DIR),
    ])
    app.jinja_env.filters["cents_to_euros"] = cents_to_euros
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr
    app.jinja_env.globals["url_for"] = lambda endpoint, **kw: f"/{endpoint}"
    app.jinja_env.globals["csrf_token"] = lambda: "TEST-CSRF"

    app.jinja_env.globals.update(
        plancher_annee=lambda: 2026, plancher_date=lambda: '2026-01-01',
        plancher_mois=lambda: '2026-01', plancher_libelle=lambda: '01/01/2026')
    return app

class TestSafeCentsOrNone:
    """Documentation retirée de la version publique."""

    @pytest.fixture(autouse=True)
    def import_helper(self):
        from routes.biens import _safe_cents_or_none
        self.fn = _safe_cents_or_none

    def test_chaine_vide_retourne_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn("") is None

    def test_none_retourne_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn(None) is None

    def test_espaces_seuls_retournent_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn("   ") is None

    def test_zero_explicite_retourne_zero(self):
        """Documentation retirée de la version publique."""
        assert self.fn("0") == 0

    def test_montant_entier_converti_en_centimes(self):
        """Documentation retirée de la version publique."""
        assert self.fn("150000") == 15000000

    def test_montant_avec_centimes_converti(self):
        """Documentation retirée de la version publique."""
        assert self.fn("150000.50") == 15000050

    def test_montant_petit_avec_centimes(self):
        """Documentation retirée de la version publique."""
        assert self.fn("1200.75") == 120075

    def test_valeur_non_numerique_retourne_none(self):
        """Documentation retirée de la version publique."""
        assert self.fn("abc") is None
        assert self.fn("N/A") is None
        assert self.fn("150 000") is None

    def test_champ_vide_versus_zero_semantique(self):
        """Documentation retirée de la version publique."""
        assert self.fn("") is None
        assert self.fn("0") == 0
        assert self.fn("") != self.fn("0")

class TestNullEnBaseChampsMontantBien:
    """Documentation retirée de la version publique."""

    def test_valeur_achat_vide_stocke_null(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?,?)",
            ("soc_cents_test", "SCI Cents Test")
        )
        conn.execute(
            """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, type_lot, surface_m2,
                valeur_achat, taxe_fonciere, assurance_annuelle,
                interet_emprunt, gli_prime_annuelle)
               VALUES (?,?,?,?,?, NULL, NULL, NULL, NULL, NULL)""",
            ("bien-null-cents", "soc_cents_test", "1 rue Test", "Appartement", 30.0)
        )
        conn.commit()
        row = conn.execute(
            "SELECT valeur_achat, taxe_fonciere, assurance_annuelle, "
            "interet_emprunt, gli_prime_annuelle "
            "FROM biens WHERE id_bien='bien-null-cents'"
        ).fetchone()
        conn.close()

        assert row is not None
        assert row[0] is None, f"valeur_achat attendu NULL, obtenu {row[0]}"
        assert row[1] is None, f"taxe_fonciere attendu NULL, obtenu {row[1]}"
        assert row[2] is None, f"assurance_annuelle attendu NULL, obtenu {row[2]}"
        assert row[3] is None, f"interet_emprunt attendu NULL, obtenu {row[3]}"
        assert row[4] is None, f"gli_prime_annuelle attendu NULL, obtenu {row[4]}"

    def test_valeur_achat_renseignee_stocke_centimes(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?,?)",
            ("soc_cents_test2", "SCI Cents Test 2")
        )
        conn.execute(
            """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, type_lot, surface_m2, valeur_achat)
               VALUES (?,?,?,?,?,?)""",
            ("bien-cents-ok", "soc_cents_test2", "2 rue Test", "Appartement", 30.0, 15000050)
        )
        conn.commit()
        row = conn.execute(
            "SELECT valeur_achat FROM biens WHERE id_bien='bien-cents-ok'"
        ).fetchone()
        conn.close()

        assert row[0] == 15000050, f"valeur_achat attendu 15000050, obtenu {row[0]}"

class TestVersementGestionnaireFormCreation:
    """Documentation retirée de la version publique."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.app = _build_flux_test_app()

    def _render_creation(self):
        """Documentation retirée de la version publique."""
        with self.app.test_request_context("/gestion-deleguee/versement/nouveau"):
            from flask import render_template
            html = render_template(
                "versement_gestionnaire_form.html",
                mode="creation",
                biens=[],
                locataires=[],
                form={},
            )
        return html

    def test_champ_loyer_brut_vide_en_creation(self):
        """Documentation retirée de la version publique."""
        html = self._render_creation()

        match = re.search(
            r'name="loyer_brut_encaisse"[^>]*value="([^"]*)"', html
        )
        assert match is not None, "Champ loyer_brut_encaisse non trouvé dans le template"
        assert match.group(1) == "", (
            f"Valeur attendue vide, obtenu '{match.group(1)}'"
        )

    def test_champ_honoraires_vide_en_creation(self):
        """Documentation retirée de la version publique."""
        html = self._render_creation()
        match = re.search(
            r'name="honoraires_gestionnaire"[^>]*value="([^"]*)"', html
        )
        assert match is not None, "Champ honoraires_gestionnaire non trouvé"
        assert match.group(1) == "", (
            f"Valeur attendue vide, obtenu '{match.group(1)}'"
        )

    def test_champ_autres_retenues_vide_en_creation(self):
        """Documentation retirée de la version publique."""
        html = self._render_creation()
        match = re.search(
            r'name="autres_retenues"[^>]*value="([^"]*)"', html
        )
        assert match is not None, "Champ autres_retenues non trouvé"
        assert match.group(1) == "", (
            f"Valeur attendue vide, obtenu '{match.group(1)}'"
        )

    def test_champ_montant_net_vide_en_creation(self):
        """Documentation retirée de la version publique."""
        html = self._render_creation()
        match = re.search(
            r'name="montant_net_recu"[^>]*value="([^"]*)"', html
        )
        assert match is not None, "Champ montant_net_recu non trouvé"
        assert match.group(1) == "", (
            f"Valeur attendue vide, obtenu '{match.group(1)}'"
        )

    def test_champs_montant_affiches_en_modification(self):
        """Documentation retirée de la version publique."""
        form_modif = {
            "loyer_brut_encaisse": 70000,
            "honoraires_gestionnaire": 5600,
            "autres_retenues": 0,
            "montant_net_recu": 64400,
        }
        with self.app.test_request_context("/gestion-deleguee/versement/V-001/modifier"):
            from flask import render_template
            html = render_template(
                "versement_gestionnaire_form.html",
                mode="modification",
                biens=[],
                locataires=[],
                form=form_modif,
                id_versement="V-001",
            )

        assert "700" in html, "La valeur 700 (euros) doit apparaître en modification"

class TestBiensFormStep:
    """Documentation retirée de la version publique."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.app = _build_biens_test_app()

    def _render_biens_form(self, bien=None, action="Ajouter"):
        """Documentation retirée de la version publique."""
        with self.app.test_request_context("/biens/ajouter"):
            from flask import render_template

            from db.choix_formulaire import construire_choix, LISTES_BIENS
            html = render_template(
                "biens_form.html",
                bien=bien,
                societes=_societe_stub(),
                action=action,
                choix=construire_choix(LISTES_BIENS, bien, None),
            )
        return html

    def test_valeur_achat_step_001(self):
        """Documentation retirée de la version publique."""
        html = self._render_biens_form()
        match = re.search(
            r'name="valeur_achat"[^>]*step="([^"]*)"', html
        )
        assert match is not None, "Champ valeur_achat non trouvé dans le template"
        assert match.group(1) == "0.01", (
            f"step attendu '0.01', obtenu '{match.group(1)}'"
        )

    def test_taxe_fonciere_step_001(self):
        """Documentation retirée de la version publique."""
        html = self._render_biens_form()
        match = re.search(
            r'name="taxe_fonciere"[^>]*step="([^"]*)"', html
        )
        assert match is not None, "Champ taxe_fonciere non trouvé"
        assert match.group(1) == "0.01"

    def test_assurance_annuelle_step_001(self):
        """Documentation retirée de la version publique."""
        html = self._render_biens_form()
        match = re.search(
            r'name="assurance_annuelle"[^>]*step="([^"]*)"', html
        )
        assert match is not None, "Champ assurance_annuelle non trouvé"
        assert match.group(1) == "0.01"

    def test_interet_emprunt_step_001(self):
        """Documentation retirée de la version publique."""
        html = self._render_biens_form()
        match = re.search(
            r'name="interet_emprunt"[^>]*step="([^"]*)"', html
        )
        assert match is not None, "Champ interet_emprunt non trouvé"
        assert match.group(1) == "0.01"

    def test_gli_prime_annuelle_step_001(self):
        """Documentation retirée de la version publique."""
        html = self._render_biens_form()
        match = re.search(
            r'name="gli_prime_annuelle"[^>]*step="([^"]*)"', html
        )
        assert match is not None, "Champ gli_prime_annuelle non trouvé"
        assert match.group(1) == "0.01"

    def test_champs_montant_vides_en_creation(self):
        """Documentation retirée de la version publique."""
        html = self._render_biens_form(bien=None, action="Ajouter")
        for champ in ["valeur_achat", "taxe_fonciere", "assurance_annuelle",
                      "interet_emprunt", "gli_prime_annuelle"]:
            match = re.search(
                rf'name="{champ}"[^>]*value="([^"]*)"', html
            )
            assert match is not None, f"Champ {champ} non trouvé dans le template"
            assert match.group(1) == "", (
                f"{champ} : valeur vide attendue en création, "
                f"obtenu '{match.group(1)}'"
            )

    def test_champs_montant_affiches_en_modification(self):
        """Documentation retirée de la version publique."""
        bien = _bien_stub_complet()
        html = self._render_biens_form(bien=bien, action="Modifier")

        assert "150000.00" in html, (
            "valeur_achat 150000.00 € doit apparaître en modification"
        )

        assert "1200.00" in html, (
            "taxe_fonciere 1200.00 € doit apparaître en modification"
        )

    def test_champs_montant_vides_si_none_en_modification(self):
        """Documentation retirée de la version publique."""
        bien = _bien_stub_vide_montants()
        html = self._render_biens_form(bien=bien, action="Modifier")
        for champ in ["valeur_achat", "taxe_fonciere", "assurance_annuelle",
                      "interet_emprunt", "gli_prime_annuelle"]:
            match = re.search(
                rf'name="{champ}"[^>]*value="([^"]*)"', html
            )
            assert match is not None, f"Champ {champ} non trouvé dans le template"
            assert match.group(1) == "", (
                f"{champ} : valeur vide attendue quand NULL en base, "
                f"obtenu '{match.group(1)}'"
            )
