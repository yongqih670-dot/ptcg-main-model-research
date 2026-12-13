"""Register a distinct single value-weight experiment; no old attempt renewal."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.fresh_experiment import validate_single_change
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job,validate_activation
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.server_trial import fresh_manifest,remote_source_files
from scripts.run_experiment import artifact_gib
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);policy=read_json(root/'research/autonomy/policy.json')
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,s);validate_activation(root,policy,s)
if 'TR07' in s['research_stage']['hypotheses']:raise RuntimeError('Recover existing TR07 scope')
for old in ['TR04','TR05','TR06']:
    row=s['research_stage']['hypotheses'][old]
    if row['status']!='invalid' or row['remaining_original_training_attempts']!=0:raise RuntimeError('Old attempts must remain closed')
used=artifact_gib()
if used+.75+1>60:raise RuntimeError('Measured compressed archive forecast and protected future artifact margin unavailable')
ref=root/'runs/20261023T144339Z_tr02-ppo-lr1e5_9a0e14/config.json';reference=read_json(ref);training=copy.deepcopy(reference)
training.update(hypothesis_id='TR07',primary_change='Value loss coefficient0.1 instead of matchedTR02 0.5; fulloriginalH002 and all other learning settings/32768decisions/deck/league fixed. Entropy remains0.01, critic still shares trunk.',
    success_criteria='Only independent fixed completeBO3 screen and conditional confirmation can support improvement. No strength conclusion from training reward or descriptive gradient norms.')
training['ppo']['value_loss_coefficient']=.1;validate_single_change(training,reference)
base=read_json(root/'configs/tr06-fresh-server.json')
config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','input_capsule',
    'audit_config_template','audit_config_template_sha256','protected_actor_source_manifest_path','protected_actor_source_manifest_sha256']}
probe_ref=read_json(root/'research/autonomy/engineering/latest-gpu-probe-reference.json');probe=read_json(root/probe_ref['path']);selected=probe.get('selected')
if not selected:raise RuntimeError('No authorized idle GPU; no research reservation made')
source=root/'runs/20261025T205753Z_tr06-original-second-entropy001_9dc27b';archive=root/'runs/20261025T211209Z_tr06-archive_5deb4f'
metrics=read_json(archive/'metrics.json');lease=read_json(source/'remote-job.json')
if not metrics.get('complete') or not metrics.get('all_files_hash_verified_and_fsynced_locally'):raise ValueError('Complete raw source archive missing')
validate_no_unreconciled_remote(root,{'remote_job':lease});objects=[]
for row in read_json(archive/'file-receipts.json'):
    name=row['path']
    if not (name=='checkpoint.pt' or name.startswith(('rollouts/','league/','checkpoint-commits/objects/')) and name.endswith('.pt')):continue
    path=archive/'archive'/name
    if path.stat().st_size!=row['bytes'] or sha256(path)!=row['sha256']:raise ValueError('Durable raw original archive changed')
    objects.append({k:row[k] for k in ['path','bytes','sha256','file_identity']})
plans=[{'source':{'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
    'identity':lease['identity'],'lease_epoch':lease['lease_epoch']},'objects':objects,
    'durable_local_archive':{'run_id':archive.name,'receipts_sha256':sha256(archive/'file-receipts.json'),'metrics_sha256':sha256(archive/'metrics.json')}}]
tp=root/'configs/training/tr07_ppo.json';atomic_json(tp,training)
config.update(job_kind='remote_train_ppo',check_variant='fresh_scientific',hypothesis_id='TR07',workers=1,maximum_attempts=1,
    training_attempt_index=1,hypothesis_max_training_attempts=2,training_wall_seconds=7200,engineering_only=False,model_selection_forbidden=False,
    training_config_template=tp.relative_to(root).as_posix(),training_config_template_sha256=sha256(tp),
    matched_reference_path=ref.relative_to(root).as_posix(),matched_reference_sha256=sha256(ref),
    gpu_index=selected['index'],gpu_uuid=selected['uuid'],authorized_gpu_indices=[4,5,6,7],
    gpu_selection_at_start='one_idle_authorized_card_priority_6_7_4_5_then_fixed_for_attempt',
    terminal_cache_retirement=plans,post_retirement_forecast_bytes=768*2**20,
    primary_change=training['primary_change'],success_criteria=training['success_criteria'],
    gpu_preflight_evidence={'path':probe_ref['path'],'sha256':sha256(root/probe_ref['path'])})
def evidence(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
proposal=root/'research/proposals/transformer_rl_v3/TR07_VALUE_WEIGHT.json'
atomic_json(proposal,{'at':utcnow(),'hypothesis_id':'TR07','single_primary_variable':'value_loss_coefficient0.5 ->0.1',
    'hypothesis':'Reduce the relative contribution of blind value fitting while keeping shared policy/value features; may preserve useful pretrained policy structure. Competitive benefit is unproved.',
    'descriptive_gradient_evidence':evidence(root/'research/autonomy/engineering/post-tr04-gradient-result-20261026.json'),
    'interpretation':'Two oldBO3 showed value/policy-gradient ratios22%/62% with weaknegativecosines, not value dominance. This motivates one bounded weight test, not a causal finding.',
    'distinct_from_closed_TR05':'Critic continues to update sharedtrunk; only coefficient changes.',
    'distinct_from_closed_TR06':'Entropy remains original0.01; no entropytrial restart or inherited sampleddata/weights.',
    'matched_reference':evidence(ref),'causal_limits':'Independent Linuxengine samples and softwaremigration differ from oldWindowsTR02. Only fixedpanel outcomes support competitive gain.'})
oldplan=read_json(root/s['research_stage']['hypotheses']['TR02']['preregistration_path']);template=read_json(root/oldplan['evaluation_template_path'])
if sha256(root/oldplan['evaluation_template_path'])!=oldplan['evaluation_template_sha256']:raise ValueError('Frozen development panel changed')
template.update(hypothesis_id='TR07',policy_seed=230703,primary_change=training['primary_change'],success_criteria=training['success_criteria'])
et=root/'research/autonomy/preregistrations/TR07-screen-template.json';atomic_json(et,template)
manifest=fresh_manifest(root,root,config);files=remote_source_files(root)
files.update({n:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for n in ['training_check.py','training_worker.py']})
payload={n:{'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()} for n,b in files.items()}
raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode();frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+2048
if frame>=1024**2:raise RuntimeError('Source frame exceeds protocol cap before reserving research run')
review={'at':utcnow(),'hypothesis_id':'TR07','sources':{p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts},
    'actual_live_archive_evidence':s['hybrid_execution']['live_archive_evidence'],
    'actual_gradient_diagnostic_evidence':evidence(root/'research/autonomy/engineering/post-tr04-gradient-result-20261026.json'),
    'actual_journal_IO_acceptance':s['shared_server_safety']['journal_and_checkpoint_IO_runtime_evidence'],
    'actual_Windows_archive_repair':s['shared_server_safety']['local_windows_archive_repair_evidence'],
    'local_targeted_tests_passed':55,'local_test_log':evidence(root/'research/autonomy/engineering/TR07-route-tests-20261026.log'),
    'source_payload_frame_bytes_upper_bound':frame,'terminal_replica_bytes_to_retire':sum(r['bytes'] for r in objects),
    'all_old_attempts_fees_and_scientific_stops_preserved':True,
    'resource_profile':'singleauthorizedidleGPU/CPU2/RAM4GiB/swap0/pids512/ownIO4MiB/s/project10GiB/free20GiB',
    'unchanged_PPO_math_except_registered_value_coefficient':True,'full_unique_SHA_transaction_cache_and_two_physical_recovery_points_preserved':True}
for name in ['scripts/run_experiment.py','ptcg_lab/public_cg/metadata.json']:review['sources'][name]=sha256(root/name)
rp=root/'research/autonomy/engineering/TR07-fresh-training-route-20261026.json';atomic_json(rp,review)
s['shared_server_safety']['fresh_training_entrypoint_review']=evidence(rp)
cp=root/'configs/tr07-fresh-server.json';atomic_json(cp,config)
pr=root/'research/autonomy/preregistrations/TR07.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':'TR07','research':True,'final':False,'diagnostic':False,'max_raw_runs':5,
    'allowed_job_kinds':['remote_train_ppo','evaluation'],'config_hashes':[canonical_hash(config)],
    'single_primary_change':'value_loss_coefficient0.5 ->0.1','parent_run':s['release_anchor_run_id'],'parent_model_sha256':training['parent_model_sha256'],
    'target_decisions':32768,'training_attempts_max':2,'training_wall_seconds_max':14400,'training_attempt_seconds_max':7200,'hypothesis_compute_hours_max':8,
    'first_raw_training_run_attempts_max':1,'continuation_rule':'At most one exactderived originalsecondattempt with fullstate, subtract all time/attempts; never repeat freshinitializer or adopt closedhypothesis partialweights.',
    'evaluation_template_path':et.relative_to(root).as_posix(),'evaluation_template_sha256':sha256(et),
    'config_binding_amendments':'Only frozencomplete trainedartifact paths/hashes.50BO3 reliability; unchanged240BO3 screen; independent800BO3 confirmation only if predeclared CI lower>0. No posthoc extension.',
    'local_storage_plan_gib':{'current':used,'regular_growth_forecast':.75,'protected_future_margin':1,'hard_max':60,
        'forecast_basis':'Actual durable onlinearchives: firstTR05 58,010,371B for3215pending, secondTR05 105,884,969B for8283trained;4times latter plus evaluation/model/source margin <768MiB. This is a planning estimate, not a result or increased hardcap.'},
    'proposal':evidence(proposal),'no_final_pool_access_or_threshold_change':True,'valid_hypothesis_requires_complete_training_and_planned_evaluation':True})
s['research_stage']['hypotheses']['TR07']={'status':'registered','run_ids':[],'diagnostic':False,'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,policy,s,True,False);validate_shared_server_job(root,config,s)
s.update(updated_at=utcnow(),current_phase='TR07_VALUE_WEIGHT_SERVER_REGISTERED',next_action='Run registeredTR07 first7200s fulloriginalH002/valuecoefficient0.1 only/32768decisions, then complete realartifactcollection and independentlocalBO3. OldTR04-TR06 remain invalid, no attempt reset.')
atomic_json(sp,s);print({'config':str(cp),'hypothesis':'TR07','target_decisions':32768,'wall_seconds_max':7200,'frame_bytes_upper':frame,'terminal_replica_bytes':sum(r['bytes'] for r in objects),'local_GiB':used})
