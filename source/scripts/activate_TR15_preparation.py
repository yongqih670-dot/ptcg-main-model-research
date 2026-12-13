"""Register fixed science/protected budgets, then only necessary preparation jobs."""
from pathlib import Path
from datetime import datetime,timezone
import copy,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow
from ptcg_lab.tr15_scope import AUTH,BASE,TARGET
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=ROOT/'research/autonomy/activations/TR15-selfplay-100000-20261101';V=ROOT/'research/framework_optimization/v3_tr13'
sp=ROOT/'research/autonomy/state.json';state=read_json(sp);policy_path=ROOT/'research/autonomy/policy.json';policy=read_json(policy_path)
assert not state.get('active_job') and not state.get('active_run_id') and 'TR15' not in state['forward_phases']
previous=state['forward_phases']['TR14'];assert previous['status']=='complete' and previous['actual_unique']==BASE
validate_no_unreconciled_remote(ROOT,state)
assert read_json(V/'reports/CONTINUATION.json')['active_local_controller'] is None
def ref(p):
 p=Path(p);p=p if p.is_absolute() else ROOT/p
 return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
# Book only the newly incurred engineering continuation cost; preserve prior receipts.
total=read_json(V/'reports/SUPPORT_LEDGER.json')['conservative_charged_CPU_job_seconds']
already=state['support_cost_aggregations'][V.as_posix()]['CPU_seconds'];delta=total-already
assert 0<=delta<12*3600 and total<=12*3600
charged=D/'FRAMEWORK_CONTINUATION_CPU_AGGREGATED.json';atomic_json(charged,{'at':utcnow(),'old_already_charged_CPU_seconds':already,
 'new_cumulative_CPU_seconds':total,'additional_CPU_seconds_charged_once':delta,'original_base_aggregation_not_modified':True,
 'source_support_ledger':ref(V/'reports/SUPPORT_LEDGER.json'),'source_final_report':ref(V/'reports/FINAL.json')})
state['budget_used']['cpu_job_wall_hours']+=delta/3600
state.setdefault('support_cost_aggregations',{})[(V/'resumptions/20261101T080300Z').as_posix()]={'at':utcnow(),'CPU_seconds':delta,'cumulative_family_CPU_seconds':total,'evidence':ref(charged),'charged_exactly_once':True}
baseline=copy.deepcopy(state['budget_used']);b=policy['budget']
assert b['gpu_job_wall_hours_max']-8-baseline['gpu_job_wall_hours']>=20 and b['cpu_job_wall_hours_max']-12-baseline['cpu_job_wall_hours']>=8
assert b['executed_research_experiments_max']-6-baseline['executed_research_experiments']>=5
training=read_json(ROOT/'research/autonomy/TR14-training-frozen.json')
training.update(hypothesis_id='TR15',target_decisions=TARGET,decision_milestones=[TARGET],
 primary_change='Change training opponents from fixed public policy to latest frozen self policy; add100000 effective unique decisions from complete TR14 endpoint307037.',
 success_criteria='Stop at fixed407037 whole-update boundary; frozen independent endpoint evaluation; no extra fixed-training control or automatic promotion.')
training['league']['weights']={'fixed_diverse':0.,'historical_learner':0.,'latest_frozen_learner':1.,'weakness_training_opponents':0.}
tp=ROOT/'research/autonomy/TR15-training-frozen.json';atomic_json(tp,training)
primary='runs/'+previous['evaluation_runs']['primary'];panel='runs/'+previous['evaluation_runs']['development']
pc=read_json(ROOT/primary/'config.json');dc=read_json(ROOT/panel/'config.json');old_primary=read_series(ROOT/primary/'series.jsonl');old_panel=read_series(ROOT/panel/'series.jsonl')
assert len(old_primary)==1600 and len(old_panel)==800 and sum(r['candidate_seat']==0 for r in old_primary)==800
for c in dc['matchups']:
 rows=[r for r in old_panel if r['cell_id']==c['cell_id']];assert len(rows)==100 and sum(r['candidate_seat']==0 for r in rows)==50
for row in old_primary+old_panel:assert row['statuses']==['DONE','DONE'] and not row['error'] and not row['policy_invalid_count'] and not row['internal_random_fallback_count']
frozen={'at':utcnow(),'phase':'TR15','training_started':False,
 'primary_reference':{'BO3':1600,'candidate_seats':[800,800],'cell':'endpoint-vs-ppo','config':ref(primary+'/config.json'),'rows':ref(primary+'/series.jsonl')},
 'development_reference':{'BO3':800,'config':ref(panel+'/config.json'),'rows':ref(panel+'/series.jsonl')},
 'endpoint_primary_cell':dict(pc['matchups'][0],candidate='FIXED_TR15_ENDPOINT_AFTER_VOLUME_COMPLETION'),
 'endpoint_development_cells':[dict(c,candidate='FIXED_TR15_ENDPOINT_AFTER_VOLUME_COMPLETION') for c in dc['matchups']],
 'new_endpoint_reliability_BO3':50,'new_endpoint_BO3_total':2450,'policy_seed':2026103000,'bootstrap_samples':20000,'bootstrap_seed':2026103001,
 'primary_gate':{'gain_at_least':.05,'95CI_lower_strictly_positive':True},'unpaired_complete_BO3_bootstrap':True,
 'native_environment_seed_not_exposed':True,'no_sample_extension_checkpoint_selection_final_pool_or_automatic_promotion':True}
fp=ROOT/'research/autonomy/TR15_EVALUATION_FROZEN.json';atomic_json(fp,frozen)
protocol={'at':utcnow(),'phase':'TR15','authority':AUTH,'scientific_parent':'TR14 v41','parent_unique':BASE,'parent_updates':41,'inherited_pending':0,
 'additional_unique':100000,'absolute_target':TARGET,'accounting':'unique_successful_first_epoch_coverage_v1','whole_update_overshoot_reported':True,
 'training':ref(tp),'evaluation':ref(fp),'checkpoint_profile':ref('research/autonomy/framework-v2-checkpoint-cadence.json'),
 'selfplay':{'opponent':'latest frozen own snapshot','refresh':'after complete PPO commit only','fixed_throughout_complete_BO3':True,
 'opponent_actions':'existing accepted FrozenOpponent greedy=True','learner_sampling_unchanged':True,'selfplay_internal_winrate_not_strength_evidence':True},
 'attribution':'Training amount and opponent distribution both change; no extra fixed-opponent training control, so they cannot be strictly separated.',
 'framework_delivery':ref(D/'DELIVERY_VERIFIED.json'),'mandatory_native_GPU_difference_before_science':True,'AMP':False,
 'GPU_hours_max':20,'CPU_hours_max':8,'combined_hours_max':28,'raw_limits':{'training_run_ids':2,'evaluation_run_ids':3,'engineering_run_ids':8},
 'job_limits':{'training_net_seconds':28800,'evaluation_seconds':21600,'local_engineering_seconds':1800,'new_full_native_GPU_engineering_seconds':5400,'attempts_per_raw':1},
 'engineering_window_reason':'Latest v41 contains42 frozen snapshots and full RNG/optimizer; original4MiB/s multiple full hash/restore passes and actual CUDA interruption need a newly signed finite window. No old deadline extended.',
 'single_GPU4_7_dynamic4_2_1CPU_memory48GiB_shared_protection':True,'local_capacity200_160_free20':True,'server_capacity80_64_free20_unchanged':True,
 'final_GPU8_CPU12_raw6_protected':True,'full_data_local_server_only':True,'no_promotion_submission_or_final_pool':True}
pp=ROOT/'research/autonomy/TR15_PROTOCOL.json';atomic_json(pp,protocol)
phase={'authority':AUTH,'status':'preparing','activated_at':utcnow(),'baseline_budget_used':baseline,'protocol':ref(pp),
 'GPU_hours_max':20,'CPU_hours_max':8,'combined_hours_max':28,'raw_limits':protocol['raw_limits'],'training_run_ids':[],'evaluation_run_ids':[],'engineering_run_ids':[],
 'latest_full_state_source':previous['latest_full_state_source'],'latest_full_state_audit':previous['latest_full_state_audit'],
 'latest_archive_catalog':previous['latest_archive_catalog'],'accepted_sources':[previous['accepted_sources'][-1]],
 'actual_unique':BASE,'actual_additional_unique':0,'latest_pending_decisions':0,'evaluation_protocol':ref(fp),
 'require_exact_restored_GPU_state':True,'native_GPU_acceptance':None,'framework_v3_acceptance_pending':True,
 'capacity_preparation_pending':True,'original_Goal_not_resumed':True,'source_phase_TR14_closed':True}
for key in ['active_clock_authorization','resource_authority','resource_profile','native_zero_run_id','GPU_cursor_difference']:
 phase[key]=previous[key]
prep=(datetime.now(timezone.utc)-datetime.fromisoformat(read_json(ROOT/AUTH['path'])['at'])).total_seconds()
state['budget_used']['cpu_job_wall_hours']+=prep/3600
atomic_json(D/'PREPARATION_CPU_ACCOUNTING.json',{'at':utcnow(),'pre_activation_actual_wall_CPU_seconds':prep,'already_aggregated':True,'no_shared_wait_credit':True})
phase['preparation_CPU_accounting']=ref(D/'PREPARATION_CPU_ACCOUNTING.json')
state['forward_phases']['TR15']=phase;state.update(status='authorized_preparing',current_phase='TR15_capacity_and_native_difference_preparation',updated_at=utcnow(),
 next_action='Lossless closed data capacity preparation, latest v41 CPU check, necessary new-framework native/GPU/selfplay interruption acceptance; then fixed+100000 selfplay and2450BO3 evaluation.')
policy['forward_authorizations']['TR15_selfplay_new_framework']=AUTH
policy['execution']['forward_phase_overrides']['TR15']={'authority':AUTH,'GPU_hours':20,'CPU_hours':8,'combined_hours':28,
 'training_job_seconds_max':28800,'evaluation_job_seconds_max':21600,'local_engineering_job_seconds_max':1800,'native_GPU_engineering_job_seconds_max':5400,
 'single_raw_attempts_max':1,'only_registered_phase_jobs':True}
policy['policy_version']='2026-11-01-v11-TR15-preparing'
atomic_json(policy_path,policy);atomic_json(sp,state)
atomic_json(ROOT/'research/autonomy/TR15-approved-configurations.json',{'authority':AUTH,'configs':{}})
continuation=read_json(ROOT/'research/autonomy/latest-continuation.json');continuation.update(at=utcnow(),TR15=phase,current_phase=state['current_phase'],active_run_id=None,budget_snapshot=state['budget_used'],next_action=state['next_action'])
atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
with (ROOT/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:
 f.write('\n\n## 22. 2026-11-01 Directly confirmed TR15 new-framework frozen self-play\n\nFrom complete TR14 v41/307037/pending0, add100000 effective unique successful first-epoch decisions to407037 then stop and frozen2450BO3 endpoint evaluation vs reused TR14 parent. Opponent is the latest frozen own policy using the existing FrozenOpponent greedy action mode; refresh after full PPO commit only, fixed across whole BO3. PPO/deck/precision unchanged, AMP off. No extra fixed-training control; amount and opponent effects cannot be strictly separated; selfplay internal scores are not strength evidence.\n\nUse the delivered local v3 switches exactly (capacity_transaction=False); local-only evidence reused, mandatory actual server/native/GPU interrupted PPO and snapshot refresh/restore difference acceptance gates scientific launch. New20GPU/8CPU/28combined hours are allocated inside unchanged original ordinary totals and final8GPU/12CPU/6raw protection. Train2/eval3/engineering8 raw, one attempt each; train8h net, eval6h, local/CPU engineering1800s, newly registered full latest-v41 GPU engineering5400s justified by actual hash/restore payload. Old tickets not extended. Two reliable points,800second commits and only proven shared-wait credit persist.\n\nLocal200/160/free20GiB, server80/64/free20GiB, HDD2 sole write root unchanged. Closed complete trajectories may follow existing lossless full-hash+ACK archival only when no current recovery dependency exists; encoded complete bytes retained both local and server before releasing uncompressed copies. Model/optimizer/checkpoints/experiment records retained. Single GPU4-7, dynamic4/2/1CPU and48GiB, shared protection. TR12/TR13/TR14/LM02 remain closed, no Goal/chat/subagent/heartbeat or publication. Receipts: activations/TR15-selfplay-100000-20261101/.\n')
with (ROOT/'AGENTS.md').open('a',encoding='utf-8') as f:f.write('\n2026-11-01 forward entry: CURRENT_GOAL section22/direct TR15 confirmation authorizes only this frozen-selfplay/new-v3 stage, after necessary native/GPU recovery acceptance; all old stages remain closed. Capacity200/160 local and80/64 server/free20GiB, original final reserves, sole controller and no new Goal/chat/agent/heartbeat persist.\n')
atomic_json(D/'ACTIVATION_RECEIPT.json',{'at':utcnow(),'authority':AUTH,'protocol':ref(pp),'policy':ref(policy_path),
 'old_framework_continuation_CPU_seconds_booked_once':delta,'new_preparation_CPU_seconds':prep,'science_not_launched':True,
 'ordinary_GPU_hours_available':112-state['budget_used']['gpu_job_wall_hours'],'ordinary_CPU_hours_available':48-state['budget_used']['cpu_job_wall_hours']})
print({'phase':'TR15','target':TARGET,'prior_framework_additional_CPU_hours':delta/3600,'preparation_CPU_hours':prep/3600,'scientific_launch_pending_native_acceptance':True})
