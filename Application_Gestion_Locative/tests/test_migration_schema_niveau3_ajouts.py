"""Documentation retirée de la version publique."""
import sqlite3
import pytest

def _columns(db_path: str, table: str) -> dict:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    finally:
        conn.close()
    return {r[1]: (r[2], r[3], r[4], r[5]) for r in rows}

def _table_exists(db_path: str, table: str) -> bool:
    conn = sqlite3.connect(db_path)
    try:
        r = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table,),
        ).fetchone()
    finally:
        conn.close()
    return r is not None

def _index_exists(db_path: str, index_name: str) -> bool:
    conn = sqlite3.connect(db_path)
    try:
        r = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' AND name=?",
            (index_name,),
        ).fetchone()
    finally:
        conn.close()
    return r is not None

class TestMigrationSocietes:
    def test_assujetti_tva_existe(self, db_test):
        cols = _columns(db_test, 'societes')
        assert 'assujetti_tva' in cols

    def test_assujetti_tva_default_0(self, db_test):
        cols = _columns(db_test, 'societes')
        type_col, _, dflt, _ = cols['assujetti_tva']
        assert type_col.upper() == 'INTEGER'
        assert str(dflt) == '0'

    def test_regime_fiscal_2026_existe(self, db_test):
        cols = _columns(db_test, 'societes')
        assert 'regime_fiscal_2026' in cols
        assert cols['regime_fiscal_2026'][0].upper() == 'TEXT'

class TestMigrationBiens:
    def test_numero_lot_existe(self, db_test):
        cols = _columns(db_test, 'biens')
        assert 'numero_lot' in cols
        assert cols['numero_lot'][0].upper() == 'TEXT'

    def test_tantiemes_millieme_existe(self, db_test):
        cols = _columns(db_test, 'biens')
        assert 'tantiemes_millieme' in cols
        assert cols['tantiemes_millieme'][0].upper() == 'INTEGER'

    def test_tantiemes_fraction_existe(self, db_test):
        cols = _columns(db_test, 'biens')
        assert 'tantiemes_fraction' in cols
        assert cols['tantiemes_fraction'][0].upper() == 'TEXT'

    def test_usage_bien_existe_avec_defaut(self, db_test):
        cols = _columns(db_test, 'biens')
        assert 'usage_bien' in cols
        type_col, _, dflt, _ = cols['usage_bien']
        assert type_col.upper() == 'TEXT'

        assert "habitation_nu" in str(dflt)

class TestMigrationBaux:
    def test_loyer_ht_cents_existe(self, db_test):
        cols = _columns(db_test, 'baux')
        assert 'loyer_ht_cents' in cols
        assert cols['loyer_ht_cents'][0].upper() == 'INTEGER'

    def test_tva_taux_existe(self, db_test):
        cols = _columns(db_test, 'baux')
        assert 'tva_taux' in cols

        assert cols['tva_taux'][0].upper() in ('REAL', 'NUMERIC')

    def test_loyer_ttc_cents_existe(self, db_test):
        cols = _columns(db_test, 'baux')
        assert 'loyer_ttc_cents' in cols

    def test_periodicite_loyer_existe_avec_defaut(self, db_test):
        cols = _columns(db_test, 'baux')
        assert 'periodicite_loyer' in cols
        assert "mensuelle" in str(cols['periodicite_loyer'][2])

    def test_indice_revision_applicable_existe(self, db_test):
        cols = _columns(db_test, 'baux')
        assert 'indice_revision_applicable' in cols
        assert "IRL" in str(cols['indice_revision_applicable'][2])

class TestMigrationDocuments:
    EXPECTED = {
        'chemin_fichier_absolu':    'TEXT',
        'hash_md5':                 'TEXT',
        'niveau_exploitation':      'TEXT',
        'ocr_texte_integral':       'TEXT',
        'score_classification':     'INTEGER',
        'type_document_sous_type':  'TEXT',
        'annee_document':           'INTEGER',
        'montant_cents':            'INTEGER',
        'numero_piece':             'TEXT',
        'date_indexation':          'TEXT',
    }

    def test_toutes_colonnes_enrichies_existent(self, db_test):
        cols = _columns(db_test, 'documents')
        for nom, type_attendu in self.EXPECTED.items():
            assert nom in cols, f"colonne documents.{nom} absente"
            assert cols[nom][0].upper() == type_attendu, \
                f"documents.{nom} a type {cols[nom][0]} au lieu de {type_attendu}"

    def test_niveau_exploitation_default_indetermine(self, db_test):
        cols = _columns(db_test, 'documents')
        assert "indetermine" in str(cols['niveau_exploitation'][2])

class TestNouvellesTables:
    def test_table_document_biens_existe(self, db_test):
        assert _table_exists(db_test, 'document_biens')

    def test_document_biens_schema(self, db_test):
        cols = _columns(db_test, 'document_biens')
        assert set(cols.keys()) == {'id_document', 'id_bien', 'type_lien'}

        assert cols['id_document'][3] > 0
        assert cols['id_bien'][3] > 0

        assert "direct" in str(cols['type_lien'][2])

    def test_table_document_locataires_existe(self, db_test):
        assert _table_exists(db_test, 'document_locataires')

    def test_document_locataires_schema(self, db_test):
        cols = _columns(db_test, 'document_locataires')
        assert set(cols.keys()) == {'id_document', 'id_locataire'}
        assert cols['id_document'][3] > 0
        assert cols['id_locataire'][3] > 0

    def test_table_documents_obligatoires_par_usage_existe(self, db_test):
        assert _table_exists(db_test, 'documents_obligatoires_par_usage')

    def test_documents_obligatoires_schema(self, db_test):
        cols = _columns(db_test, 'documents_obligatoires_par_usage')
        for attendu in ('id_obligation', 'usage_bien', 'type_document',
                        'duree_validite_mois', 'obligatoire', 'commentaire'):
            assert attendu in cols, f"colonne {attendu} absente"

        assert cols['id_obligation'][3] == 1

    def test_documents_obligatoires_est_seedee(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        try:
            nb = conn.execute(
                "SELECT COUNT(*) FROM documents_obligatoires_par_usage"
            ).fetchone()[0]
        finally:
            conn.close()
        assert nb == 20

class TestIndexNiveau3:
    def test_idx_document_biens_bien(self, db_test):
        assert _index_exists(db_test, 'idx_document_biens_bien')

    def test_idx_document_locataires_loc(self, db_test):
        assert _index_exists(db_test, 'idx_document_locataires_loc')

    def test_idx_docs_obligatoires_usage(self, db_test):
        assert _index_exists(db_test, 'idx_docs_obligatoires_usage')

class TestIdempotence:
    def test_init_db_rejouable_sans_erreur(self, db_test):
        """Documentation retirée de la version publique."""
        import database

        database.init_db()
        database.init_db()

    def test_colonnes_inchangees_apres_rejeu(self, db_test):
        """Documentation retirée de la version publique."""
        import database
        cols_avant = _columns(db_test, 'documents')
        database.init_db()
        cols_apres = _columns(db_test, 'documents')
        assert cols_avant.keys() == cols_apres.keys()

        assert len(cols_avant) == len(cols_apres)

class TestInsertionsValeursDefaut:
    def test_insertion_bien_par_defaut_usage_habitation(self, db_test):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        try:

            conn.execute(
                "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                ('soc_test', 'SCI Exemple')
            )
            conn.execute(
                """INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
                ('bien_usage_defaut', 'soc_test', '1 rue Test', 50.0, 70000)
            )
            conn.commit()
            row = conn.execute(
                "SELECT usage_bien FROM biens WHERE id_bien=?",
                ('bien_usage_defaut',)
            ).fetchone()
        finally:
            conn.close()
        assert row['usage_bien'] == 'habitation_nu'

    def test_insertion_societe_par_defaut_non_tva(self, db_test):
        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(
                "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
                ('soc_defaut_tva', 'SCI Test TVA')
            )
            conn.commit()
            row = conn.execute(
                "SELECT assujetti_tva, regime_fiscal_2026 FROM societes WHERE id_societe=?",
                ('soc_defaut_tva',)
            ).fetchone()
        finally:
            conn.close()
        assert row['assujetti_tva'] == 0
        assert row['regime_fiscal_2026'] == ''
