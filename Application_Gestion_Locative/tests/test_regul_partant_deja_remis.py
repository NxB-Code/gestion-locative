"""Documentation retirée de la version publique."""
import pytest

from tests.test_regul_partant import (ANNEE, BIEN, DEPART, ID_REG, LOC, _calcul, _decompte, _dossier, _locataire, _notice, _page,
                                      _plat, _sql)

REMIS = "2027-08-01"

def _relouer(db, entree):
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
             "type_charges, archive) VALUES ('LOC_SUIVANT', 'SUIVANT FICTIF', ?, ?, 'Actif', 'Provision', 0)", (BIEN, entree))

def _aucun_loyer_du(db, *mois):
    for m in mois:
        _sql(db, "UPDATE flux_financiers SET loyer_hc_appele = 0, charges_appelees = 0, total_appele = 0 "
                 "WHERE mois_facturation = ? AND id_locataire = ?", (f"{ANNEE}-{m:02d}", LOC))

@pytest.mark.parametrize("reloue, a_zero, aujourd_hui, du_jusqu_au", [
    ("2027-06-10", (), 52608, "09/06/2027"),
    ("2027-05-11", (), 42744, "10/05/2027"),
    (None, (6, 7), 49644, "31/05/2027"),
], ids=["reloue", "reloue_le_lendemain_du_depart", "mois_mis_a_zero"])
def test_un_decompte_deja_remis_garde_sa_periode(db_test, app_test, reloue, a_zero, aujourd_hui, du_jusqu_au):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    _dossier(db_test, 72387, 59832, envoi=REMIS)
    avant = _notice(app_test), _decompte(app_test)
    if reloue:
        _relouer(db_test, reloue)
    _aucun_loyer_du(db_test, *a_zero)
    assert _calcul()[1] == aujourd_hui
    notice, decompte = _notice(app_test), _decompte(app_test)
    assert decompte == avant[1]
    assert _plat("Période couverte : du 01/01/2027 au 01/07/2027, soit 182 jours sur 365.") in notice
    assert _plat("pour cette période : 49,86 %.") in notice and "Entretien" in notice and "598,32" in notice
    assert _plat(DEPART) in notice and _plat("ne donne pas son total") not in notice
    ecran = _plat(f"Il compte les charges jusqu'au 01/07/2027 ; le locataire ne les doit plus que jusqu'au {du_jusqu_au}.")
    assert ecran in notice and ecran not in avant[0] and ecran not in decompte
    assert _sql(db_test, "SELECT charges_appelees, charges_reelles, ecart FROM regularisations_charges") == [(72387, 59832, -12555)]

def test_un_decompte_remis_avec_un_mois_a_zero_puis_reloue(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    _aucun_loyer_du(db_test, 7)
    assert _calcul()[1] == 59508
    _dossier(db_test, 72000, 59508, envoi=REMIS)
    avant = _decompte(app_test)
    _relouer(db_test, "2027-06-10")
    assert _decompte(app_test) == avant
    assert _plat("au 30/06/2027, soit 181 jours sur 365.") in _notice(app_test)

def test_un_dossier_pas_encore_remis_est_a_refaire_apres_une_relocation(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_regularisation
    _locataire(db_test, conge="2027-04-01")
    _dossier(db_test, 72387, 59832)
    _relouer(db_test, "2027-06-10")
    assert not get_regularisation(ID_REG).get("fin_du_dossier")
    page = _page(app_test, f"/regularisation/{ID_REG}/notice")
    assert "decompte-a-completer" in page and "526,08" in page

def test_un_dossier_arrete_au_depart_n_est_pas_dit_trop_long(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    _dossier(db_test, 84000, 42744, envoi=REMIS)
    notice = _notice(app_test)
    assert _plat("au 10/05/2027, soit 130 jours") in notice and _plat("Il compte les charges jusqu'au") not in notice

def test_un_total_saisi_a_la_main_n_invente_aucune_periode(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    _dossier(db_test, 72387, 50000, envoi=REMIS)
    _relouer(db_test, "2027-06-10")
    notice = _notice(app_test)
    assert _plat("du 01/01/2027 au 09/06/2027") in notice and _plat("ne donne pas son total") in notice
    assert _plat("Il compte les charges jusqu'au") not in notice
