# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

import database
from db import core as db_core

@pytest.fixture
def edl_seede(db_test):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO societes (id_societe, nom_societe, representant_legal) "
        "VALUES ('SOC-CONV15', 'SCI Test Conv15', 'Jean Bailleur')")
    db_core.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, "
        "loyer_hc_base) VALUES ('BIEN-CONV15', 'SOC-CONV15', "
        "'3 rue du Test, 99100 Villefictive', 45, 70000)")
    db_core.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, "
        "id_bien_affecte, statut_locataire) "
        "VALUES ('LOC-CONV15', 'Marie Locataire', 'BIEN-CONV15', 'Actif')")

    id_edl = database.creer_etat_lieux(
        'LOC-CONV15', 'BIEN-CONV15', 'Entree', '2019-03-04',
        realise_par='Jean Bailleur')
    elements = db_core.fetchall(
        "SELECT e.id_element FROM edl_elements e "
        "JOIN edl_pieces p ON p.id_piece = e.id_piece "
        "WHERE p.id_edl = ? ORDER BY e.id_element", (id_edl,))
    assert elements, "la fixture n'a seme aucun element : le test serait vide"
    return id_edl, elements[0]['id_element']

def _desactiver_propagation(monkeypatch):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    monkeypatch.setitem(flask_app_module.app.config, 'PROPAGATE_EXCEPTIONS', False)

def _poster(app_test, id_edl, champs):
    base = {"compteur_eau": "", "compteur_elec": "", "compteur_gaz": "",
            "nb_cles": "2", "observations": ""}
    base.update(champs)
    return app_test.post(f"/edl/{id_edl}", data=base, follow_redirects=False)

def test_id_element_non_numerique_ne_provoque_plus_de_500(
        app_test, edl_seede, monkeypatch):
    """Documentation retirée de la version publique."""
    _desactiver_propagation(monkeypatch)
    id_edl, _ = edl_seede
    reponse = _poster(app_test, id_edl,
                      {"etat_abc": "Bon", "commentaire_abc": "champ forge"})
    assert reponse.status_code == 302, (
        f"attendu 302 (redirect de succes), obtenu {reponse.status_code} : "
        "un identifiant d'element non numerique fait encore planter l'ecran")

def test_le_champ_forge_ne_marque_aucun_element_comme_renseigne(app_test, edl_seede):
    """Documentation retirée de la version publique."""
    id_edl, _ = edl_seede
    _poster(app_test, id_edl, {"etat_abc": "Bon"})
    renseignes = db_core.fetchall(
        "SELECT e.id_element FROM edl_elements e "
        "JOIN edl_pieces p ON p.id_piece = e.id_piece "
        "WHERE p.id_edl = ? AND e.renseigne = 1", (id_edl,))
    assert renseignes == [], (
        f"un element a ete marque renseigne par un champ forge : {renseignes}")

def test_les_elements_legitimes_restent_enregistres(app_test, edl_seede):
    """Documentation retirée de la version publique."""
    id_edl, id_reel = edl_seede
    _poster(app_test, id_edl, {
        f"etat_{id_reel}": "Mauvais",
        f"commentaire_{id_reel}": "trace d'humidite",
        "etat_abc": "Bon",
    })
    ligne = db_core.fetchone(
        "SELECT etat, commentaire, renseigne FROM edl_elements "
        "WHERE id_element = ?", (id_reel,))
    assert ligne is not None, "l'element legitime a disparu"
    assert ligne['etat'] == "Mauvais", (
        f"l'element legitime n'a pas ete mis a jour : {dict(ligne)}")
    assert ligne['commentaire'] == "trace d'humidite"
    assert ligne['renseigne'] == 1
