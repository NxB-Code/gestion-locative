"""Documentation retirée de la version publique."""

MIGRATION_ID = '20261026_depenses_lien_travaux'

def migrer_depenses_lien_travaux(conn):
    """Documentation retirée de la version publique."""
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
    if 'id_travaux' not in colonnes:
        conn.execute('ALTER TABLE depenses ADD COLUMN id_travaux TEXT DEFAULT NULL '
                     'REFERENCES travaux(id_travaux) ON UPDATE CASCADE ON DELETE RESTRICT')
    if 'sans_travail' not in colonnes:
        conn.execute('ALTER TABLE depenses ADD COLUMN sans_travail INTEGER NOT NULL DEFAULT 0')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_depenses_travaux ON depenses(id_travaux)')
