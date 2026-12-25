"""Documentation retirée de la version publique."""
import pytest

from db.loyers import RefusRapprochementManuel, rapprocher_ligne_bancaire_manuellement
from tests.test_bic_a_recettes_dues import _sql
from tests.test_fonc1a_c2_derapprocher import FLUX, LIGNE, _semis
from tests.test_fonc1a_n8_derapprocher_refus_reprise import _tout

MESSAGE = "Ce loyer est archivé : aucun paiement ne peut y être marqué."

def _archiver_par_la_route(app):
    """Documentation retirée de la version publique."""
    reponse = app.post(f'/flux/{FLUX}/supprimer', data={})
    assert reponse.status_code == 302

def _poster_rapprochement(app):
    with app.session_transaction() as session:
        session.pop('_flashes', None)
    reponse = app.post(f'/rapprochement/{LIGNE}/matcher', data={'id_transaction': FLUX})
    with app.session_transaction() as session:
        flashes = [(categorie, str(message)) for categorie, message in session.get('_flashes', [])]
    return reponse, flashes

def test_n8_route_loyer_archive_apres_l_affichage_le_rapprochement_est_refuse_sans_rien_ecrire(app_test, db_test):
    _semis(db_test)
    assert app_test.get('/rapprochement').status_code == 200
    assert _sql(db_test, "SELECT archive, rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(0, 0)]
    _archiver_par_la_route(app_test)
    assert _sql(db_test, "SELECT archive, rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(1, 0)]
    avant = _tout(db_test)
    reponse, flashes = _poster_rapprochement(app_test)
    assert reponse.status_code == 302
    assert flashes == [('warning', MESSAGE)], flashes
    assert _tout(db_test) == avant
    assert _sql(db_test, "SELECT archive, rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(1, 0)]
    assert _sql(db_test, "SELECT statut FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [('Non rapproché',)]
    assert _sql(db_test, "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction = ?", (FLUX,)) == [(0,)]

def test_n8_direct_rapprocher_sur_un_loyer_archive_refuse_et_n_ecrit_rien(app_test, db_test):
    _semis(db_test)
    _sql(db_test, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (FLUX,))
    avant = _tout(db_test)
    with pytest.raises(RefusRapprochementManuel) as refus:
        rapprocher_ligne_bancaire_manuellement(LIGNE, FLUX)
    assert str(refus.value) == MESSAGE
    assert _tout(db_test) == avant

def test_n8_temoin_un_loyer_non_archive_se_rapproche_toujours(app_test, db_test):
    _semis(db_test)
    reponse, flashes = _poster_rapprochement(app_test)
    assert reponse.status_code == 302
    assert [categorie for categorie, _ in flashes] == ['success']
    message = flashes[0][1].replace('\xa0', ' ').replace('\u202f', ' ')
    assert message == 'Virement de 641,23 € rapproché : mars 2026 641,23 €.', message
    assert _sql(db_test, "SELECT archive, rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(0, 1)]
    assert _sql(db_test, "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction = ?", (FLUX,)) == [(1,)]

def test_n8_temoin_direct_un_loyer_non_archive_se_rapproche_toujours(app_test, db_test):
    _semis(db_test)
    resultat = rapprocher_ligne_bancaire_manuellement(LIGNE, FLUX)
    assert resultat['paiement_cree'] is True
    assert _sql(db_test, "SELECT archive, rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(0, 1)]
