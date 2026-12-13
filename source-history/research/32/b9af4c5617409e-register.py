"""Register once; no extension, GPU, SSH or successor cohort is authorized."""
import datetime,hashlib,json,shutil,time
from pathlib import Path
R=Path(__file__).resolve().parent;P=R.parents[4];OLD=R.parent/'v23_20261109_local_repair_continuation';PLAN=P/'research/framework_optimization/tr17_candidate_20261106/plans/FINAL_BOUNDED_CPU_CONTROL_DELIVERY_20261109.json'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):
 with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
(R/'reports').mkdir(exist_ok=True)
assert sha(PLAN)=='b66df885c33eba3a2014de3009bb36708335f42935f0c144b0f708793b417769'
plan=read(PLAN);assert sha(OLD/plan['current_evidence']['postmortem_relative'])==plan['current_evidence']['postmortem_sha256'];assert sha(OLD/plan['current_evidence']['cost_relative'])==plan['current_evidence']['cost_sha256']
assert not (P/'research/autonomy/job.lock').exists() and not (R/'TASK_REGISTER.json').exists()
cost=read(OLD/'reports/FINAL_COST_LEDGER.json');policy=read(P/'research/autonomy/policy.json');state=read(P/'research/autonomy/state.json');ref=read(OLD/'PARENT_REFERENCE.json')
ordinary=(policy['budget']['cpu_job_wall_hours_max']-12-state['budget_used']['cpu_job_wall_hours']-cost['cumulative_pending_hours']['CPU'])*3600
remaining=9480-read(OLD/'FINAL_ACCEPTANCE.json')['same_approved_round_CPU_consumed_seconds'];limit=min(1800,ordinary,remaining)
start=datetime.datetime.fromisoformat('2026-11-09T05:44:48.139539+00:00');mono=112490.921
save(R/'TASK_REGISTER.json',{'schema':1,'task_id':'framework-v24-final-bounded-CPU-20261109','authority':'New direct human instruction relayed from side chat00000000-0000-0000-0000-71defd97d195: 我现在就需要该要求，设计后续任务让主对话推进','plan_sha256':sha(PLAN),'start_UTC':start.isoformat(),'start_monotonic':mono,'delivery_deadline_UTC':(start+datetime.timedelta(seconds=3600)).isoformat(),'repair_stop_UTC':(start+datetime.timedelta(seconds=3000)).isoformat(),'wall_seconds_max':3600,'repair_stop_seconds':3000,'CPU_total_seconds_max':limit,'CPU_repair_and_verification_max':max(0,min(1200,limit-600)),'CPU_seal_reserved_seconds':min(600,limit),'formal_CPU_seconds_max':600,'formal_attempts_max':1,'development_batches_max':2,'new_GPU_jobs':0,'new_SSH_connections':0,'new_science_updates':0,'new_B_cases':0,'ordinary_CPU_before':ordinary,'old9480_remaining_before':remaining,'old9480_CPU_already_consumed':9480-remaining,'parent_cost_sha256':sha(OLD/'reports/FINAL_COST_LEDGER.json'),'parent_pending_hours':cost['cumulative_pending_hours'],'policy_sha256':sha(P/'research/autonomy/policy.json'),'state_sha256':sha(P/'research/autonomy/state.json'),'old_results_unchanged':True,'no_successor_task':True})
for p in OLD.glob('*.py'):shutil.copyfile(p,R/p.name)
for name in ['baseline','candidate']:shutil.copytree(OLD/name,R/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
for name in ['INPUT_SOURCES.json','NATIVE_INPUTS.json','MODULE_SOURCE_PINS.json']:shutil.copyfile(OLD/name,R/name)
save(R/'reports/preparation-register.json',{'kind':'CPU','charged_seconds':60,'aggregation_id':'v24-register-and-source-preparation','method':'Once-only conservative local design, registration, source-copy and preparation allowance; analysis/tool/wait also remain in fixed60min delivery window'})
save(R/'reports/OLD_BOUNDARY_REFERENCE.json',{'root':str(OLD),'old_scope_sha256':sha(OLD/'B4_SCOPE.json'),'old_authority_sha256':sha(OLD/'B4_AUTHORITY.json'),'old_failed_originals_sha256':sha(OLD/'reports/case-0/FAILED_CASE_ORIGINALS_SEALED.json'),'old_no_GPU_continuation':True})
print(json.dumps({'registered':True,'CPU_limit':limit,'wall_deadline':(start+datetime.timedelta(seconds=3600)).isoformat(),'elapsed':time.monotonic()-mono,'ordinary_before':ordinary,'same9480_remaining':remaining}))
