"""Read-only diagnosis and append-only failure seal; never retry the round."""
import ast,datetime,difflib,hashlib,json,os,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,value):
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,ensure_ascii=False)
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(PROJECT))
import psutil
assert read(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')['status']=='FAIL'
assert (ROOT/'reports/STOP_LOSS.json').exists()
assert not (ROOT/'PERFORMANCE_PROTOCOL.json').exists()
assert not (ROOT/'reports/BUDGET_ACTIVATION.json').exists()
assert not list((ROOT/'reports').glob('benchmark-registration-*.json'))
assert not (PROJECT/'research/autonomy/job.lock').exists()
current=psutil.Process();live=[];own_report_ancestors={p.pid for p in current.parents()}|{current.pid}
for process in psutil.process_iter(['pid','name','cmdline']):
    try:
        if process.pid not in own_report_ancestors and process.info['name'] and process.info['name'].lower().startswith(('python','ssh')) and any(str(ROOT).lower() in a.lower() or 'v22_20261109_authorized_B4/' in a for a in process.info['cmdline'] or []):live.append(process.info['pid'])
    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
assert not live,live
scope=read(ROOT/'B4_SCOPE.json');parent=ROOT.parent/'v21_20261109_B4_reviewable_plan'
bindings=read(parent/'SCOPE.json')['bindings']
for name in ['research\\autonomy\\policy.json','research\\autonomy\\state.json']:assert sha(PROJECT/name)==bindings[name],name
accept=read(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json');stderr=(ROOT/'reports/CPU_INTEGRATION.stderr').read_text(encoding='utf-8')
checks=[]
for line in stderr.splitlines():
    m=re.match(r'(test_\S+) \(([^)]+)\) \.\.\. (ok|ERROR|FAIL)$',line)
    if m:checks.append({'test':m[1],'class':m[2],'result':m[3]})
assert len(checks)==38 and sum(r['result']=='ok' for r in checks)==36
source=ROOT/'cpu_integration.py';original=source.read_text(encoding='utf-8')
preview=original.replace('from streaming_trace import replay_stream','from streaming_trace import replay_stream\nimport monitor_session as forward_monitor\nassert pathlib.Path(forward_monitor.__file__).resolve()==ROOT/\'monitor_session.py\', \'Wrong monitor source imported\'')
preview=preview.replace("case=tmp/'case-0';case.mkdir()", "(tmp/'reports').mkdir();case=tmp/'reports/case-0';case.mkdir()")
assert preview!=original
patch=''.join(difflib.unified_diff(original.splitlines(keepends=True),preview.splitlines(keepends=True),fromfile='a/cpu_integration.py',tofile='b/cpu_integration.py'))
patch_path=ROOT/'reports/UNEXECUTED_REPAIR_PREVIEW.patch'
with patch_path.open('x',encoding='utf-8') as f:f.write(patch)
review={
    'status':'STOPPED_AT_CPU_INTEGRATION_NO_GPU_NO_RETRY',
    'attempts':1,'checks_total':38,'completed_checks':36,'errors':2,'assertion_failures':0,'checks':checks,
    'first_error':{'test':'test_compute_save_cold_stdin_ACK_normal_exit_and_stream_replay','error':"TypeError: run_session() got an unexpected keyword argument 'publish'",'cause':'The reused V18 test module prepends its own directory to sys.path before importing monitor_session. Because the V22 monitor was not preloaded, the CPU process imported the original V18 signature. The V22 publish/stdin bridge was therefore not exercised by this test.','classification':'New CPU harness import/provenance defect; integration remains unaccepted','evidence':{'V18_test_module':str(ROOT.parent/'v18_20261109_log_archive_acceptance/test_window.py'),'V22_test':str(source),'V22_monitor':str(ROOT/'monitor_session.py')}},
    'second_error':{'test':'test_failure_classification_and_timer_contains_archive','error':'FileNotFoundError for fixture reports/case-0/COMPLETE_ORIGINAL_CATALOG.json','cause':'The synthetic timer fixture wrote case-0 directly under the temporary root; complete_required correctly resolves root/reports/case-0. The test failed before it could validate the timing assertion.','classification':'New CPU harness directory-layout defect; archive-in-primary timing adapter not verified'},
    'passed_evidence':[
        'Exact forward scope/authority/ABBA and local-remote validator AST equality',
        'Original full PPO/native/parity/cold worker bytes, both implementation trees and numerical/environment AST reused unchanged',
        'Same-unit live record identity, absent/malformed/stale rejection',
        '12000-record actual-query storage replay, lossless gzip/full SHA, bounded2MiB ring/16queue and forward quotas',
        'Actual local two-session normal close and durable17MiB original assembled across8MiB ranges',
        'Range gap/corruption/truncation rejected before promoting partial original',
        'Ten persistent-process seriality/authentication/ACK/EOF/error/timeout/cleanup transport checks'
    ],
    'coverage_limit':'Twenty reused window regressions completed with the original V18 monitor module and the byte-reused sensor. They retain baseline regression value; they do not validate the new V22 publication/stdin bridge.',
    'not_passed_or_not_performed':[
        'New monitor first-publication plus inherited stdin ACK, save/CPU cold-read and independent streamed replay integration',
        'New case main timer fixture including mandatory archival',
        'Fresh server capacity/owner/mount and GPU4/RAM admission',
        'New composed Linux serial full-source archive in a B case',
        'B four-case GPU performance measurement and15pct gate',
        'Formal framework enablement'
    ],
    'existing_V13_V15_V18_V20_acceptances_and_all_old_failures_unchanged':True,
    'repair_preview':str(patch_path),'repair_preview_sha256':sha(patch_path),'preview_not_applied_or_tested':True,
    'no_GPU_no_SSH_no_budget_activation_no_replacement':True,
    'next':'Closed at the approved CPU integration failure boundary. No retry, new acceptance or B4 launch is authorized automatically. Retain this failure, sources and all fees for an explicit later decision.',
}
save(ROOT/'reports/CONCENTRATED_POSTMORTEM.json',review)
save(ROOT/'reports/preparation-final-audit.json',{'aggregation_id':'framework-v22-final-audit','kind':'CPU','charged_seconds':120,'method':'Conservative once-only bounded read-only diagnosis, unexecuted patch preview, original-byte/fee and stop-state sealing allowance. No new test or network.','science_credit':0})
ref=read(ROOT/'PARENT_REFERENCE.json');fees=[];paid={'CPU':0.,'GPU':0.}
for p in sorted((ROOT/'reports').glob('preparation-*.json')):
    value=read(p);paid[value['kind']]+=value['charged_seconds'];fees.append({'receipt':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'kind':value['kind'],'seconds':value['charged_seconds'],'aggregation_id':value['aggregation_id']})
assert paid['GPU']==0 and paid['CPU']<=9480
policy=read(PROJECT/'research/autonomy/policy.json')['budget'];used=ref['science_budget_used'];pending=ref['latest_pending_hours']
remaining={kind:(policy[kind.lower()+'_job_wall_hours_max']-policy[kind.lower()+'_job_wall_hours_reserved_final']-used[kind.lower()+'_job_wall_hours']-pending[kind])*3600-paid[kind] for kind in paid}
cost={'status':'SEALED_CPU_INTEGRATION_FAILURE_ALL_FEES_RETAINED','parent_cost_sha256':ref['latest_cost_sha256'],'this_revision_seconds':paid,'components':fees,'cumulative_pending_hours':{k:pending[k]+paid[k]/3600 for k in paid},'ordinary_remaining_seconds':remaining,'project_CPU_cap_actual_hours':policy['cpu_job_wall_hours_max'],'approved_CPU_forward_patch_not_applied':True,'original_final_GPU8_CPU12_raw6_unchanged':True,'no_old_result_fee_attempt_or_clock_reset':True}
save(ROOT/'reports/FINAL_COST_LEDGER.json',cost)
final={'status':'STOPPED_AT_CPU_INTEGRATION_NO_GPU_NO_RETRY','completed_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'revision':str(ROOT),'CPU_checks_total':38,'completed_checks':36,'errors':2,'new_GPU_jobs':0,'new_SSH_connections':0,'new_B_cases':0,'no_active_owned_job':True,'no_active_owned_process_PIDs':live,'no_job_lock':True,'formal_enablement':False,'B4_15pct_gate':'UNMEASURED','policy_and_science_state_original_bytes_unchanged':True,'approved_budget_patch_not_applied':True,'old_acceptances_failures_results_and_fees_retained':True,'postmortem':str(ROOT/'reports/CONCENTRATED_POSTMORTEM.json'),'postmortem_sha256':sha(ROOT/'reports/CONCENTRATED_POSTMORTEM.json'),'cost_file':str(ROOT/'reports/FINAL_COST_LEDGER.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'this_revision_seconds':paid,'cumulative_pending_hours':cost['cumulative_pending_hours'],'ordinary_remaining_seconds':remaining,'next':review['next']}
save(ROOT/'FINAL_ACCEPTANCE.json',final);save(ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json',final)
latest=ROOT.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json'
with (ROOT/'reports/PREVIOUS_LATEST.json').open('xb') as f:f.write(latest.read_bytes())
latest.write_text(json.dumps(final,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'status':final['status'],'checks':38,'completed':36,'errors':2,'charged_CPU_seconds':paid['CPU'],'GPU_seconds':paid['GPU'],'ordinary_CPU_seconds':remaining['CPU']}))
