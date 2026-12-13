"""Declare one bounded CPU real archive integration check; no training."""
import hashlib
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job

parser=argparse.ArgumentParser();parser.add_argument('--admission-repair',action='store_true');parser.add_argument('--sampling-repair',action='store_true');parser.add_argument('--handshake-repair',action='store_true');args=parser.parse_args()
root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json';state=read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
identity='TR04_LIVE_ARCHIVE_HANDSHAKE_REPAIR' if args.handshake_repair else 'TR04_LIVE_ARCHIVE_TIMEBASE_REPAIR' if args.sampling_repair else 'TR04_LIVE_ARCHIVE_ADMISSION_REPAIR' if args.admission_repair else 'TR04_LIVE_ARCHIVE_ACCEPTANCE'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Recover already registered archive task')
base=read_json(root/'configs/tr04-cuda-existing-restore.json')
config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','parent_terminal_evidence','existing_restore_source']}
points=read_json(root/'research/autonomy/engineering/tr04-retained-points-20261025.json')['recovery_points'];point=points[0]
fixture={'source_point':point,'pair':point['pending'][:2]}
original=root/'runs/20261023T182702Z_tr04-ppo-lambda99_f9bdaf'
capsule=read_json(root/'runs/20261025T130741Z_tr04-restore-capsule_601229/restore-capsule.json')
local_sources=[{'path':(original/'checkpoint.pt').relative_to(root).as_posix(),'sha256':point['checkpoint']['sha256']}]
# The raw prefix already exists locally; only the real trajectory is deliberately
# excluded from reuse so its actual bytes must traverse the live SSH protocol.
matches=[]
for path in (root/'runs').glob('*/compact-prefix.json'):
    if sha256(path)==point['prefix']['sha256']:matches.append(path)
if not matches:
    for path in (root/'runs/20261025T130741Z_tr04-restore-capsule_601229').rglob('*.json'):
        if sha256(path)==point['prefix']['sha256']:matches.append(path)
if matches:local_sources.append({'path':matches[0].relative_to(root).as_posix(),'sha256':point['prefix']['sha256']})
if sha256(original/'checkpoint.pt')!=point['checkpoint']['sha256']:raise ValueError('Original checkpoint source changed')
config.update(job_kind='remote_training_check',check_variant='live_archive',hypothesis_id=identity,workers=1,
    maximum_attempts=1,engineering_only=True,model_selection_forbidden=True,no_training_updates=True,
    live_archive_wall_seconds=900,archive_fixture=fixture,local_archive_sources=local_sources,
    success_criteria='Actual complete original BO3 crosses live wire into durable gzip with encoded+raw SHA, injected slow/corrupt/lost/replayed/stale/conflicting ACK and space refusal; two real published full-checkpoint generations protect refs before ACK-gated retirement of own NEW replica. No parent edits/new PPO/scientific attempt.')
wall=900
if args.admission_repair:
    parent='20261025T151404Z_tr04-live-archive_3e07bf'
    if (root/'runs'/parent/'remote-job.json').exists():raise RuntimeError('Admission failure unexpectedly created remote lease')
    spent=sum(a['seconds'] for a in read_json(root/'runs'/parent/'attempts.json'))
    if spent>1:raise RuntimeError('Admission repair is only for confirmed pre-connect rejection')
    config.update(live_archive_repair_parent_run_ids=[parent],prior_live_archive_seconds=spent)
    wall=int(900-spent)
if args.sampling_repair or args.handshake_repair:
    parents=['20261025T151404Z_tr04-live-archive_3e07bf','20261025T151558Z_tr04-live-archive-repair_aad2b7']
    if args.handshake_repair:parents.append('20261025T152042Z_tr04-live-archive-timebase_edc644')
    spent=sum(a['seconds'] for parent in parents for a in read_json(root/'runs'/parent/'attempts.json'))
    terminal=read_json(root/'runs'/parents[-1]/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':terminal})
    config.update(live_archive_repair_parent_run_ids=parents,prior_live_archive_seconds=spent)
    wall=int(900-spent)
    if wall<300:raise RuntimeError('Original archive scope insufficient; preserve failure instead of extending')
    if args.handshake_repair:
        report={'at':utcnow(),'classification':'root_cause_review_after_two_interval_failures',
            'failures_preserved':parents,'spent_seconds':spent,'scope_seconds_max':900,'remaining_cap_seconds':wall,
            'cause':'Controller observed first queued trajectory before worker finished47MB checkpoint queue hash; client15s ACK pause overlapped server preparation. First test also assumed1Hz samples despite paced file writes.',
            'evidence':[{'path':f'runs/{p}/remote-results/payload.log','sha256':sha256(root/'runs'/p/'remote-results/payload.log')} for p in parents[1:]],
            'repair':'Require actual worker archive_backpressure_wait status before starting15s withholding. Keep >=15 real seconds, no sampling-count proxy, unchanged durable and retention checks.',
            'old_scientific_attempt_consumed':False,'no_past_failure_relabelled':True}
        atomic_json(root/'research/autonomy/engineering/archive-handshake-root-cause-20261025.json',report)
def evidence(relative):return {'path':relative,'sha256':sha256(root/relative)}
sources={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
sources['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py');sources['ptcg_lab/public_cg/metadata.json']=sha256(root/'ptcg_lab/public_cg/metadata.json')
review={'at':utcnow(),'authorization_sha256':state['shared_server_safety']['staged_authorization']['sha256'],
    'actual_environment_evidence':state['hybrid_execution']['remote_environment_evidence'],
    'actual_cuda_restore_evidence':state['hybrid_execution']['original_TR04_CUDA_restore_evidence'],
    'sources':sources,'role':'live_archive_cpu_no_updates','long_unattended_training_admitted':False,
    'local_focused_tests_passed':68,'actual_server_evidence_required':True,'requested_wall_seconds_max':900,
    'resource_profile':'CPU2,RAM4GiB,swap0,GPUhidden,project10GiB/free20GiB,ownIO4MiB/s'}
review_path='research/autonomy/engineering/live-archive-route-20261025.json';atomic_json(root/review_path,review)
state['shared_server_safety']['live_archive_entrypoint_review']=evidence(review_path)
config_path=root/'configs/tr04-live-archive.json';atomic_json(config_path,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'maximum_attempts':1,'allowed_job_kinds':['remote_training_check'],'requested_wall_seconds_max':900,
    'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'model_selection_forbidden':True,'old_attempts_costs_and_stops_preserved':True,'TR04_scientific_attempt_consumed':False,
    'success_criteria':config['success_criteria']}
plan['requested_wall_seconds_max']=wall
plan_path=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(plan_path,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':plan_path.relative_to(root).as_posix(),'preregistration_sha256':sha256(plan_path)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
validate_shared_server_job(root,config,state)
state.update(updated_at=utcnow(),current_phase='LIVE_ARCHIVE_ACCEPTANCE_REGISTERED',
    next_action='Run bounded900s actual server CPU archive/fault/ACK/backpressure acceptance; then recorded full hybrid activation and originalTR04 remaining scientific attempt.')
atomic_json(state_path,state)
continuation=read_json(root/'research/autonomy/latest-continuation.json')
continuation.update(at=utcnow(),current_phase=state['current_phase'],next_action=state['next_action'],
    original_TR04_CUDA_RNG_application_verified=True,archive_future_local_tests_passed=68,
    actual_live_archive_acceptance=False,budget_used_snapshot=state['budget_used'],
    cuda_restore_evidence=state['hybrid_execution']['original_TR04_CUDA_restore_evidence'])
atomic_json(root/'research/autonomy/latest-continuation.json',continuation)
print({'config':str(config_path),'wall_seconds_max':wall,'GPU_visible':False,'local_reuse_objects':len(local_sources)})
