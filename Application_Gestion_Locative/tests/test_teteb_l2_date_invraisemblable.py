"""Documentation retirée de la version publique."""
import sqlite3
import uuid
from datetime import date

import pytest

from db.loyers import generer_flux_mensuels
from tests.test_ca1_1_quittances_ventilation import LOC, _seed

MOIS = '2027-01'
ID = f'Q-{MOIS}-{LOC}'
MONTANT = 64631
BON = '2027-01-05'
FAUX = ['2026-01-10', '0027-01-10']
ENTAME = 'Attention : ce paiement est daté du'

class _Jour(date):
    """Documentation retirée de la version publique."""
    @classmethod
    def today(cls):
        return cls(2027, 4, 20)

@pytest.fixture
def jour(monkeypatch):
    for chemin in ('routes.flux.date', 'validators.date', 'db.loyers.date'):
        monkeypatch.setattr(chemin, _Jour)
    monkeypatch.setattr('db.journal_clotures.aujourdhui_defaut', lambda: '2027-03-15')

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        resultat = conn.execute(requete, params).fetchall()
        conn.commit()
        return resultat
    finally:
        conn.close()

def _phrase(saisie, mois='janvier 2027', liaison='de '):
    jj_mm_aaaa = f'{saisie[8:]}/{saisie[5:7]}/{saisie[:4]}'
    return (f"Attention : ce paiement est daté du {jj_mm_aaaa}, plus de trois mois avant le loyer {liaison}{mois}. "
            "Il a bien été enregistré : si l'année est fausse, corrigez-la dans « Détail paiements ».")

def _avertissements(client):
    with client.session_transaction() as session:
        return [m for categorie, m in session.get('_flashes', []) if categorie == 'warning' and m.startswith(ENTAME)]

def _oublier(client):
    with client.session_transaction() as session:
        session.pop('_flashes', None)

def _loyer(db, mois=MOIS):
    _seed(db)
    generer_flux_mensuels(mois)

def _formulaire(saisie, mois=MOIS):
    return {'id_locataire': LOC, 'mois_facturation': mois, 'loyer_hc_appele': '600.00', 'charges_appelees': '46.31',
            'total_encaisse_reel': '646.31', 'date_encaissement': saisie, 'type_document': 'Quittance', 'notes_paiement': ''}

def _payer(client, saisie, id_flux=ID):
    return client.post(f'/flux/{id_flux}/paiement', data={'montant': '646.31', 'date_paiement': saisie,
                                                          'mode_paiement': 'Virement', 'soumission_paiement': uuid.uuid4().hex})

def _ecrit(db, saisie, id_flux=ID):
    """Documentation retirée de la version publique."""
    assert _sql(db, "SELECT total_encaisse_reel, date_encaissement FROM flux_financiers WHERE id_transaction=?",
                (id_flux,)) == [(MONTANT, saisie)]
    assert _sql(db, "SELECT montant_paye, date_paiement FROM flux_paiements_details WHERE id_transaction=?",
                (id_flux,)) == [(MONTANT, saisie)]

@pytest.mark.parametrize('saisie', FAUX)
def test_ajouter_un_loyer(db_test, app_test, jour, saisie):
    _seed(db_test)
    r = app_test.post('/flux/ajouter', data=dict(_formulaire(saisie), id_transaction='TB2-AJ'))
    assert r.status_code == 302
    _ecrit(db_test, saisie, 'TB2-AJ')
    assert _avertissements(app_test) == [_phrase(saisie)]

@pytest.mark.parametrize('saisie', FAUX)
def test_modifier_un_loyer(db_test, app_test, jour, saisie):
    _loyer(db_test)
    r = app_test.post(f'/flux/{ID}/modifier', data=_formulaire(saisie))
    assert r.status_code == 302
    _ecrit(db_test, saisie)
    assert _avertissements(app_test) == [_phrase(saisie)]

@pytest.mark.parametrize('saisie', FAUX)
def test_detail_paiements(db_test, app_test, jour, saisie):
    _loyer(db_test)
    assert _payer(app_test, saisie).status_code == 302
    _ecrit(db_test, saisie)
    assert _avertissements(app_test) == [_phrase(saisie)]

@pytest.mark.parametrize('saisie', FAUX)
def test_corriger_une_ligne(db_test, app_test, jour, saisie):
    _loyer(db_test)
    assert _payer(app_test, BON).status_code == 302
    assert _avertissements(app_test) == []
    _oublier(app_test)
    ligne = _sql(db_test, "SELECT id FROM flux_paiements_details WHERE id_transaction=?", (ID,))[0][0]
    r = app_test.post(f'/flux/{ID}/paiement/{ligne}/corriger', data={'montant': '646.31', 'date_paiement': saisie})
    assert r.status_code == 302
    _ecrit(db_test, saisie)
    assert _avertissements(app_test) == [_phrase(saisie)]

@pytest.mark.parametrize('saisie', FAUX)
def test_dater_un_encaisse_sans_date(db_test, app_test, jour, saisie):
    _loyer(db_test)
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement=NULL WHERE id_transaction=?",
         (MONTANT, ID))
    r = app_test.post(f'/flux/{ID}/paiement/dater', data={'montant': '646.31', 'date_paiement': saisie})
    assert r.status_code == 302
    assert _sql(db_test, "SELECT montant_paye, date_paiement FROM flux_paiements_details WHERE id_transaction=?",
                (ID,)) == [(MONTANT, saisie)]
    assert _avertissements(app_test) == [_phrase(saisie)]

def test_marquer_paye(db_test, app_test, jour):
    _loyer(db_test)
    r = app_test.post(f'/flux/{ID}/marquer_paye', data={'date_encaissement': FAUX[0]})
    assert r.status_code == 302
    _ecrit(db_test, FAUX[0])
    assert _avertissements(app_test) == [_phrase(FAUX[0])]

def test_marquer_paye_a_la_bonne_date_ne_dit_rien(db_test, app_test, jour):
    _loyer(db_test)
    assert app_test.post(f'/flux/{ID}/marquer_paye', data={'date_encaissement': BON}).status_code == 302
    _ecrit(db_test, BON)
    assert _avertissements(app_test) == []

@pytest.mark.parametrize('saisie,averti', [('2026-10-03', False), ('2026-10-02', True)], ids=['90_jours', '91_jours'])
def test_la_borne_de_90_jours(db_test, app_test, jour, saisie, averti):
    _loyer(db_test)
    assert _payer(app_test, saisie).status_code == 302
    _ecrit(db_test, saisie)
    assert _avertissements(app_test) == ([_phrase(saisie)] if averti else [])

@pytest.mark.parametrize('mois,saisie', [(MOIS, '2026-12-28'), ('2027-03', '2027-01-05'), (MOIS, '2027-04-10')],
                         ids=['janvier_recu_fin_decembre', 'trimestre_paye_d_avance', 'retard'])
def test_sans_avertissement(db_test, app_test, jour, mois, saisie):
    _loyer(db_test, mois)
    id_flux = f'Q-{mois}-{LOC}'
    assert _payer(app_test, saisie, id_flux).status_code == 302
    _ecrit(db_test, saisie, id_flux)
    assert _avertissements(app_test) == []

def test_l_elision_devant_avril(db_test, app_test, jour):
    _loyer(db_test, '2027-04')
    assert _payer(app_test, '2026-04-10', f'Q-2027-04-{LOC}').status_code == 302
    assert _avertissements(app_test) == [_phrase('2026-04-10', 'avril 2027', "d'")]

@pytest.mark.parametrize('saisie,mois', [('', MOIS), ('10/01/2026', MOIS), ('2026-01-10', ''), ('2026-01-10', None),
                                         ('2026-01-10', '2027-13')])
def test_date_ou_mois_illisible_ni_avertissement_ni_erreur(saisie, mois):
    from routes.flux import _avertissements_saisie_encaissement
    assert [a for a in _avertissements_saisie_encaissement(saisie, None, mois) if a.startswith(ENTAME)] == []
