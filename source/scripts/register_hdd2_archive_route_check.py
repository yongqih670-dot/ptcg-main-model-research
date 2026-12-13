"""One bounded CPU-only check of the relocated production archive route."""
import base64,copy,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.server_trial import remote_source_files
from ptcg_lab.resource_profile import bind_manifest
from ptcg_lab.storage_profile import OLD,NEW,PROJECT,validate

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp);policy=read_json(p/'research/autonomy/policy.json')
identity='HDD2_PRODUCTION_ARCHIVE_ROUTE_ACCEPTANCE'
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Existing bounded check must be reconciled, not recreated')
validate_activation(p,policy,s);validate_no_unreconciled_remote(p,s)
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
directory=p/'research/autonomy/engineering/hdd2-production-route-20261027'
directory.mkdir(exist_ok=False)
atomic_json(directory/'before-state.json',s)
probe=read_json(p/'research/autonomy/engineering/latest-gpu-probe-reference.json')
observed=read_json(p/probe['path'])
if observed['project_units'] or observed['canonical_root']!=NEW:raise ValueError('Current read-only observation is not quiescent HDD2')
authority=read_json(p/s['storage_migration']['authority']['path'])
profile={'schema':'ptcg_HDD2_storage_v1','project_id':PROJECT,'root':NEW,'hard_max_bytes':50*2**30,
 'warning_bytes':40*2**30,'free_reserve_bytes':20*2**30,'retained_roots':[OLD],'authority':authority,
 'authority_canonical_sha256':hashlib.sha256(json.dumps(authority,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
validate(profile,NEW)
c=copy.deepcopy(read_json(p/'configs/post-tr08-ack-barrier-check.json'))
c.update(hypothesis_id=identity,server_project_root=NEW,storage_profile=profile,
 terminal_cache_retirement=[],hdd2_no_retirement_acceptance=True,
 HDD2_migration_acceptance=ev(p/s['storage_migration']['activation_receipt']),
 primary_change='Actual relocated production archive route: current owned HDD2/50GiB profile, original delayed ACK/two-point reference protection, no old cache cleanup and no new samples or PPO.',
 success_criteria='One <=900CPU-second job: 15s withheld ACK, corruption/loss/conflict rejection, two-point protection and retirement only of its own archived fixture, full original model/optimizer/RNG bytes unchanged, actual kernel2CPU32GiB/50GiB forecast refusal/terminal proof.')
manifest={'schema_version':1,'mode':'live_archive_check','files':[],'file_map':[],
 'existing_restore_source':c['existing_restore_source'],'engineering_only':True,'model_selection_forbidden':True,
 'archive_fixture':c['archive_fixture'],'online_archive_enabled':True,'archive_storage_codec':'gzip',
 'ack_lag_barrier_check':True,'no_training_updates':True,'reserved_future_bytes':16*2**20,
 'post_retirement_forecast_bytes':384*2**20,'terminal_cache_retirement':[]}
manifest=bind_manifest(p,c,manifest);files=remote_source_files(p)
files.update({n:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for n in ['training_check.py','training_worker.py']})
payload={n:{'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()} for n,b in files.items()}
raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+4096
if frame>=1024**2:raise ValueError('Initialize frame exceeds unchanged1MiB limit')
oldreview=read_json(p/s['shared_server_safety']['live_archive_entrypoint_review']['path'])
review={k:oldreview[k] for k in ['authorization_sha256','actual_environment_evidence','actual_cuda_restore_evidence','actual_TR08_failure_analysis']}
review.update(at=utcnow(),sources={x.relative_to(p).as_posix():sha256(x) for x in (p/'ptcg_lab').rglob('*.py') if '__pycache__' not in x.parts},
 prior_review=s['shared_server_safety']['live_archive_entrypoint_review'],
 HDD2_migration_acceptance=c['HDD2_migration_acceptance'],requested_wall_seconds_max=900,
 initialize_frame_upper_bytes=frame,role='relocated_production_ACK_barrier_actual_CPU_check',
 no_old_cache_cleanup=True,no_PPO_or_new_samples=True,
 scope='Only current path/storage/profile/endpoint and ACK barrier differential; original full actor/CUDA restore evidence reused without claiming changed route already passed.',
 changes_reviewed=['archive_barrier_check: reject actual authorized cap instead of old10GiB',
 'shared_server_safety: no-retirement only with complete hash-bound HDD2 activation',
 'scientific_resume: exact proved original wrapper-failure payload metrics fallback, no history overwrite',
 'server_trial_agent/ssh_stream/server_workspace/systemd: migrated root and50GiB profile already actually verified; production endpoint checked here'])
review['sources']['scripts/run_experiment.py']=sha256(p/'scripts/run_experiment.py')
rp=directory/'review.json';atomic_json(rp,review);s['shared_server_safety']['live_archive_entrypoint_review']=ev(rp)
cp=p/'configs/hdd2-production-archive-route.json';atomic_json(cp,c)
pr=p/f'research/autonomy/preregistrations/{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
 'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['remote_training_check'],
 'requested_wall_seconds_max':900,'config_hashes':[canonical_hash(c)],
 'no_new_scientific_attempt_or_training':True,'all_original_counters_and_caps_preserved':True})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
 'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(p,c,policy,s,False,False);validate_shared_server_job(p,c,s)
for field,value in [('hdd2_no_retirement_acceptance',False),('server_project_root',OLD),('no_training_updates',False)]:
 bad=copy.deepcopy(c);bad[field]=value
 try:validate_shared_server_job(p,bad,s)
 except (RuntimeError,ValueError):pass
 else:raise AssertionError('Negative gate accepted '+field)
s.update(updated_at=utcnow(),current_phase='HDD2_PRODUCTION_ARCHIVE_ROUTE_CHECK_REGISTERED',
 next_action='One bounded CPU-only actual production archive route check. No idle authorized GPU at latest observation; do not spend original TR09 second until full route ready and fresh idle check passes.')
atomic_json(sp,s)
print({'config':str(cp),'frame_bytes':frame,'CPU_seconds_max':900,'GPU':0,'PPO':0,'retirement_plans':0})
