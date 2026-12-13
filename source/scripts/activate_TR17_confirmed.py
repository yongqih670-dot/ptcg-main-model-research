"""Activate the directly confirmed, fixed-science TR17 A/B stage only."""
from pathlib import Path
import copy,json,math,shutil,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
PLAN=ROOT/'research/proposals/TR17_full_scheme_AB_20261104'
DEST=ROOT/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
assert not DEST.exists();DEST.mkdir()
started=time.monotonic();atomic_json(DEST/'PREPARATION_STARTED.json',{'at':utcnow(),'monotonic':started,'unix':time.time(),
 'scope':'One existing main controller; implementation and necessary engineering before scientific training'})
manifest=read_json(PLAN/'PLAN_MANIFEST.json');assert sha256(PLAN/'PLAN_MANIFEST.json')=='f868b8639777d20d66cbb188965ce8b97fafdbaa51dad6c3ef0ec37de4f41b60'
for item in manifest['files']:
 assert sha256(ROOT/item['path'])==item['sha256'] and (ROOT/item['path']).stat().st_size==item['bytes']
s=read_json(ROOT/'research/autonomy/state.json');policy=read_json(ROOT/'research/autonomy/policy.json')
validate_no_unreconciled_remote(ROOT,s)
assert not s.get('active_job') and not s.get('active_run_id') and 'TR17' not in s['forward_phases']
assert not (ROOT/'research/autonomy/job.lock').exists()
assert not (ROOT/'research/autonomy/activations/TR16-volume-600000-20261102/executor.lock').exists()
assert s['forward_phases']['TR16']['status']=='complete' and s['forward_phases']['TR16']['actual_unique']==839120
old_phases=copy.deepcopy(s['forward_phases']);baseline=copy.deepcopy(s['budget_used']);before={}
names=['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json',
 'research/autonomy/CURRENT_VOLUME.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md','scripts/run_experiment.py']
names += [x.relative_to(ROOT).as_posix() for x in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in x.parts]
for name in names:
 src=ROOT/name;dst=DEST/'before-activation'/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
 assert sha256(src)==sha256(dst);before[name]=sha256(dst)
authority_path=ROOT/'research/autonomy/authorizations/TR17-full-scheme-AB-confirmed-20261104.json';assert not authority_path.exists()
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
atomic_json(authority_path,{'at':utcnow(),'source':'Direct user confirmation in sole primary-controller chat',
 'question_item_id':'call_533e4db2c06147b98b59b08149a6b27b/0','user_reply':'确认按该TR17方案执行',
 'confirmed_scope':'From TR16v107/839120 independent A(original) and B(teacher history+zone+GRU), single-GPU serial, each+100000 effective unique; real difference acceptance first; C/A/B frozen9750BO3 after both endpoints sealed.',
 'plan_manifest':ref(PLAN/'PLAN_MANIFEST.json'),'side_quote_provenance_only':ref(PLAN/'USER_AUTHORIZATION.json'),
 'side_ephemeral_read_unavailable_but_now_directly_confirmed':True,
 'initial_GPU_hours':72,'initial_CPU_hours':24,'initial_total_raw':28,
 'automatic_prospective_compute_raw_and_bounded_new_ticket_time_increases':True,
 'remaining_measured_cost_margin':1.3,'science_per_arm_fixed':100000,'nominal_lineage_endpoint_per_arm':939120,
 'old_pending4174_preserved_but_excluded_both_arms':True,
 'single_GPU4_7_original_hardware_shares_shared_protection':True,
 'checkpoint_maximum_reliable_completed_gap_seconds':800,'original_final_reserves_GPU_CPU_raw':[8,12,6],
 'no_new_Goal_chat_agent_heartbeat_or_second_controller':True,'no_paid_cloud_no_final_pool_no_automatic_promotion_submission':True,
 'full_training_recovery_data_local_server_only':True})
AUTH=ref(authority_path)
for name in ('protocol.json','arm_A.json','arm_B.json','budget_policy.json','INPUT_BINDINGS.json','PLAN.md','PLAN_MANIFEST.json'):
 dst=DEST/'frozen-design'/name;dst.parent.mkdir(exist_ok=True);shutil.copyfile(PLAN/name,dst);assert sha256(dst)==sha256(PLAN/name)
old=s['forward_phases']['TR16'];budget=read_json(PLAN/'budget_policy.json')
policy['budget'].update(gpu_job_wall_hours_max=math.ceil(max(policy['budget']['gpu_job_wall_hours_max'],baseline['gpu_job_wall_hours']+72+8)),
 cpu_job_wall_hours_max=math.ceil(max(policy['budget']['cpu_job_wall_hours_max'],baseline['cpu_job_wall_hours']+24+12)),
 executed_research_experiments_max=max(policy['budget']['executed_research_experiments_max'],baseline['executed_research_experiments']+28+6))
policy['policy_version']='2026-11-04-TR17-direct-full-scheme-AB'
policy.setdefault('forward_authorizations',{})['TR17_full_scheme_AB']=AUTH
phase={'authority':AUTH,'status':'preparing','activated_at':utcnow(),'baseline_budget_used':baseline,
 'protocol':ref(DEST/'frozen-design/protocol.json'),'budget_policy':ref(DEST/'frozen-design/budget_policy.json'),
 'arm_designs':{arm:ref(DEST/'frozen-design'/f'arm_{arm}.json') for arm in ('A','B')},
 'parent_source_run_id':old['latest_full_state_source'],'parent_version':107,'parent_effective_unique':839120,
 'parent_full_state_audit':old['latest_full_state_audit'],'parent_archive_catalog':old['latest_archive_catalog'],
 'excluded_preserved_parent_pending':4174,'GPU_hours_max':72,'CPU_hours_max':24,'combined_hours_max':96,
 'raw_limits':{'A_training_run_ids':3,'B_training_run_ids':8,'engineering_run_ids':8,'evaluation_run_ids':9},
 'training_run_ids':[],'A_training_run_ids':[],'B_training_run_ids':[],'engineering_run_ids':[],'evaluation_run_ids':[],
 'arms':{arm:{'status':'engineering_pending','new_unique_target':100000,'parent_effective_unique':839120,
  'nominal_lineage_endpoint':939120,'actual_new_unique':0,'scientific_training_started':False,
  'runtime_and_start_state_not_frozen':True} for arm in ('A','B')},
 'scientific_training_started':False,'scientific_training_admitted':False,'both_arm_acceptance_required_before_A':True,
 'automatic_budget_amendments_authorized':True,'budget_amendments':[],
 'resource_authority':old['resource_authority'],'resource_profile':old['resource_profile'],
 'server_storage_profile':'existing240/200GiB, fresh ticket/root/capacity difference still pending',
 'physical_free_GiB_min':20,'known_TR16_cadence_bug_must_be_resolved_before_science':True,
 'full_original_recovery_evidence_reuse_only_necessary_differences':True,
 'original_Goal_not_resumed':True,'prior_stages_remain_closed':True,
 'no_AMP_no_additional_science_seed_no_final_pool_promotion_submission':True,
 'controller_thread_id':'00000000-0000-0000-0000-eae5e339ca7f',
 'next_action':'Implement opt-in teacher full scheme and protected TR17 runtime, complete both-arm native/CUDA/recurrent/partial-PPO/cadence/capacity acceptance, then freeze runtime and scientific fork starts.'}
s['forward_phases']['TR17']=phase
s.update(status='active',current_phase='TR17_IMPLEMENTATION_AND_DIFFERENCE_ACCEPTANCE',updated_at=utcnow(),next_action=phase['next_action'])
# Charge only a conservative finite pre-activation preparation allowance; old
# user-confirmation waiting is not charged as an execution interval.
cost=DEST/'INITIAL_PREPARATION_CPU_ACCOUNTING.json';seconds=120+(time.monotonic()-started)
atomic_json(cost,{'at':utcnow(),'CPU_job_seconds_conservative':seconds,'posted_once':True,
 'prior_read_only_preparation_allowance_seconds':120,'activation_elapsed_seconds':time.monotonic()-started,
 'no_user_confirmation_wait_charged':True,'new_compute_raw':False})
s['budget_used']['cpu_job_wall_hours']+=seconds/3600;phase['initial_preparation_CPU']=ref(cost)
assert all(s['forward_phases'][key]==value for key,value in old_phases.items())
assert s['budget_used']['gpu_job_wall_hours']==baseline['gpu_job_wall_hours']
assert s['budget_used']['executed_research_experiments']==baseline['executed_research_experiments']
registry=ROOT/'research/autonomy/TR17-approved-configurations.json';assert not registry.exists()
atomic_json(registry,{'authority':AUTH,'configs':{},'only_existing_sole_controller_may_register':True})
atomic_json(ROOT/'research/autonomy/policy.json',policy);atomic_json(ROOT/'research/autonomy/state.json',s)
cp=ROOT/'research/autonomy/latest-continuation.json';c=read_json(cp)
c.update(at=utcnow(),current_phase=s['current_phase'],TR17=phase,active_run_id=None,active_job_identity=None,
 active_exec_session_id=None,observed_active_stage='TR17_engineering_preparing',budget_snapshot=s['budget_used'],next_action=s['next_action'])
atomic_json(cp,c)
with (ROOT/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:
 f.write('\n\n## 27. 2026-11-04 Directly confirmed TR17 full-scheme A/B\n\nDirect primary-chat answer to call_533e4db2c06147b98b59b08149a6b27b/0: 确认按该TR17方案执行. Frozen plan manifest f868b8639777d20d66cbb188965ce8b97fafdbaa51dad6c3ef0ec37de4f41b60 authorizes separate A(original)/B(teacher history+zone+GRU) forks from TR16v107/839120, each+100000 effective unique, single-GPU serial A then B after both real acceptances. Preserve/exclude old4174 pending and independently seed/namespaced IDs; do not sum branch lineages. Seal both endpoints before newC/A/B9750BO3 fixed evaluation and original frozen B-A5pp/CI and relativeC reliability/regression guards. Initial72GPU/24CPU/28raw, project caps recomputed from real old usage plus allocation and final8GPU/12CPU/6raw reserves; prospective measured-cost+30% compute/raw/bounded-new-ticket amendments automatically authorized, no repeated raw-extension question. Fixed science quantity/hardware entitlements/sharing/800second reliable commits/ownedHDD2/free20GiB/oneheavy/onecontroller remain. No new Goal/chat/agent/heartbeat, paid cloud, final pool, automatic champion/submission or full archive upload. Earlier stages remain closed and original Goal paused. Design/input review is not native/CUDA/sequence acceptance. Resolve known archive-cadence startup bug before science. Authority: authorizations/TR17-full-scheme-AB-confirmed-20261104.json; activation: activations/TR17-full-scheme-AB-20261104/.\n')
with (ROOT/'AGENTS.md').open('a',encoding='utf-8') as f:
 f.write('\n2026-11-04 TR17 direct confirmation: CURRENT_GOAL section27 authorizes fixed A/B+100000 each fromTR16v107, single-GPU serial after both-arm real engineering acceptance, then frozen9750BO3. Necessary prospective compute/raw/bounded-ticket increases automatically authorized by measured remaining cost+30%; fixed science/hardware/sharing/800s checkpoint/final reserves preserved. No Goal/chat/agents/heartbeat. Old stages stay closed.\n')
atomic_json(DEST/'ACTIVATION_RECEIPT.json',{'at':utcnow(),'complete':True,'authority':AUTH,'before_original_bytes':before,
 'frozen_design_manifest':ref(DEST/'frozen-design/PLAN_MANIFEST.json'),'numeric_project_caps':policy['budget'],
 'old_phases_GPU_charges_and_raw_counts_unchanged':True,'CPU_preparation':ref(cost),
 'scientific_training_started':False,'new_GPU_CPU_acceptance_passed':False,
 'current_runtime_sources_frozen':False,'no_new_Goal_chat_agent_heartbeat':True})
print(json.dumps({'activated':True,'authority':AUTH,'project_GPU_CPU_raw_caps':[policy['budget']['gpu_job_wall_hours_max'],policy['budget']['cpu_job_wall_hours_max'],policy['budget']['executed_research_experiments_max']],
 'stage_GPU_CPU':[72,24],'science_admitted':False,'prior_stages_unchanged':True},ensure_ascii=False))
