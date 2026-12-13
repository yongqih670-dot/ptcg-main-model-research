"""Record the real no-update diagnosis and a distinct, unregistered next test."""
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
run=root/'runs/20261025T165837Z_post-tr04-gradient-diagnostic_c5eae0';metrics=read_json(run/'metrics.json')
audit=read_json(run/'remote-results/gpu-restore-audit.json');diagnostic=read_json(run/'remote-results/critic-gradient-diagnostic.json')
if not metrics.get('complete') or metrics['gpu_restore_audit']!=audit or audit['gradient_diagnostic']!=diagnostic:
    raise RuntimeError('Actual completed raw server gradient evidence missing or changed')
if diagnostic['optimizer_steps']!=0 or not audit['same_GPU_outputs_and_rng_exact'] or [r['series_id'] for r in diagnostic['rows']]!=[1543,1577]:
    raise RuntimeError('Unexpected sampling/update/restore evidence')
if state['research_stage']['hypotheses']['TR04']['status']!='invalid':raise RuntimeError('Do not reopen originalTR04')
before=copy.deepcopy(state)
def evidence(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
result={'at':utcnow(),'classification':'descriptive_no_update_gradient_diagnostic_complete','run_id':run.name,
    'metrics':evidence(run/'metrics.json'),'raw_diagnostic':evidence(run/'remote-results/critic-gradient-diagnostic.json'),
    'rows':diagnostic['rows'],'optimizer_steps':0,'full_original_checkpoint_and_fresh_GPU_RNG_still_exact':True,
    'conditional_logp_max_error':audit['conditional_logp_max_error'],'conditional_logp_tolerance':audit['conditional_logp_tolerance'],
    'interpretation':'Weighted shared value gradient is22%/62% of policy+entropy with small negative cosines. These two BO3 do not support value-gradient dominance. They motivate testing value feature stop-gradient as one variable, without treating it as proved causal improvement. Entropy gradient is about1% of policy gradient; no evidence here that it dominates.',
    'causal_limits':diagnostic['limits'],'promotion_eligible':False,'TR04_attempts_still_exhausted':True,
    'cooperative_pause_runtime_test':'Not observed: manual request arrived after the fresh payload reached its final stage; service completed before a paused progress/kernel observation. Keep actual pause integration pending. Normal cooperative-control path ran, but do not call pause acceptance passed.',
    'local_targeted_tests_passed':75,
    'next_action':'Finish fresh compact training/streaming route for new hypothesis; begin next bounded job with an early observed cooperative pause/resume while supervisor keeps running. Then test TR05 shared-value stop-gradient from original full H002 at matchedTR02 32768 samples, lambda.95/LR1e-5/all other PPO/deck/league settings fixed. Predeclare before optimizer steps and independently evaluate completeBO3. No TR04 restart or unpromotedv30 initializer.'}
rp=root/'research/autonomy/engineering/post-tr04-gradient-result-20261026.json';atomic_json(rp,result)
original=root/'runs/20261023T144339Z_tr02-ppo-lr1e5_9a0e14/config.json';training=read_json(original)
training['ppo']['critic_updates_shared_trunk']=False;training['hypothesis_id']='TR05'
training.update(primary_change='Prevent blind value loss gradients from updating shared Transformer; value head still learns. Original full H002,32768 decisions and all TR02 lambda.95/LR1e-5/reward/entropy/deck/league settings unchanged.',
    success_criteria='Independent frozen completeBO3 score gain with all unchanged reliability and confirmation criteria. Mechanism norms and training scores cannot qualify or promote.')
proposal={'at':utcnow(),'status':'proposed_not_registered','executable':False,'hypothesis_id':'TR05',
    'hypothesis':'Fitting a newly initialized blind critic only through its independent head reduces interference with the strong inherited actor while preserving policy gradients and improves independent BO3 outcomes at matched32768sample budget.',
    'single_primary_variable':'critic_updates_shared_trunk: true -> false','initialization':'original full H002 actor, fresh optimizer and reset blind last value output; never TR04 partial weights',
    'descriptive_motivation':evidence(rp),'matched_parameter_reference':evidence(original),'training_template':training,
    'sample_size':32768,'training_attempts_max':2,'training_attempt_seconds_max':7200,'hypothesis_compute_seconds_max':28800,
    'screen_and_confirmation':'Use unchanged frozen TR02/TR03-style precommitted50BO3 smoke,240BO3 independent screen, conditional800BO3 confirmation only when screen CI lower>0; no posthoc expansion. Final gates unchanged.',
    'engineering_preconditions':['Fresh compact prefix at version0 with complete original actor/optimizer/RNG and full future league; stream lossless raw trajectories/checkpoints within10GiB server and60GiB local caps',
        'Actual early cooperative pause/resume must be observed in same new bounded job before substantial sampling; no OS group freeze or deadline reset',
        'Verified terminal cache retirement only after durable full local archive and original-path/UID/identity proof; sourceeeb published recovery points/fullhistory remain protected',
        'Only authorized idleGPU4-7 one card,CPU2/RAM4GiB,ownIO bounded,20GiB free and existing final reserves'],
    'no_final_gate_relaxation_or_old_attempt_reset':True,'not_a_TR04_restart':True}
pp=root/'research/proposals/transformer_rl_v3/TR05_VALUE_GRADIENT.proposed.json';atomic_json(pp,proposal)
state['research_stage']['engineering_tasks']['POST_TR04_GRADIENT_DIAGNOSTIC'].update(status='completed',result_evidence=evidence(rp))
state['shared_server_safety'].update(cooperative_pause_runtime_verified=False,
    cooperative_pause_normal_path_evidence=evidence(run/'metrics.json'),
    cooperative_pause_local_tests_passed=75)
state.update(updated_at=utcnow(),current_phase='POST_TR04_DIAGNOSIS_COMPLETE_TR05_ROUTE_PREPARATION',
    next_action=result['next_action'])
for key in ['budget_used','champion_run_id','release_anchor_run_id','blocker','consecutive_valid_runs_without_promotion']:
    if state[key]!=before[key]:raise RuntimeError('Diagnostic changed protected ledger field '+key)
for key in ['completed_valid_hypotheses','consecutive_valid_hypotheses_without_promotion','regular_raw_runs','final_raw_runs','diagnostic_hypotheses_started']:
    if state['research_stage'][key]!=before['research_stage'][key]:raise RuntimeError('Engineering diagnostic changed scientific counters')
atomic_json(sp,state)
text='''# 原TR04之后的无更新诊断

实际完成两个预选完整BO3的共享梯度分解；未执行优化步，完整127张量模型、97份优化器状态和新进程GPU随机序列/推理检查保持一致。

价值梯度/策略加熵梯度范数比为0.218和0.619，夹角余弦为-0.086和-0.104。熵梯度约为策略梯度的1%。不支持“价值梯度占主导”或“熵主导”的结论；负夹角只为下一轮value特征停止梯度提供有限动机，不能预测Adam步长或实战胜率。

本轮人工协作暂停请求到达较晚，没有采集到实际暂停状态，不能宣称该项Linux验收通过。未来新作业应在早期明确观察暂停、父监督仍运行、内核frozen=0，再恢复；总时限不变。

TR04仍为无效实验，原attempt耗尽。下一轮拟从原完整H002重新初始化，以与TR02相同的32768决策、lambda0.95、actorLR1e-5等参数，只切断value损失到共享Transformer的梯度，独立value头继续拟合。先完成新作业的紧凑归档入口及预登记，再训练和独立BO3验证；不继承TR04的未晋级权重，不降低最终标准。
'''
(run/'analysis.md').write_text(text,encoding='utf-8')
c=read_json(root/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),goal_status='active',goal_complete=False,
    current_phase=state['current_phase'],active_run_id=None,active_exec_session_id=None,active_job_identity=None,
    own_service_frozen=False,this_turn_classification='progress',budget_used_snapshot=state['budget_used'],
    gradient_diagnostic_evidence=evidence(rp),TR05_proposal=pp.relative_to(root).as_posix(),TR05_registered=False,
    cooperative_pause_runtime_verified=False,cooperative_pause_probe_outcome='late_request_no_observed_pause',
    original_TR04_next_attempt_cap_seconds=0,original_TR04_remaining_training_attempts=0,
    next_action=result['next_action'])
atomic_json(root/'research/autonomy/latest-continuation.json',c)
print({'diagnostic_complete':True,'optimizer_steps':0,'gradient_ratios':[x['value_to_policy_entropy_l2_ratio'] for x in diagnostic['rows']],
    'TR05':'proposed_not_registered','TR04':'invalid_attempts_exhausted','scientific_raw_runs':state['budget_used']['executed_research_experiments'],
    'cooperative_pause_runtime_verified':False})
