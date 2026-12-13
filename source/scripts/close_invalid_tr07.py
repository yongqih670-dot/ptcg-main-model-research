"""Close the exhausted, incomplete TR07 without changing valid-stop counters."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active forensic job first')
validate_no_unreconciled_remote(p,s);stage=s['research_stage'];task=stage['engineering_tasks']['TR07_FAILURE_ANALYSIS']
run=p/'runs'/task['run_ids'][-1];a=read_json(run/'analysis.json')
if (not a.get('complete') or a.get('classification')!='invalid_incomplete_training_target_and_attempts_exhausted'
        or a['attempts']['count']!=2 or a['attempts']['remaining']!=0 or a['trained_decisions']!=16646
        or a['committed_PPO_updates']!=2 or not a['actor_information_isolation_passed']):
    raise ValueError('Reinspect actual source results; do not overwrite unexpected evidence')
if stage['completed_valid_hypotheses']!=3 or stage['consecutive_valid_hypotheses_without_promotion']!=3:raise ValueError('Do not reinterpret valid counters')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
rp=p/'research/autonomy/TR07-result.json'
if rp.exists():raise RuntimeError('TR07 already closed; no duplicate closure')
atomic_json(rp,{'at':utcnow(),'hypothesis_id':'TR07','classification':'invalid','promotion_eligible':False,
    'reason':'Originaltwoattempts consumed: first disk reserve forecast failure after two fullPPO publications; second local Windows atomicstate publication failure. Target32768 incomplete. No third or renamedcontinuation.',
    'trained_decisions':a['trained_decisions'],'committed_PPO_updates':a['committed_PPO_updates'],
    'new_complete_CPU_sampled_BO3':a['new_complete_CPU_sampled_BO3'],'new_untrained_complete_decisions':a['new_untrained_complete_decisions'],
    'inherited_complete_BO3_history':a['inherited_complete_BO3_history'],'full_analysis':ev(run/'analysis.json'),
    'all_costs_attempts_raw_data_and_stops_retained':True,'attempts_remaining':0,
    'total_accounted_seconds':a['attempts']['total_accounted_seconds'],'second_charged_full7200_conservative_cap':True,
    'strength_effect':None,'valid_hypotheses_and_no_promotion_streak_remain':3,
    'champion_and_release_anchor_unchanged':s['champion_run_id'],'final_pool_accessed':False})
stage['hypotheses']['TR07'].update(status='invalid',classification='invalid',closed_at=utcnow(),promotion_eligible=False,
    remaining_original_training_attempts=0,original_training_attempts_consumed=2,result_path=rp.relative_to(p).as_posix(),result_sha256=sha256(rp))
stage['completed_invalid_hypotheses']=sum(h.get('status')=='invalid' for h in stage['hypotheses'].values())
stage['events'].append({'at':utcnow(),'event':'hypothesis_invalid','hypothesis_id':'TR07','evidence':ev(rp),
    'valid_count_and_streak_unchanged':True,'all_old_costs_attempts_raw_runs_and_stops_retained':True})
task.update(status='completed',completed_at=utcnow(),result_evidence=ev(run/'metrics.json'))
event='TR07-terminal-archive-and-distinct-TR08-preparation-20261026'
if any(x.get('event')==event for x in s['engineering_accounting']):raise RuntimeError('Already charged focused local work')
s['engineering_accounting'].append({'at':utcnow(),'event':event,'cpu_seconds_conservatively_charged':120,'scientific_raw_runs_added':0,
    'scope':'Focused route/atomic/journal/tiering regression checks and bounded readonly SSH differential, hypothesis preparation; controlledarchive/forensicjobs billed separately.'})
s['budget_used']['cpu_job_wall_hours']+=120/3600
s.update(updated_at=utcnow(),current_phase='TR07_INVALID_FULL_EVIDENCE_RETAINED',
    next_action='FreshidleauthorizedGPU probe; registerdistinctTR08actorLR1e-5to3e-6 fromfulloriginalH002. AllothermatchedTR02settings fixed; CPU sampling/GPU PPO with preoptimizerparity. Finalreserves and scientificgates unchanged.')
atomic_json(sp,s)
ap=p/'AGENTS.md';ap.write_text('> 2026-10-26 最新：TR07 原两次训练尝试均已失败并关闭 invalid，保留两个已提交PPO更新/16,646训练决策和第二次完整CPU采样尾部；全部远端输出已有完整哈希归档及本地取证。第二次丢失控制器按完整7200秒保守计费；不得第三次或改名续跑。真实Windows原子状态写入已修复并实测，有效假设/连续未晋级仍3。下一真实单变量假设为TR08 actor学习率1e-5→3e-6，从完整原H002开始，value0.5/entropy0.01/lambda0.95等恢复匹配TR02；每批CPU采样在GPU优化前验证概率/值一致性。\n\n'+ap.read_text(encoding='utf-8'),encoding='utf-8')
latest=p/'research/autonomy/latest-continuation.json';old=read_json(latest);hist=p/'research/autonomy/continuation-history'/('20261026-before-TR07-closure.'+sha256(latest)[:16]+'.json');atomic_json(hist,old)
atomic_json(latest,{'at':utcnow(),'goal_status':'active','goal_complete':False,'authoritative_state':'research/autonomy/state.json',
    'history_preserved':ev(hist),'current_phase':s['current_phase'],'active_run_id':None,'active_exec_session_id':None,
    'TR07_result':ev(rp),'budget_snapshot':s['budget_used'],'stage_valid_hypotheses':3,'stage_no_promotion_streak':3,
    'champion_unchanged':s['champion_run_id'],'next_action':s['next_action']})
print({'TR07':'invalid','original_attempts_remaining':0,'valid_streak':3,'next_scientific_variable':'actor_learning_rate3e-6'})
