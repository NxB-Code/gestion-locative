"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261117_cpt2_remise_loyer'

CHECK_REMISE_BASE = "CHECK (typeof(remise_base) = 'integer' AND remise_base >= 0)"
CHECK_REMISE_TAXE = "CHECK (typeof(remise_taxe) = 'integer' AND remise_taxe >= 0)"

CHECK_DATE_REMISE = "CHECK (date_remise IS NULL OR date(date_remise) IS date_remise)"

DEFINITION_REMISE_BASE = f"INTEGER NOT NULL DEFAULT 0 {CHECK_REMISE_BASE}"
DEFINITION_REMISE_TAXE = f"INTEGER NOT NULL DEFAULT 0 {CHECK_REMISE_TAXE}"
DEFINITION_DATE_REMISE = f"TEXT DEFAULT NULL {CHECK_DATE_REMISE}"

COLONNES = (
    ('flux_financiers', 'remise_base', DEFINITION_REMISE_BASE),
    ('flux_financiers', 'remise_taxe', DEFINITION_REMISE_TAXE),
    ('flux_financiers', 'date_remise', DEFINITION_DATE_REMISE),
)

NOMS_DECLENCHEURS = ('trg_remise_flux_insert', 'trg_remise_flux_update')

MSG_SQL = ("Remise incoherente : une remise de loyer strictement positive porte une date de remise, et une date de "
           "remise suppose une remise strictement positive.")

_CONDITION_INCOHERENTE = "(NEW.remise_base + NEW.remise_taxe > 0) <> (NEW.date_remise IS NOT NULL)"

_DDL_DECLENCHEURS = {
    'trg_remise_flux_insert': (
        "CREATE TRIGGER IF NOT EXISTS trg_remise_flux_insert BEFORE INSERT ON flux_financiers "
        f"WHEN {_CONDITION_INCOHERENTE} "
        f"BEGIN SELECT RAISE(ABORT, '{MSG_SQL}'); END"),

    'trg_remise_flux_update': (
        "CREATE TRIGGER IF NOT EXISTS trg_remise_flux_update "
        "BEFORE UPDATE OF remise_base, remise_taxe, date_remise ON flux_financiers "
        f"WHEN {_CONDITION_INCOHERENTE} "
        f"BEGIN SELECT RAISE(ABORT, '{MSG_SQL}'); END"),
}

def migrer_remise_loyer(conn):
    """Documentation retirée de la version publique."""
    for table, colonne, definition in COLONNES:
        existantes = {r[1] for r in conn.execute(f'PRAGMA table_info({table})')}
        if colonne not in existantes:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {colonne} {definition}")
    for nom in NOMS_DECLENCHEURS:
        conn.execute(_DDL_DECLENCHEURS[nom])
