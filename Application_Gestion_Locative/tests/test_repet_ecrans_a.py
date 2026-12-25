"""Documentation retirée de la version publique."""
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from db.formes_juridiques import entite_depose_2072, formulaire_revenus_fonciers
from tests.test_banque_trim import (DEC, LOC, MOIS_DU, NOV, OCT, _banque, _espaces, _propositions, _rapprocher, _semis, _suggestions,
                                    _sql, idf)
from tests.test_k3_avant_demarrage_donnees import SOC_LMNP, SOC_PP, SOC_SCI, semis  # noqa: F401 (fixture)

APP = Path(__file__).resolve().parent.parent
SOCIETE = '2072 (société), puis 2044 ou 2042 de chaque associé'

def _trois_mois_impayes(db):
    """Documentation retirée de la version publique."""
    _semis(db)
    for rang, mois in enumerate((OCT, NOV, DEC), 1):
        _sql(db, "UPDATE flux_financiers SET total_appele = ? WHERE id_transaction = ?", (rang * MOIS_DU, idf(mois)))

def _selecteur(app):
    """Documentation retirée de la version publique."""
    page = app.get('/rapprochement').get_data(as_text=True)
    liste = page[page.index('const FLUX_DISPO = ['):]
    liste = liste[:liste.index('];')]
    return dict(zip(re.findall(r'\bid:\s+"([^"]+)"', liste), (int(m) for m in re.findall(r'\bmontant:\s+(-?\d+),', liste))))

def test_le_selecteur_montre_le_loyer_du_mois_pas_le_cumul(app_test, db_test):
    """Documentation retirée de la version publique."""
    _trois_mois_impayes(db_test)
    assert _selecteur(app_test) == {idf(OCT): MOIS_DU, idf(NOV): MOIS_DU, idf(DEC): MOIS_DU}

def test_la_ligne_rapprochee_montre_le_loyer_du_mois_pas_le_cumul(app_test, db_test):
    """Documentation retirée de la version publique."""
    _trois_mois_impayes(db_test)
    _banque(db_test, 'RA-1', '2026-12-05', MOIS_DU)
    _sql(db_test, "UPDATE releve_bancaire SET statut = 'Rapproché', id_transaction = ? WHERE id_ligne = 'RA-1'", (idf(DEC),))
    soupe = BeautifulSoup(app_test.get('/rapprochement').get_data(as_text=True), 'html.parser')
    (lien,) = soupe.select('a.rapproch-badge[data-type=flux]')
    assert lien['data-flux-mois'] == DEC and lien['data-flux-montant'] == '1700.00'
    assert _espaces(lien.select_one('small.text-muted').get_text(strip=True)) == '1 700,00 €'

def test_le_loyer_du_mois_comprend_la_tva_et_la_remise(app_test, db_test):
    """Documentation retirée de la version publique."""
    _trois_mois_impayes(db_test)
    _sql(db_test, "UPDATE flux_financiers SET taux_tva_pdm = 550, tva_appelee = 9350 WHERE id_transaction = ?", (idf(NOV),))
    _sql(db_test, "UPDATE flux_financiers SET remise_base = 50, date_remise = '2026-12-06' WHERE id_transaction = ?", (idf(DEC),))
    assert _selecteur(app_test) == {idf(OCT): MOIS_DU, idf(NOV): MOIS_DU + 9350, idf(DEC): MOIS_DU - 50}

def test_la_decision_du_serveur_ne_lit_pas_ce_montant(app_test, db_test):
    """Documentation retirée de la version publique."""
    _trois_mois_impayes(db_test)
    _banque(db_test, 'RA-2', '2026-12-05', 2 * MOIS_DU)
    avant = (_suggestions(app_test, 'RA-2'), _propositions(app_test, 'RA-2', idf(OCT)))
    assert avant[0] and 'refus' not in avant[1]
    _sql(db_test, "UPDATE flux_financiers SET total_appele = 9999999 WHERE id_locataire = ?", (LOC,))
    assert (_suggestions(app_test, 'RA-2'), _propositions(app_test, 'RA-2', idf(OCT))) == avant
    assert [c for c, _ in _rapprocher(app_test, 'RA-2', idf(OCT))] == ['success']

def test_le_script_de_la_page_ne_fait_qu_afficher_ce_montant():
    """Documentation retirée de la version publique."""
    source = (APP / 'templates' / 'rapprochement.html').read_text(encoding='utf-8')
    assert re.findall(r'.*\bf\.montant\b.*', source) == [
        "      const mttFmt = (f.montant / 100).toLocaleString('fr-FR', {style:'currency', currency:'EUR'});"]
    assert 'return (f.loc + f.bien + f.mois + f.id).toLowerCase().includes(recherche);' in source

@pytest.mark.parametrize('regime, forme, attendu', [
    ('IR', 'SCI', SOCIETE), ('IR', 'S.C.I.', SOCIETE), ('IR', 'Nom propre', '2044'), ('IR', 'Indivision', '2044'),
    ('IR', '', SOCIETE), ('', 'SCI', '2044'), ('Micro-foncier', 'Nom propre', '2044'), (None, None, '2044')])
def test_le_formulaire_suit_la_regle_de_la_2072(regime, forme, attendu):
    assert formulaire_revenus_fonciers(entite_depose_2072(regime, forme)) == attendu

def _texte(balise):
    return ' '.join(balise.get_text(' ', strip=True).split())

def test_le_comparatif_dit_2072_pour_une_societe_et_2044_pour_un_nom_propre(app_test, semis):  # noqa: F811
    soupe = BeautifulSoup(app_test.get('/fiscal/consolidee?annee=2026').get_data(as_text=True), 'html.parser')
    cellules = {}
    for ligne in soupe.select('table tbody tr'):
        cases = ligne.find_all('td')
        if len(cases) > 3 and _texte(cases[0]).startswith('Entité '):
            cellules[_texte(cases[0])] = next(cases[2].stripped_strings)
    assert cellules['Entité ' + SOC_SCI] == SOCIETE
    assert cellules['Entité ' + SOC_PP] == '2044'
    assert '2072' not in cellules['Entité ' + SOC_LMNP] and '2044' not in cellules['Entité ' + SOC_LMNP]

@pytest.mark.parametrize('societe, formulaire', [(SOC_SCI, SOCIETE), (SOC_PP, '2044')])
def test_les_deux_titres_de_la_synthese_disent_le_formulaire_de_l_entite(app_test, semis, societe, formulaire):  # noqa: F811
    """Documentation retirée de la version publique."""
    page = app_test.get(f'/fiscal?societe={societe}&annee=2026').get_data(as_text=True)
    assert f'Synthèse fiscale — Déclaration {formulaire}' in page
    entete = _texte(next(c for c in BeautifulSoup(page, 'html.parser').select('.card-header') if 'Formulaire 20' in c.get_text()))
    assert entete.startswith(f'Formulaire {formulaire} — Déclaration des revenus fonciers 2026')
    assert ('lignes numérotées comme sur la 2044' in entete) is (formulaire == SOCIETE)

def test_la_projection_de_tresorerie_se_dit_hors_tva(app_test, semis):  # noqa: F811
    page = app_test.get('/tresorerie').get_data(as_text=True)
    assert 'Somme (loyer HC + charges, hors TVA) des baux actifs ce mois-là' in page

    assert 'Projeté hors TVA (12 mois)' in page
    assert '>Projeté hors TVA (€)</th>' in page
    assert "label: 'Projeté hors TVA'," in page
