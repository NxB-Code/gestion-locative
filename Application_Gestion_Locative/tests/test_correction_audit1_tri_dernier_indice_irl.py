"""Documentation retirée de la version publique."""
import sqlite3

def _preparer_donnees(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)

    conn.execute("DELETE FROM indices_irl")
    indices = [
        ("IRL-T1-2024", "T1", 2024, 143.46),
        ("IRL-T2-2024", "T2", 2024, 145.17),
        ("IRL-T3-2024", "T3", 2024, 142.06),

        ("IRL-T4-2024", "T4", 2024, 144.51),
        ("IRL-T1-2025", "T1", 2025, 145.00),
        ("IRL-T2-2025", "T2", 2025, 145.90),
        ("IRL-T3-2025", "T3", 2025, 146.80),
    ]
    conn.executemany(
        "INSERT INTO indices_irl (cle, type_indice, trimestre, annee, valeur) "
        "VALUES (?, 'IRL', ?, ?, ?)",
        indices,
    )

    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('soc_irl', 'SCI Test IRL', 0)"
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete,
             loyer_hc_base, charges_base, surface_m2, archive)
        VALUES ('bien_irl', 'soc_irl', '1 rue du Test IRL', 70000, 6000, 50.0, 0)
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, statut_locataire,
             loyer_hc_bail, trimestre_irl_ref)
        VALUES ('loc_irl', 'Martin Test', 'bien_irl',
                '2024-01-15', 'Actif',
                70000, 'T3-2024')
        """
    )
    conn.commit()
    conn.close()

def test_dernier_indice_irl_est_chronologique_pas_textuel(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_revision_locataires

    _preparer_donnees(db_test)

    resultats = get_revision_locataires()
    lignes = [r for r in resultats if r["id_locataire"] == "loc_irl"]
    assert len(lignes) == 1
    r = lignes[0]

    assert r["irl_dernier_cle"] is None
    assert r["nouveau_loyer"] is None
    assert 'clause' in r['irl_motif']

    from db.loyers import get_indices_irl
    assert get_indices_irl()[0]['cle'] == 'IRL-T3-2025'
