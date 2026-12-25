"""Documentation retirée de la version publique."""
import csv
import io
from datetime import date

import pytest
from bs4 import BeautifulSoup

import db.frais_avances as frais
from db.core import get_db_context
from db.exports import get_export_releve_bancaire_filtre
from db.fiscal.encaissements import encaisse_societe
from db.fiscal.synthese_2044 import get_synthese_2044
from db.rapports_gestion import get_donnees_rapport_mensuel
from helpers import montant_fr
from services.ecritures_controle import lire_ecritures
from tests import test_v11_regul_payee_partage as partage
from tests.test_chasse2_sortie import LOC, _executer, _lire
from tests.test_frais_avances import BIEN, DEP, SOC, _demander, _depense, _frais, _semer
from tests.test_frais_avances_banque import _ligne, _poster, _proposes
from tests.test_paye_par_locataire import _noter_le_paiement
from tests.test_v11_regul_payee import _lisse
from tests.test_v11_regul_solde import _soldes

PAGES = (f'/comptabilite/entite/{SOC}?annee=2026', f'/comptabilite-controle?id_societe={SOC}&annee=2026',
         f'/comptabilite/bien/{BIEN}?annee=2026')
LIBELLE_DEPOT = 'Frais avancés remboursés par un locataire (retenu sur le dépôt)'

@pytest.fixture(autouse=True)
def _jour_fige(monkeypatch):
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2026, 10, 15))

def _payer_le_frais(client, db, jour='2026-10-05', moyen='Virement'):
    (ligne,) = _frais(db)
    client.post(f"/depenses/{DEP}/frais/{ligne['id']}/paiement", data={'date_paiement': jour, 'moyen': moyen})
    assert _frais(db)[0]['date_paiement'] == jour

def _marques(client, marque):
    """Documentation retirée de la version publique."""
    lus = []
    for adresse in PAGES:
        reponse = client.get(adresse)
        assert reponse.status_code == 200
        trouve = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').find(attrs={'data-testid': marque})
        lus.append(_lisse(trouve.get_text(' ')) if trouve else '')
    return lus

def _export(client):
    texte = client.get(f'/comptabilite-controle/export.csv?id_societe={SOC}&annee=2026').get_data(as_text=True)
    return list(csv.DictReader(io.StringIO(texte.lstrip('\ufeff')), delimiter=';'))

@pytest.mark.parametrize('regime', ['IR', 'LMNP'])
@pytest.mark.parametrize('cas, attendu', [
    ('0', (65800, 0, 65800)), ('A1', (70330, 4530, 65800)), ('A2', (65800, 4530, 61270)),
    ('A3', (70330, 4530, 65800)), ('A4', (70330, 4530, 65800)),
])
def test_le_solde_suit_la_banque(app_test, db_test, cas, attendu, regime):
    _semer(db_test, depense=cas != '0')
    _executer(db_test, "UPDATE societes SET regime_fiscal = ?", (regime,))
    if cas != '0':
        _ligne(db_test, -4530, 'D', jour='2026-10-03')
        _demander(app_test)
    if cas == 'A1':
        _ligne(db_test, 70330)
        (propose,) = _proposes(db_test)['partager']
        _poster(app_test, {'geste': 'partager', 'ids': propose['ids'], 'partage': propose['partage'], 'choix': ''})
    else:
        _ligne(db_test, 65800)
        (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
        _noter_le_paiement(app_test, flux['id_transaction'], montant='658.00', date_paiement='2026-10-05',
                           mode_paiement='Virement')
    if cas == 'A3':
        _ligne(db_test, 4530, 'L2')
        (propose,) = _proposes(db_test, 'L2')['noter']
        _poster(app_test, {'geste': 'noter', 'ids': propose['ids']}, 'L2')
    if cas == 'A4':
        _payer_le_frais(app_test, db_test, moyen=frais.MOYEN_DEPOT)

    assert _soldes(2026, SOC, BIEN) == attendu
    banque = sum(x['montant'] for x in _lire(db_test, 'SELECT montant FROM releve_bancaire'))
    assert attendu[2] == banque + (4530 if cas == 'A4' else 0)
    rapport = get_donnees_rapport_mensuel('2026-10', SOC)
    assert (rapport['total_encaisse'], rapport['resultat_net']) == (65800, attendu[2])
    assert ('frais_rembourses' in rapport) == (cas in ('A1', 'A3', 'A4'))
    assert encaisse_societe(SOC, 2026)['ttc'] == 65800
    if regime == 'IR':
        assert get_synthese_2044(SOC, 2026)['lignes']['211']['montant'] == 61100

def test_sans_frais_paye_rien_de_neuf_puis_les_pages_et_les_exports_le_disent(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    avant = _export(app_test)
    assert _marques(app_test, 'comptabilite-frais-rembourses') == ['', '', '']
    for phrase in _marques(app_test, 'comptabilite-solde-aide'):
        assert 'frais' not in phrase

    _payer_le_frais(app_test, db_test, moyen=frais.MOYEN_DEPOT)

    for phrase in _marques(app_test, 'comptabilite-solde-aide'):
        assert ('Solde = encaissé sur les loyers de 2026 + frais avancés remboursés par un locataire − dépenses datées de '
                '2026 (ni trésorerie ni résultat).') in phrase
    for phrase in _marques(app_test, 'comptabilite-frais-rembourses'):
        assert _lisse(montant_fr(4530)) in phrase
    neuves = [x for x in _export(app_test) if x not in avant]
    assert [(x['date_iso'], x['type_operation'], x['sens'], x['montant_centimes'], x['id_bien'], x['id_locataire'])
            for x in neuves] == [('2026-10-05', 'frais_avance_rembourse', 'entrant', '4530', BIEN, LOC)]
    assert LIBELLE_DEPOT in neuves[0].values()
    with get_db_context() as conn:
        assert LIBELLE_DEPOT in [x['libelle'] for x in lire_ecritures(conn, SOC, 2026)['lignes']]

def test_avance_en_decembre_remboursee_en_janvier(app_test, db_test, monkeypatch):
    _semer(db_test)
    _executer(db_test, "UPDATE depenses SET date_depense = '2026-12-20'")
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2026, 12, 22))
    _demander(app_test, mois='2026-12')
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2027, 1, 10))
    _payer_le_frais(app_test, db_test, jour='2027-01-05')

    assert _soldes(2026, SOC, BIEN) == (0, 4530, -4530)
    assert _soldes(2027, SOC, BIEN) == (4530, 0, 4530)
    assert encaisse_societe(SOC, 2027)['ttc'] == 0

@pytest.mark.parametrize('filtre', [{'id_locataire': LOC}, {'id_bien': BIEN}])
def test_l_export_filtre_du_releve_garde_la_ligne_d_un_frais_paye_seul(app_test, db_test, filtre):
    _semer(db_test)
    _demander(app_test)
    _ligne(db_test, 4530)
    _ligne(db_test, 999, 'L9')
    assert get_export_releve_bancaire_filtre(SOC, **filtre) == []
    (propose,) = _proposes(db_test)['noter']
    _poster(app_test, {'geste': 'noter', 'ids': propose['ids']})
    assert [ligne['id_ligne'] for ligne in get_export_releve_bancaire_filtre(SOC, **filtre)] == ['L1']

def test_une_regularisation_et_un_frais_la_meme_annee(app_test, db_test):
    partage._semer(db_test)
    partage._credit(db_test)
    partage._partager(app_test)
    _depense(db_test)
    _demander(app_test)
    _payer_le_frais(app_test, db_test)

    assert _soldes(2026, SOC, BIEN) == (82567, 4530, 78037)
    for phrase in _marques(app_test, 'comptabilite-solde-aide'):
        assert ('Solde = encaissé sur les loyers de 2026 + régularisations de charges reçues + frais avancés remboursés par '
                'un locataire − dépenses datées de 2026 − régularisations de charges rendues '
                '(ni trésorerie ni résultat).') in phrase
