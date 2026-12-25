import os
import sqlite3
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def _seed_societe_bien(db_path, id_bien="BIEN-PROV-L3"):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-PROV-L3', 'SCI Provenance L3', 0)"
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO biens
                (id_bien, id_societe, adresse_complete, regime_location, zone_tendue, surface_m2,
                 loyer_hc_base, charges_base, archive, indice_revision)
            VALUES (?, 'SOC-PROV-L3', '3 rue Provenance, 75003 Paris', 'Vide', 0, 47.0,
                    80000, 7000, 0, 'IRL')
            """,
            (id_bien,),
        )
        conn.commit()
    finally:
        conn.close()

def _seed_locataire(db_path, id_locataire, id_bien="BIEN-PROV-L3", loyer=80000):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO locataires
                (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, date_expiration_bail,
                 loyer_hc_bail, charges_bail, depot_garantie, nb_mois_dg, loyer_hc_indexe, charges_actuelles,
                 date_derniere_revision, trimestre_irl_ref, statut_locataire, type_charges, periodicite_revision)
            VALUES
                (?, ?, ?, '2024-01-01', '2029-01-01',
                 ?, 7000, ?, 1, ?, 7000,
                 ?, 'T1-2024', 'Actif', 'Provision', 'Annuelle')
            """,
            (
                id_locataire,
                id_bien,
                f"Locataire {id_locataire}",
                loyer,
                loyer,
                loyer,
                date.today().isoformat(),
            ),
        )
        conn.commit()
    finally:
        conn.close()

def _provenances(db_path, id_locataire):
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT nom_champ, source_type, source_reference, source_details
            FROM provenance_champs
            WHERE entite_type='locataire' AND entite_id=?
            """,
            (id_locataire,),
        ).fetchall()
        return {row[0]: row[1:] for row in rows}
    finally:
        conn.close()

def _preparer_revision_irl(db_path, id_locataire, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.revision_irl import calculer_revision
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date(2026, 6, 15))
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("UPDATE locataires SET date_derniere_revision='' WHERE id_locataire=?", (id_locataire,))
        conn.execute(
            "INSERT INTO contrats_revision_irl (id_locataire,clause,territoire,trimestre,premiere_echeance,"
            "premiere_annee_indice,date_contrat_regime,date_demande,source_contrat,source_notification) "
            "VALUES (?,1,'continental','T1','2025-01-01',2024,'2024-01-01','2026-06-01','Bail fictif','Notification fictive')",
            (id_locataire,))
        conn.execute("UPDATE biens SET dpe_classe='D' WHERE id_bien=(SELECT id_bien_affecte FROM locataires WHERE id_locataire=?)", (id_locataire,))
        conn.commit()
        return calculer_revision(conn, id_locataire)['empreinte']
    finally:
        conn.close()

def test_revision_unitaire_pose_provenance_calcul_indexation(app_test, db_test, monkeypatch):
    _seed_societe_bien(db_test)
    _seed_locataire(db_test, "LOC-PROV-L3-UNIT")
    empreinte = _preparer_revision_irl(db_test, "LOC-PROV-L3-UNIT", monkeypatch)

    response = app_test.post(
        "/revision/LOC-PROV-L3-UNIT/appliquer",
        data={"irl_empreinte": empreinte},
        follow_redirects=False,
    )
    assert response.status_code == 302

    data = _provenances(db_test, "LOC-PROV-L3-UNIT")
    for champ in ("loyer_hc_indexe", "date_derniere_revision"):
        assert data[champ][0] == "calcul_indexation"
        assert data[champ][1].startswith("historique_revisions:")
        assert "Revision IRL du" in data[champ][2]

    assert "loyer_hc_bail" not in data

def test_revision_batch_pose_provenance_calcul_indexation(app_test, db_test, monkeypatch):
    _seed_societe_bien(db_test, "BIEN-PROV-L3-BATCH")
    _seed_locataire(db_test, "LOC-PROV-L3-BATCH", "BIEN-PROV-L3-BATCH")
    empreinte = _preparer_revision_irl(db_test, "LOC-PROV-L3-BATCH", monkeypatch)

    response = app_test.post(
        "/revision/appliquer-tous",
        data={"ids": ["LOC-PROV-L3-BATCH"], "irl_empreinte_LOC-PROV-L3-BATCH": empreinte},
        follow_redirects=False,
    )
    assert response.status_code == 200

    data = _provenances(db_test, "LOC-PROV-L3-BATCH")
    assert data["loyer_hc_indexe"][0] == "calcul_indexation"
    assert data["date_derniere_revision"][0] == "calcul_indexation"
    assert data["loyer_hc_indexe"][1].startswith("historique_revisions:")

def test_revision_manuelle_pose_provenance_sans_document_obligatoire(app_test, db_test):
    _seed_societe_bien(db_test, "BIEN-PROV-L3-MAN")
    _seed_locataire(db_test, "LOC-PROV-L3-MAN", "BIEN-PROV-L3-MAN")

    response = app_test.post(
        "/revision/manuelle",
        data={
            "id_locataire": "LOC-PROV-L3-MAN",
            "irl_ref_cle": "IRL-T1-2024",
            "soumission_revision": "a" * 32,
            "irl_nouveau_cle": "IRL-T4-2024",
            "nouveau_loyer": "910",
            "date_revision": "2026-06-01",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302

    data = _provenances(db_test, "LOC-PROV-L3-MAN")
    assert data["loyer_hc_indexe"][0] == "calcul_indexation"
    assert data["date_derniere_revision"][0] == "calcul_indexation"

    assert data["loyer_hc_indexe"][1].startswith("historique_revisions:")

def test_revision_refusee_ne_pose_pas_provenance(app_test, db_test):
    _seed_societe_bien(db_test, "BIEN-PROV-L3-KO")
    _seed_locataire(db_test, "LOC-PROV-L3-KO", "BIEN-PROV-L3-KO")

    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            """
            INSERT INTO historique_revisions
                (id_locataire, date_revision, ancien_loyer, nouveau_loyer)
            VALUES ('LOC-PROV-L3-KO', '2099-01-01', 80000, 81000)
            """
        )
        conn.commit()
    finally:
        conn.close()

    response = app_test.post(
        "/revision/manuelle",
        data={
            "id_locataire": "LOC-PROV-L3-KO",
            "irl_ref_cle": "IRL-T1-2024",
            "soumission_revision": "a" * 32,
            "irl_nouveau_cle": "IRL-T4-2024",
            "nouveau_loyer": "910",
            "date_revision": "2026-06-01",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302

    assert _provenances(db_test, "LOC-PROV-L3-KO") == {}

def test_modification_manuelle_apres_revision_redevient_manuel_ui(app_test, db_test):
    _seed_societe_bien(db_test, "BIEN-PROV-L3-RESET")
    _seed_locataire(db_test, "LOC-PROV-L3-RESET", "BIEN-PROV-L3-RESET")

    response_revision = app_test.post(
        "/revision/manuelle",
        data={
            "id_locataire": "LOC-PROV-L3-RESET",
            "irl_ref_cle": "IRL-T1-2024",
            "soumission_revision": "a" * 32,
            "irl_nouveau_cle": "IRL-T4-2024",
            "nouveau_loyer": "910",
            "date_revision": "2026-06-01",
        },
        follow_redirects=False,
    )
    assert response_revision.status_code == 302

    response_modification = app_test.post(
        "/locataires/LOC-PROV-L3-RESET/modifier",
        data={
            "id_bien_affecte": "BIEN-PROV-L3-RESET",
            "identite_complete": "Locataire LOC-PROV-L3-RESET",
            "date_entree_bail": "2024-01-01",
            "date_expiration_bail": "2029-01-01",
            "loyer_hc_bail": "800",
            "charges_bail": "70",
            "depot_garantie": "800",
            "nb_mois_dg": "1",
            "loyer_hc_actuel": "920",
            "charges_actuelles": "70",
            "date_derniere_revision": "2026-06-01",
            "type_charges": "Provision",
            "periodicite_revision": "Annuelle",
            "statut_locataire": "Actif",
        },
        follow_redirects=False,
    )
    assert response_modification.status_code == 302

    data = _provenances(db_test, "LOC-PROV-L3-RESET")
    assert data["loyer_hc_indexe"][0] == "manuel_ui"
    assert data["date_derniere_revision"][0] == "calcul_indexation"
