# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.operations import archiver_locataire

REFUS = "Ce locataire est encore « Actif » : enregistrez d'abord sa sortie, puis archivez-le."
LOC = "loc_v1a"

def _sql(db, requete, params=()):
    with sqlite3.connect(db) as c:
        return c.execute(requete, params).fetchall()

def _semer(db, statut, *, loyer=True, annule=False, paye=True):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_v1a', 'SCI Fictive A', 0)")
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
             "VALUES ('bien_v1a', 'soc_v1a', '1 rue Fictive', 40.0, 0)")
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
             "loyer_hc_bail, charges_bail, solde_ouverture) VALUES (?, 'Preneur Fictif', 'bien_v1a', '2025-01-01', ?, "
             "60000, 4000, 0)", (LOC, statut))
    if loyer:
        _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, solde_comptable, statut_paiement, "
                 "type_document, archive) VALUES ('flx_v1a', '2026-03', ?, 60000, 4000, 64000, ?, '2026-03-05', 0, "
                 "'Soldé', 'Quittance', ?)", (LOC, 64000 if paye else 0, 1 if annule else 0))

def _archive(db):
    return _sql(db, "SELECT archive FROM locataires WHERE id_locataire = ?", (LOC,))[0][0]

@pytest.mark.parametrize("statut, loyer, refuse", [
    ("Actif", True, True), ("actif", True, True), ("Actif", False, False), ("Sorti", True, False), ("Sorti", False, False),
])
def test_les_deux_statuts_avec_et_sans_loyer(app_test, db_test, statut, loyer, refuse):
    _semer(db_test, statut, loyer=loyer)
    succes, message = archiver_locataire(LOC)
    assert succes is (not refuse), message
    assert _archive(db_test) == (0 if refuse else 1)
    if refuse:
        assert message == REFUS

def test_un_loyer_annule_seul_ne_bloque_pas(app_test, db_test):
    _semer(db_test, "Actif", annule=True)
    succes, message = archiver_locataire(LOC)
    assert succes, message

def test_forcer_archive_quand_meme(app_test, db_test):
    _semer(db_test, "Actif")
    succes, message = archiver_locataire(LOC, forcer=True)
    assert succes and _archive(db_test) == 1, message

def test_avec_une_dette_le_refus_du_statut_est_dit_d_abord(app_test, db_test):
    _semer(db_test, "Actif", paye=False)
    assert archiver_locataire(LOC) == (False, REFUS)
    _sql(db_test, "UPDATE locataires SET statut_locataire = 'Sorti'")
    succes, message = archiver_locataire(LOC)
    assert not succes and "flux_non_soldes" in message

def test_le_geste_de_l_ecran_dit_le_refus(app_test, db_test):
    _semer(db_test, "Actif")
    reponse = app_test.post(f"/locataires/{LOC}/supprimer")
    assert reponse.status_code == 302
    with app_test.session_transaction() as s:
        assert ("danger", REFUS) in s.get("_flashes", [])
    assert _archive(db_test) == 0
