"""Activate only the newer direct human eight-to-eleven engineering grant."""
from pathlib import Path
import copy
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def main():
    began=time.monotonic()
    state_path=ROOT/'research/autonomy/state.json'
    state=read_json(state_path)
    policy_path=ROOT/'research/autonomy/policy.json'
    policy=read_json(policy_path)
    phase=state['forward_phases']['PB1']
    if state['controller_thread_id']!='00000000-0000-0000-0000-30dcab3ff823' or state.get('active_job') or state.get('active_run_id') or (ROOT/'research/autonomy/job.lock').exists():
        raise ValueError('Idle sole PB1 controller required')
    validate_no_unreconciled_remote(ROOT,state)
    if phase['raw_limits']!={'training':6,'engineering':8,'evaluation':8} or len(phase['engineering_run_ids'])!=8:
        raise ValueError('Activate only the actual exhausted original allowance')
    base=ROOT/'research/autonomy/activations/PB1-public-replay-20261109'
    proposal=base/'PROPOSED_ENGINEERING_RAW11_ONLY.json'
    if ref(proposal)['sha256']!=phase['pending_engineering_raw11_proposal']['sha256']:raise ValueError('Proposal changed')
    folder=base/'engineering-raw11-confirmation-20261110'
    folder.mkdir(exist_ok=False)
    before={}
    for name in ['policy.json','state.json','latest-continuation.json','CURRENT_GOAL.md','STOP']:
        source=ROOT/'research/autonomy'/name
        target=folder/(name+'.before.bin')
        target.write_bytes(source.read_bytes());before[name]=ref(target)
    frozen_budget=copy.deepcopy(policy['budget'])
    unchanged_phase={k:copy.deepcopy(phase[k]) for k in ['GPU_hours_max','CPU_hours_max','combined_hours_max','training_run_ids','engineering_run_ids','evaluation_run_ids','final_reserves_protected']}
    authority=ROOT/'research/autonomy/authorizations/PB1-engineering-raw11-confirmed-20261110.json'
    if authority.exists():raise FileExistsError('Immutable direct authorization')
    atomic_json(authority,{'at':utcnow(),'source':'Direct human async question replies in the sole PB1 controller chat',
        'controller_thread_id':state['controller_thread_id'],
        'received_answers':[
            {'question_item_id':'["request_user_input_async","call_b81302dd7e5a403d8b6bade62a1dc533",0]',
             'verbatim_answer':'仅将工程 raw 上限提高到 9（推荐）','superseded_by_newer_answer_in_same_message':True},
            {'question_item_id':'["request_user_input_async","call_7a2ebafb34164e20827e2bdc3be09617",0]',
             'verbatim_answer':'仅将工程raw上限提高到11（推荐）','effective_final_ceiling':11}],
        'accepted_proposal':ref(proposal),'only_numeric_cap_change':{'PB1_engineering_raw_max':{'old':8,'new':11}},
        'not_additive_with_superseded9_grant':True,'unchanged':read_json(proposal)['unchanged'],
        'all_original_failures_fees_tickets_and_archives_retained':True,
        'no_NT1_automatic_amendment_used':True,'NT1_and_original_Goal_still_paused':True})
    auth=ref(authority)
    phase['raw_limits']['engineering']=11
    phase['engineering_raw_authorization']=auth
    phase.setdefault('forward_engineering_raw_amendments',[]).append(auth)
    phase['pending_engineering_raw11_proposal'].update(user_answer_pending=False,approved=True,authority=auth)
    phase['pending_engineering_raw9_proposal'].update(user_answer_pending=False,approved_by_later_received_reply=True,
        superseded_unapproved=False,superseded_by_final11_authority=auth)
    phase['all_new_GPU_work_held_by_engineering_raw_allowance']=False
    policy['forward_authorizations']['PB1_engineering_raw11']=auth
    policy['forward_engineering_scopes']['PB1_current']={'authority':auth,'engineering_raw_max':11,
        'engineering_job_seconds_max':1800,'PB1_GPU_hours':36,'PB1_CPU_hours':16,'training_raw_max':6,'evaluation_raw_max':8,
        'protocol_base8_raw_text_is_historical_superseded_by_this_direct_numeric_amendment':True}
    policy['updated_at']=utcnow()
    if policy['budget']!=frozen_budget or any(phase[k]!=v for k,v in unchanged_phase.items()):
        raise ValueError('Unapproved cap/count change')
    charge=folder/'ACTIVATION_CPU_ACCOUNTING.json'
    seconds=time.monotonic()-began
    atomic_json(charge,{'at':utcnow(),'CPU_seconds':seconds,'GPU_seconds':0,'scope':'Measured idle authorization binding and byte backups','new_raw':False})
    state['budget_used']['cpu_job_wall_hours']+=seconds/3600
    phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
    phase.setdefault('support_CPU_receipts',[]).append({**ref(charge),'CPU_seconds':seconds})
    state.update(current_phase='PB1_ENGINEERING_ACCEPTANCE',updated_at=utcnow(),
        last_completed_action='Direct engineering cap8->11 only activated; repaired config005 ready, science still held')
    with (ROOT/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as out:
        out.write('\n\n2026-11-10 Asia/Shanghai direct PB1 confirmation: both delayed9 and newer11 replies received together; newer explicit engineering cap8->11 supersedes9, never additive. Only internal engineering raw ceiling changes, to complete repaired joint BC then C/D real acceptance.36GPUh/16CPUh/train6/eval8/engineering1800s/global caps/storage/final reserves/math/gates unchanged. All8 original cases/failures/fees retained. Runtime008/config005 use ORIGINAL BC zero fork, never failed positive state; science held until actual gates. NT1 and originalGoal remain paused; no newGoal/chat/agent/heartbeat. Authority: authorizations/PB1-engineering-raw11-confirmed-20261110.json.\n')
    state['current_goal_document']=ref(ROOT/'research/autonomy/CURRENT_GOAL.md')
    atomic_json(policy_path,policy)
    atomic_json(state_path,state)
    latest_path=ROOT/'research/autonomy/latest-continuation.json'
    latest=read_json(latest_path)
    latest.update(at=utcnow(),current_phase=state['current_phase'],PB1=phase,budget_snapshot=state['budget_used'],
        active_run_id=None,next_action='Execute frozen config005 as engineering raw9 with original1800s limit; actual joint GPU/cold gates mandatory. Raw ceiling11 only, all science currently held.')
    atomic_json(latest_path,latest)
    atomic_json(folder/'ACTIVATED.json',{'at':utcnow(),'complete':True,'authority':auth,'before_original_bytes':before,
        'only_cap_change':{'PB1_engineering_raw_max':[8,11]},'unchanged_global_budget':frozen_budget,
        'old_run_counts_and_fees_preserved':True,'STOP_original_bytes_unchanged':sha256(ROOT/'research/autonomy/STOP')==sha256(folder/'STOP.before.bin')})
    print({'activated':auth,'engineering_cap':11,'already_used':8,'no_new_science':True})


if __name__=='__main__':main()
