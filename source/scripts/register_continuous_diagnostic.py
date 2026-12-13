"""Register the final finite diagnostic and its zero-update parent acceptance."""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.continuous_mainline import PARENT,BASE,ADDITIONAL,validate_local
from ptcg_lab.server_trial import input_objects,trial_source_files
from ptcg_lab.stage_control import validate_stage_job

parser=argparse.ArgumentParser();parser.add_argument('--bind-acceptance',action='store_true');args=parser.parse_args()
sp=ROOT/'research/autonomy/state.json';state=read_json(sp);policy=read_json(ROOT/'research/autonomy/policy.json')
assert not state.get('active_job') and not state.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
assert state['controller_thread_id']=='00000000-0000-0000-0000-eae5e339ca7f'
if args.bind_acceptance:
    task=state['research_stage']['engineering_tasks']['CONTINUOUS_PARENT_ARCHIVE_REUSE_ACCEPTANCE']
    assert len(task['run_ids'])==1
    run=ROOT/'runs'/task['run_ids'][0];metrics=read_json(run/'metrics.json')
    assert metrics['complete'] and metrics['parent_acceptance_passed'] and metrics['engineering_only']
    assert metrics['optimizer_steps_executed']==0 and metrics['new_unique_PPO_trained_decisions']==0
    assert metrics['full_parent_archive_ACKs_verified'] and metrics['acknowledged_objects']==8
    measurement=read_json(run/'archive-transfer-measurement.json')
    assert measurement['archive_chunk_requests']==0 and measurement['archive_ACK_requests']==8
    task.update(status='completed',completed_at=utcnow(),metrics_path=(run/'metrics.json').relative_to(ROOT).as_posix(),metrics_sha256=sha256(run/'metrics.json'))
    config=read_json(ROOT/'configs/tr11-continuous-basic-learning.draft.json')
    config['actual_server_parent_acceptance']={'path':(run/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(run/'metrics.json')}
    inventory_ref=read_json(run/'config.json')['verified_archive_inventory']
    assert sha256(ROOT/inventory_ref['path'])==inventory_ref['sha256']
    inventory=read_json(ROOT/inventory_ref['path'])
    assert inventory['missing']==[] and len(inventory['verified'])==8
    config.update(local_archive_sources=inventory['local_archive_sources'],
        verified_parent_archive_inventory=inventory_ref,
        parent_archive_transfer_measurement={'path':(run/'archive-transfer-measurement.json').relative_to(ROOT).as_posix(),
            'sha256':sha256(run/'archive-transfer-measurement.json')})
    cp=ROOT/'configs/tr11-continuous-basic-learning.json';assert not cp.exists();atomic_json(cp,config)
    pr=ROOT/state['research_stage']['hypotheses']['TR11']['preregistration_path'];plan=read_json(pr)
    assert plan['config_hashes']==[] and not state['research_stage']['hypotheses']['TR11']['run_ids']
    atomic_json(pr.with_name('TR11.before-acceptance-binding.json'),plan)
    plan.update(config_hashes=[canonical_hash(config)],actual_server_parent_acceptance=config['actual_server_parent_acceptance'],updated_at=utcnow())
    atomic_json(pr,plan);state['research_stage']['hypotheses']['TR11']['preregistration_sha256']=sha256(pr)
    validate_local(ROOT,config,time.time()+7199)
    validate_stage_job(ROOT,config,policy,state,True,False)
    state.update(updated_at=utcnow(),current_phase='TR11_BASIC_LEARNING_REGISTERED',next_action='Launch sole original TR11<=7200s only after fresh idle authorized GPU check; full parent inheritance, actual16384 additional decisions, no second scientific attempt. Then independent parent/end800BO3 diagnostic.')
    atomic_json(sp,state);print({'science_config':str(cp),'new_raw_research_registered_not_started':True});sys.exit(0)

assert 'TR11' not in state['research_stage']['hypotheses']
stage=state['research_stage'];assert stage['diagnostic_hypotheses_started']==1 and stage['diagnostic_hypotheses_completed']==1
assert stage['consecutive_valid_hypotheses_without_promotion']==5 and stage['regular_raw_runs']==22
parent=ROOT/'runs'/PARENT
audit_run=ROOT/'runs/20261027T122835Z_continuous-parent-full-readiness_e07a7c'
audit=read_json(audit_run/'metrics.json');assert audit['complete'] and audit['actual_unique_PPO_decisions']==BASE
task=stage['engineering_tasks']['CONTINUOUS_PARENT_FULL_STATE_AND_NUMERIC_FIXTURE']
task.update(status='completed',completed_at=utcnow(),metrics_path=(audit_run/'metrics.json').relative_to(ROOT).as_posix(),metrics_sha256=sha256(audit_run/'metrics.json'))
manifest=read_json(parent/'remote-training-manifest.json');training=copy.deepcopy(manifest['training_config'])
training.update(hypothesis_id='TR11',target_decisions=BASE+ADDITIONAL,
    decision_milestones=[BASE+8192,BASE+ADDITIONAL],
    primary_change='Continue one fully inherited parent on one frozen legal opponent to test policy learnability; optimizer/reward/architecture unchanged.',
    success_criteria='New16384actualunique decisions, nonzero policy gradient and independent400BO3perarm terminal-parent gain CI95lower>0 and point>=0.05; diagnostic only, no champion promotion.')
training['league']['fixed_opponents']=[x for x in training['league']['fixed_opponents'] if x['id']=='ppo']
training['league']['weights']={'fixed_diverse':1.,'historical_learner':0.,'latest_frozen_learner':0.,'weakness_training_opponents':0.}
tp=ROOT/'configs/training/tr11_continuous_basic_learning.json';assert not tp.exists();atomic_json(tp,training)
observation=read_json(ROOT/read_json(parent/'latest-remote-observation-reference.json')['path'])
point=observation['files']['checkpoint-commits/index.json']['data']['commits'][-1]
lease=read_json(parent/'remote-job.json')
gpu_ref=read_json(ROOT/'research/autonomy/engineering/latest-gpu-probe-reference.json');gpu=read_json(ROOT/gpu_ref['path'])['selected'];assert gpu is not None
config=copy.deepcopy(read_json(parent/'config.json'))
for key in ['source_clean_checkpoint_recovery','source_inflight','archive_counter_compatibility','local_archive_sources','numeric_reference','source_postcommit_recovery','source_transport_recovery','additional_complete_tail']:
    config.pop(key,None)
config.update(check_variant='continuous_mainline',hypothesis_id='TR11',training_attempt_index=1,
    hypothesis_max_training_attempts=1,maximum_attempts=1,training_wall_seconds=7200,
    original_training_run_id=PARENT,prior_training_seconds=0,
    training_config_template=tp.relative_to(ROOT).as_posix(),training_config_template_sha256=sha256(tp),
    source_league_sha256=sha256(parent/'remote-results/league.json'),
    parent_terminal_evidence={'path':(parent/'remote-terminal.json').relative_to(ROOT).as_posix(),'sha256':sha256(parent/'remote-terminal.json')},
    complete_parent_audit={'path':(audit_run/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(audit_run/'metrics.json')},
    numeric_reference=audit['numeric_reference'],
    parent_evidence={n:sha256(parent/n) for n in ['metrics.json','remote-training-manifest.json','remote-job.json','remote-terminal.json']},
    existing_restore_source={'run_id':PARENT,'manifest_sha256':sha256(parent/'remote-training-manifest.json'),
        'identity':lease['identity'],'lease_epoch':lease['lease_epoch'],
        'checkpoint_reference':point['checkpoint'],'cursor':point['cursor']},
    parent_acceptance_only=False,reserved_future_bytes=1024**3,
    gpu_index=gpu['index'],gpu_uuid=gpu['uuid'],gpu_preflight_evidence={'path':gpu_ref['path'],'sha256':sha256(ROOT/gpu_ref['path'])},
    primary_change=training['primary_change'],success_criteria=training['success_criteria'])
draft=ROOT/'configs/tr11-continuous-basic-learning.draft.json';assert not draft.exists();atomic_json(draft,config)
protocol={'at':utcnow(),'hypothesis_id':'TR11','status':'registered_waiting_actual_parent_route_acceptance',
    'parent_run':PARENT,'parent_checkpoint':point['checkpoint'],'parent_actual_unique_decisions':BASE,
    'parent_selection_reason':'Complete audited optimizer/RNG/CPU sampler and zero-pending state already retained on accepted HDD2 route; no statistically established retreat. Selected for full-state reliability and minimal transfer changes, not TR number or highest noisy score.',
    'new_actual_unique_target':ADDITIONAL,'milestones_actual_unique':[BASE+8192,BASE+ADDITIONAL],
    'training_opponent':training['league']['fixed_opponents'][0],
    'controlled_primary_change':'bounded additional PPO on fixed legal opponent; all inherited algorithm settings unchanged',
    'training_attempts_max':1,'training_seconds_max':7200,'max_research_raw_runs':2,
    'evaluation':{'unit':'complete_BO3','parent_series':400,'endpoint_series':400,'seat_balance':'200/200 each arm',
        'environment_version':2,'BO':3,'policy_seed':231101,'bootstrap_seed':231102,'bootstrap_samples':20000,
        'primary_metric':'terminal-minus-parent series score','learning_signal':'CI95 lower>0 and point gain>=0.05',
        'M1':'health/full-state observation only; not independently tested or selected',
        'official_native_seed_control_exposed':False,'seed_scope':'Policy RNG only; native cg randomness is not exposed by installed official API. Use fresh complete BO3; no external-randomness pairing or exact whole-game replay claim.'},
    'gradient_health':'Nonzero first-minibatch policy gradient, finite optimizer steps; two consecutive zero first-epoch coverage updates stop.',
    'promotion_eligible':False,'confirmation_or_Kaggle_submission_authorized_by_this_diagnostic':False,
    'all_previous_costs_stops_and_final_reserves_preserved':True,
    'resource_limits':{'GPU_count':1,'CPU_quota_cores':2,'memory_GiB':32,'local_GiB_hard':60},
    'prelaunch_capacity_forecast_GiB':{'at_read':state['budget_used']['new_workspace_artifacts_gib'],'additional_upper_bound':1.5,'hard_max':60},
    'engineering_acceptance':{'requested_GPU_job_seconds':300,'training_steps':0,'new_games':0,'actual_full_GPU_CPU_restore_and_archive_required':True}}
assert protocol['prelaunch_capacity_forecast_GiB']['at_read']+1.5<60
protocol_path=ROOT/'research/proposals/continuous_mainline_v1/ACTIVATED_PROTOCOL.json';assert not protocol_path.exists();atomic_json(protocol_path,protocol)
pr=ROOT/'research/autonomy/preregistrations/TR11.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':'TR11','research':True,'final':False,'diagnostic':True,'max_raw_runs':2,
    'allowed_job_kinds':['remote_train_ppo','evaluation'],'config_hashes':[],
    'protocol':{'path':protocol_path.relative_to(ROOT).as_posix(),'sha256':sha256(protocol_path)},
    'training_attempts_max':1,'training_wall_seconds_max':7200,
    'success_criteria':training['success_criteria'],
    'config_binding_amendments':'Only exact actual zero-update server acceptance, completed endpoint spec and fixed evaluation panel binding. No variable/target/sample/seed/time changes.'})
stage['hypotheses']['TR11']={'status':'registered','diagnostic':True,'run_ids':[],
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
accept=copy.deepcopy(config);accept.update(hypothesis_id='CONTINUOUS_SERVER_FULL_PARENT_ACCEPTANCE',
    parent_acceptance_only=True,engineering_only=True,model_selection_forbidden=True,no_training_updates=True,
    training_wall_seconds=300,primary_change='Zero-update full-state GPU/CPU next-output restore and complete parent/milestone archive acceptance.',
    success_criteria='Full127model/97optimizer/allRNG,48real-state CPU/GPU outputs and two fresh-process exact RNG; all parent/milestone objects durable local ACK; no new games or optimizer steps.')
ac=ROOT/'configs/continuous-server-full-parent-acceptance.json';atomic_json(ac,accept)
identity=accept['hypothesis_id'];ap=ROOT/'research/autonomy/preregistrations'/f'{identity}.json'
atomic_json(ap,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['remote_train_ppo'],'requested_wall_seconds_max':300,
    'config_hashes':[canonical_hash(accept)]})
stage['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':ap.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(ap)}
review=ROOT/'research/autonomy/engineering/continuous-mainline-route-review-20261027.json'
atomic_json(review,{'at':utcnow(),'new_hypothesis_id':'TR11',
    'sources':{f.relative_to(ROOT).as_posix():sha256(f) for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts},
    'same_GPU_full_restore_before_any_optimizer':True,'CPU_GPU_parity_before_each_optimizer':True,
    'existing_actual_CPU_sampler':config['CPU_sampler_acceptance'],'existing_actual_ACK_barrier':config['ACK_lag_barrier_acceptance'],
    'archive_outbox_checkpoint_commit_resume_core_unchanged':True,
    'new_milestone_artifacts_use_existing_immutable_object_paths_and_actual_route_acceptance':True,
    'old_TR10_counter_only_compatibility_not_reused_for_new_writer':True,
    'unit_validation':'43 route/accounting/critic/resume tests plus44 archive/checkpoint tests and later33 targeted tests passed; overlap not summed as unique tests.',
    'actual_server_acceptance_required_next':True})
state['shared_server_safety']['continuous_mainline_entrypoint_review']={'path':review.relative_to(ROOT).as_posix(),'sha256':sha256(review)}
state.update(updated_at=utcnow(),current_phase='TR11_ROUTE_ACCEPTANCE_REGISTERED',
    next_action='Run sole300sGPU zero-update full-parent restore/archive acceptance, then bind exact proof before scientific launch. No raw/diagnostic spent until research starts.')
atomic_json(sp,state)
validate_local(ROOT,accept,time.time()+299)
validate_stage_job(ROOT,accept,policy,state,False,False)
# Verify the transport envelope before any remote initialization.
files=trial_source_files(ROOT,ROOT,accept);files.update({n:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for n in ['training_check.py','training_worker.py']})
payload={n:{'base64':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest()} for n,data in files.items()}
frame=len(json.dumps({'files':payload},separators=(',',':')).encode())
assert frame+24000<1024**2
print({'parent':PARENT,'new_unique_target':ADDITIONAL,'research_raw_remaining':2,
       'acceptance_config':str(ac),'source_frame_bytes':frame,'scientific_training_started':False})
