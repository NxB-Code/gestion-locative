"""Documentation retirée de la version publique."""
import copy
import functools
import importlib
import io
import os
import re
import sqlite3

import pytest

import tests.conftest as conftest

JETON_ALEATOIRE = '<valeur aleatoire neutralisee>'
MOTIFS_ALEATOIRES = {
    ('modeles_courrier', 'id_modele'):   re.compile(r'^MOD-[0-9A-F]{8}$'),
    ('textes_juridiques', 'id_texte'):   re.compile(r'^([0-9a-f]{8}|TXT-[0-9A-F]{8})$'),
    ('schema_migrations', 'applique_le'): re.compile(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$'),
}
INSTABILITES_CONNUES = set(MOTIFS_ALEATOIRES)

def _normaliser(table, colonne, valeur):
    motif = MOTIFS_ALEATOIRES.get((table, colonne))
    if motif is not None and isinstance(valeur, str) and motif.match(valeur):
        return JETON_ALEATOIRE
    return valeur

MODULES_DU_GRAPHE_INIT_DB = (
    'db.schema', 'db.core', 'db.juridique', 'db.documents', 'legifrance_api',
)

def _tables(conn):
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()]

def _schema(conn):
    return conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master "
        "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name").fetchall()

def _colonnes(conn, table):
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]

def _lignes_stables(conn, table):
    """Documentation retirée de la version publique."""
    cols = _colonnes(conn, table)
    if not cols:
        return []
    liste = ', '.join(f'"{c}"' for c in cols)
    lignes = conn.execute(f'SELECT {liste} FROM "{table}"').fetchall()
    return sorted(
        repr(tuple(_normaliser(table, cols[i], v) for i, v in enumerate(ligne)))
        for ligne in lignes)

def _valeurs(conn, table, colonne):
    return sorted(repr(r[0]) for r in
                  conn.execute(f'SELECT "{colonne}" FROM "{table}"'))

@pytest.fixture
def _base_construite(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core
    dossier = tmp_path / 'temoin' / 'données'
    dossier.mkdir(parents=True)
    chemin = str(dossier / 'gestion.db')
    monkeypatch.setattr(db_core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    database.init_db()
    return chemin

def test_db_test_ne_reconstruit_pas_le_schema(db_test):
    """Documentation retirée de la version publique."""
    assert conftest.APPELS_INIT_DB_DANS_DB_TEST == 0, (
        "la fixture db_test reconstruit le schema au lieu de le copier : "
        f"{conftest.APPELS_INIT_DB_DANS_DB_TEST} appel(s) a init_db"
    )

def _marqueur_fixture(nom):
    """Documentation retirée de la version publique."""
    fixture = getattr(conftest, nom, None)
    assert fixture is not None, f"la fixture {nom} a disparu de conftest"
    marque = (getattr(fixture, '_fixture_function_marker', None)
              or getattr(fixture, '_pytestfixturefunction', None))
    assert marque is not None, (
        f"marqueur introuvable sur {nom} — pytest a change de convention, "
        "adapter ce test plutot que de le retirer")
    return marque

def test_le_gabarit_n_est_construit_qu_une_fois(_gabarit_db):
    """Documentation retirée de la version publique."""
    assert os.path.isfile(_gabarit_db)
    marque = _marqueur_fixture('_gabarit_db')
    assert marque.scope == 'session', (
        f"le gabarit est repasse en portee {marque.scope!r} : il est "
        "reconstruit a chaque test et l'optimisation n'existe plus")

def test_la_base_du_test_lui_appartient(db_test, tmp_path, _gabarit_db):
    """Documentation retirée de la version publique."""
    assert os.path.abspath(db_test) != os.path.abspath(_gabarit_db)
    assert os.path.abspath(db_test).startswith(os.path.abspath(str(tmp_path))), (
        f"la base du test n'est pas dans son propre tmp_path : {db_test}"
    )

def test_gabarit_identique_a_init_db(db_test, _base_construite):
    """Documentation retirée de la version publique."""
    copiee = sqlite3.connect(db_test)
    construite = sqlite3.connect(_base_construite)
    try:
        assert _tables(copiee) == _tables(construite)
        assert _schema(copiee) == _schema(construite), (
            "le DDL differe : index, trigger ou vue manquant dans le gabarit"
        )
        for table in _tables(construite):
            n_c = copiee.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            n_r = construite.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            assert n_c == n_r, (
                f"{table} : {n_c} lignes copiees contre {n_r} construites")
            assert _lignes_stables(copiee, table) == _lignes_stables(construite, table), (
                f"le contenu de {table} differe entre la base copiee et la "
                "base construite"
            )
    finally:
        copiee.close()
        construite.close()

def test_la_neutralisation_reste_etroite(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        for (table, colonne), motif in sorted(MOTIFS_ALEATOIRES.items()):
            valeurs = [r[0] for r in
                       conn.execute(f'SELECT "{colonne}" FROM "{table}"')]
            assert valeurs, f"{table} est vide"
            neutralisees = [v for v in valeurs
                            if _normaliser(table, colonne, v) == JETON_ALEATOIRE]
            assert neutralisees, (
                f"le motif de {table}.{colonne} ne mord plus sur aucune "
                f"valeur : {valeurs[:5]}")

        ids = [r[0] for r in
               conn.execute('SELECT id_texte FROM textes_juridiques')]
        stables = [i for i in ids
                   if _normaliser('textes_juridiques', 'id_texte', i)
                   != JETON_ALEATOIRE]
        assert len(stables) >= 8, (
            "les identifiants semantiques de textes_juridiques sont avales "
            f"par le motif d'aleatoire : il n'en reste que {len(stables)}")
        assert any(i.startswith('LOI89-') for i in stables), stables[:5]
    finally:
        conn.close()

def test_base_de_test_reste_isolee_et_modifiable(db_test, _gabarit_db):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-FUITE', 'SCI Fuite', 0)")
    conn.commit()
    conn.close()

    gab = sqlite3.connect(_gabarit_db)
    trouve = gab.execute(
        "SELECT COUNT(*) FROM societes WHERE id_societe='SOC-FUITE'"
    ).fetchone()[0]
    gab.close()
    assert trouve == 0, (
        "une ecriture de test a atteint le gabarit : un lien dur, ou la meme "
        "base pour tous"
    )

def test_deux_tests_ne_partagent_pas_leur_base(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    trouve = conn.execute(
        "SELECT COUNT(*) FROM societes WHERE id_societe='SOC-FUITE'"
    ).fetchone()[0]
    conn.close()
    assert trouve == 0, "la societe fictive d'un autre test est presente"

@pytest.fixture
def _drapeau_init_neutralise():
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    ancien = flask_app_module._db_initialized
    flask_app_module._db_initialized = False
    try:
        yield
    finally:
        flask_app_module._db_initialized = ancien

def test_aucune_reconstruction_pendant_une_requete_http(
        _drapeau_init_neutralise, app_test, db_test):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    assert flask_app_module._db_initialized is True, (
        "la fixture app_test ne declare plus la base comme initialisee : le "
        "second init_db par test est de retour")

    avant = conftest._APPELS_INIT_DB[0]
    reponse = app_test.get('/')
    apres = conftest._APPELS_INIT_DB[0]

    assert reponse.status_code in (200, 302), reponse.status_code
    assert apres == avant, (
        f"{apres - avant} reconstruction(s) du schema pendant une simple "
        "requete HTTP")

    conn = sqlite3.connect(db_test)
    try:
        assert 'societes' in _tables(conn)
        for table in ('textes_juridiques', 'modeles_courrier'):
            n = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            assert n > 0, f"le seed de {table} manque a la base vue par l'app"
    finally:
        conn.close()

def _etat_modules():
    """Documentation retirée de la version publique."""
    photo = {}
    for nom in MODULES_DU_GRAPHE_INIT_DB:
        module = importlib.import_module(nom)
        for attribut, valeur in list(vars(module).items()):
            if attribut == 'DB_PATH':
                continue
            if isinstance(valeur, (dict, list, set, frozenset, tuple)):
                try:
                    photo[(nom, attribut)] = repr(copy.deepcopy(valeur))
                except Exception:
                    photo[(nom, attribut)] = repr(valeur)
            elif isinstance(valeur, (int, float, str, bool, type(None))):
                photo[(nom, attribut)] = repr(valeur)
            elif isinstance(valeur, functools._lru_cache_wrapper):
                photo[(nom, attribut)] = repr(valeur.cache_info())
    return photo

def test_init_db_n_a_pas_d_effet_de_bord_en_memoire(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    dossier = tmp_path / 'effet_de_bord' / 'données'
    dossier.mkdir(parents=True)
    chemin = str(dossier / 'gestion.db')
    monkeypatch.setattr(db_core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)

    avant = _etat_modules()
    database.init_db()
    apres = _etat_modules()

    changes = {cle: (avant.get(cle), apres.get(cle))
               for cle in set(avant) | set(apres)
               if avant.get(cle) != apres.get(cle)}
    assert not changes, (
        "init_db laisse un etat en MEMOIRE : la copie du gabarit ne le "
        f"reproduira pas. {sorted(changes)[:5]}"
    )

def test_le_gabarit_est_bati_avant_le_premier_test(_gabarit_db):
    """Documentation retirée de la version publique."""
    marque = _marqueur_fixture('_gabarit_construit_avant_tout_test')
    assert marque.scope == 'session', marque
    assert marque.autouse is True, (
        "le gabarit n'est plus construit avant le premier test : il peut "
        "desormais naitre dans un contexte monkeypatche")

def test_le_perimetre_du_graphe_reste_complet():
    """Documentation retirée de la version publique."""
    for attendu in ('db.schema', 'db.core', 'db.juridique', 'db.documents',
                    'legifrance_api'):
        assert attendu in MODULES_DU_GRAPHE_INIT_DB, (
            f"{attendu} est sorti du perimetre : le garde-fou est redevenu "
            "plus etroit que la promesse qu'il garde")
