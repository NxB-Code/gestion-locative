# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def _seed_societe(conn, id_societe, nom, mode_suivi_defaut="suivi_complet"):
    conn.execute(
        """
        INSERT INTO societes (
            id_societe, nom_societe, siren, forme_juridique,
            regime_fiscal, regime_fiscal_2026, mode_suivi_defaut, archive
        ) VALUES (?, ?, ?, 'SCI', 'IR', '2072-IR', ?, 0)
        """,
        (id_societe, nom, f"SIREN-{id_societe}", mode_suivi_defaut),
    )

def _seed_bien(conn, id_bien, id_societe, override=None):
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, usage_bien,
            surface_m2, valeur_achat, archive, mode_suivi_override
        ) VALUES (?, ?, ?, 'habitation_nu', 30, 10000000, 0, ?)
        """,
        (id_bien, id_societe, f"Adresse {id_bien}", override),
    )

def _extraire_tuile(html, libelle):
    """Documentation retirée de la version publique."""
    m = re.search(
        libelle + r"</div>.*?fs-4 fw-bold\">([^<]*)<",
        html,
        re.DOTALL,
    )
    assert m, f"Tuile KPI '{libelle}' introuvable dans la page"
    return m.group(1).strip()

def test_tuile_kpi_biens_affiche_le_vrai_total(app_test, db_test):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "QAF5-SOC", "SCI QAF5")
        for i in range(30):
            _seed_bien(conn, f"QAF5-B{i:02d}", "QAF5-SOC")
        conn.commit()
    finally:
        conn.close()

    resp = app_test.get("/biens")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert _extraire_tuile(html, "Total biens") == "30"

def test_tuile_kpi_biens_respecte_le_filtre_societe(app_test, db_test):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "QAF5-SOCA", "SCI QAF5 A")
        _seed_societe(conn, "QAF5-SOCB", "SCI QAF5 B")
        for i in range(27):
            _seed_bien(conn, f"QAF5-A{i:02d}", "QAF5-SOCA")
        for i in range(3):
            _seed_bien(conn, f"QAF5-BB{i}", "QAF5-SOCB")
        conn.commit()
    finally:
        conn.close()

    html = app_test.get("/biens?societe=QAF5-SOCA").get_data(as_text=True)
    assert _extraire_tuile(html, "Total biens") == "27"
    html = app_test.get("/biens?societe=QAF5-SOCB").get_data(as_text=True)
    assert _extraire_tuile(html, "Total biens") == "3"

def test_tuile_kpi_locataires_affiche_le_vrai_total(app_test, db_test):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "QAF5-SOCL", "SCI QAF5 L")
        _seed_bien(conn, "QAF5-BL", "QAF5-SOCL")
        for i in range(28):
            conn.execute(
                "INSERT INTO locataires (id_locataire, identite_complete, "
                "id_bien_affecte, statut_locataire) VALUES (?, ?, 'QAF5-BL', 'Actif')",
                (f"QAF5-L{i:02d}", f"Locataire QAF5 {i:02d}"),
            )
        conn.commit()
    finally:
        conn.close()

    resp = app_test.get("/locataires")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert _extraire_tuile(html, ">Total") == "28"

def test_modes_suivi_identiques_a_la_verite_terrain(db_test):
    """Documentation retirée de la version publique."""
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "QAF5-FIS", "SCI QAF5 FIS", mode_suivi_defaut="suivi_complet")
        _seed_bien(conn, "QAF5-F1", "QAF5-FIS")
        _seed_bien(conn, "QAF5-F2", "QAF5-FIS", override="suivi_bancaire")
        _seed_bien(conn, "QAF5-F3", "QAF5-FIS", override="suivi_patrimonial_veille")
        conn.commit()
    finally:
        conn.close()

    from services.preparation_fiscale_assistee import get_preparation_fiscale_assistee
    from db.core import mode_suivi_effectif

    dossier = get_preparation_fiscale_assistee("QAF5-FIS", 2026)
    assert dossier is not None
    modes = {
        item["id_bien"]: item["mode_suivi"]
        for item in dossier["preuves_p6"]["modes_suivi_biens"]
    }
    for id_bien in ("QAF5-F1", "QAF5-F2", "QAF5-F3"):
        assert modes[id_bien] == mode_suivi_effectif(id_bien=id_bien)
    assert modes["QAF5-F2"] == "suivi_bancaire"
    assert modes["QAF5-F3"] == "suivi_patrimonial_veille"
    assert modes["QAF5-F1"] == "suivi_complet"

def test_cles_privees_de_cache_ne_fuient_pas_du_dossier(db_test):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "QAF5-FUI", "SCI QAF5 FUI")
        _seed_bien(conn, "QAF5-FU1", "QAF5-FUI")
        conn.commit()
    finally:
        conn.close()

    from services.preparation_fiscale_assistee import get_preparation_fiscale_assistee

    dossier = get_preparation_fiscale_assistee("QAF5-FUI", 2026)
    assert dossier is not None

    assert "_qaf5" not in repr(sorted(dossier.keys()))
    assert "_qaf5" not in repr(dossier)

def test_memo_modes_suivi_une_seule_requete_par_dossier(db_test, monkeypatch):
    conn = _connect(db_test)
    try:
        _seed_societe(conn, "QAF5-MEM", "SCI QAF5 MEM")
        _seed_bien(conn, "QAF5-M1", "QAF5-MEM")
        _seed_bien(conn, "QAF5-M2", "QAF5-MEM", override="suivi_bancaire")
        conn.commit()
    finally:
        conn.close()

    import services.preparation_fiscale_assistee as pfa

    compteur = {"fetchall": 0, "fetchone": 0}
    vrai_fetchall = pfa.fetchall

    def fetchall_espion(sql, params=()):
        compteur["fetchall"] += 1
        return vrai_fetchall(sql, params)

    monkeypatch.setattr(pfa, "fetchall", fetchall_espion)

    societe = {"id_societe": "QAF5-MEM", "mode_suivi_defaut": "suivi_complet"}
    dossier = {
        "societe": societe,
        "annee": 2026,
        "biens": [
            {"id_bien": "QAF5-M1", "adresse_complete": "Adresse QAF5-M1"},
            {"id_bien": "QAF5-M2", "adresse_complete": "Adresse QAF5-M2"},
        ],
    }

    modes1 = pfa._modes_suivi_biens(dossier)
    apres_premier = compteur["fetchall"]
    assert apres_premier == 1

    index = pfa._index_modes_suivi_biens(dossier)
    modes2 = pfa._modes_suivi_biens(dossier)
    pfa._index_modes_suivi_biens(dossier)
    assert compteur["fetchall"] == apres_premier
    assert modes2 is modes1
    assert index == {"QAF5-M1": "suivi_complet", "QAF5-M2": "suivi_bancaire"}

    dossier2 = {
        "societe": dict(societe),
        "annee": 2026,
        "biens": [dict(b) for b in dossier["biens"] if "_qaf5" not in str(b)],
    }
    pfa._modes_suivi_biens(dossier2)
    assert compteur["fetchall"] == apres_premier + 1

    pfa._purger_cache_modes_suivi(dossier)
    assert all("_qaf5" not in cle for cle in dossier)

def test_contexte_mode_suivi_resolu_une_fois_par_entite(db_test, monkeypatch):
    import db.alertes as alertes_mod
    import db.loyers as loyers_mod

    alertes_mod.vider_cache_alertes()

    appels = []
    original = alertes_mod._infos_contexte_mode_suivi

    def espion(id_bien="", id_locataire="", id_societe=""):
        appels.append((id_bien, id_locataire, id_societe))
        return original(id_bien=id_bien, id_locataire=id_locataire, id_societe=id_societe)

    monkeypatch.setattr(alertes_mod, "_infos_contexte_mode_suivi", espion)

    fake_impayes = [
        {"id_locataire": "QAF5-LOC", "identite_complete": "Loc QAF5",
         "montant_du": 50000, "mois_concernes": "2026-01"},
        {"id_locataire": "QAF5-LOC", "identite_complete": "Loc QAF5",
         "montant_du": 60000, "mois_concernes": "2026-02"},
    ]
    monkeypatch.setattr(loyers_mod, "get_impayes", lambda id_societe=None: fake_impayes)
    monkeypatch.setattr(
        loyers_mod, "get_alertes_irl",
        lambda jours_horizon=60, id_societe=None: [],
    )

    alertes = alertes_mod.get_toutes_alertes(categorie="loyers")
    impayes_visibles = [a for a in alertes if "Impayé" in a.get("message", "")]
    assert len(impayes_visibles) == 2

    appels_loc = [a for a in appels if a[1] == "QAF5-LOC"]
    assert len(appels_loc) == 1

    alertes_mod.vider_cache_alertes()

def test_taches_a_faire_memoisees_par_requete_http(db_test, monkeypatch):
    import app as app_module
    import services.taches_a_faire as taches_mod

    compteur = {"n": 0}
    original = taches_mod.construire_actions_a_traiter

    def espion(*args, **kwargs):
        compteur["n"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(taches_mod, "construire_actions_a_traiter", espion)

    with app_module.app.test_request_context("/"):
        r1 = taches_mod.get_taches_a_faire()
        r2 = taches_mod.get_taches_a_faire()
    assert compteur["n"] == 1
    assert r1 == r2
    assert r1 is not r2

    with app_module.app.test_request_context("/"):
        taches_mod.get_taches_a_faire()
    assert compteur["n"] == 2

    with app_module.app.test_request_context("/"):
        taches_mod.get_taches_a_faire()
        taches_mod.get_taches_a_faire(id_societe="QAF5-X")
    assert compteur["n"] == 4

    taches_mod.get_taches_a_faire()
    taches_mod.get_taches_a_faire()
    assert compteur["n"] == 6

def test_badge_taches_egal_compte_direct_dans_la_meme_requete(app_test, db_test):
    """Documentation retirée de la version publique."""
    import app as app_module
    from services.taches_a_faire import compter_taches_a_faire, get_taches_a_faire

    with app_module.app.test_request_context("/"):
        assert compter_taches_a_faire() == len(get_taches_a_faire())




def test_rg05_memo_taches_dicts_non_partages(app_test, db_test):
    """Documentation retirée de la version publique."""
    import app as app_module
    from services.taches_a_faire import get_taches_a_faire

    with app_module.app.test_request_context("/"):
        l1 = get_taches_a_faire()
        l2 = get_taches_a_faire()
        assert l1 is not l2
        if l1:
            assert l1[0] is not l2[0]
            l1[0]['_mutation_test'] = True
            assert '_mutation_test' not in l2[0]
