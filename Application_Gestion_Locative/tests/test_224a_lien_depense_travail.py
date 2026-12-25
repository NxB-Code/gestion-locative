# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3

import database

def _base_avant_migration(tmp_path):
    conn = sqlite3.connect(str(tmp_path / 'avant.db'))
    conn.execute("CREATE TABLE travaux (id_travaux TEXT PRIMARY KEY, libelle TEXT DEFAULT '')")
    conn.execute("""CREATE TABLE depenses (
        id_depense TEXT PRIMARY KEY, date_depense TEXT DEFAULT '', categorie TEXT DEFAULT '',
        sous_categorie TEXT DEFAULT '', libelle TEXT DEFAULT '', montant INTEGER DEFAULT 0,
        id_societe TEXT DEFAULT '', id_bien TEXT DEFAULT '', fournisseur TEXT DEFAULT '',
        reference TEXT DEFAULT '', notes TEXT DEFAULT '', rapproche INTEGER DEFAULT 0,
        id_ligne_bancaire TEXT DEFAULT '')""")
    conn.execute("INSERT INTO travaux VALUES ('TRV-X', 'Toiture')")
    conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, "
                 "id_societe, id_bien, reference) VALUES "
                 "('D1', '2026-03-01', 'Travaux', 'Acompte toiture', 150000, 'S1', 'B1', 'TRV-X')")
    conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, "
                 "id_societe, id_bien, reference) VALUES "
                 "('D2', '2026-04-01', 'Travaux', 'Peinture', 80000, 'S1', 'B1', 'FACT-1')")
    conn.commit()
    return conn

ANCIENNES = ('id_depense, date_depense, categorie, sous_categorie, libelle, montant, id_societe, '
             'id_bien, fournisseur, reference, notes, rapproche, id_ligne_bancaire')

def _empreinte_anciennes(conn):
    return conn.execute(f'SELECT {ANCIENNES} FROM depenses ORDER BY id_depense').fetchall()

def _empreinte_totale(conn):
    return conn.execute('SELECT * FROM depenses ORDER BY id_depense').fetchall()

def _migrer(conn):
    from db.depenses_travaux import migrer_depenses_lien_travaux
    migrer_depenses_lien_travaux(conn)
    conn.commit()

def test_v_a1_colonnes_types_defauts_et_index(tmp_path):
    conn = _base_avant_migration(tmp_path)
    assert 'id_travaux' not in {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}

    _migrer(conn)

    cols = {r[1]: r for r in conn.execute('PRAGMA table_info(depenses)')}

    assert 'id_travaux' in cols
    assert cols['id_travaux'][2] == 'TEXT' and cols['id_travaux'][3] == 0
    assert cols['id_travaux'][4] in (None, 'NULL')
    assert 'sans_travail' in cols
    assert cols['sans_travail'][2] == 'INTEGER' and cols['sans_travail'][3] == 1
    assert str(cols['sans_travail'][4]) == '0'
    index = {r[1]: r for r in conn.execute('PRAGMA index_list(depenses)')}
    assert 'idx_depenses_travaux' in index
    assert [r[2] for r in conn.execute('PRAGMA index_info(idx_depenses_travaux)')] == ['id_travaux']
    fk = [r for r in conn.execute('PRAGMA foreign_key_list(depenses)') if r[3] == 'id_travaux']
    assert len(fk) == 1 and fk[0][2] == 'travaux' and fk[0][4] == 'id_travaux'
    assert fk[0][5] == 'CASCADE' and fk[0][6] == 'RESTRICT'

def test_v_a2_aucune_donnee_ecrite_ni_lien_automatique(tmp_path):
    conn = _base_avant_migration(tmp_path)
    avant = _empreinte_anciennes(conn)

    ref_d1 = conn.execute("SELECT reference FROM depenses WHERE id_depense='D1'").fetchone()[0]
    assert ref_d1 == 'TRV-X'
    assert conn.execute('SELECT COUNT(*) FROM travaux WHERE id_travaux = ?', (ref_d1,)).fetchone()[0] == 1
    assert len(avant) == 2

    _migrer(conn)

    assert _empreinte_anciennes(conn) == avant
    lignes = conn.execute('SELECT id_depense, id_travaux, sans_travail FROM depenses '
                          'ORDER BY id_depense').fetchall()
    assert lignes == [('D1', None, 0), ('D2', None, 0)]
    assert conn.execute('SELECT COUNT(*) FROM travaux').fetchone()[0] == 1

def test_v_a3_deuxieme_passage_sans_erreur_ni_changement(tmp_path):
    conn = _base_avant_migration(tmp_path)
    _migrer(conn)

    assert {'id_travaux', 'sans_travail'} <= {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
    apres_1 = _empreinte_totale(conn)
    schema_1 = conn.execute("SELECT sql FROM sqlite_master WHERE name IN ('depenses', 'idx_depenses_travaux') "
                            "ORDER BY name").fetchall()

    _migrer(conn)

    assert _empreinte_totale(conn) == apres_1
    assert conn.execute("SELECT sql FROM sqlite_master WHERE name IN ('depenses', 'idx_depenses_travaux') "
                        "ORDER BY name").fetchall() == schema_1

def test_v_a4_registre_en_fin_non_tolerant_et_trace_apres_init_db(db_test):
    from db.schema import MIGRATIONS_VERSIONNEES
    from db.depenses_travaux import MIGRATION_ID
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]

    assert MIGRATION_ID == '20261026_depenses_lien_travaux'

    assert len(ids) >= 28
    assert len(ids) == len(set(ids))
    assert ids.index('20261025_series_ilc_verifiees') < ids.index(MIGRATION_ID)
    assert [m for m in MIGRATIONS_VERSIONNEES if m[0] == MIGRATION_ID][0][2] is False
    tracees = {r['id'] for r in database.fetchall('SELECT id FROM schema_migrations')}
    assert MIGRATION_ID in tracees

def test_base_neuve_init_db_porte_les_colonnes_et_aucun_lien(db_test):
    cols = {r['name'] for r in database.fetchall('PRAGMA table_info(depenses)')}
    assert {'id_travaux', 'sans_travail'} <= cols
    idx = {r['name'] for r in database.fetchall('PRAGMA index_list(depenses)')}
    assert 'idx_depenses_travaux' in idx
