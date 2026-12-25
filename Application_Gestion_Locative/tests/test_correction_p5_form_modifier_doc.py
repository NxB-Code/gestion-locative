"""Documentation retirée de la version publique."""
import os
import sqlite3
from html import escape

import pytest
from flask import Flask
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

from helpers import cents_to_euros
from routes import documents as mod_documents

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
                "{% for category, message in messages %}<div class='flash {{ category }}'>{{ message }}</div>{% endfor %}"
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
        "documents_liste": "/documents",
        "documents_telecharger": "/documents/<id_document>/telecharger",
    }
    for endpoint, rule in simple_endpoints.items():
        app.add_url_rule(rule, endpoint,
                         lambda id_document=None, endpoint=endpoint: escape(endpoint))

    app.register_blueprint(mod_documents.bp)
    return app

def _seed_fixtures(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_corr', 'SCI Correction P5')
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
            ('bien_alpha', 'soc_corr', '10 rue Alpha', 40.0, 50000)
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
            ('bien_beta', 'soc_corr', '20 rue Beta', 60.0, 80000)
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                       identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_alpha', 'bien_alpha', 'Dupont Jean', 'Actif')
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                       identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_beta', 'bien_beta', 'Durand Marie', 'Actif')
        )

        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                                       type_document, nom_fichier,
                                       chemin_fichier_absolu)
                   VALUES (?, ?, ?, ?, ?, ?)""",
            ('doc_mod_1', 'bien', 'bien_alpha', 'DPE', 'dpe.pdf', None)
        )
        conn.commit()
    finally:
        conn.close()

class TestRenduFormulaireModifier:
    def test_placeholder_apercu_sans_chemin_absolu(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.get('/documents/doc_mod_1/modifier')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'Fichier non disponible pour aperçu' in html

        assert '<iframe' not in html or 'apercu' not in html.split('<iframe')[-1].split('</iframe>')[0].lower()

    def test_iframe_apercu_avec_chemin_absolu(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)

        conn = sqlite3.connect(db_test)
        conn.execute(
            "UPDATE documents SET chemin_fichier_absolu=? WHERE id_document=?",
            ('/tmp/fake/document.pdf', 'doc_mod_1')
        )
        conn.commit()
        conn.close()
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.get('/documents/doc_mod_1/modifier')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert '<iframe' in html

        assert '/documents/doc_mod_1/apercu' in html

        assert 'Fichier non disponible pour aperçu' not in html

    def test_checkboxes_biens_et_locataires_presentes(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.get('/documents/doc_mod_1/modifier')
        html = resp.get_data(as_text=True)

        assert 'name="biens_lies" value="bien_alpha"' in html
        assert 'name="biens_lies" value="bien_beta"' in html

        assert 'name="locataires_lies" value="loc_alpha"' in html
        assert 'name="locataires_lies" value="loc_beta"' in html

        assert 'Biens associés' in html
        assert 'Locataires associés' in html

    def test_checkbox_prechochee_si_liaison_existante(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        from db.documents import lier_document_a_bien, lier_document_a_locataire
        lier_document_a_bien('doc_mod_1', 'bien_alpha')
        lier_document_a_locataire('doc_mod_1', 'loc_alpha')
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.get('/documents/doc_mod_1/modifier')
        html = resp.get_data(as_text=True)

        def _extraire_balise_input(html_src, nom_champ, valeur):
            """Documentation retirée de la version publique."""

            import re
            pattern = re.compile(
                r'<input[^>]*name="' + re.escape(nom_champ) +
                r'"[^>]*value="' + re.escape(valeur) + r'"[^>]*>',
                re.DOTALL,
            )
            match = pattern.search(html_src)
            if not match:

                pattern_inv = re.compile(
                    r'<input[^>]*value="' + re.escape(valeur) +
                    r'"[^>]*name="' + re.escape(nom_champ) + r'"[^>]*>',
                    re.DOTALL,
                )
                match = pattern_inv.search(html_src)
            return match.group(0) if match else ''

        balise_alpha = _extraire_balise_input(html, 'biens_lies', 'bien_alpha')
        assert balise_alpha, "checkbox bien_alpha absente"
        assert 'checked' in balise_alpha, f"bien_alpha non precoche: {balise_alpha!r}"

        balise_beta = _extraire_balise_input(html, 'biens_lies', 'bien_beta')
        assert balise_beta
        assert 'checked' not in balise_beta, f"bien_beta ne doit pas etre coche: {balise_beta!r}"

    def test_formulaire_ajouter_ne_rend_pas_apercu(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.get('/documents/ajouter')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)

        assert '<iframe' not in html
        assert 'Rattachements multiples' in html

class TestPersistanceLiaisonsNN:
    def test_cochage_ajoute_liaison_bien(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.post('/documents/doc_mod_1/modifier', data={
            'type_entite': 'bien', 'id_entite': 'bien_alpha',
            'type_document': 'DPE', 'statut': 'Valide',
            'biens_lies': ['bien_alpha', 'bien_beta'],
        })
        assert resp.status_code in (200, 302)
        conn = sqlite3.connect(db_test)
        try:
            rows = conn.execute(
                "SELECT id_bien FROM document_biens WHERE id_document=?",
                ('doc_mod_1',)
            ).fetchall()
        finally:
            conn.close()
        ids = {r[0] for r in rows}
        assert ids == {'bien_alpha', 'bien_beta'}

    def test_decochage_supprime_liaison_bien(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        from db.documents import lier_document_a_bien
        lier_document_a_bien('doc_mod_1', 'bien_alpha')
        lier_document_a_bien('doc_mod_1', 'bien_beta')
        app = _build_documents_test_app()
        client = app.test_client()

        resp = client.post('/documents/doc_mod_1/modifier', data={
            'type_entite': 'bien', 'id_entite': 'bien_alpha',
            'type_document': 'DPE', 'statut': 'Valide',
            'biens_lies': ['bien_alpha'],
        })
        assert resp.status_code in (200, 302)
        conn = sqlite3.connect(db_test)
        try:
            rows = conn.execute(
                "SELECT id_bien FROM document_biens WHERE id_document=?",
                ('doc_mod_1',)
            ).fetchall()
        finally:
            conn.close()
        ids = {r[0] for r in rows}
        assert ids == {'bien_alpha'}

    def test_synchronisation_locataires_ajout_et_retrait(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        from db.documents import lier_document_a_locataire
        lier_document_a_locataire('doc_mod_1', 'loc_alpha')
        app = _build_documents_test_app()
        client = app.test_client()

        resp = client.post('/documents/doc_mod_1/modifier', data={
            'type_entite': 'bien', 'id_entite': 'bien_alpha',
            'type_document': 'DPE', 'statut': 'Valide',
            'locataires_lies': ['loc_beta'],
        })
        assert resp.status_code in (200, 302)
        conn = sqlite3.connect(db_test)
        try:
            rows = conn.execute(
                "SELECT id_locataire FROM document_locataires WHERE id_document=?",
                ('doc_mod_1',)
            ).fetchall()
        finally:
            conn.close()
        ids = {r[0] for r in rows}
        assert ids == {'loc_beta'}

    def test_post_sans_checkbox_supprime_toutes_liaisons(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        from db.documents import lier_document_a_bien, lier_document_a_locataire
        lier_document_a_bien('doc_mod_1', 'bien_alpha')
        lier_document_a_locataire('doc_mod_1', 'loc_alpha')
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.post('/documents/doc_mod_1/modifier', data={
            'type_entite': 'bien', 'id_entite': 'bien_alpha',
            'type_document': 'DPE', 'statut': 'Valide',

        })
        assert resp.status_code in (200, 302)
        conn = sqlite3.connect(db_test)
        try:
            nb_b = conn.execute(
                "SELECT COUNT(*) FROM document_biens WHERE id_document=?",
                ('doc_mod_1',)
            ).fetchone()[0]
            nb_l = conn.execute(
                "SELECT COUNT(*) FROM document_locataires WHERE id_document=?",
                ('doc_mod_1',)
            ).fetchone()[0]
        finally:
            conn.close()
        assert nb_b == 0
        assert nb_l == 0

    def test_post_preserve_champs_legacy(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.post('/documents/doc_mod_1/modifier', data={

            'biens_lies': 'bien_beta',
            'societes_selection': 'soc_1',
            'type_document': 'DPE', 'statut': 'Valide',
            'notes': 'Maj par test',
        })
        assert resp.status_code in (200, 302)
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT type_entite, id_entite, notes FROM documents WHERE id_document=?",
                ('doc_mod_1',)
            ).fetchone()
        finally:
            conn.close()
        assert row['type_entite'] == 'bien'
        assert row['id_entite'] == 'bien_beta'
        assert row['notes'] == 'Maj par test'
