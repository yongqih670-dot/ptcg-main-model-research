"""Archive the withdrawn coordination without touching running experiments."""
from pathlib import Path
import datetime,hashlib,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
protected=['research/autonomy/policy.json','research/autonomy/state.json',
    'research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md',
    'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json',
    'releases/github_sync_20261028/PUBLICATION_CURRENT.json']
before={name:sha(ROOT/name) for name in protected}
saved=HERE/'before-coordination-withdrawal';saved.mkdir(exist_ok=False)
for name in ['README.md','POLICY_OVERLAY.json','receipt.json','relayed-request.json']:
    (saved/name).write_bytes((HERE/name).read_bytes())
at=datetime.datetime.now(datetime.timezone.utc).isoformat()
record={'at':at,'status':'coordination_withdrawn_no_execution',
    'source_thread_id':'00000000-0000-0000-0000-0e2354c9a868',
    'provenance':'Codex app cross-thread coordination correction; no claim of independently read human message',
    'reported_user_authorization_for_sending_correction':'授权',
    'withdrawn_arrangement':'Require thread 00000000-0000-0000-0000-9334e035f7fa to interrupt its current work for new efficiency engineering, and have the TR12 controller wait for that work and schedule integration.',
    'other_thread_title':'训练框架效率优化与验收、新增建模实验',
    'independent_LM02_scope':'Continues under its own direct user authorization; no stop or protocol change is issued here.',
    'future_efficiency_intent':'Retained as historical intent only; no active engineering assignment or activation follows from the withdrawn coordination.',
    'TR12_no_further_training_unchanged':True,
    'proposal_execution_authorized':False,'engineering_acceptance_scheduled':False,
    'new_experiment_resource_or_controller_authorized':False,
    'current_modeling_or_evaluation_protocol_modified':False,
    'processes_stopped_or_signaled':False,'messages_sent_to_other_threads':False,
    'production_files_before_and_after_SHA256':before,
    'previous_proposal_record':'before-coordination-withdrawal/receipt.json',
    'next_action':'No action on the withdrawn coordination; retain completed TR12 results and current direct user scope.'}
(HERE/'coordination-withdrawal.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
overlay=read(HERE/'POLICY_OVERLAY.json')
overlay.update(status='archived_after_coordination_withdrawal_not_activated',
    execution_authorized_by_this_file=False,coordination_assignment_withdrawn=True,
    current_status_record='coordination-withdrawal.json',
    activation_requirements_historical_only=True)
(HERE/'POLICY_OVERLAY.json').write_text(json.dumps(overlay,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
old=(saved/'README.md').read_text(encoding='utf-8')
heading,body=old.split('\n',1)
notice='\n\n**当前状态：原工程协调安排已撤回，草案未激活。** 更正来源及范围见 [coordination-withdrawal.json](coordination-withdrawal.json)。不要求“训练框架效率优化与验收、新增建模实验”线程中断 LM02 或提交新工程候选，本控制器不再据该安排等待候选、签发工程验收或接入生产。后续提效总体意向仅保留为历史记录，不热应用于任何当前作业。TR12 不再续训；独立 LM02 的直接用户授权范围不受 TR12 停止决定影响。本轮不操作进程、不改实验协议、不新增调度或资源。下文为保留的历史草案，不是当前执行安排。\n'
(HERE/'README.md').write_text(heading+notice+body,encoding='utf-8')
latest={'at':at,'status':record['status'],'record':'coordination-withdrawal.json',
    'record_sha256':sha(HERE/'coordination-withdrawal.json'),
    'historical_preparation_receipt':'receipt.json',
    'historical_preparation_receipt_sha256':sha(HERE/'receipt.json'),
    'production_policy_modified':False,'new_job_started':False}
(HERE/'LATEST_STATUS.json').write_text(json.dumps(latest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert all(sha(ROOT/name)==expected for name,expected in before.items())
assert (HERE/'receipt.json').read_bytes()==(saved/'receipt.json').read_bytes()
print(json.dumps({'coordination_withdrawn':True,'prior_records_preserved':True,
    'protected_production_files_unchanged':len(before),'TR12_stop_scope_unchanged':True,
    'LM02_untouched':True,'new_jobs_or_process_actions':0}))
