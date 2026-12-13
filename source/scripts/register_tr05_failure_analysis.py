"""Preregister one bounded local CPU pass over the completed failure archive."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current archive first')
validate_no_unreconciled_remote(root,state)
identity='TR05_FAILURE_ANALYSIS'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing analysis task')
archive=root/'runs/20261025T192352Z_tr05-failure-archive_c69021';metrics=read_json(archive/'metrics.json')
if not metrics.get('complete') or not metrics.get('all_files_hash_verified_and_fsynced_locally'):raise RuntimeError('Full source archive required')
source=root/'runs'/metrics['source_run_id'];point=read_json(archive/'archive/checkpoint-commits/index.json')['commits'][-1]
config={'job_kind':'compact_audit','audit_variant':'tr05_failed_training_analysis','project_path':str(root),
    'hypothesis_id':identity,'workers':1,'maximum_attempts':1,'source_run_id':source.name,'archive_run_id':archive.name,
    'archive_receipts_sha256':sha256(archive/'file-receipts.json'),'published_checkpoint_sha256':point['checkpoint']['sha256'],
    'expected_cursor':point['cursor'],'parent_model_sha256':'959b220daf6777f45ad5d6aa14c35d3274bf3958ed502c7551679453e5f4aaea',
    'primary_change':'Read-only full393file archive verification, published PPO/model/optimizer/RNG and56BO3 actor-information checks, exact exhausted-attempt/log-capacity root-cause accounting. No training or strength selection.',
    'success_criteria':'Classify incomplete32768target with actual8283submitted and2attempts consumed; preserve realweights/data andalloldfees. No source mutation, third attempt, promotion or valid-streak change.'}
cp=root/'configs/tr05-failure-analysis.json';atomic_json(cp,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['compact_audit'],'maximum_attempts':1,'requested_wall_seconds_max':180,
    'config_hashes':[canonical_hash(config)],'no_training_or_source_modification':True}
pr=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(pr,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
state['research_stage']['engineering_tasks']['TR05_FAILED_ATTEMPT_ARCHIVE'].update(status='completed',
    result_evidence={'path':(archive/'metrics.json').relative_to(root).as_posix(),'sha256':sha256(archive/'metrics.json')})
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
state.update(updated_at=utcnow(),current_phase='TR05_FAILURE_ANALYSIS_REGISTERED',next_action='Run180s localCPU forensicpass, closeTR05invalid with2attempts/4894s retained, fixfuturejournal andactualIO. No thirdTR05 or revisedtarget.')
atomic_json(sp,state)
print({'config':str(cp),'CPU_wall_seconds_max':180,'no_GPU_or_PPO':True})
