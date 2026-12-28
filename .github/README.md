# PTCG 精选研究材料

**[已结案实验索引](../experiments/README.md) · [公开开发入口](../src/ptcg_lab/) · [对照、贡献与发布](../CONTRIBUTING.md)**

**[研究进展 · 2026-12-28](../PROGRESS.md) · [更新记录](../CHANGELOG.md)**

**现役仍为 V6 SWA 57–61 配 888f。** 已登记 25 项结案。DK3 未采用火稚鸡延后规则，FT1 安全组退步，GT1、GT2 未入池。GT3 反击取两奖为 49.61%，未达 50%，随后获特批，仅在本机训练池接替 Metal。

**V7 正式训练中。** [已落盘进度](../PROGRESS.md#v7-本机训练)单列，尚无确认成绩或晋级。最近核实的线上提交仍为 12 月 24 日的 V6，保留 DM4。线上观察更新至 12 月 27 日。[离线结论与证据边界](../PROGRESS.md)涵盖 V6 两轮验证、陪练和牌表对照。

以下为历史快照。

[原始发布说明与完整成绩表](../README.md) · [DM1–DM7 报告](../reports/README.md) · [训练与恢复说明](../docs/REPRODUCE.md) · [数据范围](../docs/DATA.md) · [来源与许可](../docs/THIRD_PARTY.md)

**查对战结论**可从 [DM7 结案报告](../reports/DM7/STAGE_REPORT.md) 开始。**复核训练效果**可按下表查找同一谱系的父版、冻结配置和评测结局。**恢复历史材料**可使用表中的提交或下方标签。公开快照不含权重和完整续训状态。

## 训练版本与主比较

每行比较终点与父版在同一固定对手上的 BO3 得分，胜、平、负分别计 1、0.5、0。每臂 1,600 场，两个席位各 800 场。增益以百分点计，方括号为 20,000 次非配对完整 BO3 bootstrap 的 95% CI。预登记门槛为增益至少 5 点且区间下界大于 0。

| 终点与报告 | 谱系累计有效唯一决策 | 相对父版增益 | 冻结输入与结局 | 历史提交 |
| --- | ---: | --- | --- | --- |
| [TR12 v15](../docs/TR12_FINAL_REPORT.md) | 106,935 | +4.0625 [+0.6250, +7.5625] | [两段配置与评测](../configs/TR12/) · [结局](../evidence/TR12/) | [db4708b](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/db4708b4f84ac68791f80c6d6343727ea3064746) |
| [TR13 v28](../docs/TR13_FINAL_REPORT.md) | 206,957 | +5.8125 [+2.3750, +9.3125] | [统计配置](../configs/TR13/statistics.json) · [结局](../evidence/TR13/) | [781c7ac](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/781c7ac3c0536f73fbcd8ef134b80d4234535a75) |
| [TR14 v41](../docs/TR14_FINAL_REPORT.md) | 307,037 | −0.5000 [−3.9375, +2.8750] | [固定对手](../research/autonomy/TR14-training-frozen.json) · [结局](../evidence/TR14/) | [c40e0db](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/c40e0db8def726ee9ce7b883711bcf94ab6bd1e1) |
| [TR15 v54](../docs/TR15_FINAL_REPORT.md) | 407,152 | +0.6250 [−2.7500, +4.0000] | [冻结自博弈](../research/autonomy/TR15-training-frozen.json) · [结局](../evidence/TR15/) | [c40e0db](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/c40e0db8def726ee9ce7b883711bcf94ab6bd1e1) |
| [TR16 v107](../docs/TR16_FINAL_REPORT.md) | 839,120 | +1.6875 [−1.7500, +5.1250] | [登记终点](../research/autonomy/TR16_REGISTERED_ENDPOINT.json) · [评测协议](../research/autonomy/TR16_EVALUATION_PUBLIC.json) · [结局](../evidence/TR16/) | [fdea247](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/fdea2479a41e2f4841a851604d7d23683f521c6f) |

- **TR12 提前停止。** [TR11 父版](../docs/RESULTS.md) 累计 49,173 条、8 次更新。[原计划](../configs/training/tr12_volume_320768.json)新增 320,768 条，实际新增 57,762 条、7 次更新。[提前停止协议](../research/autonomy/TR12_EARLY_STOP_PROTOCOL.json)在评测前冻结 v15。主比较从 50.625% 到 54.6875%，八对手等权得分均为 67.125%。主门槛未过，未晋级。余下 6,807 条 pending 到 TR13 首次成功优化时才计入。
- **TR13 通过学习信号门槛。** [试提交记录](../docs/TR13_KAGGLE_TRIAL.md)（[b1d2839](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/b1d2839a4e2707876a4c8a46615003e4b1d7a69e)，`submission/tr13-v28-trial`）对应平台自测通过。记录中的 600 分是初始值，当时无正式评级对局。主对手与训练历史重叠，独立最终池尚未完成，TR 系列保留 H002。
- **TR14–TR16 证据不足。** TR15 同时改变训练量与对手分布，无法分离贡献。TR16 新增 431,968 条后停训，未达到 600,000 条目标。八对手开发面板增益 +6.125 点，不能替代主比较。这条谱系也不能当作多次独立训练。

## 从快照复核与恢复

1. **取回版本。** 在独立副本中运行 `git switch --detach milestone/tr12-v15`，用 `git rev-parse HEAD` 对照表中提交。复核 TR14 和 TR15 可用 `milestone/tr15-v54`，TR16 用 `milestone/tr16-v107`。需要一次查看全套记录时用 `milestone/dm7-reports`。根目录 [README](../README.md) 属于[逐文件校验清单](../manifests/curated-files.json)，应保留原始字节。
2. **离线复算。** 按[环境记录](../research/environment/requirements-cabt.lock)准备 Python 3.12 与 NumPy。在快照根目录运行以下命令。TR12 的 [主比较](../evidence/TR12/primary-outcomes.jsonl) 3,200 场、[开发面板](../evidence/TR12/development-outcomes.jsonl) 2,400 场和[可靠性](../evidence/TR12/smoke-outcomes.jsonl) 50 场应合计 5,650 场。将输出与[冻结结果](../research/autonomy/TR12-result.json)核对。

   ```powershell
   python -B tools/verify_curated.py
   python -B tools/verify_tr12_results.py
   ```

   在包含后续阶段的快照中，用同样方式分别运行 [TR13](../tools/verify_tr13_results.py)、[TR14/15](../tools/verify_tr14_tr15_results.py)、[TR16](../tools/verify_tr16_results.py) 统计脚本。TR14–TR16 每阶段复用父版 2,400 场，保留相邻阶段的结局目录。native 引擎未暴露环境 seed，复算仅覆盖已公布的统计量。

3. **核对恢复边界。** [TR12 验收](../research/autonomy/engineering/TR12-early-stop-full-recovery-accepted.json)记录了 generation 19/20 两个恢复点。[间隔审计](../research/autonomy/TR12-checkpoint-cadence-audit.json)有 6 个文件时间间隔超过 600 秒，无法据此承诺严格的保存周期。核对 TR15 应使用[实际冻结源码](../research/training_snapshots/TR15/README.md)、[验收记录](../docs/TR15_FRAMEWORK_ACCEPTANCE.md)和 `python -B tools/verify_tr15_snapshot.py`。精确续训另需同一提交状态的 actor、critic、optimizer、全部 RNG、league、cursor、pending 与完整归档。缺件或哈希不符时停止恢复，不能回退父版冒充原终点。TR12、TR16 均已停训。

## 开发分支与后续评测

- **可选实现。** [codex/history-zone-gru 的说明](https://github.com/yongqih670-dot/ptcg-main-model-research/blob/94147fb4b1f2779fdba2fb31220d14d01f023c86/docs/HISTORY_ZONE_GRU.md)和[配置](https://github.com/yongqih670-dot/ptcg-main-model-research/blob/94147fb4b1f2779fdba2fb31220d14d01f023c86/configs/development/history-zone-gru.json)对应 [94147fb](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/94147fb4b1f2779fdba2fb31220d14d01f023c86)。与 [4fc54d8](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/4fc54d800ecd11834328e79fa7c218c28a24d163) [比较](https://github.com/yongqih670-dot/ptcg-main-model-research/compare/4fc54d800ecd11834328e79fa7c218c28a24d163...94147fb4b1f2779fdba2fb31220d14d01f023c86)，共同祖先为 [7bddfb2](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/7bddfb2a3313cbdc4bce2334549de00cd12e769b)，其后分支独有 2 个提交、主线独有 6 个。分支改动的 15 个文件中，10 个在主线 [teacher-source 归档](../source/research/autonomy/activations/TR17-full-scheme-AB-20261104/teacher-source/)中有相同 Git blob，包括 `rl_core.py` 与 `train_ppo.py`。分支整体未合并。合成场景与 CPU 恢复测试不能证明真实 CUDA 验收或棋力提升。
- **工程候选。** [v24 正式 CPU 验收失败](../research/framework_optimization/tr17_candidate_20261106/README.md)，状态为 `NOT_READY`，15% 性能门槛未测得。历史 v3 的 29.09% 耗时改善只适用于当时的固定 CPU 回放。
- **DM 阶段。** [报告快照](../reports/README.md)（[4fc54d8](https://github.com/yongqih670-dot/ptcg-main-model-research/commit/4fc54d800ecd11834328e79fa7c218c28a24d163)）收录 55,080 场正式 BO3。[DM4](../reports/DM4/STAGE_REPORT.md) 对 DM3 胜率 54.25%，95% CI [49.25%, 59.25%]。DM5–DM7 候选均未晋级，结案保留 DM4_D1 与 DM3_D1。[源码范围](../source/README.md)与报告覆盖范围不同，不能据报告推断所有训练状态已公开。
