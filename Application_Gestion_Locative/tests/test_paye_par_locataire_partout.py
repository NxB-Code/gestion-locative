"""Documentation retirée de la version publique."""
from bs4 import BeautifulSoup

import pdf_service
from db.fiscal.encaissements import encaisse_societe
from db.fiscal.refs_2072 import get_synthese_2072
from db.fiscal.synthese_2044 import get_synthese_2044
from db.quittances_presentation import montant_signe_fr
from db.rapports_gestion import get_donnees_rapport_mensuel
from db.ventilation_loyers import ventiler_chaine_locataire
from helpers import montant_fr
from tests.test_chasse2_sortie import LOC, _lire
from tests.test_paye_par_locataire import (
    BIEN, MOIS, SOC, _cases_de_l_avis, _deduire, _ligne_de_releve, _page, _relier, _semer)
from tests.test_v11_regul_guide import _champs
from tests.test_v11_regul_payee import _lisse

def _montants(textes):
    return [_lisse(t) for t in textes]

def _quittance_remise(client, id_transaction, monkeypatch):
    """Documentation retirée de la version publique."""
    rendus = []
    with monkeypatch.context() as m:
        m.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
        m.setattr(pdf_service, 'get_pdf_engine', lambda: 'fictif')
        assert client.get(f'/quittances/{id_transaction}/pdf').status_code == 200
    remise = BeautifulSoup(rendus[-1], 'html.parser')
    apercu = _page(client.get(f'/quittances/{id_transaction}'))
    phrases = [[p.get_text() for p in page.find_all(attrs={'data-testid': 'paye-par-locataire'})] for page in (remise, apercu)]
    assert phrases[0] == phrases[1]
    return _montants(td.get_text(strip=True) for td in remise.find('table', class_='bilan').find_all('td')), phrases[0]

def _lu_partout(client, db, id_transaction, monkeypatch):
    """Documentation retirée de la version publique."""
    (flux,) = _lire(db, 'SELECT total_encaisse_reel, statut_paiement FROM flux_financiers WHERE id_transaction = ?',
                    (id_transaction,))
    quittance, phrases = _quittance_remise(client, id_transaction, monkeypatch)
    cartes = []
    for adresse in (f'/comptabilite/entite/{SOC}?annee=2026', f'/comptabilite/bien/{BIEN}?annee=2026'):
        page = _page(client.get(adresse))
        cartes.append(_montants(m.get_text(' ') for m in page.select('.card.text-bg-success .gl-montant-global, '
                                                                     '.card.text-bg-danger .gl-montant-global')))
    ligne_2044 = get_synthese_2044(SOC, 2026)['lignes']
    ligne_2072 = get_synthese_2072(SOC, 2026)['lignes']
    rapport = get_donnees_rapport_mensuel(MOIS, SOC)
    return {
        'loyer du mois': (flux['total_encaisse_reel'] or 0, flux['statut_paiement']),
        'avis': _montants(_cases_de_l_avis(client)),
        'quittance': quittance,
        'phrases': len(phrases),
        'compte du locataire': ventiler_chaine_locataire(LOC).solde_net,
        'comptabilité': cartes,
        'rapport': (rapport['total_encaisse'], rapport['total_depenses'], rapport['resultat_net']),
        '2044': (ligne_2044['211']['montant'], ligne_2044['224']['montant']),
        '2072': (ligne_2072['1']['montant'], ligne_2072['2b']['montant']),
        'encaissé': encaisse_societe(SOC, 2026)['ttc'],
        'dépenses': [d['montant'] for d in _lire(db, 'SELECT montant FROM depenses')],
        'paiements': sorted(p['montant_paye'] for p in _lire(db, 'SELECT montant_paye FROM flux_paiements_details')),
    }

def _cases(*centimes):
    return _montants(montant_signe_fr(c) for c in centimes)

def _carte(entrant, sortant):
    return _montants((montant_fr(entrant), montant_fr(sortant)))

def test_la_meme_depense_dit_la_meme_chose_partout(app_test, db_test, monkeypatch):
    id_transaction = _semer(db_test)

    lien = _page(_deduire(app_test, id_transaction, notes='Ampoules du hall')).find(
        'a', attrs={'data-testid': 'paiement-enregistrer-la-depense'})['href']
    lu = _lu_partout(app_test, db_test, id_transaction, monkeypatch)
    assert lu['avis'] == _cases(0, 65800, 65800, 4530, 61270)
    assert (lu['loyer du mois'][0], lu['compte du locataire'], lu['paiements']) == (4530, 61270, [4530])
    assert (lu['encaissé'], lu['2044'][1], lu['2072'][1], lu['dépenses']) == (4530, 0, 0, [])

    champs = {nom: valeurs[0] for nom, valeurs in
              _champs(app_test.get(lien).get_data(as_text=True), contient='paye_par_choix').items()}
    assert (champs['id_societe'], champs['id_bien'], champs['recuperable'], champs['paye_par_choix']) == (SOC, BIEN, '0', 'tiers')
    champs.update(categorie='Travaux / Entretien', nature_travaux='entretien_reparation', fournisseur='Droguerie Fictive')
    sans_numero = app_test.post('/depenses/ajouter', data=champs)
    assert (sans_numero.status_code, _lire(db_test, 'SELECT id_depense FROM depenses')) == (200, [])
    assert 'Le numéro de facture est requis' in _page(sans_numero).get_text(' ', strip=True)
    reponse = app_test.post('/depenses/ajouter', data=dict(champs, reference='F-1'))
    assert reponse.status_code == 302, _page(reponse).get_text(' ', strip=True)

    _ligne_de_releve(db_test, 'L1', 61270, 'credit')
    _relier(app_test, 'L1', id_transaction)
    lu = _lu_partout(app_test, db_test, id_transaction, monkeypatch)

    assert lu == {
        'loyer du mois': (65800, 'Soldé'),
        'avis': _cases(0, 65800, 65800, 65800, 0),
        'quittance': _cases(0, 65800, 65800, 65800, 0),
        'phrases': 1,
        'compte du locataire': 0,
        'comptabilité': [_carte(65800, 4530), _carte(65800, 4530)],
        'rapport': (65800, 4530, 61270),
        '2044': (61100, 4530),
        '2072': (61100, 4530),
        'encaissé': 65800,
        'dépenses': [4530],
        'paiements': [4530, 61270],
    }

def test_sans_la_deduction_seule_la_depense_change(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    id_transaction = _semer(db_test)
    _ligne_de_releve(db_test, 'L1', 65800, 'credit')
    _relier(app_test, 'L1', id_transaction)
    lu = _lu_partout(app_test, db_test, id_transaction, monkeypatch)
    assert (lu['loyer du mois'], lu['encaissé'], lu['compte du locataire']) == ((65800, 'Soldé'), 65800, 0)
    assert (lu['2044'], lu['2072'], lu['rapport']) == ((61100, 0), (61100, 0), (65800, 0, 65800))
    assert (lu['quittance'], lu['phrases']) == (_cases(0, 65800, 65800, 65800, 0), 0)
    assert 'paye-par-locataire' not in str(BeautifulSoup(
        app_test.get(f'/quittances/{id_transaction}').get_data(as_text=True), 'html.parser'))
