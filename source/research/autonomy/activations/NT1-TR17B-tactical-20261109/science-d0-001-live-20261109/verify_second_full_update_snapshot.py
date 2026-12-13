"""Full original-byte/ACK/semantic proof of the second completed NT1 update."""
from pathlib import Path
import hashlib,io,json,sys,time
R=Path.cwd();sys.path.insert(0,str(R))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_ack import validate_ack
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.fo_v2.durable import canonical
from ptcg_lab.framework_v2_training import semantic_digest,pending_digests
from ptcg_lab.ppo_accounting import checkpoint_decisions,update_decisions

def run():
 began=time.monotonic();rid='20261109T112313Z_nt1-d0-science-001_7aea65';run=R/'runs'/rid
 folder=Path(__file__).resolve().parent;observed=folder/'RECOVERY_INDEX_OBSERVED_g20.json'
 snapshot=read_json(observed);index=snapshot['recovery_index_full'];lease=read_json(run/'remote-job.json')
 if (index['run_id'],index['epoch'])!=(rid,lease['lease_epoch']):raise ValueError('Observed point identity differs')
 point=index['points'][-1]
 if point['generation']!=20:raise ValueError('Expected observed generation20')
 body={k:v for k,v in point.items() if k not in ('commit_id','manifest')}
 if hashlib.sha256(canonical(body)).hexdigest()!=point['commit_id']:raise ValueError('Commit digest differs')
 archive=run/'online-archive';acks={}
 for path in (archive/rid/'acks').glob('*.json'):
  ack=read_json(path);validate_ack(ack,rid,index['epoch'],ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
  if ack['object'] in acks:raise ValueError('Duplicate object ACK')
  acks[ack['object']]=ack
 refs=[point['model']['object'],point['tail'],point['manifest'],*point['references']];cache={};checked=set()
 collect={point['model']['object']['sha256'],point['tail']['sha256'],point['manifest']['sha256']}
 for ref in refs:
  ack=acks.get(ref['path'])
  if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Incomplete full-update ACK graph: '+ref['path'])
  if ref['sha256'] not in checked:
   data=verify_archive(archive,ack,collect=ref['sha256'] in collect);checked.add(ref['sha256'])
   if ref['sha256'] in collect:cache[ref['sha256']]=data
 descriptor=json.loads(cache[point['manifest']['sha256']])
 if descriptor!={'schema':3,'run_id':rid,'epoch':index['epoch'],'point':{k:v for k,v in point.items() if k!='manifest'}}:raise ValueError('Descriptor differs')
 value={**torch.load(io.BytesIO(cache[point['model']['object']['sha256']]),map_location='cpu',weights_only=False),
  **torch.load(io.BytesIO(cache[point['tail']['sha256']]),map_location='cpu',weights_only=False)}
 mapping=value.pop('v2_reference_map');expected=value.pop('state_semantic_sha256')
 if semantic_digest(value)!=expected:raise ValueError('Model/Adam/allRNG/CPU sampler/complete update semantic state differs')
 if (value['version'],checkpoint_decisions(value),value['model_state_revision'])!=(122,954435,737):raise ValueError('Observed second full-update counters differ')
 if value.get('partial_ppo') is not None:raise ValueError('Completed update still partial')
 if read_json(run/'config.json')['engineering_only'] is not False:raise ValueError('Scientific evidence required')
 required=pending_digests(value['archive_state']);required.update({x['path']:x['sha256'] for x in value['league']['snapshots']})
 ref_set={(r['path'],r['sha256']) for r in refs}
 for name,digest in required.items():
  if mapping[name]['sha256']!=digest or (mapping[name]['path'],digest) not in ref_set:raise ValueError('Pending/league byte references differ')
 update=value['updates'][-1];effective=update_decisions(update);steps=update['steps']
 if effective!=8297 or update['decisions']!=8297:raise ValueError('Original first-epoch optimizer trace differs')
 audit=snapshot['NT1-selfplay-snapshot-audit.json'];refresh=audit['events'][-1]
 if refresh['event']!='full_PPO_commit_snapshot_refresh' or refresh['version']!=122 or not refresh['snapshot_matches_committed_actor']:
  raise ValueError('Latest selfplay snapshot not refreshed from committed actor')
 gap=point['committed_unix']-index['points'][-2]['committed_unix']
 if gap>800:raise ValueError('Reliable cadence violation')
 output={'at':utcnow(),'complete':True,'run_id':rid,'historical_live_generation':20,'commit_id':point['commit_id'],
  'observed_index':{'path':observed.relative_to(R).as_posix(),'sha256':sha256(observed)},'ACK_graph_references':len(refs),
  'full_original_bytes_and_ACKs_verified':True,'full_model_Adam_allRNG_CPU_sampler_semantic_verified':True,
  'version':122,'model_revision':737,'effective_unique':954435,'stage_new_effective_unique':15191,'this_update_effective_unique':effective,
  'sampled_input_decisions':8297,'positive_optimizer_steps':sum(not step['skipped_for_kl'] for step in steps),
  'KL_skipped_steps':sum(step['skipped_for_kl'] for step in steps),'partial_PPO':False,'original_optimizer_trace':update,
  'selfplay_snapshot_refresh':refresh,'pending_decisions':snapshot['progress.json']['pending_decisions'],
  'cursor':point['cursor'],'semantic_sha256':expected,'reliable_gap_seconds':gap,'within800':True,
  'new_optimizer_steps_during_audit':0,'later_progress_requires_newer_evidence':True,'elapsed_seconds':time.monotonic()-began}
 path=folder/'LIVE_SECOND_FULL_UPDATE_CONFIRMED.json'
 if path.exists():raise ValueError('Immutable proof already exists')
 atomic_json(path,output)
 return {key:value for key,value in output.items() if key!='original_optimizer_trace'}

if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False))
