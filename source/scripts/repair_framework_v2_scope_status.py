"""Restore the scientific terminal label changed by the legacy generic runner."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
p=ROOT/'research/autonomy/state.json';s=read_json(p)
assert s['active_job'] is None and s['active_run_id'] is None
assert s['forward_phases']['TR12']['no_further_training']
assert s['current_phase']=='TR12_EARLY_STOP_RECOVERY_AND_EVALUATION_COMPLETE'
assert s['status']=='running'
(OUT/'state-before-terminal-label-repair.json').write_bytes(p.read_bytes())
record={'at':utcnow(),'scope':'metadata repair after successful independent CPU engineering job',
    'cause':'Legacy run_experiment.py unconditionally sets global status=running for every job and does not restore it at completion.',
    'before_status':s['status'],'after_status':'stopped_by_user',
    'TR12_no_further_training_remained_true':True,'scientific_training_started':False,
    'budget_counters_and_attempts_preserved':True,'before_state_sha256':sha256(p),
    'future_runner_fix_required':'For registered independent engineering, preserve scientific global status; use active_job for live engineering execution.'}
s['status']='stopped_by_user';s['updated_at']=utcnow();atomic_json(p,s)
record['after_state_sha256']=sha256(p);atomic_json(OUT/'terminal-label-repair.json',record)
print({'status':s['status'],'TR12_no_further_training':True,'budgets_preserved':True})
