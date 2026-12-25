"""Documentation retirée de la version publique."""
from datetime import date

import pytest
from bs4 import BeautifulSoup

import db.frais_avances as frais
from db.core import get_db_context
from db.fiscal.encaissements import encaisse_societe
from db.fiscal.synthese_2044 import get_synthese_2044
from db.frais_banque import propositions_de_frais
from db.operations import tenter_rapprochement_auto
from db.pieces_operations import liens_ligne_releve
from db.rapprochement_loyers import liberer_les_lignes, lignes_a_liberer
from tests.test_chasse2_sortie import LOC, _executer, _lire
from tests.test_frais_avances import DEP, SOC, _demander, _depense, _frais, _semer
from tests.test_v11_regul_payee_banque import REG, _adresse, _dossier, _forge, _notes

@pytest.fixture(autouse=True)
def _jour_fige(monkeypatch):
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2026, 10, 15))

def _ligne(db, montant, id_ligne='L1', societe=SOC, jour='2026-10-05'):
    _executer(db, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe, statut, "
                  "id_transaction, id_transaction_matched) VALUES (?, ?, 'VIR LOCATAIRE', ?, ?, ?, 'Non rapproché', '', '')",
              (id_ligne, jour, montant, 'credit' if montant > 0 else 'debit', societe))

def _proposes(db, id_ligne='L1'):
    (ligne,) = _lire(db, 'SELECT * FROM releve_bancaire WHERE id_ligne = ?', (id_ligne,))
    with get_db_context() as conn:
        lot = propositions_de_frais(conn, [dict(ligne)], {id_ligne: liens_ligne_releve(id_ligne, conn)}).get(id_ligne)
    return lot or {'noter': [], 'partager': [], 'relier': []}

def _statut(db, id_ligne='L1'):
    (ligne,) = _lire(db, 'SELECT statut FROM releve_bancaire WHERE id_ligne = ?', (id_ligne,))
    return ligne['statut']

def _poster(client, champs, id_ligne='L1'):
    reponse = client.post(f'/rapprochement/{id_ligne}/frais', data=champs)
    assert reponse.status_code == 302
    return reponse

def _flux(db):
    (flux,) = _lire(db, 'SELECT id_transaction, total_encaisse_reel, statut_paiement FROM flux_financiers')
    return flux

def test_le_virement_partage_solde_le_loyer_sans_compter_le_frais(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _ligne(db_test, 70330)
    (propose,) = _proposes(db_test)['partager']
    champs = {'geste': 'partager', 'ids': propose['ids'], 'partage': propose['partage'], 'choix': ''}
    _poster(app_test, champs)
    assert (_flux(db_test)['total_encaisse_reel'], _flux(db_test)['statut_paiement']) == (65800, 'Soldé')
    assert (_frais(db_test)[0]['id_ligne_bancaire'], _frais(db_test)[0]['date_paiement']) == ('L1', '2026-10-05')
    assert encaisse_societe(SOC, 2026)['ttc'] == 65800
    assert get_synthese_2044(SOC, 2026)['lignes']['211']['montant'] == 61100

    _poster(app_test, champs)
    assert [d['id'] for d in _lire(db_test, 'SELECT id FROM flux_paiements_details')].__len__() == 1

    with get_db_context(commit=True) as conn:
        liberer_les_lignes(conn, lignes_a_liberer(conn, _flux(db_test)['id_transaction']))
    assert (_frais(db_test)[0]['id_ligne_bancaire'], _frais(db_test)[0]['date_paiement']) == ('', '')

@pytest.mark.parametrize('note_le, octobre_propose', [('2026-10-08', True), ('2026-10-06', True), ('2026-10-05', False)],
                         ids=['29_jours', '31_jours', '32_jours'])
def test_un_mois_deja_paye_ne_recoit_pas_le_loyer_du_mois_suivant(app_test, db_test, monkeypatch, note_le, octobre_propose):
    """Documentation retirée de la version publique."""
    from db.loyers import ajouter_paiement_detail, generer_flux_mensuels
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2026, 11, 10))
    _semer(db_test)
    octobre = _flux(db_test)['id_transaction']
    ajouter_paiement_detail(octobre, note_le, 65800, mode='Virement')
    generer_flux_mensuels('2026-11')
    _demander(app_test, mois='2026-11')
    _ligne(db_test, 70330, jour='2026-11-06')
    (novembre,) = [f['id_transaction'] for f in _lire(
        db_test, "SELECT id_transaction FROM flux_financiers WHERE mois_facturation = '2026-11'")]

    page = _page(app_test, '/rapprochement/L1/frais')
    boutons = [{c['name']: c.get('value', '') for c in f.find_all('input')} for f in page.find_all('form')
               if f.find('input', attrs={'value': 'partager'})]
    assert [(b['partage'], b['choix']) for b in boutons] \
        == [(novembre, 'autre')] + [(octobre, 'deja_saisi')] * octobre_propose
    effets = [e.get_text(' ', strip=True) for e in page.find_all(attrs={'data-testid': 'frais-banque-effet'})]
    assert 'novembre 2026' in effets[0] and 'déjà noté' not in effets[0]
    assert len(effets) == len(boutons)
    if octobre_propose:
        assert 'octobre 2026' in effets[1] and f'(loyer déjà noté le {note_le[8:]}/10/2026)' in effets[1]

    champs = {c: boutons[0][c] for c in ('geste', 'ids', 'partage', 'choix')}
    _poster(app_test, champs)
    _poster(app_test, champs)
    encaisses = {f['id_transaction']: f['total_encaisse_reel'] for f in _lire(
        db_test, 'SELECT id_transaction, total_encaisse_reel FROM flux_financiers')}
    assert encaisses == {octobre: 65800, novembre: 65800}
    assert sorted((d['date_paiement'], d['montant_paye']) for d in _lire(
        db_test, 'SELECT date_paiement, montant_paye FROM flux_paiements_details')) == [(note_le, 65800), ('2026-11-06', 65800)]
    assert [(f['date_paiement'], f['id_ligne_bancaire']) for f in _frais(db_test)] == [('2026-11-06', 'L1')]
    assert encaisse_societe(SOC, 2026)['ttc'] == 131600

def test_le_virement_du_frais_seul_puis_annule(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _ligne(db_test, 4530)
    (propose,) = _proposes(db_test)['noter']
    _poster(app_test, {'geste': 'noter', 'ids': propose['ids']})
    assert (_statut(db_test), _frais(db_test)[0]['id_ligne_bancaire']) == ('Rapproché', 'L1')
    assert encaisse_societe(SOC, 2026)['ttc'] == 0
    app_test.post(f"/depenses/{DEP}/frais/{_frais(db_test)[0]['id']}/paiement/annuler")
    assert (_statut(db_test), _frais(db_test)[0]['date_paiement']) == ('Non rapproché', '')

@pytest.mark.parametrize('montant, noter, partager', [
    (5730, [5730], []), (67000, [], [1200]), (71530, [], [5730]), (70000, [], []),
])
def test_deux_frais(app_test, db_test, montant, noter, partager):
    _semer(db_test)
    _demander(app_test)
    _depense(db_test, 'dep_cle', 1200)
    _demander(app_test, 'dep_cle', nature='Double de clé')
    _ligne(db_test, montant)
    lot = _proposes(db_test)
    assert ([c['part'] for c in lot['noter']], [c['part'] for c in lot['partager']]) == (noter, partager)

@pytest.mark.parametrize('montant, societe, jour', [
    (-4530, SOC, '2026-10-05'), (4530, 'autre', '2026-10-05'), (4530, SOC, '2026-10-02'),
])
def test_rien_n_est_propose(app_test, db_test, montant, societe, jour):
    _semer(db_test)
    _demander(app_test)
    _ligne(db_test, montant, societe=societe, jour=jour)
    assert _proposes(db_test) == {'noter': [], 'partager': [], 'relier': []}
    _poster(app_test, {'geste': 'noter', 'ids': str(_frais(db_test)[0]['id'])})
    assert _frais(db_test)[0]['date_paiement'] == ''

def test_un_petit_frais_ne_se_relie_pas_seul(app_test, db_test):
    _semer(db_test, depense=False)
    _depense(db_test, DEP, 200)
    _demander(app_test)
    _ligne(db_test, 66000)
    with get_db_context() as conn:
        tenter_rapprochement_auto(conn, id_societe=SOC)
    assert _statut(db_test) == 'Non rapproché'
    assert [c['part'] for c in _proposes(db_test)['partager']] == [200]

@pytest.mark.parametrize('demande', [False, True])
def test_le_nombre_de_requetes_ne_depend_pas_du_nombre_de_lignes(app_test, db_test, demande):
    _semer(db_test)
    if demande:
        _demander(app_test)
    for rang in range(25):
        _ligne(db_test, 70330, id_ligne=f'L{rang}')
    lignes = [dict(ligne) for ligne in _lire(db_test, 'SELECT * FROM releve_bancaire')]

    def requetes(des_lignes):
        vues = []
        with get_db_context() as conn:
            conn.set_trace_callback(vues.append)
            propositions_de_frais(conn, des_lignes, {})
            conn.set_trace_callback(None)
        return len(vues)

    assert requetes(lignes[:1]) == requetes(lignes) == (2 if demande else 1)

def _page(client, adresse):
    reponse = client.get(adresse, follow_redirects=True)
    assert reponse.status_code == 200
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _formulaire_d_annulation(client):
    return _page(client, f'/depenses/{DEP}/frais').find('form', action=lambda a: a and a.endswith('/paiement/annuler'))

def test_le_frais_paye_par_un_virement_seul_s_annule_depuis_sa_page(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _ligne(db_test, 4530)
    (propose,) = _proposes(db_test)['noter']
    _poster(app_test, {'geste': 'noter', 'ids': propose['ids']})
    formulaire = _formulaire_d_annulation(app_test)
    app_test.post(formulaire['action'], data={c['name']: c.get('value', '') for c in formulaire.find_all('input')})
    assert (_statut(db_test), _frais(db_test)[0]['date_paiement']) == ('Non rapproché', '')

def test_le_frais_d_un_virement_partage_renvoie_a_son_loyer(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _ligne(db_test, 70330)
    (propose,) = _proposes(db_test)['partager']
    _poster(app_test, {'geste': 'partager', 'ids': propose['ids'], 'partage': propose['partage'], 'choix': ''})
    assert _formulaire_d_annulation(app_test) is None
    phrase = _page(app_test, f'/depenses/{DEP}/frais').find(attrs={'data-testid': 'frais-virement-partage'})
    assert frais.PHRASE_VIREMENT_PARTAGE in phrase.get_text(' ', strip=True)
    assert _flux(db_test)['id_transaction'] in phrase.find('a')['href']

def test_deux_frais_payes_par_la_meme_ligne_se_voient_tous_les_deux(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _depense(db_test, 'dep_cle', 1200)
    _demander(app_test, 'dep_cle', nature='Double de clé')
    _ligne(db_test, 5730)
    (propose,) = _proposes(db_test)['noter']
    _poster(app_test, {'geste': 'noter', 'ids': propose['ids']})
    liens = _page(app_test, f'/rapprochement?id_societe={SOC}').find_all(attrs={'data-testid': 'ligne-frais'})
    assert sorted(a.get_text(strip=True) for a in liens) == ['Frais avancé « Bip de garage »',
                                                             'Frais avancé « Double de clé »']

def test_la_regularisation_d_abord_le_frais_est_refuse(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _dossier(db_test, 4530)
    _ligne(db_test, 4530)
    app_test.post(_adresse(), data=_forge(REG, 4530))
    assert [p[3] for p in _notes(db_test)] == [4530]
    assert _proposes(db_test)['noter'] == []
    _poster(app_test, {'geste': 'noter', 'ids': str(_frais(db_test)[0]['id'])})
    assert _frais(db_test)[0]['date_paiement'] == ''

def test_le_frais_d_abord_la_regularisation_est_refusee(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _dossier(db_test, 4530)
    _ligne(db_test, 4530)
    (propose,) = _proposes(db_test)['noter']
    _poster(app_test, {'geste': 'noter', 'ids': propose['ids']})
    app_test.post(_adresse(), data=_forge(REG, 4530))
    assert _notes(db_test) == []
    assert _frais(db_test)[0]['id_ligne_bancaire'] == 'L1'

def test_loyer_frais_et_regularisation_dans_un_virement_avertit_sans_rien_proposer(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _dossier(db_test, 15000)
    _ligne(db_test, 85330)
    lot = _proposes(db_test)
    assert (lot['noter'], lot['partager'], [c['part'] for c in lot['trois']]) == ([], [], [4530])
    page = _page(app_test, f'/rapprochement?id_societe={SOC}')
    attendu = 'Ne reliez pas cette ligne : notez les trois paiements à la main'
    assert attendu in page.find(attrs={'data-testid': 'avertissement-frais-banque'}).get_text()
    modele = str(_modele_de_la_fenetre(page))
    assert attendu in modele and '<a ' not in modele
    assert page.find(attrs={'data-testid': 'bouton-frais-banque'}) is None

def _modele_de_la_fenetre(page):
    return page.find('button', attrs={'data-id': 'L1'}).find_parent('tr').find('template', class_='avis-frais')

def test_la_page_des_releves_montre_le_bouton_et_l_avertissement(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _ligne(db_test, 70330)
    page = app_test.get(f'/rapprochement?id_societe={SOC}').get_data(as_text=True)
    assert 'data-testid="bouton-frais-banque"' in page and 'data-testid="avertissement-frais-banque"' in page
    lien = _modele_de_la_fenetre(BeautifulSoup(page, 'html.parser')).find('a')
    assert lien['href'].split('?')[0] == '/rapprochement/L1/frais' and 'data-frais' not in page
    assert app_test.get('/rapprochement/L1/frais').status_code == 200
