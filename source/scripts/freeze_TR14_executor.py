"""Validate activation and bind every future executor source before one launch."""
from pathlib import Path
import ast,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.execute_TR14 import make_training,register_config
from ptcg_lab.tr14_scope import validate_shared
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031'
s=read_json(ROOT/'research/autonomy/state.json');phase=s['forward_phases']['TR14'];assert not s.get('active_job') and not phase['training_run_ids']
assert read_json(D/'REMOTE_IMPORT_SMOKE.json')['complete'] and read_json(D/'ENGINEERING_HEAVY_JOB_YIELDED.json')['all_owned_controller_processes_terminal']
files=sorted((ROOT/'ptcg_lab').rglob('*.py'))+[ROOT/'scripts/run_experiment.py',ROOT/'scripts/execute_TR14.py',ROOT/'scripts/TR14_detached_executor.py']
for p in files:ast.parse(p.read_text(encoding='utf-8-sig'))
manifest=D/'executor-source-manifest.json';assert not manifest.exists();atomic_json(manifest,{'at':utcnow(),'files':{p.relative_to(ROOT).as_posix():sha256(p) for p in files},'purpose':'Finite directly confirmed TR14 phase; unchanged accepted science and single-card route'})
proof=read_json(ROOT/phase['latest_full_state_audit']['path']);config=make_training(1,proof)
path=register_config(config,'tr14-preflight-scientific-configuration')
validate_shared(ROOT,read_json(path),s)
atomic_json(D/'PRELAUNCH_READY.json',{'at':utcnow(),'complete':True,'configuration':{'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)},
 'latest_parent_run':phase['latest_full_state_source'],'source_actual_unique':206957,'absolute_target':306957,
 'local_capacity200_160_free20':True,'server80_and_GPU4_7_single_card_unchanged':True,
 'all_exclusive_heavy_job_and_budget_guards_passed':True,'wrapper_SHA256':sha256(ROOT/'scripts/TR14_detached_executor.py')})
print({'ready':True,'wrapper_sha256':sha256(ROOT/'scripts/TR14_detached_executor.py'),'stage':'TR14','target':306957})
