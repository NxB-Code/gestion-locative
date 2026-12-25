"""Documentation retirée de la version publique."""

from pathlib import Path

RACINE_APP = Path(__file__).resolve().parent.parent

def _lire(relatif):
    return (RACINE_APP / relatif).read_text(encoding="utf-8")

def test_periodicite_quittance_est_un_choix_simple_de_la_fiche_locataire():
    """Documentation retirée de la version publique."""
    contenu = _lire("templates/locataires_form.html")

    assert 'name="periodicite_quittance"' in contenu
    assert "options_choix(choix['periodicite_quittance'])" in contenu
    assert "sel_periodicite_quittance" not in contenu
    assert "gererPeriodiciteQuittance" not in contenu
    assert "Périodicité des quittances" not in contenu

def test_onglet_quittances_contient_generation_a_la_demande():
    """Documentation retirée de la version publique."""
    contenu = _lire("templates/quittances_liste.html")

    assert 'action="/quittances/a-la-demande"' in contenu
    assert 'name="type_periode"' in contenu
    assert 'value="mensuelle"' in contenu
    assert 'value="trimestrielle"' in contenu
    assert "periodicite_quittance" not in contenu

def test_quittances_ne_precochent_pas_envoi_groupé():
    """Documentation retirée de la version publique."""
    contenu = _lire("templates/quittances_envoyer_mois.html")

    assert "{% if c.get('email_contact') and c.get('consentement_email') %}checked{% endif %}" not in contenu
    assert "Les locataires ne sont jamais pré-cochés" in contenu

def test_flux_ne_declenche_plus_envoi_automatique_quittance():
    """Documentation retirée de la version publique."""
    contenu = _lire("routes/flux.py")

    assert "envoyer_quittance_email(f['id_transaction'].strip(), force=False)" not in contenu
    assert "envoyer_quittance_email(id_transaction, force=False)" not in contenu
    assert "def quittance_a_la_demande" in contenu
