-- Migration P5_02 — biens : champs montant zéros parasites vers NULL
--
-- Origine : Correction_P5_Migration_Biens_Montants_Zeros_Vers_NULL (2026-04-18)
--   Arbitrage bailleur 2026-04-18, option « a » : pour ces 5 champs montant
--   optionnels, une valeur 0 n'a aucun sens métier (pas de bien acheté à 0 €,
--   pas de taxe foncière à 0 €, etc.). Les 0 en base correspondent à des
--   informations manquantes, jamais à des saisies volontaires.
--   Migration 0 → NULL sûre et validée.
--
-- Dépendance : Correction_P5_Preremplissage_Formulaires_Et_Step (2026-04-18)
--   Cette correction a introduit _safe_cents_or_none() côté saisie pour que
--   les nouveaux biens stockent NULL si le champ est vide. La présente
--   migration aligne les biens existants saisis avant cette correction.
--
-- Cohérence : même pattern que P5_01_biens_zeros_vers_null.sql (2026-04-18)
--   qui a migré annee_construction, nb_pieces, nb_pieces_principales.
--
-- Idempotence : chaque UPDATE ne touche que les lignes WHERE colonne = 0.
--   Re-exécuter cette migration après la première fois n'a aucun effet de bord
--   (il ne reste plus de 0 à convertir).
--
-- Rollback : copie de sauvegarde dans
--   Backups/biens_before_migration_montants_zeros_vers_null_2026-04-18_1420.db

-- 1. Conversion valeur_achat = 0 → NULL
UPDATE biens
SET valeur_achat = NULL
WHERE valeur_achat = 0;

-- 2. Conversion taxe_fonciere = 0 → NULL
UPDATE biens
SET taxe_fonciere = NULL
WHERE taxe_fonciere = 0;

-- 3. Conversion assurance_annuelle = 0 → NULL
UPDATE biens
SET assurance_annuelle = NULL
WHERE assurance_annuelle = 0;

-- 4. Conversion interet_emprunt = 0 → NULL
UPDATE biens
SET interet_emprunt = NULL
WHERE interet_emprunt = 0;

-- 5. Conversion gli_prime_annuelle = 0 → NULL
UPDATE biens
SET gli_prime_annuelle = NULL
WHERE gli_prime_annuelle = 0;

-- Vérification optionnelle (à exécuter après migration pour contrôle) :
-- SELECT COUNT(*) AS doit_etre_zero FROM biens WHERE valeur_achat = 0;
-- SELECT COUNT(*) AS doit_etre_zero FROM biens WHERE taxe_fonciere = 0;
-- SELECT COUNT(*) AS doit_etre_zero FROM biens WHERE assurance_annuelle = 0;
-- SELECT COUNT(*) AS doit_etre_zero FROM biens WHERE interet_emprunt = 0;
-- SELECT COUNT(*) AS doit_etre_zero FROM biens WHERE gli_prime_annuelle = 0;
