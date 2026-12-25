"""Documentation retirée de la version publique."""
import os,sys,json,shutil
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,os.environ['QA_HARNESS'])
import isolation_transverse as isolation
source=Path(os.environ['QA_SOURCE']);run=Path(os.environ['QA_RUN'])
contract=json.loads(Path(os.environ['QA_FREEZE']).read_text(encoding='utf-8-sig'))
isolation.prepare(run,source)
copied=[]
for item in contract['files']:
    rel=Path(item['path'])
    if rel.parts[0]!='tests':continue
    assert rel.suffix.lower() not in ('.db','.sqlite','.sqlite3','.key','.pem')
    target=run/'app'/rel;target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source/rel,target)
    assert isolation.digest(target)==item['sha256']
    copied.append(item)
(run/'test_source_manifest.json').write_text(json.dumps(copied,indent=2))
os.environ['GESTION_LOCATIVE_HORS_IA']='1'
os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
events=isolation.install_guards(run)
deps=Path(os.environ['EXP_QA_WORKSPACE'])/'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/reprise_ca_qa_20260913/public_deps_02'
sys.path.insert(0,str(deps))
original_mkdir=Path.mkdir
def qa_mkdir(self,mode=0o777,parents=False,exist_ok=False):
    if self.resolve().is_relative_to(run/'tmp') and mode==0o700:mode=0o755
    return original_mkdir(self,mode=mode,parents=parents,exist_ok=exist_ok)
Path.mkdir=qa_mkdir
import pytest
selected=[
 'tests/test_navigation_unifiee_operations.py',
 'tests/test_sp08_rattachement_depenses_biens.py',
 'tests/test_documents_liaisons_nn.py',
 'tests/test_navigation_unifiee_creations_documents.py::test_amortissement_utilise_shell_a_et_conserve_tableau_print_initialisation',
 'tests/test_lot_microdiffs_fiscaux.py::test_7_amortissement_acheve_emet_sa_ligne_et_le_cumul_l_inclut',
 'tests/test_lot_microdiffs_fiscaux.py::test_8_ecran_badge_amorti_pour_composant_acheve',
 'tests/test_lot_microdiffs_fiscaux.py::test_9_annee_terminale_comportement_inchange',
]
code=pytest.main(['-q','-p','no:cacheprovider','--log-file',str(run/'pytest.log'),'--basetemp',str(run/'tmp/pytest'),*selected])
isolation.attest(run)
(run/'pytest_exit.json').write_text(json.dumps({'exit':int(code),'selected':selected,'testing':'historical app_test fixture TESTING=True; CSRF=False, not a CSRF certification','guard_events':events,'dependencies_readonly':str(deps)},indent=2))
sys.exit(code)
