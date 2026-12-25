"""Documentation retirée de la version publique."""
from __future__ import annotations

import dataclasses
import hashlib
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RACINE not in sys.path:
    sys.path.insert(0, _RACINE)

from db import backup  # noqa: E402
from db import core  # noqa: E402
from db import garde_version as gv  # noqa: E402

MIG_ID = 'exp20260912_soumissions_revision'
TABLE_MIG = 'soumissions_revision'
FUTUR = '20991231_futur'
REGISTRE = frozenset({'a', 'b'})
HEAD_MASTER = b'ref: refs/heads/master\n'
GITDIR_AILLEURS = 'gitdir: {}/.git/worktrees/w'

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

def _rendre_en_attente(db, mig_id=MIG_ID, table=TABLE_MIG):
    """Documentation retirée de la version publique."""
    _sql(db, "DELETE FROM schema_migrations WHERE id=?", (mig_id,))
    _sql(db, f'DROP TABLE "{table}"')
    assert mig_id not in _ids_traces(db)

def _quotidiennes(dossier):
    return [f for f in _tous_fichiers(dossier)
            if f.startswith('gestion_backup_') and '_avant_migration_' not in f]

def _avant_migration(dossier):
    if not os.path.isdir(dossier):
        return []
    return sorted(f for f in os.listdir(dossier) if '_avant_migration_' in f)

def _tous_fichiers(dossier):
    return sorted(os.listdir(dossier)) if os.path.isdir(dossier) else []

def _instantane(dossier):
    """Documentation retirée de la version publique."""
    resultat = {}
    for nom in sorted(os.listdir(dossier)):
        chemin = os.path.join(dossier, nom)
        resultat[nom] = open(chemin, 'rb').read() if os.path.isfile(chemin) else None
    return resultat

def _base_a_ids(chemin, ids):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(str(chemin))
    try:
        conn.execute("CREATE TABLE schema_migrations (id TEXT PRIMARY KEY, applique_le TEXT)")
        conn.executemany("INSERT INTO schema_migrations (id) VALUES (?)", [(i,) for i in ids])
        conn.commit()
    finally:
        conn.close()
    return str(chemin)

def _ecrire_head(racine, octets):
    git = os.path.join(str(racine), '.git')
    os.makedirs(git, exist_ok=True)
    with open(os.path.join(git, 'HEAD'), 'wb') as f:
        f.write(octets)
    return str(racine)

def _principal(tmp_path, nom='P', head=HEAD_MASTER):
    racine = tmp_path / nom
    racine.mkdir(parents=True, exist_ok=True)
    return _ecrire_head(racine, head)

def _worktree(tmp_path, nom='W', pointeur=None):
    racine = tmp_path / nom
    racine.mkdir(parents=True, exist_ok=True)
    texte = pointeur if pointeur is not None else GITDIR_AILLEURS.format(tmp_path / 'ailleurs')
    (racine / '.git').write_bytes(texte.encode('utf-8'))
    return str(racine)

def _jonction(lien, cible):
    """Documentation retirée de la version publique."""
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(lien), str(cible)], check=True, capture_output=True)

def _retirer_jonction(lien):
    try:
        os.rmdir(str(lien))
    except OSError:
        pass

def _juger(tmp_path, racine_code, ids=None, *, racine_base=None, registre=REGISTRE, mode_preuve=False,
           base_reelle=True, chemin_base=None, restauration=gv.PHRASE_RIEN):
    if chemin_base is None:
        chemin_base = str(tmp_path / 'ailleurs' / 'gestion.db')
    return gv.juger_demarrage(racine_code, racine_base, chemin_base, ids, registre,
                              mode_preuve, base_reelle, restauration)

def test_principal_sur_master_feu_vert(tmp_path):
    assert _juger(tmp_path, _principal(tmp_path)) is None

@pytest.mark.parametrize('head', [b'ref: refs/heads/master\r\n', b'ref: refs/heads/master'],
                         ids=['crlf', 'sans_fin_de_ligne'])
def test_fin_de_ligne_windows_ou_absente_feu_vert(tmp_path, head):
    assert _juger(tmp_path, _principal(tmp_path, head=head)) is None

def test_principal_sur_une_branche_refuse(tmp_path):
    verdict = _juger(tmp_path, _principal(tmp_path, head=b'ref: refs/heads/lot/ir-4b-rb\n'))
    assert isinstance(verdict, gv.CodeNonValide)
    assert verdict.raison == 'branche'
    assert gv.RAISONS_CODE['branche'] in str(verdict)
    assert gv.PHRASE_RIEN in str(verdict)
    assert 'lot/ir-4b-rb' in str(verdict)

@pytest.mark.parametrize('head', [
    b'ref: refs/heads/master2\n', b'ref: refs/heads/masterx\n', b'ref: refs/heads/Master\n',
    b'ref: refs/heads/master \n', b'ref: refs/heads/master\t\n', b'ref:refs/heads/master\n',
    b'\xef\xbb\xbfref: refs/heads/master\n', b'ref: refs/heads/master\n\n',
], ids=['master2', 'masterx', 'Master', 'espace', 'tabulation', 'sans_espace', 'bom', 'double_fin_de_ligne'])
def test_variantes_proches_de_master_refusees(tmp_path, head):
    verdict = _juger(tmp_path, _principal(tmp_path, head=head))
    assert isinstance(verdict, gv.CodeNonValide)
    assert verdict.raison == 'branche'

def test_tete_detachee_refusee(tmp_path):
    verdict = _juger(tmp_path, _principal(tmp_path, head=(b'a1b2c3d4' * 5) + b'\n'))
    assert isinstance(verdict, gv.CodeNonValide)
    assert verdict.raison == 'branche'
    assert 'détachée' in str(verdict)

@pytest.mark.parametrize('cas', ['sans_head', 'vide', 'dossier', 'non_utf8'])
def test_depot_illisible_refuse(tmp_path, cas):
    racine = tmp_path / 'P'
    (racine / '.git').mkdir(parents=True)
    if cas == 'vide':
        (racine / '.git' / 'HEAD').write_bytes(b'')
    elif cas == 'dossier':
        (racine / '.git' / 'HEAD').mkdir()
    elif cas == 'non_utf8':
        (racine / '.git' / 'HEAD').write_bytes(b'\xff\xfe')
    verdict = _juger(tmp_path, str(racine))
    assert isinstance(verdict, gv.CodeNonValide)
    if cas == 'vide':
        assert verdict.raison == 'branche'
        assert verdict.repere == 'HEAD vide'
    else:
        assert verdict.raison == 'illisible'
        assert "n'a pas pu vérifier" in str(verdict)

def test_git_ni_dossier_ni_fichier_refuse_illisible(tmp_path):
    """Documentation retirée de la version publique."""
    racine = tmp_path / 'P'
    racine.mkdir()
    cible = tmp_path / 'cible_supprimee'
    cible.mkdir()
    lien = racine / '.git'
    _jonction(lien, cible)
    try:
        os.rmdir(str(cible))
        assert not os.path.isdir(lien) and not os.path.isfile(lien) and os.path.lexists(lien)
        assert gv.lire_etat_depot(str(racine))[0] == 'illisible'
        verdict = _juger(tmp_path, str(racine))
        assert isinstance(verdict, gv.CodeNonValide)
        assert verdict.raison == 'illisible'
        assert "n'a pas pu vérifier" in str(verdict)

        assert gv.racine_du_principal(str(tmp_path / 'ailleurs'), str(racine), str(tmp_path / 'x.db')) == str(racine)
    finally:
        _retirer_jonction(lien)

@pytest.mark.parametrize('head, attendu', [
    (b'ref: refs/heads/' + b'x' * 100 + b'\n', (b'ref: refs/heads/' + b'x' * 100).decode()[:80]),
    (b'zz' * 60 + b'\n', 'zz' * 40),
], ids=['ref_longue', 'ni_ref_ni_hexadecimal'])
def test_repere_de_branche_tronque_a_80_caracteres(tmp_path, head, attendu):
    """Documentation retirée de la version publique."""
    verdict = _juger(tmp_path, _principal(tmp_path, head=head))
    assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'branche'
    assert len(attendu) == 80
    assert verdict.repere == attendu

@pytest.mark.parametrize('ids', [{'a'}, None], ids=['en_retard', 'sans_base'])
def test_worktree_neutre_pour_la_regle_de_head(tmp_path, ids):
    assert _juger(tmp_path, _worktree(tmp_path), ids) is None

    faux = tmp_path / 'faux'
    _ecrire_head(faux, b'ref: refs/heads/lot/x\n')
    racine = _worktree(tmp_path, 'W2', pointeur=f'gitdir: {faux}/.git/worktrees/w')
    assert _juger(tmp_path, racine, ids) is None

def test_dossier_livre_sans_git_neutre(tmp_path):
    livre = tmp_path / 'Logiciel'
    livre.mkdir()
    assert _juger(tmp_path, str(livre), {'a'}) is None
    assert gv.lire_etat_depot(str(livre))[0] == 'hors_depot'

def test_mode_preuve_neutre_hors_du_principal(tmp_path):
    racine = _principal(tmp_path, head=b'ref: refs/heads/lot/x\n')
    assert _juger(tmp_path, racine, {'a', 'zz'}, mode_preuve=True) is None

def test_base_non_reelle_hors_du_principal_neutre(tmp_path):
    racine = _principal(tmp_path, head=b'ref: refs/heads/lot/x\n')
    assert _juger(tmp_path, racine, {'a', 'zz'}, base_reelle=False) is None
    assert _juger(tmp_path, str(tmp_path / 'inexistant'), {'a', 'zz'}, base_reelle=False) is None

@pytest.mark.parametrize('forme', ['principal', 'worktree', 'sans_git'])
def test_base_plus_recente(tmp_path, forme):
    if forme == 'principal':
        racine = _principal(tmp_path)
    elif forme == 'worktree':
        racine = _worktree(tmp_path)
    else:
        racine = str(tmp_path / 'Logiciel')
        os.makedirs(racine)
    verdict = _juger(tmp_path, racine, {'a', 'b', 'zz'})
    assert isinstance(verdict, gv.BasePlusRecenteQueLeCode)
    assert 'zz' in str(verdict)
    assert 'ne restaurez aucune sauvegarde' in str(verdict)
    for ids in ({'a'}, set(), None):
        assert _juger(tmp_path, racine, ids) is None

def test_le_code_est_juge_avant_la_base(tmp_path):
    racine = _principal(tmp_path, head=b'ref: refs/heads/lot/x\n')
    verdict = _juger(tmp_path, racine, {'zz'})
    assert isinstance(verdict, gv.CodeNonValide)

def _lire_pur(dossier, chemin, capsys, caplog, **kw):
    """Documentation retirée de la version publique."""
    avant = _instantane(dossier)
    capsys.readouterr()
    caplog.set_level(logging.DEBUG)
    resultat = gv.lire_ids_d_une_base(chemin, **kw)
    apres = _instantane(dossier)
    assert avant == apres
    sortie = capsys.readouterr()
    assert sortie.out == '' and sortie.err == ''
    assert caplog.records == []
    return resultat

def test_lecteur_fichier_absent(tmp_path, capsys, caplog):
    chemin = str(tmp_path / 'absente.db')
    res = _lire_pur(str(tmp_path), chemin, capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_ABSENTE
    assert res.presents is None and res.absents_du_registre is None
    assert not os.path.exists(chemin)

def test_lecteur_fichier_vide(tmp_path, capsys, caplog):
    chemin = tmp_path / 'vide.db'
    chemin.write_bytes(b'')
    res = _lire_pur(str(tmp_path), str(chemin), capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_VIDE
    assert res.presents is None and res.absents_du_registre is None
    assert os.path.getsize(chemin) == 0

def test_lecteur_fichier_qui_n_est_pas_une_base(tmp_path, capsys, caplog):
    chemin = tmp_path / 'texte.db'
    chemin.write_bytes(b'ceci n est pas une base SQLite' * 200)
    assert os.path.getsize(chemin) == 6000
    res = _lire_pur(str(tmp_path), str(chemin), capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_PAS_UNE_BASE
    assert res.presents is None and res.absents_du_registre is None
    assert res.cause

def test_lecteur_ancien_message_sqlite_pas_une_base(tmp_path, monkeypatch, capsys, caplog):
    """Documentation retirée de la version publique."""
    chemin = _base_a_ids(tmp_path / 'b.db', {'a'})

    def lever(_chemin):
        raise sqlite3.DatabaseError('file is encrypted or is not a database')

    monkeypatch.setattr(gv, '_ouvrir_en_lecture_seule', lever)
    res = _lire_pur(str(tmp_path), chemin, capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_PAS_UNE_BASE
    assert res.presents is None and res.absents_du_registre is None
    assert 'is not a database' in res.cause

def test_lecteur_dossier_et_chemin_a_octet_nul_illisibles(tmp_path, capsys, caplog):
    """Documentation retirée de la version publique."""
    dossier = tmp_path / 'gestion.db'
    dossier.mkdir()
    res = _lire_pur(str(tmp_path), str(dossier), capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_ILLISIBLE
    assert res.presents is None and res.absents_du_registre is None
    assert res.cause
    res = _lire_pur(str(tmp_path), str(tmp_path / 'x.db') + '\x00', capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_ILLISIBLE
    assert res.presents is None and res.absents_du_registre is None
    assert res.cause

def test_lecteur_base_illisible(tmp_path, monkeypatch, capsys, caplog):
    chemin = _base_a_ids(tmp_path / 'b.db', {'a'})
    for texte in ('database is locked', 'attempt to write a readonly database'):
        def lever(_chemin, _texte=texte):
            raise sqlite3.OperationalError(_texte)
        monkeypatch.setattr(gv, '_ouvrir_en_lecture_seule', lever)
        res = _lire_pur(str(tmp_path), chemin, capsys, caplog, ids_registre=REGISTRE)
        assert res.etat == gv.ETAT_ILLISIBLE
        assert res.presents is None and res.absents_du_registre is None
        assert texte in res.cause
    res = _lire_pur(str(tmp_path), 42, capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_ILLISIBLE
    assert res.presents is None and res.absents_du_registre is None

def test_lecteur_base_sans_table_de_migrations(tmp_path, capsys, caplog):
    chemin = tmp_path / 'sans_table.db'
    conn = sqlite3.connect(str(chemin))
    conn.execute("CREATE TABLE autre (x INTEGER)")
    conn.commit()
    conn.close()
    res = _lire_pur(str(tmp_path), str(chemin), capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_SANS_TABLE
    assert res.presents is None
    assert res.absents_du_registre is None

def test_lecteur_base_lue(tmp_path, db_test, capsys, caplog):
    dossier = tmp_path / 'lectures'
    dossier.mkdir()
    a = _base_a_ids(dossier / 'a.db', {'a'})
    res = _lire_pur(str(dossier), a, capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_LUE
    assert res.presents == frozenset({'a'})
    assert res.absents_du_registre == ()
    inconnus = _base_a_ids(dossier / 'inconnus.db', {'a', 'zz', 'c'})
    res = _lire_pur(str(dossier), inconnus, capsys, caplog, ids_registre=REGISTRE)
    assert res.absents_du_registre == ('c', 'zz')
    vide = _base_a_ids(dossier / 'vide.db', set())
    res = _lire_pur(str(dossier), vide, capsys, caplog, ids_registre=REGISTRE)
    assert res.etat == gv.ETAT_LUE and res.presents == frozenset() and res.absents_du_registre == ()
    copie = str(dossier / 'copie.db')
    shutil.copyfile(db_test, copie)
    res = _lire_pur(str(dossier), copie, capsys, caplog)
    assert res.etat == gv.ETAT_LUE and res.absents_du_registre == ()
    with pytest.raises(dataclasses.FrozenInstanceError):
        res.etat = 'autre'

def test_lecteur_chemin_de_forme_reelle_est_lu(tmp_path, db_test, capsys, caplog):
    """Documentation retirée de la version publique."""
    dossier = tmp_path / 'Projets' / 'Gestion locative (principal)' / 'Application_Gestion_Locative' / 'données'
    dossier.mkdir(parents=True)
    chemin = str(dossier / 'gestion.db')
    shutil.copyfile(db_test, chemin)
    res = _lire_pur(str(dossier), chemin, capsys, caplog)
    assert res.etat == gv.ETAT_LUE
    assert res.absents_du_registre == ()
    assert res.presents

def test_lecteur_chemin_avec_diese_et_pourcent_est_lu(tmp_path, db_test, capsys, caplog):
    """Documentation retirée de la version publique."""
    dossier = tmp_path / 'Dossier #1 à 100%41' / 'données'
    dossier.mkdir(parents=True)
    chemin = str(dossier / 'gestion.db')
    shutil.copyfile(db_test, chemin)
    res = _lire_pur(str(dossier), chemin, capsys, caplog)
    assert res.etat == gv.ETAT_LUE
    assert res.absents_du_registre == ()
    assert res.presents

def test_lecture_comme_la_forcee(tmp_path):
    absente = str(tmp_path / 'absente.db')
    assert gv._lire_ids_comme_la_forcee(absente) is None
    assert not os.path.exists(absente)
    (tmp_path / 'vide.db').write_bytes(b'')
    assert gv._lire_ids_comme_la_forcee(str(tmp_path / 'vide.db')) is None
    conn = sqlite3.connect(str(tmp_path / 'sans_table.db'))
    conn.execute("CREATE TABLE autre (x INTEGER)")
    conn.commit()
    conn.close()
    assert gv._lire_ids_comme_la_forcee(str(tmp_path / 'sans_table.db')) == set()
    avec = _base_a_ids(tmp_path / 'avec.db', {'a', 'zz'})
    empreinte = _empreinte(avec)
    assert gv._lire_ids_comme_la_forcee(avec) == {'a', 'zz'}
    assert _empreinte(avec) == empreinte
    (tmp_path / 'texte.db').write_bytes(b'ceci n est pas une base SQLite' * 200)
    with pytest.raises(sqlite3.DatabaseError):
        gv._lire_ids_comme_la_forcee(str(tmp_path / 'texte.db'))

def test_points_de_doublure_par_defaut():
    assert gv._racine_du_code() == os.path.dirname(core.BASE_DIR)
    assert gv._chemin_est_vraie_base(core.DB_PATH) == core._db_path_est_prod(core.DB_PATH)

@pytest.mark.parametrize('nom, est_dossier', [
    ('MERGE_HEAD', False), ('CHERRY_PICK_HEAD', False), ('REVERT_HEAD', False),
    ('rebase-merge', True), ('rebase-apply', True)])
def test_operation_git_en_cours_refusee(tmp_path, nom, est_dossier):
    racine = _principal(tmp_path)
    cible = os.path.join(racine, '.git', nom)
    if est_dossier:
        os.makedirs(cible)
    else:
        open(cible, 'wb').close()
    verdict = _juger(tmp_path, racine)
    assert isinstance(verdict, gv.CodeNonValide)
    assert verdict.raison == 'operation'
    assert nom in str(verdict)

def test_operation_git_temoins_sans_effet(tmp_path):
    racine = _principal(tmp_path)

    for nom in ('ORIG_HEAD', 'FETCH_HEAD', 'MERGE_MSG', 'SQUASH_MSG', 'index.lock'):
        open(os.path.join(racine, '.git', nom), 'wb').close()
    assert _juger(tmp_path, racine) is None

def test_base_du_principal_ouverte_depuis_un_autre_dossier(tmp_path):
    p = _principal(tmp_path)
    chemin = os.path.join(p, 'Application_Gestion_Locative', 'données', 'gestion.db')
    for racine_code in (_worktree(tmp_path), str(tmp_path / 'sans_git')):
        os.makedirs(racine_code, exist_ok=True)
        verdict = _juger(tmp_path, racine_code, racine_base=p, base_reelle=False, chemin_base=chemin)
        assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'autre_dossier'
    ecrit_autrement = p.upper().replace('\\', '/')
    assert _juger(tmp_path, ecrit_autrement, racine_base=p, base_reelle=False, chemin_base=chemin) is None
    _ecrire_head(p, b'ref: refs/heads/lot/x\n')
    verdict = _juger(tmp_path, p, racine_base=p, base_reelle=False, chemin_base=chemin)
    assert verdict.raison == 'branche'
    _ecrire_head(p, HEAD_MASTER)
    open(os.path.join(p, '.git', 'MERGE_HEAD'), 'wb').close()
    verdict = _juger(tmp_path, p, racine_base=p, base_reelle=False, chemin_base=chemin)
    assert verdict.raison == 'operation'

    os.remove(os.path.join(p, '.git', 'MERGE_HEAD'))
    os.remove(os.path.join(p, '.git', 'HEAD'))
    os.makedirs(os.path.join(p, '.git', 'HEAD'))
    verdict = _juger(tmp_path, p, racine_base=p, base_reelle=False, chemin_base=chemin)
    assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'illisible'
    verdict = _juger(tmp_path, _worktree(tmp_path), racine_base=p, base_reelle=False, chemin_base=chemin)
    assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'autre_dossier'

def test_pointeur_de_worktree_relatif_joint_a_la_racine_du_code(tmp_path):
    """Documentation retirée de la version publique."""
    p = _principal(tmp_path)
    chemin = os.path.join(p, 'Application_Gestion_Locative', 'données', 'gestion.db')
    w = _worktree(tmp_path, 'W_relatif', pointeur='gitdir: ../P/.git/worktrees/w1')
    assert gv._racine_du_principal_depuis_pointeur(w) is not None
    assert gv._meme_fichier(gv._racine_du_principal_depuis_pointeur(w), p)
    verdict = _juger(tmp_path, w, chemin_base=chemin, base_reelle=False)
    assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'autre_dossier'

def test_racine_de_la_base(tmp_path):
    x = str(tmp_path / 'X')
    assert gv._racine_de_la_base(os.path.join(x, 'Application_Gestion_Locative', 'données', 'gestion.db')) == x
    assert gv._racine_de_la_base(os.path.join(x, 'Application_Gestion_Locative', 'donnees', 'gestion.db')) == x
    assert gv._racine_de_la_base(os.path.join(x, 'donnees_preuve', 'gestion.db')) is None

    assert gv._racine_de_la_base(os.path.join(x, 'Application_Gestion_Locative', 'données', 'autre.db')) is None
    assert gv._racine_de_la_base(os.path.join(str(tmp_path), 'test0', 'données', 'gestion.db')) is None
    for pas_un_chemin in (None, ':memory:', 42):
        assert gv._racine_de_la_base(pas_un_chemin) is None

def test_jonction_vers_la_base_du_principal_refusee(tmp_path):
    p = _principal(tmp_path)
    donnees_p = os.path.join(p, 'Application_Gestion_Locative', 'données')
    os.makedirs(donnees_p)
    open(os.path.join(donnees_p, 'gestion.db'), 'wb').close()
    w = _worktree(tmp_path)
    os.makedirs(os.path.join(w, 'Application_Gestion_Locative'))
    lien = os.path.join(w, 'Application_Gestion_Locative', 'données')
    _jonction(lien, donnees_p)
    try:
        chemin_w = os.path.join(lien, 'gestion.db')
        racine_base = gv._racine_de_la_base(chemin_w)
        assert gv._meme_fichier(racine_base, p)
        verdict = _juger(tmp_path, w, racine_base=racine_base, base_reelle=True, chemin_base=chemin_w)
        assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'autre_dossier'
    finally:
        _retirer_jonction(lien)

def test_donnees_du_principal_en_jonction_code_de_worktree_refuse(tmp_path, db_test, monkeypatch, espions):
    import database
    from db import schema
    p = _principal(tmp_path)
    os.makedirs(os.path.join(p, '.git', 'worktrees', 'w1'))
    os.makedirs(os.path.join(p, 'Application_Gestion_Locative'))
    cible = tmp_path / 'cible_hors_gabarit'
    cible.mkdir()
    _rendre_en_attente(db_test)
    shutil.copyfile(db_test, str(cible / 'gestion.db'))
    gestion_c = str(cible / 'gestion.db')
    lien_p = os.path.join(p, 'Application_Gestion_Locative', 'données')
    w = _worktree(tmp_path, pointeur=f'gitdir: {p}/.git/worktrees/w1')
    os.makedirs(os.path.join(w, 'Application_Gestion_Locative'))
    lien_w = os.path.join(w, 'Application_Gestion_Locative', 'données')
    try:
        _jonction(lien_p, cible)
        _jonction(lien_w, cible)
        assert gv._racine_de_la_base(gestion_c) is None
        verdict = _juger(tmp_path, w, chemin_base=gestion_c, base_reelle=False)
        assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'autre_dossier'
        verdict = _juger(tmp_path, w, chemin_base=os.path.join(lien_w, 'gestion.db'), base_reelle=True)
        assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'autre_dossier'

        illisible = tmp_path / 'W_illisible'
        illisible.mkdir()
        (illisible / '.git').write_bytes(b'\xff\xfe\x00')
        assert _juger(tmp_path, str(illisible), chemin_base=gestion_c, base_reelle=False) is None
        sans_worktrees = _worktree(tmp_path, 'W_autre', pointeur=f'gitdir: {p}/.git')
        assert _juger(tmp_path, sans_worktrees, chemin_base=gestion_c, base_reelle=False) is None

        for nom, pointeur in (
                ('W_t188', f'gitdirx {p}/.git/worktrees/w1'),
                ('W_t194', f'gitdir: {p}/.git/autre/w1'),
                ('W_t196', f'gitdir: {p}/pas_git/worktrees/w1')):
            temoin = _worktree(tmp_path, nom, pointeur=pointeur)
            assert _juger(tmp_path, temoin, chemin_base=gestion_c, base_reelle=False) is None, nom
        propre = _worktree(tmp_path, 'W_propre', pointeur=f'gitdir: {p}/.git/worktrees/w1')
        assert _juger(tmp_path, propre, chemin_base=str(tmp_path / 'propre' / 'gestion.db'),
                      base_reelle=False) is None
        assert _juger(tmp_path, p, chemin_base=gestion_c, base_reelle=True) is None
        _ecrire_head(p, b'ref: refs/heads/lot/x\n')
        assert _juger(tmp_path, p, chemin_base=gestion_c, base_reelle=True).raison == 'branche'
        _ecrire_head(p, HEAD_MASTER)

        monkeypatch.setattr(gv, '_racine_du_code', lambda: w)
        monkeypatch.setattr(core, 'DB_PATH', gestion_c)
        monkeypatch.setattr(database, 'DB_PATH', gestion_c)
        avant = _empreinte(gestion_c)
        with pytest.raises(gv.CodeNonValide) as info:
            schema.init_db()
        assert info.value.raison == 'autre_dossier'
        assert _empreinte(gestion_c) == avant
        assert espions == {'migrate': 0, 'versionnees': 0}
    finally:
        _retirer_jonction(lien_p)
        _retirer_jonction(lien_w)

@pytest.fixture
def dest(tmp_path):
    return str(tmp_path / 'sauvegardes')

@pytest.fixture
def base(db_test, dest):
    """Documentation retirée de la version publique."""
    from db.operations import set_parametre
    os.makedirs(dest)
    set_parametre('backup_destination', dest)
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
    backup.reset_backup_auto_garde_fou_pour_tests()
    monkeypatch.setitem(app_module.app.config, 'TESTING', False)
    monkeypatch.delitem(app_module.app.config, 'DISABLE_AUTO_BACKUP', raising=False)
    monkeypatch.setitem(app_module.app.config, 'WTF_CSRF_ENABLED', False)
    monkeypatch.setattr(app_module, '_db_initialized', False)
    monkeypatch.setattr(app_module, '_cache_ia_purge_fait', True)
    yield app_module
    backup.reset_backup_auto_garde_fou_pour_tests()

@pytest.fixture
def montage(base, dest, tmp_path, monkeypatch, espions):
    """Documentation retirée de la version publique."""
    monkeypatch.delenv('GESTION_LOCATIVE_PREUVE', raising=False)
    racine = _principal(tmp_path, nom='depot')
    monkeypatch.setattr(gv, '_chemin_est_vraie_base', lambda chemin: True)
    monkeypatch.setattr(gv, '_racine_du_code', lambda: racine)
    _rendre_en_attente(base)
    return SimpleNamespace(base=base, dest=dest, racine=racine, espions=espions)

def _inserer_futur(base):
    _sql(base, "INSERT INTO schema_migrations (id) VALUES (?)", (FUTUR,))

def test_init_db_refuse_un_code_non_valide_sans_rien_ecrire(montage):
    from db import schema
    _ecrire_head(montage.racine, b'ref: refs/heads/lot/ir-4b-rb\n')
    avant = _empreinte(montage.base)
    with pytest.raises(gv.CodeNonValide) as info:
        schema.init_db()
    assert info.value.raison == 'branche'
    assert _empreinte(montage.base) == avant
    assert montage.espions == {'migrate': 0, 'versionnees': 0}
    assert _tous_fichiers(montage.dest) == []

def test_base_plus_recente_refusee_sans_rien_ecrire(montage, app_hors_testing, capsys):
    from db import schema
    _inserer_futur(montage.base)
    avant = _empreinte(montage.base)
    with pytest.raises(gv.BasePlusRecenteQueLeCode) as info:
        schema.init_db()
    assert FUTUR in str(info.value)
    capsys.readouterr()
    with pytest.raises(SystemExit) as sortie:
        app_hors_testing._initialiser_base_au_demarrage()
    assert sortie.value.code == 1
    assert 'DEMARRAGE REFUSE - ' in capsys.readouterr().err
    assert _quotidiennes(montage.dest) == []
    assert _tous_fichiers(montage.dest) == []
    assert _empreinte(montage.base) == avant
    assert montage.espions == {'migrate': 0, 'versionnees': 0}

def test_temoin_code_valide_demarre_et_migre(montage):
    from db import schema
    schema.init_db()
    assert len(_avant_migration(montage.dest)) == 1
    assert MIG_ID in _ids_traces(montage.base)
    assert montage.espions == {'migrate': 1, 'versionnees': 1}

def test_db_path_reaffecte_vers_la_base_du_principal_refuse_dans_init_db(
        tmp_path, db_test, dest, monkeypatch, espions):
    import database
    from db import schema
    from db.operations import set_parametre
    os.makedirs(dest)
    set_parametre('backup_destination', dest)
    monkeypatch.delenv('GESTION_LOCATIVE_PREUVE', raising=False)
    _rendre_en_attente(db_test)
    p = _principal(tmp_path)
    donnees = os.path.join(p, 'Application_Gestion_Locative', 'données')
    os.makedirs(donnees)
    chemin = os.path.join(donnees, 'gestion.db')
    shutil.copyfile(db_test, chemin)
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    w = _worktree(tmp_path)
    monkeypatch.setattr(gv, '_racine_du_code', lambda: w)
    avant = _empreinte(chemin)
    with pytest.raises(gv.CodeNonValide) as info:
        schema.init_db()
    assert info.value.raison == 'autre_dossier'
    assert _empreinte(chemin) == avant
    assert espions == {'migrate': 0, 'versionnees': 0}
    assert _avant_migration(dest) == []

    monkeypatch.setattr(gv, '_racine_du_code', lambda: p)
    schema.init_db()
    assert len(_avant_migration(dest)) == 1
    assert MIG_ID in _ids_traces(chemin)

def test_avec_base_faux_ne_lit_pas_la_base(montage, monkeypatch):
    lectures = []
    vrai = gv.lire_ids_d_une_base

    def espion(chemin, ids_registre=None):
        lectures.append(chemin)
        return vrai(chemin, ids_registre)

    monkeypatch.setattr(gv, 'lire_ids_d_une_base', espion)
    _inserer_futur(montage.base)
    assert gv.refus_au_demarrage(avec_base=False) is None
    assert lectures == []
    assert isinstance(gv.refus_au_demarrage(avec_base=True), gv.BasePlusRecenteQueLeCode)
    assert len(lectures) == 1

@pytest.mark.parametrize('erreur', ['attempt to write a readonly database', 'database is locked'])
def test_lecture_seule_en_echec_base_a_jour_feu_vert(montage, app_hors_testing, monkeypatch, erreur):
    def lever(_chemin):
        raise sqlite3.OperationalError(erreur)

    monkeypatch.setattr(gv, '_ouvrir_en_lecture_seule', lever)
    verdict = gv.refus_au_demarrage()
    assert isinstance(verdict, gv.ControleALaForcee)
    assert not isinstance(verdict, gv.DemarrageRefuse)
    assert erreur in verdict.cause
    gv.exiger_demarrage_autorise()
    app_hors_testing._initialiser_base_au_demarrage()
    assert app_hors_testing._db_initialized is True
    assert _quotidiennes(montage.dest) == []
    assert len(_avant_migration(montage.dest)) == 1
    assert MIG_ID in _ids_traces(montage.base)
    assert montage.espions == {'migrate': 1, 'versionnees': 1}

def test_lecture_seule_en_echec_id_inconnu_refus_avant_la_forcee(montage, app_hors_testing, monkeypatch, capsys):
    from db import schema

    def lever(_chemin):
        raise sqlite3.OperationalError('attempt to write a readonly database')

    monkeypatch.setattr(gv, '_ouvrir_en_lecture_seule', lever)
    _inserer_futur(montage.base)
    avant = _empreinte(montage.base)
    assert isinstance(gv.refus_au_demarrage(), gv.ControleALaForcee)
    with pytest.raises(gv.BasePlusRecenteQueLeCode) as info:
        schema.init_db()
    assert 'Vos données ont été mises à jour par une version plus récente du logiciel.' in str(info.value)
    assert FUTUR in str(info.value)
    with pytest.raises(SystemExit) as sortie:
        app_hors_testing._initialiser_base_au_demarrage()
    assert sortie.value.code == 1
    assert 'DEMARRAGE REFUSE - ' + gv.TEXTE_BASE_PLUS_RECENTE.split('\n')[0] in capsys.readouterr().err
    assert _avant_migration(montage.dest) == []
    assert _quotidiennes(montage.dest) == []
    assert _tous_fichiers(montage.dest) == []
    assert _empreinte(montage.base) == avant
    assert montage.espions == {'migrate': 0, 'versionnees': 0}

def test_fichier_qui_n_est_pas_une_base_refus_rien_d_ecrit(
        tmp_path, monkeypatch, espions, app_hors_testing, capsys):
    import database
    monkeypatch.delenv('GESTION_LOCATIVE_PREUVE', raising=False)
    dossier = tmp_path / 'données'
    dossier.mkdir()
    chemin = str(dossier / 'gestion.db')
    with open(chemin, 'wb') as f:
        f.write(b'ceci n est pas une base SQLite' * 200)
    sauvegardes = tmp_path / 'legacy_backups'
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(sauvegardes))
    racine = _principal(tmp_path, nom='depot')
    monkeypatch.setattr(gv, '_chemin_est_vraie_base', lambda c: True)
    monkeypatch.setattr(gv, '_racine_du_code', lambda: racine)
    avant = _empreinte(chemin)
    forcees = []
    monkeypatch.setattr(backup, 'sauvegarder_avant_migration',
                        lambda *args, **kwargs: forcees.append((args, kwargs)))

    assert isinstance(gv.refus_au_demarrage(), gv.ControleALaForcee)
    with pytest.raises(backup.SauvegardeAvantMigrationImpossible) as info:
        database.init_db()
    assert 'état de la base illisible' in str(info.value)
    capsys.readouterr()
    with pytest.raises(SystemExit) as sortie:
        app_hors_testing._initialiser_base_au_demarrage()
    assert sortie.value.code == 1
    assert 'DEMARRAGE REFUSE - Sauvegarde impossible avant mise à jour de la base' in capsys.readouterr().err
    assert _empreinte(chemin) == avant
    assert forcees == []
    assert _tous_fichiers(str(sauvegardes)) == []
    assert espions == {'migrate': 0, 'versionnees': 0}

def test_erreur_imprevue_dans_refus_au_demarrage_donne_un_refus(montage, app_hors_testing, monkeypatch, capsys):
    from db import schema

    def lever():
        raise RuntimeError('erreur imprevue de test')

    monkeypatch.setattr(gv, '_racine_du_code', lever)
    verdict = gv.refus_au_demarrage()
    assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'illisible'
    avant = _empreinte(montage.base)
    with pytest.raises(gv.CodeNonValide) as info:
        schema.init_db()
    assert info.value.raison == 'illisible'
    with pytest.raises(SystemExit) as sortie:
        app_hors_testing._initialiser_base_au_demarrage()
    assert sortie.value.code == 1
    assert 'DEMARRAGE REFUSE - ' in capsys.readouterr().err
    assert _empreinte(montage.base) == avant
    assert montage.espions == {'migrate': 0, 'versionnees': 0}
    assert _tous_fichiers(montage.dest) == []

def test_erreur_imprevue_dans_exiger_base_connue_donne_un_refus(montage, app_hors_testing, monkeypatch, capsys):
    from db import schema
    armee = []
    vraie_etat = schema.etat_base_avant_init

    def etat(*args, **kwargs):
        resultat = vraie_etat(*args, **kwargs)
        armee.append(True)
        return resultat

    def racine():
        if armee:
            raise RuntimeError('erreur imprevue de test')
        return montage.racine

    monkeypatch.setattr(schema, 'etat_base_avant_init', etat)
    monkeypatch.setattr(gv, '_racine_du_code', racine)
    avant = _empreinte(montage.base)
    with pytest.raises(gv.CodeNonValide) as info:
        schema.init_db()
    assert info.value.raison == 'illisible'
    armee.clear()
    armee.append(True)
    with pytest.raises(gv.CodeNonValide):
        gv.exiger_base_connue()
    assert _empreinte(montage.base) == avant
    armee.clear()

    with pytest.raises(SystemExit) as sortie:
        app_hors_testing._initialiser_base_au_demarrage()
    assert sortie.value.code == 1
    assert 'DEMARRAGE REFUSE - ' in capsys.readouterr().err
    assert montage.espions == {'migrate': 0, 'versionnees': 0}
    assert _avant_migration(montage.dest) == []
    assert len(_quotidiennes(montage.dest)) == 1

def test_garde_inactive_le_controle_d_avant_la_forcee_ne_lit_rien(base, dest, monkeypatch):
    from db import schema
    monkeypatch.delenv('GESTION_LOCATIVE_PREUVE', raising=False)
    _rendre_en_attente(base)
    _inserer_futur(base)
    lectures = {'public': 0, 'forcee': 0}
    vrai_public, vraie_forcee = gv.lire_ids_d_une_base, gv._lire_ids_comme_la_forcee

    def public(*args, **kwargs):
        lectures['public'] += 1
        return vrai_public(*args, **kwargs)

    def forcee(*args, **kwargs):
        lectures['forcee'] += 1
        return vraie_forcee(*args, **kwargs)

    monkeypatch.setattr(gv, 'lire_ids_d_une_base', public)
    monkeypatch.setattr(gv, '_lire_ids_comme_la_forcee', forcee)
    schema.init_db()
    assert len(_avant_migration(dest)) == 1
    assert MIG_ID in _ids_traces(base)
    assert lectures == {'public': 0, 'forcee': 0}
    schema._sauvegarde_forcee_si_necessaire()
    assert lectures == {'public': 0, 'forcee': 0}

def test_lecture_d_avant_la_forcee_en_echec_refus_b6(montage, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import schema

    def lever(_chemin):
        raise sqlite3.OperationalError('database is locked')

    monkeypatch.setattr(gv, '_ouvrir_comme_la_forcee', lever)
    avant = _empreinte(montage.base)
    with pytest.raises(backup.SauvegardeAvantMigrationImpossible) as info:
        gv.exiger_base_connue()
    assert 'état de la base illisible' in str(info.value)

    assert 'database is locked' not in str(info.value)
    assert 'la base est ouverte par un autre programme' in str(info.value)
    assert info.value.verrou is True
    with pytest.raises(backup.SauvegardeAvantMigrationImpossible) as info:
        schema.init_db()
    assert 'état de la base illisible' in str(info.value)
    assert _empreinte(montage.base) == avant
    assert montage.espions == {'migrate': 0, 'versionnees': 0}
    assert _tous_fichiers(montage.dest) == []

def test_identifiants_null_et_blob_donnent_un_refus_illisible(montage, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import schema
    _sql(montage.base, "INSERT INTO schema_migrations (id) VALUES (NULL)")
    _sql(montage.base, "INSERT INTO schema_migrations (id) VALUES (?)", (b'\x00\x01',))
    avant = _empreinte(montage.base)

    verdict = gv.refus_au_demarrage()
    assert isinstance(verdict, gv.ControleALaForcee)
    with pytest.raises(gv.CodeNonValide) as info:
        schema.init_db()
    assert info.value.raison == 'illisible'
    with pytest.raises(gv.CodeNonValide) as info:
        gv.exiger_base_connue()
    assert info.value.raison == 'illisible'

    def lever(_chemin):
        raise sqlite3.OperationalError('database is locked')

    monkeypatch.setattr(gv, '_ouvrir_en_lecture_seule', lever)
    assert isinstance(gv.refus_au_demarrage(), gv.ControleALaForcee)
    with pytest.raises(gv.CodeNonValide) as info:
        gv.exiger_base_connue()
    assert info.value.raison == 'illisible'
    assert _empreinte(montage.base) == avant
    assert montage.espions == {'migrate': 0, 'versionnees': 0}
    assert _tous_fichiers(montage.dest) == []

def test_phrase_restauration_marqueur_present_mais_illisible(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(backup, 'marqueur_reprise_present', lambda: True)

    def lever():
        raise RecursionError('json trop imbriqué')

    monkeypatch.setattr(backup, 'lire_marqueur_reprise', lever)
    assert gv.phrase_restauration() == gv.PHRASE_APPLIQUEE_SANS_COPIE

    monkeypatch.setattr(backup, 'marqueur_reprise_present', lambda: False)
    monkeypatch.setattr(backup, '_chemin_marqueur_en_attente', lambda: str(tmp_path / 'aucun_marqueur'))
    assert gv.phrase_restauration() == gv.PHRASE_RIEN

def test_etat_de_lecture_non_prevu_rend_controle_a_la_forcee(montage, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(gv, 'lire_ids_d_une_base', lambda chemin, ids_registre=None: gv.LectureIds('etat_inconnu'))
    verdict = gv.refus_au_demarrage()
    assert isinstance(verdict, gv.ControleALaForcee)
    assert 'etat_inconnu' in verdict.cause
    for etat in (gv.ETAT_ABSENTE, gv.ETAT_VIDE):
        monkeypatch.setattr(gv, 'lire_ids_d_une_base',
                            lambda chemin, ids_registre=None, _e=etat: gv.LectureIds(_e))
        assert gv.refus_au_demarrage() is None

def test_construction_du_refus_b6_qui_leve_donne_un_refus_illisible(montage, monkeypatch):
    """Documentation retirée de la version publique."""
    def verrou(_chemin):
        raise sqlite3.OperationalError('database is locked')

    def lever(_exc):
        raise RuntimeError('verrou indéterminable')

    monkeypatch.setattr(gv, '_ouvrir_comme_la_forcee', verrou)
    monkeypatch.setattr(backup, 'est_erreur_de_verrou', lever)
    avant = _empreinte(montage.base)
    with pytest.raises(gv.CodeNonValide) as info:
        gv.exiger_base_connue()
    assert info.value.raison == 'illisible'
    assert 'erreur imprévue de la garde' in info.value.repere

    assert 'verrou indéterminable' not in info.value.repere
    assert _empreinte(montage.base) == avant
    assert _tous_fichiers(montage.dest) == []

def test_exception_dont_le_texte_leve_donne_quand_meme_un_refus(montage, monkeypatch):
    """Documentation retirée de la version publique."""
    class Fragile(Exception):
        def __str__(self):
            raise ValueError('texte impossible')

    def lever():
        raise Fragile()

    monkeypatch.setattr(gv, '_racine_du_code', lever)
    verdict = gv.refus_au_demarrage()
    assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'illisible'
    assert 'Fragile' in verdict.repere
    with pytest.raises(gv.CodeNonValide):
        gv.exiger_demarrage_autorise()

@pytest.mark.parametrize('forme', ['absente', 'vide'])
def test_base_neuve_garde_active_feu_vert_et_rien_cree_par_la_garde(tmp_path, db_test, monkeypatch, forme):
    """Documentation retirée de la version publique."""
    import database
    from db import schema
    monkeypatch.delenv('GESTION_LOCATIVE_PREUVE', raising=False)
    dossier = tmp_path / 'neuve'
    dossier.mkdir()
    chemin = str(dossier / 'gestion.db')
    if forme == 'vide':
        open(chemin, 'wb').close()
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    racine = _principal(tmp_path, nom='depot')
    monkeypatch.setattr(gv, '_chemin_est_vraie_base', lambda c: True)
    monkeypatch.setattr(gv, '_racine_du_code', lambda: racine)
    assert gv.refus_au_demarrage() is None
    gv.exiger_demarrage_autorise()
    gv.exiger_base_connue()
    if forme == 'absente':
        assert not os.path.exists(chemin)
    else:
        assert os.path.getsize(chemin) == 0
    schema.init_db()
    assert _ids_traces(chemin)

_APP_PY = os.path.join(_RACINE, 'app.py')
_SCHEMA_PY = os.path.join(_RACINE, 'db', 'schema.py')
HEAD_BRANCHE = b'ref: refs/heads/lot/ir-4b-rb\n'

def _texte(chemin):
    with open(chemin, encoding='utf-8') as f:
        return f.read()

def _lancer_main(monkeypatch, base):
    """Documentation retirée de la version publique."""
    import runpy

    import database
    import flask
    monkeypatch.setenv('GESTION_LOCATIVE_HORS_IA', '1')
    monkeypatch.delenv('GESTION_LOCATIVE_PREUVE', raising=False)
    monkeypatch.setattr(core, 'DB_PATH', str(base))
    monkeypatch.setattr(database, 'DB_PATH', str(base))
    serveur = []
    monkeypatch.setattr(flask.Flask, 'run', lambda self, *a, **k: serveur.append(k))
    backup.reset_backup_auto_garde_fou_pour_tests()
    from services import journal_logiciel
    try:
        with journal_logiciel.racine_preservee():
            runpy.run_path(_APP_PY, run_name='__main__')
    except SystemExit as exc:
        return serveur, exc.code
    finally:
        backup.reset_backup_auto_garde_fou_pour_tests()
    return serveur, None

def _espionner_bascule(monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    appels = []
    vraie = database.executer_bascule_restauration_si_necessaire

    def espion(*args, **kwargs):
        appels.append(1)
        return vraie(*args, **kwargs)

    monkeypatch.setattr(database, 'executer_bascule_restauration_si_necessaire', espion)
    return appels

def _preparer_restauration(tmp_path, base, futur=False):
    candidat = str(tmp_path / 'candidat_restauration.db')
    shutil.copyfile(base, candidat)
    if futur:
        _inserer_futur(candidat)
    assert backup.preparer_restauration(candidat)['ok'] is True
    return candidat

def test_temoin_quotidienne_prise_quand_la_garde_est_neutre(montage, app_hors_testing):
    """Documentation retirée de la version publique."""
    app_hors_testing._initialiser_base_au_demarrage()
    assert len(_quotidiennes(montage.dest)) == 1
    assert len(_avant_migration(montage.dest)) == 1

def test_python_app_initialisation_refusee_sans_quotidienne(montage, app_hors_testing, capsys):
    """Documentation retirée de la version publique."""
    _ecrire_head(montage.racine, HEAD_BRANCHE)
    avant = _empreinte(montage.base)
    with pytest.raises(SystemExit) as sortie:
        app_hors_testing._initialiser_base_au_demarrage()
    assert sortie.value.code == 1
    err = capsys.readouterr().err
    assert 'DEMARRAGE REFUSE - ' + gv.TEXTE_CODE_NON_VALIDE.split('\n')[0] in err
    assert gv.RAISONS_CODE['branche'] in err
    assert app_hors_testing._db_initialized is False
    assert _quotidiennes(montage.dest) == []
    assert _tous_fichiers(montage.dest) == []
    assert _empreinte(montage.base) == avant
    assert montage.espions == {'migrate': 0, 'versionnees': 0}

def test_premier_hit_refuse_en_503_sans_quotidienne(montage, app_hors_testing):
    """Documentation retirée de la version publique."""
    _ecrire_head(montage.racine, HEAD_BRANCHE)
    avant = _empreinte(montage.base)
    with app_hors_testing.app.test_client() as client:
        reponse = client.get('/verifier/token-inexistant-dem1')
        assert reponse.status_code == 503
        texte = reponse.get_data(as_text=True)
        assert 'Demarrage refuse - ' + gv.TEXTE_CODE_NON_VALIDE.split('\n')[0] in texte
        assert gv.RAISONS_CODE['branche'] in texte
        assert _quotidiennes(montage.dest) == []
        assert _tous_fichiers(montage.dest) == []
        assert _empreinte(montage.base) == avant
        assert app_hors_testing._db_initialized is False
        _ecrire_head(montage.racine, HEAD_MASTER)
        reponse = client.get('/verifier/token-inexistant-dem1')
    assert reponse.status_code != 503
    assert app_hors_testing._db_initialized is True
    assert MIG_ID in _ids_traces(montage.base)

def test_quotidienne_rattrapee_au_premier_affichage_apres_un_controle_a_la_forcee(montage, app_hors_testing,
                                                                                    monkeypatch):
    """Documentation retirée de la version publique."""
    def lever(_chemin):
        raise sqlite3.OperationalError('attempt to write a readonly database')

    monkeypatch.setattr(gv, '_ouvrir_en_lecture_seule', lever)
    assert isinstance(gv.refus_au_demarrage(), gv.ControleALaForcee)
    app_hors_testing._initialiser_base_au_demarrage()
    assert app_hors_testing._db_initialized is True
    assert _quotidiennes(montage.dest) == []
    assert len(_avant_migration(montage.dest)) == 1
    with app_hors_testing.app.test_client() as client:
        client.get('/verifier/token-inexistant-dem1')
        assert len(_quotidiennes(montage.dest)) == 1
        client.get('/verifier/token-inexistant-dem1')
    assert len(_quotidiennes(montage.dest)) == 1

def test_main_refuse_avant_la_bascule_et_laisse_les_marqueurs_intacts(montage, tmp_path, monkeypatch, capsys):
    """Documentation retirée de la version publique."""
    _ecrire_head(montage.racine, HEAD_BRANCHE)
    _preparer_restauration(tmp_path, montage.base)
    marqueur = backup._chemin_marqueur_en_attente()
    with open(marqueur, 'rb') as f:
        octets = f.read()
    avant = _empreinte(montage.base)
    bascules = _espionner_bascule(monkeypatch)
    capsys.readouterr()
    serveur, code = _lancer_main(monkeypatch, montage.base)
    err = capsys.readouterr().err
    assert code == 1
    assert 'DEMARRAGE REFUSE - ' + gv.TEXTE_CODE_NON_VALIDE.split('\n')[0] in err
    assert gv.RAISONS_CODE['branche'] in err
    assert gv.PHRASE_EN_ATTENTE in err
    assert serveur == []
    assert bascules == []
    with open(marqueur, 'rb') as f:
        assert f.read() == octets
    assert not os.path.exists(backup._chemin_marqueur_echec())
    assert not backup.marqueur_reprise_present()
    assert _empreinte(montage.base) == avant
    assert _tous_fichiers(montage.dest) == []
    assert montage.espions == {'migrate': 0, 'versionnees': 0}

def test_main_base_plus_recente_bascule_puis_refus(montage, tmp_path, monkeypatch, capsys):
    """Documentation retirée de la version publique."""

    with monkeypatch.context() as m:
        m.setattr(backup, 'refus_version_du_candidat', lambda chemin: None)
        _preparer_restauration(tmp_path, montage.base, futur=True)
    bascules = _espionner_bascule(monkeypatch)
    capsys.readouterr()
    serveur, code = _lancer_main(monkeypatch, montage.base)
    err = capsys.readouterr().err
    assert code == 1
    assert serveur == []
    assert bascules == [1]
    assert 'DEMARRAGE REFUSE - ' + gv.TEXTE_BASE_PLUS_RECENTE.split('\n')[0] in err
    assert FUTUR in err
    copies = [f for f in _tous_fichiers(montage.dest) if f.startswith('gestion_pre_restauration_')]
    assert len(copies) == 1
    assert gv.PHRASE_APPLIQUEE.split('{copie}')[0] in err
    assert copies[0] in err
    assert FUTUR in _ids_traces(montage.base)
    assert _quotidiennes(montage.dest) == []
    assert _avant_migration(montage.dest) == []
    assert montage.espions == {'migrate': 0, 'versionnees': 0}

def test_main_le_remede_une_restauration_saine_remplace_une_base_plus_recente(montage, tmp_path, monkeypatch, capsys):
    """Documentation retirée de la version publique."""
    _preparer_restauration(tmp_path, montage.base)
    _inserer_futur(montage.base)
    assert FUTUR in _ids_traces(montage.base)
    bascules = _espionner_bascule(monkeypatch)
    capsys.readouterr()
    serveur, code = _lancer_main(monkeypatch, montage.base)
    err = capsys.readouterr().err
    assert 'DEMARRAGE REFUSE' not in err
    assert code is None
    assert bascules == [1]
    assert len(serveur) == 1
    assert FUTUR not in _ids_traces(montage.base)
    assert MIG_ID in _ids_traces(montage.base)
    copies = [f for f in _tous_fichiers(montage.dest) if f.startswith('gestion_pre_restauration_')]
    assert len(copies) == 1

def _appel_de_refus_au_demarrage(chemin_app_py, nom_fonction):
    """Documentation retirée de la version publique."""
    import ast
    arbre = ast.parse(_texte(chemin_app_py))
    fonction = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == nom_fonction)
    appels = []
    for noeud in ast.walk(fonction):
        if isinstance(noeud, ast.Call) and getattr(noeud.func, 'attr', None) == 'refus_au_demarrage':
            appels.append({(m.arg, getattr(m.value, 'value', '?')) for m in noeud.keywords} | {('args', len(noeud.args))})
    return appels

def test_ordre_textuel_des_trois_appels():
    """Documentation retirée de la version publique."""
    app = _texte(_APP_PY)
    bloc = app[app.index("if __name__ == '__main__':"):]
    assert bloc.count('_garde_version_au_demarrage()') == 1
    assert (bloc.index('_garde_mode_preuve_au_demarrage(') < bloc.index('_garde_version_au_demarrage()')
            < bloc.index('executer_bascule_restauration_si_necessaire()'))
    debut = app.index('def _garde_version_au_demarrage')

    assert _appel_de_refus_au_demarrage(_APP_PY, '_garde_version_au_demarrage') == [
        {('avec_base', False), ('args', 0)}]
    quotidienne = app[app.index('def _sauvegarde_quotidienne_avant_init'):debut]
    assert quotidienne.index('refus_au_demarrage(') < quotidienne.index('backup_db_auto(')
    schema = _texte(_SCHEMA_PY)
    corps = schema[schema.index('def init_db'):schema.index('def _initialiser_la_base')]
    assert (corps.index('_assert_db_path_non_prod_pendant_pytest') < corps.index('exiger_demarrage_autorise(')
            < corps.index('_sauvegarde_forcee_si_necessaire()'))

def test_textes_mot_pour_mot():
    """Documentation retirée de la version publique."""
    assert gv.TEXTE_CODE_NON_VALIDE == (
        "Le logiciel ne démarre pas, pour protéger vos données.\n"
        "{raison}\n"
        "{restauration}\n"
        "Ce qu'il faut faire : ne relancez pas le logiciel. Prévenez la personne qui a installé le logiciel, "
        "en lui montrant ce message.\n"
        "Repère : {repere}")
    assert gv.TEXTE_BASE_PLUS_RECENTE == (
        "Le logiciel ne démarre pas, pour protéger vos données.\n"
        "Vos données ont été mises à jour par une version plus récente du logiciel. "
        "Cette version-ci ne sait pas les utiliser sans risque.\n"
        "{restauration}\n"
        "Ce qu'il faut faire : ne relancez pas le logiciel et ne restaurez aucune sauvegarde vous-même. "
        "Prévenez la personne qui a installé le logiciel, en lui montrant ce message : elle remettra la bonne "
        "version du logiciel ou la bonne sauvegarde.\n"
        "Repère : mises à jour de structure inconnues de ce code : {ids} (base : {chemin}).")
    assert gv.RAISONS_CODE == {
        'branche': "Le dossier du logiciel contient une version en cours de travail, pas la version validée.",
        'operation': "Une mise à jour du logiciel est en cours dans son dossier et n'est pas terminée.",
        'autre_dossier': "Un logiciel lancé depuis un autre dossier a voulu ouvrir vos données.",
        'illisible': "Le logiciel n'a pas pu vérifier quelle version se trouve dans son dossier.",
    }
    assert gv.PHRASE_APPLIQUEE == ("Une restauration que vous aviez demandée a déjà remplacé vos données ; "
                                   "vos données d'avant sont gardées dans « {copie} ». Rien d'autre n'a été modifié.")
    assert gv.PHRASE_APPLIQUEE_SANS_COPIE == ("Une restauration que vous aviez demandée a déjà remplacé vos données. "
                                              "Rien d'autre n'a été modifié.")
    assert gv.PHRASE_EN_ATTENTE == ("Rien n'a été modifié : ni vos données, ni vos sauvegardes. "
                                    "La restauration que vous aviez demandée n'a pas été faite : elle attend toujours.")
    assert gv.PHRASE_RIEN == "Rien n'a été modifié : ni vos données, ni vos sauvegardes."

def test_mode_preuve_cable_dans_refus_au_demarrage(montage, tmp_path, monkeypatch, db_test):
    """Documentation retirée de la version publique."""
    import database
    _ecrire_head(montage.racine, HEAD_BRANCHE)
    _inserer_futur(montage.base)
    monkeypatch.setenv('GESTION_LOCATIVE_PREUVE', '1')
    assert gv.refus_au_demarrage() is None
    monkeypatch.delenv('GESTION_LOCATIVE_PREUVE')
    assert isinstance(gv.refus_au_demarrage(), gv.CodeNonValide)

    p = _principal(tmp_path)
    donnees = os.path.join(p, 'Application_Gestion_Locative', 'données')
    os.makedirs(donnees)
    chemin = os.path.join(donnees, 'gestion.db')
    shutil.copyfile(db_test, chemin)
    monkeypatch.setattr(core, 'DB_PATH', chemin)
    monkeypatch.setattr(database, 'DB_PATH', chemin)
    monkeypatch.setattr(gv, '_racine_du_code', lambda: _worktree(tmp_path))
    monkeypatch.setenv('GESTION_LOCATIVE_PREUVE', '1')
    verdict = gv.refus_au_demarrage()
    assert isinstance(verdict, gv.CodeNonValide) and verdict.raison == 'autre_dossier'

def test_phrase_restauration(db_test):
    """Documentation retirée de la version publique."""
    dossier = os.path.dirname(core.DB_PATH)
    en_attente = os.path.join(dossier, 'restauration_en_attente.json')
    a_finaliser = os.path.join(dossier, 'restauration_a_finaliser.json')
    assert gv.phrase_restauration() == gv.PHRASE_RIEN
    with open(en_attente, 'w', encoding='utf-8') as f:
        f.write('{}')
    assert gv.phrase_restauration() == gv.PHRASE_EN_ATTENTE
    with open(a_finaliser, 'w', encoding='utf-8') as f:
        f.write('{"copie_securite_chemin": "Z:/copies/gestion_pre_restauration_x.db"}')
    phrase = gv.phrase_restauration()
    assert phrase == gv.PHRASE_APPLIQUEE.format(copie='Z:/copies/gestion_pre_restauration_x.db')
    os.remove(en_attente)
    assert gv.phrase_restauration() == phrase
    for contenu in ('{"copie_securite_chemin": ""}', '{pas du json'):
        with open(a_finaliser, 'w', encoding='utf-8') as f:
            f.write(contenu)
        assert gv.phrase_restauration() == gv.PHRASE_APPLIQUEE_SANS_COPIE
    os.remove(a_finaliser)
    assert gv.phrase_restauration() == gv.PHRASE_RIEN

