"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261213_tvaloy_l7t1c_adresse_preneur'

COLONNES = (
    ('locataires', 'adresse_preneur', "TEXT NOT NULL DEFAULT ''"),
)

def migrer_adresse_preneur(conn):
    """Documentation retirée de la version publique."""
    ajoutees = 0
    for table, nom, definition in COLONNES:
        existantes = {ligne[1] for ligne in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if existantes and nom not in existantes:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")
            ajoutees += 1
    return ajoutees
