"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta
from html import escape
from pathlib import Path

from flask import Flask, render_template as rendre_template_reel
from flask_wtf.csrf import CSRFProtect, generate_csrf
from bs4 import BeautifulSoup

from routes import baux, locataires
from db.gestion import get_baux_a_renouveler, importer_bail_ancien

def _build_app():
    """Documentation retirée de la version publique."""
    template_dir = Path(__file__).resolve().parent.parent / "templates"
    app = Flask(__name__, template_folder=str(template_dir))
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = True
    CSRFProtect(app)
    from helpers import montant_fr
    app.jinja_env.filters['montant_fr'] = montant_fr

    @app.get('/_test/csrf')
    def csrf_test():
        return generate_csrf()

    @app.route("/bail/<id_locataire>/apercu", endpoint="bail_apercu")
    def bail_apercu_stub(id_locataire):
        """Documentation retirée de la version publique."""
        return escape(id_locataire)

    @app.route("/bail/<id_locataire>/telecharger", endpoint="bail_telecharger")
    def bail_telecharger_stub(id_locataire):
        """Documentation retirée de la version publique."""
        return escape(id_locataire)

    @app.route("/locataires", endpoint="locataires_liste")
    def locataires_liste_stub():
        """Documentation retirée de la version publique."""
        return ""

    app.register_blueprint(locataires.bp)
    app.register_blueprint(baux.bp)
    return app

def _post(client, url, data, **kwargs):

    return client.post(url, data={**data, 'csrf_token': client.get('/_test/csrf').text}, **kwargs)

def _seed_societe_bien(conn):
    """Documentation retirée de la version publique."""
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, regime_fiscal)
        VALUES ('SCI-TEST', 'SCI Test', 'IR')
        """
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, type_lot, regime_location,
            surface_m2, loyer_hc_base, charges_base, statut_bien, archive
        ) VALUES (
            'BIEN-TEST', 'SCI-TEST', '1 rue des Tests', 'Appartement', 'Vide',
            42, 80000, 5000, 'Vacant', 0
        )
        """
    )
    conn.commit()

def _count_baux(db_path, id_locataire):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM baux WHERE id_locataire = ?",
            (id_locataire,),
        ).fetchone()
        return row[0]
    finally:
        conn.close()

def _periodicite_quittance(db_path, id_locataire):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT periodicite_quittance FROM locataires WHERE id_locataire = ?",
            (id_locataire,),
        ).fetchone()
        return row[0]
    finally:
        conn.close()

def _date_expiration_locataire(db_path, id_locataire):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT date_expiration_bail FROM locataires WHERE id_locataire = ?",
            (id_locataire,),
        ).fetchone()
        return row[0]
    finally:
        conn.close()

def _renouvellement_tacite_locataire(db_path, id_locataire):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT renouvellement_tacite FROM locataires WHERE id_locataire = ?",
            (id_locataire,),
        ).fetchone()
        return row[0]
    finally:
        conn.close()

def _renouvellement_tacite_input_attrs(response):
    html = response.get_data(as_text=True)
    return html.split('id="renouvellement_tacite"', 1)[1].split(">", 1)[0]

def _render_locataire_form_stub(_template_name, **context):
    locataire = context["locataire"]
    checked = " checked" if int(locataire.get("renouvellement_tacite", 1)) == 1 else ""
    rendu = f'<input id="renouvellement_tacite"{checked}>'
    if context.get('confirmation_dg'):
        rendu += rendre_template_reel('locataire_confirmation_dg.html', **context)
    return rendu

def _insert_locataire(conn, id_locataire):
    """Documentation retirée de la version publique."""
    conn.execute(
        """
        INSERT INTO locataires (
            id_locataire, id_bien_affecte, identite_complete,
            date_entree_bail, date_expiration_bail,
            loyer_hc_bail, charges_bail, depot_garantie,
            nb_mois_dg, loyer_hc_indexe, statut_locataire
        ) VALUES (?, 'BIEN-TEST', 'Alice Martin', '2026-01-01', '2029-01-01',
                  80000, 5000, 80000, 1, 80000, 'Actif')
        """,
        (id_locataire,),
    )
    conn.commit()

def test_post_locataires_ajouter_ne_cree_aucun_bail(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
    finally:
        conn.close()

    monkeypatch.setattr(locataires, "_sauvegarder_documents_locataire", lambda _id: {"enregistres": [], "refuses": [], "a_verifier": []})
    monkeypatch.setattr(locataires, "render_template", _render_locataire_form_stub)
    app = _build_app()
    client = app.test_client()

    response = _post(client,
        "/locataires/ajouter",
        data={
            "id_locataire": "LOC-AUTO-ADD",
            "id_bien_affecte": "BIEN-TEST",
            "identite_complete": "Alice Martin",
            "date_entree_bail": "2026-01-01",
            "date_expiration_bail": "2029-01-01",
            "loyer_hc_bail": "800",
            "charges_bail": "50",
            "nb_mois_dg": "1",
            "type_charges": "Provision",
            "periodicite_revision": "Annuelle",
            "statut_locataire": "Actif",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert _count_baux(db_test, "LOC-AUTO-ADD") == 0
    assert _periodicite_quittance(db_test, "LOC-AUTO-ADD") == "Désactivée"

def test_post_locataires_modifier_ne_cree_aucun_bail(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
        _insert_locataire(conn, "LOC-AUTO-MOD")
    finally:
        conn.close()

    monkeypatch.setattr(locataires, "_sauvegarder_documents_locataire", lambda _id: {"enregistres": [], "refuses": [], "a_verifier": []})
    monkeypatch.setattr(locataires, "render_template", _render_locataire_form_stub)
    app = _build_app()
    client = app.test_client()

    payload = {
            "id_bien_affecte": "BIEN-TEST",
            "identite_complete": "Alice Martin",
            "date_entree_bail": "2026-01-01",
            "date_expiration_bail": "2029-06-30",
            "loyer_hc_bail": "820",
            "charges_bail": "55",
            "nb_mois_dg": "1",
            "modifier_depot_garantie": "1",
            "type_charges": "Provision",
            "periodicite_revision": "Annuelle",
            "statut_locataire": "Actif",
        }
    response = _post(client,
        "/locataires/LOC-AUTO-MOD/modifier",
        data=payload,
        follow_redirects=False,
    )

    assert response.status_code == 200
    confirmation = BeautifulSoup(response.text, 'html.parser').select_one('[data-confirmation-dg]')
    assert confirmation is not None and confirmation['data-dg-apres'] == '82000'
    assert _date_expiration_locataire(db_test, 'LOC-AUTO-MOD') == '2029-01-01'
    assert _count_baux(db_test, 'LOC-AUTO-MOD') == 0
    response = _post(client, '/locataires/LOC-AUTO-MOD/modifier', data={
        **payload, 'confirmer_changement_dg': '1',
        'confirmation_dg_jeton': confirmation.select_one('[name=confirmation_dg_jeton]')['value'],
    }, follow_redirects=False)
    assert response.status_code == 302
    assert _count_baux(db_test, "LOC-AUTO-MOD") == 0

def test_post_locataires_modifier_reconduction_tacite_conserve_echeance(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
        _insert_locataire(conn, "LOC-SANS-EXP")
    finally:
        conn.close()

    monkeypatch.setattr(locataires, "_sauvegarder_documents_locataire", lambda _id: {"enregistres": [], "refuses": [], "a_verifier": []})
    monkeypatch.setattr(locataires, "render_template", _render_locataire_form_stub)
    app = _build_app()
    client = app.test_client()

    response = _post(client,
        "/locataires/LOC-SANS-EXP/modifier",
        data={
            "id_bien_affecte": "BIEN-TEST",
            "identite_complete": "Alice Martin",
            "date_entree_bail": "2026-01-01",
            "date_expiration_bail": "2029-06-30",
            "renouvellement_tacite_present": "1",
            "renouvellement_tacite": "1",
            "loyer_hc_bail": "800",
            "charges_bail": "50",
            "nb_mois_dg": "1",
            "type_charges": "Provision",
            "periodicite_revision": "Annuelle",
            "statut_locataire": "Actif",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert _date_expiration_locataire(db_test, "LOC-SANS-EXP") == "2029-06-30"
    assert _renouvellement_tacite_locataire(db_test, "LOC-SANS-EXP") == 1

def test_post_locataires_modifier_sauvegarde_renouvellement_tacite(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
        _insert_locataire(conn, "LOC-RENOUV-0")
    finally:
        conn.close()

    monkeypatch.setattr(locataires, "_sauvegarder_documents_locataire", lambda _id: {"enregistres": [], "refuses": [], "a_verifier": []})
    monkeypatch.setattr(locataires, "render_template", _render_locataire_form_stub)
    app = _build_app()
    client = app.test_client()

    response = _post(client,
        "/locataires/LOC-RENOUV-0/modifier",
        data={
            "id_bien_affecte": "BIEN-TEST",
            "identite_complete": "Alice Martin",
            "date_entree_bail": "2026-01-01",
            "date_expiration_bail": "2029-06-30",
            "renouvellement_tacite_present": "1",
            "loyer_hc_bail": "800",
            "charges_bail": "50",
            "nb_mois_dg": "1",
            "type_charges": "Provision",
            "periodicite_revision": "Annuelle",
            "statut_locataire": "Actif",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert _renouvellement_tacite_locataire(db_test, "LOC-RENOUV-0") == 0

def test_post_locataires_modifier_erreur_preserve_renouvellement_decoche(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
        _insert_locataire(conn, "LOC-RENOUV-ERR")
    finally:
        conn.close()

    monkeypatch.setattr(locataires, "_sauvegarder_documents_locataire", lambda _id: {"enregistres": [], "refuses": [], "a_verifier": []})
    monkeypatch.setattr(locataires, "render_template", _render_locataire_form_stub)
    app = _build_app()
    client = app.test_client()

    response = _post(client,
        "/locataires/LOC-RENOUV-ERR/modifier",
        data={
            "id_bien_affecte": "BIEN-TEST",
            "identite_complete": "Alice Martin",
            "date_entree_bail": "2026-01-01",
            "date_expiration_bail": "2029-06-30",
            "renouvellement_tacite_present": "1",
            "loyer_hc_bail": "800",
            "charges_bail": "50",
            "nb_mois_dg": "1",
            "type_charges": "Forfait",
            "periodicite_revision": "Annuelle",
            "statut_locataire": "Actif",
        },
        follow_redirects=False,
    )

    assert response.status_code == 200
    assert "checked" not in _renouvellement_tacite_input_attrs(response)
    assert _renouvellement_tacite_locataire(db_test, "LOC-RENOUV-ERR") == 1

def test_post_locataires_ajouter_erreur_preserve_renouvellement_decoche(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
    finally:
        conn.close()

    monkeypatch.setattr(locataires, "_sauvegarder_documents_locataire", lambda _id: {"enregistres": [], "refuses": [], "a_verifier": []})
    monkeypatch.setattr(locataires, "render_template", _render_locataire_form_stub)
    app = _build_app()
    client = app.test_client()

    response = _post(client,
        "/locataires/ajouter",
        data={
            "id_locataire": "LOC-RENOUV-ADD-ERR",
            "id_bien_affecte": "BIEN-TEST",
            "identite_complete": "Alice Martin",
            "date_entree_bail": "2026-01-01",
            "date_expiration_bail": "2029-06-30",
            "renouvellement_tacite_present": "1",
            "loyer_hc_bail": "800",
            "charges_bail": "50",
            "nb_mois_dg": "1",
            "type_charges": "Forfait",
            "periodicite_revision": "Annuelle",
            "statut_locataire": "Actif",
        },
        follow_redirects=False,
    )

    assert response.status_code == 200
    assert "checked" not in _renouvellement_tacite_input_attrs(response)
    assert _count_baux(db_test, "LOC-RENOUV-ADD-ERR") == 0

def test_post_locataires_modifier_legacy_sans_champ_conserve_renouvellement(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
        _insert_locataire(conn, "LOC-RENOUV-LEGACY")
    finally:
        conn.close()

    monkeypatch.setattr(locataires, "_sauvegarder_documents_locataire", lambda _id: {"enregistres": [], "refuses": [], "a_verifier": []})
    app = _build_app()
    client = app.test_client()

    response = _post(client,
        "/locataires/LOC-RENOUV-LEGACY/modifier",
        data={
            "id_bien_affecte": "BIEN-TEST",
            "identite_complete": "Alice Martin",
            "date_entree_bail": "2026-01-01",
            "date_expiration_bail": "2029-06-30",
            "loyer_hc_bail": "800",
            "charges_bail": "50",
            "nb_mois_dg": "1",
            "type_charges": "Provision",
            "periodicite_revision": "Annuelle",
            "statut_locataire": "Actif",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert _renouvellement_tacite_locataire(db_test, "LOC-RENOUV-LEGACY") == 1

def test_bail_actif_avec_echeance_et_reconduction_reste_a_renouveler(db_test):
    """Documentation retirée de la version publique."""
    d_expiration = (date.today() + timedelta(days=30)).isoformat()
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
        conn.execute(
            """
            INSERT INTO locataires (
                id_locataire, id_bien_affecte, identite_complete,
                date_entree_bail, date_expiration_bail, renouvellement_tacite,
                date_conge_bailleur, date_conge_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                nb_mois_dg, loyer_hc_indexe, statut_locataire
            ) VALUES (
                'LOC-RENOUV-ELIGIBLE', 'BIEN-TEST', 'Alice Martin',
                '2026-01-01', ?, 1, '', '',
                80000, 5000, 80000, 1, 80000, 'Actif'
            )
            """,
            (d_expiration,),
        )
        conn.commit()
    finally:
        conn.close()

    ids = {bail["id_locataire"] for bail in get_baux_a_renouveler(jours_horizon=90)}

    assert "LOC-RENOUV-ELIGIBLE" in ids

def test_importer_bail_ancien_continue_de_creer_un_bail(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
        _insert_locataire(conn, "LOC-IMPORT")
    finally:
        conn.close()

    new_id, nb_remplaces = importer_bail_ancien(
        "LOC-IMPORT",
        date_debut="2026-01-01",
        date_fin="2027-01-01",
        date_signature="2025-12-15",
        notes="Import test",
        chemin_fichier="docs_locataire/LOC-IMPORT/bail/test.pdf",
    )

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT statut, genere_app, chemin_fichier FROM baux WHERE id_bail = ?",
            (new_id,),
        ).fetchone()
    finally:
        conn.close()

    assert nb_remplaces == 0
    assert row["statut"] == "Importé"
    assert row["genere_app"] == 0
    assert row["chemin_fichier"] == "docs_locataire/LOC-IMPORT/bail/test.pdf"

def test_post_baux_generer_redirige_vers_la_nouvelle_interface(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _seed_societe_bien(conn)
        _insert_locataire(conn, "LOC-GENERER")
    finally:
        conn.close()

    app = _build_app()
    client = app.test_client()

    response = _post(client,
        "/locataire/LOC-GENERER/baux/generer",
        data={
            "type_bail": "Nouveau",
            "date_debut": "2026-01-01",
            "date_fin": "2027-01-01",
            "action": "apercu",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert _count_baux(db_test, "LOC-GENERER") == 0
