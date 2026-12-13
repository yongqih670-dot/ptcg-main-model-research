"""One bounded repair after the zero-data local pacer configuration failure."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,s)
old=root/'runs/20261025T201412Z_local-install-cache-retirement_facdf5';attempts=read_json(old/'attempts.json')
if len(attempts)!=1 or attempts[0]['status']!='failed' or (old/'retirement-intent.json').exists() or (old/'verified-retirement-manifest.json').exists():
    raise ValueError('Only the recorded zero-data startup failure admits this repair')
if 'Control I/O rate exceeds conservative allowance' not in (old/'stderr-01.log').read_text():raise ValueError('Different failure needs its own review')
identity='LOCAL_REDUNDANT_INSTALL_CACHE_RETIREMENT_REPAIR1'
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Repair already registered')
config=read_json(old/'config.json');config.update(hypothesis_id=identity,prior_retirement_run_ids=[old.name],
    prior_retirement_seconds=attempts[0]['seconds'],local_read_pacing_bytes_per_second=16*2**20,
    repair_reason='Replace mistaken32MiB use of server4MiB BytePacer with a separate Windows-only16MiB local read pacer; preserve server limiter and zero-data failedrun, no scope renewal.')
cp=root/'configs/local-redundant-install-cache-retirement-repair1.json';atomic_json(cp,config)
pr=root/'research/autonomy/preregistrations'/f'{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['local_cache_retirement'],'maximum_attempts':1,'config_hashes':[canonical_hash(config)],
    'maximum_total_linked_wall_seconds':900,'prior_seconds_preserved':attempts[0]['seconds'],'requested_wall_seconds_max':899,
    'old_failed_task_preserved':'LOCAL_REDUNDANT_INSTALL_CACHE_RETIREMENT','original_cache_scope_and_all_verification_unchanged':True,
    'test_log_sha256':sha256(root/'research/autonomy/engineering/local-cache-retirement-tests-20261026.log')})
s['research_stage']['engineering_tasks']['LOCAL_REDUNDANT_INSTALL_CACHE_RETIREMENT'].update(status='failed',
    terminal_failure={'path':(old/'attempts.json').relative_to(root).as_posix(),'sha256':sha256(old/'attempts.json')})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),s,False,False)
s.update(updated_at=utcnow(),current_phase='LOCAL_INSTALL_CACHE_PACER_REPAIR_REGISTERED')
atomic_json(sp,s)
print({'config':str(cp),'old_seconds_preserved':attempts[0]['seconds'],'remaining_wall_cap':899,'server_IO_guard_unchanged':True,'no_cache_files_deleted_yet':True})
