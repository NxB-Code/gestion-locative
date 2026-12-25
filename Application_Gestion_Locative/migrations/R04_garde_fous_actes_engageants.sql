-- Migration R04 : garde-fous avant actes engageants (Décision D3)
-- Date : 2026-07-02
-- Description : ajoute 3 colonnes support aux garde-fous des actes 4, 5 et 6
--               de la mission (contrôle d'incohérence bloquant / confirmation
--               récapitulative avant tout acte engageant). Aucune formule de
--               calcul métier modifiée — colonnes de traçabilité et de choix
--               utilisateur uniquement.
--
-- Note : la migration réelle s'exécute dans db/schema.py (fonction _migrate,
-- bloc "Mission R04"), idempotente (ALTER TABLE ADD COLUMN précédé d'une
-- vérification PRAGMA table_info, ne rejoue rien si la colonne existe déjà),
-- au démarrage de l'application. Ce fichier documente la migration pour
-- référence, conformément au pattern déjà en place (voir R06/R07).

-- 1. Acte 5 — TVA travaux : taux choisi, stocké en dixièmes de pourcent
--    (200=20%, 100=10%, 55=5.5%) pour rester un INTEGER (convention centimes
--    du projet). Défaut 200 : les lignes existantes restent au comportement
--    actuel (calcul ht*1.2) sans qu'aucune donnée ne soit perdue ni modifiée.
ALTER TABLE travaux ADD COLUMN taux_tva INTEGER DEFAULT 200;

-- 2. Acte 6 — Clôture contentieux : motif obligatoire désormais côté
--    formulaire. NULL/vide accepté pour les dossiers déjà clôturés avant
--    cette mission (pas de contrôle rétroactif).
ALTER TABLE contentieux ADD COLUMN motif_cloture TEXT DEFAULT '';

-- 3. Acte 4 — EDL : signal fiable "élément renseigné explicitement".
--    L'état par défaut d'un élément à la création est 'Bon' (voir
--    db/schema.py, CREATE TABLE edl_elements), qui est aussi une valeur
--    légitime saisie sciemment par un huissier — comparer etat != 'Bon' ne
--    suffit donc pas à détecter un élément jamais vu. Mis à 1 uniquement par
--    sauvegarder_edl_elements() (seul point d'écriture des éléments), 0 par
--    défaut y compris sur les EDL déjà créés avant cette mission (comportement
--    voulu : un EDL ancien jamais re-sauvegardé affichera la page de
--    confirmation intermédiaire au lieu d'un blocage silencieux).
ALTER TABLE edl_elements ADD COLUMN renseigne INTEGER DEFAULT 0;
