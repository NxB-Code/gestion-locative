"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261208_tvaloy_p2_bail_tva_charges'

COLONNES = (
    ('locataires', 'provisions_regularisees', 'TEXT'),
    ('locataires', 'impots_refactures', 'INTEGER'),
    ('flux_financiers', 'tva_base_ht', 'INTEGER'),
)

def migrer_bail_tva_charges(conn):
    """Documentation retirée de la version publique."""
    ajoutees = 0
    for table, nom, definition in COLONNES:
        existantes = {ligne[1] for ligne in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if existantes and nom not in existantes:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")
            ajoutees += 1
    return ajoutees
