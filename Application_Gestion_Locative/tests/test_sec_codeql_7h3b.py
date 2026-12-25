"""Documentation retirée de la version publique."""
import pytest

def test_un_tableau_colle_avec_un_plus_de_tete_est_lu_au_centime():
    """Documentation retirée de la version publique."""
    from db.emprunts import analyser_collage
    lu = analyser_collage('Date;Capital;Intérêts\n05/01/2026;+1 234,56;+12,34\n05/02/2026;1 881,11;10,47')
    assert [(l['capital'], l['interets']) for l in lu['lignes']] == [(123456, 1234), (188111, 1047)]

@pytest.mark.parametrize('saisie,centimes', [
    ('+1 234,56', 123456), ('+12,5', 1250), (',50', 50), ('-,50', -50), ('12,', 1200), ('5.', 500),
    ('-5,00', -500), ('2 318,46', 231846),
])
def test_les_formes_acceptees_par_les_emprunts_restent_lues(saisie, centimes):
    """Documentation retirée de la version publique."""
    from db.emprunts import montant_saisi_en_centimes
    assert montant_saisi_en_centimes(saisie) == centimes

@pytest.mark.parametrize('saisie', ['1e3', '+', '+-1', '1_000', 'inf', '1.234', '..1'])
def test_les_formes_refusees_par_les_emprunts_restent_refusees(saisie):
    """Documentation retirée de la version publique."""
    from db.emprunts import montant_saisi_en_centimes
    assert montant_saisi_en_centimes(saisie) is None

@pytest.mark.parametrize('saisie', ['+5', '+1234,56'])
def test_le_lecteur_commun_reste_strict(saisie):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    assert euros_to_cents_ou_none(saisie) is None
