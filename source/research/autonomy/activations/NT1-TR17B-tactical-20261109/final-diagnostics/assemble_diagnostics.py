"""Report-only aggregation of the fixed NT1 outputs; never plays or optimizes."""
from collections import Counter,defaultdict
from pathlib import Path
import gzip,importlib.util,json,math,sys,time

ROOT=Path(__file__).resolve().parents[5]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,sha256,atomic_json,utcnow
from ptcg_lab.replay_data import extract_episode
from ptcg_lab.nt1_evaluate import keep_replay,series_config

FOLDER=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('nt1_replay_diagnostics_core',FOLDER/'replay_diagnostics_core.py')
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)

def file_ref(path):
 return {'path':Path(path).relative_to(ROOT).as_posix(),'sha256':sha256(path)}

def public_loss_review(path,seat,group):
 """Actual public choices and terminal reasons, without policy counterfactuals."""
 episode=json.loads(gzip.decompress(Path(path).read_bytes()))
 records,metadata=extract_episode(episode,group)
 if metadata['invalid_actions']:raise ValueError('Saved loss replay actions do not align')
 rounds=defaultdict(list)
 for record in records:
  if record['seat']!=seat:continue
  obs=record['observation'];cur=obs['current'];me=cur['players'][seat];enemy=cur['players'][1-seat]
  chosen=[obs['select']['option'][i] for i in record['action']]
  def active(player):
   return [{key:item.get(key) for key in ('id','serial','hp','energy') if key in item} for item in player['active'] if item]
  rounds[cur['round']].append({'decision_id':record['decision_id'],'turn':cur['turn'],
   'selected_public_options':chosen,'own_remaining_prizes':len(me['prize']),
   'opponent_remaining_prizes':len(enemy['prize']),'own_public_deck_count':me['deckCount'],
   'own_public_active':active(me),'opponent_public_active':active(enemy)})
 return {'actor_alignment_validated':True,'physical_candidate_seat':seat,
  'last_twelve_saved_candidate_choices_per_game':{str(k):v[-12:] for k,v in sorted(rounds.items())},
  'interpretation':'Observed public actions only; no claim that an unchosen action was better, and no hidden-state counterfactual.'}

def add_counter(target,source):
 for key,value in source.items():target[key]+=value

def aggregate(root=ROOT):
 began=time.monotonic();root=Path(root)
 initial=root/'research/autonomy/NT1_RESULTS.json';result=read_json(initial)
 state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('All original jobs must first be sealed')
 if not result['complete'] or result['evaluation_total_new_complete_BO3']!=24150:raise ValueError('Fixed evaluation incomplete')
 if not all(phase['arms'][arm].get('training_finished') for arm in ('D0','D1')):raise ValueError('Training endpoints not sealed')
 frozen_implementation=read_json(FOLDER/'IMPLEMENTATION_PRE_EVALUATION_RECEIPT.json')
 for key in ('method','core'):
  reference=frozen_implementation[key]
  if sha256(root/reference['path'])!=reference['sha256']:raise ValueError('Pre-evaluation public diagnostic method/core changed')
 method=read_json(FOLDER/'DIAGNOSTIC_METHOD_FROZEN.json')
 if sha256(root/method['protocol']['path'])!=method['protocol']['sha256']:raise ValueError('Frozen protocol changed')
 protocol=read_json(root/method['protocol']['path']);cells={c['cell_id']:c for c in protocol['cells']}
 factory=core.tracker_factory(root);all_count=0;row_groups={};replay_groups={};inventory={};failure=[]
 replay_rows=[];expected_replay_paths=set()
 requested_failure_reviews={item['replay']['path']:item for item in result['failure_replay_review_set']}
 for group,evidence in sorted(result['evaluation_evidence'].items()):
  run=root/'runs'/evidence['run_id'];config=read_json(run/'config.json');rows=read_series(run/'series.jsonl')
  if sha256(root/evidence['rows']['path'])!=evidence['rows']['sha256'] or sha256(root/evidence['config']['path'])!=evidence['config']['sha256']:
   raise ValueError('Original fixed result/config bytes differ')
  for row in sorted(rows,key=lambda row:row['series_id']):
   role=config['NT1_eval_role'];purpose=config['NT1_eval_purpose'];cell=cells[row['cell_id']];seat=row['candidate_seat']
   key=f"{role}|{purpose}|{cell['reference']['id']}|seat{seat}"
   if row['result'] not in ('win','draw','loss') or row['statuses']!=['DONE','DONE']:raise ValueError('Anomaly needs separate explicit review')
   all_count+=1
   counts=row_groups.setdefault(key,{'complete_BO3':0,'WDL':Counter(),'official_game_reasons':Counter(),
    'terminal_remaining_prize_pairs':Counter(),'first_player_physical_seat':Counter(),'candidate_started_games':0,
    'games':0,'deck_out_game_outcomes':Counter(),'candidate_policy_calls':0,'candidate_policy_seconds':0.,
    'maximum_candidate_call_seconds':0.,'maximum_per_BO3_candidate_p99_seconds':0.})
   counts['complete_BO3']+=1;counts['WDL'][row['result']]+=1
   calls=sum(row['seat_round_calls'][seat].values());seconds=sum(row['policy_round_seconds'][seat].values())
   counts['candidate_policy_calls']+=calls;counts['candidate_policy_seconds']+=seconds
   counts['maximum_candidate_call_seconds']=max(counts['maximum_candidate_call_seconds'],row['policy_latency_max_seconds'][seat])
   counts['maximum_per_BO3_candidate_p99_seconds']=max(counts['maximum_per_BO3_candidate_p99_seconds'],row['policy_latency_p99_seconds'][seat] or 0.)
   for game in row.get('games',[]):
    counts['games']+=1;counts['official_game_reasons'][str(game.get('reason'))]+=1
    counts['first_player_physical_seat'][str(game.get('first_player'))]+=1
    counts['candidate_started_games']+=int(game.get('first_player')==seat)
    prizes=game.get('remaining_prizes')
    if prizes is not None:counts['terminal_remaining_prize_pairs'][f'{prizes[seat]}:{prizes[1-seat]}']+=1
    if game.get('reason')==2:counts['deck_out_game_outcomes']['candidate_lost' if game['winner']==1-seat else 'opponent_lost' if game['winner']==seat else 'draw']+=1
   if not keep_replay(series_config(config,row['series_id']),row):continue
   path=run/f"episode-{row['series_id']:05d}.json.gz";ref=file_ref(path);expected_replay_paths.add(ref['path'])
   declared={item['path']:item['sha256'] for item in result['replay_inventory']}
   if declared.get(ref['path'])!=ref['sha256']:raise ValueError('Predetermined replay hash changed or inventory omitted it')
   data=core.analyze_replay(path,seat,group,factory)
   replay_rows.append({'group':key,'series_id':row['series_id'],'replay':ref,**data})
   totals=replay_groups.setdefault(key,{'BO3':0,'candidate_actor_decisions':0,'coverage':Counter(),
    'selected_attack_coverage':Counter(),'draw_to_empty_descriptive':Counter(),'resolved_damage_records':0,
    'unresolved_damage_records':0,'integer_damage_mismatches':0,'sum_absolute_integer_damage_error':0,
    'maximum_absolute_integer_damage_error':None,'KO_false_positive':0,'KO_false_negative':0,
    'turns_with_direct_precise_legal_KO':0,'turns_selecting_direct_precise_legal_KO':0,
    'turns_with_immediate_prize_win':0,'turns_selecting_immediate_prize_win':0})
   totals['BO3']+=1;totals['candidate_actor_decisions']+=data['candidate_actor_decisions']
   for name in ('coverage','selected_attack_coverage','draw_to_empty_descriptive'):add_counter(totals[name],data[name])
   damage=data['damage'];totals['resolved_damage_records']+=damage['resolved_records'];totals['unresolved_damage_records']+=damage['unresolved_records']
   totals['integer_damage_mismatches']+=damage['integer_mismatches']
   totals['sum_absolute_integer_damage_error']+=sum(abs(item['integer_damage_error']) for item in data['resolved_damage_records'])
   maximum=damage['maximum_absolute_integer_error']
   if maximum is not None:totals['maximum_absolute_integer_damage_error']=max(totals['maximum_absolute_integer_damage_error'] or 0,maximum)
   totals['KO_false_positive']+=damage['KO_false_positive'];totals['KO_false_negative']+=damage['KO_false_negative']
   opportunities=data['direct_legal_KO_turns'];totals['turns_with_direct_precise_legal_KO']+=len(opportunities)
   totals['turns_selecting_direct_precise_legal_KO']+=sum(item['direct_precise_KO_attack_selected'] for item in opportunities)
   totals['turns_with_immediate_prize_win']+=sum(item['immediate_prize_win_available'] for item in opportunities)
   totals['turns_selecting_immediate_prize_win']+=sum(item['immediate_prize_win_selected'] for item in opportunities)
   inventory[ref['path']]=ref
   if ref['path'] in requested_failure_reviews:
    requested=requested_failure_reviews[ref['path']]
    if row['result']!='loss' or requested['role']!=role or requested['replay']['sha256']!=ref['sha256']:
     raise ValueError('Original deterministic loss review set differs')
    failure.append({'role':role,'purpose':purpose,'opponent':cell['reference']['id'],'physical_seat':seat,
     'series_id':row['series_id'],'cell':row['cell_id'],'official_games':row.get('games',[]),'replay':ref,
     'public_replay_review':public_loss_review(path,seat,group),'damage_diagnostics':damage,
     'public_direct_KO_opportunities':opportunities,'public_draw_to_empty':data['draw_to_empty_descriptive']})
 if all_count!=24150 or len(inventory)!=930 or expected_replay_paths!=set(item['path'] for item in result['replay_inventory']):
  raise ValueError('Expected exactly all24150 rows and930 predetermined normal replays')
 if {item['replay']['path'] for item in failure}!=set(requested_failure_reviews):raise ValueError('All original deterministic failure reviews must be read')
 for counts in row_groups.values():
  counts['mean_candidate_policy_call_seconds']=counts['candidate_policy_seconds']/counts['candidate_policy_calls'] if counts['candidate_policy_calls'] else None
 for totals in replay_groups.values():
  c=totals['coverage'];den=c['own_active_attack_relations'];resolved=totals['resolved_damage_records']
  totals['covered_relation_fraction']=c['covered_relations']/den if den else None
  totals['exact_damage_relation_fraction']=c['exact_damage_relations']/den if den else None
  totals['mean_absolute_integer_damage_error']=totals['sum_absolute_integer_damage_error']/resolved if resolved else None
 output=root/'research/autonomy/NT1_DIAGNOSTICS_SUPPLEMENT.json'
 if output.exists():raise ValueError('Never overwrite sealed final supplement')
 detail=FOLDER/'NT1_REPLAY_EVENT_DIAGNOSTICS.json'
 atomic_json(detail,{'at':utcnow(),'predetermined_BO3':930,'new_episodes':0,'rows':replay_rows})
 used=state['budget_used'];baseline=phase['baseline_budget_used']
 supplement={'at':utcnow(),'complete':True,'original_result':file_ref(initial),'frozen_method':file_ref(FOLDER/'DIAGNOSTIC_METHOD_FROZEN.json'),
  'implementation':[file_ref(FOLDER/'replay_diagnostics_core.py'),file_ref(Path(__file__))],
  'new_complete_BO3_result_rows':all_count,'predetermined_normal_replays':len(inventory),'anomalies':0,
  'all_result_row_groups':row_groups,'public_replay_diagnostic_groups':replay_groups,'detailed_events':file_ref(detail),
  'failure_review_selection':'Exact original result failure_replay_review_set: first20 saved losses per role in frozen execution-group/series order; descriptive outcome-selected examples, not prevalence estimates.',
  'actual_public_failure_replay_reviews':failure,'reviewed_loss_counts':dict(Counter(item['role'] for item in failure)),
  'training_health':result['training_health'],'accounting_snapshot':{'GPU_job_hours':used['gpu_job_wall_hours']-baseline['gpu_job_wall_hours'],
   'CPU_job_hours_before_current_report_job_postflight':used['cpu_job_wall_hours']-baseline['cpu_job_wall_hours'],
   'note':'Final postflight accounting must be separately sealed after this report process exits.'},
  'interpretation':{'C':'Recomputed public rule availability; C has no tactical branch.',
   'D0':'Recomputed public rule availability; actual training/inference tactical inputs are allzero.',
   'D1':'Accepted public tactical values/masks; unsupported and unresolved conditions remain unknown.',
   'coverage':'Repeated actor calls are descriptive observations, not independent scientific samples.',
   'damage_and_KO':'Error denominator includes only selected supported precise attacks with unambiguous public raw HP resolution; unresolved and masked events remain separately reported.',
   'KO_choice':'Other legal actions may be justified; no optimality/error claim for not choosing a direct KO.',
   'deckout':'Official terminal reason2 differs from observed public draw-to-empty transitions.',
   'latency':'Measured Python callable timing, not submitted-container acceptance. Reported p99 is maximum of perBO3 p99, not pooled p99.',
   'statistics':'Original fixed completeBO3 bootstrap remains sole preregistered strength inference; no additional samples.'},
  'new_native_episodes':0,'new_optimizer_steps':0,'champion_changed':False,'submission_made':False,
  'elapsed_seconds':time.monotonic()-began}
 atomic_json(output,supplement)
 return {'complete':True,'supplement':file_ref(output),'elapsed_seconds':time.monotonic()-began}

if __name__=='__main__':print(json.dumps(aggregate(),ensure_ascii=False))
