"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

from tests.test_chasse2_sortie import LOC, _executer, _locataire, _sortir
from tests.test_lettre_depot_loyers import BILAN, _creer_les_deux, _parti

SIEGE = '3 place du Siège, 00000 Ville-Test'
MANQUE = 'À ne pas remettre au locataire. Loyer non créé avant la sortie : mai 2026, juin 2026.'

def _page(app_test):
    return BeautifulSoup(app_test.get(BILAN).get_data(as_text=True), 'html.parser')

def _bloc(page, nom):
    return page.find(attrs={'data-testid': nom})

def _texte(bloc):
    return bloc and ' '.join(bloc.get_text(' ').split())

@pytest.mark.parametrize('siege, attendu', [(SIEGE, f'Bailleur SCI Fictive {SIEGE}'), (None, 'Bailleur SCI Fictive')], ids=['siege', 'sans_siege'])
def test_la_page_nomme_le_bailleur(app_test, db_test, siege, attendu):
    _locataire(db_test)
    _executer(db_test, "UPDATE societes SET adresse_siege = ?", (siege,))
    _sortir(app_test, '2026-06-10')
    page = _page(app_test)
    assert _texte(_bloc(page, 'solde-bailleur')) == attendu
    assert 'Le bailleur — SCI Fictive' in _texte(_bloc(page, 'solde-signatures'))

def test_sans_societe_aucune_case_vide(app_test, db_test):
    _locataire(db_test)
    _executer(db_test, "UPDATE biens SET id_societe = NULL")
    _sortir(app_test, '2026-06-10')
    page = _page(app_test)
    assert _bloc(page, 'solde-bailleur') is None
    assert 'Le bailleur Signature et date' in _texte(_bloc(page, 'solde-signatures'))

def test_un_loyer_manque_l_impression_le_dit_et_ne_porte_ni_synthese_ni_signature(app_test, db_test):
    _parti(app_test, db_test)
    page = _page(app_test)
    avis = _bloc(page, 'solde-loyer-manquant')
    assert _texte(avis) == MANQUE and {'force-print', 'd-none', 'd-print-block'} <= set(avis['class'])
    for nom in ('solde-synthese', 'solde-signatures'):
        assert 'no-print' in _bloc(page, nom)['class']
    _creer_les_deux(app_test)
    page = _page(app_test)
    assert _bloc(page, 'solde-loyer-manquant') is None
    for nom in ('solde-synthese', 'solde-signatures'):
        assert 'no-print' not in _bloc(page, nom)['class']

def test_un_bail_illisible_l_impression_dit_la_raison(app_test, db_test, monkeypatch):
    from db import loyers
    _parti(app_test, db_test)
    lu = loyers.mois_sans_loyer_avant_sortie
    monkeypatch.setattr(loyers, 'mois_sans_loyer_avant_sortie', lambda *a, **k: dict(lu(*a, **k), manquants=[], refus='Bail de mai 2026 illisible.'))
    assert _texte(_bloc(_page(app_test), 'solde-loyer-manquant')) == 'À ne pas remettre au locataire. Bail de mai 2026 illisible.'
