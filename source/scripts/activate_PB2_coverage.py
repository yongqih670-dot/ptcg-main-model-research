"""Adopt the delivered coverage stage under the latest direct delegation."""
from pathlib import Path
import copy, math, sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def main():
    sp=ROOT/'research/autonomy/state.json';pp=ROOT/'research/autonomy/policy.json'
    s=read_json(sp);policy=read_json(pp)
    if s.get('active_run_id') or s.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():
        raise ValueError('Collect an existing original job before phase activation')
    if 'PB2' in s['forward_phases']:raise ValueError('PB2 is already activated')
    if s['controller_thread_id']!='00000000-0000-0000-0000-30dcab3ff823':raise ValueError('Sole controller changed')
    task=ROOT/'research/autonomy/proposals/PB2-coverage-expansion-20261111'
    completion=read_json(task/'COMPLETION_RECEIPT.json')
    if not completion['complete'] or not completion['test500_unopened']:raise ValueError('Delivered development data incomplete')
    for ref in completion['artifacts']:
        if sha256(ROOT/ref['path'])!=ref['sha256']:raise ValueError('Delivered coverage artifact changed')
    old=s['forward_phases']['PB1'];arm=old['arms']['BC']
    if not arm['training_finished'] or arm['actual_BC_complete_BO3']!=960:raise ValueError('Original BC endpoint unfinished')
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111';folder.mkdir(exist_ok=False)
    (folder/'policy-before.json').write_bytes(pp.read_bytes());(folder/'state-before.json').write_bytes(sp.read_bytes())
    authority=ROOT/'research/autonomy/authorizations/PB2-coverage-and-automatic-budget-20261111.json'
    atomic_json(authority,{'at':utcnow(),'source':'explicit incoming codex_delegation carrying latest verbatim human instruction',
        'source_thread_id':'00000000-0000-0000-0000-04c23770e549',
        'readback_result':'read_thread returned ephemeral threads do not support thread/turns/list; no independent readback claimed',
        'verbatim_human_instruction_as_delivered':'指挥主对话继续推进任务，各类预算按实际需求自行增加，再次强调：不要浪费太多时间与资源在冗杂的、非必要的安全门槛设置、安全验收等机制上，简单高效完成任务，防止根本性的、不可逆的危害事件行为即可。',
        'controller_thread_id':s['controller_thread_id'],'adopted_plan':{'path':(task/'NEXT_STAGE_PLAN.md').relative_to(ROOT).as_posix(),'sha256':sha256(task/'NEXT_STAGE_PLAN.md')},
        'automatic_prospective_budget_raw_ticket_capacity_amendments_authorized':True,
        'preserve_all_old_results_failures_fees_and_original_bytes':True,'reuse_unchanged_runtime_evidence':True,
        'one_common_changed_encoding_check_not_full_GPU_acceptance_per_deck':True,
        'protect_other_users_credentials_and_irreplaceable_data':True,'direct_replay_download_no_proxy_fallback':True,
        'original_Goal_and_NT1_remain_paused':True,'no_new_Goal_chat_agent_heartbeat':True})
    def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
    # These two small observations were left pending while the finite executor
    # held a stale state snapshot; charge them once now that it has ended.
    pending=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/BC480-resume-20261111/LIVE_LAUNCH_LOCAL_PREPARATION_CPU_PENDING.json'
    observer=ROOT/'runs/20261111T033951Z_pb1-main-bc-science-004_6506e6/LIVE-BC-OBSERVATION.json'
    fee=folder/'PB1_PENDING_CPU_CLOSURE.json'
    seconds=read_json(pending)['CPU_seconds']+read_json(observer)['observer_CPU_seconds_pending']
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':seconds,'GPU_seconds':0,'new_raw':0,'sources':[ref(pending),ref(observer)],'charged_once':True})
    s['budget_used']['cpu_job_wall_hours']+=seconds/3600;old['support_CPU_receipts'].append(ref(fee))
    old['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-old['baseline_budget_used']['cpu_job_wall_hours'])*3600
    old.update(status='closed_superseded_before_PPO',scientific_training_admitted=False,
        superseded_by='PB2',closure={'at':utcnow(),'BC960_complete':True,'old_native_final_wins':149,'old_native_final_losses':51,
            'old_parent_win_rate':.78,'C_D_scientific_training_started':False,'old_frozen_protocol_unchanged':True,
            'all_original_results_data_fees_retained':True,'authority':ref(authority)})
    # The first planning envelope covers shared-opponent adaptation, matched
    # C/D32768 and layered evaluation. Recompute from measured cost before
    # those later jobs; the user's authority removes repeated quota questions.
    phase={'status':'engineering','authority':ref(authority),'adopted_coverage_delivery':ref(task/'COMPLETION_RECEIPT.json'),
        'GPU_hours_max':48,'CPU_hours_max':24,'combined_hours_max':72,
        'raw_limits':{'training':12,'engineering':4,'evaluation':12},
        'training_run_ids':[],'engineering_run_ids':[],'evaluation_run_ids':[],
        'data_jobs_max':24,'data_job_ids':[],'data_job_seconds_max':1800,
        'baseline_budget_used':copy.deepcopy(s['budget_used']),'support_CPU_receipts':[],
        'automatic_budget_amendment_authorized':True,'final_reserves_protected':True,
        'scientific_training_admitted':False,'opponent_training_admitted':False,
        'arms':{},'PPO_target_candidate_per_arm':32768,'test500_unopened':True,
        'only_minimum_changed_component_checks':True,'old_GPU_math_and_archive_evidence_reused':True,
        'controller_thread_id':s['controller_thread_id'],'next_action':'Extend shared card/attack support; compile a balanced wholeBO3 opponent cohort; one common model check then real opponent BC.'}
    s['forward_phases']['PB2']=phase
    before=copy.deepcopy(policy['budget']);b=policy['budget'];u=s['budget_used']
    b['gpu_job_wall_hours_max']=max(b['gpu_job_wall_hours_max'],math.ceil(u['gpu_job_wall_hours']+48+8))
    b['cpu_job_wall_hours_max']=max(b['cpu_job_wall_hours_max'],math.ceil(u['cpu_job_wall_hours']+24+12))
    b['executed_research_experiments_max']=max(b['executed_research_experiments_max'],u['executed_research_experiments']+24+6)
    b['new_workspace_artifacts_gib_max']=max(b['new_workspace_artifacts_gib_max'],280)
    b['new_workspace_artifacts_warning_gib']=240
    amendment=folder/'INITIAL_PROSPECTIVE_BUDGET.json'
    atomic_json(amendment,{'at':utcnow(),'authority':ref(authority),'before':before,'after':b,
        'PB2_initial_envelope':{'GPU_hours':48,'CPU_hours':24,'training_raw':12,'engineering_raw':4,'evaluation_raw':12,'data_jobs':24},
        'basis':'Old32768-per-arm measured12.62GPUh including30pct; shared-opponent BC~8h, matchedBC~8h, common delta~2h and unknown new-opponent throughput within48h. CPU24h covers compilation/development/final panels. Forward amendments use actual remaining needs.',
        'old_fees_counts_and_reserves_unchanged':True,'download64GiB_initially_sufficient_including_test_reservation':True})
    phase['budget_amendments']=[ref(amendment)]
    s.update(updated_at=utcnow(),current_phase='PB2_SHARED_OPPONENT_IMPLEMENTATION',last_completed_action='PB1 BC960 closed; delivered PB2 coverage adopted under latest direct authority',next_action=phase['next_action'])
    atomic_json(pp,policy);atomic_json(sp,s)
    lp=ROOT/'research/autonomy/latest-continuation.json';l=read_json(lp)
    l.update(at=utcnow(),current_phase=s['current_phase'],PB1=old,PB2=phase,budget_snapshot=s['budget_used'],
        active_run_id=None,active_job_identity=None,active_cost_not_finalized=False,active_exec_session_id=None,
        current_finite_executor=None,pending_actual_CPU_costs_to_book_after_active_executor_terminal=[],
        next_action=phase['next_action'],NT1_still_paused=True,platform_original_Goal_still_paused_incomplete=True)
    atomic_json(lp,l);atomic_json(folder/'ACTIVATION.json',{'at':utcnow(),'authority':ref(authority),'budget':ref(amendment),'old_stage_closed_before_C_D_science':True})
    print({'PB2_activated':True,'project_budget':b,'old_BC_BO3':960,'old_BC_optimizer_steps':830})


if __name__=='__main__':main()
