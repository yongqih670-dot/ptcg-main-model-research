"""One finite CPU evaluation of the directly registered v107 endpoint."""
from pathlib import Path
import copy,json,os,sys,time,subprocess
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import execute_TR16 as e
from TR16_finite_executor import update_continuation
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow
BASE=e.DEST;DEST=BASE/'v107-endpoint-evaluation-20261104'
RESTART=(DEST/'CONTROLLER_RESTARTED_002.json').exists()

def run_evaluation(cfg,label):
 """Reuse an allocated config only when no experiment raw was created."""
 e.verify_sources();before=e.idle_state();prior=list(before['forward_phases']['TR16']['evaluation_run_ids'])
 path=BASE/'configs'/(label+'.json')
 normalized=dict(cfg,project_path=str(ROOT),forward_phase='TR16',TR16_authorization=e.AUTH,
  workers=cfg['workers'],maximum_attempts=1)
 if path.exists():assert read_json(path)==normalized
 else:path=e.register_config(cfg,label)
 e.publish('launching_v107_CPU_evaluation',label=label,configuration=e.reference(path))
 log=BASE/'executor-logs'/(label+('-launch002.log' if RESTART else '.log'))
 command=[sys.executable,'-B','-X','utf8',str(ROOT/'scripts/run_experiment.py'),'--config',str(path),
  '--label',label,'--wall-seconds','21600','--hypothesis','TR16 registered v107 frozen endpoint evaluation only','--research']
 with log.open('xb') as stream:
  result=subprocess.run(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,env=dict(os.environ,PYTHONUTF8='1'))
 current=read_json(ROOT/'research/autonomy/state.json');registered=current['forward_phases']['TR16']['evaluation_run_ids']
 if len(registered)!=len(prior)+1:raise RuntimeError('Evaluation runner failed before raw allocation; preserve launcher log '+str(log))
 rid=registered[-1];run=ROOT/'runs'/rid;assert read_json(run/'config.json')==normalized
 attempts=read_json(run/'attempts.json');e.ATTEMPT_GROSS_SECONDS+=sum(x['seconds'] for x in attempts)
 assert len(attempts)==1
 if result.returncode or attempts[0]['status']!='completed':raise RuntimeError('Actual evaluation failed; no automatic raw/attempt retry: '+rid)
 e.idle_state();return rid,read_json(run/'metrics.json')

def finalize(proof,results):
 from ptcg_lab.tr16_analysis import finish
 finish(ROOT,proof,results)  # Reuse the original frozen complete-BO3 statistics.
 path=ROOT/'research/autonomy/TR16-result.json';v=read_json(path)
 v.update(endpoint_version=107,registered_endpoint_actual_unique=839120,
  registered_endpoint_stage_unique=431968,endpoint_selection='Direct user-registered v107 after zero-science raw008 startup failure; no strength-based selection',
  target_overshoot=0,original_training_target=1007152,original_training_target_complete=False,
  original_training_target_shortfall=168032,training_stopped_by_user=True,
  endpoint_authority=read_json(DEST/'REGISTERED_ENDPOINT.json')['authority'])
 v['limitations'].append('The user stopped training at +431968 instead of original+600000 before any v107 endpoint evaluation; this estimates the registered earlier endpoint only.')
 atomic_json(path,v)
 primary=v['primary'];panel=v['development']
 report=ROOT/'research/autonomy/TR16_ANALYSIS.md'
 report.write_text(
  '# TR16 v107 终点评测\n\n'
  f"终点登记：**TR16 v107，累计839,120、本阶段新增431,968**；53次完整PPO更新。用户在第8段零科学更新启动失败后指定该终点，未按胜率选择checkpoint。原+600,000计划提前结束，尚缺168,032，不记为原训练量计划完成。4,174个未优化pending保留。\n\n"
  f"结论：**{v['classification']}**。固定对手主评测：TR15父版得分率 {primary['parent_score']:.4%}，v107得分率 {primary['endpoint_score']:.4%}，差值 {primary['gain']:+.4%}，95% CI [{primary['ci95'][0]:+.4%}, {primary['ci95'][1]:+.4%}]。预定至少+5个百分点且95%CI下界>0的学习信号门槛{'通过' if primary['learning_signal_passed'] else '未通过'}。双方各1,600完整BO3、席位800/800；20,000次非配对完整BO3 bootstrap。\n\n"
  f"八对手面板：TR15父版 {panel['parent_score']:.4%}，v107 {panel['endpoint_score']:.4%}，差值 {panel['gain']:+.4%}，95% CI [{panel['ci95'][0]:+.4%}, {panel['ci95'][1]:+.4%}]。每对手100完整BO3、席位50/50，八对手等权；多对比仅作描述。50场可靠性BO3均完成，无错误、非法动作或内部随机回退。\n\n"
  '本次新增2,450场完整BO3，复用已冻结并通过完整哈希核验的2,400场TR15父版BO3；沿用相同对手、种子、席位、权重、样本量及门槛，没有追加样本。TR16与TR15均使用最新冻结自身策略，每次完整PPO更新后刷新。主评测对手与更早继承训练历史重叠，因此不能据此宣称泛化提升；native环境未暴露seed，不宣称配对复现。没有访问最终池、自动晋级或提交。\n\n'
  '科学训练保持停止。两可靠恢复点、模型/优化器/RNG、4,174个pending及完整原字节哈希归档继续保留本地和服务器。\n\n'
  '[详细结果](TR16-result.json) · [终点登记与授权](authorizations/TR16-v107-endpoint-evaluation-20261104.json) · [冻结评测输入](TR16_EVALUATION_FROZEN.json) · [先前失败原因及停止收据](TR16-final-summary.json)\n',encoding='utf-8')
 s=read_json(ROOT/'research/autonomy/state.json');p=s['forward_phases']['TR16']
 p.update(no_further_training=True,no_further_experiments=True,endpoint_evaluation_only=False,
  original_training_target_complete=False,training_stopped_by_user=True,closure_complete=True,
  endpoint_evaluation_complete=True,completed_at=utcnow(),result=e.reference(path),
  analysis_report=e.reference(report),stop_diagnosis_summary=p.get('final_summary'),
  registered_endpoint_actual_unique=839120,registered_endpoint_stage_unique=431968)
 summary=ROOT/'research/autonomy/TR16-v107-evaluation-summary.json'
 atomic_json(summary,{'at':utcnow(),'complete':True,'version':107,'actual_unique':839120,'new_unique':431968,
  'PPO_updates':53,'classification':v['classification'],'endpoint_authority':v['endpoint_authority'],
  'result':e.reference(path),'analysis':e.reference(report),'evaluation_runs':results,
  'new_endpoint_BO3':2450,'parent_BO3_reused':2400,'scientific_training_stopped':True,
  'original_training_target_complete':False,'all_full_training_and_recovery_data_retained_local_server_only':True})
 p['final_summary']=e.reference(summary)
 s.update(status='completed_requested_stage',current_phase='TR16_v107_endpoint_evaluation_complete',updated_at=utcnow(),
  next_action='Registered TR16 v107/839120/+431968 frozen endpoint evaluation complete; training stays stopped; no further experiment, promotion or submission authorized.')
 atomic_json(ROOT/'research/autonomy/state.json',s);update_continuation(s)
 cpath=ROOT/'research/autonomy/latest-continuation.json';c=read_json(cpath)
 c.update(TR16_final_summary=p['final_summary'],TR16_analysis_report=p['analysis_report'],observed_active_stage='endpoint_evaluation_complete',
  active_job_identity=None,active_exec_session_id=None,active_cost_not_finalized=False)
 atomic_json(cpath,c)
 ledger_path=ROOT/'research/autonomy/CURRENT_VOLUME.json';ledger=read_json(ledger_path)
 ledger['TR16_user_final_endpoint'].update(no_further_training_or_evaluation=True,
  endpoint_evaluation_status='completed_frozen_protocol',endpoint_evaluation_result=p['result'])
 atomic_json(ledger_path,ledger)
 e.publish('v107_endpoint_evaluation_complete',version=107,actual_unique=839120,new_unique=431968,
  classification=v['classification'],result=p['result'],evaluation_runs=results)

def main():
 s=e.idle_state();p=s['forward_phases']['TR16'];assert p['endpoint_evaluation_only'] and p['no_further_training']
 assert not p['evaluation_run_ids'] and len(p['training_run_ids'])==8 and p['actual_unique']==839120
 endpoint=read_json(DEST/'REGISTERED_ENDPOINT.json');spec=read_json(DEST/'ENDPOINT_SPEC.json')
 assert sha256(ROOT/spec['path']/'model.pt')==endpoint['model_sha256']
 e.EXECUTOR_MANIFEST_SHA=sha256(BASE/'executor-source-manifest.json');e.verify_sources()
 lock=BASE/'executor.lock'
 with lock.open('x',encoding='utf-8') as stream:json.dump({'pid':os.getpid(),'created':psutil.Process().create_time(),'at':utcnow(),'scope':'TR16_v107_evaluation_only'},stream)
 began=read_json(DEST/('CONTROLLER_RESTARTED_002.json' if RESTART else 'PREPARATION_STARTED.json'))['monotonic'];results={}
 try:
  frozen=read_json(ROOT/'research/autonomy/TR16_EVALUATION_FROZEN.json')
  common={'job_kind':'evaluation','hypothesis_id':'TR16','budget_hypothesis_id':'TR16','engineering_only':False,
   'save_all_replays':True,'stop_on_internal_fallback':True,'policy_seed':frozen['policy_seed'],
   'bootstrap_samples':20000,'bootstrap_seed':frozen['bootstrap_seed'],'no_posthoc_extension':True,
   'native_environment_seed_not_exposed':True,'endpoint_selection':'direct user-registered v107/839120 endpoint',
   'evaluation_protocol':p['evaluation_protocol'],'endpoint_evaluation_authority':endpoint['authority'],
   'registered_endpoint':e.reference(DEST/'REGISTERED_ENDPOINT.json')}
  primary=copy.deepcopy(frozen['endpoint_primary_cell']);primary['candidate']=spec
  for label,count,cells in [('reliability',50,[dict(primary,cell_id='reliability-vs-ppo',series_count=50)]),
   ('primary',1600,[primary]),('development',800,[dict(cell,candidate=spec) for cell in frozen['endpoint_development_cells']])]:
   e.verify_sources();current=e.idle_state();phase=current['forward_phases']['TR16']
   assert phase['no_further_training'] and phase['endpoint_evaluation_only'] and phase['endpoint_evaluation_authority']==endpoint['authority']
   assert sha256(ROOT/spec['path']/'model.pt')==endpoint['model_sha256']
   workers=min(5,os.cpu_count() or 1,max(1,int(psutil.virtual_memory().available//(2*2**30))))
   cfg=dict(common,series_count=count,matchups=cells,evaluation_stage='TR16_v107_'+label,workers=workers)
   rid,metrics=run_evaluation(cfg,'tr16-v107-'+label)
   rows=read_series(ROOT/'runs'/rid/'series.jsonl')
   assert metrics.get('complete') and len(rows)==count
   assert all(row['statuses']==['DONE','DONE'] and row['error'] is None and not row['policy_invalid_count']
    and not row['internal_random_fallback_count'] for row in rows)
   results[label]=rid;atomic_json(DEST/'EVALUATION_RUNS.json',results)
   update_continuation(e.idle_state());e.publish('v107_evaluation_batch_complete',batch=label,BO3=count,run_id=rid)
  proof=read_json(ROOT/p['latest_full_state_audit']['path']);finalize(proof,results)
 except BaseException as error:
  e.publish('v107_evaluation_needs_attention',error=type(error).__name__+': '+str(error),no_blind_retry=True,results=results);raise
 finally:
  current=read_json(ROOT/'research/autonomy/state.json');overhead=max(0,time.monotonic()-began-e.ATTEMPT_GROSS_SECONDS)
  path=DEST/('CPU_PREPARATION_CONTROLLER_ANALYSIS_ACCOUNTING-002.json' if RESTART else 'CPU_PREPARATION_CONTROLLER_ANALYSIS_ACCOUNTING.json');assert not path.exists()
  charged=not (current.get('active_job') or current.get('active_run_id'))
  atomic_json(path,{'at':utcnow(),'CPU_job_seconds':overhead,'charged':charged,
   'method':'Entire preparation/controller/analysis wall interval minus all controlled CPU attempt gross intervals, no waiting exemption',
   'includes_preparation_diagnostic_failure':True,'new_engineering_raw':False})
  if charged:
   current['budget_used']['cpu_job_wall_hours']+=overhead/3600
   current['forward_phases']['TR16'].setdefault('endpoint_evaluation_coordinator_CPU_history',[]).append(e.reference(path))
   current['forward_phases']['TR16']['endpoint_evaluation_coordinator_CPU']=e.reference(path)
   atomic_json(ROOT/'research/autonomy/state.json',current);update_continuation(current)
  if lock.exists() and read_json(lock).get('pid')==os.getpid():lock.unlink()

if __name__=='__main__':
 with (DEST/('finite-controller-002.log' if RESTART else 'finite-controller.log')).open('x',encoding='utf-8',buffering=1) as stream:
  sys.stdout=stream;sys.stderr=stream;main()
