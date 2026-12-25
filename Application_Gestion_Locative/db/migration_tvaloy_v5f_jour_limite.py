"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261210_tvaloy_v5f_jour_limite_paiement'

COLONNES = (
    ('locataires', 'jour_limite_paiement', 'INTEGER'),
)

def migrer_jour_limite_paiement(conn):
    """Documentation retirée de la version publique."""
    ajoutees = 0
    for table, nom, definition in COLONNES:
        existantes = {ligne[1] for ligne in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if existantes and nom not in existantes:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")
            ajoutees += 1
    return ajoutees
