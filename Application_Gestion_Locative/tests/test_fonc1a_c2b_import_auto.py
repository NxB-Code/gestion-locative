"""Documentation retirée de la version publique."""
import io

from tests.test_bic_a_recettes_dues import _sql
from tests.test_fonc1a_c2_derapprocher import (
    FLUX, LOC, MONTANT, SOC, _a_la_main, _annuler_par_la_fiche, _etat_loyer, _paiements, _semis)

CSV_DU_RELEVE = "Date;Libellé;Montant\n05/03/2026;VIR LOCATAIRE TEST;641,23\n"

def _importer_le_releve(app, db):
    """Documentation retirée de la version publique."""
    _sql(db, "DELETE FROM releve_bancaire")
    reponse = app.post('/rapprochement/upload', data={
        'id_societe': SOC, 'importer_tout_historique': '1',
        'fichier': (io.BytesIO(CSV_DU_RELEVE.encode('utf-8')), 'releve.csv')},
        content_type='multipart/form-data', follow_redirects=True)
    assert reponse.status_code == 200
    (ligne,) = _sql(db, "SELECT id_ligne, statut, id_transaction, id_transaction_matched, montant, date_operation "
                        "FROM releve_bancaire WHERE id_societe = ?", (SOC,))
    return ligne

def test_d2a_import_sans_paiement_a_ecrire_l_annulation_ne_retire_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _a_la_main(app_test, montant=MONTANT, mode='Chèque')
    avant = _etat_loyer(db_test)
    assert avant == (0, MONTANT, 'Soldé', MONTANT) and _paiements(db_test) == [('Remis en main propre', MONTANT)]
    ligne = _importer_le_releve(app_test, db_test)
    assert (ligne[1], ligne[2], ligne[3], ligne[4], ligne[5][:10]) == ('Rapproché', FLUX, FLUX, MONTANT, '2026-03-05')
    assert _etat_loyer(db_test)[0] == 1
    assert _paiements(db_test) == [('Remis en main propre', MONTANT)]
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    assert not any('a été retiré' in texte for texte, _liens in reponse.alertes), reponse.alertes
    assert _paiements(db_test) == [('Remis en main propre', MONTANT)]
    assert _etat_loyer(db_test) == avant
    assert _sql(db_test, "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?",
                (ligne[0],)) == [('Non rapproché', None, None)]

def test_m5_import_avec_paiement_auto_l_annulation_retire_le_paiement_auto(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _sql(db_test, "UPDATE locataires SET identite_complete = 'Locataire Test' WHERE id_locataire = ?", (LOC,))
    avant = _etat_loyer(db_test)
    assert avant[:2] == (0, 0) and _paiements(db_test) == []
    ligne = _importer_le_releve(app_test, db_test)
    assert (ligne[1], ligne[2], ligne[3]) == ('Rapproché (nom)', FLUX, FLUX)
    assert _paiements(db_test) == [(f'Rapprochement auto #{ligne[0]}', MONTANT)]
    assert _etat_loyer(db_test)[:3] == (1, MONTANT, 'Soldé')
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    assert any('Le paiement enregistré par ce rapprochement a été retiré.' in texte for texte, _liens in reponse.alertes), reponse.alertes
    assert _paiements(db_test) == []
    assert _etat_loyer(db_test) == avant
    assert _sql(db_test, "SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?",
                (ligne[0],)) == [('Non rapproché', None, None)]
