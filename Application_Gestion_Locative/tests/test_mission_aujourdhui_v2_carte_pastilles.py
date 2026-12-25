"""Documentation retirée de la version publique."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from services.a_traiter import couleur_pastille, grouper_actions_par_noeud
from services.cartographie_patrimoine import construire_cartographie_patrimoine

import services.taches_a_faire  # noqa: E402,F401

ANNEE_TESTS = datetime.now().year

def _action(id_, titre, priorite, id_societe="", id_bien="", lien="", endpoint="", params=None, annee=None):
    """Documentation retirée de la version publique."""
    return {
        "id": id_,
        "titre": titre,
        "priorite": priorite,
        "priorite_label": priorite,

        "module": "comptabilite",
        "module_label": "Test",
        "entite_label": "",
        "detail": "",
        "lien": lien,
        "endpoint": endpoint,
        "params": params or {},
        "mode_gestion_label": "",
        "mode_gestion_detail": "",
        "mode_action_label": "",
        "date_echeance": "",
        "annee": annee if annee is not None else ANNEE_TESTS,
        "id_societe": id_societe,
        "id_bien": id_bien,
    }

def _seed_carte_pastilles(db_path: str) -> None:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.executescript(
        """
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_a', 'SCI A', 0);
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_b', 'SCI B', 0);
        """
    )
    biens = [
        ("bien_rouge", "soc_a", "1 rue Rouge"),
        ("bien_orange", "soc_a", "2 rue Orange"),
        ("bien_neutre", "soc_a", "3 rue Neutre"),
        ("bien_b", "soc_b", "1 rue Beta"),
    ]
    for id_bien, id_societe, adresse in biens:
        conn.execute(
            """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
               VALUES (?, ?, ?, 'Appartement', 30.0, 'Disponible', 0)""",
            (id_bien, id_societe, adresse),
        )
    conn.commit()
    conn.close()

def _actions_seed_standard():
    """Documentation retirée de la version publique."""
    return [
        _action("a1", "Action bien rouge P0", "P0", id_societe="soc_a", id_bien="bien_rouge", lien="/flux/a1"),
        _action("a2", "Action bien rouge P1", "P1", id_societe="soc_a", id_bien="bien_rouge", lien="/flux/a2"),
        _action("a3", "Action bien orange P2", "P2", id_societe="soc_a", id_bien="bien_orange", lien="/flux/a3"),
        _action("a4", "Action societe B directe", "P1", id_societe="soc_b", lien="/societes/soc_b/modifier"),
        _action("a5", "Veille juridique globale", "P2", lien="/textes_juridiques"),
    ]

def test_invariant_aucune_action_orpheline_comptes_exacts_par_noeud(db_test, monkeypatch):
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_carte_pastilles(db_test)

    actions = _actions_seed_standard()
    graph = construire_cartographie_patrimoine(actions=actions)

    soc_a = next(s for s in graph["societes"] if s["id_societe"] == "soc_a")
    soc_b = next(s for s in graph["societes"] if s["id_societe"] == "soc_b")
    bien_rouge = next(b for b in soc_a["biens"] if b["id_bien"] == "bien_rouge")
    bien_orange = next(b for b in soc_a["biens"] if b["id_bien"] == "bien_orange")
    bien_neutre = next(b for b in soc_a["biens"] if b["id_bien"] == "bien_neutre")

    assert bien_rouge["nb_actions"] == 2
    assert bien_orange["nb_actions"] == 1
    assert bien_neutre["nb_actions"] == 0
    assert soc_a["nb_actions"] == 3
    assert soc_b["nb_actions"] == 1
    assert graph["hors_perimetre"]["nb_actions"] == 1

    total_carte = graph["hors_perimetre"]["nb_actions"] + sum(s["nb_actions"] for s in graph["societes"])
    assert total_carte == len(actions)

def test_couleur_pastille_rouge_si_p0_sinon_orange():
    assert couleur_pastille([{"priorite": "P0"}]) == "rouge"
    assert couleur_pastille([{"priorite": "P1"}, {"priorite": "P0"}]) == "rouge"
    assert couleur_pastille([{"priorite": "P1"}]) == "orange"
    assert couleur_pastille([{"priorite": "P2"}]) == "orange"
    assert couleur_pastille([]) is None

def test_grouper_actions_par_noeud_repartition_pure():
    actions = _actions_seed_standard()
    groupement = grouper_actions_par_noeud(actions)
    assert set(groupement["par_bien"].keys()) == {"bien_rouge", "bien_orange"}
    assert len(groupement["par_bien"]["bien_rouge"]) == 2
    assert len(groupement["par_bien"]["bien_orange"]) == 1
    assert set(groupement["par_societe"].keys()) == {"soc_b"}
    assert len(groupement["non_localisables"]) == 1

def test_pastille_sur_societe_repliee(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_carte_pastilles(db_test)
    _patch_actions_vue_ensemble(monkeypatch, _actions_seed_standard())

    resp = app_test.get("/cartographie-patrimoine")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    rouge = _article_bien(body, "bien_rouge")
    assert "2 actions à traiter" in rouge
    assert "— P0" in rouge and "— P1" in rouge
    orange = _article_bien(body, "bien_orange")
    assert "1 action à traiter" in orange and "— P2" in orange
    assert "à traiter" not in _article_bien(body, "bien_neutre")
    assert "à traiter" not in _article_bien(body, "bien_b")

def test_panneau_noeud_actions_liens_qualifies(db_test, monkeypatch):
    import db.core as db_core
    import database
    import json

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_carte_pastilles(db_test)

    actions = [
        _action("a1", "Loyer non encaisse", "P0", id_societe="soc_a", id_bien="bien_rouge", lien="/relances/loc_x"),

        _action(
            "a2", "Fiche bien a completer", "P1", id_societe="soc_a", id_bien="bien_rouge",
            endpoint="biens.biens_modifier", params={"id_bien": "bien_rouge"},
        ),
    ]

    import app as flask_app_module

    flask_app_module.app.config["TESTING"] = True
    flask_app_module._db_initialized = False
    with flask_app_module.app.test_request_context("/cartographie-patrimoine"):
        graph = construire_cartographie_patrimoine(actions=actions)

    soc_a = next(s for s in graph["societes"] if s["id_societe"] == "soc_a")
    bien_rouge = next(b for b in soc_a["biens"] if b["id_bien"] == "bien_rouge")
    liens = {a["titre"]: a["lien"] for a in bien_rouge["actions"]}

    assert liens["Loyer non encaisse"] == "/relances/loc_x"
    assert liens["Fiche bien a completer"] == "/biens/bien_rouge/modifier"

    json.dumps(bien_rouge["actions"])

def test_bandeau_top_priorites_absent_voir_toute_la_file_presente(app_test, monkeypatch):
    actions = [
        _action("p1", "Prioritaire 1", "P0"),
        _action("p2", "Prioritaire 2", "P0"),
        _action("p3", "Prioritaire 3", "P1"),
    ]

    def _fake_construire_vue_a_traiter(*, id_societe="", annee=None, **_kwargs):
        from services.a_traiter import regrouper_actions

        filtrees = [a for a in actions if not a["id_societe"] or a["id_societe"] == id_societe]
        return {"actions": filtrees, "regroupements": regrouper_actions(filtrees)}

    monkeypatch.setattr("services.a_traiter.construire_vue_a_traiter", _fake_construire_vue_a_traiter)

    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'data-testid="today-top-priorites"' not in html

    assert "Vue d’ensemble du portefeuille" in html
    assert "Voir toute la file (3)" in html

def test_filtre_societe_restreint_carte_et_pastilles(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_carte_pastilles(db_test)
    _patch_actions_vue_ensemble(monkeypatch, _actions_seed_standard())

    html_tout = app_test.get("/cartographie-patrimoine").get_data(as_text=True)
    assert "<h2>SCI A</h2>" in html_tout
    assert "<h2>SCI B</h2>" in html_tout

    html_filtre = app_test.get("/cartographie-patrimoine?id_societe=soc_a").get_data(as_text=True)
    assert "<h2>SCI A</h2>" in html_filtre
    assert "<h2>SCI B</h2>" not in html_filtre

    assert "2 actions à traiter" in _article_bien(html_filtre, "bien_rouge")
    assert "1 action à traiter" in _article_bien(html_filtre, "bien_orange")

def test_accueil_sans_ancienne_liste_avec_voir_toute_la_file(app_test):
    resp = app_test.get("/aujourdhui")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert '<h2 class="h6 mb-0">Actions prioritaires</h2>' not in html

    assert '<h2 class="h6 mb-0">Vue d’ensemble du portefeuille</h2>' in html
    assert "Voir toute la file" in html

def test_cartographie_standalone_porte_aussi_les_pastilles(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_carte_pastilles(db_test)
    _patch_actions_vue_ensemble(monkeypatch, _actions_seed_standard())

    resp = app_test.get("/cartographie-patrimoine")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "2 actions à traiter" in body
    assert "1 action à traiter" in body

    assert '<a href="/flux/a1">Action bien rouge P0</a> — P0' in body

def test_invariant_sous_filtre_action_ids_contradictoires(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database
    from routes.dashboard import _construire_carte_patrimoine_aujourdhui

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_carte_pastilles(db_test)

    actions_filtrees = [
        _action("a1", "Action bien rouge P0", "P0", id_societe="soc_a", id_bien="bien_rouge", lien="/flux/a1"),
        _action("a_contra", "Ids contradictoires", "P1", id_societe="soc_a", id_bien="bien_b", lien="/flux/x"),
        _action("a5", "Veille juridique globale", "P2", lien="/textes_juridiques"),
    ]
    carte = _construire_carte_patrimoine_aujourdhui(
        "soc_a", {"erreur": False, "actions": actions_filtrees}
    )

    assert [s["id_societe"] for s in carte["societes"]] == ["soc_a"]

    titres_racine = {a["titre"] for a in carte["hors_perimetre"]["actions"]}
    assert "Ids contradictoires" in titres_racine
    assert carte["hors_perimetre"]["nb_actions"] == 2

    total_carte = carte["hors_perimetre"]["nb_actions"] + sum(s["nb_actions"] for s in carte["societes"])
    assert total_carte == len(actions_filtrees)

def test_accueil_masque_biens_hors_perimetre_locatif(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database
    from routes.dashboard import _construire_carte_patrimoine_aujourdhui

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_carte_pastilles(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive, mode_suivi_defaut) "
        "VALUES ('soc_bank', 'SCI Bancaire', 0, 'suivi_bancaire')"
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
           (id_bien, id_societe, adresse_complete, type_lot, surface_m2, statut_bien, archive)
           VALUES ('bien_bank', 'soc_bank', '9 rue Bancaire Masquee', 'Appartement', 30.0, 'Disponible', 0)"""
    )
    conn.commit()
    conn.close()

    actions_filtrees = [
        _action(
            "a_bank", "Action non locative bancaire", "P1",
            id_societe="soc_bank", id_bien="bien_bank", lien="/documents",
        ),
        _action("a5", "Veille juridique globale", "P2", lien="/textes_juridiques"),
    ]
    carte = _construire_carte_patrimoine_aujourdhui(
        "soc_bank", {"erreur": False, "actions": actions_filtrees}
    )

    assert [s["id_societe"] for s in carte["societes"]] == ["soc_bank"]
    soc_bank = carte["societes"][0]
    assert soc_bank["biens"] == []
    assert soc_bank["groupes_adresse"] == []

    assert soc_bank["nb_actions"] == 1
    assert soc_bank["couleur_pastille"] == "orange"
    assert [a["titre"] for a in soc_bank["actions_directes"]] == ["Action non locative bancaire"]

    total_carte = carte["hors_perimetre"]["nb_actions"] + sum(s["nb_actions"] for s in carte["societes"])
    assert total_carte == len(actions_filtrees)

    assert carte["intermediaires"] == {
        "gestionnaires": [],
        "syndics": [],
        "fournisseurs": [],
        "gestion_directe": {"nb_biens": 0, "biens": []},
    }

    from services.cartographie_patrimoine import construire_cartographie_patrimoine as _ccp

    graph_standalone = _ccp(actions=[])
    soc_bank_standalone = next(
        s for s in graph_standalone["societes"] if s["id_societe"] == "soc_bank"
    )
    assert [b["id_bien"] for b in soc_bank_standalone["biens"]] == ["bien_bank"]

def test_standalone_pastilles_filtrees_par_annee(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_carte_pastilles(db_test)

    actions = _actions_seed_standard() + [
        _action(
            "a_autre_annee", "Bail expirant annee suivante", "P0",
            id_societe="soc_a", id_bien="bien_neutre", lien="/baux/x",
            annee=ANNEE_TESTS + 1,
        ),
    ]
    _patch_actions_vue_ensemble(monkeypatch, actions)

    resp = app_test.get("/cartographie-patrimoine")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "Bail expirant annee suivante" not in body
    assert "à traiter" not in _article_bien(body, "bien_neutre")
    assert "2 actions à traiter" in _article_bien(body, "bien_rouge")
    assert "1 action à traiter" in _article_bien(body, "bien_orange")

def _article_bien(body: str, id_bien: str) -> str:
    """Documentation retirée de la version publique."""
    debut = body.index("<strong>%s</strong>" % id_bien)
    return body[debut:body.index("</article>", debut)]

def _patch_actions_vue_ensemble(monkeypatch, actions):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(
        "services.a_traiter.construire_actions_a_traiter",
        lambda id_societe=None, annee=None: actions,
    )

    def _fake_construire_vue_a_traiter(*, id_societe="", annee=None, **_kwargs):
        from services.a_traiter import regrouper_actions

        filtrees = [a for a in actions if not a["id_societe"] or a["id_societe"] == id_societe]
        return {"actions": filtrees, "regroupements": regrouper_actions(filtrees)}

    monkeypatch.setattr("services.a_traiter.construire_vue_a_traiter", _fake_construire_vue_a_traiter)
