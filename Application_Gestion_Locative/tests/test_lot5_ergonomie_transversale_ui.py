from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"

def _read_template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")

def test_navigation_quotidienne_expose_les_raccourcis_pilotes(app_test):
    """Documentation retirée de la version publique."""
    from tests.test_arborescence_navigation_e4 import NavigationHTML

    nav = NavigationHTML(app_test.get("/portefeuille").get_data(as_text=True))
    chemins = {identifiant: lien["href"].split("?")[0] for identifiant, lien in nav.ids["arborescence"].items()}
    assert chemins["aujourdhui"] == "/aujourdhui"
    assert chemins["a_faire"] == "/a-traiter"
    assert chemins["documents"] == "/documents"
    assert chemins["biens"] == "/biens"
    assert chemins["locataires"] == "/locataires"
    assert chemins["controle_bascule"] == "/parametres/controle-bascule"

def test_navigation_explique_les_niveaux_d_usage_personnel():
    """Documentation retirée de la version publique."""
    template = _read_template("base.html")

    assert 'data-testid="usage-guide"' not in template
    for attendu in [
        "usage-tier-current",
        "usage-tier-advanced",
        "usage-tier-out",
        "usage-tier-badge",
    ]:
        assert attendu in template

def test_grammaire_visuelle_transversale_est_centralisee():
    """Documentation retirée de la version publique."""
    template = _read_template("base.html")

    for classe in [
        "ui-status-green",
        "ui-status-yellow",
        "ui-status-red",
        "ui-status-gray",
        "ui-amount",
        "ui-date",
        "ui-filter-summary",
        "ui-filter-pill",
    ]:
        assert classe in template

def test_pages_cles_affichent_leur_niveau_d_usage():
    """Documentation retirée de la version publique."""
    attentes = {
        "index.html": ["Usage courant", "usage-tier-current"],
        "a_traiter.html": ["Usage courant", "usage-tier-current"],
        "documents_liste.html": ["Usage courant", "usage-tier-current"],
        "_comptabilite_dashboard_contenu.html": ["Avance / consultation ponctuelle", "usage-tier-advanced"],
        "comptabilite_cockpit.html": ["Consultation ponctuelle", "usage-tier-advanced"],

        "fiscal_hub.html": ["Consultation ponctuelle", "usage-tier-advanced"],
        "couverture_reelle.html": ["Hors usage courant", "usage-tier-out"],
        "controle_bascule.html": ["Hors usage courant", "usage-tier-out"],
        "parametres_hub.html": ["Hors usage courant", "usage-tier-out"],
    }

    for name, fragments in attentes.items():
        template = _read_template(name)
        for fragment in fragments:
            assert fragment in template

def test_base_html_expose_un_toggle_dark_mode_persistant():
    template = _read_template("base.html")

    navigation = _read_template("_navigation_unifiee.html")
    assert '<html lang="fr" data-theme="dark" data-bs-theme="dark"' in template
    assert "data-theme-toggle" in navigation
    assert 'aria-pressed="true"' in navigation
    assert "data-theme-toggle-label" in navigation
    assert "data-theme-toggle-icon" in template
    assert "gestionLocativeTheme" in template
    assert "localStorage.getItem(key)" in template
    assert "localStorage.setItem(key, next)" in template
    assert "applyTheme(storedTheme())" in template
    assert "root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark'" in template
    assert "document.documentElement.setAttribute('data-theme', theme)" in template
    assert "document.documentElement.setAttribute('data-bs-theme', theme)" in template
    assert "[data-theme=\"dark\"]" in template

    for surface in [
        "--gl-bg",
        "--gl-surface",
        "--gl-border",
        "--gl-text-muted",
        ".topbar",
        ".sidebar",
        ".card",
        ".table",
        ".form-control",
        ".dropdown-menu",
        ".modal-content",
        ".alert-primary",
        ".badge.bg-light",
        ".btn-outline-secondary",
    ]:
        assert surface in template

def test_accueil_aujourdhui_surfaces_utilisent_les_variables_de_theme():
    template = _read_template("index.html")
    match = re.search(
        r'<style>(?P<style>.*?)</style>\s*<section class="today-command mb-3"',
        template,
        flags=re.S,
    )

    assert match is not None
    style = match.group("style")

    for attendu in [
        ".today-command",
        ".today-pill",
        ".today-panel",
        ".today-action-item",
        ".today-deadline-item",
        "border:1px solid var(--gl-border);",
        "border:1px solid var(--gl-border-soft);",
        "background:var(--gl-surface);",
        "background:var(--gl-surface-2);",
        "color:var(--gl-text);",
        "color:var(--gl-text-soft);",
        "color:var(--gl-text-muted);",
    ]:
        assert attendu in style

    for couleur_claire_en_dur in [
        "background:#fff;",
        "background:#f8fafc;",
        "background:#fbfcfe;",
        "border:1px solid #dbe3ef;",
        "border:1px solid #e5e7eb;",
        "border-bottom:1px solid #edf0f4;",
        "color:#6b7280;",
    ]:
        assert couleur_claire_en_dur not in style

def test_kit_liste_est_applique_aux_pages_prioritaires():
    for name in ["locataires_liste.html", "biens_liste.html", "documents_liste.html", "flux_liste.html"]:
        template = _read_template(name)

        assert "ui-filter-card" in template
        assert "ui-filter-form" in template
        assert "ui-table-card" in template
        assert "table-responsive ui-table-scroll" in template
        assert "row-actions" in template

def test_pages_pilotes_secondaires_reutilisent_le_socle_ui():
    a_traiter = _read_template("a_traiter.html")
    depenses = _read_template("depenses_liste.html")
    couverture = _read_template("couverture_reelle.html")

    assert "ui-filter-card" in a_traiter
    assert "ui-table-card" in a_traiter
    assert "table-responsive ui-table-scroll" in a_traiter
    assert "row-actions" in a_traiter

    assert "ui-filter-card" in depenses
    assert "ui-table-card" in depenses
    assert "data-testid=\"depenses-table-responsive\"" in depenses
    assert "dropdown-menu dropdown-menu-end" in depenses
    assert "row-actions" in depenses

    assert "ui-filter-card" in couverture
    assert "ui-filter-form" in couverture
    assert "ui-status-green" in couverture
    assert "ui-status-yellow" in couverture
    assert "ui-status-red" in couverture

def test_lot2_comptabilite_reutilise_le_socle_ui():
    """Documentation retirée de la version publique."""
    attentes = {
        "_comptabilite_dashboard_contenu.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="compta-dashboard-filtres-actifs"',
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="compta-dashboard-table-responsive"',
            "row-actions",
            "ui-status-gray",
            "ui-amount",
        ],
        "comptabilite_cockpit.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="compta-cockpit-filtres-actifs"',
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="compta-cockpit-alimentation-table"',
            "row-actions",
            "ui-status-green",
            "ui-status-yellow",
            "ui-status-red",
            "ui-status-gray",
            "ui-amount",
        ],
    }

    for name, classes in attentes.items():
        template = _read_template(name)
        for classe in classes:
            assert classe in template

def test_lot4_locatif_patrimoine_reutilise_le_socle_ui():
    attentes = {
        "quittances_liste.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="quittances-filtres-actifs"',
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="quittances-table-responsive"',
            "row-actions",
            "ui-status-green",
            "ui-status-yellow",
            "ui-amount",
            "ui-date",
        ],
        "avis_liste.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="avis-filtres-actifs"',
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="avis-table-responsive"',
            "row-actions",
            "ui-status-green",
            "ui-status-yellow",
            "ui-amount",
        ],
        "echeances.html": [
            "ui-filter-card",
            "ui-filter-summary",
            'data-testid="echeances-filtres-actifs"',
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="echeances-table-responsive"',
            "row-actions",
            "ui-status-red",
            "ui-status-yellow",
            "ui-status-gray",
            "ui-amount",
            "ui-date",
        ],
    }

    for name, classes in attentes.items():
        template = _read_template(name)
        for classe in classes:
            assert classe in template

def test_filtres_actifs_sont_visibles_sur_pages_quotidiennes():
    attentes = {
        "a_traiter.html": "a-traiter-filtres-actifs",
        "locataires_liste.html": "locataires-filtres-actifs",
        "biens_liste.html": "biens-filtres-actifs",
        "depenses_liste.html": "depenses-filtres-actifs",
        "flux_liste.html": "flux-filtres-actifs",
    }

    for name, testid in attentes.items():
        template = _read_template(name)

        assert "ui-filter-summary" in template
        assert "ui-filter-pill" in template
        assert testid in template
        assert "Réinitialiser" in template
        assert 'data-ux-section="primary-daily-action"' in template

def test_documents_liste_harmonise_actions_filtres_et_etat_vide():
    template = _read_template("documents_liste.html")

    for attendu in [
        'data-testid="documents-modes-principaux"',
        'data-testid="documents-filtres-actifs"',
        "/documents/importer",
        "Ajouter manuel",
        "Recherche dans le texte",
        "sans_rattachement",
        "documents.documents_archivage",
        "Aucun document ne correspond aux filtres actifs.",
    ]:
        assert attendu in template

    assert template.count('data-ux-section="primary-daily-action"') == 1
    assert 'class="btn btn-primary btn-sm">\n          <i class="bi bi-upload me-1"></i>Importer' in template

def test_documents_liste_rendu_smoke(app_test):
    response = app_test.get("/documents?mode=sans_ocr&type=bien")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'data-testid="documents-modes-principaux"' in html
    assert 'data-testid="documents-filtres-actifs"' in html
    assert "Importer" in html
    assert "Ajouter manuel" in html

def test_pages_pilotes_alignent_montants_dates_et_statuts():
    attentes = {
        "locataires_liste.html": ["ui-amount", "ui-date", "ui-status-green", "ui-status-yellow", "ui-status-red", "ui-status-gray"],
        "biens_liste.html": ["ui-amount", "ui-status-green", "ui-status-gray"],
        "documents_liste.html": ["ui-date", "ui-status-green", "ui-status-yellow", "ui-status-red", "ui-status-gray"],
        "depenses_liste.html": ["ui-amount", "ui-date", "ui-status-green", "ui-status-yellow", "ui-status-gray"],
        "a_traiter.html": ["ui-date", "ui-status-red", "ui-status-yellow", "ui-status-gray"],
        "flux_liste.html": ["ui-status-green", "ui-status-yellow", "ui-status-red", "ui-status-gray"],
    }

    for name, classes in attentes.items():
        template = _read_template(name)
        for classe in classes:
            assert classe in template

def test_actions_de_ligne_prioritaires_ont_un_menu_secondaire():
    for name in ["locataires_liste.html", "biens_liste.html", "flux_liste.html"]:
        template = _read_template(name)

        assert "dropdown-menu dropdown-menu-end" in template
        assert "bi-three-dots" in template
        assert "dropdown-item text-danger" in template

def test_formulaires_longs_exposent_un_footer_action_sticky():
    for name in ["locataires_form.html", "biens_form.html"]:
        template = _read_template(name)

        assert "form-sticky-actions" in template
        assert "form-with-sticky-actions" in template
        assert 'type="submit"' in template

def test_liste_locataires_aligne_le_colspan_sur_le_tableau():
    template = _read_template("locataires_liste.html")

    assert '<td colspan="12"' in template

def test_flux_liste_aligne_colspans_et_action_primaire(app_test, db_test):
    import json
    from html import unescape
    from services.navigation_unifiee import lire_retour
    from urllib.parse import parse_qs, urlsplit
    from tests.test_mode_suivi_ui_surfaces import _seed_modes

    template = _read_template("flux_liste.html")

    assert 'data-testid="flux-table-responsive"' in template
    assert '<td colspan="12"' in template
    assert '<td colspan="5"></td>' in template

    def bouton_principal(params):
        response = app_test.get('/flux', query_string=params)
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        bloc = re.search(r'<div class="[^"]*\bui-primary-actions\b[^"]*">(.*?)</div>', html, re.S)
        assert bloc, 'Le bouton reste dans le groupe des actions principales'
        liens = re.findall(r'<a href="([^"]+)" class="([^"]+)">(.*?)</a>', bloc.group(1), re.S)
        assert len(liens) == 1
        href, classes, contenu = liens[0]
        assert classes == 'btn btn-primary btn-sm'
        assert ' '.join(re.sub(r'<[^>]+>', '', unescape(contenu)).split()) == 'Enregistrer un paiement'
        url = urlsplit(unescape(href))
        assert url.path == '/flux/ajouter' and not url.netloc and not url.fragment
        requete = parse_qs(url.query, keep_blank_values=True)

        jeton = requete.pop('nav_retour')
        assert len(jeton) == 1
        with app_test.application.test_request_context('/flux'):
            retour = lire_retour(jeton[0])
        assert retour and urlsplit(retour).path == '/flux'
        return requete

    assert bouton_principal({}) == {'id_locataire': ['']}
    _seed_modes(db_test)
    source = {'v': 1, 'vue': 'detenteur', 'alt': 3, 'societe': 'ui_soc_complete',
              'noeud': {'type': 'bien', 'id': 'ui_bien_complete'}}
    etat_json = json.dumps(source, ensure_ascii=False, separators=(',', ':'))
    assert bouton_principal({'locataire': 'ui_loc_complete', 'origine': 'carte',
                             'carte_etat': etat_json}) == {
        'id_locataire': ['ui_loc_complete'], 'origine': ['carte'],
        'carte_noeud': ['bien:ui_bien_complete'], 'carte_etat': [etat_json],
    }
    assert "btn btn-success btn-sm" not in template

def test_flux_liste_rendu_smoke(app_test):
    response = app_test.get("/flux")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'data-testid="flux-table-responsive"' in html
    assert 'data-testid="flux-filtres-actifs"' in html
    assert "Enregistrer un paiement" in html

def test_accueil_biens_non_locatif_ne_rend_pas_cellule_loyer():
    template = _read_template("index.html")

    assert "{% if afficher_suivi_locatif %}<th>Loyer HC</th>{% endif %}" in template
    assert "{% if afficher_suivi_locatif %}\n              <td>{{ b['loyer_hc_base']|montant_fr }}</td>\n              {% endif %}" in template
    assert 'colspan="{{ 3 if afficher_suivi_locatif else 2 }}"' in template

def test_formulaire_bien_garde_liens_secondaires_hors_sticky_primaire():
    template = _read_template("biens_form.html")
    sticky_match = re.search(
        r'<div class="d-flex gap-2 flex-wrap mt-3 form-sticky-actions(?: ux-form-actions)?">(?P<content>.*?)</div>',
        template,
        flags=re.S,
    )

    assert sticky_match is not None
    sticky_content = sticky_match.group("content")

    for label in [
        "Galerie photos",
        "Carnet d'entretien",
        "Ãƒâ€°tats des lieux",
        "Checklist documents obligatoires",
        "Voir comptabilitÃ© de ce bien",
        "Timeline",
        "Exporter le dossier",
    ]:
        assert label not in sticky_content

def test_reserve_mobile_existe_pour_formulaires_sticky():
    template = _read_template("base.html")

    assert ".form-with-sticky-actions {" in template
    assert "padding-bottom:calc(6rem + env(safe-area-inset-bottom, 0px));" in template
    assert "padding-bottom:calc(.75rem + env(safe-area-inset-bottom, 0px));" in template

def test_documents_niveau3_table_est_contrainte_en_mobile():
    template = _read_template("_documents_niveau3_tab.html")

    assert "table-responsive ui-table-scroll" in template
    assert 'data-testid="documents-niveau3-table-responsive"' in template

def test_documents_widget_table_est_contrainte_en_mobile():
    template = _read_template("_documents_widget.html")

    assert "table-responsive ui-table-scroll" in template
    assert 'data-testid="documents-widget-table-responsive"' in template

def test_lot5a_admin_parametres_import_reutilise_le_socle_ui():
    attentes = {
        "parametres_smtp.html": [
            "form-with-sticky-actions",
            "form-sticky-actions",
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="smtp-fournisseurs-table-responsive"',
        ],
        "modeles_email_liste.html": [
            "row-actions",
        ],
        "modeles_email_form.html": [
            "form-with-sticky-actions",
            "form-sticky-actions",
        ],
        "parametres_api_legifrance.html": [
            "form-with-sticky-actions",
            "form-sticky-actions",
        ],
        "parametres_gemma.html": [
            "form-with-sticky-actions",
            "form-sticky-actions",
        ],
        "backup.html": [
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="backup-table-responsive"',
            "row-actions",
            "ui-status-green",
            "ui-status-gray",
            "ui-amount",
            "ui-date",
        ],
        "archives.html": [
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="archives-societes-table-responsive"',
            "row-actions",
            "ui-amount",
            "ui-date",
        ],
        "journal_audit.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="journal-audit-filtres-actifs"',
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="journal-audit-table-responsive"',
            "row-actions",
            "ui-status-green",
            "ui-status-yellow",
            "ui-status-red",
            "ui-status-gray",
            "ui-date",
        ],
        "import.html": [
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="import-excel-societes-table-responsive"',
            'data-testid="import-acemoney-mapping-table-responsive"',
            'data-testid="import-banque-formats-table-responsive"',
            'data-testid="import-qif-preview-table-responsive"',
        ],
        "ocr.html": [
            "ui-filter-card",
            "ui-filter-form",
        ],
    }

    for name, classes in attentes.items():
        template = _read_template(name)
        for classe in classes:
            assert classe in template

def test_lot5b_fiscal_juridique_referentiels_reutilisent_le_socle_ui():
    attentes = {
        "fiscal_synthese.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="fiscal-synthese-filtres-actifs"',
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="fiscal-synthese-biens-table-responsive"',
            'data-testid="fiscal-synthese-2044-table-responsive"',
            "ui-amount",
            "row-actions",
        ],
        "fiscal_consolidee.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="fiscal-consolidee-filtres-actifs"',
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="fiscal-consolidee-table-responsive"',
            "row-actions",
            "ui-amount",
            "ui-status-gray",
        ],
        "fiscal_2072_choix.html": [
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="fiscal-2072-choix-table-responsive"',
            "row-actions",
            "ui-status-gray",
        ],
        "fiscal_2072.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="fiscal-2072-filtres-actifs"',
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="fiscal-2072-identification-left-table-responsive"',
            'data-testid="fiscal-2072-identification-right-table-responsive"',
            'data-testid="fiscal-2072-resultat-table-responsive"',
            'data-testid="fiscal-2072-repartition-table-responsive"',
            "row-actions",
            "ui-amount",
            "ui-date",
            "ui-status-green",
            "ui-status-red",
            "ui-status-gray",
        ],
        "fiscal_preparation.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="fiscal-preparation-filtres-actifs"',
            "row-actions",
            "ui-amount",
            "ui-date",
            "ui-status-green",
            "ui-status-yellow",
            "ui-status-red",
            "ui-status-gray",
        ],
        "rentabilite_liste.html": [
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="rentabilite-table-responsive"',
            "ui-amount",
            "ui-status-green",
            "ui-status-yellow",
            "ui-status-red",
            "ui-status-gray",
        ],
        "indices_irl.html": [
            "form-with-sticky-actions",
            "form-sticky-actions",
            "ui-table-card",
            "table-responsive ui-table-scroll",
            'data-testid="indices-irl-table-responsive"',
            "ui-date",
            "ui-status-green",
            "ui-status-red",
        ],
        "textes_juridiques_liste.html": [
            "ui-filter-card",
            "ui-filter-form",
            "ui-filter-summary",
            'data-testid="textes-juridiques-filtres-actifs"',
            "ui-filter-pill",
            "row-actions",
            "dropdown-menu dropdown-menu-end",
            "bi-three-dots",
            "ui-date",
            "ui-status-green",
            "ui-status-yellow",
            "ui-status-gray",
        ],
        "texte_juridique_form.html": [
            "form-with-sticky-actions",
            "form-sticky-actions",
            "ui-date",
        ],
        "texte_juridique_detail.html": [
            "row-actions",
            "ui-date",
            "ui-status-green",
            "ui-status-red",
            "ui-status-gray",
        ],
    }

    for name, classes in attentes.items():
        template = _read_template(name)
        for classe in classes:
            assert classe in template

def test_lot5b_fiscal_2072_identification_tables_sont_encapsulees():
    template = _read_template("fiscal_2072.html")

    for testid in [
        "fiscal-2072-identification-left-table-responsive",
        "fiscal-2072-identification-right-table-responsive",
    ]:
        assert re.search(
            rf'<div class="table-responsive ui-table-scroll" data-testid="{testid}">\s*'
            r'<table class="table table-sm table-borderless mb-0" style="min-width:0">',
            template,
            flags=re.S,
        )

def test_lot5b_hubs_exposent_des_points_de_controle_stables():
    attentes = {
        "fiscal_hub.html": [
            'data-testid="fiscal-hub-synthese-card"',
            'data-testid="fiscal-hub-2072-card"',
            'data-testid="fiscal-hub-consolidee-card"',
            'data-testid="fiscal-hub-preparation-card"',
        ],
        "indices_hub.html": [
            'data-testid="indices-hub-irl-card"',
            'data-testid="indices-hub-commerciaux-card"',
        ],
    }

    for name, classes in attentes.items():
        template = _read_template(name)
        for classe in classes:
            assert classe in template

def test_lot5b_attestation_2072_reste_standalone_et_imprimable():
    template = _read_template("fiscal_2072_attestation.html")

    assert "{% extends 'base.html' %}" not in template
    assert "{% extends \"base.html\" %}" not in template
    assert "@page" in template
    assert "@media print" in template
    assert ".no-print" in template
    assert "table.resultat" in template
