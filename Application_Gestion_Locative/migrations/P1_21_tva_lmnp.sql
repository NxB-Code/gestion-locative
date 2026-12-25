-- Migration P1_21 — TVA conditionnelle LMNP (para-hôtellerie / tourisme classé)
-- Ajout de 2 colonnes sur la table biens pour gérer l'assujettissement TVA.
-- type_activite_lmnp : '' = pas de TVA (habitation classique)
--   'parahotellerie'      → TVA 10% (3/4 services : PdJ, ménage, linge, accueil)
--   'tourisme_classe'     → TVA 10% (classement préfectoral)
--   'tourisme_non_classe' → TVA 20%
--   'autre_tva'           → taux à saisir manuellement
-- taux_tva : taux en % (REAL), 0 = pas de TVA.
-- Migration idempotente : ALTER TABLE échoue silencieusement si la colonne existe déjà.

ALTER TABLE biens ADD COLUMN type_activite_lmnp TEXT DEFAULT '';
ALTER TABLE biens ADD COLUMN taux_tva REAL DEFAULT 0;
