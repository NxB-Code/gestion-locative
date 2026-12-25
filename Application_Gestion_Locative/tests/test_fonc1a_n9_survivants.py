"""Documentation retirée de la version publique."""
import sqlite3

from db.operations import AnnulationEchouee
from routes.locatif._vues_contextuelles import MESSAGE_RESULTAT_A_VERIFIER
from tests.test_bic_a_recettes_dues import _bien, _flux, _locataire, _societe, _sql
from tests.test_fonc1a_c2_derapprocher import BIEN, FLUX, LIGNE, LOC, SOC, _a_la_main, _etat_loyer, _ligne, _paiements
from tests.test_fonc1a_c2bp_regularisation import MESSAGE_ECHEC, _creer_par_la_route, _statut_consolide, _supprimer
from tests.test_fonc1a_montant_euros import REG, _semis as _semis_regularisation
from tests.test_fonc1a_n8_derapprocher_refus_reprise import _tout

A_LA_MAIN = 10000
BANQUE = 9900

def _flashes(app):
    """Documentation retirée de la version publique."""
    with app.session_transaction() as session:
        return [(categorie, str(message)) for categorie, message in session.pop('_flashes', [])]

def _paiements_complets(db):
    return _sql(db, "SELECT * FROM flux_paiements_details WHERE id_transaction = ? ORDER BY id", (FLUX,))

def test_n9_annuler_un_rapprochement_approche_l_encaisse_redevient_la_somme_des_paiements_restants(app_test, db_test):

    _societe(db_test, SOC, 'LMNP', 0)
    _bien(db_test, BIEN, SOC)
    _locataire(db_test, LOC, BIEN)
    _flux(db_test, LOC, '2026-03', loyer=60000, charges=4123)
    _sql(db_test, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut, "
                  "id_transaction, id_transaction_matched) VALUES (?, ?, '2026-03-05', 'VIR DIVERS', ?, 'credit', "
                  "'Non rapproché', '', '')", (LIGNE, SOC, BANQUE))
    _a_la_main(app_test, A_LA_MAIN)
    a_la_main = _paiements_complets(db_test)
    assert _paiements(db_test) == [('Remis en main propre', A_LA_MAIN)]
    assert _etat_loyer(db_test)[1] == A_LA_MAIN

    _sql(db_test, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement, "
                  "reference_paiement) VALUES (?, '2026-03-05', ?, 'Virement bancaire', ?)",
         (FLUX, BANQUE, f'Rapprochement auto #{LIGNE}'))
    _sql(db_test, "UPDATE flux_financiers SET rapproche=1, total_encaisse_reel=? WHERE id_transaction=?",
         (A_LA_MAIN + BANQUE, FLUX))
    _sql(db_test, "UPDATE releve_bancaire SET statut='Rapproché (approx)', id_transaction=?, id_transaction_matched=?, "
                  "score_confiance=70 WHERE id_ligne=?", (FLUX, FLUX, LIGNE))
    assert _ligne(db_test) == [('Rapproché (approx)', FLUX, FLUX)]
    assert _paiements(db_test) == [('Remis en main propre', A_LA_MAIN), (f'Rapprochement auto #{LIGNE}', BANQUE)]

    reponse = app_test.post(f'/rapprochement/{LIGNE}/annuler', data={})
    assert reponse.status_code == 302
    assert ('success', "Rapprochement annulé. La ligne est de nouveau à traiter.") in _flashes(app_test)

    assert _paiements(db_test) == [('Remis en main propre', A_LA_MAIN)]
    assert _paiements_complets(db_test) == a_la_main
    rapproche, encaisse = _etat_loyer(db_test)[0], _etat_loyer(db_test)[1]
    assert encaisse == A_LA_MAIN and encaisse != 0
    assert rapproche == 0
    assert _sql(db_test, "SELECT COALESCE(SUM(montant_paye), 0) FROM flux_paiements_details WHERE id_transaction = ?", (FLUX,)) == [(encaisse,)]
    assert _ligne(db_test) == [('Non rapproché', None, None)]

def test_n9_suppression_d_un_rapprochement_de_regularisation_echec_autre_message_a_verifier_rien_n_est_ecrit(
        app_test, db_test, monkeypatch):
    _semis_regularisation(db_test)
    id_rappr = _creer_par_la_route(app_test, db_test)
    assert [c for c, _ in _flashes(app_test)] == ['success']
    import routes.locatif.regularisations as route
    reel = route.supprimer_rapprochement

    def en_panne(_id_rapprochement):
        raise RuntimeError("panne autre qu'AnnulationEchouee")

    assert not issubclass(RuntimeError, AnnulationEchouee)
    avant = _tout(db_test)
    monkeypatch.setattr(route, 'supprimer_rapprochement', en_panne)
    reponse = _supprimer(app_test, id_rappr)
    flashes = _flashes(app_test)
    monkeypatch.setattr(route, 'supprimer_rapprochement', reel)

    assert reponse.headers['Location'].endswith(f'/regularisation/{REG}/rapprochement'), reponse.headers['Location']
    assert flashes == [('warning', MESSAGE_RESULTAT_A_VERIFIER)], flashes
    assert all(MESSAGE_ECHEC not in texte for _, texte in flashes)
    assert _tout(db_test) == avant
    assert _statut_consolide(db_test) == [('rapprochement_propose',)]

    _supprimer(app_test, id_rappr)
    assert _sql(db_test, "SELECT COUNT(*) FROM rapprochements") == [(0,)]
