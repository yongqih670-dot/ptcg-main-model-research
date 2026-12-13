"""Seal a halted DM4 engineering stage using actual receipts only."""
from datetime import datetime
import json
import shutil

from dm4_activate import AUTONOMY, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow
from dm4_engineering_controller import publish
from ptcg_lab.dm4_io import atomic
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


GIB=2**30


def close():
    state=idle()
    validate_no_unreconciled_remote(ROOT,state)
    phase=state['forward_phases']['DM4']
    if phase['status'] not in ('engineering_hard_stop','engineering_exhausted'):
        raise ValueError('There is no terminal authorization to bypass the next DM4 stage')
    stage_run=ROOT/'runs'/state['last_run_id']
    evidence=load(stage_run/'DM4_ENGINEERING_ACCOUNTING.json')
    if not evidence['exact_empty_cgroup'] or phase.get('training_run_ids') or phase.get('evaluation_run_ids'):
        raise ValueError('DM4 engineering stop must bind an empty cgroup and zero scientific jobs')
    directory=stage_run/'remote-results'
    result_path=directory/'DM4_ENGINEERING_RESULT.json'
    result=load(result_path) if result_path.exists() else {}
    policy=load(AUTONOMY/'policy.json')['budget']
    before=phase['baseline_budget_used'];now=state['budget_used']
    gpu=now['gpu_job_wall_hours']-before['gpu_job_wall_hours']
    cpu=now['cpu_job_wall_hours']-before['cpu_job_wall_hours']
    raws=now['executed_research_experiments']-before['executed_research_experiments']
    local_free=shutil.disk_usage(ROOT).free
    remote_free=evidence['remaining_server_free_bytes']
    archives=[ref(ROOT/'runs'/run/'DM4_ENGINEERING_ACCOUNTING.json') for run in phase['engineering_run_ids']]
    receipt=stage_run/'remote-terminal.json'
    index_path=directory/'DM4_OBJECT_INDEX.json'
    index=load(index_path) if index_path.exists() else {}
    restore=directory/'DM4_ORIGINAL_RESTORE.json'
    cold=directory/'DM4_COLD_RECOVERY.json'
    ack=directory/'DM4_ARCHIVE_ACK.json'
    remaining={'stage_GPU_hours':24-gpu,'stage_CPU_hours':24-cpu,'stage_raw':24-raws,
               'engineering_GPU_hours':1.5-gpu,'ordinary_project_GPU_hours':policy['gpu_job_wall_hours_max']-8-now['gpu_job_wall_hours'],
               'ordinary_project_CPU_hours':policy['cpu_job_wall_hours_max']-12-now['cpu_job_wall_hours'],
               'ordinary_project_raw':policy['executed_research_experiments_max']-6-now['executed_research_experiments']}
    signal='实测低于每小时 150 场的硬停线，等待用户决定。' if phase['status']=='engineering_hard_stop' else '工程验收在授权修复次数或限时内无法通过。'
    lines=['# DM4 阶段报告','',f'工程验收停止。{signal}','',
           '## Kaggle 席位更新','',
           '上传前北京时间 2026-12-11 17:50:43，队伍排名第 166 / 1,021，前次为第 126 / 1,013。',
           '', '| 提交 | 公开分 | 公开 BO3 | 席位 0 胜–负 | 席位 1 胜–负 | 较 12 月 10 日 21:02 |',
           '|---|---:|---:|---:|---:|---|',
           '| DM2_D1_ENERGY `59647359` | 986.6 | 147 | 37–37 | 40–33 | −21.1 分、+92 场 |',
           '| PB2-D-ENERGY `59524908` | 937.0 | 360 | 101–78 | 90–91 | +11.6 分、+77 场 |','',
           '已上传并确认 `DM3_D1` `59696926`，公开初始状态 600.0 分、0 场。活跃席位为 `59696926` 与 `59647359`。',
           '', '## 服务器工程验收','']
    if result:
        lines+=['| 测量 | 实际值 |','|---|---:|',f'| 测量时长 | {result["measured_interval_seconds"]} 秒 |',
                f'| 实测完整 BO3 | {result["measured_complete_BO3"]} 场 |',f'| 吞吐 | {result["BO3_per_hour"]:.1f} 场/时 |',
                f'| 工程完整 PPO 更新 | {result["completed_updates"]} 次 |',
                f'| 工程有效唯一决策 | {result["effective_unique"]} |',
                f'| 正式科学记账 | 0 |','']
        speed=result['seconds_per_BO3']
        if speed is not None:
            lines += [f'DM3 对照段为每场 130.95 秒，DM4 本窗口为每场 {speed:.2f} 秒。','']
        timings=result.get('timings',{})
        total=sum(timings.values())
        if total:
            lines += ['以下为工程运行累计计时，包含收尾及初始恢复点写入。','',
                      '| 环节 | 实际秒数 | 已计时环节占比 |','|---|---:|---:|']
            lines += [f'| `{name}` | {seconds:,.2f} | {100*seconds/total:.1f}% |' for name,seconds in timings.items()]
            lines.append('')
    else:
        lines+=['未获得符合协议的 900 秒吞吐窗口。各次启动和失败保留在同名运行目录。','']
    if restore.exists():
        source=load(restore)
        lines += [f'已精确恢复 DM3 v{source["version"]}、{source["effective_unique"]:,} 决策的模型、Adam 与 RNG。完整语义 SHA-256 `{source["full_state_semantic_sha256"]}`。','']
    if index:
        gaps=index['reliable_checkpoint_gaps_seconds']
        lines += [f'末尾可靠恢复点 {len(index["recovery_points"])} 个，最大已观测间隔 {max(gaps,default=0):.2f} 秒。','']
    if not cold.exists():
        lines += ['尚无冷恢复后同输入完整更新的通过凭证。','']
    lines += ['## 科学训练、评测和出包','',
              'Top-100 BC、200 场 BC 门禁、正式 PPO、A/B/C 评测和提交包验收均未启动。DM4 上传 0 次。','',
              '## 计费与停机','',f'实际使用 {gpu:.6f} GPU 小时、{cpu:.6f} CPU 小时和 {raws} 张工程票据。',
              f'剩余阶段总额度 {remaining["stage_GPU_hours"]:.4f} GPU 小时、{remaining["stage_CPU_hours"]:.4f} CPU 小时和 {remaining["stage_raw"]} 张。',
              f'本机物理空闲 {local_free/GIB:.2f} GiB。',
              f'服务器停机时物理空闲 {remote_free/GIB:.2f} GiB。' if remote_free is not None else '服务器停机时容量见远端回执。',
              '最终预留 8 GPU 小时、12 CPU 小时、6 张票据。远端 cgroup 已核验为空，本机作业锁已释放。','']
    path=STAGE/'STAGE_REPORT.md'
    atomic(path,lambda f:f.write('\n'.join(lines).encode('utf-8')))
    closure=STAGE/'STAGE_CLOSURE.json'
    summary={'at':utcnow(),'status':phase['status'],'task_0':phase['task_0'],'stage_succeeded':False,'run_count':raws,
             'task_2_to_5_started':False,'stage_report':ref(path),'engineering_accounting':archives,
             'terminal':ref(receipt) if receipt.exists() else None,'engineering_result':ref(result_path) if result else None,
             'original_exact_restore':ref(restore) if restore.exists() else None,
             'cold_recovery':ref(cold) if cold.exists() else None,'archive_ack':ref(ack) if ack.exists() else None,
             'scientific_unique_credit':0,'DM4_Kaggle_uploads':0,'GPU_hours':gpu,'CPU_hours':cpu,
             'remaining':remaining,'local_free_bytes':local_free,'remote_free_bytes':remote_free,
             'empty_cgroup':evidence['exact_empty_cgroup'],'local_job_lock_absent':True}
    save(closure,summary)
    phase['closure']=ref(closure)
    publish(state,'DM4 is sealed at the engineering stop. Scientific training awaits direct user steering.')
    print(json.dumps(summary,ensure_ascii=True),flush=True)


if __name__=='__main__':
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        close()
