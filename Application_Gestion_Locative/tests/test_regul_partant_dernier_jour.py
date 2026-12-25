"""Documentation retirée de la version publique."""
from io import BytesIO

import pytest
from pypdf import PdfReader

from tests.test_regul_partant import (BIEN, ID_REG, SOC, _calcul, _decompte, _dossier, _locataire, _mois, _notice, _page,
                                      _partout, _plat, _sql)

CONGE = "2027-04-01"
PREAVIS = (72387, 59832, -12555)
AU_DEPART = (51871, 42744, -9127)
AU_31_MAI = (60000, 49644, -10356)

def _suivant(db, entree, *, ident="LOC_SUI", bien=BIEN, archive=0, statut="Actif", fin="2033-12-31"):
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail, "
             "statut_locataire, type_charges, archive) VALUES (?, 'SUIVANT FICTIF', ?, ?, ?, ?, 'Provision', ?)",
         (ident, bien, entree, fin, statut, archive))

@pytest.mark.parametrize("entree,attendu", [
    ("2027-06-01", AU_31_MAI),
    ("2027-05-11", AU_DEPART),
    ("2027-05-10", AU_DEPART),
    ("2027-07-01", (72000, 59508, -12492)),
    ("2027-07-02", PREAVIS),
], ids=["le_1er_juin", "le_lendemain", "le_jour_du_depart", "le_dernier_jour", "apres_le_preavis"])
def test_un_suivant_arrete_le_preavis_la_veille_de_son_entree(db_test, app_test, entree, attendu):
    _locataire(db_test, conge=CONGE)
    _suivant(db_test, entree)
    assert _calcul() == attendu

def test_sans_suivant_le_preavis_entier(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge=CONGE)
    assert _calcul() == PREAVIS

def test_un_suivant_archive_ne_compte_pas(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge=CONGE)
    _suivant(db_test, "2027-06-01", archive=1)
    assert _calcul() == PREAVIS

def test_un_entrant_d_un_autre_bien_ne_compte_pas(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge=CONGE)
    _sql(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                  "VALUES ('BIEN_AUTRE', ?, '3 rue Fictive', 30.0, 0)", (SOC,))
    _suivant(db_test, "2027-06-01", bien="BIEN_AUTRE")
    assert _calcul() == PREAVIS

def test_deux_suivants_la_premiere_entree_compte(db_test, app_test):
    _locataire(db_test, conge=CONGE)
    _suivant(db_test, "2027-06-20")
    _suivant(db_test, "2027-06-01", ident="LOC_SUI2", statut="Sorti", fin="2027-06-15")
    assert _calcul() == AU_31_MAI

def test_les_ecrans_et_les_documents_disent_le_31_mai(db_test, app_test):
    _locataire(db_test, conge=CONGE)
    _suivant(db_test, "2027-06-01")
    _partout(app_test, 60000, _mois(*[(m, 12000) for m in range(1, 6)]))
    _dossier(db_test, 60000, 49644)
    for texte in (_notice(app_test), _decompte(app_test)):
        assert _plat("Départ le 10/05/2027 ; loyer et charges dus jusqu'au 31/05/2027.") in texte

def test_parti_le_5_mai_suivant_le_10(db_test, app_test):
    _locataire(db_test, depart="2027-05-05", conge=CONGE)
    _suivant(db_test, "2027-05-10")
    assert _calcul() == (51484, 42408, -9076)
    _dossier(db_test, 51484, 42408)
    for texte in (_notice(app_test), _decompte(app_test)):
        assert _plat("Départ le 05/05/2027 ; loyer et charges dus jusqu'au 09/05/2027.") in texte

@pytest.mark.parametrize("bailleur,expiration,attendu", [
    ("2027-03-01", "2027-09-30", AU_DEPART),
    ("2027-04-01", "2032-12-31", PREAVIS),
    ("2027-04-15", "2032-12-31", PREAVIS),
    ("15/03/2027", "2032-12-31", PREAVIS),
], ids=["avant", "le_meme_jour", "apres", "illisible"])
def test_le_conge_du_bailleur_donne_avant_arrete_au_depart(db_test, app_test, bailleur, expiration, attendu):
    _locataire(db_test, conge=CONGE, conge_bailleur=bailleur, expiration=expiration)
    assert _calcul() == attendu

def test_un_parking_loue_seul_s_arrete_au_depart(db_test, app_test):
    _locataire(db_test, conge=CONGE, type_lot="Parking")
    assert _calcul() == AU_DEPART

@pytest.mark.parametrize("champs,suivant", [
    ({"conge_bailleur": "2027-03-01"}, ""),
    ({}, "2027-05-11"),
    ({"type_lot": "Parking"}, ""),
], ids=["conge_du_bailleur", "suivant_le_lendemain", "parking"])
def test_au_depart_les_documents_n_ajoutent_rien(db_test, app_test, champs, suivant):
    _locataire(db_test, conge=CONGE, **champs)
    if suivant:
        _suivant(db_test, suivant)
    _dossier(db_test, 51871, 42744)
    for texte in (_notice(app_test), _decompte(app_test)):
        assert "518,71" in texte and _plat("dus jusqu'au") not in texte

def _enregistre_puis_suivant(db, envoi=""):
    """Documentation retirée de la version publique."""
    _locataire(db, conge=CONGE)
    _dossier(db, 72387, 59832, envoi=envoi)
    _suivant(db, "2027-06-01")

def _montants_du_dossier(db):
    return _sql(db, "SELECT charges_appelees, charges_reelles FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))

def test_un_suivant_saisi_avant_la_remise_demande_de_refaire_le_dossier(db_test, app_test):
    """Documentation retirée de la version publique."""
    _enregistre_puis_suivant(db_test)
    notice = _page(app_test, f"/regularisation/{ID_REG}/notice")
    pdf = app_test.get(f"/regularisation/{ID_REG}/decompte/pdf")
    decompte = " ".join(p.extract_text() or "" for p in PdfReader(BytesIO(pdf.data)).pages)
    for texte in (_plat(notice), _plat(decompte)):
        assert _plat("Décompte à compléter avant remise") in texte
        assert "598,32" in texte and "496,44" in texte and "723,87" not in texte
    assert _montants_du_dossier(db_test) == [(72387, 59832)]

def test_un_suivant_saisi_apres_la_remise_garde_les_montants(db_test, app_test):
    """Documentation retirée de la version publique."""
    _enregistre_puis_suivant(db_test, envoi="2027-08-01")
    for texte in (_notice(app_test), _decompte(app_test)):
        assert "723,87" in texte and "598,32" in texte and "496,44" not in texte
    assert _montants_du_dossier(db_test) == [(72387, 59832)]
