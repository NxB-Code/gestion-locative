"""Documentation retirée de la version publique."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
WORKSPACE = Path(os.environ['EXP_QA_WORKSPACE']).resolve()
SCOPE = WORKSPACE / 'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12'
CANDIDATE = SCOPE / 'candidat/Application_Gestion_Locative'
REFUSED_REAL = [(WORKSPACE / 'Application_Gestion_Locative' / d / 'gestion.db').resolve() for d in ('données', 'donnees')] +     [(HERE.parents[1] / d / 'gestion.db').resolve() for d in ('données', 'donnees')]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def check_freeze(path):
    contract = json.loads(path.read_text(encoding='utf-8-sig'))
    assert contract.get('status') == 'FINAL_FROZEN', 'No explicit final freeze'
    assert contract.get('owner') == '/root', 'Chef freeze authority required'
    assert contract.get('authorization'), 'Explicit chef signal reference required'
    assert Path(contract['source']).resolve() == CANDIDATE.resolve()
    files = contract['files']
    assert files and all('path' in f and 'sha256' in f for f in files)
    for entry in files:
        target = (CANDIDATE / entry['path']).resolve()
        assert target.is_relative_to(CANDIDATE.resolve()), 'Manifest path outside source'
        assert sha(target) == entry['sha256'], f'Changed since freeze: {entry["path"]}'
    return contract

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--freeze', type=Path, required=True)
    parser.add_argument('--run', required=True, help='Unique fresh run name, e.g. run_001')
    parser.add_argument('--base-surveillee', type=Path, help="copie explicite dont l'empreinte est verifiee avant/apres ; la base reelle est refusee (R3)")
    parser.add_argument('--phase', choices=('initial', 'reopen', 'restore', 'restored'), required=True)
    args = parser.parse_args()
    REAL = args.base_surveillee.resolve() if args.base_surveillee else None
    assert REAL is None or REAL not in REFUSED_REAL, 'real database refused (R3)'
    assert args.run.startswith('run_') and args.run.replace('_', '').isalnum()
    contract = check_freeze(args.freeze.resolve())
    root = SCOPE / 'qa_transversale' / args.run
    worker = HERE / 'scenario.py'
    assert worker.is_file(), 'Scenario adapter still in preparation; no tests executed'
    if args.phase == 'initial':
        assert not root.exists(), 'Fresh sandbox required; preserve previous run'
    else:
        assert root.is_dir(), 'Initial phase missing'
    evidence = WORKSPACE / 'Tests/Preuves/Corrections_Exploitabilite_2026-09-12/qa_transversale'
    evidence.mkdir(parents=True, exist_ok=True)
    assert not (evidence / f'{args.run}_{args.phase}.log').exists(), 'Preserve existing phase evidence'
    assert not (evidence / f'{args.run}_{args.phase}_integrity.json').exists(), 'Preserve existing integrity evidence'
    before = sha(REAL) if REAL else None
    code = None
    try:
        proc = subprocess.run(
            [sys.executable, '-B', str(worker), '--source', str(CANDIDATE),
             '--root', str(root), '--freeze', str(args.freeze.resolve()), '--phase', args.phase],
            cwd=WORKSPACE, capture_output=True, text=True, encoding='utf-8', errors='replace')
        code = proc.returncode
        (evidence / f'{args.run}_{args.phase}.log').write_text(proc.stdout + '\nSTDERR\n' + proc.stderr, encoding='utf-8')
        check_freeze(args.freeze.resolve())
    finally:
        after = sha(REAL) if REAL else None
        result = {'phase': args.phase, 'worker_exit': code, 'real_before': before,
                  'real_after': after, 'real_unchanged': (before == after) if REAL else None,
                  'freeze_sha256': sha(args.freeze.resolve()), 'head': contract.get('head'),
                  'worker_sha256': sha(worker), 'sandbox': str(root)}
        (evidence / f'{args.run}_{args.phase}_integrity.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        assert before == after, 'CRITICAL real database fingerprint changed'
    return code

if __name__ == '__main__':
    sys.exit(main())
