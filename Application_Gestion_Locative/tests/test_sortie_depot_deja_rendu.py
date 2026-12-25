"""Documentation retirée de la version publique."""
import html
import re

import pytest
from bs4 import BeautifulSoup

from db.loyers import generer_flux_mensuels
from tests.test_bilan_retrouvable import _toute_la_base
from tests.test_ca1_1_quittances_ventilation import moteur_pdf  # noqa: F401
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire
from tests.test_v11_solde_depot_rendu import SOLDE, _dit

DEPOT, SORTIE, BILAN = f'/dg/{LOC}', f'/locataires/{LOC}/sortie', f'/locataires/{LOC}/sortie/bilan'
LIGNES = "SELECT statut, montant_restitue, date_restitution FROM restitutions_dg ORDER BY rowid"
RENDU = {'statut': 'Restitué', 'montant_restitue': 64000, 'date_restitution': '2026-02-20'}
REFUS = ("Sortie non enregistrée : le dépôt est déjà noté « Restitué », 640,00 € rendus le 20/02/2026. Pour finir ici, mettez 800,00 € de "
         "dépôt, 160,00 € de retenues au total, le statut « Restitué » et la date de restitution 20/02/2026. Pour corriger la somme "
         "rendue, passez d'abord par la page du dépôt de garantie.")
A_SAISIR = dict(date_sortie='2026-01-31', exception_edl_sortie='1', exception_edl_note='Essai')

def _plat(page):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<(style|script).*?</\1>|<[^>]+>', ' ', page, flags=re.S)))

def _dossier(db_test):
    _locataire(db_test, loyer=80000, charges=10000, depot=80000)
    generer_flux_mensuels('2026-01')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=90000, date_encaissement='2026-01-05'")

def _noter_le_depot(app_test, **changes):
    champs = {'montant_dg': '800.00', 'retenue_loyers': '0', 'retenue_degradations': '0', 'retenue_nettoyage': '0', 'retenue_autres': '160.00',
              'motif_deductions': 'Motif fictif', 'statut': 'Restitué', 'date_remise_cles': '2026-01-31', 'date_restitution': '2026-02-20'}
    app_test.post(DEPOT, data={**champs, **changes})

def _champs(page):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(page.get_data(as_text=True), 'html.parser')
    return _lire_formulaire(soupe.find(attrs={'name': 'statut_dg'}).find_parent('form'))

def _lire_formulaire(form):
    champs = {}
    for c in form.find_all(['input', 'textarea', 'select']):
        if not c.get('name') or (c.get('type') == 'checkbox' and not c.has_attr('checked')):
            continue
        if c.name == 'select':
            choix = c.find('option', selected=True) or c.find('option')
            champs[c['name']] = choix.get('value', '')
        else:
            champs[c['name']] = c.get_text() if c.name == 'textarea' else c.get('value', 'on' if c.get('type') == 'checkbox' else '')
    return champs

def _bloc(page):
    bloc = BeautifulSoup(page.get_data(as_text=True), 'html.parser').find(attrs={'data-testid': 'depot-deja-rendu'})
    return re.sub(r'\s+', ' ', bloc.get_text(' ')).strip() if bloc else None

def _lettre(app_test):
    reponse = app_test.get(f'{DEPOT}/lettre')
    assert reponse.status_code == 200
    return _plat(reponse.get_data(as_text=True))

def _statut_locataire(db_test):
    return _lire(db_test, "SELECT statut_locataire FROM locataires")[0]['statut_locataire']

def test_l_ecran_reprend_ce_qui_est_note(app_test, db_test):
    _dossier(db_test)
    _noter_le_depot(app_test)

    page = app_test.get(SORTIE)

    champs = _champs(page)
    assert {n: champs[n] for n in ('dg_montant', 'dg_loyers', 'dg_degradations', 'dg_nettoyage', 'dg_autres')} == {
        'dg_montant': '800.00', 'dg_loyers': '0.00', 'dg_degradations': '0.00', 'dg_nettoyage': '0.00', 'dg_autres': '160.00'}
    assert (champs['statut_dg'], champs['date_restitution'], champs['remise_cles']) == ('Restitué', '2026-02-20', '2026-01-31')
    assert _bloc(page) == ('Dépôt déjà noté « Restitué » : 640,00 € rendus le 20/02/2026. Gardez les retenues, le statut et la date '
                           'enregistrés. Pour les corriger, passez d\'abord par la page du dépôt de garantie.')

def test_sans_solde_calcule_l_ecran_reprend_encore_le_statut_la_date_et_les_cles(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    _noter_le_depot(app_test)

    def panne(*_a, **_k):
        raise RuntimeError('panne fictive')
    monkeypatch.setattr('routes.locataires.calculer_solde_tout_compte', panne)

    champs = _champs(app_test.get(SORTIE))

    assert (champs['statut_dg'], champs['date_restitution'], champs['remise_cles']) == ('Restitué', '2026-02-20', '2026-01-31')

@pytest.mark.parametrize('note', [
    {},
    {'retenue_autres': '0', 'motif_deductions': ''},
    {'presence_degradations': '1', 'date_restitution': '2026-03-20'},
], ids=['une_partie_gardee', 'tout_rendu', 'deux_mois'])
def test_la_sortie_telle_que_proposee_ne_reannonce_rien(app_test, db_test, moteur_pdf, note):  # noqa: F811
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    _noter_le_depot(app_test, **note)
    avant, ligne = _lettre(app_test), _lire(db_test, LIGNES)
    assert 'Majoration' not in avant and len(ligne) == 1

    reponse = app_test.post(SORTIE, data={**_champs(app_test.get(SORTIE)), **A_SAISIR})

    assert reponse.headers['Location'] == BILAN and _statut_locataire(db_test) == 'Sorti'
    assert _lire(db_test, LIGNES) == ligne * 2
    assert _lettre(app_test) == avant
    assert app_test.get(f'{BILAN}/pdf').status_code == 200
    for texte in (_plat(app_test.get(BILAN).get_data(as_text=True)), _plat(moteur_pdf[-1])):
        assert _dit(texte) == (SOLDE, '') and 'Majoration' not in texte

@pytest.mark.parametrize('change', [
    {'statut_dg': 'En cours'}, {'statut_dg': 'En cours', 'date_restitution': ''}, {'statut_dg': 'Litige'}, {'dg_autres': '0'},
    {'date_restitution': '2026-02-25'},
], ids=['en_cours', 'en_cours_sans_date', 'litige', 'autre_somme', 'autre_date'])
def test_refus_rien_n_est_ecrit_la_saisie_reste_et_le_geste_dit_finit_la_sortie(app_test, db_test, change):
    _dossier(db_test)
    _noter_le_depot(app_test)
    envoi = {**_champs(app_test.get(SORTIE)), **A_SAISIR, 'notes_edl': 'Note tapée', **change}
    avant = _toute_la_base(db_test)

    page = app_test.post(SORTIE, data=envoi)

    assert page.status_code == 200 and _toute_la_base(db_test) == avant
    texte = _plat(page.get_data(as_text=True))
    assert REFUS in texte and "ancien séjour" not in texte
    garde = _champs(page)
    a_l_ecran = {n: v for n, v in envoi.items() if n not in ('exception_edl_sortie', 'statut_dg', 'csrf_token')}
    assert {n: garde.get(n) for n in a_l_ecran} == a_l_ecran
    assert _bloc(page).startswith('Dépôt déjà noté « Restitué » : 640,00 € rendus le 20/02/2026.')

    garde.update(exception_edl_sortie='1', dg_montant='800.00', dg_autres='160.00', statut_dg='Restitué', date_restitution='2026-02-20')
    assert app_test.post(SORTIE, data=garde).headers['Location'] == BILAN
    assert _lire(db_test, LIGNES) == [RENDU, RENDU] and _statut_locataire(db_test) == 'Sorti'

def test_deduction_sans_detail_le_refus_dit_le_total_et_la_sortie_la_detaille(app_test, db_test):
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    app_test.post(DEPOT, data={'montant_dg': '800.00', 'deductions': '150.00', 'motif_deductions': 'Motif fictif', 'statut': 'Restitué',
                               'date_remise_cles': '2026-01-31', 'date_restitution': '2026-02-20'})
    envoi = {**_champs(app_test.get(SORTIE)), **A_SAISIR}

    page = app_test.post(SORTIE, data=envoi)

    assert '650,00 € rendus le 20/02/2026. Pour finir ici, mettez 800,00 € de dépôt, 150,00 € de retenues au total' in _plat(
        page.get_data(as_text=True))
    assert _statut_locataire(db_test) == 'Actif' and len(_lire(db_test, LIGNES)) == 1
    assert app_test.post(SORTIE, data={**envoi, 'dg_autres': '150.00'}).headers['Location'] == BILAN
    assert 'Motif fictif' in _lettre(app_test) and _lire(db_test, LIGNES)[-1]['montant_restitue'] == 65000

def test_somme_enregistree_illisible_la_sortie_renvoie_a_la_page_du_depot(app_test, db_test):
    _dossier(db_test)
    _noter_le_depot(app_test)
    envoi = {**_champs(app_test.get(SORTIE)), **A_SAISIR}
    _executer(db_test, "UPDATE restitutions_dg SET montant_dg = 'abc'")

    page = app_test.post(SORTIE, data=envoi)

    assert ("Sortie non enregistrée : le dépôt est déjà noté « Restitué », mais une de ses sommes n'est pas lisible. Corrigez-la d'abord "
            "sur la page du dépôt de garantie.") in _plat(page.get_data(as_text=True))
    assert _statut_locataire(db_test) == 'Actif' and len(_lire(db_test, LIGNES)) == 1
    assert _bloc(page).startswith('Dépôt déjà noté « Restitué ». Gardez les retenues')

def test_ecran_ouvert_avant_que_le_depot_soit_note_la_lettre_reste_la_meme(app_test, db_test):
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    ancien = {**_champs(app_test.get(SORTIE)), **A_SAISIR, 'remise_cles': '2026-01-31'}
    _noter_le_depot(app_test, presence_degradations='1', date_restitution='2026-03-20')
    avant = _lettre(app_test)
    assert 'Motif fictif' in avant and 'Majoration' not in avant

    assert '640,00 € rendus le 20/03/2026' in _plat(app_test.post(SORTIE, data=ancien).get_data(as_text=True))
    assert _statut_locataire(db_test) == 'Actif' and len(_lire(db_test, LIGNES)) == 1
    geste = {**ancien, 'dg_autres': '160.00', 'statut_dg': 'Restitué', 'date_restitution': '2026-03-20'}

    assert app_test.post(SORTIE, data=geste).headers['Location'] == BILAN
    assert _lettre(app_test) == avant

def test_le_meme_envoi_deux_fois_reste_un_simple_rejeu(app_test, db_test):
    _dossier(db_test)
    _noter_le_depot(app_test, presence_degradations='1')
    envoi = {**_champs(app_test.get(SORTIE)), **A_SAISIR}

    for _ in range(2):
        reponse = app_test.post(SORTIE, data=envoi)
        assert (reponse.status_code, reponse.headers['Location']) == (302, BILAN)

    assert _lire(db_test, LIGNES) == [RENDU, RENDU]

def _formulaire_du_depot(app_test):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(app_test.get(DEPOT).get_data(as_text=True), 'html.parser')
    return _lire_formulaire(soupe.find(attrs={'name': 'montant_dg'}).find_parent('form'))

@pytest.mark.parametrize('depot_du_retour', [80000, 90000], ids=['meme_depot', 'autre_depot'])
def test_revenu_ancien_depot_sans_remise_des_cles_le_geste_dit_mene_a_la_nouvelle_sortie(app_test, db_test, depot_du_retour):
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    _noter_le_depot(app_test, date_remise_cles='2024-10-31', date_restitution='2024-11-20')
    _executer(db_test, "UPDATE restitutions_dg SET date_remise_cles = ''")
    _executer(db_test, "UPDATE locataires SET depot_garantie = ?", (depot_du_retour,))
    refus = app_test.post(SORTIE, data={**_champs(app_test.get(SORTIE)), **A_SAISIR, 'statut_dg': 'En cours', 'remise_cles': '2026-01-31'})
    assert "Si ce dépôt est celui d'un ancien séjour, notez-y seulement la date de remise des clés de ce séjour." in _plat(
        refus.get_data(as_text=True))
    assert _statut_locataire(db_test) == 'Actif' and len(_lire(db_test, LIGNES)) == 1

    ouvert = _formulaire_du_depot(app_test)
    assert ouvert['date_remise_cles'] == ''
    app_test.post(DEPOT, data={**ouvert, 'date_remise_cles': '2024-10-31'})

    lignes = _lire(db_test, "SELECT statut, montant_dg, montant_restitue, date_restitution, date_remise_cles FROM restitutions_dg ORDER BY rowid")
    assert len(lignes) == 2 and list(lignes[-1].values()) == ['Restitué', 80000, 64000, '2024-11-20', '2024-10-31']
    page = app_test.get(f'{SORTIE}?date_sortie=2026-01-31')
    champs = _champs(page)
    assert _bloc(page) is None and (champs['statut_dg'], champs['date_restitution'], champs['dg_autres']) == ('En cours', '', '0.00')
    assert champs['dg_montant'] == f'{depot_du_retour / 100:.2f}'
    assert app_test.post(SORTIE, data={**champs, **A_SAISIR, 'remise_cles': '2026-01-31'}).headers['Location'] == BILAN
    derniere = _lire(db_test, LIGNES)[-1]
    assert (derniere['statut'], derniere['montant_restitue']) == ('En cours', depot_du_retour)

@pytest.mark.parametrize('cas', ['En cours', 'Litige', 'absent', 'ancien_sejour'])
def test_ailleurs_rien_ne_change(app_test, db_test, cas):
    _dossier(db_test)
    if cas == 'ancien_sejour':
        _noter_le_depot(app_test, date_remise_cles='2024-10-31', date_restitution='2024-11-20')
    elif cas != 'absent':
        _noter_le_depot(app_test, statut=cas)
    page = app_test.get(f'{SORTIE}?date_sortie=2026-01-31')
    champs = _champs(page)
    assert _bloc(page) is None and 'motif_note' not in champs and 'presence_notee' not in champs
    assert (champs['statut_dg'], champs['date_restitution']) == ('En cours', '')

    reponse = app_test.post(SORTIE, data={**champs, **A_SAISIR, 'remise_cles': '2026-01-31', 'dg_autres': '160.00'})

    assert reponse.headers['Location'] == BILAN and _statut_locataire(db_test) == 'Sorti'
    derniere = _lire(db_test, LIGNES)[-1]
    assert (derniere['statut'], derniere['montant_restitue']) == ('En cours', 64000)
