"""A separate read-only CPU proof of already retained recovery points.

The original failed/finished job, attempts, deadline and costs remain unchanged.
This script cannot register while that job or its remote lease is unresolved.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


parser=argparse.ArgumentParser();parser.add_argument('--source-run',required=True);parser.add_argument('--metadata-proof',required=True);args=parser.parse_args()
root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json';state=read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
source=(root/'runs'/args.source_run).resolve()
if source.parent!=root/'runs':raise ValueError('Existing restore run escaped project')
lease=read_json(source/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
proof_path=(root/args.metadata_proof).resolve()
if root not in proof_path.parents:raise ValueError('Parent metadata evidence escaped project')
proof=read_json(proof_path)
if proof.get('run_id')!=source.name or [x['generation'] for x in proof['recovery_points']]!=[0,1]:
    raise RuntimeError('Two retained parent recovery points have not been observed')
identity='TR04_EXISTING_CHECKPOINT_FRESH_PROOF'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Existing proof task already registered; restore state')
def evidence(relative):return {'path':relative,'sha256':sha256(root/relative)}
original=read_json(source/'config.json')
keys=['project_path','project_id','host','port','user','identity_file']
config={key:original[key] for key in keys}
config.update(job_kind='remote_training_check',check_variant='compact_existing',hypothesis_id=identity,
    workers=1,maximum_attempts=1,engineering_only=True,model_selection_forbidden=True,compact_restore_wall_seconds=1200,
    existing_restore_source={'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
        'identity':lease['identity'],'lease_epoch':lease['lease_epoch']},
    parent_terminal_evidence=evidence(lease['terminal_receipt_path']),
    parent_metadata_evidence={'path':proof_path.relative_to(root).as_posix(),'sha256':sha256(proof_path)},
    original_restore_scope_and_costs_preserved=True,no_source_writes_or_reupload=True,
    success_criteria='New CPU process only reads retained originalTR04 two published points and uncommitted hot payload. Exact127model97optimizer,RNG bytes,all31history and35tail5430input/cursor/stats,48logp within original1e-4. Prior failed job remains failed; CUDA/liveACK/long-training remain pending.')
sources={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
sources['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py')
sources['ptcg_lab/public_cg/metadata.json']=sha256(root/'ptcg_lab/public_cg/metadata.json')
review={'at':utcnow(),'authorization_sha256':state['shared_server_safety']['staged_authorization']['sha256'],
    'actual_environment_evidence':evidence('runs/20261025T104930Z_hybrid-fragment-fix_f4b600/metrics.json'),
    'actual_short_trial_evidence':evidence('runs/20261025T115020Z_server-gpu-short_932332/metrics.json'),
    'actual_restore_capsule_evidence':state['hybrid_execution']['full_restore_capsule_evidence'],
    'sources':sources,'role':'compact_cpu_existing_readonly','long_unattended_training_admitted':False,
    'source_parent_lease_terminal_verified':True,'prior_route_review_preserved':state['shared_server_safety']['compact_restore_entrypoint_review'],
    'source_scope_not_extended':True,'new_distinct_readonly_proof_wall_seconds_max':1200,
    'numerical_logp_tolerance_predeclared':1e-4,'local_test_command':'unittest tests.test_restore_capsule tests.test_archive_outbox tests.test_archive_state tests.test_archive_protocol tests.test_checkpoint_refs tests.test_training_checkpoint tests.test_server_trial tests.test_shared_server_safety -q'}
review_path='research/autonomy/engineering/tr04-existing-readonly-route-20261025.json';atomic_json(root/review_path,review)
state['shared_server_safety']['compact_restore_entrypoint_review']=evidence(review_path)
config_path=root/'configs/tr04-existing-checkpoint-proof.json';atomic_json(config_path,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'maximum_attempts':1,'allowed_job_kinds':['remote_training_check'],'requested_wall_seconds_max':1200,
    'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'model_selection_forbidden':True,'old_attempts_costs_and_stops_preserved':True,'no_reupload_or_parent_source_mutation':True,
    'success_criteria':config['success_criteria']}
plan_path=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(plan_path,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':plan_path.relative_to(root).as_posix(),'preregistration_sha256':sha256(plan_path)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
validate_shared_server_job(root,config,state)
state['updated_at']=utcnow();state['current_phase']='TR04_EXISTING_READONLY_PROOF_REGISTERED'
state['next_action']='Run bounded1200s CPU fresh-process read-only proof against stopped retained parent recovery points; no reupload, source writes, GPU, attempt reset or long training.'
atomic_json(state_path,state)
print({'config':str(config_path),'wall_seconds_max':1200,'read_only_parent':source.name,'parent_attempts_unchanged':True})
