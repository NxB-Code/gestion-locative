"""Documentation retirée de la version publique."""
import sqlite3

def _columns(db_path: str, table: str) -> set:
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    finally:
        conn.close()
    return {r[1] for r in rows}

COLONNES_HISTORIQUES_SOCIETES = {
    'id_societe', 'nom_societe', 'forme_juridique', 'siren', 'siret',
    'adresse_siege', 'rcs', 'capital_social', 'num_tva', 'email_gestion',
    'representant_legal', 'regime_fiscal',

    'objet_social', 'date_creation', 'duree_societe', 'date_cloture_exercice',
    'greffe', 'code_ape', 'nb_parts_total', 'valeur_nominale_part',

    'archive', 'date_archive',
}

COLONNES_HISTORIQUES_BIENS = {
    'id_bien', 'id_societe', 'adresse_complete', 'type_lot', 'regime_location',
    'surface_m2', 'loyer_hc_base', 'charges_base', 'annee_construction',
    'dpe_classe', 'nb_pieces', 'statut_bien', 'indice_revision',
    'valeur_achat', 'taxe_fonciere', 'assurance_annuelle', 'frais_gestion_pct',
    'interet_emprunt', 'zone_tendue',

    'loyer_reference', 'loyer_reference_majore', 'complement_loyer',

    'gli_active', 'gli_assureur',

    'adresse_numero_rue', 'adresse_code_postal', 'adresse_ville',

    'archive', 'date_archive',
}

COLONNES_HISTORIQUES_BAUX = {
    'id_bail', 'id_locataire', 'version', 'type_bail', 'statut',
    'date_generation', 'date_signature', 'date_debut', 'date_fin',
    'notes', 'chemin_fichier', 'genere_app',

    'id_bail_precedent', 'motif_renouvellement', 'loyer_hc_bail',
    'charges_bail', 'depot_garantie_bail', 'regime_location',
}

COLONNES_HISTORIQUES_DOCUMENTS = {
    'id_document', 'type_entite', 'id_entite', 'type_document',
    'nom_fichier', 'date_emission', 'date_expiration', 'statut', 'notes',

    'chemin_fichier', 'nom_affiche', 'archive', 'date_archive',
}

COLONNES_HISTORIQUES_LOCATAIRES = {
    'id_locataire', 'id_bien_affecte', 'identite_complete', 'email_contact',
    'telephone', 'date_entree_bail', 'date_expiration_bail',
    'trimestre_irl_ref', 'loyer_hc_bail', 'charges_bail', 'depot_garantie',
    'nb_mois_dg', 'loyer_hc_indexe', 'variation_pct', 'consentement_email',
    'statut_locataire', 'notes', 'periodicite_revision',
}

class TestNonRegressionColonnesHistoriques:
    def test_societes_colonnes_historiques_intactes(self, db_test):
        actuelles = _columns(db_test, 'societes')
        manquantes = COLONNES_HISTORIQUES_SOCIETES - actuelles
        assert not manquantes, f"Colonnes disparues : {manquantes}"

    def test_biens_colonnes_historiques_intactes(self, db_test):
        actuelles = _columns(db_test, 'biens')
        manquantes = COLONNES_HISTORIQUES_BIENS - actuelles
        assert not manquantes, f"Colonnes disparues : {manquantes}"

    def test_baux_colonnes_historiques_intactes(self, db_test):
        actuelles = _columns(db_test, 'baux')
        manquantes = COLONNES_HISTORIQUES_BAUX - actuelles
        assert not manquantes, f"Colonnes disparues : {manquantes}"

    def test_documents_colonnes_historiques_intactes(self, db_test):
        actuelles = _columns(db_test, 'documents')
        manquantes = COLONNES_HISTORIQUES_DOCUMENTS - actuelles
        assert not manquantes, f"Colonnes disparues : {manquantes}"

    def test_locataires_colonnes_historiques_intactes(self, db_test):
        actuelles = _columns(db_test, 'locataires')
        manquantes = COLONNES_HISTORIQUES_LOCATAIRES - actuelles
        assert not manquantes, f"Colonnes disparues : {manquantes}"

class TestNonRegressionQueriesLecture:
    def test_get_societes_fonctionne(self, db_test):
        import database
        rows = database.get_societes()
        assert rows == [] or isinstance(rows, list)

    def test_get_biens_fonctionne(self, db_test):
        import database
        rows = database.get_biens()
        assert rows == [] or isinstance(rows, list)

    def test_get_locataires_fonctionne(self, db_test):
        import database
        rows = database.get_locataires()
        assert rows == [] or isinstance(rows, list)

    def test_get_documents_fonctionne(self, db_test):
        import database
        rows = database.get_documents()
        assert rows == [] or isinstance(rows, list)

INDEX_HISTORIQUES_CRITIQUES = [
    'idx_flux_locataire', 'idx_flux_mois', 'idx_flux_loc_mois',
    'idx_docs_entite', 'idx_docs_expiration',
    'idx_baux_locataire', 'idx_baux_statut',
    'idx_loc_bien', 'idx_loc_statut',
    'idx_societes_archive', 'idx_biens_archive',
]

class TestNonRegressionIndex:
    def test_index_historiques_preserves(self, db_test):
        conn = sqlite3.connect(db_test)
        try:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            ).fetchall()
        finally:
            conn.close()
        noms = {r[0] for r in rows}
        manquants = [i for i in INDEX_HISTORIQUES_CRITIQUES if i not in noms]
        assert not manquants, f"Index historiques disparus : {manquants}"

class TestHelperTva:
    def test_est_assujettie_tva_societe_inexistante(self, db_test):
        from db.entites import est_assujettie_tva
        assert est_assujettie_tva('id_societe_inexistant') is False

    def test_est_assujettie_tva_societe_defaut(self, db_test):
        """Documentation retirée de la version publique."""
        import database
        conn = sqlite3.connect(db_test)
        try:
            conn.execute(
                "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                ('soc_tva_test', 'SCI Test')
            )
            conn.commit()
        finally:
            conn.close()
        from db.entites import est_assujettie_tva
        assert est_assujettie_tva('soc_tva_test') is False

    def test_est_assujettie_tva_societe_explicitement_assujettie(self, db_test):
        conn = sqlite3.connect(db_test)
        try:
            conn.execute(
                """INSERT INTO societes (id_societe, nom_societe, assujetti_tva)
                       VALUES (?, ?, 1)""",
                ('soc_tva_oui', 'SCI Le Saule IS')
            )
            conn.commit()
        finally:
            conn.close()
        from db.entites import est_assujettie_tva
        assert est_assujettie_tva('soc_tva_oui') is True

    def test_est_assujettie_tva_valeur_vide(self, db_test):
        from db.entites import est_assujettie_tva
        assert est_assujettie_tva('') is False
        assert est_assujettie_tva(None) is False
