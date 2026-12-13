"""Real migration report/current Goal and forward volume supplement; no jobs."""
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.stage_control import validate_activation
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def main():
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);p=read_json(root/'research/autonomy/policy.json')
    if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect existing jobs first')
    validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
    receipt=root/'research/autonomy/activations/hdd2-full-migration-20261027/receipt.json'
    if read_json(receipt)['status']!='complete' or s['storage_migration']['status']!='complete':raise ValueError('Migration not actually complete')
    summary=root/'runs/20261026T184809Z_hdd2-verified-recovery-report_5eac7a';original=read_json(summary/'scale-ledger.json');ledger=copy.deepcopy(original)
    prefix=root/s['hybrid_execution']['compact_restore_prefix_path'];expected=s['hybrid_execution']['compact_restore_prefix_sha256']
    if sha256(prefix)!=expected:raise ValueError('Original TR04 published prefix changed')
    old=read_json(prefix)
    for row in ledger['families']:
        if row['hypothesis_id']=='TR04':
            if old['origin_run_id']!=row['canonical_training_family'] or old['checkpoint']['trained_decisions']!=row['trained_unique_decisions']:
                raise ValueError('Original TR04 version/accounting scope differs')
            row['PPO_updates']=old['checkpoint']['version'];row['evidence'].append({'path':prefix.relative_to(root).as_posix(),'sha256':expected})
    if any(r['PPO_updates'] is None for r in ledger['families']):raise ValueError('Not all committed update counts known')
    ledger.update(at=utcnow(),parent_volume_ledger={'path':(summary/'scale-ledger.json').relative_to(root).as_posix(),'sha256':sha256(summary/'scale-ledger.json')},
        total_committed_PPO_updates=sum(r['PPO_updates'] for r in ledger['families']),
        forward_supplement='TR04 exact published originalversion30 fills previouslyunknown counter, without rerunning/reclassifying or summing inherited attempts.')
    volume=root/'research/autonomy/CURRENT_VOLUME.json'
    if volume.exists():raise RuntimeError('Current forward supplement already exists; do not reset')
    atomic_json(volume,ledger)
    training=read_json(summary/'metrics.json');cpuarchive=root/'runs/20261026T175701Z_hdd2-CPU-evidence-return_59042a'
    probe=read_json(cpuarchive/'archive/CPU-throughput-benchmark.json')['runs'];gpu=root/'runs/20261026T183141Z_hdd2-CUDA-full-restore_2cd9c7'
    gm=read_json(gpu/'metrics.json');copyrun=root/'runs/20261026T172328Z_hdd2-lossless-copy_7d098a';cm=read_json(copyrun/'metrics.json')
    final=root/'research/environment/hdd2-migration-final-readonly-20261027.json';finalprobe=read_json(final)
    remaining_GPU=p['budget']['gpu_job_wall_hours_max']-p['budget']['gpu_job_wall_hours_reserved_final']-s['budget_used']['gpu_job_wall_hours']
    remaining_CPU=p['budget']['cpu_job_wall_hours_max']-p['budget']['cpu_job_wall_hours_reserved_final']-s['budget_used']['cpu_job_wall_hours']
    remain=ledger['remaining_unique_training_decisions'];required=remain/(remaining_GPU*3600)
    first=root/'runs/20261026T131453Z_tr09-epochs4-CPU32_382e9e';a=read_json(first/'attempts.json')[0]
    actual_rate=training['unique_actual_PPO_training_decisions']/a['seconds']
    forecast={'at':utcnow(),'status':'measured_preliminary_not_budget_expansion_or_training_success',
        'actual_unique_PPO_training_decisions':ledger['actual_unique_training_decisions'],'remaining_target_decisions':remain,
        'existing_nonfinal_GPU_job_hours_remaining':remaining_GPU,'existing_nonfinal_CPU_job_hours_remaining':remaining_CPU,
        'required_committed_training_decisions_per_job_second_with_no_other_cost':required,
        'old_TR09_inclusive_real_rate':actual_rate,'old_rate_remaining_target_hours':remain/actual_rate/3600,
        'new_CPU_probes':[{'threads':r['CPU_threads'],'cgroup_CPU_quota':r['total_cgroup_CPU_quota'],'BO3':1,
            'sampled_decisions':r['sampled_decisions'],'trained_decisions':0,'decisions_per_second':r['decisions_per_second']} for r in probe],
        'fastest_small_probe_sampling_only_hours':remain/max(r['decisions_per_second'] for r in probe)/3600,
        'limitations':'2BO3 total, different random games and fixed frozenhistory. Both use4CPUquota. Rates are sampling only and cannot establish4vs2CPUgain or newPPO/GPUupdate cost. No projected fullflow improvement or extra budget granted.',
        'new_GPU_optimizer_seconds_measured':None,'additional_GPU_CPU_run_or_hypothesis_budget_authorized':0,
        'next_measurement':'Within unchanged regularbudget, complete originalTR09 soleoriginalsecond and evaluate; separately calibrate realendtoend sampling/PPO/checkpoint/archive cost before longscale or any measured budget request.'}
    fp=root/'research/autonomy/engineering/hdd2-throughput-and-scale-feasibility-20261027.json';atomic_json(fp,forecast)
    report=root/'research/autonomy/HDD2_MIGRATION_REPORT_2026-10-27.md'
    text=f'''# HDD2 迁移与方案调整实测记录

更新时间：{utcnow()}。迁移已验收并激活；本轮新增 PPO 更新为0。研究尚未达标，没有新独立强度结论或 Kaggle 提交。

| 保留 | 已简化 | 需额外授权 |
|---|---|---|
| 私有目录、资源内核限额、作业身份、硬时限、累计预算、完整恢复、独立评测与最终池 | 新HDD2目录/50GiB；容量10秒增量窗口加256MiB保守裕量；已确认原件增量复用；服务回收后依据认证日志交接；有限工程修复 | 扩大总GPU/CPU小时、raw/阶段额度、GPU或单卡份额，或放宽科学门槛 |

## 交接与目录

当前服务器目录为 `/srv/storage2/project_user/ptcg-hybrid-v3`。最终只读检查：UID1005、0700、真实路径一致、独立挂载dev2113；旧目录dev2048保留只读。服务器两个副本合计{finalprobe['total_retained_project_logical_bytes']/2**30:.3f}GiB，HDD2可用{finalprobe['roots'][1]['free_bytes']/2**30:.1f}GiB。

冷复制{cm['progress']['copied_files']:,}个文件/链接，{cm['progress']['verified_destination_bytes']:,}独立内容字节全SHA，保留{cm['progress']['hardlinks_preserved']}个硬链接关系；旧树复核未变。owner标记单独记录新根，复制环境入口的必要路径适配均保留原件/前后SHA。原科学ticket/manifest/权重/优化器/RNG/历史数据原样保留。

两个TR09恢复点generation9/10、127模型张量/97优化器状态、Python/NumPy/CPU/CUDA与CPU采样RNG均真实恢复，新进程GPU输出逐位一致；48决策CPU/GPU条件logp最大差{gm['acceptance']['full_restore']['CPU_device_logp_max_abs']:.8g}，值最大差{gm['acceptance']['full_restore']['CPU_device_value_max_abs']:.8g}，仍用1e-4/2e-4门槛。oracle污染不影响actor/critic；4488个条件选择步骤通过。官方cg已在新环境运行完整BO3。身份不符拒绝停止、50GiB超量预测拒绝、实际内核CPU/内存/swap/PID/硬时限及本实验服务停止均通过。

实际GPU验收只用启动前重新核验空闲的6号卡，2CPU/32GiB，停止后完整证明已归档。新目录控制栅栏已由复制的旧epoch47推进到已终止验收epoch53；旧目录不写入。激活收据：[receipt.json](<D:/project/research/autonomy/activations/hdd2-full-migration-20261027/receipt.json>)。

## 工作集与归档

50GiB为应用层硬停止边界，40GiB预警，实际写入文件系统至少20GiB空闲；旧保留副本也计入50GiB。默认2CPU/32GiB，按实测单卡份额最多4CPU/62GiB；GPU4–7空闲单卡，优先6/7。无系统/base/SSH/网络/驱动修改，无他人进程停止或他人目录清理。

TR09完整冷档871文件/401,997,452字节，服务器全冷SHA；复用本地已确认原件400,457,987字节，仅传1,539,465原始字节，实际102.563秒。两次旧补档失败/部分文件/费用保留。CPU验收22文件/65,138,523字节以及GPU完整恢复证明也已本地完整归档。

checkpoint最长仍600秒，至少两可靠点，删除仍需完整本地ACK且不被任何点引用。批量600秒/1GiB触发、8GiB待归档预警/12GiB暂停的未来选项已实现并软件验证；接入长期训练前须按实际路由验收，未拿软件测试冒充上线。当前原TR09契约不静默放宽。50GiB容量预测可让约18.5GiB双副本、约1.6GiB当前训练数据、12GiB待确认原件、约2GiB暂存及恢复点在40GiB预警内合理共存；实际数量仍逐批预测与停止。

## 实际计数与吞吐

累计实际训练唯一决策{ledger['actual_unique_training_decisions']:,}/10,000,000；累计已提交PPO更新{ledger['total_committed_PPO_updates']}。按每个原始实验族的最高已提交总数计一次，不重复累计续跑、迁移或epoch。包含invalid实验的真实更新，但不把invalid当有效研究或模型提升。工程样本与未训练样本不计入训练目标。

当前TR09：{training['complete_BO3']}完整BO3、{training['individual_completed_games']}完整游戏、{training['sampled_unique_decisions']:,}采样决策、{training['unique_actual_PPO_training_decisions']:,}已训练决策、{training['pending_decisions']:,}待训练决策、2次PPO更新。32768目标未完成，仍仅剩原第二次未启动；首控制器failed/exit1/{a['seconds']:.3f}秒和payload正常checkpoint证据共同保留。TR04–08不重开。

| 推理线程 | 总CPU配额 | 完整BO3/单局 | 工程采样决策 | 决策/秒 | 新PPO |
|---|---|---|---|---|---|
| 2 | 4CPU | 1/3 | {probe[0]['sampled_decisions']} | {probe[0]['decisions_per_second']:.2f} | 0 |
| 4 | 4CPU | 1/3 | {probe[1]['sampled_decisions']} | {probe[1]['decisions_per_second']:.2f} | 0 |

两档都在4CPU总限额内，只有各1个BO3，不能宣称更换配额或4线程已经改善吞吐。当前新栈GPU检查没有进行PPO更新，因此GPU优化耗时尚无新实测值。旧完整TR09作业含启动/采样/PPO/断点/归档为{actual_rate:.3f}训练决策/秒；新短探针仅采样。不能把这两种速率当成可比较训练收益。

剩余目标{remain:,}决策。按较快短探针作纯采样外推约{forecast['fastest_small_probe_sampling_only_hours']:.1f}小时，未含PPO/归档/评测；旧全流程外推约{forecast['old_rate_remaining_target_hours']:.1f}作业小时。当前非最终GPU余量{remaining_GPU:.3f}小时，需要约{required:.1f}个实际训练决策/作业秒才能仅靠该余量完成目标。这是预算约束提示，不是稳定预测或新增预算申请。

阶段顺序：①迁移已完成；②在原额度内完成原TR09第二次和预定独立筛选；③有界测试采样并发/推理批量/数据流水线及真实PPO、磁盘增长、归档等待成本；④在停滞规则与预算允许时完成可评测的131k/262k实验，再评估1M/10M里程碑。达到停滞/预算上限保存最佳与未达标原因。稳定全流程数据不足时不申请臆测的长期额度；任何真实增量计算/run/阶段授权另列具体实测需求。

## 失败复盘与有限修复

历史TR04为共享GPU干扰与NVML监测超时；TR05为外部占卡与监测日志容量；TR06为本地包装/MAX_PATH；TR07为容量预测与Windows状态发布；TR08为传输时限及ACK滞后造成的引用/空间背压。全部原invalid、费用与停止决定保留，不能统一改称真实CPU/内存越界或统一视为误报。

本轮零PPO工程问题分别记录：已回收服务的身份读法、GPU临时占用、公开metadata打包遗漏、初始化前连接中断、停止后回传的已回收服务处理、时钟检查错误包含元数据耗时、本地报告缺省/版本类型/计数类型兼容。已完成的数值检查通过单独认证报告引用，不重跑或重写失败attempt。

默认未来只读SSH握手最多3次；零更新启动故障最多2次修复、总启动≤1200秒且不延长原作业边界；更新后恢复必须完整状态、旧费用和原时间/attempt，未知远端状态先观察同一作业。此次特殊前向记录：CPU验收启动3→4仅加1次，仍1200秒；第四raw仅对未初始化SSH作同一run重试；本地审计最多3次、相关实际执行总240秒；只读补档900→1260秒窗口且最多加360秒，实际三次累计736.719秒。每项记录在preregistrations及原attempt日志中，不适用于任何关闭科学实验。

## 预算、Goal与提交

已用GPU作业{ s['budget_used']['gpu_job_wall_hours']:.6f}/60小时、CPU作业{ s['budget_used']['cpu_job_wall_hours']:.6f}/60小时、research raw 27/40；最终预留GPU8/CPU12小时/6raw未动，非最终余量GPU{remaining_GPU:.3f}/CPU{remaining_CPU:.3f}小时，普通raw仍最多7。新阶段12假设/30raw、连续4有效无晋级后最多2诊断保持，当前有效假设/连续未晋级仍3。champion/release_anchor/最终池均未改变或用于开发。

项目目标已更新。平台原Goal仍blocked；可用工具没有修改其正文或恢复状态的接口，未新建Goal/聊天/子代理/heartbeat，未把未完成Goal标记成功。后续仍需完成独立确认、第二seed、最终池、真实本地Linux部署；达标后沿用原Kaggle自动提交授权，并核验服务器自测、至少20正常非自测正式BO3和评分/榜单。训练量、预算耗尽与等待评测均不代表研究成功。
'''
    report.write_text(text,encoding='utf-8')
    goal=root/'research/autonomy/CURRENT_GOAL.md';goal.write_text('''# 当前自主研究目标

在服务器进行高吞吐Transformer自博弈与blind actor-critic PPO，本地进行研究控制、独立评测、完整归档、部署与Kaggle提交；通过研究—实验—分析—调整—复验的循环，争取累计完成千万次自博弈训练，并以独立对战结果证明模型能力提升。

规模口径：至少10,000,000个真实自博弈且实际提交PPO的唯一决策；epoch/恢复/复制不重复计数，采样与实际训练分列，完整游戏、完整BO3和PPO更新另计。真实累计见CURRENT_VOLUME.json。

有效服务器根为 /srv/storage2/project_user/ptcg-hybrid-v3，总工作集50GiB含暂留旧副本，40GiB预警、20GiB空闲。单卡份额当前默认2CPU/32GiB、上限4CPU/62GiB，仅GPU4–7获准空闲单卡。旧预算、run、失败、attempt、停止规则、最终预留和科学门槛保持。

继续同一控制器：先完成原TR09剩余一次与原独立评测，按真实端到端吞吐决定扩量；不得以量代强、重开关闭实验或绕过停止锁。额外计算/run/阶段额度必须基于实测另获授权。达标Kaggle提交沿用原授权和验收。

平台原Goal仍blocked，本轮可用工具不能编辑其正文或恢复状态；本文件是最新项目目标，不会自行唤醒聊天。未创建第二Goal/聊天/子代理/heartbeat，也未标记研究成功。
''',encoding='utf-8')
    prefix='''> 2026-10-27 最新：HDD2真实迁移已验收并激活，收据 `research/autonomy/activations/hdd2-full-migration-20261027/receipt.json`。有效根 `/srv/storage2/project_user/ptcg-hybrid-v3`，旧HDD1副本保全只读；总50GiB（含旧副本）/40GiB预警/20GiB空闲，默认2CPU32GiB、上限4CPU62GiB，GPU4–7空闲单卡。完整copy/SHA、官方cg、两恢复点127模型/97优化器/全部RNG、新进程CUDA输出、CPU/GPU概率价值与停止保护均真实通过。最新目标见 `research/autonomy/CURRENT_GOAL.md`，实测报告见 `research/autonomy/HDD2_MIGRATION_REPORT_2026-10-27.md`；先读state恢复。真实累计642418训练决策/78PPO更新，本轮新增PPO为0；TR09原首次failed/费用保留且32768目标未完成，仅剩原第二次未启动；TR04–08不重开。旧预算/阶段/停滞/失败/最终池与预留不变。平台Goal正文/blocked状态受工具限制未修改，无新聊天/子代理/heartbeat/第二控制器。以下旧HDD1/10GiB/正在训练等均为历史。

'''
    for relative in ['AGENTS.md','research/AUTONOMOUS_RESEARCH.md','research/proposals/transformer_rl_v3/PLAN.md',
                     'research/proposals/transformer_rl_v3/HYBRID_EXECUTION.md','research/proposals/transformer_rl_v3/SHARED_SERVER_SAFETY.md']:
        path=root/relative;old=path.read_text(encoding='utf-8')
        if old.startswith('> 2026-10-27 最新：用户授权迁移至私有'):
            old=old.split('\n\n',1)[1]
        path.write_text(prefix+old,encoding='utf-8')
    plan=root/'research/proposals/transformer_rl_v3/HDD2_THROUGHPUT_PLAN.md'
    plan.write_text(plan.read_text(encoding='utf-8')+'\n\n> 实际迁移已完成，实时结果、规模口径、阶段与成本估计见 `research/autonomy/HDD2_MIGRATION_REPORT_2026-10-27.md`；前文设计项按已验收/待接入状态区分，不将软件实现当作真实上线。\n',encoding='utf-8')
    s.update(updated_at=utcnow(),scale_ledger={'path':volume.relative_to(root).as_posix(),'sha256':sha256(volume)},
        current_goal_document={'path':goal.relative_to(root).as_posix(),'sha256':sha256(goal)},
        migration_report={'path':report.relative_to(root).as_posix(),'sha256':sha256(report)},
        throughput_feasibility={'path':fp.relative_to(root).as_posix(),'sha256':sha256(fp)})
    s['storage_migration']['final_readonly_observation']={'path':final.relative_to(root).as_posix(),'sha256':sha256(final)}
    atomic_json(sp,s)
    lp=root/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),current_phase=s['current_phase'],active_run_id=None,active_exec_session_id=None,active_job_identity=None,
        active_server_project_root='/srv/storage2/project_user/ptcg-hybrid-v3',storage_migration_authorized=True,storage_migration_performed=True,
        migration_not_authorized_or_performed=False,storage_migration_activation=receipt.relative_to(root).as_posix(),
        migration_report=s['migration_report'],actual_scale_ledger=s['scale_ledger'],budget_snapshot=s['budget_used'],
        new_training_updates_this_migration=0,TR09_original_second_unstarted=True,platform_goal_status_observed='blocked',next_action=s['next_action'])
    atomic_json(lp,latest);validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
    print({'report':str(report),'Goal_document':str(goal),'actual_unique_training_decisions':ledger['actual_unique_training_decisions'],
        'actual_PPO_updates':ledger['total_committed_PPO_updates'],'TR09_BO3_games_sampled_trained_pending':[training[k] for k in ['complete_BO3','individual_completed_games','sampled_unique_decisions','unique_actual_PPO_training_decisions','pending_decisions']],
        'remaining_nonfinal_GPU_CPU_hours':[remaining_GPU,remaining_CPU],'additional_budget_granted':0,'active_jobs':s['active_job']})


if __name__=='__main__':main()
