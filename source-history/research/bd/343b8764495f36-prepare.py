"""Materialize the one prospectively authorized B4 without touching old rounds."""
import hashlib,json,shutil,time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[4]
OLD=ROOT.parent/'v16_20261108_B4_forward'
PLAN=ROOT.parent/'v21_20261109_B4_reviewable_plan'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False)

(ROOT/'reports').mkdir(exist_ok=True)
assert not (ROOT/'B4_AUTHORITY.json').exists(), 'No repeated preparation'
for p in OLD.glob('*.py'):
    text=p.read_text(encoding='utf-8').replace('framework-v16','framework-v22')
    (ROOT/p.name).write_text(text,encoding='utf-8')
for name in ['baseline','candidate']:
    shutil.copytree(OLD/name,ROOT/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
for name in ['AUTHORITY.json','INPUT_SOURCES.json','NATIVE_INPUTS.json','GPU_SHARED_PROPOSAL.json','FAILURE_RULES.json']:
    shutil.copyfile(OLD/name,ROOT/name)
shutil.copytree(OLD/'reports/report-tools',ROOT/'reports/report-tools')
scope=read(OLD/'B4_SCOPE.json')
scope.update(scope='framework-v22-one-B4-with-complete-original-archival',plan_sha256=sha(PLAN/'B4_PROTOCOL_DRAFT.json'),CPU_total_seconds_max=9480,project_CPU_cap=79+14/60,CPU_archival_job_seconds_max=1800,CPU_archival_jobs_max=8,
             CPU_request_seconds_max=600,CPU_case_archive_seconds_max=2100,CPU_requests_case_max=32,CPU_requests_round_max=128,extra_archive_preauth_attempts_max=2,preauth_backoff_seconds=[30,60])
save(ROOT/'B4_SCOPE.json',scope)
authority=read(OLD/'B4_AUTHORITY.json')
authority.update(scope=scope['scope'],scope_sha256=sha(ROOT/'B4_SCOPE.json'),plan_sha256=scope['plan_sha256'],CPU_total_seconds_max=9480,project_CPU_cap=scope['project_CPU_cap'],
                 source_event='primary user reply call_4ec84dc334c042ce82f9c5dff535d2ea question0',direct_user_text='批准该唯一B四案及前向限额（推荐）',
                 approved_scope_document=str(PLAN/'REVIEWABLE_NEXT_ACTION.json'),approved_scope_document_sha256=sha(PLAN/'REVIEWABLE_NEXT_ACTION.json'),server_GiB=256,local_GiB=240,CPU_integration_check_max_seconds=300)
save(ROOT/'B4_AUTHORITY.json',authority)
ref=read(OLD/'PARENT_REFERENCE.json');parent=PLAN;cost=read(parent/'reports/FINAL_COST_LEDGER.json')
ref.update(latest_closed_revision=parent.relative_to(PROJECT).as_posix(),latest_cost_sha256=sha(parent/'reports/FINAL_COST_LEDGER.json'),latest_pending_hours=cost['cumulative_pending_hours'])
for name in ['FINAL_PLAN.json','reports/FINAL_COST_LEDGER.json','reports/EVIDENCE_REUSE_CHAIN.json']:
    ref['evidence'][(parent/name).relative_to(PROJECT).as_posix()]=sha(parent/name)
save(ROOT/'PARENT_REFERENCE.json',ref)
b=read(PLAN/'reports/RECOMPUTED_B4_BUDGET.json')
save(ROOT/'reports/BUDGET_PROPOSAL.json',{'policy_before_sha256':sha(PROJECT/'research/autonomy/policy.json'),'round_CPU_seconds':9480,'project_CPU_hours':scope['project_CPU_cap'],
     'CPU_remaining_forecast_by_case':[b['per_case_archive_forecast_seconds_with30pct']['baseline']*2+b['per_case_archive_forecast_seconds_with30pct']['candidate']*2+500,b['per_case_archive_forecast_seconds_with30pct']['baseline']+b['per_case_archive_forecast_seconds_with30pct']['candidate']*2+400,b['per_case_archive_forecast_seconds_with30pct']['baseline']+b['per_case_archive_forecast_seconds_with30pct']['candidate']+300,b['per_case_archive_forecast_seconds_with30pct']['baseline']+220],
     'budget_source_sha256':sha(PLAN/'reports/RECOMPUTED_B4_BUDGET.json'),'all_old_fees_retained':True})
save(ROOT/'reports/preparation-controller-admin.json',{'aggregation_id':'framework-v22-controller-admin','kind':'CPU','charged_seconds':60,'method':'Once-only conservative local implementation/registration preparation allowance; integration checks separately timed and capped300s. No network/GPU yet.','science_credit':0})
save(ROOT/'reports/AUTHORIZATION_REGISTERED.json',{'status':'UNIQUE_NEW_ROUND_APPROVED_IMPLEMENTATION_IN_PROGRESS','authority_sha256':sha(ROOT/'B4_AUTHORITY.json'),'scope_sha256':sha(ROOT/'B4_SCOPE.json'),'no_GPU_before_CPU_integration_PASS_and_source_freeze':True,'no_replacement_round':True,'science_credit':0})
print(json.dumps({'status':'REGISTERED_NEW_UNIQUE_SCOPE','CPU_round':9480,'GPU_round':40800}))
