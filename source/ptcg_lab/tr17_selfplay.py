"""Original A latest-only / B bounded compatible-history frozen opponents."""
from .tr17_league import League
from .tr17_rl_core import load_full_actor
from .framework_v2_training import semantic_digest
from .tensor_io import load_torch
from .io import read_json,atomic_json,sha256,utcnow

class TR17League(League):
 def __init__(self,*args,partial_in_progress=False,**kwargs):
  self.partial_on_adoption=partial_in_progress;self.adopted=False;self.verified_version=None;self.events=[]
  super().__init__(*args,**kwargs)
  recurrent=bool(getattr(self.learner,'recurrent',False))
  expected={'fixed_diverse':0.,'historical_learner':.2 if recurrent else 0.,
   'latest_frozen_learner':.8 if recurrent else 1.,'weakness_training_opponents':0.}
  if self.config['weights']!=expected or self.config.get('history_startup')!='latest_frozen_learner':
   raise ValueError('TR17 frozen arm opponent mixture differs')
  if recurrent and self.config.get('history_window')!=8:raise ValueError('TR17-B history window differs')
 def freeze(self,version):
  if self.verified_version==version:return
  before=self.entries[-1]['version'] if self.entries else version
  if version not in (before,before+1):raise ValueError('Opponent refresh must follow one complete PPO commit')
  existing=any(row['version']==version for row in self.entries)
  if existing and self.adopted:raise ValueError('New commit cannot adopt a stale frozen opponent')
  super().freeze(version);entry=self.entries[-1]
  if entry['version']!=version or sha256(self.member_path(entry))!=entry['sha256']:raise ValueError('Frozen opponent identity differs')
  partial_adoption=existing and not self.adopted and self.partial_on_adoption
  if not partial_adoption:
   if semantic_digest(load_torch(self.member_path(entry),map_location='cpu',weights_only=True))!=semantic_digest(self.learner.state_dict()):
    raise ValueError('Frozen opponent does not match complete committed actor')
  self.events.append({'at':utcnow(),'version':version,'snapshot_sha256':entry['sha256'],
   'event':'partial_restore_keep_preupdate_opponent' if partial_adoption else 'complete_fork_adoption' if existing else 'full_PPO_commit_snapshot_refresh',
   'snapshot_matches_committed_actor':not partial_adoption})
  atomic_json(self.output/'TR17-selfplay-snapshot-audit.json',{'weights':self.config['weights'],
   'history_window':self.history_window,'policy_schema':self.policy_schema,'events':self.events,
   'opponent_fixed_for_whole_BO3':True,'refresh_only_after_complete_PPO_commit':True})
  self.verified_version=version;self.adopted=True
 def select(self,seat,seed):
  opponent,assignment=super().select(seat,seed)
  entry=next(row for row in self.entries if row['id']==assignment['opponent_id'])
  if assignment['fixed'] or assignment['bucket'] not in ('latest_frozen_learner','historical_learner'):
   raise ValueError('TR17 opponent outside frozen arm mixture')
  if assignment['bucket']=='historical_learner' and (entry not in self.entries[:-1][-8:] or not self.policy_schema):
   raise ValueError('History must be recent noncurrent same-schema committed versions')
  assignment.update(selfplay=True,opponent_policy_version=entry['version'],
   opponent_snapshot_sha256=entry['sha256'],snapshot_fixed_for_whole_BO3=True,
   history_startup_fallback=len(self.entries)==1 and self.config['weights']['historical_learner']>0,
   opponent_policy_schema=self.policy_schema,opponent_actions='frozen_greedy')
  return opponent,assignment
