"""Activate only the directly approved one-raw numerical supplement."""
from pathlib import Path
import copy,json,shutil,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.tr16_acceptance_reuse import validate_local
D=R/'research/autonomy/activations/TR16-volume-600000-20261102';F=D/'confirmed-revision-20261103/zero-start'
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
began=time.monotonic();s=read_json(R/'research/autonomy/state.json');validate_no_unreconciled_remote(R,s)
p=s['forward_phases']['TR16'];policy=read_json(R/'research/autonomy/policy.json')
assert not s.get('active_job') and not s.get('active_run_id') and not (D/'executor.lock').exists()
assert len(p['training_run_ids'])==3 and p['raw_limits']=={'training_run_ids':9,'evaluation_run_ids':3,'engineering_run_ids':5}
assert p['actual_unique']==520633 and p['latest_pending_decisions']==6430
assert (p['GPU_hours_max'],p['CPU_hours_max'],p['combined_hours_max'])==(70,13,83)
assert (policy['budget']['gpu_job_wall_hours_max'],policy['budget']['cpu_job_wall_hours_max'],policy['budget']['executed_research_experiments_max'])==(139,60,73)
validate_local(R,p['acceptance_reuse']);assert read_json(F/'DIFFERENCE_ACCEPTED.json')['complete']
for name in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md','research/autonomy/activations/TR16-volume-600000-20261102/executor-source-manifest.json']:
 target=F/'before-extra-training-raw'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(R/name,target)
auth=R/'research/autonomy/authorizations/TR16-single-training-raw-20261103.json';assert not auth.exists()
atomic_json(auth,{'at':utcnow(),'source':'Direct primary-chat reply to call_ca740b09e99f452db2ca4b570ce8db28/0',
 'user_answer':'允许补这1个训练raw并继续','scope':'One additional bounded training raw only, then existing fixed endpoint evaluation from complete v68',
 'TR16_training_raw_max_before':9,'TR16_training_raw_max_after':10,'project_research_raw_max_before':73,'project_research_raw_max_after':74,
 'attempts_per_raw':1,'GPU_project_hours_unchanged':139,'CPU_project_hours_unchanged':60,'GPU_stage_hours_unchanged':70,
 'CPU_stage_hours_unchanged':13,'combined_stage_hours_unchanged':83,'engineering_raw_max_unchanged':5,'evaluation_raw_max_unchanged':3,
 'local240_200_server240_200_free20_unchanged':True,'final_GPU8_CPU12_raw6_unchanged':True,'training_net_seconds_max':28800,
 'fixed_safety_window_seconds':86400,'latest_v68_source':'20261102T234335Z_tr16-s002_45497b','latest_unique':520633,'pending':6430,
 'fixed_absolute_target':1007152,'failed_raw_and_fees_preserved':'20261103T045209Z_tr16-s003_7bd118','repair_review':p['zero_start_repair_review'],
 'all_science_precision_shared_resource_and_sole_controller_boundaries_unchanged':True,'no_new_Goal_chat_agent_heartbeat':True})
old_plan=read_json(R/p['continuation_plan']['path']);plan=copy.deepcopy(old_plan);plan.update(at=utcnow(),planned_train_segments=10,zero_start_raw_supplement=ref(auth))
plan['research_raw'].update(project_max_prepared=74,training_raw_reserved=10,no_automatic_raw_beyond_explicit_maximum_or_retry=True)
atomic_json(F/'STAGE_PLAN.json',plan)
history_before=copy.deepcopy({k:v for k,v in s['forward_phases'].items() if k!='TR16'});old_GPU=s['budget_used']['gpu_job_wall_hours'];old_raw=s['budget_used']['executed_research_experiments']
p['raw_limits']['training_run_ids']=10;p.update(zero_start_repair_authority=ref(auth),continuation_plan=ref(F/'STAGE_PLAN.json'),
 next_segment_admission='fresh_forecast_then_latest_exact_GPU_restore',zero_start_raw_supplement_activated=True)
policy['budget']['executed_research_experiments_max']=74;policy['forward_authorizations']['TR16_single_training_raw']=ref(auth)
policy['policy_version']='2026-11-03-TR16-single-zero-start-training-raw-supplement'
cost=F/'EXTRA_RAW_ACTIVATION_CPU.json';elapsed=time.monotonic()-began;atomic_json(cost,{'at':utcnow(),'CPU_seconds':elapsed,'posted_once':True})
s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;p['extra_raw_activation_CPU']=ref(cost)
s.update(status='active',updated_at=utcnow(),current_phase='TR16_v68_after_clock_launch_ready',next_action='Launch reviewed finite controller from v68/520633/pending6430; fresh admission and exact latest CUDA/model/optimizer/all-RNG before new work. Remaining authorized segments004..010 maximum, then fixed1007152 endpoint evaluation.')
atomic_json(R/'research/autonomy/policy.json',policy);atomic_json(R/'research/autonomy/state.json',s)
c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=p,budget_snapshot=s['budget_used'],remote_job=s['remote_job'],active_run_id=None);atomic_json(R/'research/autonomy/latest-continuation.json',c)
assert history_before=={k:v for k,v in s['forward_phases'].items() if k!='TR16'} and old_GPU==s['budget_used']['gpu_job_wall_hours'] and old_raw==s['budget_used']['executed_research_experiments']
with (R/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:f.write('\n\n2026-11-03 direct single-training-raw confirmation: "允许补这1个训练raw并继续" authorizes only TR16 training raw9->10 and project research raw73->74. Original failed raw003/22.532GPU seconds and all counts/costs remain. Project139GPU/60CPU, TR16 70GPU/13CPU/83h, engineering5/evaluation3, all final reserves, capacity/free-space/sharing/net8h/safety24h/scientific settings unchanged. Clock240 difference passed26 tests and actual isolated CPU checks with signed192/240 tickets; latest science remains complete v68/520633/pending6430. Resume segments004..010 maximum then fixed1007152 endpoint evaluation, no automatic extra raw/attempt. Authority: authorizations/TR16-single-training-raw-20261103.json.\n')
with (R/'AGENTS.md').open('a',encoding='utf-8') as f:f.write('\n2026-11-03 direct single-training-raw supplement: TR16 train9->10, projectresearchraw73->74 only. Latest v68 continuation after proven clock240 fix; failed raw003/costs retained. Section24 compute/capacity/final reserves/sole-controller boundaries unchanged.\n')
names=[x.relative_to(R).as_posix() for x in (R/'ptcg_lab').rglob('*.py') if '__pycache__' not in x.parts]
names+=['scripts/execute_TR16.py','scripts/run_experiment.py','scripts/TR16_confirmed_executor.py','scripts/TR16_after_clock_entry.py','scripts/TR16_confirmed_preflight.py','scripts/TR16_finite_executor.py','scripts/launch_TR16_confirmed.py','research/autonomy/preparations/TR16-volume-600000-20261102/admission.py',ref(auth)['path']]
atomic_json(D/'executor-source-manifest.json',{'at':utcnow(),'purpose':'Directly authorized fixed-v68 continuation after signed240GiB clock fix; segments004..010 maximum then frozen evaluation','files':{n:sha256(R/n) for n in sorted(set(names))}})
atomic_json(F/'EXTRA_RAW_ACTIVATED.json',{'at':utcnow(),'authority':ref(auth),'source_manifest':ref(D/'executor-source-manifest.json'),
 'failed_fee_and_counter_preserved':True,'old_phases_unchanged':True,'remaining_training_raw':7,'new_GPU_or_CPU_budget':False,'new_science_started':False})
print(json.dumps({'authorized':True,'remaining_training_raw':7,'project_research_raw_max':74,'science_parent':520633,'GPU_CPU_caps_unchanged':True}))
