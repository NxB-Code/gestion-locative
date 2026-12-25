"""Documentation retirée de la version publique."""
import os
import re
import sqlite3

from db import core




SCHEMA = """
CREATE TABLE IF NOT EXISTS societes (
    id_societe        TEXT PRIMARY KEY,
    nom_societe       TEXT NOT NULL,
    forme_juridique   TEXT DEFAULT '',
    siren             TEXT DEFAULT '',
    siret             TEXT DEFAULT '',
    adresse_siege     TEXT DEFAULT '',
    rcs               TEXT DEFAULT '',
    capital_social    INTEGER DEFAULT 0,
    num_tva           TEXT DEFAULT '',
    email_gestion     TEXT DEFAULT '',
    representant_legal TEXT DEFAULT '',
    regime_fiscal     TEXT DEFAULT '',
    mode_suivi_defaut TEXT NOT NULL DEFAULT 'suivi_complet'
        CHECK (mode_suivi_defaut IN ('suivi_complet','suivi_locatif_limite','suivi_bancaire','suivi_patrimonial_veille'))
);

CREATE TABLE IF NOT EXISTS biens (
    id_bien             TEXT PRIMARY KEY,
    id_societe          TEXT REFERENCES societes(id_societe) ON UPDATE CASCADE,
    adresse_complete    TEXT DEFAULT '',
    type_lot            TEXT DEFAULT 'Appartement',
    regime_location     TEXT DEFAULT 'Vide',
    surface_m2          REAL DEFAULT 0,
    loyer_hc_base       INTEGER DEFAULT 0,
    charges_base        INTEGER DEFAULT 0,
    annee_construction  INTEGER DEFAULT 0,
    dpe_classe          TEXT DEFAULT '',
    nb_pieces           INTEGER DEFAULT 0,
    statut_bien         TEXT DEFAULT 'Loué',
    indice_revision     TEXT DEFAULT 'IRL',
    valeur_achat        INTEGER DEFAULT 0,
    taxe_fonciere       INTEGER DEFAULT 0,
    assurance_annuelle  INTEGER DEFAULT 0,
    frais_gestion_pct   REAL DEFAULT 0,
    interet_emprunt     INTEGER DEFAULT 0,
    zone_tendue         INTEGER DEFAULT 0,
    mode_suivi_override TEXT DEFAULT ''
        CHECK (mode_suivi_override IN ('','suivi_complet','suivi_locatif_limite','suivi_bancaire','suivi_patrimonial_veille'))
);

CREATE TABLE IF NOT EXISTS travaux (
    id_travaux      TEXT PRIMARY KEY,
    id_bien         TEXT REFERENCES biens(id_bien),
    date_debut      TEXT DEFAULT '',
    date_fin        TEXT DEFAULT '',
    description     TEXT DEFAULT '',
    prestataire     TEXT DEFAULT '',
    montant_ht      INTEGER DEFAULT 0,
    montant_ttc     INTEGER DEFAULT 0,
    type_travaux    TEXT DEFAULT 'Entretien',
    statut          TEXT DEFAULT 'Planifié',
    deductible      INTEGER DEFAULT 1,
    notes           TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS regularisations_charges (
    id_reg          TEXT PRIMARY KEY NOT NULL,
    annee           INTEGER DEFAULT 0,
    id_locataire    TEXT REFERENCES locataires(id_locataire),
    charges_appelees INTEGER DEFAULT 0,
    charges_reelles  INTEGER DEFAULT 0,
    ecart            INTEGER DEFAULT 0,
    statut          TEXT DEFAULT 'A régulariser',
    date_reg        TEXT DEFAULT '',
    notes           TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS regularisation_lignes (
    id_ligne                INTEGER PRIMARY KEY AUTOINCREMENT,
    id_reg                  TEXT NOT NULL REFERENCES regularisations_charges(id_reg) ON DELETE CASCADE,
    ordre                   INTEGER DEFAULT 0,
    poste                   TEXT NOT NULL DEFAULT '',
    poste_libre             INTEGER DEFAULT 0,
    poste_parent            TEXT DEFAULT '',
    recuperable             INTEGER DEFAULT 1,
    montant_total_syndic    INTEGER DEFAULT 0,
    quote_part_locataire    INTEGER DEFAULT 0,
    notes                   TEXT DEFAULT '',
    -- OR-C1 : nature fiscale de la ligne (art. 31 CGI). Meme definition que la migration versionnee
    -- 20261102_orc1_nature_fiscale (db/migration_nature_fiscale.py) qui ajoute la colonne aux bases existantes.
    nature_fiscale          TEXT NOT NULL DEFAULT 'deductible' CHECK (nature_fiscale IN ('deductible', 'non_deductible'))
);

CREATE INDEX IF NOT EXISTS idx_reg_lignes_id_reg ON regularisation_lignes(id_reg);

-- Mission P4 SM2 : historique des corrections manuelles faites par l'utilisateur
-- sur des propositions Gemma. Sert ensuite de few-shot injection dans le prompt
-- pour ameliorer les extractions suivantes (apprentissage progressif).
CREATE TABLE IF NOT EXISTS gemma_corrections_historique (
    id_correction          INTEGER PRIMARY KEY AUTOINCREMENT,
    date_correction        TEXT DEFAULT '',
    id_reg                 TEXT REFERENCES regularisations_charges(id_reg) ON DELETE CASCADE,
    nom_fichier_source     TEXT DEFAULT '',
    hash_fichier_source    TEXT DEFAULT '',
    poste_extrait          TEXT DEFAULT '',
    poste_corrige          TEXT DEFAULT '',
    poste_standard_extrait TEXT DEFAULT '',
    poste_standard_corrige TEXT DEFAULT '',
    montant_total_extrait  INTEGER DEFAULT 0,
    montant_total_corrige  INTEGER DEFAULT 0,
    quote_part_extraite    INTEGER DEFAULT 0,
    quote_part_corrigee    INTEGER DEFAULT 0,
    nature_correction      TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_gemma_corrections_date ON gemma_corrections_historique(date_correction);

CREATE TABLE IF NOT EXISTS parametres (
    cle   TEXT PRIMARY KEY,
    valeur TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS locataires (
    id_locataire          TEXT PRIMARY KEY,
    id_bien_affecte       TEXT REFERENCES biens(id_bien) ON UPDATE CASCADE,
    identite_complete     TEXT DEFAULT '',
    email_contact         TEXT DEFAULT '',
    telephone             TEXT DEFAULT '',
    date_entree_bail      TEXT DEFAULT '',
    date_expiration_bail  TEXT DEFAULT '',
    trimestre_irl_ref     TEXT DEFAULT '',
    loyer_hc_bail         INTEGER DEFAULT 0,
    charges_bail          INTEGER DEFAULT 0,
    depot_garantie        INTEGER DEFAULT 0,
    nb_mois_dg            REAL DEFAULT 2,
    loyer_hc_indexe       INTEGER DEFAULT 0,
    variation_pct         REAL DEFAULT 0,
    consentement_email    INTEGER DEFAULT 0,
    statut_locataire      TEXT DEFAULT 'Actif',
    notes                 TEXT DEFAULT '',
    periodicite_revision  TEXT DEFAULT 'Annuelle',
    solde_report          INTEGER DEFAULT 0,
    periodicite_quittance TEXT DEFAULT 'Mensuelle',
    garant_nom            TEXT DEFAULT '',
    garant_email          TEXT DEFAULT '',
    garant_telephone      TEXT DEFAULT '',
    garant_adresse        TEXT DEFAULT '',
    garant_type           TEXT DEFAULT 'Physique',
    garant_acte_type      TEXT DEFAULT '',
    garant_acte_date      TEXT DEFAULT '',
    garant_acte_id_document TEXT DEFAULT '',
    desactiver_alerte_email INTEGER DEFAULT 0,
    -- CA-1-3c : point de reprise (YYYY-MM, NULL = aucune reprise). Meme definition que la migration versionnee
    -- 20261030_ca13c_point_de_reprise (db/point_de_reprise.py) qui ajoute la colonne aux bases existantes.
    mois_reprise          TEXT DEFAULT NULL CHECK (mois_reprise IS NULL OR (typeof(mois_reprise) = 'text' AND length(mois_reprise) = 7 AND mois_reprise GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]' AND CAST(substr(mois_reprise, 6, 2) AS INTEGER) BETWEEN 1 AND 12)),
    -- CA-3b1-alpha : decision TVA du contrat (NULL = non decide). Meme definition que la migration versionnee
    -- 20261101_ca3b1a_tva_loyers (db/migration_tva_loyers.py) qui ajoute les colonnes aux bases existantes.
    regime_tva            TEXT DEFAULT NULL CHECK (regime_tva IS NULL OR regime_tva IN ('exonere','franchise','taxable_plein_droit','taxable_option')),
    taux_tva_pdm          INTEGER DEFAULT NULL CHECK (taux_tva_pdm IS NULL OR (typeof(taux_tva_pdm) = 'integer' AND taux_tva_pdm BETWEEN 0 AND 10000))
);

CREATE TABLE IF NOT EXISTS provenance_champs (
    id_provenance INTEGER PRIMARY KEY AUTOINCREMENT,
    entite_type TEXT NOT NULL,
    entite_id TEXT NOT NULL,
    nom_champ TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_reference TEXT DEFAULT '',
    source_details TEXT DEFAULT '',
    confiance REAL DEFAULT NULL,
    date_observation TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE(entite_type, entite_id, nom_champ)
);

CREATE INDEX IF NOT EXISTS idx_provenance_entite
ON provenance_champs(entite_type, entite_id);

CREATE TABLE IF NOT EXISTS flux_financiers (
    id_transaction      TEXT PRIMARY KEY,
    -- P1_14 WARN-007 : CHECK constraint sur mois_facturation
    -- Actif uniquement pour les nouvelles bases.
    -- Les bases existantes sont protégées par la validation Python dans valider_flux().
    mois_facturation    TEXT DEFAULT '' CHECK(
        mois_facturation = ''
        OR (length(mois_facturation) = 7
            AND mois_facturation GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'
            AND CAST(substr(mois_facturation,6,2) AS INTEGER) BETWEEN 1 AND 12)
    ),
    id_locataire        TEXT REFERENCES locataires(id_locataire),
    loyer_hc_appele     INTEGER DEFAULT 0,
    charges_appelees    INTEGER DEFAULT 0,
    total_appele        INTEGER DEFAULT 0,
    total_encaisse_reel INTEGER DEFAULT 0,
    date_encaissement   TEXT DEFAULT '',
    solde_comptable     INTEGER DEFAULT 0,
    -- P1_15 FAIL-V4-01 : CHECK constraint sur statut_paiement
    -- Actif uniquement pour les nouvelles bases.
    statut_paiement     TEXT DEFAULT 'En attente' CHECK(
            statut_paiement IN ('En attente', 'Soldé', 'Partiel', 'Impayé', 'Trop-perçu', 'Encaissé', 'Annulé')
    ),
    type_document       TEXT DEFAULT 'Quittance',
    numero_quittance    TEXT DEFAULT '',
    notes_paiement      TEXT DEFAULT '',
    rapproche           INTEGER DEFAULT 0,
    -- CA-3b1-alpha : TVA figee dans le flux (taux NULL = flux anterieur a la decision). Meme definition que la
    -- migration 20261101_ca3b1a_tva_loyers, qui pose aussi les deux declencheurs de coherence.
    taux_tva_pdm        INTEGER DEFAULT NULL CHECK (taux_tva_pdm IS NULL OR (typeof(taux_tva_pdm) = 'integer' AND taux_tva_pdm BETWEEN 0 AND 10000)),
    tva_appelee         INTEGER NOT NULL DEFAULT 0 CHECK (typeof(tva_appelee) = 'integer'),
    -- CPT-2 : remise de quelques centimes (709), le loyer appele reste intact. Meme definition que la migration
    -- 20261117_cpt2_remise_loyer (db/migration_remise_loyer.py), qui pose aussi les deux declencheurs de coherence.
    remise_base         INTEGER NOT NULL DEFAULT 0 CHECK (typeof(remise_base) = 'integer' AND remise_base >= 0),
    remise_taxe         INTEGER NOT NULL DEFAULT 0 CHECK (typeof(remise_taxe) = 'integer' AND remise_taxe >= 0),
    date_remise         TEXT DEFAULT NULL CHECK (date_remise IS NULL OR date(date_remise) IS date_remise)
);

CREATE TABLE IF NOT EXISTS restitutions_dg (
    id_restitution       TEXT PRIMARY KEY NOT NULL,
    id_locataire         TEXT REFERENCES locataires(id_locataire),
    date_restitution     TEXT DEFAULT '',
    depot_initial        INTEGER DEFAULT 0,
    retenue_loyers       INTEGER DEFAULT 0,
    retenue_degradations INTEGER DEFAULT 0,
    retenue_nettoyage    INTEGER DEFAULT 0,
    retenue_autres       INTEGER DEFAULT 0,
    montant_restitue     INTEGER DEFAULT 0,
    notes                TEXT DEFAULT '',
    statut               TEXT DEFAULT 'En attente'
);

CREATE TABLE IF NOT EXISTS releve_bancaire (
    id_ligne             TEXT PRIMARY KEY,
    date_operation       TEXT DEFAULT '',
    libelle              TEXT DEFAULT '',
    montant              INTEGER DEFAULT 0,
    sens                 TEXT DEFAULT 'credit',
    id_compte            TEXT DEFAULT '',
    id_exercice          TEXT DEFAULT '',
    id_transaction_matched TEXT DEFAULT '',
    statut               TEXT DEFAULT 'Non rapproché',
    notes                TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS indices_irl (
    cle         TEXT PRIMARY KEY,
    type_indice TEXT DEFAULT 'IRL',
    trimestre   TEXT DEFAULT '',
    annee       INTEGER DEFAULT 0,
    valeur      REAL DEFAULT 0,
    variation   REAL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS indices_ilc_ilat (
    id_indice   INTEGER PRIMARY KEY AUTOINCREMENT,
    type_indice TEXT NOT NULL DEFAULT 'ILC',
    trimestre   TEXT NOT NULL DEFAULT '',
    annee       INTEGER NOT NULL DEFAULT 0,
    valeur      REAL NOT NULL DEFAULT 0,
    variation   REAL DEFAULT 0,
    cle         TEXT UNIQUE DEFAULT ''
);

CREATE TABLE IF NOT EXISTS depenses (
    id_depense         TEXT PRIMARY KEY,
    date_depense       TEXT DEFAULT '',
    categorie          TEXT DEFAULT '',
    sous_categorie     TEXT DEFAULT '',
    libelle            TEXT DEFAULT '',
    montant            INTEGER DEFAULT 0,
    id_societe         TEXT DEFAULT '',
    id_bien            TEXT DEFAULT '',
    fournisseur        TEXT DEFAULT '',
    reference          TEXT DEFAULT '',
    notes              TEXT DEFAULT '',
    rapproche          INTEGER DEFAULT 0,
    id_ligne_bancaire  TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sinistres (
    id_sinistre      TEXT PRIMARY KEY,
    id_bien          TEXT REFERENCES biens(id_bien),
    date_sinistre    TEXT DEFAULT '',
    nature           TEXT DEFAULT '',
    description      TEXT DEFAULT '',
    assureur         TEXT DEFAULT '',
    num_declaration  TEXT DEFAULT '',
    montant_estime   INTEGER DEFAULT 0,
    montant_indemnise INTEGER DEFAULT 0,
    statut           TEXT DEFAULT 'Déclaré',
    date_declaration TEXT DEFAULT '',
    date_cloture     TEXT DEFAULT '',
    notes            TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS artisans (
    id_artisan           TEXT PRIMARY KEY,
    nom                  TEXT DEFAULT '',
    metier               TEXT DEFAULT '',
    telephone            TEXT DEFAULT '',
    email                TEXT DEFAULT '',
    adresse              TEXT DEFAULT '',
    note_perso           INTEGER DEFAULT 0,
    nb_interventions     INTEGER DEFAULT 0,
    derniere_intervention TEXT DEFAULT '',
    notes                TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS documents (
    id_document     TEXT PRIMARY KEY,
    type_entite     TEXT DEFAULT 'locataire',
    id_entite       TEXT DEFAULT '',
    type_document   TEXT DEFAULT '',
    nom_fichier     TEXT DEFAULT '',
    date_emission   TEXT DEFAULT '',
    date_expiration TEXT DEFAULT '',
    statut          TEXT DEFAULT 'Valide',
    notes           TEXT DEFAULT ''
);

-- [FK P3] id_locataire protegee par une vraie cle etrangere vers locataires.
-- L'enregistrement d'un bail orphelin est refuse par SQLite (PRAGMA foreign_keys ON).
-- Les bases existantes sont mises a niveau par la migration FK P3 plus bas, qui
-- detecte et journalise les orphelins avant toute recreation de table.
CREATE TABLE IF NOT EXISTS baux (
    id_bail         INTEGER PRIMARY KEY AUTOINCREMENT,
    id_locataire    TEXT NOT NULL REFERENCES locataires(id_locataire),
    version         INTEGER NOT NULL DEFAULT 1,
    type_bail       TEXT DEFAULT 'Nouveau',
    statut          TEXT DEFAULT 'Brouillon',
    date_generation TEXT DEFAULT '',
    date_signature  TEXT DEFAULT '',
    date_debut      TEXT DEFAULT '',
    date_fin        TEXT DEFAULT '',
    notes           TEXT DEFAULT '',
    chemin_fichier  TEXT DEFAULT '',
    genere_app      INTEGER DEFAULT 1,
    CHECK(date_fin = '' OR date_debut = '' OR date_fin > date_debut)
);

CREATE TABLE IF NOT EXISTS communications (
    id_communication    INTEGER PRIMARY KEY AUTOINCREMENT,
    id_locataire        TEXT REFERENCES locataires(id_locataire) ON DELETE CASCADE,
    date_communication  TEXT DEFAULT '',
    type_communication  TEXT DEFAULT 'Note',
    objet               TEXT DEFAULT '',
    contenu             TEXT DEFAULT '',
    destinataire        TEXT DEFAULT '',
    envoye_par          TEXT DEFAULT '',
    id_flux             TEXT DEFAULT '',
    statut              TEXT DEFAULT 'Envoyé',
    code_document       TEXT DEFAULT '',
    periode             TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS textes_juridiques (
    id_texte            TEXT PRIMARY KEY,
    reference           TEXT NOT NULL,
    titre               TEXT NOT NULL,
    contenu             TEXT DEFAULT '',
    module_concerne     TEXT DEFAULT '',
    date_entree_vigueur TEXT DEFAULT '',
    date_abrogation     TEXT DEFAULT '',
    statut              TEXT DEFAULT 'En vigueur',
    source_url          TEXT DEFAULT '',
    notes               TEXT DEFAULT '',
    date_creation       TEXT DEFAULT '',
    date_modification   TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS rss_alertes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    titre            TEXT NOT NULL,
    lien             TEXT DEFAULT '',
    date_publication TEXT DEFAULT '',
    date_detection   TEXT DEFAULT '',
    traite           INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS modeles_courrier (
    id_modele        TEXT PRIMARY KEY,
    nom              TEXT DEFAULT '',
    type_courrier    TEXT DEFAULT 'Email',
    categorie        TEXT DEFAULT 'Relance',
    objet_template   TEXT DEFAULT '',
    contenu_template TEXT DEFAULT '',
    base_legale      TEXT DEFAULT '',
    actif            INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS amortissements (
    id_amort       TEXT PRIMARY KEY,
    id_bien        TEXT REFERENCES biens(id_bien),
    type_amort     TEXT DEFAULT 'Bâti',
    libelle        TEXT DEFAULT '',
    valeur_origine INTEGER DEFAULT 0,
    duree_annees   INTEGER DEFAULT 30,
    date_debut     TEXT DEFAULT '',
    cumul_amorti   INTEGER DEFAULT 0,
    statut         TEXT DEFAULT 'En cours'
);

CREATE TABLE IF NOT EXISTS associes (
    id_associe     TEXT PRIMARY KEY,
    id_societe     TEXT REFERENCES societes(id_societe),
    nom_complet    TEXT DEFAULT '',
    qualite        TEXT DEFAULT 'Associé',
    nb_parts       INTEGER DEFAULT 0,
    pourcentage    REAL DEFAULT 0,
    date_entree    TEXT DEFAULT '',
    date_sortie    TEXT DEFAULT '',
    adresse        TEXT DEFAULT '',
    email          TEXT DEFAULT '',
    telephone      TEXT DEFAULT '',
    numero_fiscal  TEXT DEFAULT '',
    statut         TEXT DEFAULT 'Actif',
    notes          TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS journal_audit (
    id_action       INTEGER PRIMARY KEY AUTOINCREMENT,
    date_action     TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    type_action     TEXT NOT NULL DEFAULT '',
    entite_type     TEXT NOT NULL DEFAULT '',
    entite_id       TEXT DEFAULT '',
    description     TEXT DEFAULT '',
    detail_avant    TEXT DEFAULT '',
    detail_apres    TEXT DEFAULT '',
    ip_source       TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS modeles_email (
    id_modele     TEXT PRIMARY KEY,
    nom           TEXT NOT NULL DEFAULT '',
    sujet         TEXT NOT NULL DEFAULT '',
    corps         TEXT NOT NULL DEFAULT '',
    variables     TEXT DEFAULT '',
    categorie     TEXT DEFAULT 'general',
    actif         INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS documents_flux (
    id_document     INTEGER PRIMARY KEY AUTOINCREMENT,
    id_transaction  TEXT NOT NULL REFERENCES flux_financiers(id_transaction) ON UPDATE CASCADE,
    nom_fichier     TEXT NOT NULL DEFAULT '',
    chemin_fichier  TEXT NOT NULL DEFAULT '',
    date_ajout      TEXT DEFAULT '',
    notes           TEXT DEFAULT '',
    archive         INTEGER DEFAULT 0,
    date_archive    TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS checklist_conge (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    id_locataire    TEXT NOT NULL REFERENCES locataires(id_locataire) ON UPDATE CASCADE,
    etape           TEXT NOT NULL DEFAULT '',
    fait            INTEGER DEFAULT 0,
    date_fait       TEXT DEFAULT '',
    notes           TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS contentieux (
    id_contentieux    INTEGER PRIMARY KEY AUTOINCREMENT,
    id_locataire      TEXT NOT NULL REFERENCES locataires(id_locataire) ON UPDATE CASCADE,
    date_ouverture    TEXT NOT NULL DEFAULT (date('now')),
    date_cloture      TEXT DEFAULT '',
    statut            TEXT DEFAULT 'Ouvert',
    niveau_escalade   INTEGER DEFAULT 1,
    montant_initial   INTEGER DEFAULT 0,
    montant_actuel    INTEGER DEFAULT 0,
    notes             TEXT DEFAULT '',
    archive           INTEGER DEFAULT 0,
    date_archive      TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS actions_contentieux (
    id_action         INTEGER PRIMARY KEY AUTOINCREMENT,
    id_contentieux    INTEGER NOT NULL REFERENCES contentieux(id_contentieux),
    date_action       TEXT NOT NULL DEFAULT (date('now')),
    type_action       TEXT NOT NULL DEFAULT '',
    description       TEXT DEFAULT '',
    montant_recouvre  INTEGER DEFAULT 0,
    document_joint    TEXT DEFAULT '',
    notes             TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS photos_bien (
    id_photo        INTEGER PRIMARY KEY AUTOINCREMENT,
    id_bien         TEXT NOT NULL REFERENCES biens(id_bien) ON UPDATE CASCADE,
    nom_fichier     TEXT NOT NULL DEFAULT '',
    chemin_fichier  TEXT NOT NULL DEFAULT '',
    legende         TEXT DEFAULT '',
    categorie       TEXT DEFAULT 'Général',
    date_prise      TEXT DEFAULT '',
    date_ajout      TEXT DEFAULT (date('now')),
    archive         INTEGER DEFAULT 0,
    date_archive    TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS documents_locataire (
    id_document     INTEGER PRIMARY KEY AUTOINCREMENT,
    id_locataire    TEXT NOT NULL REFERENCES locataires(id_locataire) ON UPDATE CASCADE,
    categorie       TEXT NOT NULL DEFAULT '',
    nom_fichier     TEXT NOT NULL DEFAULT '',
    chemin_fichier  TEXT NOT NULL DEFAULT '',
    date_ajout      TEXT DEFAULT '',
    notes           TEXT DEFAULT '',
    archive         INTEGER DEFAULT 0,
    date_archive    TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS entretien_bien (
    id_entretien        INTEGER PRIMARY KEY AUTOINCREMENT,
    id_bien             TEXT NOT NULL REFERENCES biens(id_bien) ON UPDATE CASCADE,
    type_entretien      TEXT NOT NULL DEFAULT '',
    periodicite_mois    INTEGER DEFAULT 12,
    date_derniere       TEXT DEFAULT '',
    date_prochaine      TEXT DEFAULT '',
    prestataire         TEXT DEFAULT '',
    cout_estime         INTEGER DEFAULT 0,
    responsable         TEXT DEFAULT 'Propriétaire',
    notes               TEXT DEFAULT '',
    actif               INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS historique_revisions (
    id_revision         INTEGER PRIMARY KEY AUTOINCREMENT,
    id_locataire        TEXT NOT NULL REFERENCES locataires(id_locataire),
    date_revision       TEXT NOT NULL,
    ancien_loyer        INTEGER NOT NULL,
    nouveau_loyer       INTEGER NOT NULL,
    variation_pct       REAL DEFAULT 0,
    indice              TEXT DEFAULT 'IRL',
    trimestre_ref       TEXT DEFAULT '',
    irl_ref             TEXT DEFAULT '',
    trimestre_nouveau   TEXT DEFAULT '',
    irl_nouveau         TEXT DEFAULT '',
    plafonne            INTEGER DEFAULT 0,
    loyer_max_legal     INTEGER DEFAULT 0,
    notes               TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS etats_lieux (
    id_edl                  INTEGER PRIMARY KEY AUTOINCREMENT,
    id_locataire            TEXT NOT NULL REFERENCES locataires(id_locataire),
    id_bien                 TEXT NOT NULL REFERENCES biens(id_bien),
    type_edl                TEXT NOT NULL DEFAULT 'Entree',
    date_edl                TEXT NOT NULL DEFAULT '',
    realise_par             TEXT DEFAULT '',
    presence_locataire      INTEGER DEFAULT 1,
    releve_compteur_eau     TEXT DEFAULT '',
    releve_compteur_elec    TEXT DEFAULT '',
    releve_compteur_gaz     TEXT DEFAULT '',
    nb_jeux_cles            INTEGER DEFAULT 0,
    observations_generales  TEXT DEFAULT '',
    statut                  TEXT DEFAULT 'Brouillon',
    date_creation           TEXT DEFAULT '',
    archive                 INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS edl_pieces (
    id_piece    INTEGER PRIMARY KEY AUTOINCREMENT,
    id_edl      INTEGER NOT NULL REFERENCES etats_lieux(id_edl) ON DELETE CASCADE,
    nom_piece   TEXT NOT NULL DEFAULT '',
    ordre       INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS edl_elements (
    id_element      INTEGER PRIMARY KEY AUTOINCREMENT,
    id_piece        INTEGER NOT NULL REFERENCES edl_pieces(id_piece) ON DELETE CASCADE,
    nom_element     TEXT NOT NULL DEFAULT '',
    etat            TEXT DEFAULT 'Bon',
    commentaire     TEXT DEFAULT '',
    photo_chemin    TEXT DEFAULT ''
);

-- Lot 71 : Paiements détaillés par flux
CREATE TABLE IF NOT EXISTS flux_paiements_details (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    id_transaction      TEXT NOT NULL,
    date_paiement       TEXT NOT NULL,
    montant_paye        INTEGER NOT NULL CHECK(montant_paye > 0),
    mode_paiement       TEXT DEFAULT '',
    reference_paiement  TEXT DEFAULT '',
    notes               TEXT DEFAULT '',
    date_creation       TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY (id_transaction) REFERENCES flux_financiers(id_transaction)
);

CREATE INDEX IF NOT EXISTS idx_paiement_flux ON flux_paiements_details(id_transaction);

-- Lot 71 : Historique d'occupation par bien
CREATE TABLE IF NOT EXISTS historique_occupation (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    id_bien         TEXT NOT NULL,
    id_locataire    TEXT NOT NULL,
    date_debut      TEXT NOT NULL,
    date_fin        TEXT,
    type_bail       TEXT DEFAULT '',
    loyer_initial   INTEGER DEFAULT 0,
    motif_fin       TEXT DEFAULT '',
    notes           TEXT DEFAULT '',
    FOREIGN KEY (id_bien) REFERENCES biens(id_bien),
    FOREIGN KEY (id_locataire) REFERENCES locataires(id_locataire)
);

CREATE INDEX IF NOT EXISTS idx_histo_bien ON historique_occupation(id_bien);
CREATE INDEX IF NOT EXISTS idx_histo_loc  ON historique_occupation(id_locataire);

-- Mission P5_01 — Versements reçus du gestionnaire (gestion déléguée)
CREATE TABLE IF NOT EXISTS versements_gestionnaire (
    id_versement             TEXT PRIMARY KEY,
    id_bien                  TEXT NOT NULL REFERENCES biens(id_bien),
    id_locataire             TEXT REFERENCES locataires(id_locataire),
    date_versement           TEXT NOT NULL,
    periode_debut            TEXT DEFAULT '',
    periode_fin              TEXT DEFAULT '',
    loyer_brut_encaisse      INTEGER DEFAULT 0,
    honoraires_gestionnaire  INTEGER DEFAULT 0,
    autres_retenues          INTEGER DEFAULT 0,
    montant_net_recu         INTEGER DEFAULT 0,
    gestionnaire_nom         TEXT DEFAULT '',
    pdf_cr_chemin            TEXT DEFAULT '',
    pdf_cr_nom_affiche       TEXT DEFAULT '',
    notes                    TEXT DEFAULT '',
    date_import              TEXT DEFAULT '',
    motif_ecart              TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_versements_gest_id_bien ON versements_gestionnaire(id_bien);
CREATE INDEX IF NOT EXISTS idx_versements_gest_date   ON versements_gestionnaire(date_versement);

-- Mission P5_01 — Quittances émises par le gestionnaire et importées par le bailleur
CREATE TABLE IF NOT EXISTS quittances_importees (
    id_quittance_importee    TEXT PRIMARY KEY,
    id_bien                  TEXT NOT NULL REFERENCES biens(id_bien),
    id_locataire             TEXT REFERENCES locataires(id_locataire),
    mois_couvert             TEXT DEFAULT '' CHECK(
        mois_couvert = ''
        OR (length(mois_couvert) = 7
            AND mois_couvert GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'
            AND CAST(substr(mois_couvert,6,2) AS INTEGER) BETWEEN 1 AND 12)
    ),
    emetteur                 TEXT DEFAULT '',
    numero_externe           TEXT DEFAULT '',
    montant_total            INTEGER DEFAULT 0,
    fichier_pdf_chemin       TEXT DEFAULT '',
    fichier_pdf_nom_affiche  TEXT DEFAULT '',
    notes                    TEXT DEFAULT '',
    date_import              TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_qimportees_id_bien ON quittances_importees(id_bien);
CREATE INDEX IF NOT EXISTS idx_qimportees_mois   ON quittances_importees(mois_couvert);

-- ──────────────────────────────────────────────────────────────────────────
-- Mission P5 Schema Niveau 3 (DEC-022 / DEC-023 / DEC-025)
-- Tables de liaison N-N pour la gestion documentaire niveau 3 :
--   * document_biens      : un document peut référencer plusieurs biens
--   * document_locataires : un document peut référencer plusieurs locataires
--   * documents_obligatoires_par_usage : référentiel des pièces attendues
--     par usage de bien (habitation, commercial, parking, etc.). Seedé en
--     Phase B lors de la mise en place des alertes complétude/péremption.
-- ──────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS document_biens (
    id_document TEXT NOT NULL REFERENCES documents(id_document) ON DELETE CASCADE,
    id_bien     TEXT NOT NULL REFERENCES biens(id_bien) ON DELETE CASCADE,
    type_lien   TEXT DEFAULT 'direct',
    PRIMARY KEY (id_document, id_bien)
);

CREATE INDEX IF NOT EXISTS idx_document_biens_bien ON document_biens(id_bien);

CREATE TABLE IF NOT EXISTS document_locataires (
    id_document    TEXT NOT NULL REFERENCES documents(id_document) ON DELETE CASCADE,
    id_locataire   TEXT NOT NULL REFERENCES locataires(id_locataire) ON DELETE CASCADE,
    PRIMARY KEY (id_document, id_locataire)
);

CREATE INDEX IF NOT EXISTS idx_document_locataires_loc ON document_locataires(id_locataire);

CREATE TABLE IF NOT EXISTS documents_obligatoires_par_usage (
    id_obligation          INTEGER PRIMARY KEY AUTOINCREMENT,
    usage_bien             TEXT NOT NULL,
    type_document          TEXT NOT NULL,
    duree_validite_mois    INTEGER DEFAULT NULL,
    obligatoire            INTEGER DEFAULT 1,
    commentaire            TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_docs_obligatoires_usage ON documents_obligatoires_par_usage(usage_bien);

-- ──────────────────────────────────────────────────────────────────────────
-- Correction P5 Cache IA Hash MD5 (2026-04-25)
-- Cache des resultats d'extraction IA par hash MD5 pour eviter de relancer
-- l'IA quand le bailleur reimporte le meme PDF (volume negligeable, gain UX
-- ~4 s par re-import). Cle composite (hash, type, modele) : invalidation
-- automatique si le bailleur change le type ou si on bascule de modele.
-- Pas de purge automatique (volume tres faible).
-- ──────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS cache_extraction_ia (
    hash_md5_pdf              TEXT NOT NULL,
    type_document_selectionne TEXT NOT NULL,
    modele_utilise            TEXT NOT NULL,
    pipeline_utilise          TEXT NOT NULL,        -- 'multimodal_direct' | 'ocr_cascade'
    donnees_extraction_json   TEXT NOT NULL,        -- JSON serialise du resultat
    warnings_json             TEXT,                 -- JSON des warnings garde-fous
    duree_ms                  INTEGER,
    date_cache                TEXT NOT NULL,        -- ISO YYYY-MM-DD HH:MM:SS
    PRIMARY KEY (hash_md5_pdf, type_document_selectionne, modele_utilise)
);

CREATE INDEX IF NOT EXISTS idx_cache_extraction_date ON cache_extraction_ia(date_cache);

-- ──────────────────────────────────────────────────────────────────────────
-- Lot P3-1a — Journal d'auto-acceptation import IA (Agent J, 2026-07-07)
-- Decision produit D3 (« Automatique / Preparer et me demander ») adossee au
-- principe D2 (aucune donnee en base sans controle prouve). Chaque import
-- auto-accepte (voir services/import_auto.py::decider_auto_acceptation)
-- laisse ici une trace complete : donnees extraites, alertes mineures
-- journalisees (n'ont pas empeche l'auto-acceptation mais restent
-- consultables), et le document effectivement cree. `revu` (0 par defaut)
-- permet un futur ecran de revue (P3-1b, hors perimetre de ce lot).
-- ──────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS journal_imports_auto (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    horodatage             TEXT NOT NULL,
    type_document          TEXT NOT NULL DEFAULT '',
    nom_fichier            TEXT NOT NULL DEFAULT '',
    donnees_json           TEXT NOT NULL DEFAULT '{}',
    alertes_mineures_json  TEXT NOT NULL DEFAULT '[]',
    id_document_cree       TEXT DEFAULT '',
    revu                   INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_journal_imports_auto_horodatage
    ON journal_imports_auto(horodatage);
CREATE INDEX IF NOT EXISTS idx_journal_imports_auto_id_document
    ON journal_imports_auto(id_document_cree);

-- ── P5.07a : Référentiel gestionnaires ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS gestionnaires (
    id_gestionnaire       TEXT PRIMARY KEY,
    nom                   TEXT NOT NULL DEFAULT '',
    forme_juridique       TEXT DEFAULT '',
    siret                 TEXT DEFAULT '',
    contact_principal     TEXT DEFAULT '',
    contact_fonction      TEXT DEFAULT '',
    telephone             TEXT DEFAULT '',
    email                 TEXT DEFAULT '',
    adresse               TEXT DEFAULT '',
    portail_url           TEXT DEFAULT '',
    portail_identifiant   TEXT DEFAULT '',
    iban                  TEXT DEFAULT '',
    bic                   TEXT DEFAULT '',
    taux_honoraires_pct   REAL DEFAULT 0,
    forfait_honoraires_centimes INTEGER DEFAULT 0,
    date_debut_relation   TEXT DEFAULT '',
    date_fin_relation     TEXT DEFAULT '',
    notes                 TEXT DEFAULT '',
    statut                TEXT DEFAULT 'Actif',
    date_creation         TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS bien_gestionnaires (
    id_bien            TEXT NOT NULL REFERENCES biens(id_bien) ON UPDATE CASCADE,
    id_gestionnaire    TEXT NOT NULL REFERENCES gestionnaires(id_gestionnaire) ON UPDATE CASCADE,
    date_debut_mandat  TEXT DEFAULT '',
    date_fin_mandat    TEXT DEFAULT '',
    type_mandat        TEXT DEFAULT 'gestion_locative',
    notes              TEXT DEFAULT '',
    PRIMARY KEY (id_bien, id_gestionnaire, date_debut_mandat)
);

CREATE INDEX IF NOT EXISTS idx_bien_gest_bien ON bien_gestionnaires(id_bien);
CREATE INDEX IF NOT EXISTS idx_bien_gest_gest ON bien_gestionnaires(id_gestionnaire);
CREATE INDEX IF NOT EXISTS idx_bien_gest_actifs ON bien_gestionnaires(id_bien)
    WHERE date_fin_mandat = '';

-- ── P5.07b : Référentiel syndics ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS syndics (
    id_syndic                        TEXT PRIMARY KEY,
    nom                              TEXT NOT NULL DEFAULT '',
    forme_juridique                  TEXT DEFAULT '',
    siret                            TEXT DEFAULT '',
    numero_carte_pro_g               TEXT DEFAULT '',
    numero_registre_copros           TEXT DEFAULT '',
    contact_principal                TEXT DEFAULT '',
    contact_fonction                 TEXT DEFAULT '',
    telephone                        TEXT DEFAULT '',
    email                            TEXT DEFAULT '',
    adresse                          TEXT DEFAULT '',
    portail_url                      TEXT DEFAULT '',
    portail_identifiant              TEXT DEFAULT '',
    iban                             TEXT DEFAULT '',
    bic                              TEXT DEFAULT '',
    honoraires_syndic_annuel_centimes INTEGER DEFAULT 0,
    date_debut_relation              TEXT DEFAULT '',
    date_fin_relation                TEXT DEFAULT '',
    notes                            TEXT DEFAULT '',
    statut                           TEXT DEFAULT 'Actif',
    date_creation                    TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS bien_syndics (
    id_bien    TEXT NOT NULL REFERENCES biens(id_bien) ON UPDATE CASCADE,
    id_syndic  TEXT NOT NULL REFERENCES syndics(id_syndic) ON UPDATE CASCADE,
    date_debut TEXT DEFAULT '',
    date_fin   TEXT DEFAULT '',
    notes      TEXT DEFAULT '',
    PRIMARY KEY (id_bien, id_syndic, date_debut)
);

CREATE INDEX IF NOT EXISTS idx_bien_syn_bien ON bien_syndics(id_bien);
CREATE INDEX IF NOT EXISTS idx_bien_syn_syn  ON bien_syndics(id_syndic);
CREATE INDEX IF NOT EXISTS idx_bien_syn_actifs ON bien_syndics(id_bien)
    WHERE date_fin = '';

-- P5.07b : colonnes FK sur quittances_importees (migration additive — voir aussi _migrate)
-- Note : ces colonnes sont ajoutees via ALTER TABLE dans _migrate() pour les bases existantes.
-- Pour les bases neuves (init_db), elles sont deja presentes si la migration SQL a ete jouee.

-- ── P5.07k : Referentiel categories comptables ────────────────────────────────
-- Table de reference des 11 categories comptables validees par le bailleur
-- pour la vue comptable de controle. 11 lignes seedees via _seed_categories_comptables()
-- a l'init de la base.
CREATE TABLE IF NOT EXISTS categories_comptables (
    code                TEXT PRIMARY KEY,
    libelle             TEXT NOT NULL,
    sens                TEXT NOT NULL CHECK(sens IN ('entrant', 'sortant', 'mixte')),
    recuperable_default INTEGER DEFAULT 0,
    ordre_affichage     INTEGER DEFAULT 0,
    actif               INTEGER DEFAULT 1,
    notes               TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_categories_actif ON categories_comptables(actif);

-- P6.02a : Socle comptes bancaires et exercices comptables par entite.
CREATE TABLE IF NOT EXISTS comptes_bancaires (
    id_compte          TEXT PRIMARY KEY,
    id_societe         TEXT NOT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE,
    libelle            TEXT NOT NULL DEFAULT '',
    banque             TEXT DEFAULT '',
    iban_masque        TEXT DEFAULT '',
    reference_interne  TEXT DEFAULT '',
    compte_comptable   TEXT NOT NULL DEFAULT '512',
    journal            TEXT DEFAULT 'BQ',
    actif              INTEGER DEFAULT 1 CHECK(actif IN (0, 1)),
    archive            INTEGER DEFAULT 0 CHECK(archive IN (0, 1)),
    date_creation      TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_comptes_bancaires_societe
    ON comptes_bancaires(id_societe);
CREATE INDEX IF NOT EXISTS idx_comptes_bancaires_actif
    ON comptes_bancaires(id_societe, actif, archive);

CREATE TABLE IF NOT EXISTS exercices_comptables (
    id_exercice     TEXT PRIMARY KEY,
    id_societe      TEXT NOT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE,
    date_debut      TEXT NOT NULL,
    date_fin        TEXT NOT NULL,
    libelle         TEXT DEFAULT '',
    statut          TEXT NOT NULL DEFAULT 'ouvert'
                    CHECK(statut IN ('ouvert', 'clos', 'a_verifier')),
    regime_fiscal   TEXT DEFAULT '',
    archive         INTEGER DEFAULT 0 CHECK(archive IN (0, 1)),
    date_creation   TEXT DEFAULT '',
    CHECK(date_debut <= date_fin)
);

CREATE INDEX IF NOT EXISTS idx_exercices_comptables_societe
    ON exercices_comptables(id_societe);
CREATE INDEX IF NOT EXISTS idx_exercices_comptables_periode
    ON exercices_comptables(id_societe, date_debut, date_fin, statut, archive);

CREATE TRIGGER IF NOT EXISTS trg_exercices_comptables_date_iso_insert
BEFORE INSERT ON exercices_comptables
WHEN NOT (
    length(NEW.date_debut) = 10
    AND NEW.date_debut GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'
    AND COALESCE(date(NEW.date_debut) = NEW.date_debut, 0)
    AND length(NEW.date_fin) = 10
    AND NEW.date_fin GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'
    AND COALESCE(date(NEW.date_fin) = NEW.date_fin, 0)
)
BEGIN
    SELECT RAISE(ABORT, 'date exercice comptable non ISO YYYY-MM-DD');
END;

CREATE TRIGGER IF NOT EXISTS trg_exercices_comptables_date_iso_update
BEFORE UPDATE OF date_debut, date_fin ON exercices_comptables
WHEN NOT (
    length(NEW.date_debut) = 10
    AND NEW.date_debut GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'
    AND COALESCE(date(NEW.date_debut) = NEW.date_debut, 0)
    AND length(NEW.date_fin) = 10
    AND NEW.date_fin GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'
    AND COALESCE(date(NEW.date_fin) = NEW.date_fin, 0)
)
BEGIN
    SELECT RAISE(ABORT, 'date exercice comptable non ISO YYYY-MM-DD');
END;

CREATE TRIGGER IF NOT EXISTS trg_exercices_comptables_no_overlap_insert
BEFORE INSERT ON exercices_comptables
WHEN NEW.archive = 0 AND NEW.statut IN ('ouvert', 'clos')
BEGIN
    SELECT RAISE(ABORT, 'exercice comptable chevauchant')
    WHERE EXISTS (
        SELECT 1
        FROM exercices_comptables e
        WHERE e.id_societe = NEW.id_societe
          AND e.archive = 0
          AND e.statut IN ('ouvert', 'clos')
          AND NEW.date_debut <= e.date_fin
          AND NEW.date_fin >= e.date_debut
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_exercices_comptables_no_overlap_update
BEFORE UPDATE OF id_societe, date_debut, date_fin, statut, archive ON exercices_comptables
WHEN NEW.archive = 0 AND NEW.statut IN ('ouvert', 'clos')
BEGIN
    SELECT RAISE(ABORT, 'exercice comptable chevauchant')
    WHERE EXISTS (
        SELECT 1
        FROM exercices_comptables e
        WHERE e.id_societe = NEW.id_societe
          AND e.id_exercice != NEW.id_exercice
          AND e.archive = 0
          AND e.statut IN ('ouvert', 'clos')
          AND NEW.date_debut <= e.date_fin
          AND NEW.date_fin >= e.date_debut
    );
END;

-- P6.05 : regles validees de pre-comptabilite bancaire.
CREATE TABLE IF NOT EXISTS regles_pre_comptabilite (
    id_regle          TEXT PRIMARY KEY,
    id_societe        TEXT NOT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE,
    mot_cle           TEXT NOT NULL DEFAULT '',
    mot_cle_normalise TEXT NOT NULL DEFAULT '',
    sens              TEXT NOT NULL CHECK(sens IN ('credit', 'debit')),
    id_compte         TEXT NOT NULL REFERENCES comptes_bancaires(id_compte) ON UPDATE CASCADE,
    actif             INTEGER DEFAULT 1 CHECK(actif IN (0, 1)),
    cree_par          TEXT DEFAULT 'utilisateur',
    source_id_ligne   TEXT DEFAULT '',
    date_creation     TEXT DEFAULT '',
    dernier_usage_le  TEXT DEFAULT '',
    nb_usages         INTEGER DEFAULT 0,
    notes             TEXT DEFAULT ''
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_regles_pre_compta_uniques_actives
    ON regles_pre_comptabilite(id_societe, mot_cle_normalise, sens, id_compte)
    WHERE actif = 1;

CREATE INDEX IF NOT EXISTS idx_regles_pre_compta_soc_sens
    ON regles_pre_comptabilite(id_societe, sens, actif);

-- Mission R06.1 : compte-rendu persistant d'un import de relevé bancaire.
-- Remplace la troncature "rejets[:3]" du flash (constat audit #4) : la
-- totalité des rejets/erreurs et le détail du rapprochement automatique sont
-- conservés en base, consultables après rechargement de la page ou fermeture
-- du navigateur, via l'écran récapitulatif GET /rapprochement/import/<id_import>.
CREATE TABLE IF NOT EXISTS import_rapports (
    id_import      TEXT PRIMARY KEY,
    date_import    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    id_societe     TEXT NOT NULL DEFAULT '',
    nb_importees   INTEGER DEFAULT 0,
    nb_doublons    INTEGER DEFAULT 0,
    nb_rejets      INTEGER DEFAULT 0,
    nb_erreurs     INTEGER DEFAULT 0,
    resume_json    TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_import_rapports_societe ON import_rapports(id_societe);
CREATE INDEX IF NOT EXISTS idx_import_rapports_date    ON import_rapports(date_import);

-- Dette #12a : trace des migrations one-shot versionnées (registre
-- MIGRATIONS_VERSIONNEES + _appliquer_migrations_versionnees ci-dessous).
CREATE TABLE IF NOT EXISTS schema_migrations (
    id          TEXT PRIMARY KEY,
    applique_le TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ── Mission Référentiel contrats fournisseurs (lot PROMIS, jalon J2,
-- 2026-07-23, design gravé §2) : fournisseurs (assurance, énergie, eau,
-- entretien, télécom...) et leurs contrats, rattachés à un bien OU une
-- société (garde à l'écriture, cf. db/fournisseurs.py::add_contrat/
-- update_contrat). Familles fermées extensibles : constante Python UNIQUE
-- FAMILLES_FOURNISSEUR (db/fournisseurs.py), jamais de texte libre en base.
-- Documents (pièces contrat) : HORS PÉRIMÈTRE de ce lot (backlog) — la
-- table générique `documents` (l.298) accepte déjà type_entite/id_entite ;
-- convention réservée pour un futur lot : type_entite='contrat_fournisseur'.
CREATE TABLE IF NOT EXISTS fournisseurs (
    id_fournisseur    TEXT PRIMARY KEY,
    nom               TEXT NOT NULL DEFAULT '',
    famille           TEXT DEFAULT 'Autre',
    contact_principal TEXT DEFAULT '',
    telephone         TEXT DEFAULT '',
    email             TEXT DEFAULT '',
    portail_url       TEXT DEFAULT '',
    notes             TEXT DEFAULT '',
    archive           INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS contrats_fournisseurs (
    id_contrat           TEXT PRIMARY KEY,
    id_fournisseur       TEXT NOT NULL REFERENCES fournisseurs(id_fournisseur) ON UPDATE CASCADE,
    id_societe           TEXT DEFAULT '',
    id_bien              TEXT DEFAULT '',
    objet                TEXT DEFAULT '',
    reference            TEXT DEFAULT '',
    date_debut           TEXT DEFAULT '',
    date_echeance        TEXT DEFAULT '',
    preavis_jours        INTEGER DEFAULT 0,
    reconduction_tacite  INTEGER DEFAULT 0,
    montant_annuel_cents INTEGER DEFAULT 0,
    statut               TEXT DEFAULT 'Actif',
    notes                TEXT DEFAULT '',
    archive              INTEGER DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_contrats_frn_fournisseur ON contrats_fournisseurs(id_fournisseur);
CREATE INDEX IF NOT EXISTS idx_contrats_frn_bien         ON contrats_fournisseurs(id_bien);
CREATE INDEX IF NOT EXISTS idx_contrats_frn_societe      ON contrats_fournisseurs(id_societe);
"""


def _migrations_tracees(conn):
    """Documentation retirée de la version publique."""
    existe = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
    ).fetchone()
    if not existe:
        return set()
    return {r[0] for r in conn.execute("SELECT id FROM schema_migrations").fetchall()}


def _empreinte_schema(conn):
    """Documentation retirée de la version publique."""
    return conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master "
        "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
    ).fetchall()


def _essai_a_blanc(conn_source):
    """Documentation retirée de la version publique."""
    mem = sqlite3.connect(':memory:')
    try:
        conn_source.backup(mem)
        mem.execute("PRAGMA foreign_keys = ON")
        avant = _empreinte_schema(mem)
        changements_avant = mem.total_changes
        try:
            mem.executescript(SCHEMA)
            _migrate(mem)
            mem.commit()
            apres = _empreinte_schema(mem)
        except Exception:
            import logging as _log_b6  # noqa: PLC0415 (pas de `logging` module-level : voir _migrate)
            _log_b6.getLogger(__name__).warning(
                "Essai à blanc du schéma en échec : sauvegarde forcée par précaution.",
                exc_info=True,
            )
            return True, False
        return apres != avant, (mem.total_changes - changements_avant) > 0
    finally:
        mem.close()


def etat_base_avant_init(chemin=None):
    """Documentation retirée de la version publique."""
    chemin = chemin or core.DB_PATH
    neuve = {'existante': False, 'en_attente': [], 'schema_a_modifier': False,
             'donnees_a_modifier': False}
    if not os.path.exists(chemin) or os.path.getsize(chemin) == 0:
        return neuve
    conn = sqlite3.connect(chemin)
    try:
        conn.execute("PRAGMA query_only = ON")
        nb_tables = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()[0]
        if nb_tables == 0:
            return neuve
        tracees = _migrations_tracees(conn)
        en_attente = [mig_id for mig_id, _fn, _tol in MIGRATIONS_VERSIONNEES if mig_id not in tracees]
        schema, donnees = (False, False) if en_attente else _essai_a_blanc(conn)
    finally:
        conn.close()
    return {'existante': True, 'en_attente': en_attente, 'schema_a_modifier': schema,
            'donnees_a_modifier': donnees}


def _sauvegarde_forcee_si_necessaire():
    """Documentation retirée de la version publique."""
    from db import backup
    backup.lever_refus_si_init_deja_echoue()
    try:
        etat = etat_base_avant_init()
    except Exception as exc:  # noqa: BLE001
        backup.journaliser_panne(exc)
        raise backup.SauvegardeAvantMigrationImpossible(
            "état de la base illisible ; le détail est dans le journal", os.path.dirname(core.DB_PATH),
            verrou=backup.est_erreur_de_verrou(exc),
            geste=("le fichier de vos données ne se lit pas. Ne supprimez rien ; fermez toute autre fenêtre du logiciel, "
                   "puis relancez une seule fois. Si ce message revient, demandez de l'aide en le montrant."
                   if isinstance(exc, sqlite3.DatabaseError) and not backup.est_erreur_de_verrou(exc) else None),
        ) from exc

    from db import garde_version
    garde_version.exiger_base_connue()
    if not etat['existante'] or not (
            etat['en_attente'] or etat['schema_a_modifier'] or etat['donnees_a_modifier']):
        return None
    signature = (tuple(etat['en_attente']), etat['schema_a_modifier'], etat['donnees_a_modifier'])
    deja = backup.sauvegarde_forcee_deja_prise(signature)
    if deja is not None:
        return dict(deja, deja_prise=True)
    resultat = backup.sauvegarder_avant_migration(
        etat['en_attente'], etat['schema_a_modifier'], donnees_a_modifier=etat['donnees_a_modifier'])
    backup.memoriser_sauvegarde_forcee(signature, resultat)
    return dict(resultat, deja_prise=False)


def _tracer_sauvegarde_avant_migration(sauvegarde):
    """Documentation retirée de la version publique."""
    from db.operations import enregistrer_action
    quoi = ', '.join(sauvegarde['ids'])
    if not quoi:
        quoi = 'schéma à modifier' if sauvegarde.get('schema_a_modifier') else 'données à modifier'
    texte = f"Sauvegarde vérifiée avant migration : {sauvegarde['chemin']} (en attente : {quoi})."
    if sauvegarde.get('avertissement'):
        texte += ' ' + sauvegarde['avertissement']
    enregistrer_action('backup', 'systeme', '', texte, est_automatique=1)


def init_db():
    """Documentation retirée de la version publique."""
    core._assert_db_path_non_prod_pendant_pytest("init_db")

    from db import garde_version
    garde_version.exiger_demarrage_autorise()
    from db import backup
    sauvegarde = _sauvegarde_forcee_si_necessaire()
    if sauvegarde is None:
        _initialiser_la_base(None)
        return
    try:
        _initialiser_la_base(sauvegarde)
    except Exception as exc:


        raise backup.refuser_apres_echec_init(exc, sauvegarde) from exc


def _initialiser_la_base(sauvegarde_avant_migration):
    """Documentation retirée de la version publique."""
    os.makedirs(os.path.dirname(core.DB_PATH), exist_ok=True)
    with core.get_db_context(commit=True) as conn:
        conn.executescript(SCHEMA)

        _migrate(conn)



        _appliquer_migrations_versionnees(conn)

        from db.registre_cpt import reposer_si_registre
        reposer_si_registre(conn)
        _seed_indices(conn)

        _seed_parametres_gemma(conn)

        _seed_documents_obligatoires(conn)

        _seed_categories_comptables(conn)
    if sauvegarde_avant_migration and not sauvegarde_avant_migration.get('deja_prise'):
        _tracer_sauvegarde_avant_migration(sauvegarde_avant_migration)


    from db.juridique import seed_textes_juridiques, initialiser_textes_juridiques_defaut
    from db.documents import initialiser_modeles_courrier_defaut, initialiser_modeles_email_defaut
    seed_textes_juridiques()
    initialiser_textes_juridiques_defaut()
    initialiser_modeles_courrier_defaut()
    initialiser_modeles_email_defaut()

    try:
        import legifrance_api as _lf_api  # noqa: PLC0415
        _lf_api.initialiser_articles_suivis()
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (db/schema.py:init_db) — dette 12d", exc_info=True)
        pass

    try:
        problemes = verifier_integrite_referentielle()
        for p in problemes:
            import logging as _log_int
            _log_int.warning(f"[Intégrité référentielle] {p}")
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error(
            "verifier_integrite_referentielle() a échoué techniquement (distinct d'un contrôle réussi).",
            exc_info=True,
        )


def _migrer_adresses_structurees(conn):
    """Documentation retirée de la version publique."""
    rows = conn.execute("""
        SELECT id_bien, adresse_complete
        FROM biens
        WHERE adresse_complete != ''
          AND (adresse_numero_rue IS NULL OR adresse_numero_rue = '')
    """).fetchall()
    for row in rows:

        adr = row['adresse_complete'] if hasattr(row, 'keys') else row[1]
        id_bien = row['id_bien'] if hasattr(row, 'keys') else row[0]

        m = re.match(r'^(.+?),\s*(\d{5})\s+(.+)$', adr)
        if m:
            numero_rue = m.group(1).strip()
            code_postal = m.group(2).strip()
            ville = m.group(3).strip()
        else:

            numero_rue = adr
            code_postal = ''
            ville = ''




        try:
            conn.execute("""
                UPDATE biens
                SET adresse_numero_rue=?, adresse_code_postal=?, adresse_ville=?
                WHERE id_bien=?
                  AND (adresse_numero_rue IS NULL OR adresse_numero_rue = '')
            """, (numero_rue, code_postal, ville, id_bien))
        except Exception:


            try:
                conn.execute("""
                    UPDATE biens
                    SET adresse_numero_rue=?, adresse_code_postal=?, adresse_ville=?,
                        surface_m2 = CASE WHEN surface_m2 = 0 THEN NULL ELSE surface_m2 END,
                        loyer_hc_base = CASE WHEN loyer_hc_base = 0 THEN NULL ELSE loyer_hc_base END
                    WHERE id_bien=?
                      AND (adresse_numero_rue IS NULL OR adresse_numero_rue = '')
                """, (numero_rue, code_postal, ville, id_bien))
            except Exception:
                import logging as _log_12d  # noqa: PLC0415
                _log_12d.error("Exception avalee silencieusement (db/schema.py:_migrer_adresses_structurees) — dette 12d", exc_info=True)
                pass


def _migrate(conn):
    """Documentation retirée de la version publique."""











    try:
        _ancien_nom = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='rapprochement_regularisation_flux'"
        ).fetchone()
        if _ancien_nom:
            import logging as _log_p5_07q
            _log_p5_07q.info(
                "Migration P5.07q : renommage table "
                "rapprochement_regularisation_flux -> rapprochements"
            )
            conn.execute(
                "ALTER TABLE rapprochement_regularisation_flux "
                "RENAME TO rapprochements"
            )

        _table_existe_nouvelle = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name='rapprochements'"
        ).fetchone()
        if _table_existe_nouvelle:
            _cols = [r[1] for r in conn.execute(
                "PRAGMA table_info(rapprochements)"
            ).fetchall()]
            if 'id_reg' in _cols and 'id_origine' not in _cols:
                import logging as _log_p5_07q_col
                _log_p5_07q_col.info(
                    "Migration P5.07q : renommage colonne "
                    "rapprochements.id_reg -> rapprochements.id_origine"
                )
                conn.execute(
                    "ALTER TABLE rapprochements "
                    "RENAME COLUMN id_reg TO id_origine"
                )

            _idx_ancien = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' "
                "AND name='idx_rappr_reg'"
            ).fetchone()
            if _idx_ancien:
                conn.execute("DROP INDEX IF EXISTS idx_rappr_reg")
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_rappr_origine "
                    "ON rapprochements(id_origine)"
                )
    except Exception as _exc_p5_07q:
        import logging as _log_p5_07q_err
        _log_p5_07q_err.warning(
            "Migration P5.07q (renommage) echec : %s", _exc_p5_07q
        )

    migrations = [
        ("locataires", "solde_report",              "INTEGER DEFAULT 0"),




        ("locataires", "solde_ouverture",            "INTEGER DEFAULT 0"),
        ("locataires", "periodicite_quittance",     "TEXT DEFAULT 'Mensuelle'"),
        ("locataires", "garant_nom",                "TEXT DEFAULT ''"),
        ("locataires", "garant_email",              "TEXT DEFAULT ''"),
        ("locataires", "garant_telephone",          "TEXT DEFAULT ''"),
        ("locataires", "garant_adresse",            "TEXT DEFAULT ''"),
        ("locataires", "garant_type",               "TEXT DEFAULT 'Physique'"),

        ("locataires", "garant_acte_type",          "TEXT DEFAULT ''"),
        ("locataires", "garant_acte_date",          "TEXT DEFAULT ''"),
        ("locataires", "garant_acte_id_document",   "TEXT DEFAULT ''"),
        ("locataires", "desactiver_alerte_email",   "INTEGER DEFAULT 0"),
        ("flux_financiers", "rapproche",            "INTEGER DEFAULT 0"),
        ("biens",            "valeur_achat",        "INTEGER DEFAULT 0"),
        ("biens",            "taxe_fonciere",       "INTEGER DEFAULT 0"),
        ("biens",            "assurance_annuelle",  "INTEGER DEFAULT 0"),
        ("biens",            "frais_gestion_pct",   "REAL DEFAULT 0"),
        ("biens",            "interet_emprunt",     "INTEGER DEFAULT 0"),
        ("restitutions_dg",  "montant_dg",          "INTEGER DEFAULT 0"),
        ("restitutions_dg",  "deductions",          "INTEGER DEFAULT 0"),
        ("restitutions_dg",  "motif_deductions",    "TEXT DEFAULT ''"),
        ("releve_bancaire",  "reference_banque",    "TEXT DEFAULT ''"),
        ("releve_bancaire",  "id_transaction",      "TEXT DEFAULT ''"),
        ("locataires",       "date_derniere_revision", "TEXT DEFAULT ''"),
        ("biens",            "zone_tendue",            "INTEGER DEFAULT 0"),


        ("locataires", "type_charges",          "TEXT DEFAULT 'Provision'"),
        ("locataires", "quote_part_charges",    "REAL DEFAULT 1.0"),
        ("locataires", "date_conge_bailleur",   "TEXT DEFAULT ''"),
        ("locataires", "date_conge_locataire",  "TEXT DEFAULT ''"),
        ("locataires", "motif_conge",           "TEXT DEFAULT ''"),

        ("restitutions_dg", "date_remise_cles",       "TEXT DEFAULT ''"),
        ("restitutions_dg", "presence_degradations",  "INTEGER DEFAULT 0"),

        ("restitutions_dg", "penalite_retard",        "INTEGER DEFAULT 0"),
        ("restitutions_dg", "nb_mois_retard",         "INTEGER DEFAULT 0"),

        ("restitutions_dg", "regularisation_dite_a_part", "INTEGER"),

        ("restitutions_dg", "provision_dite", "INTEGER"),

        ("depot_virements", "part_provision", "INTEGER NOT NULL DEFAULT 0"),

        ("regularisations_charges", "date_envoi_decompte", "TEXT DEFAULT ''"),

        ("regularisations_charges", "total_decompte_syndic",  "INTEGER DEFAULT 0"),
        ("regularisations_charges", "chemin_decompte_syndic", "TEXT DEFAULT ''"),

        ("documents", "chemin_fichier",  "TEXT DEFAULT ''"),
        ("documents", "nom_affiche",     "TEXT DEFAULT ''"),

        ("releve_bancaire", "id_societe", "TEXT DEFAULT ''"),
        ("releve_bancaire", "id_compte", "TEXT DEFAULT ''"),
        ("releve_bancaire", "id_exercice", "TEXT DEFAULT ''"),

        ("textes_juridiques", "legifrance_id",             "TEXT DEFAULT ''"),
        ("textes_juridiques", "hash_contenu",              "TEXT DEFAULT ''"),
        ("textes_juridiques", "date_derniere_verification","TEXT DEFAULT ''"),
        ("textes_juridiques", "alerte_modification",       "INTEGER DEFAULT 0"),

        ("societes", "objet_social",          "TEXT DEFAULT ''"),
        ("societes", "date_creation",         "TEXT DEFAULT ''"),
        ("societes", "duree_societe",         "INTEGER DEFAULT 99"),
        ("societes", "date_cloture_exercice", "TEXT DEFAULT '31/12'"),
        ("societes", "greffe",                "TEXT DEFAULT ''"),
        ("societes", "code_ape",              "TEXT DEFAULT ''"),
        ("societes", "nb_parts_total",        "INTEGER DEFAULT 0"),
        ("societes", "valeur_nominale_part",  "INTEGER DEFAULT 0"),

        ("biens",   "date_acquisition",     "TEXT DEFAULT ''"),
        ("biens",   "valeur_terrain",       "INTEGER DEFAULT 0"),
        ("biens",   "valeur_bati",          "INTEGER DEFAULT 0"),
        ("biens",   "valeur_mobilier",      "INTEGER DEFAULT 0"),
        ("biens",   "duree_amort_bati",     "INTEGER DEFAULT 30"),
        ("biens",   "duree_amort_mobilier", "INTEGER DEFAULT 7"),
        ("travaux", "amortissable",         "INTEGER DEFAULT 0"),
        ("travaux", "duree_amort_travaux",  "INTEGER DEFAULT 10"),

        ("biens", "loyer_reference",        "INTEGER DEFAULT 0"),
        ("biens", "loyer_reference_majore", "INTEGER DEFAULT 0"),
        ("biens", "complement_loyer",       "INTEGER DEFAULT 0"),
        ("biens", "justif_complement",      "TEXT DEFAULT ''"),
        ("biens", "nb_pieces_principales",  "INTEGER DEFAULT 0"),
        ("biens", "epoque_construction",    "TEXT DEFAULT ''"),
        ("biens", "secteur_geographique",   "TEXT DEFAULT ''"),

        ("locataires", "renouvellement_tacite",        "INTEGER DEFAULT 1"),
        ("locataires", "date_dernier_renouvellement",  "TEXT DEFAULT ''"),

        ("locataires", "assurance_nom",                "TEXT DEFAULT ''"),
        ("locataires", "assurance_numero_contrat",     "TEXT DEFAULT ''"),
        ("locataires", "assurance_date_debut",         "TEXT DEFAULT ''"),
        ("locataires", "assurance_date_fin",           "TEXT DEFAULT ''"),
        ("locataires", "assurance_attestation_ok",     "INTEGER DEFAULT 0"),

        ("biens", "gli_active",           "INTEGER DEFAULT 0"),
        ("biens", "gli_assureur",         "TEXT DEFAULT ''"),
        ("biens", "gli_numero_contrat",   "TEXT DEFAULT ''"),
        ("biens", "gli_date_echeance",    "TEXT DEFAULT ''"),

        ("biens", "reserve_pilotage",     "TEXT DEFAULT ''"),
        ("biens", "gli_prime_annuelle",   "INTEGER DEFAULT 0"),

        ("societes",                "archive",      "INTEGER DEFAULT 0"),
        ("societes",                "date_archive", "TEXT DEFAULT ''"),
        ("biens",                   "archive",      "INTEGER DEFAULT 0"),
        ("biens",                   "date_archive", "TEXT DEFAULT ''"),
        ("locataires",              "archive",      "INTEGER DEFAULT 0"),
        ("locataires",              "date_archive", "TEXT DEFAULT ''"),
        ("flux_financiers",         "archive",      "INTEGER DEFAULT 0"),
        ("travaux",                 "archive",      "INTEGER DEFAULT 0"),
        ("travaux",                 "date_archive", "TEXT DEFAULT ''"),
        ("regularisations_charges", "archive",      "INTEGER DEFAULT 0"),





        ("regularisations_charges", "date_archive", "TEXT DEFAULT ''"),
        ("depenses",                "archive",      "INTEGER DEFAULT 0"),
        ("depenses",                "date_archive", "TEXT DEFAULT ''"),
        ("sinistres",               "archive",      "INTEGER DEFAULT 0"),
        ("sinistres",               "date_archive", "TEXT DEFAULT ''"),
        ("artisans",                "archive",      "INTEGER DEFAULT 0"),
        ("artisans",                "date_archive", "TEXT DEFAULT ''"),
        ("documents",               "archive",      "INTEGER DEFAULT 0"),
        ("documents",               "date_archive", "TEXT DEFAULT ''"),

        ("locataires", "charges_actuelles",      "INTEGER DEFAULT 0"),

        ("locataires", "co_titulaire_nom",        "TEXT DEFAULT ''"),
        ("locataires", "co_titulaire_email",      "TEXT DEFAULT ''"),
        ("locataires", "co_titulaire_telephone",  "TEXT DEFAULT ''"),

        ("locataires", "indice_type_commercial",  "TEXT DEFAULT 'ILC'"),

        ("baux", "id_bail_precedent",    "INTEGER DEFAULT NULL"),
        ("baux", "motif_renouvellement", "TEXT DEFAULT ''"),
        ("baux", "loyer_hc_bail",        "INTEGER DEFAULT 0"),
        ("baux", "charges_bail",         "INTEGER DEFAULT 0"),
        ("baux", "depot_garantie_bail",  "INTEGER DEFAULT 0"),
        ("baux", "regime_location",      "TEXT DEFAULT ''"),

        ("flux_financiers", "id_bail", "TEXT DEFAULT ''"),

        ("depenses", "recuperable", "INTEGER DEFAULT 0"),

        ("releve_bancaire", "score_confiance", "INTEGER DEFAULT NULL"),

        ("societes", "mode_suivi_defaut",
            f"TEXT NOT NULL DEFAULT '{core.MODE_SUIVI_DEFAUT}' CHECK (mode_suivi_defaut IN ({core._MODES_SUIVI_SQL}))"),
        ("biens", "mode_suivi_override",
            f"TEXT DEFAULT '' CHECK (mode_suivi_override IN ({core._MODES_SUIVI_OVERRIDE_SQL}))"),

        ("biens", "gestion_deleguee",             "INTEGER DEFAULT 0"),
        ("biens", "gestionnaire_nom",             "TEXT DEFAULT ''"),
        ("biens", "gestionnaire_siret",           "TEXT DEFAULT ''"),
        ("biens", "gestionnaire_adresse",         "TEXT DEFAULT ''"),
        ("biens", "gestionnaire_telephone",       "TEXT DEFAULT ''"),
        ("biens", "gestionnaire_email",           "TEXT DEFAULT ''"),
        ("biens", "gestionnaire_type_mandat",     "TEXT DEFAULT ''"),
        ("biens", "gestionnaire_date_debut",      "TEXT DEFAULT ''"),
        ("biens", "gestionnaire_date_fin",        "TEXT DEFAULT ''"),
        ("biens", "gestionnaire_commission_pct",  "REAL DEFAULT 0"),
        ("biens", "gestionnaire_loyer_garanti",   "INTEGER DEFAULT 0"),
        ("biens", "gestionnaire_notes",           "TEXT DEFAULT ''"),
        ("biens", "dispense_locataire_actif",      "INTEGER DEFAULT 0"),

        ("biens", "adresse_numero_rue",  "TEXT DEFAULT ''"),
        ("biens", "adresse_complement",  "TEXT DEFAULT ''"),
        ("biens", "adresse_code_postal", "TEXT DEFAULT ''"),
        ("biens", "adresse_ville",       "TEXT DEFAULT ''"),

        ("locataires", "mode_charges_commercial", "TEXT DEFAULT ''"),

        ("biens", "type_activite_lmnp", "TEXT DEFAULT ''"),
        ("biens", "taux_tva",           "REAL DEFAULT 0"),

        ("flux_financiers", "report_mois_precedent", "INTEGER DEFAULT 0"),




        ("regularisation_lignes", "poste_parent", "TEXT DEFAULT ''"),
        ("regularisation_lignes", "recuperable",  "INTEGER DEFAULT 1"),

        ("etats_lieux", "document_chemin",      "TEXT DEFAULT ''"),
        ("etats_lieux", "document_nom_affiche", "TEXT DEFAULT ''"),

        ("locataires", "date_attestation_assurance", "TEXT DEFAULT ''"),








        ("societes", "assujetti_tva",       "INTEGER DEFAULT 0"),
        ("societes", "regime_fiscal_2026",  "TEXT DEFAULT ''"),

        ("biens", "numero_lot",          "TEXT DEFAULT ''"),
        ("biens", "tantiemes_millieme",  "INTEGER DEFAULT NULL"),
        ("biens", "tantiemes_fraction",  "TEXT DEFAULT ''"),
        ("biens", "usage_bien",          "TEXT DEFAULT 'habitation_nu'"),

        ("baux", "loyer_ht_cents",               "INTEGER DEFAULT NULL"),
        ("baux", "tva_taux",                     "REAL DEFAULT NULL"),
        ("baux", "loyer_ttc_cents",              "INTEGER DEFAULT NULL"),
        ("baux", "periodicite_loyer",            "TEXT DEFAULT 'mensuelle'"),
        ("baux", "indice_revision_applicable",   "TEXT DEFAULT 'IRL'"),

        ("documents", "chemin_fichier_absolu",    "TEXT DEFAULT ''"),
        ("documents", "hash_md5",                 "TEXT DEFAULT ''"),
        ("documents", "niveau_exploitation",      "TEXT DEFAULT 'indetermine'"),
        ("documents", "ocr_texte_integral",       "TEXT DEFAULT ''"),
        ("documents", "score_classification",     "INTEGER DEFAULT NULL"),
        ("documents", "type_document_sous_type",  "TEXT DEFAULT ''"),
        ("documents", "annee_document",           "INTEGER DEFAULT NULL"),
        ("documents", "montant_cents",            "INTEGER DEFAULT NULL"),
        ("documents", "numero_piece",             "TEXT DEFAULT ''"),
        ("documents", "date_indexation",          "TEXT DEFAULT ''"),

        ("documents", "date_ocr",                  "TEXT DEFAULT ''"),








        ("gemma_corrections_historique", "contexte",                     "TEXT DEFAULT 'regularisation_syndic'"),
        ("gemma_corrections_historique", "champ_corrige",                "TEXT DEFAULT ''"),
        ("gemma_corrections_historique", "valeur_brute_ia",              "TEXT DEFAULT ''"),
        ("gemma_corrections_historique", "valeur_corrigee_utilisateur",  "TEXT DEFAULT ''"),
        ("gemma_corrections_historique", "signature_document",           "TEXT DEFAULT ''"),
        ("gemma_corrections_historique", "id_document",                  "TEXT DEFAULT ''"),

        ("versements_gestionnaire", "id_gestionnaire", "TEXT NULL"),

        ("quittances_importees", "id_emetteur_gestionnaire", "TEXT NULL"),
        ("quittances_importees", "id_emetteur_syndic",       "TEXT NULL"),

        ("regularisations_charges", "id_syndic",              "TEXT NULL"),
        ("regularisations_charges", "id_gestionnaire",        "TEXT NULL"),
        ("regularisations_charges", "statut_rapprochement",   "TEXT DEFAULT 'non_rapproche'"),




        ("flux_financiers",         "code_categorie",          "TEXT DEFAULT ''"),










        ("rapprochements", "type_origine",
            "TEXT NOT NULL DEFAULT 'regularisation'"),

        ("releve_bancaire", "id_import", "TEXT DEFAULT ''"),

        ("travaux", "taux_tva", "INTEGER DEFAULT 200"),
        ("contentieux", "motif_cloture", "TEXT DEFAULT ''"),
        ("edl_elements", "renseigne", "INTEGER DEFAULT 0"),





        ("regularisations_charges", "delai_legal_respecte", "INTEGER DEFAULT NULL"),




        ("regularisations_charges", "charges_appelees_modifiee_manuellement", "INTEGER DEFAULT 0"),







        ("checklist_conge", "origine", "TEXT DEFAULT 'manuel'"),









        ("depenses", "id_regularisation_source", "TEXT DEFAULT NULL"),






























        ("regularisations_charges", "qp_nr_zero_acquittee_empreinte", "TEXT DEFAULT ''"),



        ("regularisations_charges", "qp_nr_zero_acquittee_le", "TEXT DEFAULT ''"),
    ]
    import logging as _log
    for table, col, typedef in migrations:
        try:
            core._validate_identifier(table)
            core._validate_identifier(col)
            if ';' in typedef or 'SELECT' in typedef.upper():
                raise ValueError(f"Type SQL suspect : {typedef!r}")
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            if col not in cols:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typedef}")
                _log.info(f"Migration : colonne {table}.{col} ajoutée ({typedef})")
        except Exception as e:
            _log.warning(f"Migration échouée pour {table}.{col} : {e}")








    tables_existantes = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    colonnes_manquantes = []
    for table, col, _typedef in migrations:
        if table not in tables_existantes:
            continue
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if col not in cols:
            colonnes_manquantes.append(f"{table}.{col}")
    if colonnes_manquantes:
        _log.error(
            "Vérification post-migration : %d colonne(s) attendue(s) manquante(s) — "
            "l'application risque des erreurs à l'usage : %s",
            len(colonnes_manquantes), ", ".join(colonnes_manquantes),
        )


    try:
        cur = conn.execute("SELECT COUNT(*) FROM locataires WHERE periodicite_revision = 'Triennale'")
        count = cur.fetchone()[0]
        if count > 0:
            conn.execute("UPDATE locataires SET periodicite_revision = 'Annuelle' WHERE periodicite_revision = 'Triennale'")
            conn.commit()
            _log.info(f"Migration : {count} locataire(s) corrigé(s) de 'Triennale' vers 'Annuelle'")
    except Exception as e:
        _log.warning(f"Migration periodicite: {e}")


    index_ddl = [

        "CREATE INDEX IF NOT EXISTS idx_flux_locataire    ON flux_financiers(id_locataire)",
        "CREATE INDEX IF NOT EXISTS idx_flux_mois         ON flux_financiers(mois_facturation)",
        "CREATE INDEX IF NOT EXISTS idx_flux_loc_mois     ON flux_financiers(id_locataire, mois_facturation)",
        "CREATE INDEX IF NOT EXISTS idx_flux_rapproche    ON flux_financiers(rapproche)",

        "CREATE INDEX IF NOT EXISTS idx_loc_statut        ON locataires(statut_locataire)",
        "CREATE INDEX IF NOT EXISTS idx_loc_bien          ON locataires(id_bien_affecte)",
        "CREATE INDEX IF NOT EXISTS idx_loc_expiration    ON locataires(date_expiration_bail)",

        "CREATE INDEX IF NOT EXISTS idx_docs_entite       ON documents(type_entite, id_entite)",
        "CREATE INDEX IF NOT EXISTS idx_docs_expiration   ON documents(date_expiration)",

        "CREATE INDEX IF NOT EXISTS idx_comms_locataire   ON communications(id_locataire)",
        "CREATE INDEX IF NOT EXISTS idx_comms_date        ON communications(date_communication)",

        "CREATE INDEX IF NOT EXISTS idx_travaux_bien      ON travaux(id_bien)",
        "CREATE INDEX IF NOT EXISTS idx_travaux_statut    ON travaux(statut)",

        "CREATE INDEX IF NOT EXISTS idx_dg_locataire      ON restitutions_dg(id_locataire)",

        "CREATE INDEX IF NOT EXISTS idx_releve_statut     ON releve_bancaire(statut)",
        "CREATE INDEX IF NOT EXISTS idx_releve_societe    ON releve_bancaire(id_societe)",
        "CREATE INDEX IF NOT EXISTS idx_releve_soc_statut ON releve_bancaire(id_societe, statut)",
        "CREATE INDEX IF NOT EXISTS idx_releve_compte     ON releve_bancaire(id_compte)",
        "CREATE INDEX IF NOT EXISTS idx_releve_exercice   ON releve_bancaire(id_exercice)",
        "CREATE INDEX IF NOT EXISTS idx_releve_soc_compte ON releve_bancaire(id_societe, id_compte)",
        "CREATE INDEX IF NOT EXISTS idx_releve_soc_exercice ON releve_bancaire(id_societe, id_exercice)",

        "CREATE INDEX IF NOT EXISTS idx_baux_locataire    ON baux(id_locataire)",

        "CREATE INDEX IF NOT EXISTS idx_sinistres_bien    ON sinistres(id_bien)",
        "CREATE INDEX IF NOT EXISTS idx_sinistres_statut  ON sinistres(statut)",

        "CREATE INDEX IF NOT EXISTS idx_dep_societe  ON depenses(id_societe)",
        "CREATE INDEX IF NOT EXISTS idx_dep_bien     ON depenses(id_bien)",
        "CREATE INDEX IF NOT EXISTS idx_dep_date     ON depenses(date_depense)",
        "CREATE INDEX IF NOT EXISTS idx_dep_cat      ON depenses(categorie)",
        "CREATE INDEX IF NOT EXISTS idx_dep_rappr    ON depenses(rapproche)",

        "CREATE INDEX IF NOT EXISTS idx_audit_date    ON journal_audit(date_action)",
        "CREATE INDEX IF NOT EXISTS idx_audit_entite  ON journal_audit(entite_type, entite_id)",
        "CREATE INDEX IF NOT EXISTS idx_audit_type    ON journal_audit(type_action)",


        "CREATE INDEX IF NOT EXISTS idx_baux_statut       ON baux(statut)",

        "CREATE INDEX IF NOT EXISTS idx_reg_locataire     ON regularisations_charges(id_locataire)",
        "CREATE INDEX IF NOT EXISTS idx_reg_annee         ON regularisations_charges(annee)",

        "CREATE INDEX IF NOT EXISTS idx_amort_bien        ON amortissements(id_bien)",

        "CREATE INDEX IF NOT EXISTS idx_societes_archive  ON societes(archive)",
        "CREATE INDEX IF NOT EXISTS idx_biens_archive     ON biens(archive)",
        "CREATE INDEX IF NOT EXISTS idx_locataires_archive ON locataires(archive)",
        "CREATE INDEX IF NOT EXISTS idx_flux_archive      ON flux_financiers(archive)",
        "CREATE INDEX IF NOT EXISTS idx_travaux_archive   ON travaux(archive)",
        "CREATE INDEX IF NOT EXISTS idx_sinistres_archive ON sinistres(archive)",

        "CREATE INDEX IF NOT EXISTS idx_dep_bien_date      ON depenses(id_bien, date_depense)",
        "CREATE INDEX IF NOT EXISTS idx_loc_bien_statut    ON locataires(id_bien_affecte, statut_locataire)",
        "CREATE INDEX IF NOT EXISTS idx_travaux_bien_statut ON travaux(id_bien, statut)",



        "CREATE INDEX IF NOT EXISTS idx_gemma_corr_ctx_champ "
        "ON gemma_corrections_historique(contexte, champ_corrige)",



        "CREATE INDEX IF NOT EXISTS idx_docs_niveau ON documents(niveau_exploitation)",
        "CREATE INDEX IF NOT EXISTS idx_docs_archive ON documents(archive)",
        "CREATE INDEX IF NOT EXISTS idx_docs_annee ON documents(annee_document)",
        "CREATE INDEX IF NOT EXISTS idx_docs_md5 ON documents(hash_md5)",
        "CREATE INDEX IF NOT EXISTS idx_doc_biens_doc ON document_biens(id_document)",
        "CREATE INDEX IF NOT EXISTS idx_doc_loc_doc ON document_locataires(id_document)",

        "CREATE INDEX IF NOT EXISTS idx_regul_syndic ON regularisations_charges(id_syndic)",
        "CREATE INDEX IF NOT EXISTS idx_regul_gestionnaire ON regularisations_charges(id_gestionnaire)",


        "CREATE INDEX IF NOT EXISTS idx_rappr_origine ON rapprochements(id_origine)",
        "CREATE INDEX IF NOT EXISTS idx_rappr_flux ON rapprochements(type_flux, id_flux)",
        "CREATE INDEX IF NOT EXISTS idx_rappr_statut ON rapprochements(statut)",

        "CREATE INDEX IF NOT EXISTS idx_rappr_type_origine ON rapprochements(type_origine)",

        "CREATE INDEX IF NOT EXISTS idx_flux_categorie ON flux_financiers(code_categorie)",

        "CREATE INDEX IF NOT EXISTS idx_categories_actif ON categories_comptables(actif)",

        "CREATE INDEX IF NOT EXISTS idx_dep_regularisation_source ON depenses(id_regularisation_source)",
    ]
    for ddl in index_ddl:
        try:
            conn.execute(ddl)
        except Exception:
            pass




















    import logging as _log_rg06
    _RG06_PREDICAT = ("hash_md5 IS NOT NULL AND hash_md5 != '' "
                      "AND (archive = 0 OR archive IS NULL)")
    try:
        idx_existant = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' "
            "AND name='idx_docs_md5_unique'"
        ).fetchone()
        if idx_existant and 'archive' not in (idx_existant[0] or ''):


            conn.execute("DROP INDEX idx_docs_md5_unique")
            idx_existant = None
        if not idx_existant:
            doublons_md5 = conn.execute(
                "SELECT hash_md5, COUNT(*) FROM documents "
                f"WHERE {_RG06_PREDICAT} "
                "GROUP BY hash_md5 HAVING COUNT(*) > 1"
            ).fetchall()
            if doublons_md5:
                apercu = ', '.join(str(h)[:12] + '…' for h, _n in doublons_md5[:5])
                _log_rg06.warning(
                    "RG-06 : index UNIQUE hash_md5 NON créé — %d hash en "
                    "doublon parmi les documents ACTIFS (%s). Aucune donnée "
                    "supprimée ; dédoublonnez puis relancez l'application "
                    "pour fermer la course d'import (l'index simple reste "
                    "en place).",
                    len(doublons_md5), apercu,
                )
            else:
                conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_docs_md5_unique "
                    f"ON documents(hash_md5) WHERE {_RG06_PREDICAT}"
                )
                _log_rg06.info(
                    "RG-06 : index UNIQUE partiel idx_docs_md5_unique créé "
                    "sur documents(hash_md5) (documents actifs)."
                )
    except Exception as e:
        _log_rg06.warning("Migration RG-06 (index UNIQUE hash_md5) échouée : %s", e)
















    import logging as _log_lf5
    _LF5_PREDICAT = "id_regularisation_source IS NOT NULL AND COALESCE(archive, 0) = 0"
    try:
        idx_lf5_existant = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' "
            "AND name='idx_dep_regularisation_source_unique'"
        ).fetchone()
        if not idx_lf5_existant:
            doublons_lf5 = conn.execute(
                "SELECT id_regularisation_source, COUNT(*) FROM depenses "
                f"WHERE {_LF5_PREDICAT} "
                "GROUP BY id_regularisation_source HAVING COUNT(*) > 1"
            ).fetchall()
            if doublons_lf5:
                apercu_lf5 = ', '.join(str(r[0]) for r in doublons_lf5[:5])
                _log_lf5.warning(
                    "Lot fiscal 5 : index UNIQUE idx_dep_regularisation_source_unique "
                    "NON créé — %d régularisation(s) avec plusieurs dépenses ACTIVES "
                    "liées (%s). Aucune donnée supprimée ; archivez les doublons "
                    "puis relancez l'application pour fermer la course.",
                    len(doublons_lf5), apercu_lf5,
                )
            else:
                conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_dep_regularisation_source_unique "
                    f"ON depenses(id_regularisation_source) WHERE {_LF5_PREDICAT}"
                )
                _log_lf5.info(
                    "Lot fiscal 5 : index UNIQUE partiel "
                    "idx_dep_regularisation_source_unique créé sur "
                    "depenses(id_regularisation_source) (dépenses actives liées)."
                )
    except Exception as e:
        _log_lf5.warning(
            "Migration Lot fiscal 5 (index UNIQUE id_regularisation_source) échouée : %s", e
        )























    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS qif_mapping_comptes (
                compte_qif   TEXT PRIMARY KEY,
                id_societe   TEXT NOT NULL REFERENCES societes(id_societe),
                date_maj     TEXT DEFAULT (datetime('now'))
            )
        """)










        deja_seede = conn.execute(
            "SELECT 1 FROM parametres WHERE cle = 'qif_mapping_legacy_seed_fait'"
        ).fetchone()
        if not deja_seede:
            _legacy_mapping_qif = {
                "1. BIC": "BIC",
                "2. SCI Tamarins": "Tamarix",
                "3. SCI Le Saule": "Le Saule",
                "4. SCI Ormaie": "Ormaie",
            }
            for _compte_qif, _id_societe in _legacy_mapping_qif.items():
                _societe_existe = conn.execute(
                    "SELECT 1 FROM societes WHERE id_societe = ?", (_id_societe,)
                ).fetchone()
                if _societe_existe:
                    conn.execute(
                        "INSERT OR IGNORE INTO qif_mapping_comptes "
                        "(compte_qif, id_societe) VALUES (?, ?)",
                        (_compte_qif, _id_societe),
                    )
            conn.execute(
                "INSERT OR REPLACE INTO parametres (cle, valeur) VALUES "
                "('qif_mapping_legacy_seed_fait', '1')"
            )
    except Exception as _e_qif_map:
        import logging as _log_qif_map
        _log_qif_map.warning(
            "Mission B QIF — création/seed table qif_mapping_comptes : %s",
            _e_qif_map,
        )












    try:
        _backfill_fait = conn.execute(
            "SELECT 1 FROM parametres WHERE cle = 'solde_report_backfill_semantique_fait'"
        ).fetchone()
        if not _backfill_fait:
            conn.execute(
                "UPDATE locataires SET solde_report = COALESCE(solde_ouverture, 0) + "
                "COALESCE((SELECT SUM(COALESCE(f.loyer_hc_appele, 0) "
                "+ COALESCE(f.charges_appelees, 0) - COALESCE(f.total_encaisse_reel, 0)) "
                "FROM flux_financiers f WHERE f.id_locataire = locataires.id_locataire "
                "AND f.archive = 0), 0)"
            )
            conn.execute(
                "INSERT OR REPLACE INTO parametres (cle, valeur) VALUES "
                "('solde_report_backfill_semantique_fait', '1')"
            )
    except Exception as _e_backfill_sr:
        import logging as _log_backfill_sr
        _log_backfill_sr.warning(
            "Rattrapage one-shot solde_report (round sémantique) échoué : %s",
            _e_backfill_sr,
        )






    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rapprochements (
                id_rapprochement    INTEGER PRIMARY KEY AUTOINCREMENT,
                id_origine          TEXT NOT NULL,
                type_flux           TEXT NOT NULL,
                id_flux             TEXT NOT NULL,
                montant_centimes    INTEGER NOT NULL DEFAULT 0,
                statut              TEXT NOT NULL DEFAULT 'rapprochement_propose',
                methode             TEXT NOT NULL DEFAULT 'manuel',
                score_confiance     INTEGER DEFAULT 0,
                notes               TEXT DEFAULT '',
                date_rapprochement  TEXT DEFAULT '',
                type_origine        TEXT NOT NULL DEFAULT 'regularisation',
                UNIQUE (id_origine, type_flux, id_flux)
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_rappr_origine ON rapprochements(id_origine)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_rappr_flux ON rapprochements(type_flux, id_flux)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_rappr_statut ON rapprochements(statut)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_rappr_type_origine ON rapprochements(type_origine)"
        )
    except Exception as _e_rappr:
        import logging as _log_rappr
        _log_rappr.warning("P5.07i/P5.07q — creation table rapprochements : %s", _e_rappr)










    try:
        _fk_list = conn.execute(
            "PRAGMA foreign_key_list(rapprochements)"
        ).fetchall()
        _a_la_fk_heritee = any(
            (fk[2] == 'regularisations_charges')
            for fk in _fk_list
        )
        if _a_la_fk_heritee:
            import logging as _log_fk
            _log_fk.info(
                "Correction P5.07l FK : recopie de rapprochements pour "
                "retirer la FK heritee vers regularisations_charges."
            )
            conn.execute("PRAGMA foreign_keys = OFF")
            try:

                conn.execute("""
                    CREATE TABLE rapprochements_new (
                        id_rapprochement    INTEGER PRIMARY KEY AUTOINCREMENT,
                        id_origine          TEXT NOT NULL,
                        type_flux           TEXT NOT NULL,
                        id_flux             TEXT NOT NULL,
                        montant_centimes    INTEGER NOT NULL DEFAULT 0,
                        statut              TEXT NOT NULL DEFAULT 'rapprochement_propose',
                        methode             TEXT NOT NULL DEFAULT 'manuel',
                        score_confiance     INTEGER DEFAULT 0,
                        notes               TEXT DEFAULT '',
                        date_rapprochement  TEXT DEFAULT '',
                        type_origine        TEXT NOT NULL DEFAULT 'regularisation',
                        UNIQUE (id_origine, type_flux, id_flux)
                    )
                """)

                conn.execute("""
                    INSERT INTO rapprochements_new
                        (id_rapprochement, id_origine, type_flux, id_flux,
                         montant_centimes, statut, methode, score_confiance,
                         notes, date_rapprochement, type_origine)
                    SELECT
                        id_rapprochement, id_origine, type_flux, id_flux,
                        montant_centimes, statut, methode, score_confiance,
                        notes, date_rapprochement, type_origine
                    FROM rapprochements
                """)

                conn.execute("DROP TABLE rapprochements")

                conn.execute(
                    "ALTER TABLE rapprochements_new RENAME TO rapprochements"
                )

                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_rappr_origine "
                    "ON rapprochements(id_origine)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_rappr_flux "
                    "ON rapprochements(type_flux, id_flux)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_rappr_statut "
                    "ON rapprochements(statut)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_rappr_type_origine "
                    "ON rapprochements(type_origine)"
                )
            finally:
                conn.execute("PRAGMA foreign_keys = ON")
    except Exception as _e_fk:
        import logging as _log_fk2
        _log_fk2.warning(
            "Correction P5.07l FK — migration de recopie echouee : %s", _e_fk
        )


    try:
        doublons = conn.execute("""
            SELECT id_locataire, mois_facturation, COUNT(*) as nb
            FROM flux_financiers
            GROUP BY id_locataire, mois_facturation
            HAVING nb > 1
        """).fetchall()
        for d in doublons:
            conn.execute("""
                DELETE FROM flux_financiers
                WHERE id_locataire = ? AND mois_facturation = ?
                  AND rowid NOT IN (
                      SELECT MAX(rowid) FROM flux_financiers
                      WHERE id_locataire = ? AND mois_facturation = ?
                  )
            """, (d['id_locataire'], d['mois_facturation'],
                  d['id_locataire'], d['mois_facturation']))
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_flux_loc_mois
            ON flux_financiers(id_locataire, mois_facturation)
        """)
    except Exception as _e64:
        import logging as _log64
        _log64.warning(f"Lot 64 — index UNIQUE flux : {_e64}")







    try:
        _retro_remplir_gemma_corrections_contexte(conn)
    except Exception as _exc_retro:  # noqa: BLE001
        import logging as _log_retro
        _log_retro.warning(
            "Retro-remplissage gemma_corrections_historique.contexte : %s",
            _exc_retro,
        )




    trigger_ddl = [

        """CREATE TRIGGER IF NOT EXISTS chk_biens_surface_insert
           BEFORE INSERT ON biens
           WHEN NEW.surface_m2 IS NOT NULL AND NEW.surface_m2 <= 0
           BEGIN
               SELECT RAISE(ABORT, 'surface_m2 doit être > 0');
           END""",
        """CREATE TRIGGER IF NOT EXISTS chk_biens_surface_update
           BEFORE UPDATE ON biens
           WHEN NEW.surface_m2 IS NOT NULL AND NEW.surface_m2 <= 0
           BEGIN
               SELECT RAISE(ABORT, 'surface_m2 doit être > 0');
           END""",

        """CREATE TRIGGER IF NOT EXISTS chk_biens_loyer_insert
           BEFORE INSERT ON biens
           WHEN NEW.loyer_hc_base IS NOT NULL AND NEW.loyer_hc_base < 0
           BEGIN
               SELECT RAISE(ABORT, 'loyer_hc_base ne peut pas être négatif');
           END""",
        """CREATE TRIGGER IF NOT EXISTS chk_biens_loyer_update
           BEFORE UPDATE ON biens
           WHEN NEW.loyer_hc_base IS NOT NULL AND NEW.loyer_hc_base < 0
           BEGIN
               SELECT RAISE(ABORT, 'loyer_hc_base ne peut pas être négatif');
           END""",

        """CREATE TRIGGER IF NOT EXISTS chk_loc_dg_insert
           BEFORE INSERT ON locataires
           WHEN NEW.depot_garantie IS NOT NULL AND NEW.depot_garantie < 0
           BEGIN
               SELECT RAISE(ABORT, 'depot_garantie ne peut pas être négatif');
           END""",
        """CREATE TRIGGER IF NOT EXISTS chk_loc_dg_update
           BEFORE UPDATE ON locataires
           WHEN NEW.depot_garantie IS NOT NULL AND NEW.depot_garantie < 0
           BEGIN
               SELECT RAISE(ABORT, 'depot_garantie ne peut pas être négatif');
           END""",

        """CREATE TRIGGER IF NOT EXISTS chk_dep_montant_insert
           BEFORE INSERT ON depenses
           WHEN NEW.montant IS NOT NULL AND NEW.montant <= 0
           BEGIN
               SELECT RAISE(ABORT, 'montant dépense doit être > 0');
           END""",
        """CREATE TRIGGER IF NOT EXISTS chk_dep_montant_update
           BEFORE UPDATE ON depenses
           WHEN NEW.montant IS NOT NULL AND NEW.montant <= 0
           BEGIN
               SELECT RAISE(ABORT, 'montant dépense doit être > 0');
           END""",

        """CREATE TRIGGER IF NOT EXISTS chk_biens_amort_bati_insert
           BEFORE INSERT ON biens
           WHEN NEW.duree_amort_bati IS NOT NULL AND NEW.duree_amort_bati < 1
           BEGIN
               SELECT RAISE(ABORT, 'duree_amort_bati doit être >= 1');
           END""",
        """CREATE TRIGGER IF NOT EXISTS chk_biens_amort_bati_update
           BEFORE UPDATE ON biens
           WHEN NEW.duree_amort_bati IS NOT NULL AND NEW.duree_amort_bati < 1
           BEGIN
               SELECT RAISE(ABORT, 'duree_amort_bati doit être >= 1');
           END""",

        """CREATE TRIGGER IF NOT EXISTS chk_assoc_parts_insert
           BEFORE INSERT ON associes
           WHEN NEW.nb_parts IS NOT NULL AND NEW.nb_parts < 0
           BEGIN
               SELECT RAISE(ABORT, 'nb_parts doit être >= 0');
           END""",
        """CREATE TRIGGER IF NOT EXISTS chk_assoc_parts_update
           BEFORE UPDATE ON associes
           WHEN NEW.nb_parts IS NOT NULL AND NEW.nb_parts < 0
           BEGIN
               SELECT RAISE(ABORT, 'nb_parts doit être >= 0');
           END""",

        """CREATE TRIGGER IF NOT EXISTS chk_loc_quote_part_insert
           BEFORE INSERT ON locataires
           WHEN NEW.quote_part_charges < 0 OR NEW.quote_part_charges > 1
           BEGIN
               SELECT RAISE(ABORT, 'quote_part_charges doit être entre 0 et 1');
           END""",
        """CREATE TRIGGER IF NOT EXISTS chk_loc_quote_part_update
           BEFORE UPDATE OF quote_part_charges ON locataires
           WHEN NEW.quote_part_charges < 0 OR NEW.quote_part_charges > 1
           BEGIN
               SELECT RAISE(ABORT, 'quote_part_charges doit être entre 0 et 1');
           END""",


        """CREATE TRIGGER IF NOT EXISTS trg_check_bail_chevauchement
           BEFORE INSERT ON locataires
           WHEN NEW.statut_locataire = 'Actif' AND NEW.id_bien_affecte != ''
           BEGIN
               SELECT CASE
                   WHEN EXISTS (
                       SELECT 1 FROM locataires
                       WHERE id_bien_affecte = NEW.id_bien_affecte
                         AND statut_locataire = 'Actif'
                         AND id_locataire != NEW.id_locataire
                         AND date_entree_bail < COALESCE(NEW.date_expiration_bail, '9999-12-31')
                         AND COALESCE(date_expiration_bail, '9999-12-31') > NEW.date_entree_bail
                   )
                   THEN RAISE(ABORT, 'CHEVAUCHEMENT: un locataire actif occupe déjà ce bien sur cette période')
               END;
           END""",
        """CREATE TRIGGER IF NOT EXISTS trg_check_bail_chevauchement_update
           BEFORE UPDATE ON locataires
           WHEN NEW.statut_locataire = 'Actif' AND NEW.id_bien_affecte != ''
           BEGIN
               SELECT CASE
                   WHEN EXISTS (
                       SELECT 1 FROM locataires
                       WHERE id_bien_affecte = NEW.id_bien_affecte
                         AND statut_locataire = 'Actif'
                         AND id_locataire != NEW.id_locataire
                         AND date_entree_bail < COALESCE(NEW.date_expiration_bail, '9999-12-31')
                         AND COALESCE(date_expiration_bail, '9999-12-31') > NEW.date_entree_bail
                   )
                   THEN RAISE(ABORT, 'CHEVAUCHEMENT: un locataire actif occupe déjà ce bien sur cette période')
               END;
           END""",









        """CREATE TRIGGER IF NOT EXISTS trg_depenses_societe_fk_insert
           BEFORE INSERT ON depenses
           FOR EACH ROW
           WHEN NEW.id_societe IS NOT NULL
             AND NEW.id_societe != ''
             AND NOT EXISTS (SELECT 1 FROM societes WHERE id_societe = NEW.id_societe)
           BEGIN
               SELECT RAISE(ABORT, 'Integrite referentielle : depenses.id_societe pointe vers une societe inexistante');
           END""",
        """CREATE TRIGGER IF NOT EXISTS trg_depenses_societe_fk_update
           BEFORE UPDATE OF id_societe ON depenses
           FOR EACH ROW
           WHEN NEW.id_societe IS NOT NULL
             AND NEW.id_societe != ''
             AND NOT EXISTS (SELECT 1 FROM societes WHERE id_societe = NEW.id_societe)
           BEGIN
               SELECT RAISE(ABORT, 'Integrite referentielle : depenses.id_societe pointe vers une societe inexistante');
           END""",
    ]
    for ddl in trigger_ddl:
        try:
            conn.execute(ddl)
        except Exception:
            pass




    try:
        import logging as _log_qa01
        pragma_cols = conn.execute("PRAGMA table_info(restitutions_dg)").fetchall()
        col_map = {r[1]: r for r in pragma_cols}
        if 'id_restitution' in col_map and col_map['id_restitution'][3] == 0:

            nb_null = conn.execute(
                "SELECT COUNT(*) FROM restitutions_dg WHERE id_restitution IS NULL"
            ).fetchone()[0]
            if nb_null > 0:
                conn.execute("""
                    UPDATE restitutions_dg
                    SET id_restitution = 'DG-MIGR-' || lower(hex(randomblob(4)))
                    WHERE id_restitution IS NULL
                """)
                _log_qa01.info(
                    f"Migration QA_01 : {nb_null} restitution(s) sans id_restitution corrigée(s)"
                )

            col_names = [r[1] for r in pragma_cols]
            cols_joined = ", ".join(col_names)

            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS restitutions_dg_new (
                    id_restitution       TEXT PRIMARY KEY NOT NULL,
                    id_locataire         TEXT REFERENCES locataires(id_locataire),
                    date_restitution     TEXT DEFAULT '',
                    depot_initial        INTEGER DEFAULT 0,
                    retenue_loyers       INTEGER DEFAULT 0,
                    retenue_degradations INTEGER DEFAULT 0,
                    retenue_nettoyage    INTEGER DEFAULT 0,
                    retenue_autres       INTEGER DEFAULT 0,
                    montant_restitue     INTEGER DEFAULT 0,
                    notes                TEXT DEFAULT '',
                    statut               TEXT DEFAULT 'En attente'
                )
            """)

            base_cols = [
                'id_restitution', 'id_locataire', 'date_restitution', 'depot_initial',
                'retenue_loyers', 'retenue_degradations', 'retenue_nettoyage',
                'retenue_autres', 'montant_restitue', 'notes', 'statut',
            ]
            cols_transfert = [c for c in base_cols if c in col_names]
            cols_transfert_joined = ", ".join(cols_transfert)
            conn.execute(f"""
                INSERT OR IGNORE INTO restitutions_dg_new ({cols_transfert_joined})
                SELECT {cols_transfert_joined} FROM restitutions_dg
            """)

            extra_cols = [c for c in col_names if c not in base_cols]
            for extra_col in extra_cols:
                col_info = col_map[extra_col]

                col_type    = col_info[2] or 'TEXT'
                col_default = col_info[4]
                if col_default is not None:
                    try:
                        conn.execute(
                            f"ALTER TABLE restitutions_dg_new "
                            f"ADD COLUMN {extra_col} {col_type} DEFAULT {col_default}"
                        )
                    except Exception:
                        pass
                else:
                    try:
                        conn.execute(
                            f"ALTER TABLE restitutions_dg_new "
                            f"ADD COLUMN {extra_col} {col_type}"
                        )
                    except Exception:
                        pass

                try:
                    conn.execute(f"""
                        UPDATE restitutions_dg_new AS n
                        SET {extra_col} = (
                            SELECT o.{extra_col} FROM restitutions_dg o
                            WHERE o.id_restitution = n.id_restitution
                        )
                    """)
                except Exception:
                    pass

            conn.execute("DROP TABLE restitutions_dg")
            conn.execute("ALTER TABLE restitutions_dg_new RENAME TO restitutions_dg")

            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_dg_locataire ON restitutions_dg(id_locataire)"
            )
            _log_qa01.info(
                "Migration QA_01 : table restitutions_dg recrée avec id_restitution NOT NULL"
            )
    except Exception as _e_qa01:
        import logging as _log_qa01_err
        _log_qa01_err.warning(f"Migration QA_01 restitutions_dg NOT NULL : {_e_qa01}")




    try:
        import logging as _log_qa02p3
        baux_sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='baux'"
        ).fetchone()
        _baux_has_check = baux_sql and 'date_fin > date_debut' in (baux_sql[0] or '')
        if not _baux_has_check:

            _invalides_baux = conn.execute("""
                SELECT COUNT(*) FROM baux
                WHERE date_fin != '' AND date_debut != ''
                  AND date_fin <= date_debut
            """).fetchone()[0]
            if _invalides_baux > 0:
                _log_qa02p3.warning(
                    "[QA_02 P3] %d bail(s) avec date_fin <= date_debut — "
                    "CHECK non appliqué pour préserver les données.", _invalides_baux
                )
            else:
                _pragma_baux = conn.execute("PRAGMA table_info(baux)").fetchall()
                _col_map_baux = {r[1]: r for r in _pragma_baux}
                _col_names_baux = [r[1] for r in _pragma_baux]

                _base_cols_baux = [
                    'id_bail', 'id_locataire', 'version', 'type_bail', 'statut',
                    'date_generation', 'date_signature', 'date_debut', 'date_fin',
                    'notes', 'chemin_fichier', 'genere_app',
                ]
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS baux_new (
                        id_bail         INTEGER PRIMARY KEY AUTOINCREMENT,
                        id_locataire    TEXT NOT NULL,
                        version         INTEGER NOT NULL DEFAULT 1,
                        type_bail       TEXT DEFAULT 'Nouveau',
                        statut          TEXT DEFAULT 'Brouillon',
                        date_generation TEXT DEFAULT '',
                        date_signature  TEXT DEFAULT '',
                        date_debut      TEXT DEFAULT '',
                        date_fin        TEXT DEFAULT '',
                        notes           TEXT DEFAULT '',
                        chemin_fichier  TEXT DEFAULT '',
                        genere_app      INTEGER DEFAULT 1,
                        CHECK(date_fin = '' OR date_debut = '' OR date_fin > date_debut)
                    )
                """)
                _transfert_baux = [c for c in _base_cols_baux if c in _col_names_baux]
                _tj = ", ".join(_transfert_baux)
                conn.execute(f"INSERT OR IGNORE INTO baux_new ({_tj}) SELECT {_tj} FROM baux")

                _extra_cols_baux = [c for c in _col_names_baux if c not in _base_cols_baux]
                for _ec in _extra_cols_baux:
                    _ci = _col_map_baux[_ec]
                    _ct = _ci[2] or 'TEXT'
                    _df = _ci[4]
                    try:
                        _ddl_ec = (f"ALTER TABLE baux_new ADD COLUMN {_ec} {_ct} DEFAULT {_df}"
                                   if _df is not None
                                   else f"ALTER TABLE baux_new ADD COLUMN {_ec} {_ct}")
                        conn.execute(_ddl_ec)
                    except Exception:
                        pass
                    try:
                        conn.execute(f"""
                            UPDATE baux_new SET {_ec} = (
                                SELECT o.{_ec} FROM baux o WHERE o.id_bail = baux_new.id_bail
                            )
                        """)
                    except Exception:
                        pass
                conn.execute("DROP TABLE baux")
                conn.execute("ALTER TABLE baux_new RENAME TO baux")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_baux_locataire ON baux(id_locataire)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_baux_statut    ON baux(statut)")
                _log_qa02p3.info(
                    "[QA_02 P3] Table baux recrée avec CHECK(date_fin > date_debut)."
                )
    except Exception as _e_qa02p3:
        import logging as _log_qa02p3e
        _log_qa02p3e.warning(f"Migration QA_02 P3 baux CHECK : {_e_qa02p3}")



    try:
        import logging as _log_qa02p6
        _rdg_sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='restitutions_dg'"
        ).fetchone()
        _rdg_has_check = _rdg_sql and 'montant_restitue <= depot_initial' in (_rdg_sql[0] or '')
        if not _rdg_has_check:
            _invalides_rdg = conn.execute("""
                SELECT COUNT(*) FROM restitutions_dg
                WHERE montant_restitue > depot_initial
            """).fetchone()[0]
            if _invalides_rdg > 0:
                _log_qa02p6.warning(
                    "[QA_02 P6] %d restitution(s) avec montant_restitue > depot_initial — "
                    "CHECK non appliqué pour préserver les données.", _invalides_rdg
                )
            else:
                _pragma_rdg = conn.execute("PRAGMA table_info(restitutions_dg)").fetchall()
                _col_map_rdg = {r[1]: r for r in _pragma_rdg}
                _col_names_rdg = [r[1] for r in _pragma_rdg]
                _base_cols_rdg = [
                    'id_restitution', 'id_locataire', 'date_restitution', 'depot_initial',
                    'retenue_loyers', 'retenue_degradations', 'retenue_nettoyage',
                    'retenue_autres', 'montant_restitue', 'notes', 'statut',
                ]
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS restitutions_dg_new2 (
                        id_restitution       TEXT PRIMARY KEY NOT NULL,
                        id_locataire         TEXT REFERENCES locataires(id_locataire),
                        date_restitution     TEXT DEFAULT '',
                        depot_initial        INTEGER DEFAULT 0,
                        retenue_loyers       INTEGER DEFAULT 0,
                        retenue_degradations INTEGER DEFAULT 0,
                        retenue_nettoyage    INTEGER DEFAULT 0,
                        retenue_autres       INTEGER DEFAULT 0,
                        montant_restitue     INTEGER DEFAULT 0,
                        notes                TEXT DEFAULT '',
                        statut               TEXT DEFAULT 'En attente',
                        CHECK(montant_restitue <= depot_initial)
                    )
                """)
                _transfert_rdg = [c for c in _base_cols_rdg if c in _col_names_rdg]
                _tj_rdg = ", ".join(_transfert_rdg)
                conn.execute(
                    f"INSERT OR IGNORE INTO restitutions_dg_new2 ({_tj_rdg}) "
                    f"SELECT {_tj_rdg} FROM restitutions_dg"
                )
                _extra_cols_rdg = [c for c in _col_names_rdg if c not in _base_cols_rdg]
                for _ec in _extra_cols_rdg:
                    _ci = _col_map_rdg[_ec]
                    _ct = _ci[2] or 'TEXT'
                    _df = _ci[4]
                    try:
                        _ddl_ec = (f"ALTER TABLE restitutions_dg_new2 ADD COLUMN {_ec} {_ct} DEFAULT {_df}"
                                   if _df is not None
                                   else f"ALTER TABLE restitutions_dg_new2 ADD COLUMN {_ec} {_ct}")
                        conn.execute(_ddl_ec)
                    except Exception:
                        pass
                    try:
                        conn.execute(f"""
                            UPDATE restitutions_dg_new2 SET {_ec} = (
                                SELECT o.{_ec} FROM restitutions_dg o
                                WHERE o.id_restitution = restitutions_dg_new2.id_restitution
                            )
                        """)
                    except Exception:
                        pass
                conn.execute("DROP TABLE restitutions_dg")
                conn.execute("ALTER TABLE restitutions_dg_new2 RENAME TO restitutions_dg")
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_dg_locataire ON restitutions_dg(id_locataire)"
                )
                _log_qa02p6.info(
                    "[QA_02 P6] Table restitutions_dg recrée avec "
                    "CHECK(montant_restitue <= depot_initial)."
                )
    except Exception as _e_qa02p6:
        import logging as _log_qa02p6e
        _log_qa02p6e.warning(f"Migration QA_02 P6 restitutions_dg CHECK : {_e_qa02p6}")




    try:
        import logging as _log_qa02p8
        _rb_cols = [r[1] for r in conn.execute("PRAGMA table_info(releve_bancaire)").fetchall()]
        if 'hash_ligne' not in _rb_cols:
            conn.execute("ALTER TABLE releve_bancaire ADD COLUMN hash_ligne TEXT DEFAULT ''")
            _log_qa02p8.info("[QA_02 P8] Colonne releve_bancaire.hash_ligne ajoutée.")

        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_releve_hash_ligne "
            "ON releve_bancaire(hash_ligne) WHERE hash_ligne != '' AND hash_ligne IS NOT NULL"
        )
    except Exception as _e_qa02p8:
        import logging as _log_qa02p8e
        _log_qa02p8e.warning(f"Migration QA_02 P8 releve_bancaire hash_ligne : {_e_qa02p8}")



    try:
        import logging as _log_qa03p3
        _pm_cols = [r[1] for r in conn.execute("PRAGMA table_info(parametres)").fetchall()]
        if 'id_societe' not in _pm_cols:
            conn.execute("ALTER TABLE parametres ADD COLUMN id_societe TEXT DEFAULT NULL")
            _log_qa03p3.info("[QA_03 P3] Colonne parametres.id_societe ajoutée.")
    except Exception as _e_qa03p3:
        import logging as _log_qa03p3e
        _log_qa03p3e.warning(f"Migration QA_03 P3 parametres id_societe : {_e_qa03p3}")














    try:
        import logging as _log_r07pk
        _pm_pk_cols = conn.execute("PRAGMA table_info(parametres)").fetchall()

        _pm_pk_names = {r[1] for r in _pm_pk_cols if r[5] and r[5] > 0}
        if _pm_pk_names == {'cle'}:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS parametres_r07 (
                    cle       TEXT NOT NULL,
                    valeur    TEXT DEFAULT '',
                    id_societe TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (cle, id_societe)
                )
            """)
            conn.execute("""
                INSERT OR IGNORE INTO parametres_r07 (cle, valeur, id_societe)
                SELECT cle, valeur, COALESCE(id_societe, '') FROM parametres
            """)
            conn.execute("DROP TABLE parametres")
            conn.execute("ALTER TABLE parametres_r07 RENAME TO parametres")
            _log_r07pk.info(
                "[Mission R07] Table parametres recréée avec PK composite "
                "(cle, id_societe) — préserve la coexistence d'un réglage "
                "global et de réglages par société pour une même clé."
            )
    except Exception as _e_r07pk:
        import logging as _log_r07pke
        _log_r07pke.warning(f"Migration R07 PK composite parametres : {_e_r07pk}")




    try:
        import logging as _log_qa06p1
        from uuid import uuid4 as _uuid4_qa06
        _reg_pragma = conn.execute("PRAGMA table_info(regularisations_charges)").fetchall()
        _reg_col_map = {r[1]: r for r in _reg_pragma}
        if 'id_reg' in _reg_col_map and _reg_col_map['id_reg'][3] == 0:

            _nb_null_reg = conn.execute(
                "SELECT COUNT(*) FROM regularisations_charges WHERE id_reg IS NULL"
            ).fetchone()[0]
            if _nb_null_reg > 0:
                _null_rows = conn.execute(
                    "SELECT rowid, annee, id_locataire FROM regularisations_charges "
                    "WHERE id_reg IS NULL"
                ).fetchall()
                for _row in _null_rows:
                    _new_id = f"REG-{_row[1] or 0}-{(_row[2] or 'UNK')[:8]}-{_uuid4_qa06().hex[:6]}"
                    conn.execute(
                        "UPDATE regularisations_charges SET id_reg=? WHERE rowid=?",
                        (_new_id, _row[0])
                    )
                _log_qa06p1.info(
                    f"[QA_06 P1] {_nb_null_reg} regularisation(s) sans id_reg corrigée(s)"
                )

            _reg_col_names = [r[1] for r in _reg_pragma]

            conn.execute("""
                CREATE TABLE IF NOT EXISTS regularisations_charges_qa06 (
                    id_reg           TEXT PRIMARY KEY NOT NULL,
                    annee            INTEGER DEFAULT 0,
                    id_locataire     TEXT REFERENCES locataires(id_locataire),
                    charges_appelees INTEGER DEFAULT 0,
                    charges_reelles  INTEGER DEFAULT 0,
                    ecart            INTEGER DEFAULT 0,
                    statut           TEXT DEFAULT 'A régulariser',
                    date_reg         TEXT DEFAULT '',
                    notes            TEXT DEFAULT ''
                )
            """)

            _reg_base_cols = [
                'id_reg', 'annee', 'id_locataire', 'charges_appelees',
                'charges_reelles', 'ecart', 'statut', 'date_reg', 'notes',
            ]
            _reg_transfer = [c for c in _reg_base_cols if c in _reg_col_names]
            _reg_transfer_joined = ", ".join(_reg_transfer)
            conn.execute(f"""
                INSERT OR IGNORE INTO regularisations_charges_qa06 ({_reg_transfer_joined})
                SELECT {_reg_transfer_joined} FROM regularisations_charges
            """)

            _reg_extra = [c for c in _reg_col_names if c not in _reg_base_cols]
            for _ec in _reg_extra:
                _ci = _reg_col_map[_ec]
                _ct = _ci[2] or 'TEXT'
                _cd = _ci[4]
                try:
                    if _cd is not None:
                        conn.execute(
                            f"ALTER TABLE regularisations_charges_qa06 "
                            f"ADD COLUMN {_ec} {_ct} DEFAULT {_cd}"
                        )
                    else:
                        conn.execute(
                            f"ALTER TABLE regularisations_charges_qa06 "
                            f"ADD COLUMN {_ec} {_ct}"
                        )
                except Exception:
                    pass
                try:
                    conn.execute(f"""
                        UPDATE regularisations_charges_qa06 AS n
                        SET {_ec} = (
                            SELECT o.{_ec} FROM regularisations_charges o
                            WHERE o.id_reg = n.id_reg
                        )
                    """)
                except Exception:
                    pass

            conn.execute("DROP TABLE regularisations_charges")
            conn.execute(
                "ALTER TABLE regularisations_charges_qa06 "
                "RENAME TO regularisations_charges"
            )

            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_reg_locataire "
                "ON regularisations_charges(id_locataire)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_reg_annee "
                "ON regularisations_charges(annee)"
            )
            _log_qa06p1.info(
                "[QA_06 P1] Table regularisations_charges recrée avec id_reg NOT NULL"
            )
    except Exception as _e_qa06p1:
        import logging as _log_qa06p1e
        _log_qa06p1e.warning(f"Migration QA_06 P1 regularisations_charges NOT NULL : {_e_qa06p1}")




    try:
        import logging as _log_qa06p2
        _nb_qp_invalid = conn.execute(
            "SELECT COUNT(*) FROM locataires "
            "WHERE quote_part_charges IS NOT NULL "
            "AND (quote_part_charges < 0 OR quote_part_charges > 1)"
        ).fetchone()[0]
        if _nb_qp_invalid > 0:
            conn.execute(
                "UPDATE locataires SET quote_part_charges = 1.0 "
                "WHERE quote_part_charges IS NOT NULL "
                "AND (quote_part_charges < 0 OR quote_part_charges > 1)"
            )
            _log_qa06p2.warning(
                f"[QA_06 P2] {_nb_qp_invalid} locataire(s) avec quote_part_charges "
                f"hors [0, 1] corrigé(s) à 1.0"
            )
    except Exception as _e_qa06p2:
        import logging as _log_qa06p2e
        _log_qa06p2e.warning(f"Migration QA_06 P2 quote_part_charges : {_e_qa06p2}")




    try:
        import logging as _log_qa06p3

        _doublons_reg = conn.execute("""
            SELECT id_locataire, annee, COUNT(*) AS nb
            FROM regularisations_charges
            WHERE archive = 0
            GROUP BY id_locataire, annee
            HAVING nb > 1
        """).fetchall()
        nb_doublons_reg = 0
        for _dr in _doublons_reg:
            conn.execute("""
                UPDATE regularisations_charges
                SET archive = 1
                WHERE id_locataire = ? AND annee = ? AND archive = 0
                  AND rowid NOT IN (
                      SELECT MAX(rowid) FROM regularisations_charges
                      WHERE id_locataire = ? AND annee = ? AND archive = 0
                  )
            """, (_dr[0], _dr[1], _dr[0], _dr[1]))
            nb_doublons_reg += 1
        if nb_doublons_reg:
            _log_qa06p3.warning(
                f"[QA_06 P3] {nb_doublons_reg} doublon(s) de régularisation archivé(s) "
                f"avant création de l'index UNIQUE"
            )

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_reg_loc_annee
            ON regularisations_charges(id_locataire, annee)
            WHERE archive = 0
        """)
        _log_qa06p3.info("[QA_06 P3] Index UNIQUE idx_unique_reg_loc_annee créé.")
    except Exception as _e_qa06p3:
        import logging as _log_qa06p3e
        _log_qa06p3e.warning(f"Migration QA_06 P3 index UNIQUE reg loc/annee : {_e_qa06p3}")






























    import logging as _log_fk_p3


    try:
        # PRAGMA foreign_key_list columns : (id, seq, table, from, to, on_update, on_delete, match)
        _fk_list_baux = conn.execute("PRAGMA foreign_key_list(baux)").fetchall()
        _has_fk_id_locataire = any(
            (row[3] == 'id_locataire' and row[2] == 'locataires')
            for row in _fk_list_baux
        )
        if not _has_fk_id_locataire:
            _orphelins_baux_rows = conn.execute("""
                SELECT id_bail, id_locataire FROM baux
                WHERE id_locataire NOT IN (SELECT id_locataire FROM locataires)
            """).fetchall()
            if _orphelins_baux_rows:

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS _orphelins_baux_fk_p3 (
                        id_bail       INTEGER,
                        id_locataire  TEXT,
                        detecte_le    TEXT DEFAULT (datetime('now', 'localtime'))
                    )
                """)
                _nb_new_orph_baux = 0
                for _o in _orphelins_baux_rows:
                    _deja = conn.execute(
                        "SELECT 1 FROM _orphelins_baux_fk_p3 WHERE id_bail = ?",
                        (_o[0],)
                    ).fetchone()
                    if not _deja:
                        conn.execute(
                            "INSERT INTO _orphelins_baux_fk_p3 "
                            "(id_bail, id_locataire) VALUES (?, ?)",
                            (_o[0], _o[1])
                        )
                        _nb_new_orph_baux += 1
                _log_fk_p3.warning(
                    "[FK P3 baux] %d bail(s) orphelin(s) detecte(s) "
                    "(%d nouvellement journalise(s) dans _orphelins_baux_fk_p3). "
                    "Migration FK differee : resolvez les orphelins manuellement, "
                    "la migration se relancera automatiquement au prochain demarrage.",
                    len(_orphelins_baux_rows), _nb_new_orph_baux
                )
            else:

                _pragma_baux_fk = conn.execute("PRAGMA table_info(baux)").fetchall()
                _col_map_baux_fk = {r[1]: r for r in _pragma_baux_fk}
                _col_names_baux_fk = [r[1] for r in _pragma_baux_fk]
                _base_cols_baux_fk = [
                    'id_bail', 'id_locataire', 'version', 'type_bail', 'statut',
                    'date_generation', 'date_signature', 'date_debut', 'date_fin',
                    'notes', 'chemin_fichier', 'genere_app',
                ]
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS baux_fk_p3_new (
                        id_bail         INTEGER PRIMARY KEY AUTOINCREMENT,
                        id_locataire    TEXT NOT NULL REFERENCES locataires(id_locataire),
                        version         INTEGER NOT NULL DEFAULT 1,
                        type_bail       TEXT DEFAULT 'Nouveau',
                        statut          TEXT DEFAULT 'Brouillon',
                        date_generation TEXT DEFAULT '',
                        date_signature  TEXT DEFAULT '',
                        date_debut      TEXT DEFAULT '',
                        date_fin        TEXT DEFAULT '',
                        notes           TEXT DEFAULT '',
                        chemin_fichier  TEXT DEFAULT '',
                        genere_app      INTEGER DEFAULT 1,
                        CHECK(date_fin = '' OR date_debut = '' OR date_fin > date_debut)
                    )
                """)
                _transfert_baux_fk = [
                    c for c in _base_cols_baux_fk if c in _col_names_baux_fk
                ]
                _tj_baux_fk = ", ".join(_transfert_baux_fk)
                conn.execute(
                    f"INSERT OR IGNORE INTO baux_fk_p3_new ({_tj_baux_fk}) "
                    f"SELECT {_tj_baux_fk} FROM baux"
                )
                _extra_cols_baux_fk = [
                    c for c in _col_names_baux_fk if c not in _base_cols_baux_fk
                ]
                for _ec in _extra_cols_baux_fk:
                    _ci = _col_map_baux_fk[_ec]
                    _ct = _ci[2] or 'TEXT'
                    _df = _ci[4]
                    try:
                        if _df is not None:
                            conn.execute(
                                f"ALTER TABLE baux_fk_p3_new "
                                f"ADD COLUMN {_ec} {_ct} DEFAULT {_df}"
                            )
                        else:
                            conn.execute(
                                f"ALTER TABLE baux_fk_p3_new "
                                f"ADD COLUMN {_ec} {_ct}"
                            )
                    except Exception:
                        pass
                    try:
                        conn.execute(f"""
                            UPDATE baux_fk_p3_new SET {_ec} = (
                                SELECT o.{_ec} FROM baux o
                                WHERE o.id_bail = baux_fk_p3_new.id_bail
                            )
                        """)
                    except Exception:
                        pass
                conn.execute("DROP TABLE baux")
                conn.execute("ALTER TABLE baux_fk_p3_new RENAME TO baux")
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_baux_locataire ON baux(id_locataire)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_baux_statut ON baux(statut)"
                )
                _log_fk_p3.info(
                    "[FK P3 baux] Table baux recreee avec "
                    "REFERENCES locataires(id_locataire)."
                )
    except Exception as _e_fk_baux:
        _log_fk_p3.warning(f"Migration FK P3 baux : {_e_fk_baux}")






    try:
        _orphelins_dep_rows = conn.execute("""
            SELECT id_depense, id_societe FROM depenses
            WHERE id_societe IS NOT NULL
              AND id_societe != ''
              AND id_societe NOT IN (SELECT id_societe FROM societes)
        """).fetchall()
        if _orphelins_dep_rows:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS _orphelins_depenses_fk_p3 (
                    id_depense   TEXT,
                    id_societe   TEXT,
                    detecte_le   TEXT DEFAULT (datetime('now', 'localtime'))
                )
            """)
            _nb_new_orph_dep = 0
            for _o in _orphelins_dep_rows:
                _deja = conn.execute(
                    "SELECT 1 FROM _orphelins_depenses_fk_p3 WHERE id_depense = ?",
                    (_o[0],)
                ).fetchone()
                if not _deja:
                    conn.execute(
                        "INSERT INTO _orphelins_depenses_fk_p3 "
                        "(id_depense, id_societe) VALUES (?, ?)",
                        (_o[0], _o[1])
                    )
                    _nb_new_orph_dep += 1
            _log_fk_p3.warning(
                "[FK P3 depenses] %d depense(s) orpheline(s) detectee(s) "
                "(%d nouvellement journalise(s) dans _orphelins_depenses_fk_p3). "
                "Les triggers d'integrite refusent desormais tout nouvel "
                "INSERT/UPDATE orphelin ; les lignes preexistantes sont "
                "preservees et referencees dans la table de trace pour "
                "resolution manuelle.",
                len(_orphelins_dep_rows), _nb_new_orph_dep
            )
    except Exception as _e_fk_dep:
        _log_fk_p3.warning(f"Migration FK P3 depenses : {_e_fk_dep}")









    try:
        import logging as _log_r07
        _cols_param = [r[1] for r in conn.execute("PRAGMA table_info(parametres)").fetchall()]
        if 'id_societe' in _cols_param:
            _lignes_auto_q = conn.execute(
                "SELECT rowid, valeur FROM parametres WHERE cle = 'auto_quittance_email'"
            ).fetchall()
            for _rowid, _valeur in _lignes_auto_q:
                if _valeur in ('automatique', 'preparer'):
                    continue
                _nouvelle_valeur = 'automatique' if _valeur == '1' else 'preparer'
                conn.execute(
                    "UPDATE parametres SET valeur = ? WHERE rowid = ?",
                    (_nouvelle_valeur, _rowid)
                )
            if _lignes_auto_q:
                _log_r07.info(
                    "[Mission R07] Sémantique auto_quittance_email migrée "
                    "('0'/'1' → 'preparer'/'automatique') sur %d ligne(s).",
                    len(_lignes_auto_q)
                )
    except Exception as _e_r07:
        import logging as _log_r07e
        _log_r07e.warning(f"Migration R07 auto_quittance_email : {_e_r07}")








    try:
        import logging as _log_r05
        _ja_cols = [r[1] for r in conn.execute("PRAGMA table_info(journal_audit)").fetchall()]
        if 'est_automatique' not in _ja_cols:
            conn.execute("ALTER TABLE journal_audit ADD COLUMN est_automatique INTEGER NOT NULL DEFAULT 0")
        if 'id_societe' not in _ja_cols:
            conn.execute("ALTER TABLE journal_audit ADD COLUMN id_societe TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_auto ON journal_audit(est_automatique, id_societe)")
    except Exception as _e_r05:
        import logging as _log_r05e
        _log_r05e.warning(f"Migration R05 journal_audit auto : {_e_r05}")








    try:
        import logging as _log_r20
        _vg_cols = [r[1] for r in conn.execute("PRAGMA table_info(versements_gestionnaire)").fetchall()]
        if 'motif_ecart' not in _vg_cols:
            conn.execute("ALTER TABLE versements_gestionnaire ADD COLUMN motif_ecart TEXT DEFAULT ''")
    except Exception as _e_r20:
        import logging as _log_r20e
        _log_r20e.warning(f"Migration R20 versements_gestionnaire.motif_ecart : {_e_r20}")












    try:
        import logging as _log_l14
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reintegrations_provisions_copro (
                id_reintegration INTEGER PRIMARY KEY AUTOINCREMENT,
                id_societe       TEXT NOT NULL REFERENCES societes(id_societe),
                annee            INTEGER NOT NULL,
                montant          INTEGER NOT NULL DEFAULT 0,
                detail_calcul    TEXT DEFAULT '',
                notes            TEXT DEFAULT '',
                date_saisie      TEXT DEFAULT '',
                archive          INTEGER DEFAULT 0,
                date_archive     TEXT DEFAULT ''
            )
        """)
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_reint_copro_societe_annee "
            "ON reintegrations_provisions_copro(id_societe, annee) "
            "WHERE COALESCE(archive,0)=0"
        )
    except Exception as _e_l14:
        import logging as _log_l14e
        _log_l14e.warning(
            "Migration Lot 2072 ligne 14 (reintegrations_provisions_copro) "
            f"échouée : {_e_l14}"
        )











    try:
        import logging as _log_r39c
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reliquats_39c_initial (
                id_societe       TEXT PRIMARY KEY REFERENCES societes(id_societe),
                annee_reference  INTEGER NOT NULL,
                montant_centimes INTEGER NOT NULL DEFAULT 0 CHECK(montant_centimes >= 0),
                note             TEXT DEFAULT '',
                date_saisie      TEXT
            )
        """)
    except Exception as _e_r39c:
        import logging as _log_r39ce
        _log_r39ce.warning(
            "Migration reliquat 39 C (reliquats_39c_initial) échouée : "
            f"{_e_r39c}"
        )

def _migrer_fts5_documents(conn):
    """Documentation retirée de la version publique."""
    import logging as _log




    old_sql = conn.execute(
        "SELECT sql FROM sqlite_master "
        "WHERE type='table' AND name='documents_fts'"
    ).fetchone()
    if old_sql and old_sql[0] and "content='documents'" in old_sql[0]:
        _log.info(
            "Migration FTS5 : ancienne version (external content) détectée, "
            "drop + recréation en mode contentful."
        )
        conn.execute("DROP TRIGGER IF EXISTS documents_fts_ai")
        conn.execute("DROP TRIGGER IF EXISTS documents_fts_ad")
        conn.execute("DROP TRIGGER IF EXISTS documents_fts_au")
        conn.execute("DROP TABLE IF EXISTS documents_fts")



    for trig_name in ("documents_fts_ai", "documents_fts_ad", "documents_fts_au"):
        trig = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?",
            (trig_name,)
        ).fetchone()
        if trig and trig[0] and "'delete'" in trig[0]:
            conn.execute(f"DROP TRIGGER IF EXISTS {trig_name}")


    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
            id_document UNINDEXED,
            nom_fichier,
            type_document,
            ocr_texte_integral
        )
    """)


    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_fts_ai
        AFTER INSERT ON documents BEGIN
            INSERT INTO documents_fts(rowid, id_document, nom_fichier,
                                       type_document, ocr_texte_integral)
            VALUES (new.rowid, new.id_document, new.nom_fichier,
                    new.type_document, new.ocr_texte_integral);
        END
    """)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_fts_ad
        AFTER DELETE ON documents BEGIN
            DELETE FROM documents_fts WHERE rowid = old.rowid;
        END
    """)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS documents_fts_au
        AFTER UPDATE ON documents BEGIN
            DELETE FROM documents_fts WHERE rowid = old.rowid;
            INSERT INTO documents_fts(rowid, id_document, nom_fichier,
                                       type_document, ocr_texte_integral)
            VALUES (new.rowid, new.id_document, new.nom_fichier,
                    new.type_document, new.ocr_texte_integral);
        END
    """)



    nb_fts = conn.execute(
        "SELECT COUNT(*) FROM documents_fts"
    ).fetchone()[0]
    nb_docs = conn.execute(
        "SELECT COUNT(*) FROM documents"
    ).fetchone()[0]
    if nb_fts == 0 and nb_docs > 0:
        conn.execute("""
            INSERT INTO documents_fts(rowid, id_document, nom_fichier,
                                       type_document, ocr_texte_integral)
            SELECT rowid, id_document, nom_fichier,
                   type_document, COALESCE(ocr_texte_integral, '')
            FROM documents
        """)
        _log.info(
            "Migration FTS5 : index populé initialement "
            f"({nb_docs} document(s) ré-indexé(s))."
        )


def _migrate_to_centimes(conn):
    """Documentation retirée de la version publique."""
    import logging as _log_cents


    flag = conn.execute(
        "SELECT valeur FROM parametres WHERE cle = 'migration_centimes_done'"
    ).fetchone()
    if flag and flag[0] == '1':
        return

    _log_cents.info("Migration P2_04 : conversion euros → centimes en cours…")


    colonnes_monetaires = [

        ("societes", "capital_social"),
        ("societes", "valeur_nominale_part"),

        ("biens", "loyer_hc_base"),
        ("biens", "charges_base"),
        ("biens", "valeur_achat"),
        ("biens", "taxe_fonciere"),
        ("biens", "assurance_annuelle"),
        ("biens", "interet_emprunt"),
        ("biens", "valeur_terrain"),
        ("biens", "valeur_bati"),
        ("biens", "valeur_mobilier"),
        ("biens", "loyer_reference"),
        ("biens", "loyer_reference_majore"),
        ("biens", "complement_loyer"),
        ("biens", "gli_prime_annuelle"),

        ("travaux", "montant_ht"),
        ("travaux", "montant_ttc"),

        ("regularisations_charges", "charges_appelees"),
        ("regularisations_charges", "charges_reelles"),
        ("regularisations_charges", "ecart"),

        ("locataires", "loyer_hc_bail"),
        ("locataires", "charges_bail"),
        ("locataires", "depot_garantie"),
        ("locataires", "loyer_hc_indexe"),
        ("locataires", "solde_report"),
        ("locataires", "charges_actuelles"),

        ("flux_financiers", "loyer_hc_appele"),
        ("flux_financiers", "charges_appelees"),
        ("flux_financiers", "total_appele"),
        ("flux_financiers", "total_encaisse_reel"),
        ("flux_financiers", "solde_comptable"),

        ("restitutions_dg", "depot_initial"),
        ("restitutions_dg", "retenue_loyers"),
        ("restitutions_dg", "retenue_degradations"),
        ("restitutions_dg", "retenue_nettoyage"),
        ("restitutions_dg", "retenue_autres"),
        ("restitutions_dg", "montant_restitue"),
        ("restitutions_dg", "montant_dg"),
        ("restitutions_dg", "deductions"),
        ("restitutions_dg", "penalite_retard"),

        ("releve_bancaire", "montant"),

        ("depenses", "montant"),

        ("sinistres", "montant_estime"),
        ("sinistres", "montant_indemnise"),

        ("amortissements", "valeur_origine"),
        ("amortissements", "cumul_amorti"),

        ("contentieux", "montant_initial"),
        ("contentieux", "montant_actuel"),

        ("actions_contentieux", "montant_recouvre"),

        ("entretien_bien", "cout_estime"),

        ("historique_revisions", "ancien_loyer"),
        ("historique_revisions", "nouveau_loyer"),
        ("historique_revisions", "loyer_max_legal"),

        ("flux_paiements_details", "montant_paye"),

        ("historique_occupation", "loyer_initial"),

        ("baux", "loyer_hc_bail"),
        ("baux", "charges_bail"),
        ("baux", "depot_garantie_bail"),
    ]

    nb_total = 0
    for table, col in colonnes_monetaires:
        try:

            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            if col not in cols:
                continue

            result = conn.execute(
                f"UPDATE {table} SET {col} = CAST(ROUND({col} * 100) AS INTEGER) "
                f"WHERE {col} != 0 AND {col} IS NOT NULL"
            )
            nb = result.rowcount
            if nb > 0:
                _log_cents.info(f"  {table}.{col} : {nb} ligne(s) convertie(s)")
                nb_total += nb
        except Exception as e:
            _log_cents.warning(f"  Erreur migration {table}.{col} : {e}")


    conn.execute(
        "INSERT OR REPLACE INTO parametres (cle, valeur) VALUES ('migration_centimes_done', '1')"
    )
    _log_cents.info(f"Migration P2_04 terminée : {nb_total} valeur(s) convertie(s) en centimes.")


def _fix_locataires_centimes(conn):
    """Documentation retirée de la version publique."""
    import logging


    flag = conn.execute(
        "SELECT valeur FROM parametres WHERE cle = 'migration_centimes_locataires_fix'"
    ).fetchone()
    if flag and flag[0] == '1':
        return

    logging.info("Correction P2_04 : migration centimes sur table locataires en cours…")


    conn.execute("DROP TRIGGER IF EXISTS trg_check_bail_chevauchement")
    conn.execute("DROP TRIGGER IF EXISTS trg_check_bail_chevauchement_update")


    conn.execute("""CREATE TRIGGER IF NOT EXISTS trg_check_bail_chevauchement
       BEFORE INSERT ON locataires
       WHEN NEW.statut_locataire = 'Actif' AND NEW.id_bien_affecte != ''
       BEGIN
           SELECT CASE
               WHEN EXISTS (
                   SELECT 1 FROM locataires
                   WHERE id_bien_affecte = NEW.id_bien_affecte
                     AND statut_locataire = 'Actif'
                     AND id_locataire != NEW.id_locataire
                     AND date_entree_bail < COALESCE(NEW.date_expiration_bail, '9999-12-31')
                     AND COALESCE(date_expiration_bail, '9999-12-31') > NEW.date_entree_bail
               )
               THEN RAISE(ABORT, 'CHEVAUCHEMENT: un locataire actif occupe déjà ce bien sur cette période')
           END;
       END""")
    conn.execute("""CREATE TRIGGER IF NOT EXISTS trg_check_bail_chevauchement_update
       BEFORE UPDATE ON locataires
       WHEN NEW.statut_locataire = 'Actif' AND NEW.id_bien_affecte != ''
       BEGIN
           SELECT CASE
               WHEN EXISTS (
                   SELECT 1 FROM locataires
                   WHERE id_bien_affecte = NEW.id_bien_affecte
                     AND statut_locataire = 'Actif'
                     AND id_locataire != NEW.id_locataire
                     AND date_entree_bail < COALESCE(NEW.date_expiration_bail, '9999-12-31')
                     AND COALESCE(date_expiration_bail, '9999-12-31') > NEW.date_entree_bail
               )
               THEN RAISE(ABORT, 'CHEVAUCHEMENT: un locataire actif occupe déjà ce bien sur cette période')
           END;
       END""")


    colonnes = [
        'loyer_hc_bail',
        'charges_bail',
        'depot_garantie',
        'loyer_hc_indexe',
        'solde_report',
        'charges_actuelles',
    ]
    nb_total = 0
    for col in colonnes:
        try:
            result = conn.execute(
                f"UPDATE locataires SET {col} = CAST(ROUND({col} * 100) AS INTEGER) "
                f"WHERE {col} != 0 AND {col} IS NOT NULL"
            )
            nb = result.rowcount
            if nb > 0:
                logging.info(f"  locataires.{col} : {nb} ligne(s) convertie(s)")
                nb_total += nb
        except Exception as e:
            logging.warning(f"  Erreur conversion locataires.{col} : {e}")


    conn.execute(
        "INSERT OR REPLACE INTO parametres (cle, valeur) "
        "VALUES ('migration_centimes_locataires_fix', '1')"
    )
    conn.commit()
    logging.info(f"Correction P2_04 locataires terminée : {nb_total} valeur(s) convertie(s).")


def _fix_trigger_chevauchement_null(conn):
    """Documentation retirée de la version publique."""
    import logging


    flag = conn.execute(
        "SELECT valeur FROM parametres WHERE cle = 'migration_trigger_chevauchement_null_fix'"
    ).fetchone()
    if flag and flag[0] == '1':
        return

    logging.info("Correction FAIL-001 : recréation des triggers chevauchement avec COALESCE…")


    conn.execute("DROP TRIGGER IF EXISTS trg_check_bail_chevauchement")
    conn.execute("DROP TRIGGER IF EXISTS trg_check_bail_chevauchement_update")


    conn.execute("""CREATE TRIGGER IF NOT EXISTS trg_check_bail_chevauchement
       BEFORE INSERT ON locataires
       WHEN NEW.statut_locataire = 'Actif' AND NEW.id_bien_affecte != ''
       BEGIN
           SELECT CASE
               WHEN EXISTS (
                   SELECT 1 FROM locataires
                   WHERE id_bien_affecte = NEW.id_bien_affecte
                     AND statut_locataire = 'Actif'
                     AND id_locataire != NEW.id_locataire
                     AND date_entree_bail < COALESCE(NEW.date_expiration_bail, '9999-12-31')
                     AND COALESCE(date_expiration_bail, '9999-12-31') > NEW.date_entree_bail
               )
               THEN RAISE(ABORT, 'CHEVAUCHEMENT: un locataire actif occupe déjà ce bien sur cette période')
           END;
       END""")


    conn.execute("""CREATE TRIGGER IF NOT EXISTS trg_check_bail_chevauchement_update
       BEFORE UPDATE ON locataires
       WHEN NEW.statut_locataire = 'Actif' AND NEW.id_bien_affecte != ''
       BEGIN
           SELECT CASE
               WHEN EXISTS (
                   SELECT 1 FROM locataires
                   WHERE id_bien_affecte = NEW.id_bien_affecte
                     AND statut_locataire = 'Actif'
                     AND id_locataire != NEW.id_locataire
                     AND date_entree_bail < COALESCE(NEW.date_expiration_bail, '9999-12-31')
                     AND COALESCE(date_expiration_bail, '9999-12-31') > NEW.date_entree_bail
               )
               THEN RAISE(ABORT, 'CHEVAUCHEMENT: un locataire actif occupe déjà ce bien sur cette période')
           END;
       END""")


    conn.execute(
        "INSERT OR REPLACE INTO parametres (cle, valeur) "
        "VALUES ('migration_trigger_chevauchement_null_fix', '1')"
    )
    conn.commit()
    logging.info("Correction FAIL-001 : triggers chevauchement recréés avec COALESCE.")


def _normaliser_formes_juridiques(conn):
    """Documentation retirée de la version publique."""
    import logging as _log
    normalisations = [

        ("UPDATE societes SET forme_juridique = 'SCI' "
         "WHERE UPPER(TRIM(REPLACE(forme_juridique, '.', ''))) = 'SCI' "
         "AND forme_juridique != 'SCI'"),

        ("UPDATE societes SET forme_juridique = 'SARL' "
         "WHERE UPPER(TRIM(REPLACE(forme_juridique, '.', ''))) = 'SARL' "
         "AND forme_juridique != 'SARL'"),

        ("UPDATE societes SET forme_juridique = 'SAS' "
         "WHERE UPPER(TRIM(REPLACE(forme_juridique, '.', ''))) = 'SAS' "
         "AND forme_juridique != 'SAS'"),

        ("UPDATE societes SET forme_juridique = 'EURL' "
         "WHERE UPPER(TRIM(REPLACE(forme_juridique, '.', ''))) = 'EURL' "
         "AND forme_juridique != 'EURL'"),
    ]
    total = 0
    for sql in normalisations:
        try:
            cur = conn.execute(sql)
            total += cur.rowcount
        except Exception as e:
            _log.warning(f"P1_11 normalisation forme_juridique : {e}")
    if total:
        _log.info(f"P1_11 : {total} forme(s) juridique(s) normalisée(s).")


def _seed_parametres_gemma(conn):
    """Documentation retirée de la version publique."""
    defauts = [

        ('gemma_actif',                     '0'),
        ('gemma_modele_actif',              'e2b'),
        ('gemma_port',                      '8081'),

        ('gemma_runtime',                   'auto'),
        ('gemma_detection_auto_modele',     '1'),

        ('gemma_import_few_shot_actif',     '1'),
        ('gemma_import_few_shot_n_max',     '3'),


        ('gemma_modele_selectionne',        'qwen3-vl:4b-instruct'),
    ]
    try:
        for cle, valeur in defauts:
            conn.execute(
                "INSERT OR IGNORE INTO parametres (cle, valeur) VALUES (?, ?)",
                (cle, valeur),
            )






    except Exception as exc:  # noqa: BLE001
        import logging as _log
        _log.warning("_seed_parametres_gemma : %s", exc)


def _retro_remplir_gemma_corrections_contexte(conn):
    """Documentation retirée de la version publique."""

    row = conn.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type='table' AND name='gemma_corrections_historique'"
    ).fetchone()
    if not row:
        return


    cols = [r[1] for r in conn.execute(
        "PRAGMA table_info(gemma_corrections_historique)"
    ).fetchall()]
    if 'contexte' not in cols:
        return

    conn.execute(
        """
        UPDATE gemma_corrections_historique
        SET contexte = 'regularisation_syndic'
        WHERE contexte IS NULL OR TRIM(contexte) = ''
        """
    )


def _seed_documents_obligatoires(conn):
    """Documentation retirée de la version publique."""
    regles = [


        ('habitation_nu', 'diagnostic_dpe',          120,  1, 'DPE : validité 10 ans'),
        ('habitation_nu', 'diagnostic_plomb',        None, 1, 'CREP plomb obligatoire si construction < 1949'),
        ('habitation_nu', 'diagnostic_amiante',      None, 1, 'DTA amiante obligatoire si construction < 1997'),
        ('habitation_nu', 'diagnostic_electricite',  72,   1, 'Diagnostic électricité 6 ans, obligatoire si installation > 15 ans'),
        ('habitation_nu', 'diagnostic_gaz',          72,   1, 'Diagnostic gaz 6 ans, obligatoire si installation > 15 ans'),
        ('habitation_nu', 'diagnostic_surface',      None, 1, 'Mesurage loi Boutin (surface habitable) obligatoire en location'),
        ('habitation_nu', 'diagnostic_erp',          6,    1, 'État des risques et pollutions (ERP) : validité 6 mois'),
        ('habitation_nu', 'assurance_pno',           12,   1, 'Assurance PNO (Propriétaire Non Occupant) : annuelle'),

        ('habitation_meuble', 'diagnostic_dpe',      120,  1, 'DPE : validité 10 ans'),
        ('habitation_meuble', 'diagnostic_erp',      6,    1, 'ERP : validité 6 mois'),
        ('habitation_meuble', 'assurance_pno',       12,   1, 'Assurance PNO annuelle'),
        ('habitation_meuble', 'inventaire_meuble',   None, 1, 'Inventaire du mobilier obligatoire pour location meublée (LMNP/LMP)'),
        ('habitation_meuble', 'diagnostic_surface',  None, 1, 'Mesurage surface habitable'),

        ('commercial', 'diagnostic_dpe',             120,  1, 'DPE tertiaire : validité 10 ans'),
        ('commercial', 'rapport_technique_amiante',  None, 1, 'Rapport technique amiante pour locaux commerciaux'),
        ('commercial', 'diagnostic_erp',             6,    1, 'ERP applicable aux locaux commerciaux'),
        ('commercial', 'assurance_pno',              12,   1, 'Assurance PNO annuelle'),
        ('commercial', 'declaration_tva',            12,   0, 'CA12 annuelle pour société assujettie TVA — conditionnel'),

        ('professionnel', 'diagnostic_dpe',          120,  1, 'DPE : validité 10 ans'),
        ('professionnel', 'assurance_pno',           12,   1, 'Assurance PNO annuelle'),
    ]
    try:
        for usage, typ_doc, duree, oblig, commentaire in regles:

            row = conn.execute(
                "SELECT COUNT(*) FROM documents_obligatoires_par_usage "
                "WHERE usage_bien = ? AND type_document = ?",
                (usage, typ_doc),
            ).fetchone()
            if row and row[0] > 0:
                continue
            conn.execute(
                "INSERT INTO documents_obligatoires_par_usage "
                "(usage_bien, type_document, duree_validite_mois, obligatoire, commentaire) "
                "VALUES (?, ?, ?, ?, ?)",
                (usage, typ_doc, duree, oblig, commentaire),
            )
    except Exception as exc:  # noqa: BLE001
        import logging as _log
        _log.warning("_seed_documents_obligatoires : %s", exc)


def _seed_categories_comptables(conn):
    """Documentation retirée de la version publique."""
    categories = [

        ('LOY_ENC',         'Loyer encaisse',                'entrant',  0, 10),
        ('PROV_CHARGES',    'Provision sur charges',         'entrant',  1, 20),
        ('REGUL_CHARGES',   'Regularisation de charges',     'mixte',    1, 30),
        ('AF_SYNDIC',       'Appel de fonds syndic',         'sortant',  0, 40),
        ('TRAVAUX',         'Travaux et entretien',          'sortant',  0, 50),
        ('ASSURANCE',       'Assurance bien / PNO',          'sortant',  0, 60),
        ('TF',              'Taxe fonciere',                 'sortant',  0, 70),
        ('FRAIS_GESTION',   'Honoraires gestionnaire',       'sortant',  0, 80),
        ('FRAIS_BANC',      'Frais bancaires',               'sortant',  0, 90),
        ('AUTRE_RECUP',     'Autre charge recuperable',      'sortant',  1, 100),
        ('AUTRE_NON_RECUP', 'Autre charge non recuperable',  'sortant',  0, 110),
    ]
    try:
        for code, libelle, sens, recup, ordre in categories:
            conn.execute(
                "INSERT OR IGNORE INTO categories_comptables "
                "(code, libelle, sens, recuperable_default, ordre_affichage, actif, notes) "
                "VALUES (?, ?, ?, ?, ?, 1, '')",
                (code, libelle, sens, recup, ordre),
            )
    except Exception as exc:  # noqa: BLE001
        import logging as _log
        _log.warning("_seed_categories_comptables : %s", exc)


def _seed_indices(conn):
    """Documentation retirée de la version publique."""
    if conn.execute("SELECT COUNT(*) FROM indices_irl").fetchone()[0] > 0:
        return
    indices = [




        ("IRL-T1-2022","IRL","T1",2022,133.93,2.48),
        ("IRL-T2-2022","IRL","T2",2022,135.84,3.60),
        ("IRL-T3-2022","IRL","T3",2022,136.27,3.49),
        ("IRL-T4-2022","IRL","T4",2022,137.26,3.50),
        ("IRL-T1-2023","IRL","T1",2023,138.61,3.49),
        ("IRL-T2-2023","IRL","T2",2023,140.59,3.50),
        ("IRL-T3-2023","IRL","T3",2023,141.03,3.49),
        ("IRL-T4-2023","IRL","T4",2023,142.06,3.50),
        ("IRL-T1-2024","IRL","T1",2024,143.46,3.50),
        ("IRL-T2-2024","IRL","T2",2024,145.17,3.26),
        ("IRL-T3-2024","IRL","T3",2024,144.51,2.47),
        ("IRL-T4-2024","IRL","T4",2024,144.64,1.82),
        ("IRL-T1-2025","IRL","T1",2025,145.47,1.40),
        ("IRL-T2-2025","IRL","T2",2025,146.68,1.04),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO indices_irl VALUES (?,?,?,?,?,?)", indices)
    conn.commit()




def verifier_integrite_referentielle():
    """Documentation retirée de la version publique."""
    problemes = []


    orphelins_flux = core.fetchall("""
        SELECT id_transaction, id_locataire FROM flux_financiers
        WHERE id_locataire NOT IN (SELECT id_locataire FROM locataires)
    """)
    if orphelins_flux:
        problemes.append(f"{len(orphelins_flux)} flux référencent des locataires inexistants")


    orphelins_dep = core.fetchall("""
        SELECT id_depense FROM depenses
        WHERE id_bien != '' AND id_bien NOT IN (SELECT id_bien FROM biens)
    """)
    if orphelins_dep:
        problemes.append(f"{len(orphelins_dep)} dépenses référencent des biens inexistants")

    return problemes


def _fix_rapprochement_montants_x100(conn):
    """Documentation retirée de la version publique."""
    import logging as _log


    flag = conn.execute(
        "SELECT valeur FROM parametres WHERE cle = 'fix_rapprochement_montants_x100'"
    ).fetchone()
    if flag:
        return

    nb_dep = 0
    nb_pmt = 0


    try:
        rows_dep = conn.execute("""
            SELECT d.id_depense, d.montant AS dep_montant, ABS(rb.montant) AS rb_montant
            FROM depenses d
            JOIN releve_bancaire rb ON rb.id_ligne = d.id_ligne_bancaire
            WHERE d.id_ligne_bancaire != ''
              AND d.rapproche = 1
              AND d.montant = ABS(rb.montant) * 100
        """).fetchall()

        for r in rows_dep:
            conn.execute(
                "UPDATE depenses SET montant = montant / 100 WHERE id_depense = ?",
                (r['id_depense'],)
            )
            _log.info(
                f"[P3_fix] Dépense {r['id_depense']} corrigée : "
                f"{r['dep_montant']} → {r['dep_montant'] // 100} centimes"
            )
            nb_dep += 1
    except Exception as e:
        _log.warning(f"[P3_fix] Erreur correction dépenses ×100 : {e}")


    try:
        rows_pmt = conn.execute("""
            SELECT pd.id, pd.montant_paye, ABS(rb.montant) AS rb_montant
            FROM flux_paiements_details pd
            JOIN releve_bancaire rb ON pd.reference_paiement LIKE '%#' || rb.id_ligne
            WHERE pd.montant_paye = ABS(rb.montant) * 100
        """).fetchall()

        for r in rows_pmt:
            conn.execute(
                "UPDATE flux_paiements_details SET montant_paye = montant_paye / 100 WHERE id = ?",
                (r['id'],)
            )
            _log.info(
                f"[P3_fix] Paiement détaillé {r['id']} corrigé : "
                f"{r['montant_paye']} → {r['montant_paye'] // 100} centimes"
            )
            nb_pmt += 1
    except Exception as e:
        _log.warning(f"[P3_fix] Erreur correction paiements ×100 : {e}")


    conn.execute(
        "INSERT OR REPLACE INTO parametres (cle, valeur) "
        "VALUES ('fix_rapprochement_montants_x100', '1')"
    )
    conn.commit()
    _log.info(
        f"[P3_fix] Correction rapprochement ×100 terminée : "
        f"{nb_dep} dépense(s), {nb_pmt} paiement(s) corrigé(s)."
    )















def _seed_reserve_dec055_ormaie(conn):
    """Documentation retirée de la version publique."""
    conn.execute("""
        UPDATE biens SET reserve_pilotage = 'cycle_locatif_non_prouve'
        WHERE id_bien IN ('B-reserve-a', 'B-reserve-b')
          AND COALESCE(reserve_pilotage, '') = ''
    """)


def _fusion_contrat_syndic_doublon(conn):
    """Documentation retirée de la version publique."""
    import logging as _log
    cur = conn.execute(
        "UPDATE documents SET type_document = 'Contrat de syndic' "
        "WHERE type_document = 'Contrat syndic'"
    )
    if cur.rowcount:
        _log.info(
            f"Lot A5 : {cur.rowcount} document(s) 'Contrat syndic' "
            "fusionné(s) vers 'Contrat de syndic'."
        )


def _migration_modele_defaut_qwen_instruct(conn):
    """Documentation retirée de la version publique."""
    conn.execute(
        "UPDATE parametres "
        "SET valeur = 'qwen3-vl:4b-instruct' "
        "WHERE cle = 'gemma_modele_selectionne' "
        "  AND valeur IN ('auto', 'maternion/qianfan-ocr:4b')"
    )


def _migrer_soumissions_paiement(conn):
    """Documentation retirée de la version publique."""
    conn.execute("""CREATE TABLE IF NOT EXISTS soumissions_paiement (
        jeton TEXT PRIMARY KEY NOT NULL,
        contenu TEXT NOT NULL,
        statut TEXT NOT NULL,
        trop_percu_cents INTEGER NOT NULL,
        enregistre_le TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")


def _migrer_soumissions_revision(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS soumissions_revision (
        jeton TEXT PRIMARY KEY NOT NULL,
        contenu TEXT NOT NULL,
        id_revision INTEGER NOT NULL,
        enregistre_le TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")


def _migrer_piece_principale_depense(conn):
    """Documentation retirée de la version publique."""
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
    if 'id_document_principal' not in colonnes:
        conn.execute('ALTER TABLE depenses ADD COLUMN id_document_principal TEXT '
                     'REFERENCES documents(id_document) ON UPDATE CASCADE ON DELETE RESTRICT')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_depense_piece ON depenses(id_document_principal)')


MIGRATION_ID_CLE_TEOM = '20261024_regularisation_cle_teom'


def _migrer_regularisation_cle_teom(conn):
    """Documentation retirée de la version publique."""
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(regularisations_charges)')}
    if 'cle_teom_pdm' not in colonnes:
        conn.execute('ALTER TABLE regularisations_charges ADD COLUMN cle_teom_pdm INTEGER DEFAULT NULL')


MIGRATION_ID_DEFICITS_IS = '20261026_deficits_is_initial'


def _migrer_deficits_is_initial(conn):
    """Documentation retirée de la version publique."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS deficits_is_initial (
            id_societe          TEXT PRIMARY KEY REFERENCES societes(id_societe),
            exercice_reference  INTEGER NOT NULL,
            montant_centimes    INTEGER NOT NULL CHECK(montant_centimes >= 0),
            origine             TEXT DEFAULT '',
            note                TEXT DEFAULT '',
            date_saisie         TEXT
        )
    """)


from db.revision_irl import (
    migrer_revision_irl, migrer_notification_irl, migrer_series_irl_2025t3_2026t2,
    migrer_corrige_graine_indices_irl,
)
from db.emprunts import migrer_emprunts
from db.travaux_paiement import migrer_travaux_date_paiement
from db.depenses_teom import migrer_depenses_part_teom
from db.depenses_travaux import migrer_depenses_lien_travaux
from db.factures_reparties import migrer_factures_reparties
from db.constats_charges import migrer_constats_charges
from db.biens_prets_gratuits import migrer_biens_prets_gratuits
from db.copro_controle import migrer_copro_controle, migrer_copro_releve_lignes, MIGRATION_ID_RELEVE_LIGNES
from db.registre_cpt import migrer_registre_cpt, migrer_plan_cabinet, migrer_cpt1_plan_anc, MIGRATION_ID_CPT1
from db.point_de_reprise import migrer_point_de_reprise, ID_MIGRATION as ID_MIGRATION_POINT_DE_REPRISE
from db.migration_tva_loyers import migrer_tva_loyers, ID_MIGRATION as ID_MIGRATION_TVA_LOYERS
from db.declarations_deposees import (
    migrer_declarations_deposees, ID_MIGRATION as ID_MIGRATION_DECLARATIONS_DEPOSEES,
)
from db.indexation_commerciale import (
    migrer_contrats_indexation_commerciale, migrer_series_ilc_verifiees, migrer_dates_ilc_t1,
    MIGRATION_DATES_ILC_ID, MIGRATION_PREUVES_COMMERCIALES_ID, migrer_preuves_revision_commerciale,
)
from db.migration_series_indices import migrer_series_indices, ID_MIGRATION as ID_MIGRATION_SERIES_INDICES
from db.migration_indices_loyer import migrer_indices_icc, ID_MIGRATION as ID_MIGRATION_INDICES_ICC
from db.migration_nature_fiscale import migrer_nature_fiscale, ID_MIGRATION as ID_MIGRATION_NATURE_FISCALE
from db.balance_importee import migrer_balance_importee, ID_MIGRATION as ID_MIGRATION_BALANCE_IMPORTEE
from db.ca3_deposees import migrer_tva1a_ca3, ID_MIGRATION as ID_MIGRATION_TVA1A_CA3
from db.ca3_deposees import migrer_suites_s6_ca3_lignes, ID_MIGRATION_LIGNES as ID_MIGRATION_SUITES_S6
from db.avis_taxe_fonciere import migrer_cpt3_avis_taxe_fonciere, ID_MIGRATION as ID_MIGRATION_CPT3_AVIS
from db.faits_cloture import migrer_cpt4a_faits_cloture, ID_MIGRATION as ID_MIGRATION_CPT4A_FAITS
from db.methode_taxe_fonciere import migrer_tfmethode_methode_exercice, ID_MIGRATION as ID_MIGRATION_TFMETHODE
from db.registre_cpt import migrer_cpt4b_journal_clotures, MIGRATION_ID_CPT4B
from db.registre_cpt import migrer_reg1_registre_manquant, MIGRATION_ID_REG1
from db.depenses_rattachement import migrer_cpt6_depenses_rattachement, MIGRATION_ID as ID_MIGRATION_CPT6
from db.tva_omissions import migrer_tva2_omissions, ID_MIGRATION as ID_MIGRATION_TVA2
from db.biens_prets_gratuits import migrer_ir2_prets_gratuits_complements, MIGRATION_ID_IR2
from db.prets_occupants import migrer_prets_occupants, MIGRATION_ID as MIGRATION_ID_PRETS_OCCUPANTS
from db.comptes_miroir import migrer_comptes_miroir, ID_MIGRATION as ID_MIGRATION_CPT8
from db.das2 import migrer_ech2b_das2_depots, ID_MIGRATION as ID_MIGRATION_ECH2B_DAS2
from db.nature_travaux import migrer_ir3_nature_travaux, ID_MIGRATION_IR3
from db.fonds_travaux_copro import migrer_ir1_fonds_travaux, MIGRATION_ID as MIGRATION_ID_IR1
from db.migration_remise_loyer import migrer_remise_loyer, ID_MIGRATION as ID_MIGRATION_CPT2_REMISE
from db.biens_immeubles import migrer_ir4_bien_principal, MIGRATION_ID as MIGRATION_ID_IR4
from db.releves_liasse import migrer_dec5_releves_liasse, ID_MIGRATION as ID_MIGRATION_DEC5_RELEVES
from db.cles_repartition import migrer_ir4b_cles_repartition, MIGRATION_ID as MIGRATION_ID_IR4B
from db.migration_ent_reprise_rattachement import (
    migrer_reprise_rattachement, ID_MIGRATION as ID_MIGRATION_ENT_REPRISE_RATTACHEMENT,
)
from db.migration_fonc1b_communications import (
    migrer_communications_code_document, ID_MIGRATION as ID_MIGRATION_FONC1B_COMMUNICATIONS,
)
from db.migration_fonc1b_biens_baux import (
    migrer_biens_baux, ID_MIGRATION as ID_MIGRATION_FONC1B_BIENS_BAUX,
)
from db.migration_tvaloy_p2_bail import (
    migrer_bail_tva_charges, ID_MIGRATION as ID_MIGRATION_TVALOY_P2_BAIL,
)
from db.migration_tvaloy_v5f_jour_limite import (
    migrer_jour_limite_paiement, ID_MIGRATION as ID_MIGRATION_TVALOY_V5F_JOUR_LIMITE,
)
from db.factures_loyer import migrer_factures_loyer, ID_MIGRATION as ID_MIGRATION_TVALOY_L7F2_FACTURES
from db.migration_tvaloy_l7t1_periodicite_avis import (
    migrer_periodicite_avis, ID_MIGRATION as ID_MIGRATION_TVALOY_L7T1_PERIODICITE_AVIS,
)
from db.migration_tvaloy_l7t2a2_reste_fige import (
    migrer_tva_reste_figee, ID_MIGRATION as ID_MIGRATION_TVALOY_L7T2A2_RESTE_FIGE,
)
from db.migration_tvaloy_l7t1c_adresse_preneur import (
    migrer_adresse_preneur, ID_MIGRATION as ID_MIGRATION_TVALOY_L7T1C_ADRESSE_PRENEUR,
)
from db.migration_preavis_fin_loyer import migrer_fin_loyer, ID_MIGRATION as ID_MIGRATION_PREAVIS_FIN_LOYER
from db.depot_virements import migrer_depot_virements, MIGRATION_ID as ID_MIGRATION_DEPOT_VIREMENTS
from db.indexation_garage import migrer_indexation_garage, ID_MIGRATION as ID_MIGRATION_INDEXATION_GARAGE
from db.regularisation_paiements import (
    migrer_regularisation_paiements, MIGRATION_ID as ID_MIGRATION_REGUL_PAIEMENTS,
)
from db.frais_avances import migrer_frais_avances, MIGRATION_ID as ID_MIGRATION_FRAIS_AVANCES


MIGRATIONS_VERSIONNEES = [

    ('p5_09_adresses_structurees',         _migrer_adresses_structurees,   True),
    ('p5_c1_fts5_documents',               _migrer_fts5_documents,         True),
    ('p2_04_migrate_to_centimes',          _migrate_to_centimes,           False),
    ('p2_04_fix_locataires_centimes',      _fix_locataires_centimes,       False),
    ('fail_001_trigger_chevauchement_null', _fix_trigger_chevauchement_null, False),
    ('p1_11_normaliser_formes_juridiques', _normaliser_formes_juridiques,  False),
    ('p3_fix_rapprochement_x100',          _fix_rapprochement_montants_x100, False),
    ('dec055_reserve_ormaie_phoenix',    _seed_reserve_dec055_ormaie, False),
    ('lot_a5_fusion_contrat_syndic',       _fusion_contrat_syndic_doublon, False),
    ('f1_bascule_defaut_qwen_instruct',    _migration_modele_defaut_qwen_instruct, False),
    ('exp20260912_soumissions_paiement', _migrer_soumissions_paiement, False),
    ('exp20260912_soumissions_revision', _migrer_soumissions_revision, False),
    ('exp20260920_piece_principale_depense', _migrer_piece_principale_depense, False),
    ('20260927_revision_irl_series', migrer_revision_irl, False),
    ('20260927_revision_irl_notification', migrer_notification_irl, False),
    ('20261012_series_irl_2025T3_2026T2', migrer_series_irl_2025t3_2026t2, False),
    ('20261012_corrige_graine_indices_irl', migrer_corrige_graine_indices_irl, False),
    ('20261020_emprunts',                  migrer_emprunts,                False),
    ('20261021_travaux_date_paiement',     migrer_travaux_date_paiement,   False),
    ('20261021_depenses_part_teom',        migrer_depenses_part_teom,      False),
    ('20261022_constats_charges_non_recuperees', migrer_constats_charges,  False),
    ('20261023_biens_prets_gratuits',      migrer_biens_prets_gratuits,    False),
    ('20261024_regularisation_cle_teom',   _migrer_regularisation_cle_teom, False),
    ('20261025_contrats_indexation_commerciale', migrer_contrats_indexation_commerciale, False),
    ('20261025_series_ilc_verifiees',      migrer_series_ilc_verifiees,    False),
    ('20261026_depenses_lien_travaux',     migrer_depenses_lien_travaux,   False),
    (MIGRATION_ID_DEFICITS_IS,            _migrer_deficits_is_initial,    False),


    ('20261027_factures_reparties',        migrer_factures_reparties,      False),
    ('20261028_copro_controle_appels',    migrer_copro_controle,          False),
    ('20261028_c1a_registre_partie_double', migrer_registre_cpt,        False),
    ('20261029_c1c_plan_cabinet',          migrer_plan_cabinet,         False),


    (ID_MIGRATION_POINT_DE_REPRISE,        migrer_point_de_reprise,     False),


    (ID_MIGRATION_TVA_LOYERS,              migrer_tva_loyers,           False),


    (ID_MIGRATION_DECLARATIONS_DEPOSEES,   migrer_declarations_deposees, False),


    (ID_MIGRATION_SERIES_INDICES,          migrer_series_indices,       False),


    (ID_MIGRATION_NATURE_FISCALE,          migrer_nature_fiscale,       False),


    (MIGRATION_ID_CPT1,                    migrer_cpt1_plan_anc,        False),


    (ID_MIGRATION_BALANCE_IMPORTEE,        migrer_balance_importee,     False),


    (ID_MIGRATION_TVA1A_CA3,               migrer_tva1a_ca3,            False),


    (ID_MIGRATION_CPT3_AVIS,               migrer_cpt3_avis_taxe_fonciere, False),



    (ID_MIGRATION_CPT4A_FAITS,             migrer_cpt4a_faits_cloture,  False),


    (ID_MIGRATION_SUITES_S6,               migrer_suites_s6_ca3_lignes, False),



    (MIGRATION_ID_CPT4B,                   migrer_cpt4b_journal_clotures, False),


    (ID_MIGRATION_CPT6,                    migrer_cpt6_depenses_rattachement, False),


    (ID_MIGRATION_TVA2,                    migrer_tva2_omissions,       False),


    (MIGRATION_ID_IR2,                     migrer_ir2_prets_gratuits_complements, False),


    (ID_MIGRATION_CPT8,                    migrer_comptes_miroir,       False),


    (ID_MIGRATION_ECH2B_DAS2,              migrer_ech2b_das2_depots, False),


    (ID_MIGRATION_IR3,                     migrer_ir3_nature_travaux, False),



    (MIGRATION_ID_IR1,                     migrer_ir1_fonds_travaux,   False),


    (ID_MIGRATION_CPT2_REMISE,             migrer_remise_loyer,         False),



    (MIGRATION_ID_IR4,                     migrer_ir4_bien_principal,   False),


    (ID_MIGRATION_DEC5_RELEVES,            migrer_dec5_releves_liasse,  False),


    (MIGRATION_ID_IR4B,                    migrer_ir4b_cles_repartition, False),



    (ID_MIGRATION_ENT_REPRISE_RATTACHEMENT, migrer_reprise_rattachement, False),


    (MIGRATION_ID_REG1,                    migrer_reg1_registre_manquant, False),



    (ID_MIGRATION_FONC1B_COMMUNICATIONS, migrer_communications_code_document, False),



    (ID_MIGRATION_FONC1B_BIENS_BAUX, migrer_biens_baux, False),




    (MIGRATION_ID_RELEVE_LIGNES,           migrer_copro_releve_lignes,  False),



    (ID_MIGRATION_TVALOY_P2_BAIL, migrer_bail_tva_charges, False),



    (ID_MIGRATION_TVALOY_V5F_JOUR_LIMITE, migrer_jour_limite_paiement, False),


    (ID_MIGRATION_TVALOY_L7F2_FACTURES, migrer_factures_loyer, False),



    (ID_MIGRATION_TVALOY_L7T1_PERIODICITE_AVIS, migrer_periodicite_avis, False),



    (ID_MIGRATION_TVALOY_L7T2A2_RESTE_FIGE, migrer_tva_reste_figee, False),



    (ID_MIGRATION_TVALOY_L7T1C_ADRESSE_PRENEUR, migrer_adresse_preneur, False),


    (ID_MIGRATION_TFMETHODE, migrer_tfmethode_methode_exercice, False),


    (MIGRATION_DATES_ILC_ID, migrer_dates_ilc_t1, False),

    (MIGRATION_PREUVES_COMMERCIALES_ID, migrer_preuves_revision_commerciale, False),



    (ID_MIGRATION_PREAVIS_FIN_LOYER, migrer_fin_loyer, False),


    (MIGRATION_ID_PRETS_OCCUPANTS, migrer_prets_occupants, False),


    (ID_MIGRATION_REGUL_PAIEMENTS, migrer_regularisation_paiements, False),


    (ID_MIGRATION_DEPOT_VIREMENTS, migrer_depot_virements, False),



    (ID_MIGRATION_INDICES_ICC, migrer_indices_icc, False),


    (ID_MIGRATION_INDEXATION_GARAGE, migrer_indexation_garage, False),


    (ID_MIGRATION_FRAIS_AVANCES, migrer_frais_avances, False),
]


def _appliquer_migrations_versionnees(conn):
    """Documentation retirée de la version publique."""
    import logging as _log_12a
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            id          TEXT PRIMARY KEY,
            applique_le TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
    """)
    deja = {r[0] for r in conn.execute("SELECT id FROM schema_migrations").fetchall()}
    for mig_id, migration, tolerante in MIGRATIONS_VERSIONNEES:
        if mig_id in deja:
            continue
        try:
            migration(conn)
        except Exception as exc:
            if not tolerante:
                raise
            _log_12a.warning("Migration versionnée %s : échec toléré (%s) — "
                             "nouvel essai au prochain démarrage", mig_id, exc)
            continue
        conn.execute("INSERT INTO schema_migrations (id) VALUES (?)", (mig_id,))
        _log_12a.info("Migration versionnée %s appliquée et tracée", mig_id)
