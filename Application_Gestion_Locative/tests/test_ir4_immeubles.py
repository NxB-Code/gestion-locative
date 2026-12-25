"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.biens_immeubles import (
    MIGRATION_ID, biens_de_l_immeuble, immeuble_du_bien, migrer_ir4_bien_principal, rattachements_de,
)
from db.fiscal import get_synthese_2072
from tests.ir4_outils import N, SOC, bien, rattacher, semer_x, sql

AUTRE = 'SOC-AUTRE'

def _lire(db, id_societe):
    conn = sqlite3.connect(db)
    try:
        return rattachements_de(conn, id_societe)
    finally:
        conn.close()

def _semer_biens(db, rattachements, societe_bien=None):
    """Documentation retirée de la version publique."""
    for id_soc in (SOC, AUTRE):
        sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive, forme_juridique) "
                "VALUES (?, ?, 'IR', 0, 'SCI')", (id_soc, 'SCI ' + id_soc))
    for id_bien in ('LOG', 'GAR', 'GAR0', 'B2'):
        bien(db, id_bien, (societe_bien or {}).get(id_bien, SOC))
    for id_bien, valeur in rattachements.items():
        rattacher(db, id_bien, valeur)

ETATS_PLANTES = [
    ('rattachement_simple', {'GAR': 'LOG'}, None, {'GAR': 'LOG'}),
    ('profondeur_2_plantee', {'GAR': 'LOG', 'GAR0': 'GAR'}, None, {'GAR': 'LOG'}),
    ('principal_inconnu', {'GAR0': 'AILLEURS'}, None, {}),
    ('principal_d_une_autre_societe', {'GAR0': 'LOG'}, {'LOG': AUTRE}, {}),
    ('cycle', {'GAR': 'GAR0', 'GAR0': 'GAR'}, None, {}),
    ('chaine_vide_plantee_sur_le_principal', {'LOG': '', 'GAR': 'LOG'}, None, {'GAR': 'LOG'}),
    ('chaine_vide_plantee_sur_un_bien', {'GAR': ''}, None, {}),

    ('espace_plante_sur_le_principal', {'LOG': ' ', 'GAR': 'LOG'}, None, {'GAR': 'LOG'}),
    ('tabulation_plantee_sur_le_principal', {'LOG': '\t', 'GAR': 'LOG'}, None, {'GAR': 'LOG'}),
    ('espaces_plantes_sur_un_bien', {'GAR': '   '}, None, {}),
    ('principal_entoure_d_espaces', {'GAR': ' LOG '}, None, {'GAR': 'LOG'}),
    ('deux_rattaches_au_meme_principal', {'GAR': 'LOG', 'GAR0': 'LOG'}, None, {'GAR': 'LOG', 'GAR0': 'LOG'}),
]

@pytest.mark.parametrize('nom, plantes, societes, attendu', ETATS_PLANTES, ids=[e[0] for e in ETATS_PLANTES])
def test_c8_lecteur_defensif_etats_plantes(db_test, nom, plantes, societes, attendu):
    _semer_biens(db_test, plantes, societes)
    assert _lire(db_test, SOC) == attendu

def test_c8_le_principal_archive_reste_effectif_et_un_bien_archive_est_lu(db_test):
    _semer_biens(db_test, {'GAR': 'LOG'})
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien IN ('LOG', 'GAR0')")
    assert _lire(db_test, SOC) == {'GAR': 'LOG'}

def test_c8_le_lecteur_ne_lit_que_les_biens_de_la_societe(db_test):
    _semer_biens(db_test, {'GAR': 'LOG'}, {'B2': AUTRE})
    sql(db_test, "UPDATE biens SET id_bien_principal = 'B2' WHERE id_bien = 'GAR0'")
    assert _lire(db_test, SOC) == {'GAR': 'LOG'}
    assert _lire(db_test, AUTRE) == {}
    assert _lire(db_test, 'INCONNUE') == {}

def test_c8_chaine_vide_plantee_sur_le_principal_garde_trois_lignes_au_cadre_iv(db_test):
    """Documentation retirée de la version publique."""
    semer_x(db_test)
    sql(db_test, "UPDATE biens SET id_bien_principal = '' WHERE id_bien = 'LOG'")
    rattacher(db_test, 'GAR', 'LOG')
    assert [i['id_bien'] for i in get_synthese_2072(SOC, N)['immeubles']] == ['B2', 'B3', 'LOG']
    rattacher(db_test, 'GAR', '')
    assert [i['id_bien'] for i in get_synthese_2072(SOC, N)['immeubles']] == ['B2', 'B3', 'GAR', 'LOG']

def test_c8_rattachement_sans_effet_donne_une_ligne_par_bien(db_test):
    semer_x(db_test)
    rattacher(db_test, 'GAR', 'AILLEURS')
    assert [i['id_bien'] for i in get_synthese_2072(SOC, N)['immeubles']] == ['B2', 'B3', 'GAR', 'LOG']
    assert get_synthese_2072(SOC, N)['rattachement_existe'] is False

def test_c8_le_check_interdit_un_bien_rattache_a_lui_meme(db_test):
    _semer_biens(db_test, {})
    conn = sqlite3.connect(db_test)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE biens SET id_bien_principal = 'GAR' WHERE id_bien = 'GAR'")
        conn.execute("UPDATE biens SET id_bien_principal = 'LOG' WHERE id_bien = 'GAR'")
        conn.execute("UPDATE biens SET id_bien_principal = NULL WHERE id_bien = 'GAR'")
    finally:
        conn.close()

def test_la_cle_de_regroupement_et_la_liste_des_biens_de_l_immeuble():
    rattachements = {'GAR': 'LOG', 'CAV': 'LOG'}
    assert immeuble_du_bien('GAR', rattachements) == 'LOG'
    assert immeuble_du_bien('LOG', rattachements) == 'LOG'
    assert immeuble_du_bien('B2', rattachements) == 'B2'
    assert immeuble_du_bien('GAR', {}) == 'GAR'

    assert biens_de_l_immeuble('LOG', ['LOG', 'GAR', 'CAV', 'B2'], rattachements) == ['LOG', 'CAV', 'GAR']
    assert biens_de_l_immeuble('B2', ['LOG', 'GAR', 'CAV', 'B2'], rattachements) == ['B2']
    assert biens_de_l_immeuble('AAA', ['ZZZ', 'AAA', 'MMM'], {'ZZZ': 'AAA', 'MMM': 'AAA'}) == ['AAA', 'MMM', 'ZZZ']

def _base_de_master(db):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute('ALTER TABLE biens DROP COLUMN id_bien_principal')
    conn.execute('DELETE FROM schema_migrations WHERE id = ?', (MIGRATION_ID,))
    conn.commit()
    return conn

def _instantane_biens(conn):
    colonnes = [r[1] for r in conn.execute('PRAGMA table_info(biens)') if r[1] != 'id_bien_principal']
    return conn.execute(f"SELECT {', '.join(colonnes)} FROM biens ORDER BY id_bien").fetchall()

def test_c18_migration_deux_demarrages_sur_base_de_master_aucune_ecriture_aucun_drop(db_test):
    from db.schema import _appliquer_migrations_versionnees
    semer_x(db_test)
    conn = _base_de_master(db_test)
    colonnes0 = [r[1] for r in conn.execute('PRAGMA table_info(biens)')]
    assert 'id_bien_principal' not in colonnes0
    avant = _instantane_biens(conn)
    declencheurs0 = sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'"))
    instructions = []
    conn.set_trace_callback(instructions.append)
    _appliquer_migrations_versionnees(conn)
    sql_apres_1 = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'biens'").fetchone()[0]
    _appliquer_migrations_versionnees(conn)
    conn.set_trace_callback(None)
    assert [r[1] for r in conn.execute('PRAGMA table_info(biens)')] == colonnes0 + ['id_bien_principal']
    assert conn.execute("SELECT sql FROM sqlite_master WHERE name = 'biens'").fetchone()[0] == sql_apres_1
    assert _instantane_biens(conn) == avant
    assert {r[0] for r in conn.execute('SELECT id_bien_principal FROM biens')} == {None}
    assert sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")) == declencheurs0
    ecritures = [i for i in instructions if i.strip().split(None, 1)[0].upper() in ('INSERT', 'UPDATE', 'DELETE', 'DROP')
                 and 'schema_migrations' not in i]
    assert ecritures == [], ecritures
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (MIGRATION_ID,)).fetchone()[0] == 1
    conn.close()

def test_c18_la_migration_seule_est_idempotente_et_pose_le_check(db_test):
    conn = _base_de_master(db_test)
    migrer_ir4_bien_principal(conn)
    ddl = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'biens'").fetchone()[0]
    erreur = None
    try:
        migrer_ir4_bien_principal(conn)
    except sqlite3.OperationalError as exc:
        erreur = str(exc)
    assert erreur is None, erreur
    assert conn.execute("SELECT sql FROM sqlite_master WHERE name = 'biens'").fetchone()[0] == ddl
    colonne = [r for r in conn.execute('PRAGMA table_info(biens)') if r[1] == 'id_bien_principal']
    assert len(colonne) == 1 and (colonne[0][2], colonne[0][3], colonne[0][4]) == ('TEXT', 0, None)
    assert 'id_bien_principal <> id_bien' in ddl
    conn.close()

def test_c18_gabarit_egal_a_la_migration(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    gabarit = [r[1:] for r in conn.execute('PRAGMA table_info(biens)') if r[1] == 'id_bien_principal']
    conn.close()
    reconstruite = _base_de_master(db_test)
    migrer_ir4_bien_principal(reconstruite)
    migree = [r[1:] for r in reconstruite.execute('PRAGMA table_info(biens)') if r[1] == 'id_bien_principal']
    reconstruite.close()
    assert gabarit == migree and len(gabarit) == 1

def test_c18_position_relative_apres_cpt2(db_test):
    from db.migration_remise_loyer import ID_MIGRATION as ID_CPT2
    from db.schema import MIGRATIONS_VERSIONNEES
    identifiants = [m[0] for m in MIGRATIONS_VERSIONNEES]
    assert identifiants.index(MIGRATION_ID) > identifiants.index(ID_CPT2)
    assert identifiants.count(MIGRATION_ID) == 1
    migration = next(m for m in MIGRATIONS_VERSIONNEES if m[0] == MIGRATION_ID)
    assert migration[1] is migrer_ir4_bien_principal and migration[2] is False

def test_c18_aucun_declencheur_neuf_sur_biens(db_test):
    conn = sqlite3.connect(db_test)
    declencheurs = [(r[0], r[1]) for r in conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger'")]
    conn.close()
    assert not [nom for nom, ddl in declencheurs if 'id_bien_principal' in (ddl or '')]
