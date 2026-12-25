"""Documentation retirée de la version publique."""
import sqlite3

def test_filtre_surligner_snippet_echappe_puis_surligne():
    from app import surligner_snippet_filter

    rendu = str(surligner_snippet_filter(
        "<script>alert(1)</script> … [[MARK]]loyer[[/MARK]] impayé"
    ))
    assert '<script>' not in rendu
    assert '&lt;script&gt;' in rendu
    assert '<mark>loyer</mark>' in rendu

def test_filtre_surligner_snippet_tolere_vide():
    from app import surligner_snippet_filter
    assert str(surligner_snippet_filter(None)) == ''
    assert str(surligner_snippet_filter('')) == ''

def test_base_html_ne_rend_plus_les_flash_en_safe():
    from pathlib import Path
    base = (Path(__file__).resolve().parent.parent / 'templates' / 'base.html')
    contenu = base.read_text(encoding='utf-8')
    assert 'message|safe' not in contenu, (
        "Le rendu |safe des messages flash a été retiré par l'audit #10 : "
        "les flash interpolent des saisies utilisateur."
    )

def test_flash_avec_html_est_echappe_dans_la_page(db_test, app_test):
    """Documentation retirée de la version publique."""
    with app_test.session_transaction() as sess:
        sess['_flashes'] = [
            ('warning', 'Saisie test <img src=x onerror=alert(1)> fin'),
        ]
    reponse = app_test.get('/', follow_redirects=True)
    texte = reponse.get_data(as_text=True)
    assert '<img src=x onerror=' not in texte
    assert '&lt;img src=x onerror=' in texte

def test_solde_locataire_exclut_les_flux_archives(db_test):
    from db.entites import get_solde_locataire

    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) "
        "VALUES ('soc_solde', 'SCI Solde')"
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2, archive)
        VALUES ('bien_solde', 'soc_solde', '9 rue du Solde', 30.0, 0)
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, statut_locataire, loyer_hc_bail)
        VALUES ('loc_solde', 'Durand Solde', 'bien_solde',
                '2025-01-01', 'Actif', 60000)
        """
    )
    flux = [

        ('FLX-S1', '2026-01', 60000, 60000, 0),

        ('FLX-S2', '2026-02', 99000, 0, 1),

        ('FLX-S3', '2026-03', 60000, 0, 0),
    ]
    for id_tx, mois, appele, encaisse, archive in flux:

        conn.execute(
            """
            INSERT OR IGNORE INTO flux_financiers
                (id_transaction, mois_facturation, id_locataire,
                 loyer_hc_appele, total_appele, total_encaisse_reel,
                 statut_paiement, archive)
            VALUES (?, ?, 'loc_solde', ?, ?, ?, 'En attente', ?)
            """,
            (id_tx, mois, appele, appele, encaisse, archive),
        )
    conn.commit()
    conn.close()

    bilan = get_solde_locataire('loc_solde')
    assert bilan['total_appele'] == 120000
    assert bilan['total_encaisse'] == 60000
    assert bilan['solde_du'] == 60000
    ids_flux = {f['id_transaction'] for f in bilan['flux']}
    assert 'FLX-S2' not in ids_flux
