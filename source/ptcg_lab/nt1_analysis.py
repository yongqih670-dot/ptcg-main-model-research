"""Frozen independent complete-BO3, opponent-and-seat stratified inference."""
from collections import Counter
from pathlib import Path
import numpy as np
from .io import read_json,read_series,atomic_json,sha256,utcnow

SCORES={'win':1.,'draw':.5,'loss':0.}

def descriptive_diagnostics(rows):
 strata={};reasons=Counter();deckout=Counter();rounds=Counter();max_call=0.;max_series_p99=0.
 for row in rows:
  seat=row['candidate_seat'];key=str(seat);counts=strata.setdefault(key,Counter());counts[row['result']]+=1
  max_call=max(max_call,row['policy_latency_max_seconds'][seat]);max_series_p99=max(max_series_p99,row['policy_latency_p99_seconds'][seat] or 0.)
  for game in row.get('games',[]):
   rounds[str(game['round'])]+=1;reasons[str(game.get('reason'))]+=1
   if game.get('reason')==2:deckout['candidate_lost' if game['winner']==1-seat else 'opponent_lost' if game['winner']==seat else 'draw']+=1
 return {'seat_WDL':{k:dict(v) for k,v in strata.items()},'terminal_game_reasons':dict(reasons),'round_counts':dict(rounds),
  'deck_out_game_outcomes':dict(deckout),'maximum_observed_candidate_call_seconds':max_call,
  'maximum_per_BO3_candidate_p99_seconds':max_series_p99,'p99_scope':'Maximum of per-BO3 p99 values; not a pooled per-call p99 estimate.'}

def training_health(root,phase,arm):
 from .ppo_accounting import update_decisions
 entry=phase['arms'][arm];source=Path(root)/'runs'/entry['latest_scientific_source'];path=source/'remote-results/training-updates.json'
 updates=read_json(path)[120:]
 if sum(update_decisions(row) for row in updates)!=entry['actual_new_unique']:raise ValueError('Final training curve effective coverage differs')
 curve=[]
 for row in updates:
  steps=row['steps'];positive=[step for step in steps if not step['skipped_for_kl']]
  metrics={}
  for name in ('policy_loss','value_loss','entropy','approx_kl','clip_fraction','grad_norm'):
   values=[step[name] for step in positive if name in step]
   metrics[name]={'mean':float(np.mean(values)),'min':float(np.min(values)),'max':float(np.max(values))} if values else None
  curve.append({'version':row['version'],'sampled_input_decisions':row['decisions'],'new_first_epoch_effective_unique':update_decisions(row),
   'complete_games':row['terminal_rounds'],'complete_BO3':len(row['series_ids']),'positive_optimizer_steps':len(positive),'KL_skipped_steps':len(steps)-len(positive),'metrics':metrics})
 return {'source':{'path':path.relative_to(root).as_posix(),'sha256':sha256(path)},'curve':curve,'strength_claim':False}

def comparison(left,right,rng,samples=20000):
 """Bootstrap empirical BO3 scores per frozen stratum using multinomials."""
 if set(left)!=set(right) or not left:raise ValueError('Comparison strata differ')
 point=0.;draws=np.zeros(samples,np.float64)
 for key in sorted(left):
  a=np.asarray(left[key],dtype=np.float64);b=np.asarray(right[key],dtype=np.float64)
  if not len(a) or not len(b) or not np.isin(a,[0.,.5,1.]).all() or not np.isin(b,[0.,.5,1.]).all():raise ValueError('Invalid complete BO3 scores')
  point+=(a.mean()-b.mean())/len(left)
  def resample(values):
   counts=np.asarray([(values==value).sum() for value in (0.,.5,1.)]);prob=counts/len(values)
   result=rng.multinomial(len(values),prob,size=samples)
   return (result[:,2]+.5*result[:,1])/len(values)
  draws+=(resample(a)-resample(b))/len(left)
 return {'point_delta':float(point),'ci95':np.quantile(draws,[.025,.975]).tolist(),'strata':len(left),
  'bootstrap_samples':samples,'unit':'complete_BO3','method':'independent_empirical_resampling_stratified_by_opponent_and_seat'}

def finish(root,evaluations):
 root=Path(root);state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
 if state.get('active_job') or not all(phase['arms'][a].get('training_finished') for a in ('D0','D1')):raise ValueError('Both endpoints and all jobs must be sealed')
 if sha256(root/phase['protocol']['path'])!=phase['protocol']['sha256']:raise ValueError('Frozen NT1 protocol changed')
 protocol=read_json(root/phase['protocol']['path']);cells={c['cell_id']:c for c in protocol['cells']}
 observed={};row_refs={};all_rows=[];diagnostics={};replays={};failure_review=[]
 for key,run_id in evaluations.items():
  run=root/'runs'/run_id;config=read_json(run/'config.json');rows=read_series(run/'series.jsonl')
  if config.get('forward_phase')!='NT1' or not read_json(run/'metrics.json').get('complete'):raise ValueError('Only complete new NT1 evaluation rows allowed')
  if len(rows)!=config['series_count'] or len({r['series_id'] for r in rows})!=len(rows):raise ValueError('Incomplete or duplicate evaluation')
  for row in rows:
   from .nt1_evaluate import policy_seeds,series_config
   seed_config=series_config(config,row['series_id'])
   if row.get('policy_seeds')!=policy_seeds(seed_config,row['series_id']) or row.get('cell_series_index')!=seed_config['_NT1_cell_series_index']:
    raise ValueError('Frozen evaluation cell/seat policy seeds differ')
   cell=cells[row['cell_id']]
   if cell['role']!=config['NT1_eval_role'] or cell['purpose']!=config['NT1_eval_purpose']:raise ValueError('Frozen cell purpose/role differs')
   if row['statuses']!=['DONE','DONE'] or row['result'] not in SCORES or row.get('error') or row['policy_invalid_count'] or row.get('internal_random_fallback_count'):
    raise ValueError('Algorithm error, invalid action, fallback or incomplete BO3 invalidates fixed evaluation')
   identity=row['identities'][row['candidate_seat']]
   if identity.get('model_sha256')!=config['candidate']['model_sha256']:raise ValueError('Observed endpoint model identity differs')
   observed.setdefault(row['cell_id'],[]).append(row);all_rows.append(row)
  row_refs[key]={'run_id':run_id,'rows':{'path':(run/'series.jsonl').relative_to(root).as_posix(),'sha256':sha256(run/'series.jsonl')},
   'config':{'path':(run/'config.json').relative_to(root).as_posix(),'sha256':sha256(run/'config.json')}}
  diagnostics[key]=descriptive_diagnostics(rows)
  from .nt1_evaluate import keep_replay,series_config
  for row in sorted(rows,key=lambda value:value['series_id']):
   if keep_replay(series_config(config,row['series_id']),row):
    replay=run/f"episode-{row['series_id']:05d}.json.gz"
    if not replay.exists():raise ValueError('Frozen regular/anomaly replay missing')
    replay_ref={'path':replay.relative_to(root).as_posix(),'sha256':sha256(replay)};replays[replay_ref['path']]=replay_ref
    if row['result']=='loss' and sum(item['role']==config['NT1_eval_role'] for item in failure_review)<20:
     failure_review.append({'role':config['NT1_eval_role'],'cell':row['cell_id'],'seat':row['candidate_seat'],'games':row.get('games',[]),'replay':replay_ref})
 if set(observed)!=set(cells) or len(all_rows)!=24150:raise ValueError('Exactly all24150 frozen BO3 required')
 if len(replays)!=930:raise ValueError('Exactly930 planned normal BO3 replays required for an error-free fixed evaluation')
 groups={};cell_means={};reliability={}
 for cell_id,cell in cells.items():
  rows=observed[cell_id]
  if len(rows)!=cell['series_count'] or Counter(r['candidate_seat'] for r in rows)!=Counter({0:cell['seat_counts'][0],1:cell['seat_counts'][1]}):
   raise ValueError('Frozen per-cell sample size/seat balance differs')
  role=cell['role'];purpose=cell['purpose'];opponent=cell['reference']['id']
  cell_means[cell_id]=float(np.mean([SCORES[r['result']] for r in rows]))
  if purpose=='reliability':reliability[role]={'complete_BO3':50,'errors':0,'invalid_actions':0,'fallbacks':0}
  else:
   for seat in (0,1):groups.setdefault((role,purpose),{})[(opponent,seat)]=[SCORES[r['result']] for r in rows if r['candidate_seat']==seat]
 rng=np.random.default_rng(protocol['bootstrap']['seed']);comparisons={}
 sequence=[('D1-D0-panel','D1','D0','primary_panel'),('D0-C-panel','D0','C','primary_panel'),('D1-C-panel','D1','C','primary_panel'),
  ('D0-C-auxiliary','D0','C','auxiliary_ppo'),('D1-C-auxiliary','D1','C','auxiliary_ppo'),('D1-D0-auxiliary','D1','D0','auxiliary_ppo')]
 for name,left,right,purpose in sequence:comparisons[name]=comparison(groups[(left,purpose)],groups[(right,purpose)],rng)
 primary=comparisons['D1-D0-panel'];delta=primary['point_delta'];lo,hi=primary['ci95']
 winner='D1' if delta>=.05 and lo>0 else 'D0' if delta<=-.05 and hi<0 else None
 guards={}
 for role in ('D0','D1'):
  panel=comparisons[f'{role}-C-panel'];aux=comparisons[f'{role}-C-auxiliary']
  guards[role]=panel['point_delta']>=0 and panel['ci95'][0]>-.03 and aux['point_delta']>=0 and aux['ci95'][0]>-.03
 classification=(winner+'_wins_eligible') if winner and guards[winner] else 'winner_fails_adoption_guard' if winner else 'inconclusive'
 if all(comparisons[f'{role}-C-panel']['point_delta']<0 for role in ('D0','D1')):classification='both_regress_keep_C'
 recommended=winner if winner and guards[winner] else 'C'
 means={role:{purpose:float(np.mean([np.mean(values) for values in groups[(role,purpose)].values()]))
  for purpose in ('primary_panel','auxiliary_ppo')} for role in ('C','D0','D1')}
 used=state['budget_used'];base=phase['baseline_budget_used']
 result={'at':utcnow(),'phase':'NT1','complete':True,'classification':classification,'endpoints':phase['endpoints'],
  'actual_new_effective_unique':{a:phase['arms'][a]['actual_new_unique'] for a in ('D0','D1')},
  'lineage_per_arm_not_added_together':True,'means':means,'comparisons':comparisons,'primary_scheme_winner':winner,
  'adoption_guards':guards,'recommended_endpoint':recommended,'reliability':reliability,'cell_scores':cell_means,
  'evaluation_total_new_complete_BO3':24150,'old_strength_rows_reused':0,'evaluation_evidence':row_refs,
  'descriptive_diagnostics':diagnostics,'training_health':{arm:training_health(root,phase,arm) for arm in ('D0','D1')},
  'normal_full_BO3_replays':len(replays),'replay_inventory':list(replays.values()),'failure_replay_review_set':failure_review,
  'budget_used_stage':{'GPU_job_hours':used['gpu_job_wall_hours']-base['gpu_job_wall_hours'],
   'CPU_job_hours':used['cpu_job_wall_hours']-base['cpu_job_wall_hours']},
  'budget_amendments':phase['budget_amendments'],'all_failed_attempts_and_costs_retained':True,
  'limitations':['One training seed per arm; BO3 bootstrap does not measure across-training-seed variation.',
   'Independent native episodes; engine seed unavailable, no paired reproducibility claim.',
   'Both arms inherit the same trained B model and Adam; only public tactical values and validity masks differ at equal capacity.',
   'Development opponents include policies related to inherited training; final pool was never accessed.'],
  'scientific_training_stopped':True,'champion_changed':False,'submission_made':False,'full_data_uploaded':False}
 path=root/'research/autonomy/NT1_RESULTS.json';atomic_json(path,result)
 decision={'at':utcnow(),'classification':classification,'primary_winner':winner,'adoption_guards':guards,
  'recommended_endpoint':recommended,'default_research_scheme':recommended,
  'champion_unchanged':True,'new_training_or_submission_authorized':False,'result':{'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}}
 atomic_json(root/'research/autonomy/NT1_STAGE_DECISION.json',decision)
 lines=['# NT1 动态伤害与击倒信息：固定训练量对照','',f'结论：{classification}。建议终点：{recommended}；未自动更新 champion 或提交比赛。','',
  f"八对手等权主指标：C {means['C']['primary_panel']:.3%}，D0 {means['D0']['primary_panel']:.3%}，D1 {means['D1']['primary_panel']:.3%}。",
  f'D1−D0 差值 {delta:+.3%}，95% CI [{lo:+.3%}, {hi:+.3%}]；预先门槛为至少5个百分点且区间不跨0。','',
  '三个策略各完成全新的50场可靠性、3200场八对手面板、4800场辅助PPO，共24150完整BO3；旧强度数据未混入。',
  'Bootstrap 按对手和席位分层、按策略独立抽样完整BO3，20000次，种子2026110902；没有追加样本或择优checkpoint。','',
  '相对C的采用守门要求面板和辅助PPO点估计均不下降、95% CI下界均高于−3个百分点；这是预先接受的不确定性容限，并非证明完全不退步。','',
  'D0/D1各自的实际新增有效唯一决策：'+', '.join(f"{a} {phase['arms'][a]['actual_new_unique']:,}" for a in ('D0','D1'))+'。两个分支的谱系累计量不相加。','',
  '两组完整继承同一TR17-B父版与Adam，并采用相同新增容量、完整小局BPTT、最新冻结自身对手。只改变战术数值与mask。单训练种子的对照不能推断跨训练种子的普遍收益；native不暴露环境seed，不宣称配对复现。',
  '完整训练与恢复数据继续只保存在本地和服务器。科学训练已停止，没有进入最终池或额外续训。','',
  '[完整结果](NT1_RESULTS.json) · [阶段决定](NT1_STAGE_DECISION.json)']
 (root/'research/autonomy/NT1_ANALYSIS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
 phase.update(status='complete',completed_at=utcnow(),classification=classification,no_further_training=True,
  result={'path':path.relative_to(root).as_posix(),'sha256':sha256(path)},scientific_training_admitted=False)
 state.update(status='completed_requested_stage',current_phase='NT1_complete_training_stopped',updated_at=utcnow(),
  next_action='NT1 fixed A/B stage complete; retain data, no additional science, publication or submission.')
 atomic_json(root/'research/autonomy/state.json',state)
 return result
