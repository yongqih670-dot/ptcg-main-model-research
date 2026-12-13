"""Read-only verification of both exact stopped states; no GPU/optimizer work."""
from pathlib import Path
import hashlib,io,json,sys,time
R=Path(__file__).resolve().parents[5];sys.path.insert(0,str(R))
import numpy as np
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_ack import validate_ack,safe_target
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.fo_v2.durable import canonical
from ptcg_lab.framework_v2_training import semantic_digest,pending_digests
from ptcg_lab.ppo_accounting import checkpoint_decisions,update_decisions

def verify():
 began=time.monotonic();folder=Path(__file__).resolve().parent;rid='20261109T112313Z_nt1-d0-science-001_7aea65';run=R/'runs'/rid
 capture=read_json(folder/'TERMINAL_ORIGINAL_EVIDENCE_CAPTURE.json');evidence=folder/'remote-evidence'
 if capture['service']['ControlGroup'] or capture['owned_cgroup_terminal']['process_ids']:raise ValueError('Owned cgroup is not empty')
 for ref in capture['files'].values():
  if sha256(R/ref['path'])!=ref['sha256']:raise ValueError('Captured original metadata bytes changed')
 progress=read_json(evidence/'progress.json');metrics=read_json(evidence/'metrics.json');index=read_json(evidence/'recovery-v2.json');lease=read_json(run/'remote-job.json')
 if progress['stage']!='checkpointed_for_control' or progress['control_stop_reason']!='Verified experiment stop request':raise ValueError('Direct controlled pause was not observed')
 if (index['run_id'],index['epoch'])!=(rid,lease['lease_epoch']):raise ValueError('Recovery identity differs')
 if [point['generation'] for point in index['points']]!=[26,27]:raise ValueError('Expected exact latest two stopped generations26/27')
 if metrics['complete'] or metrics['new_unique_PPO_trained_decisions']!=15191:raise ValueError('Paused progress must remain incomplete and unexaggerated')
 if (evidence/'framework-v2-cold-recovery.json').exists():raise ValueError('This receipt expects cold recovery stopped by the user gate')
 log=(evidence/'logs/payload.log').read_text(encoding='utf-8')
 if 'ControlledTrainingStop: Verified experiment stop request' not in log:raise ValueError('Expected user-stop cold gate evidence missing')
 archive=run/'online-archive';acks={};cache={};checked={};full_reads=0
 wanted={ref['sha256'] for point in index['points'] for ref in (point['model']['object'],point['tail'],point['manifest'])}
 for path in sorted((archive/rid/'acks').glob('*.json')):
  ack=read_json(path);validate_ack(ack,rid,index['epoch'],ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
  if ack['object'] in acks:raise ValueError('Duplicate immutable object ACK')
  acks[ack['object']]=ack;stored=safe_target(archive,ack['archive_relative']);st=stored.stat()
  identity=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_mode)
  old=checked.get(ack['sha256'])
  if old and old['bytes']!=ack['bytes']:raise ValueError('Conflicting original-byte length for identical SHA')
  if not old or old['stored_identity']!=identity or ack['sha256'] in wanted and ack['sha256'] not in cache:
   payload=verify_archive(archive,ack,collect=ack['sha256'] in wanted);full_reads+=1
   if ack['sha256'] in wanted:cache[ack['sha256']]=payload
   checked[ack['sha256']]={'stored_identity':identity,'bytes':ack['bytes']}
 results=[];partials=[]
 for point,revision,positive in zip(index['points'],(738,739),(1,2)):
  body={k:v for k,v in point.items() if k not in ('commit_id','manifest')}
  if hashlib.sha256(canonical(body)).hexdigest()!=point['commit_id']:raise ValueError('Stopped commit digest differs')
  refs=[point['model']['object'],point['tail'],point['manifest'],*point['references']]
  for ref in refs:
   ack=acks.get(ref['path'])
   if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Stopped full state ACK graph incomplete')
  descriptor=json.loads(cache[point['manifest']['sha256']])
  if descriptor!={'schema':3,'run_id':rid,'epoch':index['epoch'],'point':{k:v for k,v in point.items() if k!='manifest'}}:raise ValueError('Original stopped descriptor differs')
  value={**torch.load(io.BytesIO(cache[point['model']['object']['sha256']]),map_location='cpu',weights_only=False),
   **torch.load(io.BytesIO(cache[point['tail']['sha256']]),map_location='cpu',weights_only=False)}
  mapping=value.pop('v2_reference_map');expected=value.pop('state_semantic_sha256')
  if semantic_digest(value)!=expected:raise ValueError('Full stopped model/Adam/allRNG/CPU sampler/pending semantics differ')
  if (value['version'],checkpoint_decisions(value),value['model_state_revision'])!=(122,954435,revision):raise ValueError('Stopped scientific counters differ')
  if not value['rng']['cuda'] or not torch.is_tensor(value['cpu_sampler_rng']):raise ValueError('CUDA or CPU sampler RNG missing')
  if any(value[key]!=point['cursor'][key] for key in point['cursor']):raise ValueError('Stopped cursor differs')
  partial=value['partial_ppo']
  if (partial['positive_optimizer_steps'],partial['decision_count'],partial['epoch'])!=(positive,8322,0):raise ValueError('Stopped partial optimizer position differs')
  if not np.array_equal(np.sort(partial['permutation']),np.arange(8322)):raise ValueError('Partial permutation is not the full immutable input')
  if not 0<partial['offset']<=8322 or partial['finished']:raise ValueError('Unexpected paused PPO completion')
  required=pending_digests(value['archive_state']);required.update({x['path']:x['sha256'] for x in value['league']['snapshots']})
  ref_set={(r['path'],r['sha256']) for r in refs}
  for name,digest in required.items():
   if mapping[name]['sha256']!=digest or (mapping[name]['path'],digest) not in ref_set:raise ValueError('Complete pending or frozen opponent reference missing')
  series=[]
  for row in value['archive_state']['live_expected']:
   if int(row['policy_version'])!=122:continue
   ref=mapping[f"series/{row['series_id']:06d}.json"]
   summary=json.loads(verify_archive(archive,acks[ref['path']],collect=True))
   assignment=summary['assignment']
   if summary['statuses']!=['DONE','DONE'] or summary['rounds'] not in (2,3):raise ValueError('Incomplete BO3 cannot be pending')
   if assignment['bucket']!='latest_frozen_learner' or assignment['opponent_policy_version']!=122 or not assignment['snapshot_fixed_for_whole_BO3']:
    raise ValueError('Stopped frozen same-policy opponent differs')
   series.append({key:summary[key] for key in ('series_id','learner_decisions','rounds','policy_version')})
  if len(series)!=48 or sum(row['learner_decisions'] for row in series)!=8322:raise ValueError('Exactly48 complete BO3/8322 pending required')
  new_updates=value['updates'][120:]
  if len(new_updates)!=2 or [update_decisions(row) for row in new_updates]!=[6894,8297]:raise ValueError('Original complete scientific update evidence differs')
  partials.append(partial)
  results.append({'generation':point['generation'],'commit_id':point['commit_id'],'version':122,'effective_unique':954435,
   'new_complete_effective_unique':15191,'model_revision':revision,'semantic_sha256':expected,
   'partial_positive_optimizer_steps':positive,'partial_epoch':partial['epoch'],'partial_offset':partial['offset'],
   'pending_complete_BO3':48,'pending_complete_decisions':8322,'ACK_graph_references':len(refs),'cursor':point['cursor']})
 if semantic_digest(partials[1]['logs'][:len(partials[0]['logs'])])!=semantic_digest(partials[0]['logs']):raise ValueError('Original partial optimizer log prefix changed')
 if not all(np.array_equal(partials[0][key],partials[1][key]) for key in ('advantages','returns','permutation')):raise ValueError('Partial immutable cached inputs changed')
 cadence=[json.loads(line) for line in (evidence/'framework-v2-cadence.jsonl').read_text().splitlines() if line]
 gaps=[row['reliable_commit_gap_seconds'] for row in cadence if row.get('reliable_commit_gap_seconds') is not None]
 if not gaps or max(gaps)>800:raise ValueError('Stopped source had a reliable cadence breach')
 result={'at':utcnow(),'complete':True,'run_id':rid,'direct_user_pause':True,
  'terminal_original_capture':{'path':(folder/'TERMINAL_ORIGINAL_EVIDENCE_CAPTURE.json').relative_to(R).as_posix(),'sha256':sha256(folder/'TERMINAL_ORIGINAL_EVIDENCE_CAPTURE.json')},
  'full_original_ACKs_verified':len(acks),'unique_original_byte_digests_verified':len(checked),'independent_archive_file_full_reads':full_reads,
  'all_original_bytes_and_latest_two_full_model_Adam_allRNG_CPU_sampler_pending_semantics_verified':True,
  'two_points':results,'actual_new_complete_effective_unique':15191,'D1_scientific_decisions':0,'endpoint_evaluation_BO3':0,
  'partial_update_uncredited':True,'original_partial_prefix_exact':True,'all_reliable_gaps_within800':True,'maximum_reliable_gap_seconds':max(gaps),
  'fresh_GPU_cold_recovery_after_pause_performed':False,'cold_recovery_stopped_by_same_user_gate_before_model_restore':True,
  'mandatory_before_any_future_science':'Explicit user resume, latest generation27/revision739 only, exact GPU/model/Adam/allRNG/CPU sampler/partial-cursor restore; never original fork restart.',
  'new_optimizer_steps_during_verification':0,'new_native_episodes':0,'elapsed_seconds':time.monotonic()-began}
 target=folder/'PRESERVED_STATE_VERIFICATION.json'
 if target.exists():raise ValueError('Immutable pause preservation proof already exists')
 atomic_json(target,result);return result

if __name__=='__main__':print(json.dumps(verify(),ensure_ascii=False))
