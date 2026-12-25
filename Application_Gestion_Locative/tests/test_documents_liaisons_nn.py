"""Documentation retirée de la version publique."""
import sqlite3
import pytest

@pytest.fixture
def db_avec_fixtures_nn(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_nn', 'SCI Exemple NN')
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
            ('bien_A', 'soc_nn', '10 rue Martin', 40.0, 50000)
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                  surface_m2, loyer_hc_base)
                   VALUES (?, ?, ?, ?, ?)""",
            ('bien_B', 'soc_nn', '12 rue Martin', 60.0, 80000)
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                       identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_X', 'bien_A', 'Dupont Jean', 'Actif')
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                       identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_Y', 'bien_B', 'Durand Marie', 'Actif')
        )
        conn.commit()
    finally:
        conn.close()
    return db_test

def _insert_document_minimal(db_path: str, id_document: str, type_entite='bien',
                             id_entite='bien_A') -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                                       type_document, nom_fichier)
                   VALUES (?, ?, ?, ?, ?)""",
            (id_document, type_entite, id_entite, 'test', f'{id_document}.pdf')
        )
        conn.commit()
    finally:
        conn.close()

class TestLiaisonDocumentBien:
    def test_lier_document_a_bien_cree_la_liaison(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_bien
        _insert_document_minimal(db_avec_fixtures_nn, 'doc_1')
        lier_document_a_bien('doc_1', 'bien_A')
        conn = sqlite3.connect(db_avec_fixtures_nn)
        try:
            r = conn.execute(
                "SELECT type_lien FROM document_biens WHERE id_document=? AND id_bien=?",
                ('doc_1', 'bien_A')
            ).fetchone()
        finally:
            conn.close()
        assert r is not None
        assert r[0] == 'direct'

    def test_lier_document_a_bien_type_multi(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_bien
        _insert_document_minimal(db_avec_fixtures_nn, 'doc_2')
        lier_document_a_bien('doc_2', 'bien_A', type_lien='multi-biens')
        conn = sqlite3.connect(db_avec_fixtures_nn)
        try:
            r = conn.execute(
                "SELECT type_lien FROM document_biens WHERE id_document=? AND id_bien=?",
                ('doc_2', 'bien_A')
            ).fetchone()
        finally:
            conn.close()
        assert r[0] == 'multi-biens'

    def test_lier_document_a_bien_idempotent(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_bien
        _insert_document_minimal(db_avec_fixtures_nn, 'doc_3')
        lier_document_a_bien('doc_3', 'bien_A')
        lier_document_a_bien('doc_3', 'bien_A')
        lier_document_a_bien('doc_3', 'bien_A')
        conn = sqlite3.connect(db_avec_fixtures_nn)
        try:
            nb = conn.execute(
                "SELECT COUNT(*) FROM document_biens WHERE id_document=?",
                ('doc_3',)
            ).fetchone()[0]
        finally:
            conn.close()
        assert nb == 1

    def test_lier_document_a_bien_refuse_arg_vide(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_bien
        with pytest.raises(ValueError):
            lier_document_a_bien('', 'bien_A')
        with pytest.raises(ValueError):
            lier_document_a_bien('doc_x', '')

    def test_delier_document_de_bien(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_bien, delier_document_de_bien
        _insert_document_minimal(db_avec_fixtures_nn, 'doc_4')
        lier_document_a_bien('doc_4', 'bien_A')
        delier_document_de_bien('doc_4', 'bien_A')
        conn = sqlite3.connect(db_avec_fixtures_nn)
        try:
            nb = conn.execute(
                "SELECT COUNT(*) FROM document_biens WHERE id_document=?",
                ('doc_4',)
            ).fetchone()[0]
        finally:
            conn.close()
        assert nb == 0

    def test_get_documents_par_bien_retourne_doc_lie(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_bien, get_documents_par_bien
        _insert_document_minimal(db_avec_fixtures_nn, 'doc_5')
        lier_document_a_bien('doc_5', 'bien_A')
        docs = get_documents_par_bien('bien_A')
        ids = [d['id_document'] for d in docs]
        assert 'doc_5' in ids

class TestLiaisonDocumentLocataire:
    def test_lier_document_a_locataire_cree_la_liaison(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_locataire
        _insert_document_minimal(db_avec_fixtures_nn, 'docL_1', 'locataire', 'loc_X')
        lier_document_a_locataire('docL_1', 'loc_X')
        conn = sqlite3.connect(db_avec_fixtures_nn)
        try:
            r = conn.execute(
                "SELECT 1 FROM document_locataires WHERE id_document=? AND id_locataire=?",
                ('docL_1', 'loc_X')
            ).fetchone()
        finally:
            conn.close()
        assert r is not None

    def test_lier_document_a_locataire_idempotent(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_locataire
        _insert_document_minimal(db_avec_fixtures_nn, 'docL_2', 'locataire', 'loc_X')
        lier_document_a_locataire('docL_2', 'loc_X')
        lier_document_a_locataire('docL_2', 'loc_X')
        conn = sqlite3.connect(db_avec_fixtures_nn)
        try:
            nb = conn.execute(
                "SELECT COUNT(*) FROM document_locataires WHERE id_document=?",
                ('docL_2',)
            ).fetchone()[0]
        finally:
            conn.close()
        assert nb == 1

    def test_delier_document_de_locataire(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_locataire, delier_document_de_locataire
        _insert_document_minimal(db_avec_fixtures_nn, 'docL_3', 'locataire', 'loc_X')
        lier_document_a_locataire('docL_3', 'loc_X')
        delier_document_de_locataire('docL_3', 'loc_X')
        conn = sqlite3.connect(db_avec_fixtures_nn)
        try:
            nb = conn.execute(
                "SELECT COUNT(*) FROM document_locataires WHERE id_document=?",
                ('docL_3',)
            ).fetchone()[0]
        finally:
            conn.close()
        assert nb == 0

    def test_get_documents_par_locataire(self, db_avec_fixtures_nn):
        from db.documents import lier_document_a_locataire, get_documents_par_locataire
        _insert_document_minimal(db_avec_fixtures_nn, 'docL_4', 'locataire', 'loc_X')
        lier_document_a_locataire('docL_4', 'loc_X')
        docs = get_documents_par_locataire('loc_X')
        ids = [d['id_document'] for d in docs]
        assert 'docL_4' in ids

class TestDocumentMultiBiens:
    def test_document_lie_a_deux_biens(self, db_avec_fixtures_nn):
        from db.documents import (
            lier_document_a_bien, get_documents_par_bien, get_biens_par_document,
        )
        _insert_document_minimal(db_avec_fixtures_nn, 'doc_multi')
        lier_document_a_bien('doc_multi', 'bien_A', 'multi-biens')
        lier_document_a_bien('doc_multi', 'bien_B', 'multi-biens')

        docs_A = get_documents_par_bien('bien_A')
        docs_B = get_documents_par_bien('bien_B')
        assert 'doc_multi' in [d['id_document'] for d in docs_A]
        assert 'doc_multi' in [d['id_document'] for d in docs_B]

        biens = get_biens_par_document('doc_multi')
        assert len(biens) == 2
        assert {b['id_bien'] for b in biens} == {'bien_A', 'bien_B'}

    def test_inverse_locataires_par_document(self, db_avec_fixtures_nn):
        from db.documents import (
            lier_document_a_locataire, get_locataires_par_document,
        )
        _insert_document_minimal(db_avec_fixtures_nn, 'doc_loc_multi', 'locataire', 'loc_X')
        lier_document_a_locataire('doc_loc_multi', 'loc_X')
        lier_document_a_locataire('doc_loc_multi', 'loc_Y')
        locs = get_locataires_par_document('doc_loc_multi')
        assert {l['id_locataire'] for l in locs} == {'loc_X', 'loc_Y'}

class TestCascadeSuppression:
    def test_suppression_document_supprime_liaisons(self, db_avec_fixtures_nn):
        """Documentation retirée de la version publique."""
        from db.documents import lier_document_a_bien, lier_document_a_locataire
        _insert_document_minimal(db_avec_fixtures_nn, 'doc_casc')
        lier_document_a_bien('doc_casc', 'bien_A')
        lier_document_a_locataire('doc_casc', 'loc_X')
        conn = sqlite3.connect(db_avec_fixtures_nn)
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            conn.execute("DELETE FROM documents WHERE id_document=?", ('doc_casc',))
            conn.commit()
            nb_b = conn.execute(
                "SELECT COUNT(*) FROM document_biens WHERE id_document=?",
                ('doc_casc',)
            ).fetchone()[0]
            nb_l = conn.execute(
                "SELECT COUNT(*) FROM document_locataires WHERE id_document=?",
                ('doc_casc',)
            ).fetchone()[0]
        finally:
            conn.close()
        assert nb_b == 0
        assert nb_l == 0

    def test_suppression_bien_supprime_liaisons(self, db_avec_fixtures_nn):
        """Documentation retirée de la version publique."""
        from db.documents import lier_document_a_bien

        conn = sqlite3.connect(db_avec_fixtures_nn)
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            conn.execute(
                """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                      surface_m2, loyer_hc_base)
                       VALUES (?, ?, ?, ?, ?)""",
                ('bien_suppr', 'soc_nn', '99 rue Test', 30.0, 40000)
            )
            conn.commit()
        finally:
            conn.close()
        _insert_document_minimal(db_avec_fixtures_nn, 'doc_survit')
        lier_document_a_bien('doc_survit', 'bien_suppr')
        conn = sqlite3.connect(db_avec_fixtures_nn)
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            conn.execute("DELETE FROM biens WHERE id_bien=?", ('bien_suppr',))
            conn.commit()
            nb_liaison = conn.execute(
                "SELECT COUNT(*) FROM document_biens WHERE id_document=?",
                ('doc_survit',)
            ).fetchone()[0]
            doc_restant = conn.execute(
                "SELECT 1 FROM documents WHERE id_document=?",
                ('doc_survit',)
            ).fetchone()
        finally:
            conn.close()
        assert nb_liaison == 0
        assert doc_restant is not None

class TestAjouterDocumentEnrichi:
    def test_insertion_enrichie_basique(self, db_avec_fixtures_nn):
        from db.documents import ajouter_document_enrichi
        id_doc = ajouter_document_enrichi(
            id_document='doc_enr_1',
            type_entite='bien',
            id_entite='bien_A',
            type_document='DPE',
            nom_fichier='dpe.pdf',
            niveau_exploitation='A',
            score_classification=92,
            annee_document=2026,
            hash_md5='abcdef0123456789',
        )
        assert id_doc == 'doc_enr_1'
        conn = sqlite3.connect(db_avec_fixtures_nn)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                """SELECT niveau_exploitation, score_classification,
                          annee_document, hash_md5, date_indexation
                     FROM documents WHERE id_document=?""",
                ('doc_enr_1',)
            ).fetchone()
        finally:
            conn.close()
        assert row['niveau_exploitation'] == 'A'
        assert row['score_classification'] == 92
        assert row['annee_document'] == 2026
        assert row['hash_md5'] == 'abcdef0123456789'

        assert row['date_indexation'] != ''

    def test_insertion_enrichie_avec_liaisons(self, db_avec_fixtures_nn):
        from db.documents import ajouter_document_enrichi, get_biens_par_document
        ajouter_document_enrichi(
            id_document='doc_enr_2',
            type_document='PV AG',
            nom_fichier='pv.pdf',
            biens_lies=[('bien_A', 'multi-biens'), 'bien_B'],
            locataires_lies=['loc_X'],
        )
        biens = get_biens_par_document('doc_enr_2')
        assert {b['id_bien'] for b in biens} == {'bien_A', 'bien_B'}

        type_lien_A = [b['type_lien'] for b in biens if b['id_bien'] == 'bien_A'][0]
        assert type_lien_A == 'multi-biens'

    def test_insertion_enrichie_refuse_id_vide(self, db_avec_fixtures_nn):
        from db.documents import ajouter_document_enrichi
        with pytest.raises(ValueError):
            ajouter_document_enrichi(id_document='')

class TestExportsDatabase:
    def test_reexports_disponibles(self, db_test):
        import database
        for fn in (
            'lier_document_a_bien',
            'lier_document_a_locataire',
            'delier_document_de_bien',
            'delier_document_de_locataire',
            'get_documents_par_bien',
            'get_documents_par_locataire',
            'get_biens_par_document',
            'get_locataires_par_document',
            'ajouter_document_enrichi',
            'est_assujettie_tva',
        ):
            assert hasattr(database, fn), f"database.{fn} absent"
