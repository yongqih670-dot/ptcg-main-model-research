"""Preregister a distinct terminal-credit diagnostic under unchanged caps."""
import base64
import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.fresh_experiment import validate_single_change
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.server_trial import fresh_manifest,remote_source_files
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.stage_control import validate_activation,validate_stage_job

sp=ROOT/'research/autonomy/state.json';s=read_json(sp);policy=read_json(ROOT/'research/autonomy/policy.json')
if s.get('status')!='running' or s.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():
    raise RuntimeError('Explicitly resumed, idle controller required')
validate_no_unreconciled_remote(ROOT,s);validate_activation(ROOT,policy,s)
stage=s['research_stage']
if 'TR10' in stage['hypotheses']:raise RuntimeError('Recover registered TR10; never reinitialize')
if stage['hypotheses']['TR09']['status']!='completed' or stage['consecutive_valid_hypotheses_without_promotion']!=4:
    raise RuntimeError('Expected completed TR09 and original diagnostic boundary')
for old in ['TR04','TR05','TR06','TR07','TR08']:
    if stage['hypotheses'][old]['status']!='invalid' or stage['hypotheses'][old].get('remaining_original_training_attempts')!=0:
        raise RuntimeError('Old invalid attempts must remain exhausted')
if stage['diagnostic_hypotheses_started']>=2:raise RuntimeError('Diagnostic cap exhausted')

def ev(path):
    path=ROOT/path if not isinstance(path,Path) else path
    return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}

ref=ROOT/'runs/20261023T144339Z_tr02-ppo-lr1e5_9a0e14/config.json'
training=copy.deepcopy(read_json(ref));training['hypothesis_id']='TR10'
training['ppo']['gae_lambda']=1.
training.update(primary_change='GAE lambda0.95 to1.0 only versus original TR02; full original H002,actorLR1e-5,value0.5,entropy0.01,epochs2,gamma1,32768 decisions,deck and league unchanged.',
    success_criteria='Complete32768 unique PPO decisions then50BO3 smoke and480BO3 eight-opponent screen. Both original four-opponent subpanel and full eight-opponent gain CI must have lower>0 before independent1600BO3 confirmation. No training-only promotion.')
validate_single_change(training,read_json(ref))
probe_ref=read_json(ROOT/'research/autonomy/engineering/latest-gpu-probe-reference.json')
probe=read_json(ROOT/probe_ref['path']);selected=probe.get('selected')
if not selected or time.time()-datetime.fromisoformat(probe['at']).timestamp()>600:
    raise RuntimeError('Fresh authorized idle GPU observation required')
base=read_json(ROOT/'configs/tr09-fresh-server.json')
c={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','input_capsule',
    'audit_config_template','audit_config_template_sha256','protected_actor_source_manifest_path','protected_actor_source_manifest_sha256']}
migrated=read_json(ROOT/'configs/tr09-hdd2-original-second.json')
for key in ['server_project_root','storage_profile','server_resource_profile','HDD2_migration_acceptance']:
    c[key]=copy.deepcopy(migrated[key])
accepted=copy.deepcopy(migrated['ACK_lag_barrier_acceptance'])
actual=read_json(ROOT/accepted['path'])
if sha256(ROOT/accepted['path'])!=accepted['sha256'] or actual['status']!='actual_ACK_lag_barrier_acceptance_passed':
    raise ValueError('Actual HDD2 archive barrier receipt required')
for relative,digest in actual['tested_production_core'].items():
    if sha256(ROOT/relative)!=digest:raise ValueError('Actually accepted archive core changed')
used=s['budget_used']['new_workspace_artifacts_gib'];growth=1.;margin=.25
if used+growth+margin>=policy['budget']['new_workspace_artifacts_gib_max']:
    raise ValueError('Local growth forecast and final margin do not fit')

# Keep the original four opponents/weights in their own unchanged subpanel.
# Add all four completed v3 PPO variants, with no performance-based selection.
original=read_json(ROOT/'research/opponents/development_v2.json')
opponents=copy.deepcopy(original['opponents'])
for name in ['tr01-ppo','tr02-ppo','tr03-ppo','tr09-epochs4-hdd2']:
    folder=ROOT/'agents/learned'/name;spec=read_json(folder/'spec.json')
    if sha256(folder/'model.pt')!=spec['model_sha256']:raise ValueError('Frozen supplemental model changed')
    opponents.append({**spec,'archetype':'grass_acceleration','files':{
        p.relative_to(folder).as_posix():sha256(p) for p in sorted(folder.rglob('*'))
        if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}})
if len({o['id'] for o in opponents})!=8 or len({o['lineage'] for o in opponents})<3:
    raise ValueError('Need eight distinct frozen agents and three policy lineages')
manifest={'at':utcnow(),'role':'prospective_development_only','original_manifest':ev('research/opponents/development_v2.json'),
    'original_four_opponent_weights_unchanged':[.25]*4,
    'supplemental_selection':'All completed v3 PPO variants before TR10, no invalid partial models or outcome selection.',
    'combined_weights':[.125]*8,'eight_distinct_algorithms_claimed':False,
    'original_subpanel_must_also_pass':True,'opponents':opponents,'no_final_pool_access':True}
mp=ROOT/'research/opponents/development_TR10_eight.json'
old_template=read_json(ROOT/'research/autonomy/preregistrations/TR09-screen-template.json')
anchor=old_template['matchups'][1]['candidate']
template={k:copy.deepcopy(v) for k,v in old_template.items() if k not in ['matchups','contrasts']}
template.update(hypothesis_id='TR10',series_count=480,primary_change=training['primary_change'],
    success_criteria=training['success_criteria'],matchups=[],contrasts=[],original_primary_contrasts=[])
for i,opponent in enumerate(opponents):
    spec={k:v for k,v in opponent.items() if k not in ('weight','archetype','files')}
    for arm in ['candidate','anchor']:
        template['matchups'].append({'cell_id':arm+'-vs-'+spec['id'],
            'candidate':{'bind':'completed_TR10_model_spec'} if arm=='candidate' else anchor,
            'reference':spec,'series_count':30})
    contrast={'candidate_cell':'candidate-vs-'+spec['id'],'anchor_cell':'anchor-vs-'+spec['id'],'weight':.125}
    template['contrasts'].append(contrast)
    if i<4:template['original_primary_contrasts'].append({**contrast,'weight':.25})
template['two_panel_qualification']='Both original4 and full8 CI lower>0 required. Screen240BO3/arm,480total; confirmation800/arm,1600total. No posthoc extension.'
tp=ROOT/'configs/training/tr10_ppo.json'
cpu=base['CPU_sampler_acceptance']
c.update(job_kind='remote_train_ppo',check_variant='fresh_scientific',hypothesis_id='TR10',
    workers=1,maximum_attempts=1,training_attempt_index=1,hypothesis_max_training_attempts=2,
    training_wall_seconds=7200,engineering_only=False,model_selection_forbidden=False,
    sampling_device='cpu',CPU_sampler_acceptance=cpu,consumed_reference_barrier_required=True,
    ACK_lag_barrier_acceptance=accepted,HDD2_production_archive_acceptance=accepted,
    training_config_template=tp.relative_to(ROOT).as_posix(),
    matched_reference_path=ref.relative_to(ROOT).as_posix(),matched_reference_sha256=sha256(ref),
    gpu_index=selected['index'],gpu_uuid=selected['uuid'],authorized_gpu_indices=[4,5,6,7],
    gpu_selection_at_start='one_idle_authorized_card_priority_6_7_4_5_then_fixed_for_attempt',
    gpu_preflight_evidence=ev(probe_ref['path']),terminal_cache_retirement=[],
    post_retirement_forecast_bytes=1024**3,primary_change=training['primary_change'],success_criteria=training['success_criteria'])
proposal=ROOT/'research/proposals/transformer_rl_v3/TR10_MONTE_CARLO_DIAGNOSTIC.json'
ep=ROOT/'research/autonomy/preregistrations/TR10-screen-template.json'
cp=ROOT/'configs/tr10-fresh-server.json';pr=ROOT/'research/autonomy/preregistrations/TR10.json'
review_path=ROOT/'research/autonomy/engineering/TR10-fresh-diagnostic-route-20261027.json'
if any(p.exists() for p in [mp,tp,proposal,ep,cp,pr,review_path]):raise RuntimeError('Never overwrite prior registration or drafts')
atomic_json(mp,manifest);atomic_json(tp,training);c['training_config_template_sha256']=sha256(tp)
atomic_json(ep,template)
atomic_json(proposal,{'at':utcnow(),'hypothesis_id':'TR10','diagnostic':True,
    'hypothesis':'Removing bootstrapped return bias with lambda1 may improve long-horizon credit and independent strength despite greater variance; it can also regress.',
    'single_primary_variable':'gae_lambda:0.95->1.0','actual_motivation':ev('research/autonomy/engineering/TR09-credit-analysis-before-pause-20261027.json'),
    'distinct_from_closed_TR04':'TR04 lambda.99 remains invalid/exhausted. TR10 tests complete-episode Monte Carlo identity lambda1 on fresh original H002, never inherits TR04 or any invalid partial state.',
    'reference':ev(ref),'epochs_restored_to_matched_TR02':2,'old_run_counts_costs_attempts_and_stops_preserved':True,
    'evaluation':ev(ep),'training_backend_confound':'Operational Linux CPU sampling and archive timing differ from historical Windows TR02; training metrics alone are not causal strength evidence.',
    'limits':'Small32k trial and one training seed cannot qualify final release. Must retain independent confirmation,secondseed,Linux deployment,finalpool and official feedback gates.'})
sources={p.relative_to(ROOT).as_posix():sha256(p) for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
for name in ['scripts/run_experiment.py','ptcg_lab/public_cg/metadata.json']:sources[name]=sha256(ROOT/name)
manifest_data=fresh_manifest(ROOT,ROOT,c);files=remote_source_files(ROOT)
files.update({name:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for name in ['training_check.py','training_worker.py']})
payload={n:{'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()} for n,b in files.items()}
raw=(json.dumps(manifest_data,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+4096
if frame>=1024**2:raise ValueError('Fresh payload exceeds unchanged1MiB bound')
gate=s['shared_server_safety']
review={'at':utcnow(),'hypothesis_id':'TR10','sources':sources,
    'single_primary_variable':'gae_lambda:0.95->1.0',
    'actual_live_archive_evidence':s['hybrid_execution']['live_archive_evidence'],
    'actual_gradient_diagnostic_evidence':ev('research/autonomy/engineering/post-tr04-gradient-result-20261026.json'),
    'actual_journal_IO_acceptance':gate['journal_and_checkpoint_IO_runtime_evidence'],
    'actual_Windows_archive_repair':gate['local_windows_archive_repair_evidence'],
    'actual_credit_analysis':ev('research/autonomy/engineering/TR09-credit-analysis-before-pause-20261027.json'),
    'actual_CPU_rollout_GPU_parity_required_before_each_optimizer':True,
    'actual_ACK_lag_barrier_acceptance':accepted,'source_payload_frame_bytes_upper_bound':frame,
    'HDD2_migration_acceptance':c['HDD2_migration_acceptance'],
    'runtime_proofs_before_optimizer':'Full127actor inheritance, blind inputs, early cooperative pause, fresh GPU optimizer/RNG restore and CPU/GPU batch parity remain required.',
    'targeted_tests_passed':20,'no_future_archive_cadence_activated':True}
atomic_json(review_path,review);gate['fresh_training_entrypoint_review']=ev(review_path)
atomic_json(cp,c)
atomic_json(pr,{'at':utcnow(),'hypothesis_id':'TR10','research':True,'final':False,'diagnostic':True,
    'max_raw_runs':4,'allowed_job_kinds':['remote_train_ppo','evaluation'],'config_hashes':[canonical_hash(c)],
    'single_primary_change':'gae_lambda:0.95->1.0','parent_run':s['release_anchor_run_id'],
    'parent_model_sha256':training['parent_model_sha256'],'target_decisions':32768,
    'training_attempts_max':2,'training_wall_seconds_max':14400,'training_attempt_seconds_max':7200,
    'hypothesis_compute_hours_max':8,'first_raw_training_run_attempts_max':1,
    'continuation_rule':'At most one original second with complete model/optimizer/allRNG/pending/fullhistory, exact first terminal proof and cumulativetime. No third/freshrepeat/renamedcontinuation. Route must explicitly admit this new diagnostic before recovery.',
    'evaluation_template_path':ep.relative_to(ROOT).as_posix(),'evaluation_template_sha256':sha256(ep),
    'evaluation_manifest':ev(mp),'proposal':ev(proposal),
    'config_binding_amendments':'Only completed model spec/hash, exact second-attempt recovery binding or independent evaluation-stage counts/seed from this protocol. No primary variable or deadline relaxation.',
    'screen_total_BO3':480,'confirmation_total_BO3':1600,'screen_BO3_per_arm':240,
    'confirmation_BO3_per_arm':800,'original_four_subpanel_weights_unchanged':True,
    'confirmation_trigger':'Both original4 and full8 independent screen gain CI lower>0; no posthoc extension.',
    'local_storage_plan_gib':{'current':used,'growth_forecast':growth,'protected_future_margin':margin,'hard_max':60},
    'no_final_pool_access_or_threshold_change':True,'valid_hypothesis_requires_complete_training_and_planned_evaluation':True})
stage['hypotheses']['TR10']={'status':'registered','run_ids':[],'diagnostic':True,
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(ROOT,c,policy,s,True,False);validate_shared_server_job(ROOT,c,s)
s.update(updated_at=utcnow(),current_phase='TR10_DIAGNOSTIC_REGISTERED',
    next_action='Run registered originalTR10 first7200s through controlled runner, one currently idle authorized GPU6 preference,2CPU32GiB; unchanged512MiB actual archive barrier. OriginalH002,lambda1 only; no restart of closed experiments.')
atomic_json(sp,s)
continuation=read_json(ROOT/'research/autonomy/latest-continuation.json')
continuation.update(at=utcnow(),current_phase=s['current_phase'],project_status='running',next_action=s['next_action'],
    TR10_preregistration=ev(pr),last_goal_turn_classification='progress')
atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
print({'config':str(cp),'diagnostic':True,'target':32768,'variable':'lambda1',
       'GPU':selected['index'],'payload_frame_bytes':frame,'evaluation_distinct_opponents':8,
       'raw_research_runs_before_start':s['budget_used']['executed_research_experiments'],'local_GiB':used})
