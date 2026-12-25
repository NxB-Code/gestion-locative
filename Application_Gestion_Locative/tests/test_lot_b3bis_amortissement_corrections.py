"""Documentation retirée de la version publique."""
from datetime import date, timedelta

import pytest
from bs4 import BeautifulSoup

import database as db
from db.core import get_db_context
from db.fiscal import (
    _resultat_avant_amort_bic, calculer_stock_39c, get_synthese_2044, get_synthese_fiscale_v2,
)
from db.fiscal.amortissements import (
    SQL_TRAVAUX_EN_CHARGE, _cumul_reconstitue_avant_annee, _date_de_service,
    calculer_amortissements, generer_tableau_amortissement, initialiser_amortissements_bien,
    preparer_initialisation_amortissements,
)
from db.fiscal_preparation import get_preparation_fiscale
from tests.test_lot_b2_amortissement_par_travaux import BIEN, _ancienne, _semer, _travaux
from tests.test_lot_b3_amortissement_prorata import (
    PAS_EN_SERVICE, _assujettir, _dotations, _ligne, _ligne_apercu, _lignes_travaux,
)

SOC = 'S-B2'
DOTATION_2025 = 95333

def _seme_c1(regime='LMNP', amortissable=1, initialiser=True):
    _semer([], regime=regime)
    _travaux('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=1_000_000)
    if not amortissable:
        db.execute("UPDATE travaux SET amortissable=0 WHERE id_travaux='TRV-1'")
    elif initialiser:
        assert initialiser_amortissements_bien(BIEN)['crees'] == 1

def _loyers(annee, montant):
    db.execute("INSERT INTO locataires (id_locataire,identite_complete,id_bien_affecte,"
               "date_entree_bail,statut_locataire,loyer_hc_bail) VALUES ('L-B3B','Loc',?,'2015-01-01','Actif',0)",
               (BIEN,))
    db.execute("INSERT INTO flux_financiers (id_transaction,mois_facturation,id_locataire,loyer_hc_appele,"
               "charges_appelees,total_appele,total_encaisse_reel,statut_paiement,archive) "
               "VALUES ('F-B3B',?,'L-B3B',?,0,?,?,'Soldé',0)",
               (f'{annee}-06', montant, montant, montant))

def _v2(annee=2025):
    return get_synthese_fiscale_v2(annee, SOC)['societes'][0]

@pytest.mark.parametrize('regime', [
    pytest.param('LMNP', id='lmnp'),
    pytest.param('LMP', id='lmp'),
    pytest.param('IS', id='is'),
])
def test_c1_travaux_amortissable_immobilise_pas_de_charge_seulement_la_dotation(db_test, regime):
    """Documentation retirée de la version publique."""
    _seme_c1(regime)
    assert calculer_amortissements(BIEN, 2025)['total_dotation'] == DOTATION_2025
    s = _v2()
    ligne = s['lignes'][0]
    assert (ligne['travaux'], ligne['total_charges']) == (0, 0)
    assert s['totaux']['charges_deductibles'] == 0
    assert ligne['amortissements'] == DOTATION_2025
    assert s['totaux']['amortissements'] == DOTATION_2025

def test_c1_lecteurs_historiques_2044_voient_le_meme_critere_sur_une_societe_amortissante(db_test):
    """Documentation retirée de la version publique."""
    _seme_c1('LMNP')
    s2044 = get_synthese_2044(SOC, 2025)
    assert s2044['total_charges'] == 0 and s2044['lignes']['224']['montant'] == 0

def test_c1_temoin_ir_le_travaux_reste_une_charge_sans_amortissement(db_test):
    """Documentation retirée de la version publique."""
    _semer([], regime='IR')
    _travaux('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=1_000_000)
    s = _v2()
    assert s['lignes'][0]['travaux'] == 1_200_000 and s['lignes'][0]['total_charges'] == 1_200_000
    assert s['lignes'][0]['amortissements'] == 0
    s2044 = get_synthese_2044(SOC, 2025)
    assert s2044['total_charges'] == 1_200_000 and s2044['lignes']['224']['montant'] == 1_200_000

def test_c1_temoin_travaux_non_amortissable_reste_une_charge_en_lmnp(db_test):
    _seme_c1('LMNP', amortissable=0)
    s = _v2()
    assert s['lignes'][0]['travaux'] == 1_200_000 and s['totaux']['charges_deductibles'] == 1_200_000
    assert s['lignes'][0]['amortissements'] == 0
    assert get_synthese_2044(SOC, 2025)['total_charges'] == 1_200_000

def test_c1_seuls_les_travaux_amortissables_sortent_des_charges(db_test):
    """Documentation retirée de la version publique."""
    _seme_c1('LMNP')
    _travaux('TRV-2', 'Peinture', 300_000, '2025-04-01', 5)
    db.execute("UPDATE travaux SET amortissable=0 WHERE id_travaux='TRV-2'")
    assert _v2()['lignes'][0]['travaux'] == 300_000
    assert get_synthese_2044(SOC, 2025)['total_charges'] == 300_000

def test_c1_regime_ecrit_avec_des_espaces_est_reconnu(db_test):
    """Documentation retirée de la version publique."""
    _seme_c1('LMNP')
    db.execute("UPDATE societes SET regime_fiscal='LMNP ' WHERE id_societe=?", (SOC,))
    assert _v2()['lignes'][0]['travaux'] == 0
    assert _v2()['totaux']['charges_deductibles'] == 0

def test_c1_travaux_amortissable_mais_non_deductible_n_est_jamais_une_charge(db_test):
    _seme_c1('IR', amortissable=1, initialiser=False)
    db.execute("UPDATE travaux SET deductible=0 WHERE id_travaux='TRV-1'")
    assert _v2()['lignes'][0]['travaux'] == 0

@pytest.mark.parametrize('regime, regime_2026', [
    pytest.param('LMNP', 'LMNP-BIC', id='lmnp'),
    pytest.param('IS', '2065-IS', id='is'),
])
def test_c1_preparation_fiscale_ne_compte_que_la_dotation(db_test, regime, regime_2026):
    """Documentation retirée de la version publique."""
    _seme_c1(regime)
    db.execute("UPDATE societes SET regime_fiscal_2026=? WHERE id_societe=?", (regime_2026, SOC))
    prepa = get_preparation_fiscale(SOC, 2025)
    assert prepa['regime'] == regime_2026
    assert prepa['amortissements'] == DOTATION_2025
    assert prepa['depenses_total'] == 0

def test_c1_miroir_du_plafond_39c_suit_le_meme_critere(db_test):
    """Documentation retirée de la version publique."""
    _seme_c1('LMNP')
    _loyers(2025, 1_250_000)
    with get_db_context() as conn:
        assert _resultat_avant_amort_bic(conn, SOC, 2025) == 1_250_000
    assert _v2()['lignes_formulaire']['resultat_avant_amort'] == 1_250_000
    stock = calculer_stock_39c(SOC, 2026)
    assert stock['stock_anterieur'] == 0
    assert stock['detail_annees'][0]['plafond'] == 1_250_000

def test_c1_miroir_39c_temoin_travaux_non_amortissable_reduit_le_resultat(db_test):
    _seme_c1('LMNP', amortissable=0)
    _loyers(2025, 1_250_000)
    with get_db_context() as conn:
        assert _resultat_avant_amort_bic(conn, SOC, 2025) == 50_000
    assert _v2()['lignes_formulaire']['resultat_avant_amort'] == 50_000

def test_c1_le_critere_partage_est_une_seule_condition_sql():
    """Documentation retirée de la version publique."""
    assert 'amortissable' in SQL_TRAVAUX_EN_CHARGE
    for regime in ('LMNP', 'LMP', 'IS'):
        assert f"'{regime}'" in SQL_TRAVAUX_EN_CHARGE
    assert "'IR'" not in SQL_TRAVAUX_EN_CHARGE

def test_c2_plan_de_31_ans_n_est_pas_tronque(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(3_000_000, 30, '2020-07-01')
    t = generer_tableau_amortissement(BIEN)
    assert len(t['lignes']) == 31
    par = {l['annee']: l for l in t['lignes']}
    assert (par[2020]['dotation_totale'], par[2021]['dotation_totale'],
            par[2049]['dotation_totale'], par[2050]['dotation_totale']) == (50_000, 100_000, 100_000, 50_000)
    assert t['lignes'][-1]['annee'] == 2050 and t['lignes'][-1]['valeur_nette_comptable'] == 0
    assert sum(l['dotation_totale'] for l in t['lignes']) == 3_000_000
    assert t['resume']['duree_totale'] == 31

def test_c2_le_plan_le_plus_long_du_bien_fixe_la_fin(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(3_000_000, 30, '2020-01-01', id_amort='AM-30')
    _ligne(5_000_000, 50, '2020-01-01', id_amort='AM-50', type_amort='Travaux')
    t = generer_tableau_amortissement(BIEN)
    assert [l['annee'] for l in t['lignes']][0] == 2020 and t['lignes'][-1]['annee'] == 2069
    assert t['lignes'][-1]['valeur_nette_comptable'] == 0
    assert sum(l['dotation_totale'] for l in t['lignes']) == 8_000_000

def test_c2_un_nb_annees_explicite_reste_un_plafond_volontaire(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(3_000_000, 30, '2020-07-01')
    assert len(generer_tableau_amortissement(BIEN, nb_annees=5)['lignes']) == 5
    assert len(generer_tableau_amortissement(BIEN)['lignes']) == 31

def test_c2_l_ecran_affiche_la_derniere_annee_du_plan_meme_avec_un_ancien_parametre(app_test, db_test):
    _semer([])
    _ligne(3_000_000, 30, '2020-07-01')
    for url in (f'/biens/{BIEN}/amortissement', f'/biens/{BIEN}/amortissement?nb_annees=30'):
        page = BeautifulSoup(app_test.get(url).text, 'html.parser')
        annees = [tr.find('td').get_text(strip=True).rstrip(' ★')
                  for tr in page.select('tbody tr') if tr.find('td')]
        assert '2050' in annees, url
        assert 'Prévisionnel sur 31 ans' in page.get_text(' ', strip=True)

def _deux_cas_c3(assujettie):
    _semer([])
    _assujettir(1 if assujettie else 0)
    _travaux('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=1_000_000)

@pytest.mark.parametrize('valeur_ligne', [
    pytest.param(1_200_000, id='ligne_en_ttc'),
    pytest.param(1_000_000, id='ligne_en_ht'),
])
def test_c3_assujettie_ancienne_ligne_egale_au_ht_ou_au_ttc_est_reconnue(db_test, valeur_ligne):
    _deux_cas_c3(True)
    _ancienne('Rénovation', valeur=valeur_ligne)
    apercu = preparer_initialisation_amortissements(BIEN)
    assert apercu['anciennes_lignes'] == []
    ligne = _ligne_apercu()
    assert ligne['statut'].startswith('déjà existant') and ligne['id_source'] == 'TRV-1'
    assert ligne['valeur_origine'] == valeur_ligne
    assert initialiser_amortissements_bien(BIEN)['crees'] == 0

def test_c3_ni_ht_ni_ttc_reste_a_verifier(db_test):
    _deux_cas_c3(True)
    _ancienne('Rénovation', valeur=1_100_000)
    assert len(preparer_initialisation_amortissements(BIEN)['anciennes_lignes']) == 1
    assert _ligne_apercu()['statut'] == 'à vérifier'

def test_c3_ambigu_deux_travaux_dont_l_un_en_ht_l_autre_en_ttc_reste_a_verifier(db_test):
    """Documentation retirée de la version publique."""
    _deux_cas_c3(True)
    _travaux('TRV-2', 'Rénovation', 1_440_000, '2025-05-01', 10, ht=1_200_000)
    _ancienne('Rénovation', valeur=1_200_000)
    apercu = preparer_initialisation_amortissements(BIEN)
    assert len(apercu['anciennes_lignes']) == 1
    assert {l['id_source']: l['statut'] for l in apercu['lignes']} == {
        'TRV-1': 'à vérifier', 'TRV-2': 'à vérifier'}

def test_c3_non_assujettie_ancienne_ligne_en_ttc_reste_reconnue_sans_ecart(db_test):
    """Documentation retirée de la version publique."""
    _deux_cas_c3(False)
    _ancienne('Rénovation', valeur=1_200_000)
    ligne = _ligne_apercu()
    assert ligne['statut'] == 'déjà existant (ancien libellé)' and 'message' not in ligne

@pytest.mark.parametrize('date_debut', [
    pytest.param('', id='vide'),
    pytest.param(None, id='nulle'),
    pytest.param('2015', id='annee_seule'),
    pytest.param('2025-02-30', id='date_impossible'),
    pytest.param('15/06/2025', id='format_francais'),
])
def test_c4_ligne_sans_date_exploitable_n_a_aucune_dotation_et_est_signalee(db_test, date_debut):
    _semer([])
    _ligne(700_000, 7, date_debut, id_amort='AM-SANS')
    for annee in (2014, 2015, 2025, 2026, 2040):
        res = calculer_amortissements(BIEN, annee)
        assert res['total_dotation'] == 0
        [detail] = res['details']
        assert detail['dotation_annuelle'] == 0 and detail['date_a_renseigner'] is True
        assert detail['termine'] is False

@pytest.mark.parametrize('cumul, cumul_attendu, reste_attendu', [
    pytest.param(250_000, 250_000, 450_000, id='cumul_partiel'),
    pytest.param(900_000, 700_000, 0, id='cumul_superieur_a_la_valeur_borne'),
    pytest.param(0, 0, 700_000, id='cumul_nul'),
])
def test_c4_ligne_sans_date_garde_son_deja_amorti_borne_par_la_valeur(db_test, cumul, cumul_attendu, reste_attendu):
    _semer([])
    _ligne(700_000, 7, '', id_amort='AM-SANS', cumul=cumul)
    [detail] = calculer_amortissements(BIEN, 2026)['details']
    assert (detail['cumul_avant'], detail['cumul_apres'], detail['reste_a_amortir']) == (
        cumul_attendu, cumul_attendu, reste_attendu)

def test_c4_temoin_ligne_datee_a_cote_d_une_ligne_sans_date(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(700_000, 7, '', id_amort='AM-SANS')
    _ligne(700_000, 7, '2026-01-01', id_amort='AM-DATEE')
    res = calculer_amortissements(BIEN, 2027)
    assert res['total_dotation'] == 100_000
    assert {d['id_amort']: d.get('date_a_renseigner', False) for d in res['details']} == {
        'AM-SANS': True, 'AM-DATEE': False}

def test_c4_l_ecran_signale_la_date_de_mise_en_service_a_renseigner(app_test, db_test):
    _semer([])
    _ligne(700_000, 7, '', id_amort='AM-SANS')
    texte = BeautifulSoup(app_test.get(f'/biens/{BIEN}/amortissement').text, 'html.parser').get_text(' ', strip=True)
    assert 'Date de mise en service à renseigner' in texte and 'Ligne AM-SANS' in texte

def test_c4_l_ecran_ne_signale_rien_quand_toutes_les_dates_sont_la(app_test, db_test):
    _semer([])
    _ligne(700_000, 7, '2026-01-01', id_amort='AM-DATEE')
    texte = BeautifulSoup(app_test.get(f'/biens/{BIEN}/amortissement').text, 'html.parser').get_text(' ', strip=True)
    assert 'Date de mise en service à renseigner' not in texte

def test_c4_tableau_exclut_la_ligne_sans_date_et_la_liste(db_test):
    _semer([])
    _ligne(700_000, 7, '', id_amort='AM-SANS')
    t = generer_tableau_amortissement(BIEN)
    assert t['lignes'] == [] and t['sans_date'] == ['Ligne AM-SANS']
    _ligne(700_000, 7, '2026-01-01', id_amort='AM-DATEE')
    t = generer_tableau_amortissement(BIEN)
    assert [l['annee'] for l in t['lignes']][0] == 2026
    assert sum(l['dotation_totale'] for l in t['lignes']) == 700_000
    assert t['resume']['valeur_amortissable_totale'] == 700_000 and t['sans_date'] == ['Ligne AM-SANS']

@pytest.mark.parametrize('cumul', [
    pytest.param(0, id='cumul_nul'),
    pytest.param(450_000, id='cumul_plancher_inferieur_au_plan_en_fin'),
    pytest.param(950_000, id='cumul_plancher_proche_de_la_valeur'),
])
def test_c4_tableau_et_calcul_ont_la_meme_somme_chaque_annee(db_test, cumul):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(1_000_000, 10, '2025-01-01', cumul=cumul)
    t = generer_tableau_amortissement(BIEN)
    assert t['lignes']
    for l in t['lignes']:
        assert l['dotation_totale'] == calculer_amortissements(BIEN, l['annee'])['total_dotation'], l['annee']
    ligne = {'valeur_origine': 1_000_000, 'duree_annees': 10, 'date_debut': '2025-01-01', 'cumul_amorti': cumul}
    attendu_2030 = max(cumul, 500_000)
    assert _cumul_reconstitue_avant_annee(ligne, 2030) == attendu_2030
    assert calculer_amortissements(BIEN, 2030)['details'][0]['cumul_avant'] == min(attendu_2030, 1_000_000)

def test_c4_valeurs_du_plancher_ecrites_a_la_main(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(1_000_000, 10, '2025-01-01', cumul=450_000)
    t = generer_tableau_amortissement(BIEN)
    par = {l['annee']: l for l in t['lignes']}
    assert par[2025]['cumul'] == 550_000 and par[2025]['valeur_nette_comptable'] == 450_000
    assert par[2026]['cumul'] == 550_000 and par[2029]['cumul'] == 550_000
    assert par[2030]['cumul'] == 600_000
    assert t['lignes'][-1]['annee'] == 2034 and t['lignes'][-1]['valeur_nette_comptable'] == 0
    assert calculer_amortissements(BIEN, 2025)['details'][0]['cumul_avant'] == 450_000
    assert calculer_amortissements(BIEN, 2030)['details'][0]['cumul_avant'] == 500_000

def test_c4_plancher_proche_de_la_valeur_borne_la_dotation_dans_le_tableau_et_le_calcul(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(1_000_000, 10, '2025-01-01', cumul=950_000)
    assert calculer_amortissements(BIEN, 2025)['total_dotation'] == 50_000
    t = generer_tableau_amortissement(BIEN)
    assert t['lignes'][0]['dotation_totale'] == 50_000 and t['lignes'][0]['valeur_nette_comptable'] == 0
    assert len(t['lignes']) == 1

@pytest.mark.parametrize('texte, attendu', [
    pytest.param('2025-06-15', date(2025, 6, 15), id='iso'),
    pytest.param(' 2025-06-15', date(2025, 6, 15), id='espace_en_tete'),
    pytest.param('2025-06-15  ', date(2025, 6, 15), id='espaces_en_fin'),
    pytest.param('2025-02-30', None, id='date_impossible'),
    pytest.param('2025-6-15', None, id='mois_sur_un_chiffre'),
    pytest.param('2025-06-5', None, id='jour_sur_un_chiffre'),
    pytest.param('2025', None, id='annee_seule'),
    pytest.param('20250615', None, id='compact'),
    pytest.param('15/06/2025', None, id='format_francais'),
    pytest.param('2025-06-15T10:00', None, id='avec_heure'),
    pytest.param('', None, id='vide'),
    pytest.param(None, None, id='nulle'),
])
def test_c5_date_de_service_est_iso_stricte(texte, attendu):
    assert _date_de_service(texte) == attendu

@pytest.mark.parametrize('fin', [
    pytest.param('2025-02-30', id='date_impossible'),
    pytest.param('2025-6-15', id='mois_sur_un_chiffre'),
])
def test_c5_travaux_termine_avec_date_invalide_est_a_verifier_jamais_le_1er_janvier(db_test, fin):
    _semer([], achat=10_000_000)
    _travaux('TRV-1', 'Rénovation', 1_000_000, fin, 10, debut='2025-01-10')
    ligne = _ligne_apercu()
    assert ligne['statut'] == 'à vérifier' and ligne['cause'] == 'date_fin'
    assert fin in ligne['message'] and 'AAAA-MM-JJ' in ligne['message']
    assert preparer_initialisation_amortissements(BIEN)['erreurs'] == []
    res = initialiser_amortissements_bien(BIEN)
    assert (res['crees'], res['categorie']) == (1, 'warning') and _lignes_travaux() == []

def test_c5_espaces_en_tete_de_la_date_de_fin_sont_toleres_et_la_date_enregistree_est_propre(db_test):
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, ' 2025-03-15 ', 10)
    ligne = _ligne_apercu()
    assert ligne['statut'] == 'à créer' and ligne['date_debut'] == '2025-03-15'
    assert '15/03/2025' in ligne['libelle']
    assert initialiser_amortissements_bien(BIEN)['crees'] == 1
    assert [l['date_debut'] for l in _lignes_travaux()] == ['2025-03-15']

def test_c5_date_de_fin_faite_d_espaces_est_une_date_absente_pas_une_date_invalide(db_test):
    _semer([], achat=10_000_000)
    _travaux('TRV-1', 'Rénovation', 1_000_000, '   ', 10)
    ligne = _ligne_apercu()
    assert ligne['statut'] == 'à vérifier' and 'sans date de fin' in ligne['message']
    assert 'invalide' not in ligne['message']

def test_c5_ligne_enregistree_et_fiche_avec_espaces_autour_de_la_date_sont_sans_ecart(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, '2025-03-15', 10)
    initialiser_amortissements_bien(BIEN)
    db.execute("UPDATE travaux SET date_fin=' 2025-03-15 ' WHERE id_travaux='TRV-1'")
    ligne = _ligne_apercu()
    assert ligne['statut'] == 'déjà existant' and 'message' not in ligne

@pytest.mark.parametrize('statut, attendu', [
    pytest.param(' Terminé', 'à créer', id='termine_espace_en_tete'),
    pytest.param('Terminé ', 'à créer', id='termine_espace_en_fin'),
    pytest.param('En cours ', PAS_EN_SERVICE, id='temoin_en_cours_avec_espace'),
])
def test_c5_statut_compare_apres_retrait_des_espaces(db_test, statut, attendu):
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, '2025-03-15', 10, statut=statut)
    assert _ligne_apercu()['statut'] == attendu

def test_c5_bati_avec_date_d_acquisition_non_stricte_bloque_comme_une_date_invalide(db_test):
    _semer([], achat=10_000_000)
    db.execute("UPDATE biens SET date_acquisition='2020-6-15' WHERE id_bien=?", (BIEN,))
    erreurs = preparer_initialisation_amortissements(BIEN)['erreurs']
    assert any('date de début valide' in e for e in erreurs)
    db.execute("UPDATE biens SET date_acquisition='2020-06-15' WHERE id_bien=?", (BIEN,))
    assert preparer_initialisation_amortissements(BIEN)['erreurs'] == []

def test_c5_tableau_sans_aucune_date_exploitable_n_invente_pas_d_annee_de_depart(db_test):
    """Documentation retirée de la version publique."""
    _semer([])
    _ligne(700_000, 7, '2025-6-15', id_amort='AM-SANS')
    assert generer_tableau_amortissement(BIEN)['lignes'] == []

def _fr(d):
    return d.strftime('%d/%m/%Y')

@pytest.mark.parametrize('jours, futur', [
    pytest.param(-30, False, id='passee'),
    pytest.param(0, False, id='aujourd_hui'),
    pytest.param(1, True, id='demain'),
    pytest.param(45, True, id='dans_45_jours'),
])
def test_c6_mise_en_service_future_creation_permise_avec_signalement(db_test, jours, futur):
    fin = date.today() + timedelta(days=jours)
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, fin.isoformat(), 10)
    ligne = _ligne_apercu()
    if futur:
        assert ligne['statut'] == f"à créer — mise en service future le {_fr(fin)}"
        assert _fr(fin) in ligne['message']
    else:
        assert ligne['statut'] == 'à créer' and 'message' not in ligne
    res = initialiser_amortissements_bien(BIEN)
    assert res['crees'] == 1 and res['categorie'] == 'success'
    assert [l['date_debut'] for l in _lignes_travaux()] == [fin.isoformat()]
    assert ('mise en service future' in res['message']) is futur

    assert calculer_amortissements(BIEN, fin.year - 1)['total_dotation'] == 0
    assert calculer_amortissements(BIEN, fin.year)['total_dotation'] > 0

def test_c6_ligne_future_deja_creee_n_est_pas_recreee(db_test):
    fin = date.today() + timedelta(days=45)
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, fin.isoformat(), 10)
    initialiser_amortissements_bien(BIEN)
    assert _ligne_apercu()['statut'] == 'déjà existant'
    assert initialiser_amortissements_bien(BIEN)['crees'] == 0 and len(_lignes_travaux()) == 1

@pytest.mark.parametrize('statut, fragment', [
    pytest.param('En cours', "travaux repassé en cours : vérifiez l'amortissement", id='en_cours'),
    pytest.param('Planifié', "travaux repassé en cours : vérifiez l'amortissement", id='planifie'),
    pytest.param('Annulé', "travaux annulé : vérifiez l'amortissement", id='annule'),
])
def test_c6_travaux_qui_n_est_plus_termine_est_signale_sans_suppression(db_test, statut, fragment):
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, '2025-03-15', 10)
    initialiser_amortissements_bien(BIEN)
    db.execute("UPDATE travaux SET statut=? WHERE id_travaux='TRV-1'", (statut,))
    ligne = _ligne_apercu()
    assert ligne['statut'] == 'déjà existant' and fragment in ligne['message']
    res = initialiser_amortissements_bien(BIEN)
    assert res['crees'] == 0 and len(_lignes_travaux()) == 1
    assert calculer_amortissements(BIEN, 2026)['total_dotation'] == 100_000

def test_c6_temoin_travaux_toujours_termine_sans_signalement(db_test):
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, '2025-03-15', 10)
    initialiser_amortissements_bien(BIEN)
    ligne = _ligne_apercu()
    assert ligne['statut'] == 'déjà existant' and 'message' not in ligne

def test_c6_travaux_termine_dont_la_date_de_fin_devient_invalide_est_signale_pas_supprime(db_test):
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, '2025-03-15', 10)
    initialiser_amortissements_bien(BIEN)
    db.execute("UPDATE travaux SET date_fin='2025-02-30' WHERE id_travaux='TRV-1'")
    ligne = _ligne_apercu()
    assert 'absente ou invalide' in ligne['message'] and 'repassé en cours' not in ligne['message']
    assert len(_lignes_travaux()) == 1

def test_c7_seulement_des_travaux_pas_en_service_message_de_categorie_info(db_test):
    _semer([])
    _travaux('TRV-1', 'Rénovation', 1_000_000, '', 10, statut='Planifié')
    res = initialiser_amortissements_bien(BIEN)
    assert res['crees'] == 0 and res['a_verifier'] == 0
    assert 'pas encore en service' in res['message']
    assert res['categorie'] == 'info'

def test_c7_temoins_success_si_creation_warning_si_a_verifier(db_test):
    _semer([], achat=10_000_000)
    _travaux('TRV-1', 'Rénovation', 1_000_000, '', 10, statut='Planifié')
    res = initialiser_amortissements_bien(BIEN)
    assert res['crees'] == 1 and res['categorie'] == 'success'
    _travaux('TRV-2', 'Toiture', 500_000, '', 10, statut='Terminé')
    res = initialiser_amortissements_bien(BIEN)
    assert res['a_verifier'] == 1 and res['categorie'] == 'warning'
