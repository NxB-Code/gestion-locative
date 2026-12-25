from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"


def _read_template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def test_base_template_protege_entetes_formulaires_sur_mobile():
    template = _read_template("base.html")

    assert "@media (max-width: 767.98px)" in template
    assert ".main-content form .card-header.d-flex" in template
    assert ".main-content form .card-header.d-flex > span" in template
    assert "min-width:0;" in template
    assert "overflow-wrap:anywhere;" in template
    assert ".main-content form .card-header .badge" in template
    assert "white-space:normal;" in template
    assert ".main-content form .card-header.d-flex > .bi-chevron-down" in template
    assert "flex:0 0 auto;" in template
    assert ".main-content form .accordion-button" in template
    assert ".main-content form .accordion-button::after" in template
    assert "margin-left:auto;" in template


def test_templates_prioritaires_conservent_accordions_bootstrap():
    templates = [
        "locataires_form.html",
        "biens_form.html",
        "syndics_form.html",
        "documents_form.html",
        "societes_form.html",
    ]
    combined = "\n".join(_read_template(name) for name in templates)

    assert 'data-bs-toggle="collapse"' in combined
    assert 'data-bs-target="' in combined
    assert "accordion-button" in _read_template("documents_form.html")
    assert "card-header" in combined
