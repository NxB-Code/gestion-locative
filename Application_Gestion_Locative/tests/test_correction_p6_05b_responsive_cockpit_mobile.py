from pathlib import Path


def test_base_template_desactive_sidebar_fixe_sur_mobile():
    template = Path("templates/base.html").read_text(encoding="utf-8")

    assert "@media (max-width: 767.98px)" in template
    assert "transform:translateX(-105%);" in template
    assert "body.sidebar-open .sidebar { transform:translateX(0); }" in template
    assert "sidebar-backdrop" in template
    assert ".main-content { margin-left:0;" in template
    assert "max-width:100%; box-sizing:border-box;" in template
    assert ".topbar" in template and "flex-wrap:wrap" in template
