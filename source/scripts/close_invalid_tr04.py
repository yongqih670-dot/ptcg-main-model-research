"""Close incomplete TR04 without renewing its exhausted attempts or counters."""
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_activation

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state);validate_activation(root,read_json(root/'research/autonomy/policy.json'),state)
row=state['research_stage']['hypotheses']['TR04']
if row['status']!='started':raise RuntimeError('TR04 is already closed; do not repeat closure')
run=root/'runs/20261025T164055Z_tr04-failure-analysis_c7f812';report=read_json(run/'analysis.json')
if report['classification']!='invalid_incomplete_training_target_and_attempts_exhausted' or not report['complete'] or report['attempts']['attempt_count']!=2 or report['attempts']['further_TR04_attempts_allowed']!=0:
    raise RuntimeError('Authoritative invalid/exhausted analysis missing')
if report['new_committed_PPO_updates']!=0 or report['committed_model_cursor']['trained_decisions']!=248128:raise RuntimeError('Unexpected committed progress; inspect before closure')
before=copy.deepcopy(state)
protected={p:sha256(root/p) for p in ['research/opponents/release_anchor.json','research/opponents/final_holdout_v2.json','research/autonomy/CYCLE_REPORT_2026-10-23.md']}
evidence={'path':(run/'analysis.json').relative_to(root).as_posix(),'sha256':sha256(run/'analysis.json')}
result={'at':utcnow(),'hypothesis':'TR04','classification':'invalid','promotion_eligible':False,
    'reason':'Original training target incomplete and both original training attempts consumed; second attempt terminated on supervisor NVML query timeout after shared-GPU freezes.',
    'training_target':262144,'trained_decisions':248128,'new_second_attempt_complete_BO3':report['new_complete_BO3'],
    'new_second_attempt_decisions':report['new_decisions'],'recoverable_pending_decisions':report['all_recoverable_pending_decisions'],
    'original_checkpoint_sha256':report['original_checkpoint_sha256'],'training_attempts':report['attempts'],
    'forensic_evidence':evidence,'full_failure_archive':'runs/20261025T162703Z_tr04-failure-archive_c35193',
    'causal_limit':report['failure_causality'],'lambda_competitive_effect':None,
    'next_action':'Fix future cooperative resource pause and repeated archive IO overhead. Collect small server-only gradient diagnostics from already available complete training BO3 if needed, then preregister a genuinely distinct single-variable hypothesis from full H002; never restart/relabel TR04 to restore its attempts.',
    'champion_unchanged':state['champion_run_id'],'release_anchor_unchanged':state['release_anchor_run_id'],
    'final_holdout_used':False,'valid_hypothesis_count_unchanged':state['research_stage']['completed_valid_hypotheses'],
    'valid_no_promotion_streak_unchanged':state['research_stage']['consecutive_valid_hypotheses_without_promotion']}
rp=root/'research/autonomy/TR04-result.json'
if rp.exists():raise RuntimeError('TR04 result already exists; do not overwrite')
atomic_json(rp,result)
row.update(status='invalid',classification='invalid',closed_at=utcnow(),promotion_eligible=False,
    result_path=rp.relative_to(root).as_posix(),result_sha256=sha256(rp),failure_analysis=evidence,
    remaining_original_training_attempts=0,original_training_attempts_consumed=2)
state['research_stage']['events'].append({'at':utcnow(),'event':'hypothesis_invalid','hypothesis_id':'TR04',
    'evidence':evidence,'valid_count_and_no_promotion_streak_not_incremented':True,'all_old_costs_attempts_and_raw_runs_preserved':True})
state['research_stage']['completed_invalid_hypotheses']=sum(h.get('status')=='invalid' for h in state['research_stage']['hypotheses'].values())
state['research_stage']['engineering_tasks']['TR04_FAILURE_ANALYSIS'].update(status='completed',result_evidence=evidence)
state['hybrid_execution']['remote_training_active']=False
state.update(updated_at=utcnow(),current_phase='TR04_INVALID_FUTURE_PAUSE_REPAIR',
    next_action=result['next_action'])
for key in ['budget_used','consecutive_valid_runs_without_promotion','champion_run_id','release_anchor_run_id','blocker']:
    if state[key]!=before[key]:raise RuntimeError('Invalid closure altered protected ledger '+key)
for key in ['completed_valid_hypotheses','consecutive_valid_hypotheses_without_promotion','regular_raw_runs','final_raw_runs','diagnostic_hypotheses_started']:
    if state['research_stage'][key]!=before['research_stage'][key]:raise RuntimeError('Invalid closure altered valid/stopping counter '+key)
for path,digest in protected.items():
    if sha256(root/path)!=digest:raise RuntimeError('Protected pool/history changed')
atomic_json(sp,state)
text=f'''# TR04 终态与复盘

分类：无效实验；未晋级。原目标262,144个训练决策，实际已提交248,128个，缺14,016个。原两次训练attempt分别耗时7,160.515秒和2,162.969秒，累计9,323.484秒；不补时、不新增TR04 attempt。

第二次attempt在官方cg完成9个新BO3，新增1,279个决策；原待消费5,430个加新数据共6,709个。第1586系列的完整原子轨迹存在，但摘要未发布，已恢复至独立分析目录，原失败run与原始轨迹未改动。第二次attempt没有提交PPO更新，完整模型与优化器仍在原版本30 checkpoint中。

实际退出为监督器nvidia-smi查询8秒超时。两段整组冻结共{report['frozen_seconds_from_confirmed_receipts']:.3f}秒；冻结可能让子进程单调时钟超时跨过截止点，但未记录该查询的启动时刻，不能断言驱动异常或证明唯一原因。失败也不能说明lambda0.99提高或降低了对战强度。

完整290文件、428,558,422字节已核验并本地归档。原完整actor、优化器、轨迹、冻结历史对手、旧费用及停止记录保留；champion和最终池不变。有效完成假设与连续未晋级计数保持3。

后续保留原权重与证据，修复后续作业的协作式暂停和监控时限处理，再依据诊断预登记不同的新假设。严禁把原TR04改名重启来恢复attempt，也不以训练得分代替独立BO3评测。

证据：research/autonomy/TR04-result.json；runs/20261025T164055Z_tr04-failure-analysis_c7f812/analysis.json；runs/20261025T162703Z_tr04-failure-archive_c35193/file-receipts.json。
'''
(root/'runs'/report['source_run_id']/'analysis.md').write_text(text,encoding='utf-8')
c=read_json(root/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),goal_status='active',goal_complete=False,
    current_phase=state['current_phase'],active_run_id=None,active_exec_session_id=None,active_job_identity=None,
    own_service_frozen=False,new_complete_BO3_durably_archived=9,new_committed_PPO_updates=0,
    original_TR04_attempts_exhausted=True,original_TR04_further_training_allowed=False,
    original_TR04_remaining_training_attempts=0,TR04_classification='invalid',
    TR04_result_evidence={'path':rp.relative_to(root).as_posix(),'sha256':sha256(rp)},
    budget_used_snapshot=state['budget_used'],next_action=result['next_action'],this_turn_classification='progress')
atomic_json(root/'research/autonomy/latest-continuation.json',c)
print({'TR04':'invalid','new_complete_BO3':9,'new_decisions':1279,'further_TR04_attempts':0,
    'completed_valid_hypotheses':state['research_stage']['completed_valid_hypotheses'],
    'no_promotion_streak':state['research_stage']['consecutive_valid_hypotheses_without_promotion'],'champion_unchanged':True})
