"""Forward-only activation of the latest exact human TR11/run allowances."""
import copy
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_activation,activation_protected_hashes

sp=ROOT/'research/autonomy/state.json';pp=ROOT/'research/autonomy/policy.json'
s=read_json(sp);policy=read_json(pp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s);validate_activation(ROOT,policy,s)
assert policy['budget']['executed_research_experiments_max']==40
assert policy['stopping']['new_raw_research_runs_max']==30 and policy['stopping']['new_raw_research_runs_regular_max']==24
row=s['research_stage']['hypotheses']['TR11'];pr=ROOT/row['preregistration_path'];plan=read_json(pr)
assert row['run_ids']==['20261027T151831Z_tr11-fixed-opponent-3CPU-basic-learning_a4c4b7']
assert plan['training_attempts_max']==1 and plan['max_raw_runs']==2
before_counters=copy.deepcopy(s['budget_used']);stage=s['research_stage']
before_stage={k:copy.deepcopy(stage[k]) for k in ['regular_raw_runs','final_raw_runs','completed_valid_hypotheses','consecutive_valid_hypotheses_without_promotion','diagnostic_hypotheses_started','diagnostic_hypotheses_completed']}
folder=ROOT/'research/autonomy/activations/TR11-attempt3-raw42-20261027';assert not folder.exists();folder.mkdir()
paths=['research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/preregistrations/TR11.json',
    'research/autonomy/CURRENT_GOAL.md','research/autonomy/latest-continuation.json','research/autonomy/current-goal-revision.json','AGENTS.md']
before={}
for i,relative in enumerate(paths):
    path=ROOT/relative;backup=folder/f'{i}-{path.name}'
    with backup.open('xb') as out:out.write(path.read_bytes());out.flush();os.fsync(out.fileno())
    before[relative]={'path':backup.relative_to(ROOT).as_posix(),'sha256':sha256(backup)}
auth=ROOT/'research/autonomy/authorizations/TR11-attempt3-raw4-project42-20261027.json'
assert not auth.exists()
original=ROOT/'runs'/row['run_ids'][0];deadline=read_json(original/'remote-job.json')['deadline_unix']
atomic_json(auth,{'at':utcnow(),'source':'Direct latest human instruction in current chat',
    'user_text':'TR11的attempt总上限设为3，TR11的研究raw上限设为4，项目总raw上限提高到42。还有什么事项需要提前确认的，尽快提出，我要确保夜间训练不会中断',
    'controller_thread_id':s['controller_thread_id'],'TR11_training_attempts_max':3,'TR11_research_raw_max':4,
    'project_research_raw_max':42,'derived_active_stage_new_raw_max':32,'derived_active_stage_regular_raw_max':26,
    'derivation':'Baseline10 + stage32 = global42; stage regular26 + final6 =32. Only the two newly authorized ordinaryraw are added.',
    'first_failed_attempt_still_counted':True,'additional_training_attempts_max':2,'new_hypothesis_increment':0,
    'CPU_quota_cores':3,'memory_GiB':32,'per_training_job_requested_seconds_max':30000,
    'hypothesis_cumulative_seconds_max_unchanged':28800,'original_absolute_remote_deadline_unix':deadline,
    'GPU_CPU_hour_caps_unchanged':60,'final_raw_reserve_unchanged':6,'final_GPU_hours_unchanged':8,'final_CPU_hours_unchanged':12,
    'new_actual_unique_PPO_target_unchanged':16384,'evaluation_unchanged':'parent400 + endpoint400 completeBO3, one predeclared evaluation',
    'all_prior_attempts_failures_fees_stops_and_validity_counts_preserved':True,
    'any_positive_update_requires_full_state_checkpoint_recovery_not_parent_restart':True,
    'no_second_goal_controller_agent_or_default_heartbeat':True})
authority={'path':auth.relative_to(ROOT).as_posix(),'sha256':sha256(auth)}
parent_receipt=stage['activation_receipt'];parent_hash=sha256(ROOT/parent_receipt)
policy['policy_version']='2026-10-27-v3-TR11-attempt3-raw42-forward'
policy['budget']['executed_research_experiments_max']=42
policy['stopping'].update(new_raw_research_runs_max=32,new_raw_research_runs_regular_max=26,
    raw_research_global_limit_unchanged=False,
    latest_forward_raw_allowance={'authority':authority,'global':42,'new_stage':32,'regular':26,'reserved_final':6})
policy.setdefault('forward_authorizations',{})['TR11_attempt3_raw42']=authority
atomic_json(pp,policy)
plan.update(training_attempts_max=3,max_raw_runs=4,updated_at=utcnow(),
    explicit_attempt_raw_amendment={'authority':authority,'previous_preregistration':before['research/autonomy/preregistrations/TR11.json'],
        'first_failed_training_run':original.name,'remaining_training_attempts':2,
        'all_scientific_settings_targets_samples_and_seeds_unchanged':True,
        'deadline_and_cumulative_costs_not_reset':True},
    allowed_future_bindings='Exact prospective attempt2/3 source/recovery/config hashes and completed endpoint evaluation binding within current explicit authority; no fresh parent restart after positive updates.')
atomic_json(pr,plan);row['preregistration_sha256']=sha256(pr)
row.update(training_attempts_limit=3,additional_training_attempts_authorized=2,
    authorized_training_attempts_remaining=2,attempt_raw_authority=authority,
    proposed_additional_attempt_requires_explicit_authorization=False)
receipt=folder/'receipt.json'
atomic_json(receipt,{'at':utcnow(),'status':'complete','cycle_id':stage['cycle_id'],
    'parent_activation_receipt':parent_receipt,'parent_activation_receipt_sha256':parent_hash,
    'previous_policy_sha256':before['research/autonomy/policy.json']['sha256'],'policy_sha256':sha256(pp),
    'authority':authority,'before_files':before,'scope':'Only prospective TR11attempt3/raw4 and project42/stage32/regular26. All original charges/counts/final reserves remain.',
    'old_migration_and_old_receipts_untouched':True})
stage['activation_receipt']=receipt.relative_to(ROOT).as_posix()
stage.setdefault('events',[]).append({'at':utcnow(),'event':'explicit_TR11_attempt3_raw4_project42_forward_allowance','authority':authority})
goal_path=ROOT/'research/autonomy/CURRENT_GOAL.md';goal=goal_path.read_text(encoding='utf-8')
goal=goal.replace('最多 40 个 raw research run','最多 42 个 raw research run').replace('30 个新增 raw run，其中普通最多 24','32 个新增 raw run，其中普通最多 26')
note='\n最新前向授权（2026-10-27）：TR11训练attempt总上限3（含已失败第1次），本假设研究raw总上限4；项目raw总上限42，对应原基线10加当前阶段32（普通26、最终预留6）。仅增加这两次剩余训练机会所需额度，不新增假设、不重置旧失败/费用/attempt/停止计数。TR11使用3CPU/32GiB、单张启动时空闲的授权GPU；单作业允许上限500分钟，仍受原假设累计8小时、原绝对截止和剩余预算更紧值约束。参数、实际新增16,384决策目标及父/终点各400BO3评测不变。授权和旧原文见 `activations/TR11-attempt3-raw42-20261027/receipt.json`。\n'
goal=goal.replace('## 1. 总目标与成功定义',note+'\n## 1. 总目标与成功定义',1)
goal_path.write_text(goal,encoding='utf-8')
ag=ROOT/'AGENTS.md';text=ag.read_text(encoding='utf-8')
text=text.replace('- 原累计40raw/60GPU小时/60CPU小时','- 当前累计42raw/60GPU小时/60CPU小时').replace('12假设/30新增raw','12假设/32新增raw')
text=text.replace('# PTCG 项目执行约定',note+'\n# PTCG 项目执行约定',1)
ag.write_text(text,encoding='utf-8')
revision={'at':utcnow(),'revision':'TR11-attempt3-raw42-forward-20261027',
    'current_goal':{'path':goal_path.relative_to(ROOT).as_posix(),'sha256':sha256(goal_path)},
    'receipt':receipt.relative_to(ROOT).as_posix(),'previous_revision':before['research/autonomy/current-goal-revision.json'],
    'goal_id':'00000000-0000-0000-0000-4000ec5b6d9f','observed_platform_status':'paused',
    'platform_body_edit_supported':False,'platform_body_updated':False,'platform_status_mutated':False,
    'new_goal_or_controller_created':False,'to_thread_id':s['controller_thread_id'],'policy_current_sha256':sha256(pp)}
atomic_json(ROOT/'research/autonomy/current-goal-revision.json',revision)
s.update(updated_at=utcnow(),current_phase='TR11_ATTEMPT3_RAW42_AUTHORIZED',
    latest_TR11_attempt_raw_authority=authority,
    next_action='Use remaining atmost2 TR11training attempts within originaldeadline/cumulative budget; fixed path repair first validated, full state after anypositive update. Keep one800BO3 evaluation and final6raw protected. No further ordinary repair confirmation needed.')
assert s['budget_used']==before_counters and all(stage[k]==v for k,v in before_stage.items())
atomic_json(sp,s);validate_activation(ROOT,policy,s);activation_protected_hashes(ROOT,stage['activation_receipt'])
latest=read_json(ROOT/'research/autonomy/latest-continuation.json')
latest.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],
    TR11_latest_attempt_raw_authority=authority,TR11_training_attempts_total_max=3,TR11_research_raw_max=4,
    project_research_raw_max=42,regular_raw_remaining=26-stage['regular_raw_runs'],
    budget_snapshot=s['budget_used'],current_goal_revision=revision['revision'])
atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
print({'activated':True,'TR11_attempts_total':3,'TR11_raw_max':4,'project_raw_max':42,
    'stage_new_raw_max':32,'regular_raw_max':26,'final_raw_reserved':6,'all_counters_unchanged':True,
    'receipt':receipt.relative_to(ROOT).as_posix()})
