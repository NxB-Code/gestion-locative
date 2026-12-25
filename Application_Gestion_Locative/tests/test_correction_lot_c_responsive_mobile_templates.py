from pathlib import Path


TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"


def _read_template(name: str) -> str:
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")


def test_flux_generer_has_mobile_responsive_wrappers():
    content = _read_template("flux_generer.html")
    assert "table-responsive" in content
    assert "flux-generer-actions" in content


def test_avis_envoyer_mois_has_mobile_responsive_wrappers():
    content = _read_template("avis_envoyer_mois.html")
    assert content.count("table-responsive") >= 2
    assert "avis-send-actions" in content


def test_relances_liste_has_mobile_responsive_wrappers():
    content = _read_template("relances_liste.html")
    assert "table-responsive" in content
    assert "relances-actions" in content
