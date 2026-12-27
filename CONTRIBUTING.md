# 公开仓库维护指南

## 版本边界与开发入口

本仓库以 `3abe914f31212c43d6f0d9010090424171c77ca9` 的 6,778 个清单条目为历史基线。根目录 README 也在清单内。更新首页请编辑 [.github/README.md](.github/README.md)。原始清单的 SHA-256 固定在 [对照工具](governance/public_sync.py) 中。保留所有历史字节，禁止通过重生成旧清单消除差异。

- **新开发只进 [src/ptcg_lab](src/ptcg_lab/)**。从 `src` 工作目录用 `python -B -m ptcg_lab.<模块>` 导入经审阅的模块。开发包先查这里，再从 [12 月 13 日公开快照](source/README.md) 读取未修改模块。要改已有模块时先逐文件评审，按原名在开发包新增覆盖实现。修改子包时也要明确其导入边界。不要执行历史训练控制器。
- 根目录 [ptcg_lab](ptcg_lab/) 为早期兼容包，供历史脚本和统计复算导入。根目录直接启动 Python 会选它。两份快照有 148 个同路径文件，116 个一致，32 个不同。12 月版另有 337 个文件，早期版独有一份 metadata.json。禁止混拷或把根包加入开发包搜索路径。
- [source-history](source-history/) 保存按内容去重的旧版，映射见 [源码索引](manifests/code-20261213.json)。公开源码截至 DM6 早期，含脱敏替换。实际 TR15 代码另见 [冻结目录](research/training_snapshots/TR15/README.md)。报告日期与代码版本分别核对。

## 独立工作区与比对

只在研究目录之外的新克隆操作。先 `git fetch origin --tags`，用 `git status --short` 确认干净。用 `git rev-parse HEAD origin/main` 和 `git diff --stat origin/main...HEAD` 核对版本。若要比较特定远端版本，先在独立目录检出该版本，确保其中已有对照工具。

```sh
git worktree add --detach ../public-review origin/main
cd ../public-review
python -B governance/public_sync.py
python -B governance/public_sync.py --local "<研究根目录>"
```

默认只读，列出快照差异和开发入口相对本地同名文件的 SHA-256，缺失为 null。只比较公开包路径，不扫描未公开新增项。输出供本机复核，不上传。先确认字节差异来自版本、脱敏或换行转换，再逐处决定保留、独立实现或有选择地引入。

1. 明确发布许可并人工审核完整内容。只允许小型 UTF-8 Python 单文件。禁止秘密、个人路径、私有策略、未结案实验、权重、原始回放、训练数据及恢复状态。禁止通配、链接、批量同步或将本地差异报告放入提交。
2. 单独评审 [白名单](governance/sync.json) 中的精确文件名与获准 SHA-256。目前仅示例性批准两个已经公开的工具文件的原字节。变动后必须重新审查。仅在任务工作区执行 `python -B governance/public_sync.py --local "<研究根目录>" --copy volume_statistics.py`。只新建一个开发文件，拒绝覆盖，不会暂存或推送。默认无需复制相同实现。
3. 只用 `git add -- <逐个列出的文件>`。先执行 `git diff --cached --check` 和 `git diff --cached`，核对暂存区与工作树一致，再执行下方全套校验。扫描器只识别常见特征，不能判断源码公开权。用 `git log -p origin/main..HEAD` 复查每个提交，禁止把敏感字节留在中间提交。

## 实验登记与复核

[索引](experiments/README.md) 只收录已结案、允许公开的结果。每个 ID 在 [登记表](experiments/registry.json) 有一条记录。新阶段在尾部追加。前 12 条的规范化 JSON 已用 SHA-256 固定。修订要提供原证据、原因与独立提交，明确评审指纹变化。

- `models` 与 `parents` 按名称或分支列出所选权重的 SHA-256。未把提交包、恢复点或牌表哈希当作权重。OP1 登记陪练，KD1 的基线未变。DM8 仅列两个提名终点，种子只覆盖列出的训练运行。
- `code_sha256` 只标识列出的组件或清单，`config_sha256` 对应所核实的阶段协议（TR16 评测协议、OP1 BC 协议）。`receipt_sha256` 为本地结案凭据指纹。evidence_commit 记录可核实的历史公开证据提交，首次公开的摘要尚无历史提交。runtime_commit 缺失表示完整运行代码提交未知。不得把公开仓库提交当作训练提交。环境字段只记录已核实部分，依赖版本等未列项均未知。空对象或 null 表示无已核实的公开值。种子不代表原生引擎可复现。
- `evidence` 和 `evidence_sha256` 绑定公开报告、结果或手工摘录。TR16 的结局可独立复算。DM1–7 核对原发布报告，DM8、DM9、OP1、KD1 仅核对精选摘要、数值一致性和结案指纹，原件仍私有。DM8 的 129,200 场包括 100,800 正式、20,400 基线与 8,000 确认。OP1 的 1,200 场仅指校准。KD1 是 384 场抽样的配对局面模拟，区间跨零，不能当作胜率提升。
- 新条目需明确样本单位、数据范围、对手、种子、门槛判定和限制。增加对应摘要与一致性断言，运行 `python -B governance/registry.py --write-index`。以证据支持结论，禁止按完成数推断晋级。

在隔离的 Python 3.12 环境运行，与 CI 对齐。此依赖仅用于离线复算。无需比赛 SDK、训练数据或账号。

```sh
python -m pip install --only-binary=:all: --no-deps numpy==2.2.6
python -B governance/check.py
```

校验包括清单与新增路径、v3 与 TR15 快照、TR12–16 结局和 bootstrap、登记索引、兼容导入、同步拒绝与计数测试。不要关闭 Python 断言。CI 只需读取仓库，所有目标为 main 或 develop 的 PR 都需运行，不按路径跳过。必需检查名为 `public-evidence`，更名时先保留旧检查并验证新检查，再调整规则。

## 增量复核与维护节奏

### 每次结案

1. 在隔离克隆先核对 develop 和原件。确认结案、许可、模型和口径，区分前测、筛选、确认和工程验收。只提交脱敏摘要、必要的指纹和独立测试。同步登记表、索引、展示首页、进展与更新记录。新编号须通过登记和路径检查。按既有模式固定新增记录的规范化摘要，保留前批指纹。
2. 运行 `python -B governance/preview.py "<研究根目录>"`。工具只读比较 ptcg_lab、scripts、tests 下的 Python 文件与冻结 source/。按原始字节和区分大小写的相对路径计算 SHA-256，列出新增、差异、缺失与风险标记。结果含本地文件名，仅供本地对照。未标记也须检查权属和完整内容。旧 public_sync.py 仍适合只查已发布包。复制白名单 sync.json 仅用于它的显式单文件新建操作。
3. 对 src 下手工实现、governance 下测试以及其他可变文件逐个核对暂存内容。测试入口放在 governance/test_*.py 并接入 check.py。用 `git show :相对路径` 复核内容，用 `python -B -c "import hashlib,subprocess,sys; print(hashlib.sha256(subprocess.check_output(['git','show',':'+sys.argv[1]])).hexdigest())" 相对路径` 取得暂存字节摘要。逐项审查后手工更新 [发布白名单](governance/reviewed.json)。禁止从工作树自动批准。白名单自身只做结构检查、扫描和暂存一致性检查，须单独复核它的 diff。
4. core 组为必需路径。evidence、modules、variants 三组对应本轮三个独立 PR 的新增路径，每组允许尚未合入或完整出现。共享文件的多值仅对应经验证的组合版本和分支原提交。集成后在下一次维护 PR 收紧为当前单值和必需路径。新文件默认加入 core。不得为通过检查保留未经审查的历史值。中间提交也须经过检查。
5. 完整暂存后运行 `python -B governance/check.py`。逐个复核提交和差异，再执行 `python -B governance/review.py --base <基线完整提交> --head <分支完整提交>`。该命令使用当前检出的审阅表，包含所有进入分支的提交。CI 使用 PR 合并预览树或推送终点的清单。任何历史提交出现未审内容都要停止发布，另开干净分支重做。若已暴露凭据，先撤销并通报维护者，普通回退无法清除历史。

### 每周只读核查

人工 fetch 后核对远端基线、未合并 PR、必需检查和清单。重复上述三目录预览，按路径指纹与本机增量表对照。服务器只能在另获准的范围内只读核验提交、工作树原始哈希、忽略文件及变体关联。把已存在的版本链接回历史位置。未经核实的差异暂缓。没有自动上传、定时任务或远程执行入口。

### 里程碑与撤销

按下方发布步骤核对集成 SHA、样本数、来源和公开清单。核查全部 PR 检查和回退目标，维护者确认后再发布。撤销时同时审查源码、测试、登记、索引和白名单的对应变更。保留历史结案记录，必要时追加勘误。每次回退仍须通过原统计校验和 public-evidence。

## 分支、发布与回退

`main` 存放通过验证的版本，`develop` 集成已审阅工作。首次治理 PR 直接进入 main。合并后以普通快进或同步 PR 将 main 带回 develop。若已分叉则审查差异后走 PR，不重置分支。每个任务从最新 develop 创建独立分支和工作树，按需选用 `model/`、`opponent/`、`tactics/`、`experiment/` 或 `chore/`。

```sh
git fetch origin
git worktree add -b experiment/example ../public-example origin/develop
cd ../public-example
git push -u origin experiment/example
```

任务以 PR 进入 develop，集成版本以 PR 进入 main。紧急修复从 main 建独立分支并回同步。维护者核对范围、检查和冲突后决定合并。禁止强推、覆盖旧分支或移动标签。历史分支 `codex/history-zone-gru` 相对基线主线落后 7 个提交、独有 2 个提交，涉及 15 个文件，仍独立保存。

1. 发布前在干净工作树复核 main 的实际合并 SHA、检查结果和完整差异。给已获发布确认的提交打带注释标签，如 `git tag -a v1.0.0 <合并SHA> -m "Verified public archive"`，仅推该新标签 `git push origin refs/tags/v1.0.0`。已有 milestone 和 submission 标签保留语义。
2. 发布说明列明提交、清单哈希、登记范围、可复算项、已知缺失及上一版本。仅发布审核过的 Git 内容，禁止附加私有产物。
3. 回退用新工作树从 origin/main 创建修复分支，对普通提交用 `git revert <SHA>`，对合并提交先确认主线父节点再用 `git revert -m 1 <SHA>`。保留必需工作流并重新走 PR 和检查，随后同步 develop。若需撤销检查本身，先由管理员验证替代检查并更新绑定，避免锁死 main。用新补丁标签记录回退。
