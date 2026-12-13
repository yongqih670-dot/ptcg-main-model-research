"""Preserve rule bytes and record a relayed request without activating it."""
from pathlib import Path
import datetime,hashlib,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
state=read(ROOT/'research/autonomy/state.json')
assert state['status']=='stopped_by_user' and state['active_job'] is None
assert state['forward_phases']['TR12']['no_further_training']
assert read(ROOT/'research/autonomy/TR12-result.json')['completed_independent_BO3']==5650
at=datetime.datetime.now(datetime.timezone.utc).isoformat()
backup=HERE/'before';backup.mkdir(exist_ok=False)
names=['AGENTS.md','research/autonomy/CURRENT_GOAL.md','research/autonomy/current-goal-revision.json',
    'research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json',
    'research/AUTONOMOUS_RESEARCH.md','research/START_AUTONOMOUS.md',
    'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json','research/autonomy/TR12-result.json',
    'releases/github_sync_20261028/PUBLICATION_CURRENT.json']
before={}
for name in names:
    src=ROOT/name;dest=backup/name;dest.parent.mkdir(parents=True,exist_ok=True)
    data=src.read_bytes();dest.write_bytes(data)
    before[name]={'sha256':sha(src),'bytes':len(data),'backup':dest.relative_to(HERE).as_posix()}
request={'at':at,'status':'relayed_request_recorded_not_production_activation',
    'source_thread_id':'00000000-0000-0000-0000-0e2354c9a868',
    'delivery':'Codex app cross-thread delegation',
    'reported_human_quote':'还有没有需要优化的部分，我现在需要的是极大提高训练效率，非必要的安全限制、预算限制都可以取消，类似如GPU、CPU训练时间、次数限制，GPU有别的进程在执行就停止训练等这么措施影响效率的措施',
    'original_human_message_read_back_verified':False,
    'source_read_back_error':'ephemeral threads do not support thread/turns/list',
    'interpretation':'Prepare prospective administrative-cap and resource-pressure semantics; no TR12 restart or production route change.',
    'does_not_claim_direct_user_message':True,'does_not_request_reapproval_of_old_budget_values':True}
(HERE/'relayed-request.json').write_text(json.dumps(request,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
candidate_names=['README.md','reports/tests.json','reports/delivery_manifest.json',
    'reports/acceptance_requirements.json','reports/packed_benchmark.json','reports/publication_benchmark.json']
candidate={}
for name in candidate_names:
    p=ROOT/'research/framework_optimization'/name
    candidate[name]={'sha256':sha(p),'bytes':p.stat().st_size}
tests=read(ROOT/'research/framework_optimization/reports/tests.json')
delivery=read(ROOT/'research/framework_optimization/reports/delivery_manifest.json')
receipt={'at':at,'status':'prepared_inactive','authority_provenance':'relayed_quote_original_unavailable',
    'before':before,'proposed_overlay_sha256':sha(HERE/'POLICY_OVERLAY.json'),
    'relayed_request_sha256':sha(HERE/'relayed-request.json'),
    'engineering_delivery_snapshot':candidate,
    'reported_existing_test_count':tests['tests'],'reported_existing_tests_passed':tests['passed'],
    'existing_delivery_production_route_integrated':delivery['production_route_integrated'],
    'existing_delivery_hardware_acceptance_performed':delivery['hardware_acceptance_performed'],
    'new_low_overhead_route_accepted':False,'end_to_end_speedup_measured':False,
    'current_policy_state_entrypoints_or_publication_modified':False,
    'new_training_evaluation_or_server_job_started':False,
    'new_Goal_chat_subagent_or_automation_created':False,
    'next_action':'Review a frozen candidate, verify applicable authority and run only admitted route-specific engineering acceptance; no new science or TR12 restart.'}
assert all(sha(ROOT/name)==row['sha256'] for name,row in before.items())
(HERE/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':receipt['status'],'original_rule_files_preserved':len(before),
    'production_policy_unchanged':True,'TR12_stopped':True,'original_human_message_read_back_verified':False}))
