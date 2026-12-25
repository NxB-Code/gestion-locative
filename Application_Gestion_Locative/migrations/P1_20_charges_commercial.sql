-- Migration P1_20 — Charges selon contrat pour baux commerciaux
-- Ajout du champ mode_charges_commercial sur la table locataires
-- Ce champ détermine le mécanisme de charges pour les baux commerciaux.
-- Valeurs : '' (habitation, comportement inchangé) | 'forfait_contractuel'
--         | 'provision_charges_reelles' | 'triple_net' | 'refacturation_integrale'
-- Migration idempotente : ALTER TABLE échoue silencieusement si la colonne existe déjà.

ALTER TABLE locataires ADD COLUMN mode_charges_commercial TEXT DEFAULT '';
