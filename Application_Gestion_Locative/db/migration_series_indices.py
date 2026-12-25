"""Documentation retirée de la version publique."""
from decimal import Decimal, InvalidOperation

ID_MIGRATION = '20261102_orc1_series_indices'

TERRITOIRES_IRL = ('continental', 'corse', 'article73')

IRL_COMPLEMENT = (
    (2026, 'T3', '2026-10-15', '148.06', '143.80', '145.21', 'https://www.insee.fr/fr/statistiques/9081853'),
)

SOURCE_SERIE_ILC = 'https://www.insee.fr/fr/statistiques/serie/001532540'

ILC_COMPLEMENT = (
    ('T2', 2018, '112.59'),
    ('T2', 2020, '115.42'), ('T3', 2020, '115.70'),
    ('T2', 2021, '118.41'), ('T3', 2021, '119.70'),
    ('T2', 2022, '123.65'), ('T3', 2022, '126.13'),
    ('T2', 2023, '131.81'), ('T3', 2023, '133.66'),
    ('T2', 2024, '136.72'), ('T3', 2024, '137.71'),
    ('T2', 2025, '136.81'), ('T3', 2025, '137.09'),
)

ILC_NUMERO_IR = ('T2', 2026, '137.16', '2026-09-23', '227')

def _meme_valeur(a, b):
    """Documentation retirée de la version publique."""
    try:
        return Decimal(str(a).strip().replace(',', '.')) == Decimal(str(b).strip().replace(',', '.'))
    except InvalidOperation:
        return False

def _temoin(conn, type_action, entite_type, entite_id, existante, officielle):
    """Documentation retirée de la version publique."""
    avant = f'valeur gardee {existante}'
    apres = f'valeur officielle INSEE {officielle} non ecrite'
    deja = conn.execute("SELECT 1 FROM journal_audit WHERE type_action=? AND entite_id=? AND detail_avant=? "
                        "AND detail_apres=?", (type_action, entite_id, avant, apres)).fetchone()
    if deja:
        return
    conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, "
                 "detail_apres) VALUES (?, ?, ?, ?, ?, ?)",
                 (type_action, entite_type, entite_id,
                  f'{entite_id} : la valeur saisie est differente de la valeur INSEE ; elle est conservee '
                  f'(migration {ID_MIGRATION}).', avant, apres))

def migrer_series_indices(conn):
    """Documentation retirée de la version publique."""
    for annee, trimestre, publication, *valeurs, source in IRL_COMPLEMENT:
        for territoire, valeur in zip(TERRITOIRES_IRL, valeurs):
            existante = conn.execute("SELECT valeur FROM series_irl_verifiees "
                                     "WHERE territoire=? AND trimestre=? AND annee=?",
                                     (territoire, trimestre, annee)).fetchone()
            if existante is None:
                conn.execute('INSERT INTO series_irl_verifiees VALUES (?,?,?,?,?,?,1)',
                             (territoire, trimestre, annee, valeur, publication, source))
            elif not _meme_valeur(existante[0], valeur):
                _temoin(conn, 'conflit_indice_irl', 'indice_irl', f'IRL-{trimestre}-{annee}-{territoire}',
                        existante[0], valeur)
    for trimestre, annee, valeur in ILC_COMPLEMENT:
        existante = conn.execute("SELECT valeur FROM series_ilc_verifiees "
                                 "WHERE indice='ILC' AND trimestre=? AND annee=?", (trimestre, annee)).fetchone()
        if existante is None:
            conn.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, "
                         "source, verifie) VALUES ('ILC', ?, ?, ?, NULL, NULL, ?, 1)",
                         (trimestre, annee, valeur, SOURCE_SERIE_ILC))
        elif not _meme_valeur(existante[0], valeur):
            _temoin(conn, 'conflit_indice_ilc', 'indice_ilc', f'ILC-{trimestre}-{annee}', existante[0], valeur)
    trimestre, annee, valeur, publication, numero = ILC_NUMERO_IR

    conn.execute("UPDATE series_ilc_verifiees SET numero_ir=? WHERE indice='ILC' AND trimestre=? AND annee=? "
                 "AND numero_ir IS NULL AND valeur=? AND publie_le=?",
                 (numero, trimestre, annee, valeur, publication))
