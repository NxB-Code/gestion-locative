-- Migration : P5_07b_syndics
-- Date : 2026-04-28
-- Description : Creation du referentiel syndics, table N-N bien_syndics,
--               index associes et ajout colonnes id_emetteur_gestionnaire
--               et id_emetteur_syndic sur quittances_importees.
--               Migration 100 % additive — aucune ligne supprimee, aucune colonne modifiee.
--               Option C DEC-031 : champ texte emetteur conserve, FK ajoutees.

-- ─── 1. Table syndics ─────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS syndics (
    id_syndic                   TEXT PRIMARY KEY,
    nom                         TEXT NOT NULL DEFAULT '',
    forme_juridique             TEXT DEFAULT '',
    siret                       TEXT DEFAULT '',
    numero_carte_pro_g          TEXT DEFAULT '',
    contact_principal           TEXT DEFAULT '',
    contact_fonction            TEXT DEFAULT '',
    telephone                   TEXT DEFAULT '',
    email                       TEXT DEFAULT '',
    adresse                     TEXT DEFAULT '',
    portail_url                 TEXT DEFAULT '',
    portail_identifiant         TEXT DEFAULT '',
    numero_registre_copros      TEXT DEFAULT '',
    honoraires_syndic_annuel_centimes INTEGER DEFAULT 0,
    date_debut_relation         TEXT DEFAULT '',
    date_fin_relation           TEXT DEFAULT '',
    notes                       TEXT DEFAULT '',
    statut                      TEXT DEFAULT 'Actif',
    date_creation               TEXT DEFAULT ''
);

-- ─── 2. Table N-N bien_syndics ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bien_syndics (
    id_bien    TEXT NOT NULL REFERENCES biens(id_bien) ON UPDATE CASCADE,
    id_syndic  TEXT NOT NULL REFERENCES syndics(id_syndic) ON UPDATE CASCADE,
    date_debut TEXT DEFAULT '',
    date_fin   TEXT DEFAULT '',
    notes      TEXT DEFAULT '',
    PRIMARY KEY (id_bien, id_syndic, date_debut)
);

-- ─── 3. Index sur bien_syndics ────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_bien_syndics_bien
    ON bien_syndics(id_bien);

CREATE INDEX IF NOT EXISTS idx_bien_syndics_syndic
    ON bien_syndics(id_syndic);

CREATE INDEX IF NOT EXISTS idx_bien_syndics_actifs
    ON bien_syndics(id_bien) WHERE date_fin = '';

-- ─── 4. ALTER TABLE quittances_importees — ajout FK emetteurs ────────────────
-- ALTER ADD COLUMN est idempotent dans SQLite >= 3.37 (IF NOT EXISTS supporte)
-- Au plus une des deux colonnes est non-NULL (regle metier cote code).
ALTER TABLE quittances_importees
    ADD COLUMN id_emetteur_gestionnaire TEXT NULL REFERENCES gestionnaires(id_gestionnaire);

ALTER TABLE quittances_importees
    ADD COLUMN id_emetteur_syndic TEXT NULL REFERENCES syndics(id_syndic);
