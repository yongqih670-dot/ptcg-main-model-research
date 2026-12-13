"""Activate the direct eleven-to-twelve engineering grant, no other caps."""
from pathlib import Path
import copy,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';pp=ROOT/'research/autonomy/policy.json'
    state=read_json(sp);policy=read_json(pp);ph=state['forward_phases']['PB1']
    if state['controller_thread_id']!='00000000-0000-0000-0000-30dcab3ff823' or state.get('active_run_id') or state.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():raise ValueError('Idle sole PB1 controller required')
    from ptcg_lab.remote_lease import validate_no_unreconciled_remote
    validate_no_unreconciled_remote(ROOT,state)
    if ph['raw_limits']!={'training':6,'engineering':11,'evaluation':8} or len(ph['engineering_run_ids'])!=11:raise ValueError('Only the actual exhausted11 engineering allowance may change')
    folder=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/engineering-raw12-confirmation-20261110';folder.mkdir(exist_ok=False)
    backups={}
    for name in ['policy.json','state.json','latest-continuation.json','CURRENT_GOAL.md','STOP']:
        p=ROOT/'research/autonomy'/name;b=folder/(name+'.before.bin');b.write_bytes(p.read_bytes());backups[name]=ref(b)
    original_budget=copy.deepcopy(policy['budget']);unchanged={k:copy.deepcopy(ph[k]) for k in ['GPU_hours_max','CPU_hours_max','combined_hours_max','training_run_ids','engineering_run_ids','evaluation_run_ids','final_reserves_protected']}
    ap=ROOT/'research/autonomy/authorizations/PB1-engineering-raw12-confirmed-20261110.json'
    if ap.exists():raise FileExistsError('Immutable direct authorization')
    atomic_json(ap,{'at':utcnow(),'source':'Direct human async answer in the sole PB1 controller chat','controller_thread_id':state['controller_thread_id'],
        'question_item_id':'["request_user_input_async","call_7c564ebe92fe48969f3de734781d9522",0]',
        'verbatim_answer':'仅将工程 raw 上限提高到 12（推荐）','prior_authority':ph['engineering_raw_authorization'],
        'only_numeric_cap_change':{'PB1_engineering_raw_max':{'old':11,'new':12}},
        'purpose':'One actual D native PPO/cold acceptance after D is built from the original real completed main BC endpoint',
        'unchanged':{'GPU_hours':36,'CPU_hours':16,'training_raws':6,'evaluation_raws':8,'engineering_case_seconds':1800,
            'global_budget':original_budget,'final_reserves':{'GPU_hours':8,'CPU_hours':12,'research_raws':6}},
        'all_old_raws_attempts_failures_fees_and_full_data_preserved':True,'no_NT1_automatic_amendment_used':True,
        'main_BC_latest_start_was_zero_updates_and_physical_capacity_held':ph['latest_failed_main_BC_zero_start'],
        'D_science_requires_actual_D_engineering_and_both_arm_acceptance':True,'no_Goal_chat_agent_or_heartbeat_created':True})
    auth=ref(ap);ph['raw_limits']['engineering']=12;ph['engineering_raw_authorization']=auth;ph['forward_engineering_raw_amendments'].append(auth)
    ph['engineering_raw12_question']={'user_answer_pending':False,'approved':True,'authority':auth}
    policy['forward_authorizations']['PB1_engineering_raw12']=auth;scope=policy['forward_engineering_scopes']['PB1_current']
    scope.update(authority=auth,engineering_raw_max=12)
    policy['updated_at']=utcnow()
    if policy['budget']!=original_budget or any(ph[k]!=v for k,v in unchanged.items()):raise ValueError('No unapproved caps/count changes')
    cost=time.monotonic()-began+2;fee=folder/'ACTIVATION_CPU_ACCOUNTING.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_raw':0})
    state['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    ph['support_CPU_receipts'].append(ref(fee));state.update(updated_at=utcnow(),last_completed_action='Direct engineering11->12 only activated; main BC remains zero and physical-capacity held; training6/eval8 unchanged')
    goal=ROOT/'research/autonomy/CURRENT_GOAL.md'
    with goal.open('a',encoding='utf-8') as stream:
        stream.write('\n\n2026-11-10 direct PB1 engineering11->12 only confirmed in sole controller chat.36GPUh/16CPUh/train6/eval8/engineering1800s/global caps/storage/final reserves unchanged. Original BC/C GPU procedures accepted, including C raw002 same-original-raw1361.654s CPU closure with original wrapperexit1 retained; runtime011 has only a tested terminal fixed-panel collection correction. Main protocol frozen before main outcomes:BC480/960,C/D8192 each,fixed4400finalBO3,500testIDs unopened. Before200CPU panel156W44L/zeroerrors. First main BC startup failed at filesystem reserve before GPU service or uploaded blobs/samples/optimizer; raw/29.406GPU-accounted seconds/73.422preparationCPU seconds retained. Latest read-only physicalfree20.846GiB versus required24.238GiB, not an active task. D must still originate from the real finished main BC and pass actual engineering. No science or old paused Goal/NT1 resumed by this numeric amendment. Authority:authorizations/PB1-engineering-raw12-confirmed-20261110.json. Read current state/latest-continuation and actual receipts for later progress.\n')
    state['current_goal_document']=ref(goal);atomic_json(pp,policy);atomic_json(sp,state)
    lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),PB1=ph,budget_snapshot=state['budget_used'],active_run_id=None,active_job_identity=None,
        next_action='Read-only physical capacity/immutable duplicate inventory. Main BC remains original zero, no active job; engineering12 confirmed for future real D only, training6/eval8 unchanged. No automatic raw or storage amendment.')
    atomic_json(lp,latest);atomic_json(folder/'ACTIVATED.json',{'at':utcnow(),'complete':True,'authority':auth,'before_original_bytes':backups,
        'only_numeric_cap_change':{'engineering':[11,12]},'all_old_counts_and_fees_preserved':True,
        'STOP_unchanged':sha256(ROOT/'research/autonomy/STOP')==sha256(folder/'STOP.before.bin')})
    print({'authority':auth,'engineering_cap':12,'used':11,'training_cap':6,'evaluation_cap':8,'physical_capacity_hold_unchanged':True})
if __name__=='__main__':main()
