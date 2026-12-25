"""Documentation retirée de la version publique."""
from db.point_de_reprise import message_paiement
from tests.test_bic_a_recettes_dues import _sql
from tests.test_fonc1a_c2_derapprocher import (
    FLUX, LOC, MONTANT, _a_la_main, _annuler_par_la_fiche, _etat_loyer, _paiements, _rapprocher, _semis)
from tests.test_fonc1a_c2b_import_auto import _importer_le_releve

REPRISE = '2026-04'

def _empreinte(db):
    """Documentation retirée de la version publique."""
    return (_sql(db, "SELECT * FROM flux_financiers ORDER BY id_transaction"),
            _sql(db, "SELECT * FROM flux_paiements_details ORDER BY id"),
            _sql(db, "SELECT * FROM releve_bancaire ORDER BY id_ligne"),
            _sql(db, "SELECT type_action, entite_id FROM journal_audit WHERE type_action IN "
                     "('derapprochement', 'paiement_detail_supprime') ORDER BY id_action"))

def test_garde_loyer_introuvable_le_404_de_la_route_et_rien_n_est_ecrit(app_test, db_test):
    _semis(db_test)
    _rapprocher(app_test)
    empreinte = _empreinte(db_test)
    assert _etat_loyer(db_test)[0] == 1 and empreinte[1] != []
    reponse = app_test.post('/flux/FLX-INCONNU-2026-03/derapprocher', data={})
    assert reponse.status_code == 404
    assert _empreinte(db_test) == empreinte
    assert _etat_loyer(db_test)[0] == 1

def test_garde_mois_d_avant_la_reprise_sans_paiement_a_retirer_l_annulation_reussit_comme_avant_le_lot(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _a_la_main(app_test, montant=MONTANT, mode='Chèque')
    avant = _etat_loyer(db_test)
    ligne = _importer_le_releve(app_test, db_test)
    assert (ligne[1], ligne[2], ligne[3]) == ('Rapproché', FLUX, FLUX)
    assert _paiements(db_test) == [('Remis en main propre', MONTANT)]
    assert _etat_loyer(db_test)[0] == 1

    _sql(db_test, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (REPRISE, LOC))
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    textes = [texte for texte, _liens in reponse.alertes]
    garde = ' '.join(message_paiement(REPRISE).split())
    assert not any(garde in texte for texte in textes), textes
    assert any('Rapprochement annulé. Le flux est à nouveau modifiable.' in texte for texte in textes), textes
    assert not any('a été retiré' in texte for texte in textes), textes
    assert _etat_loyer(db_test) == avant and _paiements(db_test) == [('Remis en main propre', MONTANT)]
    assert _sql(db_test, "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?",
                (ligne[0],)) == [('Non rapproché', None, None)]
    assert _sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'derapprochement'") == [(1,)]

def test_garde_mois_d_avant_la_reprise_temoin_sans_reprise_la_meme_annulation_reussit(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _a_la_main(app_test, montant=MONTANT, mode='Chèque')
    ligne = _importer_le_releve(app_test, db_test)
    assert _etat_loyer(db_test)[0] == 1 and ligne[1] == 'Rapproché'
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    assert _etat_loyer(db_test)[0] == 0
    assert _sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'derapprochement'") == [(1,)]
