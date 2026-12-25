from __future__ import annotations

import sqlite3

def _insert_niveau3_expiring_docs(db_path: str, count: int = 4) -> list[str]:
    ids = []
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ("soc_p0_perf", "SCI Test Performance"),
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, surface_m2) "
            "VALUES (?, ?, ?, ?, ?)",
            ("bien_p0_perf", "soc_p0_perf", "1 rue Test Performance", "habitation_nu", 40),
        )
        for index in range(count):
            doc_id = f"DOC-P0-PERF-{index}"
            ids.append(doc_id)
            conn.execute(
                "INSERT INTO documents (id_document, type_document, annee_document, statut, archive) "
                "VALUES (?, ?, ?, ?, ?)",
                (doc_id, "diagnostic_electricite", 2010, "Valide", 0),
            )
            conn.execute(
                "INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, ?)",
                (doc_id, "bien_p0_perf", "direct"),
            )
        conn.commit()
    finally:
        conn.close()
    return ids

def test_get_documents_expirants_charge_referentiel_niveau3_une_fois_par_appel(
    db_test, monkeypatch
):
    from db import alertes

    expected_ids = set(_insert_niveau3_expiring_docs(db_test, count=5))
    calls = {"loader": 0}

    def fake_loader():
        calls["loader"] += 1
        return {"diagnostic_electricite": 120}

    monkeypatch.setattr(alertes, "_charger_durees_validite_niveau3", fake_loader)

    rows = alertes.get_documents_expirants(jours=60)

    assert calls["loader"] == 1
    assert expected_ids.issubset({row["id_document"] for row in rows})

def test_get_toutes_alertes_documents_reutilise_cache_et_retourne_copies(
    monkeypatch,
):
    from db import alertes

    alertes.vider_cache_alertes()
    monkeypatch.setattr(
        alertes,
        "_signature_base_courante",
        lambda: ("db-test-cache", 1, 1),
    )

    calls = {"documents_expirants": 0}

    def fake_documents_expirants(*args, **kwargs):
        calls["documents_expirants"] += 1
        return [
            {
                "id_document": "DOC-CACHE",
                "type_document": "diagnostic_dpe",
                "nom_entite": "Bien Test",
                "jours_restants": -1,
                "date_expiration": "2020-01-01",
            }
        ]

    monkeypatch.setattr(alertes, "get_documents_expirants", fake_documents_expirants)
    monkeypatch.setattr(alertes, "get_documents_manquants_biens", lambda *a, **k: [])
    monkeypatch.setattr(alertes, "get_documents_manquants_locataires", lambda *a, **k: [])
    monkeypatch.setattr(alertes, "get_documents_manquants_societes", lambda *a, **k: [])
    monkeypatch.setattr(alertes, "get_alertes_attestation_assurance", lambda *a, **k: [])
    monkeypatch.setattr(alertes, "get_alertes_gli", lambda *a, **k: [])

    first = alertes.get_toutes_alertes(categorie="documents")
    first[0]["message"] = "mutation externe"

    second = alertes.get_toutes_alertes(categorie="documents")

    assert calls["documents_expirants"] == 1
    assert second[0]["message"] != "mutation externe"
    assert second[0]["categorie"] == "documents"

    alertes.vider_cache_alertes()

def test_compter_alertes_rapide_reutilise_cache_get_toutes_alertes_et_copies(
    db_test, monkeypatch,
):
    from db import alertes

    alertes.vider_cache_alertes()
    calls = {"documents_expirants": 0}

    def fake_documents_expirants(*args, **kwargs):
        calls["documents_expirants"] += 1
        return [
            {"type_document": "Document QA expiré", "jours_restants": -1,
             "nom_entite": "Bien QA", "date_expiration": "2020-01-01"},
            {"type_document": "Document QA proche", "jours_restants": 10,
             "nom_entite": "Bien QA", "date_expiration": "2026-04-30"},
        ]

    monkeypatch.setattr(alertes, "get_documents_expirants", fake_documents_expirants)
    monkeypatch.setattr(
        alertes, "get_alertes_garant_sans_acte",
        lambda **kwargs: [{"message": "Information QA", "identite_complete": "Locataire QA"}],
    )

    try:

        first_counts = alertes.compter_alertes_rapide(None)
        exposed = alertes.get_toutes_alertes()
        assert any(a["severite"] == "info" for a in exposed)
        assert exposed[0]["severite"] == "critique"
        exposed[0]["severite"] = "avertissement"
        second_counts = alertes.compter_alertes_rapide(None)

        assert first_counts == {"critique": 1, "avertissement": 1, "info": 0, "total": 2}
        assert second_counts == first_counts
        assert calls["documents_expirants"] == 1
        assert alertes.get_toutes_alertes()[0]["severite"] == "critique"
    finally:
        alertes.vider_cache_alertes()
