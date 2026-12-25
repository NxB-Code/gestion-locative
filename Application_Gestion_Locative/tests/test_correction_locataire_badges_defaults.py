"""Documentation retirée de la version publique."""

from pathlib import Path

def _template_locataires():
    racine = Path(__file__).resolve().parent.parent
    return (racine / "templates" / "locataires_form.html").read_text(encoding="utf-8")

def test_badges_locataire_ajout_ignorent_valeurs_par_defaut():
    """Documentation retirée de la version publique."""
    contenu = _template_locataires()

    assert "const badgeCountsDefaultsAsEmpty = {{ 'true' if not locataire else 'false' }};" in contenu
    assert "input.dataset.badgeTouched !== '1'" in contenu
    assert "input.dataset.badgeTouched = '1';" in contenu
    assert "hasFilledBadgeValue(input)" in contenu
    assert 'data-badge-optional="1"' in contenu
    assert "Complet" in contenu
    assert "Manque :" in contenu
    assert "A verifier" in contenu

def test_locataire_formulaire_bail_separe_echeance_et_reconduction():
    """Documentation retirée de la version publique."""
    contenu = _template_locataires()

    assert "Prochaine echeance du bail" in contenu
    assert 'name="renouvellement_tacite"' in contenu
    assert "Reconduction tacite prevue" in contenu
    assert "Pas de date d'expiration" not in contenu
    assert "toggleBailSansExpiration()" not in contenu

def test_locataire_regroupe_alertes_et_expose_premiere_section_incomplete():
    """Documentation retirée de la version publique."""
    contenu = _template_locataires()

    assert 'id="locataire-alerts-group"' in contenu
    assert "Points d'attention avant saisie" in contenu
    assert "alerte_locataire_sorti" in contenu
    assert "alerte_locataire_sans_bien" in contenu
    assert "alerte_encadrement_locataire" in contenu
    assert 'id="locataire-sections-summary"' in contenu
    assert 'id="locataire-first-incomplete-link"' in contenu
    assert "window.actualiserSyntheseLocataire" in contenu
