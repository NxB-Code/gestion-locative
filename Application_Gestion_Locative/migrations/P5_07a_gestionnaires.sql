-- Migration : P5_07a_gestionnaires
-- Date : 2026-04-27
-- Description : Création du référentiel gestionnaires, table N-N bien_gestionnaires,
--               index associés et ajout colonne id_gestionnaire sur versements_gestionnaire.
--               Migration 100 % additive — aucune ligne supprimée, aucune colonne modifiée.
--               Option C DEC-031 Q3 : gestionnaire_nom conservé, id_gestionnaire ajouté.

-- ─── 1. Table gestionnaires ───────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS gestionnaires (
    id_gestionnaire       TEXT PRIMARY KEY,
    nom                   TEXT NOT NULL DEFAULT '',
    forme_juridique       TEXT DEFAULT '',
    siret                 TEXT DEFAULT '',
    contact_principal     TEXT DEFAULT '',
    contact_fonction      TEXT DEFAULT '',
    telephone             TEXT DEFAULT '',
    email                 TEXT DEFAULT '',
    adresse               TEXT DEFAULT '',
    portail_url           TEXT DEFAULT '',
    portail_identifiant   TEXT DEFAULT '',
    iban                  TEXT DEFAULT '',
    bic                   TEXT DEFAULT '',
    taux_honoraires_pct   REAL DEFAULT 0,
    forfait_honoraires_centimes INTEGER DEFAULT 0,
    date_debut_relation   TEXT DEFAULT '',
    date_fin_relation     TEXT DEFAULT '',
    notes                 TEXT DEFAULT '',
    statut                TEXT DEFAULT 'Actif',
    date_creation         TEXT DEFAULT ''
);

-- ─── 2. Table N-N bien_gestionnaires ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bien_gestionnaires (
    id_bien            TEXT NOT NULL REFERENCES biens(id_bien) ON UPDATE CASCADE,
    id_gestionnaire    TEXT NOT NULL REFERENCES gestionnaires(id_gestionnaire) ON UPDATE CASCADE,
    date_debut_mandat  TEXT DEFAULT '',
    date_fin_mandat    TEXT DEFAULT '',
    type_mandat        TEXT DEFAULT 'gestion_locative',
    notes              TEXT DEFAULT '',
    PRIMARY KEY (id_bien, id_gestionnaire, date_debut_mandat)
);

-- ─── 3. Index sur bien_gestionnaires ─────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_bien_gest_bien
    ON bien_gestionnaires(id_bien);

CREATE INDEX IF NOT EXISTS idx_bien_gest_gest
    ON bien_gestionnaires(id_gestionnaire);

CREATE INDEX IF NOT EXISTS idx_bien_gest_actifs
    ON bien_gestionnaires(id_bien) WHERE date_fin_mandat = '';

-- ─── 4. ALTER TABLE versements_gestionnaire — ajout FK id_gestionnaire ────────
-- ALTER ADD COLUMN est idempotent dans SQLite >= 3.37 (IF NOT EXISTS supporté)
-- Fallback : la colonne est nullable, pas de valeur par défaut obligatoire.
ALTER TABLE versements_gestionnaire
    ADD COLUMN id_gestionnaire TEXT NULL REFERENCES gestionnaires(id_gestionnaire);
