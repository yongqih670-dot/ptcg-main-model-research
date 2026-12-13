from pathlib import Path
import json,hashlib,shutil,re,ast,sys,time
sys.stdout.reconfigure(encoding='utf-8')
BASE=Path(__file__).resolve().parent;SRC=BASE/'repository';DEST=BASE/'curated-repository';ROOT=BASE.parents[1]
assert (BASE/'FULL_DATA_UPLOAD_CANCELLED.json').exists()
assert not DEST.exists() or not any(DEST.iterdir()), 'Never overwrite a prepared curated checkout'
DEST.mkdir(exist_ok=True)
selected=set()
for top in ['ptcg_lab','agents','tests']:
    selected.update(p.relative_to(SRC).as_posix() for p in (SRC/top).rglob('*') if p.is_file())
for top in ['configs/training','configs/data']:
    selected.update(p.relative_to(SRC).as_posix() for p in (SRC/top).rglob('*.json'))
for p in (SRC/'configs/evaluation').glob('*.json'):
    if re.match(r'(?:h\d|tr\d|bo3_smoke|ppo_smoke|public_rules_smoke)',p.name):selected.add(p.relative_to(SRC).as_posix())
selected.update(['configs/TR12/segment-001.json','configs/TR12/segment-002.json'])
scripts=['run_experiment.py','analyze_panel.py','audit_decks.py','audit_environment.py','audit_replay_pilot.py','check_public_ppo.py','export_card_catalog.py','export_catboost_agent.py','export_rl_agent.py','export_transformer_agent.py','freeze_opponent_pool.py','freeze_verified_baseline.py','materialize_hybrid_model.py','package_rl_agent.py','plot_ppo_learning.py','prepare_final_evaluation.py','prepare_learning_evaluations.py','prepare_ppo_evaluation.py','prepare_public_ppo.py','prepare_public_rules.py','summarize_ppo_training.py','summarize_replays.py','validate_confirmation.py','validate_ppo_resume.py','analyze_TR11_diagnostic.py','report_TR12_phase_timing.py']
selected.update('scripts/'+s for s in scripts)
selected.update(p.relative_to(SRC).as_posix() for p in (SRC/'research/opponents').glob('*.json'))
selected.update(p.relative_to(SRC).as_posix() for p in (SRC/'research/autonomy').glob('TR??-result.json'))
selected.update(p.relative_to(SRC).as_posix() for p in (SRC/'research/autonomy').glob('H???_design.md'))
selected.update('research/autonomy/'+x for x in ['CURRENT_VOLUME.json','CYCLE_REPORT_2026-10-23.md','plateau_review_2026-10-23.md','experiment.template.json'])
selected.update('research/autonomy/preregistrations/TR%02d.json'%i for i in range(13))
selected.add('research/autonomy/activations/TR12-volume-320768-20261028/TR12_PROTOCOL.json')
selected.update('research/environment/'+x for x in ['manifest.json','official-dockerfile-source.txt','server-cabt-version-comparison.json','kaggle-published-resource-limits.json'])
selected.update('research/public_sources/'+x for x in ['audit.md','deck-audit.json','extraction-manifest.json'])
selected.update(p.relative_to(SRC).as_posix() for p in (SRC/'research/public_sources/ppo/original').glob('*') if p.is_file())
selected.update(['research/framework_optimization/README.md','research/framework_optimization/PLAN_20261028.md'])
for folder in ['source','tests','benchmarks','reports']:
    selected.update(p.relative_to(SRC).as_posix() for p in (SRC/'research/framework_optimization'/folder).rglob('*') if p.is_file() and p.suffix in {'.py','.json','.md','.txt'})
selected.update(['docs/RESULTS.md'])
for p in (SRC/'evidence/runs').rglob('*.json'):
    if p.name in {'metrics.json','confirmation.json','basic-learning-analysis.json','failure-review.json'} and any(w in p.parent.name for w in ['h002','tr11','tr12']):selected.add(p.relative_to(SRC).as_posix())
assert all((SRC/p).is_file() for p in selected), [p for p in selected if not (SRC/p).is_file()]
assert all(not re.search(r'(?:/episode-\d+\.json$|/checkpoint-commits/|\.pt$|\.gz$|\.zip$|\.tar$)',p) for p in selected)
for rel in sorted(selected):
    src=SRC/rel;dst=DEST/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
lock='research/environment/requirements-cabt.lock';(DEST/lock).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/lock,DEST/lock)
policy=DEST/'configs/reproduction/policy.reference.json';policy.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(SRC/'research/autonomy/policy.json',policy)
def write(rel,text):
    p=DEST/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text.strip()+'\n',encoding='utf-8')
write('README.md','''# PTCG 精选研究材料

公开仓库保留训练与评测源码、冻结配置、实验结果、依赖版本、来源许可和必要复现说明。2026-10-29 按所有者要求停止完整训练数据与恢复归档的上传及重试，并删除原数据 Release 的全部附件。

**不提供完整训练数据、原始对局回放、模型权重、optimizer/RNG/checkpoint 或恢复归档下载。** 原始数据继续保留在所有者本地及服务器；本次整理不修改训练作业。源码和科学结果采用 2026-10-28 的固定快照，历史运行描述不是实时状态。

当前科学结论：TR11 证据不足，TR12 尚无最终结论；champion / release anchor 仍为 H002。训练量、工程恢复或局部微基准均不能代替独立强度证据。

## 下载与阅读

- [下载精选源码 ZIP](https://github.com/yongqih670-dot/ptcg-main-model-research/archive/refs/heads/main.zip)；也可使用 `git clone https://github.com/yongqih670-dot/ptcg-main-model-research.git`。
- [复现说明](docs/REPRODUCE.md)：环境、配置、研究流程及复现边界。
- [实验结果](docs/RESULTS.md)：真实结论、统计门槛和局限。
- [材料范围](docs/DATA.md)：保留与未公开材料、旧下载入口撤回情况。
- [来源与许可](docs/THIRD_PARTY.md)：第三方代码、牌组、卡表的来源。
- [清理收据](manifests/publication-scope.json)及[文件哈希清单](manifests/curated-files.json)。

`ptcg_lab/` 保留生产模块；`scripts/` 保留通用研究、导出、统计与验收入口；`configs/` 保留训练/评测参数；`agents/` 保留适配代码、牌组、版本规格和来源；`tests/` 保留相应测试源码。`research/framework_optimization/` 为未部署的工程候选，不能视为 TR12 已使用的优化。

原完整数据下载命令和分包链接已撤回；不要使用旧的 `snapshot-20261028` 数据下载说明。本仓库没有活动训练票据，历史配置和预算记录不构成在其他机器启动训练的授权。
''')
write('docs/DATA.md','''# 公开材料范围

2026-10-29 起，仅发布精选代码、配置、统计结果及复现材料。完整训练数据和恢复归档的上传已取消，自动重试已禁用；原 GitHub Release 的数据分包及未完成附件已删除。

## 保留

- 训练、采样、评测、完整状态恢复和无损归档的实现代码及测试源码。
- 固定对手、牌组、PPO 参数、种子、协议、模型与输入哈希；它们是来源与配置记录，不是数据载荷。
- H002 确认结果、TR00–TR11 结论、TR11 的统计分析及失败回顾、TR12 固定协议和已有阶段摘要。
- CPU 依赖锁定文件、环境版本、第三方来源与原有许可。

## 未公开

原始回放、训练轨迹、数据分包、模型权重、完整 checkpoint、optimizer、全部 RNG、league/cursor/pending 恢复状态、环境缓存及 wheels 均不随本精选版本下载。最终受保护评测池也未读取或发布。

这些材料的本地及服务器原件继续保留；完整归档索引、哈希和恢复证据仍由所有者持有。本次只撤回 GitHub 公开材料，不释放原始文件。

## 下载和验证

使用仓库主页的 Code → Download ZIP，或[下载当前精选源码](https://github.com/yongqih670-dot/ptcg-main-model-research/archive/refs/heads/main.zip)。解压后运行：

```powershell
python tools/verify_curated.py
```

该命令仅核对精选文件的大小和 SHA-256，不下载任何训练数据，不加载模型，也不发起训练。旧完整数据 Release 已撤回，不再提供分包下载链接或恢复命令。

历史报告中的原始路径与 SHA-256 作为来源证据保留，部分指向未公开材料；脱敏副本的实际哈希以 `manifests/curated-files.json` 为准。统计结果可查阅，完整数值重放需要所有者保留的原始输入，不能宣称本公开子集独立实现了端到端实验复现。
''')
write('docs/REPRODUCE.md','''# 复现说明

本仓库可用于审阅实现、参数、研究方法和已记录结果。完整训练数据、推理权重及恢复状态未公开，因此不能仅凭本仓库恢复原训练进程或逐字节重放全部实验。已公布的模型/数据哈希用于校验合法取得的对应输入。

## 环境与检查

原环境使用 Python 3.12。CPU 依赖版本记录在 `research/environment/requirements-cabt.lock`；CUDA 运行时须按对应服务器版本另行准备。原平台引擎、公开上游权重和其他第三方资料需按其来源与许可自行取得，不能以 Windows 原生依赖替代 Linux 依赖。

```powershell
py -3.12 -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install --no-deps -r research/environment/requirements-cabt.lock
.\\.venv\\Scripts\\python.exe tools/verify_curated.py
```

依赖文件是历史环境锁定记录，不保证未来各平台仍有完全相同的 wheel。测试源码位于 `tests/`；涉及模型、原 run 或服务器的集成验收需要未公开输入，不能将缺失数据造成的跳过当成验收通过。

## 研究流程与输入

1. 以 `scripts/run_experiment.py` 为统一运行入口，在自己的授权资源中建立独立 policy/state/预算；参考 `configs/reproduction/policy.reference.json`，不要直接复用历史运行票据。
2. `configs/training/`、`configs/evaluation/`、`research/opponents/` 和 `research/autonomy/preregistrations/` 保留科学配置与预登记。服务器、账户、私钥路径和绝对路径均使用模板占位符，需要自行填写并重新执行身份、路径、容量和硬时限门禁。
3. 原训练由服务器完成 BO3 采样及 PPO，本机负责控制、完整归档、独立评测和部署验收。actor 只使用合法可见 observation；按完整 BO3 划分、评测和 bootstrap。
4. 精确续训必须由所有者持有的完整 actor/critic/optimizer、全部 RNG、league、cursor、pending 及两个可靠恢复点组成。本仓库不含这些恢复载荷，不授权从更早父状态替代正更新后的续训。
5. 完整归档须逐文件核对原始字节和压缩字节 SHA-256、解压验证，完整 ACK 且无恢复引用后才可释放原件。相关实现保留，但此次发布未执行任何原件释放。

## 结果及边界

TR11 未通过预注册提升门槛，TR12 没有最终结果。固定 TR12 终点评测协议见 `research/autonomy/activations/TR12-volume-320768-20261028/TR12_PROTOCOL.json`；native 引擎未暴露 seed，不宣称配对复现。不能追加样本、修改对手权重或选择中间 checkpoint 来改变结论。

历史统计摘要位于 `evidence/runs/`，结论在 `docs/RESULTS.md`。这只包含选定的统计报告，没有原始对局、训练轨迹或隐藏真值。完整输入由所有者本地及服务器保留，未提供公开下载。
''')
write('docs/THIRD_PARTY.md','''# 来源与许可

本精选仓库未添加统一开源许可证，也未对第三方内容重新授权。

- Dipam Chakraborty / Team Unown Gradiant PPO 的原有 MIT LICENSE 和来源说明保留在 `agents/public/ppo/`、`agents/frozen/ppo-zero-anchor/` 与 `research/public_sources/ppo/original/`。模型权重不随本版本提供。
- Lucario、Alakazam、Archaludon 规则实现的作者、Notebook 来源及修改说明见 `research/public_sources/audit.md`、`extraction-manifest.json` 和各 agent 的 provenance；不要据此推断统一的再许可。
- Kaggle 官方资料、卡表和引擎依赖保留原始来源及适用条款；平台二进制、环境缓存和 wheels 未复制到本精选仓库。
- 本项目原始对局、训练数据和恢复状态留存于所有者本地及服务器，GitHub 上对应完整数据附件已撤回。
- 最终受保护评测池内容未读取或发布。
''')
p=DEST/'docs/RESULTS.md';text=p.read_text(encoding='utf-8');text=text.replace('# 实验结论与当前主线','# 实验结论与历史主线\n\n本页为 2026-10-28 固定科学结果快照；2026-10-29 仅缩减公开材料范围。历史运行描述不能作为实时进程状态。原始训练数据、权重与恢复归档未公开。');text=text.replace('最新资源状态见快照 `evidence/live-cutoff.json`。','历史运行状态不构成本仓库的实时承诺。');p.write_text(text,encoding='utf-8')
write('.gitignore','''__pycache__/
*.pyc
.venv/
downloads/
objects/
runs/
!evidence/runs/
*.pt
*.pth
*.gz
*.tar
*.zip
*.bundle
''')
write('tools/verify_curated.py','''"""Verify the curated public files without downloading or loading training data."""
from pathlib import Path
import json,hashlib
root=Path(__file__).resolve().parents[1]
rows=json.loads((root/'manifests/curated-files.json').read_text(encoding='utf-8'))
total=0
for row in rows:
    p=(root/row['path']).resolve()
    if root not in p.parents or not p.is_file():raise SystemExit('Missing/unsafe path: '+row['path'])
    data=p.read_bytes()
    if len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise SystemExit('Hash mismatch: '+row['path'])
    total+=len(data)
print(json.dumps({'verified_files':len(rows),'verified_bytes':total,'training_data_downloaded':False}))
''')
removed=json.loads((BASE/'remote-dataset-removal-receipt.local.json').read_text(encoding='utf-8'))
scope={'schema':1,'publication':'curated_code_configs_results_and_reproduction_materials','repository':'https://github.com/yongqih670-dot/ptcg-main-model-research','visibility':'public','updated_at':'2026-10-29','science_snapshot_cutoff_utc':'2026-10-28T13:58:27.203631+00:00','full_training_data_upload_cancelled':True,'full_recovery_archive_upload_cancelled':True,'automatic_upload_retries_disabled':True,'removed_release_asset_count':removed['removed_count'],'remaining_release_assets':removed['remaining_assets'],'removed_release_id':426803614,'raw_data_or_model_payloads_in_curated_tree':False,'original_local_and_server_data_deleted':False,'training_processes_stopped_by_cleanup':False,'public_history_replaced_by_curated_snapshot':True,'original_full_publication_checkout_preserved_locally':True,'source_file_hash_manifest':'manifests/curated-files.json','reproduction_limit':'Original training data, weights and full recovery state remain private; exact end-to-end numerical replay is not available from this public subset alone.'}
write('manifests/publication-scope.json',json.dumps(scope,ensure_ascii=False,indent=2))
rows=[];syntax=0
for p in sorted(DEST.rglob('*')):
    if not p.is_file():continue
    data=p.read_bytes()
    if p.suffix=='.py':ast.parse(data,filename=str(p));syntax+=1
    rows.append({'path':p.relative_to(DEST).as_posix(),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
write('manifests/curated-files.json',json.dumps(rows,ensure_ascii=False,indent=2))
proof={'created_unix':time.time(),'files':len(rows)+1,'bytes':sum(r['bytes'] for r in rows)+(DEST/'manifests/curated-files.json').stat().st_size,'python_syntax_checked':syntax,'selected_source_files':len(selected),'original_publication_checkout_unchanged':True,'original_training_data_unchanged':True,'selected_paths':[r['path'] for r in rows]}
(BASE/'curated-build.local.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in proof.items() if k!='selected_paths'},indent=2))
