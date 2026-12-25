"""Documentation retirée de la version publique."""

def installer_nav_url(app):
    """Documentation retirée de la version publique."""
    from services.navigation_unifiee import nav_url
    app.jinja_env.globals['nav_url'] = nav_url
    return app

def semer_dpe_valide(db_path, id_bien, emission='2021-07-01'):
    """Documentation retirée de la version publique."""
    import sqlite3
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO documents (id_document, type_entite, id_entite, type_document, "
            "nom_fichier, date_emission, statut) VALUES (?, 'bien', ?, 'diagnostic_dpe', "
            "'dpe-semis.pdf', ?, 'Valide')", (f'DPE-SEMIS-{id_bien}', id_bien, emission))
