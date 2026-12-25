"""Documentation retirée de la version publique."""

from pathlib import Path

RACINE_APP = Path(__file__).resolve().parent.parent

def _lire_template(nom):
    return (RACINE_APP / "templates" / nom).read_text(encoding="utf-8")

def test_liste_biens_affiche_badges_direct_et_delegue():
    contenu = _lire_template("biens_liste.html")

    assert "Gestion directe" in contenu
    assert "Direct" in contenu
    assert "Gestion déléguée" in contenu
    assert "Délégué" in contenu
    assert "versement gestionnaire" in contenu
    assert "quittances importées" in contenu

def test_fiche_bien_explique_effet_operationnel_gestion_deleguee():
    contenu = _lire_template("biens_form.html")

    assert "Gestion directe" in contenu
    assert "Gestion déléguée" in contenu
    assert "loyer locataire" in contenu
    assert "quittance générée" in contenu
    assert "les flux locataire automatiques, impayés et avis ne pilotent plus ce bien" in contenu
    assert "CRG" in contenu
    assert "versements gestionnaire" in contenu
    assert "quittances importées" in contenu

def test_quittances_distinguent_documents_directs_et_delegues():
    contenu = _lire_template("quittances_liste.html")

    assert "Gestion directe" in contenu
    assert "Direct : quittance générée" in contenu
    assert "Délégué : quittance importée / versement gestionnaire" in contenu
    assert "Enregistrer un versement gestionnaire" in contenu

def test_synthese_deleguee_rappelle_que_manque_versement_n_est_pas_impaye():
    contenu = _lire_template("gestion_deleguee_synthese.html")

    assert "versements de l'agence, comptes rendus de gérance et quittances importées" in contenu
    assert "Un mois sans" in contenu
    assert "n'est pas un impayé locataire" in contenu
    assert "Délégué" in contenu
