"""Documentation retirée de la version publique."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import date
from pathlib import Path

from services.cartographie_patrimoine import construire_cartographie_patrimoine

def _md5_file(path: str | Path) -> str:
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(8192), b""):
            digest.update(chunk)
    return digest.hexdigest()

def _seed_patrimoine(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF")

    conn.execute(
        """
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
        VALUES ('soc_carto', 'SCI Cartographie', 0)
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, surface_m2, loyer_hc_base, charges_base, statut_bien, archive)
        VALUES ('bien_carto', 'soc_carto', '10 rue de la Cartographie', 'Appartement', 35.0, 82000, 3000, 'Loué', 0)
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, id_bien_affecte, identite_complete, statut_locataire, archive,
             date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie)
        VALUES ('loc_carto', 'bien_carto', 'Durand Camille', 'Actif', 0,
                '2026-01-01', '2029-12-31', 82000, 3000, 164000)
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO baux
            (id_locataire, version, type_bail, statut, date_debut, date_fin)
        VALUES ('loc_carto', 1, 'Nouveau', 'Actif', '2026-01-01', '2029-12-31')
        """
    )

    conn.execute(
        """
        INSERT OR IGNORE INTO flux_financiers
            (id_transaction, id_locataire, mois_facturation, total_appele, total_encaisse_reel, statut_paiement)
        VALUES ('flux_carto', 'loc_carto', ?, 85000, 85000, 'Soldé')
        """,
        (f"{date.today().year}-01",),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO documents
            (id_document, type_document, nom_fichier, date_emission, statut)
        VALUES ('doc_carto', 'bail_signe', 'bail_carto.pdf', '2026-01-02', 'Valide')
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO document_biens
            (id_document, id_bien, type_lien)
        VALUES ('doc_carto', 'bien_carto', 'direct')
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO document_locataires
            (id_document, id_locataire)
        VALUES ('doc_carto', 'loc_carto')
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO gestionnaires
            (id_gestionnaire, nom, statut)
        VALUES ('GES-CARTO', 'Gestion Carto', 'Actif')
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO bien_gestionnaires
            (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat, type_mandat)
        VALUES ('bien_carto', 'GES-CARTO', '2026-01-01', '', 'gestion_locative')
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO syndics
            (id_syndic, nom, statut)
        VALUES ('SYN-CARTO', 'Syndic Carto', 'Actif')
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO bien_syndics
            (id_bien, id_syndic, date_debut, date_fin)
        VALUES ('bien_carto', 'SYN-CARTO', '2026-01-01', '')
        """
    )

    conn.commit()
    conn.close()

def test_service_cartographie_patrimoine_structure_hierarchique(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_patrimoine(db_test)

    graph = construire_cartographie_patrimoine(id_societe="soc_carto")

    assert set(graph.keys()) >= {
        "generated_at", "annee_reference", "scope", "synthese", "societes", "intermediaires", "warnings",
    }
    assert graph["scope"]["id_societe"] == "soc_carto"

    societe = next(s for s in graph["societes"] if s["id_societe"] == "soc_carto")
    assert societe["nom_societe"] == "SCI Cartographie"

    bien = next(b for b in societe["biens"] if b["id_bien"] == "bien_carto")
    assert bien["statut_occupation"] == "occupe"
    assert bien["nb_documents"] == 1
    assert bien["nb_flux"] == 1

    assert bien["locataire_actif"] is not None
    assert bien["locataire_actif"]["id_locataire"] == "loc_carto"
    assert bien["locataire_actif"]["identite_complete"] == "Durand Camille"
    assert bien["locataire_actif"]["nb_documents"] == 1

    assert graph["synthese"]["nb_biens"] == 1
    assert graph["synthese"]["nb_occupes"] == 1
    assert graph["synthese"]["nb_anomalies"] == 0

def test_service_cartographie_patrimoine_locataire_porte_bail_et_montants(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_patrimoine(db_test)

    graph = construire_cartographie_patrimoine(id_societe="soc_carto")
    societe = next(s for s in graph["societes"] if s["id_societe"] == "soc_carto")
    bien = next(b for b in societe["biens"] if b["id_bien"] == "bien_carto")
    locataire = bien["locataire_actif"]

    assert locataire["date_entree_bail"] == "2026-01-01"
    assert locataire["date_expiration_bail"] == "2029-12-31"
    assert locataire["loyer_hc_cents"] == 82000
    assert locataire["charges_cents"] == 3000
    assert locataire["loyer_cc_cents"] == 85000
    assert locataire["depot_garantie_cents"] == 164000

    assert locataire["flux_a_jour"] is True

def test_service_cartographie_patrimoine_n_ecrit_pas_la_base(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_patrimoine(db_test)

    md5_before = _md5_file(db_test)
    construire_cartographie_patrimoine(id_societe="soc_carto")
    md5_after = _md5_file(db_test)
    assert md5_before == md5_after

def test_route_cartographie_patrimoine_http_200_sans_cdn_graphe(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_patrimoine(db_test)

    response = app_test.get("/cartographie-patrimoine?id_societe=soc_carto")
    assert response.status_code == 200
    body = response.get_data(as_text=True)

    assert "Vue d’ensemble du patrimoine" in body
    assert "vue-ensemble-unifiee" in body
    assert "vue_ensemble_unifiee.js" in body
    assert "cartographiePatrimoineData" not in body
    assert 'href="/portefeuille?id_societe=soc_carto' in body
    assert 'href="/portefeuille/biens/bien_carto?id_societe=soc_carto' in body
    assert "/portefeuille/locataires/loc_carto?id_societe=soc_carto" in body

    lowered = body.lower()
    assert "cytoscape" not in lowered
    assert "vis-network" not in lowered
    assert "sigma.min.js" not in lowered
    assert "d3.v" not in lowered

def test_route_cartographie_patrimoine_n_ecrit_pas_la_base(db_test, app_test, monkeypatch):
    import db.core as db_core
    import database

    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_patrimoine(db_test)

    warmup = app_test.get("/parametres/hub")
    assert warmup.status_code == 200

    md5_before = _md5_file(db_test)
    response = app_test.get("/cartographie-patrimoine?id_societe=soc_carto")
    assert response.status_code == 200
    md5_after = _md5_file(db_test)
    assert md5_before == md5_after
