"""Documentation retirée de la version publique."""
from tests.test_bic_a_recettes_dues import _sql
from tests.test_fonc1a_montant_euros import REG, _alertes, _semis

MESSAGE_ECHEC = ("Le rapprochement n'a pas été supprimé : l'enregistrement a échoué et rien n'a été modifié. "
                 "Vous pouvez réessayer.")

def _creer_par_la_route(app, db):
    r = app.post(f'/regularisation/{REG}/rapprochement/creer', data={
        'type_flux': 'depense', 'id_flux': 'DEP-G1', 'montant_centimes': '15000', 'methode': 'automatique',
        'score_confiance': '85'})
    assert r.status_code == 302
    (id_rappr, statut), = _sql(db, "SELECT id_rapprochement, statut FROM rapprochements")
    assert _statut_consolide(db) == [('rapprochement_propose',)]
    return id_rappr

def _statut_consolide(db):
    return _sql(db, "SELECT statut_rapprochement FROM regularisations_charges WHERE id_reg = ?", (REG,))

def _empreinte(db):
    return {t: _sql(db, f"SELECT * FROM {t} ORDER BY 1")
            for t in ('rapprochements', 'regularisations_charges', 'depenses', 'journal_audit')}

def _supprimer(app, id_rappr):
    r = app.post(f'/regularisation/{REG}/rapprochement/{id_rappr}/supprimer', data={})
    assert r.status_code == 302
    return r

def test_nominal_suppression_et_statut_consolide_ensemble(app_test, db_test):
    _semis(db_test)
    id_rappr = _creer_par_la_route(app_test, db_test)
    r = _supprimer(app_test, id_rappr)
    assert _sql(db_test, "SELECT COUNT(*) FROM rapprochements") == [(0,)]
    assert _statut_consolide(db_test) == [('non_rapproche',)]
    textes = _alertes(app_test.get(r.headers['Location']))
    assert any('Rapprochement supprimé.' in t for t in textes), textes

def test_panne_du_recalcul_rien_n_est_supprime(app_test, db_test, monkeypatch):
    _semis(db_test)
    id_rappr = _creer_par_la_route(app_test, db_test)
    import db.rapprochement_regularisation as module
    reel = module.calculer_statut_consolide

    def recalcul_en_panne(id_reg, _connexion=None):
        reel(id_reg, _connexion=_connexion)
        raise RuntimeError('recalcul impossible')

    avant = _empreinte(db_test)
    monkeypatch.setattr(module, 'calculer_statut_consolide', recalcul_en_panne)
    r = _supprimer(app_test, id_rappr)
    monkeypatch.setattr(module, 'calculer_statut_consolide', reel)
    assert _empreinte(db_test) == avant
    assert _statut_consolide(db_test) == [('rapprochement_propose',)]
    textes = _alertes(app_test.get(r.headers['Location']))
    assert MESSAGE_ECHEC in textes, textes
    assert not any('Rapprochement supprimé' in t for t in textes), textes

    _supprimer(app_test, id_rappr)
    assert _sql(db_test, "SELECT COUNT(*) FROM rapprochements") == [(0,)]
    assert _statut_consolide(db_test) == [('non_rapproche',)]
