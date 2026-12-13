from pathlib import Path
import hashlib,json,subprocess

ROOT=Path(__file__).resolve().parents[2]
BASE=Path(__file__).resolve().parent
REPO=BASE/'repository'
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def put(path,data):
 p=REPO/path;p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(data,encoding='utf-8',newline='\n')
def putj(path,data): put(path,json.dumps(data,ensure_ascii=False,indent=2)+'\n')
sources={}
def source(src,dst,body=None):
 p=ROOT/src
 if body is None:
  q=REPO/dst;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(p.read_bytes())
 else: put(dst,body)
 sources[src]={'source_sha256':sha(p),'source_bytes':p.stat().st_size,'public_path':dst,'public_sha256':sha(REPO/dst),'transformation':'byte-identical' if body is None else 'selected public projection; no raw replay or recovery payload'}

assert not (REPO/'research/autonomy/TR16-result.json').exists()
state=read(ROOT/'research/autonomy/state.json')['forward_phases']['TR16']
result=read(ROOT/'research/autonomy/TR16-result.json')
assert result['complete'] and result['endpoint_version']==107 and result['actual_lineage_unique_decisions']==839120
assert sha(ROOT/'research/autonomy/TR16-result.json')==state['result']['sha256']
source('research/autonomy/TR16-result.json','research/autonomy/TR16-result.json')
endpoint=read(ROOT/'research/autonomy/activations/TR16-volume-600000-20261102/v107-endpoint-evaluation-20261104/REGISTERED_ENDPOINT.json')
public_endpoint={k:endpoint[k] for k in ('version','source_run_id','actual_unique','new_unique','new_PPO_updates','pending_unoptimized','model_sha256')}
public_endpoint.update(training_stopped=True,original_additional_target=600000,original_target_complete=False,original_target_shortfall=168032,endpoint_selected_before_strength_evaluation=True,pending_included_in_effective_training_count=False,full_recovery_payload_published=False)
source('research/autonomy/activations/TR16-volume-600000-20261102/v107-endpoint-evaluation-20261104/REGISTERED_ENDPOINT.json','research/autonomy/TR16_REGISTERED_ENDPOINT.json',json.dumps(public_endpoint,ensure_ascii=False,indent=2)+'\n')

keys=('series_id','cell_id','candidate_seat','result','statuses','policy_invalid_count','internal_random_fallback_count')
for role,rid in result['evaluation_runs'].items():
 src=f'runs/{rid}/series.jsonl'
 rows=[json.loads(line) for line in (ROOT/src).read_text(encoding='utf-8').splitlines() if line.strip()]
 assert len(rows)=={'primary':1600,'development':800,'reliability':50}[role]
 assert all(x['statuses']==['DONE','DONE'] and x['error'] is None for x in rows)
 compact=''.join(json.dumps({k:x[k] for k in keys},ensure_ascii=False,separators=(',',':'))+'\n' for x in rows)
 source(src,f'evidence/TR16/{role}-outcomes.jsonl',compact)
 source(f'runs/{rid}/metrics.json',f'evidence/TR16/{role}-metrics.json')

stats=read(REPO/'configs/TR15/statistics.json');stats['parent_outcomes_phase']='TR15'
putj('configs/TR16/statistics.json',stats)
frozen=read(ROOT/'research/autonomy/TR16_EVALUATION_FROZEN.json')
public_protocol={'phase':'TR16','endpoint':public_endpoint,'parent':'TR15 v54 / 407152 effective unique decisions','primary_BO3_per_strategy':1600,'primary_seats_per_strategy':[800,800],'panel_BO3_per_opponent_per_strategy':100,'panel_seats_per_opponent':[50,50],'panel_opponents':list(result['development']['weights']),'panel_weights':result['development']['weights'],'new_reliability_BO3':50,'new_endpoint_BO3':2450,'parent_BO3_reused':2400,'bootstrap_samples':20000,'bootstrap_seed':2026103001,'bootstrap_method':'independent unpaired complete BO3; panel stratified by opponent','primary_gate':frozen['primary_gate'],'native_seed_not_exposed':True,'no_sample_extension':True,'final_pool_accessed':False,'execution_authorized_by_publication':False,'frozen_input_sha256':sha(ROOT/'research/autonomy/TR16_EVALUATION_FROZEN.json'),'opponent_identities':{c['cell_id']:c['reference'] for c in frozen['endpoint_development_cells']}}
source('research/autonomy/TR16_EVALUATION_FROZEN.json','research/autonomy/TR16_EVALUATION_PUBLIC.json',json.dumps(public_protocol,ensure_ascii=False,indent=2)+'\n')
analysis=(ROOT/'research/autonomy/TR16_ANALYSIS.md').read_text(encoding='utf-8')
analysis=analysis.replace('authorizations/TR16-v107-endpoint-evaluation-20261104.json','TR16_REGISTERED_ENDPOINT.json').replace('TR16_EVALUATION_FROZEN.json','TR16_EVALUATION_PUBLIC.json').replace('[先前失败原因及停止收据](TR16-final-summary.json)','[公开最终报告](../../docs/TR16_FINAL_REPORT.md)')
analysis+='\n本文件为原分析的公开链接适配副本；原始字节哈希见发布来源清单。评测封存时尚未进行后续另行授权的Kaggle试投；试投不改变本研究结论。\n'
source('research/autonomy/TR16_ANALYSIS.md','research/autonomy/TR16_ANALYSIS.md',analysis)
report='''# TR16 v107 终点评测与训练分析报告

评测完成时间：2026-11-04 16:25（北京时间）。正式结论：**inconclusive，主评测未达预设学习信号门槛，未晋级**。

## 终点登记

TR16 从 TR15 v54（累计407,152）接续，最终登记 **v107，累计839,120、本阶段新增431,968个有效唯一决策，53次完整PPO更新**。原新增600,000计划完成71.99%，尚缺168,032；不得记为原训练量目标完成。另保留4,174个未优化决策，不计入有效训练量，也未为本次评测追加优化。

用户在第8段启动失败且零新增科学更新后、查看终点评测前指定第7段完整验收状态，没有根据胜率挑选checkpoint。训练已停止，本次发布不授权续训。

TR16沿用TR15的最新冻结自身策略对手，完整PPO更新后刷新、整场BO3固定；相对TR15的预定科学变量为进一步训练量。该连续谱系不是多独立种子实验，不能证明自博弈方法普遍优于其他训练方案。

## 固定主对手与八对手面板

| 评测 | TR15父版 | TR16 v107 | 增益（百分点） | 增益95% CI（百分点） |
|---|---:|---:|---:|---|
| 固定公开PPO，各1600 BO3、席位800/800 | 60.6250% | 62.3125% | +1.6875 | [-1.7500, +5.1250] |
| 八对手等权面板，各800 BO3 | 68.8750% | 75.0000% | +6.1250 | [+2.1250, +10.1250] |

主评测997胜603负。预设成功门槛为增益至少5个百分点，且95% CI下界大于零，本次未通过。面板600胜200负，平均增益区间高于零，是该固定开发面板上的积极信号，但不能替代预注册主门槛或独立最终池。

| 对手 | TR15 | TR16 | 变化（百分点） |
|---|---:|---:|---:|
| Lucario | 93% | 92% | -1 |
| Alakazam | 92% | 99% | +7 |
| Archaludon | 96% | 98% | +2 |
| 公开PPO | 52% | 70% | +18 |
| TR01 PPO | 47% | 56% | +9 |
| TR02 PPO | 63% | 62% | -1 |
| TR03 PPO | 53% | 56% | +3 |
| TR09 | 55% | 67% | +12 |

每对手100个完整BO3、两席位各50。公开PPO与主评测是同一个固定对手，但使用另一批样本；其70%面板结果不能替代1600场主评测的62.3125%。各单元为未经多重比较校正的描述性结果，不宣称逐项显著。

## 可靠性与解释边界

新增2450个终点评测BO3（可靠性50、主评测1600、面板800）全部完成，错误、非法动作、内部随机回退和超时均为零。复用已冻结TR15父版2400个BO3，不补样。采用20,000次完整BO3非配对bootstrap，种子2026103001；native未暴露环境seed，不宣称逐局配对复现。

主对手与更早继承训练历史重叠，八对手包含四个本项目历史模型，均不能代表全部Kaggle对手。没有访问独立最终池、改变champion或据训练量自动晋级。机器可读结果中的submission_made=false记录评测封存时点；此后另行授权的Kaggle平台试投不改变科学结论。

## 故障与数据保留

第8段启动后同步归档入队缺少中间checkpoint安全点，可靠提交间隔907.79秒超过800秒而退出；该段没有新增对局或PPO更新。最终采用此前已验收v107，两个可靠恢复点和完整原件继续保留本地及服务器。CPU降核对延迟的独立影响未被隔离，不能单独归因于CPU核数。

## 精选复现材料

[机器可读结果](../research/autonomy/TR16-result.json) · [分析记录](../research/autonomy/TR16_ANALYSIS.md) · [终点登记](../research/autonomy/TR16_REGISTERED_ENDPOINT.json) · [公开评测协议](../research/autonomy/TR16_EVALUATION_PUBLIC.json) · [精简BO3结局](../evidence/TR16/) · [统计配置](../configs/TR16/statistics.json) · [来源及哈希](../manifests/tr16-publication.json)。

运行 `python -B tools/verify_tr16_results.py` 可重算主评测和八对手统计、置信区间、样本数与席位，仅需NumPy，不加载模型、不启动游戏或训练。完整训练数据、动作回放、权重、optimizer/RNG和恢复归档不上传GitHub。
'''
put('docs/TR16_FINAL_REPORT.md',report)
put('tools/verify_tr16_results.py','''"""Offline verification of TR16 compact BO3 outcomes; no training or model loading."""
import json
from verify_tr14_tr15_results import verify,read
if __name__ == '__main__':
    result=verify('TR16')
    endpoint=read('research/autonomy/TR16_REGISTERED_ENDPOINT.json')
    assert endpoint['version']==107 and endpoint['actual_unique']==839120
    assert endpoint['new_unique']==431968 and endpoint['pending_unoptimized']==4174
    assert endpoint['training_stopped'] and not endpoint['original_target_complete']
    print(json.dumps(result,ensure_ascii=False))
''')

p=REPO/'README.md';t=p.read_text(encoding='utf-8')
t=t.replace('**本次科学结果截止TR15完整终点（2026-11-02），于2026-11-04补齐上次GitHub同步后缺失的TR14、TR15材料。** TR16属于另行授权且仍在进行的阶段，本次不发布其未完成实验结论。','**最新科学结果为TR16 v107终点评测（2026-11-04）。训练已停止，不再续训。** 终点累计839,120、本阶段新增431,968个有效唯一决策、53次完整PPO更新；4,174个未优化决策保留但不计入训练量。原新增600,000目标未完成，缺168,032；该终点在评测前登记，没有按胜率选择。')
t=t.replace('**TR14、TR15均为证据不足（inconclusive），没有更新champion。**','**TR16主评测增益+1.6875个百分点，95% CI [-1.7500, +5.1250]，未达预设门槛，结论为inconclusive；八对手面板增益+6.1250个百分点，95% CI [+2.1250, +10.1250]，仅支持该开发面板上的改善。TR14、TR15同为inconclusive，没有更新champion。**')
line='| TR15 | 100,115 | 407,152 | 60.625% | +0.6250 [ −2.7500, +4.0000 ] | 68.875% |'
t=t.replace(line,line+'\n| TR16 v107 | 431,968 | 839,120 | 62.3125% | +1.6875 [ −1.7500, +5.1250 ] | 75.000% |')
t=t.replace('TR14和TR15各新增2450个终点评测BO3','TR14、TR15和TR16各新增2450个终点评测BO3')
t=t.replace('TR13–TR15是同一连续谱系，不是三个独立训练种子。全项目不同分支历史合计1,045,844个实际唯一优化决策/134次更新，当前TR15主线为407,152/54，不能把分支总量当作主模型训练量。','TR16继续沿用TR15冻结自身对手刷新机制，进一步增加训练量。TR13–TR16是同一连续谱系，不是多个独立训练种子。历史截至TR15的全分支汇总见旧报告；当前TR16主线为839,120个有效唯一决策/107次更新，不能把分支总量当作主模型训练量。')
t=t.replace('## 报告与下载\n','## 报告与下载\n\n- **[TR16 v107最终评测与分析报告](docs/TR16_FINAL_REPORT.md)** · [机器可读结果](research/autonomy/TR16-result.json) · [终点登记](research/autonomy/TR16_REGISTERED_ENDPOINT.json) · [精简结局](evidence/TR16/)。\n')
t=t.replace('[本次来源清单](manifests/tr14-tr15-publication.json)','[TR16来源清单](manifests/tr16-publication.json) · [TR14/TR15历史来源清单](manifests/tr14-tr15-publication.json)')
t=t.replace('python -B tools/verify_curated.py','python -B tools/verify_curated.py\npython -B tools/verify_tr16_results.py')
put('README.md',t)
p=REPO/'docs/RESULTS.md';t=p.read_text(encoding='utf-8').replace('最新：TR13完成且学习信号通过','历史TR13：完成且学习信号通过').replace('本次结果截止TR15；后续TR16另行进行中，没有在本仓库冒充已完成结论。','该历史增补截止TR15；TR16已完成登记终点评测，见下方最新结果。')
t+='\n\n## TR16 v107 登记终点评测完成\n\n新增431,968、累计839,120个有效唯一决策，53次完整PPO更新；4,174个pending未优化。原+600,000计划提前停止。主评测60.625%→62.3125%，增益+1.6875个百分点，95% CI [-1.75,+5.125]，inconclusive；面板68.875%→75%，增益+6.125个百分点，95% CI [+2.125,+10.125]。全部2450个新BO3有效，复用TR15父版2400场。训练停止，未晋级。[完整报告与全部对手结果](TR16_FINAL_REPORT.md)。\n'
put('docs/RESULTS.md',t)
for doc,extra in {
 'docs/REPRODUCE.md':'\n\n## TR16 v107统计复现\n\n运行 `python -B tools/verify_tr16_results.py` 重算TR16主比较及八对手面板的20,000次bootstrap，核验2450个新结局、席位和零错误。父版2400场复用 `evidence/TR15/`。终点登记和报告见[TR16最终报告](TR16_FINAL_REPORT.md)。只重算精选统计，不下载训练数据、不加载权重、不续训；完整数值重放仍需私有原件。\n',
 'docs/DATA.md':'\n\n2026-11-04新增TR16 v107的登记终点、评测协议公开投影、机器可读结果、分析报告与2450个精简BO3结局；父版复用TR15的2400场。完整训练数据、回放、模型和恢复归档继续保留本地及服务器，不上传GitHub、不恢复分包或重试、不续训。\n'
}.items():put(doc,(REPO/doc).read_text(encoding='utf-8')+extra)
scope=read(REPO/'manifests/publication-scope.json')
scope.update(science_snapshot_cutoff_utc=result['at'],latest_result_report='docs/TR16_FINAL_REPORT.md',statistics_verifier='tools/verify_tr16_results.py',TR16_science_results_published=True,TR16_final_evaluation_published=True,TR16_new_endpoint_BO3=2450,TR16_reused_parent_BO3=2400,TR16_training_stopped=True,TR16_original_volume_target_complete=False,TR16_pending_unoptimized=4174)
putj('manifests/publication-scope.json',scope)
putj('manifests/tr16-publication.json',{'schema':1,'publication_date':'2026-11-04','previous_commit':'c40e0db8def726ee9ce7b883711bcf94ab6bd1e1','scientific_cutoff_utc':result['at'],'result':'research/autonomy/TR16-result.json','report':'docs/TR16_FINAL_REPORT.md','source_files':sources,'new_endpoint_BO3':2450,'reused_parent_phase':'TR15','training_or_recovery_payloads_published':False,'training_started':False,'original_sources_modified':False})
manifest=[]
for p in sorted(REPO.rglob('*')):
 if not p.is_file() or '.git' in p.relative_to(REPO).parts or p==REPO/'manifests/curated-files.json':continue
 assert '__pycache__' not in p.parts
 manifest.append({'path':p.relative_to(REPO).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p)})
putj('manifests/curated-files.json',manifest)
(BASE/'PREPARED.json').write_text(json.dumps({'source_files':sources,'public_files':len(manifest)+1,'new_endpoint_BO3':2450},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'source_files':len(sources),'public_files':len(manifest)+1,'new_endpoint_BO3':2450}))
