"""Preregister increased PPO epochs from the complete original H002 actor."""
import base64,copy,hashlib,json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.fresh_experiment import validate_single_change
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job,validate_activation
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.server_trial import fresh_manifest,remote_source_files
from scripts.run_experiment import artifact_gib

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp);policy=read_json(p/'research/autonomy/policy.json')
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(p,s);validate_activation(p,policy,s)
if 'TR09' in s['research_stage']['hypotheses']:raise RuntimeError('Recover existing TR09; no new initializer or scope reset')
for old in ['TR04','TR05','TR06','TR07','TR08']:
    row=s['research_stage']['hypotheses'][old]
    if row['status']!='invalid' or row.get('remaining_original_training_attempts')!=0:raise ValueError('Old attempts must remain closed')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
accepted=s['shared_server_safety']['actual_ACK_lag_barrier_acceptance'];acceptance=read_json(p/accepted['path'])
if sha256(p/accepted['path'])!=accepted['sha256'] or acceptance['status']!='actual_ACK_lag_barrier_acceptance_passed':raise ValueError('Actual barrier acceptance missing')
for relative,digest in acceptance['tested_production_core'].items():
    if sha256(p/relative)!=digest:raise ValueError('Tested barrier core changed')
used=artifact_gib();growth=1.;future=.25
if used+growth+future>policy['budget']['new_workspace_artifacts_gib_max']:raise ValueError('Hard local artifact ceiling and future margin required')
ref=p/'runs/20261023T144339Z_tr02-ppo-lr1e5_9a0e14/config.json';reference=read_json(ref);training=copy.deepcopy(reference)
training.update(hypothesis_id='TR09',
    primary_change='PPO epochs2 to4 versus matchedTR02, originalfullH002. ActorLR1e-5/value0.5/entropy0.01/lambda0.95, deck/league/trainingseed/32768target and KL0.02 unchanged.',
    success_criteria='Complete32768decisions and independent50BO3 reliability plus frozen240BO3 screen. Independent800BO3 confirmation onlyif original95%CI lower>0. Partialupdates/trainingreward cannot establish strength.')
training['ppo']['epochs']=4;validate_single_change(training,reference)
base=read_json(p/'configs/tr08-fresh-server.json')
c={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','input_capsule','audit_config_template',
    'audit_config_template_sha256','protected_actor_source_manifest_path','protected_actor_source_manifest_sha256']}
probe_ref=read_json(p/'research/autonomy/engineering/latest-gpu-probe-reference.json');probe_path=p/probe_ref['path'];probe=read_json(probe_path);selected=probe.get('selected')
from datetime import datetime
if not selected or time.time()-datetime.fromisoformat(probe['at']).timestamp()>600:raise ValueError('Fresh authorized idle GPU observation required before reservation')
tp=p/'configs/training/tr09_ppo.json';atomic_json(tp,training)
cpu=p/'runs/20261025T233324Z_tr07-CPU-sampler-startup-repair_bb99ae/metrics.json'
if not read_json(cpu).get('CPU_sampler_actual_acceptance_passed'):raise ValueError('Actual CPU sampler acceptance required')
c.update(job_kind='remote_train_ppo',check_variant='fresh_scientific',hypothesis_id='TR09',workers=1,maximum_attempts=1,
    training_attempt_index=1,hypothesis_max_training_attempts=2,training_wall_seconds=7200,engineering_only=False,model_selection_forbidden=False,
    sampling_device='cpu',CPU_sampler_acceptance=ev(cpu),consumed_reference_barrier_required=True,ACK_lag_barrier_acceptance=accepted,
    server_resource_profile=read_json(p/'configs/tr08-original-second-server.json')['server_resource_profile'],
    training_config_template=tp.relative_to(p).as_posix(),training_config_template_sha256=sha256(tp),
    matched_reference_path=ref.relative_to(p).as_posix(),matched_reference_sha256=sha256(ref),
    gpu_index=selected['index'],gpu_uuid=selected['uuid'],authorized_gpu_indices=[4,5,6,7],
    gpu_selection_at_start='one_idle_authorized_card_priority_6_7_4_5_then_fixed_for_attempt',gpu_preflight_evidence=ev(probe_path),
    terminal_cache_retirement=[],post_retirement_forecast_bytes=768*2**20,
    primary_change=training['primary_change'],success_criteria=training['success_criteria'])
proposal=p/'research/proposals/transformer_rl_v3/TR09_PPO_EPOCHS.json'
atomic_json(proposal,{'at':utcnow(),'hypothesis_id':'TR09','single_primary_variable':'PPO epochs2 ->4',
    'hypothesis':'Reuse each on-policy complete-BO3 batch for more PPO optimization while retaining KL0.02 clipping/stop. It may improve fitting, overfit, or stop early. Strength remains unproved.',
    'evidence':'MatchedTR02 used262minibatches across4updates, no KL skips; maximum observed update KL .01716144/.0133658/.0132791/.0111396, all below .02. Independent scoregain+.025 CI[-.066667,.116667] was inconclusive. TR03+.075 CI[-.008333,.158333] was also inconclusive. InvalidTR04-08 cannot establish parameter effects.',
    'matched_reference':ev(ref),'operational_acceptance':accepted,
    'distinct_from_closed_TR08':'Restore actorLR1e-5 and initialize fulloriginalH002, zero trainedsteps/fresh optimizer; inherit no TR04-08 partial tensors, optimizer, trajectories or counters.',
    'causal_limits':'Linux engine and CPU rollout backend differ from historicalWindowsTR02; ACK barrier affects storage timing. Only unchanged independent panel supports competitive gain; training comparisons are descriptive.',
    'runtime':'Actualaccepted ACK barrier before subsequent samples, full127tensor CPU replica,48decision CPU/GPU logp1e-4/value2e-4 parity before each optimizer, singleGPU/worker, 2CPU/32GiB.',
    'plateau':'Current3valid hypotheses without promotion; one more valid nonpromotion triggers existingmax2diagnostic rule. All5oldinvalid hypotheses, fees, rawruns and stop decisions preserved.'})
oldplan=read_json(p/s['research_stage']['hypotheses']['TR02']['preregistration_path']);et0=p/oldplan['evaluation_template_path']
if sha256(et0)!=oldplan['evaluation_template_sha256']:raise ValueError('Frozen panel changed')
template=read_json(et0);template.update(hypothesis_id='TR09',primary_change=training['primary_change'],success_criteria=training['success_criteria'])
et=p/'research/autonomy/preregistrations/TR09-screen-template.json';atomic_json(et,template)
manifest=fresh_manifest(p,p,c);files=remote_source_files(p)
files.update({n:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for n in ['training_check.py','training_worker.py']})
payload={n:{'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()} for n,b in files.items()}
raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode();frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+2048
if frame>=1024**2:raise ValueError('Source frame exceeds1MiB before raw research reservation')
review={'at':utcnow(),'hypothesis_id':'TR09','sources':{x.relative_to(p).as_posix():sha256(x) for x in (p/'ptcg_lab').rglob('*.py') if '__pycache__' not in x.parts},
    'actual_live_archive_evidence':s['hybrid_execution']['live_archive_evidence'],
    'actual_gradient_diagnostic_evidence':ev(p/'research/autonomy/engineering/post-tr04-gradient-result-20261026.json'),
    'actual_journal_IO_acceptance':s['shared_server_safety']['journal_and_checkpoint_IO_runtime_evidence'],
    'actual_Windows_archive_repair':s['shared_server_safety']['local_windows_archive_repair_evidence'],
    'actual_CPU_sampler_acceptance':ev(cpu),'actual_CPU_rollout_GPU_parity_required_before_each_optimizer':True,
    'actual_ACK_lag_barrier_acceptance':accepted,'source_payload_frame_bytes_upper_bound':frame,
    'all_old_attempts_fees_and_scientific_stops_preserved':True,'no_final_pool_access':True}
for name in ['scripts/run_experiment.py','ptcg_lab/public_cg/metadata.json']:review['sources'][name]=sha256(p/name)
rp=p/'research/autonomy/engineering/TR09-fresh-training-route-20261026.json';atomic_json(rp,review);s['shared_server_safety']['fresh_training_entrypoint_review']=ev(rp)
cp=p/'configs/tr09-fresh-server.json';atomic_json(cp,c)
pr=p/'research/autonomy/preregistrations/TR09.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':'TR09','research':True,'final':False,'diagnostic':False,'max_raw_runs':5,
    'allowed_job_kinds':['remote_train_ppo','evaluation'],'config_hashes':[canonical_hash(c)],
    'single_primary_change':'PPO epochs2 ->4','parent_run':s['release_anchor_run_id'],'parent_model_sha256':training['parent_model_sha256'],
    'target_decisions':32768,'training_attempts_max':2,'training_wall_seconds_max':14400,'training_attempt_seconds_max':7200,'hypothesis_compute_hours_max':8,
    'first_raw_training_run_attempts_max':1,'continuation_rule':'At most one identity-bound originalsecondattempt with full model/optimizer/RNG/pending and spenttime; no repeatedfreshinitializer, thirdattempt or renamedcontinuation.',
    'evaluation_template_path':et.relative_to(p).as_posix(),'evaluation_template_sha256':sha256(et),
    'config_binding_amendments':'Only frozencomplete artifact paths/hashes.50BO3 reliability; original240BO3 screen; independent800BO3 confirmation onlyif originalCI lower>0; no posthoc extension.',
    'local_storage_plan_gib':{'current':used,'regular_growth_forecast':growth,'protected_future_margin':future,'hard_max':60,
        'limits':'Hardcounter/20GiBfree unchanged. Additional exactlossless storage verification required before final work; training does not grant finalpool access.'},
    'proposal':ev(proposal),'no_final_pool_access_or_threshold_change':True,'valid_hypothesis_requires_complete_training_and_planned_evaluation':True})
s['research_stage']['hypotheses']['TR09']={'status':'registered','run_ids':[],'diagnostic':False,'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(p,c,policy,s,True,False);validate_shared_server_job(p,c,s)
s.update(updated_at=utcnow(),current_phase='TR09_PPO_EPOCHS_SERVER_REGISTERED',
    next_action='Run originalTR09 first7200s CPUrollouts/singleidleauthorizedGPU PPO from fulloriginalH002, epochs4 only; LR1e-5/32768target, actualACKbarrier andallold scientificgates. No oldhypothesis continuation.')
event='TR09-single-variable-registration-and-boundary-checks-20261026'
if not any(x.get('event')==event for x in s.get('engineering_events',[])):
    s['budget_used']['cpu_job_wall_hours']+=60/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':event,'seconds_conservative':60,'evidence':ev(rp),'scientific_raw_runs_added':0})
atomic_json(sp,s)
print({'config':str(cp),'target':32768,'single_change':'PPOepochs4','actorLR':1e-5,'frame_bytes':frame,'GPU':selected['index'],'CPU':2,'RAM_GiB':32,'local_GiB':used})
