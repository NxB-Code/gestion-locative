-- Migration P5_01 — biens : zéros parasites vers NULL
--
-- Origine : WARN-001 campagne QA visuelle P5 du 2026-04-18
--   Rapport : Tests/Rapport_Test_2026-04-18_P5_Visuelle_Post_Corrections.md
--   Arbitrage bailleur : 2026-04-18 — pour les 3 champs annee_construction,
--   nb_pieces et nb_pieces_principales, une valeur 0 n'a aucun sens métier.
--   Les 0 en base correspondent systématiquement à des informations manquantes,
--   jamais à des saisies volontaires. Migration 0 → NULL sûre et validée.
--
-- Contexte : la correction Gardes_NULL (2026-04-18) corrige le comportement à
--   la saisie (nouveaux biens stockent NULL). Cette migration aligne les biens
--   existants saisis avant cette correction.
--
-- Idempotence : chaque UPDATE ne touche que les lignes WHERE colonne = 0.
--   Re-exécuter cette migration après la première fois n'a aucun effet de bord
--   (il ne reste plus de 0 à convertir).
--
-- Rollback : copie de sauvegarde dans
--   Backups/biens_before_migration_zeros_vers_null_2026-04-18_1200.db

-- 1. Conversion annee_construction = 0 → NULL
UPDATE biens
SET annee_construction = NULL
WHERE annee_construction = 0;

-- 2. Conversion nb_pieces = 0 → NULL
UPDATE biens
SET nb_pieces = NULL
WHERE nb_pieces = 0;

-- 3. Conversion nb_pieces_principales = 0 → NULL
UPDATE biens
SET nb_pieces_principales = NULL
WHERE nb_pieces_principales = 0;

-- Vérification optionnelle (à exécuter après migration pour contrôle) :
-- SELECT COUNT(*) AS doit_etre_zero FROM biens WHERE annee_construction = 0;
-- SELECT COUNT(*) AS doit_etre_zero FROM biens WHERE nb_pieces = 0;
-- SELECT COUNT(*) AS doit_etre_zero FROM biens WHERE nb_pieces_principales = 0;
