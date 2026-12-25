# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db import core as db_core
from db.loyers import sauvegarder_regularisations_groupees

ANNEE = 2017

LOC = "LOC-ECRITURES-ALPHA"
AUTRE_LOC = "LOC-ECRITURES-BETA"

@pytest.fixture
def base_regularisation(db_test):
    db_core.execute(
        "INSERT INTO societes (id_societe, nom_societe, representant_legal) "
        "VALUES ('SOC-ECR', 'SCI Ecritures', 'Jean Bailleur')")
    db_core.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, "
        "loyer_hc_base) VALUES ('BIEN-ECR', 'SOC-ECR', "
        "'3 rue des Ecritures, 99100 Villefictive', 45, 70000)")
    for id_loc, nom in ((LOC, "Anne Locataire"), (AUTRE_LOC, "Bruno Locataire")):
        db_core.execute(
            "INSERT INTO locataires (id_locataire, identite_complete, "
            "id_bien_affecte, statut_locataire) VALUES (?, ?, 'BIEN-ECR', 'Actif')",
            (id_loc, nom))

def _ligne(id_loc, appelees=120000, reelles=130000, id_reg=None):
    return {
        'id_locataire':     id_loc,
        'charges_appelees': appelees,
        'charges_reelles':  reelles,
        'id_reg':           id_reg,
        'statut':           'A régulariser',
        'notes':            '',
    }

def _lire(id_loc):
    return db_core.fetchall(
        "SELECT id_reg, charges_reelles FROM regularisations_charges "
        "WHERE id_locataire=? AND annee=?", (id_loc, ANNEE))

def test_identifiant_conventionnel_est_mis_a_jour_pas_duplique(
        app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart) "
        "VALUES (?, ?, ?, 100000, 100000, 0)",
        (f"REG-{ANNEE}-{LOC}", ANNEE, LOC))

    crees, maj, _ = sauvegarder_regularisations_groupees(ANNEE, [_ligne(LOC)])

    assert (crees, maj) == (0, 1), "la ligne existante aurait du etre mise a jour"
    lignes = _lire(LOC)
    assert len(lignes) == 1, f"doublon cree : {[dict(l) for l in lignes]}"
    assert lignes[0]['charges_reelles'] == 130000

def test_identifiant_hors_convention_ne_leve_plus(app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart) "
        "VALUES ('REG-HERITE-42', ?, ?, 100000, 100000, 0)",
        (ANNEE, LOC))

    crees, maj, _ = sauvegarder_regularisations_groupees(ANNEE, [_ligne(LOC)])

    assert (crees, maj) == (0, 1), (
        "la ligne heritee aurait du etre mise a jour, pas dupliquee")
    lignes = _lire(LOC)
    assert len(lignes) == 1, f"doublon cree : {[dict(l) for l in lignes]}"
    assert lignes[0]['id_reg'] == 'REG-HERITE-42', (
        "la mise a jour doit porter sur l'identifiant EXISTANT, pas en creer un")
    assert lignes[0]['charges_reelles'] == 130000

@pytest.mark.parametrize("id_herite", [
    "REG-01",
    f"REG-{ANNEE}-{LOC[:8]}-a1b2c3",
    "reg_2017_regul",
])
def test_toutes_les_formes_heritees_connues_sont_absorbees(
        app_test, base_regularisation, id_herite):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart) "
        "VALUES (?, ?, ?, 100000, 100000, 0)",
        (id_herite, ANNEE, LOC))

    sauvegarder_regularisations_groupees(ANNEE, [_ligne(LOC)])

    lignes = _lire(LOC)
    assert len(lignes) == 1, f"doublon sur {id_herite} : {[dict(l) for l in lignes]}"
    assert lignes[0]['id_reg'] == id_herite

def test_la_reprise_ne_ressuscite_pas_une_ligne_archivee(
        app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " archive) VALUES ('REG-ARCHIVE-HORS-CONVENTION', ?, ?, 100000, 100000, 0, 1)",
        (ANNEE, LOC))

    crees, maj, _ = sauvegarder_regularisations_groupees(ANNEE, [_ligne(LOC)])

    assert (crees, maj) == (1, 0), (
        "une ligne ARCHIVEE hors convention a ete reprise au lieu de laisser "
        "creer la nouvelle : la reprise ignore l'archivage")

def test_ligne_archivee_conventionnelle_est_reactivee_c_est_voulu(
        app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " archive) VALUES (?, ?, ?, 100000, 100000, 0, 1)",
        (f"REG-{ANNEE}-{LOC}", ANNEE, LOC))

    crees, maj, _ = sauvegarder_regularisations_groupees(ANNEE, [_ligne(LOC)])

    assert (crees, maj) == (0, 1), (
        "la reactivation documentee de la ligne archivee conventionnelle a "
        "change de comportement")
    assert len(_lire(LOC)) == 1

def test_archivee_conventionnelle_plus_active_heritee_ne_leve_plus(
        app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " archive) VALUES (?, ?, ?, 100000, 100000, 0, 1)",
        (f"REG-{ANNEE}-{LOC}", ANNEE, LOC))
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " archive) VALUES ('REG-ACTIVE-HERITEE', ?, ?, 100000, 100000, 0, 0)",
        (ANNEE, LOC))

    crees, maj, _ = sauvegarder_regularisations_groupees(ANNEE, [_ligne(LOC)])

    assert (crees, maj) == (0, 1)
    actives = db_core.fetchall(
        "SELECT id_reg FROM regularisations_charges "
        "WHERE id_locataire=? AND annee=? AND (archive=0 OR archive IS NULL)",
        (LOC, ANNEE))
    assert len(actives) == 1, f"deux lignes actives pour le couple : {actives}"
    assert actives[0]['id_reg'] == 'REG-ACTIVE-HERITEE', (
        "c'est la ligne ACTIVE qui devait etre mise a jour, pas l'archivee")

def test_limite_assumee_une_ligne_a_archive_null_n_est_pas_reprise(
        app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " archive) VALUES ('REG-HERITEE-NULL', ?, ?, 100000, 100000, 0, NULL)",
        (ANNEE, LOC))

    crees, maj, _ = sauvegarder_regularisations_groupees(ANNEE, [_ligne(LOC)])

    assert (crees, maj) == (1, 0), (
        "comportement change : si la reprise couvre desormais les lignes NULL, "
        "verifier d'abord que l'index unique les couvre AUSSI, sinon le test "
        "suivant tombera")

def test_la_reprise_ne_lit_pas_au_dela_de_ce_que_l_index_arbitre(
        app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " archive) VALUES ('REG-NULL', ?, ?, 100000, 100000, 0, NULL)",
        (ANNEE, LOC))
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
        " archive) VALUES ('REG-ZERO', ?, ?, 100000, 100000, 0, 0)",
        (ANNEE, LOC))

    crees, maj, _ = sauvegarder_regularisations_groupees(
        ANNEE, [_ligne(LOC), _ligne(AUTRE_LOC)])

    assert maj == 1, "la ligne arbitree par l'index n'a pas ete mise a jour"
    assert len(_lire(AUTRE_LOC)) == 1, (
        "la ligne SAINE du meme lot a ete emportee : la reprise a heurte "
        "l'index unique au lieu de l'eviter")
    zero = db_core.fetchall(
        "SELECT charges_reelles FROM regularisations_charges WHERE id_reg='REG-ZERO'")
    assert zero[0]['charges_reelles'] == 130000, (
        "c'est la ligne `archive=0` -- la seule que l'index arbitre -- qui "
        "devait etre mise a jour")

def test_annee_illisible_en_base_est_refusee_sans_emporter_le_lot(
        app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart) "
        "VALUES (?, '', ?, 100000, 100000, 0)",
        (f"REG-{ANNEE}-{LOC}", LOC))

    crees, maj, traitees = sauvegarder_regularisations_groupees(
        ANNEE, [_ligne(LOC), _ligne(AUTRE_LOC)])

    assert len(_lire(AUTRE_LOC)) == 1, (
        "la ligne SAINE du meme lot a ete emportee par une annee illisible "
        "en base")
    refus = [t for t in traitees if t.get('refus')]
    assert len(refus) == 1, f"le refus n'est pas consigne : {traitees}"
    assert refus[0]['refus'] == 'année illisible sur la ligne existante', (
        f"motif de refus faux : {refus[0]['refus']}")

def test_un_id_reg_appartenant_a_un_tiers_reste_refuse(
        app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart) "
        "VALUES ('REG-DU-TIERS', ?, ?, 100000, 100000, 0)",
        (ANNEE, AUTRE_LOC))
    db_core.execute(
        "INSERT INTO regularisations_charges "
        "(id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart) "
        "VALUES ('REG-ACTIVE-DU-COUPLE', ?, ?, 100000, 100000, 0)",
        (ANNEE, LOC))

    crees, maj, traitees = sauvegarder_regularisations_groupees(
        ANNEE, [_ligne(LOC, id_reg='REG-DU-TIERS')])

    assert (crees, maj) == (0, 0), "la ligne aurait du etre refusee, pas ecrite"
    assert traitees[0].get('refus') == 'id_reg déjà utilisé par un autre locataire/année', (
        f"le refus a ete absorbe en silence : {traitees[0]}")
    intacte = db_core.fetchall(
        "SELECT charges_reelles FROM regularisations_charges "
        "WHERE id_reg='REG-ACTIVE-DU-COUPLE'")
    assert intacte[0]['charges_reelles'] == 100000, (
        "la ligne du couple a ete ecrite alors que la saisie etait refusee")

def test_locataire_inconnu_est_refuse_sans_lever(app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    crees, maj, traitees = sauvegarder_regularisations_groupees(
        ANNEE, [_ligne("LOC-QUI-N-EXISTE-PAS")])

    assert (crees, maj) == (0, 0)
    assert len(traitees) == 1
    assert traitees[0].get('refus') == 'locataire inconnu', (
        f"le refus n'est pas consigne : {traitees[0]}")
    assert _lire("LOC-QUI-N-EXISTE-PAS") == []

def test_une_ligne_fautive_n_emporte_plus_les_lignes_saines(
        app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    crees, maj, traitees = sauvegarder_regularisations_groupees(ANNEE, [
        _ligne(LOC),
        _ligne("LOC-QUI-N-EXISTE-PAS"),
        _ligne(AUTRE_LOC),
    ])

    assert crees == 2, f"les lignes saines n'ont pas ete enregistrees : {crees}"
    assert len(_lire(LOC)) == 1, "la ligne saine AVANT la fautive a ete perdue"
    assert len(_lire(AUTRE_LOC)) == 1, "la ligne saine APRES la fautive a ete perdue"
    refus = [t for t in traitees if t.get('refus')]
    assert len(refus) == 1 and refus[0]['id_locataire'] == "LOC-QUI-N-EXISTE-PAS"

def test_lot_entierement_sain_reste_intact(app_test, base_regularisation):
    """Documentation retirée de la version publique."""
    crees, maj, traitees = sauvegarder_regularisations_groupees(
        ANNEE, [_ligne(LOC), _ligne(AUTRE_LOC)])

    assert (crees, maj) == (2, 0)
    assert [t for t in traitees if t.get('refus')] == []
