import sqlite3

import pytest


def _columns(db_path: str, table: str) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    finally:
        conn.close()
    return {r[1]: (r[2], r[3], r[4], r[5]) for r in rows}


def test_schema_mode_suivi_colonnes_et_defaults(db_test):
    cols_societes = _columns(db_test, 'societes')
    cols_biens = _columns(db_test, 'biens')

    assert 'mode_suivi_defaut' in cols_societes
    assert cols_societes['mode_suivi_defaut'][0].upper() == 'TEXT'
    assert 'suivi_complet' in str(cols_societes['mode_suivi_defaut'][2])

    assert 'mode_suivi_override' in cols_biens
    assert cols_biens['mode_suivi_override'][0].upper() == 'TEXT'
    assert str(cols_biens['mode_suivi_override'][2]) in ("''", '""')


def test_mode_suivi_effectif_herite_ou_surcharge(db_test):
    import database

    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            """INSERT INTO societes
                   (id_societe, nom_societe, mode_suivi_defaut)
               VALUES (?, ?, ?)""",
            ('SOC-MS', 'SCI Mode Suivi', 'suivi_bancaire'),
        )
        conn.execute(
            """INSERT INTO biens
                   (id_bien, id_societe, adresse_complete, surface_m2)
               VALUES (?, ?, ?, ?)""",
            ('B-MS-HERITE', 'SOC-MS', 'Adresse heritee', 45),
        )
        conn.execute(
            """INSERT INTO biens
                   (id_bien, id_societe, adresse_complete, surface_m2,
                    mode_suivi_override)
               VALUES (?, ?, ?, ?, ?)""",
            ('B-MS-OVERRIDE', 'SOC-MS', 'Adresse override', 60, 'suivi_patrimonial_veille'),
        )
        conn.commit()
    finally:
        conn.close()

    assert database.mode_suivi_effectif('B-MS-HERITE') == 'suivi_bancaire'
    assert database.mode_suivi_effectif('B-MS-OVERRIDE') == 'suivi_patrimonial_veille'


def test_mode_suivi_defaut_entite_suivi_complet(db_test):
    import database

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('SOC-MS-DEFAULT', 'SCI Default'),
        )
        conn.execute(
            """INSERT INTO biens
                   (id_bien, id_societe, adresse_complete, surface_m2)
               VALUES (?, ?, ?, ?)""",
            ('B-MS-DEFAULT', 'SOC-MS-DEFAULT', 'Adresse default', 30),
        )
        conn.commit()
        row = conn.execute(
            "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
            ('SOC-MS-DEFAULT',),
        ).fetchone()
    finally:
        conn.close()

    assert row['mode_suivi_defaut'] == database.MODE_SUIVI_DEFAUT
    assert database.mode_suivi_effectif('B-MS-DEFAULT') == database.MODE_SUIVI_DEFAUT


def test_mode_suivi_valeurs_invalides_rejetees(db_test):
    conn = sqlite3.connect(db_test)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """INSERT INTO societes
                       (id_societe, nom_societe, mode_suivi_defaut)
                   VALUES (?, ?, ?)""",
                ('SOC-MS-BAD', 'SCI Bad', 'gestion_deleguee'),
            )
        conn.rollback()

        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('SOC-MS-OK', 'SCI OK'),
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """INSERT INTO biens
                       (id_bien, id_societe, adresse_complete, surface_m2,
                        mode_suivi_override)
                   VALUES (?, ?, ?, ?, ?)""",
                ('B-MS-BAD', 'SOC-MS-OK', 'Adresse bad', 25, 'mode_inconnu'),
            )
    finally:
        conn.close()


def test_normaliser_mode_suivi_alias_et_invalide():
    import database

    assert set(database.MODES_SUIVI) == {
        'suivi_complet',
        'suivi_locatif_limite',
        'suivi_bancaire',
        'suivi_patrimonial_veille',
    }
    assert database.normaliser_mode_suivi('Suivi complet') == 'suivi_complet'
    assert database.normaliser_mode_suivi('locatif limite') == 'suivi_locatif_limite'
    assert database.normaliser_mode_suivi('Suivi patrimonial / veille') == 'suivi_patrimonial_veille'
    assert database.normaliser_mode_suivi('', autoriser_vide=True) == ''
    assert database.mode_suivi_effectif(
        bien={'id_societe': None, 'mode_suivi_override': 'Suivi bancaire'}
    ) == 'suivi_bancaire'
    assert database.mode_suivi_effectif(
        bien={'id_societe': None, 'mode_suivi_override': ''},
        societe={'mode_suivi_defaut': 'Suivi locatif limite'},
    ) == 'suivi_locatif_limite'

    with pytest.raises(ValueError):
        database.normaliser_mode_suivi('gestion_deleguee')
