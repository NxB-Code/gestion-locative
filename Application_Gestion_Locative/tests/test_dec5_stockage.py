"""Documentation retirée de la version publique."""
import ast
import inspect
import re
import sqlite3
from pathlib import Path

import pytest

from db import releves_liasse as R
from db.releves_liasse import RefusReleve

RACINE = Path(__file__).resolve().parents[1]
SOURCE = (RACINE / 'db' / 'releves_liasse.py').read_text(encoding='utf-8')

DEBUT = '2025-01-01'
FIN = '2025-12-31'

@pytest.fixture
def conn(db_test):
    c = sqlite3.connect(db_test)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys = ON')
    _semer(c, 2025)
    yield c
    c.close()

def _poser_plancher(c, annee):
    c.execute("DELETE FROM parametres WHERE cle = 'annee_plancher_saisie' AND id_societe = ''")
    if annee is not None:
        c.execute("INSERT INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', ?, '')", (str(annee),))

def _semer(c, plancher):
    _poser_plancher(c, plancher)
    for ident, archive in (('SOC-A', 0), ('SOC-B', 0), ('SOC-X', 1)):
        c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, archive) "
                  "VALUES (?, ?, 'IR', 'SCI', ?)", (ident, 'Entité ' + ident, archive))

def _compte(c, table):
    return c.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]

def _journal(c):
    return c.execute("SELECT COUNT(*) FROM journal_audit WHERE entite_type = 'releves_liasse'").fetchone()[0]

def _entete(c, soc='SOC-A', nature='2072', debut=DEBUT, fin=FIN, presentation='cerfa', variante='initiale', annule=None, motif=''):
    """Documentation retirée de la version publique."""
    return c.execute("INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, variante, "
                     "annule_id, motif_annulation) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (soc, nature, debut, fin, presentation, variante, annule, motif)).lastrowid

def _case(c, releve, valeur=100, code='1', formulaire='2072-A1', portee='', colonne='N', remplace=None, retire=0, **extra):
    colonnes = dict(id_releve=releve, formulaire=formulaire, portee=portee, code_recu=code, colonne=colonne, valeur=valeur,
                    retire=retire, remplace_id=remplace)
    colonnes.update(extra)
    return c.execute(f"INSERT INTO releves_liasse_cases ({', '.join(colonnes)}) VALUES ({', '.join('?' * len(colonnes))})",
                     tuple(colonnes.values())).lastrowid

def _refuse(c, requete, params=(), message=None, type_erreur=sqlite3.IntegrityError):
    with pytest.raises(type_erreur) as exc:
        c.execute(requete, params)
    if message is not None:
        assert str(exc.value) == message
    return str(exc.value)

def test_m1_position_relative_en_fin_de_registre():
    from db.schema import MIGRATIONS_VERSIONNEES, ID_MIGRATION_CPT2_REMISE, MIGRATION_ID_IR4
    identifiants = [m[0] for m in MIGRATIONS_VERSIONNEES]
    assert identifiants.index(R.ID_MIGRATION) > identifiants.index(ID_MIGRATION_CPT2_REMISE)
    assert identifiants.index(ID_MIGRATION_CPT2_REMISE) < identifiants.index(MIGRATION_ID_IR4)
    assert identifiants.index(R.ID_MIGRATION) > identifiants.index(MIGRATION_ID_IR4)
    assert identifiants.count(R.ID_MIGRATION) == 1
    entree = next(m for m in MIGRATIONS_VERSIONNEES if m[0] == R.ID_MIGRATION)
    assert entree[1] is R.migrer_dec5_releves_liasse and entree[2] is False

def test_m1b_l_identifiant_colle_la_date():
    assert re.fullmatch(r'[0-9]{8}_dec5_releves_liasse', R.ID_MIGRATION)

NOMS_TABLES = ('releves_liasse', 'releves_liasse_cases')
NOMS_INDEX = ('idx_releves_liasse_cle', 'idx_releves_liasse_annule', 'idx_releves_liasse_cases_cle',
              'idx_releves_liasse_cases_releve')

def _objets(c):
    return {(r[0], r[1]): r[2] for r in c.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE name LIKE '%releves_liasse%' AND name NOT LIKE 'sqlite_%'")}

def test_m2_objets_crees_et_idempotence(conn):
    objets = _objets(conn)
    assert {n for t, n in objets if t == 'table'} == set(NOMS_TABLES)
    assert {n for t, n in objets if t == 'index'} == set(NOMS_INDEX)
    declencheurs = {n for t, n in objets if t == 'trigger'}
    assert len(declencheurs) == 12 and declencheurs == {d[0] for d in R.DECLENCHEURS}
    assert sum(1 for d in R.DECLENCHEURS if d[1] == 'releves_liasse') == 5
    assert sum(1 for d in R.DECLENCHEURS if d[1] == 'releves_liasse_cases') == 7
    R.migrer_dec5_releves_liasse(conn)
    R.migrer_dec5_releves_liasse(conn)
    assert _objets(conn) == objets

    attendu = {
        'idx_releves_liasse_cle': ('releves_liasse', 0, ['id_societe', 'nature', 'periode_fin', 'variante']),
        'idx_releves_liasse_annule': ('releves_liasse', 1, ['annule_id']),
        'idx_releves_liasse_cases_cle': ('releves_liasse_cases', 1, ['id_releve', 'formulaire', 'portee', 'code_recu', 'colonne']),
        'idx_releves_liasse_cases_releve': ('releves_liasse_cases', 0, ['id_releve', 'formulaire'])}
    for nom, (table, unique, colonnes) in attendu.items():
        assert {x[1]: x[2] for x in conn.execute(f"PRAGMA index_list({table})")}[nom] == unique, nom
        assert [x[2] for x in conn.execute(f"PRAGMA index_info({nom})")] == colonnes, nom
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (R.ID_MIGRATION,)).fetchone()[0] == 1

def _retirer_nos_objets(c):
    for (type_objet, nom) in list(_objets(c)):
        if type_objet == 'trigger':
            c.execute(f'DROP TRIGGER {nom}')
    for nom in NOMS_INDEX:
        c.execute(f'DROP INDEX {nom}')
    c.execute('DROP TABLE releves_liasse_cases')
    c.execute('DROP TABLE releves_liasse')
    c.execute("DELETE FROM schema_migrations WHERE id = ?", (R.ID_MIGRATION,))

def _lignes_par_table(c):
    tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    return {t: c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}

def test_m3_base_ancienne_migree_sans_perte_ni_ecriture(conn):
    """Documentation retirée de la version publique."""
    from db.schema import _appliquer_migrations_versionnees
    conn.commit()
    _retirer_nos_objets(conn)
    conn.commit()
    avant = _lignes_par_table(conn)
    instructions = []
    conn.set_trace_callback(instructions.append)
    _appliquer_migrations_versionnees(conn)
    conn.set_trace_callback(None)
    conn.commit()
    apres = _lignes_par_table(conn)
    assert {t: n for t, n in apres.items() if t not in NOMS_TABLES + ('schema_migrations',)} == \
        {t: n for t, n in avant.items() if t != 'schema_migrations'}
    assert apres['schema_migrations'] == avant['schema_migrations'] + 1
    assert apres['releves_liasse'] == 0 and apres['releves_liasse_cases'] == 0
    ecritures = [i for i in instructions if i.strip().split(None, 1)[0].upper() in ('INSERT', 'UPDATE', 'DELETE', 'DROP')
                 and 'schema_migrations' not in i]
    assert ecritures == [], ecritures
    assert not [i for i in instructions if 'DROP' in i.upper()]
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (R.ID_MIGRATION,)).fetchone()[0] == 1
    assert {n for t, n in _objets(conn) if t == 'trigger'} == {d[0] for d in R.DECLENCHEURS}

def test_m4_la_migration_ne_touche_aucune_table_existante(conn):
    conn.commit()
    avant = {r[0]: r[1] for r in conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE name NOT LIKE '%releves_liasse%' AND name NOT LIKE 'sqlite_%'")}
    R.migrer_dec5_releves_liasse(conn)
    apres = {r[0]: r[1] for r in conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE name NOT LIKE '%releves_liasse%' AND name NOT LIKE 'sqlite_%'")}
    assert apres == avant

    source_migration = inspect.getsource(R.migrer_dec5_releves_liasse)
    assert not re.search(r'\b(DROP|DELETE|UPDATE|ALTER)\b', source_migration)

def test_m5_les_listes_du_module_egalent_les_check_en_sql_brut(conn):
    """Documentation retirée de la version publique."""
    for nature in R.NATURES_STOCKEES:
        _entete(conn, nature=nature)
    assert _compte(conn, 'releves_liasse') == len(R.NATURES_STOCKEES)
    for nature in ('2044', '2072 ', '2031-A', '', '2065-bis'):
        _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation) "
                      "VALUES ('SOC-A', ?, ?, ?, 'cerfa')", (nature, DEBUT, FIN))
    for rang, presentation in enumerate(R.PRESENTATIONS):
        _entete(conn, soc='SOC-B', presentation=presentation, fin='2025-%02d-28' % (rang + 1))
    _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation) "
                  "VALUES ('SOC-A', '2072', ?, ?, 'pdf')", (DEBUT, FIN))
    for variante in R.VARIANTES:
        _entete(conn, soc='SOC-B', nature='2031', variante=variante)
    for variante in ('Initiale', 'complementaire', ''):
        _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, variante) "
                      "VALUES ('SOC-A', '2065', ?, ?, 'cerfa', ?)", (DEBUT, FIN, variante))
    assert R.VARIANTES == ('initiale', 'rectificative') and R.PRESENTATIONS_SAISIE == ('cerfa', 'cabinet')
    assert R.PRESENTATIONS == ('cerfa', 'cabinet', 'edi') and R.SOURCES == ('saisie', 'import')

def test_m6_variante_par_defaut_initiale_en_sql_brut(conn):
    conn.execute("INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation) "
                 "VALUES ('SOC-A', '2072', ?, ?, 'cerfa')", (DEBUT, FIN))
    assert conn.execute("SELECT variante, source, empreinte_fichier, note, annule_id FROM releves_liasse").fetchone()[:] == \
        ('initiale', 'saisie', '', '', None)
    assert re.search(r"variante\s+TEXT NOT NULL DEFAULT 'initiale' CHECK \(variante IN \('initiale', 'rectificative'\)\)",
                     _objets(conn)[('table', 'releves_liasse')])

@pytest.mark.parametrize('debut, fin', [
    ('2025-02-30', '2025-12-31'), ('2025-01-01', '2025-13-01'), ('2025-1-1', '2025-12-31'), ('25-01-01', '2025-12-31'),
    ('2025/01/01', '2025-12-31'), ('', '2025-12-31'), ('2025-01-01', '2025-12-31 '), ('2025-12-31', '2025-01-01'),
    (None, '2025-12-31'), ('2025-01-01', None)])
def test_m7_dates_refusees_en_sql_brut(conn, debut, fin):
    _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation) "
                  "VALUES ('SOC-A', '2072', ?, ?, 'cerfa')", (debut, fin))
    assert _compte(conn, 'releves_liasse') == 0

def test_m8_note_empreinte_et_motif_en_sql_brut(conn):
    base = "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, {}) VALUES ('SOC-A', '2072', ?, ?, 'cerfa', ?)"
    _refuse(conn, base.format('note'), (DEBUT, FIN, 'x' * 201))
    conn.execute(base.format('note'), (DEBUT, FIN, 'x' * 200))
    conn.execute("DELETE FROM releves_liasse WHERE 0")
    for source, empreinte in (('saisie', 'a' * 64), ('import', ''), ('import', 'a' * 63), ('import', 'a' * 65), ('autre', '')):
        _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, variante, source, "
                      "empreinte_fichier) VALUES ('SOC-B', '2072', ?, ?, 'edi', 'initiale', ?, ?)", (DEBUT, FIN, source, empreinte))
    conn.execute("INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, variante, source, "
                 "empreinte_fichier) VALUES ('SOC-B', '2072', ?, ?, 'edi', 'initiale', 'import', ?)", (DEBUT, FIN, 'a' * 64))
    cible = conn.execute("SELECT id FROM releves_liasse WHERE note = ?", ('x' * 200,)).fetchone()[0]
    for motif in ('', '   ', '\t\n', ' ', '  ', '   '):
        _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, annule_id, "
                      "motif_annulation) VALUES ('SOC-A', '2072', ?, ?, 'cerfa', ?, ?)", (DEBUT, FIN, cible, motif))
    conn.execute("INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, annule_id, "
                 "motif_annulation) VALUES ('SOC-A', '2072', ?, ?, 'cerfa', ?, 'erreur de période')", (DEBUT, FIN, cible))

def test_m9_check_des_cases_en_sql_brut(conn):
    r = _entete(conn)
    assert _case(conn, r, code='ok')
    mauvaises = [dict(formulaire=''), dict(formulaire='x' * 21), dict(formulaire=' 2072-A1'), dict(portee='p' * 61),
                 dict(code='x' * 31, valeur=1), dict(code='', valeur=1), dict(code=' 5'), dict(code='5 '), dict(libelle_lu='l' * 81),
                 dict(colonne='N-2'), dict(colonne=''), dict(genre='texte'), dict(retire=2), dict(retire=-1),
                 dict(valeur=None), dict(valeur=1.5), dict(valeur='abc'), dict(retire=1, valeur=5, remplace=None),
                 dict(retire=1, valeur=None, remplace=None)]
    for numero, defaut in enumerate(mauvaises):
        valeurs = dict(code='c%d' % numero, valeur=10)
        valeurs.update(defaut)
        with pytest.raises(sqlite3.IntegrityError):
            _case(conn, r, **valeurs)
    bords = [dict(formulaire='x' * 20), dict(portee='p' * 60), dict(code='x' * 30), dict(libelle_lu='l' * 80), dict(colonne='N-1'),
             dict(genre='nombre'), dict(valeur=-7), dict(valeur=0)]
    for numero, defaut in enumerate(bords):
        valeurs = dict(code='b%d' % numero, valeur=10)
        valeurs.update(defaut)
        _case(conn, r, **valeurs)
    assert _compte(conn, 'releves_liasse_cases') == 1 + len(bords)

def test_m10_cle_etrangere(conn):
    with pytest.raises(sqlite3.IntegrityError):
        _entete(conn, soc='SOC-INCONNUE')
    with pytest.raises(sqlite3.IntegrityError):
        _case(conn, 9999)
    r = _entete(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _case(conn, r, remplace=9999, retire=1, valeur=None)

def test_t1_entete_ne_se_modifie_ni_ne_se_supprime(conn):
    r = _entete(conn)
    _refuse(conn, "UPDATE releves_liasse SET note = 'x' WHERE id = ?", (r,), R.MSG_ENTETE_FIXE)
    _refuse(conn, "UPDATE OR REPLACE releves_liasse SET note = 'x' WHERE id = ?", (r,), R.MSG_ENTETE_FIXE)
    _refuse(conn, "UPDATE releves_liasse SET variante = 'rectificative' WHERE id = ?", (r,), R.MSG_ENTETE_FIXE)
    _refuse(conn, "DELETE FROM releves_liasse WHERE id = ?", (r,), R.MSG_ENTETE_FIXE)
    assert conn.execute("SELECT note, variante FROM releves_liasse WHERE id = ?", (r,)).fetchone()[:] == ('', 'initiale')

def test_t2_case_ne_se_modifie_ni_ne_se_supprime(conn):
    c = _case(conn, _entete(conn))
    _refuse(conn, "UPDATE releves_liasse_cases SET valeur = 5 WHERE id = ?", (c,), R.MSG_CASE_FIXE)
    _refuse(conn, "UPDATE OR REPLACE releves_liasse_cases SET valeur = 5 WHERE id = ?", (c,), R.MSG_CASE_FIXE)
    _refuse(conn, "DELETE FROM releves_liasse_cases WHERE id = ?", (c,), R.MSG_CASE_FIXE)
    assert conn.execute("SELECT valeur FROM releves_liasse_cases WHERE id = ?", (c,)).fetchone()[0] == 100

def test_t3_insert_or_replace_ne_remplace_rien(conn):
    r = _entete(conn)
    c = _case(conn, r)

    _refuse(conn, "INSERT OR REPLACE INTO releves_liasse (id, id_societe, nature, periode_debut, periode_fin, presentation) "
                  "VALUES (?, 'SOC-B', '2031', ?, ?, 'cerfa')", (r, DEBUT, FIN))
    _refuse(conn, "INSERT OR REPLACE INTO releves_liasse_cases (id, id_releve, formulaire, portee, code_recu, valeur) "
                  "VALUES (?, ?, '2072-A1', '', 'zz', 1)", (c, r))

    _refuse(conn, "INSERT OR REPLACE INTO releves_liasse_cases (id_releve, formulaire, portee, code_recu, colonne, valeur) "
                  "VALUES (?, '2072-A1', '', '1', 'N', 7)", (r,), 'Cette case est déjà saisie dans cette liasse reçue : corrigez-la.')
    _refuse(conn, "INSERT OR REPLACE INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation) "
                  "VALUES ('SOC-A', '2072', ?, ?, 'cabinet')", (DEBUT, FIN), R.MSG_ENTETE_DOUBLON)
    _refuse(conn, "INSERT OR IGNORE INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation) "
                  "VALUES ('SOC-A', '2072', ?, ?, 'cabinet')", (DEBUT, FIN), R.MSG_ENTETE_DOUBLON)
    assert conn.execute("SELECT valeur FROM releves_liasse_cases WHERE id = ?", (c,)).fetchone()[0] == 100
    assert conn.execute("SELECT presentation FROM releves_liasse WHERE id = ?", (r,)).fetchone()[0] == 'cerfa'
    for table in NOMS_TABLES:
        assert _compte(conn, table) == 1

    conn.execute("INSERT INTO releves_liasse (id, id_societe, nature, periode_debut, periode_fin, presentation) "
                 "VALUES (?, 'SOC-B', '2031', ?, ?, 'cerfa')", (r + 10, DEBUT, FIN))
    for identifiant in (0, -5):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO releves_liasse (id, id_societe, nature, periode_debut, periode_fin, presentation) "
                         "VALUES (?, 'SOC-B', '2065', ?, ?, 'cerfa')", (identifiant, DEBUT, FIN))

MSG_ID_ENTETE = 'Un relevé de liasse ne se remplace pas : annulez-le, puis saisissez-en un autre.'
MSG_ID_CASE = 'Une case saisie ne se remplace pas : corrigez-la par une ligne neuve.'

def test_t3b_id_deja_pris_sur_un_en_tete_sans_case(conn):
    """Documentation retirée de la version publique."""
    r = _entete(conn)
    ecrase = ("INSERT OR REPLACE INTO releves_liasse (id, id_societe, nature, periode_debut, periode_fin, presentation) "
              "VALUES (?, 'SOC-B', ?, ?, ?, 'cabinet')")
    _refuse(conn, ecrase, (r, '2031', DEBUT, FIN), MSG_ID_ENTETE)
    assert conn.execute("SELECT id_societe, nature, presentation FROM releves_liasse WHERE id = ?", (r,)).fetchone()[:] == \
        ('SOC-A', '2072', 'cerfa')
    conn.execute(ecrase.replace('OR REPLACE ', ''), (r + 10, '2031', DEBUT, FIN))
    _refuse(conn, ecrase.replace('OR REPLACE ', ''), (r + 5, '2065', DEBUT, FIN), MSG_ID_ENTETE)
    _refuse(conn, ecrase, (r + 5, '2065', DEBUT, FIN), MSG_ID_ENTETE)
    assert _compte(conn, 'releves_liasse') == 2

def test_t3c_id_deja_pris_sur_une_case(conn):
    """Documentation retirée de la version publique."""
    r = _entete(conn)
    c = _case(conn, r)
    ligne = ("INSERT OR REPLACE INTO releves_liasse_cases (id, id_releve, formulaire, portee, code_recu, colonne, valeur) "
             "VALUES (?, ?, '2072-A1', '', ?, 'N', 1)")
    _refuse(conn, ligne, (c, r, 'zz'), MSG_ID_CASE)
    assert conn.execute("SELECT valeur FROM releves_liasse_cases WHERE id = ?", (c,)).fetchone()[0] == 100
    assert conn.execute(ligne.replace('OR REPLACE ', ''), (c + 10, r, 'aa')).lastrowid == c + 10
    _refuse(conn, ligne.replace('OR REPLACE ', ''), (c + 5, r, 'bb'), MSG_ID_CASE)
    _refuse(conn, ligne, (c + 5, r, 'bb'), MSG_ID_CASE)
    assert [x[0] for x in conn.execute("SELECT valeur FROM releves_liasse_cases ORDER BY id")] == [100, 1]

def test_t4_cle_d_unicite_de_l_entete_porte_la_variante(conn):
    """Documentation retirée de la version publique."""
    initiale = _entete(conn)
    for presentation in ('cerfa', 'cabinet', 'edi'):
        _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, variante) "
                      "VALUES ('SOC-A', '2072', ?, ?, ?, 'initiale')", (DEBUT, FIN, presentation), R.MSG_ENTETE_DOUBLON)
    rectificative = _entete(conn, variante='rectificative', presentation='cabinet')
    assert rectificative > initiale
    _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, variante) "
                  "VALUES ('SOC-A', '2072', ?, ?, 'cerfa', 'rectificative')", (DEBUT, FIN), R.MSG_ENTETE_DOUBLON)
    assert _compte(conn, 'releves_liasse') == 2

    _entete(conn, soc='SOC-B')
    _entete(conn, nature='2031')
    _entete(conn, debut='2025-07-01')
    _entete(conn, fin='2025-06-30')
    assert _compte(conn, 'releves_liasse') == 6

def test_t5_annulation_libere_la_cle_de_sa_variante_seulement(conn):
    initiale = _entete(conn)
    rectificative = _entete(conn, variante='rectificative')
    annulation = _entete(conn, annule=initiale, motif='mauvaise pièce')
    _entete(conn)
    _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, variante) "
                  "VALUES ('SOC-A', '2072', ?, ?, 'cerfa', 'rectificative')", (DEBUT, FIN), R.MSG_ENTETE_DOUBLON)
    _entete(conn, variante='rectificative', annule=rectificative, motif='doublon')
    _entete(conn, variante='rectificative')
    assert annulation > initiale

MSG_ANNULATION = ("Une annulation vise un relevé de la même déclaration, de la même période et de la même variante, qui n'est "
                  "pas déjà annulé.")

def test_t6_annulation_valide(conn):
    initiale = _entete(conn)
    autre_cle = {'soc': 'SOC-B'}, {'nature': '2031'}, {'debut': '2025-07-01'}, {'fin': '2025-06-30'}, {'variante': 'rectificative'}
    for difference in autre_cle:
        with pytest.raises(sqlite3.IntegrityError) as exc:
            _entete(conn, annule=initiale, motif='x', **difference)
        assert str(exc.value) == MSG_ANNULATION, difference
    with pytest.raises(sqlite3.IntegrityError) as exc:
        _entete(conn, annule=9999, motif='x')
    assert str(exc.value) == MSG_ANNULATION
    annulation = _entete(conn, annule=initiale, motif='x')
    for cible in (initiale, annulation):
        _refuse(conn, "INSERT INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, annule_id, "
                      "motif_annulation) VALUES ('SOC-A', '2072', ?, ?, 'cerfa', ?, 'y')", (DEBUT, FIN, cible), MSG_ANNULATION)
    _refuse(conn, "INSERT OR REPLACE INTO releves_liasse (id_societe, nature, periode_debut, periode_fin, presentation, annule_id, "
                  "motif_annulation) VALUES ('SOC-A', '2072', ?, ?, 'cerfa', ?, 'y')", (DEBUT, FIN, initiale), MSG_ANNULATION)
    assert _compte(conn, 'releves_liasse') == 2

def test_t7_doublon_de_case_et_chaine_de_corrections(conn):
    r = _entete(conn)
    a = _case(conn, r, valeur=1500)
    _refuse(conn, "INSERT INTO releves_liasse_cases (id_releve, formulaire, portee, code_recu, colonne, valeur) "
                  "VALUES (?, '2072-A1', '', '1', 'N', 1)", (r,), 'Cette case est déjà saisie dans cette liasse reçue : corrigez-la.')
    b = _case(conn, r, valeur=1550, remplace=a)
    msg = 'Une correction vise la dernière ligne de la même case.'
    with pytest.raises(sqlite3.IntegrityError) as exc:
        _case(conn, r, valeur=1, remplace=a)
    assert str(exc.value) == msg
    for difference in (dict(colonne='N-1'), dict(portee='X'), dict(code='2'), dict(formulaire='2072-SD')):
        with pytest.raises(sqlite3.IntegrityError) as exc:
            _case(conn, r, valeur=1, remplace=b, **difference)
        assert str(exc.value) == msg, difference
    autre = _entete(conn, soc='SOC-B')
    with pytest.raises(sqlite3.IntegrityError) as exc:
        _case(conn, autre, valeur=1, remplace=b)
    assert str(exc.value) == msg
    c = _case(conn, r, valeur=None, retire=1, remplace=b)
    with pytest.raises(sqlite3.IntegrityError) as exc:
        _case(conn, r, valeur=None, retire=1, remplace=c)
    assert str(exc.value) == 'Cette case est déjà retirée de la liasse reçue.'
    d = _case(conn, r, valeur=1600, remplace=c)
    assert (a < b < c < d) and _compte(conn, 'releves_liasse_cases') == 4
    with pytest.raises(sqlite3.IntegrityError) as exc:
        _case(conn, r, valeur=7)
    assert 'déjà saisie' in str(exc.value)

def test_t8_un_releve_annule_ne_recoit_plus_de_case(conn):
    r = _entete(conn)
    a = _case(conn, r, valeur=10)
    annulation = _entete(conn, annule=r, motif='mauvaise période')
    msg = 'Cette liasse reçue est annulée : elle ne reçoit plus de case.'
    for cible, valeurs in ((r, dict(code='9')), (r, dict(code='1', valeur=11, remplace=a)), (annulation, dict(code='9'))):
        with pytest.raises(sqlite3.IntegrityError) as exc:
            _case(conn, cible, **valeurs)
        assert str(exc.value) == msg
    assert _compte(conn, 'releves_liasse_cases') == 1

def test_t9_messages_et_noms_des_declencheurs(conn):
    messages = [d[4] for d in R.DECLENCHEURS]
    assert len(messages) == 12 and len(set(messages)) == 10
    assert R.MESSAGES_DECLENCHEURS == frozenset(messages)
    noms = [d[0] for d in R.DECLENCHEURS]
    assert len(set(noms)) == 12 and all(n.startswith('trg_releves_liasse_') for n in noms)
    assert all(d[2] in ('INSERT', 'UPDATE', 'DELETE') for d in R.DECLENCHEURS)

    for nom in noms:
        assert re.search(r'\bBEFORE (INSERT|UPDATE|DELETE)\b', _objets(conn)[('trigger', nom)])

def _verifier_leve(c, fin):
    from db.balance_importee import verifier_plancher
    from services.import_balance import ImportBalanceInvalide
    try:
        verifier_plancher(c, {'date_fin': fin}, 'cloture')
    except ImportBalanceInvalide:
        return True
    return False

@pytest.mark.parametrize('plancher, fins_refusees, fins_acceptees', [
    (2025, ('2024-12-31', '2024-06-30'), ('2025-01-01', '2025-12-31', '2026-12-31')),
    (2026, ('2025-12-31', '2025-01-01', '2024-12-31'), ('2026-01-01', '2026-12-31')),
    (None, ('2025-12-31',), ('2026-01-01',)),
])
def test_p1_parite_a_deux_planchers(conn, plancher, fins_refusees, fins_acceptees):
    """Documentation retirée de la version publique."""
    _poser_plancher(conn, plancher)
    for fin in fins_refusees:
        refus = R.refus_plancher(conn, fin)
        assert isinstance(refus, RefusReleve) and refus.type == 'plancher' and _verifier_leve(conn, fin) is True, fin
    for fin in fins_acceptees:
        assert R.refus_plancher(conn, fin) is None and _verifier_leve(conn, fin) is False, fin

def test_p2_le_refus_dit_le_plancher_lu_et_aucune_annee_ecrite_en_dur(conn):
    from db.plancher import libelle_plancher
    for plancher in (2025, 2026, 2020):
        _poser_plancher(conn, plancher)
        fin = '%d-12-31' % (plancher - 1)
        refus = R.refus_plancher(conn, fin)
        libelle = libelle_plancher(conn)
        assert libelle == '01/01/%d' % plancher
        assert refus.params == {'plancher': libelle, 'fin': fin} and refus.statut == 422
        assert libelle in refus.message
        assert not re.search(r'[0-9]{4}', refus.message.replace(libelle, ''))
        assert fin not in refus.message
        for fuite in ("bilan d'ouverture", 'importable', 'Importez'):
            assert fuite not in refus.message

def test_p3_la_fonction_qui_porte_la_regle_est_appelee_avec_ses_arguments(conn, monkeypatch):
    appels = []

    def espion(c, exercice, nature):
        appels.append((c, exercice, nature))

    monkeypatch.setattr(R, 'verifier_plancher', espion)
    assert R.refus_plancher(conn, '2031-05-04') is None
    assert appels == [(conn, {'date_fin': '2031-05-04'}, 'cloture')]

def test_p4_toute_autre_exception_se_propage(conn, monkeypatch):
    def casse(c, exercice, nature):
        raise RuntimeError('base illisible')

    monkeypatch.setattr(R, 'verifier_plancher', casse)
    with pytest.raises(RuntimeError):
        R.refus_plancher(conn, FIN)
    with pytest.raises(RuntimeError):
        R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa')
    assert _compte(conn, 'releves_liasse') == 0

def test_p5_le_module_ne_juge_aucune_date_et_importe_la_bonne_fonction():
    for nom in ('date_plancher', 'annee_plancher', 'mois_plancher'):
        assert nom not in SOURCE
    assert 'libelle_plancher' in SOURCE
    assert 'from db.balance_importee import verifier_plancher' in SOURCE
    assert 'ca3_deposees' not in SOURCE
    assert R.verifier_plancher.__module__ == 'db.balance_importee'
    arbre = ast.parse(SOURCE)
    appels = [n for n in ast.walk(arbre) if isinstance(n, ast.Call) and getattr(n.func, 'id', '') == 'verifier_plancher']
    assert len(appels) == 1
    assert ast.literal_eval(appels[0].args[2]) == 'cloture'

def test_p6_aucune_annee_ecrite_dans_le_module():
    sans_identifiant = SOURCE.replace(R.ID_MIGRATION, '')
    quatre_chiffres = re.findall(r'(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])', sans_identifiant)
    assert [n for n in quatre_chiffres if n not in ('2072', '2031', '2042', '2065')] == []
    assert quatre_chiffres

def test_p7_aucun_commit_aucun_nom_interdit():
    assert '.commit(' not in SOURCE and 'rollback()' not in SOURCE
    interdits = (('liasse_', 'recue'), ('recue_', 'ie'), ('recue_d_', 'ie'), ('liasse_', 'ie'))
    for a, b in interdits:
        assert (a + b) not in SOURCE.lower()
    for chemin in (RACINE / 'tests' / 'test_dec5_stockage.py', Path(__file__).with_name('test_dec5_stockage_cases.py')):
        if chemin.exists():
            for a, b in interdits:
                assert (a + b) not in chemin.read_text(encoding='utf-8').lower()

def test_c1_creation_nominale(conn):
    avant = _journal(conn)
    identifiant = R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa', '  première   saisie ')
    ligne = dict(conn.execute("SELECT * FROM releves_liasse WHERE id = ?", (identifiant,)).fetchone())
    assert ligne['id_societe'] == 'SOC-A' and ligne['nature'] == '2072' and ligne['presentation'] == 'cerfa'
    assert (ligne['periode_debut'], ligne['periode_fin']) == (DEBUT, FIN)
    assert (ligne['variante'], ligne['source'], ligne['empreinte_fichier'], ligne['annule_id']) == ('initiale', 'saisie', '', None)
    assert ligne['note'] == 'première saisie' and ligne['motif_annulation'] == '' and ligne['saisi_le']
    assert _journal(conn) == avant + 1
    journal = dict(conn.execute("SELECT * FROM journal_audit WHERE type_action = 'releve_liasse_cree'").fetchone())
    assert journal['entite_id'] == str(identifiant) and journal['id_societe'] == 'SOC-A' and journal['est_automatique'] == 0
    assert R.releve_en_vigueur(conn, 'SOC-A', '2072', DEBUT, FIN)['id'] == identifiant
    assert R.releve_par_id(conn, identifiant)['id'] == identifiant
    assert R.cases_en_vigueur(conn, identifiant) == [] and R.jeton_etat(conn, identifiant) == 0

def test_c2_connexion_sans_row_factory(db_test):
    c = sqlite3.connect(db_test)
    _semer(c, 2025)
    identifiant = R.creer_releve(c, 'SOC-A', '2031', DEBUT, FIN, 'cabinet')
    assert R.releve_en_vigueur(c, 'SOC-A', '2031', DEBUT, FIN)['id'] == identifiant
    c.close()

@pytest.mark.parametrize('societe, nature, presentation, debut, fin, note, variante, type_refus, statut', [
    ('SOC-INCONNUE', '2072', 'cerfa', DEBUT, FIN, '', 'initiale', 'societe', 400),
    ('SOC-X', '2072', 'cerfa', DEBUT, FIN, '', 'initiale', 'societe', 422),
    ('SOC-A', '2044', 'cerfa', DEBUT, FIN, '', 'initiale', 'nature', 400),
    ('SOC-A', '', 'cerfa', DEBUT, FIN, '', 'initiale', 'nature', 400),
    ('SOC-A', '2072', 'edi', DEBUT, FIN, '', 'initiale', 'presentation', 400),
    ('SOC-A', '2072', 'pdf', DEBUT, FIN, '', 'initiale', 'presentation', 400),
    ('SOC-A', '2072', 'cerfa', DEBUT, FIN, '', 'complementaire', 'variante', 400),
    ('SOC-A', '2072', 'cerfa', DEBUT, FIN, '', None, 'variante', 400),
    ('SOC-A', '2072', 'cerfa', '2025-02-30', FIN, '', 'initiale', 'dates', 422),
    ('SOC-A', '2072', 'cerfa', DEBUT, '31/12/2025', '', 'initiale', 'dates', 422),
    ('SOC-A', '2072', 'cerfa', '', FIN, '', 'initiale', 'dates', 422),
    ('SOC-A', '2072', 'cerfa', None, FIN, '', 'initiale', 'dates', 422),
    ('SOC-A', '2072', 'cerfa', FIN, DEBUT, '', 'initiale', 'dates', 422),
    ('SOC-A', '2072', 'cerfa', DEBUT, FIN, 'n' * 201, 'initiale', 'note', 422),
    ('SOC-A', '2072', 'cerfa', DEBUT, FIN, 'a\x00b', 'initiale', 'note', 422),
    ('SOC-A', '2072', 'cerfa', '2024-01-01', '2024-12-31', '', 'initiale', 'plancher', 422),
])
def test_c3_chaque_refus_n_ecrit_rien(conn, societe, nature, presentation, debut, fin, note, variante, type_refus, statut):
    avant = (_compte(conn, 'releves_liasse'), _journal(conn), _compte(conn, 'journal_audit'))
    with pytest.raises(RefusReleve) as exc:
        R.creer_releve(conn, societe, nature, debut, fin, presentation, note, variante)
    assert exc.value.type == type_refus and exc.value.statut == statut and str(exc.value) == exc.value.message
    assert (_compte(conn, 'releves_liasse'), _journal(conn), _compte(conn, 'journal_audit')) == avant

def test_c4_bords_de_la_note_et_dates(conn):
    R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa', 'n' * 200)
    R.creer_releve(conn, 'SOC-A', '2031', FIN, FIN, 'cerfa')
    R.creer_releve(conn, 'SOC-A', '2065', '2025-02-28', '2025-02-28', 'cerfa')
    assert _compte(conn, 'releves_liasse') == 3
    with pytest.raises(RefusReleve) as exc:
        R.creer_releve(conn, 'SOC-A', '2065', '2025-02-29', '2025-03-31', 'cerfa')
    assert exc.value.type == 'dates'

def test_c5_doublon_avec_son_issue_et_variante(conn):
    """Documentation retirée de la version publique."""
    en_place = R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa')
    for presentation in ('cerfa', 'cabinet'):
        with pytest.raises(RefusReleve) as exc:
            R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, presentation)
        assert exc.value.type == 'doublon' and exc.value.params == {'id_releve': en_place, 'variante': 'initiale'}
        assert ('n° %d' % en_place) in exc.value.message
    with pytest.raises(RefusReleve) as exc:
        R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa', '', 'initiale')
    assert exc.value.type == 'doublon'
    rectificative = R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cabinet', 'rectificative du cabinet', 'rectificative')
    assert rectificative != en_place
    assert R.releve_en_vigueur(conn, 'SOC-A', '2072', DEBUT, FIN)['id'] == en_place
    assert R.releve_en_vigueur(conn, 'SOC-A', '2072', DEBUT, FIN, 'initiale')['id'] == en_place
    assert R.releve_en_vigueur(conn, 'SOC-A', '2072', DEBUT, FIN, 'rectificative')['id'] == rectificative
    with pytest.raises(RefusReleve) as exc:
        R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa', '', 'rectificative')
    assert exc.value.type == 'doublon' and exc.value.params['id_releve'] == rectificative
    assert _compte(conn, 'releves_liasse') == 2

def test_c6_une_rectificative_est_acceptee_seule_par_le_stockage(conn):
    rectificative = R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa', '', 'rectificative')
    assert conn.execute("SELECT variante FROM releves_liasse WHERE id = ?", (rectificative,)).fetchone()[0] == 'rectificative'
    assert R.releve_en_vigueur(conn, 'SOC-A', '2072', DEBUT, FIN) is None

def test_c7_la_cle_garde_societe_nature_et_periode(conn):
    R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa')
    R.creer_releve(conn, 'SOC-B', '2072', DEBUT, FIN, 'cerfa')
    R.creer_releve(conn, 'SOC-A', '2031', DEBUT, FIN, 'cerfa')
    R.creer_releve(conn, 'SOC-A', '2072', '2025-07-01', FIN, 'cerfa')
    R.creer_releve(conn, 'SOC-A', '2072', DEBUT, '2025-06-30', 'cerfa')
    assert _compte(conn, 'releves_liasse') == 5
    assert R.releve_en_vigueur(conn, 'SOC-B', '2031', DEBUT, FIN) is None

def test_c8_le_plancher_est_lu_a_chaque_creation(conn):
    for plancher, fin_ok, fin_refusee in ((2025, '2025-12-31', '2024-12-31'), (2026, '2026-12-31', '2025-12-31')):
        _poser_plancher(conn, plancher)
        with pytest.raises(RefusReleve) as exc:
            R.creer_releve(conn, 'SOC-A', '2072', fin_refusee[:4] + '-01-01', fin_refusee, 'cerfa')
        assert exc.value.type == 'plancher' and exc.value.params['fin'] == fin_refusee
        R.creer_releve(conn, 'SOC-A', '2072', fin_ok[:4] + '-01-01', fin_ok, 'cerfa')
    assert _compte(conn, 'releves_liasse') == 2

def test_a1_annulation_nominale(conn):
    r = R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cabinet', 'note', 'rectificative')
    R.enregistrer_cases(conn, r, '2072-A1', '', {('1', 'N'): '5'}, {('1', 'N'): 'montant'}, 0)
    avant = _journal(conn)
    annulation = R.annuler_releve(conn, r, '  mauvaise   période ')
    ligne = dict(conn.execute("SELECT * FROM releves_liasse WHERE id = ?", (annulation,)).fetchone())
    assert ligne['annule_id'] == r and ligne['motif_annulation'] == 'mauvaise période'
    assert (ligne['id_societe'], ligne['nature'], ligne['periode_debut'], ligne['periode_fin'], ligne['presentation'],
            ligne['variante'], ligne['source']) == ('SOC-A', '2072', DEBUT, FIN, 'cabinet', 'rectificative', 'saisie')
    assert _journal(conn) == avant + 1
    assert R.releve_en_vigueur(conn, 'SOC-A', '2072', DEBUT, FIN, 'rectificative') is None
    assert R.releve_par_id(conn, r)['note'] == 'note'
    assert len(R.cases_en_vigueur(conn, r)) == 1
    R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa', '', 'rectificative')

@pytest.mark.parametrize('motif', ['', '   ', '\t\n', '  ', None])
def test_a2_motif_obligatoire(conn, motif):
    r = R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa')
    with pytest.raises(RefusReleve) as exc:
        R.annuler_releve(conn, r, motif)
    assert exc.value.type == 'annule'
    assert _compte(conn, 'releves_liasse') == 1

def test_a3_refus_d_annulation(conn):
    r = R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa')
    annulation = R.annuler_releve(conn, r, 'x')
    avant = _compte(conn, 'releves_liasse')
    for cible, type_refus, statut in ((r, 'annule', 422), (annulation, 'annule', 422), (99999, 'perime', 400), (0, 'perime', 400),
                                     (-3, 'perime', 400), (True, 'perime', 400), ('3', 'perime', 400), (None, 'perime', 400),
                                     (10 ** 30, 'perime', 400)):
        with pytest.raises(RefusReleve) as exc:
            R.annuler_releve(conn, cible, 'motif')
        assert (exc.value.type, exc.value.statut) == (type_refus, statut), cible
    with pytest.raises(RefusReleve) as exc:
        R.annuler_releve(conn, r, 'm' * 201)
    assert exc.value.type == 'annule'
    assert _compte(conn, 'releves_liasse') == avant

def test_a4_annuler_reste_possible_quand_le_plancher_refuserait_la_creation(conn):
    """Documentation retirée de la version publique."""
    r = R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa')
    _poser_plancher(conn, 2026)
    assert R.annuler_releve(conn, r, 'base changée') > r
    with pytest.raises(RefusReleve) as exc:
        R.creer_releve(conn, 'SOC-A', '2072', DEBUT, FIN, 'cerfa')
    assert exc.value.type == 'plancher'

def test_a5_une_course_sur_le_doublon_devient_un_refus_course(conn):
    """Documentation retirée de la version publique."""
    conn.execute("SAVEPOINT avant")
    avant = _journal(conn)
    with pytest.raises(RefusReleve) as exc:
        with R._atomique(conn):
            R._journaliser(conn, 'releve_liasse_cree', 'SOC-A', 0, 'essai')
            _entete(conn)
            _entete(conn)
    assert exc.value.type == 'course' and R.MSG_ENTETE_DOUBLON in exc.value.message
    assert _journal(conn) == avant and _compte(conn, 'releves_liasse') == 0
    conn.execute("RELEASE avant")

def test_a6_un_check_manquant_n_est_pas_traduit_en_course(conn):
    with pytest.raises(sqlite3.IntegrityError):
        with R._atomique(conn):
            _entete(conn, debut='2025-13-01')
    assert _compte(conn, 'releves_liasse') == 0

def test_l1_types_de_refus_liste_fermee():
    assert R.TYPES_REFUS == ('plancher', 'doublon', 'societe', 'nature', 'presentation', 'dates', 'annule', 'montant',
                             'code', 'code_de_la_grille', 'ligne_libre_incomplete', 'portee', 'perime', 'course',
                             'variante', 'note', 'libelle', 'case_double')
    assert len(R.TYPES_REFUS) == 18 and len(set(R.TYPES_REFUS)) == 18
    with pytest.raises(ValueError):
        RefusReleve('inconnu', 'x')
    refus = RefusReleve('doublon', 'texte', {'id_releve': 4})
    assert (refus.type, refus.message, refus.params, refus.statut) == ('doublon', 'texte', {'id_releve': 4}, 422)
    assert isinstance(refus, ValueError) and RefusReleve('perime', 'x', statut=400).statut == 400

def test_l2_chaque_type_est_leve_quelque_part_et_aucun_autre():
    arbre = ast.parse(SOURCE)
    utilises = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Call) and getattr(noeud.func, 'id', '') == 'RefusReleve' and isinstance(noeud.args[0], ast.Constant):
            utilises.add(noeud.args[0].value)
        if isinstance(noeud, ast.Call) and getattr(noeud.func, 'id', '') == '_texte_libre':
            utilises.add(noeud.args[3].value)
    assert utilises == set(R.TYPES_REFUS)
