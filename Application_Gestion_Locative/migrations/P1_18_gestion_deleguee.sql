-- Migration : P1_18 — Gestion déléguée LMNP via tiers (exploitant / mandataire)
-- Date : 2026-04-06
-- Description : Ajout de 12 colonnes sur la table biens pour le suivi
--               du gestionnaire/exploitant en gestion déléguée.
--               Migration non destructive : valeurs par défaut, aucune donnée altérée.

-- Flag gestion déléguée (booléen)
ALTER TABLE biens ADD COLUMN gestion_deleguee INTEGER DEFAULT 0;

-- Identité du gestionnaire / exploitant
ALTER TABLE biens ADD COLUMN gestionnaire_nom TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN gestionnaire_siret TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN gestionnaire_adresse TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN gestionnaire_telephone TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN gestionnaire_email TEXT DEFAULT '';

-- Type et dates du mandat
ALTER TABLE biens ADD COLUMN gestionnaire_type_mandat TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN gestionnaire_date_debut TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN gestionnaire_date_fin TEXT DEFAULT '';

-- Conditions financières
ALTER TABLE biens ADD COLUMN gestionnaire_commission_pct REAL DEFAULT 0;
ALTER TABLE biens ADD COLUMN gestionnaire_loyer_garanti INTEGER DEFAULT 0;

-- Notes libres
ALTER TABLE biens ADD COLUMN gestionnaire_notes TEXT DEFAULT '';
