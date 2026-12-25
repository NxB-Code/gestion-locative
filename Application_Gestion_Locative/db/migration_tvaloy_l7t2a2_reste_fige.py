"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261218_tvaloy_l7t2a2_reste_journal_r4'

DDL = ("CREATE TABLE IF NOT EXISTS tva_reste_journal ("
       "id INTEGER PRIMARY KEY AUTOINCREMENT, "
       "id_transaction TEXT NOT NULL, "
       "id_locataire TEXT NOT NULL, "
       "mois_facturation TEXT NOT NULL, "
       "porte_reste INTEGER NOT NULL CHECK (porte_reste IN (0, 1)), "
       "date_ligne TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))")

DDL_INDEX = "CREATE INDEX IF NOT EXISTS idx_tva_reste_journal_flux ON tva_reste_journal (id_transaction, id)"

DECLENCHEURS = (
    ('trg_tva_reste_journal_pas_de_modification', 'UPDATE', None,
     "SELECT RAISE(ABORT, 'Une ligne du journal de la TVA figee au reste ne se modifie pas.')"),
    ('trg_tva_reste_journal_pas_de_suppression', 'DELETE', None,
     "SELECT RAISE(ABORT, 'Une ligne du journal de la TVA figee au reste ne se supprime pas.')"),
    ('trg_tva_reste_journal_pas_de_remplacement', 'INSERT', "EXISTS (SELECT 1 FROM tva_reste_journal j WHERE j.id = NEW.id)",
     "SELECT RAISE(ABORT, 'Une ligne du journal de la TVA figee au reste ne se remplace pas.')"),
)

def migrer_tva_reste_figee(conn):
    """Documentation retirée de la version publique."""
    conn.execute(DDL)
    conn.execute(DDL_INDEX)
    for nom, evenement, condition, corps in DECLENCHEURS:
        quand = f" WHEN {condition}" if condition else ''
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} BEFORE {evenement} ON tva_reste_journal{quand} BEGIN {corps}; END")
