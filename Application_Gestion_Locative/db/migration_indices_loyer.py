"""Documentation retirée de la version publique."""
import sqlite3
from decimal import Decimal, InvalidOperation

ID_MIGRATION = '20261224_indices_icc'

SOURCE_SERIE_ILC = 'https://www.insee.fr/fr/statistiques/serie/001532540'
SOURCE_SERIE_ILAT = 'https://www.insee.fr/fr/statistiques/serie/001617112'
SOURCE_SERIE_ICC = 'https://www.insee.fr/fr/statistiques/serie/000008630'

SEMIS_ILAT = (
    ('T1', 2014, '107.38', None, None),
    ('T2', 2014, '107.44', None, None),
    ('T3', 2014, '107.62', None, None),
    ('T4', 2014, '107.80', None, None),
    ('T1', 2015, '107.69', None, None),
    ('T2', 2015, '107.86', None, None),
    ('T3', 2015, '107.98', None, None),
    ('T4', 2015, '108.16', None, None),
    ('T1', 2016, '108.20', None, None),
    ('T2', 2016, '108.41', None, None),
    ('T3', 2016, '108.69', None, None),
    ('T4', 2016, '108.94', None, None),
    ('T1', 2017, '109.41', None, None),
    ('T2', 2017, '109.89', None, None),
    ('T3', 2017, '110.36', None, None),
    ('T4', 2017, '110.88', None, None),
    ('T1', 2018, '111.45', None, None),
    ('T2', 2018, '112.01', None, None),
    ('T3', 2018, '112.74', None, None),
    ('T4', 2018, '113.30', None, None),
    ('T1', 2019, '113.88', None, None),
    ('T2', 2019, '114.47', None, None),
    ('T3', 2019, '114.85', None, None),
    ('T4', 2019, '115.43', None, None),
    ('T1', 2020, '115.53', None, None),
    ('T2', 2020, '114.33', None, None),
    ('T3', 2020, '114.23', None, None),
    ('T4', 2020, '114.06', None, None),
    ('T1', 2021, '114.87', None, None),
    ('T2', 2021, '116.46', None, None),
    ('T3', 2021, '117.61', None, None),
    ('T4', 2021, '118.97', None, None),
    ('T1', 2022, '120.73', None, None),
    ('T2', 2022, '122.65', None, None),
    ('T3', 2022, '124.53', None, None),
    ('T4', 2022, '126.66', None, None),
    ('T1', 2023, '128.59', None, None),
    ('T2', 2023, '130.64', None, None),
    ('T3', 2023, '132.15', None, None),
    ('T4', 2023, '133.69', None, None),
    ('T1', 2024, '135.13', None, None),
    ('T2', 2024, '136.45', None, None),
    ('T3', 2024, '137.12', None, None),
    ('T4', 2024, '137.29', None, None),
    ('T1', 2025, '137.29', None, None),
    ('T2', 2025, '137.15', None, None),
    ('T3', 2025, '137.07', None, None),
    ('T4', 2025, '137.21', None, None),
    ('T1', 2026, '137.42', '2026-06-24', '155'),
    ('T2', 2026, '138.01', '2026-09-23', '228'),
    ('T3', 2026, '138.82', '2026-12-16', '303'),
)
SEMIS_ICC = (
    ('T1', 2014, '1648', None, None),
    ('T2', 2014, '1621', None, None),
    ('T3', 2014, '1627', None, None),
    ('T4', 2014, '1625', None, None),
    ('T1', 2015, '1632', None, None),
    ('T2', 2015, '1614', None, None),
    ('T3', 2015, '1608', None, None),
    ('T4', 2015, '1629', None, None),
    ('T1', 2016, '1615', None, None),
    ('T2', 2016, '1622', None, None),
    ('T3', 2016, '1643', None, None),
    ('T4', 2016, '1645', None, None),
    ('T1', 2017, '1650', None, None),
    ('T2', 2017, '1664', None, None),
    ('T3', 2017, '1670', None, None),
    ('T4', 2017, '1667', None, None),
    ('T1', 2018, '1671', None, None),
    ('T2', 2018, '1699', None, None),
    ('T3', 2018, '1733', None, None),
    ('T4', 2018, '1703', None, None),
    ('T1', 2019, '1728', None, None),
    ('T2', 2019, '1746', None, None),
    ('T3', 2019, '1746', None, None),
    ('T4', 2019, '1769', None, None),
    ('T1', 2020, '1770', None, None),
    ('T2', 2020, '1753', None, None),
    ('T3', 2020, '1765', None, None),
    ('T4', 2020, '1795', None, None),
    ('T1', 2021, '1822', None, None),
    ('T2', 2021, '1821', None, None),
    ('T3', 2021, '1886', None, None),
    ('T4', 2021, '1886', None, None),
    ('T1', 2022, '1948', None, None),
    ('T2', 2022, '1966', None, None),
    ('T3', 2022, '2037', None, None),
    ('T4', 2022, '2052', None, None),
    ('T1', 2023, '2077', None, None),
    ('T2', 2023, '2123', None, None),
    ('T3', 2023, '2106', None, None),
    ('T4', 2023, '2162', None, None),
    ('T1', 2024, '2227', None, None),
    ('T2', 2024, '2205', None, None),
    ('T3', 2024, '2143', None, None),
    ('T4', 2024, '2108', None, None),
    ('T1', 2025, '2146', None, None),
    ('T2', 2025, '2086', None, None),
    ('T3', 2025, '2056', None, None),
    ('T4', 2025, '2058', None, None),
    ('T1', 2026, '2084', None, None),
    ('T2', 2026, '2103', None, None),
    ('T3', 2026, '2113', '2026-12-16', '304'),
)
SEMIS_ILC = (
    ('T1', 2014, '108.50', None, None),
    ('T2', 2014, '108.50', None, None),
    ('T3', 2014, '108.52', None, None),
    ('T4', 2014, '108.47', None, None),
    ('T1', 2015, '108.32', None, None),
    ('T2', 2015, '108.38', None, None),
    ('T3', 2015, '108.38', None, None),
    ('T4', 2015, '108.41', None, None),
    ('T1', 2016, '108.40', None, None),
    ('T2', 2016, '108.40', None, None),
    ('T3', 2016, '108.56', None, None),
    ('T4', 2016, '108.91', None, None),
    ('T1', 2017, '109.46', None, None),
    ('T2', 2017, '110.00', None, None),
    ('T3', 2017, '110.78', None, None),
    ('T4', 2017, '111.33', None, None),
    ('T1', 2018, '111.87', None, None),
    ('T3', 2018, '113.45', None, None),
    ('T2', 2019, '115.21', None, None),
    ('T3', 2019, '115.60', None, None),
    ('T3', 2026, '138.50', '2026-12-16', '302'),
)

_TABLES = {
    'contrats_indexation_commerciale': {
        'colonnes': ['id_locataire', 'type_indexation', 'indice', 'trimestre', 'base_trimestre', 'base_annee',
                     'base_valeur', 'jour_indexation', 'mois_indexation', 'de_plein_droit', 'unite_loyer',
                     'loyer_base', 'plafond_contractuel_pct', 'clause_hausse_seule', 'reference_bail', 'modifie_le'],
        'structure': 'PRAGMA table_info(contrats_indexation_commerciale)',
        'creer': """
            CREATE TABLE contrats_indexation_commerciale_icc (
                id_locataire            TEXT PRIMARY KEY REFERENCES locataires(id_locataire),
                type_indexation         TEXT NOT NULL CHECK (type_indexation IN ('echelle_mobile', 'triennale_L145-38')),
                indice                  TEXT NOT NULL CHECK (indice IN ('ILC', 'ILAT', 'ICC')),
                trimestre               TEXT NOT NULL CHECK (trimestre IN ('T1', 'T2', 'T3', 'T4')),
                base_trimestre          TEXT NOT NULL CHECK (base_trimestre IN ('T1', 'T2', 'T3', 'T4')),
                base_annee              INTEGER NOT NULL,
                base_valeur             TEXT NOT NULL,
                jour_indexation         INTEGER,
                mois_indexation         INTEGER,
                de_plein_droit          INTEGER,
                unite_loyer             TEXT NOT NULL CHECK (unite_loyer IN ('mois', 'trimestre', 'an')),
                loyer_base              INTEGER NOT NULL,
                plafond_contractuel_pct TEXT,
                clause_hausse_seule     INTEGER NOT NULL DEFAULT 0,
                reference_bail          TEXT NOT NULL DEFAULT '',
                modifie_le              TEXT NOT NULL DEFAULT ''
            )
        """,
        'copier': """
            INSERT INTO contrats_indexation_commerciale_icc
                (id_locataire, type_indexation, indice, trimestre, base_trimestre, base_annee, base_valeur,
                 jour_indexation, mois_indexation, de_plein_droit, unite_loyer, loyer_base, plafond_contractuel_pct,
                 clause_hausse_seule, reference_bail, modifie_le)
            SELECT id_locataire, type_indexation, indice, trimestre, base_trimestre, base_annee, base_valeur,
                   jour_indexation, mois_indexation, de_plein_droit, unite_loyer, loyer_base, plafond_contractuel_pct,
                   clause_hausse_seule, reference_bail, modifie_le
              FROM contrats_indexation_commerciale
        """,
        'lire_ancienne': """
            SELECT id_locataire, type_indexation, indice, trimestre, base_trimestre, base_annee, base_valeur,
                   jour_indexation, mois_indexation, de_plein_droit, unite_loyer, loyer_base, plafond_contractuel_pct,
                   clause_hausse_seule, reference_bail, modifie_le
              FROM contrats_indexation_commerciale ORDER BY id_locataire
        """,
        'lire_neuve': """
            SELECT id_locataire, type_indexation, indice, trimestre, base_trimestre, base_annee, base_valeur,
                   jour_indexation, mois_indexation, de_plein_droit, unite_loyer, loyer_base, plafond_contractuel_pct,
                   clause_hausse_seule, reference_bail, modifie_le
              FROM contrats_indexation_commerciale_icc ORDER BY id_locataire
        """,
        'supprimer': 'DROP TABLE contrats_indexation_commerciale',
        'renommer': 'ALTER TABLE contrats_indexation_commerciale_icc RENAME TO contrats_indexation_commerciale',
    },
    'series_ilc_verifiees': {
        'colonnes': ['indice', 'trimestre', 'annee', 'valeur', 'publie_le', 'numero_ir', 'source', 'verifie'],
        'structure': 'PRAGMA table_info(series_ilc_verifiees)',
        'creer': """
            CREATE TABLE series_ilc_verifiees_icc (
                indice    TEXT NOT NULL CHECK (indice IN ('ILC', 'ILAT', 'ICC')),
                trimestre TEXT NOT NULL CHECK (trimestre IN ('T1', 'T2', 'T3', 'T4')),
                annee     INTEGER NOT NULL,
                valeur    TEXT NOT NULL,
                publie_le TEXT,
                numero_ir TEXT,
                source    TEXT NOT NULL,
                verifie   INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (indice, trimestre, annee)
            )
        """,
        'copier': """
            INSERT INTO series_ilc_verifiees_icc
                (indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie)
            SELECT indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie
              FROM series_ilc_verifiees
        """,
        'lire_ancienne': """
            SELECT indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie
              FROM series_ilc_verifiees ORDER BY indice, trimestre, annee
        """,
        'lire_neuve': """
            SELECT indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie
              FROM series_ilc_verifiees_icc ORDER BY indice, trimestre, annee
        """,
        'supprimer': 'DROP TABLE series_ilc_verifiees',
        'renommer': 'ALTER TABLE series_ilc_verifiees_icc RENAME TO series_ilc_verifiees',
    },
}

def _lire_lignes(conn, requete):
    """Documentation retirée de la version publique."""
    return [tuple(r) for r in conn.execute(requete)]

def _elargir(conn, table):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    if ligne is None:
        raise RuntimeError(f'{table} : table absente, mise à jour impossible.')
    if "'ICC'" in ligne[0]:
        return
    requetes = _TABLES[table]
    if [r[1] for r in conn.execute(requetes['structure'])] != requetes['colonnes']:
        raise RuntimeError(f"{table} : colonnes inattendues, rien n'est changé.")
    conn.execute(requetes['creer'])
    try:
        conn.execute(requetes['copier'])
    except sqlite3.IntegrityError as exc:
        raise RuntimeError(f"{table} : une ligne ne se recopie pas (fiche liée absente), rien n'est changé.") from exc
    if _lire_lignes(conn, requetes['lire_neuve']) != _lire_lignes(conn, requetes['lire_ancienne']):
        raise RuntimeError(f"{table} : la copie diffère de l'original, rien n'est changé.")
    conn.execute(requetes['supprimer'])
    conn.execute(requetes['renommer'])

def _meme_valeur(a, b):
    """Documentation retirée de la version publique."""
    try:
        return Decimal(str(a).strip().replace(',', '.')) == Decimal(str(b).strip().replace(',', '.'))
    except InvalidOperation:
        return False

def _temoin(conn, indice, entite_id, existante, officielle):
    """Documentation retirée de la version publique."""
    type_action = f'conflit_indice_{indice.lower()}'
    avant = f'valeur gardee {existante}'
    apres = f'valeur officielle INSEE {officielle} non ecrite'
    deja = conn.execute("SELECT 1 FROM journal_audit WHERE type_action=? AND entite_id=? AND detail_avant=? "
                        "AND detail_apres=?", (type_action, entite_id, avant, apres)).fetchone()
    if deja:
        return
    conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, "
                 "detail_apres) VALUES (?, 'indice_ilc', ?, ?, ?, ?)",
                 (type_action, entite_id,
                  f'{entite_id} : la valeur saisie est differente de la valeur INSEE ; elle est conservee '
                  f'(migration {ID_MIGRATION}).', avant, apres))

def _semer(conn):
    for indice, source, semis in (('ILAT', SOURCE_SERIE_ILAT, SEMIS_ILAT), ('ICC', SOURCE_SERIE_ICC, SEMIS_ICC),
                                  ('ILC', SOURCE_SERIE_ILC, SEMIS_ILC)):
        for trimestre, annee, valeur, publie_le, numero_ir in semis:
            existante = conn.execute("SELECT valeur FROM series_ilc_verifiees WHERE indice=? AND trimestre=? "
                                     "AND annee=?", (indice, trimestre, annee)).fetchone()
            if existante is None:
                conn.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, "
                             "numero_ir, source, verifie) VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
                             (indice, trimestre, annee, valeur, publie_le, numero_ir, source))
            elif not _meme_valeur(existante[0], valeur):
                _temoin(conn, indice, f'{indice}-{trimestre}-{annee}', existante[0], valeur)

def migrer_indices_icc(conn):
    """Documentation retirée de la version publique."""
    conn.execute('SAVEPOINT indices_icc')
    try:
        for table in _TABLES:
            _elargir(conn, table)
        _semer(conn)
    except BaseException:
        conn.execute('ROLLBACK TO SAVEPOINT indices_icc')
        conn.execute('RELEASE SAVEPOINT indices_icc')
        raise
    conn.execute('RELEASE SAVEPOINT indices_icc')
