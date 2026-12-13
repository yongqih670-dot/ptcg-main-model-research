"""Summarize immutable short-trial evidence; never select a model or train."""
import argparse
from datetime import datetime
from collections import Counter
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import torch
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow


def analyze(root, run_id, archive_run_id, history_pack_run_id=None):
    source = root / 'runs' / run_id
    archive = root / 'runs' / archive_run_id
    trial = read_json(source / 'metrics.json')
    if not trial.get('short_gpu_trial_passed') or not trial.get('model_selection_forbidden'):
        raise ValueError('Expected completed engineering-only short trial')
    checkpoint_path = archive / 'archive/checkpoint.pt'
    digest = sha256(checkpoint_path)
    if digest != trial['checkpoint_sha256']:
        raise ValueError('Returned checkpoint differs from prior fresh-GPU verification')
    receipts = read_json(archive / 'file-receipts.json')
    for row in receipts:
        path = archive / 'archive' / row['path']
        if path.stat().st_size != row['bytes'] or sha256(path) != row['sha256']:
            raise ValueError('Returned artifact changed: ' + row['path'])
    saved = torch.load(checkpoint_path, map_location='cpu', weights_only=False)
    updates = saved['updates']
    if (saved['version'], saved['trained_decisions'], saved['next_series_id']) != (
            trial['ppo_updates'], trial['trained_decisions'], trial['completed_bo3']):
        raise ValueError('Checkpoint cursor differs from trial evidence')
    if len(saved['model']) != 127 or len(saved['optimizer']['state']) != 97:
        raise ValueError('Full model or optimizer state missing')
    if sum(x['decisions'] for x in updates) != saved['trained_decisions']:
        raise ValueError('Update decision accounting differs')
    ids = [sid for update in updates for sid in update['series_ids']]
    if ids != list(range(trial['completed_bo3'])):
        raise ValueError('Complete BO3 update membership differs')
    steps = [step for update in updates for step in update['steps']]
    if not all(math.isfinite(v) for row in steps for v in row.values() if isinstance(v, float)):
        raise ValueError('Non-finite PPO metric')
    if not all(torch.isfinite(v).all().item() for v in saved['model'].values()):
        raise ValueError('Non-finite model tensor')
    total_seconds = sum(x['seconds'] for x in read_json(source / 'attempts.json'))
    cpu_initial = int(trial['kernel_initial']['cpu.stat'].splitlines()[0].split()[1])
    cpu_final = int(trial['kernel_final']['cpu.stat'].splitlines()[0].split()[1])
    committed = [(datetime.fromisoformat(x['at']), x['version']) for x in updates]
    interval = [(b[0] - a[0]).total_seconds() for a, b in zip(committed, committed[1:])]
    inventory = read_json(archive / 'inventory.json')
    complete = read_json(archive / 'metrics.json') if (archive / 'metrics.json').exists() else None
    if complete is not None and not complete.get('all_files_hash_verified_and_fsynced_locally'):
        raise ValueError('Archive completion lacks durable hash verification')
    raw_analysis = None
    if complete is not None:
        directory = archive / 'archive'
        summaries = [read_json(path) for path in sorted((directory / 'series').glob('[0-9]' * 6 + '.json'))]
        if [row['series_id'] for row in summaries] != list(range(trial['completed_bo3'])) or any(row['statuses'] != ['DONE', 'DONE'] for row in summaries):
            raise ValueError('Returned normal complete BO3 evidence differs')
        if read_json(directory / 'training-updates.json') != updates:
            raise ValueError('Standalone and checkpoint PPO update records differ')
        raw_decisions = 0
        for row in summaries:
            shard = directory / row['trajectory_path']
            if sha256(shard) != row['trajectory_sha256']:
                raise ValueError('BO3 raw rollout hash differs from summary')
            data = torch.load(shard, map_location='cpu', weights_only=False)
            if data['series_id'] != row['series_id'] or data['policy_version'] != int(row['policy_version']):
                raise ValueError('BO3 rollout policy/series identity differs')
            if len(data['decisions']) != row['learner_decisions']:
                raise ValueError('Raw learner decision count differs from summary')
            raw_decisions += len(data['decisions'])
        if raw_decisions != trial['trained_decisions']:
            raise ValueError('Raw rollout and committed update counts differ')
        league = read_json(directory / 'league.json')
        for entry in league['snapshots']:
            if sha256(directory / entry['path']) != entry['sha256']:
                raise ValueError('Frozen historical opponent changed')
        latest = torch.load(directory / league['snapshots'][-1]['path'], map_location='cpu', weights_only=True)
        if set(latest) != set(saved['model']) or any(not torch.equal(latest[k], saved['model'][k]) for k in latest):
            raise ValueError('Final frozen actor differs from checkpoint')
        resources = [json.loads(line) for line in (directory / 'resource-samples.jsonl').read_text(encoding='utf-8').splitlines()]
        raw_analysis = {
            'complete_bo3_records': len(summaries), 'learner_seats': dict(Counter(str(row['learner_seat']) for row in summaries)),
            'actual_training_bucket_draws': dict(Counter(row['assignment']['bucket'] for row in summaries)),
            'raw_decisions_verified': raw_decisions, 'all_immutable_snapshot_hashes_verified': True,
            'latest_frozen_model_exactly_matches_checkpoint': True,
            'collection_seconds_sum': sum(row['seconds'] for row in summaries),
            'learner_inference_seconds_sum': sum(row['learner_inference_seconds'] for row in summaries),
            'final_checkpoint_seconds': read_json(directory / 'progress.json')['last_checkpoint_seconds'],
            'unattributed_gpu_pid_observations': [{
                'at': row['at'], 'child_pid': row['child_pid'],
                'pids': row['gpu']['foreign_compute_pids_observed'],
                'after_learner_loop_final_progress': datetime.fromisoformat(row['at']) > datetime.fromisoformat(read_json(directory / 'progress.json')['at'])
            } for row in resources if row.get('gpu', {}).get('foreign_compute_pids_observed')],
            'resource_samples_recounted': len(resources),
        }
    history_pack = None
    if history_pack_run_id:
        pack = root / 'runs' / history_pack_run_id / 'metrics.json'
        history_pack = read_json(pack)
        if not history_pack.get('complete') or not history_pack.get('all_original_members_reconstructed_exactly') or history_pack['members'] != 31:
            raise ValueError('Full original history reconstruction not verified')
        history_pack = {**history_pack, 'path': pack.relative_to(root).as_posix(), 'sha256': sha256(pack)}
    contention = root / 'research/autonomy/engineering/post-trial-gpu-contention-probe-20261025.json'
    protected = {
        'research/opponents/release_anchor.json': 'e50ade72d159608b06745f65c3a9cf3bfbdc321de34654cda4010f48f2ccd2de',
        'research/opponents/final_holdout_v2.json': 'd5131485786e65c077c30dcae67f56dc3fec975b5b87b14a99c36fca677bb6f9',
        'research/autonomy/CYCLE_REPORT_2026-10-23.md': '128846c70246094dcc72526f0460b6f0c0f2f685a294c0c2c71b19f9cd34235e',
    }
    if any(sha256(root / name) != expected for name, expected in protected.items()):
        raise ValueError('Protected anchor, final pool, or old report changed')
    result = {
        'at': utcnow(), 'source_run_id': run_id, 'archive_run_id': archive_run_id,
        'classification': 'engineering_trial_passed_no_strength_conclusion',
        'source_metrics': {'path': (source / 'metrics.json').relative_to(root).as_posix(), 'sha256': sha256(source / 'metrics.json')},
        'checkpoint_sha256': digest, 'checkpoint_model_tensors': len(saved['model']),
        'checkpoint_optimizer_states': len(saved['optimizer']['state']),
        'checkpoint_cursor': {key: saved[key] for key in ('version', 'trained_decisions', 'next_series_id')},
        'fresh_gpu_restore': trial['fresh_gpu_checkpoint_restore'],
        'training_loop_seconds': trial['training_loop_seconds'], 'charged_gpu_job_seconds': total_seconds,
        'completed_bo3': trial['completed_bo3'], 'terminal_rounds': sum(x['terminal_rounds'] for x in updates),
        'trained_decisions': trial['trained_decisions'], 'ppo_updates': len(updates),
        'bo3_per_learner_process_minute': trial['bo3_per_minute'],
        'bo3_per_training_loop_minute': trial['completed_bo3'] * 60 / trial['training_loop_seconds'],
        'update_commit_intervals_seconds': interval, 'all_ppo_metrics_finite': True,
        'kl_skipped_minibatches': sum(bool(x['skipped_for_kl']) for x in steps),
        'max_approx_kl': max(x['approx_kl'] for x in steps),
        'max_clip_fraction': max(x['clip_fraction'] for x in steps),
        'model_tensors_finite': True, 'gpu_index': trial['gpu_index'], 'gpu_uuid': trial['gpu_uuid'],
        'own_gpu_memory_peak_gib': trial['own_service_gpu_memory_peak_mib'] / 1024,
        'cgroup_memory_peak_gib': trial['cgroup_memory_peak_bytes'] / 2**30,
        'cgroup_cpu_seconds': (cpu_final - cpu_initial) / 1e6,
        'mean_cpu_cores_over_job': (cpu_final - cpu_initial) / 1e6 / total_seconds,
        'project_growth_mib': trial['project_growth_bytes'] / 2**20,
        'peak_workspace_gib': trial['peak_workspace_bytes'] / 2**30,
        'minimum_server_free_gib': trial['minimum_free_bytes'] / 2**30,
        'resource_samples': trial['resource_samples'],
        'immutable_league_snapshots': len(trial['league']['snapshots']),
        'unchanged_league_weights': trial['league']['weights'],
        'full_raw_archive_complete': complete is not None,
        'returned_files_hash_verified': len(receipts), 'returned_bytes': sum(x['bytes'] for x in receipts),
        'inventory_files': inventory['file_count'], 'inventory_bytes': inventory['bytes'],
        'source_files_untouched': True, 'archive_metrics': complete,
        'full_raw_analysis': raw_analysis,
        'lossless_complete_history_pack': history_pack,
        'post_trial_unattributed_gpu_probe': read_json(contention) if contention.exists() else None,
        'protected_hashes': protected, 'promotion_eligible': False, 'scientific_strength_evidence': False,
        'engineering_weights_cannot_replace_TR04': True,
        'next_step': 'Complete durable raw archive and long-run recovery/ACK/backpressure acceptance; then continue original TR04 within original remaining attempt/time and scientific settings.',
        'performance_hypothesis': 'Small engineering rollout256 repeatedly saves full checkpoint and frozen weights. Measure and amortize this cost with original scientific rollout8192 before increasing concurrency; no measured causal speedup claimed.',
    }
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    parser.add_argument('--archive-run', required=True)
    parser.add_argument('--history-pack-run')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    result = analyze(root, args.run, args.archive_run, args.history_pack_run)
    path = root / 'research/autonomy/engineering/server-short-trial-analysis-20261025.json'
    atomic_json(path, result)
    report = root / 'research/autonomy/SHORT_SERVER_TRIAL_2026-10-25.md'
    archive_status = '全部原始产物已核验并持久落盘' if result['full_raw_archive_complete'] else '回传进行中，已落盘文件逐个通过完整哈希核验'
    supplements = ''
    if result['full_raw_analysis'] and result['full_raw_analysis']['unattributed_gpu_pid_observations']:
        supplements += '\n共享 GPU 观测：训练循环结束后的 checkpoint 恢复阶段，末次资源采样出现一个不在本作业 cgroup 名单内的 PID（207231）。此前采样没有此 PID；事后只读核验该 PID 已不存在，GPU6 当时空闲。其所有权无法事后确认，不能把该次记录改成“从无外部进程”。未停止该 PID 或其他用户进程，后续启动仍须重新核验空闲。\n'
    if result['lossless_complete_history_pack']:
        packed = result['lossless_complete_history_pack']
        supplements += f"\n实际完整历史打包：31 份原始 TR04 快照共 {packed['raw_bytes']:,} 字节，差分压缩后 {packed['packed_bytes']:,} 字节（{packed['ratio']:.2%}）。每份均从已落盘压缩表示恢复并匹配原 SHA256；原始文件保留。Linux 解码与原 TR04 恢复仍待实测。\n"
    text = f'''# 服务器首轮受控 Transformer PPO 训练试验

更新时间：{result['at']}。结论：工程短试验通过。尚未进行独立强度评测，不能据此晋级 champion 或声称榜单提升。

已完成项目隔离环境、官方 Linux cg、完整原始 actor 继承、blind actor/critic、条件动作和轨迹检查；CPU 新进程下一更新严格一致检查通过。获准的空闲 GPU6 随后完成单卡低并发 PPO 试验，训练结束后新 GPU 进程核验完整模型、优化器及 Python/NumPy/CPU/CUDA RNG 恢复。

| 实测指标 | 结果 |
|---|---:|
| 训练循环 | {result['training_loop_seconds']:.3f} 秒 |
| GPU 作业计费时间 | {result['charged_gpu_job_seconds']:.3f} 秒 |
| 正常完整 BO3 / 单局 | {result['completed_bo3']} / {result['terminal_rounds']} |
| PPO 更新 / 已训练决策 | {result['ppo_updates']} / {result['trained_decisions']} |
| 训练进程吞吐 | {result['bo3_per_learner_process_minute']:.3f} BO3/分钟 |
| 本作业 GPU 显存峰值 | {result['own_gpu_memory_peak_gib']:.3f} GiB |
| cgroup 内存峰值 | {result['cgroup_memory_peak_gib']:.3f} GiB |
| 作业平均 CPU 占用 | {result['mean_cpu_cores_over_job']:.3f} 核 |
| 项目目录增量 | {result['project_growth_mib']:.1f} MiB |
| 项目工作集峰值 / 磁盘最低空闲 | {result['peak_workspace_gib']:.3f} / {result['minimum_server_free_gib']:.3f} GiB |
| 恢复模型张量 / 优化器状态 | {result['checkpoint_model_tensors']} / {result['checkpoint_optimizer_states']} |
| 冻结历史快照 / 资源采样 | {result['immutable_league_snapshots']} / {result['resource_samples']} |

Checkpoint SHA256：`{result['checkpoint_sha256']}`。返回本地的文件与服务器新进程恢复时记录完全一致。所有 PPO 指标和模型张量均有限；最大近似 KL 为 {result['max_approx_kl']:.6f}，未触发 KL 跳过。

本地归档：{archive_status}，当前 {result['returned_files_hash_verified']}/{result['inventory_files']} 个文件、{result['returned_bytes']:,}/{result['inventory_bytes']:,} 字节。服务器原件保留，尚未清理。
{supplements}

下一步先完成原始证据回传和长期恢复、ACK、背压及双恢复点验收。小规模试验的 rollout=256 导致频繁保存完整 checkpoint 和冻结权重，可能影响吞吐；尚未证明因果提速。扩大时优先衡量原科研配置 rollout=8192 对保存成本的摊薄，不直接扩大 GPU 数量。仍一次只用一张获准空闲卡。

本试验采用原 H002 完整 actor，是禁止模型选择的工程试验，其权重不得替换 TR04。原 TR04 checkpoint、35 个未消费分片、31 个历史快照和原剩余 attempt/时间均保留。累计费用、run、停滞计数、release_anchor、最终池与科学门槛不变；目前没有晋级或 Kaggle 提交。

实际证据：[{args.run}](../../runs/{args.run}/metrics.json)、[分析 JSON](engineering/server-short-trial-analysis-20261025.json)、[{args.archive_run}](../../runs/{args.archive_run}/inventory.json)。
'''
    temporary = report.with_suffix('.md.pending')
    with temporary.open('w', encoding='utf-8') as stream:
        stream.write(text)
        stream.flush()
        __import__('os').fsync(stream.fileno())
    temporary.replace(report)
    print({key: result[key] for key in ('classification', 'completed_bo3', 'ppo_updates', 'trained_decisions', 'full_raw_archive_complete', 'returned_files_hash_verified')})
