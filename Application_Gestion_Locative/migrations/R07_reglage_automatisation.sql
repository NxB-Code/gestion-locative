-- Migration R07 : socle du réglage d'automatisation par type d'acte (Décision D3)
-- Date : 2026-07-02
-- Description : migre la sémantique du paramètre `auto_quittance_email`
--               (table générique `parametres`) de booléen '0'/'1' (jamais
--               réellement exploité — paramètre fantôme, cf. Mission R07
--               constat #2) vers la sémantique générique 'preparer'/
--               'automatique' du mécanisme D3 (db/automatisation.py).
--
-- Convention de clé : auto_<code_acte> — clé déjà existante
-- ('auto_quittance_email'), réutilisée telle quelle. R08 (relances) et R09
-- (révisions) ajouteront leurs propres clés 'auto_<code_acte>' sans nouvelle
-- table ni nouvelle migration de structure.
--
-- Règle de conversion (aucune perte, défaut sûr) :
--   '1'                    -> 'automatique'
--   '0' / absent / autre   -> 'preparer'   (comportement par défaut, décision D3 :
--                                            confiance progressive, jamais
--                                            automatique par défaut)
--
-- Note : la migration réelle des données s'exécute dans db/schema.py
-- (fonction _migrate, bloc "Mission R07"), idempotente (ne rejoue rien si
-- la valeur est déjà 'automatique'/'preparer'), au démarrage de
-- l'application. Ce fichier documente la migration pour référence,
-- conformément au pattern déjà en place (voir R06_import_rapports.sql).
--
-- Aucune nouvelle table ni nouvelle colonne : la table `parametres`
-- (cle, valeur, id_societe) existe déjà (migration QA_03 P3).

UPDATE parametres
   SET valeur = CASE WHEN valeur = '1' THEN 'automatique' ELSE 'preparer' END
 WHERE cle = 'auto_quittance_email'
   AND valeur NOT IN ('automatique', 'preparer');
