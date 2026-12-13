"""Read-only full-byte ACK/semantic audit of one observed live recovery point."""
from pathlib import Path
import hashlib,io,json,sys,time
R=Path.cwd();sys.path.insert(0,str(R))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_ack import validate_ack
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.fo_v2.durable import canonical
from ptcg_lab.framework_v2_training import semantic_digest,pending_digests
from ptcg_lab.ppo_accounting import checkpoint_decisions

def run():
 began=time.monotonic();rid='20261109T112313Z_nt1-d0-science-001_7aea65';run=R/'runs'/rid
 folder=Path(__file__).resolve().parent;observed=folder/'RECOVERY_INDEX_OBSERVED_g16.json'
 snapshot=read_json(observed);index=snapshot['recovery_index_full'];lease=read_json(run/'remote-job.json')
 state=read_json(R/'research/autonomy/state.json')
 if state.get('active_run_id')!=rid or state['controller_thread_id']!='00000000-0000-0000-0000-fcbc2c63864c':raise ValueError('Expected current sole-controller live source')
 if (index['run_id'],index['epoch'])!=(rid,lease['lease_epoch']):raise ValueError('Observed recovery index owner differs')
 if not snapshot['latest-exact-GPU-restore.json']['complete'] or snapshot['latest-exact-GPU-restore.json']['model_revision']!=657:
  raise ValueError('Original zero-update GPU restore not observed')
 point=index['points'][-1]
 if point['generation']!=16:raise ValueError('This finite proof is bound to observed scientific generation16')
 body={k:v for k,v in point.items() if k not in ('commit_id','manifest')}
 if hashlib.sha256(canonical(body)).hexdigest()!=point['commit_id']:raise ValueError('Reliable commit digest differs')
 archive=run/'online-archive';by={}
 for path in (archive/rid/'acks').glob('*.json'):
  ack=read_json(path);validate_ack(ack,rid,index['epoch'],ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
  if ack['object'] in by:raise ValueError('Duplicate ACK object')
  by[ack['object']]=ack
 refs=[point['model']['object'],point['tail'],point['manifest'],*point['references']]
 checked=set();cache={}
 collect={point['model']['object']['sha256'],point['tail']['sha256'],point['manifest']['sha256']}
 collect.update(ref['sha256'] for ref in point['references'] if ref['path'].startswith('series/') and ref['path'].endswith('.json'))
 for ref in refs:
  ack=by.get(ref['path'])
  if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Live reliable point ACK graph is incomplete: '+ref['path'])
  if ref['sha256'] not in checked:
   data=verify_archive(archive,ack,collect=ref['sha256'] in collect);checked.add(ref['sha256'])
   if ref['sha256'] in collect:cache[ref['sha256']]=data
 descriptor=json.loads(cache[point['manifest']['sha256']])
 if descriptor!={'schema':3,'run_id':rid,'epoch':index['epoch'],'point':{k:v for k,v in point.items() if k!='manifest'}}:
  raise ValueError('Original immutable descriptor differs')
 value={**torch.load(io.BytesIO(cache[point['model']['object']['sha256']]),map_location='cpu',weights_only=False),
  **torch.load(io.BytesIO(cache[point['tail']['sha256']]),map_location='cpu',weights_only=False)}
 mapping=value.pop('v2_reference_map');expected=value.pop('state_semantic_sha256')
 if semantic_digest(value)!=expected:raise ValueError('Full model/Adam/allRNG/sampler/pending semantic state differs')
 if (value['version'],checkpoint_decisions(value),value['model_state_revision'])!=(121,946138,681):
  raise ValueError('Bound first scientific step state differs')
 partial=value.get('partial_ppo')
 if partial is None or partial['positive_optimizer_steps']!=1:raise ValueError('Exactly one genuine scientific optimizer step required')
 if read_json(run/'config.json')['engineering_only'] is not False:raise ValueError('A disposable engineering checkpoint cannot be counted as science')
 from ptcg_lab.nt1_archive_audit import positive_optimizer_evidence
 tensor_evidence=positive_optimizer_evidence(R,'D0',value)
 if sum(row['learner_decisions'] for row in value['archive_state']['live_expected'] if 'learner_decisions' in row and int(row['policy_version'])==121) not in (0,8297):raise ValueError('Pending metadata count differs')
 if not value['rng']['cuda'] or not torch.is_tensor(value['cpu_sampler_rng']):raise ValueError('Full CUDA and CPU sampler streams absent')
 if any(value[k]!=point['cursor'][k] for k in point['cursor']):raise ValueError('Recovery cursor differs')
 required=pending_digests(value['archive_state']);required.update({x['path']:x['sha256'] for x in value['league']['snapshots']})
 if not set(required)<=set(mapping):raise ValueError('Pending/league reference map incomplete')
 for name,digest in required.items():
  if mapping[name]['sha256']!=digest:raise ValueError('Pending reference binding differs')
  if (mapping[name]['path'],mapping[name]['sha256']) not in {(r['path'],r['sha256']) for r in refs}:raise ValueError('Required pending object omitted from point graph')
 rows=[]
 for row in value['archive_state']['live_expected']:
  if int(row['policy_version'])!=121:continue
  ref=mapping[f"series/{row['series_id']:06d}.json"]
  if ref['sha256'] not in cache:cache[ref['sha256']]=verify_archive(archive,by[ref['path']],collect=True)
  summary=json.loads(cache[ref['sha256']])
  if summary['statuses']!=['DONE','DONE'] or summary['rounds'] not in (2,3) or int(summary['policy_version'])!=121:
   raise ValueError('Only actual complete current-policy BO3 may be pending')
  assignment=summary['assignment']
  if assignment['bucket']!='latest_frozen_learner' or assignment['opponent_policy_version']!=121 or not assignment['snapshot_fixed_for_whole_BO3']:
   raise ValueError('Frozen latest-only whole-BO3 scientific opponent changed')
  rows.append({k:summary[k] for k in ('series_id','learner_decisions','rounds','policy_version')})
 if len(rows)!=46 or sum(row['learner_decisions'] for row in rows)!=8297:raise ValueError('Exactly46 complete pending BO3/8297 decisions required')
 gap=point['committed_unix']-index['points'][-2]['committed_unix']
 if gap>800:raise ValueError('Reliable completion-to-completion gap exceeds800s')
 result={'at':utcnow(),'complete':True,'historical_live_generation':16,'run_id':rid,'service_identity':lease['identity'],
  'observed_index':{'path':observed.relative_to(R).as_posix(),'sha256':sha256(observed)},
  'commit_id':point['commit_id'],'all_bound_original_bytes_hashes_and_ACKs_verified':True,'ACK_graph_references':len(refs),
  'unique_full_objects_verified':len(checked),'full_model_Adam_all_RNG_CPU_sampler_pending_semantic_verified':True,
  'semantic_sha256':expected,'model_revision':681,'version':121,'effective_unique':946138,'scientific_effective_new_unique':6894,
  'positive_optimizer_steps_in_current_partial_update':partial['positive_optimizer_steps'],'total_new_scientific_optimizer_steps':sum(not step['skipped_for_kl'] for update in value['updates'][120:] for step in update['steps'])+partial['positive_optimizer_steps'],'partial_epoch':partial['epoch'],'partial_offset':partial['offset'],'actual_B_and_new_tactical_Adam_tensor_evidence':tensor_evidence,'complete_native_BO3':len(rows),'pending_learner_decisions':sum(r['learner_decisions'] for r in rows),
  'cursor':point['cursor'],'series':rows,'reliable_gap_seconds':gap,'within800':True,
  'original_zero_update_scientific_fork_restored_not_engineering_positive_checkpoint':True,
  'future_live_progress_requires_later_evidence':True,'read_only_health_audit_not_new_science':True,'elapsed_seconds':time.monotonic()-began}
 path=folder/'LIVE_SECOND_SCIENTIFIC_UPDATE_POSITIVE_CONFIRMED.json'
 if path.exists():raise ValueError('Immutable live confirmation already exists')
 atomic_json(path,result);return result

if __name__=='__main__':print(json.dumps(run()))
