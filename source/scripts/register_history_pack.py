"""Register one bounded local lossless transport check of full TR04 history."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.stage_control import validate_stage_job

root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json';state=read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current job before registering another')
identity='TR04_LOSSLESS_COMPLETE_HISTORY_PACK'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('History pack task already registered; restore existing state')
origin=root/'runs/20261023T182702Z_tr04-ppo-lambda99_f9bdaf'
if sha256(origin/'checkpoint.pt')!='34f2a4db2602ccf041ba274c44c286af689aff362bfb79780709af1acddef1f4':raise ValueError('Original TR04 checkpoint changed')
if sha256(origin/'league.json')!='3a830a95257d1472bcd161486fe5354b40a446320b2985f013a0dc698c124d7f':raise ValueError('Original complete TR04 history manifest changed')
config={'job_kind':'compact_audit','audit_variant':'lossless_history_pack','project_path':str(root),
    'hypothesis_id':identity,'origin_run_id':origin.name,'league_manifest_sha256':sha256(origin/'league.json'),
    'expected_history_members':31,'workers':1,'maximum_attempts':1,'engineering_only':True,'model_selection_forbidden':True,
    'primary_change':'Lossless XOR of adjacent serialized immutable history files with zlib-level1; all31 original members kept',
    'success_criteria':'Every reconstructed file matches its existing original full SHA256; actual compression measured; no raw originals modified, no model evaluation or training'}
config_path=root/'configs/tr04-lossless-complete-history.json';atomic_json(config_path,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['compact_audit'],'maximum_attempts':1,'requested_wall_seconds_max':300,
    'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'success_criteria':config['success_criteria'],'does_not_reset_TR04_attempt_or_time':True}
path=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(path,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':path.relative_to(root).as_posix(),'preregistration_sha256':sha256(path)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
state['updated_at']=utcnow();atomic_json(state_path,state)
print({'config':str(config_path),'wall_seconds_max':300,'history_members':31,'local_metadata_only_no_PPO':True})
