from pathlib import Path
import json,hashlib,shutil
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[2]
OLD=ROOT/'releases/github_sync_20261028/curated-repository';OUT=BASE/'public-update'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if not OUT.exists():shutil.copytree(OLD,OUT,ignore=shutil.ignore_patterns('.git','__pycache__','*.pyc'))
changed=set();sources={}
def write(name,value):
 p=OUT/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value,encoding='utf-8');changed.add(name)
def put(name,value):write(name,json.dumps(value,ensure_ascii=False,indent=2)+'\n')
result=read(ROOT/'research/autonomy/TR13-result.json')
assert result['complete'] and result['actual_additional_unique_decisions']==100022
put('research/autonomy/TR13-result.json',result)
sources['research/autonomy/TR13-result.json']=sha(ROOT/'research/autonomy/TR13-result.json')
fields=['series_id','cell_id','candidate_seat','result','statuses','policy_invalid_count','internal_random_fallback_count']
for role,count in [('reliability',50),('primary',1600),('development',800)]:
 rid=result['evaluation_runs'][role];p=ROOT/'runs'/rid/'series.jsonl';sources[f'runs/{rid}/series.jsonl']=sha(p)
 rows=[json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
 assert len(rows)==count and len({r['series_id'] for r in rows})==count
 assert all(r['statuses']==['DONE','DONE'] and not r['error'] and not r['policy_invalid_count'] and not r['internal_random_fallback_count'] for r in rows)
 # Preserve original record order: bootstrap is deterministic for this ordering.
 write(f'evidence/TR13/{role}-outcomes.jsonl',''.join(json.dumps({k:r[k] for k in fields},separators=(',',':'))+'\n' for r in rows))
 put(f'evidence/TR13/{role}-metrics.json',read(ROOT/'runs'/rid/'metrics.json'))
 cfg=read(ROOT/'runs'/rid/'config.json')
 put(f'configs/TR13/{role}.json',{'reference_only':True,'execution_authorized':False,'source_config_sha256':sha(ROOT/'runs'/rid/'config.json'),'series_count':count,'policy_seed':cfg['policy_seed'],'bootstrap_seed':2026103001,'bootstrap_samples':20000,'cells':[{'cell_id':c['cell_id'],'series_count':c['series_count'],'reference_id':c['reference']['id'],'candidate_model_sha256':c['candidate']['model_sha256']} for c in cfg['matchups']]})
frozen=read(ROOT/'research/autonomy/TR13_EVALUATION_FROZEN.json')
for role,ref in [('primary','primary_reference'),('development','development_reference')]:
 p=ROOT/frozen[ref]['rows']['path'];assert sha(p)==frozen[ref]['rows']['sha256']
 rows=[json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
 rows=[r for r in rows if r['cell_id'].startswith('endpoint-vs-')]
 write(f'evidence/TR13/parent-{role}-outcomes.jsonl',''.join(json.dumps({k:r[k] for k in fields},separators=(',',':'))+'\n' for r in rows))
 sources[frozen[ref]['rows']['path']]=sha(p)
put('configs/TR13/statistics.json',{'bootstrap_seed':2026103001,'bootstrap_samples':20000,'primary_samples_per_strategy':1600,'development_samples_per_cell':100,'opponent_cells':[c['cell_id'] for c in frozen['endpoint_development_cells']],'weights':'equal 1/8','method':'independent unpaired complete BO3, development stratified by opponent','execution_authorized':False})
report='''# TR13 最终训练与评测报告

2026-10-31（北京时间）完成；固定终点 version28，父版为 TR12 version15。结论：**improved_learning_signal**，通过预先冻结的学习信号门槛，尚未完成独立最终池或研究晋级。

新增有效唯一决策 **100,022**，累计 **206,957**，13 次新增 PPO 更新；完整更新越过目标22条。新增量包含继承 pending 首 epoch 成功覆盖6,807条与新增采样成功覆盖93,215条。重复 epoch、未优化数据及未提交部分更新不重复计数。终点训练已停止。

| 评测 | 父版 | 终点 | 增益（百分点） | 增益95% CI（百分点） |
|---|---:|---:|---:|---:|
| 固定 PPO，各1600 BO3、席位800/800 |54.6875%|60.5000%|+5.8125|[+2.3750,+9.3125]|
| 8对手面板，各800 BO3、每对手100 |67.1250%|72.2500%|+5.1250|[+1.1250,+9.1250]|

主门槛为点估计至少+5个百分点且95% CI下界大于0，两项均通过。CI下界小于5个百分点，因此不宣称真实提升至少5个百分点已被统计确认。采用20,000次完整BO3非配对bootstrap，固定种子2026103001；开发面板按对手分层、等权汇总。

| 对手 | 父版胜率 | 终点胜率 |
|---|---:|---:|
| Lucario |90%|91%|
| Alakazam |95%|96%|
| Archaludon |95%|96%|
| PPO |54%|61%|
| TR01 |51%|58%|
| TR02 |60%|68%|
| TR03 |43%|54%|
| TR09 |49%|54%|

8项点估计全部上升，收益主要集中在PPO与历史模型；每项仅100场且未校正多重比较，不逐项宣称显著提升。主对手与训练对手重叠，开发面板不是独立最终池；native引擎未暴露seed，不宣称配对复现。单条训练轨迹不能证明继续增加训练量必然产生同等收益。

新增50场可靠性、1600场主评测、800场开发面板，共2450场完整BO3均无错误、超时、非法动作或内部随机回退。复用父版2400场原始结局，不额外扩样、不择优checkpoint。两个可靠恢复点与完整原字节归档已验收；末段最长可靠提交间隔778.865秒，在前向800秒约束内。历史失败与费用保留，不回写旧600秒事实。

训练曾因官方动作计时路径和本地控制连接退出而中断，均从已提交完整状态恢复。控制器最初退出的外部触发原因仍未证实；本报告不宣称长期无人值守可靠性已完全解决。

用户随后单独授权一次Kaggle平台试提交。平台试提交与研究晋级分开记录；champion仍保持H002。历史科学结果中的submission_made=false表示该结果封存时未提交。后续状态见[平台提交记录](TR13_KAGGLE_TRIAL.md)。

[机器可读结果](../research/autonomy/TR13-result.json) · [精简评测结局](../evidence/TR13/) · [统计配置](../configs/TR13/statistics.json)

运行 `python -B tools/verify_tr13_results.py` 可离线重算主要统计，需要NumPy，不加载模型、不启动对局或训练。只公开胜平负、席位及有效性字段；完整训练、动作回放、模型权重与恢复归档不上传GitHub，原件保留本地与服务器。
'''
write('docs/TR13_FINAL_REPORT.md',report)
write('docs/TR13_KAGGLE_TRIAL.md','# TR13 Kaggle 平台试提交\n\n2026-10-31 用户明确授权一次 version28 平台试提交。部署验收及上传正在准备，当前尚无成功提交收据。该授权不代表独立最终池或第二训练种子门槛已满足，不改变 champion。\n')
readme=(OLD/'README.md').read_text(encoding='utf-8')
readme=readme.replace('本次于 2026-10-29 同步 TR12 最终评测与分析。','最新于 2026-10-31 同步 TR13 最终结果，保留 TR12 历史报告。')
start=readme.index('**TR12');end=readme.index('## 报告与下载')
readme=readme[:start]+'''**TR13 已完成：version15 → version28，新增100,022条有效唯一决策，学习信号门槛通过。训练已停止；独立最终池尚未验证，champion仍为H002。**

| 项目 | TR13 最终结果 |
|---|---|
| 训练量 | 新增100,022条 / 13次更新；累计206,957条；完整更新越过目标22条 |
| 固定对手，各1600 BO3 | 54.6875% → **60.50%**；+5.8125个百分点，95% CI [+2.375,+9.3125] |
| 8对手面板，各800 BO3 | 67.125% → **72.25%**；+5.125个百分点，95% CI [+1.125,+9.125] |
| 可靠性 | 全部2450场终点评测无错误、超时、非法动作或内部随机回退 |

主对手与训练对手重叠，开发面板不是最终池；不能据此宣称泛化达标。用户另行授权的一次平台试提交见[提交状态](docs/TR13_KAGGLE_TRIAL.md)，不等同研究晋级。TR12历史结论仍为证据不足。

'''+readme[end:]
readme=readme.replace('## 报告与下载\n','## 报告与下载\n\n- **[TR13 最终报告](docs/TR13_FINAL_REPORT.md)**、[机器可读结果](research/autonomy/TR13-result.json)、[精简结局](evidence/TR13/)与[统计重算工具](tools/verify_tr13_results.py)。\n')
readme=readme.replace('python -B tools/verify_tr12_results.py','python -B tools/verify_tr12_results.py\npython -B tools/verify_tr13_results.py').replace('第二条命令需要','统计重算命令需要')
write('README.md',readme)
for path,text in [('docs/RESULTS.md','最新：TR13完成且学习信号通过；详见[TR13最终报告](TR13_FINAL_REPORT.md)。'),('docs/REPRODUCE.md','TR13离线统计重算：`python -B tools/verify_tr13_results.py`。依赖NumPy，输入仅公开精简BO3结局。'),('docs/DATA.md','2026-10-31增补TR13报告、统计配置和2450场终点评测及2400场父版精简结局；无训练数据、动作回放、模型或恢复载荷。')]:
 write(path,(OLD/path).read_text(encoding='utf-8')+'\n\n'+text+'\n')
scope=read(OLD/'manifests/publication-scope.json');scope.update(updated_at='2026-10-31',science_snapshot_cutoff_utc=result['at'],TR13_final_evaluation_published=True,TR13_training_stopped=True,latest_result_report='docs/TR13_FINAL_REPORT.md',statistics_verifier='tools/verify_tr13_results.py',TR13_new_endpoint_BO3=2450,TR13_reused_parent_BO3=2400)
put('manifests/publication-scope.json',scope)
put('manifests/tr13-final-publication.json',{'source_sha256':sources,'scope':'Compact evaluation outcomes and reports only; no observations, actions, replay, training data, weights or recovery payloads','base_code_snapshot_unchanged':True,'scientific_result_sealed_at':result['at']})
write('tools/verify_tr13_results.py', (BASE/'verify_tr13_results.py').read_text(encoding='utf-8'))
manifest_names={r['path'] for r in read(OLD/'manifests/curated-files.json')}|changed
manifest_names.discard('manifests/curated-files.json')
put('manifests/curated-files.json',[{'path':n,'bytes':(OUT/n).stat().st_size,'sha256':sha(OUT/n)} for n in sorted(manifest_names)])
put_local={'expected_parent':'db4708b4f84ac68791f80c6d6343727ea3064746','base_tree':'6b516365ede8f3774d61d4eda6d8d896b3aa2e29','changed_paths':sorted(changed)}
(BASE/'public-prepared.json').write_text(json.dumps(put_local,indent=2),encoding='utf-8')
print(json.dumps({'changed_files':len(changed),'public_bytes':sum((OUT/p).stat().st_size for p in changed)}))
