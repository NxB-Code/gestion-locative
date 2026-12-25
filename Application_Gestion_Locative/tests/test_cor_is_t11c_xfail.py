# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from tests.test_cor_is_s3_tva_preparation import SOC_IS, base_is, semer_societe_avec_bien, texte_page  # noqa: F401  (`base_is` : fixture)

TEXTE = ("Régime à vérifier : la fiche de la société indique deux régimes qui se contredisent "
         "(« Régime fiscal » et « Regime fiscal 2026 »). Corrigez-la avant de lire ses montants.")
SOC_CONTRADICTOIRE = 'SCI-CTR-T11C'

@pytest.fixture
def deux_societes(db_test):
    """Documentation retirée de la version publique."""
    semer_societe_avec_bien(db_test)
    semer_societe_avec_bien(db_test, SOC_CONTRADICTOIRE, regime='IR', regime_2026='2065-IS')
    return db_test

def _synthese(annee=2026):
    from db.fiscal.par_regime import get_synthese_fiscale_v2
    return get_synthese_fiscale_v2(annee)

def _ligne(synthese, id_societe):
    return [s for s in synthese['societes'] if s['id_societe'] == id_societe][0]

def _dossier(id_societe, annee=2026):
    from db.fiscal_preparation import get_preparation_fiscale
    return get_preparation_fiscale(id_societe, annee)

@pytest.mark.parametrize('regime_fiscal, regime_fiscal_2026, attendu', [
    ('IR', '2065-IS', True),
    ('IS', '2072-IR', True),
    ('IS', 'LMNP-BIC', True),
    ('LMNP', '2065-IS', True),
    ('LMP', '2065-IS', True),
    ('IR', 'LMNP-BIC', False),
    ('LMNP', '2072-IR', False),
    ('LMP', '2072-IR', False),
    ('IS', 'mixte-BIC-2044', True),
    ('IS', '2065-IS', False),
    ('IR', '2072-IR', False),
    ('Micro-foncier', '2072-IR', False),
    ('LMNP', 'LMNP-BIC', False),
    ('LMP', 'LMNP-BIC', False),
    ('IR', 'mixte-BIC-2044', False),
    ('LMNP', 'mixte-BIC-2044', False),
    ('IS', '', False),
    ('', '2065-IS', False),
    ('', '', False),
    ('IS', '   ', False),
    ('IS', None, False),
    ('IS', 'Regime-inconnu', False),
    ('Autre', '2065-IS', False),
])
def test_t11c_regimes_contradictoires_famille_par_famille(regime_fiscal, regime_fiscal_2026, attendu):
    from db.fiscal.par_regime import regimes_contradictoires
    assert regimes_contradictoires({'regime_fiscal': regime_fiscal, 'regime_fiscal_2026': regime_fiscal_2026}) is attendu

def test_t11c_une_cle_absente_n_est_pas_une_contradiction():
    from db.fiscal.par_regime import regimes_contradictoires
    assert regimes_contradictoires({'regime_fiscal': 'IR'}) is False
    assert regimes_contradictoires({}) is False

def test_t11c_synthese_la_societe_contradictoire_n_est_pas_dans_les_totaux_et_sa_ligne_dit_le_point(deux_societes):
    synthese = _synthese()
    assert synthese['total_global']['loyers_bruts'] == 1200000
    assert synthese['total_global']['charges_deductibles'] == 180000
    ligne = _ligne(synthese, SOC_CONTRADICTOIRE)
    assert ligne.get('regime_a_verifier') == {'message': TEXTE, 'libelle_lien': 'Ouvrir la fiche de la société'}
    assert ligne['totaux'] == {'loyers_bruts': 0, 'charges_deductibles': 0, 'amortissements': 0, 'revenu_net': 0,
                               'revenu_imposable': 0, 'impot_estime': 0}
    assert ligne['lignes'] == [] and ligne['lignes_formulaire'] == {}

def test_t11c_synthese_la_societe_contradictoire_n_est_pas_calculee(deux_societes, monkeypatch):
    import db.fiscal.par_regime as par_regime

    def _interdit(*args, **kwargs):
        raise AssertionError("la société contradictoire ne doit pas être calculée")
    monkeypatch.setattr(par_regime, 'resultat_ir', _interdit)
    from db.fiscal.par_regime import get_synthese_fiscale_v2
    ligne = _ligne(get_synthese_fiscale_v2(2026, SOC_CONTRADICTOIRE), SOC_CONTRADICTOIRE)
    assert (ligne.get('regime_a_verifier') or {}).get('message') == TEXTE

def test_t11c_synthese_l_inverse_is_et_2072_ir_est_aussi_a_verifier(db_test):
    semer_societe_avec_bien(db_test, 'SCI-INV-T11C', regime='IS', regime_2026='2072-IR')
    synthese = _synthese()
    assert synthese['total_global']['loyers_bruts'] == 0
    assert (_ligne(synthese, 'SCI-INV-T11C').get('regime_a_verifier') or {}).get('message') == TEXTE

def test_t11c_synthese_temoins_les_societes_d_accord_ou_a_champ_vide_gardent_leur_calcul(db_test):
    semer_societe_avec_bien(db_test)
    semer_societe_avec_bien(db_test, 'SCI-IR-T11C', regime='IR', regime_2026='2072-IR', cloture='')
    semer_societe_avec_bien(db_test, 'SCI-VIDE-T11C', regime='IS', regime_2026='')
    synthese = _synthese()
    for ident in (SOC_IS, 'SCI-IR-T11C', 'SCI-VIDE-T11C'):
        assert 'regime_a_verifier' not in _ligne(synthese, ident), ident
    assert _ligne(synthese, SOC_IS)['totaux']['loyers_bruts'] == 1200000
    assert _ligne(synthese, 'SCI-VIDE-T11C')['totaux']['loyers_bruts'] == 1200000
    assert _ligne(synthese, 'SCI-IR-T11C')['regime_fiscal'] == 'IR'
    assert synthese['total_global']['loyers_bruts'] == (
        _ligne(synthese, SOC_IS)['totaux']['loyers_bruts'] + _ligne(synthese, 'SCI-VIDE-T11C')['totaux']['loyers_bruts']
        + _ligne(synthese, 'SCI-IR-T11C')['totaux']['loyers_bruts'])

def test_t11c_consolidee_agregat_la_ligne_est_gardee_et_les_totaux_restent_ceux_du_temoin(deux_societes, app_test):
    from routes.fiscal import _agreger_syntheses_par_societe
    with app_test.application.test_request_context():
        agrege = _agreger_syntheses_par_societe(2026, {})
    assert agrege['total_global']['loyers_bruts'] == 1200000
    ligne = [s for s in agrege['societes'] if s['id_societe'] == SOC_CONTRADICTOIRE][0]
    assert (ligne.get('regime_a_verifier') or {}).get('message') == TEXTE and ligne['totaux']['loyers_bruts'] == 0

def test_t11c_page_consolidee_dit_le_point_avec_le_lien_vers_la_fiche(deux_societes, app_test):
    texte = texte_page(app_test, '/fiscal/consolidee?annee=2026')
    assert TEXTE in texte and 'Ouvrir la fiche de la société' in texte
    page = app_test.get('/fiscal/consolidee?annee=2026').get_data(as_text=True)
    assert 'data-testid="regime-a-verifier-%s"' % SOC_CONTRADICTOIRE in page
    assert 'href="/societes/%s/modifier"' % SOC_CONTRADICTOIRE in page
    assert 'data-testid="regime-a-verifier-%s"' % SOC_IS not in page

def test_t11c_page_de_la_societe_est_a_verifier_et_n_affiche_aucune_carte_a_zero(db_test, app_test):
    semer_societe_avec_bien(db_test, 'SCI-INV-T11C', regime='IS', regime_2026='2072-IR')
    page = app_test.get('/fiscal?societe=SCI-INV-T11C&annee=2026').get_data(as_text=True)
    assert 'data-testid="regime-a-verifier"' in page
    assert TEXTE in texte_page(app_test, '/fiscal?societe=SCI-INV-T11C&annee=2026')
    assert 'Synthèse IS —' not in page

def test_t11c_export_fiscal_dit_le_point_au_lieu_d_un_classeur_muet(db_test):
    from db.fiscal.export_fiscal import generer_export_fiscal
    semer_societe_avec_bien(db_test, 'SCI-INV-T11C', regime='IS', regime_2026='2072-IR')
    export = generer_export_fiscal(2026, 'SCI-INV-T11C')
    assert TEXTE in export['alertes'] and export['cases'] == {}

def test_t11c_preparation_la_societe_contradictoire_est_a_verifier_et_dit_le_point(deux_societes, app_test):
    dossier = _dossier(SOC_CONTRADICTOIRE)
    assert dossier['statut'] == 'a_verifier'
    assert [d for d in dossier['details_manques'] if d['code'] == 'regimes_contradictoires'] == [
        {'code': 'regimes_contradictoires', 'gravite': 'a_verifier'}]
    assert TEXTE in dossier['manques']
    from db.fiscal_preparation import construire_export_csv
    lignes_csv = construire_export_csv(SOC_CONTRADICTOIRE, 2026).split('\r\n')
    assert 'Entete;Statut;A verifier' in lignes_csv and 'Entete;Statut;Prete' not in lignes_csv
    assert 'Entete;Manque;' + TEXTE in lignes_csv
    page = app_test.get('/fiscal/preparation?annee=2026').get_data(as_text=True)
    assert 'data-code="regimes_contradictoires"' in page
    assert TEXTE in texte_page(app_test, '/fiscal/preparation?annee=2026')

def test_t11c_preparation_le_geste_mene_a_la_fiche_de_la_societe(deux_societes):
    from services.preparation_fiscale_gestes import geste_donnee_base, phrase_donnee_base
    detail = [d for d in _dossier(SOC_CONTRADICTOIRE)['details_manques'] if d['code'] == 'regimes_contradictoires'][0]
    geste = geste_donnee_base(detail, SOC_CONTRADICTOIRE, 2026)
    assert geste['bouton'] == 'Choisir le régime'
    assert geste['url'] == '/societes/%s/modifier?a_faire=regime' % SOC_CONTRADICTOIRE
    assert phrase_donnee_base(detail, 2026) == TEXTE

def test_t11c_preparation_temoin_is_d_accord_garde_son_statut_d_avant(deux_societes):
    dossier = _dossier(SOC_IS)
    assert dossier['statut'] == 'prete'
    assert 'regimes_contradictoires' not in [d['code'] for d in dossier['details_manques']]
    assert TEXTE not in dossier['manques']

def test_t11c_preparation_temoin_ir_d_accord_n_a_pas_le_point(db_test):
    semer_societe_avec_bien(db_test, 'SCI-IR-T11C', regime='IR', regime_2026='2072-IR', cloture='')
    dossier = _dossier('SCI-IR-T11C')
    assert 'regimes_contradictoires' not in [d['code'] for d in dossier['details_manques']]
    assert TEXTE not in dossier['manques']

def test_t11c_preparation_temoin_historique_is_et_colonne_2026_vide_garde_son_comportement(db_test):
    semer_societe_avec_bien(db_test, 'SCI-VIDE-T11C', regime='IS', regime_2026='')
    dossier = _dossier('SCI-VIDE-T11C')
    assert 'regimes_contradictoires' not in [d['code'] for d in dossier['details_manques']]
    assert TEXTE not in dossier['manques']
    assert 'regime_non_standard' in [d['code'] for d in dossier['details_manques']]
    assert dossier['statut'] != 'prete'

def _colonne_a_du_classeur(app_test, id_societe, annee=2026):
    """Documentation retirée de la version publique."""
    openpyxl = pytest.importorskip('openpyxl')
    import io
    reponse = app_test.get('/fiscal/export/%s?annee=%d' % (id_societe, annee))
    assert reponse.status_code == 200
    feuille = openpyxl.load_workbook(io.BytesIO(reponse.data)).active
    return [feuille.cell(row=r, column=1).value for r in range(3, feuille.max_row + 1)]

@pytest.mark.parametrize('regime, regime_2026', [('IR', '2065-IS'), ('IS', '2072-IR')])
def test_t11d_export_generer_la_societe_contradictoire_n_a_aucune_case_et_dit_le_point(db_test, regime, regime_2026):
    from db.fiscal.export_fiscal import generer_export_fiscal
    semer_societe_avec_bien(db_test, 'SCI-EXP-T11D', regime=regime, regime_2026=regime_2026)
    export = generer_export_fiscal(2026, 'SCI-EXP-T11D')
    assert export['cases'] == {}
    assert TEXTE in export['alertes']

@pytest.mark.parametrize('regime, regime_2026', [('IR', '2065-IS'), ('IS', '2072-IR')])
def test_t11d_export_classeur_dit_le_point_et_n_a_aucune_ligne_de_case(db_test, app_test, regime, regime_2026):
    semer_societe_avec_bien(db_test, 'SCI-EXP-T11D', regime=regime, regime_2026=regime_2026)
    colonne = [v for v in _colonne_a_du_classeur(app_test, 'SCI-EXP-T11D') if v is not None]
    assert colonne and colonne[0] == '⚠ ' + TEXTE
    assert all(str(v).startswith('⚠ ') for v in colonne)

def test_t11d_export_temoin_is_d_accord_garde_ses_cases(deux_societes, app_test):
    from db.fiscal.export_fiscal import generer_export_fiscal
    export = generer_export_fiscal(2026, SOC_IS)
    assert export['cases'] and TEXTE not in export['alertes']
    colonne = [v for v in _colonne_a_du_classeur(app_test, SOC_IS) if v is not None]
    assert any(not str(v).startswith('⚠ ') for v in colonne)

def test_t11d_page_de_la_societe_ir_et_is_dit_le_point_sans_declaration_2044(db_test, app_test):
    semer_societe_avec_bien(db_test, 'SCI-PG-T11D', regime='IR', regime_2026='2065-IS')
    page = app_test.get('/fiscal?societe=SCI-PG-T11D&annee=2026').get_data(as_text=True)
    assert 'data-testid="regime-a-verifier"' in page
    assert TEXTE in texte_page(app_test, '/fiscal?societe=SCI-PG-T11D&annee=2026')
    assert 'fiscal-synthese-2044-table-responsive' not in page

def test_t11d_page_de_la_societe_temoin_ir_d_accord_garde_sa_2044(db_test, app_test):
    semer_societe_avec_bien(db_test, 'SCI-PG-IR-T11D', regime='IR', regime_2026='2072-IR', cloture='')
    page = app_test.get('/fiscal?societe=SCI-PG-IR-T11D&annee=2026').get_data(as_text=True)
    assert 'data-testid="regime-a-verifier"' not in page
    assert 'fiscal-synthese-2044-table-responsive' in page

def test_t11d_synthese_par_regime_ligne_seule_ni_calculee_ni_totalisee_ir_et_is(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal.par_regime as par_regime
    semer_societe_avec_bien(db_test, 'SCI-CTR-T11D', regime='IR', regime_2026='2065-IS')

    def _interdit(*args, **kwargs):
        raise AssertionError("la société contradictoire ne doit pas être calculée")
    monkeypatch.setattr(par_regime, 'resultat_ir', _interdit)
    synthese = par_regime.get_synthese_fiscale_v2(2026, 'SCI-CTR-T11D')
    assert synthese['total_global']['loyers_bruts'] == 0
    assert synthese['societes'][0]['regime_a_verifier']['message'] == TEXTE
