"""Documentation retirée de la version publique."""
from datetime import date

import pytest
from bs4 import BeautifulSoup

import db.frais_avances as frais
from db.fiscal.synthese_2044 import get_synthese_2044
from db.loyers import ajouter_paiement_detail, generer_flux_mensuels
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire
from tests.test_frais_avances import DEP, SOC, _demander, _depense
from tests.test_paye_par_locataire import _cases_de_l_avis, _noter_le_paiement
from tests.test_v11_regul_payee_banque import BANQUE, REG, _dossier, _ligne

OCTOBRE, NOVEMBRE, DECEMBRE = '2026-10', '2026-11', '2026-12'
JOUR, LOYER, CLE, COMPLEMENT = '2026-11-05', 70000, 4860, 2125
NOM = 'VIR FICTIF MARTIN LOYER'

@pytest.fixture(autouse=True)
def _jour_fige(monkeypatch):
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2026, 11, 10))

def _espaces(texte):
    return ' '.join(str(texte).split())

def _flux(db, mois):
    (flux,) = _lire(db, 'SELECT * FROM flux_financiers WHERE mois_facturation = ? AND id_locataire = ?', (mois, LOC))
    return flux

def _semer(client, db, virement, *, paye=69000, ouverture=0, cle=CLE, complement=False, libelle=NOM, decembre=True, loyer=65500,
           charges=4500):
    """Documentation retirée de la version publique."""
    _locataire(db, entree='2025-01-01', loyer=loyer, charges=charges)
    _executer(db, "UPDATE societes SET regime_fiscal = 'IR', forme_juridique = 'SCI'")
    if ouverture:
        _executer(db, 'UPDATE locataires SET solde_ouverture = ?, mois_reprise = ?', (ouverture, NOVEMBRE))
    else:
        generer_flux_mensuels(OCTOBRE)
        ajouter_paiement_detail(_flux(db, OCTOBRE)['id_transaction'], '2026-10-05', paye, mode='Virement bancaire')
    for mois in (NOVEMBRE, DECEMBRE) if decembre else (NOVEMBRE,):
        generer_flux_mensuels(mois)
    if cle:
        _depense(db, montant=cle)
        _demander(client, mois=NOVEMBRE, nature='Clé')
    if complement:
        _dossier(db, COMPLEMENT)
    _ligne(db, virement, jour=JOUR, libelle=libelle)

def _entier(semis):
    """Documentation retirée de la version publique."""
    return f"{(semis.get('loyer', 65500) + semis.get('charges', 4500)) / 100:.2f} €".replace('.', ',')

def _avis(client):
    """Documentation retirée de la version publique."""
    page = BeautifulSoup(client.get(BANQUE).get_data(as_text=True), 'html.parser')
    ligne = page.find(attrs={'data-testid': 'avertissement-frais-banque'})
    fenetre = page.find('button', attrs={'data-id': 'L1'}).find_parent('tr').find('template', class_='avis-frais')
    return _espaces(ligne.get_text(' ')) if ligne else '', _espaces(fenetre.decode_contents()) if fenetre else ''

def _suivre(client, db, loyers):
    """Documentation retirée de la version publique."""
    dit = _avis(client)[0]
    if not dit:
        client.post('/rapprochement/L1/matcher', data={'id_transaction': _flux(db, NOVEMBRE)['id_transaction'], 'choix': 'autre'})
        return
    assert dit.index("notez d'abord") < dit.index('sur sa page') < dit.index('sur le loyer de novembre 2026')
    for f in _lire(db, "SELECT * FROM frais_avances WHERE date_paiement = ''"):
        client.post(f"/depenses/{f['id_depense']}/frais/{f['id']}/paiement", data={'date_paiement': JOUR, 'moyen': 'Virement'})
    if _lire(db, 'SELECT id_reg FROM regularisations_charges'):
        client.post(f'/regularisation/{REG}/paiement', data={
            'montant': f'{COMPLEMENT / 100:.2f}', 'date_paiement': JOUR, 'moyen': 'Virement', 'notes': '', 'reste_affiche': str(COMPLEMENT)})
    reponse = _noter_le_paiement(client, _flux(db, NOVEMBRE)['id_transaction'], montant=f'{loyers / 100:.2f}', date_paiement=JOUR,
                                 mode_paiement='Virement')
    assert 'contient peut-être un frais avancé' not in _espaces(reponse.get_data(as_text=True))

def _montants(client, db):
    """Documentation retirée de la version publique."""
    (compte,) = _lire(db, 'SELECT SUM(total_encaisse_reel) AS total FROM flux_financiers')
    quittance = BeautifulSoup(client.get(f"/quittances/{_flux(db, NOVEMBRE)['id_transaction']}").get_data(as_text=True), 'html.parser')
    complements = _lire(db, "SELECT COALESCE(SUM(montant), 0) AS total FROM regularisation_paiements WHERE date_annulation = ''")
    return {'loyers': compte['total'], 'frais dus': frais.frais_du_locataire(LOC)[1], 'complement paye': complements[0]['total'],
            '211': get_synthese_2044(SOC, 2026)['lignes']['211']['montant'],
            'quittance : frais restant dus': 'Frais avancés restant dus' in _espaces(quittance.get_text(' ')),
            'avis de decembre': [_espaces(c).replace('−', '-') for c in _cases_de_l_avis(client, DECEMBRE)][::4]}

@pytest.mark.parametrize('decembre', [False, True], ids=['mois_suivant_pas_cree', 'mois_suivant_cree'])
@pytest.mark.parametrize('semis, virement, loyers, ligne_211, sommes', [
    ({}, 75860, 71000, 130999, 'plus le frais avancé « Clé » (48,60 €). '),
    ({'ouverture': 12000}, 86860, 82000, 76728, 'plus le frais avancé « Clé » (48,60 €). '),
    ({'ouverture': 1000, 'loyer': 66800, 'cle': 4170}, 76470, 72300, 67736, 'plus le frais avancé « Clé » (41,70 €). '),
    ({'ouverture': 12000, 'charges': 5800, 'cle': 4170}, 87470, 83300, 76523, 'plus le frais avancé « Clé » (41,70 €). '),
    ({'ouverture': -500, 'charges': 5800, 'cle': 4170}, 74970, 70800, 65040, 'plus le frais avancé « Clé » (41,70 €). '),
    ({'ouverture': -20000, 'loyer': 70000, 'charges': 10000, 'cle': 12000}, 72000, 60000, 52500, 'plus le frais avancé « Clé » (120,00 €). '),
    ({'ouverture': -12000, 'loyer': 70000, 'charges': 10000, 'cle': 12000}, 80000, 68000, 59500, 'plus le frais avancé « Clé » (120,00 €). '),
    ({'ouverture': -5000, 'cle': 0, 'complement': True}, 67125, 65000, 60821, 'plus la régularisation de 2025 (21,25 €). '),
    ({'ouverture': -2125, 'cle': 0, 'complement': True}, 70000, 67875, 63511, 'plus la régularisation de 2025 (21,25 €). '),
    ({'cle': False, 'complement': True}, 73125, 71000, 130999, 'plus la régularisation de 2025 (21,25 €). '),
    ({'complement': True}, 77985, 71000, 130999,
     'plus le frais avancé « Clé » (48,60 €) et la régularisation de 2025 (21,25 €). '),
], ids=['reste_d_un_mois', 'solde_d_ouverture', 'solde_d_ouverture_petit', 'reste_de_decembre', 'avance', 'credit_plus_grand', 'credit_egal',
        'credit_plus_grand_complement', 'credit_egal_complement', 'complement', 'les_deux'])
def test_la_phrase_suivie_a_la_lettre_compte_chaque_somme_une_fois(app_test, db_test, semis, virement, loyers, ligne_211, sommes,
                                                                  decembre):
    _semer(app_test, db_test, virement, decembre=decembre, **semis)
    dit, fenetre = _avis(app_test)

    _suivre(app_test, db_test, loyers)
    generer_flux_mensuels(DECEMBRE)

    assert _montants(app_test, db_test) == {
        'loyers': loyers + (0 if semis.get('ouverture') else 69000), 'frais dus': 0,
        'complement paye': COMPLEMENT if semis.get('complement') else 0, '211': ligne_211,
        'quittance : frais restant dus': False,
        'avis de decembre': ['0,00 €', _entier(semis)]}
    euros = f'{loyers / 100:.2f}'.replace('.', ',')
    page = 'chacune de ces sommes sur sa page' if ' et la ' in sommes else 'cette somme sur sa page'
    assert dit == fenetre == (
        f"Ce virement vaut les loyers dus par Fictif Martin ({euros} €) {sommes}Si c'est bien ce qu'il paie, ne reliez pas cette ligne : "
        f"à la date de la banque, notez d'abord {page}, puis {euros} € sur le loyer de novembre 2026.")

    assert _avis(app_test)[0] == ''
    assert app_test.get('/rapprochement/L1/suggestions').get_json() == []
    avant = _montants(app_test, db_test)
    for flux in _lire(db_test, 'SELECT id_transaction FROM flux_financiers'):
        choisi = {'id_transaction': flux['id_transaction']}
        assert 'sont déjà notés payés' in app_test.get('/rapprochement/L1/suggestions', query_string=choisi).get_json()['refus']
        app_test.post('/rapprochement/L1/matcher', data=dict(choisi, choix='autre'))
    assert _montants(app_test, db_test) == avant

def test_le_loyer_note_et_le_frais_oublie_la_fenetre_dit_l_ordre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, LOYER + CLE, paye=LOYER)
    _executer(db_test, "UPDATE flux_paiements_details SET date_paiement = '2026-10-01'")
    generer_flux_mensuels('2027-01')
    _noter_le_paiement(app_test, _flux(db_test, NOVEMBRE)['id_transaction'], montant='700.00', date_paiement=JOUR, mode_paiement='Virement')
    (autre,) = app_test.get('/rapprochement/L1/suggestions').get_json()
    assert _espaces(autre['alerte']) == (
        "Un paiement est déjà noté à la main, sans ligne de banque : 700,00 € le 05/11/2026 sur novembre 2026. Si c'est ce virement, ne "
        "reliez pas cette ligne ici, il serait compté deux fois : s'il paie aussi un frais ou un complément, notez d'abord cette somme sur sa "
        "page ; sinon, mettez ce paiement à 748,60 € au 05/11/2026 dans « Détail paiements », puis recommencez. Si c'est un "
        "autre paiement, reliez-la.")
    (f,) = _lire(db_test, "SELECT * FROM frais_avances WHERE date_paiement = ''")
    app_test.post(f"/depenses/{f['id_depense']}/frais/{f['id']}/paiement", data={'date_paiement': JOUR, 'moyen': 'Virement'})
    assert app_test.get('/rapprochement/L1/suggestions').get_json() == []
    assert _montants(app_test, db_test)['loyers'] == 2 * LOYER and frais.frais_du_locataire(LOC)[1] == 0

def test_le_compte_rendu_d_import_dit_la_meme_phrase(app_test, db_test):
    """Documentation retirée de la version publique."""
    from flask import render_template_string
    phrase = "Ce virement vaut les loyers dus par X plus Y."
    source = app_test.application.jinja_env.loader.get_source(app_test.application.jinja_env, 'rapprochement_recapitulatif.html')[0]
    puce = source[source.index('{% for d in lignes_remarque %}'):]
    puce = puce[:puce.index('{% endfor %}') + len('{% endfor %}')]
    with app_test.application.test_request_context():
        rendu = render_template_string(puce, lignes_remarque=[{'id_ligne': 'L1', 'remarque': 'R.'}], regul_proposes={},
                                       frais_proposes={'L1': {'trois': [1]}}, sommes_dues={'L1': phrase})
    assert _espaces(rendu) == f'<li>R. {phrase}</li>'

def _noter(client, db, montant):
    """Documentation retirée de la version publique."""
    texte = _espaces(_noter_le_paiement(client, _flux(db, NOVEMBRE)['id_transaction'], montant=f'{montant / 100:.2f}',
                                        date_paiement=JOUR, mode_paiement='Virement').get_data(as_text=True))
    debut = texte.find('Ce paiement contient peut-être un frais avancé')
    return '' if debut < 0 else texte[debut:texte.index('comme un loyer.', debut) + len('comme un loyer.')]

@pytest.mark.parametrize('decembre', [False, True], ids=['mois_suivant_pas_cree', 'mois_suivant_cree'])
@pytest.mark.parametrize('semis, virement, loyers, ligne_211, du', [
    ({}, 75860, 71000, 130999, '48,60'),
    ({'cle': 5790}, 76790, 71000, 130999, '57,90'),
    ({'ouverture': 12000}, 86860, 82000, 76728, '48,60'),
    ({'ouverture': 1000, 'loyer': 66800, 'cle': 4170}, 76470, 72300, 67736, '41,70'),
    ({'ouverture': 12000, 'charges': 5800, 'cle': 4170}, 87470, 83300, 76523, '41,70'),
    ({'ouverture': -500, 'charges': 5800, 'cle': 4170}, 74970, 70800, 65040, '41,70'),
    ({'ouverture': -20000, 'loyer': 70000, 'charges': 10000, 'cle': 12000}, 72000, 60000, 52500, '120,00'),
    ({'ouverture': -12000, 'loyer': 70000, 'charges': 10000, 'cle': 12000}, 80000, 68000, 59500, '120,00'),
], ids=['reste_d_un_mois', 'autre_prix_de_cle', 'solde_d_ouverture', 'solde_d_ouverture_petit', 'reste_de_decembre', 'avance', 'credit_plus_grand',
        'credit_egal'])
def test_noter_le_virement_entier_conseille_le_reste_d_avant_avec_le_loyer(app_test, db_test, semis, virement, loyers, ligne_211, du,
                                                                          decembre):
    _semer(app_test, db_test, virement, decembre=decembre, **semis)
    euros = f'{loyers / 100:.2f}'.replace('.', ',')

    assert _noter(app_test, db_test, virement) == (
        f"Ce paiement contient peut-être un frais avancé de {du} €. Notez {euros} € ici, et le frais sur sa page : sinon il sera "
        "déclaré comme un loyer.")

    assert _noter(app_test, db_test, loyers) == ''
    (f,) = _lire(db_test, 'SELECT * FROM frais_avances')
    app_test.post(f"/depenses/{f['id_depense']}/frais/{f['id']}/paiement", data={'date_paiement': JOUR, 'moyen': 'Virement'})
    generer_flux_mensuels(DECEMBRE)
    assert _montants(app_test, db_test) == {
        'loyers': loyers + (0 if semis.get('ouverture') else 69000), 'frais dus': 0, 'complement paye': 0, '211': ligne_211,
        'quittance : frais restant dus': False,
        'avis de decembre': ['0,00 €', _entier(semis)]}

@pytest.mark.parametrize('semis, tape, conseil', [
    ({}, LOYER + CLE, '700,00'),
    ({}, 2 * LOYER + 1000 + CLE, '1 410,00'),
    ({}, 80000, '710,00'),
    ({}, 71000, None),
    ({}, 2 * LOYER + 1000, None),
    ({'paye': LOYER}, 2 * LOYER, None),
], ids=['sans_le_reste', 'avec_une_avance', 'au_plus_les_loyers_dus', 'loyers_dus', 'avance_et_reste', 'avance'])
def test_le_montant_conseille_suit_ce_que_le_paiement_vaut(app_test, db_test, semis, tape, conseil):
    _semer(app_test, db_test, tape, **semis)
    dit = _noter(app_test, db_test, tape)
    assert (f'Notez {conseil} € ici' in dit) if conseil else dit == ''

E7 = {'ouverture': -12000, 'loyer': 70000, 'charges': 10000, 'cle': 12000}

def _noter_avant(client, db, montants, jour=JOUR, mode='Virement'):
    for montant in montants:
        ajouter_paiement_detail(_flux(db, NOVEMBRE)['id_transaction'], jour, montant, mode=mode)

def _payer_les_sommes(client, db):
    for f in _lire(db, "SELECT * FROM frais_avances WHERE date_paiement = ''"):
        client.post(f"/depenses/{f['id_depense']}/frais/{f['id']}/paiement", data={'date_paiement': JOUR, 'moyen': 'Virement'})
    if _lire(db, 'SELECT id_reg FROM regularisations_charges'):
        client.post(f'/regularisation/{REG}/paiement', data={
            'montant': f'{COMPLEMENT / 100:.2f}', 'date_paiement': JOUR, 'moyen': 'Virement', 'notes': '', 'reste_affiche': str(COMPLEMENT)})

def _euros(centimes):
    return f'{centimes / 100:_.2f} €'.replace('.', ',').replace('_', ' ')

@pytest.mark.parametrize('meme', [True, False], ids=['meme_virement', 'autre_virement'])
@pytest.mark.parametrize('decembre', [False, True], ids=['mois_suivant_pas_cree', 'mois_suivant_cree'])
@pytest.mark.parametrize('semis, deja, virement, loyers, ligne_211, sommes', [
    ({}, [70000], 75860, 71000, 130999, 'le frais avancé « Clé » (48,60 €)'),
    (E7, [68000], 80000, 68000, 59500, 'le frais avancé « Clé » (120,00 €)'),
    ({'cle': 0, 'complement': True}, [70000], 73125, 71000, 130999, 'la régularisation de 2025 (21,25 €)'),
    ({}, [40000, 30000], 75860, 71000, 130999, 'le frais avancé « Clé » (48,60 €)'),
], ids=['reste_d_octobre', 'e7_avance_et_frais_oublie', 'complement', 'deux_paiements'])
def test_un_loyer_deja_note_les_deux_cas_suivis_a_la_lettre(app_test, db_test, semis, deja, virement, loyers, ligne_211, sommes,
                                                           decembre, meme):
    _semer(app_test, db_test, virement, decembre=decembre, **semis)
    _noter_avant(app_test, db_test, deja)
    reste, avant = loyers - sum(deja), 0 if semis.get('ouverture') else 69000
    dit, fenetre = _avis(app_test)

    _payer_les_sommes(app_test, db_test)
    a_noter = reste if meme else loyers
    if a_noter:
        assert _noter(app_test, db_test, a_noter) == ''
    generer_flux_mensuels(DECEMBRE)

    lu = _montants(app_test, db_test)
    assert (lu['loyers'], lu['frais dus'], lu['complement paye']) == (
        avant + a_noter + sum(deja), 0, COMPLEMENT if semis.get('complement') else 0)
    if meme:
        assert (lu['211'], lu['quittance : frais restant dus'], lu['avis de decembre']) == (ligne_211, False, ['0,00 €', _entier(semis)])
        assert _avis(app_test)[0] == ''
        assert app_test.get('/rapprochement/L1/suggestions').get_json() == []
    tous, moins = ('tous ', ', moins ceux qui en viennent') if len(deja) > 1 else ('', '')
    liste = ', '.join(f'{_euros(m)} le 05/11/2026 sur le loyer de novembre 2026' for m in deja)
    encore = f'notez encore {_euros(reste)} sur le loyer de novembre 2026' if reste else "n'y ajoutez rien"
    assert dit == fenetre == (
        f"Ce virement vaut des loyers de Fictif Martin ({_euros(loyers)}) plus {sommes}. Si c'est bien ce qu'il paie, ne reliez pas cette "
        f"ligne : à la date de la banque, notez d'abord cette somme sur sa page. Loyers déjà notés à la main : {liste}. S'ils viennent "
        f"{tous}de ce virement, {encore} ; sinon, notez {_euros(loyers)} sur le loyer de novembre 2026{moins}.")

def test_un_loyer_deja_note_sans_tomber_juste(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, 76000, decembre=False)
    _noter_avant(app_test, db_test, [70000])
    assert _avis(app_test)[0].endswith(
        "notez d'abord cette somme sur sa page. Loyers déjà notés à la main : 700,00 € le 05/11/2026 sur le loyer de novembre 2026. S'ils "
        "viennent de ce virement, notez encore 11,40 € sur le loyer de novembre 2026 ; sinon, notez 711,40 € sur le loyer de novembre 2026.")

@pytest.mark.parametrize('jour, mode, dit', [
    ('2026-10-26', 'Virement', True), ('2026-12-06', 'Virement', True), ('2026-10-25', 'Virement', False), ('2026-12-07', 'Virement', False),
    ('2026-10-30', 'Virement', True), ('2026-11-20', 'Virement', True),
    (JOUR, 'Espèces', False), (JOUR, 'Dépense payée par le locataire', False), (JOUR, 'Chèque', True)])
def test_quel_paiement_note_peut_etre_ce_virement(app_test, db_test, jour, mode, dit):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, 75860)
    _noter_avant(app_test, db_test, [70000], jour=jour, mode=mode)
    phrase = _avis(app_test)[0]
    assert ('déjà notés à la main' in phrase) is dit
    assert dit or phrase.endswith("notez d'abord cette somme sur sa page, puis 710,00 € sur le loyer de novembre 2026.")

@pytest.mark.parametrize('jour', ['2026-10-30', '2026-11-20', '2026-12-05'], ids=['6_jours_avant', '15_jours_apres', '30_jours_apres'])
def test_la_phrase_et_la_fenetre_parlent_du_meme_paiement(app_test, db_test, jour):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, 75860)
    generer_flux_mensuels('2027-01')
    _noter_avant(app_test, db_test, [70000], jour=jour)
    note = f'700,00 € le {jour[8:]}/{jour[5:7]}/2026 sur '
    (propose,) = app_test.get('/rapprochement/L1/suggestions').get_json()
    assert note + 'novembre 2026' in _espaces(propose['alerte']) and 'compté deux fois' in _espaces(propose['alerte'])
    assert note + "le loyer de novembre 2026. S'ils viennent de ce virement, notez encore 10,00 €" in _avis(app_test)[0]
    _payer_les_sommes(app_test, db_test)
    assert _noter(app_test, db_test, 1000) == ''
    lu = _montants(app_test, db_test)
    assert (lu['loyers'], lu['frais dus'], lu['211']) == (69000 + 71000, 0, 130999)

def test_un_paiement_note_plus_tot_le_meme_mois_est_peut_etre_ce_virement():
    from db.virement_et_sommes_dues import _proches
    tot, avant, annee = ('2026-11-03', NOVEMBRE, 70000), ('2026-10-31', OCTOBRE, 70000), ('2026-12-31', DECEMBRE, 70000)
    assert _proches([tot, avant], '2026-11-25') == [tot]
    assert _proches([annee], '2027-01-05') == [annee]

def test_une_date_illisible_ne_casse_pas_la_page(app_test, db_test):
    _semer(app_test, db_test, 75860)
    _noter_avant(app_test, db_test, [70000])
    _executer(db_test, "UPDATE flux_paiements_details SET date_paiement = '05/11/2026'")
    assert 'déjà notés' not in _avis(app_test)[0] != ''

def test_avec_l_avertissement_de_la_fenetre_le_premier_geste_est_le_meme(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, 75860)
    generer_flux_mensuels('2027-01')
    _noter_avant(app_test, db_test, [70000])
    (propose,) = app_test.get('/rapprochement/L1/suggestions').get_json()
    assert "notez d'abord cette somme sur sa page" in _espaces(propose['alerte'])
    assert "notez d'abord cette somme sur sa page. Loyers déjà notés à la main : 700,00 €" in _avis(app_test)[1]
    _payer_les_sommes(app_test, db_test)
    assert app_test.get('/rapprochement/L1/suggestions').get_json() == [] and _avis(app_test)[0] == ''

@pytest.mark.parametrize('virement', [LOYER, 2 * LOYER, LOYER + CLE], ids=['le_loyer_note', 'deux_loyers', 'loyer_et_cle'])
def test_temoin_un_loyer_note_sans_reste_n_ajoute_aucune_phrase(app_test, db_test, virement):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, virement, paye=LOYER, libelle='VIR RECU')
    _noter_avant(app_test, db_test, [LOYER])
    assert 'déjà notés à la main' not in ' '.join(_avis(app_test))

def _page_du_partage(client, complement=False):
    page = BeautifulSoup(client.get(f"/rapprochement/L1/{'regularisation' if complement else 'frais'}").get_data(as_text=True), 'html.parser')
    avis = page.find(attrs={'data-testid': 'avis-loyer-note'})
    return page, _espaces(avis.get_text(' ')) if avis else ''

def _partager(client, page, id_flux, choix):
    """Documentation retirée de la version publique."""
    for formulaire in page.find_all('form'):
        champs = {i['name']: i.get('value', '') for i in formulaire.find_all('input', attrs={'name': True})}
        if (champs.get('partage'), champs.get('choix')) == (id_flux, choix):
            return client.post(formulaire['action'], data=champs)
    raise AssertionError('bouton absent')

@pytest.mark.parametrize('meme', [True, False], ids=['meme_virement', 'autre_virement'])
@pytest.mark.parametrize('complement', [False, True], ids=['frais', 'complement'])
@pytest.mark.parametrize('paye, note', [(LOYER, 65000), (LOYER, 69000), (40000, None)], ids=['650', '690', 'le_virement_entier'])
def test_le_partage_dit_qu_un_autre_montant_est_deja_note(app_test, db_test, paye, note, complement, meme):
    """Documentation retirée de la version publique."""
    virement = LOYER + (COMPLEMENT if complement else CLE)
    note = note or virement
    _semer(app_test, db_test, virement, paye=paye, cle=0 if complement else CLE, complement=complement)
    _noter_avant(app_test, db_test, [note])
    novembre = _flux(db_test, NOVEMBRE)['id_transaction']
    a_partager = _flux(db_test, OCTOBRE)['id_transaction'] if not meme and note > LOYER else novembre

    page, avis = _page_du_partage(app_test, complement)
    assert avis == (
        f"Déjà noté à la main : {_euros(note)} le 05/11/2026 sur le loyer de novembre 2026. S'il vient de ce virement, mettez d'abord ce "
        "paiement à 700,00 € dans « Détail paiements », puis revenez ici ; sinon, partagez.")
    if meme:
        (detail,) = _lire(db_test, 'SELECT id FROM flux_paiements_details WHERE id_transaction = ?', (novembre,))
        app_test.post(f"/flux/{novembre}/paiement/{detail['id']}/corriger", data={'montant': '700.00', 'date_paiement': JOUR})
        page, avis = _page_du_partage(app_test, complement)
        assert avis == ''
    _partager(app_test, page, a_partager, 'deja_saisi' if meme else 'autre')

    lu = _montants(app_test, db_test)
    assert (lu['loyers'], lu['frais dus'], lu['complement paye']) == (
        paye + LOYER + (0 if meme else note), 0, COMPLEMENT if complement else 0)
    assert [l['statut'] for l in _lire(db_test, 'SELECT statut FROM releve_bancaire')] == ['Rapproché']

def test_le_partage_devant_deux_paiements_notes(app_test, db_test):
    _semer(app_test, db_test, LOYER + CLE, paye=LOYER)
    _noter_avant(app_test, db_test, [40000, 25000])
    assert _page_du_partage(app_test)[1] == (
        "Déjà noté à la main : 400,00 € le 05/11/2026 sur le loyer de novembre 2026, 250,00 € le 05/11/2026 sur le loyer de novembre 2026. Si "
        "l'un d'eux vient de ce virement, mettez d'abord celui-là à 700,00 € dans « Détail paiements » (s'ils en viennent tous, leur total "
        "doit faire 700,00 €), puis revenez ici ; sinon, partagez.")

@pytest.mark.parametrize('montants, jour, mode', [
    ([], JOUR, ''), ([LOYER], JOUR, 'Virement'), ([65000], JOUR, 'Espèces'), ([65000], JOUR, 'Dépense payée par le locataire'),
    ([65000], '2026-10-25', 'Virement'), ([65000], '2026-12-07', 'Virement'), ([90000], JOUR, 'Virement'),
], ids=['rien_de_note', 'le_meme_montant', 'especes', 'depense_du_locataire', 'onze_jours_avant', 'trente_deux_jours_apres', 'plus_que_le_virement'])
def test_temoin_le_partage_ne_dit_rien_de_plus(app_test, db_test, montants, jour, mode):
    paye = 40000 if montants == [90000] else LOYER
    _semer(app_test, db_test, LOYER + CLE, paye=paye)
    _noter_avant(app_test, db_test, montants, jour=jour, mode=mode)
    page, avis = _page_du_partage(app_test)
    assert avis == '' and page.find(attrs={'data-testid': 'frais-banque-effet'})

@pytest.mark.parametrize('libelle, averti', [(NOM, True), ('VIR FICTIVE BERYLE', False), ('VIR RECU', False)])
def test_un_virement_plus_grand_sans_tomber_juste(app_test, db_test, libelle, averti):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, 76000, libelle=libelle)
    dit = ("Ce virement dépasse les loyers dus par Fictif Martin (710,00 €), qui doit aussi le frais avancé « Clé » (48,60 €). S'il paie "
           "aussi cette somme, ne reliez pas cette ligne : à la date de la banque, notez d'abord cette somme sur sa page, puis le reste "
           "du virement, 711,40 €, sur le loyer de novembre 2026.")
    assert _avis(app_test) == ((dit, dit) if averti else ('', ''))

def test_le_loyer_de_novembre_deja_relie_n_est_pas_nomme(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, 75860)
    _executer(db_test, "UPDATE flux_financiers SET rapproche = 1 WHERE mois_facturation = ?", (NOVEMBRE,))
    assert _avis(app_test)[0].endswith("puis 710,00 € sur le loyer d'octobre 2026.")

def test_temoin_loyer_plus_frais_sans_reste_se_partage(app_test, db_test):
    _semer(app_test, db_test, LOYER + CLE, paye=LOYER)
    dit, fenetre = _avis(app_test)
    assert dit == ('Ce virement contient peut-être aussi un frais avancé de 48,60 € dû par Fictif Martin. Partagez-le, sinon il sera '
                   'compté comme un loyer.')
    assert '/rapprochement/L1/frais' in fenetre

@pytest.mark.parametrize('semis, virement', [
    ({'cle': False, 'paye': LOYER}, 2 * LOYER),
    ({'cle': False}, 75860),
    ({'paye': LOYER}, 2 * LOYER),
    ({}, LOYER),
    ({'paye': LOYER}, LOYER),
    ({'ouverture': -4860}, LOYER - 4860),
    ({}, 1000),
], ids=['avance_sans_frais', 'sans_frais', 'avance_avec_frais', 'un_loyer', 'un_loyer_sans_reste',
        'moins_l_avance', 'le_reste'])
def test_temoin_aucun_mot_de_plus(app_test, db_test, semis, virement):
    _semer(app_test, db_test, virement, **semis)
    assert _avis(app_test) == ('', '')

def test_temoin_le_loyer_de_decembre_paye_en_novembre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, LOYER, paye=LOYER)
    ajouter_paiement_detail(_flux(db_test, NOVEMBRE)['id_transaction'], '2026-11-02', LOYER, mode='Virement bancaire')
    assert _avis(app_test) == ('', '')

def test_temoin_un_frais_note_en_especes_n_est_plus_du(app_test, db_test):
    _semer(app_test, db_test, 75860)
    (f,) = _lire(db_test, 'SELECT * FROM frais_avances')
    app_test.post(f"/depenses/{DEP}/frais/{f['id']}/paiement", data={'date_paiement': JOUR, 'moyen': 'Espèces'})
    assert _avis(app_test) == ('', '')

def test_temoin_le_mois_suivant_du_meme_montant_se_relie(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, LOYER, ouverture=-CLE)
    _suivre(app_test, db_test, LOYER - CLE)
    _ligne(db_test, LOYER, jour='2026-12-05', libelle=NOM, id_ligne='L2')
    choisi = {'id_transaction': _flux(db_test, DECEMBRE)['id_transaction']}
    assert 'refus' not in app_test.get('/rapprochement/L2/suggestions', query_string=choisi).get_json()
    app_test.post('/rapprochement/L2/matcher', data=dict(choisi, choix='autre'))
    assert [_flux(db_test, m)['total_encaisse_reel'] for m in (NOVEMBRE, DECEMBRE)] == [LOYER - CLE, LOYER]

def test_temoin_deux_virements_du_meme_montant_le_meme_jour(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, LOYER, ouverture=-CLE)
    _suivre(app_test, db_test, LOYER - CLE)
    _ligne(db_test, LOYER, jour=JOUR, libelle=NOM, id_ligne='L2')
    choisi = {'id_transaction': _flux(db_test, DECEMBRE)['id_transaction']}

    def fenetre(ligne):
        return app_test.get(f'/rapprochement/{ligne}/suggestions', query_string=choisi).get_json()

    assert 'notez ce virement entier sur le loyer dans « Détail paiements », puis recommencez' in _espaces(fenetre('L2')['refus'])
    _noter_le_paiement(app_test, choisi['id_transaction'], montant='700.00', date_paiement=JOUR, mode_paiement='Virement')
    assert [p['choix'] for p in fenetre('L2')['propositions']][0] == 'deja_saisi'
    app_test.post('/rapprochement/L2/matcher', data=dict(choisi, choix='deja_saisi'))
    assert [_flux(db_test, m)['total_encaisse_reel'] for m in (NOVEMBRE, DECEMBRE)] == [LOYER - CLE, LOYER]
    assert [(l['id_ligne'], l['statut']) for l in _lire(db_test, 'SELECT * FROM releve_bancaire ORDER BY id_ligne')] == [
        ('L1', 'Non rapproché'), ('L2', 'Rapproché')]
    assert 'sont déjà notés payés' in fenetre('L1')['refus']

def test_les_lectures_ne_dependent_pas_du_nombre_de_lignes(app_test, db_test):
    from db.core import get_db_context
    from db.virement_et_sommes_dues import phrases_des_virements
    _semer(app_test, db_test, 75860, complement=True)
    for rang in range(25):
        _ligne(db_test, 75860, jour=JOUR, libelle=NOM, id_ligne=f'M{rang}')
    lignes = [dict(ligne) for ligne in _lire(db_test, 'SELECT * FROM releve_bancaire')]

    def lectures(des_lignes):
        vues = []
        with get_db_context() as conn:
            conn.set_trace_callback(vues.append)
            phrases = phrases_des_virements(conn, des_lignes, {}, {}, {})
            conn.set_trace_callback(None)
        assert len(phrases) == len(des_lignes)
        return len(vues)

    assert lectures(lignes[:1]) <= 12
    assert lectures(lignes) == lectures(lignes[:1]) <= 12

def test_le_journal_est_lu_une_fois_pour_la_page(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db.virement_et_sommes_dues import phrases_des_virements
    _semer(app_test, db_test, 75860)
    lignes = [dict(ligne) for ligne in _lire(db_test, 'SELECT * FROM releve_bancaire')]

    def lectures():
        vues = []
        with get_db_context() as conn:
            conn.set_trace_callback(vues.append)
            assert phrases_des_virements(conn, lignes, {}, {}, {}).keys() == {'L1'}
            conn.set_trace_callback(None)
        return len([v for v in vues if 'journal_audit' in v]), len(vues)

    sans = lectures()
    for rang in range(1, 7):
        generer_flux_mensuels(f'2026-0{rang}')
        flux = _flux(db_test, f'2026-0{rang}')['id_transaction']
        ajouter_paiement_detail(flux, f'2026-0{rang}-05', LOYER, mode='Virement')
        _ligne(db_test, LOYER, jour=f'2026-0{rang}-05', libelle=NOM, id_ligne=f'A{rang}')
        app_test.post(f'/rapprochement/A{rang}/matcher', data={'id_transaction': flux, 'choix': 'deja_saisi'})
    assert {l['statut'] for l in _lire(db_test, "SELECT * FROM releve_bancaire WHERE id_ligne LIKE 'A%'")} == {'Rapproché'}
    avec = lectures()
    assert sans[0] == avec[0] == 1 and avec[1] <= sans[1]

def test_rien_de_du_deux_lectures_pour_toute_la_page(app_test, db_test):
    from db.core import get_db_context
    from db.virement_et_sommes_dues import phrases_des_virements
    _semer(app_test, db_test, 75860, cle=0)
    for rang in range(25):
        _ligne(db_test, 75860, jour=JOUR, libelle=NOM, id_ligne=f'M{rang}')
    lignes, vues = [dict(ligne) for ligne in _lire(db_test, 'SELECT * FROM releve_bancaire')], []
    with get_db_context() as conn:
        conn.set_trace_callback(vues.append)
        assert phrases_des_virements(conn, lignes, {}, {}, {}) == {}
        conn.set_trace_callback(None)
    assert len(vues) == 2
