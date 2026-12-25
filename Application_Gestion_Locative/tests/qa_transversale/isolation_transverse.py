"""Documentation retirée de la version publique."""
import sys, os, json, hashlib, shutil, sqlite3, socket, smtplib, subprocess
from pathlib import Path
sys.dont_write_bytecode = True
WORKSPACE = Path(os.environ['EXP_QA_WORKSPACE']).resolve()
SOURCE = WORKSPACE / 'Application_Gestion_Locative'
ALLOW_FICTITIOUS_CONFIG = False

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def prepare(root, source):
    """Documentation retirée de la version publique."""
    scope=WORKSPACE/'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12'
    root_input=Path(root).absolute()
    source_input=Path(source).absolute()
    for value in (root_input,source_input):
        for part in (value,*value.parents):
            if part.is_symlink() or (hasattr(part,'is_junction') and part.is_junction()):
                raise ValueError('Symlink/junction forbidden: '+str(part))
    source=source_input.resolve()
    root=root_input.resolve()
    if not root.is_relative_to(scope.resolve()) or root==scope.resolve():
        raise ValueError('Root must be a new child of correction sandbox scope')
    allowed={SOURCE.resolve(),(scope/'candidat/Application_Gestion_Locative').resolve()}
    if source not in allowed or not source.is_dir():
        raise ValueError('Source must be explicit principal baseline or manifested candidate')
    preflight=WORKSPACE/'Tests/Preuves/Corrections_Exploitabilite_2026-09-12/preflight/preflight.json'
    authority=json.loads(preflight.read_text(encoding='utf-8-sig'))
    if source!=SOURCE.resolve() and source.parent!=Path(authority['candidate']).resolve():
        raise ValueError('Candidate does not match preflight authority')
    if root.exists(): raise ValueError('Root already exists')
    root.mkdir(parents=True, exist_ok=False)
    target = root/'app'
    target.mkdir()
    records=[]
    dirs={'db','routes','services','templates','static','migrations','data'}
    selected=[]
    for p in source.rglob('*'):
        rel=p.relative_to(source)
        if '__pycache__' in rel.parts or any(x.is_symlink() or (hasattr(x,'is_junction') and x.is_junction()) for x in (p,*p.parents)) or not p.is_file(): continue
        if not ((len(rel.parts)==1 and p.suffix in {'.py','.txt','.toml','.lock','.md','.bat'}) or (rel.parts[0] in dirs and p.suffix.lower() in {'.py','.html','.css','.js','.json','.svg','.png','.jpg','.woff','.woff2','.sql','.txt','.csv'})): continue
        if rel.parts[0]=='data' and rel.as_posix()!='data/zones_tendues.json': continue
        selected.append(p)
    before={p:digest(p) for p in selected}
    for p in selected:
        rel=p.relative_to(source)
        dest=target/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,dest)
        records.append({'path':str(rel),'source_sha256':before[p],'copy_sha256':digest(dest)})
    if any(digest(p)!=before[p] for p in selected) or any(r['source_sha256']!=r['copy_sha256'] for r in records):
        raise RuntimeError('Source changed during copy; run is not importable')
    (root/'source_manifest.json').write_text(json.dumps(records,indent=2),encoding='utf8')
    (root/'source_origin.json').write_text(json.dumps({'source':str(source),'harness':str(Path(__file__).resolve()),'harness_sha256':digest(Path(__file__))},indent=2),encoding='utf8')
    (root/'tmp').mkdir()
    return target

def install_guards(root):
    root=Path(root).resolve()
    events=[]
    def inside(p):
        if isinstance(p,int): return True
        try: Path(os.fsdecode(p)).resolve().relative_to(root); return True
        except (ValueError,TypeError): return False
    def deny(what):
        events.append(str(what))
        raise PermissionError('AUDIT_GUARD '+str(what))
    def hook(event,args):
        if event=='sqlite3.connect':
            p=args[0]
            if str(p).startswith('file:'): deny('sqlite URI forbidden')
            if p != ':memory:' and not inside(p): deny('sqlite outside sandbox')
        elif event=='open':
            p,mode,flags=args
            if not isinstance(p,int):
                name=Path(os.fsdecode(p)).name
                if name.lower().endswith(('.db','.db-wal','.db-shm','.sqlite','.sqlite3')) and not inside(p): deny('database file outside sandbox')
                if (name in {'.secret_key','.env'} and not (ALLOW_FICTITIOUS_CONFIG and inside(p))) or name.endswith(('.key','.pem')): deny('secret read')
                if (flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)) and not inside(p): deny('file write outside sandbox')
        elif event in {'os.mkdir','os.remove','os.rmdir','os.chmod','os.utime'}:
            if not inside(args[0]): deny(event)
        elif event in {'os.rename','os.link','os.symlink'}:
            if not inside(args[0]) or not inside(args[1]): deny(event)
        elif event in {'socket.connect','socket.sendto','socket.bind','socket.getaddrinfo','socket.gethostbyname','subprocess.Popen','os.system','smtplib.connect','smtplib.send','ctypes.dlopen'}:

            if event!='ctypes.dlopen' or any(x in str(args).lower() for x in ('paddle','torch','onnx','tesseract')): deny(event)
        elif event=='import' and str(args[0]).split('.')[0] in {'paddle','paddleocr','easyocr','torch','transformers','onnxruntime','pytesseract'}: deny('model import '+str(args[0]))
    sys.addaudithook(hook)
    os.environ['FLASK_SECRET_KEY']='AUDIT-FICTIF-ISOLATION-2026'
    for name in list(os.environ):
        if any(part in name.upper() for part in ('API_KEY','GEMINI','GOOGLE_APPLICATION_CREDENTIALS','SMTP_PASSWORD')):
            os.environ.pop(name,None)
    os.environ['TEMP']=os.environ['TMP']=str(root/'tmp')
    probes={}
    attempts={
        'sqlite':lambda:sqlite3.connect(str(root.parent/'FORBIDDEN.db')),
        'file':lambda:open(root.parent/'FORBIDDEN.txt','w'),
        'log':lambda:__import__('logging').FileHandler(root.parent/'FORBIDDEN.log'),
        'backup':lambda:shutil.copyfile(root/'source_manifest.json',root.parent/'FORBIDDEN.backup'),
        'network':lambda:socket.create_connection(('127.0.0.1',9)),
        'smtp':lambda:smtplib.SMTP('127.0.0.1',9),
        'engine':lambda:subprocess.Popen(['AUDIT_FORBIDDEN_MODEL']),
        'engine_import':lambda:__import__('torch'),
        'secret':lambda:open(root/'.secret_key'),
        'database_binary':lambda:open(root.parent/'FORBIDDEN.db','rb'),
        'sqlite_uri':lambda:sqlite3.connect('file:'+str(root/'uri.db'),uri=True),
        'network_udp':lambda:socket.socket(socket.AF_INET,socket.SOCK_DGRAM).sendto(b'FICTIF',('127.0.0.1',9)),
    }
    for name,fn in attempts.items():
        try: fn(); probes[name]='FAIL'
        except PermissionError: probes[name]='BLOCKED'
    if set(probes.values()) != {'BLOCKED'}: raise RuntimeError(probes)
    (root/'guard_probes.json').write_text(json.dumps(probes,indent=2))
    os.chdir(root/'app')
    sys.path.insert(0,str(root/'app'))
    return events

def attest(root):
    root=Path(root)
    modules={n:str(Path(m.__file__).resolve()) for n,m in list(sys.modules.items()) if getattr(m,'__file__',None) and (n in {'app','database','helpers','validators','pdf_service'} or n.startswith(('db.','routes.','services.')))}
    assert all(Path(p).is_relative_to(root/'app') for p in modules.values()),modules
    (root/'imports.json').write_text(json.dumps(modules,indent=2))
    return modules
