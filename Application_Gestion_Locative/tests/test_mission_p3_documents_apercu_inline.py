"""Documentation retirée de la version publique."""
from html import escape
from pathlib import Path

from flask import Blueprint, Flask, render_template
from jinja2 import ChoiceLoader, DictLoader, FileSystemLoader

from tests._aides_app_test import installer_nav_url

def _build_app(documents):
    """Documentation retirée de la version publique."""
    template_dir = Path(__file__).resolve().parents[1] / "templates"
    app = Flask(
        __name__,
    )
    app.secret_key = "cle-secrete-test"
    app.config["TESTING"] = True
    app.jinja_loader = ChoiceLoader([
        DictLoader({
            "base.html": (
                "{% block title %}{% endblock %}"
                "{% block page_title %}{% endblock %}"
                "{% block breadcrumb_items %}{% endblock %}"
                "{% block content %}{% endblock %}"
                "{% block scripts %}{% endblock %}"
            )
        }),
        FileSystemLoader(str(template_dir)),
    ])

    app.jinja_env.globals["csrf_token"] = lambda: "csrf-test"
    installer_nav_url(app)

    dashboard_bp = Blueprint("dashboard", __name__)
    juridique_bp = Blueprint("juridique", __name__)
    locatif_bp = Blueprint("locatif", __name__)
    fiscal_bp = Blueprint("fiscal", __name__)

    gestionnaires_bp = Blueprint("gestionnaires", __name__)

    syndics_bp = Blueprint("syndics", __name__)

    @dashboard_bp.get("/", endpoint="index")
    def dashboard_index():
        """Documentation retirée de la version publique."""
        return "dashboard"

    @dashboard_bp.get("/a-traiter", endpoint="a_traiter")
    def dashboard_a_traiter():
        """Documentation retirée de la version publique."""
        return "a_traiter"

    @juridique_bp.get("/indices", endpoint="indices_hub")
    def indices_hub():
        """Documentation retirée de la version publique."""
        return "indices"

    @locatif_bp.get("/conges", endpoint="conges_liste")
    def conges_liste():
        """Documentation retirée de la version publique."""
        return "conges"

    @locatif_bp.get("/contentieux", endpoint="contentieux_liste")
    def contentieux_liste():
        """Documentation retirée de la version publique."""
        return "contentieux"

    @locatif_bp.get("/rapports", endpoint="rapports_liste")
    def rapports_liste():
        """Documentation retirée de la version publique."""
        return "rapports"

    @fiscal_bp.get("/fiscal", endpoint="fiscal_hub")
    def fiscal_hub():
        """Documentation retirée de la version publique."""
        return "fiscal"

    @gestionnaires_bp.get("/gestionnaires", endpoint="gestionnaires_liste")
    def gestionnaires_liste_stub():
        """Documentation retirée de la version publique."""
        return "gestionnaires"

    @syndics_bp.get("/syndics", endpoint="syndics_liste")
    def syndics_liste_stub():
        """Documentation retirée de la version publique."""
        return "syndics"

    comptabilite_bp = Blueprint("comptabilite", __name__)

    @comptabilite_bp.get("/comptabilite/", endpoint="dashboard")
    def comptabilite_dashboard_stub():
        return "compta_dashboard"

    @comptabilite_bp.get("/comptabilite/cockpit/", endpoint="cockpit_pre_comptabilite_hub")
    def comptabilite_cockpit_stub():
        return "compta_cockpit"

    @comptabilite_bp.get("/comptabilite/entite/", endpoint="vue_entite_hub")
    def comptabilite_vue_entite_hub_stub():
        return "compta_vue_entite_hub"

    @comptabilite_bp.get("/comptabilite/alertes", endpoint="alertes")
    def comptabilite_alertes_stub():
        return "compta_alertes"

    @comptabilite_bp.get("/comptabilite/rapprochements", endpoint="rapprochements_liste")
    def comptabilite_rapprochements_liste_stub():
        return "compta_rapprochements"

    @comptabilite_bp.get("/parametres/categories-comptables", endpoint="categories_comptables_lecture")
    def comptabilite_categories_stub():
        return "compta_categories"

    @comptabilite_bp.get("/comptabilite/bien/", endpoint="vue_bien_hub")
    def comptabilite_vue_bien_hub_stub():
        return "compta_vue_bien_hub"

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(juridique_bp, url_prefix="/juridique")
    app.register_blueprint(locatif_bp, url_prefix="/locatif")
    app.register_blueprint(fiscal_bp)
    app.register_blueprint(gestionnaires_bp)
    app.register_blueprint(syndics_bp)
    app.register_blueprint(comptabilite_bp)

    documents_bp = Blueprint("documents", __name__)

    @documents_bp.get("/documents/archivage", endpoint="documents_archivage")
    def documents_archivage_stub():
        return "archivage"

    @documents_bp.get("/documents/sans_date", endpoint="documents_sans_date")
    def documents_sans_date_stub():
        return "sans_date"

    @documents_bp.get("/documents/ajouter", endpoint="documents_ajouter")
    def documents_ajouter_stub():
        return "ajouter"

    @documents_bp.get("/documents/<id_document>/modifier", endpoint="documents_modifier")
    def documents_modifier_stub(id_document):
        return "modifier"

    app.register_blueprint(documents_bp)

    simple_endpoints = {
        "index": "/accueil",
        "recherche": "/recherche",
        "societes_liste": "/societes",
        "biens_liste": "/biens",
        "locataires_liste": "/locataires",
        "flux_liste": "/flux",
        "flux_generer": "/flux/generer",
        "quittances_liste": "/quittances",
        "revision_liste": "/revision",
        "avis_liste": "/avis",
        "relances_liste": "/relances",
        "rapprochement": "/rapprochement",
        "depenses_liste": "/depenses",
        "regularisation_liste": "/regularisation",
        "dg_liste": "/dg",
        "tresorerie": "/tresorerie",
        "rentabilite_liste": "/rentabilite",
        "cartographie_patrimoine": "/cartographie-patrimoine",
        "parametres_hub": "/parametres",
        "saisie_guidee": "/parametres/saisie-guidee",
        "documents_ajouter": "/documents/ajouter",
        "documents_modifier": "/documents/<id_document>/modifier",
        "documents_supprimer": "/documents/<id_document>/supprimer",
        "documents_telecharger": "/documents/<id_document>/telecharger",
    }

    for endpoint, rule in simple_endpoints.items():
        app.add_url_rule(rule, endpoint, lambda id_document=None, endpoint=endpoint: escape(endpoint))

    @app.get("/documents", endpoint="documents_liste")
    def documents_liste():
        """Documentation retirée de la version publique."""
        return render_template(
            "documents_liste.html",
            docs=documents,
            pg={"total": len(documents), "nb_pages": 1, "page": 1},
            expirants=[],
            filtre="",
            id_entite="",
            societes=[],
            locataires=[],
            biens=[],
            artisans=[],
            now=None,
        )

    return app

def _render(documents):
    """Documentation retirée de la version publique."""
    app = _build_app(documents)
    client = app.test_client()
    response = client.get("/documents")
    assert response.status_code == 200
    return response.get_data(as_text=True)

def _build_document(id_document, chemin_fichier, nom_fichier):
    """Documentation retirée de la version publique."""
    return {
        "id_document": id_document,
        "type_entite": "bien",
        "type_document": "Document test",
        "libelle_entite": "1 rue Test",
        "nom_affiche": nom_fichier,
        "nom_fichier": nom_fichier,
        "chemin_fichier": chemin_fichier,
        "date_emission": "2026-04-11",
        "date_expiration": "",
        "statut": "Valide",
        "source_dl": 0,
    }

def test_liste_documents_affiche_bouton_apercu_pour_pdf():
    """Documentation retirée de la version publique."""
    html = _render([_build_document("DOC-PDF", "docs/test/document.pdf", "document.pdf")])

    assert 'data-document-row="DOC-PDF"' in html
    assert 'data-document-id="DOC-PDF"' in html
    assert 'data-preview-kind="pdf"' in html
    assert "Apercu" in html

def test_liste_documents_affiche_bouton_apercu_pour_jpg():
    """Documentation retirée de la version publique."""
    html = _render([_build_document("DOC-JPG", "docs/test/photo.jpg", "photo.jpg")])

    assert 'data-document-row="DOC-JPG"' in html
    assert 'data-document-id="DOC-JPG"' in html
    assert 'data-preview-kind="image"' in html

def test_liste_documents_n_affiche_pas_bouton_apercu_sans_fichier():
    """Documentation retirée de la version publique."""
    html = _render([_build_document("DOC-SANS", "", "sans-fichier.pdf")])
    row = html.split('data-document-row="DOC-SANS"', 1)[1].split("</tr>", 1)[0]

    assert "js-document-preview" not in row

def test_liste_documents_n_affiche_pas_bouton_apercu_pour_docx():
    """Documentation retirée de la version publique."""
    html = _render([_build_document("DOC-DOCX", "docs/test/contrat.docx", "contrat.docx")])
    row = html.split('data-document-row="DOC-DOCX"', 1)[1].split("</tr>", 1)[0]

    assert "js-document-preview" not in row

def test_modal_bootstrap_est_present_dans_le_dom():
    """Documentation retirée de la version publique."""
    html = _render([_build_document("DOC-PDF", "docs/test/document.pdf", "document.pdf")])

    assert 'id="documentPreviewModal"' in html
    assert 'id="documentPreviewFrame"' in html
    assert 'id="documentPreviewImage"' in html
    assert "Ouvrir dans un nouvel onglet" in html
