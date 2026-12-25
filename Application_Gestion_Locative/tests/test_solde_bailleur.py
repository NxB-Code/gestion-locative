"""Documentation retirée de la version publique."""
import io

import pytest
from bs4 import BeautifulSoup

from tests.test_chasse2_sortie import LOC, _executer, _locataire, _sortir

SIEGE = '3 place du Siège, 00000 Ville-Test'

@pytest.fixture
def page(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda html: rendus.append(html) or b'%PDF-1.4')

    def lire(geste, params=()):
        _locataire(db_test)
        _executer(db_test, geste, params)
        _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                           " total_appele) VALUES ('t6', '2026-06', ?, 90000, 12000, 102000)", (LOC,))
        _sortir(app_test, '2026-06-10')
        assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200
        return BeautifulSoup(rendus[-1], 'html.parser')
    return lire

def _case(page):
    """Documentation retirée de la version publique."""
    titre = page.find('div', class_='label', string='Bailleur')
    lignes = titre and [d.get_text(strip=True) for d in titre.parent.find_all('div')]
    signature, = [d.get_text(strip=True) for d in page.find('table', class_='signature-table').find_all('div', class_='muted')
                  if d.get_text().startswith('Le bailleur')]
    return lignes, signature

def _rien_de_vide(page):
    texte = page.body.get_text(' ')
    assert 'None' not in texte and '[' not in texte
    assert all(d.get_text(strip=True) for d in page.find('table', class_='info-table').find_all('div'))

def test_le_bailleur_et_son_siege_sont_nommes(page):
    lue = page("UPDATE societes SET adresse_siege = ?", (SIEGE,))
    assert _case(lue) == (['Bailleur', 'SCI Fictive', SIEGE], 'Le bailleur - SCI Fictive')
    assert 'Le locataire - Fictif Martin' in lue.get_text()
    _rien_de_vide(lue)

@pytest.mark.parametrize('siege', [None, ''], ids=['absente', 'vide'])
def test_sans_adresse_de_siege_le_nom_seul(page, siege):
    lue = page("UPDATE societes SET adresse_siege = ?", (siege,))
    assert _case(lue) == (['Bailleur', 'SCI Fictive'], 'Le bailleur - SCI Fictive')
    _rien_de_vide(lue)

def test_sans_societe_ni_case_ni_nom(page):
    lue = page("UPDATE biens SET id_societe = NULL")
    assert _case(lue) == (None, 'Le bailleur')
    assert len(lue.find('table', class_='info-table').find_all('td')) == 2
    _rien_de_vide(lue)

def test_un_solde_ordinaire_tient_en_deux_pages(app_test, db_test):
    """Documentation retirée de la version publique."""
    from pypdf import PdfReader
    _locataire(db_test, conge='2026-03-15')
    _executer(db_test, "UPDATE societes SET adresse_siege = ?", (SIEGE,))
    _executer(db_test, "UPDATE biens SET adresse_complete = '12 avenue Fictive, 99100 Villefictive'")
    _executer(db_test, "UPDATE locataires SET email_contact = 'fictif@exemple.test'")
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                       " total_appele) VALUES ('t6', '2026-06', ?, 90000, 12000, 102000)", (LOC,))
    _sortir(app_test, '2026-06-10')
    _executer(db_test, "UPDATE restitutions_dg SET retenue_loyers = 34000, montant_restitue = 146000")
    pages = PdfReader(io.BytesIO(app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').get_data())).pages
    assert len(pages) == 2
    assert 'Montant à restituer' in pages[0].extract_text() and 'Signature et date' in pages[1].extract_text()

@pytest.mark.parametrize('courriel, lignes', [
    ('fictif@exemple.test', ['fictif@exemple.test']),
    ('prenom.nom-compose.exemple@fournisseur-test.f', ['prenom.nom-compose.exemple@fournisseur-test.f']),
    ('prenom.nom-compose.exemple@fournisseur-un.test', ['prenom.nom-compose.exemple', '@fournisseur-un.test']),
    ('prenom.nom-compose.famille@fournisseur-de-courriel.example.org', ['prenom.nom-compose.famille', '@fournisseur-de-courriel.example.org']),
    (None, []),
], ids=['court', 'quarante_cinq', 'quarante_six', 'long', 'absent'])
def test_un_courriel_long_est_coupe_avant_l_arobase(page, db_test, courriel, lignes):
    """Documentation retirée de la version publique."""
    lue = page("UPDATE locataires SET email_contact = ?", (courriel,))
    case = lue.find('div', class_='label', string='Locataire').parent
    assert [' '.join(ligne.split()) for ligne in case.find('div', class_='muted').get_text('|').split('|')] == [*lignes, 'Statut : Sorti']
