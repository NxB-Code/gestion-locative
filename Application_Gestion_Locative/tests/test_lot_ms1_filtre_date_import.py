"""Documentation retirée de la version publique."""
import io
import sqlite3

import pytest

ID_SOCIETE = 'SOC-MS1-TEST'

LIGNES_CSV = [
    ('2024-06-15', 'Loyer ancien 2024', '700'),
    ('2025-12-31', 'Loyer fin 2025', '700'),
    ('2026-01-01', 'Loyer janvier 2026', '700'),
    ('2026-02-01', 'Loyer fevrier 2026', '700'),
    ('2026-03-01', 'Loyer mars 2026', '700'),
]

def _csv_bytes(lignes=LIGNES_CSV):
    entetes = ['Date', 'Libelle', 'Montant']
    lignes_txt = [';'.join(entetes)]
    for date_op, libelle, montant in lignes:
        lignes_txt.append(f'{date_op};{libelle};{montant}')
    return ('\n'.join(lignes_txt) + '\n').encode('utf-8')

def _seed_societe(db_test, id_societe=ID_SOCIETE):
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Test MS-1', 0)", (id_societe,),
    )
    conn.commit()
    conn.close()

def _upload(app_test, id_societe=ID_SOCIETE, date_seuil=None,
            importer_tout_historique=False, contenu=None):
    data = {
        'id_societe': id_societe,
        'fichier': (io.BytesIO(contenu or _csv_bytes()), 'releve.csv'),
    }
    if date_seuil is not None:
        data['date_seuil'] = date_seuil
    if importer_tout_historique:
        data['importer_tout_historique'] = '1'
    return app_test.post(
        '/rapprochement/upload', data=data,
        content_type='multipart/form-data', follow_redirects=True,
    )

def _lignes_en_base(db_test, id_societe=ID_SOCIETE):
    conn = sqlite3.connect(db_test)
    rows = conn.execute(
        "SELECT date_operation, libelle FROM releve_bancaire WHERE id_societe = ? "
        "ORDER BY date_operation", (id_societe,),
    ).fetchall()
    conn.close()
    return rows

def test_import_filtre_defaut_ignore_lignes_anterieures_a_2026(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)

    resp = _upload(app_test, date_seuil='2026-01-01')

    assert resp.status_code == 200
    rows = _lignes_en_base(db_test)
    assert len(rows) == 3
    dates_inserees = {r[0] for r in rows}
    assert dates_inserees == {'2026-01-01', '2026-02-01', '2026-03-01'}

    corps = resp.data.decode('utf-8', errors='replace')
    assert '2 ligne(s) antérieure(s) au 01/01/2026 ignorée(s)' in corps

def test_import_sans_champ_date_seuil_applique_le_defaut_2026_01_01(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)

    resp = _upload(app_test, date_seuil=None)

    assert resp.status_code == 200
    rows = _lignes_en_base(db_test)
    assert len(rows) == 3
    assert {r[0] for r in rows} == {'2026-01-01', '2026-02-01', '2026-03-01'}

def test_import_tout_historique_coche_desactive_le_filtre(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)

    resp = _upload(app_test, date_seuil='2026-01-01', importer_tout_historique=True)

    assert resp.status_code == 200
    rows = _lignes_en_base(db_test)
    assert len(rows) == 5
    corps = resp.data.decode('utf-8', errors='replace')
    assert 'ligne(s) antérieure(s)' not in corps

def test_import_seuil_personnalise_2026_03_01_respecte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)

    resp = _upload(app_test, date_seuil='2026-03-01')

    assert resp.status_code == 200
    rows = _lignes_en_base(db_test)
    assert len(rows) == 1
    assert rows[0][0] == '2026-03-01'
    corps = resp.data.decode('utf-8', errors='replace')
    assert '4 ligne(s) antérieure(s) au 01/03/2026 ignorée(s)' in corps

def test_reimport_meme_fichier_doublons_refuses_non_regression_hash(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe(db_test)
    contenu = _csv_bytes()

    premier = _upload(app_test, date_seuil='2026-01-01', contenu=contenu)
    assert premier.status_code == 200
    assert len(_lignes_en_base(db_test)) == 3

    second = _upload(app_test, date_seuil='2026-01-01', contenu=contenu)
    assert second.status_code == 200

    rows = _lignes_en_base(db_test)
    assert len(rows) == 3

    corps = second.data.decode('utf-8', errors='replace')
    assert '3 ligne(s) déjà enregistrée(s), non reprise(s).' in corps
    assert '2 ligne(s) antérieure(s) au 01/01/2026 ignorée(s)' in corps
