"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261102_orc1_nature_fiscale'

DEDUCTIBLE = 'deductible'
NON_DEDUCTIBLE = 'non_deductible'
NATURES = (DEDUCTIBLE, NON_DEDUCTIBLE)

_LISTE_NATURES = ', '.join(f"'{n}'" for n in NATURES)

CHECK_NATURE = f"CHECK (nature_fiscale IN ({_LISTE_NATURES}))"
DEFINITION_NATURE = f"TEXT NOT NULL DEFAULT '{DEDUCTIBLE}' {CHECK_NATURE}"

TABLE = 'regularisation_lignes'
COLONNE = 'nature_fiscale'

NOMS_DECLENCHEURS = ('trg_reglignes_nonded_insert', 'trg_reglignes_nonded_update')

MSG_SQL = ("Ligne de regularisation incoherente : une ligne non deductible doit etre non recuperable "
           "(recuperable = 0) ; une ligne recuperable est toujours deductible.")

_CONDITION_INCOHERENTE = (f"NEW.nature_fiscale IS '{NON_DEDUCTIBLE}' AND COALESCE(NEW.recuperable, 1) IS NOT 0")

_DDL_DECLENCHEURS = {
    'trg_reglignes_nonded_insert': (
        f"CREATE TRIGGER trg_reglignes_nonded_insert BEFORE INSERT ON {TABLE} "
        f"WHEN {_CONDITION_INCOHERENTE} "
        f"BEGIN SELECT RAISE(ABORT, '{MSG_SQL}'); END"),

    'trg_reglignes_nonded_update': (
        f"CREATE TRIGGER trg_reglignes_nonded_update BEFORE UPDATE OF nature_fiscale, recuperable ON {TABLE} "
        f"WHEN {_CONDITION_INCOHERENTE} "
        f"BEGIN SELECT RAISE(ABORT, '{MSG_SQL}'); END"),
}

def poser_declencheurs(conn):
    """Documentation retirée de la version publique."""
    conn.execute("SAVEPOINT nature_fiscale_declencheurs")
    try:
        for nom in NOMS_DECLENCHEURS:
            conn.execute(f"DROP TRIGGER IF EXISTS {nom}")
            conn.execute(_DDL_DECLENCHEURS[nom])
    except BaseException:
        conn.execute("ROLLBACK TO nature_fiscale_declencheurs")
        conn.execute("RELEASE nature_fiscale_declencheurs")
        raise
    conn.execute("RELEASE nature_fiscale_declencheurs")

def migrer_nature_fiscale(conn):
    """Documentation retirée de la version publique."""
    existantes = {r[1] for r in conn.execute(f'PRAGMA table_info({TABLE})')}
    if COLONNE not in existantes:
        conn.execute(f"ALTER TABLE {TABLE} ADD COLUMN {COLONNE} {DEFINITION_NATURE}")
    poser_declencheurs(conn)
