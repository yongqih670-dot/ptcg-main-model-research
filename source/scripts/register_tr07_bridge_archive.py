"""Preserve complete obsolete engineering fixtures before exact cache retirement."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect the actual active run first')
validate_no_unreconciled_remote(p,state)
identity='TR07_BRIDGE_ENGINEERING_FIXTURE_ARCHIVE'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Existing bridge archive scope must be recovered, never reset')
source=p/'runs/20261025T195918Z_post-tr05-journal-io-acceptance_b09c17'
base=read_json(source/'config.json');terminal=source/'remote-terminal.json'
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file']}
config.update(job_kind='server_artifact_archive',hypothesis_id=identity,source_run_id=source.name,
    server_read_only=True,workers=1,maximum_attempts=1,archive_source_sha256=sha256(p/'ptcg_lab/server_archive.py'),
    source_terminal_evidence=ev(terminal),lossless_wire_compression=True,
    required_hashes={'training-manifest.raw.json':sha256(source/'remote-training-manifest.json')},
    primary_change='Full read-only archive of obsolete CPU engineering serialization fixtures; no PPO, sampling, cleanup or scientific attempt.',
    success_criteria='All own terminal outputs retained with complete raw SHA and fsync before any later single-file cache retirement.')
cp=p/'configs/tr07-bridge-fixture-archive.json';atomic_json(cp,config)
pr=p/'research/autonomy/preregistrations'/f'{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'allowed_job_kinds':['server_artifact_archive'],'maximum_attempts':1,'requested_wall_seconds_max':900,
    'config_hashes':[canonical_hash(config)],'no_new_scientific_training_attempt':True})
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(p,config,read_json(p/'research/autonomy/policy.json'),state,False,False)
validate_shared_server_job(p,config,state)
state.update(updated_at=utcnow(),current_phase='TR07_BRIDGE_FIXTURE_ARCHIVE_REGISTERED',
    next_action='Run controlled900s read-only b09c17 engineering fixture archive, then exact server CPU sampler acceptance; no new scientific attempt yet.')
atomic_json(sp,state)
print({'config':str(cp),'seconds_max':900,'source':source.name,'research_raw_added':0})
