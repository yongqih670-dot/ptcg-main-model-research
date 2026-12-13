"""One explicitly requested CPU repair; same unstarted B4 and shared envelope."""
import ast,hashlib,json,shutil,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4];OLD=ROOT.parent/'v22_20261109_authorized_B4'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
(ROOT/'reports').mkdir(exist_ok=True)
assert not (ROOT/'B4_AUTHORITY.json').exists()
assert not list((OLD/'reports').glob('benchmark-registration-*.json'))
cost=read(OLD/'reports/FINAL_COST_LEDGER.json');assert cost['ordinary_remaining_seconds']['CPU']>=900
assert not (PROJECT/'research/autonomy/job.lock').exists()
for p in OLD.glob('*.py'):
    shutil.copyfile(p,ROOT/p.name)
for name in ['baseline','candidate']:shutil.copytree(OLD/name,ROOT/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
for name in ['AUTHORITY.json','INPUT_SOURCES.json','NATIVE_INPUTS.json','GPU_SHARED_PROPOSAL.json','FAILURE_RULES.json']:shutil.copyfile(OLD/name,ROOT/name)
shutil.copytree(OLD/'reports/report-tools',ROOT/'reports/report-tools')
scope=read(OLD/'B4_SCOPE.json');scope['scope']='framework-v23-same-approved-unstarted-B4-after-local-harness-repair'
scope.update(CPU_prior_same_authorized_round_seconds=198.75,GPU_prior_same_authorized_round_seconds=0,local_repair_total_seconds_max=900)
save(ROOT/'B4_SCOPE.json',scope)
authority=read(OLD/'B4_AUTHORITY.json');authority.update(scope=scope['scope'],scope_sha256=sha(ROOT/'B4_SCOPE.json'),CPU_archival_jobs_max=8,CPU_archival_job_seconds_max=1800,CPU_request_seconds_max=600,CPU_case_archive_seconds_max=2100,
    continuation_direct_user_text='分析任务结果并让主对话推进后续任务',continuation_source='app relay from side chat00000000-0000-0000-0000-71defd97d195',
    CPU_prior_same_authorized_round_seconds=198.75,local_repair_total_seconds_max=900,
    approved_primary_question_excerpt='归档每CPU作业≤1800秒、每请求≤600秒、每案累计≤2100秒',
    unstarted_same_B4_only=True,old_V22_failure_remains_closed=True)
save(ROOT/'B4_AUTHORITY.json',authority)
ref=read(OLD/'PARENT_REFERENCE.json');ref.update(latest_closed_revision=OLD.relative_to(PROJECT).as_posix(),latest_cost_sha256=sha(OLD/'reports/FINAL_COST_LEDGER.json'),latest_pending_hours=cost['cumulative_pending_hours'])
for name in ['FINAL_ACCEPTANCE.json','reports/FINAL_COST_LEDGER.json','reports/CONCENTRATED_POSTMORTEM.json']:ref['evidence'][(OLD/name).relative_to(PROJECT).as_posix()]=sha(OLD/name)
save(ROOT/'PARENT_REFERENCE.json',ref)
proposal=read(OLD/'reports/BUDGET_PROPOSAL.json');proposal.update(same_envelope_prior_CPU_seconds=198.75,round_CPU_seconds=9480,remaining_envelope_before_this_repair_seconds=9281.25)
save(ROOT/'reports/BUDGET_PROPOSAL.json',proposal)
save(ROOT/'reports/CONTINUATION_AUTHORITY_AUDIT.json',{'status':'FORWARD_LOCAL_REPAIR_SAME_UNSTARTED_AUTHORIZED_B4','direct_continuation':authority['continuation_direct_user_text'],'primary_original_reply':authority['direct_user_text'],
    'old_failure_and198_75seconds_retained':True,'no_new_four_cases_or_budget_reset':True,'original_primary_question_explicit_caps':authority['approved_primary_question_excerpt'],
    'legacy_authority_fields':{'jobs_max':40,'job_seconds_max':600,'origin':'Stale fields inherited from V16 by V22 prepare.py; they do not match the latest explicit human question. Preserved in V22, corrected only in new forward canonical metadata.'},
    'effective_layers':{'authenticated_CPU_jobs':{'round_max':8,'each_seconds_max':1800,'case_sessions_max':2},'serial_requests_inside_jobs':{'each_seconds_max':600,'case_max':32,'round_max':128},'case_archival_all_sessions_seconds_max':2100,'unique_round_CPU_seconds_including_V22_and_repair':9480},
    'new_human_primary_question_overrides_stale_copied_fields':True,'stricter_cap_within_each_effective_layer_enforced':True,'policy_not_yet_changed':True,'GPU_zero_previous_cases':True})
save(ROOT/'reports/preparation-controller-admin.json',{'aggregation_id':'framework-v23-local-repair-admin','kind':'CPU','charged_seconds':60,'science_credit':0,'method':'Conservative once-only local repair/source/authority reconciliation preparation allowance, inside900s repair and original9480s shared envelope'})
# New namespace and validators, mathematical source bytes retained exactly.
for name in ['round_scope.py','remote_job.py','run_job.py','round_controller.py','capacity_review.py','shared_preflight.py','fenced_terminal_support.py','timeout_support.py','difference_runner.py']:
    p=ROOT/name;s=p.read_text(encoding='utf-8').replace('framework-v22','framework-v23').replace('framework-v23-one-B4-with-complete-original-archival',scope['scope']);p.write_text(s,encoding='utf-8')
p=ROOT/'accounting.py';s=p.read_text(encoding='utf-8');s=s.replace("scope['CPU_total_seconds_max' if k=='CPU' else 'GPU_total_seconds_max']-paid[k]", "scope['CPU_total_seconds_max' if k=='CPU' else 'GPU_total_seconds_max']-scope['CPU_prior_same_authorized_round_seconds' if k=='CPU' else 'GPU_prior_same_authorized_round_seconds']-paid[k]");p.write_text(s,encoding='utf-8')
p=ROOT/'cpu_integration.py';s=p.read_text(encoding='utf-8');s=s.replace('from streaming_trace import replay_stream','from module_provenance import bind_current\nPROVENANCE=bind_current()\nfrom streaming_trace import replay_stream');s=s.replace("case=tmp/'case-0';case.mkdir()", "(tmp/'reports').mkdir();case=tmp/'reports/case-0';case.mkdir()");s=s.replace("if hasattr(module,'R'):module.R=ROOT", "if hasattr(module,'R'):module.R=ROOT\n        bind_current()")
p.write_text(s,encoding='utf-8')
print(json.dumps({'status':'FORWARD_REPAIR_REGISTERED','remaining_shared_round_CPU_seconds':9281.25,'repair_limit_seconds':900,'new_B_cases':0}))
