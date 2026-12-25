"""Documentation retirée de la version publique."""
import io
import os
import re
import sqlite3
import sys
from html import escape

import pytest
from flask import Flask

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

from routes import locataires as routes_locataires  # noqa: E402
from db.documents import (  # noqa: E402
    CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT,
    get_documents_par_locataire,
    mapper_categorie_locataire_vers_type_document,
)
from scripts.migrer_documents_locataire_legacy import migrer  # noqa: E402

TEMPLATES_DIR = os.path.join(_BASE_DIR, 'templates')

def _seed_societe_bien_locataire(conn, id_locataire="LOC-P5"):
    """Documentation retirée de la version publique."""
    conn.execute(
        """INSERT OR IGNORE INTO societes (
                id_societe, nom_societe, regime_fiscal, forme_juridique,
                adresse_siege, representant_legal, siret
            ) VALUES (
                'SCI-P5', 'SCI Test P5', 'IR', 'SCI',
                '1 rue Test', 'Mme Test', '12345678901234'
            )"""
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens (
                id_bien, id_societe, adresse_complete, type_lot, regime_location,
                surface_m2, loyer_hc_base, charges_base, statut_bien, archive, zone_tendue
            ) VALUES (
                'BIEN-P5', 'SCI-P5', '1 rue Test', 'Appartement', 'Vide',
                42, 80000, 5000, 'Occupe', 0, 0
            )"""
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires (
                id_locataire, id_bien_affecte, identite_complete,
                date_entree_bail, date_expiration_bail,
                loyer_hc_bail, charges_bail, depot_garantie, nb_mois_dg,
                loyer_hc_indexe, type_charges, statut_locataire
            ) VALUES (?, 'BIEN-P5', 'Alice Martin',
                      '2026-01-01', '2027-01-01',
                      80000, 5000, 80000, 1,
                      80000, 'Provision', 'Actif')""",
        (id_locataire,),
    )
    conn.commit()

def _ajouter_doc_legacy(conn, id_locataire, categorie='bail',
                       nom_fichier='Bail_test.pdf'):
    """Documentation retirée de la version publique."""
    conn.execute(
        """INSERT INTO documents_locataire (
                id_locataire, categorie, nom_fichier, chemin_fichier, date_ajout
            ) VALUES (?, ?, ?, ?, '2026-04-12 10:00:00')""",
        (id_locataire, categorie, nom_fichier,
         f"docs_locataire/{id_locataire}/{categorie}/{nom_fichier}"),
    )
    conn.commit()

def _build_app(monkeypatch=None):
    """Documentation retirée de la version publique."""
    app = Flask(__name__, template_folder=TEMPLATES_DIR)
    app.secret_key = 'test-p5'
    app.config['TESTING'] = True

    stubs = [
        'locataires_liste', 'index', 'biens_liste', 'depenses_liste',
        'dg_liste', 'documents_liste', 'flux_generer', 'flux_liste',
        'parametres_hub', 'quittances_liste', 'rapprochement', 'recherche',
        'regularisation_liste', 'relances_liste', 'rentabilite_liste',
        'revision_liste', 'societes_liste', 'tresorerie', 'avis_liste',
    ]
    for endpoint in stubs:
        app.add_url_rule(f"/{endpoint}", endpoint=endpoint,
                         view_func=lambda e=endpoint: escape(e))
    app.add_url_rule('/dashboard', endpoint='dashboard.index',
                     view_func=lambda: '')

    app.add_url_rule('/locataires/<id_locataire>/modifier-stub',
                     endpoint='locataires_modifier',
                     view_func=lambda id_locataire: '')
    for bp_name, endpoint_name in [
        ('fiscal', 'fiscal_hub'),
        ('juridique', 'indices_hub'),
        ('locatif', 'conges_liste'),
        ('locatif', 'contentieux_liste'),
        ('locatif', 'rapports_liste'),

        ('gestionnaires', 'gestionnaires_liste'),

        ('syndics', 'syndics_liste'),
    ]:
        from flask import Blueprint
        if bp_name not in app.blueprints:
            app.register_blueprint(Blueprint(bp_name, __name__))
        app.add_url_rule(
            f"/{bp_name}/{endpoint_name}",
            endpoint=f"{bp_name}.{endpoint_name}",
            view_func=lambda b=bp_name, e=endpoint_name: escape(f"{b}.{e}"),
        )
    app.jinja_env.globals['csrf_token'] = lambda: ''
    app.jinja_env.filters['slug'] = lambda v: str(v or '').replace(' ', '-')
    app.jinja_env.filters['cents_to_euros'] = lambda v: (v or 0) / 100
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr

    class _PermissiveDict(dict):
        def __getitem__(self, k):
            if k in self:
                return super().__getitem__(k)
            return 0
        def get(self, k, default=None):
            return super().get(k, default if default is not None else 0)
    from datetime import datetime as _dt_now
    app.jinja_env.globals['now'] = _dt_now.now()
    app.jinja_env.globals['get_documents'] = lambda *a, **k: []
    app.jinja_env.globals['get_solde_locataire'] = lambda *a, **k: _PermissiveDict()
    app.jinja_env.globals['get_bail_en_cours'] = lambda *a, **k: None
    app.jinja_env.globals['get_historique_revisions'] = lambda *a, **k: []
    app.jinja_env.globals['get_historique_baux'] = lambda *a, **k: []
    app.jinja_env.globals['zones_tendues_cp_list'] = []
    app.jinja_env.globals['alertes_count'] = 0

    app.register_blueprint(routes_locataires.bp)
    return app

def test_t1_migration_documents_locataire_idempotente(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, 'LOC-T1')
        _ajouter_doc_legacy(conn, 'LOC-T1', categorie='bail',
                            nom_fichier='Bail_T1.pdf')
    finally:
        conn.close()

    r1 = migrer(db_test, dry_run=False)
    assert r1['lus'] == 1
    assert r1['inseres'] == 1
    assert r1['lies'] == 1
    assert r1['supprimes'] == 1

    conn = sqlite3.connect(db_test)
    try:
        n_legacy = conn.execute(
            "SELECT COUNT(*) FROM documents_locataire WHERE id_locataire='LOC-T1'"
        ).fetchone()[0]
        assert n_legacy == 0
        n_n3 = conn.execute(
            """SELECT COUNT(*) FROM documents d
                JOIN document_locataires dl ON dl.id_document=d.id_document
                WHERE dl.id_locataire='LOC-T1' AND d.nom_fichier='Bail_T1.pdf'"""
        ).fetchone()[0]
        assert n_n3 == 1
    finally:
        conn.close()

    r2 = migrer(db_test, dry_run=False)
    assert r2['lus'] == 0
    assert r2['inseres'] == 0
    assert r2['lies'] == 0
    assert r2['supprimes'] == 0

def test_t1_idempotence_si_doc_deja_migre_avec_legacy_residuel(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, 'LOC-T1B')

        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                    type_document, nom_fichier, statut, archive)
               VALUES ('DOC-EXISTANT', '', '', 'bail', 'Bail_T1B.pdf', 'Valide', 0)"""
        )
        conn.execute(
            """INSERT INTO document_locataires (id_document, id_locataire)
               VALUES ('DOC-EXISTANT', 'LOC-T1B')"""
        )

        _ajouter_doc_legacy(conn, 'LOC-T1B', categorie='bail',
                            nom_fichier='Bail_T1B.pdf')
        conn.commit()
    finally:
        conn.close()

    r = migrer(db_test, dry_run=False)
    assert r['lus'] == 1
    assert r['skip'] == 1
    assert r['inseres'] == 0

def test_t2_get_documents_par_locataire_union_3_sources(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, 'LOC-T2')

        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                    type_document, nom_fichier, statut, archive, date_emission)
               VALUES ('DOC-NN-T2', '', '', 'bail', 'Bail_NN.pdf',
                       'Valide', 0, '2026-03-01')"""
        )
        conn.execute(
            """INSERT INTO document_locataires (id_document, id_locataire)
               VALUES ('DOC-NN-T2', 'LOC-T2')"""
        )

        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                    type_document, nom_fichier, statut, archive, date_emission)
               VALUES ('DOC-DIR-T2', 'locataire', 'LOC-T2',
                       'attestation_assurance_locataire',
                       'Attestation_MRH.pdf', 'Valide', 0, '2026-02-15')"""
        )

        _ajouter_doc_legacy(conn, 'LOC-T2', categorie='finances',
                            nom_fichier='Avis_imposition.pdf')
    finally:
        conn.close()

    import db.core as db_core
    db_core.DB_PATH = db_test

    docs = list(get_documents_par_locataire('LOC-T2'))
    noms = sorted([d['nom_fichier'] for d in docs])
    assert 'Bail_NN.pdf' in noms
    assert 'Attestation_MRH.pdf' in noms
    assert 'Avis_imposition.pdf' in noms

    assert len(noms) >= 3

def test_t2_get_documents_par_locataire_apres_migration(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, 'LOC-T2B')
        _ajouter_doc_legacy(conn, 'LOC-T2B', categorie='bail',
                            nom_fichier='Bail_post_migration.pdf')
    finally:
        conn.close()

    migrer(db_test, dry_run=False)

    import db.core as db_core
    db_core.DB_PATH = db_test

    docs = list(get_documents_par_locataire('LOC-T2B'))
    noms = [d['nom_fichier'] for d in docs]

    assert noms.count('Bail_post_migration.pdf') == 1

def test_t3_mapping_categorie_vers_type_document():
    """Documentation retirée de la version publique."""
    assert CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT['identification'][0] == 'piece_identite'
    assert CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT['co_titulaire'][0] == 'piece_identite'
    assert CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT['bail'][0] == 'bail'
    assert CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT['finances'][0] == 'autre'
    assert CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT['garant'][0] == 'autre'
    assert CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT['assurance'][0] == 'attestation_assurance_locataire'
    assert CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT['conge'][0] == 'autre'

    type_doc, note = mapper_categorie_locataire_vers_type_document('xyz')
    assert type_doc == 'autre'
    assert 'inconnue' in note.lower()

def test_t3_upload_categorie_bail_ecrit_niveau3(db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    import database
    monkeypatch.setattr(database, 'DB_PATH', db_test)

    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien_locataire(conn, 'LOC-T3')
    finally:
        conn.close()

    upload_tmp = tmp_path / 'uploads'
    upload_tmp.mkdir()
    monkeypatch.setattr(routes_locataires, 'UPLOAD_DIR', str(upload_tmp))

    app = Flask(__name__)
    app.secret_key = 'test-p5'
    pdf_bytes = b'%PDF-1.4\n%fake bail PDF for T3\n%%EOF'
    with app.test_request_context(
            '/locataires/LOC-T3/modifier',
            method='POST',
            data={'doc_bail': (io.BytesIO(pdf_bytes), 'Bail_upload_T3.pdf')},
            content_type='multipart/form-data'):
        routes_locataires._sauvegarder_documents_locataire('LOC-T3')

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:

        rows_n3 = conn.execute(
            """SELECT d.id_document, d.type_document, d.nom_fichier
                 FROM documents d
                 JOIN document_locataires dl ON dl.id_document = d.id_document
                WHERE dl.id_locataire = 'LOC-T3'
                  AND d.nom_fichier = 'Bail_upload_T3.pdf'"""
        ).fetchall()
        assert len(rows_n3) == 1
        assert rows_n3[0]['type_document'] == 'bail'

        rows_legacy = conn.execute(
            "SELECT * FROM documents_locataire WHERE id_locataire='LOC-T3'"
        ).fetchall()
        assert len(rows_legacy) == 0
    finally:
        conn.close()

def test_t4_template_locataire_ne_contient_plus_blocs_categorie():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(TEMPLATES_DIR, 'locataires_form.html')
    with open(chemin, 'r', encoding='utf-8') as f:
        contenu = f.read()

    assert "docs_par_cat.get(" not in contenu, (
        "locataires_form.html contient encore un acces actif a "
        "`docs_par_cat.get(...)` (zone B non entierement retiree)"
    )

    assert "telecharger_document_locataire" not in contenu, (
        "locataires_form.html contient encore un lien "
        "`telecharger_document_locataire` (signature de la zone B)"
    )

    for cat in ('identification', 'co_titulaire', 'bail', 'finances',
                'garant', 'assurance', 'conge'):

        motif = f"docs_par_cat.get('{cat}'"
        assert motif not in contenu, (
            f"Bloc zone B '{cat}' encore present (motif `{motif}`)"
        )

def test_t5_template_locataire_ne_contient_plus_include_widget_plat():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(TEMPLATES_DIR, 'locataires_form.html')
    with open(chemin, 'r', encoding='utf-8') as f:
        contenu = f.read()

    sans_commentaires = re.sub(r"\{#.*?#\}", '', contenu, flags=re.DOTALL)
    motif_include = re.compile(
        r"\{%\s*include\s+['\"]_documents_widget\.html['\"]\s*%\}"
    )
    assert not motif_include.search(sans_commentaires), (
        "locataires_form.html contient encore un `{% include "
        "'_documents_widget.html' %}` actif (zone C non retiree)"
    )

    motif_widget_docs = re.compile(
        r"\{%\s*with\s+widget_type_entite\s*=\s*['\"]locataire['\"]"
    )
    assert not motif_widget_docs.search(sans_commentaires), (
        "locataires_form.html contient encore un `{% with "
        "widget_type_entite='locataire'... %}` actif (zone C)"
    )

def test_t6_template_documents_widget_html_existe_toujours():
    """Documentation retirée de la version publique."""
    chemin_widget = os.path.join(TEMPLATES_DIR, '_documents_widget.html')
    assert os.path.exists(chemin_widget), (
        "_documents_widget.html ne doit PAS etre supprime "
        "(utilise par les autres entites)"
    )

    contenu_concat = ''
    for racine, _dirs, fichiers in os.walk(TEMPLATES_DIR):
        for nom in fichiers:
            if nom == 'locataires_form.html':
                continue
            if nom.endswith('.html'):
                with open(os.path.join(racine, nom), 'r',
                          encoding='utf-8', errors='ignore') as f:
                    contenu_concat += f.read()
    assert "_documents_widget.html" in contenu_concat, (
        "Le widget plat doit rester reference par au moins un autre template "
        "(non-locataire)"
    )

def test_t7_routes_locataires_n_appelle_plus_fonctions_legacy():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(_BASE_DIR, 'routes', 'locataires.py')
    with open(chemin, 'r', encoding='utf-8') as f:
        contenu = f.read()

    motifs_interdits = [
        r"ajouter_document_locataire\s*\(",
        r"get_documents_locataire\s*\(",
        r"supprimer_document_locataire\s*\(",
        r"^\s*from\s+database\s+import\s+.*ajouter_document_locataire",
        r"^\s*from\s+database\s+import\s+.*\bget_documents_locataire\b",
        r"^\s*from\s+database\s+import\s+.*supprimer_document_locataire",
    ]
    for motif in motifs_interdits:
        assert not re.search(motif, contenu, re.MULTILINE), (
            f"routes/locataires.py contient encore une reference active "
            f"a la fonction legacy : motif `{motif}`"
        )
