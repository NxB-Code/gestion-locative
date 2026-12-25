"""Documentation retirée de la version publique."""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

def main():
    import isolation_exploitabilite_finances as isolation
    parser = argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    args=parser.parse_args()
    root=args.root.resolve(); source=args.source.resolve()
    target=isolation.prepare(root,source)
    names=['test_paiement.py','test_irl.py','test_lot_r03_report_chaine.py',
           'test_lot_semantique_solde_report.py','test_mission_r09_revision_proactive.py',
           'test_correction_p3_validation_flux_paiements_detail_historique.py',
           'test_vc05_rapprochement.py']
    (target/'tests').mkdir()
    manifest=[]
    for name in ['conftest.py','__init__.py','test_vc02_operations_contextuelles.py','test_vc02_correction_operations.py',*names]:
        p=source/'tests'/name; dest=target/'tests'/name
        shutil.copyfile(p,dest)
        manifest.append(dict(path=name,sha256=isolation.digest(p)))
    (root/'tests_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    events=isolation.install_guards(root)

    mkdir_original=os.mkdir
    def mkdir_test(path,mode=0o777,*,dir_fd=None):
        if os.name=='nt' and mode==0o700 and Path(path).absolute().is_relative_to(root):
            mode=0o777
        return mkdir_original(path,mode,dir_fd=dir_fd)
    os.mkdir=mkdir_test

    dependencies=isolation.WORKSPACE/'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/finances/dependencies'
    sys.path.append(str(dependencies))
    import pytest
    code=pytest.main(['-q','-p','no:cacheprovider','--basetemp',str(root/'pytest_tmp'),
                      '--log-file',str(root/'pytest.log'),
                      '--junitxml',str(root/'junit.xml'),*[str(target/'tests'/n) for n in names]])
    isolation.attest(root)
    (root/'pytest_result.json').write_text(json.dumps(dict(exit_code=code,guard_events=events),indent=2),encoding='utf8')
    return int(code)

if __name__=='__main__':
    sys.exit(main())
