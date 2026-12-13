"""Close the stage after the scientific archive, independent BO3 and package checks."""
import math
import shutil
import sys
import time

import psutil
from dm3_common import AUTONOMY, GIB, KEY, ROOT, STAGE, exclusive, idle, load, publish, ref, save, utcnow, verify
from dm3_evaluate import ARMS, INCUMBENT, PLAN

DEST = ROOT / 'releases/validation/dm3-d1-top100-ppo-20261210'


def ppo_health(phase):
    folder = ROOT / 'runs' / phase['arms']['D']['latest_scientific_source']
    source = folder / 'remote-results/training-updates.json'
    updates = load(source)
    if len(updates) <= 12 or [x['version'] for x in updates[:12]] != list(range(1, 13)):
        raise ValueError('The new DM3 updates or original v12 prefix are missing')
    rows = []
    for update in updates[12:]:
        optimized = [item for item in update['steps'] if not item['skipped_for_kl']]
        keys = ('approx_kl', 'entropy', 'value_loss')
        if not optimized or not all(math.isfinite(item[key]) for item in optimized for key in keys):
            raise ValueError('An endpoint update lacks finite positive optimizer metrics')
        n = sum(item['batch'] for item in optimized)
        values = {key: sum(x['batch'] * x[key] for x in optimized) / n for key in keys}
        rows.append({'version': update['version'], 'sampled_decisions': update['decisions'],
                     'effective_unique': update['unique_PPO_trained_decisions'],
                     'successful_batches': len(optimized), 'skipped_for_KL': len(update['steps']) - len(optimized),
                     'maximum_KL': max(x['approx_kl'] for x in optimized), **values})
    state_seal = load(verify(phase['arms']['D']['latest_state_seal']))
    if sum(row['effective_unique'] for row in rows) != state_seal['new_effective_unique']:
        raise ValueError('Optimizer coverage and terminal unique decisions disagree')
    path = STAGE / 'PPO_UPDATE_HEALTH.json'
    save(path, {'at': utcnow(), 'original_updates': ref(source), 'new_updates': rows,
                'aggregate_weights': 'decision exposures in successful optimizer minibatches'})
    return rows, ref(path)


def terminal(state, phase):
    sys.path.insert(0, str(ROOT / 'scripts'))
    from ac1_register import observe
    from ptcg_lab.remote_lease import validate_no_unreconciled_remote

    stopped, service_hours = [], {}
    for run in (*phase['training_run_ids'], *phase['engineering_run_ids']):
        lease_file = ROOT / 'runs' / run / 'remote-job.json'
        if lease_file.exists():
            lease = load(lease_file)
            validate_no_unreconciled_remote(ROOT, {'remote_job': lease})
            record = ROOT / lease['terminal_receipt_path']
            properties = load(record)['service_properties']
            if properties['ControlGroup']:
                raise ValueError('Owned remote cgroup is still populated')
            stopped.append(ref(record))
            began = int(properties['ExecMainStartTimestampMonotonic'])
            ended = int(properties['ExecMainExitTimestampMonotonic'])
            if not 0 < began <= ended:
                raise ValueError('GPU systemd timestamps are incomplete')
            service_hours[run] = (ended - began) / 3_600_000_000
    observation = observe(load(verify(phase['latest_registered_config'])))
    free = shutil.disk_usage(ROOT).free
    if observation['owned_running_services'] or min(free, observation['server_free_bytes']) < 20 * GIB:
        raise ValueError('Remote own service active or physical storage reserve below 20 GiB')
    if state['active_job'] or state['active_run_id'] or (AUTONOMY / 'job.lock').exists():
        raise ValueError('The local controller is still active')
    own = psutil.Process()
    excluded = {own.pid, own.ppid()}
    for process in psutil.process_iter(['pid', 'cmdline']):
        try:
            if process.pid not in excluded and any('dm3_register.py' in arg or 'dm3-native-' in arg
                                                  or 'dm3_local.py' in arg for arg in process.info['cmdline'] or ()):
                raise ValueError('A DM3 local controller is still present')
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    for item in phase['local_terminal_receipts']:
        if load(verify(item))['remaining_child_pids']:
            raise ValueError('A local CPU job ended with live child identities')
    protected = load(verify(phase['activation']))['protected_files']
    for item in protected.values():
        verify(item)
    receipt = STAGE / 'TERMINAL_PROCESS_AND_PROTECTION_AUDIT.json'
    save(receipt, {'at': utcnow(), 'server_observation': observation, 'empty_cgroup_receipts': stopped,
                   'GPU_service_gross_wall_hours_by_run': service_hours,
                   'local_free_bytes': free, 'verified_protected_original_files': len(protected),
                   'local_child_processes_remaining': 0, 'job_lock_present': False})
    return ref(receipt)


def percent(value):
    return f'{100 * value:.2f}%'


def ci(values):
    return ' 至 '.join(percent(x) for x in values)


def pp(value):
    return f'{100 * value:+.2f} pp'


def delta_ci(values):
    return ' 至 '.join(pp(x) for x in values)


def panels(label):
    summary = load(STAGE / f'PANEL_{label}.json')['summaries']
    yield '| 策略 | 等权分 | 95% CI | 较现役差值 | 95% CI | 环境加权分 | 环境加权 95% CI |'
    yield '|---|---:|---|---:|---|---:|---|'
    for arm in ARMS:
        row = summary[arm]
        delta = pp(row['equal_delta_vs_incumbent']) if arm != INCUMBENT else '基准'
        delta_interval = delta_ci(row['equal_delta_CI95']) if arm != INCUMBENT else '—'
        weighted = percent(row['weighted_score']) if label == 'A' else '—'
        weighted_ci = ci(row['weighted_score_CI95']) if label == 'A' else '—'
        yield f"| {arm} | {percent(row['equal_weight_score'])} | {ci(row['equal_weight_score_CI95'])} | {delta} | {delta_interval} | {weighted} | {weighted_ci} |"
    if label == 'A':
        yield ''
        for arm in ARMS[1:]:
            row = summary[arm]
            yield f"- {arm} 的环境加权差值为 {pp(row['weighted_delta_vs_incumbent'])}，95% CI {delta_ci(row['weighted_delta_CI95'])}。"
    yield ''
    yield '| 策略 | 对手精确牌表前缀 | 席位 | 胜－平－负 | 严格胜率 | 95% CI |'
    yield '|---|---|---:|---:|---:|---|'
    for arm in ARMS:
        for prefix, cell in summary[arm]['opponents'].items():
            for seat, row in cell['by_physical_seat'].items():
                yield (f"| {arm} | {prefix} | {seat} | {row['wins']}－{row['draws']}－{row['losses']} | "
                       f"{percent(row['strict_win_rate'])} | {ci(row['strict_win_rate_CI95'])} |")


def report(closure, health):
    strength = load(verify(closure['strength_gate']))
    bc = load(verify(closure['BC_endpoint']))
    teacher = load(verify(bc['native_metrics']))
    science = load(verify(closure['fixed_scientific_endpoint']))
    package = load(verify(closure['release_validation']))
    audit = load(verify(closure['terminal']))
    picked = package['selected']
    plan = load(PLAN)
    selection = load(STAGE / 'PANEL_C_SELECTION.json')
    direct = next(iter(load(STAGE / 'PANEL_C.json')['summaries'][picked]['opponents'].values()))
    lines = [
        '# DM3 阶段报告', '',
        f"固定终点累计 {science['actual_effective_unique']:,} 个有效唯一决策，本阶段新增 {science['new_effective_unique']:,}，"
        f"完成 {science['new_PPO_updates']} 次 PPO 更新。发布候选为 {picked}，Kaggle 上传 0 次。",
        '', '## 监督训练与地鼠强度', '',
        '10,093 个完整 BO3 划分为 8,075／1,009／1,009，测试回放打开数为 0。'
        '最终训练与验证分别使用 1,638 和 179 场合法胜方公开轨迹。六套留出牌表与 BC 己方轨迹、PPO 对手均零重叠。',
        '', '指定的 TR17-B 路径当前权重为 da4c31de…，实际使用与指定 SHA-256 719132b1… 一致的原始公开兼容副本。'
        '独立 Adam 从空状态启动，训练使用完整小局反传和全量 Actor 梯度，PPO 决策记账为 0。',
        '',
        f"BC 完成 {teacher['positive_supervised_optimizer_steps']} 次有效监督更新和 {teacher['nonforced_exposures']:,} 个非强制决策。"
        f"验证 NLL 从 {teacher['validation_before']['joint_action_NLL_per_nonforced_decision']:.6f} "
        f"变为 {teacher['validation_after']['joint_action_NLL_per_nonforced_decision']:.6f}。",
        '', '| 地鼠版本 | BO3 | 小局 | 场均攻击 | 场均拿奖 |', '|---|---:|---:|---:|---:|',
    ]
    for name, title in (('historical', 'DM2 冻结历史'), ('new', 'DM3 全量 Actor BC')):
        row = strength[name]
        lines.append(f"| {title} | {row['BO3']} | {row['small_games']} | {row['mean_attacks']:.3f} | {row['mean_prizes']:.3f} |")
    lines.extend(('', f"新版地鼠场均拿奖增加 {strength['prize_gain_per_small_game']:.3f}，95% CI "
                  f"{strength['clustered_prize_gain_CI95'][0]:.3f} 至 {strength['clustered_prize_gain_CI95'][1]:.3f}。"
                  '这两个样本分别来自 DM2 历史赛程与 DM3 新赛程。',
                  '', '补能规则 v2 的 36 个分支验证通过。27,859 个无岩殿居蟹或石居蟹的原生决策与 v1 一致。',
                  '', '## PPO 训练曲线', '', '| 版本 | 本轮采样 | 有效唯一 | 成功批次 | KL 跳过 | 加权 KL | 最大 KL | 加权熵 | 加权价值损失 |',
                  '|---:|---:|---:|---:|---:|---:|---:|---:|---:|'))
    for x in health:
        lines.append(f"| {x['version']} | {x['sampled_decisions']:,} | {x['effective_unique']:,} | {x['successful_batches']} | {x['skipped_for_KL']} | "
                     f"{x['approx_kl']:.6f} | {x['maximum_KL']:.6f} | {x['entropy']:.6f} | {x['value_loss']:.6f} |")
    lines.extend(('', '## 面板 A · 1,920 BO3', '',
                  f"面板 A 与训练联盟重叠。Top-30 加权覆盖 {sum(plan['A_counts'].values()):,.0f}／"
                  f"{plan['A_total_Top30_appearances']:,} 次原型出场，两个纯多龙对手平分纯多龙权重。",
                  '', *panels('A'), '', '## 面板 B · 1,440 BO3', '', *panels('B'), '',
                  '## 面板 C · 400 BO3', '',
                  f"补能 v2 相对纯模型的 A+B 等权分之和差值为 {pp(selection['energy_advantage'])}。"
                  f"按预设 +0.30 pp 阈值选出 {picked}，直接对阵 {INCUMBENT}。", ''))
    for seat, row in [('总计', direct['all_seats']), *direct['by_physical_seat'].items()]:
        lines.append(f"- {seat}，{row['wins']} 胜、{row['draws']} 平、{row['losses']} 负，"
                     f"严格胜率 {percent(row['strict_win_rate'])}，95% CI {ci(row['strict_win_rate_CI95'])}。")
    accounting = closure['phase_used']
    lines.extend(('', '各区间使用 20,000 次按臂、对手和物理席位分层的完整 BO3 bootstrap。原生引擎未暴露随机种子。',
                  '', '## 提交包与结案', '',
                  f"- {package['archive']['path']}，{package['bytes']:,} 字节（{package['MiB']:.3f} MiB），"
                  f"SHA-256 {package['archive']['sha256']}。",
                  f"- 30 份完整回放逐动作一致。10 场正式入口 BO3 均无违规、崩溃、超时或回退。"
                  f"单小局最高 {package['maximum_package_CPU_seconds_per_round']:.3f} CPU 秒。",
                  f"- 记账 GPU {accounting['gpu_job_wall_hours']:.3f}/16 小时，CPU {accounting['cpu_job_wall_hours']:.3f}/20 小时，"
                  f"raw {closure['stage_raw']}/24。最终预留保持 8 GPUh／12 CPUh／6 raw。",
                  f"- 自有单卡服务总墙钟 {sum(audit['GPU_service_gross_wall_hours_by_run'].values()):.3f} 小时"
                  '，按 systemd 进程启动至退出统计，包含服务内等待。',
                  f"- 本机逻辑工作集 {closure['local_logical_artifacts_GiB']:.2f} GiB。",
                  f"- 本机空闲 {audit['local_free_bytes']/GIB:.2f} GiB，服务器空闲 {audit['server_observation']['server_free_bytes']/GIB:.2f} GiB。"
                  '本机作业锁和子进程已清空，远端自有作业 cgroup 已核验为空。'))
    if 'original_PPO_transport_reconciliation' in closure:
        lines.append('- PPO 首次 SSH 启动响应超时。已续接原服务、归档原执行时钟并增补记账，保留首次失败票据。')
    path = STAGE / 'STAGE_REPORT.md'
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write('\n'.join(lines) + '\n')
    return ref(path)


def main():
    began = time.monotonic()
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state = idle()
        phase = state['forward_phases'][KEY]
        release = DEST / 'RELEASE_VALIDATION.json'
        path = STAGE / 'STAGE_CLOSURE.json'
        if phase['status'] != 'release_validated' or not load(release)['passed'] or path.exists():
            raise ValueError('The fixed DM3 deliverables are not ready to close')
        verification = terminal(state, phase)
        from run_experiment import artifact_gib
        rows, health = ppo_health(phase)
        used = state['budget_used']
        used['new_workspace_artifacts_gib'] = artifact_gib()
        if used['new_workspace_artifacts_gib'] > load(AUTONOMY / 'policy.json')['budget']['new_workspace_artifacts_gib_max']:
            raise ValueError('The final measured logical working set exceeded its prospective cap')
        used['cpu_job_wall_hours'] += (time.monotonic() - began) / 3600
        baseline = phase['baseline_budget_used']
        delta = {k: used[k] - baseline[k] for k in ('gpu_job_wall_hours', 'cpu_job_wall_hours', 'executed_research_experiments')}
        closure = {'at': utcnow(), 'status': 'complete', 'authority': phase['authority'], 'terminal': verification,
                   'fixed_scientific_endpoint': phase['arms']['D']['latest_state_seal'],
                   'BC_endpoint': phase['arms']['OPPONENT_BC']['latest_state_seal'],
                   'strength_gate': phase['opponent_strength_acceptance'], 'PPO_health': health, 'phase_used': delta,
                   'local_logical_artifacts_GiB': used['new_workspace_artifacts_gib'],
                   'stage_raw': sum(len(phase[f'{k}_run_ids']) for k in ('engineering', 'training', 'evaluation')),
                   'evaluations': {k: ref(STAGE / f'PANEL_{k}.json') for k in 'ABC'},
                   'release_validation': ref(release), 'Kaggle_uploads': 0}
        if 'original_PPO_transport_reconciliation' in phase:
            closure['original_PPO_transport_reconciliation'] = phase['original_PPO_transport_reconciliation']
        closure['report'] = report(closure, rows)
        save(path, closure)
        phase.update(status='archived', closure=ref(path))
        publish(state, 'DM3 fixed protocol and package verified; all DM3 computation stopped.')
        print(ref(path), flush=True)


if __name__ == '__main__':
    main()
