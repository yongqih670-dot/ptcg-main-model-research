"""Direct one-raw supplement after the proven full dependency restoration."""
from pathlib import Path
import copy,json,shutil,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.tr16_acceptance_reuse import validate_local
D=R/'research/autonomy/activations/TR16-volume-600000-20261102';F=D/'confirmed-revision-20261103/dependency-repair'
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
began=time.monotonic();s=read_json(R/'research/autonomy/state.json');validate_no_unreconciled_remote(R,s);p=s['forward_phases']['TR16'];policy=read_json(R/'research/autonomy/policy.json')
assert not s.get('active_job') and not s.get('active_run_id') and not (D/'executor.lock').exists()
assert len(p['training_run_ids'])==4 and p['raw_limits']=={'training_run_ids':10,'evaluation_run_ids':3,'engineering_run_ids':5}
assert (p['actual_unique'],p['latest_pending_decisions'])==(520633,6430)
assert (policy['budget']['gpu_job_wall_hours_max'],policy['budget']['cpu_job_wall_hours_max'],policy['budget']['executed_research_experiments_max'])==(139,60,74)
validate_local(R,p['acceptance_reuse']);assert read_json(F/'DIFFERENCES_ACCEPTED.json')['complete']
for name in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md','research/autonomy/activations/TR16-volume-600000-20261102/executor-source-manifest.json']:
 dest=F/'before-single-raw'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(R/name,dest)
a=R/'research/autonomy/authorizations/TR16-dependency-single-training-raw-20261103.json';assert not a.exists()
atomic_json(a,{'at':utcnow(),'source':'Direct primary-chat reply to call_76ed13368cde432ab887d6e960f3711c/0',
 'user_answer':'允许补这1个训练raw并继续','scope':'Only one additional bounded training raw after full dependency restoration and actual CPU prepare acceptance',
 'TR16_training_raw_max_before':10,'TR16_training_raw_max_after':11,'project_research_raw_max_before':74,'project_research_raw_max_after':75,
 'attempts_per_raw':1,'GPU_project_hours_unchanged':139,'CPU_project_hours_unchanged':60,'GPU_stage_hours_unchanged':70,'CPU_stage_hours_unchanged':13,
 'combined_stage_hours_unchanged':83,'engineering_raw_max_unchanged':5,'evaluation_raw_max_unchanged':3,'all_capacity_sharing_and_final_reserves_unchanged':True,
 'source_run_id':p['latest_full_state_source'],'latest_version':68,'actual_unique':520633,'pending':6430,'fixed_endpoint':1007152,
 'failed_raw_and_fees_preserved':'20261103T051601Z_tr16-s004_6c279c','review':p['dependency_continuation_review'],'training_net_seconds_max':28800,
 'fixed_safety_window_seconds':86400,'no_new_Goal_chat_agent_heartbeat':True})
plan=copy.deepcopy(read_json(R/p['continuation_plan']['path']));plan.update(at=utcnow(),planned_train_segments=11,dependency_single_raw_authority=ref(a))
plan['research_raw'].update(project_max_prepared=75,training_raw_reserved=11)
atomic_json(F/'STAGE_PLAN.json',plan)
p['raw_limits']['training_run_ids']=11;p.update(dependency_repair_authority=ref(a),continuation_plan=ref(F/'STAGE_PLAN.json'),next_segment_admission='fresh_forecast_then_exact_latest_GPU_restore')
policy['budget']['executed_research_experiments_max']=75;policy['forward_authorizations']['TR16_dependency_single_training_raw']=ref(a)
policy['policy_version']='2026-11-03-TR16-full-dependency-single-training-raw'
cost=F/'RAW_ACTIVATION_CPU.json';elapsed=time.monotonic()-began;atomic_json(cost,{'at':utcnow(),'CPU_seconds':elapsed,'posted_once':True})
s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;p['dependency_raw_activation_CPU']=ref(cost)
s.update(status='active',current_phase='TR16_v68_full_dependency_launch_ready',updated_at=utcnow(),next_action='Fresh forecast then actual GPU/model/optimizer/all-RNG from complete v68; remaining segments005..011 maximum to fixed1007152 followed by frozen endpoint evaluation. Full original dependencies and lossless bounded source transport accepted.')
atomic_json(R/'research/autonomy/policy.json',policy);atomic_json(R/'research/autonomy/state.json',s)
c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=p,budget_snapshot=s['budget_used'],active_run_id=None);atomic_json(R/'research/autonomy/latest-continuation.json',c)
with (R/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:f.write('\n\n2026-11-03 direct dependency-repair single-raw confirmation: "允许补这1个训练raw并继续" authorizes only train10->11/projectresearchraw74->75. Original failed raw004/54.25GPU seconds remain. All section24 compute, CPU engineering5/eval3, final reserves, storage, sharing, net8h/safety24h and science boundaries unchanged. Full original dependencies restored and actual CPU staging/environment/native/input bindings passed; original timed diagnostic retained and1754.515CPU support seconds charged. Source-map lossless bounded encoding preserves every decoded source byte and original1MiB frame limit;22 targeted tests passed. Resume only accepted v68/520633/pending6430, exact latest GPU/RNG inline, segments005..011 maximum then fixed1007152 and frozen evaluation. Authority: authorizations/TR16-dependency-single-training-raw-20261103.json.\n')
with (R/'AGENTS.md').open('a',encoding='utf-8') as f:f.write('\n2026-11-03 dependency-repair direct supplement: train10->11/projectresearchraw74->75 only, complete v68 continuation after full original-dependency/CPU-prepare acceptance. All compute/CPU-engineering5/eval3/final reserves/storage/sharing/sole-controller limits unchanged.\n')
names=[x.relative_to(R).as_posix() for x in (R/'ptcg_lab').rglob('*.py') if '__pycache__' not in x.parts]
names+=['scripts/execute_TR16.py','scripts/run_experiment.py','scripts/TR16_confirmed_executor.py','scripts/TR16_after_dependency_entry.py','scripts/TR16_confirmed_preflight.py','scripts/TR16_finite_executor.py','scripts/launch_TR16_confirmed.py','research/autonomy/preparations/TR16-volume-600000-20261102/admission.py',ref(a)['path']]
atomic_json(D/'executor-source-manifest.json',{'at':utcnow(),'purpose':'Direct full-dependency continuation from v68, segments005..011 maximum then frozen endpoint evaluation','files':{n:sha256(R/n) for n in sorted(set(names))}})
atomic_json(F/'SINGLE_RAW_ACTIVATED.json',{'at':utcnow(),'authority':ref(a),'source_manifest':ref(D/'executor-source-manifest.json'),'remaining_training_raw':7,
 'failed_raw_and_fees_preserved':True,'new_GPU_or_CPU_budget':False,'new_science_started':False})
print(json.dumps({'activated':True,'remaining_training_raw':7,'project_raw_max':75,'science_parent':520633,'pending':6430}))
