-- Migration R06.1 : compte-rendu persistant d'import de relevé bancaire
-- Date : 2026-07-02
-- Description : Ajoute la table import_rapports, qui remplace la troncature
--               "rejets[:3]" du flash d'import CSV (routes/rapprochement.py)
--               par un enregistrement complet et persistant, consultable
--               après rechargement via GET /rapprochement/import/<id_import>.
--
-- Note : la migration réelle est intégrée dans db/schema.py (bloc SCHEMA,
-- CREATE TABLE IF NOT EXISTS) et s'exécute automatiquement au démarrage de
-- l'application (idempotente). Ce fichier documente la migration pour
-- référence, conformément au pattern déjà en place pour les autres migrations
-- du dossier (voir P3_09_rapprochement_bancaire_intelligent.sql).

CREATE TABLE IF NOT EXISTS import_rapports (
    id_import      TEXT PRIMARY KEY,
    date_import    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    id_societe     TEXT NOT NULL DEFAULT '',
    nb_importees   INTEGER DEFAULT 0,
    nb_doublons    INTEGER DEFAULT 0,
    nb_rejets      INTEGER DEFAULT 0,
    nb_erreurs     INTEGER DEFAULT 0,
    resume_json    TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_import_rapports_societe ON import_rapports(id_societe);
CREATE INDEX IF NOT EXISTS idx_import_rapports_date    ON import_rapports(date_import);

-- Lien ligne bancaire -> compte-rendu d'import (distingue les lignes "sans
-- correspondance" de CET import de celles d'imports antérieurs).
ALTER TABLE releve_bancaire ADD COLUMN id_import TEXT DEFAULT '';
