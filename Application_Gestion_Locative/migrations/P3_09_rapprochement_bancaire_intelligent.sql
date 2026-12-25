-- Migration P3_09 : Rapprochement bancaire intelligent
-- Date : 2026-04-03
-- Description : Ajoute la colonne score_confiance à releve_bancaire
--               pour stocker le niveau de confiance (0-100) de chaque rapprochement.
--               La migration est intégrée dans db/core.py (_migrate) et s'exécute
--               automatiquement au démarrage de l'application (idempotente via IF NOT EXISTS).

-- Note : SQLite ne supporte pas "ADD COLUMN IF NOT EXISTS".
-- Le code Python vérifie l'existence de la colonne avant d'exécuter ALTER TABLE.
-- Ce fichier documente la migration pour référence.

ALTER TABLE releve_bancaire ADD COLUMN score_confiance INTEGER DEFAULT NULL;

-- Index pour filtrer rapidement par score (optionnel, utile si beaucoup de lignes)
-- CREATE INDEX IF NOT EXISTS idx_releve_score ON releve_bancaire(score_confiance);
