"""Register one bounded local CPU audit after complete terminal archiving."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect actual active job first')
validate_no_unreconciled_remote(p,s);identity='TR07_FAILURE_ANALYSIS'
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Existing forensic scope must be recovered')
at=s['research_stage']['engineering_tasks']['TR07_FAILED_ATTEMPT_ARCHIVE'];archive=p/'runs'/at['run_ids'][-1]
m=read_json(archive/'metrics.json')
if not m.get('complete') or not m.get('all_files_hash_verified_and_fsynced_locally'):raise ValueError('Full immutable source archive required')
source=p/'runs'/m['source_run_id'];point=read_json(archive/'archive/checkpoint-commits/index.json')['commits'][-1]
c={'job_kind':'compact_audit','audit_variant':'tr07_failed_training_analysis','project_path':str(p),'hypothesis_id':identity,
   'workers':1,'maximum_attempts':1,'source_run_id':source.name,'archive_run_id':archive.name,
   'archive_receipts_sha256':sha256(archive/'file-receipts.json'),'published_checkpoint_sha256':point['checkpoint']['sha256'],
   'expected_cursor':point['cursor'],'parent_model_sha256':'959b220daf6777f45ad5d6aa14c35d3274bf3958ed502c7551679453e5f4aaea',
   'original_training_run_ids':s['research_stage']['hypotheses']['TR07']['run_ids'],
   'primary_change':'Read-only full source archive hashes, complete BO3 actor isolation and CPU RNG, full127model/97optimizer and actual committed versus hot state; no training or strength selection.',
   'success_criteria':'Identify incomplete32768target after2originalfailedattempts, preserve all fees/stops/data. No third or renamedTR07, promotion or validstreak change.'}
cp=p/'configs/tr07-failure-analysis.json';atomic_json(cp,c)
pr=p/'research/autonomy/preregistrations'/f'{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'allowed_job_kinds':['compact_audit'],'maximum_attempts':1,'requested_wall_seconds_max':180,
    'config_hashes':[canonical_hash(c)],'no_training_or_source_modification':True})
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
at.update(status='completed',completed_at=utcnow(),result_evidence=ev(archive/'metrics.json'))
validate_stage_job(p,c,read_json(p/'research/autonomy/policy.json'),s,False,False)
s.update(updated_at=utcnow(),current_phase='TR07_FULL_LOCAL_FORENSICS_REGISTERED',
    next_action='Run180s readonly localCPU complete forensic pass. CloseinvalidTR07 with attempts0, fees retained, validstreak3. Only then preregister distinctTR08actorLR3e-6 from originalH002.')
atomic_json(sp,s);print({'config':str(cp),'seconds_max':180,'GPU_or_PPO':False})
