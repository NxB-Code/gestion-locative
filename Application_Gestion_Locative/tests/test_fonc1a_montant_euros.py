"""Documentation retirée de la version publique."""
import re

import pytest
from bs4 import BeautifulSoup

from tests.test_bic_a_recettes_dues import _bien, _locataire, _societe, _sql

SOC = 'SOC-G1'
BIEN = 'BIEN-G1'
LOC = 'LOC-G1'
REG = 'REG-G1'
MESSAGE_REFUS = "Montant illisible : écrivez-le en euros, par exemple 150 ou 150,25. Rien n'a été enregistré."

@pytest.mark.parametrize('saisie, attendu', [
    ('150', 15000), ('0,29', 29), ('0,57', 57), ('1,13', 113), ('1 234,57', 123457), ('1 234,57', 123457),
    ('1 234,57', 123457), ('150.5', 15050), ('150,5', 15050), ('150,25 €', 15025), ('€ 12', 1200), ('  12 ', 1200),
    ('0,01', 1), ('0', 0), ('0,00', 0), ('99999999,99', 9999999999),
    ('1.234,57', 123457), ('12,', 1200), (',5', 50), ('.5', 50),
])
def test_g1_conversion_exacte_en_centimes(saisie, attendu):
    from helpers import euros_saisis_en_centimes
    resultat = euros_saisis_en_centimes(saisie)
    assert resultat == attendu and type(resultat) is int

@pytest.mark.parametrize('saisie', [
    '', '   ', None, '-5', '-0,50', '+5', 'abc', '12,345', '12.345', '1,2,3', 'NaN', 'inf', '1e3',
    '١٢', '12 €€ 3 abc', '0,001',
])
def test_g1_saisie_illisible_est_refusee(saisie):
    from helpers import euros_saisis_en_centimes
    with pytest.raises(ValueError):
        euros_saisis_en_centimes(saisie)

def test_g1_aucun_flottant_dans_la_conversion():
    """Documentation retirée de la version publique."""
    import inspect
    import helpers
    source = inspect.getsource(helpers.euros_saisis_en_centimes) + inspect.getsource(helpers.centimes_saisis_ou_none)
    assert 'float' not in source and 'Decimal' in source

def _semis(db, *, flux_montants=(('DEP-G1', 15000),)):
    _societe(db, SOC, 'LMNP', 0)
    _bien(db, BIEN, SOC)
    _locataire(db, LOC, BIEN)
    _sql(db, "UPDATE locataires SET identite_complete = 'P.H.' WHERE id_locataire = ?", (LOC,))
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
             "statut) VALUES (?, 2025, ?, 100000, 110000, 10000, 'A régulariser')", (REG, LOC))
    for id_dep, montant in flux_montants:
        _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                 "recuperable, archive) VALUES (?, '2026-03-05', 'Honoraires (comptable / avocat)', 'Décompte D''A.', ?, ?, ?, 0, 0)",
             (id_dep, montant, SOC, BIEN))

def _rapprochements(db):
    return _sql(db, "SELECT id_origine, type_flux, id_flux, montant_centimes, methode, score_confiance, notes "
                    "FROM rapprochements ORDER BY id_rapprochement")

def _formulaire_manuel(app):
    """Documentation retirée de la version publique."""
    page = app.get(f'/regularisation/{REG}/rapprochement')
    assert page.status_code == 200
    soup = BeautifulSoup(page.get_data(as_text=True), 'html.parser')
    formulaires = [f for f in soup.select('form') if f.select_one('input[name=id_flux]')]
    assert len(formulaires) == 1
    form = formulaires[0]
    champs = {}
    for champ in form.select('input[name], select[name], textarea[name]'):
        champs[champ['name']] = champ.get('value', '') if champ.name == 'input' else ''
    return form, champs

def _poster_manuel(app, montant, **plus):
    form, champs = _formulaire_manuel(app)
    champs.update(type_flux='depense', id_flux='DEP-G1', notes='décompte D\'A.')
    assert 'montant' in champs and 'montant_centimes' not in champs
    champs['montant'] = montant
    champs.update(plus)
    return app.post(f'/regularisation/{REG}/rapprochement/creer', data=champs)

def _alertes(reponse):
    soup = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    return [' '.join(a.get_text(' ').split()) for a in soup.select('div.alert[role=alert]')]

def test_g1_formulaire_manuel_en_euros(app_test, db_test):
    _semis(db_test)
    form, champs = _formulaire_manuel(app_test)
    montant = form.select_one('input[name=montant]')
    assert montant['type'] == 'text' and montant.get('inputmode') == 'decimal'
    etiquette = montant.find_parent('div').select_one('label')
    assert ' '.join(etiquette.get_text(' ').split()) == 'Montant (€) *'
    assert 'centimes' not in ' '.join(form.get_text(' ').split())

@pytest.mark.parametrize('saisie, centimes', [
    ('150', 15000), ('0,29', 29), ('1 234,57', 123457), ('150.5', 15050), ('0,57', 57), ('0,01', 1), ('150,25 €', 15025),
])
def test_g1_saisie_en_euros_ecrit_les_bons_centimes(app_test, db_test, saisie, centimes):
    _semis(db_test)
    r = _poster_manuel(app_test, saisie)
    assert r.status_code == 302, _alertes(r)
    assert _rapprochements(db_test) == [(REG, 'depense', 'DEP-G1', centimes, 'manuel', 0, "décompte D'A.")]

@pytest.mark.parametrize('saisie', ['12,345', '-5', 'abc', '', '   ', '0,001'])
def test_g1_saisie_illisible_refusee_sans_ecriture_et_saisie_gardee(app_test, db_test, saisie):
    _semis(db_test)
    r = _poster_manuel(app_test, saisie)
    assert r.status_code == 200
    assert _rapprochements(db_test) == []
    suite = ' Deux chiffres au plus après la virgule.' if saisie in ('12,345', '0,001') else ''
    assert _alertes(r) == [MESSAGE_REFUS + suite]
    soup = BeautifulSoup(r.get_data(as_text=True), 'html.parser')
    form = [f for f in soup.select('form') if f.select_one('input[name=id_flux]')][0]
    assert form.select_one('input[name=montant]')['value'] == saisie
    assert form.select_one('input[name=id_flux]')['value'] == 'DEP-G1'
    assert form.select_one('input[name=notes]')['value'] == "décompte D'A."
    assert form.select_one('select[name=type_flux] option[selected]')['value'] == 'depense'

def test_g1_proposition_garde_les_centimes_entiers(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    r = app_test.post(f'/regularisation/{REG}/rapprochement/creer', data={
        'type_flux': 'depense', 'id_flux': 'DEP-G1', 'montant_centimes': '15000', 'methode': 'automatique',
        'score_confiance': '85'})
    assert r.status_code == 302
    assert _rapprochements(db_test) == [(REG, 'depense', 'DEP-G1', 15000, 'automatique', 85, '')]

@pytest.mark.parametrize('brut', ['150.5', '1e3', 'abc', '', '15000,5', ' '])
def test_g1_proposition_illisible_refusee_sans_ecriture(app_test, db_test, brut):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    r = app_test.post(f'/regularisation/{REG}/rapprochement/creer', data={
        'type_flux': 'depense', 'id_flux': 'DEP-G1', 'montant_centimes': brut, 'methode': 'automatique',
        'score_confiance': '85'})
    assert _rapprochements(db_test) == []
    assert r.status_code in (200, 302)
    texte = ' '.join(_alertes(app_test.get(r.headers['Location'], follow_redirects=False)) if r.status_code == 302 else _alertes(r))
    assert "Cette proposition n'a pas pu être lue. Rien n'a été enregistré." in texte

def test_g1_la_page_porte_toujours_le_champ_cache_des_propositions_en_centimes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    html = app_test.get(f'/regularisation/{REG}/rapprochement').get_data(as_text=True)

    assert re.search(r'<input type="hidden" name="montant_centimes" value="\$\{echapperHtmlRegul\(String\(c\.montant_centimes\)\)\}">', html)
    assert 'function echapperHtmlRegul(' in html

def test_g1_une_ligne_sans_montant_poste_n_ecrit_rien(app_test, db_test):
    _semis(db_test)
    r = app_test.post(f'/regularisation/{REG}/rapprochement/creer', data={'type_flux': 'depense', 'id_flux': 'DEP-G1'})
    assert _rapprochements(db_test) == [] and r.status_code in (200, 302)

def _ajouter(db, id_flux, centimes, methode, type_flux='depense'):
    _sql(db, "INSERT INTO rapprochements (id_origine, type_flux, id_flux, montant_centimes, methode, type_origine) "
             "VALUES (?, ?, ?, ?, ?, 'regularisation')", (REG, type_flux, id_flux, centimes, methode))

def _lignes_a_verifier(app):
    soup = BeautifulSoup(app.get(f'/regularisation/{REG}/rapprochement').get_data(as_text=True), 'html.parser')
    return {l.find_parent('tr').select_one('td.font-monospace').get_text(strip=True)
            for l in soup.select('[data-testid="rapprochement-a-verifier"]')}

def test_g1_reperage_x100_signale_une_ligne_manuelle_seulement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test, flux_montants=(('DEP-X100', 15000), ('DEP-OK', 15000), ('DEP-PROCHE', 15001), ('DEP-AUTO', 15000)))
    _sql(db_test, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut) "
                  "VALUES ('BK-ZERO', ?, '2026-03-05', 'ZERO', 0, 'credit', 'Non rapproché')", (SOC,))
    _ajouter(db_test, 'DEP-X100', 150, 'manuel')
    _ajouter(db_test, 'DEP-OK', 15000, 'manuel')
    _ajouter(db_test, 'DEP-PROCHE', 150, 'manuel')
    _ajouter(db_test, 'DEP-AUTO', 150, 'automatique')
    _ajouter(db_test, 'BK-ZERO', 0, 'manuel', type_flux='releve_bancaire')
    avant = _rapprochements(db_test)
    assert _lignes_a_verifier(app_test) == {'DEP-X100'}
    assert _rapprochements(db_test) == avant
