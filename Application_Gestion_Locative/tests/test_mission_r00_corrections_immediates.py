"""Documentation retirée de la version publique."""
import re
import sqlite3

def test_date_limite_nominal():
    """Documentation retirée de la version publique."""
    from routes.locatif.avis import _calculer_date_limite
    assert _calculer_date_limite('2026-07', jour=1) == '01/07/2026'

def test_date_limite_decembre_bascule_annee():
    """Documentation retirée de la version publique."""
    from routes.locatif.avis import _calculer_date_limite
    assert _calculer_date_limite('2026-12', jour=1) == '01/12/2026'

def test_date_limite_mois_invalide():
    """Documentation retirée de la version publique."""
    from routes.locatif.avis import _calculer_date_limite
    assert _calculer_date_limite('n/a', jour=1) is None
    assert _calculer_date_limite('2026-13', jour=1) is None

def test_types_action_contentieux_contient_ouverture():
    """Documentation retirée de la version publique."""
    from db.gestion import TYPES_ACTION_CONTENTIEUX
    assert 'Ouverture du dossier' in TYPES_ACTION_CONTENTIEUX

    assert 'Relance email envoyée' in TYPES_ACTION_CONTENTIEUX

def _seed_contentieux(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('soc_r00', 'SCI Exemple', 0)"
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete,
             loyer_hc_base, charges_base, surface_m2, archive)
        VALUES ('bien_r00', 'soc_r00', '10 rue des Tests', 70000, 6000, 45.0, 0)
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles)
        VALUES ('loc_r00', 'Martin Test', 'bien_r00',
                '2025-01-01', '2027-12-31', 'Actif',
                70000, 6000, 70000, 70000, 0, 6000)
        """
    )
    conn.commit()
    conn.close()

def test_contentieux_liste_affiche_score_calcule(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_contentieux(db_test)
    from database import ouvrir_contentieux
    ouvrir_contentieux('loc_r00', 12345)

    resp = app_test.get('/contentieux')
    assert resp.status_code == 200
    html = resp.data.decode('utf-8')

    assert re.search(r'bg-success[^"]*"[^>]*>\s*\d+\s*<', html), (
        "le badge de score de la liste doit afficher un score numérique "
        "calculé, pas le tiret par défaut"
    )
