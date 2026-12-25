"""Documentation retirée de la version publique."""
import pytest

from tests.test_banque_trim import (BIEN, DEC, MOIS_DU, NOV, OCT, SOC, _banque, _derapprocher, _payer, _photo, _rapprocher, _semis,
                                    idf)
from tests.test_bic_a_recettes_dues import _sql

TROIS = {idf(OCT), idf(NOV), idf(DEC)}
PANNE = 'Contrôles avant clôture indisponibles'

def a_rapprocher():
    """Documentation retirée de la version publique."""
    from services.cockpit_pre_comptabilite import _compteurs_flux, _mouvements_prioritaires
    from services.comptabilite_alertes import flux_non_rapproches
    from services.comptabilite_controle import _section_e_flux_bien
    from services.preparation_fiscale_assistee import _compteurs_flux_visibles
    alertes = {f['id_flux'] for f in flux_non_rapproches(SOC, 2026)}
    bien = {f['id_transaction'] for f in _section_e_flux_bien(BIEN, 2026)['non_rapproches'] if f['total_encaisse_reel']}
    cockpit = {m['id_transaction'] for m in _mouvements_prioritaires(SOC, 2026)}
    assert alertes == bien == cockpit
    dossier = {'societe': {'id_societe': SOC}}
    assert _compteurs_flux(SOC, 2026)['non_rapproches'] == len(alertes)
    assert _compteurs_flux_visibles(dossier, 2026)['non_rapproches'] == len(alertes)
    return alertes

def _trois_mois_payes(app, db):
    _semis(db)
    for mois in (OCT, NOV, DEC):
        _payer(app, idf(mois), MOIS_DU, '2026-10-08')

def test_un_loyer_relie_n_est_plus_reclame_et_les_autres_le_restent(app_test, db_test):
    _trois_mois_payes(app_test, db_test)
    assert a_rapprocher() == TROIS

    _banque(db_test, 'R1', '2026-10-10', MOIS_DU)
    _rapprocher(app_test, 'R1', idf(OCT))

    assert a_rapprocher() == {idf(NOV), idf(DEC)}

def test_un_virement_de_trois_mois_eteint_les_trois_et_le_delier_les_rend(app_test, db_test):
    _trois_mois_payes(app_test, db_test)
    _banque(db_test, 'R3', '2026-10-10', 3 * MOIS_DU)
    _rapprocher(app_test, 'R3', idf(OCT))
    avant = _photo(db_test)

    assert a_rapprocher() == set()
    assert _photo(db_test) == avant

    _derapprocher(app_test, idf(OCT))
    assert a_rapprocher() == TROIS

def test_un_encaisse_que_la_banque_ne_couvre_pas_en_entier_reste_reclame(app_test, db_test):
    _trois_mois_payes(app_test, db_test)
    _banque(db_test, 'R3', '2026-10-10', 3 * MOIS_DU)
    _rapprocher(app_test, 'R3', idf(OCT))
    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = total_encaisse_reel + 5000 WHERE id_transaction = ?", (idf(NOV),))

    assert a_rapprocher() == {idf(NOV)}

def test_les_comptes_du_cockpit_ne_descendent_jamais_sous_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    from services.cockpit_pre_comptabilite import _compteurs_flux
    _trois_mois_payes(app_test, db_test)
    _banque(db_test, 'R3', '2026-10-10', 3 * MOIS_DU)
    _rapprocher(app_test, 'R3', idf(OCT))

    comptes = _compteurs_flux(SOC, 2026)

    assert (comptes['encaisses'], comptes['rapproches'], comptes['non_rapproches']) == (3, 3, 0)

def test_un_loyer_marque_paye_et_non_relie_se_voit_aux_controles_et_a_faire(app_test, db_test):
    _semis(db_test, (OCT,))
    assert app_test.post(f'/flux/{idf(OCT)}/marquer_paye', data={'date_encaissement': '2026-10-03'}).status_code == 302

    page = app_test.get(f'/comptabilite/cockpit/{SOC}?annee=2026')

    texte = page.get_data(as_text=True)
    assert page.status_code == 200 and 'Erreur de lecture du cockpit' not in texte
    assert '1 loyer encaissé reste à rapprocher.' in texte
    a_faire = app_test.get(f'/a-traiter?id_societe={SOC}&annee=2026').get_data(as_text=True)
    assert '1 loyer encaissé à rapprocher' in a_faire and PANNE not in a_faire

def test_a_faire_dit_que_les_controles_sont_en_panne(app_test, db_test, monkeypatch):
    def en_panne(*_):
        raise RuntimeError('lecture coupée')
    _semis(db_test, (OCT,))
    monkeypatch.setattr('services.a_traiter.construire_cockpit_entite', en_panne)

    page = app_test.get(f'/a-traiter?id_societe={SOC}&annee=2026')

    assert page.status_code == 200 and PANNE in page.get_data(as_text=True)

def test_l_ecran_des_rapprochements_ne_reclame_plus_les_loyers_relies(app_test, db_test):
    _trois_mois_payes(app_test, db_test)
    adresse, vide = f'/comptabilite/rapprochements?id_societe={SOC}&annee=2026', 'Aucun flux en attente pour ce filtre.'
    assert vide not in app_test.get(adresse).get_data(as_text=True)

    _banque(db_test, 'R3', '2026-10-10', 3 * MOIS_DU)
    _rapprocher(app_test, 'R3', idf(OCT))

    assert vide in app_test.get(adresse).get_data(as_text=True)

def test_une_lecture_impossible_laisse_les_loyers_a_rapprocher(app_test, db_test, monkeypatch):
    import db.rapprochement_loyers as module
    _trois_mois_payes(app_test, db_test)
    _banque(db_test, 'R3', '2026-10-10', 3 * MOIS_DU)
    _rapprocher(app_test, 'R3', idf(OCT))

    def illisible(*_):
        raise RuntimeError('lecture coupée')
    monkeypatch.setattr(module, 'comptes_des_paiements', illisible)

    assert a_rapprocher() == {idf(NOV), idf(DEC)}

@pytest.mark.parametrize('ids', [[], [None, ''], ['INCONNU']])
def test_aucun_loyer_a_dire(app_test, db_test, ids):
    from db.rapprochement_loyers import loyers_confirmes_par_un_virement
    assert loyers_confirmes_par_un_virement(ids) == set()
