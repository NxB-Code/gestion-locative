"""Documentation retirée de la version publique."""
import argparse, shutil, sys, os
from pathlib import Path
import exp_sortie_isolation as isolation
p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--root',type=Path,required=True);a=p.parse_args()
root=a.root.resolve(); source=a.source.resolve(); isolation.prepare(root,source)
suites=['test_mission_chaine_sortie_edl_dg.py','test_lot_r3_garde_sortie_dg.py','test_correction_p3_qr_pdf_sortie_rapports.py','test_lot_agregats_impayes.py']
target=root/'app/tests';target.mkdir()
for name in ['conftest.py']+suites: shutil.copyfile(source/'tests'/name,target/name)
os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
import pytest
isolation.install_guards(root)


original_mkdir=os.mkdir
def mkdir_inherited(path,mode=0o777,*,dir_fd=None):
    if Path(path).resolve().is_relative_to(root) and mode==0o700: mode=0o777
    return original_mkdir(path,mode,dir_fd=dir_fd)
os.mkdir=mkdir_inherited
result=pytest.main(['-q','--log-file',str(root/'pytest.log'),'-p','no:cacheprovider','--basetemp',str(root/'pytest_tmp'),*map(lambda x:str(target/x),suites)])
isolation.attest(root)
(root/'pytest_exit_code.txt').write_text(str(result))
sys.exit(result)
