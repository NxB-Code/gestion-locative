"""Documentation retirée de la version publique."""
import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import zipfile
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path, PurePosixPath
from uuid import uuid4

from db import core
from services.refus_metier import RefusMetier

REQUEST_LOCK = threading.RLock()
PATH_COLUMNS = {'chemin_fichier', 'chemin_fichier_absolu', 'fichier_pdf_chemin',
                'document_joint', 'chemin_photo', 'chemin_pdf', 'chemin_docx',
                'document_chemin', 'chemin_decompte_syndic', 'photo_chemin', 'pdf_cr_chemin'}
CODE_DIRS = {'db', 'routes', 'services', 'templates', 'static', 'migrations'}
CODE_EXTENSIONS = {'.py', '.html', '.css', '.js', '.json', '.svg', '.png', '.jpg',
                   '.woff', '.woff2', '.sql', '.txt', '.map', '.csv'}

_HORS_CODE = {'données', 'donnees', 'uploads', '.env', '.secret_key', '__pycache__'}
DOSSIER_COPIES = '.miniatures'
_DOSSIER_LIVRE = 'Application_Gestion_Locative/'

@contextmanager
def espace_temporaire(parent, prefix):
    """Documentation retirée de la version publique."""
    parent = Path(parent).resolve()
    path = parent / (prefix + uuid4().hex)
    path.mkdir()
    try:
        yield path
    finally:
        if path.resolve().parent != parent:
            raise RefusMetier('Dossier temporaire deplace : nettoyage automatique refuse.')
        shutil.rmtree(path)

def _hash(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()

def _code_files(root):
    paths = []
    for path in root.rglob('*'):
        rel = path.relative_to(root)
        if '__pycache__' in rel.parts or path.name == 'REPRENDRE.txt' or path.is_symlink() or not path.is_file():
            continue

        if rel.as_posix() == 'MANIFESTE.txt':
            continue
        if (len(rel.parts) == 1 and (path.suffix in {'.py', '.md', '.txt', '.toml', '.lock', '.bat', '.csv'} or path.name == '.python-version')) or (rel.parts[0] in CODE_DIRS and path.suffix.lower() in CODE_EXTENSIONS) or rel.as_posix() == 'data/zones_tendues.json':
            paths.append(path)
    return sorted(set(paths) | _cites_par_le_manifeste(root))

def _cites_par_le_manifeste(root):
    """Documentation retirée de la version publique."""
    try:
        lignes = (root / 'MANIFESTE.txt').read_text(encoding='utf-8').splitlines()
        cites = [ligne.split('  ', 1)[1] for ligne in lignes[lignes.index('---') + 1:] if ligne.strip()]
    except (OSError, ValueError, IndexError):
        return set()
    retenus = set()
    for cite in cites:
        nom = cite[len(_DOSSIER_LIVRE):] if cite.startswith(_DOSSIER_LIVRE) else cite
        rel = PurePosixPath(nom)
        if (rel.is_absolute() or '..' in rel.parts or '\\' in nom or ':' in nom
                or {partie.casefold() for partie in rel.parts} & _HORS_CODE
                or rel.name in ('MANIFESTE.txt', 'REPRENDRE.txt')):
            continue
        chemin = root / nom
        if chemin.is_file() and not chemin.is_symlink() and chemin.resolve().is_relative_to(root.resolve()):
            retenus.add(chemin)
    return retenus

def _version_courte(texte):
    """Documentation retirée de la version publique."""
    court = str(texte or '').strip()[:8]
    return court if re.fullmatch('[0-9a-f]{8}', court) else ''

def _version_livree(root):
    try:
        return _version_courte((root / 'VERSION_LIVREE.txt').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ''

def _refus_autre_version(voulue, installee):
    """Documentation retirée de la version publique."""
    if voulue and voulue == installee:
        return RefusMetier(f"Cette sauvegarde vient de la même version ({voulue}), mais un fichier du logiciel n'est plus le même sur "
                           "cet ordinateur. Appelez la personne qui a installé le logiciel.")
    if voulue:
        return RefusMetier(f"Cette sauvegarde a été faite avec la version {voulue} du logiciel ; cet ordinateur a "
                           f"{f'la version {installee}' if installee else 'une autre version'}. Réinstallez d'abord la version {voulue} : c'est le "
                           f"fichier « MiseAJour_{voulue}.zip », ou le dossier de la clé USB si le logiciel n'avait jamais été mis à "
                           "jour. En cas de doute, appelez la personne qui a installé le logiciel.")
    return RefusMetier("Cette sauvegarde a été faite avec une autre version du logiciel. Réinstallez d'abord la version qui l'a faite. "
                       "En cas de doute, appelez la personne qui a installé le logiciel.")

def _code_manifest(root):
    return {p.relative_to(root).as_posix(): _hash(p) for p in _code_files(root)}

def _resources(root):
    files = {}
    upload = root / 'uploads'
    if upload.exists():
        for path in upload.rglob('*'):
            if DOSSIER_COPIES in path.relative_to(upload).parts:
                continue
            if path.is_symlink():
                raise RefusMetier('Un lien symbolique dans les pieces doit etre resolu avant sauvegarde.')
            if path.is_file():
                files[str(path.resolve())] = _hash(path)
    for name in ('.env', '.secret_key'):
        path = root / name
        if path.is_symlink():
            raise RefusMetier('Configuration liee hors du dossier : copie complete non garantie.')
        if path.is_file():
            files[str(path.resolve())] = _hash(path)
    return files

def _relative_root(root, table):

    return root / 'uploads' / 'flux' if table == 'documents_flux' else root / 'uploads'

def _document_references(conn, root, confined=False):
    """Documentation retirée de la version publique."""
    refs = []
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        quoted = '"' + table.replace('"', '""') + '"'
        columns = [r[1] for r in conn.execute('PRAGMA table_info(' + quoted + ')') if r[1] in PATH_COLUMNS]
        for column in columns:
            qcol = '"' + column.replace('"', '""') + '"'
            for rowid, raw in conn.execute('SELECT rowid,' + qcol + ' FROM ' + quoted + ' WHERE ' + qcol + " IS NOT NULL AND " + qcol + " != ''"):
                path = Path(str(raw))
                if not path.is_absolute():
                    candidates = [_relative_root(root, table) / path, root / path]
                    if confined:
                        candidates = [p for p in candidates if p.resolve().is_relative_to(root)]
                    existing = {p.resolve() for p in candidates if p.is_file()}
                    if len(existing) > 1:
                        raise RefusMetier(f'Chemin documentaire ambigu : {table}, ligne {rowid}.')
                    path = next(iter(existing), candidates[0] if candidates else root / '__absent__')
                if confined and not path.resolve().is_relative_to(root):
                    raise RefusMetier('La base reference une piece hors de l ensemble.')
                if path.is_symlink() or not path.is_file():
                    raise RefusMetier(f'Piece absente ou liee : {table}, ligne {rowid}. Ensemble refuse.')
                refs.append((table, column, rowid, path.resolve()))
    return refs

def creer_ensemble(destination, secret_key=None):
    """Documentation retirée de la version publique."""
    root = Path(core.BASE_DIR).resolve()
    if secret_key:

        fichier_cle = root / '.secret_key'
        texte_cle = None
        if fichier_cle.is_file() and not fichier_cle.is_symlink():
            try:
                texte_cle = fichier_cle.read_text(encoding='utf8').strip()
            except (OSError, UnicodeError):
                texte_cle = None
        if texte_cle is None or not hmac.compare_digest(texte_cle.encode('utf8'), str(secret_key).encode('utf8')):
            raise RefusMetier("La clé de signature des documents en service n'est pas celle enregistrée avec le logiciel : "
                             "l'ensemble est refusé, aucun fichier n'a été créé. Retirez la variable d'environnement "
                             "FLASK_SECRET_KEY, relancez le logiciel, puis recommencez la sauvegarde.")
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    archive = None
    with REQUEST_LOCK, espace_temporaire(destination, 'ensemble_') as temporary:
        stage = Path(temporary)
        payload = stage / 'payload'
        payload.mkdir()
        with closing(sqlite3.connect(core.DB_PATH, timeout=10)) as lock:
            lock.execute('BEGIN IMMEDIATE')
            try:
                code_before = _code_manifest(root)
                refs = _document_references(lock, root)
                before = _resources(root)
                for _, _, _, path in refs:
                    before[str(path)] = _hash(path)
                db_copy = payload / 'donnees' / 'gestion.db'
                db_copy.parent.mkdir()
                with closing(sqlite3.connect(core.DB_PATH)) as source, closing(sqlite3.connect(db_copy)) as target:
                    source.backup(target)
                mapping = {}
                for raw, expected in before.items():
                    source = Path(raw)
                    if source.is_relative_to(root) and (source.relative_to(root).parts[0] == 'uploads' or source.name in {'.env', '.secret_key'}):
                        rel = source.relative_to(root)
                    else:

                        rel = Path('uploads') / 'recuperation' / expected / source.name
                    target = payload / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
                    if _hash(target) != expected:
                        raise RefusMetier('Une piece a change pendant la copie ; recommencez apres sa fermeture.')
                    mapping[raw] = rel.as_posix()
                if not (payload / '.secret_key').exists():
                    raise RefusMetier('Cle de session necessaire absente : ensemble refuse.')
                with closing(sqlite3.connect(db_copy)) as target:
                    for table, column, rowid, path in refs:
                        quoted = '"' + table.replace('"', '""') + '"'
                        qcol = '"' + column.replace('"', '""') + '"'
                        stored = payload / mapping[str(path)]
                        relative_base = _relative_root(payload, table)
                        if not stored.is_relative_to(relative_base):

                            alias = relative_base / 'recuperation' / before[str(path)] / path.name
                            alias.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copyfile(stored, alias)
                            stored = alias
                        relative = stored.relative_to(relative_base).as_posix()
                        target.execute('UPDATE ' + quoted + ' SET ' + qcol + '=? WHERE rowid=?', (relative, rowid))
                    target.commit()
                after = _resources(root)
                for _, _, _, path in refs:
                    after[str(path)] = _hash(path)
                if before != after:
                    raise RefusMetier('Les pieces ou la configuration ont change ; ensemble refuse.')
                if code_before != _code_manifest(root):
                    raise RefusMetier('Le logiciel a change pendant la sauvegarde ; recommencez apres la mise a jour.')
                files = {p.relative_to(payload).as_posix(): {'sha256': _hash(p), 'bytes': p.stat().st_size} for p in payload.rglob('*') if p.is_file()}
                manifest = {'format': 1, 'created': datetime.now().isoformat(), 'files': files,
                            'code': code_before, 'version': _version_livree(root), 'references': len(refs),
                            'database': 'donnees/gestion.db'}
                fd, raw_archive = tempfile.mkstemp(prefix='ensemble_locatif_', suffix='.zip', dir=destination)
                os.close(fd)
                archive = Path(raw_archive)
                with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as bundle:
                    bundle.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False))
                    for relative in files:
                        bundle.write(payload / relative, 'payload/' + relative)
                return str(archive)
            except Exception:
                if archive is not None:
                    archive.unlink(missing_ok=True)
                raise
            finally:
                lock.rollback()

def _racine_restauration():
    """Documentation retirée de la version publique."""
    return os.path.realpath(Path.home())

def _nouveau_dossier_autorise(destination):
    """Documentation retirée de la version publique."""
    cible = os.path.realpath(os.fspath(destination))
    if not cible.startswith(_racine_restauration().rstrip(os.sep) + os.sep):
        raise RefusMetier("Choisissez le nouveau dossier dans votre dossier personnel. Aucun dossier n'a été créé.")
    return Path(cible)

_NOM_PROPOSE = 'GL2027_Restauree'

def dossier_propose():
    """Documentation retirée de la version publique."""
    maison = Path.home()
    onedrive = Path(os.environ.get('OneDrive') or maison / 'OneDrive')
    for documents in (maison / 'Documents', onedrive / 'Documents'):
        if not documents.is_dir():
            continue
        for rang in range(1, 100):
            candidat = documents / (_NOM_PROPOSE if rang == 1 else f'{_NOM_PROPOSE}_{rang}')
            try:
                cible = _nouveau_dossier_autorise(candidat)
            except RefusMetier:
                break
            if not cible.exists():
                return str(cible)
    return ''

def restaurer_ensemble(archive, destination):
    """Documentation retirée de la version publique."""
    source = Path(core.BASE_DIR).resolve()
    destination = _nouveau_dossier_autorise(destination)
    if destination.exists() or not destination.parent.is_dir():
        raise RefusMetier('Choisissez un nouveau dossier dans un emplacement existant ; aucun dossier existant ne sera remplace.')
    with REQUEST_LOCK, espace_temporaire(destination.parent, 'restauration_') as temporary:
        stage = Path(temporary) / 'application'
        stage.mkdir()
        with zipfile.ZipFile(archive) as bundle:
            names = bundle.namelist()
            if len(names) != len(set(names)):
                raise RefusMetier('Ensemble invalide : entrees dupliquees.')
            manifest = json.loads(bundle.read('manifest.json'))
            if not isinstance(manifest, dict):
                raise RefusMetier('Manifeste de sauvegarde invalide.')
            if manifest.get('format') != 1 or manifest.get('database') != 'donnees/gestion.db':
                raise RefusMetier('Format de sauvegarde complete non reconnu.')
            files = manifest.get('files', {})
            if not isinstance(files, dict):
                raise RefusMetier('Liste des fichiers invalide.')
            if not {'donnees/gestion.db', '.secret_key'} <= set(files):
                raise RefusMetier('Ensemble incomplet : base ou configuration absente.')
            if set(names) != {'manifest.json'} | {'payload/' + name for name in files}:
                raise RefusMetier('Ensemble incomplet ou contenu non declare.')
            if manifest.get('code') != _code_manifest(source):
                raise _refus_autre_version(_version_courte(manifest.get('version')), _version_livree(source))
            for name, info in files.items():
                if not isinstance(name, str) or not isinstance(info, dict) or type(info.get('bytes')) is not int or info['bytes'] < 0 or not isinstance(info.get('sha256'), str) or len(info['sha256']) != 64:
                    raise RefusMetier('Description de fichier invalide.')
                rel = PurePosixPath(name)
                if rel.is_absolute() or '..' in rel.parts or '\\' in name or ':' in name or not (name in {'.secret_key', '.env', 'donnees/gestion.db'} or (rel.parts and rel.parts[0] == 'uploads')):
                    raise RefusMetier('Chemin de sauvegarde non autorise.')
                entry = bundle.getinfo('payload/' + name)
                if entry.file_size != info['bytes']:
                    raise RefusMetier('Taille de fichier incoherente.')
                target = stage / Path(*rel.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(entry) as src, open(target, 'xb') as dst:
                    shutil.copyfileobj(src, dst)
                if _hash(target) != info['sha256']:
                    raise RefusMetier('Ensemble corrompu : empreinte de fichier incorrecte.')
        for path in _code_files(source):
            target = stage / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            if _hash(target) != manifest['code'].get(path.relative_to(source).as_posix()):
                raise RefusMetier('Le logiciel a change pendant la restauration ; dossier cible conserve.')

        if (source / 'MANIFESTE.txt').is_file():
            shutil.copyfile(source / 'MANIFESTE.txt', stage / 'MANIFESTE.txt')
        db_file = stage / 'donnees' / 'gestion.db'
        with closing(sqlite3.connect(db_file)) as conn:
            if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise RefusMetier('Base restauree invalide.')
            refs = _document_references(conn, stage, confined=True)
            for table, column, rowid, path in refs:
                if column.endswith('_absolu') or table == 'photos_bien':
                    quoted = '"' + table.replace('"', '""') + '"'
                    qcol = '"' + column.replace('"', '""') + '"'
                    conn.execute('UPDATE ' + quoted + ' SET ' + qcol + '=? WHERE rowid=?', (str(destination / path.relative_to(stage)), rowid))
            conn.execute("UPDATE parametres SET valeur=? WHERE cle='backup_destination'", (str(destination / 'données' / 'backups'),))

            from db.factures_reprise import poser_attente_ensemble
            poser_attente_ensemble(conn, manifest.get('created'))
            conn.commit()

        (stage / 'donnees').rename(stage / 'données')
        (stage / 'REPRENDRE.txt').write_text(
            'Restauration complète vérifiée : vos données et vos documents sont dans ce dossier.\n'
            "1. Fermez la fenêtre noire de l'autre logiciel.\n"
            '2. Dans CE dossier, double-cliquez sur installer.bat, avec Internet. Attendez « INSTALLATION TERMINEE ».\n'
            '3. Dans CE dossier, double-cliquez sur lancer.bat.\n'
            '4. Vérifiez vos sociétés, vos montants et ouvrez un document.\n'
            "N'utilisez plus l'autre dossier : il n'a pas les mêmes données.\n", encoding='utf8')

        if destination.exists():
            raise RefusMetier('Le dossier cible vient d etre cree ; restauration annulee sans remplacement.')
        os.rename(stage, destination)
    return str(destination)
