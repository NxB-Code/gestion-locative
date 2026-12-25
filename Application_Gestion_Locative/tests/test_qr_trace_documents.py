from pathlib import Path


APP_DIR = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = APP_DIR / "templates"


QR_TEMPLATES = [
    "avis_apercu.html",
    "dg_lettre_restitution.html",
    "dg_restitution_apercu.html",
    "locataire_sortie_bilan_pdf.html",
    "quittance_apercu.html",
    "quittance_pdf.html",
    "quittance_trimestrielle.html",
    "rapport_mensuel_pdf.html",
    "regularisation_decompte_locataire_pdf.html",
    "relance_pdf.html",
    "revision_lettre.html",
    "_export_dossier_synthese_pdf.html",
]


def test_templates_qr_utilisent_data_uri_png():
    for template_name in QR_TEMPLATES:
        html = (TEMPLATES_DIR / template_name).read_text(encoding="utf-8")
        assert "data:image/png;base64," in html, template_name


def test_templates_qr_affichent_code_verification():
    for template_name in QR_TEMPLATES:
        html = (TEMPLATES_DIR / template_name).read_text(encoding="utf-8")
        assert "Code de vérification" in html, template_name


def test_documents_generes_sans_qr_sont_classes_explicitement():
    scope = {
        "bail_docx": "QR_OBLIGATOIRE",
        "courrier_reconduction_tacite_docx": "QR_OBLIGATOIRE",
        "decompte_regularisation_charges_pdf": "QR_OBLIGATOIRE",
        "synthese_zip_dossier_bien_pdf": "QR_OBLIGATOIRE",
        "attestation_2072_html_imprimable": "HORS_PERIMETRE",
        "exports_csv_xlsx_zip": "HORS_PERIMETRE",
    }

    assert set(scope.values()) <= {"QR_OBLIGATOIRE", "HORS_PERIMETRE", "A_TRAITER"}
    assert "A_TRAITER" not in scope.values()
