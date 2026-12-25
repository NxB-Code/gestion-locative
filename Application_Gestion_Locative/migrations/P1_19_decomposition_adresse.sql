-- Migration : P1_19 — Décomposition adresse + détection automatique zone tendue
-- Date : 2026-04-06
-- Description : Ajoute 4 colonnes d'adresse structurée sur la table biens.
--               Le champ adresse_complete existant est conservé (recalculé à chaque save).
--               Migration non destructive : défauts vides, aucune donnée existante altérée.

ALTER TABLE biens ADD COLUMN adresse_numero_rue  TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN adresse_complement  TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN adresse_code_postal TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN adresse_ville       TEXT DEFAULT '';
