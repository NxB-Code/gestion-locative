"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261130_fonc1b_biens_identifiant_baux_provisions'

COLONNES = (
    ('biens', 'identifiant_fiscal_local', "TEXT DEFAULT ''"),
    ('locataires', 'libelle_provisions', "TEXT DEFAULT ''"),
)

def migrer_biens_baux(conn):
    """Documentation retirée de la version publique."""
    ajoutees = 0
    for table, nom, definition in COLONNES:
        existantes = {ligne[1] for ligne in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if existantes and nom not in existantes:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")
            ajoutees += 1
    return ajoutees
