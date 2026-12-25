"""Documentation retirée de la version publique."""
import re

import pytest

from db.fiscal.encaissements import _agreger_par_date, date_iso_canonique
from tests.test_c5_memes_filtres import SOC, B1, _bien, _flux, _locataire, _societe, _sql

def _page(client, url):
    reponse = client.get(url)
    assert reponse.status_code == 200
    return re.sub(r'\s+', ' ', reponse.get_data(as_text=True))

def _bloc_aide(page, testid):
    """Documentation retirée de la version publique."""
    repere = page.index(f'data-testid="{testid}"')
    debut = page.rindex('<details', 0, repere)
    return page[debut:page.index('</details>', repere)]

@pytest.fixture
def semis(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test)
    _locataire(db_test, 'LOC-C5')
    return db_test

@pytest.fixture
def semis_sans_date(semis):
    _flux(semis, 'F-C5D', '2026-03', 70000, 5000, 75000, loc='LOC-C5')
    return semis

def test_entite_encaisse_sur_les_loyers_factures(app_test, semis_sans_date):
    page = _page(app_test, f'/comptabilite/entite/{SOC}?annee=2026')
    assert 'Encaissé sur les loyers facturés de 2026 :' in page
    assert 'Encaissé sur les loyers facturés de 2026</div>' in page
    assert 'Encaissé sur les provisions facturées de 2026 :' in page
    assert 'Encaissé sur loyers facturés de 2026</th>' in page
    assert 'Encaissé sur provisions facturées de 2026</th>' in page
    for ancien in ('Total entrant (2026)', '<th class="text-end">Loyers encaissés</th>', 'Encaissés : <strong>'):
        assert ancien not in page

def test_entite_solde_replie_dit_la_formule(app_test, semis_sans_date):
    bloc = _bloc_aide(_page(app_test, f'/comptabilite/entite/{SOC}?annee=2026'), 'comptabilite-solde-aide')
    assert 'class="gl-aide"' in bloc and 'alert-info' in bloc
    assert 'encaissé sur les loyers de 2026 − dépenses datées de 2026 (ni trésorerie ni résultat)' in bloc

def test_bien_encaisse_sur_les_loyers_factures_et_solde_replie(app_test, semis_sans_date):
    page = _page(app_test, f'/comptabilite/bien/{B1}?annee=2026')
    assert 'Encaissé sur les loyers facturés de 2026 :' in page
    assert 'Encaissé sur les loyers facturés de 2026</div>' in page
    assert 'Encaissé sur les provisions facturées de 2026 :' in page
    assert 'Total entrant (2026)' not in page
    bloc = _bloc_aide(page, 'comptabilite-solde-aide')
    assert 'encaissé sur les loyers de 2026 − dépenses datées de 2026 (ni trésorerie ni résultat)' in bloc

def test_cockpit_dit_ce_que_compte_la_ligne(app_test, semis_sans_date):
    _sql(semis_sans_date, "UPDATE societes SET mode_suivi_defaut = 'suivi_complet' WHERE id_societe = ?", (SOC,))
    page = _page(app_test, f'/comptabilite/cockpit/{SOC}?annee=2026')
    assert re.search(r'1 ligne facturée en 2026, [^<]*(?:€|EUR) encaissés à ce jour', page)
    assert 'EUR encaisses<' not in page and '€ encaisses<' not in page

def test_preparation_affiche_le_temoin_sans_date_avec_lien(app_test, semis_sans_date):
    page = _page(app_test, '/fiscal/preparation?annee=2026')
    assert 'data-testid="fiscal-preparation-temoin-sans-date"' in page
    assert '1 loyer compté au mois facturé, faute de date de paiement :' in page
    assert 'Dater les paiements' in page and f'/comptabilite/rapprochements?id_societe={SOC}' in page
    assert 'data-testid="fiscal-preparation-temoin-a-confirmer"' not in page

def test_preparation_affiche_le_temoin_a_confirmer(app_test, semis):
    _flux(semis, 'F-C5D-2', '2026-12', 70000, 5000, 75000, loc='LOC-C5', date_enc='2027-01-10')
    page = _page(app_test, '/fiscal/preparation?annee=2026')
    assert 'data-testid="fiscal-preparation-temoin-a-confirmer"' in page
    assert '1 loyer compté au mois facturé, faute de preuve de paiement :' in page
    assert 'Confirmer les dates' in page
    assert 'data-testid="fiscal-preparation-temoin-sans-date"' not in page

def test_preparation_sans_temoin_n_affiche_aucun_bandeau(app_test, semis):
    page = _page(app_test, '/fiscal/preparation?annee=2026')
    assert 'fiscal-preparation-temoins-encaissement' not in page

def test_synthese_en_tetes_info_precisent_les_mois_factures(app_test, semis_sans_date):
    page = _page(app_test, f'/fiscal?societe={SOC}&annee=2026')
    for titre in ('Loyers appelés', 'Encaissé TTC', 'Charges appelées'):
        assert f'{titre} <small>(info)</small><small class="d-block fw-normal">des mois facturés 2026</small></th>' in page

def test_synthese_note_bic_recettes_des_mois_de_l_exercice(app_test, db_test):
    _societe(db_test, 'SOC-BIC', 'LMNP')
    _bien(db_test, 'BIEN-BIC', 'SOC-BIC', lmnp=True)
    _locataire(db_test, 'LOC-BIC', 'BIEN-BIC')
    _flux(db_test, 'F-BIC', '2026-03', 70000, 5000, 75000, loc='LOC-BIC')
    page = _page(app_test, '/fiscal?societe=SOC-BIC&annee=2026')
    assert "BIC : recettes = loyers et charges dus pour les mois de l'exercice, payés ou non (créances acquises) ; charges appelées déduites" in page
    assert 'BIC : recettes TTC, charges appelées déduites' not in page

def test_synthese_crl_garde_loyers_courus_tant_que_le_calcul_lit_l_appele():
    """Documentation retirée de la version publique."""
    from db.fiscal import crl
    with open(crl.__file__, encoding='utf-8') as f:
        source = f.read()
    assert 'SUM(f.loyer_hc_appele)' in source and 'encaisse_societe' not in source
    with open('templates/fiscal_synthese.html', encoding='utf-8') as f:
        gabarit = f.read()
    assert 'Assiette (loyers courus)' in gabarit

def test_formulaire_depense_date_de_paiement(app_test, db_test):
    page = _page(app_test, '/depenses/ajouter')
    assert 'for="date_depense" class="form-label fw-semibold">Date de paiement <span' in page
    assert 'data-testid="depense-date-aide"' in page
    assert "l'année du paiement est celle de la déduction" in page
    assert 'id="date_depense" type="date" name="date_depense"' in page

@pytest.mark.parametrize('date_txt', ['2026-01-05 10:30', '2026-01-05T10:30:00', '05/01/2026'])
def test_une_date_avec_heure_est_rejetee_par_l_agregation(date_txt):
    assert date_iso_canonique(date_txt) is None
    assert _agreger_par_date([(date_txt, 75000)], 75000) is None

    assert _agreger_par_date([('2026-01-05', 40000), (date_txt, 35000)], 75000) is None

def test_la_date_iso_stricte_reste_acceptee():
    assert _agreger_par_date([('2026-01-05', 40000), ('2026-01-05', 35000)], 75000) == {'2026-01-05': 75000}
