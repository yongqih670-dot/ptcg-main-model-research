"""Register entropy-only PPO from original H002, preserving all old stops."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.fresh_experiment import validate_single_change
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job,validate_activation
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.server_trial import fresh_manifest,remote_source_files
from ptcg_lab.server_boundary_audit import ssh_command
from scripts.run_experiment import artifact_gib

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);policy=read_json(root/'research/autonomy/policy.json')
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current heavy job first')
validate_no_unreconciled_remote(root,s);validate_activation(root,policy,s)
if 'TR06' in s['research_stage']['hypotheses']:raise RuntimeError('Use existing TR06 contract; do not register twice')
for old in ['TR04','TR05']:
    row=s['research_stage']['hypotheses'][old]
    if row['status']!='invalid' or row['remaining_original_training_attempts']!=0:raise RuntimeError('Old exhausted hypotheses must remain closed')
used=artifact_gib()
if used+1.5+1>60:raise RuntimeError('Need1.5GiB regular growth and1GiB protected future artifact margin')
ref=root/'runs/20261023T144339Z_tr02-ppo-lr1e5_9a0e14/config.json';reference=read_json(ref);training=copy.deepcopy(reference)
training.update(hypothesis_id='TR06',primary_change='Entropy coefficient0.001 instead of matchedTR02 0.01; original fullH002,32768decisions,LR,reward,deck,league and all other learning settings identical.',
    success_criteria='Independent completeBO3 screening and conditional confirmation show supported gain under unchanged gates; training reward alone is insufficient.')
training['ppo']['entropy_coefficient']=.001;validate_single_change(training,reference)
base=read_json(root/'configs/tr05-fresh-server.json')
config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','input_capsule',
    'audit_config_template','audit_config_template_sha256','protected_actor_source_manifest_path','protected_actor_source_manifest_sha256']}
probe_ref=read_json(root/'research/autonomy/engineering/latest-gpu-probe-reference.json');probe=read_json(root/probe_ref['path']);selected=probe.get('selected')
if not selected:raise RuntimeError('No authorized idle GPU; no scientific run reserved')

# Second-attempt tensor replicas have a complete immutable RAW local archive.
source=root/'runs/20261025T182519Z_tr05-original-second-attempt_e484cb';archive=root/'runs/20261025T192352Z_tr05-failure-archive_c69021'
metrics=read_json(archive/'metrics.json')
if not metrics.get('complete') or not metrics.get('all_files_hash_verified_and_fsynced_locally'):raise ValueError('Full raw archive is required')
lease=read_json(source/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
objects=[]
for row in read_json(archive/'file-receipts.json'):
    name=row['path']
    if not (name=='checkpoint.pt' or name.startswith(('rollouts/','league/','checkpoint-commits/objects/')) and name.endswith('.pt')):continue
    path=archive/'archive'/name
    if path.stat().st_size!=row['bytes'] or sha256(path)!=row['sha256']:raise ValueError('Durable raw terminal archive changed')
    objects.append({k:row[k] for k in ['path','bytes','sha256','file_identity']})
plans=[{'source':{'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
    'identity':lease['identity'],'lease_epoch':lease['lease_epoch']},'objects':objects,
    'durable_local_archive':{'run_id':archive.name,'receipts_sha256':sha256(archive/'file-receipts.json'),'metrics_sha256':sha256(archive/'metrics.json')}}]

# Retire the first attempt's remaining aliases only if their exact raw bytes
# reconstruct from durable local compressed ACKs. This also releases hardlinks.
first=root/'runs/20261025T174630Z_tr05-value-head-only_0d9af6';fl=read_json(first/'remote-job.json')
validate_no_unreconciled_remote(root,{'remote_job':fl});acks={}
for path in (first/'online-archive'/first.name/'acks').glob('*.json'):
    ack=read_json(path);name=ack['object']
    if name=='checkpoint.pt' or name.startswith(('rollouts/','league/','checkpoint-commits/objects/')) and name.endswith('.pt'):
        verify_archive(first/'online-archive',ack);acks[name]=ack
spec={'run_id':first.name,'manifest_sha256':sha256(first/'remote-training-manifest.json'),'identity':fl['identity'],'lease_epoch':fl['lease_epoch']}
code='P='+repr(spec)+'\nNAMES='+repr(sorted(acks))+r'''
import pathlib,os,json,hashlib,sys
root=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3');job=root/'jobs'/P['run_id']
for p in [root,root/'jobs',job,job/'control']:
 if p.is_symlink() or p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Unowned or linked source')
sys.path.insert(0,str(job/'control'))
from ptcg_lab.retained_source import resolve
from ptcg_lab.server_workspace import inside
resolve(root,'00000000-0000-0000-0000-4000ec5b6d9f',P)
rows=[]
for name in NAMES:
 p=inside(root,job/name)
 if not p.exists():continue
 st=p.stat();rows.append({'path':name,'file_identity':[st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns],'links':st.st_nlink})
print(json.dumps(rows))
'''
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=35)
if result.returncode:raise RuntimeError('Read-only archived alias inventory failed: '+result.stderr[-400:])
rows=json.loads(result.stdout);first_objects=[]
for row in rows:
    ack=acks[row['path']]
    if row['file_identity'][2]!=ack['bytes']:raise ValueError('Retained alias size changed')
    first_objects.append({'path':row['path'],'bytes':ack['bytes'],'sha256':ack['sha256'],'file_identity':row['file_identity']})
plans.append({'source':spec,'objects':first_objects,'durable_local_archive':{'run_id':first.name,'storage':'full raw reconstruction verified from original durable gzip ACKs','all_original_ACKs_and_bytes_remain':True}})

tp=root/'configs/training/tr06_ppo.json';atomic_json(tp,training)
config.update(job_kind='remote_train_ppo',check_variant='fresh_scientific',hypothesis_id='TR06',workers=1,maximum_attempts=1,
    training_attempt_index=1,hypothesis_max_training_attempts=2,training_wall_seconds=7200,engineering_only=False,
    model_selection_forbidden=False,training_config_template=tp.relative_to(root).as_posix(),training_config_template_sha256=sha256(tp),
    matched_reference_path=ref.relative_to(root).as_posix(),matched_reference_sha256=sha256(ref),
    gpu_index=selected['index'],gpu_uuid=selected['uuid'],authorized_gpu_indices=[4,5,6,7],
    gpu_selection_at_start='one_idle_authorized_card_priority_6_7_4_5_then_fixed_for_attempt',terminal_cache_retirement=plans,
    post_retirement_forecast_bytes=768*2**20,primary_change=training['primary_change'],success_criteria=training['success_criteria'],
    gpu_preflight_evidence={'path':probe_ref['path'],'sha256':sha256(root/probe_ref['path'])})
manifest=fresh_manifest(root,root,config);files=remote_source_files(root)
files.update({n:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for n in ['training_check.py','training_worker.py']})
payload={n:{'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()} for n,b in files.items()}
raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+2048
if frame>=1024**2:raise RuntimeError('Reviewed SSH frame exceeds protocol cap before reserving a research run')
def evidence(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
proposal=root/'research/proposals/transformer_rl_v3/TR06_ENTROPY.json'
atomic_json(proposal,{'at':utcnow(),'hypothesis_id':'TR06','single_primary_variable':'entropy_coefficient0.01 ->0.001',
    'hypothesis':'Less entropy pressure may preserve a useful inherited policy while still allowing PPO improvement; this is unproved until independent BO3 evaluation.',
    'evidence':{'TR01':evidence(root/'research/autonomy/TR01-result.json'),'TR02':evidence(root/'research/autonomy/TR02-result.json'),'TR03':evidence(root/'research/autonomy/TR03-result.json')},
    'alternative_considered':['smaller rollout: changes update cadence and increases checkpoint costs','longer training: already tested TR03 without supported improvement'],
    'selection_reason':'Distinct single-parameter test using an implemented learning path; no extra simulation/representation/gradient-routing implementation. Original H002 only.',
    'causal_limit':'Linux/software migration and independent engine randomness prevent paired causal attribution versus old Windows TR02. Claim only supported fixed-panel improvement if obtained.'})
oldplan=read_json(root/s['research_stage']['hypotheses']['TR02']['preregistration_path']);template=read_json(root/oldplan['evaluation_template_path'])
if sha256(root/oldplan['evaluation_template_path'])!=oldplan['evaluation_template_sha256']:raise ValueError('Development template changed')
template.update(hypothesis_id='TR06',policy_seed=230603,primary_change=training['primary_change'],success_criteria=training['success_criteria'])
et=root/'research/autonomy/preregistrations/TR06-screen-template.json';atomic_json(et,template)
review={'at':utcnow(),'hypothesis_id':'TR06','sources':{p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts},
    'actual_live_archive_evidence':s['hybrid_execution']['live_archive_evidence'],
    'actual_gradient_diagnostic_evidence':evidence(root/'research/autonomy/engineering/post-tr04-gradient-result-20261026.json'),
    'actual_journal_IO_acceptance':s['shared_server_safety']['journal_and_checkpoint_IO_runtime_evidence'],
    'local_targeted_tests_passed':35,'local_test_log':evidence(root/'research/autonomy/engineering/TR06-route-tests-20261026.log'),
    'source_payload_frame_bytes_upper_bound':frame,'terminal_replica_bytes_to_retire':sum(r['bytes'] for p in plans for r in p['objects']),
    'old_TR04_TR05_and_original_scientific_source_unchanged':True,
    'resource_profile':'single authorized idleGPU/CPU2/RAM4GiB/swap0/pids512/ownIO4MiB/s/project10GiB/free20GiB',
    'checkpoint_hash_reuse':'actualaccepted transaction-only fulluniqueSHA and alloriginaltwo-point/ACK/restore protections retained',
    'local_only_modules_excluded_from_remote_source':['linux_probe.py','local_cache_retirement.py','local_cache_finalize.py']}
review['sources']['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py')
review['sources']['ptcg_lab/public_cg/metadata.json']=sha256(root/'ptcg_lab/public_cg/metadata.json')
rp=root/'research/autonomy/engineering/TR06-fresh-training-route-20261026.json';atomic_json(rp,review)
s['shared_server_safety']['fresh_training_entrypoint_review']=evidence(rp)
cp=root/'configs/tr06-fresh-server.json';atomic_json(cp,config)
pr=root/'research/autonomy/preregistrations/TR06.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':'TR06','research':True,'final':False,'diagnostic':False,'max_raw_runs':5,
    'allowed_job_kinds':['remote_train_ppo','evaluation'],'config_hashes':[canonical_hash(config)],
    'single_primary_change':'entropy_coefficient0.01 ->0.001','parent_run':s['release_anchor_run_id'],'parent_model_sha256':training['parent_model_sha256'],
    'target_decisions':32768,'training_attempts_max':2,'training_wall_seconds_max':14400,'training_attempt_seconds_max':7200,
    'hypothesis_compute_hours_max':8,'first_raw_training_run_attempts_max':1,
    'continuation_rule':'At most one exact derived originalsecond attempt, subtract all first time/attempts; never repeat fresh initializer or adopt partialTR04/TR05 weights.',
    'evaluation_template_path':et.relative_to(root).as_posix(),'evaluation_template_sha256':sha256(et),
    'config_binding_amendments':'Only frozen trainedartifact paths/hashes after complete training. 50BO3 reliability; unchanged240BO3 screen; independent800BO3 confirmation only if predeclared CI lower>0.',
    'local_storage_plan_gib':{'current':used,'regular_growth_forecast':1.5,'protected_future_margin':1,'hard_max':60},
    'proposal':evidence(proposal),'no_final_pool_access_or_threshold_change':True,
    'valid_hypothesis_requires_complete_training_and_planned_evaluation':True,'TR04_TR05_remain_invalid':True})
s['research_stage']['hypotheses']['TR06']={'status':'registered','run_ids':[],'diagnostic':False,'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,policy,s,True,False);validate_shared_server_job(root,config,s)
s.update(updated_at=utcnow(),current_phase='TR06_ENTROPY_ONLY_SERVER_REGISTERED',next_action='Run registeredfirst7200s singleGPU TR06 from fulloriginalH002, collectrealresults and fullarchives; independentlocalBO3 only after target32768 completes. Old stops, budget and finalreserve unchanged.')
atomic_json(sp,s)
print({'config':str(cp),'hypothesis':'TR06','target_decisions':32768,'wall_seconds_max':7200,'frame_bytes_upper':frame,'terminal_replica_bytes':review['terminal_replica_bytes_to_retire'],'local_GiB':used})
