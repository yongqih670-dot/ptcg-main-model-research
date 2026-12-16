# PTCG 项目源码索引

本次整理以 2026 年 12 月 13 日的工作副本为准。当时 DM1 至 DM5 已结案，DM6 尚在进行。后续成果见 [DM1–DM7 研究报告](../reports/README.md)。提交里的脚本反映采集时状态，不能据此认定某个实验已完成、通过验收或已上线。

## 按阶段查找

| 阶段 | 研究内容 | 源码入口 |
| --- | --- | --- |
| 早期基线与 TR 系列 | 行为克隆、PPO、自博弈、恢复和训练框架 | [训练模块](ptcg_lab/)、[执行脚本](scripts/)中的 `tr*`、`ppo*`、`framework*` |
| TR17、TR18、NT1 | 对照实验、战术分支与工程验收，含中止方案 | [阶段脚本](research/autonomy/activations/)、[核心模块](ptcg_lab/)中的 `tr17_*`、`tr18_*`、`nt1_*` |
| PB1、PB2、AC1 | 公开回放学习、对手覆盖和强化训练 | [核心模块](ptcg_lab/)与[脚本](scripts/)中的 `pb1_*`、`pb2_*`、`ac1_*` |
| HS、PF、DH 与公开规则 | 手牌预测、搜索、直接选招、伤害与补能规则 | [核心模块](ptcg_lab/)中的 `hs*`、`pf1_*`、`direct_hand_*`、`phantom_*` 和[测试](tests/) |
| [DM1](research/autonomy/activations/DM1-top100-deck-and-endgame-20261209/) | 高分回放、换牌对照和残局审计 | CPU 对照脚本 |
| [DM2](research/autonomy/activations/DM2-D1-top10-ppo-20261210/) | D1 牌表和高排名对手池 | 续训、评测、[打包](releases/validation/dm2-d1-top10-ppo-20261210/) |
| [DM3](research/autonomy/activations/DM3-top100-bc-and-league-ppo-20261210/) | Top-100 回放行为克隆与联赛 PPO | 阶段脚本及 `ptcg_lab/dm3_*` |
| [DM4](research/autonomy/activations/DM4-fast-cuda-top100-bc-ppo-20261211/) | CUDA 加速、行为克隆与 PPO | 阶段脚本及 `ptcg_lab/dm4_*` |
| [DM5](research/autonomy/activations/DM5-specialist-league-controlled-ppo-20261212/) | 专项对手池和原对手池的控制实验 | 数据、训练控制和独立评测脚本 |
| [DM6](research/autonomy/activations/DM6-online-loss-audit-dual-deck-ppo-20261213/) | 线上败局分析与双牌表研究 | 早期源码快照，截至 2026-12-13 19:44:38（北京时间） |

## 如何定位版本

- 本目录按工作区相对路径组织，包含研究代码、控制器、测试和[本地打包脚本](releases/validation/)。仓库根目录原有的同名模块保留在上次发布状态，供复核早期工作。
- [历史版本](../source-history/)按内容去重。`job` 收录运行快照，`server` 收录仅在服务器源码副本中找到的版本。文件名前缀与分片目录拼起来是公开内容 SHA-256 的前 16 位。历史失败样例 `local_child.py.txt` 保留原有语法错误，仅供审计。
- [源码清单](../manifests/code-20261213.json)中的 `files` 给出公开字节的哈希、大小、一个代表性来源和是否脱敏。`endpoint_code` 将各端点原有的代码相对路径映射到仓库文件。重复文件可以共用一个版本。
- 在仓库根目录运行 `python -B tools/verify_curated.py` 可核对清单内文件的字节数与 SHA-256。此操作不需要模型、服务器连接或比赛账号。

## 复现边界

这是用于版本审查的公开源码副本。部署路径、机器信息、会话标识和部分作业内嵌载荷已作替换。训练数据、权重、恢复点、服务配置、日志、私有对手均未随源码快照发布。历史控制器可能会写入数据或调用外部服务，请勿在生产环境直接运行。

比赛 SDK 需单独取得。[引擎改动](engine-edits.json)只记录项目自身的替换内容。各条编辑包含原文件的零基起始行、结束行（不含）和新行，按倒序应用。哈希以 UTF-8、LF 连接各行且不附加末尾换行计算。复用的公开 PPO 代码保留[原许可](agents/public/ppo/LICENSE)。
