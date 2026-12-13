"""Register a distinct lower actor learning rate from full original H002."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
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
if 'TR08' in s['research_stage']['hypotheses']:raise RuntimeError('Recover existing TR08; no fresh reset')
for old in ['TR04','TR05','TR06','TR07']:
    h=s['research_stage']['hypotheses'][old]
    if h['status']!='invalid' or h.get('remaining_original_training_attempts')!=0:raise ValueError('All old original attempts must remain closed')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
used=artifact_gib()
# Fixed artifact meter and hard ceiling. Actual archiving can trigger an earlier
# stop. Further lossless tiering is required before final work if space is tight.
growth=1.0;future=.25
if used+growth+future>policy['budget']['new_workspace_artifacts_gib_max']:
    raise ValueError('Fresh training and protected future artifact forecast exceed hard ceiling')
ref=p/'runs/20261023T144339Z_tr02-ppo-lr1e5_9a0e14/config.json';reference=read_json(ref);training=copy.deepcopy(reference)
training.update(hypothesis_id='TR08',primary_change='Actor learning rate1e-5 to3e-6 versus matchedTR02; all other scientific settings fixed, including value0.5, entropy0.01, lambda0.95, originalfullH002, frozenleague, deck, seed and32768target.',
    success_criteria='Complete training and independent fixed BO3 reliability/screen; conditional independent confirmation only under originalCI lower>0 rule. Training reward and partial checkpoints cannot establish strength.')
training['ppo']['actor_learning_rate']=3e-6;validate_single_change(training,reference)
base=read_json(p/'configs/tr07-fresh-server.json')
c={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','input_capsule','audit_config_template',
    'audit_config_template_sha256','protected_actor_source_manifest_path','protected_actor_source_manifest_sha256']}
probe_ref=read_json(p/'research/autonomy/engineering/latest-gpu-probe-reference.json');probe=read_json(p/probe_ref['path']);selected=probe.get('selected')
if not selected:raise ValueError('No idle authorized GPU; no research reservation')
archive_task=s['research_stage']['engineering_tasks']['TR07_FAILED_ATTEMPT_ARCHIVE'];archive=p/'runs'/archive_task['run_ids'][-1]
am=read_json(archive/'metrics.json');source=p/'runs'/am['source_run_id'];lease=read_json(source/'remote-job.json')
if not am.get('complete') or not am.get('all_files_hash_verified_and_fsynced_locally'):raise ValueError('Full original terminal archive required')
validate_no_unreconciled_remote(p,{'remote_job':lease});objects=[]
for row in read_json(archive/'file-receipts.json'):
    name=row['path']
    if not (name=='checkpoint.pt' or name.startswith(('rollouts/','league/','checkpoint-commits/objects/')) and name.endswith('.pt')):continue
    path=archive/'archive'/name
    if path.exists():
        valid=path.stat().st_size==row['bytes'] and sha256(path)==row['sha256']
    else:
        from ptcg_lab.evidence_tiering import read_missing
        original=read_missing(path)
        valid=original is not None and len(original)==row['bytes'] and hashlib.sha256(original).hexdigest()==row['sha256']
    if not valid:raise ValueError('Durable local original bytes changed')
    objects.append({k:row[k] for k in ['path','bytes','sha256','file_identity']})
source_spec={'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json'),'identity':lease['identity'],'lease_epoch':lease['lease_epoch']}
term=read_json(source/'remote-terminal.json')
if term.get('terminal_proof_kind')=='exact_invocation_systemd_journal':source_spec['journal_terminal_proof']=term['journal_terminal_proof']
plans=[{'source':source_spec,'objects':objects,'durable_local_archive':{'run_id':archive.name,'receipts_sha256':sha256(archive/'file-receipts.json'),'metrics_sha256':sha256(archive/'metrics.json'),
    'lossless_evidence_location_catalog_sha256':sha256(p/'research/autonomy/evidence-locations.json')}}]
tp=p/'configs/training/tr08_ppo.json';atomic_json(tp,training)
cpu=p/'runs/20261025T233324Z_tr07-CPU-sampler-startup-repair_bb99ae/metrics.json'
if not read_json(cpu).get('CPU_sampler_actual_acceptance_passed'):raise ValueError('Actual CPU sampling acceptance missing')
c.update(job_kind='remote_train_ppo',check_variant='fresh_scientific',hypothesis_id='TR08',workers=1,maximum_attempts=1,
    training_attempt_index=1,hypothesis_max_training_attempts=2,training_wall_seconds=7200,engineering_only=False,model_selection_forbidden=False,
    sampling_device='cpu',CPU_sampler_acceptance=ev(cpu),
    training_config_template=tp.relative_to(p).as_posix(),training_config_template_sha256=sha256(tp),
    matched_reference_path=ref.relative_to(p).as_posix(),matched_reference_sha256=sha256(ref),
    gpu_index=selected['index'],gpu_uuid=selected['uuid'],authorized_gpu_indices=[4,5,6,7],
    gpu_selection_at_start='one_idle_authorized_card_priority_6_7_4_5_then_fixed_for_attempt',
    terminal_cache_retirement=plans,post_retirement_forecast_bytes=768*2**20,
    primary_change=training['primary_change'],success_criteria=training['success_criteria'],gpu_preflight_evidence=ev(p/probe_ref['path']))
proposal=p/'research/proposals/transformer_rl_v3/TR08_ACTOR_LEARNING_RATE.json'
atomic_json(proposal,{'at':utcnow(),'hypothesis_id':'TR08','single_primary_variable':'actor_learning_rate1e-5 ->3e-6',
    'hypothesis':'A more conservative actor update may preserve pretrained strategic behavior while fitting the blind critic. It may instead underfit. Competitive benefit is unproved.',
    'evidence':'TR02 lowerLR thanTR01 used all planned updates without KL skips; its independent120BO3/arm scoregain was+.025 with95%CI[-.066667,.116667], inconclusive. TR03 gain+.075 CI[-.008333,.158333], also inconclusive. These motivate one more conservative rate, not claimed regression or improvement.',
    'matched_reference':ev(ref),'distinct_from_closed_TR07':'Value coefficient returns to original0.5; do not inherit TR07 model/optimizer/trajectories. Only actor rate differs from matchedTR02.',
    'operational_backend':'CPU rollout model is a full frozen127tensor copy; GPU only PPO. Actual CPU acceptance already passed; each current CPU batch must pass48decision CPU/GPU logp1e-4/value2e-4 parity before optimizer.',
    'causal_limits':'Samplingbackend, Linuxengine and independent outcomes differ from originalWindowsTR02; only the unchanged independent panel can support competitive gain.'})
oldplan=read_json(p/s['research_stage']['hypotheses']['TR02']['preregistration_path']);template=read_json(p/oldplan['evaluation_template_path'])
if sha256(p/oldplan['evaluation_template_path'])!=oldplan['evaluation_template_sha256']:raise ValueError('Frozen panel changed')
template.update(hypothesis_id='TR08',policy_seed=230803,primary_change=training['primary_change'],success_criteria=training['success_criteria'])
et=p/'research/autonomy/preregistrations/TR08-screen-template.json';atomic_json(et,template)
manifest=fresh_manifest(p,p,c);files=remote_source_files(p)
files.update({n:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for n in ['training_check.py','training_worker.py']})
payload={n:{'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()} for n,b in files.items()}
raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode();frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+2048
if frame>=1024**2:raise ValueError('Source frame exceeds protocol cap before research reservation')
review={'at':utcnow(),'hypothesis_id':'TR08','sources':{x.relative_to(p).as_posix():sha256(x) for x in (p/'ptcg_lab').rglob('*.py') if '__pycache__' not in x.parts},
    'actual_live_archive_evidence':s['hybrid_execution']['live_archive_evidence'],
    'actual_gradient_diagnostic_evidence':ev(p/'research/autonomy/engineering/post-tr04-gradient-result-20261026.json'),
    'actual_journal_IO_acceptance':s['shared_server_safety']['journal_and_checkpoint_IO_runtime_evidence'],
    'actual_Windows_archive_repair':s['shared_server_safety']['local_windows_archive_repair_evidence'],
    'actual_CPU_sampler_acceptance':ev(cpu),'actual_CPU_rollout_GPU_parity_required_before_each_optimizer':True,
    'source_payload_frame_bytes_upper_bound':frame,'terminal_replica_bytes_to_retire':sum(r['bytes'] for r in objects),
    'all_old_attempts_fees_and_scientific_stops_preserved':True,'no_final_pool_access':True}
for n in ['scripts/run_experiment.py','ptcg_lab/public_cg/metadata.json']:review['sources'][n]=sha256(p/n)
rp=p/'research/autonomy/engineering/TR08-fresh-training-route-20261026.json';atomic_json(rp,review);s['shared_server_safety']['fresh_training_entrypoint_review']=ev(rp)
cp=p/'configs/tr08-fresh-server.json';atomic_json(cp,c)
pr=p/'research/autonomy/preregistrations/TR08.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':'TR08','research':True,'final':False,'diagnostic':False,'max_raw_runs':5,
    'allowed_job_kinds':['remote_train_ppo','evaluation'],'config_hashes':[canonical_hash(c)],
    'single_primary_change':'actor_learning_rate1e-5 ->3e-6','parent_run':s['release_anchor_run_id'],'parent_model_sha256':training['parent_model_sha256'],
    'target_decisions':32768,'training_attempts_max':2,'training_wall_seconds_max':14400,'training_attempt_seconds_max':7200,'hypothesis_compute_hours_max':8,
    'first_raw_training_run_attempts_max':1,'continuation_rule':'At most one identity-bound derived originalsecondattempt with complete model/optimizer/RNG/pending and all spent time; no repeated freshinitializer or closedhypothesis partialweights.',
    'evaluation_template_path':et.relative_to(p).as_posix(),'evaluation_template_sha256':sha256(et),
    'config_binding_amendments':'Only frozencomplete artifact paths/hashes.50BO3 reliability; unchanged240BO3 screen; independent800BO3 confirmation onlyif originalCI lower>0; no posthoc extension.',
    'local_storage_plan_gib':{'current':used,'regular_growth_forecast':growth,'protected_future_margin':future,'hard_max':60,
        'limits':'Hardcounter unchanged. Full finalcandidate work requires additional exactlossless storage checks/tiering first; finalpool cannot be opened merely because a trainingmodel exists.'},
    'proposal':ev(proposal),'no_final_pool_access_or_threshold_change':True,'valid_hypothesis_requires_complete_training_and_planned_evaluation':True})
s['research_stage']['hypotheses']['TR08']={'status':'registered','run_ids':[],'diagnostic':False,'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(p,c,policy,s,True,False);validate_shared_server_job(p,c,s)
s.update(updated_at=utcnow(),current_phase='TR08_ACTOR_LEARNING_RATE_SERVER_REGISTERED',next_action='Run originalTR08 first7200s CPUrollouts/singleidleauthorizedGPU PPO from fulloriginalH002, actorLR3e-6 only,32768target, all fixed gates and twoattemptscap. No old hypothesis continuation.')
atomic_json(sp,s);print({'config':str(cp),'target':32768,'single_change':'actorLR3e-6','frame_bytes':frame,'local_GiB':used})
