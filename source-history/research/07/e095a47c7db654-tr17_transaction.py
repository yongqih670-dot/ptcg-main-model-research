"""Original A cursor; B shuffles and packs complete games with full BPTT."""
import copy,hashlib,json
import numpy as np
from . import ppo_transaction as original
from .tr17_policy_extensions import complete_sequences,sequence_batch_size

has_postcheckpoint_tail=original.has_postcheckpoint_tail

def identity(decisions):
 keys=[(d.get('decision_namespace'),d.get('series_id'),d.get('round'),d.get('learner_seat'),
  d.get('policy_version'),d.get('sequence_index'),d.get('sequence_start'),d.get('terminal')) for d in decisions]
 return hashlib.sha256(json.dumps(keys,separators=(',',':')).encode()).hexdigest()

def begin(decisions,advantages,returns,minibatch):
 value=original.begin(decisions,advantages,returns,minibatch)
 if not decisions or 'sequence_index' not in decisions[0]:return value
 groups=complete_sequences(decisions)
 namespaces={d.get('decision_namespace') for d in decisions}
 if len(namespaces)!=1 or None in namespaces:raise ValueError('Recurrent input requires one arm namespace')
 for d in decisions:
  if not np.isfinite(d['old_logp']) or not np.isfinite(d['old_value']):raise ValueError('Nonfinite rollout scalar')
  for step in d['steps']:
   if not np.isfinite(step['old_full_logp']).all():raise ValueError('Nonfinite complete old action distribution')
 value.update(schema=2,recurrent_complete_games=True,game_groups=groups,decision_identity_sha256=identity(decisions))
 return value

def validate(value,count,epochs,decisions=None):
 if value.get('schema')==1:return original.validate(value,count,epochs)
 if value.get('schema')!=2 or value.get('recurrent_complete_games') is not True:raise ValueError('Unknown recurrent cursor')
 original.validate(dict(value,schema=1),count,epochs)
 groups=value['game_groups']
 if [i for group in groups for i in group]!=list(range(count)) or any(not group for group in groups):
  raise ValueError('Recurrent games do not partition the immutable rollout')
 if decisions is not None:
  if complete_sequences(decisions)!=groups or identity(decisions)!=value['decision_identity_sha256']:
   raise ValueError('Recurrent input/schema/arm identity changed')
 permutation=value['permutation']
 if permutation is not None:
  by_start={group[0]:group for group in groups};offset=0;boundaries={0}
  while offset<count:
   group=by_start.get(int(permutation[offset]))
   if group is None or not np.array_equal(permutation[offset:offset+len(group)],group):
    raise ValueError('Recurrent permutation split/reordered a complete game')
   offset+=len(group);boundaries.add(offset)
  if value['offset'] not in boundaries:raise ValueError('Recurrent resume cursor lies inside a game')
 return value

def next_batch(value,epochs,sequence_cache=None):
 if value.get('schema')==1:return original.next_batch(value,epochs)
 if value['finished'] or value['epoch']>=epochs:return None
 if value['permutation'] is None:
  groups=value['game_groups'];order=np.random.permutation(len(groups))
  value['permutation']=np.asarray([i for j in order for i in groups[j]],dtype=np.int64)
 suffix=value['permutation'][value['offset']:];ends=sequence_cache.get(value['game_groups']) if sequence_cache is not None else {group[-1] for group in value['game_groups']}
 count=0
 for i in suffix:
  count+=1
  if int(i) in ends and count>=value['minibatch']:break
 return suffix[:count]

def acknowledge(value,chosen,metrics,epochs,inherited_count=0,sequence_cache=None):
 if value.get('schema')==1:return original.acknowledge(value,chosen,metrics,epochs,inherited_count)
 expected=next_batch(value,epochs,sequence_cache)
 if expected is None or not np.array_equal(expected,chosen):raise ValueError('Sequence optimizer batch/cursor differs')
 value['logs'].append({'epoch':value['epoch'],'offset':value['offset'],'batch':len(chosen),**metrics})
 if metrics['skipped_for_kl']:
  value['finished']=True;return
 value['positive_optimizer_steps']+=1
 if value['epoch']==0:value['inherited_first_epoch_coverage']+=int(np.count_nonzero(chosen<inherited_count))
 value['offset']+=len(chosen)
 if value['offset']==value['decision_count']:
  value['epoch']+=1;value['offset']=0;value['permutation']=None;value['finished']=value['epoch']==epochs
