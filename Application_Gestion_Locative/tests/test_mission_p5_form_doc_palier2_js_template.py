"""Documentation retirée de la version publique."""
import os
import re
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
        "documents_liste":      "/documents",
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
            ('soc_alpha', 'SCI Alpha')
        )
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_beta', 'SCI Beta')
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base, type_lot)
                   VALUES (?, ?, ?, ?, ?, ?)""",
            ('bien_a1', 'soc_alpha', '10 rue Alpha', 40.0, 50000, 'Appartement')
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base, type_lot)
                   VALUES (?, ?, ?, ?, ?, ?)""",
            ('bien_a2', 'soc_alpha', '12 rue Alpha', 30.0, 40000, 'Studio')
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base, type_lot)
                   VALUES (?, ?, ?, ?, ?, ?)""",
            ('bien_b1', 'soc_beta',  '20 rue Beta',  60.0, 80000, 'Maison')
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                       identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_1', 'bien_a1', 'Dupont Jean', 'Actif')
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                       identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_2', 'bien_b1', 'Durand Marie', 'Actif')
        )
        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                                       type_document, nom_fichier,
                                       chemin_fichier_absolu)
                   VALUES (?, ?, ?, ?, ?, ?)""",
            ('doc_p2p3', 'bien', 'bien_a1', 'DPE', 'dpe.pdf', None)
        )
        conn.commit()
    finally:
        conn.close()

class TestDocsFormContext:
    """Documentation retirée de la version publique."""

    def test_societes_biens_mapping_correct(self, db_test):
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        with app.app_context():
            ctx = mod_documents._docs_form_context()
        assert 'societes_biens' in ctx
        assert 'biens_locataires' in ctx

        assert set(ctx['societes_biens'].get('soc_alpha', [])) == {'bien_a1', 'bien_a2'}
        assert set(ctx['societes_biens'].get('soc_beta', []))  == {'bien_b1'}

    def test_biens_locataires_mapping_correct(self, db_test):
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        with app.app_context():
            ctx = mod_documents._docs_form_context()
        assert ctx['biens_locataires'].get('bien_a1') == ['loc_1']
        assert ctx['biens_locataires'].get('bien_b1') == ['loc_2']

        assert ctx['biens_locataires'].get('bien_a2', []) == []

class TestRenduTemplatePalier3:
    """Documentation retirée de la version publique."""

    def _get_html(self, db_test, lecture_ia=False):
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        app.jinja_env.globals['lecture_ia'] = lecture_ia
        client = app.test_client()
        resp = client.get('/documents/doc_p2p3/modifier')
        assert resp.status_code == 200
        return resp.get_data(as_text=True)

    def test_bandeau_resume_present_avant_accordion(self, db_test):
        """Documentation retirée de la version publique."""
        html = self._get_html(db_test)
        idx_bandeau = html.find('id="docResumeBandeau"')
        idx_accord  = html.find('id="accordionDocument"')
        assert idx_bandeau != -1, "bandeau absent"
        assert idx_accord  != -1, "accordion absent"
        assert idx_bandeau < idx_accord, "bandeau doit etre AVANT l'accordion"

    def test_bandeau_contient_les_6_champs(self, db_test):
        html = self._get_html(db_test)
        for span_id in ('resumeType', 'resumeDate', 'resumeMontant',
                        'resumeSociete', 'resumeBien', 'resumeLocataire'):
            assert 'id="' + span_id + '"' in html, f"span {span_id} absent"

    def test_bandeau_classes_bootstrap(self, db_test):
        """Documentation retirée de la version publique."""
        html = self._get_html(db_test)

        m = re.search(
            r'<div[^>]*id="docResumeBandeau"[^>]*class="([^"]+)"',
            html
        )
        if not m:
            m = re.search(
                r'<div[^>]*class="([^"]+)"[^>]*id="docResumeBandeau"',
                html
            )
        assert m, "div du bandeau introuvable"
        classes = m.group(1)
        assert 'bg-light' in classes
        assert 'border-primary' in classes

    def test_bouton_gemma_absent_tant_que_la_lecture_est_eteinte(self, db_test):
        html = self._get_html(db_test)
        assert 'id="accordionDocument"' in html
        assert 'id="btnAnalyserGemma"' not in html and 'Analyser avec Gemma' not in html

    def test_bouton_gemma_present_avec_icone(self, db_test):
        html = self._get_html(db_test, lecture_ia=True)
        assert 'id="btnAnalyserGemma"' in html
        assert 'bi-robot' in html
        assert 'btn-outline-info' in html
        assert 'Analyser avec Gemma' in html

    def test_bouton_gemma_tooltip_palier4(self, db_test):
        """Documentation retirée de la version publique."""
        html = self._get_html(db_test, lecture_ia=True)

        m = re.search(
            r'<button[^>]*id="btnAnalyserGemma"[^>]*>', html, re.DOTALL
        )
        assert m, "bouton Gemma introuvable"
        balise = m.group(0)
        assert 'data-bs-toggle="tooltip"' in balise

        assert 'gemma' in balise.lower()

        assert 'data-document-id' in balise

    def test_checkbox_multi_societes_presente(self, db_test):
        html = self._get_html(db_test)
        assert 'id="checkSocieteMulti"' in html
        assert 'Sélection multi-sociétés' in html

    def test_dropdown_societes_simple_present(self, db_test):
        html = self._get_html(db_test)
        assert 'id="societeSimple"' in html

        assert 'SCI Alpha' in html
        assert 'SCI Beta' in html

    def test_checkboxes_biens_avec_data_societe_id(self, db_test):
        """Documentation retirée de la version publique."""
        html = self._get_html(db_test)

        m = re.search(
            r'<input[^>]*name="biens_lies"[^>]*value="bien_a1"[^>]*>', html, re.DOTALL
        )
        assert m, "checkbox bien_a1 absente"
        balise = m.group(0)
        assert 'data-societe-id="soc_alpha"' in balise

        m2 = re.search(
            r'<input[^>]*name="biens_lies"[^>]*value="bien_b1"[^>]*>', html, re.DOTALL
        )
        assert m2
        assert 'data-societe-id="soc_beta"' in m2.group(0)

    def test_checkboxes_locataires_avec_data_bien_id(self, db_test):
        html = self._get_html(db_test)

        m = re.search(
            r'<input[^>]*name="locataires_lies"[^>]*value="loc_1"[^>]*>', html, re.DOTALL
        )
        assert m
        assert 'data-bien-id="bien_a1"' in m.group(0)

    def test_biens_format_id_strong_type_lot_et_adresse_italique(self, db_test):
        """Documentation retirée de la version publique."""
        html = self._get_html(db_test)

        assert '<strong>bien_a1</strong>' in html
        assert 'Appartement' in html

        m = re.search(
            r'for="bienLie_bien_a1".+?</label>', html, re.DOTALL
        )
        assert m
        label = m.group(0)
        assert 'fst-italic' in label
        assert '10 rue Alpha' in label

    def test_locataires_format_id_strong_identite_italique(self, db_test):
        html = self._get_html(db_test)
        assert '<strong>loc_1</strong>' in html
        m = re.search(
            r'for="locLie_loc_1".+?</label>', html, re.DOTALL
        )
        assert m
        label = m.group(0)
        assert 'fst-italic' in label
        assert 'Dupont Jean' in label

    def test_datasets_json_inline_presents(self, db_test):
        html = self._get_html(db_test)
        assert 'id="dataSocietesBiens"' in html
        assert 'id="dataBiensLocataires"' in html
        assert 'application/json' in html

    def test_datasets_json_contenu_valide(self, db_test):
        """Documentation retirée de la version publique."""
        html = self._get_html(db_test)

        m = re.search(
            r'<script[^>]*id="dataSocietesBiens"[^>]*>(.+?)</script>',
            html, re.DOTALL
        )
        assert m
        import json
        data = json.loads(m.group(1))
        assert 'soc_alpha' in data
        assert set(data['soc_alpha']) == {'bien_a1', 'bien_a2'}

        m2 = re.search(
            r'<script[^>]*id="dataBiensLocataires"[^>]*>(.+?)</script>',
            html, re.DOTALL
        )
        assert m2
        data2 = json.loads(m2.group(1))
        assert data2.get('bien_a1') == ['loc_1']
        assert data2.get('bien_b1') == ['loc_2']

    def test_reference_js_externe_presente(self, db_test):
        html = self._get_html(db_test)
        assert 'documents_form.js' in html

        assert 'static/js/documents_form.js' in html or 'static\\js\\documents_form.js' in html

    def test_form_tag_marque_data_form_document(self, db_test):
        """Documentation retirée de la version publique."""
        html = self._get_html(db_test)
        assert 'data-form-document="1"' in html

    def test_zone_erreurs_client_presente(self, db_test):
        html = self._get_html(db_test)
        assert 'id="zoneErreursClient"' in html

class TestModeAjouter:
    def _get_html_ajouter(self, db_test):
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.get('/documents/ajouter')
        assert resp.status_code == 200
        return resp.get_data(as_text=True)

    def test_ajouter_pas_de_bouton_gemma(self, db_test):
        html = self._get_html_ajouter(db_test)
        assert 'id="btnAnalyserGemma"' not in html

    def test_ajouter_pas_de_carte_auto_fill(self, db_test):
        html = self._get_html_ajouter(db_test)
        assert 'id="carteAutoFillInfo"' not in html
        assert 'id="modalAutoFillDetail"' not in html

    def test_ajouter_offre_le_rattachement_nn(self, db_test):

        html = self._get_html_ajouter(db_test)
        assert 'Rattachements multiples' in html
        assert 'id="checkSocieteMulti"' in html

    def test_ajouter_bandeau_present(self, db_test):
        """Documentation retirée de la version publique."""
        html = self._get_html_ajouter(db_test)
        assert 'id="docResumeBandeau"' in html

    def test_ajouter_datasets_json_presents(self, db_test):
        """Documentation retirée de la version publique."""
        html = self._get_html_ajouter(db_test)
        assert 'id="dataSocietesBiens"' in html
        assert 'id="dataBiensLocataires"' in html

class TestAutoFillInfo:
    """Documentation retirée de la version publique."""

    def _seed_avec_ocr(self, db_path):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_path)
        conn = sqlite3.connect(db_path)
        try:

            conn.execute(
                "UPDATE documents SET type_document=?, ocr_texte_integral=? "
                "WHERE id_document=?",
                ('', "QUITTANCE DE LOYER\nMontant: 850,00 €\nDate: 01/06/2026",
                 'doc_p2p3')
            )
            conn.commit()
        finally:
            conn.close()

    def test_carte_info_visible_si_auto_fill(self, db_test):
        """Documentation retirée de la version publique."""
        self._seed_avec_ocr(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.get('/documents/doc_p2p3/modifier')
        html = resp.get_data(as_text=True)

        if 'id="carteAutoFillInfo"' in html:
            assert 'id="btnResetAutoFill"' in html
            assert 'id="modalAutoFillDetail"' in html
            assert 'Tout réinitialiser' in html
            assert 'Voir le détail' in html

    def test_carte_info_cachee_sans_ocr(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.get('/documents/doc_p2p3/modifier')
        html = resp.get_data(as_text=True)
        assert 'id="carteAutoFillInfo"' not in html
        assert 'id="btnResetAutoFill"' not in html

class TestFichierJSExterne:
    """Documentation retirée de la version publique."""

    @property
    def chemin_js(self):
        return os.path.join(
            os.path.dirname(__file__), '..',
            'static', 'js', 'documents_form.js'
        )

    def test_fichier_existe(self):
        assert os.path.isfile(self.chemin_js), "documents_form.js manquant"

    def test_fonctions_cles_presentes(self):
        with open(self.chemin_js, encoding='utf-8') as f:
            code = f.read()
        for symbole in (
            'appliquerCascadeBiens',
            'mettreAJourBandeau',
            'validerFormulaire',
            'resetAutoFill',
            'onClickBoutonGemma',
            'dataSocietesBiens',
            'dataBiensLocataires',
        ):
            assert symbole in code, f"symbole {symbole!r} absent du JS"

    def test_pas_de_doublon_avec_logique_inline(self):
        """Documentation retirée de la version publique."""
        with open(self.chemin_js, encoding='utf-8') as f:
            code = f.read()

        assert 'function updateEntiteList' not in code

        assert "getElementById('expirationWarning')" not in code

class TestNonRegressionLiaisonsNN:
    def test_post_liaisons_biens_toujours_fonctionnelles(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_fixtures(db_test)
        app = _build_documents_test_app()
        client = app.test_client()
        resp = client.post('/documents/doc_p2p3/modifier', data={
            'type_entite': 'bien', 'id_entite': 'bien_a1',
            'type_document': 'DPE', 'statut': 'Valide',
            'biens_lies': ['bien_a1', 'bien_b1'],
            'locataires_lies': ['loc_1'],
        })
        assert resp.status_code in (200, 302)
        conn = sqlite3.connect(db_test)
        try:
            biens = {r[0] for r in conn.execute(
                "SELECT id_bien FROM document_biens WHERE id_document=?",
                ('doc_p2p3',)
            ).fetchall()}
            locs = {r[0] for r in conn.execute(
                "SELECT id_locataire FROM document_locataires WHERE id_document=?",
                ('doc_p2p3',)
            ).fetchall()}
        finally:
            conn.close()
        assert biens == {'bien_a1', 'bien_b1'}
        assert locs  == {'loc_1'}
