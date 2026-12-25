"""Documentation retirée de la version publique."""
import routes.flux as rf
from db.core import get_db_context
from tests.test_bic_a_recettes_dues import _sql
from tests.test_fonc1a_c2_derapprocher import FLUX, LOC, _rapprocher, _semis
from tests.test_fonc1a_n8_derapprocher_refus_reprise import _tout

MESSAGE = "Impossible d'archiver un flux déjà rapproché bancairement. Annulez d'abord le rapprochement."

def _poster_archivage(app):
    with app.session_transaction() as session:
        session.pop('_flashes', None)
    reponse = app.post(f'/flux/{FLUX}/supprimer', data={})
    with app.session_transaction() as session:
        flashes = [(categorie, str(message)) for categorie, message in session.get('_flashes', [])]
    return reponse, flashes

def _archiver_direct():
    with get_db_context(commit=True) as conn:
        return rf._archiver_flux(conn, FLUX, LOC, (), '127.0.0.1')

def test_n8_route_loyer_rapproche_apres_la_lecture_de_la_route_l_archivage_est_refuse_sans_rien_ecrire(
        app_test, db_test, monkeypatch):
    _semis(db_test)
    instantane = rf.get_transaction(FLUX)
    assert instantane['rapproche'] == 0 and not instantane['archive']
    _rapprocher(app_test)
    assert _sql(db_test, "SELECT rapproche, archive FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(1, 0)]
    monkeypatch.setattr(rf, 'get_transaction', lambda _id: instantane)
    avant = _tout(db_test)
    reponse, flashes = _poster_archivage(app_test)
    assert reponse.status_code == 302 and reponse.headers['Location'] == '/flux'
    assert flashes == [('danger', MESSAGE)], flashes
    assert _tout(db_test) == avant
    assert _sql(db_test, "SELECT archive, rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(0, 1)]

def test_n8_direct_archiver_flux_sur_un_loyer_rapproche_rend_le_refus_distinct_et_n_ecrit_rien(app_test, db_test):
    _semis(db_test)
    _rapprocher(app_test)
    avant = _tout(db_test)
    resultat = _archiver_direct()
    assert resultat == rf.ARCHIVAGE_REFUSE_RAPPROCHE
    assert resultat not in (None, False, True)
    assert _tout(db_test) == avant

def test_n8_temoin_un_loyer_non_rapproche_s_archive_toujours(app_test, db_test):
    _semis(db_test)
    assert _sql(db_test, "SELECT rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(0,)]
    reponse, flashes = _poster_archivage(app_test)
    assert reponse.status_code == 302
    assert [categorie for categorie, _ in flashes] == ['success'] and 'Flux archivé avec succès.' in flashes[0][1]
    assert _sql(db_test, "SELECT archive FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(1,)]
    assert _sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'ARCHIVER' AND entite_id = ?", (FLUX,)) == [(1,)]

def test_n8_temoin_direct_un_loyer_non_rapproche_rend_true(app_test, db_test):
    _semis(db_test)
    assert _archiver_direct() is True
