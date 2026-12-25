# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

import database
from db import core as db_core

@pytest.fixture
def locataire_avec_garant(db_test):
    db_core.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-G', 'SCI Garant')"
    )
    db_core.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base) "
        "VALUES ('BIEN-G', 'SOC-G', '9 rue du Garant, 99100 Villefictive', 40, 60000)"
    )
    db_core.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
        "statut_locataire, garant_nom, garant_type) "
        "VALUES ('LOC-G', 'Paul Cautionne', 'BIEN-G', 'Actif', 'Gerard Garant', 'Physique')"
    )
    return 'LOC-G'

def test_colonnes_acte_garant_presentes(db_test):
    cols = {r['name'] for r in database.fetchall("PRAGMA table_info(locataires)")}
    assert {'garant_acte_type', 'garant_acte_date', 'garant_acte_id_document'} <= cols

def test_alerte_garant_sans_acte_puis_tracee(locataire_avec_garant):
    alertes = database.get_alertes_garant_sans_acte()
    assert len(alertes) == 1
    a = alertes[0]
    assert a['id_locataire'] == 'LOC-G'
    assert a['severite'] == 'info'
    assert 'Gerard Garant' in a['message']
    assert a['lien'].endswith('/locataires/LOC-G/modifier')

    assert len(database.get_alertes_garant_sans_acte(id_societe='SOC-G')) == 1
    assert database.get_alertes_garant_sans_acte(id_societe='AUTRE') == []

    db_core.execute(
        "UPDATE locataires SET garant_acte_type='Caution solidaire', "
        "garant_acte_date='2026-03-12' WHERE id_locataire='LOC-G'"
    )
    assert database.get_alertes_garant_sans_acte() == []

def test_signal_branchee_dans_agregateur(locataire_avec_garant):
    database.vider_cache_alertes()
    toutes = database.get_toutes_alertes(categorie='documents')
    signaux = [a for a in toutes if a.get('type_signal') == 'garant_sans_acte']
    assert len(signaux) == 1
    assert signaux[0].get('id_locataire') == 'LOC-G'

def test_formulaire_affiche_champs_et_badge(app_test, locataire_avec_garant):
    resp = app_test.get('/locataires/LOC-G/modifier')
    assert resp.status_code == 200
    html = resp.data.decode('utf-8', errors='replace')
    assert 'name="garant_acte_type"' in html
    assert 'name="garant_acte_date"' in html
    assert 'name="garant_acte_id_document"' in html
    assert 'Acte de caution non tracé' in html

    db_core.execute(
        "UPDATE locataires SET garant_acte_type='Caution simple', "
        "garant_acte_date='2026-01-15' WHERE id_locataire='LOC-G'"
    )
    resp2 = app_test.get('/locataires/LOC-G/modifier')
    html2 = resp2.data.decode('utf-8', errors='replace')
    assert 'Acte de caution non tracé' not in html2
    assert 'Caution simple' in html2 and '2026-01-15' in html2
