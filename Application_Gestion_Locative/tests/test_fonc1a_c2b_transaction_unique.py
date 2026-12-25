"""Documentation retirée de la version publique."""
import routes.flux as routes_flux
from tests.test_bic_a_recettes_dues import _sql
from tests.test_fonc1a_c2_derapprocher import (
    FLUX, LIGNE, MONTANT, _annuler_par_la_fiche, _etat_loyer, _ligne, _paiements, _rapprocher, _semis)

def _empreinte(db):
    """Documentation retirée de la version publique."""
    return (_sql(db, "SELECT * FROM flux_financiers ORDER BY id_transaction"),
            _sql(db, "SELECT * FROM flux_paiements_details ORDER BY id"),
            _sql(db, "SELECT * FROM releve_bancaire ORDER BY id_ligne"),
            _sql(db, "SELECT * FROM locataires ORDER BY id_locataire"),
            _sql(db, "SELECT type_action, entite_type, entite_id, description, detail_avant, detail_apres FROM journal_audit "
                     "WHERE entite_id IN (?, ?) ORDER BY id_action", (FLUX, LIGNE)))

def test_m1_une_panne_apres_le_retrait_du_paiement_n_ecrit_rien(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _rapprocher(app_test)
    assert _etat_loyer(db_test)[0] == 1 and _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]
    assert _ligne(db_test) == [('Rapproché', FLUX, FLUX)]
    reel = routes_flux.supprimer_paiement_detail
    appels = []

    def retire_puis_panne(id_transaction, id_detail, **options):
        appels.append(options)
        reel(id_transaction, id_detail, **options)
        raise RuntimeError('panne au milieu de l\'annulation')

    monkeypatch.setattr(routes_flux, 'supprimer_paiement_detail', retire_puis_panne)
    avant = _empreinte(db_test)
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    assert len(appels) == 1 and appels[0].get('_connexion') is not None
    assert _empreinte(db_test) == avant
    assert _etat_loyer(db_test)[0] == 1 and _paiements(db_test) == [(f'Rapprochement manuel #{LIGNE}', MONTANT)]
    assert _ligne(db_test) == [('Rapproché', FLUX, FLUX)]
    (texte, _liens), = reponse.alertes
    assert "Le rapprochement n'est pas annulé" in texte and "Rien n'a été modifié." in texte

def test_m1_apres_la_panne_le_geste_se_rejoue_et_aboutit(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    _rapprocher(app_test)
    reel = routes_flux.supprimer_paiement_detail

    def retire_puis_panne(id_transaction, id_detail, **options):
        reel(id_transaction, id_detail, **options)
        raise RuntimeError('panne')

    monkeypatch.setattr(routes_flux, 'supprimer_paiement_detail', retire_puis_panne)
    _annuler_par_la_fiche(app_test)
    monkeypatch.setattr(routes_flux, 'supprimer_paiement_detail', reel)
    reponse = _annuler_par_la_fiche(app_test)
    assert reponse.status_code == 302
    assert any('Le paiement enregistré par ce rapprochement a été retiré.' in t for t, _ in reponse.alertes), reponse.alertes
    assert _etat_loyer(db_test)[0] == 0 and _paiements(db_test) == []
    assert _ligne(db_test) == [('Non rapproché', None, None)]
