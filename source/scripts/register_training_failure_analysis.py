"""Declare one bounded CPU forensic pass over the full TR04 failure archive."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
identity='TR04_FAILURE_ANALYSIS'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Recover already registered analysis')
archive=root/'runs/20261025T162703Z_tr04-failure-archive_c35193';metrics=read_json(archive/'metrics.json')
if not metrics.get('complete') or not metrics.get('all_files_hash_verified_and_fsynced_locally'):raise RuntimeError('Full immutable failure archive required')
config={'job_kind':'compact_audit','audit_variant':'failed_training_analysis','project_path':str(root),
    'hypothesis_id':identity,'workers':1,'maximum_attempts':1,'source_run_id':metrics['source_run_id'],
    'archive_run_id':archive.name,'archive_receipts_sha256':sha256(archive/'file-receipts.json'),
    'original_checkpoint_sha256':'34f2a4db2602ccf041ba274c44c286af689aff362bfb79780709af1acddef1f4',
    'primary_change':'Read-only CPU reconstruction of new complete/orphan BO3, exact original model and budgets; no PPO, actor inference, GPU or final data access',
    'success_criteria':'All290 raw files still exact; identify valid versus incomplete new shards using genuine terminal statuses; recover only separate analysis summaries; no promotion, attempt renewal or valid-hypothesis counter changes.'}
cp=root/'configs/tr04-failure-analysis.json';atomic_json(cp,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['compact_audit'],'maximum_attempts':1,'requested_wall_seconds_max':180,
    'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'no_training_update_or_source_modification':True,'success_criteria':config['success_criteria']}
pr=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(pr,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
state['research_stage']['engineering_tasks']['TR04_FAILED_ATTEMPT_ARCHIVE'].update(status='completed',
    result_evidence={'path':(archive/'metrics.json').relative_to(root).as_posix(),'sha256':sha256(archive/'metrics.json')})
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
state.update(updated_at=utcnow(),current_phase='TR04_FORENSIC_ANALYSIS_REGISTERED',next_action='Run bounded180s localCPU read-only forensic analysis, close originalTR04 invalid with all attempts/costs preserved; then fix future pause handling and select distinct hypothesis.')
atomic_json(sp,state)
print({'config':str(cp),'wall_seconds_max':180,'read_only_CPU_analysis':True})
