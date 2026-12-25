"""Documentation retirée de la version publique."""
import os
import sqlite3
from html import escape

import pytest
from flask import Flask
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader
from werkzeug.datastructures import MultiDict

from helpers import cents_to_euros
from routes import documents as mod_documents
from services.ia import gemma_import_client

def _build_documents_test_app():
    """Documentation retirée de la version publique."""
    template_dir = os.path.join(os.path.dirname(__file__), "..", "templates")
    app = Flask(__name__)
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    app.jinja_loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% with messages = get_flashed_messages(with_categories=true) %}"
                "{% if messages %}"
                "{% for category, message in messages %}"
                "<div class='flash {{ category }}'>{{ message }}</div>"
                "{% endfor %}"
                "{% endif %}"
                "{% endwith %}"
                "{% block content %}{% endblock %}"
                "{% block scripts %}{% endblock %}"
            )
        }),
        FileSystemLoader(template_dir),
    ])
    app.jinja_env.filters["cents_to_euros"] = cents_to_euros
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr
    app.jinja_env.globals["csrf_token"] = lambda: "TEST-CSRF"

    simple_endpoints = {
        "documents_liste":       "/documents",
        "documents_telecharger": "/documents/<id_document>/telecharger",
    }
    for endpoint, rule in simple_endpoints.items():
        app.add_url_rule(rule, endpoint,
                         lambda id_document=None, endpoint=endpoint: escape(endpoint))
    app.register_blueprint(mod_documents.bp)
    return app

def _seed_fixtures(db_path, id_bien='bien_p4', id_doc='doc_p4',
                   chemin_fichier_relatif='uploads/_test_p4.pdf'):
    """Documentation retirée de la version publique."""
    from database import BASE_DIR

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_p4', 'SCI Palier 4')
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base, type_lot)
                   VALUES (?, ?, ?, ?, ?, ?)""",
            (id_bien, 'soc_p4', '1 rue Palier 4', 45.0, 60000, 'Appartement')
        )

        uploads_dir = os.path.join(BASE_DIR, 'uploads')
        os.makedirs(uploads_dir, exist_ok=True)
        chemin_absolu = os.path.join(uploads_dir, '_test_p4.pdf')
        with open(chemin_absolu, 'wb') as fp:
            fp.write(b'%PDF-1.4\n%% test fixture palier 4\n')
        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                                       type_document, nom_fichier,
                                       chemin_fichier, chemin_fichier_absolu)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (id_doc, 'bien', id_bien, 'DPE', '_test_p4.pdf',
             chemin_fichier_relatif, chemin_absolu)
        )
        conn.commit()
        return chemin_absolu
    finally:
        conn.close()

class TestRouteAnalyserGemma:
    """Documentation retirée de la version publique."""

    def test_retour_ok_contient_extraction_normalisee(self, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)

        def _fake_analyser(chemin, timeout=120):
            return {
                'statut': 'ok',
                'erreur': None,
                'donnees': {
                    'type_document':    'quittance_loyer',
                    'date_document':    '2026-03-15',
                    'montant_euros':    1234.56,
                    'numero_piece':     'Q-2026-03',
                    'bailleur_nom':     'SCI Palier 4',
                    'adresse_bien':     '1 rue Palier 4',
                },
                'duree_ms': 2450,
                'runtime_utilise': 'ollama',
                'modele_utilise':  'gemma4:e4b',
            }
        monkeypatch.setattr(gemma_import_client, 'analyser_document', _fake_analyser)

        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.post('/documents/doc_p4/analyser_gemma')
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['statut'] == 'ok'
        assert 'extraction' in data
        extraction = data['extraction']

        assert extraction['type'] == 'Quittances de loyer'
        assert extraction['date'] == '2026-03-15'

        assert extraction['montant_cents'] == 123456
        assert extraction['numero_piece'] == 'Q-2026-03'
        assert extraction['entite_acquereur'] == 'SCI Palier 4'
        assert extraction['adresse_bien'] == '1 rue Palier 4'
        assert data['duree_s'] == 2.45
        assert data['moteur'] == 'ollama:gemma4:e4b'

    def test_retour_erreur_gemma_indisponible(self, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)

        def _fake_analyser(chemin, timeout=120):
            return {
                'statut': 'erreur',
                'erreur': "Ollama n'est pas joignable sur 127.0.0.1:11434.",
                'donnees': {},
                'duree_ms': 120,
                'runtime_utilise': None,
                'modele_utilise':  None,
            }
        monkeypatch.setattr(gemma_import_client, 'analyser_document', _fake_analyser)

        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.post('/documents/doc_p4/analyser_gemma')

        assert resp.status_code == 200
        data = resp.get_json()
        assert data['statut'] == 'erreur'
        assert data['message'] == 'IA non disponible'

    def test_retour_erreur_exception_levee_ne_crash_pas(self, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)

        def _fake_crash(chemin, timeout=120):
            raise RuntimeError("boum interne IA")
        monkeypatch.setattr(gemma_import_client, 'analyser_document', _fake_crash)

        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.post('/documents/doc_p4/analyser_gemma')
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['statut'] == 'erreur'
        assert data['message'] == 'IA non disponible'

    def test_document_inexistant_retourne_404(self, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)

        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.post('/documents/doc_inconnu_xxx/analyser_gemma')
        assert resp.status_code == 404

def _payload_post_minimal(**overrides):
    """Documentation retirée de la version publique."""
    payload = {
        'type_entite':     'bien',
        'id_entite':       'bien_p4',
        'type_document':   'DPE',
        'nom_fichier':     '_test_p4.pdf',
        'date_emission':   '2026-01-15',
        'date_expiration': '2026-12-31',
        'statut':          'Valide',
        'notes':           '',
        'montant_euros':   '100,00',
        'numero_piece':    '',
    }
    payload.update(overrides)
    return payload

class TestValidationServeurModifier:
    """Documentation retirée de la version publique."""

    def test_biens_lies_sans_societe_selection_retourne_400(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        md = MultiDict(_payload_post_minimal())

        md.add('biens_lies', 'bien_fantome_zzz')
        resp = client.post('/documents/doc_p4/modifier', data=md)
        assert resp.status_code == 400
        body = resp.get_data(as_text=True)

        assert 'Cochez au moins une société' in body

    def test_biens_lies_avec_societe_deductible_bdd_autorise(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        md = MultiDict(_payload_post_minimal())

        md.add('biens_lies', 'bien_p4')
        resp = client.post('/documents/doc_p4/modifier', data=md)
        assert resp.status_code in (302, 303), (
            f"attendu redirect, recu {resp.status_code}"
        )

    def test_date_expiration_avant_date_emission_retourne_400(self, db_test):
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        payload = _payload_post_minimal(
            date_emission='2026-06-01',
            date_expiration='2026-01-15',
        )
        resp = client.post('/documents/doc_p4/modifier', data=payload)
        assert resp.status_code == 400
        body = resp.get_data(as_text=True)

        assert (
            "Date d'expiration avant date d'émission" in body
            or "Date d&#39;expiration avant date d&#39;émission" in body
        )

    def test_montant_negatif_retourne_400(self, db_test):
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        payload = _payload_post_minimal(montant_euros='-50,00')
        resp = client.post('/documents/doc_p4/modifier', data=payload)
        assert resp.status_code == 400
        body = resp.get_data(as_text=True)
        assert 'Montant négatif invalide' in body

    def test_cas_valide_redirige_et_persiste(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        payload = _payload_post_minimal(montant_euros='250,75')
        resp = client.post('/documents/doc_p4/modifier', data=payload)

        assert resp.status_code in (302, 303), (
            f"attendu 302/303, recu {resp.status_code} / body={resp.get_data(as_text=True)[:300]}"
        )

        conn = sqlite3.connect(db_test)
        try:
            row = conn.execute(
                "SELECT montant_cents FROM documents WHERE id_document=?",
                ('doc_p4',)
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        assert row[0] == 25075
