"""Documentation retirée de la version publique."""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import sys

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RACINE not in sys.path:
    sys.path.insert(0, _RACINE)

from db import backup as _backup_module  # noqa: E402

_COPIE_REELLE = _backup_module._copier_base_sqlite

MIG_ID = 'exp20260912_soumissions_revision'
MIG_ID_2 = 'exp20260912_soumissions_paiement'
TABLE_MIG = 'soumissions_revision'
TABLE_MIG_2 = 'soumissions_paiement'
MIG_TOLERANTE = 'p5_09_adresses_structurees'

def _empreinte(chemin):
    with open(chemin, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()

def _sql(chemin, requete, params=()):
    conn = sqlite3.connect(chemin)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _ids_traces(chemin):
    return {r[0] for r in _sql(chemin, "SELECT id FROM schema_migrations")}

def _a_la_table(chemin, table):
    return bool(_sql(chemin, "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)))

def _comptes(chemin):
    """Documentation retirée de la version publique."""
    tables = [r[0] for r in _sql(
        chemin, "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {t: _sql(chemin, f'SELECT COUNT(*) FROM "{t}"')[0][0] for t in tables}

def _poser_destination(dossier):
    from db.operations import set_parametre
    set_parametre('backup_destination', str(dossier))

def _rendre_en_attente(db, mig_id=MIG_ID, table=TABLE_MIG):
    """Documentation retirée de la version publique."""
    _sql(db, "DELETE FROM schema_migrations WHERE id=?", (mig_id,))
    _sql(db, f'DROP TABLE "{table}"')
    assert mig_id not in _ids_traces(db) and not _a_la_table(db, table)

def _avant_migration(dossier):
    if not os.path.isdir(dossier):
        return []
    return sorted(f for f in os.listdir(dossier) if '_avant_migration_' in f)

def _tous_fichiers(dossier):
    return sorted(os.listdir(dossier)) if os.path.isdir(dossier) else []

def _quotidiennes(dossier):
    return [f for f in _tous_fichiers(dossier)
            if f.startswith('gestion_backup_') and '_avant_migration_' not in f]

def _un_fichier(tmp_path, nom='fichier_qui_bloque'):
    """Documentation retirée de la version publique."""
    chemin = tmp_path / nom
    chemin.write_text('je suis un fichier')
    return chemin

@pytest.fixture(autouse=True)
def _memoire_du_process_vide():
    """Documentation retirée de la version publique."""
    _backup_module.reinitialiser_sauvegardes_forcees_pour_tests()
    yield
    _backup_module.reinitialiser_sauvegardes_forcees_pour_tests()

@pytest.fixture
def dest(tmp_path):
    return str(tmp_path / 'sauvegardes')

@pytest.fixture
def base(db_test, dest):
    """Documentation retirée de la version publique."""
    os.makedirs(dest)
    _poser_destination(dest)
    return db_test

@pytest.fixture
def espions(monkeypatch):
    """Documentation retirée de la version publique."""
    from db import schema
    appels = {'migrate': 0, 'versionnees': 0}
    vrai_migrate, vraies_versionnees = schema._migrate, schema._appliquer_migrations_versionnees

    def migrate(conn):
        appels['migrate'] += 1
        return vrai_migrate(conn)

    def versionnees(conn):
        appels['versionnees'] += 1
        return vraies_versionnees(conn)

    monkeypatch.setattr(schema, '_migrate', migrate)
    monkeypatch.setattr(schema, '_appliquer_migrations_versionnees', versionnees)
    return appels

@pytest.fixture
def app_hors_testing(monkeypatch):
    """Documentation retirée de la version publique."""
    import app as app_module
    from db import backup
    backup.reset_backup_auto_garde_fou_pour_tests()
    monkeypatch.setitem(app_module.app.config, 'TESTING', False)
    monkeypatch.setitem(app_module.app.config, 'WTF_CSRF_ENABLED', False)
    monkeypatch.setattr(app_module, '_db_initialized', False)
    monkeypatch.setattr(app_module, '_cache_ia_purge_fait', True)
    yield app_module
    backup.reset_backup_auto_garde_fou_pour_tests()

def _panne_dans_la_migration(monkeypatch, panne, mig_id=MIG_ID):
    """Documentation retirée de la version publique."""
    from db import schema

    def en_panne(conn):
        raise panne

    registre = [(i, (en_panne if i == mig_id else f), t) for i, f, t in schema.MIGRATIONS_VERSIONNEES]
    monkeypatch.setattr(schema, 'MIGRATIONS_VERSIONNEES', registre)

@pytest.mark.parametrize('panne, geste', [
    pytest.param(sqlite3.OperationalError('disk I/O error (simulee)'), 'Corrigez la cause', id='generique'),
    pytest.param(sqlite3.OperationalError('database is locked'), 'ouverte par un autre programme', id='verrou'),
])
def test_echec_d_init_apres_la_forcee_refus_definitif_sans_nouvelle_copie(
        base, dest, espions, monkeypatch, panne, geste):
    import database
    from db.backup import MigrationEchoueeApresSauvegarde
    _rendre_en_attente(base)
    _panne_dans_la_migration(monkeypatch, panne)

    with pytest.raises(MigrationEchoueeApresSauvegarde) as info:
        database.init_db()

    (nom,) = _avant_migration(dest)
    copie = os.path.join(dest, nom)
    message = str(info.value)
    assert copie in message
    assert 'intacte' in message

    assert 'panne technique pendant la mise à jour ; le détail est dans le journal' in message
    assert str(panne) not in message
    assert geste in message and 'puis relancez' in message
    assert 'libérez' not in message

    assert MIG_ID not in _ids_traces(copie) and not _a_la_table(copie, TABLE_MIG)
    assert espions == {'migrate': 1, 'versionnees': 1}
    empreinte_copie = _empreinte(copie)

    for _ in range(3):
        with pytest.raises(MigrationEchoueeApresSauvegarde) as encore:
            database.init_db()
        assert str(encore.value) == message
    assert _avant_migration(dest) == [nom]
    assert espions == {'migrate': 1, 'versionnees': 1}
    assert _empreinte(copie) == empreinte_copie

def test_une_erreur_d_init_sans_sauvegarde_forcee_n_est_pas_convertie_en_refus(base, dest, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import backup, schema

    def en_panne(conn):
        raise RuntimeError('panne de graine')

    monkeypatch.setattr(schema, '_seed_indices', en_panne)

    with pytest.raises(RuntimeError, match='panne de graine') as info:
        database.init_db()

    assert not isinstance(info.value, backup.DemarrageRefuse)
    assert _tous_fichiers(dest) == []

    with pytest.raises(RuntimeError, match='panne de graine'):
        database.init_db()

def test_requetes_apres_un_echec_d_init_503_qui_ne_boucle_pas(base, dest, app_hors_testing, espions, monkeypatch):
    """Documentation retirée de la version publique."""
    _rendre_en_attente(base)
    _panne_dans_la_migration(monkeypatch, sqlite3.OperationalError('disk I/O error (simulee)'))

    with app_hors_testing.app.test_client() as client:
        reponses = [client.get('/verifier/token-inexistant-b6') for _ in range(3)]

    assert [r.status_code for r in reponses] == [503, 503, 503]
    (forcee,) = _avant_migration(dest)
    texte = reponses[0].get_data(as_text=True)
    assert os.path.join(dest, forcee) in texte and 'intacte' in texte and 'puis relancez' in texte
    assert reponses[1].get_data(as_text=True) == reponses[2].get_data(as_text=True) == texte
    assert app_hors_testing._db_initialized is False
    assert espions == {'migrate': 1, 'versionnees': 1}
    assert len(_quotidiennes(dest)) <= 1

def test_demarrage_python_app_sort_avec_le_chemin_de_la_sauvegarde_si_l_init_echoue(
        base, dest, app_hors_testing, espions, monkeypatch, capsys):
    _rendre_en_attente(base)
    _panne_dans_la_migration(monkeypatch, sqlite3.OperationalError('disk I/O error (simulee)'))

    with pytest.raises(SystemExit) as info:
        app_hors_testing._initialiser_base_au_demarrage()

    assert info.value.code == 1
    (forcee,) = _avant_migration(dest)
    erreur = capsys.readouterr().err
    assert 'DEMARRAGE REFUSE' in erreur
    assert os.path.join(dest, forcee) in erreur and 'intacte' in erreur and 'puis relancez' in erreur
    assert app_hors_testing._db_initialized is False

def test_une_seule_forcee_par_processus_pour_une_meme_situation_une_de_plus_si_elle_change(base, dest):
    """Documentation retirée de la version publique."""
    import database
    from db import schema
    _rendre_en_attente(base, MIG_ID, TABLE_MIG)
    database.init_db()
    assert len(_avant_migration(dest)) == 1

    _rendre_en_attente(base, MIG_ID_2, TABLE_MIG_2)
    database.init_db()
    assert len(_avant_migration(dest)) == 2
    database.init_db()
    assert len(_avant_migration(dest)) == 2
    assert schema.etat_base_avant_init(base)['en_attente'] == []

def test_migration_tolerante_en_attente_une_forcee_par_processus_pas_une_par_appel(base, dest, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import backup, schema
    _sql(base, "DELETE FROM schema_migrations WHERE id=?", (MIG_TOLERANTE,))
    _panne_dans_la_migration(monkeypatch, RuntimeError('echec tolere'), mig_id=MIG_TOLERANTE)
    assert schema.etat_base_avant_init(base)['en_attente'] == [MIG_TOLERANTE]

    database.init_db()
    assert MIG_TOLERANTE not in _ids_traces(base)
    (nom,) = _avant_migration(dest)
    assert '_avant_migration_p5_09_adresses_' in nom, nom

    database.init_db()
    database.init_db()
    assert len(_avant_migration(dest)) == 1

    assert _sql(base, "SELECT COUNT(*) FROM journal_audit WHERE type_action='backup'") == [(1,)]

    backup.reinitialiser_sauvegardes_forcees_pour_tests()
    database.init_db()
    assert len(_avant_migration(dest)) == 2

def test_base_avec_tables_sans_schema_migrations_est_existante_et_sauvegardee(base, dest):
    from db import schema
    from db.backup import _verifier_sauvegarde_avant_migration  # noqa: F401 (existence)
    _sql(base, 'DROP TABLE schema_migrations')
    assert not _a_la_table(base, 'schema_migrations')

    etat = schema.etat_base_avant_init(base)

    assert etat['existante'] is True
    assert etat['en_attente'] == [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    resultat = schema._sauvegarde_forcee_si_necessaire()
    assert resultat is not None
    assert os.path.dirname(resultat['chemin']) == dest
    assert not _a_la_table(resultat['chemin'], 'schema_migrations')
    assert _a_la_table(resultat['chemin'], 'parametres')

@pytest.mark.parametrize('cas', ['absent', 'zero_octet'])
def test_quotidienne_sur_base_absente_ou_de_zero_octet_ne_cree_rien(tmp_path, monkeypatch, cas):
    import database
    from db import backup, core
    dossier = tmp_path / 'neuve'
    dossier.mkdir()
    chemin = str(dossier / 'gestion.db')
    if cas == 'zero_octet':
        open(chemin, 'wb').close()
    sauvegardes = tmp_path / 'legacy_backups'
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(sauvegardes))
    backup.reset_backup_auto_garde_fou_pour_tests()

    try:
        assert backup.backup_db_auto(intervalle_secondes=86400) is None
    finally:
        backup.reset_backup_auto_garde_fou_pour_tests()

    assert not sauvegardes.exists()
    assert os.path.exists(chemin) == (cas == 'zero_octet')
    if cas == 'zero_octet':
        assert os.path.getsize(chemin) == 0

def test_deux_forcees_de_la_meme_seconde_n_ont_jamais_le_meme_nom(base, dest, monkeypatch):
    """Documentation retirée de la version publique."""
    from datetime import datetime
    from db import backup

    class _Fige(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 12, 8, 0, 0)

    monkeypatch.setattr(backup, 'datetime', _Fige)
    noms = {backup._reserver_fichier_avant_migration(dest, [MIG_ID], False) for _ in range(5)}

    assert len(noms) == 5, noms
    for chemin in noms:
        assert re.search(r'gestion_backup_20261012_080000_avant_migration_exp20260912_so_[0-9a-f]{6}\.db$',
                         chemin), chemin

def test_reservation_exclusive_ne_reouvre_ni_n_ecrase_un_fichier_existant(base, dest, monkeypatch):
    """Documentation retirée de la version publique."""
    from datetime import datetime
    from db import backup

    class _Fige(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 12, 8, 0, 0)

    monkeypatch.setattr(backup, 'datetime', _Fige)
    monkeypatch.setattr(backup, '_suffixe_unique', lambda: 'aaaaaa')
    premier = backup._reserver_fichier_avant_migration(dest, [MIG_ID], False)
    with open(premier, 'wb') as f:
        f.write(b'ANCIEN INSTANTANE')
    suffixes = iter(['aaaaaa', 'bbbbbb'])
    monkeypatch.setattr(backup, '_suffixe_unique', lambda: next(suffixes))

    second = backup._reserver_fichier_avant_migration(dest, [MIG_ID], False)

    assert second != premier and second.endswith('_bbbbbb.db')
    with open(premier, 'rb') as f:
        assert f.read() == b'ANCIEN INSTANTANE'
    assert os.path.getsize(second) == 0

def _forcee_et_avertissement(base):
    """Documentation retirée de la version publique."""
    import database
    _rendre_en_attente(base)
    database.init_db()
    ligne = [d for (d,) in _sql(base, "SELECT description FROM journal_audit WHERE type_action='backup'")]
    assert len(ligne) == 1, ligne
    chemin = re.search(r'Sauvegarde vérifiée avant migration : (.+?\.db) \(en attente', ligne[0]).group(1)
    return chemin, ligne[0]

@pytest.mark.parametrize('defaut_utilisable', [True, False], ids=['defaut_ok', 'defaut_inutilisable'])
def test_destination_configuree_inaccessible_repli_defaut_puis_dossier_de_l_application(
        base, tmp_path, monkeypatch, caplog, defaut_utilisable):
    from db import backup, core
    inaccessible = _un_fichier(tmp_path, 'param_inaccessible')
    _poser_destination(inaccessible)
    defaut = tmp_path / 'defaut'
    app_backups = tmp_path / 'app_backups'
    monkeypatch.setattr(backup, '_repli_defaut_autorise', lambda: True)
    monkeypatch.setattr(backup, 'destination_backup_defaut',
                        (lambda: str(defaut)) if defaut_utilisable else (lambda: str(_un_fichier(tmp_path, 'defaut_fichier'))))
    monkeypatch.setattr(core, 'BACKUP_DIR', str(app_backups))

    with caplog.at_level('WARNING'):
        chemin, audit = _forcee_et_avertissement(base)

    attendu = defaut if defaut_utilisable else app_backups
    assert os.path.dirname(chemin) == str(attendu), chemin
    assert os.path.exists(chemin)

    for texte in (audit, ' '.join(caplog.messages)):
        assert 'backup_destination' in texte and str(inaccessible) in texte, texte

        assert f'paramètre « backup_destination » = « {inaccessible} »' in texte, texte
        assert str(attendu) in texte, texte

    assert not (app_backups.exists() and defaut_utilisable)

def test_destination_valide_aucun_repli_et_aucun_avertissement(base, dest):
    """Documentation retirée de la version publique."""
    chemin, audit = _forcee_et_avertissement(base)

    assert os.path.dirname(chemin) == dest
    assert 'inaccessible' not in audit

def test_sous_pytest_la_destination_par_defaut_n_est_jamais_un_candidat(base, tmp_path):
    """Documentation retirée de la version publique."""
    from db import backup, core
    _poser_destination(_un_fichier(tmp_path))

    candidats = [chemin for _lib, chemin in backup._candidats_destination_forcee()]

    assert os.path.normcase(backup.destination_backup_defaut()) not in [os.path.normcase(c) for c in candidats]
    assert candidats[-1] == core.BACKUP_DIR
    assert backup._repli_defaut_autorise() is False

def test_variable_d_environnement_surcharge_la_destination_configuree(base, dest, tmp_path, monkeypatch):
    surcharge = tmp_path / 'surcharge'
    monkeypatch.setenv('GESTION_LOCATIVE_BACKUP_DIR', str(surcharge))

    chemin, audit = _forcee_et_avertissement(base)

    assert os.path.dirname(chemin) == str(surcharge)
    assert _tous_fichiers(dest) == []
    assert 'inaccessible' not in audit

def test_variable_d_environnement_inaccessible_retombe_sur_le_parametre_en_la_nommant(
        base, dest, tmp_path, monkeypatch):
    monkeypatch.setenv('GESTION_LOCATIVE_BACKUP_DIR', str(_un_fichier(tmp_path, 'env_fichier')))

    chemin, audit = _forcee_et_avertissement(base)

    assert os.path.dirname(chemin) == dest
    assert 'GESTION_LOCATIVE_BACKUP_DIR' in audit

def test_aucun_repli_possible_le_refus_nomme_le_parametre_et_la_variable_d_environnement(
        base, tmp_path, espions, monkeypatch):
    import database
    from db import core
    from db.backup import SauvegardeAvantMigrationImpossible
    bloque = _un_fichier(tmp_path)
    _poser_destination(bloque)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(bloque))
    _rendre_en_attente(base)
    avant = _empreinte(base)

    with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
        database.init_db()

    message = str(info.value)
    assert 'backup_destination' in message
    assert 'GESTION_LOCATIVE_BACKUP_DIR' in message
    assert str(bloque) in message and 'puis relancez' in message
    assert _empreinte(base) == avant
    assert espions == {'migrate': 0, 'versionnees': 0}

def test_destination_disparue_le_logiciel_demarre_et_l_ecran_des_sauvegardes_reste_accessible(
        base, tmp_path, app_hors_testing, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core
    _poser_destination(_un_fichier(tmp_path, 'lecteur_absent'))
    app_backups = tmp_path / 'app_backups'
    monkeypatch.setattr(core, 'BACKUP_DIR', str(app_backups))
    _rendre_en_attente(base)

    with app_hors_testing.app.test_client() as client:
        premiere = client.get('/verifier/token-inexistant-b6')
        ecran = client.get('/backup')

    assert premiere.status_code != 503
    assert ecran.status_code == 200, ecran.status_code
    assert app_hors_testing._db_initialized is True
    assert MIG_ID in _ids_traces(base)
    assert len(_avant_migration(str(app_backups))) == 1

def test_rattrapage_de_donnees_sur_base_a_jour_declenche_la_sauvegarde(base, dest):
    """Documentation retirée de la version publique."""
    import database
    from db import schema
    _sql(base, "INSERT OR REPLACE INTO parametres(cle, valeur, id_societe) VALUES ('auto_quittance_email', '1', '')")
    assert schema.etat_base_avant_init(base) == {
        'existante': True, 'en_attente': [], 'schema_a_modifier': False, 'donnees_a_modifier': True}

    database.init_db()

    (nom,) = _avant_migration(dest)
    assert '_avant_migration_donnees_' in nom, nom
    copie = os.path.join(dest, nom)
    lire = "SELECT valeur FROM parametres WHERE cle='auto_quittance_email'"
    assert _sql(copie, lire) == [('1',)]
    assert _sql(base, lire) == [('automatique',)]

def test_base_a_jour_l_essai_a_blanc_mesure_zero_changement(base, dest):
    """Documentation retirée de la version publique."""
    import database
    from db import schema
    conn = sqlite3.connect(base)
    try:
        assert schema._essai_a_blanc(conn) == (False, False)
    finally:
        conn.close()
    assert schema.etat_base_avant_init(base)['donnees_a_modifier'] is False

    for _ in range(3):
        database.init_db()

    assert _avant_migration(dest) == []

def test_essai_a_blanc_en_echec_sauvegarde_par_precaution(base, dest, monkeypatch):
    import database
    from db import schema
    vrai_migrate = schema._migrate
    appels = []

    def migrate(conn):
        appels.append(1)
        if len(appels) == 1:
            raise sqlite3.OperationalError('essai a blanc casse')
        return vrai_migrate(conn)

    monkeypatch.setattr(schema, '_migrate', migrate)
    assert schema.etat_base_avant_init(base)['en_attente'] == []
    appels.clear()

    database.init_db()

    assert appels and len(appels) >= 2
    (nom,) = _avant_migration(dest)
    assert '_avant_migration_schema_' in nom, nom

@pytest.mark.parametrize('objet', ['trigger', 'index'])
def test_trigger_ou_index_manquant_sur_base_a_jour_declenche_la_sauvegarde(base, dest, objet):
    import database
    from db import schema

    nom_objet = next(n for (n,) in _sql(base, "SELECT name FROM sqlite_master WHERE type=? AND "
                                              "(name LIKE 'trg_%' OR name LIKE 'idx_%') ORDER BY name", (objet,))
                     if n in schema.SCHEMA)
    _sql(base, f'DROP {objet.upper()} "{nom_objet}"')
    assert _ids_traces(base) >= {m[0] for m in schema.MIGRATIONS_VERSIONNEES}

    database.init_db()

    (nom,) = _avant_migration(dest)
    copie = os.path.join(dest, nom)
    assert not _sql(copie, "SELECT 1 FROM sqlite_master WHERE name=?", (nom_objet,))
    assert _sql(base, "SELECT 1 FROM sqlite_master WHERE name=?", (nom_objet,))

def _copie_de(base, dest, nom):
    chemin = os.path.join(dest, nom)
    _COPIE_REELLE(base, chemin)
    return chemin

def _vider(chemin):
    conn = sqlite3.connect(chemin)
    conn.execute('PRAGMA foreign_keys=OFF')
    for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                             "AND name != 'schema_migrations' AND sql NOT LIKE 'CREATE VIRTUAL%' "
                             "AND name NOT LIKE '%\\_fts\\_%' ESCAPE '\\'").fetchall():
        try:
            conn.execute(f'DELETE FROM "{t}"')
        except sqlite3.Error:
            pass
    conn.commit()
    conn.close()

def _tronquer(chemin):
    conn = sqlite3.connect(chemin)
    conn.execute('PRAGMA foreign_keys=OFF')
    conn.execute('DELETE FROM parametres WHERE rowid > 5')
    conn.commit()
    conn.close()

def _sans_un_trigger(chemin):
    conn = sqlite3.connect(chemin)
    nom = conn.execute("SELECT name FROM sqlite_master WHERE type='trigger' ORDER BY name LIMIT 1").fetchone()[0]
    conn.execute(f'DROP TRIGGER "{nom}"')
    conn.commit()
    conn.close()

def _sans_un_index(chemin):
    conn = sqlite3.connect(chemin)
    nom = conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%' "
                       "ORDER BY name LIMIT 1").fetchone()[0]
    conn.execute(f'DROP INDEX "{nom}"')
    conn.commit()
    conn.close()

def _index_redefini(chemin):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(chemin)
    nom, table, sql = conn.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%' "
        "AND sql IS NOT NULL ORDER BY name LIMIT 1").fetchone()
    conn.execute(f'DROP INDEX "{nom}"')
    conn.execute(sql.replace('CREATE INDEX', 'CREATE INDEX', 1) + ' WHERE 1=1')
    conn.commit()
    conn.close()

def _avec_une_ligne_en_trop(chemin):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(chemin)
    conn.execute("INSERT INTO parametres(cle, valeur) VALUES ('ligne_en_trop_b6bis', 'x')")
    conn.commit()
    conn.close()

@pytest.mark.parametrize('mutilation, attendu', [
    pytest.param(_vider, 'ligne', id='tables_videes'),
    pytest.param(_tronquer, 'table parametres compte', id='table_tronquee'),
    pytest.param(_avec_une_ligne_en_trop, 'table parametres compte', id='ligne_en_trop'),
    pytest.param(_sans_un_trigger, 'structure', id='trigger_manquant'),
    pytest.param(_sans_un_index, 'structure', id='index_manquant'),
    pytest.param(_index_redefini, 'structure', id='index_redefini'),
])
def test_verification_refuse_une_copie_videe_tronquee_ou_privee_de_sa_structure(base, dest, mutilation, attendu):
    """Documentation retirée de la version publique."""
    from db import backup
    sain = _copie_de(base, dest, 'sain.db')
    assert backup._verifier_sauvegarde_avant_migration(sain, base) == (True, None)
    assert _sql(base, 'SELECT COUNT(*) FROM parametres')[0][0] > 5
    abime = _copie_de(base, dest, 'abime.db')
    mutilation(abime)

    ok, motif = backup._verifier_sauvegarde_avant_migration(abime, base)

    assert ok is False
    assert attendu in motif, motif

@pytest.mark.parametrize('mutilation, attendu', [
    pytest.param(_vider, 'ligne', id='tables_videes'),
    pytest.param(_tronquer, 'table parametres compte', id='table_tronquee'),
    pytest.param(_sans_un_trigger, 'structure', id='trigger_manquant'),
])
def test_init_db_refuse_une_copie_abimee_et_ne_migre_pas(base, dest, espions, monkeypatch, mutilation, attendu):
    import database
    from db.backup import SauvegardeAvantMigrationImpossible

    def copie_abimee(source, destination):
        _COPIE_REELLE(source, destination)
        mutilation(destination)

    from db import backup
    monkeypatch.setattr(backup, '_copier_base_sqlite', copie_abimee)
    _rendre_en_attente(base)
    avant = _empreinte(base)

    with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
        database.init_db()

    assert attendu in str(info.value), str(info.value)
    assert _empreinte(base) == avant
    assert espions == {'migrate': 0, 'versionnees': 0}
    assert _tous_fichiers(dest) == []

def test_la_copie_forcee_contient_toutes_les_donnees_de_la_base(base, dest):
    """Documentation retirée de la version publique."""
    import database
    _rendre_en_attente(base)
    avant = _comptes(base)
    assert avant['parametres'] > 5 and sum(avant.values()) > 50

    database.init_db()

    (nom,) = _avant_migration(dest)
    assert _comptes(os.path.join(dest, nom)) == avant

def test_est_erreur_de_verrou():
    from db.backup import est_erreur_de_verrou
    assert est_erreur_de_verrou(sqlite3.OperationalError('database is locked'))
    assert est_erreur_de_verrou(sqlite3.OperationalError('database table is locked'))
    assert est_erreur_de_verrou(sqlite3.OperationalError('database is busy'))
    assert not est_erreur_de_verrou(sqlite3.OperationalError('disk I/O error'))
    assert not est_erreur_de_verrou(OSError('disque plein'))
    try:
        try:
            raise sqlite3.OperationalError('database is locked')
        except sqlite3.OperationalError as cause:
            raise RuntimeError('enveloppe') from cause
    except RuntimeError as enveloppe:
        assert est_erreur_de_verrou(enveloppe)

def test_base_verrouillee_par_un_autre_programme_message_juste(base, espions):
    """Documentation retirée de la version publique."""
    import database
    from db.backup import SauvegardeAvantMigrationImpossible
    _rendre_en_attente(base)
    avant = _empreinte(base)
    autre = sqlite3.connect(base, isolation_level=None)
    autre.execute('BEGIN EXCLUSIVE')
    try:
        with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
            database.init_db()
    finally:
        autre.close()

    message = str(info.value)
    assert 'ouverte par un autre programme' in message and 'éditeur SQLite' in message
    assert 'fermez-le puis relancez' in message
    assert 'libérez' not in message and 'espace' not in message
    assert _empreinte(base) == avant
    assert espions == {'migrate': 0, 'versionnees': 0}

def test_verrou_pendant_la_copie_message_juste_et_aucun_fichier_laisse(base, dest, espions, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import backup
    from db.backup import SauvegardeAvantMigrationImpossible

    def copie_verrouillee(source, destination):
        raise sqlite3.OperationalError('database is locked')

    monkeypatch.setattr(backup, '_copier_base_sqlite', copie_verrouillee)
    _rendre_en_attente(base)
    avant = _empreinte(base)

    with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
        database.init_db()

    message = str(info.value)
    assert 'ouverte par un autre programme' in message and 'fermez-le puis relancez' in message
    assert 'libérez' not in message
    assert _empreinte(base) == avant and _tous_fichiers(dest) == []
    assert espions == {'migrate': 0, 'versionnees': 0}

def test_donnees_illisibles_hors_verrou_dit_que_le_fichier_ne_se_lit_pas(base, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import schema
    from db.backup import SauvegardeAvantMigrationImpossible

    def illisible(chemin=None):
        raise sqlite3.DatabaseError('file is not a database')

    monkeypatch.setattr(schema, 'etat_base_avant_init', illisible)

    with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
        database.init_db()

    message = str(info.value)
    assert 'le fichier de vos données ne se lit pas' in message and 'puis relancez' in message
    assert 'libérez' not in message and 'autre programme' not in message

def test_autre_cause_hors_lecture_garde_le_geste_espace_et_dossier(base, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import schema
    from db.backup import SauvegardeAvantMigrationImpossible

    def illisible(chemin=None):
        raise OSError('disque')

    monkeypatch.setattr(schema, 'etat_base_avant_init', illisible)

    with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
        database.init_db()

    assert 'libérez de l\'espace' in str(info.value) and 'autre programme' not in str(info.value)

def test_migration_en_echec_a_cause_d_un_verrou_apres_la_forcee_dit_autre_programme(
        base, dest, app_hors_testing, monkeypatch):
    """Documentation retirée de la version publique."""
    _rendre_en_attente(base)
    autre = sqlite3.connect(base, isolation_level=None)
    autre.execute('BEGIN IMMEDIATE')
    try:
        with app_hors_testing.app.test_client() as client:
            premiere = client.get('/verifier/token-inexistant-b6')
            seconde = client.get('/verifier/token-inexistant-b6')
    finally:
        autre.close()

    assert premiere.status_code == 503 and seconde.status_code == 503
    texte = premiere.get_data(as_text=True)
    assert 'ouverte par un autre programme' in texte and 'intacte' in texte
    assert len(_avant_migration(dest)) == 1

def test_la_forcee_contient_la_trace_de_la_quotidienne_pas_l_inverse(base, dest, app_hors_testing):
    """Documentation retirée de la version publique."""
    _rendre_en_attente(base)
    _sql(base, "DELETE FROM parametres WHERE cle='derniere_sauvegarde_auto'")

    app_hors_testing._initialiser_base_au_demarrage()

    (quotidienne,) = _quotidiennes(dest)
    (forcee,) = _avant_migration(dest)
    lire = "SELECT valeur FROM parametres WHERE cle='derniere_sauvegarde_auto'"
    assert _sql(os.path.join(dest, quotidienne), lire) == []
    assert _sql(os.path.join(dest, forcee), lire) != []
    assert _sql(base, lire) != []

def test_ids_courts_pour_nom_schema_puis_donnees():
    from db.backup import _ids_courts_pour_nom
    assert _ids_courts_pour_nom([], schema_a_modifier=True, donnees_a_modifier=True) == 'schema'
    assert _ids_courts_pour_nom([], donnees_a_modifier=True) == 'donnees'
    assert _ids_courts_pour_nom([]) == 'inconnue'
    assert _ids_courts_pour_nom(['a_b'], donnees_a_modifier=True) == 'a_b'
