"""Seal the measured DM4 analysis, complete release and stop receipts."""
import os
import shutil

from dm4_activate import AUTONOMY, DM3, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow, verify
from dm4_engineering_controller import publish
from ptcg_lab.dm4_io import atomic
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


GIB=2**30


def pct(fraction):
    return f'{100*fraction:.2f}%'


def ci(interval,signed=False):
    return ' / '.join((f'{v*100:+.2f} pp' if signed else pct(v)) for v in interval)


def seat(record):
    return f'{record["wins"]}–{record["losses"]}–{record["draws"]}（{pct(record["wins"]/record["BO3"])}）'


def plot_training(ppo):
    os.environ['MPLCONFIGDIR']=str(STAGE/'.matplotlib-cache')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    history=ppo['model_health']
    samples=[row['total_DM4_unique'] for row in history]
    health_path=STAGE/'PPO_HEALTH.png'
    fig,axes=plt.subplots(3,1,sharex=True,figsize=(8,7),layout='constrained')
    for axis,key,label in zip(axes,('approx_kl','entropy','value_loss'),('Approx. KL','Policy entropy','Value loss'),strict=True):
        axis.plot(samples,[row[key] for row in history],color='#245087',linewidth=1.5)
        axis.set_ylabel(label)
        axis.grid(alpha=.24)
    axes[0].axhline(.02,color='#a4473a',linestyle='--',linewidth=1,label='Target KL')
    axes[0].legend(loc='best',frameon=False)
    axes[-1].set_xlabel('New effective unique PPO decisions')
    fig.savefig(health_path,dpi=160)
    plt.close(fig)
    win_path=STAGE/'PPO_TRAIN_OPPONENT_WIN_RATES.png'
    fixed=sorted(key for key in ppo['opponents'] if not key.startswith('DM4-self-v'))
    fig,axes=plt.subplots(3,1,sharex=True,figsize=(10,9),layout='constrained')
    for axis,keys in zip(axes[:2],(fixed[:6],fixed[6:]),strict=True):
        for name in keys:
            outcomes=[row['opponents'].get(name,{'wins':0,'BO3':0}) for row in history]
            rate=[100*x['wins']/x['BO3'] if x['BO3'] else float('nan') for x in outcomes]
            axis.plot(samples,rate,linewidth=1.3,label=name.removeprefix('dm3-v2-'))
        axis.legend(loc='center left',bbox_to_anchor=(1.01,.5),frameon=False,fontsize=8)
    mirrors=[]
    for row in history:
        group=[item for k,item in row['opponents'].items() if k.startswith('DM4-self-v')]
        games=sum(item['BO3'] for item in group)
        mirrors.append(100*sum(item['wins'] for item in group)/games if games else float('nan'))
    axes[-1].plot(samples,mirrors,linewidth=1.4,label='Frozen self snapshots')
    axes[-1].legend(loc='center left',bbox_to_anchor=(1.01,.5),frameon=False,fontsize=8)
    for axis in axes:
        axis.set_ylim(0,100)
        axis.set_ylabel('Cumulative wins (%)')
        axis.grid(alpha=.24)
    axes[-1].set_xlabel('New effective unique PPO decisions')
    fig.savefig(win_path,dpi=160)
    plt.close(fig)
    return health_path,win_path


def main():
    state=idle();phase=state['forward_phases']['DM4']
    if phase['status']!='release_validated':
        raise ValueError('DM4 success closure requires the fully qualified offline package')
    validate_no_unreconciled_remote(ROOT,state)
    final_path=STAGE/'DM4_SERVER_FINAL_IDLE.json'
    remote=load(final_path)
    local_proof=STAGE/'DM4_LOCAL_FINAL_IDLE.json'
    local=load(local_proof)
    local_free=shutil.disk_usage(ROOT).free
    if (remote['own_running_services'] or local['active_local_worker_count'] or not local['DM4_job_lock_absent']
            or min(local_free,remote['owned_free_bytes'])<20*GIB):
        raise ValueError('Terminal owned service and both physical reserve gates are required')
    activation=load(verify(phase['activation']))
    for original in activation['protected_original_files'].values():
        verify(original)
    engine=load(verify(phase['engineering_acceptance']))
    bc=load(verify(phase['BC_endpoint_result']));gate=load(verify(phase['BC_gate']))
    ppo=load(verify(phase['PPO_endpoint_result']))
    recovery_gaps=[]
    for run in [*phase['engineering_run_ids'],*phase['training_run_ids']]:
        catalog=ROOT/'runs'/run/'remote-results/DM4_OBJECT_INDEX.json'
        if catalog.exists():
            recovery_gaps.extend(load(catalog)['reliable_checkpoint_gaps_seconds'])
    if not recovery_gaps or max(recovery_gaps)>800:
        raise ValueError('Reliable checkpoint cadence evidence is missing or exceeded 800 seconds')
    release=load(verify(phase['release']))
    archive=verify(release['archive'])
    parity=load(verify(release['exact_parity']))
    if (not release['passed'] or not parity['exact'] or parity['unique_complete_replays']!=30
            or release['complete_official_BO3']!=10 or release['Kaggle_uploads'] or ppo['new_complete_BO3']<3000
            or ppo['new_effective_unique']<700000 or not ppo['complete'] or len(bc['passes'])!=2):
        raise ValueError('A completed release, science, or frozen validation condition is still missing')
    charts=plot_training(ppo)
    budgets=state['budget_used'];before=phase['baseline_budget_used'];policy=load(AUTONOMY/'policy.json')['budget']
    gpu=budgets['gpu_job_wall_hours']-before['gpu_job_wall_hours'];cpu=budgets['cpu_job_wall_hours']-before['cpu_job_wall_hours']
    raw=budgets['executed_research_experiments']-before['executed_research_experiments']
    remaining={'GPU_hours':phase['GPU_hours_max']-gpu,'CPU_hours':phase['CPU_hours_max']-cpu,'raw':phase['total_raw_max']-raw,
               'project_ordinary_GPU_hours':policy['gpu_job_wall_hours_max']-8-budgets['gpu_job_wall_hours'],
               'project_ordinary_CPU_hours':policy['cpu_job_wall_hours_max']-12-budgets['cpu_job_wall_hours'],
               'project_ordinary_raw':policy['executed_research_experiments_max']-6-budgets['executed_research_experiments']}
    stage0=['## Kaggle 席位更新','',
            '上传前北京时间 2026-12-11 17:50:43，队伍排名第 166 / 1,021，前次为第 126 / 1,013。','',
            '| 提交 | 公开分 | 公开 BO3 | 席位 0 胜–负 | 席位 1 胜–负 | 较 12 月 10 日 21:02 |',
            '|---|---:|---:|---:|---:|---|',
            '| DM2_D1_ENERGY `59647359` | 986.6 | 147 | 37–37 | 40–33 | −21.1 分、+92 场，席位 0 新增 19 胜 20 负、席位 1 新增 28 胜 25 负 |',
            '| PB2-D-ENERGY `59524908` | 937.0 | 360 | 101–78 | 90–91 | +11.6 分、+77 场，席位 0 新增 22 胜 17 负、席位 1 新增 20 胜 18 负 |','',
            '`DM3_D1` `59696926` 已上传，上传回执状态为 COMPLETE，初始公开分 600.0、0 场。与 `59647359` 占用两个活跃席位。','']
    lines=['# DM4 阶段报告','',*stage0,'## CUDA 工程验收','',
           f'15 分钟完成 {engine["measured_complete_BO3"]} 场，折合每小时 {engine["BO3_per_hour"]:.1f} 场。每场 {engine["seconds_per_BO3"]:.2f} 秒，DM3 对照段每场 130.95 秒。',
           f'完成 {engine["completed_updates"]} 次工程更新，科学记账 0。冷恢复后同输入的最大差值 {engine["cold_recovery"]["model_Adam_RNG_maximum_difference"]:.3g}。','',
           '| 工程累计计时环节 | 秒 | 占已计时环节 |','|---|---:|---:|']
    measured=sum(engine['timings'].values())
    for label,seconds in engine['timings'].items():
        lines.append(f'| `{label}` | {seconds:.2f} | {pct(seconds/measured)} |')
    lines += ['','工程首票因限时读取环境参数缺失而终止。第二票实测每小时 648 场，冷恢复检出跨版本轨迹分片。'
              '修复分片写入顺序后重新跑满测量窗口并做同输入冷恢复。原失败回执和计费保留。']
    lines.extend(['','## 多龙全参数 BC','',
                  '| 阶段 | 完整训练 BO3 | 有效行动曝光 | Validation NLL |','|---|---:|---:|---:|',
                  f'| 起点 | 0 | 0 | {bc["initial_validation"]["validation_joint_action_NLL"]:.6f} |'])
    for n,(measure,v) in enumerate(zip(bc['passes'],bc['validation'],strict=True),1):
        lines.append(f'| Pass {n} | {measure["complete_training_BO3"]:,} | {measure["nonforced_exposures"]:,} | {v["validation_joint_action_NLL"]:.6f} |')
    lines += ['',f'采用 Pass {bc["selected_pass"]}。BC 门禁 {seat(gate)}，95% CI {ci(gate["CI95_strict_win_rate"])}。'
              f'PPO 起点为 `{load(verify(phase["PPO_start_binding"]))["arm"]}`。','',
              '## 大样本 PPO','',
              f'实测完成 {ppo["new_complete_BO3"]:,} 场新 BO3、{ppo["new_effective_unique"]:,} 个新增有效唯一决策和 {ppo["updates"]} 次更新。','',
              f'完整保留的同票据可靠恢复点最大间隔为 {max(recovery_gaps):.2f} 秒。初次 PPO 在共享资源不足时以零科学计数停止，后续共用同一科学状态接续。','',
              '| 更新版本 | 当轮有效决策 | 累计 BO3 | KL | 熵 | Value loss | 有效覆盖 | ratio 最大偏差 |',
              '|---|---:|---:|---:|---:|---:|---:|---:|']
    for row in ppo['model_health']:
        lines.append(f'| {row["version"]} | {row["new_effective_unique"]:,} | {row["total_DM4_BO3"]:,} | {row["approx_kl"]:.5f} | {row["entropy"]:.4f} | {row["value_loss"]:.4f} | {pct(row["successful_first_epoch_fraction"])} | {row["sampler_learner"]["first_batch_ratio_max_abs"]:.3g} |')
    lines += ['','完整机器可读指标含每轮采样与学习者 logp 差值，以及各训练对手累计胜负。',
              f'![PPO 逐轮健康指标]({charts[0].name})',f'![PPO 训练对手累计严格胜率]({charts[1].name})',
              '', '| 训练对手 | BO3 | 胜–负–平 | 严格胜率 |', '|---|---:|---:|---:|']
    for name,row in ppo['opponents'].items():
        lines.append(f'| `{name}` | {row["BO3"]} | {row["wins"]}–{row["losses"]}–{row["draws"]} | {pct(row["wins"]/row["BO3"])} |')
    roster=load(DM3/'FROZEN_EXACT_DECK_ROSTER.json')['decks_by_prefix']
    names={key:item['archetype'] for key,item in roster.items()}
    names.update({'888f4a92d894':'监视塔多龙镜像','43e36f74babd':'Rank #2 纯多龙','6237e143a5c3':'火焰鸡／多龙',
                  '9fc23c2b3b1b':'留出火焰鸡／多龙','ddb0c0c25290':'留出纯多龙','b450c2ddc428':'留出龙头地鼠／金属怪',
                  'f7a11c26ea3e':'岩殿居蟹墙'})
    protocol=load(verify(phase['protocol']))
    seen={opponent['exact_deck_sha256'] for opponent in protocol['fixed_opponents']}
    for panel in ('A','B'):
        result=load(verify(phase['panels'][panel]))
        arms=result['summaries']
        overlap=sum(roster[key]['exact_deck_sha256'] in seen for key in arms['DM3_D1']['opponents'])
        if panel=='B' and overlap:
            raise ValueError('Strict B exact-deck holdout overlaps the scientific league')
        lines += ['',f'## 面板 {panel}（{result["BO3"]:,} 场完整 BO3）','',
                  f'训练池精确牌表重叠 {overlap} 套。95% CI 按对手、物理席位对整场 BO3 分层重抽 20,000 次。','',
                  '| 候选 | 等权分 | 95% CI | 相对 DM3_D1 | 95% CI |'+(' Top-30 加权分 | 95% CI |' if panel=='A' else ''),
                  '|---|---:|---:|---:|---:|'+('---:|---:|' if panel=='A' else '')]
        for name,row in arms.items():
            gain=row.get('equal_delta_vs_incumbent')
            delta=f'{gain*100:+.2f} pp | {ci(row["equal_delta_CI95"],True)}' if gain is not None else '— | —'
            weighted=f' {pct(row["weighted_score"])} | {ci(row["weighted_score_CI95"])} |' if panel=='A' else ''
            lines.append(f'| `{name}` | {pct(row["equal_weight_score"])} | {ci(row["equal_weight_score_CI95"])} | {delta} |'+weighted)
        if panel=='A':
            lines += ['','| 相对 DM3_D1 的 Top-30 加权差值 | 增益 | 95% CI |','|---|---:|---:|']
            for name in ('DM4_BC','DM4_D1'):
                row=arms[name]
                lines.append(f'| `{name}` | {100*row["weighted_delta_vs_incumbent"]:+.2f} pp | {ci(row["weighted_delta_CI95"],True)} |')
        lines += ['','各席位显示胜–负–平和严格胜率。','',
                  '| 对手精确牌表前缀 | 评测臂 | 席位 0 | 席位 1 |','|---|---|---:|---:|']
        for name,row in arms.items():
            for prefix,group in row['opponents'].items():
                by=group['by_physical_seat']
                lines.append(f'| {names[prefix]} `{prefix}` | `{name}` | {seat(by["0"])} | {seat(by["1"])} |')
    chosen_c=load(STAGE/'PANEL_C_SELECTION.json')
    lines += ['','## 面板 C','',
              f'A+B 等权分之和为 DM4_D1 {pct(chosen_c["A_plus_B_equal_scores"]["DM4_D1"])}、'
              f'DM4_BC {pct(chosen_c["A_plus_B_equal_scores"]["DM4_BC"])}，入选 `{chosen_c["chosen"]}`。','',
              '| 入选臂 | 对手 | 胜–负–平 | 严格胜率 95% CI | 席位 0 | 席位 1 |','|---|---|---:|---:|---:|---:|']
    for name in ('C_DM3_D1','C_DM2_INCUMBENT'):
        result=load(verify(phase['panels'][name]))
        chosen,values=next(iter(result['summaries'].items()))
        item=next(iter(values['opponents'].values()))
        total=item['all_seats'];by=item['by_physical_seat']
        lines.append(f'| `{chosen}` | `{result["comparison_target"]}` | {seat(total)} | {ci(total["strict_win_rate_CI95"])} | {seat(by["0"])} | {seat(by["1"])} |')
    lines += ['','## 待上传包与停机','',f'`{archive.relative_to(ROOT).as_posix()}`，{release["MiB"]:.3f} MiB。',
              f'SHA-256 `{release["archive"]["sha256"]}`。30 份完整回放逐帧一致，10 场入口 BO3 全部成功。',
              f'最大单小局包内 CPU 时间 {release["maximum_package_CPU_seconds_per_round"]:.3f} 秒。DM4 上传 0 次。','',
              f'使用 {gpu:.5f} GPU 小时、{cpu:.5f} CPU 小时、{raw} 张票据。'
              f'剩余 {remaining["GPU_hours"]:.4f} GPU 小时、{remaining["CPU_hours"]:.4f} CPU 小时、{remaining["raw"]} 张票据。',
              f'本机物理空闲 {local_free/GIB:.2f} GiB，服务器物理空闲 {remote["owned_free_bytes"]/GIB:.2f} GiB。',
              '完整训练轨迹与恢复点留在服务器专属目录并逐项全量复验 SHA-256。本机保存哈希清单、端点权重、正式评测回放和验收凭证。',
              '最终预留 8 GPU 小时、12 CPU 小时、6 张票据。远端项目 cgroup 为空，本机作业锁已释放。','']
    amendments=[load(verify(item)) for item in phase.get('budget_amendments',[])]
    if amendments:
        lines.append('项目 GPU 时间上限按实测前向调整为 '
                     +' → '.join(str(value) for value in [amendments[0]['before']['gpu_job_wall_hours_max'],
                                                         *(a['after']['gpu_job_wall_hours_max'] for a in amendments)])+' 小时。')
        lines.append('')
    report_path=STAGE/'STAGE_REPORT.md'
    atomic(report_path,lambda stream:stream.write('\n'.join(lines).encode('utf-8')))
    closure=STAGE/'STAGE_CLOSURE.json'
    save(closure,{'at':utcnow(),'status':'complete','complete':True,'report':ref(report_path),'task_0':phase['task_0'],
                  'engineering':phase['engineering_acceptance'],'BC':phase['BC_endpoint_result'],'PPO':phase['PPO_endpoint_result'],
                  'training_charts':[ref(item) for item in charts],
                  'maximum_reliable_checkpoint_gap_seconds':max(recovery_gaps),'local_idle_evidence':ref(local_proof),
                  'panels':phase['panels'],'release':phase['release'],'Kaggle_DM4_uploads':0,'owned_server_idle':ref(final_path),
                  'local_job_lock_absent':True,'GPU_hours':gpu,'CPU_hours':cpu,'raw':raw,'remaining':remaining,
                  'protected_original_refs_verified':len(activation['protected_original_files'])})
    phase.update(status='archived',closure=ref(closure))
    publish(state,'DM4 complete. The validated pure submission package is retained for manual upload.')
    print(ref(closure),flush=True)


if __name__=='__main__':
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        main()
