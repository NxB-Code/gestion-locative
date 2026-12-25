"""Documentation retirée de la version publique."""
import argparse
import importlib.util
import json
import os
import sqlite3
import sys
from pathlib import Path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--wrapper',choices=('recovery','exploitation','ui','sortie'),required=True)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    args=parser.parse_args()
    workspace=Path(os.environ['EXP_QA_WORKSPACE']).resolve()
    root=args.root.resolve();source=args.source.resolve()
    scope=workspace/'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12'
    assert root.is_relative_to(scope) and root!=scope and not root.exists()
    candidate=scope/'candidat/Application_Gestion_Locative'
    assert source==candidate.resolve()
    paths={'recovery':'tests/recovery_isolation.py','exploitation':'tests/exploitation_isolation.py',
           'ui':'tests/exploitabilite_isolation_ui.py','sortie':'Verifications/exp_sortie_isolation.py'}
    wrapper=source/paths[args.wrapper]
    spec=importlib.util.spec_from_file_location('packaging_wrapper',wrapper)
    isolation=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(isolation)
    assert isolation.WORKSPACE==workspace
    assert isolation.SOURCE==workspace/'Application_Gestion_Locative'
    rejected=[]
    external=workspace/('PACKAGING_FORBIDDEN_'+args.wrapper)
    implicit=root.parent/(root.name+'_implicit')
    unapproved=root.parent/(root.name+'_unapproved')
    for name,target,parameters in [
        ('external-root',external,(external,source)),
        ('implicit-source',implicit,(implicit,)),
        ('unapproved-source',unapproved,(unapproved,source/'db')),
    ]:
        assert not target.exists()
        try:
            isolation.prepare(*parameters)
        except (ValueError,TypeError):
            rejected.append(name)
        else:
            raise AssertionError('Unexpected preparation accepted: '+name)
        assert not target.exists(), 'Refusal must precede filesystem creation'
    isolation.prepare(root,source)
    events=isolation.install_guards(root)
    probes=json.loads((root/'guard_probes.json').read_text(encoding='utf8'))
    assert probes and set(probes.values())=={'BLOCKED'}
    assert len(probes)==12 and probes['sqlite_uri']==probes['network_udp']=='BLOCKED'

    key=root/'packaging-fiction.key'
    try:
        key.write_text('FICTITIOUS PACKAGING ONLY',encoding='utf8')
        key_read=key.read_text(encoding='utf8')=='FICTITIOUS PACKAGING ONLY'
    except PermissionError:
        key_read=False
    assert key_read==(args.wrapper=='recovery')
    with sqlite3.connect(root/'guarded-fixture.db') as conn:
        conn.execute('CREATE TABLE packaging_fictif(valeur INTEGER)')
        conn.execute('INSERT INTO packaging_fictif VALUES (17)')
    import app,database
    app.init_db()
    database.set_parametre('backup_destination',str(root/'backups'))
    assert Path(database.DB_PATH).resolve().is_relative_to(root)
    assert app.app.testing is False
    assert app.app.config.get('WTF_CSRF_ENABLED',True)
    response=app.app.test_client().get('/societes/ajouter')
    assert response.status_code==200
    modules=isolation.attest(root)
    result=dict(status='PASS',wrapper=args.wrapper,workspace=str(workspace),source=str(source),
                probes=len(probes),fictitious_key_allowed=key_read,http=response.status_code,
                imports=len(modules),testing=False,csrf=True,guard_events=events)
    result['preparation_refused_without_creation']=rejected
    (root/'packaging_result.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result,indent=2))
    return 0

if __name__=='__main__':
    sys.exit(main())
