"""Documentation retirée de la version publique."""
import pytest

from tests.test_fonc1a_c3_montants import _alertes_de, _proposer
from tests.test_fonc1a_montant_euros import REG, _alertes, _poster_manuel, _rapprochements, _semis
from tests.test_bic_a_recettes_dues import _sql

PHRASE_ZERO = "Le montant doit être supérieur à 0 €. Rien n'a été enregistré. Écrivez le montant réellement payé, par exemple 150 ou 150,25."

def _semis_zero(db):
    _semis(db)
    _sql(db, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut) "
             "VALUES ('BK-G1Z', 'SOC-G1', '2026-03-05', 'VIR P.H.', -11029, 'debit', 'Non rapproché')")

@pytest.mark.parametrize('saisie', ['0', '0,00', '0.0', '00', ' 0 €'])
def test_c3_zero_saisi_en_euros_refuse_sans_ecriture(app_test, db_test, saisie):
    _semis(db_test)
    r = _poster_manuel(app_test, saisie)
    assert r.status_code == 200
    assert _rapprochements(db_test) == []
    assert _alertes(r) == [PHRASE_ZERO]

@pytest.mark.parametrize('brut', ['0', '00', '000000'])
def test_c3_zero_propose_en_centimes_refuse_sans_ecriture(app_test, db_test, brut):
    _semis(db_test)
    r = _proposer(app_test, brut)
    assert r.status_code == 200
    assert _rapprochements(db_test) == []
    assert _alertes(r) == [PHRASE_ZERO]

def test_c3_zero_refuse_la_saisie_est_gardee(app_test, db_test):
    from bs4 import BeautifulSoup
    _semis(db_test)
    r = _poster_manuel(app_test, '0')
    form = [f for f in BeautifulSoup(r.get_data(as_text=True), 'html.parser').select('form') if f.select_one('input[name=id_flux]')][0]
    assert form.select_one('input[name=montant]')['value'] == '0'
    assert form.select_one('input[name=id_flux]')['value'] == 'DEP-G1'

@pytest.mark.parametrize('saisie, centimes', [('0,01', 1), ('0,10', 10), ('0,29', 29)])
def test_c3_un_centime_ou_plus_reste_accepte(app_test, db_test, saisie, centimes):
    _semis(db_test)
    r = _poster_manuel(app_test, saisie)
    assert r.status_code == 302, _alertes(r)
    assert _rapprochements(db_test) == [(REG, 'depense', 'DEP-G1', centimes, 'manuel', 0, "décompte D'A.")]

def test_c3_defaut_zero_euro_ne_fabrique_plus_d_etat_rapproche(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis_zero(db_test)
    avant = _sql(db_test, "SELECT statut_rapprochement FROM regularisations_charges WHERE id_reg = ?", (REG,))
    r = _poster_manuel(app_test, '0', type_flux='releve_bancaire', id_flux='BK-G1Z')
    assert r.status_code == 200 and _alertes(r) == [PHRASE_ZERO]
    assert _rapprochements(db_test) == []
    assert _sql(db_test, "SELECT statut_rapprochement FROM regularisations_charges WHERE id_reg = ?", (REG,)) == avant
    from db.operations import liens_ligne_releve
    assert liens_ligne_releve('BK-G1Z') == []
    app_test.post('/rapprochement/BK-G1Z/supprimer', data={})
    assert _sql(db_test, "SELECT COUNT(*) FROM releve_bancaire WHERE id_ligne = 'BK-G1Z'") == [(0,)]

def test_c3_a_regularisation_au_resultat_zero_s_enregistre_et_s_affiche_sans_refus(app_test, db_test):
    """Documentation retirée de la version publique."""
    from bs4 import BeautifulSoup
    from tests.test_campagne_a_lot_g_regularisations import _seed_flux, _seed_socle
    _seed_socle(db_test)
    for m in range(1, 13):
        _seed_flux(db_test, f'Z0_{m:02d}', f'2026-{m:02d}', 10000)
    r = app_test.post('/regularisation/guide', data={'annee': '2026', 'id_locataire': 'LOC_G', 'ca_LOC_G': '120000',
                                                     'cr_LOC_G': '1200', 'statut_LOC_G': 'A régulariser'}, follow_redirects=True)
    assert r.status_code == 200
    lignes = _sql(db_test, "SELECT id_reg, charges_appelees, charges_reelles, ecart FROM regularisations_charges "
                           "WHERE id_locataire = 'LOC_G'")
    assert len(lignes) == 1 and lignes[0][1:] == (120000, 120000, 0)
    page = app_test.get(f'/regularisation/{lignes[0][0]}/rapprochement')
    assert page.status_code == 200
    assert PHRASE_ZERO not in _alertes(page) and 'supérieur à 0 €' not in page.get_data(as_text=True)
    soup = BeautifulSoup(page.get_data(as_text=True), 'html.parser')
    assert soup.select_one('input[name=montant]') is not None

def test_c3_a_le_refus_du_zero_ne_lit_que_le_champ_saisi_pas_le_resultat_de_la_regularisation(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _sql(db_test, "UPDATE regularisations_charges SET charges_reelles = charges_appelees, ecart = 0 WHERE id_reg = ?", (REG,))
    assert _sql(db_test, "SELECT ecart FROM regularisations_charges WHERE id_reg = ?", (REG,)) == [(0,)]
    refus = _poster_manuel(app_test, '0')
    assert refus.status_code == 200 and _alertes(refus) == [PHRASE_ZERO] and _rapprochements(db_test) == []
    accepte = _poster_manuel(app_test, '150')
    assert accepte.status_code == 302, _alertes(accepte)
    assert _rapprochements(db_test) == [(REG, 'depense', 'DEP-G1', 15000, 'manuel', 0, "décompte D'A.")]

def test_c3_a_proposition_acceptee_sur_une_regularisation_au_resultat_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _sql(db_test, "UPDATE regularisations_charges SET charges_reelles = charges_appelees, ecart = 0 WHERE id_reg = ?", (REG,))
    assert _sql(db_test, "SELECT ecart FROM regularisations_charges WHERE id_reg = ?", (REG,)) == [(0,)]
    r = _proposer(app_test, '15000')
    assert r.status_code == 302, _alertes(r)
    assert _rapprochements(db_test) == [(REG, 'depense', 'DEP-G1', 15000, 'automatique', 85, '')]

def _formulaire_de_saisie(reponse):
    """Documentation retirée de la version publique."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')
    return [f for f in soup.select('form') if f.select_one('input[name=id_flux]')][0]

@pytest.mark.parametrize('saisie', ['0', '0,00', ' 0 €'])
def test_c3_b_zero_saisi_en_euros_la_saisie_est_gardee_le_texte_est_dit_rien_n_est_ecrit(app_test, db_test, saisie):
    _semis(db_test)
    r = _poster_manuel(app_test, saisie, notes='note Z9', id_flux='DEP-G1')
    assert r.status_code == 200
    assert _alertes(r) == [PHRASE_ZERO]
    form = _formulaire_de_saisie(r)
    assert form.select_one('input[name=montant]')['value'] == saisie
    assert form.select_one('input[name=id_flux]')['value'] == 'DEP-G1'
    assert form.select_one('input[name=notes]')['value'] == 'note Z9'
    assert form.select_one('select[name=type_flux] option[selected]')['value'] == 'depense'
    assert _rapprochements(db_test) == []

@pytest.mark.parametrize('brut', ['0', '00', '000000'])
def test_c3_b_zero_propose_la_saisie_est_gardee_le_texte_est_dit_rien_n_est_ecrit(app_test, db_test, brut):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    r = app_test.post(f'/regularisation/{REG}/rapprochement/creer', data={
        'type_flux': 'releve_bancaire', 'id_flux': 'BK-ZZ7', 'montant_centimes': brut, 'methode': 'automatique',
        'score_confiance': '85', 'notes': 'note Z9'})
    assert r.status_code == 200
    assert _alertes(r) == [PHRASE_ZERO]
    form = _formulaire_de_saisie(r)
    assert form.select_one('input[name=id_flux]')['value'] == 'BK-ZZ7'
    assert form.select_one('input[name=notes]')['value'] == 'note Z9'
    assert form.select_one('select[name=type_flux] option[selected]')['value'] == 'releve_bancaire'
    assert form.select_one('input[name=montant]')['value'] == ''
    assert _rapprochements(db_test) == []
