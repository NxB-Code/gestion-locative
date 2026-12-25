"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta

def test_baux_expirants_excluent_les_baux_deja_echus(db_test):
    from db.alertes import get_baux_expirants

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) "
        "VALUES ('soc_exp', 'SCI Echeances')"
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2, archive)
        VALUES ('bien_exp', 'soc_exp', '3 rue des Echeances', 50.0, 0)
        """
    )
    dans_30j = (date.today() + timedelta(days=30)).isoformat()
    il_y_a_2_ans = (date.today() - timedelta(days=730)).isoformat()
    locataires = [

        ('loc_avenir', 'Martin Avenir', dans_30j),

        ('loc_echu', 'Durand Echu', il_y_a_2_ans),
    ]
    for id_loc, nom, expiration in locataires:
        conn.execute(
            """
            INSERT OR IGNORE INTO locataires
                (id_locataire, identite_complete, id_bien_affecte,
                 date_entree_bail, date_expiration_bail, statut_locataire,
                 loyer_hc_bail, desactiver_alerte_email)
            VALUES (?, ?, NULL, '2023-01-01', ?, 'Actif', 50000, 0)
            """,
            (id_loc, nom, expiration),
        )
    conn.commit()
    conn.close()

    resultats = get_baux_expirants(jours=90)
    ids = {r['id_locataire'] for r in resultats}

    assert 'loc_avenir' in ids
    assert 'loc_echu' not in ids
    for r in resultats:
        assert r['jours_restants'] >= 0
