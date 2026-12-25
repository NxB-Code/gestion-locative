"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sqlite3

import pytest

from db.recherche import (
    extraire_metadonnees_document,
    _extraire_type_document,
    _extraire_montant_cents,
    _montant_str_vers_cents,
    _extraire_numero_piece,
)

class TestExtractionTypeDocument:
    """Documentation retirée de la version publique."""

    def test_quittance_loyer(self):
        assert _extraire_type_document('QUITTANCE DE LOYER — Dupont Jean')[0] == 'quittance_loyer'

    def test_quittance_minuscules(self):
        assert _extraire_type_document('Quittance mensuelle du locataire')[0] == 'quittance_loyer'

    def test_bail_nu_sans_meuble(self):

        assert _extraire_type_document('Contrat de location vide')[0] == 'bail_nu'

    def test_bail_meuble(self):
        assert _extraire_type_document('BAIL DE LOCATION MEUBLE — Studio 25m2')[0] == 'bail_meuble'

    def test_bail_meuble_ordre_inverse(self):
        assert _extraire_type_document('Location meublée — Bail signé le 01/01/2026')[0] == 'bail_meuble'

    def test_taxe_fonciere(self):
        assert _extraire_type_document('AVIS DE TAXE FONCIERE 2025')[0] == 'taxe_fonciere'

    def test_taxe_fonciere_minuscule(self):
        assert _extraire_type_document('taxe fonciere acquittée en octobre')[0] == 'taxe_fonciere'

    def test_facture_travaux(self):
        assert _extraire_type_document('FACTURE N° 2025-001 — Plomberie Martin')[0] == 'facture_travaux'

    def test_devis_avant_facture(self):

        result = _extraire_type_document('DEVIS N° 12 pour travaux')[0]
        assert result == 'devis_travaux'

    def test_diagnostic_dpe(self):
        assert _extraire_type_document('DPE — Diagnostic de Performance Energetique')[0] == 'diagnostic_dpe'

    def test_kbis(self):
        assert _extraire_type_document('K-bis extrait de la société')[0] == 'kbis'

    def test_acte_notarie(self):
        assert _extraire_type_document('ACTE DE VENTE — Notaires associes')[0] == 'acte_notarie_acquisition'

    def test_pv_ag(self):
        assert _extraire_type_document('PROCES-VERBAL Assemblee Generale SCI 2025')[0] == 'pv_ag_sci'

    def test_etat_lieux_entree(self):
        assert _extraire_type_document("État des lieux d'entrée du logement")[0] == 'etat_des_lieux_entree'

    def test_etat_lieux_sortie_prioritaire(self):

        result = _extraire_type_document("État des lieux de sortie")[0]
        assert result == 'etat_des_lieux_sortie'

    def test_assurance_pno(self):
        assert _extraire_type_document('ATTESTATION ASSURANCE PNO 2025')[0] == 'assurance_pno'

    def test_regularisation_charges(self):
        assert _extraire_type_document('REGULARISATION DE CHARGES — Charges 2025')[0] == 'regularisation_charges'

    def test_liasse_fiscale_2072(self):
        assert _extraire_type_document('Liasse fiscale 2072 SCI IR')[0] == 'liasse_fiscale_2072'

    def test_liasse_fiscale_2065(self):
        assert _extraire_type_document('Liasse fiscale 2065 SCI IS')[0] == 'liasse_fiscale_2065'

    def test_texte_vide_retourne_none(self):
        assert _extraire_type_document('')[0] is None

    def test_texte_sans_correspondance_retourne_none(self):
        assert _extraire_type_document('Document divers sans mot-clé connu')[0] is None

    def test_nom_fichier_contribue(self):

        result, conf = _extraire_type_document('\nquittance_loyer_2025.pdf')
        assert result == 'quittance_loyer'
        assert conf > 0

class TestExtractionMontantCents:
    """Documentation retirée de la version publique."""

    def test_conversion_virgule_decimale(self):
        assert _montant_str_vers_cents('123,45') == 12345

    def test_conversion_point_decimale(self):
        assert _montant_str_vers_cents('123.45') == 12345

    def test_conversion_espace_milliers(self):
        assert _montant_str_vers_cents('1 234,56') == 123456

    def test_conversion_entier_sans_decimale(self):
        assert _montant_str_vers_cents('850') == 85000

    def test_conversion_zero(self):
        assert _montant_str_vers_cents('0') == 0

    def test_conversion_invalide_retourne_none(self):
        assert _montant_str_vers_cents('abc') is None

    def test_conversion_chaine_vide_retourne_none(self):
        assert _montant_str_vers_cents('') is None

    def test_montant_contextuel_total(self):
        cents, conf = _extraire_montant_cents('Total : 850,00 EUR')
        assert cents == 85000
        assert conf >= 0.7

    def test_montant_contextuel_ttc(self):
        cents, conf = _extraire_montant_cents('TTC : 1 234,56 €')
        assert cents == 123456

    def test_montant_contextuel_net_a_payer(self):
        cents, conf = _extraire_montant_cents('Net à payer : 700,00 euros')
        assert cents == 70000

    def test_montant_fallback_eur(self):
        cents, conf = _extraire_montant_cents('Facture du 01/01/2025 — 500,00 EUR')
        assert cents == 50000

    def test_montant_fallback_symbole_euro(self):
        cents, conf = _extraire_montant_cents('Montant facture 320.50 €')
        assert cents == 32050

    def test_rejet_montant_superieur_seuil(self):

        cents, conf = _extraire_montant_cents('Total : 2 000 000,00 EUR')
        assert cents is None

    def test_acte_notarie_seuil_plus_eleve(self):

        cents, conf = _extraire_montant_cents(
            'Total : 1 500 000,00 EUR', type_document='acte_notarie_acquisition'
        )
        assert cents == 150_000_000

    def test_texte_vide_retourne_none(self):
        cents, conf = _extraire_montant_cents('')
        assert cents is None
        assert conf == 0.0

class TestExtractionNumeroPiece:
    """Documentation retirée de la version publique."""

    def test_facture_no(self):
        num, conf = _extraire_numero_piece('Facture No 12345')
        assert num == '12345'
        assert conf > 0

    def test_facture_n_degre(self):

        num, conf = _extraire_numero_piece('Facture N° 2025-001')
        assert num == '2025-001'

    def test_ref_colon(self):

        num, conf = _extraire_numero_piece('Ref : ABC123')
        assert num == 'ABC123'

    def test_reference_colon_slash(self):

        num, conf = _extraire_numero_piece('Référence : 123/2024')
        assert num == '123/2024'

    def test_no_slash_annee(self):
        num, conf = _extraire_numero_piece('N° 123/2024 — Loyer juillet')
        assert num == '123/2024'

    def test_texte_sans_ref_retourne_none(self):

        num, conf = _extraire_numero_piece('Ce texte ne contient aucune reference visible.')
        assert num is None

    def test_texte_vide_retourne_none(self):
        num, conf = _extraire_numero_piece('')
        assert num is None

class TestExtraireMetadonneesDocument:
    """Documentation retirée de la version publique."""

    def test_retourne_dict_complet(self):
        """Documentation retirée de la version publique."""
        result = extraire_metadonnees_document('FACTURE N° 001 — 850,00 EUR')
        assert isinstance(result, dict)
        assert 'type_document' in result
        assert 'montant_cents' in result
        assert 'numero_piece' in result
        assert 'locataire_suggere_id' in result
        assert 'confiance' in result
        assert isinstance(result['confiance'], dict)

    def test_type_quittance(self):
        result = extraire_metadonnees_document('QUITTANCE DE LOYER — Martin Jean')
        assert result['type_document'] == 'quittance_loyer'

    def test_montant_facture(self):
        result = extraire_metadonnees_document('FACTURE N° FAC-001\nTotal : 1 200,00 EUR')
        assert result['montant_cents'] == 120000
        assert result['type_document'] == 'facture_travaux'

    def test_numero_piece_extrait(self):
        result = extraire_metadonnees_document('Facture N° FAC-2025-042 — Plomberie')
        assert result['numero_piece'] == 'FAC-2025-042'

    def test_nom_fichier_contribue_type(self):
        """Documentation retirée de la version publique."""
        result = extraire_metadonnees_document('', nom_fichier='quittance_juillet_2025.pdf')
        assert result['type_document'] == 'quittance_loyer'

    def test_ocr_vide_retourne_nones(self):
        result = extraire_metadonnees_document(None)
        assert result['type_document'] is None
        assert result['montant_cents'] is None
        assert result['numero_piece'] is None
        assert result['locataire_suggere_id'] is None

    def test_sans_id_bien_pas_de_locataire(self):
        result = extraire_metadonnees_document('Quittance Dupont Jean 850 EUR')
        assert result['locataire_suggere_id'] is None

    def test_confiance_zero_si_aucun_extrait(self):
        result = extraire_metadonnees_document('Texte quelconque sans info exploitable')
        assert result['confiance']['type_document'] == 0.0
        assert result['confiance']['montant_cents'] == 0.0
        assert result['confiance']['numero_piece'] == 0.0

class TestLocataireFuzzyMatching:
    """Documentation retirée de la version publique."""

    def _seed_bien_et_locataire(
        self,
        db_path: str,
        id_locataire: str = 'loc_fuzzy',
        identite: str = 'MARTIN Claire',
    ) -> tuple[str, str]:
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                ('soc_fuzz', 'SCI Fuzzy')
            )
            conn.execute(
                """INSERT OR IGNORE INTO biens
                   (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
                ('bien_fuzz', 'soc_fuzz', '5 allée du Fuzzy', 40.0, 55000)
            )
            conn.execute(
                """INSERT OR IGNORE INTO locataires
                   (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, statut_locataire,
                    loyer_hc_bail, charges_bail, depot_garantie,
                    loyer_hc_indexe, solde_report, charges_actuelles)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (id_locataire, identite, 'bien_fuzz',
                 '2024-01-01', 'Actif',
                 55000, 5000, 55000, 55000, 0, 5000)
            )
            conn.commit()
        finally:
            conn.close()
        return 'bien_fuzz', id_locataire

    def test_matching_identite_complete(self, db_test):
        """Documentation retirée de la version publique."""
        id_bien, id_loc = self._seed_bien_et_locataire(db_test)
        texte = "QUITTANCE DE LOYER\nLocataire : MARTIN Claire\nLoyer : 550,00 EUR"
        result = extraire_metadonnees_document(texte, id_bien=id_bien)
        assert result['locataire_suggere_id'] == id_loc
        assert result['confiance']['locataire_suggere_id'] >= 0.7

    def test_matching_accents_tolerants(self, db_test):
        """Documentation retirée de la version publique."""
        id_bien, id_loc = self._seed_bien_et_locataire(db_test)

        texte = "Quittance loyer — MARTIN Claire — 01/2026"
        result = extraire_metadonnees_document(texte, id_bien=id_bien)
        assert result['locataire_suggere_id'] == id_loc

    def test_matching_majuscules_insensible(self, db_test):
        """Documentation retirée de la version publique."""
        id_bien, id_loc = self._seed_bien_et_locataire(db_test)
        texte = "quittance pour martin claire pour juillet 2026"
        result = extraire_metadonnees_document(texte, id_bien=id_bien)
        assert result['locataire_suggere_id'] == id_loc

    def test_ambiguite_deux_locataires_retourne_none(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        try:
            conn.execute(
                "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                ('soc_fuzz2', 'SCI Ambiguity')
            )
            conn.execute(
                """INSERT OR IGNORE INTO biens
                   (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
                ('bien_fuzz2', 'soc_fuzz2', '6 allée de l\'ambiguité', 40.0, 50000)
            )
            for i, nom in enumerate(['Martin Jean', 'Martin Pierre'], start=1):
                conn.execute(
                    """INSERT OR IGNORE INTO locataires
                       (id_locataire, identite_complete, id_bien_affecte,
                        date_entree_bail, statut_locataire,
                        loyer_hc_bail, charges_bail, depot_garantie,
                        loyer_hc_indexe, solde_report, charges_actuelles)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (f'loc_amb_{i}', nom, 'bien_fuzz2',
                     '2024-01-01', 'Actif',
                     50000, 5000, 50000, 50000, 0, 5000)
                )
            conn.commit()
        finally:
            conn.close()

        texte = "Quittance Martin — janvier 2026"
        result = extraire_metadonnees_document(texte, id_bien='bien_fuzz2')

        assert result['locataire_suggere_id'] is None

    def test_aucun_locataire_pour_bien_retourne_none(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        try:
            conn.execute(
                "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                ('soc_fuzz3', 'SCI Vide')
            )
            conn.execute(
                """INSERT OR IGNORE INTO biens
                   (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
                ('bien_vide', 'soc_fuzz3', '7 rue du Vide', 30.0, 45000)
            )
            conn.commit()
        finally:
            conn.close()
        result = extraire_metadonnees_document('Dupont Jean 700 EUR', id_bien='bien_vide')
        assert result['locataire_suggere_id'] is None

    def test_id_bien_inexistant_retourne_none(self, db_test):
        """Documentation retirée de la version publique."""
        result = extraire_metadonnees_document('MARTIN Claire 550 EUR', id_bien='BIEN-INEXISTANT-ZZZZZ')
        assert result['locataire_suggere_id'] is None

def _build_app_docs(template_dir: str):
    """Documentation retirée de la version publique."""
    from flask import Flask
    from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader
    from helpers import cents_to_euros
    from routes import documents as mod_documents

    app = Flask(__name__)
    app.secret_key = 'cle-secrete-test-meta-etendues'
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.jinja_loader = ChoiceLoader([
        DictLoader({
            'base.html': (
                '{% block title %}{% endblock %}'
                '{% block page_title %}{% endblock %}'
                '{% with messages = get_flashed_messages(with_categories=true) %}'
                '{% if messages %}'
                '{% for category, message in messages %}'
                "<div class='flash {{ category }}'>{{ message }}</div>"
                '{% endfor %}'
                '{% endif %}'
                '{% endwith %}'
                '{% block content %}{% endblock %}'
                '{% block scripts %}{% endblock %}'
            )
        }),
        FileSystemLoader(template_dir),
    ])
    app.jinja_env.filters['cents_to_euros'] = cents_to_euros
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr
    app.jinja_env.globals['csrf_token'] = lambda: 'TEST-CSRF'

    simple_endpoints = {
        'documents_liste': '/documents',
        'documents_telecharger': '/documents/<id_document>/telecharger',
    }
    for endpoint, rule in simple_endpoints.items():
        app.add_url_rule(rule, endpoint, lambda id_document=None: '')
    app.register_blueprint(mod_documents.bp)
    return app

def _seed_doc_meta(
    db_path: str,
    id_doc: str = 'doc_meta_1',
    ocr_texte: str = '',
    type_document: str = '',
    montant_cents=None,
    numero_piece: str = '',
) -> None:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_meta', 'SCI Meta Test')
        )
        conn.execute(
            """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
               VALUES (?, ?, ?, ?, ?)""",
            ('bien_meta', 'soc_meta', '10 rue de la Meta', 50.0, 70000)
        )
        conn.execute(
            """INSERT INTO documents
               (id_document, type_entite, id_entite, type_document, nom_fichier,
                ocr_texte_integral, montant_cents, numero_piece)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (id_doc, 'bien', 'bien_meta', type_document, 'test.pdf',
             ocr_texte, montant_cents, numero_piece)
        )
        conn.commit()
    finally:
        conn.close()

class TestIntegrationRouteModifierMetaAuto:
    """Documentation retirée de la version publique."""

    def test_badge_magic_type_document(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_doc_meta(
            db_test,
            ocr_texte='QUITTANCE DE LOYER — Dupont Jean — 850,00 EUR',
            type_document='',
        )
        template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        app = _build_app_docs(template_dir)
        with app.test_client() as client:
            resp = client.get('/documents/doc_meta_1/modifier')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)

        assert 'bi-magic' in html

    def test_montant_auto_visible_si_vide(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_doc_meta(
            db_test,
            ocr_texte='FACTURE N° FAC-001\nTotal : 1 200,00 EUR',
            type_document='',
            montant_cents=None,
        )
        template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        app = _build_app_docs(template_dir)
        with app.test_client() as client:
            resp = client.get('/documents/doc_meta_1/modifier')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)

        assert 'data-appliquer-suggestion="montant_euros"' in html and 'data-valeur="1200.00"' in html
        assert 'value="1200.00"' not in html

    def test_numero_piece_auto_visible_si_vide(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_doc_meta(
            db_test,
            ocr_texte='Facture N° FAC-2025-042 — Plomberie Martin',
            type_document='',
            numero_piece='',
        )
        template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        app = _build_app_docs(template_dir)
        with app.test_client() as client:
            resp = client.get('/documents/doc_meta_1/modifier')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'data-appliquer-suggestion="numero_piece"' in html and 'data-valeur="FAC-2025-042"' in html
        assert 'value="FAC-2025-042"' not in html

    def test_pas_de_badge_si_champ_deja_rempli(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_doc_meta(
            db_test,
            ocr_texte='QUITTANCE DE LOYER — 850,00 EUR',
            type_document='Quittances de loyer',
        )
        template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        app = _build_app_docs(template_dir)
        with app.test_client() as client:
            resp = client.get('/documents/doc_meta_1/modifier')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)

        assert 'Quittances de loyer' in html

    def test_pas_de_badge_si_ocr_vide(self, db_test):
        """Documentation retirée de la version publique."""
        _seed_doc_meta(
            db_test,
            ocr_texte='',
            type_document='',
        )
        template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        app = _build_app_docs(template_dir)
        with app.test_client() as client:
            resp = client.get('/documents/doc_meta_1/modifier')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'bi-magic' not in html

class TestNonRegressionFormulaireModifierEtendu:
    """Documentation retirée de la version publique."""

    def _seed_doc_std(self, db_path: str, id_doc: str = 'doc_std_meta') -> None:
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                ('soc_std_m', 'SCI Std Meta')
            )
            conn.execute(
                """INSERT OR IGNORE INTO biens
                   (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
                ('bien_std_m', 'soc_std_m', '11 rue Std Meta', 35.0, 50000)
            )
            conn.execute(
                """INSERT INTO documents
                   (id_document, type_entite, id_entite, type_document, nom_fichier)
                   VALUES (?, ?, ?, ?, ?)""",
                (id_doc, 'bien', 'bien_std_m', 'Facture travaux', 'facture.pdf')
            )
            conn.commit()
        finally:
            conn.close()

    def test_post_persiste_montant_et_numero(self, db_test):
        """Documentation retirée de la version publique."""
        self._seed_doc_std(db_test)
        template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        app = _build_app_docs(template_dir)
        with app.test_client() as client:
            resp = client.post('/documents/doc_std_meta/modifier', data={
                'type_entite': 'bien',
                'id_entite': 'bien_std_m',
                'type_document': 'Facture travaux',
                'statut': 'Valide',
                'date_emission': '2026-01-15',
                'montant_euros': '1200.00',
                'numero_piece': 'FAC-2026-001',
                'notes': 'Non-régression montant + pièce',
            })
        assert resp.status_code in (200, 302)
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT montant_cents, numero_piece FROM documents WHERE id_document=?",
                ('doc_std_meta',)
            ).fetchone()
        finally:
            conn.close()
        assert row['montant_cents'] == 120000
        assert row['numero_piece'] == 'FAC-2026-001'

    def test_post_sans_montant_preserve_existant(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        try:
            conn.execute(
                "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                ('soc_prs', 'SCI Preserve')
            )
            conn.execute(
                """INSERT OR IGNORE INTO biens
                   (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
                ('bien_prs', 'soc_prs', '12 rue Preserve', 40.0, 60000)
            )
            conn.execute(
                """INSERT INTO documents
                   (id_document, type_entite, id_entite, type_document, nom_fichier, montant_cents)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                ('doc_prs_1', 'bien', 'bien_prs', 'Facture travaux', 'f.pdf', 85000)
            )
            conn.commit()
        finally:
            conn.close()
        template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        app = _build_app_docs(template_dir)
        with app.test_client() as client:
            resp = client.post('/documents/doc_prs_1/modifier', data={
                'type_entite': 'bien',
                'id_entite': 'bien_prs',
                'type_document': 'Facture travaux',
                'statut': 'Valide',
                'date_emission': '2026-02-01',
                'montant_euros': '',
                'notes': '',
            })
        assert resp.status_code in (200, 302)
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT montant_cents FROM documents WHERE id_document=?",
                ('doc_prs_1',)
            ).fetchone()
        finally:
            conn.close()
        assert row['montant_cents'] == 85000

    def test_formulaire_modifier_charge_sans_erreur(self, db_test):
        """Documentation retirée de la version publique."""
        self._seed_doc_std(db_test, id_doc='doc_std_noocr')
        template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        app = _build_app_docs(template_dir)
        with app.test_client() as client:
            resp = client.get('/documents/doc_std_noocr/modifier')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)

        assert 'name="montant_euros"' in html
        assert 'name="numero_piece"' in html
