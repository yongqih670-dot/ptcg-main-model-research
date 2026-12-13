"""Book every prior cost once, then activate the bounded forward phase at idle."""
from pathlib import Path
from datetime import datetime,timezone
import ast,copy,sys,time,psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr14_scope import AUTH
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031';V=ROOT/'research/framework_optimization/v3_tr13'
sp=ROOT/'research/autonomy/state.json';state=read_json(sp);policy_path=ROOT/'research/autonomy/policy.json';policy=read_json(policy_path)
assert not state.get('active_job') and not state.get('active_run_id') and 'TR14' not in state.get('forward_phases',{})
assert state['forward_phases']['TR13']['status']=='complete'
handoff=read_json(D/'ENGINEERING_HEAVY_JOB_YIELDED.json');assert handoff['all_owned_controller_processes_terminal']
owner=read_json(V/'reports/owner.json');assert owner['phase']=='terminal' and (V/'STOP').exists()
for p in psutil.process_iter(['pid','create_time','cmdline']):
 try:
  args=p.info['cmdline'] or []
  if any('framework_optimization/v3_tr13/benchmarks/' in a.replace('\\','/') or 'framework_optimization\\v3_tr13\\benchmarks\\' in a for a in args) and p.pid!=psutil.Process().pid:
   raise RuntimeError('Engineering process still alive: '+str(p.pid))
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
validate_no_unreconciled_remote(ROOT,state)
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
aggregations=state.setdefault('support_cost_aggregations',{})
support=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/disconnect-recovery/PRESTART_SUPPORT_CPU_SEPARATE_LEDGER.json'
assert support.as_posix() not in aggregations
pending=read_json(support);amount=pending['CPU_seconds_not_yet_aggregated']
state['budget_used']['cpu_job_wall_hours']+=amount/3600
aggregations[support.as_posix()]={'at':utcnow(),'evidence':ref(support),'CPU_seconds':amount,'charged_exactly_once':True}
jobs=read_json(V/'reports/JOB_LEDGER.json');initial=read_json(V/'reports/SUPPORT_LEDGER.json')['records'][0]['wall_seconds']
begin=read_json(V/'AUTHORITY.json')['at'];end=owner['finished'];eng=max(end-begin+initial,jobs['CPU_job_seconds'])
assert eng<=read_json(V/'reports/LOCAL_BUDGET.json')['local_cap_seconds']+1
key=V.as_posix();assert key not in aggregations
state['budget_used']['cpu_job_wall_hours']+=eng/3600
engreceipt=D/'ENGINEERING_CPU_AGGREGATED.json';atomic_json(engreceipt,{'at':utcnow(),'authority':AUTH,'CPU_seconds_charged':eng,
 'method':'Whole registered engineering controller window plus original initialization; includes failures, support, repairs, preparation and idle; constituent rows not added twice.',
 'engineering_window_start_unix':begin,'engineering_window_end_unix':end,'finite_job_ledger_seconds_included':jobs['CPU_job_seconds'],
 'source_JOB_LEDGER':ref(V/'reports/JOB_LEDGER.json'),'source_owner_terminal':ref(V/'reports/owner.json'),'previous_global_ledger_untouched':True})
aggregations[key]={'at':utcnow(),'evidence':ref(engreceipt),'CPU_seconds':eng,'charged_exactly_once':True}
used=state['budget_used'];budget=policy['budget']
assert budget['gpu_job_wall_hours_max']-budget['gpu_job_wall_hours_reserved_final']-used['gpu_job_wall_hours']>=16
assert budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']-used['cpu_job_wall_hours']>=6
assert budget['executed_research_experiments_max']-6-used['executed_research_experiments']>=5
phase=read_json(D/'phase-prepared.json');phase.update(activated_at=utcnow(),baseline_budget_used=copy.deepcopy(used))
# All source/certificate preparation is charged to this new stage, not to prior science.
prepared=(datetime.now(timezone.utc)-datetime.fromisoformat(read_json(ROOT/AUTH['path'])['at'])).total_seconds()
used['cpu_job_wall_hours']+=prepared/3600
prep=D/'PREPARATION_CPU_ACCOUNTING.json';atomic_json(prep,{'at':utcnow(),'actual_preparation_wall_seconds_charged':prepared,
 'method':'Conservative elapsed wall since direct authority registration through activation; includes read-only checks and bounded handoff monitoring; no wait exemption'})
phase['preparation_CPU_accounting']=ref(prep)
state['forward_phases']['TR14']=phase;state.update(status='authorized_preparing',current_phase='TR14_latest_parent_and_scientific_training',updated_at=utcnow(),
 next_action='Latest v28 CPU state only, inline exact CUDA state, +100000 effective unique decisions to306957; fixed2450BO3 endpoint evaluation. No TR13 restart.')
policy['execution']['forward_phase_overrides']['TR14']={'authority':AUTH,'GPU_hours':16,'CPU_hours':6,'combined_hours':22,
 'training_job_seconds_max':28800,'evaluation_job_seconds_max':21600,'engineering_job_seconds_max':1800,'single_raw_attempts_max':1,'only_registered_phase_jobs':True}
policy['execution']['local_capacity']={'authority':AUTH,'hard_GiB':200,'warning_GiB':160,'physical_free_GiB_min':20,
 'policy_budget_fields_apply_to':['training','archive','engineering'],'old_frozen_cases_keep_their_contract':True}
policy['policy_version']='2026-10-31-v10-TR14-active'
atomic_json(policy_path,policy);atomic_json(sp,state)
goal=ROOT/'research/autonomy/CURRENT_GOAL.md'
with goal.open('a',encoding='utf-8') as f:
 f.write('\n\n## 21. 2026-10-31 Directly confirmed TR14 +100000 stage\n\nDirect confirmation in this sole controller authorizes TR14 from accepted TR13 v28, unique206957/pending0, to fixed306957; whole-update overshoot reported. TR13 remains closed. Same PPO/opponents/seed/precision and accepted single-GPU framework; reuse existing evidence, check latest parent and exact CUDA/RNG before science. Fixed2450 new endpoint BO3 vs reused2400 parent BO3; no selection, sample extension, final pool, promotion or submission.\n\nAllocate16GPU/6CPU/22combined hours from unchanged original ordinary project quotas; preserve8GPU/12CPU/6raw final reserves. Train2/evaluate3/engineering3 raw; one attempt each; train8h net/eval6h/engineering1800s, same24h safety window and only verified shared waiting exemption. At least two reliable points and800second completed-commit protection. All old fees, failures, raw counts and engineering support costs retained and reconciled.\n\nLocal capacity is prospectively200GiB hard/160GiB warning/free20GiB across controlled training/archive/engineering; existing frozen cases retain original values. Server remains80/64/free20GiB, only HDD2 own root writable. Single GPU4-7, original capacity sharing and dynamic4/2/1CPU with48GiB memory; no four-card or unaccepted v3 launch. Current v3 local engineer yielded at its case boundary; STOP retained against concurrent continuation. Full data local/server only; no Goal/chat/subagent/heartbeat creation or old Goal resume. Hash-bound authority and receipts: activations/TR14-volume-100000-20261031/.\n')
with (ROOT/'AGENTS.md').open('a',encoding='utf-8') as f:
 f.write('\n\n2026-10-31 forward entry: CURRENT_GOAL section21/direct TR14 authority supersedes stale engineering-only entry for TR14 only. Local future controlled-job capacity200GiB hard/160GiB warning/free20GiB. Server80GiB and old frozen cases unchanged. Resume TR14 only from latest complete positive state; TR13 remains complete. See activations/TR14-volume-100000-20261031/.\n')
continuation=read_json(ROOT/'research/autonomy/latest-continuation.json');continuation.update(at=utcnow(),current_phase=state['current_phase'],active_run_id=None,
 TR14=phase,budget_snapshot=used,next_action=state['next_action'],TR14_engineering_handoff=ref(D/'ENGINEERING_HEAVY_JOB_YIELDED.json'))
continuation.pop('pending_CPU_support_aggregate',None);atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
atomic_json(D/'ACTIVATION_RECEIPT.json',{'at':utcnow(),'authority':AUTH,'protocol':phase['protocol'],'policy':ref(policy_path),
 'actual_old_engineering_CPU_seconds_reconciled':eng,'old_TR13_support_CPU_seconds_reconciled':amount,'new_preparation_CPU_seconds':prepared,
 'remaining_ordinary_GPU_hours':budget['gpu_job_wall_hours_max']-8-used['gpu_job_wall_hours'],
 'remaining_ordinary_CPU_hours':budget['cpu_job_wall_hours_max']-12-used['cpu_job_wall_hours'],'no_job_launched_by_activation':True})
print({'activated':'TR14','target':306957,'old_engineering_CPU_hours':eng/3600,'preparation_CPU_hours':prepared/3600,'GPU_hours':16,'CPU_hours':6})
