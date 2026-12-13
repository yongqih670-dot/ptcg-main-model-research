"""Predeclare read-only return of the actual completed engineering trial."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.stage_control import validate_stage_job

parser=argparse.ArgumentParser();parser.add_argument('--source-run',required=True);parser.add_argument('--repair',action='store_true');parser.add_argument('--wire-repair',action='store_true');args=parser.parse_args()
root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json';state=read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
directory=(root/'runs'/args.source_run).resolve()
if directory.parent!=root/'runs':raise ValueError('Source run escaped workspace')
metrics=read_json(directory/'metrics.json')
if not metrics.get('complete') or not metrics.get('short_gpu_trial_passed'):raise ValueError('Completed controlled trial required')
identity='ARCHIVE_SHORT_GPU_TRIAL'+('_LOSSLESS_REUSE' if args.wire_repair else '_COLLECTED_UNIT' if args.repair else '')
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Archive task already registered')
config=read_json(directory/'config.json')
config.update(job_kind='server_artifact_archive',hypothesis_id=identity,source_run_id=directory.name,
    server_read_only=True,archive_source_sha256=sha256(root/'ptcg_lab/server_archive.py'),
    source_terminal_evidence={'path':(directory/'remote-terminal.json').relative_to(root).as_posix(),'sha256':sha256(directory/'remote-terminal.json')},
    required_hashes={'checkpoint.pt':metrics['checkpoint_sha256'],'trial-metrics.json':sha256(directory/'remote-results/trial-metrics.json')},
    primary_change='Read-only bounded binary return of all mutable trial outputs; verify full hashes and fsync locally; no remote deletion',
    success_criteria='Every returned file matches source hash/identity; checkpoint equals prior fresh-GPU restore hash; immutable local receipts; optional lossless sample reconstruction exact')
wall=1800
if args.repair or args.wire_repair:
    parents=['20261025T121352Z_server-trial-archive_7ed910']
    if args.wire_repair:parents+=['20261025T122310Z_server-archive-proof_72edcb']
    spent=sum(a['seconds'] for x in parents for a in read_json(root/'runs'/x/'attempts.json'))
    config['archive_repair_parent_run_ids']=parents;wall=int(1800-spent)
    if wall<60:raise RuntimeError('Original archive scope has insufficient remaining time')
    state['research_stage']['engineering_tasks']['ARCHIVE_SHORT_GPU_TRIAL'].update(status='invalid',reason='Collected transient service metadata; original hash-bound terminal proof preserved; no file transfer occurred')
if args.wire_repair:
    config.update(lossless_wire_compression=True,reuse_archive_run_ids=['20261025T122310Z_server-archive-proof_72edcb'])
    state['research_stage']['engineering_tasks']['ARCHIVE_SHORT_GPU_TRIAL_COLLECTED_UNIT'].update(
        status='interrupted_for_bounded_lossless_wire_repair',reason='Measured raw wire throughput risks original deadline; preserve verified local files and all partials/costs; reuse full hash-verified files only')
config_path=root/'configs'/('server-trial-archive-lossless-reuse.json' if args.wire_repair else 'server-trial-archive-collected-unit.json' if args.repair else 'server-trial-archive.json');atomic_json(config_path,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['server_artifact_archive'],'maximum_attempts':1,'requested_wall_seconds_max':wall,
    'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'no_model_selection_or_remote_cleanup':True,'success_criteria':config['success_criteria']}
path=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(path,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':path.relative_to(root).as_posix(),'preregistration_sha256':sha256(path)}
trial_id=read_json(directory/'config.json')['hypothesis_id'];evidence={'path':(directory/'metrics.json').relative_to(root).as_posix(),'sha256':sha256(directory/'metrics.json')}
state['research_stage']['engineering_tasks'][trial_id].update(status='completed',actual_result_evidence=evidence)
state['shared_server_safety']['short_trial_acceptance']=evidence
state['hybrid_execution'].update(short_gpu_trial_evidence=evidence,remote_training_active=False,
    short_trial_full_checkpoint_restore_verified=True,full_long_run_acceptance_still_pending=True)
state['current_phase']='SHORT_TRIAL_ARCHIVE_AND_ANALYSIS';state['updated_at']=utcnow()
state['next_action']='Archive full raw trial outputs before cleanup; analyze IO/checkpoint overhead and complete full long-run recovery/ACK before scientific TR04 continuation.'
validate_shared_server_job(root,config,state);validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
atomic_json(state_path,state)
print(json.dumps({'config':str(config_path),'wall_seconds_max':wall,'remote_read_only':True,'checkpoint_sha256':metrics['checkpoint_sha256']}))
