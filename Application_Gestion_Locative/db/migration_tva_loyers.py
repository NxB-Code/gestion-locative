"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261101_ca3b1a_tva_loyers'

REGIMES = ('exonere', 'franchise', 'taxable_plein_droit', 'taxable_option')

_LISTE_REGIMES = ','.join(f"'{r}'" for r in REGIMES)

CHECK_REGIME = f"CHECK (regime_tva IS NULL OR regime_tva IN ({_LISTE_REGIMES}))"

CHECK_TAUX = ("CHECK (taux_tva_pdm IS NULL OR (typeof(taux_tva_pdm) = 'integer' "
              "AND taux_tva_pdm BETWEEN 0 AND 10000))")

CHECK_TVA_APPELEE = "CHECK (typeof(tva_appelee) = 'integer')"

DEFINITION_LOCATAIRES_REGIME = f"TEXT DEFAULT NULL {CHECK_REGIME}"
DEFINITION_LOCATAIRES_TAUX = f"INTEGER DEFAULT NULL {CHECK_TAUX}"
DEFINITION_FLUX_TAUX = f"INTEGER DEFAULT NULL {CHECK_TAUX}"
DEFINITION_FLUX_TVA = f"INTEGER NOT NULL DEFAULT 0 {CHECK_TVA_APPELEE}"

COLONNES = (
    ('locataires', 'regime_tva', DEFINITION_LOCATAIRES_REGIME),
    ('locataires', 'taux_tva_pdm', DEFINITION_LOCATAIRES_TAUX),
    ('flux_financiers', 'taux_tva_pdm', DEFINITION_FLUX_TAUX),
    ('flux_financiers', 'tva_appelee', DEFINITION_FLUX_TVA),
)

NOMS_DECLENCHEURS = ('trg_tva_flux_insert', 'trg_tva_flux_update')

MSG_SQL = ("TVA incoherente : un flux sans taux de TVA decide (taux_tva_pdm vide) ou a taux zero ne peut pas porter de TVA "
           "appelee (tva_appelee doit valoir 0).")

_CONDITION_INCOHERENTE = "COALESCE(NEW.taux_tva_pdm, 0) = 0 AND NEW.tva_appelee IS NOT 0"

_DDL_DECLENCHEURS = {
    'trg_tva_flux_insert': (
        "CREATE TRIGGER trg_tva_flux_insert BEFORE INSERT ON flux_financiers "
        f"WHEN {_CONDITION_INCOHERENTE} "
        f"BEGIN SELECT RAISE(ABORT, '{MSG_SQL}'); END"),

    'trg_tva_flux_update': (
        "CREATE TRIGGER trg_tva_flux_update BEFORE UPDATE OF taux_tva_pdm, tva_appelee ON flux_financiers "
        f"WHEN {_CONDITION_INCOHERENTE} "
        f"BEGIN SELECT RAISE(ABORT, '{MSG_SQL}'); END"),
}

def poser_declencheurs(conn):
    """Documentation retirée de la version publique."""
    conn.execute("SAVEPOINT tva_loyers_declencheurs")
    try:
        for nom in NOMS_DECLENCHEURS:
            conn.execute(f"DROP TRIGGER IF EXISTS {nom}")
            conn.execute(_DDL_DECLENCHEURS[nom])
    except BaseException:
        conn.execute("ROLLBACK TO tva_loyers_declencheurs")
        conn.execute("RELEASE tva_loyers_declencheurs")
        raise
    conn.execute("RELEASE tva_loyers_declencheurs")

def migrer_tva_loyers(conn):
    """Documentation retirée de la version publique."""
    for table, colonne, definition in COLONNES:
        existantes = {r[1] for r in conn.execute(f'PRAGMA table_info({table})')}
        if colonne not in existantes:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {colonne} {definition}")
    poser_declencheurs(conn)
