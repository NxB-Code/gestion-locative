"""Documentation retirée de la version publique."""
from tests.test_bic_a_recettes_dues import _sql
from tests.test_fonc1a_c2_derapprocher import (
    FLUX, LIGNE, MONTANT, _annuler_par_la_fiche, _etat_loyer, _ligne, _paiements, _rapprocher, _semis)

MESSAGE_ECHEC = ("Le rapprochement n'a pas été annulé : l'enregistrement a échoué et rien n'a été modifié. "
                 "Vous pouvez réessayer.")

def _traces(db):
    colonnes = [c[1] for c in _sql(db, "PRAGMA table_info(journal_audit)") if not c[5] and c[1] != 'date_action']
    lignes = _sql(db, f"SELECT {', '.join(colonnes)} FROM journal_audit WHERE type_action = 'derapprochement' "
                      "AND entite_id = ? ORDER BY id_action", (FLUX,))
    return colonnes, lignes

def _empreinte(db):
    """Documentation retirée de la version publique."""
    return (_sql(db, "SELECT * FROM flux_financiers ORDER BY id_transaction"),
            _sql(db, "SELECT * FROM flux_paiements_details ORDER BY id"),
            _sql(db, "SELECT * FROM releve_bancaire ORDER BY id_ligne"),
            _sql(db, "SELECT * FROM locataires ORDER BY id_locataire"),
            _sql(db, "SELECT * FROM journal_audit ORDER BY id_action"))

def test_m1_la_trace_est_celle_qu_enregistrer_action_ecrivait(app_test, db_test):
    _semis(db_test)
    _rapprocher(app_test)
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    assert any('Le paiement enregistré par ce rapprochement a été retiré.' in t for t, _ in reponse.alertes), reponse.alertes
    colonnes, ecrite = _traces(db_test)
    assert len(ecrite) == 1

    from db.operations import enregistrer_action
    from db.ventilation_loyers import statut_du_flux
    statut = statut_du_flux(FLUX)
    enregistrer_action(
        'derapprochement', 'flux', FLUX,
        f"Rapprochement annulé — statut recalculé : {statut} ; paiement du rapprochement retiré",
        detail_avant=f"rapproche=1, ligne_bancaire={LIGNE}",
        detail_apres=f"rapproche=0, statut={statut}")
    _, deux = _traces(db_test)
    assert len(deux) == 2
    assert deux[0] == deux[1], (colonnes, deux)
    assert statut not in ('', 'Soldé')

def test_m1_la_trace_qui_echoue_n_annule_rien(app_test, db_test):
    _semis(db_test)
    _rapprocher(app_test)
    assert _etat_loyer(db_test)[0] == 1 and _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]

    _sql(db_test, "CREATE TRIGGER t_c2d1ba_trace_impossible BEFORE INSERT ON journal_audit "
                  "WHEN NEW.type_action = 'derapprochement' BEGIN SELECT RAISE(ABORT, 'trace impossible'); END")
    avant = _empreinte(db_test)
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    assert _empreinte(db_test) == avant
    assert _etat_loyer(db_test)[0] == 1 and _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]
    assert _ligne(db_test) == [('Rapproché', FLUX, FLUX)]
    textes = [t for t, _ in reponse.alertes]
    assert not any('Rapprochement annulé' in t for t in textes), textes
    assert MESSAGE_ECHEC in textes, textes

    _sql(db_test, "DROP TRIGGER t_c2d1ba_trace_impossible")
    assert _annuler_par_la_fiche(app_test).status_code == 302
    assert _etat_loyer(db_test)[0] == 0 and _paiements(db_test) == []
    assert _ligne(db_test) == [('Non rapproché', None, None)]
    assert len(_traces(db_test)[1]) == 1
