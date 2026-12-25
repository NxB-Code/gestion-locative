"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261130_fonc1b_communications_code_document'

COLONNES = (
    ('code_document', "TEXT DEFAULT ''"),
    ('periode', "TEXT DEFAULT ''"),
)

def migrer_communications_code_document(conn):
    """Documentation retirée de la version publique."""
    existantes = {ligne[1] for ligne in conn.execute("PRAGMA table_info(communications)").fetchall()}
    if not existantes:
        return 0
    ajoutees = 0
    for nom, definition in COLONNES:
        if nom not in existantes:
            conn.execute(f"ALTER TABLE communications ADD COLUMN {nom} {definition}")
            ajoutees += 1
    return ajoutees
