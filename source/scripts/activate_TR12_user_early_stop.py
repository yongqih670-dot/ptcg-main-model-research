"""Persist the user's training stop while retaining recovery/evaluation authority."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow

def main():
    sp = ROOT / 'research/autonomy/state.json'
    state = read_json(sp)
    assert state.get('active_job') is None and not (ROOT / 'research/autonomy/job.lock').exists()
    source = '20261028T120947Z_tr12-volume-segment-002-timed_f86562'
    obs = sorted((ROOT / 'runs' / source / 'controller-failure-observations').glob('*.json'))[-1]
    evidence = read_json(obs)
    assert evidence['terminal_same_invocation'] and evidence['service_properties']['ControlGroup'] == ''
    stop = ROOT / 'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json'
    assert not stop.exists(), 'Stop already activated; never overwrite its receipt'
    backup = ROOT / 'research/autonomy/activations/TR12-user-early-stop-20261029'
    backup.mkdir()
    records = []
    targets = ['research/autonomy/state.json', 'research/autonomy/latest-continuation.json',
               'research/autonomy/CURRENT_GOAL.md', 'research/autonomy/preregistrations/TR12.json',
               'research/autonomy/engineering/TR12-fixed-completion-pipeline.json',
               'research/autonomy/engineering/TR12-timed-segment-002-pipeline.json',
               'ptcg_lab/volume_scope.py']
    for name in targets:
        path = ROOT / name
        dest = backup / name.replace('/', '__')
        dest.write_bytes(path.read_bytes())
        assert sha256(path) == sha256(dest)
        records.append({'source': name, 'backup': dest.relative_to(ROOT).as_posix(), 'sha256': sha256(dest)})
    directive = {
        'at': utcnow(), 'source_thread_id': '00000000-0000-0000-0000-0e2354c9a868',
        'source': 'Explicit human instruction relayed to the sole controller chat',
        'user_instruction': '不需要续训了，目前决策数量勉强也够，完成本段完整恢复验收后对训练结果进行评论分析吧，指挥主线程执行',
        'training_stopped_by_user': True, 'scientific_training_and_retries_forbidden': True,
        'allowed_work': ['missing local/server archive completion', 'full CPU cold recovery',
                         'zero-update GPU difference acceptance', 'actual-volume and cost reconciliation',
                         'frozen-protocol independent evaluation within existing budgets', 'result analysis'],
        'source_run_id': source, 'endpoint_selection': 'last committed update; never selected by win rate',
        'observed_version': 15, 'observed_actual_unique_lineage_decisions': 106935,
        'original_target': {'additional': 320768, 'absolute': 369941},
        'original_volume_goal_complete': False, 'new_budgets_or_hypotheses_authorized': False,
        'full_dataset_GitHub_upload_remains_cancelled': True,
        'preserve_all_originals_and_recovery_references': True,
        'terminal_observation': {'path': obs.relative_to(ROOT).as_posix(), 'sha256': sha256(obs)},
        'originals': records,
        'Goal_remains_paused_incomplete': True,
    }
    atomic_json(stop, directive)
    stopref = {'path': stop.relative_to(ROOT).as_posix(), 'sha256': sha256(stop)}
    state['forward_phases']['TR12'].update(training_stopped_by_user=True,
        training_stop_authority=stopref, no_further_training=True,
        evaluation_scope='frozen protocol at last committed early-stop endpoint; original budgets unchanged')
    state.update(status='ready', current_phase='TR12_USER_EARLY_STOP_RECOVERY_AND_EVALUATION',
                 active_run_id=None, updated_at=utcnow(),
                 next_action='Complete segment002 full archive/recovery and zero-update GPU acceptance, then frozen independent evaluation and analysis. Scientific training is prohibited.')
    state['research_stage']['hypotheses']['TR12'].update(training_status='stopped_by_user',
        original_training_target_complete=False, early_stop_authority=stopref)
    atomic_json(sp, state)
    for name in targets[4:6]:
        path = ROOT / name
        value = read_json(path)
        value.update(status='training_stopped_by_user', training_cancelled_at=utcnow(),
                     training_stop_authority=stopref, automatic_training_retry_forbidden=True)
        atomic_json(path, value)
    cp = ROOT / 'research/autonomy/latest-continuation.json'
    latest = read_json(cp)
    latest.update(at=utcnow(), current_phase=state['current_phase'], active_run_id=None,
                  TR12_timed_pipeline_live=False, TR12_training_route_ready=False,
                  TR12_training_stopped_by_user=True, training_stop_authority=stopref,
                  actual_latest_run_id=source, budget_snapshot=state['budget_used'],
                  next_action=state['next_action'])
    atomic_json(cp, latest)
    goal = ROOT / 'research/autonomy/CURRENT_GOAL.md'
    with goal.open('a', encoding='utf-8', newline='') as f:
        f.write('\n\n## 13. 2026-10-29 用户主动提前结束 TR12 训练\n\n'
                '用户明确要求不再续训，完成本段完整恢复验收后评测和分析。本条覆盖继续训练至369941的执行要求，原协议、训练量目标、失败、费用和截止证据保留；提前停止不等于原训练量目标完成。'
                '唯一终点为最后已提交更新的恢复终点，不按胜率挑选checkpoint；未优化尾部不得继续优化或计入有效训练量。'
                '仅在既有有效预算内补齐归档、CPU冷恢复、零更新GPU差异验收及原冻结5650BO3独立评测，既有门槛不变，不扩样、不窥视最终池、不自动晋级或提交。'
                '停止收据：`research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json`。完整训练数据GitHub上传继续取消，本地和服务器原件保留。\n')
    atomic_json(backup / 'receipt.json', {'at': utcnow(), 'authority': stopref, 'originals': records,
                                         'budgets_unchanged': state['budget_used']})
    print({'training_stopped_by_user': True, 'receipt': stopref, 'recovery_and_evaluation_pending': True})

if __name__ == '__main__':
    main()
