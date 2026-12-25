"""Documentation retirée de la version publique."""
from datetime import date

import pytest
from bs4 import BeautifulSoup

import db.frais_avances as frais
from db.core import get_db_context
from db.fiscal.synthese_2044 import get_synthese_2044
from db.loyers import ajouter_paiement_detail, generer_flux_mensuels
from db.operations import tenter_rapprochement_auto
from db.ventilation_loyers import appel_propre_flux
from helpers import montant_fr
from tests.test_chasse2_sortie import LOC, _executer, _lire
from tests.test_frais_avances import DEP, _demander, _depense
from tests.test_frais_avances import _semer as _semer_frais
from tests.test_v11_regul_payee_banque import BANQUE, REG, SOC, _cliquer, _dossier, _etat, _ligne
from tests.test_v11_regul_payee_partage import _partager, _semer

AVRIL, MAI, JUIN = '2026-04', '2026-05', '2026-06'
OCTOBRE, NOVEMBRE = '2026-10', '2026-11'
LOYER, COMPLEMENT = 73237, 4800
LIBRE = ('Non rapproché', None, '', '')
NOTE = 'sont déjà notés payés'
GESTE_REGUL = ('48,00 € sont déjà notés payés sur sa régularisation de 2025. Retirez ce paiement, et cliquez sur « Régularisation » '
               'sur cette ligne pour partager le virement.')
GESTE_FRAIS = ('45,30 € sont déjà notés payés pour le frais avancé « Bip de garage ». Sur la page de ce frais, cliquez sur '
               '« Annuler ce paiement », et cliquez sur « Frais avancé » sur cette ligne pour partager le virement.')
A_PART = " S'ils ont été payés à part, reliez-les d'abord à leur propre ligne du relevé."
RIEN = A_PART + " Rien n'a été modifié."

@pytest.fixture(autouse=True)
def _jour_fige(monkeypatch):
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2026, 10, 15))

def _espaces(texte):
    return ' '.join(str(texte).split())

def _flux(db, mois):
    (flux,) = _lire(db, 'SELECT * FROM flux_financiers WHERE mois_facturation = ?', (mois,))
    return flux

def _noter_regul(client, centimes=COMPLEMENT, jour='2026-05-07', moyen='Virement'):
    from db.regularisation_paiements import reste_a_payer
    client.post(f'/regularisation/{REG}/paiement', data={
        'montant': f'{centimes / 100:.2f}', 'date_paiement': jour, 'moyen': moyen, 'notes': '',
        'reste_affiche': str(reste_a_payer(REG)['reste'])})

def _payes_a_part(db):
    return [(p['montant'], p['id_ligne_bancaire'] or '') for p in _lire(
        db, "SELECT montant, id_ligne_bancaire FROM regularisation_paiements WHERE date_annulation = '' ORDER BY id")]

def _regul(client, db, *, mois=(MAI,), moyen='Virement', jour='2026-05-07', virement=LOYER + COMPLEMENT):
    _semer(db, mois=mois)
    _executer(db, "UPDATE societes SET regime_fiscal = 'IR', forme_juridique = 'SCI'")
    _noter_regul(client, jour=jour, moyen=moyen)
    assert _payes_a_part(db) == [(COMPLEMENT, '')]
    _ligne(db, virement, jour='2026-05-06')

def _noter_frais(client, db, rang=0, jour='2026-10-06', moyen='Virement'):
    ligne = _lire(db, 'SELECT * FROM frais_avances ORDER BY id')[rang]
    client.post(f"/depenses/{ligne['id_depense']}/frais/{ligne['id']}/paiement", data={'date_paiement': jour, 'moyen': moyen})
    assert _lire(db, 'SELECT * FROM frais_avances ORDER BY id')[rang]['date_paiement'] == jour

def _frais(client, db, moyen='Virement', virement=70330):
    _semer_frais(db)
    _demander(client)
    _noter_frais(client, db, moyen=moyen)
    _ligne(db, virement, jour='2026-10-05')

def _decision(client, db, mois):
    """Documentation retirée de la version publique."""
    return client.get('/rapprochement/L1/suggestions', query_string={'id_transaction': _flux(db, mois)['id_transaction']}).get_json()

def _refus(client, db, mois):
    """Documentation retirée de la version publique."""
    avant = _lire(db, 'SELECT * FROM flux_financiers ORDER BY 1'), _lire(db, 'SELECT * FROM flux_paiements_details ORDER BY 1')
    phrase = _espaces(_decision(client, db, mois)['refus'])
    for choix in ('', 'autre', 'deja_saisi'):
        reponse = client.post('/rapprochement/L1/matcher', follow_redirects=True,
                              data={'id_transaction': _flux(db, mois)['id_transaction'], 'choix': choix})
        assert phrase in _espaces(BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').get_text(' '))
    assert _etat(db) == LIBRE
    assert (_lire(db, 'SELECT * FROM flux_financiers ORDER BY 1'),
            _lire(db, 'SELECT * FROM flux_paiements_details ORDER BY 1')) == avant
    return phrase

def _retirer_la_regul(client, db):
    (paiement,) = _lire(db, "SELECT id FROM regularisation_paiements WHERE date_annulation = ''")
    client.post(f"/regularisation/{REG}/paiement/{paiement['id']}/annuler")

def _partager_le_frais(client, db):
    """Documentation retirée de la version publique."""
    (ligne,) = _lire(db, 'SELECT * FROM frais_avances')
    client.post(f"/depenses/{DEP}/frais/{ligne['id']}/paiement/annuler")
    page = BeautifulSoup(client.get('/rapprochement/L1/frais').get_data(as_text=True), 'html.parser')
    (formulaire,) = [f for f in page.find_all('form') if f.find('input', attrs={'value': 'partager'})]
    client.post('/rapprochement/L1/frais', data={c['name']: c.get('value', '') for c in formulaire.find_all('input')})

def _une_seule_fois(db, mois, suivant, loyer, ligne_211):
    """Documentation retirée de la version publique."""
    paye = _flux(db, mois)
    assert (paye['total_encaisse_reel'], paye['statut_paiement'], paye['rapproche']) == (loyer, 'Soldé', 1)
    assert [d['montant_paye'] for d in _lire(db, 'SELECT montant_paye FROM flux_paiements_details')] == [loyer]
    assert _etat(db)[0] == 'Rapproché'
    generer_flux_mensuels(suivant)
    assert (_flux(db, suivant)['total_appele'], _flux(db, suivant)['report_mois_precedent'] or 0) == (loyer, 0)
    assert get_synthese_2044(SOC, 2026)['lignes']['211']['montant'] == ligne_211

def _noter_le_loyer(client, db, mois, comment, montant, jour):
    idt = _flux(db, mois)['id_transaction']
    if comment == 'marquer_paye':
        client.post(f'/flux/{idt}/marquer_paye', data={'date_encaissement': jour})
    elif comment == 'a_la_main':
        ajouter_paiement_detail(idt, jour, montant, mode='Virement bancaire')

@pytest.mark.parametrize('comment', ['marquer_paye', 'a_la_main', 'pas_note'])
def test_regularisation_notee_puis_un_virement_avec_le_loyer(app_test, db_test, comment):
    _regul(app_test, db_test)
    _noter_le_loyer(app_test, db_test, MAI, comment, LOYER, '2026-05-05')

    assert _refus(app_test, db_test, MAI) == GESTE_REGUL + RIEN

    _retirer_la_regul(app_test, db_test)
    _partager(app_test)

    assert _payes_a_part(db_test) == [(COMPLEMENT, 'L1')]
    _une_seule_fois(db_test, MAI, JUIN, LOYER, 63237)

@pytest.mark.parametrize('comment', ['marquer_paye', 'a_la_main', 'pas_note'])
def test_frais_note_puis_un_virement_avec_le_loyer(app_test, db_test, comment):
    _frais(app_test, db_test)
    _noter_le_loyer(app_test, db_test, OCTOBRE, comment, 65800, '2026-10-05')

    assert _refus(app_test, db_test, OCTOBRE) == GESTE_FRAIS + RIEN

    _partager_le_frais(app_test, db_test)

    (ligne,) = _lire(db_test, 'SELECT * FROM frais_avances')
    assert (ligne['date_paiement'], ligne['id_ligne_bancaire']) == ('2026-10-05', 'L1')
    _une_seule_fois(db_test, OCTOBRE, NOVEMBRE, 65800, 61100)

def test_la_ligne_laissee_libre_ne_change_rien(app_test, db_test):
    _regul(app_test, db_test)
    _noter_le_loyer(app_test, db_test, MAI, 'a_la_main', LOYER, '2026-05-05')
    generer_flux_mensuels(JUIN)
    with get_db_context(commit=True) as conn:
        tenter_rapprochement_auto(conn, SOC)

    assert _etat(db_test) == LIBRE
    assert (_flux(db_test, JUIN)['total_appele'], _flux(db_test, JUIN)['report_mois_precedent'] or 0) == (LOYER, 0)
    assert get_synthese_2044(SOC, 2026)['lignes']['211']['montant'] == 63237

def test_le_loyer_tape_au_montant_du_virement_revient_d_abord_a_son_montant(app_test, db_test):
    _regul(app_test, db_test)
    idt = _flux(db_test, MAI)['id_transaction']
    ajouter_paiement_detail(idt, '2026-05-06', LOYER + COMPLEMENT, mode='Virement bancaire', autoriser_trop_percu=True)

    assert _refus(app_test, db_test, MAI) == (
        '48,00 € sont déjà notés payés sur sa régularisation de 2025. Remettez d\'abord le loyer de mai 2026 à 732,37 € dans '
        '« Détail paiements ». Puis retirez ce paiement, et cliquez sur « Régularisation » sur cette ligne pour partager le '
        'virement.' + RIEN)

    (detail,) = _lire(db_test, 'SELECT id FROM flux_paiements_details')
    app_test.post(f"/flux/{idt}/paiement/{detail['id']}/corriger", data={'montant': '732.37', 'date_paiement': '2026-05-06'})
    assert _flux(db_test, MAI)['total_encaisse_reel'] == LOYER
    _retirer_la_regul(app_test, db_test)
    _partager(app_test)
    assert _payes_a_part(db_test) == [(COMPLEMENT, 'L1')]
    _une_seule_fois(db_test, MAI, JUIN, LOYER, 63237)

def test_l_import_ne_relie_pas_seul_le_loyer_tape_au_montant_du_virement(app_test, db_test):
    _regul(app_test, db_test)
    ajouter_paiement_detail(_flux(db_test, MAI)['id_transaction'], '2026-05-06', LOYER + COMPLEMENT, mode='Virement bancaire',
                            autoriser_trop_percu=True)
    with get_db_context(commit=True) as conn:
        rapport = tenter_rapprochement_auto(conn, SOC)

    assert _etat(db_test) == LIBRE and _flux(db_test, MAI)['rapproche'] == 0
    (remarque,) = [_espaces(r['remarque']) for r in rapport['lignes_date_non_reprise']]
    assert remarque.startswith("Ligne bancaire du 06/05/2026 (780,37 €) NON rapprochée. Fictif Martin : 48,00 € sont déjà notés")
    assert "Remettez d'abord le loyer de mai 2026 à 732,37 €" in remarque

@pytest.mark.parametrize('choisi', [AVRIL, MAI])
def test_un_mois_ancien_impaye_ne_cache_pas_la_somme_deja_notee(app_test, db_test, choisi):
    _regul(app_test, db_test, mois=(AVRIL, MAI))

    assert _refus(app_test, db_test, choisi) == GESTE_REGUL + RIEN

def test_regularisation_et_frais_ensemble_la_ligne_reste_libre(app_test, db_test):
    _semer_frais(db_test)
    _demander(app_test)
    _noter_frais(app_test, db_test)
    _dossier(db_test, COMPLEMENT)
    _noter_regul(app_test, jour='2026-10-07')
    _ligne(db_test, 65800 + 4530 + COMPLEMENT, jour='2026-10-05')

    assert _refus(app_test, db_test, OCTOBRE) == (
        '93,30 € sont déjà notés payés : frais avancé « Bip de garage » (45,30 €), régularisation de 2025 (48,00 €). Ne reliez pas '
        "cette ligne : notez seulement 658,00 € sur le loyer d'octobre 2026, à la date de la banque." + RIEN)

    ajouter_paiement_detail(_flux(db_test, OCTOBRE)['id_transaction'], '2026-10-05', 65800, mode='Virement bancaire')
    assert _refus(app_test, db_test, OCTOBRE).endswith('Ne reliez pas cette ligne : le loyer est noté à part.' + RIEN)
    assert get_synthese_2044(SOC, 2026)['lignes']['211']['montant'] == 61100

def test_deux_paiements_du_meme_dossier_se_retirent_tous_les_deux(app_test, db_test):
    _semer(db_test)
    _noter_regul(app_test, 2000, '2026-05-06')
    _noter_regul(app_test, 2800, '2026-05-07')
    _ligne(db_test, LOYER + COMPLEMENT, jour='2026-05-06')

    assert '48,00 € sont déjà notés payés sur sa régularisation de 2025. Retirez ces paiements, et' in _refus(app_test, db_test, MAI)

def test_une_partie_seulement_du_complement_n_a_pas_de_partage(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _noter_regul(app_test, 2000)
    _ligne(db_test, LOYER + 2000, jour='2026-05-06')

    assert _refus(app_test, db_test, MAI) == (
        '20,00 € sont déjà notés payés sur sa régularisation de 2025. Ne reliez pas cette ligne : notez seulement 732,37 € sur le '
        'loyer de mai 2026, à la date de la banque.' + RIEN)

def test_deux_frais_notes_se_partagent_ensemble(app_test, db_test):
    _semer_frais(db_test)
    _demander(app_test)
    _depense(db_test, 'dep_cle', 1200)
    _demander(app_test, 'dep_cle', nature='Double de clé')
    _noter_frais(app_test, db_test, 0)
    _noter_frais(app_test, db_test, 1)
    _ligne(db_test, 65800 + 5730, jour='2026-10-05')

    phrase = _refus(app_test, db_test, OCTOBRE)
    assert '« Bip de garage » (45,30 €)' in phrase and '« Double de clé » (12,00 €)' in phrase
    assert 'Sur la page de chaque frais, cliquez sur « Annuler ce paiement »' in phrase

def test_le_reste_d_un_loyer_plus_la_somme_deja_notee(app_test, db_test):
    _regul(app_test, db_test, virement=43237 + COMPLEMENT)
    ajouter_paiement_detail(_flux(db_test, MAI)['id_transaction'], '2026-05-02', 30000, mode='Chèque')

    assert _refus(app_test, db_test, MAI) == (
        '48,00 € sont déjà notés payés sur sa régularisation de 2025. Ne reliez pas cette ligne : notez seulement 432,37 € sur le '
        'loyer de mai 2026, à la date de la banque.' + RIEN)

def test_la_page_des_releves_et_la_fenetre_disent_pourquoi(app_test, db_test):
    _regul(app_test, db_test)
    assert app_test.get('/rapprochement/L1/suggestions').get_json() == []

    page = BeautifulSoup(app_test.get(BANQUE).get_data(as_text=True), 'html.parser')
    dit = 'Fictif Martin : ' + GESTE_REGUL + A_PART
    assert _espaces(page.find(attrs={'data-testid': 'avertissement-deja-note'}).get_text(' ')) == dit
    rang = page.find('button', attrs={'data-id': 'L1'}).find_parent('tr')
    assert dit in _espaces(rang.find('template', class_='avis-frais'))

    _retirer_la_regul(app_test, db_test)
    page = BeautifulSoup(app_test.get(BANQUE).get_data(as_text=True), 'html.parser')
    assert page.find(attrs={'data-testid': 'avertissement-deja-note'}) is None
    assert page.find(attrs={'data-testid': 'bouton-regul-banque'}) is not None

def test_la_regularisation_reliee_a_sa_propre_ligne_le_virement_entier_est_accepte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _regul(app_test, db_test, moyen='Chèque')
    _noter_le_loyer(app_test, db_test, MAI, 'marquer_paye', LOYER, '2026-05-05')
    assert _refus(app_test, db_test, MAI) == GESTE_REGUL + RIEN
    _ligne(db_test, COMPLEMENT, jour='2026-05-07', id_ligne='L2')

    _cliquer(app_test, 'relier', 'L2')

    assert _payes_a_part(db_test) == [(COMPLEMENT, 'L2')] and _etat(db_test, 'L2')[0] == 'Rapproché'
    (proposition,) = _decision(app_test, db_test, MAI)['propositions']
    assert (proposition['mode'], proposition['trop_percu']) == ('remplace', COMPLEMENT)
    app_test.post('/rapprochement/L1/matcher', data={'id_transaction': _flux(db_test, MAI)['id_transaction'], 'choix': 'deja_saisi'})
    assert (_flux(db_test, MAI)['total_encaisse_reel'], _etat(db_test)[0]) == (LOYER + COMPLEMENT, 'Rapproché')

def test_le_frais_relie_a_sa_propre_ligne_le_virement_entier_est_accepte(app_test, db_test):
    _frais(app_test, db_test)
    _noter_le_loyer(app_test, db_test, OCTOBRE, 'marquer_paye', 65800, '2026-10-05')
    assert _refus(app_test, db_test, OCTOBRE) == GESTE_FRAIS + RIEN
    _ligne(db_test, 4530, jour='2026-10-06', id_ligne='L2')
    (ligne,) = _lire(db_test, 'SELECT id FROM frais_avances')

    app_test.post('/rapprochement/L2/frais', data={'geste': 'relier', 'ids': str(ligne['id'])})

    assert _etat(db_test, 'L2')[0] == 'Rapproché'
    (proposition,) = _decision(app_test, db_test, OCTOBRE)['propositions']
    assert (proposition['mode'], proposition['trop_percu']) == ('remplace', 4530)

def _texte_de_la_decision(client, db, mois):
    return _espaces(str(_decision(client, db, mois)))

@pytest.mark.parametrize('moyen, refuse', [('Espèces', False), ('Chèque', True), ('Virement', True)])
def test_des_especes_ne_sont_jamais_un_credit_en_banque(app_test, db_test, moyen, refuse):
    _regul(app_test, db_test, moyen=moyen)
    assert (NOTE in _texte_de_la_decision(app_test, db_test, MAI)) is refuse

@pytest.mark.parametrize('moyen, refuse', [('Espèces', False), (frais.MOYEN_DEPOT, False), ('Virement', True), ('Chèque', True),
                                           ('Prélèvement', True), ('', True)])
def test_le_moyen_du_frais(app_test, db_test, moyen, refuse):
    _semer_frais(db_test)
    _demander(app_test)
    _executer(db_test, "UPDATE frais_avances SET date_paiement = '2026-10-06', moyen = ?", (moyen,))
    _ligne(db_test, 70330, jour='2026-10-05')
    assert (NOTE in _texte_de_la_decision(app_test, db_test, OCTOBRE)) is refuse

@pytest.mark.parametrize('jour, refuse', [('2026-06-06', True), ('2026-06-07', False), ('2026-04-05', True), ('2026-04-04', False)],
                         ids=['31_jours_apres', '32_jours_apres', '31_jours_avant', '32_jours_avant'])
def test_la_date_du_paiement_note(app_test, db_test, jour, refuse):
    _regul(app_test, db_test, jour=jour)
    assert (NOTE in _texte_de_la_decision(app_test, db_test, MAI)) is refuse

@pytest.mark.parametrize('centimes, jour, moyen', [
    (COMPLEMENT, '2026-05-04', 'Espèces'), (COMPLEMENT, '2026-04-04', 'Virement'),
], ids=['especes', '32_jours_avant'])
def test_un_autre_paiement_note_laisse_la_decision_entiere_telle_quelle(app_test, db_test, centimes, jour, moyen):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _noter_le_loyer(app_test, db_test, MAI, 'marquer_paye', LOYER, '2026-05-05')
    _ligne(db_test, LOYER + COMPLEMENT, jour='2026-05-06')
    sans = _decision(app_test, db_test, MAI)
    assert 'propositions' in sans

    _noter_regul(app_test, centimes, jour, moyen)

    assert _payes_a_part(db_test) == [(centimes, '')]
    assert _decision(app_test, db_test, MAI) == sans

def test_un_paiement_deja_relie_a_la_banque_ne_compte_pas(app_test, db_test):
    _regul(app_test, db_test)
    _executer(db_test, "UPDATE regularisation_paiements SET id_ligne_bancaire = 'L9'")
    assert NOTE not in _texte_de_la_decision(app_test, db_test, MAI)

@pytest.mark.parametrize('virement', [LOYER + COMPLEMENT - 1, LOYER + COMPLEMENT + 1])
def test_un_centime_d_ecart_aucun_partage_promis_et_la_page_se_tait(app_test, db_test, virement):
    _regul(app_test, db_test, virement=virement)
    assert _refus(app_test, db_test, MAI) == _general(SA_REGUL, montant_fr(virement))
    assert _avertissement(app_test) is None

def test_le_loyer_seul_se_relie_comme_avant(app_test, db_test):
    _regul(app_test, db_test, virement=LOYER)
    app_test.post('/rapprochement/L1/matcher', data={'id_transaction': _flux(db_test, MAI)['id_transaction'], 'choix': ''})
    assert (_flux(db_test, MAI)['total_encaisse_reel'], _etat(db_test)[0]) == (LOYER, 'Rapproché')

def test_un_vrai_trop_percu_sans_rien_de_note_ne_change_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _noter_le_loyer(app_test, db_test, MAI, 'marquer_paye', LOYER, '2026-05-05')
    _ligne(db_test, LOYER + COMPLEMENT, jour='2026-05-06')

    (proposition,) = _decision(app_test, db_test, MAI)['propositions']
    assert (proposition['mode'], proposition['trop_percu']) == ('remplace', COMPLEMENT)

def test_la_page_ne_lit_qu_une_requete_si_rien_n_est_note(app_test, db_test):
    from db.deja_note_hors_loyer import phrases_des_lignes
    _semer(db_test)
    for rang in range(12):
        _ligne(db_test, LOYER + COMPLEMENT, id_ligne=f'L{rang}')
    lignes, vues = _lire(db_test, 'SELECT * FROM releve_bancaire'), []
    with get_db_context() as conn:
        conn.set_trace_callback(vues.append)
        assert phrases_des_lignes(conn, lignes, {}) == {}
        conn.set_trace_callback(None)
    assert len(vues) == 1

def test_un_autre_locataire_ne_bloque_pas_la_ligne(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.deja_note_hors_loyer import phrase_du_loyer
    _regul(app_test, db_test)
    with get_db_context() as conn:
        assert phrase_du_loyer(conn, {'id_transaction': 'x', 'id_locataire': 'autre', 'id_societe': SOC}, 78037, '2026-05-06') == ''
        assert phrase_du_loyer(conn, {'id_transaction': 'x', 'id_locataire': LOC, 'id_societe': 'autre'}, 78037, '2026-05-06') == ''
        assert montant_fr(COMPLEMENT).split()[0] in phrase_du_loyer(
            conn, {'id_transaction': 'x', 'id_locataire': LOC, 'id_societe': SOC}, 78037, '2026-05-06')

SA_REGUL = '48,00 € sont déjà notés payés sur sa régularisation de 2025. '
SON_FRAIS = '45,30 € sont déjà notés payés pour le frais avancé « Bip de garage ». '

def _general(constat, virement):
    return _espaces(f"{constat}S'ils ont été payés à part, reliez-les d'abord à leur propre ligne du relevé ; si elle n'y est pas "
                    "encore, notez ce virement entier sur le loyer dans « Détail paiements », puis recommencez. S'ils sont dans ce "
                    "virement, ne reliez pas cette ligne : notez à la main ce qu'il paie d'autre, à la date de la banque ; "
                    f"le tout doit faire {virement}. Rien n'a été modifié.")

def _avertissement(client):
    page = BeautifulSoup(client.get(BANQUE).get_data(as_text=True), 'html.parser')
    trouve = page.find(attrs={'data-testid': 'avertissement-deja-note'})
    return trouve and _espaces(trouve.get_text(' '))

@pytest.mark.parametrize('choisi', [OCTOBRE, NOVEMBRE])
def test_le_loyer_la_somme_notee_et_une_autre_encore_due(app_test, db_test, choisi):
    """Documentation retirée de la version publique."""
    _frais(app_test, db_test, virement=71530)
    _depense(db_test, 'dep_cle', 1200)
    _demander(app_test, 'dep_cle', nature='Double de clé')
    generer_flux_mensuels(NOVEMBRE)

    assert _refus(app_test, db_test, choisi) == _general(SON_FRAIS, '715,30 €')

    ajouter_paiement_detail(_flux(db_test, OCTOBRE)['id_transaction'], '2026-10-05', 65800, mode='Virement bancaire')
    _noter_frais(app_test, db_test, 1, jour='2026-10-05')
    assert NOTE in _refus(app_test, db_test, choisi)
    assert get_synthese_2044(SOC, 2026)['lignes']['211']['montant'] == 61100

@pytest.mark.parametrize('choisi', [AVRIL, MAI, JUIN])
def test_trois_mois_et_la_somme_notee(app_test, db_test, choisi):
    """Documentation retirée de la version publique."""
    _regul(app_test, db_test, mois=(AVRIL, MAI, JUIN), virement=224511)

    assert _refus(app_test, db_test, choisi) == _general(SA_REGUL, montant_fr(224511))

@pytest.mark.parametrize('choisi', [OCTOBRE, NOVEMBRE])
def test_un_virement_deja_note_en_deux_avec_un_loyer_trop_faible(app_test, db_test, choisi):
    """Documentation retirée de la version publique."""
    _frais(app_test, db_test, virement=68570)
    ajouter_paiement_detail(_flux(db_test, OCTOBRE)['id_transaction'], '2026-10-05', 64040, mode='Virement bancaire')
    generer_flux_mensuels(NOVEMBRE)

    dit = _general(SON_FRAIS, '685,70 €')
    assert _refus(app_test, db_test, choisi) == dit
    assert _avertissement(app_test) == 'Fictif Martin : ' + dit.removesuffix(" Rien n'a été modifié.")
    assert _flux(db_test, OCTOBRE)['total_encaisse_reel'] == 64040

    (ligne,) = _lire(db_test, 'SELECT id FROM frais_avances')
    _ligne(db_test, 4530, jour='2026-10-06', id_ligne='L2')
    app_test.post('/rapprochement/L2/frais', data={'geste': 'relier', 'ids': str(ligne['id'])})
    assert _etat(db_test, 'L2')[0] == 'Rapproché'
    assert NOTE not in _texte_de_la_decision(app_test, db_test, choisi)

def test_la_moitie_deja_notee_n_est_pas_a_noter_encore(app_test, db_test):
    """Documentation retirée de la version publique."""
    _frais(app_test, db_test, virement=37430)
    ajouter_paiement_detail(_flux(db_test, OCTOBRE)['id_transaction'], '2026-10-05', 32900, mode='Virement bancaire')

    assert _refus(app_test, db_test, OCTOBRE) == _general(SON_FRAIS, '374,30 €')

def test_un_paiement_deja_saisi_de_ce_montant_se_relie_comme_avant(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    ajouter_paiement_detail(_flux(db_test, MAI)['id_transaction'], '2026-05-05', 50000, mode='Virement bancaire')
    _ligne(db_test, 50000, jour='2026-05-06')
    sans = _decision(app_test, db_test, MAI)
    assert sans['propositions'][0]['choix'] == 'deja_saisi'

    _noter_regul(app_test)

    assert _payes_a_part(db_test) == [(COMPLEMENT, '')]
    assert _decision(app_test, db_test, MAI) == sans
    app_test.post('/rapprochement/L1/matcher', data={'id_transaction': _flux(db_test, MAI)['id_transaction'], 'choix': 'deja_saisi'})
    assert (_flux(db_test, MAI)['total_encaisse_reel'], _etat(db_test)[0]) == (50000, 'Rapproché')

def _relier(client, db, mois):
    """Documentation retirée de la version publique."""
    decision = _decision(client, db, mois)
    if 'refus' not in decision:
        choix = [p.get('choix', '') for p in decision['propositions']]
        client.post('/rapprochement/L1/matcher', data={'id_transaction': _flux(db, mois)['id_transaction'],
                                                       'choix': 'autre' if 'autre' in choix else choix[0]})
    return decision.get('refus', '')

def _pas_un_centime_de_trop(db, verse):
    (compte,) = _lire(db, 'SELECT SUM(total_encaisse_reel) AS total FROM flux_financiers')
    trop = (compte['total'] or 0) - verse
    assert trop <= 0, f"{compte['total'] / 100:.2f} de loyer comptés pour {verse / 100:.2f} versés : {trop / 100:.2f} de trop"

def test_montant_le_virement_deja_note_en_deux(app_test, db_test):
    """Documentation retirée de la version publique."""
    _frais(app_test, db_test, virement=68570)
    ajouter_paiement_detail(_flux(db_test, OCTOBRE)['id_transaction'], '2026-10-05', 64040, mode='Virement bancaire')
    for mois in (NOVEMBRE, '2026-12'):
        generer_flux_mensuels(mois)
    _relier(app_test, db_test, OCTOBRE)
    _pas_un_centime_de_trop(db_test, 64040)

def test_montant_une_somme_notee_et_une_autre_encore_due(app_test, db_test):
    """Documentation retirée de la version publique."""
    _frais(app_test, db_test, virement=71530)
    _depense(db_test, 'dep_cle', 1200)
    _demander(app_test, 'dep_cle', nature='Double de clé')
    generer_flux_mensuels(NOVEMBRE)
    _relier(app_test, db_test, OCTOBRE)
    _pas_un_centime_de_trop(db_test, 65800)

@pytest.mark.parametrize('janvier_cree', [True, False])
def test_montant_trois_mois_et_soixante_euros_deja_notes(app_test, db_test, janvier_cree):
    """Documentation retirée de la version publique."""
    _semer_frais(db_test, depense=False)
    _depense(db_test, montant=6000)
    _demander(app_test)
    _noter_frais(app_test, db_test)
    for mois in (NOVEMBRE, '2026-12') + (('2027-01',) if janvier_cree else ()):
        generer_flux_mensuels(mois)
    _ligne(db_test, 203400, jour='2026-10-05')
    if 'tapez ce paiement dans « Détail paiements »' in _relier(app_test, db_test, OCTOBRE):
        ajouter_paiement_detail(_flux(db_test, OCTOBRE)['id_transaction'], '2026-10-05', 203400, mode='Virement bancaire',
                                autoriser_trop_percu=True)
        _relier(app_test, db_test, OCTOBRE)
    _pas_un_centime_de_trop(db_test, 197400)

def test_montant_le_conseil_de_la_saisie_suivi_a_la_lettre(app_test, db_test):
    """Documentation retirée de la version publique."""
    import re
    from tests.test_paye_par_locataire import _noter_le_paiement
    _semer_frais(db_test)
    _demander(app_test)
    idt = _flux(db_test, OCTOBRE)['id_transaction']
    saisie = {'date_paiement': '2026-10-05', 'mode_paiement': 'Virement'}
    reponse = _noter_le_paiement(app_test, idt, montant='685.70', **saisie)
    texte = _espaces(BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').get_text(' '))
    conseil = re.search(r'Notez ([0-9]+),([0-9]{2}) € ici', texte)
    _noter_le_paiement(app_test, idt, montant='.'.join(conseil.groups()), **saisie)
    _noter_frais(app_test, db_test, jour='2026-10-05')
    assert _flux(db_test, OCTOBRE)['total_encaisse_reel'] > 0
    _pas_un_centime_de_trop(db_test, 64040)

@pytest.mark.parametrize('deja, virement', [
    (None, LOYER), (('2026-05-02', 30000), 43237), (('2026-05-05', LOYER), LOYER), (('2026-05-05', 50000), 50000),
], ids=['loyer_seul', 'reste_d_un_loyer', 'loyer_saisi_puis_relie', 'partie_saisie_puis_reliee'])
@pytest.mark.parametrize('choisi', [MAI, JUIN])
def test_geste_ordinaire_la_somme_notee_ne_change_rien(app_test, db_test, deja, virement, choisi):
    """Documentation retirée de la version publique."""
    _semer(db_test, mois=(MAI, JUIN))
    if deja:
        ajouter_paiement_detail(_flux(db_test, MAI)['id_transaction'], *deja, mode='Virement bancaire')
    _ligne(db_test, virement, jour='2026-05-06')
    sans = _decision(app_test, db_test, choisi)
    assert 'propositions' in sans

    _noter_regul(app_test)

    assert _payes_a_part(db_test) == [(COMPLEMENT, '')]
    assert _decision(app_test, db_test, choisi) == sans

@pytest.mark.parametrize('virement, encaisse', [(LOYER, LOYER), (2 * LOYER, 2 * LOYER), (LOYER + 1000, LOYER + 1000), (30000, 30000)],
                         ids=['loyer', 'avance_d_un_mois', 'un_peu_plus', 'une_partie'])
def test_geste_ordinaire_sans_somme_notee_se_relie(app_test, db_test, virement, encaisse):
    """Documentation retirée de la version publique."""
    _semer(db_test, mois=(MAI, JUIN))
    _ligne(db_test, virement, jour='2026-05-06')

    assert _relier(app_test, db_test, MAI) == ''

    assert _etat(db_test)[0] == 'Rapproché'
    assert sum(f['total_encaisse_reel'] or 0 for f in _lire(db_test, 'SELECT total_encaisse_reel FROM flux_financiers')) == encaisse

def test_geste_ordinaire_l_import_relie_seul_le_loyer_saisi(app_test, db_test):
    _regul(app_test, db_test, virement=LOYER)
    ajouter_paiement_detail(_flux(db_test, MAI)['id_transaction'], '2026-05-06', LOYER, mode='Virement bancaire')
    with get_db_context(commit=True) as conn:
        tenter_rapprochement_auto(conn, SOC)

    assert (_etat(db_test)[0], _flux(db_test, MAI)['total_encaisse_reel']) == ('Rapproché', LOYER)

@pytest.mark.parametrize('choisi', [AVRIL, MAI, JUIN])
@pytest.mark.parametrize('mois_payes', [2, 3])
def test_plusieurs_loyers_entiers_la_somme_notee_a_part_ne_change_rien(app_test, db_test, mois_payes, choisi):
    """Documentation retirée de la version publique."""
    _semer(db_test, mois=(AVRIL, MAI, JUIN))
    _ligne(db_test, mois_payes * LOYER, jour='2026-05-06')
    sans = _decision(app_test, db_test, choisi)
    assert 'propositions' in sans

    _noter_regul(app_test)

    assert _decision(app_test, db_test, choisi) == sans
    assert _avertissement(app_test) is None
    assert _relier(app_test, db_test, choisi) == ''
    assert _etat(db_test)[0] == 'Rapproché' and _payes_a_part(db_test) == [(COMPLEMENT, '')]
    _pas_un_centime_de_trop(db_test, mois_payes * LOYER)

@pytest.mark.parametrize('virement, avril_paye', [(3 * LOYER - 1, False), (3 * LOYER + 1, False), (3 * LOYER, True)],
                         ids=['un_centime_de_moins', 'un_centime_de_plus', 'un_mois_deja_paye'])
def test_plusieurs_loyers_a_un_centime_ou_un_mois_deja_paye_reste_refuse(app_test, db_test, virement, avril_paye):
    _regul(app_test, db_test, mois=(AVRIL, MAI, JUIN), virement=virement)
    if avril_paye:
        ajouter_paiement_detail(_flux(db_test, AVRIL)['id_transaction'], '2026-04-05', LOYER, mode='Virement bancaire')
    assert _refus(app_test, db_test, MAI) == _general(SA_REGUL, montant_fr(virement))

def test_la_somme_sans_ligne_au_releve_l_issue_ecrite_se_suit(app_test, db_test):
    """Documentation retirée de la version publique."""
    _regul(app_test, db_test, moyen='Chèque', virement=50000)
    assert _refus(app_test, db_test, MAI) == _general(SA_REGUL, '500,00 €')

    ajouter_paiement_detail(_flux(db_test, MAI)['id_transaction'], '2026-05-06', 50000, mode='Virement bancaire')
    app_test.post('/rapprochement/L1/matcher', data={'id_transaction': _flux(db_test, MAI)['id_transaction'], 'choix': 'deja_saisi'})

    assert (_etat(db_test)[0], _flux(db_test, MAI)['total_encaisse_reel']) == ('Rapproché', 50000)

def test_une_somme_notee_egale_a_un_loyer_n_est_pas_prise_pour_un_troisieme_mois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, LOYER, mois=(AVRIL, MAI, JUIN))
    _noter_regul(app_test, LOYER)
    _ligne(db_test, 3 * LOYER, jour='2026-05-06')
    assert _refus(app_test, db_test, AVRIL) == _general(
        '732,37 € sont déjà notés payés sur sa régularisation de 2025. ', montant_fr(3 * LOYER))

def _se_relie_comme_sans_la_somme(client, db, choisi, noter):
    """Documentation retirée de la version publique."""
    sans = _decision(client, db, choisi)
    assert 'propositions' in sans
    noter()
    assert _decision(client, db, choisi) == sans
    assert _relier(client, db, choisi) == '' and _etat(db)[0] == 'Rapproché'
    return sum(f['total_encaisse_reel'] or 0 for f in _lire(db, 'SELECT total_encaisse_reel FROM flux_financiers'))

def test_le_trimestre_de_la_chasse(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_frais(db_test, depense=False)
    _depense(db_test, montant=6000)
    _demander(app_test)
    for mois in (NOVEMBRE, '2026-12'):
        generer_flux_mensuels(mois)
    _ligne(db_test, 197400, jour='2026-10-05')
    assert _se_relie_comme_sans_la_somme(app_test, db_test, OCTOBRE, lambda: _noter_frais(app_test, db_test)) == 197400

@pytest.mark.parametrize('entiers', [1, 2])
def test_le_reste_du_premier_mois_puis_des_mois_entiers(app_test, db_test, entiers):
    """Documentation retirée de la version publique."""
    _semer(db_test, mois=(AVRIL, MAI, JUIN))
    ajouter_paiement_detail(_flux(db_test, AVRIL)['id_transaction'], '2026-04-05', 30000, mode='Virement bancaire')
    _ligne(db_test, 43237 + entiers * LOYER, jour='2026-05-06')
    assert _se_relie_comme_sans_la_somme(app_test, db_test, AVRIL, lambda: _noter_regul(app_test)) == LOYER * (entiers + 1)

def test_le_trimestre_d_un_bail_avec_tva(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.test_chasse2_sortie import _locataire
    from tests.test_v11_regul_payee_banque import _note_a_la_main
    _locataire(db_test, entree='2026-10-01', loyer=61100, charges=0)
    for requete in (
            "UPDATE societes SET assujetti_tva = 1, regime_fiscal = 'LMNP'",
            "UPDATE biens SET taux_tva = 20, type_lot = 'Local commercial', regime_location = 'Commercial 3-6-9'",
            "UPDATE locataires SET periodicite_avis = 'trimestriel'",
            "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_nature_loyer:bien_s', 'ht', 'soc_s')"):
        _executer(db_test, requete)
    for mois in (OCTOBRE, NOVEMBRE, '2026-12'):
        generer_flux_mensuels(mois)
        assert appel_propre_flux(_flux(db_test, mois)) == 73320
    _dossier(db_test, COMPLEMENT)
    _ligne(db_test, 219960, jour='2026-10-05')
    noter = lambda: _note_a_la_main(db_test, COMPLEMENT, jour='2026-10-07')
    assert _se_relie_comme_sans_la_somme(app_test, db_test, OCTOBRE, noter) == 219960

@pytest.mark.parametrize('crees, virement', [((AVRIL, MAI), 3 * LOYER), ((AVRIL, JUIN), 2 * LOYER)], ids=['juin_pas_cree', 'mai_pas_cree'])
def test_un_mois_manquant_la_ligne_attend(app_test, db_test, crees, virement):
    """Documentation retirée de la version publique."""
    _regul(app_test, db_test, mois=crees, virement=virement)
    assert _refus(app_test, db_test, AVRIL) == _general(SA_REGUL, montant_fr(virement))
    generer_flux_mensuels(JUIN if MAI in crees else MAI)
    assert _relier(app_test, db_test, AVRIL) == '' and _etat(db_test)[0] == 'Rapproché'

def _dn8(client, db):
    """Documentation retirée de la version publique."""
    from tests.test_chasse2_sortie import _locataire
    _locataire(db, entree='2026-10-01', loyer=58300, charges=4700)
    _executer(db, "UPDATE societes SET regime_fiscal = 'IR', forme_juridique = 'SCI'")
    for mois in (OCTOBRE, NOVEMBRE):
        generer_flux_mensuels(mois)
    _depense(db, montant=2250)
    _demander(client)
    _ligne(db, 63490, jour='2026-10-05')
    return _flux(db, OCTOBRE)['id_transaction']

def test_dn8_la_saisie_conseille_612_40(app_test, db_test):
    from tests.test_paye_par_locataire import _noter_le_paiement
    reponse = _noter_le_paiement(app_test, _dn8(app_test, db_test), montant='634.90', date_paiement='2026-10-05', mode_paiement='Virement')
    texte = _espaces(BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').get_text(' '))
    assert 'un frais avancé de 22,50 €. Notez 612,40 € ici, et le frais sur sa page' in texte

@pytest.mark.parametrize('choisi', [OCTOBRE, NOVEMBRE])
def test_dn8_tout_deja_note_la_ligne_est_refusee(app_test, db_test, choisi):
    idt = _dn8(app_test, db_test)
    ajouter_paiement_detail(idt, '2026-10-05', 61240, mode='Virement bancaire')
    _noter_frais(app_test, db_test, jour='2026-10-05')
    dit = _general('22,50 € sont déjà notés payés pour le frais avancé « Bip de garage ». ', '634,90 €')
    assert _refus(app_test, db_test, choisi) == dit
    assert _avertissement(app_test) == 'Fictif Martin : ' + dit.removesuffix(" Rien n'a été modifié.")

def _avis_du_frais(client):
    """Documentation retirée de la version publique."""
    page = BeautifulSoup(client.get(BANQUE).get_data(as_text=True), 'html.parser')
    return (page.find(attrs={'data-testid': 'avertissement-frais-banque'}),
            page.find('button', attrs={'data-id': 'L1'}).find_parent('tr').find('template', class_='avis-frais'))

def test_dn8_rien_de_note_la_ligne_et_la_fenetre_nomment_le_frais(app_test, db_test):
    _dn8(app_test, db_test)
    ligne, fenetre = _avis_du_frais(app_test)
    dit = ("Ce virement contient peut-être aussi un frais avancé de 22,50 € dû par Fictif Martin. Si c'est le cas, ne reliez pas cette "
           'ligne : notez le loyer et le frais à la main, à la date de la banque ; le tout doit faire 634,90 €.')
    assert _espaces(ligne.get_text(' ')) == dit
    assert dit in _espaces(fenetre) and '<a ' not in str(fenetre)
    assert 'propositions' in _decision(app_test, db_test, OCTOBRE)

@pytest.mark.parametrize('virement, averti', [(63000, False), (63001, True), (65249, True), (65250, 'partage'), (65251, False)])
def test_l_avertissement_du_frais_du_ses_bornes(app_test, db_test, virement, averti):
    """Documentation retirée de la version publique."""
    _dn8(app_test, db_test)
    _executer(db_test, 'UPDATE releve_bancaire SET montant = ?', (virement,))
    ligne, fenetre = _avis_du_frais(app_test)
    assert (ligne is not None, fenetre is not None) == (bool(averti), bool(averti))
    if averti:
        assert ('Partagez-le' in ligne.get_text()) is (averti == 'partage')

@pytest.mark.parametrize('virement, suite', [(64000, "Si c'est le cas, ne reliez pas"), (65250, 'Partagez-le')], ids=['peut_etre', 'partager'])
def test_l_avertissement_nomme_celui_qui_doit_le_frais_pas_celui_qui_paie(app_test, db_test, virement, suite):
    """Documentation retirée de la version publique."""
    _dn8(app_test, db_test)
    _executer(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, statut_bien, archive) "
                       "VALUES ('bien_2', 'soc_s', '2 rue du Test', 'Appartement', 'Vide', 40.0, 'Occupe', 0)")
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, date_expiration_bail, "
                       "statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, archive) "
                       "VALUES ('loc_2', 'bien_2', 'Fictive Beryle', '2026-10-01', '2032-12-31', 'Actif', 66000, 0, 0, 0)")
    generer_flux_mensuels(OCTOBRE)
    _executer(db_test, "UPDATE releve_bancaire SET montant = ?, libelle = 'VIR FICTIVE BERYLE'", (virement,))
    ligne, fenetre = _avis_du_frais(app_test)
    dit = f'Ce virement contient peut-être aussi un frais avancé de 22,50 € dû par Fictif Martin. {suite}'
    assert _espaces(ligne.get_text(' ')).startswith(dit) and dit in _espaces(fenetre)
    beryle = _lire(db_test, "SELECT id_transaction FROM flux_financiers WHERE id_locataire = 'loc_2'")[0]['id_transaction']
    app_test.post('/rapprochement/L1/matcher', data={'id_transaction': beryle, 'choix': ''})
    (paye,) = _lire(db_test, 'SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?', (beryle,))
    assert (_etat(db_test)[0], paye['total_encaisse_reel']) == ('Rapproché', virement)
