"""Bind a CPU-only real-server delayed-ACK check and exact old replica plan."""
import base64,copy,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.server_trial import remote_source_files
from ptcg_lab.resource_profile import bind_manifest
from ptcg_lab.stage_control import validate_stage_job,validate_activation
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.terminal_cache_plans import validate_local_plans

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp);policy=read_json(p/'research/autonomy/policy.json')
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_activation(p,policy,s);validate_no_unreconciled_remote(p,s)
h=s['research_stage']['hypotheses']['TR08']
if h.get('status')!='invalid' or h.get('remaining_original_training_attempts')!=0:raise ValueError('Original TR08 must stay closed')
identity='POST_TR08_ACK_LAG_BARRIER_ACCEPTANCE'
if identity in s['research_stage']['engineering_tasks']:raise ValueError('Existing engineering scope must be recovered')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
plans=[]
archives=['20261026T104756Z_tr08-first-terminal-full-archive_c60e40','20261026T121813Z_tr08-second-full-cold-archive_8e1e0a']
for rid,aid in zip(h['run_ids'],archives):
    source=p/'runs'/rid;archive=p/'runs'/aid;lease=read_json(source/'remote-job.json')
    spec={'run_id':rid,'manifest_sha256':sha256(source/'remote-training-manifest.json'),'identity':lease['identity'],'lease_epoch':lease['lease_epoch']}
    terminal=read_json(source/'remote-terminal.json')
    if terminal.get('terminal_proof_kind')=='exact_invocation_systemd_journal':spec['journal_terminal_proof']=terminal['journal_terminal_proof']
    else:
        supplement=read_json(source/'remote-terminal-failed-exit-journal.json')
        spec.update(journal_failed_exit_proof=supplement['journal_terminal_proof'],prior_terminal_properties=terminal['service_properties'])
    objects=[]
    for row in read_json(archive/'file-receipts.json'):
        name=row['path'];allowed=name=='checkpoint.pt' or name.startswith(('rollouts/','league/','checkpoint-commits/objects/')) and name.endswith('.pt')
        if allowed:objects.append({k:row[k] for k in ['path','sha256','bytes','file_identity']})
    plans.append({'source':spec,'objects':objects,'durable_local_archive':{'run_id':aid,'receipts_sha256':sha256(archive/'file-receipts.json')}})
validate_local_plans(p,plans,set(h['run_ids']))
c=copy.deepcopy(read_json(p/'configs/tr04-live-archive.json'))
for name in ['live_archive_repair_parent_run_ids','prior_live_archive_seconds']:c.pop(name,None)
c.update(hypothesis_id=identity,ack_lag_barrier_check=True,terminal_cache_retirement=plans,
    server_resource_profile=read_json(p/'configs/tr08-original-second-server.json')['server_resource_profile'],
    primary_change='CPU-only actual delayedACK productionbarrier: both recoverypoints pin a real official BO3, wait durablegzipACK, rotate twice, retire only ownreplica, full127tensor97optimizer payload and RNGunchanged. ExactsmallJSONbyte declaration validated; project10GiB/free20GiB/file128MiB/64MiBcontrolmargin/4MiBps unchanged.',
    success_criteria='Actual>=15s withheldACK, corrupt/lost/replayed/stale/conflicting ACK rejected or replayedcorrectly, bothpinprotectionthenretirement, zeroPPO/newsamples/GPU. Only fully coldarchived closedTR08 tensors retire inprelude; protectedTR04full31history untouched. No newscientificattempt.')
for item in c.get('local_archive_sources',[]):
    if sha256(p/item['path'])!=item['sha256']:raise ValueError('Original fixture cached fullpayload changed')
manifest={'schema_version':1,'mode':'live_archive_check','files':[],'file_map':[],
    'existing_restore_source':c['existing_restore_source'],'engineering_only':True,'model_selection_forbidden':True,
    'archive_fixture':c['archive_fixture'],'online_archive_enabled':True,'archive_storage_codec':'gzip',
    'ack_lag_barrier_check':True,'no_training_updates':True,'reserved_future_bytes':16*2**20,
    'post_retirement_forecast_bytes':384*2**20,'terminal_cache_retirement':plans}
manifest=bind_manifest(p,c,manifest);files=remote_source_files(p)
files.update({n:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for n in ['training_check.py','training_worker.py']})
payload={n:{'base64':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest()} for n,data in files.items()}
raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+2048
if frame>=1024**2:raise ValueError('Exact source/plan frame exceeds1MiB before reservation')
sources={f.relative_to(p).as_posix():sha256(f) for f in (p/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
sources['scripts/run_experiment.py']=sha256(p/'scripts/run_experiment.py')
review={'at':utcnow(),'authorization_sha256':s['shared_server_safety']['staged_authorization']['sha256'],
    'actual_environment_evidence':s['hybrid_execution']['remote_environment_evidence'],
    'actual_cuda_restore_evidence':s['hybrid_execution']['original_TR04_CUDA_restore_evidence'],
    'actual_TR08_failure_analysis':ev(p/'runs/20261026T123134Z_tr08-full-cold-postmortem_ac7d6f/analysis.json'),
    'sources':sources,'role':'real_CPU_ACK_lag_reference_barrier_no_learning','local_focused_checks_passed':49,
    'actual_server_evidence_required':True,'requested_wall_seconds_max':900,'initialize_frame_upper_bytes':frame,
    'exact_terminal_replica_plan_files':sum(len(x['objects']) for x in plans),
    'exact_terminal_replica_logical_bytes':sum(r['bytes'] for x in plans for r in x['objects']),
    'all_full_cold_original_bytes_verified_locally_before_any_remote_retirement':True,
    'staged_precleanup_bytes':16*2**20,'postcleanup_forecast_bytes':384*2**20,
    'exact_JSON_byte_forecast_keeps_all_file_workspace_disk_rate_fsync_guards':True,
    'no_old_scientific_attempt_or_stop_decision_renewed':True}
rp=p/'research/autonomy/engineering/post-TR08-ACK-barrier-route-20261026.json';atomic_json(rp,review)
s['shared_server_safety']['live_archive_entrypoint_review']=ev(rp)
cp=p/'configs/post-tr08-ack-barrier-check.json';atomic_json(cp,c);pr=p/f'research/autonomy/preregistrations/{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['remote_training_check'],'requested_wall_seconds_max':900,
    'config_hashes':[canonical_hash(c)],'all_old_costs_attempts_rawruns_and_stops_preserved':True,'no_PPO_or_new_samples':True})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(p,c,policy,s,False,False);validate_shared_server_job(p,c,s)
event='post-TR08-ACK-barrier-software-and-cold-plan-preparation-20261026'
if not any(x.get('event')==event for x in s.get('engineering_events',[])):
    s['budget_used']['cpu_job_wall_hours']+=60/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':event,'seconds_conservative':60,'evidence':ev(rp),'scientific_raw_runs_added':0})
s.update(updated_at=utcnow(),current_phase='POST_TR08_ACK_BARRIER_ACTUAL_CPU_ACCEPTANCE_REGISTERED',
    next_action='Runone900s controlledCPU2/RAM32/GPUhidden actualbarrier check. ExactclosedTR08PTreplicas retire onlyafterfullcoldproof; protectedTR04sourceuntouched. Actual>=15sACKdelay andtwo-pointrotation required; no newtraining until realacceptance.')
atomic_json(sp,s);print({'config':str(cp),'frame_bytes':frame,'terminal_replica_files':review['exact_terminal_replica_plan_files'],'terminal_replica_logical_GiB':review['exact_terminal_replica_logical_bytes']/2**30,'GPU':0,'seconds_max':900})
