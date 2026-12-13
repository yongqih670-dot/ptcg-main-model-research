"""Actual required artifact semantics from the already retained exact bytes."""
import hashlib,json
from shared_trace_check import original_bytes
def check(catalog,proofs,case,required):
 files={r['path']:r for r in catalog['files']};prefix='packet/'+case+'/'
 for item in required:
  row=files[prefix+item['name']]
  if row['sha256'] not in proofs or row['bytes']==0 and not item['allow_empty']:raise ValueError('Mandatory complete-update original missing or empty')
 def j(name):
  row=files[prefix+name];data=original_bytes(proofs[row['sha256']])
  if len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Required original byte SHA differs')
  return json.loads(data)
 full=j('full-update.json')
 if (full['version'],full['decisions'],full['unique_PPO_trained_decisions'],full['positive_optimizer_steps'])!=(111,8335,8335,54) or sum(not s['skipped_for_kl'] for s in full['steps'])!=54:raise ValueError('Genuine complete full8335/54positive update required')
 audit=j('TR17-selfplay-snapshot-audit.json');event=audit['events'][-1]
 if not audit['opponent_fixed_for_whole_BO3'] or not audit['refresh_only_after_complete_PPO_commit'] or event['version']!=111 or event['event']!='full_PPO_commit_snapshot_refresh' or not event['snapshot_matches_committed_actor']:raise ValueError('Actual full-update snapshot publication missing')
 if not any(p.startswith(prefix) and r['sha256']==event['snapshot_sha256'] and r['bytes']>0 for p,r in files.items()) or event['snapshot_sha256'] not in json.dumps(j('league.json')):raise ValueError('Snapshot bytes/league reference mismatch')
 cold=[j('cold-'+str(i)+'.json') for i in [0,1]]
 if len({c['fresh_process_pid'] for c in cold})!=2 or any(c['status']!='PASS' or not c['full_state_exact'] or not c['all_RNG_exact'] or c['next_step_max_error']>5e-6 for c in cold):raise ValueError('Actual independent cold restoration gates failed')
 if any(j('cold-source-point-'+str(i)+'.json')['commit_id']!=cold[i]['commit_id'] for i in [0,1]):raise ValueError('Cold original source-point commit binding changed')
 parity=j('TR17-real-input-parity.json')
 if parity['real_decisions']!=8335 or parity['conditional_steps']!=9170 or not parity['complete'] or any(parity[k]>1e-4 for k in ['all_action_probability_max_abs','selected_logp_max_abs','value_max_abs']):raise ValueError('Actual complete full-input numerical gate failed')
 native=j('native-replay.json')
 if not native['all_actions_features_trajectories_sampler_RNG_exact'] or len(native['BO3'])!=2 or not all(s['complete_BO3'] for s in native['BO3']):raise ValueError('Actual complete native replay missing')
 return {'all_required_originals':len(required),'full_update_version':111,'successful_unique':8335,'positive_optimizer_steps':54,'actual_snapshot_sha256':event['snapshot_sha256'],'two_cold_points_and_native_and_full_parity':True}
