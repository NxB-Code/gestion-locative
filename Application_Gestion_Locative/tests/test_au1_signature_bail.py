"""Documentation retirée de la version publique."""
import sqlite3

from db import schema as db_schema

def _semer(db_path):
    with sqlite3.connect(db_path) as db:
        db.execute("INSERT INTO societes(id_societe,nom_societe,archive) VALUES ('AU1-S1','SCI AU1',0)")
        db.execute(
            "INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2,archive) "
            "VALUES ('AU1-B1','AU1-S1','1 rue AU1',45,0)"
        )
        db.execute(
            "INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,"
            "statut_locataire,date_entree_bail,archive) "
            "VALUES ('AU1-L1','AU1-B1','Locataire AU1','Actif','2026-12-01',0)"
        )
        for genere in (1, 0):
            db.execute(
                "INSERT INTO baux(id_locataire,version,type_bail,statut,date_generation,"
                "date_signature,date_debut,date_fin,genere_app) "
                "VALUES ('AU1-L1',?,'Nouveau','Signé','2026-10-22','2026-10-22',"
                "'2026-12-01','2029-12-01',?)",
                (2 - genere, genere),
            )

def _lignes(db_path):
    with sqlite3.connect(db_path) as db:
        return db.execute("SELECT * FROM baux ORDER BY id_bail").fetchall()

def test_init_db_deux_fois_conserve_la_date_de_signature(db_test):
    _semer(db_test)
    db_schema.init_db()
    db_schema.init_db()
    with sqlite3.connect(db_test) as db:
        sig = db.execute(
            "SELECT genere_app, date_signature FROM baux ORDER BY genere_app"
        ).fetchall()
    assert sig == [(0, "2026-10-22"), (1, "2026-10-22")]

def test_init_db_n_ecrit_rien_sur_les_baux_ni_au_journal(db_test):
    _semer(db_test)
    avant = _lignes(db_test)
    with sqlite3.connect(db_test) as db:
        n_journal = db.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0]
    db_schema.init_db()
    assert _lignes(db_test) == avant
    assert len(avant) == 2
    with sqlite3.connect(db_test) as db:
        assert db.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0] == n_journal
        assert db.execute(
            "SELECT COUNT(*) FROM journal_audit WHERE entite_type LIKE 'bail%'"
        ).fetchone()[0] == 0
