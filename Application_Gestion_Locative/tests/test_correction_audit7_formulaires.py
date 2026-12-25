"""Documentation retirée de la version publique."""
import re
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent.parent / 'templates'

LIAISONS_MINIMALES = {
    'locataires_form.html': 45,
    'biens_form.html': 50,
    'flux_paiement.html': 5,
    'depense_form.html': 11,
    'flux_form.html': 10,
    'societes_form.html': 20,
}

def test_labels_lies_aux_champs_sur_les_formulaires_principaux():
    for nom, minimum in LIAISONS_MINIMALES.items():
        contenu = (TEMPLATES / nom).read_text(encoding='utf-8')
        lies = len(re.findall(r'<label[^>]*\sfor="', contenu))
        assert lies >= minimum, (
            f"{nom} : {lies} label(s) avec for= — minimum attendu {minimum}. "
            "Régression sur la liaison label/champ (audit #7)."
        )

def test_script_validation_inline_present_dans_base():
    contenu = (TEMPLATES / 'base.html').read_text(encoding='utf-8')
    assert 'data-js-feedback' in contenu, (
        "Le script de validation inline (audit #7) a disparu de base.html."
    )
    assert "addEventListener('invalid'" in contenu

def test_depense_invalide_reaffiche_le_formulaire_avec_la_saisie(app_test):
    """Documentation retirée de la version publique."""
    reponse = app_test.post('/depenses/ajouter', data={
        'date_depense': '2026-03-15',
        'montant': '',
        'libelle': 'Saisie Test Audit7',
        'categorie': 'Entretien',
        'fournisseur': 'Fournisseur Audit7',
        'id_societe': '',
        'id_bien': '',
    })
    assert reponse.status_code == 200, (
        "Une erreur de validation doit ré-afficher le formulaire (200), "
        f"pas rediriger ({reponse.status_code})."
    )
    texte = reponse.get_data(as_text=True)
    assert 'Le montant de la dépense est requis' in texte

    assert 'Saisie Test Audit7' in texte
    assert 'Fournisseur Audit7' in texte
    assert '2026-03-15' in texte
