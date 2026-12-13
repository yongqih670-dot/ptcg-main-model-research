"""Register a bounded CPU audit only after terminal archive completion."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.volume_scope import AUTH
from ptcg_lab.volume_interrupted_audit import SOURCE

root=Path(__file__).resolve().parents[1];start=time.perf_counter()
sp=root/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not (root/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(root,s)
archive_ids=s['research_stage']['engineering_tasks']['TR12_TERMINAL_ARCHIVE_001']['run_ids']
assert len(archive_ids)==1;archive=root/'runs'/archive_ids[0]
assert read_json(archive/'metrics.json')['complete']
source=root/'runs'/SOURCE
paths=[source/'remote-terminal.json',source/'attempts.json',source/'config.json',source/'remote-training-manifest.json',
    archive/'metrics.json',archive/'file-receipts.json',root/'configs/training/tr12_volume_320768.json',
    root/'research/autonomy/activations/TR12-volume-320768-20261028/TR12_PROTOCOL.json']
name='TR12_INTERRUPTED_FULL_STATE_001'
assert name not in s['research_stage']['engineering_tasks']
cfg={'project_path':str(root),'job_kind':'compact_audit','audit_variant':'volume_interrupted_full_state',
    'hypothesis_id':name,'budget_hypothesis_id':'TR12','forward_phase':'TR12','TR12_authorization':AUTH,
    'workers':1,'maximum_attempts':1,'engineering_only':True,'no_training_updates':True,'model_selection_forbidden':True,
    'source_run_id':SOURCE,'terminal_archive_run_id':archive.name,'input_evidence':{p.relative_to(root).as_posix():sha256(p) for p in paths},
    'primary_change':'Fill only missing durable ACKs, then cold-restore both committed checkpoints and complete post-checkpoint tail using production journal semantics.',
    'success_criteria':'Full original hashes, 127 model tensors, 97 optimizer states, all RNG payloads, retained opponent state and104 untrained decisions preserved; unfinished472 excluded; no optimizer step or scientific reset.'}
cp=root/'configs/TR12/interrupted-full-state-001.json';pp=root/f'research/autonomy/preregistrations/{name}.json'
assert not cp.exists() and not pp.exists();atomic_json(cp,cfg)
atomic_json(pp,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'maximum_attempts':1,'requested_wall_seconds_max':1800,'allowed_job_kinds':['compact_audit'],'config_hashes':[canonical_hash(cfg)]})
s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pp.relative_to(root).as_posix(),'preregistration_sha256':sha256(pp)}
validate_stage_job(root,cfg,read_json(root/'research/autonomy/policy.json'),s,False,False)
elapsed=time.perf_counter()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':name+'_REGISTRATION','budget_hypothesis_id':'TR12','CPU_seconds':elapsed})
s['updated_at']=utcnow();atomic_json(sp,s)
print({'config':cp.relative_to(root).as_posix(),'archive_run':archive.name,'training':False})
