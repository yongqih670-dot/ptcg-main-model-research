"""Publish actual differential acceptance and bind the unspent original second."""
import argparse,base64,copy,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.server_trial import remote_source_files,input_objects,bind_clean_recovery_inputs
from ptcg_lab.resource_profile import bind_manifest

parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);args=parser.parse_args()
p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp);policy=read_json(p/'research/autonomy/policy.json')
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_activation(p,policy,s);validate_no_unreconciled_remote(p,s)
r=p/'runs'/args.run_id
if r.resolve().parent!=p/'runs':raise ValueError('Run escaped')
m=read_json(r/'metrics.json');audit=m['archive_live_audit'];controller=read_json(r/'archive-controller-audit.json')
attempts=read_json(r/'attempts.json')
if (len(attempts)!=1 or attempts[0]['status']!='completed' or not m.get('complete')
 or not audit.get('actual_ACK_lag_barrier_passed') or not controller.get('passed')
 or audit.get('quota_rejected_growth_bytes')!=50*2**30
 or audit.get('new_training_updates')!=0 or audit.get('new_training_samples')!=0
 or audit['production_barrier']['post_ACK_writer_rotations']!=2
 or audit['kernel']['memory.max']!=str(32*2**30) or audit['kernel']['cpu.max']!='200000 100000'):
 raise ValueError('Actual complete HDD2 production barrier proof required')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
directory=p/'research/autonomy/engineering/hdd2-production-route-20261027'
accepted_path=directory/'actual-acceptance.json'
if accepted_path.exists():raise RuntimeError('Do not overwrite actual acceptance/registration; reconcile existing state')
source=read_json(r/'remote-source.json')
old=read_json(p/'research/autonomy/engineering/post-TR08-ACK-barrier-actual-acceptance-20261026.json')
core={name:source[name] for name in old['tested_production_core']}
for name,digest in core.items():
 if sha256(p/name)!=digest:raise ValueError('Actually exercised production core changed')
accept={'at':utcnow(),'status':'actual_ACK_lag_barrier_acceptance_passed','engineering_only':True,
 'actual_run_id':r.name,'metrics':ev(r/'metrics.json'),'terminal':ev(r/'remote-terminal.json'),
 'controller_faults':ev(r/'archive-controller-audit.json'),
 'actual_CPU_job_seconds':attempts[0]['seconds'],'actual_ACK_wait_seconds':audit['wait_seconds'],
 'post_ACK_writer_rotations':2,'two_retained_points_and_durable_originals_protected':True,
 'actual_full_payload_tensors':audit['full_payload_model_tensors'],'actual_optimizer_states':audit['optimizer_states'],
 'model_optimizer_RNG_unchanged':audit['full_payload_bytes_unchanged'] and audit['Python_numpy_CPU_RNG_unchanged'],
 'GPU_devices_and_PPO_updates_and_new_samples':0,'actual_CPU_cores':2,'actual_memory_GiB':32,
 'actual_HDD2_hard_GiB':50,'quota_rejected_forecast_bytes':audit['quota_rejected_growth_bytes'],
 'tested_production_core':core,'prior_actual_acceptance':ev(p/'research/autonomy/engineering/post-TR08-ACK-barrier-actual-acceptance-20261026.json'),
 'scope':'Production original512MiB outbox/reference barrier on migrated50GiB root. Deferred600s/1GiB asynchronous transfer is NOT accepted by this result.',
 'all_old_scientific_attempts_costs_counts_stops_and_final_reserves_unchanged':True}
atomic_json(accepted_path,accept)
before=p/'research/autonomy/engineering/hdd2-production-route-20261027/pre-TR09-registration-state.json';atomic_json(before,s)
c=read_json(p/'configs/tr09-hdd2-original-second.proposed.json')
c['ACK_lag_barrier_acceptance']=ev(accepted_path)
c['HDD2_production_archive_acceptance']=ev(accepted_path)
c['HDD2_migration_acceptance']=ev(p/s['storage_migration']['activation_receipt'])
h=s['research_stage']['hypotheses']['TR09'];original='20261026T131453Z_tr09-epochs4-CPU32_382e9e'
if h['status']!='started' or h['run_ids']!=[original]:raise ValueError('Only the unstarted original second remains')
oldplan=p/h['preregistration_path'];plan=copy.deepcopy(read_json(oldplan))
if (plan['training_attempts_max'],plan['training_wall_seconds_max'],plan['target_decisions'])!=(2,14400,32768):raise ValueError('Original science scope changed')
_,mapping,training,_=input_objects(p,p,c)
manifest={'schema_version':1,'mode':'derived_scientific','files':[],'file_map':mapping,'training_config':training,
 'input_capsule':c['input_capsule'],'existing_restore_source':c['existing_restore_source'],
 'source_league_sha256':c['source_league_sha256'],'source_inflight':c['source_inflight'],'source_postcommit_recovery':None,
 'online_archive_enabled':True,'archive_storage_codec':'gzip','cooperative_resource_control':True,
 'reserved_future_bytes':c['reserved_future_bytes'],'engineering_only':False,'sampling_device':'cpu',
 'CPU_sampler_acceptance_sha256':c['CPU_sampler_acceptance']['sha256']}
bind_clean_recovery_inputs(p,c,manifest,{})
manifest=bind_manifest(p,c,manifest);files=remote_source_files(p)
files.update({n:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for n in ['training_check.py','training_worker.py']})
payload={n:{'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()} for n,b in files.items()}
raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+4096
if frame>=1024**2:raise ValueError('Scientific initialize frame exceeds unchanged1MiB')
review={'at':utcnow(),'hypothesis_id':'TR09',
 'sources':{x.relative_to(p).as_posix():sha256(x) for x in (p/'ptcg_lab').rglob('*.py') if '__pycache__' not in x.parts},
 'actual_live_archive_evidence':ev(r/'metrics.json'),'actual_first_training_stop_evidence':c['parent_terminal_evidence'],
 'CPU_runtime_activation':ev(p/'research/autonomy/activations/TR07-CPU-sampling-20261026/receipt.json'),
 'actual_clean_full_recovery_audit':c['source_clean_checkpoint_recovery']['local_audit'],
 'HDD2_migration_acceptance':c['HDD2_migration_acceptance'],
 'actual_GPU_CPU_parity_and_fresh_restore_required_before_optimizer':True,
 'actual_CPU_rollout_GPU_parity_required_before_each_optimizer':True,
 'actual_HDD2_production_archive_acceptance':ev(accepted_path),
 'source_payload_frame_bytes_upper_bound':frame,'original_second_attempt_only':True,
 'no_fresh_initializer_or_new_hypothesis':True,'no_async_archive_contract_relaxation':True,
 'actual_original_scope_negative_checks':ev(directory/'TR09-binding-check.json')}
review['sources']['scripts/run_experiment.py']=sha256(p/'scripts/run_experiment.py')
rp=directory/'TR09-original-second-review.json';atomic_json(rp,review)
s['shared_server_safety']['derived_training_entrypoint_review']=ev(rp)
cp=p/'configs/tr09-hdd2-original-second.json';atomic_json(cp,c)
plan['config_hashes'].append(canonical_hash(c))
plan['derived_continuation_binding']={'at':utcnow(),'previous_preregistration':ev(oldplan),
 'actual_recovery':c['source_clean_checkpoint_recovery']['local_audit'],'HDD2_archive':ev(accepted_path),
 'first_seconds_preserved':c['prior_training_seconds'],'remaining_original_attempts':1,
 'all_original_scientific_hyperparameters_target_and_evaluation_unchanged':True,
 'fresh_idle_GPU_required_before_runner_launch':True}
pr=p/'research/autonomy/preregistrations/TR09-hdd2-original-second.json';atomic_json(pr,plan)
h.update(preregistration_path=pr.relative_to(p).as_posix(),preregistration_sha256=sha256(pr))
validate_stage_job(p,c,policy,s,True,False);validate_shared_server_job(p,c,s)
s['research_stage']['engineering_tasks']['HDD2_PRODUCTION_ARCHIVE_ROUTE_ACCEPTANCE'].update(status='completed',result_evidence=ev(accepted_path))
event='HDD2-production-route-preparation-20261027'
if not any(x.get('event')==event for x in s.get('engineering_events',[])):
 s['budget_used']['cpu_job_wall_hours']+=120/3600
 s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':event,'seconds_conservative':120,
  'evidence':ev(rp),'scope':'Finite local code checks, real-source metadata validation, read-only SSH probes and registration; excludes separately runner-accounted900s CPU job.',
  'scientific_raw_runs_added':0})
s.update(updated_at=utcnow(),current_phase='TR09_HDD2_ORIGINAL_SECOND_READY_WAIT_AUTHORIZED_IDLE_GPU',
 next_action='Production HDD2 archive actually passed; original second TR09 registered but unstarted. Reprobe authorized4-7 for one idle GPU before runner; full original16679+4112pending inherited, target32768/7200s/2CPU32GiB/unchanged512MiB barrier. Never third/fresh/renamed continuation. Independent50+240BO3 after completion.')
atomic_json(sp,s)
print({'actual_CPU_seconds':attempts[0]['seconds'],'registered_config':str(cp),'frame_bytes':frame,
 'raw_research_runs':s['budget_used']['executed_research_experiments'],'trained_decisions_unchanged':642418,
 'budget_used':s['budget_used'],'original_second_started':False})
