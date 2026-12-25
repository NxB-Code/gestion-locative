"""Documentation retirée de la version publique."""
import sqlite3

import pytest

import database
from db import core as db_core
from db import nature_travaux as nt
from db.schema import MIGRATIONS_VERSIONNEES, _appliquer_migrations_versionnees
from db.biens_prets_gratuits import MIGRATION_ID_IR2
from tests import test_moteur_ir_unique as m1
from tests.test_moteur_ir_unique import _sql

COLONNES_NEUVES = (('depenses', 'nature_travaux'), ('biens', 'destine_location_depuis'))

@pytest.fixture
def sauvegardes_isolees(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(db_core, 'BACKUP_DIR', str(tmp_path / 'sauv_demarrage'))
    return tmp_path / 'sauv_demarrage'

def _semer(db):
    m1._societe(db)
    for i in (1, 2):
        m1._bien(db, f'B{i}')
    for i, cat in enumerate(('Travaux / Entretien', 'Assurance', 'Taxe foncière'), 1):
        m1._depense(db, f'D{i}', cat, 1000 * i, '2026-05-01', 'B1')
    _sql(db, "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, description, montant_ttc, statut, deductible, "
             "archive, date_paiement, amortissable) VALUES ('T1', 'B1', '2026-02-01', '2026-03-01', 'Chantier', 50000, "
             "'Terminé', 1, 0, '2026-03-01', 0)")

def _retirer_colonnes_et_trace(db):
    conn = sqlite3.connect(db)
    try:
        for table, colonne in COLONNES_NEUVES:
            conn.execute(f"ALTER TABLE {table} DROP COLUMN {colonne}")
        conn.execute("DELETE FROM schema_migrations WHERE id = ?", (nt.ID_MIGRATION_IR3,))
        conn.commit()
    finally:
        conn.close()

def _empreinte(db):
    """Documentation retirée de la version publique."""
    sortie = {}
    for table, cle in (('depenses', 'id_depense'), ('biens', 'id_bien'), ('travaux', 'id_travaux')):
        conn = sqlite3.connect(db)
        try:
            noms = [c[1] for c in conn.execute(f"PRAGMA table_info({table})") if c[1] not in dict(COLONNES_NEUVES).values()]
            sortie[table] = conn.execute(f"SELECT {', '.join(noms)} FROM {table} ORDER BY {cle}").fetchall()
        finally:
            conn.close()
    return sortie

def _structure(db):
    return _sql(db, "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name")

def test_c3_migration_n_ecrit_aucune_ligne_deux_passages(db_test):
    _semer(db_test)
    _retirer_colonnes_et_trace(db_test)
    assert 'nature_travaux' not in [c[1] for c in _sql(db_test, "PRAGMA table_info(depenses)")]
    avant = _empreinte(db_test)
    assert len(avant['depenses']) == 3 and len(avant['biens']) == 2 and len(avant['travaux']) == 1
    conn = sqlite3.connect(db_test)
    try:
        for passe in (1, 2):
            compteur = conn.total_changes
            nt.migrer_ir3_nature_travaux(conn)
            assert conn.total_changes - compteur == 0, f"la passe {passe} a écrit des lignes"
        conn.commit()

        _appliquer_migrations_versionnees(conn)
        _appliquer_migrations_versionnees(conn)
        conn.commit()
    finally:
        conn.close()
    assert _empreinte(db_test) == avant
    assert _sql(db_test, "SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (nt.ID_MIGRATION_IR3,)) == [(1,)]
    assert _sql(db_test, "SELECT COUNT(*), COUNT(DISTINCT nature_travaux), MIN(nature_travaux), MAX(nature_travaux) FROM depenses") == [
        (3, 1, '', '')]
    assert _sql(db_test, "SELECT COUNT(DISTINCT destine_location_depuis), MIN(destine_location_depuis) FROM biens") == [(1, '')]

def test_c3_demarrage_deux_fois_aucune_nature_posee(db_test, sauvegardes_isolees):
    _semer(db_test)
    _retirer_colonnes_et_trace(db_test)
    avant = _empreinte(db_test)
    database.init_db()
    structure = _structure(db_test)
    database.init_db()
    assert _structure(db_test) == structure
    assert _sql(db_test, "SELECT COUNT(*) FROM depenses WHERE nature_travaux <> ''") == [(0,)]
    assert _sql(db_test, "SELECT COUNT(*) FROM biens WHERE destine_location_depuis <> ''") == [(0,)]
    assert _empreinte(db_test) == avant
    assert _sql(db_test, "SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (nt.ID_MIGRATION_IR3,)) == [(1,)]

def test_c3_base_vierge_deux_demarrages(tmp_path, monkeypatch, sauvegardes_isolees):
    dossier = tmp_path / 'vierge' / 'données'
    dossier.mkdir(parents=True)
    chemin = str(dossier / 'gestion.db')
    monkeypatch.setattr(db_core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    database.init_db()
    for table, colonne in COLONNES_NEUVES:
        assert [c[1] for c in _sql(chemin, f"PRAGMA table_info({table})")].count(colonne) == 1
    apres = _structure(chemin)
    database.init_db()
    assert _structure(chemin) == apres
    assert _sql(chemin, "SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (nt.ID_MIGRATION_IR3,)) == [(1,)]
    assert _sql(chemin, "SELECT COUNT(*) FROM depenses") == [(0,)]

def test_c3_rang_46_en_fin_de_registre_et_type(db_test):
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]
    assert ids.count(nt.ID_MIGRATION_IR3) == 1 and nt.ID_MIGRATION_IR3 == '20261116_ir3_nature_travaux'
    rang = ids.index(nt.ID_MIGRATION_IR3)
    assert rang > ids.index(MIGRATION_ID_IR2)
    assert MIGRATIONS_VERSIONNEES[rang] == (nt.ID_MIGRATION_IR3, nt.migrer_ir3_nature_travaux, False)
    for table, colonne in COLONNES_NEUVES:
        info = {c[1]: c for c in _sql(db_test, f"PRAGMA table_info({table})")}
        assert (info[colonne][2], info[colonne][3], info[colonne][4]) == ('TEXT', 0, "''")

    assert 'nature_travaux' not in ' '.join(
        r[0] or '' for r in _sql(db_test, "SELECT sql FROM sqlite_master WHERE type = 'trigger'"))
