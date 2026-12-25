"""Documentation retirée de la version publique."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime

def test_ordre_zones_chiffres_avant_carte_avant_detail(app_test):
    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    idx_zone1_chiffres = html.index('row g-3 mb-3 primary-kpi-row')

    idx_zone2_carte = html.index('Vue d’ensemble du portefeuille')
    idx_zone3_graphiques = html.index('id="chartRevenus"')
    idx_zone3_transactions = html.index('Dernières transactions')
    idx_zone3_table_biens = html.index('bi-houses me-2')

    idx_zone3_suivi_diagnostic = html.index(
        '<i class="bi bi-shield-check me-1 text-success"></i>Suivi &amp; diagnostic'
    )
    idx_zone3_logiciel_a_fait = html.index('Ce que le logiciel a fait')

    assert idx_zone1_chiffres < idx_zone2_carte, "zone chiffres avant carte"
    assert idx_zone2_carte < idx_zone3_graphiques, "carte avant zone détail"
    assert idx_zone3_graphiques < idx_zone3_transactions
    assert idx_zone3_transactions < idx_zone3_table_biens
    assert idx_zone3_table_biens < idx_zone3_suivi_diagnostic
    assert idx_zone3_suivi_diagnostic < idx_zone3_logiciel_a_fait, (
        "V3-4 : Suivi & diagnostic puis Ce que le logiciel a fait clôturent la zone détail"
    )

def test_bandeau_top_priorites_absent_de_laccueil(app_test):
    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'data-testid="today-top-priorites"' not in html

    assert 'Vue d’ensemble du portefeuille' in html
    assert 'Voir toute la file' in html

def test_blocs_alertes_echeances_absents_page_alertes_toujours_ok(app_test):
    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'Alertes utiles' not in html
    assert 'Échéances proches' not in html

    resp_redirect = app_test.get('/alertes')
    assert resp_redirect.status_code == 302
    resp_alertes = app_test.get('/alertes', follow_redirects=True)
    assert resp_alertes.status_code == 200
    page_alertes = resp_alertes.get_data(as_text=True)
    assert 'À faire' in page_alertes
    assert len(page_alertes) > 1000

def test_tuiles_argent_zone1_sans_doublon_zone3(app_test):
    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert html.count("Appelé ce mois") == 1
    assert html.count("Solde impayé") == 1
    assert html.count("Biens au total") == 1

    idx_zone1 = html.index('row g-3 mb-3 primary-kpi-row')

    idx_carte = html.index('Vue d’ensemble du portefeuille')
    idx_appele = html.index("Appelé ce mois")
    idx_impaye = html.index("Solde impayé")
    idx_biens_total = html.index("Biens au total")

    assert idx_zone1 < idx_appele < idx_carte
    assert idx_zone1 < idx_impaye < idx_carte
    assert idx_zone1 < idx_biens_total < idx_carte

    assert 'Locataires actifs' in html

def test_libelle_honnete_biens_hors_suivi_vs_aucun_bien(app_test, db_test):
    """Documentation retirée de la version publique."""
    from routes.dashboard import _construire_carte_patrimoine_aujourdhui

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive) "
        "VALUES ('soc_masquee', 'SCI Masquee', 'suivi_bancaire', 0)"
    )
    conn.execute(
        """INSERT INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES ('bien_masque', 'soc_masquee', '9 rue Masquee Secrete', 'Appartement', 30.0, 'Disponible', 0)"""
    )
    conn.execute(
        "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive) "
        "VALUES ('loc_masque', 'bien_masque', 'Locataire Secret', 'Actif', 0)"
    )
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive) "
        "VALUES ('soc_vide', 'SCI Vide', 'suivi_complet', 0)"
    )
    conn.commit()
    conn.close()

    carte = _construire_carte_patrimoine_aujourdhui(None, {"erreur": False, "actions": []})
    soc_masquee = next(s for s in carte["societes"] if s["id_societe"] == "soc_masquee")
    assert soc_masquee["biens"] == []
    assert soc_masquee["groupes_adresse"] == []
    assert soc_masquee["nb_biens_hors_suivi"] == 1
    soc_vide = next(s for s in carte["societes"] if s["id_societe"] == "soc_vide")
    assert soc_vide["nb_biens_hors_suivi"] == 0

def test_invariant_carte_egale_file_inchange_apres_reorganisation(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)

    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_v3', 'SCI V3', 0)")
    conn.execute(
        """INSERT INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES ('bien_v3', 'soc_v3', '1 rue V3', 'Appartement', 30.0, 'Disponible', 0)"""
    )
    conn.commit()
    conn.close()

    actions = [
        {
            "id": "a1", "titre": "Action V3", "priorite": "P0", "priorite_label": "P0",
            "module": "comptabilite", "module_label": "Test", "entite_label": "", "detail": "",
            "lien": "/flux/a1", "endpoint": "", "params": {}, "mode_gestion_label": "",
            "mode_gestion_detail": "", "mode_action_label": "", "date_echeance": "",
            "annee": datetime.now().year, "id_societe": "soc_v3", "id_bien": "bien_v3",
        },
    ]

    def _fake_construire_vue_a_traiter(*, id_societe="", annee=None, **_kwargs):
        from services.a_traiter import regrouper_actions
        return {"actions": actions, "regroupements": regrouper_actions(actions)}

    monkeypatch.setattr("services.a_traiter.construire_vue_a_traiter", _fake_construire_vue_a_traiter)

    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    monkeypatch.setattr(
        "services.a_traiter.construire_actions_a_traiter",
        lambda id_societe=None, annee=None: actions,
    )
    vue = app_test.get("/cartographie-patrimoine").get_data(as_text=True)
    compteurs = [int(n) for n in re.findall(r"(\d+) actions? à traiter", vue)]
    assert sum(compteurs) == len(actions)
    assert "Voir toute la file (1)" in html
