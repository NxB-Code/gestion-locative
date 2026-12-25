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

def _a_la_colonne(chemin, table, colonne):
    return colonne in {r[1] for r in _sql(chemin, f'PRAGMA table_info({table})')}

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

def test_migration_en_attente_sauvegarde_forcee_contient_l_etat_d_avant(base, dest):
    import database
    _rendre_en_attente(base)

    database.init_db()

    fichiers = _avant_migration(dest)
    assert len(fichiers) == 1, f"une seule sauvegarde forcee attendue, observe : {fichiers}"
    nom = fichiers[0]
    assert nom.startswith('gestion_backup_') and nom.endswith('.db')
    assert '_avant_migration_exp20260912_so' in nom, nom
    copie = os.path.join(dest, nom)

    assert MIG_ID not in _ids_traces(copie)
    assert not _a_la_table(copie, TABLE_MIG)

    assert MIG_ID in _ids_traces(base)
    assert _a_la_table(base, TABLE_MIG)

    assert MIG_ID_2 in _ids_traces(copie)

def test_nom_cite_les_migrations_en_attente_dans_l_ordre_du_registre(base, dest):
    import database
    _rendre_en_attente(base, MIG_ID_2, TABLE_MIG_2)
    _rendre_en_attente(base, MIG_ID, TABLE_MIG)

    database.init_db()

    (nom,) = _avant_migration(dest)

    assert re.search(r'_avant_migration_exp20260912_so-exp20260912_so_[0-9a-f]{6}\.db$', nom), nom
    copie = os.path.join(dest, nom)
    assert not _a_la_table(copie, TABLE_MIG) and not _a_la_table(copie, TABLE_MIG_2)

def test_la_sauvegarde_forcee_precede_toute_modification(base, dest, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import schema
    _rendre_en_attente(base)
    vus = {}
    vrai_migrate, vraies_versionnees = schema._migrate, schema._appliquer_migrations_versionnees

    def migrate(conn):
        vus['migrate'] = list(_avant_migration(dest))
        return vrai_migrate(conn)

    def versionnees(conn):
        vus['versionnees'] = list(_avant_migration(dest))
        return vraies_versionnees(conn)

    monkeypatch.setattr(schema, '_migrate', migrate)
    monkeypatch.setattr(schema, '_appliquer_migrations_versionnees', versionnees)

    database.init_db()

    assert len(vus['migrate']) == 1, vus
    assert len(vus['versionnees']) == 1, vus

def test_la_sauvegarde_forcee_n_ecrit_rien_dans_la_base_source(base, dest):
    """Documentation retirée de la version publique."""
    import database
    _rendre_en_attente(base)
    avant = _sql(base, "SELECT valeur FROM parametres WHERE cle='derniere_sauvegarde_auto'")

    database.init_db()

    assert _avant_migration(dest)
    assert _sql(base, "SELECT valeur FROM parametres WHERE cle='derniere_sauvegarde_auto'") == avant

def test_la_sauvegarde_est_tracee_dans_journal_audit_et_journal_applicatif(base, dest, caplog):
    import database
    _rendre_en_attente(base)

    with caplog.at_level('INFO'):
        database.init_db()

    (nom,) = _avant_migration(dest)
    chemin = os.path.join(dest, nom)
    lignes = _sql(base, "SELECT type_action, description, est_automatique FROM journal_audit "
                        "WHERE type_action='backup'")
    assert any(chemin in d and MIG_ID in d and auto == 1 for _t, d, auto in lignes), lignes
    assert any(chemin in m for m in caplog.messages), caplog.messages

def test_second_demarrage_apres_migration_ne_resauvegarde_pas(base, dest):
    """Documentation retirée de la version publique."""
    import database
    _rendre_en_attente(base)
    database.init_db()
    assert len(_avant_migration(dest)) == 1

    database.init_db()

    assert len(_avant_migration(dest)) == 1

def test_base_a_jour_aucune_sauvegarde_forcee(base, dest):
    import database
    avant = _empreinte(base)

    database.init_db()

    assert _avant_migration(dest) == []
    assert _tous_fichiers(dest) == []

    _rendre_en_attente(base)
    database.init_db()
    assert len(_avant_migration(dest)) == 1
    assert avant != _empreinte(base)

def test_base_neuve_aucune_sauvegarde(tmp_path, monkeypatch):
    import database
    from db import core
    dossier = tmp_path / 'neuve' / 'données'
    chemin = str(dossier / 'gestion.db')
    sauvegardes = tmp_path / 'legacy_backups'
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(sauvegardes))
    assert not os.path.exists(chemin)

    database.init_db()

    assert os.path.exists(chemin) and _a_la_table(chemin, 'schema_migrations')
    assert _tous_fichiers(str(sauvegardes)) == []
    assert not sauvegardes.exists()

@pytest.mark.parametrize('contenu', ['fichier_vide', 'base_sans_table'])
def test_fichier_de_base_vide_ou_sans_table_est_une_base_neuve(tmp_path, monkeypatch, contenu):
    import database
    from db import core
    dossier = tmp_path / 'données'
    dossier.mkdir()
    chemin = str(dossier / 'gestion.db')
    if contenu == 'fichier_vide':
        open(chemin, 'wb').close()
    else:

        conn = sqlite3.connect(chemin)
        conn.execute('CREATE TABLE provisoire (x)')
        conn.execute('DROP TABLE provisoire')
        conn.commit()
        conn.close()
        assert os.path.getsize(chemin) > 0
    sauvegardes = tmp_path / 'legacy_backups'
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(sauvegardes))

    database.init_db()

    assert _a_la_table(chemin, 'schema_migrations')
    assert not sauvegardes.exists()

def test_etat_base_avant_init_distingue_neuve_a_jour_et_en_attente(base, tmp_path):
    from db import schema
    assert schema.etat_base_avant_init(str(tmp_path / 'absente.db')) == {
        'existante': False, 'en_attente': [], 'schema_a_modifier': False,
        'donnees_a_modifier': False}
    assert schema.etat_base_avant_init(base) == {
        'existante': True, 'en_attente': [], 'schema_a_modifier': False,
        'donnees_a_modifier': False}
    _rendre_en_attente(base, MIG_ID_2, TABLE_MIG_2)
    _rendre_en_attente(base, MIG_ID, TABLE_MIG)
    etat = schema.etat_base_avant_init(base)
    ordre = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    assert etat['en_attente'] == [MIG_ID_2, MIG_ID]
    assert ordre.index(MIG_ID_2) < ordre.index(MIG_ID)

@pytest.mark.parametrize('cas', ['colonne_de_migrate', 'table_de_schema', 'index_de_schema'])
def test_ajout_non_versionne_sur_base_a_jour_declenche_la_sauvegarde(base, dest, cas):
    """Documentation retirée de la version publique."""
    import database
    if cas == 'colonne_de_migrate':
        _sql(base, "ALTER TABLE locataires DROP COLUMN garant_nom")
        assert not _a_la_colonne(base, 'locataires', 'garant_nom')
    elif cas == 'table_de_schema':
        _sql(base, "DROP TABLE contrats_fournisseurs")
    else:
        _sql(base, "DROP INDEX idx_contrats_frn_bien")
    from db import schema
    assert _ids_traces(base) >= {m[0] for m in schema.MIGRATIONS_VERSIONNEES}

    database.init_db()

    (nom,) = _avant_migration(dest)
    assert '_avant_migration_schema' in nom, nom
    copie = os.path.join(dest, nom)
    if cas == 'colonne_de_migrate':
        assert not _a_la_colonne(copie, 'locataires', 'garant_nom')
        assert _a_la_colonne(base, 'locataires', 'garant_nom')
    elif cas == 'table_de_schema':
        assert not _a_la_table(copie, 'contrats_fournisseurs')
        assert _a_la_table(base, 'contrats_fournisseurs')
    else:
        assert not _sql(copie, "SELECT 1 FROM sqlite_master WHERE name='idx_contrats_frn_bien'")
        assert _sql(base, "SELECT 1 FROM sqlite_master WHERE name='idx_contrats_frn_bien'")

def _verifier_refus(base, dest_cause, espions, avant, exc):
    from db.backup import SauvegardeAvantMigrationImpossible
    assert isinstance(exc, SauvegardeAvantMigrationImpossible)
    message = str(exc)
    assert 'Sauvegarde impossible avant mise à jour de la base' in message
    assert str(dest_cause) in message
    assert 'puis relancez' in message
    assert _empreinte(base) == avant
    assert MIG_ID not in _ids_traces(base) and not _a_la_table(base, TABLE_MIG)
    assert espions == {'migrate': 0, 'versionnees': 0}, espions

def test_destination_inutilisable_refus_sans_aucune_migration(base, tmp_path, espions, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core
    from db.backup import SauvegardeAvantMigrationImpossible
    pas_un_dossier = tmp_path / 'fichier_qui_bloque'
    pas_un_dossier.write_text('je suis un fichier')
    _poser_destination(pas_un_dossier)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(pas_un_dossier))
    _rendre_en_attente(base)
    avant = _empreinte(base)

    with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
        database.init_db()

    _verifier_refus(base, pas_un_dossier, espions, avant, info.value)
    assert pas_un_dossier.read_text() == 'je suis un fichier'

def test_echec_de_copie_refus_et_aucun_fichier_partiel(base, dest, espions, monkeypatch):
    import database
    from db import backup
    from db.backup import SauvegardeAvantMigrationImpossible
    _rendre_en_attente(base)
    avant = _empreinte(base)

    def disque_plein(source, destination):
        with open(destination, 'wb') as f:
            f.write(b'SQLite format 3\x00 partiel')
        raise OSError('disque plein')

    monkeypatch.setattr(backup, '_copier_base_sqlite', disque_plein)

    with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
        database.init_db()

    _verifier_refus(base, dest, espions, avant, info.value)

    assert 'disque plein' not in str(info.value)
    assert 'panne technique pendant la copie ou sa vérification ; le détail est dans le journal' in str(info.value)
    assert _tous_fichiers(dest) == []

def test_etat_de_la_base_illisible_refus_sans_rien_toucher(tmp_path, monkeypatch, espions):
    """Documentation retirée de la version publique."""
    import database
    from db import core
    from db.backup import SauvegardeAvantMigrationImpossible
    dossier = tmp_path / 'données'
    dossier.mkdir()
    chemin = str(dossier / 'gestion.db')
    with open(chemin, 'wb') as f:
        f.write(b'ceci n est pas une base SQLite' * 200)
    sauvegardes = tmp_path / 'legacy_backups'
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(sauvegardes))
    avant = _empreinte(chemin)

    with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
        database.init_db()

    assert 'état de la base illisible' in str(info.value)
    assert 'puis relancez' in str(info.value)
    assert _empreinte(chemin) == avant
    assert espions == {'migrate': 0, 'versionnees': 0}

def _copie_corrompue(source, destination):
    with open(destination, 'wb') as f:
        f.write(b'ceci n est pas une base SQLite' * 50)

def _copie_saine_mais_vide(source, destination):
    conn = sqlite3.connect(destination)
    conn.execute('CREATE TABLE autre_chose (x)')
    conn.commit()
    conn.close()

def _copie_saine_sans_une_trace(source, destination):
    _COPIE_REELLE(source, destination)
    _sql(destination, "DELETE FROM schema_migrations WHERE id='p3_fix_rapprochement_x100'")

@pytest.mark.parametrize('copie, attendu', [
    pytest.param(_copie_corrompue, 'base de données valide', id='corrompue'),
    pytest.param(_copie_saine_mais_vide, 'mêmes tables', id='saine_mais_autres_tables'),
    pytest.param(_copie_saine_sans_une_trace, 'liste de migrations', id='saine_mais_autres_migrations'),
])
def test_verification_refuse_une_sauvegarde_non_conforme(base, dest, espions, monkeypatch, copie, attendu):
    import database
    from db import backup
    from db.backup import SauvegardeAvantMigrationImpossible
    _rendre_en_attente(base)
    avant = _empreinte(base)
    monkeypatch.setattr(backup, '_copier_base_sqlite', copie)

    with pytest.raises(SauvegardeAvantMigrationImpossible) as info:
        database.init_db()

    _verifier_refus(base, dest, espions, avant, info.value)
    assert attendu in str(info.value), str(info.value)
    assert _tous_fichiers(dest) == []

def test_verification_accepte_la_copie_conforme_temoin(base, dest):
    """Documentation retirée de la version publique."""
    from db import backup
    _rendre_en_attente(base)
    chemin = os.path.join(dest, 'temoin.db')
    backup._copier_base_sqlite(base, chemin)
    assert backup._verifier_sauvegarde_avant_migration(chemin, base) == (True, None)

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

def _quotidiennes(dossier):
    return [f for f in _tous_fichiers(dossier)
            if f.startswith('gestion_backup_') and '_avant_migration_' not in f]

def test_la_sauvegarde_quotidienne_precede_init_db_au_premier_hit(base, dest, app_hors_testing):
    """Documentation retirée de la version publique."""
    _sql(base, "DELETE FROM parametres WHERE cle='gemma_actif'")
    assert not _sql(base, "SELECT 1 FROM parametres WHERE cle='gemma_actif'")

    with app_hors_testing.app.test_client() as client:
        client.get('/verifier/token-inexistant-b6')

    (quotidienne,) = _quotidiennes(dest)
    assert not _sql(os.path.join(dest, quotidienne), "SELECT 1 FROM parametres WHERE cle='gemma_actif'")
    assert _sql(base, "SELECT 1 FROM parametres WHERE cle='gemma_actif'")
    assert _avant_migration(dest) == []

def test_la_quotidienne_et_la_forcee_contiennent_l_etat_d_avant_au_premier_hit(base, dest, app_hors_testing):
    _rendre_en_attente(base)

    with app_hors_testing.app.test_client() as client:
        client.get('/verifier/token-inexistant-b6')

    (forcee,) = _avant_migration(dest)
    (quotidienne,) = _quotidiennes(dest)
    for nom in (forcee, quotidienne):
        assert not _a_la_table(os.path.join(dest, nom), TABLE_MIG), nom
    assert _a_la_table(base, TABLE_MIG)

def test_premier_hit_refuse_en_503_sans_migrer_puis_reessaie_une_fois_le_dossier_corrige(
        base, dest, tmp_path, app_hors_testing, espions, monkeypatch):
    from db import core
    pas_un_dossier = tmp_path / 'fichier_qui_bloque'
    pas_un_dossier.write_text('x')
    _poser_destination(pas_un_dossier)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(pas_un_dossier))
    _rendre_en_attente(base)
    avant = _empreinte(base)

    with app_hors_testing.app.test_client() as client:
        reponse = client.get('/verifier/token-inexistant-b6')

        assert reponse.status_code == 503
        texte = reponse.get_data(as_text=True)
        assert 'Sauvegarde impossible avant mise à jour de la base' in texte
        assert str(pas_un_dossier) in texte and 'puis relancez' in texte
        assert app_hors_testing._db_initialized is False
        assert _empreinte(base) == avant
        assert espions == {'migrate': 0, 'versionnees': 0}

        conn = sqlite3.connect(base)
        conn.execute("UPDATE parametres SET valeur=? WHERE cle='backup_destination'", (dest,))
        conn.commit()
        conn.close()
        reponse = client.get('/verifier/token-inexistant-b6')

    assert reponse.status_code != 503
    assert app_hors_testing._db_initialized is True
    assert MIG_ID in _ids_traces(base) and _a_la_table(base, TABLE_MIG)
    assert len(_avant_migration(dest)) == 1

def test_demarrage_python_app_sort_avec_le_message_si_la_sauvegarde_est_impossible(
        base, tmp_path, app_hors_testing, espions, capsys, monkeypatch):
    from db import core
    pas_un_dossier = tmp_path / 'fichier_qui_bloque'
    pas_un_dossier.write_text('x')
    _poser_destination(pas_un_dossier)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(pas_un_dossier))
    _rendre_en_attente(base)
    avant = _empreinte(base)

    with pytest.raises(SystemExit) as info:
        app_hors_testing._initialiser_base_au_demarrage()

    assert info.value.code == 1
    erreur = capsys.readouterr().err
    assert 'Sauvegarde impossible avant mise à jour de la base' in erreur
    assert str(pas_un_dossier) in erreur and 'puis relancez' in erreur
    assert app_hors_testing._db_initialized is False
    assert _empreinte(base) == avant
    assert espions == {'migrate': 0, 'versionnees': 0}

def test_demarrage_python_app_ordre_quotidienne_puis_forcee_puis_migration(base, dest, app_hors_testing):
    _rendre_en_attente(base)
    _sql(base, "DELETE FROM parametres WHERE cle='gemma_actif'")

    app_hors_testing._initialiser_base_au_demarrage()

    assert app_hors_testing._db_initialized is True
    (quotidienne,) = _quotidiennes(dest)
    (forcee,) = _avant_migration(dest)
    for nom in (quotidienne, forcee):
        copie = os.path.join(dest, nom)
        assert not _a_la_table(copie, TABLE_MIG), nom
        assert not _sql(copie, "SELECT 1 FROM parametres WHERE cle='gemma_actif'"), nom
    assert _a_la_table(base, TABLE_MIG)

def test_une_autre_erreur_d_init_reste_un_avertissement(base, app_hors_testing, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    def casse():
        raise RuntimeError('autre panne')

    monkeypatch.setattr(app_hors_testing, 'init_db', casse)

    with caplog.at_level('WARNING'):
        app_hors_testing._initialiser_base_au_demarrage()

    assert app_hors_testing._db_initialized is False
    assert any('autre panne' in m for m in caplog.messages)

@pytest.mark.parametrize('drapeau', ['TESTING', 'DISABLE_AUTO_BACKUP'])
def test_quotidienne_avant_init_respecte_les_deux_gardes(base, dest, app_hors_testing, monkeypatch, drapeau):
    """Documentation retirée de la version publique."""
    monkeypatch.setitem(app_hors_testing.app.config, drapeau, True)

    app_hors_testing._sauvegarde_quotidienne_avant_init()

    assert _quotidiennes(dest) == []
    monkeypatch.setitem(app_hors_testing.app.config, drapeau, False)
    app_hors_testing._sauvegarde_quotidienne_avant_init()
    assert len(_quotidiennes(dest)) == 1

def test_quotidienne_sur_base_neuve_ne_cree_ni_fichier_ni_sauvegarde(tmp_path, monkeypatch, app_hors_testing):
    """Documentation retirée de la version publique."""
    import database
    from db import backup, core
    chemin = str(tmp_path / 'neuve' / 'gestion.db')
    os.makedirs(os.path.dirname(chemin))
    sauvegardes = tmp_path / 'legacy_backups'
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(sauvegardes))

    assert backup.backup_db_auto(intervalle_secondes=86400) is None

    assert not os.path.exists(chemin)
    assert not sauvegardes.exists()

def test_ids_courts_pour_nom():
    from db.backup import _ids_courts_pour_nom
    assert _ids_courts_pour_nom(['a_b', 'C D']) == 'a_b-c_d'
    assert _ids_courts_pour_nom(['a', 'b', 'c', 'd', 'e']) == 'a-b-c-et2'
    assert _ids_courts_pour_nom([], schema_a_modifier=True) == 'schema'
    assert _ids_courts_pour_nom(['x' * 40]) == 'x' * 14
