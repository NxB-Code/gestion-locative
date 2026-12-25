"""Documentation retirée de la version publique."""
import pytest

RATTACHEMENT = "Un contrat doit être rattaché à un bien ou à une société (au moins l'un des deux)."

def _frn():
    """Documentation retirée de la version publique."""
    from db.fournisseurs import add_fournisseur
    return add_fournisseur({'nom': 'Fournisseur fictif', 'famille': 'Autre'})

def _appel(module, nom):
    import importlib
    return getattr(importlib.import_module(module), nom)

CAS = {
    'fournisseurs_152_update_fournisseur_famille': (
        'db.fournisseurs', 'update_fournisseur',
        lambda f: (f, {'nom': 'Fournisseur fictif', 'famille': 'Famille hors liste'}),
        "Famille de fournisseur invalide : « Famille hors liste »."),
    'fournisseurs_302_add_contrat_fournisseur_introuvable': (
        'db.fournisseurs', 'add_contrat',
        lambda f: ({'id_fournisseur': 'FRN-INCONNU', 'id_bien': 'BIEN-FICTIF', 'objet': 'Objet fictif'},),
        "Ce fournisseur n'existe plus : rechargez la liste des fournisseurs."),
    'fournisseurs_304_add_contrat_rattachement': (
        'db.fournisseurs', 'add_contrat',
        lambda f: ({'id_fournisseur': f, 'objet': 'Objet fictif'},),
        RATTACHEMENT),
    'fournisseurs_309_add_contrat_objet': (
        'db.fournisseurs', 'add_contrat',
        lambda f: ({'id_fournisseur': f, 'id_bien': 'BIEN-FICTIF', 'objet': ''},),
        "L'objet du contrat est obligatoire."),
    'fournisseurs_350_update_contrat_fournisseur_introuvable': (
        'db.fournisseurs', 'update_contrat',
        lambda f: ('CTR-FICTIF', {'id_fournisseur': 'FRN-INCONNU', 'id_bien': 'BIEN-FICTIF', 'objet': 'Objet fictif'}),
        "Ce fournisseur n'existe plus : rechargez la liste des fournisseurs."),
    'fournisseurs_362_update_contrat_rattachement': (
        'db.fournisseurs', 'update_contrat',
        lambda f: ('CTR-FICTIF', {'id_fournisseur': f, 'objet': 'Objet fictif'}),
        RATTACHEMENT),
    'fournisseurs_367_update_contrat_objet': (
        'db.fournisseurs', 'update_contrat',
        lambda f: ('CTR-FICTIF', {'id_fournisseur': f, 'id_bien': 'BIEN-FICTIF', 'objet': ''}),
        "L'objet du contrat est obligatoire."),

    'syndics_366_lier_bien_syndic_bien_introuvable': (
        'db.syndics', 'lier_bien_syndic',
        lambda f: ('BIEN-INCONNU', 'SYN-FICTIF', '2999-01-01'),
        "Ce bien n'existe plus : rechargez la liste des biens."),
}

def _verifier_refus(exc, fragment):
    from services.refus_metier import RefusMetier
    assert isinstance(exc, RefusMetier) and isinstance(exc, ValueError)
    assert exc.message_utilisateur == str(exc)
    assert fragment in exc.message_utilisateur

@pytest.mark.parametrize('cle', sorted(CAS))
def test_chaque_raise_converti_sans_temoin_est_un_refus_metier_avec_son_texte(db_test, cle):
    """Documentation retirée de la version publique."""
    module, nom, arguments, fragment = CAS[cle]
    fonction = _appel(module, nom)
    with pytest.raises(ValueError) as info:
        fonction(*arguments(_frn()))
    _verifier_refus(info.value, fragment)
