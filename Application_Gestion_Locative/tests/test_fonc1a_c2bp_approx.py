"""Documentation retirée de la version publique."""
import sqlite3

from db.operations import tenter_rapprochement_auto
from tests.test_bic_a_recettes_dues import _sql
from tests.test_mission_r06_rapprochement_visible import _insert_bien_locataire_flux, _insert_societe
from tests.aides_neutres_fonc1a_suppr import _alertes

LIGNE = 'RB_P'
FLUX = 'FLUX_LOC_A_2026-03'
MESSAGE_ECHEC = ("Le rapprochement n'a pas été annulé : l'enregistrement a échoué et rien n'a été modifié. "
                 "Vous pouvez réessayer.")
MESSAGE_SUCCES = "Rapprochement annulé. La ligne est de nouveau à traiter."

def _semis_approx(db):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn)
        _insert_bien_locataire_flux(conn, total_appele=50000)
        conn.execute("INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut) "
                     "VALUES (?, 'SOC_A', '2026-03-05', 'Vir loyer approx', 49850, 'credit', 'Non rapproché')", (LIGNE,))
        conn.commit()
        conn.execute("UPDATE releve_bancaire SET statut='Rapproché (approx)', id_transaction=?, id_transaction_matched=?, "
                     "score_confiance=70 WHERE id_ligne=?", (FLUX, FLUX, LIGNE))
        conn.execute("UPDATE flux_financiers SET rapproche=1 WHERE id_transaction=?", (FLUX,))
        conn.commit()
    finally:
        conn.close()
    assert _sql(db, "SELECT statut, id_transaction FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [
        ('Rapproché (approx)', FLUX)]

def _empreinte(db):
    return {t: _sql(db, f"SELECT * FROM {t} ORDER BY 1")
            for t in ('releve_bancaire', 'flux_financiers', 'flux_paiements_details', 'journal_audit')}

def _traces(db, id_ligne):
    colonnes = [c[1] for c in _sql(db, "PRAGMA table_info(journal_audit)") if not c[5] and c[1] not in ('date_action', 'entite_id')]
    return colonnes, _sql(db, f"SELECT {', '.join(colonnes)} FROM journal_audit WHERE type_action = 'derapprochement' "
                              "AND entite_type = 'releve_bancaire' AND entite_id = ?", (id_ligne,))

def _annuler(app, db):
    reponse = app.post(f'/rapprochement/{LIGNE}/annuler', data={})
    assert reponse.status_code == 302
    return reponse

def test_nominal_tout_est_ecrit_trace_comprise_une_seule_fois(app_test, db_test):
    _semis_approx(db_test)
    (encaisse,), = _sql(db_test, "SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?", (FLUX,))
    reponse = _annuler(app_test, db_test)
    assert _sql(db_test, "SELECT statut, id_transaction FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [('Non rapproché', None)]
    assert _sql(db_test, "SELECT rapproche FROM flux_financiers WHERE id_transaction = ?", (FLUX,)) == [(0,)]
    colonnes, ecrite = _traces(db_test, LIGNE)
    assert len(ecrite) == 1

    from db.operations import enregistrer_action
    enregistrer_action('derapprochement', 'releve_bancaire', 'RB_REF',
                       f"Rapprochement automatique (±2€) annulé — ligne {LIGNE} → {FLUX}",
                       detail_avant=f"statut=Rapproché (approx), id_transaction={FLUX}, encaisse={encaisse or 0}",
                       detail_apres=f"statut=Non rapproché, encaisse={encaisse or 0}")
    _, reference = _traces(db_test, 'RB_REF')
    assert len(reference) == 1
    assert ecrite == reference, (colonnes, ecrite, reference)
    textes = [t for t, _ in _alertes(app_test.get(reponse.headers['Location']))]
    assert MESSAGE_SUCCES in textes, textes

def test_panne_de_la_trace_rien_n_est_annule(app_test, db_test):
    _semis_approx(db_test)
    _sql(db_test, "CREATE TRIGGER t_c2bp_trace_impossible BEFORE INSERT ON journal_audit "
                  "WHEN NEW.type_action = 'derapprochement' AND NEW.entite_type = 'releve_bancaire' "
                  "BEGIN SELECT RAISE(ABORT, 'trace impossible'); END")
    avant = _empreinte(db_test)
    reponse = _annuler(app_test, db_test)
    assert _empreinte(db_test) == avant
    textes = [t for t, _ in _alertes(app_test.get(reponse.headers['Location']))]
    assert MESSAGE_ECHEC in textes, textes
    assert MESSAGE_SUCCES not in textes, textes
    assert not any('Résultat à vérifier' in t for t in textes), textes

    _sql(db_test, "DROP TRIGGER t_c2bp_trace_impossible")
    _annuler(app_test, db_test)
    assert _sql(db_test, "SELECT statut FROM releve_bancaire WHERE id_ligne = ?", (LIGNE,)) == [('Non rapproché',)]
    assert len(_traces(db_test, LIGNE)[1]) == 1
