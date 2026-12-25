import re
import sqlite3


def _inserer_locataire(conn, id_locataire, nom):
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete) VALUES (?, ?)",
        (id_locataire, nom),
    )


def _inserer_bail(conn, id_locataire, statut, version=1):
    conn.execute(
        """INSERT INTO baux
              (id_locataire, version, type_bail, statut, date_debut, date_fin)
           VALUES (?, ?, 'Importé', ?, '2024-01-01', '2027-01-01')""",
        (id_locataire, version, statut),
    )


def test_stats_baux_agregent_statut_historique_en_cours(db_test):
    with sqlite3.connect(db_test) as conn:
        _inserer_locataire(conn, "LOC-ACTIF", "Locataire Actif")
        _inserer_locataire(conn, "LOC-IMPORT-1", "Locataire Import 1")
        _inserer_locataire(conn, "LOC-IMPORT-2", "Locataire Import 2")
        _inserer_bail(conn, "LOC-ACTIF", "En cours")
        _inserer_bail(conn, "LOC-IMPORT-1", "Importé")
        _inserer_bail(conn, "LOC-IMPORT-2", "Importé")

    from database import get_baux_tous, get_stats_baux

    stats = get_stats_baux()
    assert stats["Signé"] == 1
    assert stats["Importé"] == 2
    assert "En cours" not in stats

    baux_actifs = get_baux_tous("Signé")
    assert len(baux_actifs) == 1
    assert baux_actifs[0]["statut"] == "En cours"


def test_page_baux_global_affiche_kpi_coherents_avec_lignes(app_test, db_test):
    with sqlite3.connect(db_test) as conn:
        _inserer_locataire(conn, "LOC-ACTIF", "Locataire Actif")
        _inserer_locataire(conn, "LOC-IMPORT-1", "Locataire Import 1")
        _inserer_locataire(conn, "LOC-IMPORT-2", "Locataire Import 2")
        _inserer_bail(conn, "LOC-ACTIF", "En cours")
        _inserer_bail(conn, "LOC-IMPORT-1", "Importé")
        _inserer_bail(conn, "LOC-IMPORT-2", "Importé")

    response = app_test.get("/baux")
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert "Locataire Actif" in html
    assert "Locataire Import 1" in html
    assert "Locataire Import 2" in html
    assert re.search(
        r'<div class="fw-bold fs-4 mt-1">\s*1\s*</div>\s*<div class="small text-muted">Signés actifs</div>',
        html,
    )
    assert re.search(
        r'<div class="fw-bold fs-4 mt-1">\s*2\s*</div>\s*<div class="small text-muted">Importés actifs</div>',
        html,
    )
