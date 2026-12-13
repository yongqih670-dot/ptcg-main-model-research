"""Record direct human approval without reopening any historical experiment."""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'research/autonomy/activations/TR13-volume-100000-20261030'


def main():
    DEST.mkdir(parents=True, exist_ok=False)
    protected = [
        'research/autonomy/policy.json', 'research/autonomy/state.json',
        'research/autonomy/latest-continuation.json', 'research/autonomy/CURRENT_GOAL.md',
        'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json',
        'research/autonomy/TR12-result.json',
        'research/autonomy/engineering/TR12-early-stop-full-recovery-accepted.json',
        'agents/learned/tr12-early-stop-v15/spec.json',
    ]
    hashes = {}
    for name in protected:
        data = (ROOT / name).read_bytes()
        target = DEST / 'before' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    stamp = datetime.now(timezone.utc).isoformat()
    authorization = {
        'schema': 'direct_human_forward_stage_authorization_v1', 'at': stamp,
        'controller_thread': '00000000-0000-0000-0000-eae5e339ca7f',
        'source': 'direct_human_answer_in_controller_thread',
        'question': '是否授权新建一个独立阶段，从 TR12 version15 完整状态新增训练 100,000 个有效唯一决策并做终点评测？确认后仍沿用 GPU4–7 启动时空闲、原 CPU/内存份额及共享保护；不恢复旧 Goal。',
        'answer': '授权新建一个独立阶段，从当前状态新增训练 100,000 个有效唯一决策即可停止并做终点评测',
        'phase': 'TR13', 'scientific_parent': 'TR12 version15',
        'parent_lineage_unique_decisions': 106935,
        'additional_successfully_optimized_unique_decisions': 100000,
        'absolute_lineage_unique_target': 206935,
        'inherited_pending_decisions': 6807,
        'completed_BO3_update_boundary_overshoot_reported': True,
        'inherited_pending_and_new_sampling_coverage_separately_reported': True,
        'full_state_inheritance_required': True,
        'scientific_variable': 'additional_training_volume_only',
        'PPO_opponents_precision_unchanged': True,
        'checkpoint_profile': 'research/autonomy/framework-v2-checkpoint-cadence.json',
        'GPU_indices': [4, 5, 6, 7], 'preferred_GPU_indices': [7, 6],
        'idle_at_start_required': True, 'shared_resource_protection': True,
        'CPU_and_memory': 'at_most_original_realtime_per_GPU_share',
        'no_new_Goal_chat_subagent_heartbeat': True,
        'historical_TR12_LM02_results_stops_fees_counts_preserved': True,
        'full_data_retained_local_server_only': True,
        'final_pool_promotion_submission_authorized': False,
        'status': 'authorized_preparing_driver_difference_acceptance',
    }
    path = ROOT / 'research/autonomy/authorizations/TR13-volume-100000-20261030.json'
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps(authorization, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    receipt = {'at': stamp, 'before_sha256': hashes,
               'authorization': {'path': path.relative_to(ROOT).as_posix(),
                                 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()},
               'active_scientific_job': None, 'runtime_activation_pending': True}
    (DEST/'authorization-receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'authorization': receipt['authorization'], 'parent_unique':106935, 'target_unique':206935}))


if __name__ == '__main__':
    main()
