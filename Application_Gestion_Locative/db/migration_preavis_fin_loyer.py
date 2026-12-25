"""Documentation retirée de la version publique."""

ID_MIGRATION = '20261223_preavis_fin_loyer'

COLONNES = (
    ('locataires', 'motif_fin_loyer', "TEXT NOT NULL DEFAULT ''"),
    ('locataires', 'date_fin_loyer', "TEXT NOT NULL DEFAULT ''"),
    ('locataires', 'logement_au_depart', "TEXT NOT NULL DEFAULT ''"),
    ('locataires', 'suivants_connus', "TEXT NOT NULL DEFAULT ''"),
    ('locataires', 'fin_bail_a_la_sortie', "TEXT NOT NULL DEFAULT ''"),
)

_LUES = {'locataires': {'id_locataire', 'id_bien_affecte', 'statut_locataire', 'date_entree_bail', 'archive'},
         'biens': {'id_bien', 'regime_location', 'type_lot', 'zone_tendue'}, 'flux_financiers': {'id_locataire', 'archive'}}

DECLENCHEURS = {
    'trg_fin_loyer_logement': """AFTER UPDATE OF regime_location, type_lot, zone_tendue ON biens
WHEN COALESCE(OLD.regime_location, '') <> COALESCE(NEW.regime_location, '') OR COALESCE(OLD.type_lot, '') <> COALESCE(NEW.type_lot, '')
  OR COALESCE(OLD.zone_tendue, 0) <> COALESCE(NEW.zone_tendue, 0)
BEGIN
  UPDATE locataires SET logement_au_depart = COALESCE(NULLIF(OLD.regime_location, ''), 'Vide') || '|' || COALESCE(OLD.type_lot, '')
         || '|' || (CASE WHEN COALESCE(OLD.zone_tendue, 0) = 0 THEN '0' ELSE '1' END)
   WHERE id_bien_affecte = OLD.id_bien AND statut_locataire = 'Sorti' AND logement_au_depart = '';
END""",
    'trg_fin_loyer_suivant': """AFTER UPDATE OF id_bien_affecte, archive ON locataires
WHEN COALESCE(OLD.id_bien_affecte, '') <> '' AND COALESCE(OLD.archive, 0) = 0
 AND (COALESCE(NEW.id_bien_affecte, '') <> OLD.id_bien_affecte OR COALESCE(NEW.archive, 0) <> 0)
 AND COALESCE(OLD.date_entree_bail, '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
 AND EXISTS (SELECT 1 FROM flux_financiers f WHERE f.id_locataire = OLD.id_locataire AND COALESCE(f.archive, 0) = 0)
BEGIN
  UPDATE locataires SET suivants_connus = TRIM(suivants_connus || ' ' || substr(OLD.date_entree_bail, 1, 10))
   WHERE id_bien_affecte = OLD.id_bien_affecte AND id_locataire <> OLD.id_locataire AND statut_locataire = 'Sorti'
     AND instr(suivants_connus, substr(OLD.date_entree_bail, 1, 10)) = 0;
END""",
    'trg_fin_loyer_retour': """AFTER UPDATE OF statut_locataire ON locataires
WHEN OLD.statut_locataire = 'Sorti' AND COALESCE(NEW.statut_locataire, '') <> 'Sorti'
BEGIN
  UPDATE locataires SET logement_au_depart = '', suivants_connus = '', fin_bail_a_la_sortie = '' WHERE id_locataire = NEW.id_locataire;
END""",
}

def migrer_fin_loyer(conn):
    """Documentation retirée de la version publique."""
    ajoutees = 0
    for table, nom, definition in COLONNES:
        existantes = {ligne[1] for ligne in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if existantes and nom not in existantes:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")
            ajoutees += 1
    if all(colonnes <= {ligne[1] for ligne in conn.execute(f"PRAGMA table_info({table})").fetchall()}
           for table, colonnes in _LUES.items()):
        for nom, corps in DECLENCHEURS.items():
            conn.execute(f"CREATE TRIGGER IF NOT EXISTS {nom} {corps}")
    return ajoutees
