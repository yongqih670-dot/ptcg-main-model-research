from pathlib import Path
BASE=Path(__file__).resolve().parent;OLD=BASE/'curated-repository';OUT=BASE/'tr12-docs-prepared'
def write(name,text):
    p=OUT/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text.strip()+'\n',encoding='utf-8',newline='\n')

write('README.md',r'''
# PTCG 精选研究材料

公开仓库保留精选源码、冻结配置、实验结果、依赖版本、来源许可和统计复现材料。基础代码快照为 2026-10-28；本次于 2026-10-29 同步 TR12 最终评测与分析。历史运行记录不代表实时状态。

**TR12 已按用户决定提前停止训练，完整状态恢复及 5,650 BO3 评测已完成，结论为证据不足（inconclusive）。** 终点固定为最后提交的 version15，未按胜率选择 checkpoint。champion / release anchor 仍为 H002，未晋级或提交。

| 项目 | TR12 提前停止终点的实际结果 |
|---|---|
| 训练量 | 新增 **57,762** 条唯一首 epoch 成功优化决策 / 7 更新，为原计划 320,768 条的 **18.01%**；继承后累计 106,935 条。原训练量目标未完成。 |
| 固定对手主比较 | TR11 **50.625%** → 终点 **54.6875%**；增益 **+4.0625 个百分点**，95% CI **[+0.625, +7.5625]**。CI 为正，但未达原定增益至少 5 点的门槛。每臂 1,600 完整 BO3，各 800/800 席位。 |
| 八对手开发面板 | 两者均 **67.125%**；增益 **0.00 点**，95% CI **[−4.25, +4.25]**。没有整体提升证据；描述性比较未作多重比较校正。 |
| 恢复与可靠性 | 两个源断点及 CPU/GPU 完整状态恢复通过，6,807 条未优化尾部保留；50 BO3 可靠性检查及全部评测运行检查通过。历史严格 600 秒持久化间隔未获认证，详见报告。 |

固定主对手与训练对手重叠，开发池也不是未触碰最终池。native 引擎未暴露 seed，不宣称逐局配对复现；训练量和工程恢复不能代替独立强度证据。

## 报告与下载

- **[TR12 最终评测与分析报告](docs/TR12_FINAL_REPORT.md)**：逐对手结果、训练健康、实际耗时、停止根因、恢复限制及费用。
- [TR12 机器可读结果](research/autonomy/TR12-result.json)、[提前停止协议修订](research/autonomy/TR12_EARLY_STOP_PROTOCOL.json)、[精选结果来源清单](manifests/tr12-final-publication.json)。
- [精简 BO3 结局表](evidence/TR12/)及[离线统计重算工具](tools/verify_tr12_results.py)：仅包含系列编号、席位、胜平负及运行检查，不含对局动作或回放。
- [全部实验结论](docs/RESULTS.md)、[复现说明](docs/REPRODUCE.md)、[公开材料范围](docs/DATA.md)、[来源与许可](docs/THIRD_PARTY.md)。
- [下载当前精选源码与报告 ZIP](https://github.com/yongqih670-dot/ptcg-main-model-research/archive/refs/heads/main.zip)，或 `git clone https://github.com/yongqih670-dot/ptcg-main-model-research.git`。
- [文件 SHA-256 清单](manifests/curated-files.json)及[发布范围收据](manifests/publication-scope.json)。

```powershell
python -B tools/verify_curated.py
python -B tools/verify_tr12_results.py
```

第二条命令需要 NumPy，只重算已公开结局的统计，不下载数据、不加载模型、不启动对战或训练。

**完整训练数据、原始回放、模型权重、checkpoint、optimizer/RNG 及恢复归档不上传。** 原件继续保留在所有者本地和服务器；完整数据上传及重试保持禁用，旧数据 Release 与附件已撤回。TR12 不再续训；本仓库中的历史实现、配置与预算记录不构成启动训练的授权。`research/framework_optimization/` 中的候选未部署于 TR12。
''')

write('docs/TR12_FINAL_REPORT.md',r'''
# TR12 最终评测与分析：用户提前停止终点

结果冻结于 2026-10-29 05:41 UTC。训练按用户决定提前结束，终点为最后提交的 **version15**；协议修订在独立评测前冻结，未按胜率选择中间 checkpoint。当前状态恢复与全部 **5,650 BO3** 评测完成，**整体结论为证据不足，不晋级、不提交**。这不是原训练量目标完成。

## 实际训练量

| 计量 | 已核验结果 |
|---|---:|
| TR11 父模型实际唯一决策 / 更新 | 49,173 / 8 |
| TR12 原计划新增实际唯一决策 | 320,768 |
| 第 1 段新增成功覆盖 | 24,727 / 3 更新 |
| 第 2 段新增成功覆盖 | 33,035 / 4 更新 |
| TR12 合计新增成功覆盖 | **57,762 / 7 更新（18.01%）** |
| 提前停止谱系累计 | **106,935 / 15 更新** |
| 原计划新增量缺口 | 263,006 |
| 新采样决策 | 64,622 |
| 已消费但未成功覆盖的决策 | 53 |
| 保留且未优化的尾部决策 | 6,807 |
| 新完整 BO3 / 游戏局数 | 366 / 944 |
| 项目累计去重决策 / 更新 | **745,627 / 95** |

只计入唯一决策在首 epoch 成功优化的覆盖量；继承、复制、恢复、重复 epoch 不重复计量。version15 消费了 8,245 条，但在末尾 53 条的 KL 检查处停止，只计 8,192 条成功覆盖。6,807 条尾部没有继续优化；未完成 BO3 编号 472 保留为中断证据并排除。

## 固定对手主比较

同一固定合法对手，每臂 1,600 完整 BO3，各 800/800 席位。胜=1、平=0.5、负=0；native 对局 seed 未暴露，采用独立完整 BO3 重采样，不作配对复现声明。bootstrap 20,000 次，固定种子 2026102801。

| 策略 | 胜 / 平 / 负 | BO3 得分 |
|---|---:|---:|
| TR11 父版 | 810 / 0 / 790 | 50.625% |
| 提前停止终点 version15 | 875 / 0 / 725 | 54.6875% |

增益 **+4.0625 个百分点**，95% CI **[+0.625, +7.5625]**。CI 下界为正，说明固定对手上存在小幅正向信号；但点估计未达预先规定的 **至少 +5 点且 CI 下界 >0** 门槛，因此主门槛未通过。没有增加样本刷显著性，也没有把正向 CI 改写为晋级证据。

## 开发面板

固定 8 对手、终点 / TR11 / release_anchor 三策略，每单元 100 BO3、50/50 席位，共 2,400 BO3。全八对手等权；原四对手子面板也完整报告。以下比较均为描述性结果，未作多重比较校正。

| 面板 | 终点 | TR11 | release_anchor | 终点 − TR11，95% CI |
|---|---:|---:|---:|---|
| 八对手等权 | **67.125%** | **67.125%** | 66.375% | **0.00 点 [−4.25, +4.25]** |
| 原四对手等权 | 83.50% | 82.25% | 82.75% | +1.25 点 [−3.50, +6.00] |

八对手终点相对 anchor：+0.75 点，CI [−3.375, +5.00]；TR11 相对 anchor：+0.75 点，CI [−3.375, +5.00]。
原四对手终点相对 anchor：+0.75 点，CI [−3.75, +5.25]；TR11 相对 anchor：−0.50 点，CI [−5.25, +4.25]。

| 对手 | 终点 | TR11 | anchor |
|---|---:|---:|---:|
| lucario | 90% | 87% | 86% |
| alakazam | 95% | 94% | 96% |
| archaludon | 95% | 96% | 96% |
| ppo | 54% | 52% | 53% |
| tr01-ppo | 51% | 59% | 48% |
| tr02-ppo | 60% | 53% | 59% |
| tr03-ppo | 43% | 41% | 43% |
| tr09-epochs4-hdd2 | 49% | 55% | 50% |

不同对手上的方向不一致，八对手平均持平；不能只取 tr02 等有利单元宣称泛化提升。固定主对手与训练对手重叠，开发池也已经用于研究，不能替代未触碰最终池验证。原 champion / release anchor 仍为 H002。

## 可靠性、恢复与历史工程偏差

50 BO3 可靠性初检通过。主比较及开发面板均通过完整系列、席位平衡、错误 / 非法动作 / 超时 / 内部随机回退为零的检查。完整评测共 5,650 BO3，其中用于强度统计的是 5,600 BO3；初检得分不参与选模型。

源 generation19/20 两个恢复点均完成 CPU 冷恢复；actor、critic、127 个模型 tensor、97 个优化器状态、Python / NumPy / CPU / CUDA / 采样 RNG、league、cursor、pending 和归档引用得到核验。GPU 新进程恢复结果及 RNG 一致，条件 log-prob 最大误差 1.5778e−5（阈值 1e−4），价值误差 3.0994e−6（阈值 2e−4）；恢复验收没有新采样或优化。复用 477 个源归档 ACK，零更新 GPU 验收核对 92 个 ACK；原件和两个有效恢复点继续保留。

**当前状态字节恢复通过，不等于历史长期无人值守链路已验收。** 断点文件 mtime 代理有 6 个间隔超过 600 秒，最大约 **2,051.6 秒**。mtime 不是精确单调提交时刻，不能据此认证严格 600 秒持久化间隔；配置中的 600 秒触发检查还受完整 BO3、安全点、保存、哈希和归档阻塞影响。本项历史工程偏差保留，不作“已通过保护”的声明。

## 训练健康、效率与停止原因

新增 7 次更新的模型、优化器和梯度均为有限值，首个成功 minibatch 策略梯度 L2 约 2.95–5.07，非零。更新平均 entropy 约 0.37–0.39；loss / value loss 随不同批次波动，没有可据以宣称棋力单调提高的损失趋势。梯度范数记录在配置的 0.5 裁剪之前，不能仅凭较大原始范数认定发散。

version11 在第二 epoch 触发 KL 早停，首 epoch 已完整覆盖；version15 在第一 epoch 末尾 KL 约 0.03214 时停止，53 条未获覆盖已排除。各小批次训练对手 BO3 得分约 35%–60%，既用于反馈又样本较小，只作描述。

第 2 段已计费 13,939.75 秒，即 3.87215 GPU 作业小时；有效新增约 2.370 决策/秒，约 70.33 分钟/每万条。训练进程的独占主机计时如下：

| 阶段 | 秒 | 已测训练进程占比 |
|---|---:|---:|
| 完整文件哈希 | 2,735.8 | 25.41% |
| 归档 ACK 等待 | 1,709.3 | 15.88% |
| PPO 前反向与优化主机耗时 | 89.9 | 0.84% |

归档、哈希和存储开销显著。控制器与训练进程的时钟重叠，包含计时与独占计时也重叠，不能相加；PPO 主机耗时不是 CUDA 内核时间或 GPU 利用率。接收 / 压缩 / 校验是合并计时，未独立隔离网络影响。

已证实服务器在 version15 因归档背压保存退出：当时 79 个待确认对象、542,972,266 字节，超过 512 MiB 边界。本地终态判定器不接受 `checkpointed_archive_backpressure`，因而把已保存的退出记为失败。原失败、费用和截止证据全部保留。没有数据丢失证据；也**没有证明同期 GitHub 上传或网络单独造成了积压**。

## 费用与结论边界

截至结果汇总的 TR12 阶段快照：GPU 作业约 **12.8035 小时**、CPU 作业约 **1.9253 小时**；项目累计约 GPU **35.8264 小时**、CPU **11.9132 小时**。这是报告快照，随后少量本地报告生成与只读核对另有本地账本记录；此次发布不重写研究账本。原第 1 段保守完整 8 小时计费、所有失败与 attempt 保留。只有身份绑定且已核实的共享资源等待扣除，准备、恢复、归档、评测、I/O 等待和无法核实的时间继续入账。

本实验可支持：当前终点可恢复；实际新增量 57,762 条得到去重核验；固定对手有小幅正向信号但未过主门槛；开发面板没有整体提升证据。不能支持：完成原 320,768 新增量目标、对该原定剂量终点的效果结论、未见对手泛化、自动晋级或比赛提交成功。没有独立第二 seed、最终池与部署 / 提交验证。**不再续训，也不新增科学假设。**

## 精选证据与重算

- [机器可读最终结果](../research/autonomy/TR12-result.json)与[提前停止协议修订](../research/autonomy/TR12_EARLY_STOP_PROTOCOL.json)。
- [训练过程分析](../research/autonomy/TR12-process-analysis.json)、[训练批次描述统计](../research/autonomy/TR12-training-outcomes-descriptive.json)、[600 秒间隔审计摘要](../research/autonomy/TR12-checkpoint-cadence-audit.json)。
- [完整状态恢复验收摘要](../research/autonomy/engineering/TR12-early-stop-full-recovery-accepted.json)、[费用与 attempt 摘要](../research/autonomy/TR12-final-cost-reconciliation.json)、[规范训练量账本](../research/autonomy/CURRENT_VOLUME.json)。
- [主比较结局表](../evidence/TR12/primary-outcomes.jsonl)、[开发面板结局表](../evidence/TR12/development-outcomes.jsonl)、[可靠性结局表](../evidence/TR12/smoke-outcomes.jsonl)。均为精简统计输入，不含动作、observation、回放或训练轨迹。
- [公开来源与投影说明](../manifests/tr12-final-publication.json)。完整原始字节与本地操作收据不上传；公开副本 SHA 与原源文件 SHA 分开记录。

```powershell
python -B tools/verify_curated.py
python -B tools/verify_tr12_results.py
```

完整训练数据、权重和恢复归档仅在所有者本地及服务器保留，上传与重试持续禁用。
''')

old=(OLD/'docs/RESULTS.md').read_text(encoding='utf-8')
prefix=old.split('TR11 报告：',1)[0]
prefix=prefix.replace('本页为 2026-10-28 固定科学结果快照；2026-10-29 仅缩减公开材料范围。历史运行描述不能作为实时进程状态。原始训练数据、权重与恢复归档未公开。',
    '基础结果与代码快照为 2026-10-28；2026-10-29 更新 TR12 提前停止端点的最终评测。历史记录不是实时训练状态；TR12 已停止续训，完整训练数据、权重和恢复归档保留在本地及服务器。')
oldrow=next(line for line in prefix.splitlines() if line.startswith('| TR12 |'))
prefix=prefix.replace(oldrow,'| TR12 | **提前停止端点评测完成，inconclusive**。新增 57,762 实际唯一决策 / 7 更新，原计划完成 18.01%；固定对手 +4.0625 点，95% CI [+0.625, +7.5625]，未过至少 5 点门槛。八对手平均持平，未晋级。 |')
write('docs/RESULTS.md',prefix+'''
完整结果见 **[TR12 最终评测与分析报告](TR12_FINAL_REPORT.md)**、[机器可读结果](../research/autonomy/TR12-result.json)和[提前停止协议修订](../research/autonomy/TR12_EARLY_STOP_PROTOCOL.json)。

TR12 终点为最后提交的 version15，继承后累计 106,935 条 / 15 更新；6,807 条未优化尾部保留。原新增 320,768 条、绝对终点 369,941 的目标未完成。此前第 1 段的 24,727 条为历史分段结果，现已与第 2 段 33,035 条去重合计，不再描述为“第 2 段在运行”。

[CURRENT_VOLUME](../research/autonomy/CURRENT_VOLUME.json) 现累计 **745,627 实际唯一决策 / 95 更新**；截止 TR11 的历史总量为 687,865 / 88，TR12 仅新增 57,762 / 7。继承、重复 epoch、恢复验收和未训练尾部均未重复计入。

冻结的 5,650 BO3 已全部完成：50 可靠性、每臂 1,600 主比较、8 对手 × 3 策略 × 100 开发面板。native 未暴露 seed，不宣称逐局配对复现。固定主对手与训练对手重叠；开发池不能替代未触碰最终池。报告全部单元，没有补样、择 checkpoint、降低门槛或自动晋级。

## 恢复、故障与效率

源 generation19/20 及 CPU/GPU 完整状态恢复通过，原件保留；严格历史 600 秒持久化间隔未获认证（文件时间代理最大约 2,051.6 秒），不据此认证长期无人值守链路。

第 2 段服务器因归档背压保存退出，本地终态判定未接受该状态而记失败；原失败和成本保留。测得哈希、存储和 ACK 等待开销显著，PPO 前反向主机耗时仅占已测训练进程约 0.84%。没有证明网络或同期 GitHub 上传造成积压。

原第 1 段控制器退出根因仍未知，保守 8 小时计费未回写。等待豁免仅适用于已核实的共享资源阻塞；其他准备、恢复、归档、评测及未知时间继续入账。详见最终报告中的费用快照和原 attempt 摘要。

## 未部署的优化候选

`research/framework_optimization/` 仍为独立候选，未接入 TR12。多环境、FP16/BF16、GradScaler 与向量化不能视为本次训练设置或全链路已验证收益。历史局部微基准也不替代模型强度证据。
''')

data=(OLD/'docs/DATA.md').read_text(encoding='utf-8').replace('TR12 固定协议和已有阶段摘要','TR12 原协议、提前停止修订、最终评测与分析、精简 BO3 结局表')
data=data.replace('这些材料的本地及服务器原件继续保留；','TR12 不再续训。本次同步不上传完整训练数据与恢复归档，也不启动对战或优化。公开的 5,650 行结局表只含系列编号、单元、席位、胜平负和运行检查，不含动作、observation、回放或训练轨迹。\n\n这些材料的本地及服务器原件继续保留；')
write('docs/DATA.md',data)
reproduce=(OLD/'docs/REPRODUCE.md').read_text(encoding='utf-8')
reproduce=reproduce.replace('TR11 未通过预注册提升门槛，TR12 没有最终结果。',
    'TR11 未通过预注册提升门槛。TR12 已主动提前停止训练并完成冻结评测：固定对手有小幅正向信号但未达 +5 点门槛，八对手平均持平，整体证据不足，不晋级。详见 [最终报告](TR12_FINAL_REPORT.md)。原训练量目标未完成。')
reproduce += '''
## TR12 统计复现（不启动训练或对战）

提前停止的最后提交终点在独立评测前冻结，见 `research/autonomy/TR12_EARLY_STOP_PROTOCOL.json`。`configs/TR12/early-stop-*.json` 仅为冻结科学输入的参考投影，不是活动运行票据。

公开的 `evidence/TR12/*-outcomes.jsonl` 保留全体 5,650 个评测 BO3 的精简结局，原始回放、训练轨迹和模型权重不在其中。安装原依赖锁中对应的 NumPy 后，可执行：

```powershell
python -B tools/verify_curated.py
python -B tools/verify_tr12_results.py
```

第二条命令检查数量、系列身份、席位和运行标志，并使用公开的 `ptcg_lab/volume_statistics.py` 重算固定的 20,000 次独立完整 BO3 bootstrap，核对主比较和全部开发面板结果。它不访问网络、不加载模型，也不调用训练或对战入口。统计可由公开结局表重算，不等于仅凭公开子集重放 native 对局或恢复训练。

完整训练数据及恢复归档继续保留在所有者本地和服务器，上传与重试已取消；TR12 不再续训。
'''
write('docs/REPRODUCE.md',reproduce)

write('tools/verify_tr12_results.py',r'''
"""Offline checks and fixed BO3 bootstrap only: no network, model or training."""
from collections import Counter
import json,math,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.volume_statistics import primary,secondary
def read(path):return json.loads((ROOT/path).read_text(encoding='utf-8'))
groups={};total=0
for role,count in [('smoke',50),('primary',3200),('development',2400)]:
    config=read(f'configs/TR12/early-stop-{role}.json')
    assert config['reference_only'] and not config['execution_authorized']
    rows=[json.loads(line) for line in (ROOT/f'evidence/TR12/{role}-outcomes.jsonl').read_text(encoding='utf-8').splitlines()]
    assert len(rows)==count and {r['series_id'] for r in rows}==set(range(count))
    assert set().union(*(set(r) for r in rows))=={'series_id','cell_id','candidate_seat','result','statuses','policy_invalid_count','internal_random_fallback_count'}
    part={}
    for cell in config['matchups']:
        selected=sorted([r for r in rows if r['cell_id']==cell['cell_id']],key=lambda r:r['series_id'])
        n=cell['series_count'];assert len(selected)==n and Counter(r['candidate_seat'] for r in selected)=={0:n//2,1:n//2}
        assert all(r['statuses']==['DONE','DONE'] and r['result'] in ['win','draw','loss'] and r['policy_invalid_count']==0 and r['internal_random_fallback_count']==0 for r in selected)
        part[cell['cell_id']]=[{'win':1.,'draw':.5,'loss':0.}[r['result']] for r in selected]
    groups[role]=part;total+=len(rows)
assert total==5650
assert read('configs/TR12/early-stop-primary.json')['bootstrap_seed']==2026102801
dev=read('configs/TR12/early-stop-development.json');assert dev['bootstrap_seed']==2026102802
opponents=[c['reference']['id'] for c in dev['matchups'][::3]]
actual={'primary':primary(groups['primary']),'secondary':secondary(groups['development'],opponents)}
expected=read('research/autonomy/TR12-result.json')
def equal(a,b):
    if isinstance(a,dict):assert isinstance(b,dict) and set(a)==set(b);[equal(v,b[k]) for k,v in a.items()]
    elif isinstance(a,list):assert isinstance(b,list) and len(a)==len(b);[equal(x,y) for x,y in zip(a,b)]
    elif isinstance(a,bool):assert type(b) is bool and a==b
    elif isinstance(a,(int,float)):assert math.isclose(a,b,rel_tol=0,abs_tol=1e-12),(a,b)
    else:assert a==b,(a,b)
for key in actual:equal(actual[key],expected[key])
assert not expected['primary']['learning_signal_passed'] and not expected['original_training_target_complete'] and not expected['promotion_eligible']
print(json.dumps({'verified_BO3':total,'bootstrap_samples':20000,'primary':actual['primary'],
    'all_reported_development_statistics_match':True,'network_model_training_or_game_execution':False},ensure_ascii=False))
''')
print('Prepared README, final report, results, data/reproduction notes and offline verifier.')
